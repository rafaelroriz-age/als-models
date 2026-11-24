"""T78 (E5, degrau 1 do sob demanda, doc 25 §3): grade de cenários "e se" pré-calculada (`als_fc_cenarios`).

Para o total e cada segmento, por horizonte (3, 6 e 12 meses) e variação de frota ativa ou de coletas por
equipamento (±10%, ±20%), o consumo do cenário = p50 previsto × (1 + variação). A frota e as coletas entram de forma
multiplicativa no consumo (amostras = equipamentos ativos × coletas por equipamento), então os dois tipos têm o mesmo
efeito no volume e diferem no que o comercial precisa fazer; o tipo fica na linha para o agente explicar.
Faturamento (M3): Δ amostras × R$ por amostra do segmento (`receita_por_amostra`, saída do als_kpi_vendas, T58);
sem essa taxa o efeito em R$ fica vazio. Hipótese de 1ª ordem: não modela elasticidade nem mix de clientes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HORIZONTES = (3, 6, 12)
VARIACOES = (-0.20, -0.10, 0.10, 0.20)
TIPOS = ("frota", "coletas")
_TXT = {"frota": "equipamentos ativos", "coletas": "coletas por equipamento"}


def _rotulo(v: float) -> str:
    return f"{'+' if v > 0 else ''}{round(100 * v):d}%"


def _n(v: float, sinal: bool = False) -> str:
    return (f"{v:+,.0f}" if sinal else f"{v:,.0f}").replace(",", ".")


def gerar(fc: pd.DataFrame, corte: pd.Timestamp, receita_por_amostra: pd.DataFrame | None = None,
          horizontes=HORIZONTES, variacoes=VARIACOES) -> pd.DataFrame:
    """`fc` = forecast_consumo (nível segmento); `receita_por_amostra` opcional [segmento, receita_por_amostra]
    (linha `total` vale para o total e para segmento sem taxa própria)."""
    from src.serving.contrato import CONTRATOS
    cols = CONTRATOS["cenarios"].nomes()
    corte = pd.Timestamp(corte)
    seg = fc[(fc["nivel"] == "segmento") & (fc["granularidade"] == "mes")].copy()
    seg["periodo"] = pd.to_datetime(seg["periodo"])
    fut = seg[(seg["periodo"] >= corte) & seg["prev_p50"].notna()]
    if fut.empty:
        return pd.DataFrame(columns=cols)
    taxa = {}
    if receita_por_amostra is not None and len(receita_por_amostra):
        taxa = receita_por_amostra.set_index("segmento")["receita_por_amostra"].astype(float).to_dict()
    linhas = []
    for h in horizontes:
        jan = fut[fut["periodo"] < corte + pd.DateOffset(months=h)]
        if jan["periodo"].nunique() < h:
            continue
        base = jan.groupby("entidade_id")["prev_p50"].sum()
        base["total"] = base.sum()
        for s, b in base.items():
            nivel = "total" if s == "total" else "segmento"
            r = taxa.get(s, taxa.get("total", np.nan))
            for tipo in TIPOS:
                for v in variacoes:
                    novo = b * (1 + v)
                    d = novo - b
                    dr = d * r if np.isfinite(r) else np.nan
                    txt = (f"Com {_TXT[tipo]} {_rotulo(v)} em {'toda a base' if nivel == 'total' else s}, o consumo "
                           f"previsto em {h} meses passa de {_n(b)} para {_n(novo)} amostras ({_n(d, True)})")
                    if np.isfinite(dr):
                        txt += f" e o faturamento muda cerca de R$ {_n(dr, True)}"
                    linhas.append({"nivel": nivel, "segmento": s, "horizonte_meses": h, "tipo_variacao": tipo,
                                   "variacao_pct": v, "consumo_base_p50": float(b), "consumo_cenario_p50": float(novo),
                                   "delta_amostras": float(d), "receita_por_amostra": float(r) if np.isfinite(r) else np.nan,
                                   "delta_faturamento": float(dr) if np.isfinite(dr) else np.nan,
                                   "descricao": txt + "."})
    out = pd.DataFrame(linhas)
    out["data_corte"] = corte
    out["versao_modelo"] = fut["versao_modelo"].iat[0]
    return out[cols].reset_index(drop=True)
