"""Laboratório da amostra como dimensão (doc 20 §3; T52/T53/T54): mix por cliente a partir da `v_als_amostras_mes`.

Só dimensão (onde a amostra foi processada): nada de prazos nem TAT (D1). Nome, país, grupo e moeda do laboratório
entram depois da T52 (mapa da tabela `laboratorio`).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.features.base import mapa_zoho, mapear_s360


def mapa_entidade(clientes: pd.DataFrame, z: pd.DataFrame) -> pd.Series:
    """cliente_id do S360 → entidade cliente (ponte S360 → Zoho da T14)."""
    cli = clientes.assign(cliente_id=lambda x: pd.to_numeric(x["cliente_id"]).astype("int64"))
    return mapear_s360(cli, z).set_index("cliente_id")["entidade"]


def mix_laboratorio(amostras_mes: pd.DataFrame, clientes: pd.DataFrame, accounts: pd.DataFrame,
                    corte: pd.Timestamp, meses: int = 12) -> pd.DataFrame:
    """Amostras dos `meses` meses antes do corte por cliente (entidade) × laboratório, com a participação de cada
    laboratório no cliente e o laboratório principal (maior participação; empate → menor id).
    [cliente_id, laboratorio_id, amostras_12m, participacao, principal]. Amostra sem laboratório vira
    `sem_laboratorio`. Nome e país do laboratório entram na T52/T53 (mapa da tabela `laboratorio`)."""
    cols = ["cliente_id", "laboratorio_id", "amostras_12m", "participacao", "principal"]
    if "laboratorio" not in amostras_mes:
        return pd.DataFrame({c: pd.Series(dtype=t) for c, t in zip(cols, (object, object, float, float, bool))})
    a = amostras_mes.dropna(subset=["ano", "mes"]).copy()
    a["periodo"] = pd.to_datetime(dict(year=a["ano"].astype(int), month=a["mes"].astype(int), day=1))
    a = a[(a["periodo"] >= corte - pd.DateOffset(months=meses)) & (a["periodo"] < corte)]
    a["cliente_id"] = pd.to_numeric(a["cliente_id"]).astype("int64").map(mapa_entidade(clientes, mapa_zoho(accounts)))
    a = a.dropna(subset=["cliente_id"])
    lab = pd.to_numeric(a["laboratorio"], errors="coerce")
    a["laboratorio_id"] = np.where(lab.notna(), lab.fillna(0).astype("int64").astype(str), "sem_laboratorio")
    m = a.groupby(["cliente_id", "laboratorio_id"], as_index=False)["amostras"].sum()
    m = m.rename(columns={"amostras": "amostras_12m"})
    m["amostras_12m"] = m["amostras_12m"].astype(float)
    m["cliente_id"] = m["cliente_id"].astype(str)
    tot = m.groupby("cliente_id")["amostras_12m"].transform("sum")
    m["participacao"] = m["amostras_12m"] / tot.where(tot > 0)
    m = m.sort_values(["cliente_id", "amostras_12m", "laboratorio_id"], ascending=[True, False, True])
    m["principal"] = ~m.duplicated("cliente_id")
    return m[cols].reset_index(drop=True)
