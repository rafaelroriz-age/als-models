"""T151: clientes perdidos e em risco alto por segmento, a partir do `resumo_cliente` (mesmo número no técnico e no executivo).

Por cliente (`marcar`), na ordem:
- **sem primeiro envio** (37 R4, T145): comprou e nunca enviou amostra; é onboarding, não perda. Fica fora do churn;
- **pausa sazonal** (37 R3, T141): silêncio que o cliente já fez nos anos anteriores; fica fora do churn;
- **perdido**: classe `churn` (parado há mais de 6 meses) do resumo;
- **risco alto**: M4 com `prob_churn_3m` ≥ 0,5 (faixa `alto`), entre os que não foram perdidos nem ficaram fora.
Os dois rótulos de fora vêm da coluna `classe` (`sem_primeiro_envio`, `pausa_sazonal`, de `features.churn_janela`);
cliente que só existe no Protheus (sem amostra no S360) não está no `resumo_cliente`, logo nunca entra aqui.

Por segmento (`por_segmento`): clientes perdidos, em risco alto, amostras por ano perdidas (realizado dos 12 meses
anteriores aos últimos 12, dos clientes perdidos; sem ano anterior, 0) e % do segmento = essas amostras ÷ o realizado
dos 12 meses anteriores de todos os clientes do segmento. Pandas puro, roda igual local e no Fabric.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.serving import glossario

NENHUM, PERDIDO, RISCO_ALTO, SEM_PRIMEIRO_ENVIO, SAZONAL = "", "perdido", "risco_alto", "sem_primeiro_envio", "sazonal"
CLASSE_FORA = {"sem_primeiro_envio": SEM_PRIMEIRO_ENVIO, "pausa_sazonal": SAZONAL}
LIMIAR_RISCO_ALTO = 0.5
# ordem dos códigos no payload do executivo (índice = valor em `cli.ch`)
CODIGOS = (NENHUM, PERDIDO, RISCO_ALTO, SEM_PRIMEIRO_ENVIO, SAZONAL)

COL_RISCO = glossario.EM_RISCO_ALTO
COL_PERDIDAS = glossario.PERDIDAS_ANO
COL_PCT = glossario.PCT_SEGMENTO
COL_SEM_ENVIO = glossario.SEM_PRIMEIRO_ENVIO
COL_SAZONAL = glossario.PAUSA_SAZONAL
COLUNAS = (glossario.CLIENTES_PERDIDOS, COL_RISCO, COL_PERDIDAS, COL_PCT)
ROTULOS_JS = {k: glossario.ROTULOS_JS[k] for k in ("perdidos", "risco_alto", "perdidas_ano", "pct_seg", "sem_envio",
                                                    "sazonal")}


def _num(rc: pd.DataFrame, c: str) -> pd.Series:
    return pd.to_numeric(rc[c], errors="coerce").astype(float) if c in rc else pd.Series(np.nan, rc.index)


def marcar(rc: pd.DataFrame) -> pd.DataFrame:
    """`status` (um de CODIGOS) e `perdidas` (amostras por ano do cliente perdido) por linha de `rc`."""
    classe = rc["classe"].astype(str) if "classe" in rc else pd.Series("", rc.index)
    status = pd.Series(NENHUM, rc.index, dtype=object)
    risco = _num(rc, "prob_churn_3m") >= LIMIAR_RISCO_ALTO
    if "faixa_risco_churn" in rc:
        risco = risco | (rc["faixa_risco_churn"].astype(str) == "alto")
    status[risco] = RISCO_ALTO
    status[classe == "churn"] = PERDIDO                     # perdido vale mais que risco alto
    for k, v in CLASSE_FORA.items():                        # e o que está fora do churn vale mais que os dois
        status[classe == k] = v
    perdidas = _num(rc, "realizado_12m_anterior").fillna(0.0).clip(lower=0.0).where(status == PERDIDO, 0.0)
    return pd.DataFrame({"status": status, "perdidas": perdidas}, index=rc.index)


def por_segmento(rc: pd.DataFrame | None, col_segmento: str = "segmento") -> pd.DataFrame | None:
    """Uma linha por segmento (código cru; o rótulo é do `glossario.segmento`), ou None sem `classe` no resumo."""
    if rc is None or not len(rc) or "classe" not in rc or col_segmento not in rc:
        return None
    m = marcar(rc)
    seg = rc[col_segmento].astype(object).where(rc[col_segmento].notna(), "sem_segmento").astype(str)
    base = _num(rc, "realizado_12m_anterior").fillna(0.0).groupby(seg).sum()
    g = pd.DataFrame({
        glossario.CLIENTES_PERDIDOS: (m["status"] == PERDIDO).groupby(seg).sum().astype(int),
        COL_RISCO: (m["status"] == RISCO_ALTO).groupby(seg).sum().astype(int),
        COL_PERDIDAS: m["perdidas"].groupby(seg).sum(),
        COL_SEM_ENVIO: (m["status"] == SEM_PRIMEIRO_ENVIO).groupby(seg).sum().astype(int),
        COL_SAZONAL: (m["status"] == SAZONAL).groupby(seg).sum().astype(int)})
    g[COL_PCT] = (g[COL_PERDIDAS] / base.reindex(g.index).where(base > 0) * 100)
    g.index.name = "segmento"
    cols = [*COLUNAS, COL_SEM_ENVIO, COL_SAZONAL]
    return g[cols].sort_values([COL_PERDIDAS, glossario.CLIENTES_PERDIDOS], ascending=False).reset_index()
