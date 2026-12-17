"""T163: KPIs para validar o resultado entregue (reunião de 14/12/2026, Icaro e Luis; docs_fabric/43 §6).

Poucos números "de bater o olho", cada um com fórmula, fonte e meta, gravados um por corte (Gold `als_fc_kpis_resultado`)
para comparar antes (linha de base = corte 01/12/2026) e depois. Ganho e perda ficam separados, como pedido no follow-up
de 17/12:

| kpi | o que é | fonte |
|---|---|---|
| `acerto_previsao_segmento` | 1 − erro médio (WAPE) da previsão por segmento, 1 mês à frente, no teste no passado | backtest_metricas |
| `segmentos_erro_ate_20pct` | parcela dos segmentos (com volume) com erro ≤ 20% | backtest_metricas |
| `pct_potencial_atingido` | amostras de 12 meses ÷ potencial de 12 meses (todos os clientes) | pct_achieved |
| `aderencia_ativos` | compartimentos coletados ÷ compartimentos de equipamentos que já coletaram (sem os nunca coletados) | churn_progressivo |
| `equipamentos_em_perda` | equipamentos parados + com compartimento cortado, de clientes que seguem enviando (perda recuperável) | churn_progressivo |
| `clientes_parados` | clientes sem nenhum equipamento ativo (perda) | churn_progressivo |
| `maquinas_a_reativar` | máquinas que mandaram 1–2 amostras e pararam (oportunidade) | maquinas_reativar |
| `amostras_ano_reativar` | amostras por ano dessas máquinas, pela frequência da família (estimativa) | maquinas_reativar |
| `unidades_paradas` | unidades paradas dentro de clientes que seguem coletando | unidades |
| `maquinas_reativadas` | máquinas a reativar no corte anterior que voltaram a coletar (recuperação; vazio na linha de base) | maquinas_reativar × anterior |

A meta de aderência de 85% vem do Luis (14/12: "85–90% de compartimentos operando"); as outras metas ficam vazias até o
grupo decidir.
"""
from __future__ import annotations

import pandas as pd

COLUNAS_GOLD = ["data_corte", "kpi", "rotulo", "valor", "unidade", "meta", "sentido", "fonte"]
MODELO_SEGMENTO = "media_movel_12"   # régua adotada no segmento (T135)
VOLUME_MIN_SEGMENTO = 1000.0         # amostras em 12 meses para o segmento entrar no "% com erro ≤ 20%"

_ROTULOS = {
    "acerto_previsao_segmento": ("Acerto da previsão por segmento (1 mês à frente)", "%", None, "maior"),
    "segmentos_erro_ate_20pct": ("Segmentos com erro de até 20%", "%", None, "maior"),
    "pct_potencial_atingido": ("Potencial atingido (12 meses)", "%", None, "maior"),
    "aderencia_ativos": ("Aderência: compartimentos coletados dos equipamentos ativos", "%", 0.85, "maior"),
    "equipamentos_em_perda": ("Equipamentos parados ou com compartimento cortado", "equipamentos", None, "menor"),
    "clientes_parados": ("Clientes parados", "clientes", None, "menor"),
    "maquinas_a_reativar": ("Máquinas a reativar", "máquinas", None, "menor"),
    "amostras_ano_reativar": ("Amostras por ano em máquinas a reativar (estimativa)", "amostras/ano", None, "menor"),
    "unidades_paradas": ("Unidades paradas em clientes ativos", "unidades", None, "menor"),
    "maquinas_reativadas": ("Máquinas reativadas desde o corte anterior", "máquinas", None, "maior"),
}


def _linha(kpi: str, valor, fonte: str, corte) -> dict:
    rot, unid, meta, sentido = _ROTULOS[kpi]
    v = None if valor is None or pd.isna(valor) else float(valor)
    return {"data_corte": pd.Timestamp(corte), "kpi": kpi, "rotulo": rot, "valor": v, "unidade": unid,
            "meta": meta, "sentido": sentido, "fonte": fonte}


def calcular(corte, backtest: pd.DataFrame | None = None, pct_achieved: pd.DataFrame | None = None,
             churn_progressivo: pd.DataFrame | None = None, maquinas: pd.DataFrame | None = None,
             unidades: pd.DataFrame | None = None, maquinas_anterior: pd.DataFrame | None = None,
             equipamentos_atuais: pd.DataFrame | None = None) -> pd.DataFrame:
    """Uma linha por KPI. Entrada ausente deixa o valor vazio (não quebra). `maquinas_anterior`: tabela de máquinas a
    reativar do corte anterior; `equipamentos_atuais`: equipamento_id, ultima_coleta (para saber quem voltou)."""
    out = []
    if backtest is not None and len(backtest):
        b = backtest[(backtest["nivel"] == "segmento") & (backtest["modelo"] == MODELO_SEGMENTO)
                     & (backtest["horizonte"] == 1)]
        seg = b[b["segmento"] != "todos"]
        tot = b[b["segmento"] == "todos"]
        out.append(_linha("acerto_previsao_segmento", 1 - tot["wape"].mean() if len(tot) else None,
                          "backtest_metricas", corte))
        if pct_achieved is not None and len(pct_achieved):
            vol = pct_achieved[pct_achieved["nivel"] == "segmento"].set_index("entidade_id")["realizado_12m"]
            seg = seg[seg["segmento"].map(vol).fillna(0) >= VOLUME_MIN_SEGMENTO]
        out.append(_linha("segmentos_erro_ate_20pct", (seg["wape"] <= 0.20).mean() if len(seg) else None,
                          "backtest_metricas", corte))
    else:
        out += [_linha(k, None, "backtest_metricas", corte) for k in ("acerto_previsao_segmento",
                                                                       "segmentos_erro_ate_20pct")]
    if pct_achieved is not None and len(pct_achieved):
        c = pct_achieved[pct_achieved["nivel"] == "cliente"]
        pot = c["potencial_12m"].sum()
        out.append(_linha("pct_potencial_atingido", c["realizado_12m"].sum() / pot if pot else None, "pct_achieved",
                          corte))
    else:
        out.append(_linha("pct_potencial_atingido", None, "pct_achieved", corte))
    if churn_progressivo is not None and len(churn_progressivo):
        t = churn_progressivo[churn_progressivo["nivel"] == "total"].iloc[0]
        base = t["compartimentos_cadastrados"] - t["compartimentos_nunca_coletados"]
        out.append(_linha("aderencia_ativos", t["compartimentos_coletados"] / base if base > 0 else None,
                          "churn_progressivo", corte))
        out.append(_linha("equipamentos_em_perda", t["equipamentos_parados"] + t["equipamentos_corte_compartimento"],
                          "churn_progressivo", corte))
        out.append(_linha("clientes_parados", t["clientes_parados"], "churn_progressivo", corte))
    else:
        out += [_linha(k, None, "churn_progressivo", corte) for k in ("aderencia_ativos", "equipamentos_em_perda",
                                                                       "clientes_parados")]
    m = maquinas if maquinas is not None else pd.DataFrame()
    out.append(_linha("maquinas_a_reativar", len(m) if maquinas is not None else None, "maquinas_reativar", corte))
    out.append(_linha("amostras_ano_reativar", m["amostras_ano_estimadas"].sum() if len(m) else
                      (0 if maquinas is not None else None), "maquinas_reativar", corte))
    out.append(_linha("unidades_paradas", (unidades["alerta"] == "unidade parada").sum() if unidades is not None
                      else None, "unidades", corte))
    volta = None
    if maquinas_anterior is not None and equipamentos_atuais is not None and len(maquinas_anterior):
        ant = maquinas_anterior[["equipamento_id", "ultima_coleta"]].astype({"equipamento_id": str})
        atu = equipamentos_atuais[["equipamento_id", "ultima_coleta"]].astype({"equipamento_id": str})
        j = ant.merge(atu, on="equipamento_id", suffixes=("_ant", "_atu"))
        volta = int((pd.to_datetime(j["ultima_coleta_atu"]) > pd.to_datetime(j["ultima_coleta_ant"])).sum())
    out.append(_linha("maquinas_reativadas", volta, "maquinas_reativar", corte))
    return pd.DataFrame(out, columns=COLUNAS_GOLD)


def texto(k: pd.DataFrame) -> str:
    """Bloco curto em português para o relatório e para a mensagem ao grupo."""
    linhas = []
    for r in k.itertuples(index=False):
        if r.valor is None or pd.isna(r.valor):
            v = "sem dado ainda"
        elif r.unidade == "%":
            v = f"{r.valor:.1%}".replace(".", ",")
        else:
            v = f"{r.valor:,.0f}".replace(",", ".")
        meta = f" (meta {r.meta:.0%})" if r.meta is not None and not pd.isna(r.meta) else ""
        linhas.append(f"- {r.rotulo}: {v}{meta}")
    return "\n".join(linhas)
