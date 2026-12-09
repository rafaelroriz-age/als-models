"""T50: antes e depois do segmento final (`segmento.segmento_final`) na base local (data/, fora do git).

Mede, com o corte de 01/10/2026 e 12 meses (o mesmo da T48):
  1. % das amostras em `sem_segmento` e de onde vem o segmento (`resumo_origem`);
  2. WAPE por segmento no backtest local (6 origens, h1–h6, desde 2022-10, igual a `scripts/backtest_local.py`):
     nível segmento com o modelo adotado (média dos últimos 12 meses), refeito com os rótulos novos; nível cliente
     com o LightGBM adotado: "antes" = checkpoint do backtest local, "depois (reagrupado)" = as mesmas previsões
     agrupadas pelo rótulo novo e, com `--lgbm`, "depois (retreinado)" = LightGBM treinado com o rótulo novo;
  3. % Achieved (realizado 12m ÷ potencial anual) por segmento, com `dev.potencial` sobre a frota ativa.

"Depois" só troca o rótulo de quem era `sem_segmento` no backtest (efeito isolado da T50). Localmente só há Zoho e a
planilha Customer Status: S360, grupo e frota (família) não estão em data/ e ficam para a rodada no Fabric.
Grava só agregados em `data/segmento/t50_medida.json` (e `t50_wape_segmento.csv`, `t50_achieved_segmento.csv`).

    ALS_PASTA_DADOS=<checkout>/data python scripts/medir_segmento_t50.py [--lgbm]
Rodar sozinho (máquina de 16 GB); `--lote` reduz a memória da previsão do LightGBM.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.backtest.comparacao import SEM_SEGMENTO  # noqa: E402
from src.pipeline import backtest_fabric as bf  # noqa: E402
from src.pipeline import dev  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.pipeline.segmento import (entidade_customer_status, lista_valida, resumo_origem,  # noqa: E402
                                   segmento_atual, segmento_final)


def _wape(prev: pd.DataFrame, por: str = "segmento") -> pd.DataFrame:
    g = prev.assign(ae=(prev["yhat"] - prev["y"]).abs()).groupby(por).agg(ae=("ae", "sum"), y=("y", "sum"),
                                                                         ids=("id", "nunique"))
    return pd.DataFrame({"wape": g["ae"] / g["y"].where(g["y"] > 0), "series": g["ids"], "y": g["y"]})


def _wape_total(prev: pd.DataFrame) -> float:
    return float((prev["yhat"] - prev["y"]).abs().sum() / prev["y"].sum())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corte", default="2026-10-01")
    ap.add_argument("--desde", default="2022-10-01")
    ap.add_argument("--lgbm", action="store_true", help="retreina o LightGBM do nível cliente com o rótulo novo")
    ap.add_argument("--lote", type=int, default=bf.LOTE_PREVISAO)
    a = ap.parse_args()
    bf.LOTE_PREVISAO = a.lote
    corte, desde = pd.Timestamp(a.corte), pd.Timestamp(a.desde)
    d = pasta_dados(RAIZ)
    saida = d / "segmento"
    saida.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    accounts = pd.read_parquet(d / "base/bruto/zoho.parquet")
    clientes = pd.read_parquet(d / "base/bruto/clientes.parquet")
    mapa = pd.read_parquet(d / "base/mapa_s360.parquet")
    cs = pd.read_parquet(d / "planilhas/customer_status.parquet")
    base = pd.read_parquet(d / "base/base_cliente_mes.parquet", columns=["entidade", "periodo", "amostras", "segmento"])
    base["entidade"] = base["entidade"].astype(str)

    # ------------------------------------------------ 1. % sem_segmento e origem (12 meses até o corte)
    w = base[(base["periodo"] >= corte - pd.DateOffset(months=12)) & (base["periodo"] < corte)]
    vol = w.groupby("entidade")["amostras"].sum()
    vol = vol[vol > 0]
    ents = pd.Series(vol.index)
    lista = lista_valida(cs["Segment"])
    cs_ent = entidade_customer_status(cs, clientes, mapa)
    fontes = pd.DataFrame({"entidade": cs_ent.to_numpy(), "origem": "planilha", "segmento": cs["Segment"].to_numpy()})
    fontes = fontes.dropna(subset=["entidade"])
    antes_zoho = segmento_atual(accounts).reindex(ents).fillna(SEM_SEGMENTO)
    fin = segmento_final(ents, accounts, fontes, lista=lista)
    so_zoho = segmento_final(ents, accounts, lista=lista)
    tot = float(vol.sum())
    pct_antes = float(vol[antes_zoho.eq(SEM_SEGMENTO).to_numpy()].sum() / tot)
    r_fin = resumo_origem(fin, vol)
    r_zoho = resumo_origem(so_zoho, vol)
    print(f"clientes com consumo 12m: {len(vol)}; amostras {tot:,.0f}")
    print(f"sem_segmento antes (pipeline): {pct_antes:.1%}")
    print("só Zoho (traço = vazio):\n", r_zoho.round(4).to_string(index=False))
    print("Zoho + planilha:\n", r_fin.round(4).to_string(index=False))

    # ------------------------------------------------ rótulos do backtest: antes (base) e depois (só os sem_segmento)
    b = base[(base["periodo"] >= desde) & (base["periodo"] < corte)]
    com = b.groupby("entidade")["amostras"].sum().loc[lambda s: s > 0].index
    rot_antes = bf.rotulos_unificados(b[b["entidade"].isin(com)].sort_values("periodo")
                                      .groupby("entidade")["segmento"].last())
    novo = bf.rotulos_unificados(segmento_final(pd.Series(rot_antes.index), accounts, fontes, lista=lista)
                                 .set_index("entidade")["segmento"])
    rot_depois = rot_antes.where(rot_antes.ne(SEM_SEGMENTO), novo.reindex(rot_antes.index))
    mudou = rot_antes.ne(rot_depois)
    print(f"backtest: {len(rot_antes)} clientes; {int(mudou.sum())} saem de sem_segmento")

    cli = (b[b["entidade"].isin(com)].groupby(["entidade", "periodo"], as_index=False)["amostras"].sum()
           .rename(columns={"entidade": "id", "amostras": "y"}))
    origens = bf.origens_padrao(corte, 6, 6)

    def series_seg(rot: pd.Series) -> pd.DataFrame:
        c = cli.assign(segmento=cli["id"].map(rot))
        return c.groupby(["segmento", "periodo"], as_index=False)["y"].sum().assign(id=lambda x: x["segmento"])[
            ["id", "periodo", "y", "segmento"]]

    # ------------------------------------------------ 2a. WAPE nível segmento (adotado: media_movel_12)
    seg_prev = {}
    for k, rot in (("antes", rot_antes), ("depois", rot_depois)):
        seg_prev[k] = bf.rodar({"segmento": series_seg(rot)}, origens, h=6,
                               modelos_por_nivel={"segmento": ("media_movel_12",)}, log=lambda *_: None)
    wseg = _wape(seg_prev["antes"]).add_suffix("_antes").join(_wape(seg_prev["depois"]).add_suffix("_depois"),
                                                               how="outer")

    # ------------------------------------------------ 2b. WAPE nível cliente (adotado: lgbm)
    ck = d / "resultados" / "backtest_local_202610" / "_ckpt" / f"cliente_lgbm_o6_h6_{desde:%Y%m}.parquet"
    cli_res = {}
    if ck.exists():
        p0 = pd.read_parquet(ck, columns=["id", "periodo", "origem", "horizonte", "y", "yhat", "modelo"])
        p0 = p0[p0["modelo"] == "lgbm"]
        p0["id"] = p0["id"].astype(str)
        cli_res["antes"] = _wape(p0.assign(segmento=p0["id"].map(rot_antes).fillna(SEM_SEGMENTO)))
        cli_res["depois_reagrupado"] = _wape(p0.assign(segmento=p0["id"].map(rot_depois).fillna(SEM_SEGMENTO)))
        cli_res["total_antes"] = _wape_total(p0)
    if a.lgbm:
        arq = saida / f"t50_cliente_lgbm_depois_o6_h6_{desde:%Y%m}.parquet"
        if arq.exists():
            p1 = pd.read_parquet(arq)
        else:
            s1 = cli.assign(segmento=cli["id"].map(rot_depois))
            p1 = bf.rodar({"cliente": s1}, origens, h=6, modelos_por_nivel={"cliente": ("lgbm",)})
            p1 = p1[p1["modelo"] == "lgbm"]
            p1.to_parquet(arq, index=False)
        p1["id"] = p1["id"].astype(str)
        cli_res["depois_retreinado"] = _wape(p1.assign(segmento=p1["id"].map(rot_depois).fillna(SEM_SEGMENTO)))
        cli_res["total_depois"] = _wape_total(p1)
    tabs = [wseg]
    for k in ("antes", "depois_reagrupado", "depois_retreinado"):
        if k in cli_res:
            tabs.append(cli_res[k][["wape", "series"]].add_prefix(f"cli_{k}_"))
    wape = pd.concat(tabs, axis=1).sort_values("y_antes", ascending=False)
    wape.rename_axis("segmento").reset_index().to_csv(saida / "t50_wape_segmento.csv", index=False)
    print(wape.round(3).to_string())

    # ------------------------------------------------ 3. % Achieved por segmento (dev.potencial, frota ativa)
    eq = pd.read_parquet(d / "base/base_equipamento_mes.parquet", columns=["equipamento_id", "periodo", "amostras",
                                                                           "entidade"])
    eq = eq[(eq["periodo"] >= corte - pd.DateOffset(months=12)) & (eq["periodo"] < corte) & (eq["amostras"] > 0)]
    eq = pd.DataFrame({"nivel": "equipamento", "entidade_id": eq["equipamento_id"].astype("int64").astype(str),
                       "cliente_id": eq["entidade"].astype(str), "periodo": eq["periodo"],
                       "y": eq["amostras"].astype(float)})
    ach = {}
    for k, rot in (("antes", rot_antes), ("depois", rot_depois)):
        cl = pd.DataFrame({"nivel": "cliente", "entidade_id": rot.index.astype(str), "cliente_id": rot.index.astype(str),
                           "segmento": rot.to_numpy(), "periodo": corte - pd.DateOffset(months=1), "y": 0.0})
        serie = pd.concat([cl, eq.assign(segmento=eq["cliente_id"].map(rot).fillna(SEM_SEGMENTO))], ignore_index=True)
        pot = dev.potencial(serie, corte, n_boot=5)
        ps = pot[pot["nivel"] == "segmento"].set_index("entidade_id")["potencial_12m"]
        real = w.assign(segmento=w["entidade"].map(rot).fillna(SEM_SEGMENTO)).groupby("segmento")["amostras"].sum()
        ach[k] = pd.DataFrame({"realizado_12m": real, "potencial_12m": ps})
        ach[k]["pct_achieved"] = ach[k]["realizado_12m"] / ach[k]["potencial_12m"].where(ach[k]["potencial_12m"] > 0)
    achv = ach["antes"].add_suffix("_antes").join(ach["depois"].add_suffix("_depois"), how="outer")
    achv = achv.sort_values("realizado_12m_antes", ascending=False)
    achv.rename_axis("segmento").reset_index().to_csv(saida / "t50_achieved_segmento.csv", index=False)
    print(achv.round(3).to_string())

    res = {"corte": str(corte.date()), "clientes_12m": int(len(vol)), "amostras_12m": tot,
           "pct_sem_segmento_antes": pct_antes,
           "origem_so_zoho": r_zoho.to_dict(orient="records"), "origem_zoho_planilha": r_fin.to_dict(orient="records"),
           "backtest_clientes": int(len(rot_antes)), "backtest_saem_de_sem_segmento": int(mudou.sum()),
           "wape_segmento_total_antes": _wape_total(seg_prev["antes"]),
           "wape_segmento_total_depois": _wape_total(seg_prev["depois"]),
           "wape_cliente_total_antes": cli_res.get("total_antes"),
           "wape_cliente_total_depois_retreinado": cli_res.get("total_depois"),
           "achieved_total_antes": float(ach["antes"]["realizado_12m"].sum() / ach["antes"]["potencial_12m"].sum()),
           "achieved_total_depois": float(ach["depois"]["realizado_12m"].sum() / ach["depois"]["potencial_12m"].sum()),
           "segundos": round(time.perf_counter() - t0)}
    (saida / "t50_medida.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float),
                                           encoding="utf-8")
    print({k: v for k, v in res.items() if not k.startswith("origem")})


if __name__ == "__main__":
    main()
