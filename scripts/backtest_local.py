"""Backtest local do KPI 1 (consumo) sobre `data/base/base_cliente_mes.parquet` (T127).

Monta as séries de cliente (amostras) e de segmento (soma dos clientes), roda `backtest_fabric.rodar` por origem
móvel nos níveis segmento e cliente (o total é a soma dos segmentos de cada modelo) e grava em
`<ALS_PASTA_DADOS>/resultados/backtest_local_<corte>/` as tabelas de `avaliar` e `nivel_horizonte_modelo.csv`.

    ALS_PASTA_DADOS=<checkout>/data python scripts/backtest_local.py --corte 2026-10-01 --desde 2022-10-01
Rodar sozinho (máquina de 16 GB). `--sem-lgbm` / `--sem-theta` aliviam memória e tempo.
T132 (faixas até 12 meses): `--h 12 --modelos segmento=media_movel_12,cliente=lgbm --fixos segmento=media_movel_12,cliente=lgbm`
mede a cobertura h1–h12 do adotado; a saída vai para `backtest_local_<corte>_h12/` (o h6 fica intacto).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.backtest.comparacao import rotular_segmento  # noqa: E402
from src.pipeline import backtest_fabric as bf  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402


def series_locais(base: pd.DataFrame, desde: pd.Timestamp, corte: pd.Timestamp) -> dict[str, pd.DataFrame]:
    b = base[(base["periodo"] >= desde) & (base["periodo"] < corte)]
    b = b.assign(segmento=rotular_segmento(b["segmento"]))
    com = b.groupby("entidade")["amostras"].sum().loc[lambda s: s > 0].index   # cliente com amostra na janela
    seg_cli = b[b["entidade"].isin(com)].sort_values("periodo").groupby("entidade")["segmento"].last()
    cli = (b[b["entidade"].isin(com)].groupby(["entidade", "periodo"], as_index=False)["amostras"].sum()
           .rename(columns={"entidade": "id", "amostras": "y"}))
    cli["segmento"] = cli["id"].map(seg_cli)
    seg = cli.groupby(["segmento", "periodo"], as_index=False)["y"].sum().assign(id=lambda d: d["segmento"])
    return {"segmento": seg[["id", "periodo", "y", "segmento"]], "cliente": cli[["id", "periodo", "y", "segmento"]]}


def _pares(txt: str) -> dict[str, str]:
    return dict(p.split("=", 1) for p in txt.split(",") if "=" in p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corte", default="2026-10-01")
    ap.add_argument("--desde", default="2022-10-01")
    ap.add_argument("--origens", type=int, default=6)
    ap.add_argument("--h", type=int, default=6)
    ap.add_argument("--sem-lgbm", action="store_true")
    ap.add_argument("--sem-theta", action="store_true")
    ap.add_argument("--max-series-lgbm", type=int, default=bf.TREINO_MAX_SERIES_LGBM,
                    help="séries no treino do LightGBM (amostra estável); menor = menos memória")
    ap.add_argument("--lote", type=int, default=bf.LOTE_PREVISAO, help="séries por lote na previsão do LightGBM")
    ap.add_argument("--modelos", default="",
                    help="T132: só estes modelos, ex. segmento=media_movel_12,cliente=lgbm (o adotado de cada nível)")
    ap.add_argument("--fixos", default="",
                    help="T132: adotados fixos (nivel=modelo,...), sem refazer a escolha; ex. a do backtest h6")
    ap.add_argument("--sufixo", default="", help="T135: sufixo da pasta de saída (ex. _t135), para não sobrescrever a rodada anterior")
    ap.add_argument("--h-selecao", type=int, default=None,
                    help="T132: horizontes da escolha do modelo (G3); a calibração usa todos os h medidos")
    a = ap.parse_args()
    bf.TREINO_MAX_SERIES_LGBM, bf.LOTE_PREVISAO = a.max_series_lgbm, a.lote
    corte, desde = pd.Timestamp(a.corte), pd.Timestamp(a.desde)
    dados = pasta_dados(RAIZ)
    base = pd.read_parquet(dados / "base" / "base_cliente_mes.parquet",
                           columns=["entidade", "periodo", "amostras", "segmento"])
    series = series_locais(base, desde, corte)
    del base
    fora = {"lgbm"} if a.sem_lgbm else set()
    fora |= {"theta"} if a.sem_theta else set()
    mpn = {n: tuple(m for m in bf.MODELOS_POR_NIVEL[n] if m not in fora) for n in series}
    so = _pares(a.modelos)
    if so:
        mpn = {n: tuple(m for m in mpn[n] if m == so.get(n, m)) for n in series}
    origens = bf.origens_padrao(corte, a.origens, a.h)
    print({k: (v["id"].nunique(), len(v)) for k, v in series.items()}, "origens:", [o.date() for o in origens])
    t0 = time.perf_counter()
    saida = dados / "resultados" / (f"backtest_local_{corte:%Y%m}" + ("" if a.h == 6 else f"_h{a.h}") + a.sufixo)
    # uma previsão por nível × modelo (pasta do h6, nome com o h): se cair, a próxima rodada reaproveita
    ckpt = dados / "resultados" / f"backtest_local_{corte:%Y%m}" / "_ckpt"
    ckpt.mkdir(parents=True, exist_ok=True)
    partes = []
    for nivel, s in series.items():
        for nome in mpn[nivel]:
            # `_rot`: rótulo de segmento unificado (T135); checkpoints sem a marca têm as grafias antigas
            arq = ckpt / f"{nivel}_{nome}_o{a.origens}_h{a.h}_{desde:%Y%m}_rot.parquet"
            if arq.exists():
                p = pd.read_parquet(arq)
            else:
                p = bf.rodar({nivel: s}, origens, h=a.h, modelos_por_nivel={nivel: (nome,)})
                p = p[~p["modelo"].isin(bf.CANDIDATOS_VIES)]
                p.to_parquet(arq, index=False)
            partes.append(p)
    prev = pd.concat(partes, ignore_index=True)
    if "lgbm" in set(prev["modelo"]):            # mesmos derivados do lgbm que `rodar` acrescenta (T64)
        cli = prev[prev["nivel"] == "cliente"]
        prev = pd.concat([prev, bf.adicionar_candidatos_vies(cli)[lambda d: d["modelo"].isin(bf.CANDIDATOS_VIES)]],
                         ignore_index=True)
    res = bf.avaliar(prev, corte, h=a.h_selecao or a.h, versao="backtest_local", fixos=_pares(a.fixos) or None)
    bf.gravar(res, saida)
    cob = res["cobertura_calibrada"].rename(columns={"cobertura_calibrada": "medida_h1_h" + str(a.h)})
    if a.h_selecao and a.h > a.h_selecao:   # T132: calibrar só até h_selecao e estender, como o backtest do Fabric
        _, ext = bf.calibrar(prev, res["vencedores"], h_cal=a.h_selecao)
        cob = cob.merge(ext.rename(columns={"cobertura_calibrada": f"estendida_de_h1_h{a.h_selecao}"}),
                        on=["nivel", "horizonte"], how="outer")
    cob.to_csv(saida / "cobertura_por_horizonte.csv", index=False)
    print(cob.round(3).to_string(index=False))
    t = bf.tabela_nivel_horizonte(res)
    t.to_csv(saida / "nivel_horizonte_modelo.csv", index=False)
    print(res["vencedores"].to_string(index=False))
    print(res["vencedor_total"].to_string(index=False))
    piv = t.pivot_table(index=["nivel", "modelo"], columns="horizonte", values="wape", sort=False) * 100
    print(piv.round(1).to_string())
    print(f"gravado em {saida}; {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
