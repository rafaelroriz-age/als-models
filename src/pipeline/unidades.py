"""T159: cliente desaglutinado, unidade dentro do grupo (reunião de validação de 14/12/2026, docs_fabric/43 §2).

O relatório agrupa o cliente pela raiz do CNPJ (entidade da T14: `src.features.base.mapear_s360`). Uma entidade pode
ter várias **unidades** (cliente do S360, cada uma com nome próprio, ex.: "Fagundes Taboão da Serra" e "Fagundes
Itabirito"). Aqui cada unidade ganha amostras de 12 meses, dos 12 anteriores, último mês com coleta, laboratório
principal e a **previsão rateada** pela participação da unidade nos 12 meses da entidade (sem modelo novo: a soma das
unidades é a previsão da entidade). Alerta de unidade: queda de mais de 20% em 12 meses ou unidade parada (sem coleta
há `meses_parada` meses) dentro de uma entidade que continua coletando, o caso do "gerente novo que foi para o
concorrente" (Luis, 14/12). Rótulo na tela: "Unidade" (nunca "obra").

Funções puras em pandas; o notebook `als_61_unidades` faz as consultas no Fabric.
"""
from __future__ import annotations

import pandas as pd

LIMIAR_QUEDA = 0.20
MESES_PARADA = 3
COLUNAS_GOLD = ["data_corte", "entidade_id", "entidade_nome", "segmento", "unidade_id", "unidade_nome",
                "laboratorio_principal", "pais", "amostras_12m", "amostras_12m_anterior", "variacao_12m",
                "participacao", "prev_12m_p50_rateada", "ultimo_mes", "meses_sem_coleta", "n_unidades", "alerta"]


def _periodo(df: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(dict(year=df["ano"].astype(int), month=df["mes"].astype(int), day=1))


def unidades(amostras: pd.DataFrame, mapa: pd.DataFrame, clientes: pd.DataFrame, corte: pd.Timestamp,
             resumo: pd.DataFrame | None = None, laboratorios: pd.DataFrame | None = None,
             limiar_queda: float = LIMIAR_QUEDA, meses_parada: int = MESES_PARADA) -> pd.DataFrame:
    """Uma linha por unidade (cliente S360) com amostra nos 24 meses antes do `corte`.

    amostras: cliente_id, ano, mes, amostras (opcional laboratorio). mapa: cliente_id, entidade (de `mapear_s360`).
    clientes: cliente_id, nome_s360. resumo (opcional, `resumo_cliente`): cliente_id (= entidade), cliente_nome,
    segmento, pais, prev_12m_p50. laboratorios (opcional): id, nome.
    """
    corte = pd.Timestamp(corte)
    a = amostras.copy()
    a["periodo"] = _periodo(a)
    a = a[(a["periodo"] < corte) & (a["periodo"] >= corte - pd.DateOffset(months=24))]
    a["cliente_id"] = pd.to_numeric(a["cliente_id"]).astype("int64")
    m = mapa[["cliente_id", "entidade"]].assign(cliente_id=lambda x: pd.to_numeric(x["cliente_id"]).astype("int64"))
    a = a.merge(m, on="cliente_id", how="left")
    a["entidade"] = a["entidade"].fillna("s360:" + a["cliente_id"].astype(str))
    ini12 = corte - pd.DateOffset(months=12)
    a["r12"] = a["amostras"].where(a["periodo"] >= ini12, 0)
    a["r12a"] = a["amostras"].where(a["periodo"] < ini12, 0)
    u = (a.groupby(["entidade", "cliente_id"], as_index=False)
         .agg(amostras_12m=("r12", "sum"), amostras_12m_anterior=("r12a", "sum"), ultimo_mes=("periodo", "max")))
    if "laboratorio" in a:
        lab = (a[a["periodo"] >= ini12].groupby(["cliente_id", "laboratorio"])["amostras"].sum().reset_index()
               .sort_values(["cliente_id", "amostras", "laboratorio"], ascending=[True, False, True])
               .drop_duplicates("cliente_id").set_index("cliente_id")["laboratorio"])
        u["laboratorio_principal"] = u["cliente_id"].map(lab)
        if laboratorios is not None:
            nomes = laboratorios.assign(id=pd.to_numeric(laboratorios["id"])).set_index("id")["nome"]
            u["laboratorio_principal"] = pd.to_numeric(u["laboratorio_principal"]).map(nomes)
    else:
        u["laboratorio_principal"] = pd.NA
    nomes = clientes.assign(cliente_id=pd.to_numeric(clientes["cliente_id"]).astype("int64"))
    u = u.merge(nomes[["cliente_id", "nome_s360"]].drop_duplicates("cliente_id"), on="cliente_id", how="left")
    u = u.rename(columns={"entidade": "entidade_id", "cliente_id": "unidade_id", "nome_s360": "unidade_nome"})
    u["unidade_id"] = u["unidade_id"].astype(str)
    u["unidade_nome"] = u["unidade_nome"].fillna("unidade " + u["unidade_id"])
    tot = u.groupby("entidade_id")["amostras_12m"].transform("sum")
    u["participacao"] = (u["amostras_12m"] / tot).where(tot > 0)
    u["n_unidades"] = u.groupby("entidade_id")["unidade_id"].transform("size")
    u["variacao_12m"] = (u["amostras_12m"] / u["amostras_12m_anterior"] - 1).where(u["amostras_12m_anterior"] > 0)
    ult = corte - pd.DateOffset(months=1)
    u["meses_sem_coleta"] = ((ult.year - u["ultimo_mes"].dt.year) * 12 + ult.month - u["ultimo_mes"].dt.month)
    if resumo is not None:
        r = resumo.rename(columns={"cliente_id": "entidade_id", "cliente_nome": "entidade_nome"})
        cols = [c for c in ("entidade_id", "entidade_nome", "segmento", "pais", "prev_12m_p50") if c in r]
        u = u.merge(r[cols].drop_duplicates("entidade_id"), on="entidade_id", how="left")
    for c in ("entidade_nome", "segmento", "pais", "prev_12m_p50"):
        if c not in u:
            u[c] = pd.NA
    u["entidade_nome"] = u["entidade_nome"].fillna(u["unidade_nome"])
    u["prev_12m_p50_rateada"] = pd.to_numeric(u["prev_12m_p50"], errors="coerce") * u["participacao"]
    ativa = u.groupby("entidade_id")["meses_sem_coleta"].transform("min") < meses_parada
    parada = (u["meses_sem_coleta"] >= meses_parada) & ativa & (u["n_unidades"] > 1)
    queda = u["variacao_12m"] < -limiar_queda
    u["alerta"] = (parada.map({True: "unidade parada", False: ""}) + "")
    u.loc[~parada & queda, "alerta"] = "queda > 20%"
    u["data_corte"] = corte
    return u[COLUNAS_GOLD].sort_values(["entidade_id", "amostras_12m"], ascending=[True, False],
                                       ignore_index=True)


def resumo(u: pd.DataFrame) -> dict:
    """Quanto do volume está em entidades com mais de uma unidade e quantos alertas de unidade existem."""
    tot = float(u["amostras_12m"].sum())
    multi = u[u["n_unidades"] > 1]
    return {
        "data_corte": str(pd.Timestamp(u["data_corte"].iloc[0]).date()) if len(u) else None,
        "entidades": int(u["entidade_id"].nunique()),
        "unidades": int(len(u)),
        "entidades_multi_unidade": int(multi["entidade_id"].nunique()),
        "unidades_em_multi": int(len(multi)),
        "amostras_12m": tot,
        "pct_amostras_em_multi": round(float(multi["amostras_12m"].sum()) / tot, 4) if tot else None,
        "max_unidades_por_entidade": int(u["n_unidades"].max()) if len(u) else 0,
        "alertas": {k: int(v) for k, v in u.loc[u["alerta"] != "", "alerta"].value_counts().items()},
        "amostras_12m_anterior_em_unidades_paradas": float(
            u.loc[u["alerta"] == "unidade parada", "amostras_12m_anterior"].sum()),
    }
