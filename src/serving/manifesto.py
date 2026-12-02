"""Manifesto da rodada (T131): `saida/manifesto.json` diz de que rodada é cada tabela da pasta.

Motivo: a rodada de 01/12 saiu com `backtest_metricas` de 01/11 (o backtest, `als_52`, não roda no mensal) e nada
acusava. O manifesto grava, por rodada, `data_corte`, `data_leitura`, hora de geração, o notebook e, por tabela,
linhas, corte e hash do conteúdo; `scripts/conferir_saida.py` o cruza com os arquivos da pasta.

Pandas puro, roda igual local e no Fabric.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

ARQUIVO = "manifesto.json"
# Saídas do acompanhamento diário: têm leitura própria (data_leitura) e a previsão de origem em data_corte_previsao;
# o corte delas não precisa igualar o da rodada mensal.
DIARIAS = ("acompanhamento_diario", "medidas_diario")
EXTRAS_BACKTEST = "cobertura_calibrada"      # backtest/cobertura_calibrada.parquet (ou na raiz, nas rodadas baixadas)
CSV_CORTE = ("pendencias_cadastro",)


def _dia(v) -> str | None:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    t = pd.to_datetime(v, errors="coerce")
    return None if pd.isna(t) else f"{t:%Y-%m-%d}"


def corte_de(df: pd.DataFrame) -> str | None:
    """Maior `data_corte` da tabela (ISO), ou None se ela não tem a coluna ou está toda vazia."""
    if df is None or "data_corte" not in df or not len(df):
        return None
    s = pd.to_datetime(df["data_corte"], errors="coerce").dropna()
    return _dia(s.max()) if len(s) else None


def hash_tabela(df: pd.DataFrame) -> str:
    """Hash do conteúdo (16 hex), independente da ordem das colunas e do índice."""
    cols = sorted(map(str, df.columns))
    d0 = df.set_axis(list(map(str, df.columns)), axis=1)[cols].reset_index(drop=True)
    try:
        h = pd.util.hash_pandas_object(d0, index=False).to_numpy()
    except TypeError:   # célula com lista/dict/array (ex.: vindo do Spark): hash do texto da célula
        h = pd.util.hash_pandas_object(d0.astype(str), index=False).to_numpy()
    d = hashlib.sha256(h.tobytes())
    d.update("|".join(map(str, cols)).encode("utf-8"))
    return d.hexdigest()[:16]


def _info(df: pd.DataFrame) -> dict:
    """Linhas, corte e hash de uma tabela; uma tabela problemática vira `erro` no manifesto, sem derrubar a célula."""
    out: dict = {"linhas": int(len(df)), "data_corte": None, "hash": None}
    for k, f in (("data_corte", corte_de), ("hash", hash_tabela)):
        try:
            out[k] = f(df)
        except Exception as e:  # noqa: BLE001
            out.setdefault("erro", []).append(f"{k}: {type(e).__name__}: {str(e)[:200]}")
    return out


def montar(tabelas: dict[str, pd.DataFrame], notebook: str, data_leitura: str | None = None,
           gerado_em: str | None = None) -> dict:
    """Manifesto de uma rodada. `data_corte` da rodada = o do `forecast_consumo` (senão o maior entre as tabelas)."""
    por = {n: _info(df) for n, df in tabelas.items() if df is not None}
    ref = (por.get("forecast_consumo") or {}).get("data_corte")
    if ref is None:
        cortes = [t["data_corte"] for n, t in por.items() if t["data_corte"] and n not in DIARIAS]
        ref = max(cortes) if cortes else None
    return {"data_corte": ref, "data_leitura": _dia(data_leitura), "gerado_em": gerado_em or datetime.now().isoformat(
        timespec="seconds"), "notebook": notebook, "tabelas": por}


def gravar(manifesto: dict, pasta: Path) -> Path:
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / ARQUIVO
    arq.write_text(json.dumps(manifesto, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return arq


def ler(pasta: Path) -> dict | None:
    arq = Path(pasta) / ARQUIVO
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else None


def cortes_da_pasta(pasta: Path) -> dict[str, str]:
    """{tabela: data_corte ISO} lendo só a coluna `data_corte` dos parquets (e CSV de pendências) da pasta e de
    `backtest/`. Fora: acompanhamento diário (leitura própria)."""
    pasta = Path(pasta)
    out: dict[str, str] = {}
    for arq in sorted(pasta.glob("*.parquet")):
        if arq.stem in DIARIAS:
            continue
        c = _ler_corte(arq)
        if c:
            out["backtest/" + arq.stem if arq.stem == EXTRAS_BACKTEST else arq.stem] = c
    bt = pasta / "backtest" / f"{EXTRAS_BACKTEST}.parquet"
    if bt.exists() and (c := _ler_corte(bt)):
        out[f"backtest/{EXTRAS_BACKTEST}"] = c
    for nome in CSV_CORTE:
        f = pasta / f"{nome}.csv"
        if f.exists():
            c = corte_de(pd.read_csv(f, usecols=lambda x: x == "data_corte", encoding="utf-8-sig"))
            if c:
                out[nome] = c
    return out


def _ler_corte(arq: Path) -> str | None:
    try:
        return corte_de(pd.read_parquet(arq, columns=["data_corte"]))
    except (KeyError, ValueError, OSError):   # sem a coluna
        return None


def linhas_parquet(arq: Path) -> int:
    import pyarrow.parquet as pq
    return pq.ParquetFile(arq).metadata.num_rows
