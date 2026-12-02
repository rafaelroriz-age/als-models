"""Avisos de leitura comuns aos dois KPIs (T125): sazonalidade contra previsão plana e o universo de "recorrente".

- `meses_fora_do_padrao`: para os primeiros meses previstos, o mesmo mês do ano anterior comparado com a média dos 12
  meses maduros mais recentes (D43: quem chama passa só a série madura). Aponta o mês quando ele se afastou
  ≥ `LIMIAR_SAZONAL` da média e a previsão não repete esse desvio (previsão plana, D44). Tudo vem da série da rodada,
  sem número fixo. Usado por `relatorio_texto.aviso_sazonal` (consumo técnico e executivo) e por
  `relatorio_vendas.aviso_sazonal` (T120).
- `ORIGEM_CLASSE`: a classe "recorrente" usa a mesma regra (≥ 6 meses com movimento nos últimos 12 e o último nos 90
  dias, `regras.classificar_clientes`), mas sobre bases diferentes: amostras do S360 no consumo e faturamento do
  Protheus na planilha comercial (Forecast 27, vendas). Os universos não se comparam.
Pandas puro.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LIMIAR_SAZONAL = 0.15      # T120/T125: desvio do mês do ano anterior contra a média de 12 meses que vira aviso
MESES_AVISO = 3            # primeiros meses previstos olhados (os que a gestão acompanha primeiro)
ORIGEM_CLASSE = {"consumo": "S360", "vendas": "planilha comercial"}   # T136: "Forecast 27" só uma vez, entre parênteses


def meses_fora_do_padrao(realizado: pd.Series, previsao: pd.Series, limiar: float = LIMIAR_SAZONAL,
                         n: int = MESES_AVISO) -> dict | None:
    """`realizado`: série mensal só com meses maduros (índice = 1º dia do mês). `previsao`: p50 por mês previsto.
    Devolve {media, meses: [{mes, mes_aa, real_aa, desvio, prev}], lado} ou None (menos de 12 meses, média ≤ 0 ou
    nenhum mês fora do padrão). `desvio` = mês do ano anterior ÷ média − 1; o mês só entra se a previsão dele não se
    afasta da média da previsão na mesma direção e medida (|desvio − desvio da previsão| ≥ limiar)."""
    r = pd.Series(realizado, dtype=float).dropna()
    r.index = pd.to_datetime(r.index)
    r = r.sort_index()
    p = pd.Series(previsao, dtype=float).dropna()
    p.index = pd.to_datetime(p.index)
    p = p.sort_index()
    if len(r) < 12 or not len(p):
        return None
    media = float(r.tail(12).mean())
    media_prev = float(p.head(12).mean())
    if not (media > 0 and media_prev > 0):
        return None
    meses, lados = [], set()
    for m, v in p.head(n).items():
        aa = m - pd.DateOffset(years=1)
        if aa not in r.index or not np.isfinite(r[aa]):
            continue
        d = float(r[aa]) / media - 1
        d_prev = float(v) / media_prev - 1
        if abs(d) >= limiar and abs(d - d_prev) >= limiar:
            lados.add("abaixo" if d < 0 else "acima")
            meses.append({"mes": m, "mes_aa": aa, "real_aa": float(r[aa]), "desvio": d, "prev": float(v)})
    if not meses:
        return None
    return {"media": media, "meses": meses, "lado": lados.pop() if len(lados) == 1 else "abaixo ou acima"}
