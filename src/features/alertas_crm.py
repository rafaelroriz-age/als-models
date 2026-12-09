"""Alertas por exceção para CRM/S360 (T144, 37 R5/R6). Pandas puro, sem Fabric.

Três tipos, todos por **entidade** (cliente) e só quando passam do limite (exceção, não lista completa):

- ``queda``: amostras dos últimos ``janela`` meses contra os mesmos meses do ano anterior (compara com a mesma
  estação, então a entressafra não vira queda) caem mais que ``queda_min``, com volume mínimo no ano anterior.
  Cliente em pausa sazonal (T141) ou sem amostra no ano anterior não gera queda.
- ``compartimento``: equipamento com corte parcial (0 < coletado < cadastrado, T143/R1) em quantidade acima do
  mínimo; o alerta traz os compartimentos que deixaram de ser coletados. Equipamento parado por inteiro é churn de
  equipamento, fica no churn, não aqui.
- ``recuperacao``: entidade que tinha alerta de queda no corte anterior e voltou ao patamar (razão >= ``recupera_em``).

Prioridade = tamanho do desvio × volume do ano anterior; sai no máximo ``teto`` alertas por rodada (R5: ~1.400
CNPJs ativos, atendimento manual inviável). O destino é o CRM, na abertura da conta (campo ``mensagem``, uma frase
curta). O ROI (R6) é **estimativa por benchmark**, sempre rotulado, até haver dado de falha e intervenção.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

TIPOS = ("queda", "compartimento", "recuperacao")
COLUNAS = ["entidade", "tipo", "prioridade", "valor", "referencia", "mensagem", "rotulo"]
ROTULO_ROI = "ESTIMATIVA (benchmark, sem dado de falha/intervenção)"


@dataclass(frozen=True)
class ParametrosAlerta:
    janela: int = 3               # meses recentes comparados com o mesmo período do ano anterior
    queda_min: float = 0.30       # queda mínima (30%) para alertar
    volume_min: float = 12.0      # amostras mínimas no mesmo período do ano anterior
    recupera_em: float = 0.90     # razão que encerra a queda
    parcial_min: int = 3          # equipamentos com corte parcial para alertar compartimento
    teto: int = 70                # ~5% de 1.400 CNPJs ativos por rodada
    # ROI (R6): médias de referência da reunião, não medidas
    custo_reparo: float = 30_000.0
    custo_analise: float = 50.0
    prob_evitar: float = 0.02     # fração das falhas em compartimento não monitorado que a coleta evitaria (hipótese)


def _soma(mensal: pd.DataFrame, ini: pd.Timestamp, fim: pd.Timestamp) -> pd.Series:
    m = mensal[(mensal["mes"] >= ini) & (mensal["mes"] < fim)]
    return m.groupby("entidade")["amostras"].sum()


def razao_janela(mensal: pd.DataFrame, corte, p: ParametrosAlerta = ParametrosAlerta()) -> pd.DataFrame:
    """Por entidade: amostras dos ``janela`` meses antes do corte, as do mesmo período um ano antes e a razão."""
    corte = pd.Timestamp(corte)
    atual = _soma(mensal, corte - pd.DateOffset(months=p.janela), corte)
    ant = _soma(mensal, corte - pd.DateOffset(months=12 + p.janela), corte - pd.DateOffset(months=12))
    d = pd.DataFrame({"atual": atual, "anterior": ant}).fillna(0.0)
    d["razao"] = np.where(d["anterior"] > 0, d["atual"] / d["anterior"].where(d["anterior"] > 0, 1.0), np.nan)
    return d


def alertas_queda(mensal: pd.DataFrame, corte, pausa: pd.Series | None = None,
                  p: ParametrosAlerta = ParametrosAlerta()) -> pd.DataFrame:
    d = razao_janela(mensal, corte, p)
    ok = (d["anterior"] >= p.volume_min) & (d["razao"] <= 1 - p.queda_min)
    if pausa is not None:
        ok &= ~d.index.map(lambda e: bool(pausa.get(e, False))).to_numpy()
    d = d[ok]
    out = pd.DataFrame({"entidade": d.index, "tipo": "queda", "valor": 1 - d["razao"].to_numpy(),
                        "prioridade": (1 - d["razao"]).to_numpy() * d["anterior"].to_numpy(),
                        "referencia": d["anterior"].to_numpy()})
    out["mensagem"] = [f"Amostras {p.janela}m: {a:.0f} contra {r:.0f} no mesmo período do ano anterior ({v:.0%} de queda)."
                       for a, r, v in zip(d["atual"], d["anterior"], out["valor"])]
    return out


def alertas_compartimento(eq: pd.DataFrame, p: ParametrosAlerta = ParametrosAlerta()) -> pd.DataFrame:
    """``eq``: colunas de ``aderencia.COLUNAS_EQ`` (equipamento_id, entidade, familia, cadastrados, coletados)."""
    parcial = eq[(eq["coletados"] > 0) & (eq["coletados"] < eq["cadastrados"])].copy()
    parcial["faltam"] = parcial["cadastrados"] - parcial["coletados"]
    g = parcial.groupby("entidade").agg(equipamentos=("equipamento_id", "nunique"), faltam=("faltam", "sum"))
    g = g[g["equipamentos"] >= p.parcial_min]
    out = pd.DataFrame({"entidade": g.index, "tipo": "compartimento", "valor": g["faltam"].to_numpy(),
                        "prioridade": g["faltam"].to_numpy(), "referencia": g["equipamentos"].to_numpy()})
    out["mensagem"] = [f"{e} equipamentos com compartimento sem coleta ({f:.0f} compartimentos)."
                       for e, f in zip(g["equipamentos"], g["faltam"])]
    return out


def alertas_recuperacao(mensal: pd.DataFrame, corte, corte_anterior, p: ParametrosAlerta = ParametrosAlerta()) -> pd.DataFrame:
    antes = alertas_queda(mensal, corte_anterior, p=p)["entidade"]
    d = razao_janela(mensal, corte, p).reindex(antes)
    d = d[d["razao"] >= p.recupera_em]
    out = pd.DataFrame({"entidade": d.index, "tipo": "recuperacao", "valor": d["razao"].to_numpy(),
                        "prioridade": 0.0, "referencia": d["anterior"].to_numpy()})
    out["mensagem"] = [f"Voltou ao patamar do ano anterior ({v:.0%})." for v in out["valor"]]
    return out


def gerar(mensal: pd.DataFrame, eq: pd.DataFrame | None, corte, corte_anterior=None, pausa: pd.Series | None = None,
          p: ParametrosAlerta = ParametrosAlerta()) -> pd.DataFrame:
    """Lista final: queda + compartimento limitadas a ``teto`` por prioridade; recuperação não conta no teto."""
    partes = [alertas_queda(mensal, corte, pausa, p)]
    if eq is not None:
        partes.append(alertas_compartimento(eq, p))
    # prioridade comparável entre tipos: posição no próprio tipo (percentil), assim volume e compartimentos não se misturam
    ativos = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=COLUNAS)
    if len(ativos):
        ativos["prioridade"] = ativos.groupby("tipo")["prioridade"].rank(pct=True, method="first")
        ativos = ativos.sort_values(["prioridade", "entidade"], ascending=[False, True]).head(p.teto)
    rec = alertas_recuperacao(mensal, corte, corte_anterior, p) if corte_anterior is not None else pd.DataFrame()
    out = pd.concat([ativos, rec], ignore_index=True)
    for c in COLUNAS:
        if c not in out:
            out[c] = ""
    out["rotulo"] = "alerta"
    return out[COLUNAS].reset_index(drop=True)


def roi_estimado(n_alertas_compartimento: int, p: ParametrosAlerta = ParametrosAlerta()) -> dict:
    """ROI por benchmark (R6): evita-se ``prob_evitar`` dos reparos de ``custo_reparo``; custa ``custo_analise`` por
    alerta atendido. Premissas expostas; **estimativa**, para gerente/diretoria."""
    n = max(int(n_alertas_compartimento), 0)
    ganho = n * p.prob_evitar * p.custo_reparo
    custo = n * p.custo_analise
    return {"rotulo": ROTULO_ROI, "alertas": n, "ganho_estimado": ganho, "custo": custo,
            "roi": (ganho - custo) / custo if custo else float("nan"),
            "premissas": {"custo_reparo": p.custo_reparo, "custo_analise": p.custo_analise, "prob_evitar": p.prob_evitar}}
