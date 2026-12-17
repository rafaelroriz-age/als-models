"""T160: por que erramos tanto por segmento (reunião de 14/12/2026, Luis; docs_fabric/43 §3).

Separa três coisas que o gráfico "potencial atingido por segmento" mistura:

1. **Potencial mal calibrado** (cadastro/Calculadora): `realizado_12m ÷ potencial_12m` longe de 100% não é erro da
   previsão; é o potencial (frota cadastrada × frequência) que não representa o segmento. Acima de 120%: o segmento
   coleta mais do que a frota cadastrada explica (distribuidor, máquina de terceiro, frota fora do cadastro). Abaixo de
   70%: frota cadastrada que não coleta (equipamento parado, cadastro velho).
2. **Previsão sem sazonalidade**: a régua do segmento é a média de 12 meses, plana. `erro_sazonal` mede, mês a mês nos
   últimos 12 meses (1 mês à frente), o erro da média plana contra a média × índice sazonal (média do mês ÷ média dos
   24 meses anteriores). Só vale ligar o índice onde ele ganha no teste.
3. **Dado**: segmento misto (Lubricants, sem segmento), poucos clientes, país fora do Brasil.

Funções puras em pandas, sobre as saídas da rodada mensal (forecast_consumo, pct_achieved, backtest_metricas,
resumo_cliente).
"""
from __future__ import annotations

import pandas as pd

SEGMENTOS_MISTOS = ("Lubricants", "sem_segmento")


def erro_sazonal(serie: pd.DataFrame, inicio: str, fim: str) -> pd.DataFrame:
    """`serie`: periodo × segmento (realizado mensal). Para cada mês-alvo em [inicio, fim], previsão 1 mês à frente
    plana (média dos 12 meses anteriores) e sazonal (plana × índice do mês nos 24 anteriores). WAPE de cada uma."""
    s = serie.sort_index().fillna(0)
    alvo = pd.date_range(inicio, fim, freq="MS")
    out = []
    for seg in s.columns:
        y = s[seg]
        ep = es = tot = 0.0
        for t in alvo:
            h = y[y.index < t]
            if len(h) < 24 or t not in y.index:
                continue
            nivel = h.iloc[-12:].mean()
            h24 = h.iloc[-24:]
            idx = h24.groupby(h24.index.month).mean() / h24.mean() if h24.mean() > 0 else pd.Series(dtype=float)
            ep += abs(y[t] - nivel)
            es += abs(y[t] - nivel * idx.get(t.month, 1.0))
            tot += y[t]
        if tot > 0:
            out.append({"segmento": seg, "realizado": tot, "wape_plano": ep / tot, "wape_sazonal": es / tot})
    r = pd.DataFrame(out)
    if len(r):
        r["ganho_sazonal"] = r["wape_plano"] - r["wape_sazonal"]
    return r.sort_values("realizado", ascending=False, ignore_index=True) if len(r) else r


def amplitude(serie: pd.DataFrame, meses: int = 24) -> pd.Series:
    """Maior mês ÷ menor mês (média por mês do calendário nos últimos `meses`)."""
    s = serie.sort_index().iloc[-meses:]
    m = s.groupby(s.index.month).mean()
    return (m.max() / m.min().where(m.min() > 0)).rename("amplitude")


def causas(pct_segmento: pd.DataFrame, erro: pd.DataFrame, resumo_cliente: pd.DataFrame | None = None,
           ganho_min: float = 0.05) -> pd.DataFrame:
    """Uma linha por segmento com a causa principal e a ação. `pct_segmento`: entidade_id, realizado_12m,
    potencial_12m, pct_achieved (nível segmento). `erro`: saída de `erro_sazonal`."""
    p = pct_segmento.drop(columns=["segmento"], errors="ignore").rename(columns={"entidade_id": "segmento"})[["segmento", "realizado_12m", "potencial_12m",
                                                                     "pct_achieved"]]
    d = p.merge(erro, on="segmento", how="left")
    if resumo_cliente is not None and len(resumo_cliente):
        rc = resumo_cliente.assign(fora=resumo_cliente["pais"].fillna("") != "Brasil")
        g = rc.groupby("segmento").agg(clientes=("cliente_id", "size"))
        tot = rc.groupby("segmento")["realizado_12m"].sum()
        g["pct_fora_brasil"] = rc[rc["fora"]].groupby("segmento")["realizado_12m"].sum().reindex(g.index).fillna(0) / tot
        g["pct_maior_cliente"] = rc.groupby("segmento")["realizado_12m"].max() / tot
        d = d.merge(g.reset_index(), on="segmento", how="left")
    causa, acao = [], []
    for r in d.itertuples(index=False):
        c, a = [], []
        if r.segmento in SEGMENTOS_MISTOS:
            c.append("dado: segmento misto (distribuidor ou sem cadastro)")
            a.append("segmento pelo plano de análise (T161) e cadastro do Diego")
        if pd.notna(r.pct_achieved) and r.pct_achieved > 1.2:
            c.append("potencial subestimado: coleta mais do que a frota cadastrada explica")
            a.append("revisar frota/frequência do segmento no potencial")
        elif pd.notna(r.pct_achieved) and r.pct_achieved < 0.7:
            c.append("potencial superestimado: frota cadastrada que não coleta")
            a.append("máquinas a reativar (T162) e limpeza do cadastro")
        g = getattr(r, "ganho_sazonal", float("nan"))
        if pd.notna(g) and g >= ganho_min:
            c.append(f"previsão plana num segmento sazonal (erro cai {g:.0%} com índice do mês)")
            a.append("ligar índice sazonal no segmento (virada de 01/01)")
        n_cli = getattr(r, "clientes", float("nan"))
        if pd.notna(n_cli) and n_cli < 10:
            c.append("poucos clientes: um cliente muda o segmento")
            a.append("acompanhar por cliente, não por segmento")
        causa.append("; ".join(c) or "dentro do esperado")
        acao.append("; ".join(dict.fromkeys(a)) or "—")
    d["causa"], d["acao"] = causa, acao
    return d.sort_values("realizado_12m", ascending=False, ignore_index=True)
