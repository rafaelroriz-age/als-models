"""R3 (vendas executivo) e R4 (vendas técnico), T89: HTML no layout ALS a partir das tabelas do semântico `als_vendas`.

Entradas (por `leitor_semantico.ler`: semântico, Gold ou parquet): `forecast_vendas` (T60, obrigatória),
`vendas_mensal`, `vendas_parametros`, `vendas_classes`; opcionais: `resumo_cliente` (país e moeda do cliente, T53),
`backtest_vendas_metricas`, `backtest_vendas` e `cobertura` (dicionário do `vendas.montar`, H1 e ponte), e
`mes_corrente` ({"data_leitura", "faturado_mes"}, do diário, T90).

R3: previsão de 3 e 12 meses com faixa e comparação com o ano anterior, mês corrente contra o previsto, componentes
(recorrente, não recorrente, churn) e recortes por segmento e por país, com um seletor (filtro) que redesenha os
gráficos. R4: ponte e cobertura, H1 (oportunidades do Zoho), R$ por amostra, classes, componentes, backtest da regra
e limitações. HTML estável (mesma entrada → mesmo texto). Sem nome de cliente: só agregados.
"""
from __future__ import annotations

import html as _h
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.serving import layout_als, totais_relatorio, viz_als
from src.serving.relatorio_html import _kpi, _sec, _tab_html
from src.serving.relatorio_texto import _mes, _mil, _n, _pct

ARQ_EXECUTIVO = "vendas_executivo.html"
ARQ_TECNICO = "vendas_tecnico.html"
TABELAS = ("forecast_vendas", "vendas_mensal", "vendas_parametros", "vendas_classes", "resumo_cliente")
SEM_PAIS = "sem país"
C = viz_als.CORES


class EntradaInvalida(ValueError):
    """forecast_vendas ausente ou vazio."""


def _r(v) -> str:
    return "—" if v is None or (isinstance(v, float) and not np.isfinite(v)) else f"R$ {_mil(v)}"


def _f(v, nd=0):
    if v is None or pd.isna(v) or not np.isfinite(float(v)):
        return None
    return round(float(v), nd)


def _opcoes(t: dict) -> list[dict]:
    """Séries previstas por recorte: total, cada segmento e cada país (soma dos clientes; o churn não é por cliente)."""
    fv = t["forecast_vendas"].copy()
    fv["periodo"] = pd.to_datetime(fv["periodo"])
    cols = ["faturamento_p10", "faturamento_p50", "faturamento_p90", "recorrente_base", "nao_recorrente", "churn"]

    def serie(df: pd.DataFrame, oid: str, rot: str, grupo: str) -> dict:
        g = df.groupby("periodo")[cols].sum().sort_index()
        return {"id": oid, "rot": rot, "grupo": grupo, "m": [f"{p:%Y-%m-%d}" for p in g.index],
                **{k: [_f(v) for v in g[c]] for k, c in (("p10", "faturamento_p10"), ("p50", "faturamento_p50"),
                                                          ("p90", "faturamento_p90"), ("rec", "recorrente_base"),
                                                          ("nrec", "nao_recorrente"), ("churn", "churn"))}}

    out = [serie(fv[fv["nivel"] == "total"], "total", "Total", "")]
    seg = fv[fv["nivel"] == "segmento"]
    ordem = seg.groupby("entidade_id")["faturamento_p50"].sum().sort_values(ascending=False).index
    out += [serie(seg[seg["entidade_id"] == s], f"seg:{s}", str(s), "Segmento") for s in ordem]
    rc = t.get("resumo_cliente")
    cli = fv[fv["nivel"] == "cliente"]
    if rc is not None and len(rc) and "pais" in rc and len(cli):
        r = rc.drop_duplicates("cliente_id")
        pais = pd.Series(r["pais"].to_numpy(), index=r["cliente_id"].astype(str))
        cli = cli.assign(pais=cli["entidade_id"].astype(str).map(pais).fillna(SEM_PAIS))
        ordem = cli.groupby("pais")["faturamento_p50"].sum().sort_values(ascending=False).index
        out += [serie(cli[cli["pais"] == p], f"pais:{p}", str(p), "País") for p in ordem]
    return out


def _payload(t: dict) -> dict:
    vm = t.get("vendas_mensal")
    hist = {}
    if vm is not None and len(vm):
        v = vm.assign(periodo=pd.to_datetime(vm["periodo"])).sort_values("periodo").tail(36)
        hist = {"m": [f"{p:%Y-%m-%d}" for p in v["periodo"]], "r": [_f(x) for x in v["faturamento"]]}
    return {"opcoes": _opcoes(t), "hist": hist}


_JS = r"""<script>(function(){const D=window.ALS_VENDAS,A=window.ALS,C=A.C;
const sel=document.getElementById('flt-recorte');
function desenhar(){const o=D.opcoes.find(x=>x.id===sel.value)||D.opcoes[0];const tr=[];
 if(o.id==='total'&&D.hist.m)tr.push({type:'scatter',mode:'lines+markers',name:'realizado',x:D.hist.m,y:D.hist.r,line:{color:C.real,width:2},marker:{size:4}});
 tr.push({type:'scatter',mode:'lines',name:'p10',x:o.m,y:o.p10,line:{width:0},showlegend:false,hoverinfo:'skip'});
 tr.push({type:'scatter',mode:'lines',name:'faixa p10–p90',x:o.m,y:o.p90,fill:'tonexty',fillcolor:C.faixa,line:{width:0}});
 tr.push({type:'scatter',mode:'lines+markers',name:'previsão (p50)',x:o.m,y:o.p50,line:{color:C.prev,width:2,dash:'dash'},marker:{size:4}});
 A.draw('g-prev',tr,A.layout({height:360,margin:{l:80,r:20,t:10,b:40},xaxis:{type:'date',tickformat:'%b/%y'},yaxis:{title:{text:'R$'}},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom'}}));
 const cp=[{type:'bar',name:'recorrente',x:o.m,y:o.rec,marker:{color:C.navy}},{type:'bar',name:'não recorrente ativo',x:o.m,y:o.nrec,marker:{color:C.claro}}];
 if(o.churn.some(v=>v>0))cp.push({type:'bar',name:'churn (perda)',x:o.m,y:o.churn.map(v=>-v),marker:{color:C.bad}});
 A.draw('g-comp',cp,A.layout({height:320,barmode:'relative',margin:{l:80,r:20,t:10,b:40},xaxis:{type:'date',tickformat:'%b/%y'},yaxis:{title:{text:'R$'}},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom'}}));
 const s3=o.p50.slice(0,3).reduce((a,b)=>a+(b||0),0),s12=o.p50.reduce((a,b)=>a+(b||0),0);
 document.getElementById('rec-nota').textContent=o.rot+': previsão de 3 meses '+A.fmtInt(s3)+' R$ · 12 meses '+A.fmtInt(s12)+' R$'
  +(o.grupo==='País'?' (soma dos clientes; o churn é só do total e dos segmentos)':'')+(o.id!=='total'?' · histórico realizado só no total':'');}
sel.addEventListener('change',desenhar);desenhar();})();</script>"""


def _ano_anterior(vm: pd.DataFrame | None, meses: list[pd.Timestamp]) -> float | None:
    if vm is None or not len(vm):
        return None
    v = vm.assign(periodo=pd.to_datetime(vm["periodo"])).set_index("periodo")["faturamento"]
    alvo = [m - pd.DateOffset(years=1) for m in meses]
    return float(v.reindex(alvo).sum()) if all(a in v.index for a in alvo) else None


def _head(t: dict, fv: pd.DataFrame) -> str:
    """Plotly embutido (T97) + totais de conferência (T96) no <head>."""
    return viz_als.head() + totais_relatorio.tag(totais_relatorio.vendas(fv, t.get("mes_corrente")))


def html_executivo(t: dict, fonte: str = "") -> str:
    fv = t.get("forecast_vendas")
    if fv is None or not len(fv):
        raise EntradaInvalida("forecast_vendas ausente: rode o als_kpi_vendas (T60)")
    tot = fv[fv["nivel"] == "total"].assign(periodo=lambda x: pd.to_datetime(x["periodo"])).sort_values("periodo")
    corte = pd.to_datetime(fv["data_corte"]).max()
    vm = t.get("vendas_mensal")
    p3, p12 = tot.head(3), tot.head(12)
    aa3 = _ano_anterior(vm, list(p3["periodo"]))
    r12 = r12a = None
    if vm is not None and len(vm):
        v = vm.assign(periodo=pd.to_datetime(vm["periodo"])).sort_values("periodo")
        r12 = float(v.tail(12)["faturamento"].sum())
        r12a = float(v.iloc[-24:-12]["faturamento"].sum()) if len(v) >= 24 else None
    cards = [_kpi("Faturamento previsto · 3 meses", _r(p3["faturamento_p50"].sum()),
                  f"faixa {_r(p3['faturamento_p10'].sum())} a {_r(p3['faturamento_p90'].sum())}",
                  f"{_pct(p3['faturamento_p50'].sum() / aa3 - 1, 1, True)} vs mesmo período do ano anterior" if aa3 else ""),
             _kpi("Faturamento previsto · 12 meses", _r(p12["faturamento_p50"].sum()),
                  f"faixa {_r(p12['faturamento_p10'].sum())} a {_r(p12['faturamento_p90'].sum())}",
                  f"{_pct(p12['faturamento_p50'].sum() / r12 - 1, 1, True)} vs últimos 12 meses" if r12 else "")]
    if r12:
        cards.append(_kpi("Faturamento realizado · 12 meses", _r(r12),
                          f"{_pct(r12 / r12a - 1, 1, True)} vs 12 meses anteriores" if r12a else ""))
    mc = t.get("mes_corrente")
    if mc and mc.get("faturado_mes") is not None and len(tot):
        prev_mes = float(tot.iloc[0]["faturamento_p50"])
        cards.append(_kpi(f"Mês corrente (até {pd.Timestamp(mc['data_leitura']):%d/%m})", _r(mc["faturado_mes"]),
                          f"{_pct(mc['faturado_mes'] / prev_mes)} do previsto para o mês ({_r(prev_mes)})" if prev_mes else ""))
    pr = t.get("vendas_parametros")
    if pr is not None and len(pr):
        f = pr[pr["alvo"] == "faturamento"]
        if len(f):
            cards.append(_kpi("R$ por amostra (12 meses)", _r(f["receita_por_amostra"].iloc[0]),
                              f"mediana por cliente {_r(f['mediana_por_entidade'].iloc[0])}"))
    pay = _payload(t)
    opts, grupo = [], None
    for o in pay["opcoes"]:
        if o["grupo"] != grupo:
            if grupo:
                opts.append("</optgroup>")
            if o["grupo"]:
                opts.append(f"<optgroup label='{_h.escape(o['grupo'])}'>")
            grupo = o["grupo"]
        opts.append(f"<option value='{_h.escape(o['id'])}'>{_h.escape(o['rot'])}</option>")
    if grupo:
        opts.append("</optgroup>")
    filtro = ("<div class='filter-group'><label class='field-label' for='flt-recorte'>Recorte (segmento ou país)</label>"
              f"<select id='flt-recorte' class='cbx-trigger'>{''.join(opts)}</select></div>"
              "<p class='muted' id='rec-nota'></p>")
    seg = fv[fv["nivel"] == "segmento"].groupby("entidade_id")["faturamento_p50"].agg(
        prev_3m=lambda s: s.head(3).sum(), prev_12m="sum").sort_values("prev_12m", ascending=False).reset_index()
    seg = seg.rename(columns={"entidade_id": "segmento", "prev_3m": "previsão 3 meses (R$)",
                              "prev_12m": "previsão 12 meses (R$)"})
    paises = [o for o in pay["opcoes"] if o["grupo"] == "País"]
    tab_pais = pd.DataFrame({"país": [o["rot"] for o in paises],
                             "previsão 3 meses (R$)": [sum(x or 0 for x in o["p50"][:3]) for o in paises],
                             "previsão 12 meses (R$)": [sum(x or 0 for x in o["p50"]) for o in paises]})
    corpo = [
        "<header class='top'><div class='eyebrow'>ALS OilModel · vendas (KPI 2) · executivo</div>"
        f"<h1>Faturamento previsto · corte {corte:%d/%m/%Y}</h1></header>",
        _sec("Visão geral", "<div class='kpi-row'>" + "".join(cards) + "</div><div class='purpose'><b>Como ler</b><ol>"
             "<li>Previsão = regra do Forecast 27 calculada dos dados: base dos clientes recorrentes e não recorrentes "
             "ativos menos a perda média com churn. Novos e reativados ficam fora (D3).</li>"
             "<li>Faixa p10–p90: quanto a regra errou nos últimos 12 meses (backtest), aplicada à previsão.</li>"
             "<li>Use o recorte para ver um segmento ou um país. O realizado aparece só no total.</li></ol></div>",
             "sec-geral"),
        _sec("Previsão mensal", filtro + viz_als.figura("g-prev", "Faturamento mensal: realizado e previsão", [],
                                                         nota="R$ por mês; faixa laranja = p10 a p90")
             + viz_als.figura("g-comp", "Componentes da previsão", [], nota="recorrente + não recorrente − churn",
                              altura=320)),
        _sec("Por segmento", _tab_html(seg)),
    ]
    if len(tab_pais):
        corpo.append(_sec("Por país", _tab_html(tab_pais) + "<p class='muted'>Soma dos clientes de cada país (país pelo "
                          "S360, T53). O faturamento vem do Protheus (Brasil, em R$): países sem ponte com o Protheus "
                          "aparecem sem valor ou não aparecem.</p>"))
    corpo.append(f"<footer>Fonte: {_h.escape(fonte or 'tabelas do semântico als_vendas')}. EBIT fora (sem fonte, D2)."
                 "</footer>")
    dados = "<script>window.ALS_VENDAS=" + viz_als._json(pay) + ";</script>"
    return layout_als.pagina("Vendas · executivo", "".join(corpo), eyebrow="ALS OilModel · vendas",
                             data=f"Corte {corte:%d/%m/%Y}", head=_head(t, fv),
                             scripts=viz_als.JS_BASE + viz_als.INICIAR + dados + _JS)


def html_tecnico(t: dict, fonte: str = "") -> str:
    fv = t.get("forecast_vendas")
    if fv is None or not len(fv):
        raise EntradaInvalida("forecast_vendas ausente: rode o als_kpi_vendas (T60)")
    corte = pd.to_datetime(fv["data_corte"]).max()
    versao = str(fv["versao_modelo"].iat[0])
    tot = fv[fv["nivel"] == "total"].sort_values("h")
    cob = t.get("cobertura") or {}
    li = lambda xs: "<ul class='tight'>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>"  # noqa: E731
    corpo = ["<header class='top'><div class='eyebrow'>ALS OilModel · vendas (KPI 2) · técnico</div>"
             f"<h1>Forecast de faturamento · corte {corte:%d/%m/%Y}</h1><div class='chips'>"
             f"<span class='chip neutral'>modelo {_h.escape(versao)}</span></div></header>"]
    if cob:
        corpo.append(_sec("Ponte e cobertura", li([
            f"Faturamento de 12 meses: {_r(cob.get('faturamento_12m'))}; amostras: {_mil(cob.get('amostras_12m'))}.",
            f"{_pct(cob.get('pct_faturamento_com_entidade'))} do faturamento casa com um cliente da ponte.",
            f"{_pct(cob.get('pct_faturamento_de_quem_tem_amostras'))} do faturamento vem de quem também envia amostras.",
            f"CFOP excluídos (remessas): {_r(cob.get('cfop_excluido_12m'))} em 12 meses."])))
        dc = cob.get("dupla_contagem") or {}
        if dc:
            corpo.append(_sec("H1 · oportunidades do Zoho", li([
                f"Oportunidades acima de {_n(cob.get('limiar_oportunidade'))}% de probabilidade: "
                f"{_n(dc.get('pct_em_escopo'))}% são de clientes que a base já projeta (risco de dupla contagem).",
                f"{_n(dc.get('pct_ja_projetada'))}% do valor delas já está na base. Por isso a previsão não soma as "
                "oportunidades (variante base)."])))
    comp = tot.assign(mês=[_mes(p) for p in tot["periodo"]])[
        ["mês", "recorrente_base", "nao_recorrente", "churn", "var_mercado", "faturamento_p10", "faturamento_p50",
         "faturamento_p90"]]
    corpo.append(_sec("Componentes do total (Forecast 27)", _tab_html(comp)))
    for nome, titulo in (("vendas_parametros", "R$ por amostra (12 meses)"), ("vendas_classes", "Classes de cliente")):
        df = t.get(nome)
        if df is not None and len(df):
            corpo.append(_sec(titulo, _tab_html(df.drop(columns=[c for c in ("data_corte",) if c in df]))))
    btm = t.get("backtest_vendas_metricas")
    bt = t.get("backtest_vendas")
    if btm is not None and len(btm):
        tab = btm[["horizonte", "n", "wape", "bias_pct", "cobertura"]].assign(
            wape=lambda x: x["wape"].map(_pct), bias_pct=lambda x: x["bias_pct"].map(lambda v: _pct(v, 1, True)),
            cobertura=lambda x: x["cobertura"].map(_pct))
        fig = ""
        if bt is not None and len(bt):
            b = bt[bt["h"] == 1].assign(periodo=lambda x: pd.to_datetime(x["periodo"])).sort_values("periodo")
            fig = viz_als.figura("g-bt", "Backtest (1 mês à frente): previsto × realizado", [
                {"type": "scatter", "mode": "lines+markers", "name": "realizado", "x": [f"{p:%Y-%m-%d}" for p in b["periodo"]],
                 "y": [_f(v) for v in b["realizado"]], "line": {"color": C["navy"]}},
                {"type": "scatter", "mode": "lines+markers", "name": "previsto", "x": [f"{p:%Y-%m-%d}" for p in b["periodo"]],
                 "y": [_f(v) for v in b["previsto"]], "line": {"dash": "dash"}}],
                {"xaxis": {"type": "date", "tickformat": "%b/%y"}, "yaxis": {"title": {"text": "R$"}}}, altura=300)
        corpo.append(_sec("Backtest da regra", _tab_html(tab) + fig + "<p class='muted'>Rolling origin nos 12 meses "
                          "anteriores ao corte; a faixa p10–p90 usa os quantis 10 e 90 de realizado ÷ previsto.</p>"))
    corpo.append(_sec("Limitações", li([
        "EBIT fora: não há fonte de custo (D2).",
        "Novos e reativados fora do escopo (D3); a previsão é da base atual.",
        "Churn é uma perda agregada: rateado entre segmentos pela base de cada um e fora do nível cliente.",
        "Faturamento do Protheus (Brasil, em R$). Clientes de Chile, México, Tchéquia e Turquia sem ponte com o "
        "Protheus não têm faturamento aqui (H7, consultas 9–11 do doc 27).",
        "Variação de mercado = 0 (sem fonte automática)."])))
    corpo.append(f"<footer>Fonte: {_h.escape(fonte or 'tabelas do semântico als_vendas')}.</footer>")
    return layout_als.pagina("Vendas · técnico", "".join(corpo), eyebrow="ALS OilModel · vendas",
                             data=f"Corte {corte:%d/%m/%Y}", head=_head(t, fv),
                             scripts=viz_als.JS_BASE + viz_als.INICIAR)


def ler(spark=None, schema_gold: str | None = None, pasta: str | Path | None = None,
        semantico: str | None = "als_vendas") -> tuple[dict, str]:
    """Tabelas do R3/R4 pelo leitor da T86, mais os extras de `saida/vendas/` (backtest e cobertura)."""
    from src.serving import leitor_semantico
    t, origem = leitor_semantico.ler(TABELAS, semantico=semantico, spark=spark, schema_gold=schema_gold, pasta=pasta)
    if pasta is not None:
        pv = Path(pasta) / "vendas"
        for nome in ("backtest_vendas", "backtest_vendas_metricas"):
            if (pv / f"{nome}.parquet").exists():
                t[nome] = pd.read_parquet(pv / f"{nome}.parquet")
        if (pv / "cobertura.json").exists():
            t["cobertura"] = json.loads((pv / "cobertura.json").read_text(encoding="utf-8"))
    fonte = ", ".join(sorted({v for v in origem.values()})) or "—"
    return t, fonte


def gerar(destino: str | Path, t: dict, fonte: str = "") -> list[Path]:
    """Grava R3 e R4 em `destino` (pasta)."""
    d = Path(destino)
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for arq, fn in ((ARQ_EXECUTIVO, html_executivo), (ARQ_TECNICO, html_tecnico)):
        (d / arq).write_text(fn(t, fonte), encoding="utf-8")
        out.append(d / arq)
    return out
