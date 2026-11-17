"""Acompanhamento do forecast (T42/T44): defasagem de lançamento, snapshot mensal e erro das previsões passadas.

- `sql_defasagem` + `completude` + `fracao_chegada`: quanto de um mês já tinha entrado no laboratório d dias depois
  do fim dele (o último mês fechado aparece menor do que vai ser).
- `gravar_snapshot` + `erro_snapshots`: congela a previsão de cada rodada em Files/als_oilmodel/saida/snapshots/ e,
  nas rodadas seguintes, mede o erro dela contra o realizado (docs_fabric/05: snapshot mensal e MAPE/MAE).
Pandas puro (o SQL roda nas temp views do als_50/als_52).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest.snapshot import erro_por, montar_snapshot

MODELO_PADRAO = "ingenuo_sazonal_dev"


DIAS_COMPLETUDE = (0, 7, 15, 30, 45, 60, 90)


def sql_defasagem(desde: pd.Timestamp, corte: pd.Timestamp) -> str:
    """Curva de completude do lançamento (T42): por mês de coleta, quantas amostras já tinham entrado no laboratório
    até d dias depois do fim do mês. Mostra quanto do último mês fechado ainda falta chegar."""
    soma = ", ".join(f"SUM(CASE WHEN DATEDIFF(a.data_entrada_laboratorio, LAST_DAY(a.data_coleta)) <= {d} "
                     f"THEN 1 ELSE 0 END) AS ate_{d}d" for d in DIAS_COMPLETUDE)
    return f"""
        SELECT YEAR(a.data_coleta) AS ano, MONTH(a.data_coleta) AS mes, COUNT(*) AS amostras, {soma}
        FROM v_als_src_amostra a
        WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND a.data_entrada_laboratorio IS NOT NULL
          AND a.data_coleta >= '{desde.strftime("%Y-%m-%d")}' AND a.data_coleta < '{corte.strftime("%Y-%m-%d")}'
        GROUP BY YEAR(a.data_coleta), MONTH(a.data_coleta)"""


def completude(defasagem: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Fração de cada mês que já tinha chegado d dias após o fim do mês (meses com ≥ 90 dias de maturação) e a
    estimativa para o último mês fechado, pelos dias decorridos até `corte` + a mediana dos meses maduros."""
    d = defasagem.copy()
    d["periodo"] = pd.to_datetime(dict(year=d["ano"].astype(int), month=d["mes"].astype(int), day=1))
    cols = [f"ate_{x}d" for x in DIAS_COMPLETUDE]
    maduros = d[d["periodo"] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=max(DIAS_COMPLETUDE)) < corte]
    curva = (maduros[cols].div(maduros["amostras"], axis=0).median()
             .rename(lambda c: int(c[4:-1])).rename("fracao").rename_axis("dias").reset_index())
    return curva


def fracao_chegada(curva: pd.DataFrame, dias: float) -> float:
    """Fração esperada de um mês já lançada `dias` após o fim dele (interpolação na curva de `completude`)."""
    if curva is None or curva.empty:
        return float("nan")
    return float(np.interp(dias, curva["dias"], curva["fracao"]))


FRACAO_MIN = 0.5    # abaixo disso o mês está cru demais para completar (fator > 2×): fica como está
FRACAO_COMPLETA = 0.995


def fatores_completude(meses, curva: pd.DataFrame | None, leitura: pd.Timestamp | None = None,
                       fracao_min: float = FRACAO_MIN) -> pd.Series:
    """Fator multiplicativo por mês (1 / fração já lançada na data da `leitura`, relativa ao fim da curva), pela
    curva de `completude` (T63).
    Mês com fração ≥ `FRACAO_COMPLETA` ou < `fracao_min`, ou sem curva, fica com fator 1."""
    meses = pd.DatetimeIndex(pd.to_datetime(pd.Series(meses).drop_duplicates()))
    if curva is None or curva.empty:
        return pd.Series(1.0, index=meses)
    leitura = pd.Timestamp.now().normalize() if leitura is None else pd.Timestamp(leitura).normalize()
    dias = (leitura - (meses + pd.offsets.MonthEnd(0))).days
    # relativo ao fim da curva (90 dias): o que ainda não chegou até lá não é contado em mês nenhum
    fr = np.array([fracao_chegada(curva, max(int(d), 0)) for d in dias]) / float(curva["fracao"].iloc[-1])
    ok = (fr >= fracao_min) & (fr < FRACAO_COMPLETA) & (dias >= 0)
    return pd.Series(np.where(ok, 1 / np.where(fr > 0, fr, 1), 1.0), index=meses)


def completar(serie: pd.DataFrame, corte: pd.Timestamp, curva: pd.DataFrame | None,
              leitura: pd.Timestamp | None = None, fracao_min: float = FRACAO_MIN) -> pd.DataFrame:
    """Série com os meses fechados ainda chegando completados (T63): y ÷ fração esperada já lançada na `leitura`
    (padrão: hoje, que é quando o notebook lê a base). Usado só como entrada dos modelos e dos alertas; o realizado
    publicado continua o observado. Sem curva, devolve a série igual."""
    if curva is None or curva.empty:
        return serie
    s = serie.copy()
    fat = fatores_completude(s.loc[s["periodo"] < corte, "periodo"], curva, leitura, fracao_min)
    f = s["periodo"].map(fat).fillna(1.0).where(s["periodo"] < corte, 1.0)
    s["y"] = s["y"].astype(float) * f.to_numpy()
    return s


def alertas_observados(al: pd.DataFrame, serie: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Alertas detectados na série completada (T63): `valor_atual` volta ao observado em `serie` e o `detalhe`
    registra o valor completado usado na comparação (a `variacao_pct` continua a da série completada)."""
    if al.empty:
        return al
    mes = corte - pd.DateOffset(months=1)
    obs = serie[(serie["nivel"] == "cliente") & (serie["periodo"] == mes)].set_index("entidade_id")["y"]
    al = al.copy()
    completado = al["valor_atual"].to_numpy()
    al["valor_atual"] = al["entidade_id"].map(obs).fillna(0).astype(float).to_numpy()
    al["detalhe"] = [f"{d}; mês completado pela defasagem: {c:.0f}" if abs(c - v) > 1e-9 else d
                     for d, c, v in zip(al["detalhe"], completado, al["valor_atual"], strict=True)]
    return al


NIVEIS_SNAPSHOT = ("segmento", "cliente")


def snapshot(fc: pd.DataFrame) -> pd.DataFrame:
    """Previsão congelada (segmento e cliente) no formato de `src.backtest.snapshot` (id = 'nivel:entidade')."""
    f = fc[fc["prev_p50"].notna() & fc["nivel"].isin(NIVEIS_SNAPSHOT)]
    prev = pd.DataFrame({"id": f["nivel"] + ":" + f["entidade_id"], "periodo": f["periodo"], "yhat": f["prev_p50"],
                         "yhat_lo": f["prev_p10"], "yhat_hi": f["prev_p90"], "segmento": f["segmento"]})
    v = str(fc["versao_modelo"].iat[0])
    return montar_snapshot(prev, fc["data_corte"].iat[0], v.split("+")[0], v, v.split("+")[-1])


def gravar_snapshot(fc: pd.DataFrame, raiz: Path) -> Path:
    """Grava em <raiz>/corte=AAAA-MM-DD/snapshot.parquet (regravar o mesmo corte substitui)."""
    snap = snapshot(fc)
    pasta = Path(raiz) / f"corte={pd.Timestamp(snap['corte'].iat[0]):%Y-%m-%d}"
    pasta.mkdir(parents=True, exist_ok=True)
    snap.to_parquet(pasta / "snapshot.parquet", index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
    return pasta / "snapshot.parquet"


def erro_snapshots(raiz: Path, serie: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Erro das previsões congeladas em cortes anteriores contra o realizado de hoje (só meses já fechados):
    MAPE/WAPE/MAE/viés por corte × nível × horizonte. Vazio se não houver snapshot anterior."""
    snaps = [pd.read_parquet(a) for a in sorted(Path(raiz).glob("corte=*/snapshot.parquet"))]
    snaps = [s for s in snaps if len(s) and pd.Timestamp(s["corte"].iat[0]) < corte]
    if not snaps:
        return pd.DataFrame()
    snap = pd.concat(snaps, ignore_index=True)
    snap = snap[pd.to_datetime(snap["periodo"]) < corte].assign(nivel=lambda d: d["id"].str.split(":").str[0])
    real = serie[serie["nivel"].isin(NIVEIS_SNAPSHOT)]
    real = pd.DataFrame({"id": real["nivel"] + ":" + real["entidade_id"], "periodo": real["periodo"], "y": real["y"]})
    return erro_por(snap, real, ["corte", "nivel", "horizonte"])
