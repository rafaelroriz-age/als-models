"""R3 (vendas executivo) e R4 (vendas técnico), T89: HTML no layout ALS a partir das tabelas `als_fc_vendas_*` (D40: sem semântico).

Entradas (por `leitor_gold.ler`: Gold ou parquet): `forecast_vendas` (T60, obrigatória),
`vendas_mensal`, `vendas_parametros`, `vendas_classes`; opcionais: `resumo_cliente` (país e moeda do cliente, T53),
`backtest_vendas_metricas`, `backtest_vendas` e `cobertura` (dicionário do `vendas.montar`, H1 e ponte), e
`mes_corrente` ({"data_leitura", "faturado_mes"}, do diário, T90).

R3: previsão de 3 e 12 meses com faixa e comparação com o ano anterior, mês corrente contra o previsto, componentes
(recorrente, não recorrente, churn) e filtros combináveis de segmento, país e laboratório principal, que recalculam
cartões, gráficos e tabelas. R4: ponte e cobertura, H1 (oportunidades do Zoho), R$ por amostra, classes, componentes, backtest da regra
e limitações. HTML estável (mesma entrada → mesmo texto). Sem nome de cliente: só agregados.
T136: textos e rótulos pelo glossário único (`glossario`): sem estrangeirismo nos dois e sem jargão no executivo; a
planilha "Forecast 27" aparece uma vez só em cada relatório, entre parênteses ("planilha comercial (Forecast 27)").
"""
from __future__ import annotations

import html as _h
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.serving import avisos, glossario, layout_als, totais_relatorio, viz_als
from src.serving.relatorio_executivo import SEM_LAB, SEM_PAIS, rotulos_lab
from src.serving.relatorio_html import _kpi, _sec, _tab_html
from src.serving.relatorio_texto import _mes, _mil, _n, _pct

ARQ_EXECUTIVO = "vendas_executivo.html"
ARQ_TECNICO = "vendas_tecnico.html"
TABELAS = ("forecast_vendas", "vendas_mensal", "vendas_parametros", "vendas_classes", "resumo_cliente")
SEM_SEG = "sem_segmento"
FILTROS = (("seg", "Segmento"), ("pais", "País"), ("lab", "Laboratório"))
COLS = (("p10", "faturamento_p10"), ("p50", "faturamento_p50"), ("p90", "faturamento_p90"), ("rec", "recorrente_base"),
        ("nrec", "nao_recorrente"), ("churn", "churn"))
C = viz_als.CORES
COMPONENTES = glossario.COMPONENTES      # T136: rótulos dos componentes da previsão (mesmos nos 4 relatórios)
_PARAMETROS = {"alvo": "base", "entidades": "clientes", "receita": "receita (R$)",
               "receita_por_amostra": "R$ por amostra", "mediana_por_entidade": "mediana por cliente (R$)"}
_CLASSES_COLS = {"receita_12m": "receita 12 meses (R$)", "receita_mensal": "receita mensal (R$)",
                 "pct_receita": "% da receita", "em_escopo": "na previsão"}
_BACKTEST_COLS = {"horizonte": "meses à frente", "wape": "erro (WAPE)", "bias_pct": "viés", "cobertura": "cobertura da faixa"}


class EntradaInvalida(ValueError):
    """forecast_vendas ausente ou vazio."""


def _r(v) -> str:
    return "—" if v is None or (isinstance(v, float) and not np.isfinite(v)) else f"R$ {_mil(v)}"


def _pct_auto(v) -> str:
    """Fração → percentual com 1 casa abaixo de 10% (0,0083 → 0,8%; 0,7012 → 70%). Valor acima de 1,5 já é
    percentual (pontos), como o pct_* do `risco_dupla_contagem`."""
    if v is None or pd.isna(v):
        return "—"
    f = float(v) / 100 if abs(float(v)) > 1.5 else float(v)
    return _pct(f, 1 if abs(f) < 0.1 else 0)


def itens_h1(cob: dict) -> list[str]:
    """Linhas do H1 (oportunidades do Zoho) do R4. Com poucas ou nenhuma oportunidade no horizonte o % não informa
    nada (rodada de 01/12: "0% / 0%" de um só negócio): mostra "—" e o motivo do `h1_diagnostico` (T112)."""
    dc = cob.get("dupla_contagem") or {}
    dg = cob.get("h1_diagnostico") or {}
    if not dc and not dg:
        return []
    lim = _n(cob.get("limiar_oportunidade", dg.get("limiar")))
    valido = dg.get("motivo", "ok") == "ok" and bool(dc.get("opp_total"))
    if valido:
        pc = lambda v: "0%" if v is None or pd.isna(v) else f"{_n(v)}%"  # noqa: E731
        out = [f"Oportunidades acima de {lim}% de probabilidade: {pc(dc.get('pct_em_escopo'))} são de clientes que a "
               "base já projeta (risco de dupla contagem).",
               f"{pc(dc.get('pct_ja_projetada'))} do valor delas já está na base. Por isso a previsão não soma as "
               "oportunidades (variante base)."]
    else:      # T129: sem número a frase diz por quê, em vez de "— são de clientes..."
        motivo = _h.escape(dg.get("motivo_texto") or "não há oportunidades acima do limiar no horizonte")
        out = [f"Não há percentual de dupla contagem para as oportunidades acima de {lim}% de probabilidade: "
               f"{motivo}. A previsão não soma as oportunidades (variante base)."]
    if dg:
        out.append(f"Funil no corte: {_n(dg.get('vivos_no_corte'))} negócios vivos; {_n(dg.get('vivos_acima_limiar'))} "
                   f"acima de {lim}%; {_n(dg.get('vivos_no_limiar'))} exatamente em {lim}% (fora pela regra estrita); "
                   f"{_n(dg.get('negocios_no_horizonte'))} no horizonte, de {_n(dg.get('entidades_no_horizonte'))} "
                   f"clientes ({_n(dg.get('entidades_em_escopo'))} da base), {_r(dg.get('opp_total'))}.")
    return out


def _f(v, nd=0):
    if v is None or pd.isna(v) or not np.isfinite(float(v)):
        return None
    return round(float(v), nd)


def _ratear_churn(cli: pd.DataFrame, tot: pd.DataFrame) -> pd.DataFrame:
    """T120: o nível cliente vem sem churn (forecast_vendas); rateia o churn do total pela base (recorrente + não
    recorrente) de cada cliente no mês e reescala p10/p50/p90 para que a soma dos clientes bata com o total. Assim o
    filtro por país/laboratório com tudo marcado dá o mesmo total que sem filtro (antes: R$ 6,46 mi → 6,65 mi)."""
    if not len(cli) or not len(tot):
        return cli
    cli = cli.copy()
    base = cli["recorrente_base"].fillna(0) + cli["nao_recorrente"].fillna(0)
    soma_base = base.groupby(cli["periodo"]).transform("sum")
    t = tot.groupby("periodo")[["churn", "faturamento_p10", "faturamento_p50", "faturamento_p90"]].sum()
    cli["churn"] = (cli["periodo"].map(t["churn"]).fillna(0) * (base / soma_base.where(soma_base > 0))).fillna(0.0)
    for c in ("faturamento_p10", "faturamento_p50", "faturamento_p90"):
        soma = cli.groupby("periodo")[c].transform("sum")
        fator = (cli["periodo"].map(t[c]) / soma.where(soma > 0)).fillna(1.0)
        cli[c] = cli[c] * fator
    return cli


def _payload(t: dict) -> dict:
    """Séries do total e de cada segmento (nível segmento) e o cubo segmento × país × laboratório (soma dos clientes,
    com o churn do total rateado pela base de cada um, T120). Só agregados: nenhum cliente vai para a página."""
    fv = t["forecast_vendas"].copy()
    fv["periodo"] = pd.to_datetime(fv["periodo"])
    meses = sorted(fv.loc[fv["nivel"] == "total", "periodo"].unique())
    cols = [c for _, c in COLS]

    def series(g: pd.DataFrame, nd: int = 0) -> dict:
        g = g.groupby("periodo")[cols].sum().reindex(meses, fill_value=0.0)
        return {k: [_f(v, nd) for v in g[c]] for k, c in COLS}

    seg = fv[fv["nivel"] == "segmento"]
    cli = _ratear_churn(fv[fv["nivel"] == "cliente"], fv[fv["nivel"] == "total"])
    ids = cli["entidade_id"].astype(str)
    rc = t.get("resumo_cliente")
    rc = pd.DataFrame(columns=["cliente_id"]) if rc is None else rc
    rc = rc.assign(cliente_id=rc["cliente_id"].astype(str)).drop_duplicates("cliente_id").set_index("cliente_id")
    unicos = pd.Index(ids.unique())

    def atributo(col: str, vazio: str) -> pd.Series:
        s = rc[col] if col in rc else pd.Series(dtype=object)
        return s.reindex(unicos).fillna(vazio).astype(str)

    attr = pd.DataFrame({"seg": atributo("segmento", SEM_SEG), "pais": atributo("pais", SEM_PAIS),
                         "lab": pd.Series(rotulos_lab(rc, unicos), index=unicos, dtype=object)}, index=unicos)
    chaves = [k for k, _ in FILTROS]
    cli = cli.assign(**{k: ids.map(attr[k]).to_numpy() for k in chaves})
    nomes_seg = seg["entidade_id"].astype(str)
    dims = {k: sorted(set(cli[k]) | (set(nomes_seg) if k == "seg" else set()), key=str.lower) for k in chaves}
    pos = {k: {v: i for i, v in enumerate(dims[k])} for k in dims}
    cubo = [{**{k: pos[k][v] for k, v in zip(chaves, chave)}, **series(g, 2)}
            for chave, g in cli.groupby(chaves, sort=True)]
    vm = t.get("vendas_mensal")
    hist = {}
    if vm is not None and len(vm):
        v = vm.assign(periodo=pd.to_datetime(vm["periodo"])).sort_values("periodo").tail(36)
        ini = v.loc[v["faturamento"].fillna(0) > 0, "periodo"].min()      # T129: antes do Protheus não é R$ 0
        r = [None if pd.isna(ini) or p < ini else _f(x) for p, x in zip(v["periodo"], v["faturamento"])]
        hist = {"m": [f"{p:%Y-%m-%d}" for p in v["periodo"]], "r": r,
                "inicio": None if pd.isna(ini) else f"{ini:%Y-%m-%d}"}
    rotulos = {k: ([glossario.segmento(x) for x in v] if k == "seg" else v) for k, v in dims.items()}   # T136
    return {"m": [f"{pd.Timestamp(p):%Y-%m-%d}" for p in meses], "dims": rotulos,
            "filtros": [{"key": k, "label": r} for k, r in FILTROS if len(dims[k]) > 1],
            "total": series(fv[fv["nivel"] == "total"]),
            "ss": [{"seg": pos["seg"][s], **series(g, 2)} for s, g in seg.groupby(nomes_seg, sort=True)],
            "cubo": cubo, "hist": hist}


_JS = r"""<script>(function(){const D=window.ALS_VENDAS,A=window.ALS,C=A.C,G=A.G,esc=A.esc,fi=A.fmtInt;
const K=['p10','p50','p90','rec','nrec','churn'],CHAVES=['seg','pais','lab'],sel={},widgets=[];
CHAVES.forEach(k=>sel[k]=new Set());
const casa=(l,f,fora)=>CHAVES.every(k=>k===fora||!f[k].size||f[k].has(l[k]));
// sem país nem laboratório: total ou nível segmento; com eles: soma dos clientes (churn do total rateado pela base, T120)
function calc(f){const porCli=f.pais.size>0||f.lab.size>0;
 if(!porCli&&!f.seg.size)return D.total;
 const linhas=porCli?D.cubo.filter(l=>casa(l,f)):D.ss.filter(l=>f.seg.has(l.seg));
 const o={};K.forEach(k=>{o[k]=D.m.map((_,i)=>linhas.reduce((a,l)=>a+(l[k][i]||0),0));});return o;}
const soma=(a,n)=>a.slice(0,n).reduce((x,y)=>x+(y||0),0);
const filtrado=()=>CHAVES.some(k=>sel[k].size);
const porCliente=()=>sel.pais.size>0||sel.lab.size>0;
const descricao=()=>D.filtros.filter(f=>sel[f.key].size).map(f=>f.label+': '+[...sel[f.key]].map(v=>D.dims[f.key][v]).join(', ')).join(' · ');
function grafico(o){const tr=[],x=D.m;
 if(!filtrado()&&D.hist.m)tr.push({type:'scatter',mode:'lines+markers',name:'realizado',x:D.hist.m,y:D.hist.r,line:{color:C.real,width:2},marker:{size:4}});
 tr.push({type:'scatter',mode:'lines',name:G.baixo,x,y:o.p10,line:{width:0},showlegend:false,hoverinfo:'skip'});
 tr.push({type:'scatter',mode:'lines',name:G.faixa,x,y:o.p90,fill:'tonexty',fillcolor:C.faixa,line:{width:0}});
 tr.push({type:'scatter',mode:'lines+markers',name:'previsão',x,y:o.p50,line:{color:C.prev,width:2,dash:'dash'},marker:{size:4}});
 A.draw('g-prev',tr,A.layout({height:360,margin:{l:80,r:20,t:10,b:40},xaxis:{type:'date',tickformat:'%b/%y'},yaxis:{title:{text:'R$'}},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom'}}));
 const cp=[{type:'bar',name:'base recorrente',x,y:o.rec,marker:{color:C.navy}},{type:'bar',name:'não recorrente ativo',x,y:o.nrec,marker:{color:C.claro}}];
 if(o.churn.some(v=>v>0))cp.push({type:'bar',name:G.perda,x,y:o.churn.map(v=>-v),marker:{color:C.bad}});
 A.draw('g-comp',cp,A.layout({height:320,barmode:'relative',margin:{l:80,r:20,t:10,b:40},xaxis:{type:'date',tickformat:'%b/%y'},yaxis:{title:{text:'R$'}},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom'}}));}
function tabela(id,k,titulo){const el=document.getElementById(id);
 const linhas=D.dims[k].map((nome,v)=>{if(sel[k].size&&!sel[k].has(v))return null;const o=calc({...sel,[k]:new Set([v])});
  return {nome,a:soma(o.p50,3),b:soma(o.p50,12)};}).filter(l=>l&&(l.a||l.b)).sort((x,y)=>y.b-x.b);
 el.innerHTML=linhas.length?`<table><thead><tr><th>${titulo}</th><th class="r">previsão 3 meses (R$)</th><th class="r">previsão 12 meses (R$)</th></tr></thead><tbody>`
  +linhas.map(l=>`<tr><td>${esc(l.nome)}</td><td class="r">${fi(l.a)}</td><td class="r">${fi(l.b)}</td></tr>`).join('')+'</tbody></table>'
  :'<div class="empty-msg">Sem valores para os filtros selecionados.</div>';}
function cartao(rot,o,n){return `<div class="kpi"><div class="kpi-label">${rot}</div><div class="kpi-value">R$ ${fi(soma(o.p50,n))}</div><div class="kpi-sub">faixa R$ ${fi(soma(o.p10,n))} a R$ ${fi(soma(o.p90,n))}</div></div>`;}
function desenhar(){const o=calc(sel),f=filtrado();
 widgets.forEach(w=>w.atualizar());
 document.getElementById('kpi-total').hidden=f;
 const kf=document.getElementById('kpi-filtro');kf.hidden=!f;
 kf.innerHTML=f?cartao('Faturamento previsto · 3 meses',o,3)+cartao('Faturamento previsto · 12 meses',o,12):'';
 grafico(o);tabela('tab-seg','seg','segmento');tabela('tab-pais','pais','país');tabela('tab-lab','lab','laboratório');
 document.getElementById('rec-nota').textContent=!f?'Mostrando o total.':'Filtros: '+descricao()
  +(porCliente()?'. Soma dos clientes filtrados, com a '+G.perda+' rateada pela base de cada cliente.':'.')
  +' Realizado, mês corrente e R$ por amostra aparecem só sem filtro.';}
// listas com busca; cada uma mostra só o que tem valor sob os outros filtros
function disponiveis(k){const s=new Set(D.cubo.filter(l=>casa(l,sel,k)).map(l=>l[k]));
 if(k==='seg'&&!porCliente())D.ss.forEach(l=>s.add(l.seg));return s;}
function montar(f){const k=f.key,st=sel[k],g=document.createElement('div');g.className='filter-group';
 g.innerHTML=`<label class="field-label" for="flt-${k}">${esc(f.label)}</label><div class="cbx"><button type="button" id="flt-${k}" class="cbx-trigger" aria-expanded="false"></button>
 <div class="cbx-panel"><input type="text" class="cbx-search" placeholder="Buscar…"><div class="cbx-list"></div><div class="cbx-actions"><a>Limpar</a></div></div></div>`;
 document.getElementById('filter-grid').appendChild(g);
 const trig=g.querySelector('.cbx-trigger'),panel=g.querySelector('.cbx-panel'),busca=g.querySelector('.cbx-search'),lista=g.querySelector('.cbx-list');
 function listar(){const q=busca.value.toLowerCase().trim(),d=disponiveis(k);
  const it=D.dims[k].map((_,v)=>v).filter(v=>(d.has(v)||st.has(v))&&D.dims[k][v].toLowerCase().includes(q));
  lista.innerHTML=it.map(v=>`<label class="cbx-item"><input type="checkbox" value="${v}" ${st.has(v)?'checked':''}><span>${esc(D.dims[k][v])}</span></label>`).join('')||'<div class="empty-msg" style="padding:12px">Nenhum item</div>';
  lista.querySelectorAll('input').forEach(cb=>cb.addEventListener('change',()=>{if(cb.checked)st.add(+cb.value);else st.delete(+cb.value);desenhar();}));}
 trig.addEventListener('click',ev=>{ev.stopPropagation();document.querySelectorAll('.cbx-panel.open').forEach(p=>{if(p!==panel)p.classList.remove('open');});
  const aberto=panel.classList.toggle('open');trig.setAttribute('aria-expanded',aberto);if(aberto){busca.value='';listar();}});
 panel.addEventListener('click',ev=>ev.stopPropagation());busca.addEventListener('input',listar);
 g.querySelector('.cbx-actions a').addEventListener('click',()=>{st.clear();desenhar();});
 widgets.push({atualizar(){trig.classList.toggle('has-selection',st.size>0);
  trig.innerHTML=st.size?[...st].slice(0,3).map(v=>`<span class="fchip"><span class="fchip-text">${esc(D.dims[k][v])}</span></span>`).join('')+(st.size>3?`<span class="fchip">+${st.size-3}</span>`:''):'<span class="cbx-placeholder">Todos</span>';
  if(panel.classList.contains('open'))listar();}});}
document.addEventListener('click',()=>document.querySelectorAll('.cbx-panel.open').forEach(p=>p.classList.remove('open')));
D.filtros.forEach(montar);
document.getElementById('btn-limpar').addEventListener('click',()=>{CHAVES.forEach(k=>sel[k].clear());desenhar();});
desenhar();})();</script>"""


def _fora_escopo(t: dict) -> pd.DataFrame | None:
    """Por horizonte (T111): parte do realizado de novos/reativados e viés da regra contra o faturamento total, dos
    pares do backtest (`realizado` = base em escopo, `realizado_total`). None sem pares ou sem as colunas."""
    bt = t.get("backtest_vendas")
    if bt is None or not len(bt) or not {"realizado_total", "previsto", "realizado"} <= set(bt.columns):
        return None
    g = bt.groupby("h")[["previsto", "realizado", "realizado_total"]].sum()
    g = g[g["realizado_total"] > 0]
    if g.empty:
        return None
    return pd.DataFrame({"horizonte": g.index.astype(int), "pct_fora_escopo": 1 - g["realizado"] / g["realizado_total"],
                         "bias_total_pct": (g["previsto"] - g["realizado_total"]) / g["realizado_total"]}
                        ).reset_index(drop=True)


def aviso_escopo(t: dict) -> str | None:
    """Frase da D44 ("medir certo + avisar"): a regra cobre só a base; erro na base, peso de novos/reativados e viés
    contra o total, médias do backtest. None sem os pares do backtest."""
    fe = _fora_escopo(t)
    btm = t.get("backtest_vendas_metricas")
    if fe is None or btm is None or not len(btm) or "bias_pct" not in btm:
        return None
    b_base, fora, b_tot = float(btm["bias_pct"].mean()), float(fe["pct_fora_escopo"].mean()), float(
        fe["bias_total_pct"].mean())
    lado = "acima" if b_tot < 0 else "abaixo"
    return (f"A previsão cobre só a base de clientes (recorrentes e não recorrentes ativos) e é plana mês a mês. "
            f"No {glossario.TESTE_PASSADO}, dentro da base, ela errou {_pct(b_base, 1, True)} em média; novos e "
            f"reativados, que ficam fora da previsão, foram ~{_pct(fora)} do faturamento. Contra o faturamento total, "
            f"o desvio foi {_pct(b_tot, 1, True)}: o realizado tende a ficar {lado} da previsão.")


LIMIAR_SAZONAL = avisos.LIMIAR_SAZONAL     # T120; T125: definido no helper comum


def aviso_sazonal(t: dict, limiar: float = LIMIAR_SAZONAL) -> str | None:
    """T120: a previsão é plana (D44), mas há meses historicamente fracos ou fortes (dez/25 faturou R$ 4,93 mi contra
    média de ~R$ 6,9 mi). T125: a conta é a do helper comum aos dois KPIs (`avisos.meses_fora_do_padrao`): para os 3
    primeiros meses previstos, o mesmo mês do ano anterior contra a média dos 12 meses fechados (antes do corte)
    mais recentes; acima de `limiar` de desvio, diz que o realizado tende a ficar abaixo/acima do p50.
    None sem histórico ou sem desvio."""
    fv, vm = t.get("forecast_vendas"), t.get("vendas_mensal")
    if fv is None or not len(fv) or vm is None or len(vm) < 12:
        return None
    tot = fv[fv["nivel"] == "total"].assign(periodo=lambda x: pd.to_datetime(x["periodo"])).sort_values("periodo")
    corte = pd.to_datetime(fv["data_corte"]).max()
    v = vm.assign(periodo=pd.to_datetime(vm["periodo"])).sort_values("periodo").set_index("periodo")["faturamento"]
    saz = avisos.meses_fora_do_padrao(v[v.index < corte], tot.set_index("periodo")["faturamento_p50"], limiar)
    if saz is None:
        return None
    partes = [f"{_mes(m['mes_aa'])} faturou {_r(m['real_aa'])} ({_pct(m['desvio'], 0, True)} sobre a média), contra "
              f"{_r(m['prev'])} previstos para {_mes(m['mes'])}" for m in saz["meses"]]
    return (f"Sazonalidade: a previsão é plana mês a mês, mas {'; '.join(partes)}. A média dos últimos 12 meses é "
            f"{_r(saz['media'])}; nesses meses o realizado tende a ficar {saz['lado']} da previsão.")


def frase_recorrente(t: dict) -> str | None:
    """T125: "recorrente" no faturamento é a classe do Forecast 27 (Protheus), não a do S360 do consumo."""
    vc = t.get("vendas_classes")
    if vc is None or not len(vc) or "classe" not in vc:
        return None
    n = int(vc.loc[vc["classe"].astype(str) == "recorrente", "clientes"].sum())
    return (f"\"Recorrente\" aqui é a classe da {avisos.ORIGEM_CLASSE['vendas']}, calculada sobre o faturamento do "
            f"Protheus: {n} clientes faturaram em pelo menos 6 dos últimos 12 meses, o último nos últimos 90 dias. "
            f"No relatório de consumo, \"recorrente\" é a classe do {avisos.ORIGEM_CLASSE['consumo']} (mesma regra "
            "sobre as amostras), com outro universo de clientes: os dois números não se comparam.")


def frase_churn(t: dict) -> str | None:
    """T129: o churn do componente (perda esperada, Forecast 27) e o da tabela de classes (o que já parou) são bases
    diferentes: R$ 183 mil/mês × R$ 222 mil/mês na rodada de 01/12. None sem as duas tabelas."""
    fv, vc = t.get("forecast_vendas"), t.get("vendas_classes")
    if fv is None or not len(fv) or vc is None or not len(vc) or "classe" not in vc:
        return None
    tot, ch = fv[fv["nivel"] == "total"], vc[vc["classe"].astype(str) == "churn"]
    if not len(tot) or not len(ch):
        return None
    return (f"Duas perdas, duas bases. R$ {_mil(tot['churn'].iloc[0])} por mês é a perda esperada com "
            f"{glossario.CLIENTES_PERDIDOS} (média histórica da {glossario.PLANILHA}, descontada da base). "
            f"R$ {_mil(ch['receita_mensal'].sum())} por mês é o que os {_n(ch['clientes'].sum())} clientes que já "
            "pararam faturavam (últimos 12 meses ÷ 12, tabela de classes). Uma é previsão; a outra, o que já parou: "
            "não se somam nem se comparam.")


def comparacao_12m(t: dict) -> dict | None:
    """T129: previsão de 12 meses contra o realizado dos últimos 12 meses em duas leituras. Total: tudo que o Protheus
    faturou (inclui novos e reativados, fora da regra, D3). Mesma base: só recorrentes e não recorrentes ativos
    (`vendas_classes.em_escopo`), o que a previsão cobre. None sem previsão ou sem histórico."""
    fv, vm = t.get("forecast_vendas"), t.get("vendas_mensal")
    if fv is None or not len(fv) or vm is None or not len(vm):
        return None
    tot = fv[fv["nivel"] == "total"].assign(periodo=lambda x: pd.to_datetime(x["periodo"])).sort_values("periodo")
    prev = float(tot.head(12)["faturamento_p50"].sum())
    real = float(vm.assign(periodo=pd.to_datetime(vm["periodo"])).sort_values("periodo").tail(12)["faturamento"].sum())
    if not real:
        return None
    esc = None
    vc = t.get("vendas_classes")
    if vc is not None and len(vc) and {"em_escopo", "receita_12m"} <= set(vc):
        esc = float(vc.loc[vc["em_escopo"].astype(bool), "receita_12m"].sum()) or None
    return {"prev": prev, "real_total": real, "var_total": prev / real - 1, "real_escopo": esc,
            "var_escopo": None if esc is None else prev / esc - 1}


def _nota_sem_cadastro(pay: dict) -> str | None:
    """T129: "sem país" e "sem laboratório" são opções do filtro; com elas, as opções de cada filtro somam o total."""
    tot = float(sum(v or 0 for v in pay["total"]["p50"][:12]))
    if not tot:
        return None
    partes = []
    for k, rot in (("pais", SEM_PAIS), ("lab", SEM_LAB)):
        if rot in pay["dims"][k]:
            i = pay["dims"][k].index(rot)
            v = sum((x or 0) for c in pay["cubo"] if c[k] == i for x in c["p50"][:12])
            partes.append(f"\"{rot}\" é {_pct(v / tot)} da previsão de 12 meses")
    return ("; ".join(partes) + ". São opções dos filtros de país e laboratório: as opções de cada filtro somam o "
            "total.") if partes else None


def _nota_historico(pay: dict) -> str | None:
    ini = (pay.get("hist") or {}).get("inicio")
    return (f"O realizado começa em {_mes(pd.Timestamp(ini))}, quando o Protheus entra; antes disso o gráfico fica "
            "vazio (não é R$ 0).") if ini and ini > pay["hist"]["m"][0] else None


def _leitura_base(c: dict | None) -> str:
    """Segunda leitura do card de 12 meses: contra o realizado da mesma base da previsão (T129)."""
    if not c or c["var_escopo"] is None:
        return ""
    return (f"{_pct(c['var_escopo'], 1, True)} vs {_r(c['real_escopo'])} da mesma base (sem novos, reativados e "
            "parados)")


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
                  (f"{_pct(p12['faturamento_p50'].sum() / r12 - 1, 1, True)} vs últimos 12 meses (total, com novos e "
                   "reativados)" if r12 else ""),
                  _leitura_base(comparacao_12m(t)) if r12 else "")]
    if r12:
        cards.append(_kpi("Faturamento realizado · 12 meses", _r(r12),
                          f"{_pct(r12 / r12a - 1, 1, True)} vs 12 meses anteriores" if r12a else ""))
    mc = t.get("mes_corrente")
    if mc and mc.get("faturado_mes") is not None and len(tot):
        leitura = pd.Timestamp(mc["data_leitura"])
        mes_lido = leitura.normalize().replace(day=1)
        linha = tot[tot["periodo"] == mes_lido]      # T120: só compara com a previsão do próprio mês da leitura
        prev_mes = float(linha["faturamento_p50"].iloc[0]) if len(linha) else None
        if prev_mes:
            sub = f"{_pct(mc['faturado_mes'] / prev_mes)} do previsto para o mês ({_r(prev_mes)})"
        else:
            sub = (f"{_mes(mes_lido)} sem previsão nesta rodada; a previsão começa em {_mes(tot['periodo'].iloc[0])}"
                   if mes_lido < tot["periodo"].iloc[0] else f"{_mes(mes_lido)} sem previsão nesta rodada")
        cards.append(_kpi(f"Mês corrente (até {leitura:%d/%m})", _r(mc["faturado_mes"]), sub))
    pr = t.get("vendas_parametros")
    if pr is not None and len(pr):
        f = pr[pr["alvo"] == "faturamento"]
        if len(f):
            cards.append(_kpi("R$ por amostra (12 meses)", _r(f["receita_por_amostra"].iloc[0]),
                              f"mediana por cliente {_r(f['mediana_por_entidade'].iloc[0])}"))
    pay = _payload(t)
    nota_sem, nota_hist = _nota_sem_cadastro(pay), _nota_historico(pay)
    filtro = ("<div class='filter-bar'><div class='filter-head'><h3>Filtros</h3><div class='filter-actions'>"
              "<button type='button' class='btn btn-sm' id='btn-limpar'>Limpar todos</button></div></div>"
              "<div class='filter-grid' id='filter-grid'></div></div>")
    corpo = [
        "<header class='top'><div class='eyebrow'>ALS OilModel · vendas (KPI 2) · executivo</div>"
        f"<h1>Faturamento previsto · corte {corte:%d/%m/%Y}</h1></header>",
        filtro,
        _sec("Visão geral", "<p class='muted' id='rec-nota'></p><div class='kpi-row' id='kpi-total'>" + "".join(cards)
             + "</div><div class='kpi-row' id='kpi-filtro' hidden></div><div class='purpose'><b>Como ler</b><ol>"
             f"<li>Previsão = regra da {glossario.PLANILHA_NOME}, calculada com os dados: faturamento dos clientes "
             "recorrentes e não recorrentes ativos, menos a perda média com clientes perdidos. Novos e reativados "
             "ficam fora.</li>"
             f"<li>{glossario.FAIXA.capitalize()}: o quanto a regra errou nos últimos 12 meses "
             f"({glossario.TESTE_PASSADO}), aplicado à previsão.</li>"
             + (f"<li>{_h.escape(aviso_escopo(t))}</li>" if aviso_escopo(t) else "")
             + (f"<li>{_h.escape(aviso_sazonal(t))}</li>" if aviso_sazonal(t) else "") +
             "<li>Use os filtros para combinar segmento, país e laboratório principal do cliente. O realizado aparece só "
             "sem filtro.</li>"
             + (f"<li>{_h.escape(nota_sem)}</li>" if nota_sem else "")
             + (f"<li>{_h.escape(nota_hist)}</li>" if nota_hist else "") + "</ol></div>", "sec-geral"),
        _sec("Previsão mensal", viz_als.figura("g-prev", "Faturamento mensal: realizado e previsão", [],
                                                nota=f"R$ por mês; área laranja = {glossario.FAIXA}")
             + viz_als.figura("g-comp", "Componentes da previsão", [],
                              nota=f"base recorrente + não recorrente − {glossario.PERDA_CLIENTES}", altura=320)),
        _sec("Por segmento", "<div class='scroll' id='tab-seg'></div>"),
        _sec("Por país", "<div class='scroll' id='tab-pais'></div><p class='muted'>Soma dos clientes de cada país (país "
             "pelo cadastro do S360). O faturamento vem do Protheus (Brasil, em R$): países sem ligação com o Protheus "
             "aparecem sem valor ou não aparecem.</p>"),
        _sec("Por laboratório", "<div class='scroll' id='tab-lab'></div><p class='muted'>Laboratório = o que mais "
             "processou amostras do cliente em 12 meses; todo o faturamento do cliente conta nele.</p>"),
    ]
    corpo.append(f"<footer>Fonte: <code>{_h.escape(fonte or 'tabelas als_fc_* da Gold')}</code>. Sem EBIT: não há "
                 "fonte de custo.</footer>")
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
             f"<h1>Previsão de faturamento · corte {corte:%d/%m/%Y}</h1><div class='chips'>"
             f"<span class='chip neutral'>versão do modelo <code>{_h.escape(versao)}</code></span></div></header>"]
    if cob:
        corpo.append(_sec("Ponte e cobertura", li([
            f"Faturamento de 12 meses: {_r(cob.get('faturamento_12m'))}; amostras: {_mil(cob.get('amostras_12m'))}.",
            f"{_pct(cob.get('pct_faturamento_com_entidade'))} do faturamento casa com um cliente da ponte.",
            f"{_pct(cob.get('pct_faturamento_de_quem_tem_amostras'))} do faturamento vem de quem também envia amostras.",
            f"CFOP excluídos (remessas): {_r(cob.get('cfop_excluido_12m'))} em 12 meses."])))
        itens = itens_h1(cob)
        if itens:
            corpo.append(_sec("H1 · oportunidades do Zoho (hipótese 1: dupla contagem)", li(itens)))
    comp = tot.assign(mês=[_mes(p) for p in tot["periodo"]])
    comp = comp[[c for c in ("mês", "recorrente_base", "nao_recorrente", "churn", "var_mercado", "faturamento_p10",
                             "faturamento_p50", "faturamento_p90") if c in comp]]   # componente ausente não derruba
    comp = comp.rename(columns=COMPONENTES)
    corpo.append(_sec("Componentes do total", f"<p class='muted'>Regra da {glossario.PLANILHA_NOME}: base recorrente "
                      f"+ não recorrente − {glossario.PERDA_CLIENTES} + variação de mercado.</p>" + _tab_html(comp)))
    for nome, titulo in (("vendas_parametros", "R$ por amostra (12 meses)"),
                         ("vendas_classes", f"Classes de cliente ({avisos.ORIGEM_CLASSE['vendas']})")):
        df = t.get(nome)
        if df is not None and len(df):
            df = df.drop(columns=[c for c in ("data_corte",) if c in df])
            if "pct_receita" in df:          # T112: fração (0,7) saía crua; em percentual
                df = df.assign(pct_receita=df["pct_receita"].map(_pct_auto))
            if "em_escopo" in df:
                df = df.assign(em_escopo=df["em_escopo"].map(lambda v: "—" if pd.isna(v) else ("sim" if v else "não")))
            if "classe" in df:               # T136: rótulos do glossário
                df = df.assign(classe=df["classe"].map(lambda v: glossario.CLASSES.get(str(v), str(v))))
            if "alvo" in df:
                df = df.assign(alvo=df["alvo"].map(lambda v: {"analise": "análise"}.get(str(v), str(v))))
            df = df.rename(columns={**_PARAMETROS, **_CLASSES_COLS})
            nota = " ".join(x for x in (frase_recorrente(t), frase_churn(t)) if x) if nome == "vendas_classes" else None
            corpo.append(_sec(titulo, _tab_html(df) + (f"<p class='muted'>{_h.escape(nota)}</p>" if nota else "")))
    btm = t.get("backtest_vendas_metricas")
    bt = t.get("backtest_vendas")
    if btm is not None and len(btm):
        cols = ["horizonte", "n", "wape", "bias_pct", "cobertura"] + (["pct_fora_escopo"] if "pct_fora_escopo" in btm
                                                                      else [])
        tab = btm[cols].assign(
            wape=lambda x: x["wape"].map(_pct), bias_pct=lambda x: x["bias_pct"].map(lambda v: _pct(v, 1, True)),
            cobertura=lambda x: x["cobertura"].map(_pct))
        if "pct_fora_escopo" in tab:         # T111: parte do realizado de novos/reativados (fora da regra)
            tab = tab.assign(pct_fora_escopo=tab["pct_fora_escopo"].map(_pct_auto)).rename(
                columns={"pct_fora_escopo": "realizado fora do escopo"})
        fe = _fora_escopo(t)
        if fe is not None and "realizado fora do escopo" not in tab:   # D44: dos pares do backtest
            tab = tab.merge(fe.assign(pct_fora_escopo=fe["pct_fora_escopo"].map(_pct),
                                      bias_total_pct=fe["bias_total_pct"].map(lambda v: _pct(v, 1, True))),
                            on="horizonte", how="left").rename(columns={
                "pct_fora_escopo": "realizado fora do escopo", "bias_total_pct": "viés contra o total",
                "bias_pct": "viés na base"})
        fig = ""
        if bt is not None and len(bt):
            b = bt[bt["h"] == 1].assign(periodo=lambda x: pd.to_datetime(x["periodo"])).sort_values("periodo")
            fig = viz_als.figura("g-bt", f"{glossario.TESTE_PASSADO.capitalize()} (1 mês à frente): previsto × realizado", [
                {"type": "scatter", "mode": "lines+markers", "name": "realizado (base)" if "realizado_total" in b
                 else "realizado", "x": [f"{p:%Y-%m-%d}" for p in b["periodo"]],
                 "y": [_f(v) for v in b["realizado"]], "line": {"color": C["navy"]}},
                *([{"type": "scatter", "mode": "lines", "name": "realizado total (com novos e reativados)",
                    "x": [f"{p:%Y-%m-%d}" for p in b["periodo"]], "y": [_f(v) for v in b["realizado_total"]],
                    "line": {"color": C["navy"], "dash": "dot", "width": 1}}] if "realizado_total" in b else []),
                {"type": "scatter", "mode": "lines+markers", "name": "previsto", "x": [f"{p:%Y-%m-%d}" for p in b["periodo"]],
                 "y": [_f(v) for v in b["previsto"]], "line": {"dash": "dash"}}],
                {"xaxis": {"type": "date", "tickformat": "%b/%y"}, "yaxis": {"title": {"text": "R$"}}}, altura=300)
        corpo.append(_sec(f"{glossario.TESTE_PASSADO.capitalize()} da regra", _tab_html(tab.rename(columns=_BACKTEST_COLS))
                          + fig + "<p class='muted'>Origem móvel nos 12 meses anteriores ao corte: a cada mês, a regra "
                          "prevê os meses seguintes só com o que se sabia até ali. WAPE = "
                          f"{glossario.SIGLAS['WAPE']}. A faixa provável (p10–p90) usa os quantis 10 e 90 de realizado "
                          "÷ previsto.</p>"))
    corpo.append(_sec("Limitações", li([
        "EBIT fora: não há fonte de custo (D2).",
        aviso_escopo(t) or "Novos e reativados fora do escopo (D3); a previsão é da base atual.",
        *([aviso_sazonal(t)] if aviso_sazonal(t) else []),
        f"A {glossario.PERDA_CLIENTES} é agregada: rateada entre segmentos pela base de cada um e fora do nível "
        "cliente da Gold; no executivo, o filtro por país/laboratório rateia a perda do total pela base de cada "
        "cliente (T120).",
        "Faturamento do Protheus (Brasil, em R$). Clientes de Chile, México, Tchéquia e Turquia sem ponte com o "
        "Protheus não têm faturamento aqui (H7, consultas 9–11 do doc 27).",
        "Variação de mercado = 0 (sem fonte automática)."])))
    corpo.append(f"<footer>Fonte: {_h.escape(fonte or 'tabelas als_fc_* da Gold')}.</footer>")
    return layout_als.pagina("Vendas · técnico", "".join(corpo), eyebrow="ALS OilModel · vendas",
                             data=f"Corte {corte:%d/%m/%Y}", head=_head(t, fv),
                             scripts=viz_als.JS_BASE + viz_als.INICIAR)


def ler(spark=None, schema_gold: str | None = None, pasta: str | Path | None = None) -> tuple[dict, str]:
    """Tabelas do R3/R4 pelo leitor da T86 (Gold, senão parquet; D40: sem semântico), mais os extras de
    `saida/vendas/` (backtest e cobertura)."""
    from src.serving import leitor_gold
    t, origem = leitor_gold.ler(TABELAS, spark=spark, schema_gold=schema_gold, pasta=pasta)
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
