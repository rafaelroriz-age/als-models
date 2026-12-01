"""Relatório das saídas para ler DENTRO do notebook do Fabric (sem baixar arquivos; docs_fabric/18).

Quem roda o notebook não consegue baixar `Files/als_oilmodel/saida/` (OneLake sem sincronizar, sem licença). Este
módulo conta o resultado como uma história curta, para quem não acompanhou o projeto:
  1. Em resumo           — 4 a 6 frases com os números que importam (previsão, potencial, alertas)
  2. Como chegamos aqui  — dados lidos, regras e modelos, em linguagem de negócio
  3. Total mensal        — o que esperar mês a mês, comparado ao mesmo mês do ano anterior
  4. Segmentos           — onde está o volume e o espaço para crescer (% Achieved, potencial não capturado)
  5. Clientes            — maior potencial não capturado e distribuição do % Achieved
  6. Alertas             — quedas > 20% no último mês fechado
  7. Cuidados de leitura — limitações calculadas a partir das próprias saídas
  8. Apêndice técnico    — contrato G4, tabelas e níveis
Sai em Markdown (copiar para o Teams/e-mail) e em HTML com gráfico (`displayHTML` no Fabric); grava `relatorio.md`
e `relatorio.html` na pasta de saída. Texto e formatação em `relatorio_texto`, HTML em `relatorio_html`.
Pandas puro, roda igual local e no Fabric.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.serving import relatorio_html, totais_relatorio
from src.serving.contrato import aprovado, validar_todas
from src.serving.relatorio_texto import (
    MESES_PREV,
    TOP,
    _md,
    _mes,
    _n,
    _pct,
    como_chegamos,
    como_ler,
    cuidados,
    frases_resumo,
)

AUSENTES_NA_DEV = ("forecast_vendas", "backtest_metricas", "mix_laboratorio")   # não geradas na versão dev (docs_fabric/09 §6)
_FAIXAS_PCT = ((0, .5, "abaixo de 50%"), (.5, .8, "50% a 80%"), (.8, 1.0, "80% a 100%"), (1.0, np.inf, "acima de 100%"))
_COLS_TOT = ["realizado", "prev_p10", "prev_p50", "prev_p90", "potencial"]


# ---------------------------------------------------------------- cálculo
def checagens(saidas: dict[str, pd.DataFrame], cobertura_calibrada: pd.DataFrame | None = None) -> list[dict]:
    """validar_todas sem a ausência esperada das saídas que a versão dev não gera (mesma regra do conferir_saida).
    `cobertura_calibrada` (backtest) faz o G5 ler a cobertura calibrada do modelo adotado (T66)."""
    return [r for r in validar_todas(saidas, cobertura_calibrada)
            if not (r["checagem"] == "saida_presente" and r["alvo"] in AUSENTES_NA_DEV)]


def _base_total(fc: pd.DataFrame) -> pd.DataFrame:
    """Nível mais agregado, mensal: soma dos segmentos (ou de tudo, se não houver segmento)."""
    m = fc[fc["granularidade"] == "mes"]
    b = m[m["nivel"] == "segmento"]
    return b if len(b) else m


def _faixa_total_calibrada(tot: pd.DataFrame, corte, cal: pd.DataFrame | None) -> pd.DataFrame:
    """T66: p10/p90 do total = p50 × razões calibradas no próprio total (nível `total` de `calibracao`), em vez da soma
    das faixas dos segmentos. Sem a linha do total na calibração, mantém a soma."""
    if cal is None or not len(cal) or "nivel" not in cal:
        return tot
    c = cal[(cal["nivel"] == "total") & cal["q_lo"].notna()]
    if c.empty:
        return tot
    fut = tot.index >= corte
    tot = tot.copy()
    tot.loc[fut, "prev_p10"] = tot.loc[fut, "prev_p50"] * float(c["q_lo"].iat[0])
    tot.loc[fut, "prev_p90"] = tot.loc[fut, "prev_p50"] * float(c["q_hi"].iat[0])
    tot.loc[fut, "prev_p10"] = np.minimum(tot.loc[fut, "prev_p10"], tot.loc[fut, "prev_p50"])
    tot.loc[fut, "prev_p90"] = np.maximum(tot.loc[fut, "prev_p90"], tot.loc[fut, "prev_p50"])
    return tot


def resumo(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None, extras: dict | None = None) -> dict:
    """Tabelas e fatos do relatório, por nome. `resultados` = checagens(saidas) (recalcula se None).
    Tabelas (DataFrame): checagens, tabelas, niveis, total_mensal, prev_por_segmento, segmentos, pct_achieved_resumo,
    pct_faixas, maior_gap_potencial, alertas_por_tipo, maiores_quedas. Fatos (dict): `fatos`.
    `extras` (fora do contrato, opcionais): vencedores, cobertura_calibrada e calibracao (faixa do total) do backtest (als_52), erro_snapshots
    (erro das previsões de meses anteriores) e completude (defasagem de lançamento)."""
    res = checagens(saidas, (extras or {}).get("cobertura_calibrada")) if resultados is None else resultados
    out: dict = {}
    f: dict = {"g4_ok": aprovado(res), "g4_total": len(res), "g4_falhas": sum(not r["ok"] for r in res)}
    out["checagens"] = pd.DataFrame([{"gate": r.get("gate"), "checagem": r.get("checagem"), "alvo": r.get("alvo"),
                                      "detalhe": str(r.get("detalhe", ""))[:120]} for r in res if not r["ok"]],
                                    columns=["gate", "checagem", "alvo", "detalhe"])
    linhas = []
    for nome, df in saidas.items():
        d = {"tabela": nome, "linhas": len(df)}
        for col in ("periodo", "data_corte"):
            if col in df and len(df):
                d[f"{col} min"], d[f"{col} max"] = pd.to_datetime(df[col]).min(), pd.to_datetime(df[col]).max()
        linhas.append(d)
    out["tabelas"] = pd.DataFrame(linhas)

    fc = saidas.get("forecast_consumo")
    if fc is not None and len(fc):
        fc = fc.assign(periodo=pd.to_datetime(fc["periodo"]))
        corte = pd.to_datetime(fc["data_corte"]).max()
        f["corte"] = corte
        f["modelo"] = str(fc["versao_modelo"].iat[0]).split("+")[0] if "versao_modelo" in fc else "—"
        out["niveis"] = fc.groupby(["nivel", "granularidade"]).agg(
            entidades=("entidade_id", "nunique"), linhas=("periodo", "size")).reset_index()
        f["entidades"] = out["niveis"].groupby("nivel")["entidades"].sum().to_dict()
        f["n_clientes"] = int(fc.loc[fc["nivel"] == "cliente", "entidade_id"].nunique())
        base = _base_total(fc)
        tot = base.groupby("periodo")[_COLS_TOT].sum(min_count=1)
        tot = _faixa_total_calibrada(tot, corte, (extras or {}).get("calibracao"))
        hist, prev = tot[tot.index < corte], tot[tot.index >= corte]
        f["hist_ini"], f["hist_fim"] = (hist.index.min(), hist.index.max()) if len(hist) else (None, None)
        f["amostras_hist"] = hist["realizado"].sum()
        f["real_12m"] = hist["realizado"].tail(12).sum() if len(hist) >= 12 else np.nan
        f["real_12m_ant"] = hist["realizado"].iloc[-24:-12].sum() if len(hist) >= 24 else np.nan
        f["ultimo_mes"], f["ultimo_real"] = (hist.index.max(), hist["realizado"].iat[-1]) if len(hist) else (None, np.nan)
        f["media_6m"] = hist["realizado"].tail(6).mean() if len(hist) else np.nan

        # mês a mês: previsão contra o mesmo mês do ano anterior
        p = prev.head(MESES_PREV).copy()
        p["ano_anterior"] = [tot["realizado"].get(m - pd.DateOffset(months=12), np.nan) for m in p.index]
        p["var_aa"] = p["prev_p50"] / p["ano_anterior"] - 1
        p["faixa_pct"] = (p["prev_p90"] - p["prev_p10"]) / p["prev_p50"] / 2
        out["previsao_mensal"] = p.reset_index()
        h6 = hist.tail(6)
        out["total_mensal"] = pd.concat([h6, prev.head(MESES_PREV)]).reset_index()
        out["serie_grafico"] = tot.reset_index()
        for k, n in (("3m", 3), ("6m", MESES_PREV)):
            q = p.head(n)
            f[f"prev_{k}"], f[f"prev_{k}_p10"], f[f"prev_{k}_p90"] = (q["prev_p50"].sum(), q["prev_p10"].sum(),
                                                                       q["prev_p90"].sum())
            f[f"aa_{k}"] = q["ano_anterior"].sum(min_count=1)
            f[f"n_{k}"], f[f"ini_{k}"], f[f"fim_{k}"] = len(q), (q.index.min() if len(q) else None), (
                q.index.max() if len(q) else None)
        f["faixa_media"] = p["faixa_pct"].mean() if len(p) else np.nan
        f["potencial_anual"] = prev["potencial"].head(12).sum(min_count=1) if len(prev) else np.nan

        if "segmento" in base and len(p):
            seg = base[base["periodo"].isin(p.index)].groupby("segmento")[["prev_p50", "potencial"]].sum(min_count=1)
            out["prev_por_segmento"] = seg.sort_values("prev_p50", ascending=False).reset_index()
            share = seg["prev_p50"] / seg["prev_p50"].sum()
            f["share_sem_segmento"] = float(share.get("sem_segmento", 0.0))
            f["top3_segmentos"] = list(share.sort_values(ascending=False).drop("sem_segmento", errors="ignore")
                                       .head(3).items())

    pa = saidas.get("pct_achieved")
    if pa is not None and len(pa):
        cli = pa[pa["nivel"] == "cliente"] if "nivel" in pa else pa
        com = cli.dropna(subset=["pct_achieved"])
        f["clientes_pa"], f["clientes_com_pot"] = len(cli), len(com)
        out["pct_achieved_resumo"] = pd.DataFrame([{
            "clientes": len(cli), "com potencial": len(com),
            "mediana %": com["pct_achieved"].median() * 100 if len(com) else None,
            "abaixo de 50%": int((com["pct_achieved"] < 0.5).sum()),
            "acima de 100%": int((com["pct_achieved"] > 1).sum())}])
        if len(com):
            f["pa_mediana"] = com["pct_achieved"].median()
            out["pct_faixas"] = pd.DataFrame([{
                "faixa de % Achieved": rot, "clientes": int(((com["pct_achieved"] >= a) & (com["pct_achieved"] < b)).sum()),
                "% dos clientes": ((com["pct_achieved"] >= a) & (com["pct_achieved"] < b)).mean() * 100,
                "potencial não capturado": (com.loc[(com["pct_achieved"] >= a) & (com["pct_achieved"] < b),
                                                    "potencial_12m"] - com.loc[(com["pct_achieved"] >= a)
                                                    & (com["pct_achieved"] < b), "realizado_12m"]).clip(lower=0).sum()}
                for a, b, rot in _FAIXAS_PCT])
        gap = com.assign(gap=(com["potencial_12m"] - com["realizado_12m"]).clip(lower=0))
        f["gap_total"] = gap["gap"].sum() if len(gap) else np.nan
        cols = ["entidade_nome", "segmento", "realizado_12m", "potencial_12m", "pct_achieved", "gap"]
        top = gap.nlargest(TOP, "gap")[cols].reset_index(drop=True)
        f["gap_top10"] = top["gap"].sum() if len(top) else np.nan
        out["maior_gap_potencial"] = top.assign(pct_achieved=top["pct_achieved"] * 100).rename(columns={
            "entidade_nome": "cliente", "realizado_12m": "realizado 12m", "potencial_12m": "potencial anual",
            "pct_achieved": "% Achieved", "gap": "não capturado"})
        sg = pa[pa["nivel"] == "segmento"] if "nivel" in pa else pd.DataFrame()
        if len(sg):
            s = sg.set_index("entidade_id")[["realizado_12m", "potencial_12m"]]
            s["% Achieved"] = s["realizado_12m"] / s["potencial_12m"].where(s["potencial_12m"] > 0) * 100
            s["não capturado"] = (s["potencial_12m"] - s["realizado_12m"]).clip(lower=0)
            if "prev_por_segmento" in out:
                s = s.join(out["prev_por_segmento"].set_index("segmento")["prev_p50"].rename(f"previsão {MESES_PREV}m"))
            s = s.sort_values("realizado_12m", ascending=False)
            out["segmentos"] = s.rename(columns={"realizado_12m": "realizado 12m", "potencial_12m": "potencial anual"}
                                        ).rename_axis("segmento").reset_index()
            com_pot = s.dropna(subset=["potencial anual"]) if "potencial anual" in s else s
            if len(com_pot) and com_pot["não capturado"].sum() > 0:
                top_gap = com_pot["não capturado"].sort_values(ascending=False)
                f["gap_segmentos_top3"] = list((top_gap / top_gap.sum()).head(3).items())
            f["real_12m_pa"] = s["realizado_12m"].sum()
            f["pot_12m_pa"] = s["potencial_12m"].sum(min_count=1)

    al = saidas.get("alertas")
    if al is not None:
        f["alertas"] = int((al["tipo"] == "queda").sum())
        f["alertas_sem_envio"] = int((al["tipo"] == "sem_envio").sum())
        if len(al):
            q = al[al["tipo"] == "queda"]
            f["alerta_mes"] = pd.to_datetime(al["periodo"]).max()
            f["alerta_perda"] = (q["valor_base"] - q["valor_atual"]).sum()
            f["alerta_seg_top"] = q["segmento"].value_counts().head(3).to_dict()
            f["alerta_zero"] = int((q["valor_atual"] <= 1).sum())
        out["alertas_por_tipo"] = (al.groupby(["tipo", "segmento"]).size().rename("alertas").reset_index()
                                   .sort_values("alertas", ascending=False) if len(al) else
                                   pd.DataFrame(columns=["tipo", "segmento", "alertas"]))
        q = al[al["tipo"] == "queda"].nlargest(TOP, "valor_base") if len(al) else al
        q = q.assign(variacao_pct=q["variacao_pct"] * 100, perda=q["valor_base"] - q["valor_atual"])
        out["maiores_quedas"] = q[["entidade_nome", "segmento", "periodo", "valor_base", "valor_atual", "perda",
                                   "variacao_pct"]].rename(columns={
            "entidade_nome": "cliente", "valor_base": "mesmo mês ano anterior", "valor_atual": "mês atual",
            "variacao_pct": "queda %"}).reset_index(drop=True)
    rc = saidas.get("resumo_cliente")
    if rc is not None and len(rc):   # T72: ação sugerida e laboratório principal por cliente
        acao = rc["acao_sugerida"].astype(str) if "acao_sugerida" in rc else pd.Series(dtype=str)
        f["rc_clientes"] = len(rc)
        f["rc_acao"] = int((~acao.str.lower().str.startswith("manter")).sum())
        f["rc_labs"] = int(rc["laboratorio_principal"].dropna().nunique()) if "laboratorio_principal" in rc else 0
    _extras(f, extras or {})
    out["fatos"] = f
    return out


MESMA_RODADA = ("forecast_vendas",)   # T105: saídas do KPI 2 que o KPI 1 lê antes de o KPI 2 regravar
FRACAO_ACERTO = 1 / 1.05               # T105: "Como acertamos" só com o mês ≥ ~95% lançado (fator ≤ 1,05)


def da_rodada(saidas: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Tira de `saidas` as de `MESMA_RODADA` com `data_corte` diferente da do `forecast_consumo` (T105): no mensal,
    o KPI 1 valida e publica antes de o KPI 2 regravar o `forecast_vendas`, que ainda é o da rodada anterior.
    Devolve (saídas mantidas, {saída descartada: corte dela})."""
    fc = saidas.get("forecast_consumo")
    if fc is None or not len(fc) or "data_corte" not in fc:
        return dict(saidas), {}
    ref = pd.to_datetime(fc["data_corte"]).max()
    out, fora = dict(saidas), {}
    for nome in MESMA_RODADA:
        df = out.get(nome)
        if df is not None and len(df) and "data_corte" in df:
            c = pd.to_datetime(df["data_corte"]).max()
            if c != ref:
                fora[nome] = f"{c:%Y-%m-%d}"
                del out[nome]
    return out, fora


def _extras(f: dict, ex: dict, hoje: pd.Timestamp | None = None) -> None:
    """Fatos de confiabilidade e de completude a partir dos arquivos fora do contrato.
    "Como acertamos" (T105) sai do resumo quando a previsão é retroativa ou o mês avaliado ainda está chegando."""
    v = ex.get("vencedores")
    if v is not None and len(v):
        f["venc"] = v.to_dict("records")
    c = ex.get("cobertura_calibrada")
    if c is not None and len(c):
        f["cob_min"], f["cob_max"] = c["cobertura_calibrada"].min(), c["cobertura_calibrada"].max()
    hoje = pd.Timestamp.now().normalize() if hoje is None else pd.Timestamp(hoje).normalize()
    comp = ex.get("completude")
    fr_rel = np.nan
    if comp is not None and len(comp) and f.get("ultimo_mes") is not None:
        from src.pipeline.acompanhamento import fracao_chegada
        dias = (hoje - (pd.Timestamp(f["ultimo_mes"]) + pd.offsets.MonthEnd(0))).days
        f["fracao_ultimo"] = fracao_chegada(comp, dias)
        fim = float(comp["fracao"].iloc[-1])
        fr_rel = f["fracao_ultimo"] / fim if fim > 0 else np.nan
    e = ex.get("erro_snapshots")
    if e is not None and len(e):
        e = e[e["horizonte"] == e["horizonte"].min()]
        ult = pd.to_datetime(e["corte"]).max()
        e = e[pd.to_datetime(e["corte"]) == ult].assign(corte=ult)
        alvo = ult + pd.DateOffset(months=int(e["horizonte"].iat[0]))
        if "retroativo" in e and bool(e["retroativo"].any()):
            f["erro_snap_retro"] = {"corte": ult, "mes": alvo, "gerado_em": pd.Timestamp(e["gerado_em"].max())}
        elif (f.get("ultimo_mes") is not None and alvo == pd.Timestamp(f["ultimo_mes"]) and not np.isnan(fr_rel)
              and fr_rel < FRACAO_ACERTO):
            f["erro_snap_pendente"] = {"mes": alvo, "fracao": fr_rel}
        else:
            f["erro_snap"] = e.assign(mes=alvo).to_dict("records")


# ---------------------------------------------------------------- saída Markdown
def markdown(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None, titulo: str = "",
             extras: dict | None = None) -> str:
    """Texto para colar no Teams/e-mail."""
    res = checagens(saidas) if resultados is None else resultados
    t = resumo(saidas, res, extras)
    f = t["fatos"]
    corte = f" · corte {f['corte']:%d/%m/%Y}" if f.get("corte") is not None else ""
    p = [f"## {titulo or 'ALS OilModel: previsão de consumo de amostras'}{corte}", "",
         f"**Contrato G4: {'APROVADO' if f['g4_ok'] else 'REPROVADO'}** ({f['g4_total'] - f['g4_falhas']}/{f['g4_total']} checagens ok)", "",
         "> **Como ler**", ">"] + [f"> {i}. {x}" for i, x in enumerate(como_ler(f), 1)] + ["",
         "### 1. Em resumo", ""] + [f"- {x}" for x in frases_resumo(f)] + ["", "### 2. Como chegamos aqui", ""]
    p += [f"- {x}" for x in como_chegamos(f)] + [""]
    if "previsao_mensal" in t:
        pm = t["previsao_mensal"]
        tab = pd.DataFrame({"mês": [_mes(m) for m in pm["periodo"]], "previsão (p50)": pm["prev_p50"],
                            "faixa p10–p90": [f"{_n(a)}–{_n(b)}" for a, b in zip(pm["prev_p10"], pm["prev_p90"])],
                            "mesmo mês ano anterior": pm["ano_anterior"],
                            "variação": [_pct(v, 1, True) for v in pm["var_aa"]]})
        if pm["var_aa"].abs().max() < 0.005:   # ingênuo sazonal: previsão = ano anterior, a coluna não informa
            tab = tab.drop(columns="variação")
        hist = t["total_mensal"]
        hist = hist[hist["realizado"].notna()]
        p += ["### 3. Total mensal: o que esperar", "",
              "Realizado recente: " + " · ".join(f"{_mes(m)} {_n(v)}" for m, v in zip(hist["periodo"], hist["realizado"])) + ".",
              "", _md(tab), ""]
    if "segmentos" in t:
        p += ["### 4. Segmentos: volume e espaço para crescer", "", _md(t["segmentos"].head(15)), ""]
    elif "prev_por_segmento" in t:
        p += [f"### 4. Previsão p50 dos próximos {MESES_PREV} meses por segmento", "", _md(t["prev_por_segmento"].head(15)), ""]
    if "pct_faixas" in t:
        p += ["### 5. Clientes: % Achieved e maior potencial não capturado", "", _md(t["pct_faixas"]), "",
              _md(t["maior_gap_potencial"]), ""]
    if "maiores_quedas" in t:
        p += ["### 6. Alertas de queda e sem envio", "", _md(t["alertas_por_tipo"].head(10)), "", f"Top {TOP} quedas (maior base):", "",
              _md(t["maiores_quedas"]), ""]
    p += ["### 7. Cuidados de leitura", ""] + [f"- {x}" for x in cuidados(f)] + [""]
    p += ["### 8. Apêndice técnico", "", _md(t["tabelas"]), ""]
    if "niveis" in t:
        p += [_md(t["niveis"]), ""]
    if not t["checagens"].empty:
        p += ["Checagens com falha:", "", _md(t["checagens"]), ""]
    return "\n".join(p)


def html(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None, extras: dict | None = None) -> str:
    """Mesmo conteúdo em HTML, com cartões e gráfico (para `displayHTML` no Fabric)."""
    res = checagens(saidas) if resultados is None else resultados
    r = resumo(saidas, res, extras)
    r["totais"] = totais_relatorio.consumo(saidas.get("forecast_consumo"))   # T96: conferência com o executivo e a Gold
    return relatorio_html.render(r)
