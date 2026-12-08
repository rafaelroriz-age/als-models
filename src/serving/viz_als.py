"""Visualização padrão dos relatórios (padrão ALS, extraído de relatorio_entrada_producao.html): Plotly embutido na
página, paleta validada da referência, layout base, locale pt-BR e ajuste de largura para imprimir em A4.

- `CORES` é a fonte única das cores (vai para o JS como JSON): realizado em azul ALS, previsão em laranja, faixa
  p10–p90 em laranja claro, potencial em cinza-azulado; mapas de calor numa escala de um só tom (azul).
- `head()` vai no <head> da página (`layout_als.pagina(head=...)`): a biblioteca Plotly **embutida** (T97, docs_fabric/29
  §D.3), lida do pacote Python `plotly` instalado (no Fabric e local), para o relatório abrir com gráficos sem internet
  e sem depender da CDN liberada no proxy (≈ 4,7 MB por arquivo). Sem o pacote, cai para a CDN (`HEAD`).
  `para_notebook(html)` troca o Plotly embutido pela CDN só para exibir no notebook (`displayHTML`), sem pesar a saída.
- `JS_BASE` define `window.ALS` (formatação, `draw`, `layout`, gráficos estáticos, impressão e `G`, os rótulos do
  glossário único, T136) e precisa vir antes dos scripts de cada relatório.
- `figura(...)` monta um bloco de gráfico estático (traços e layout em JSON, desenhados no carregamento): é o que o
  relatório técnico usa. O executivo desenha os mesmos blocos pelo JS, a partir dos filtros.
Se a biblioteca não carregar, cada gráfico mostra o aviso no lugar e as tabelas continuam legíveis.
"""
from __future__ import annotations

import html as _h
import json
import re
from functools import lru_cache

from src.serving import glossario

PLOTLY_URL = "https://cdn.plot.ly/plotly-2.35.2.min.js"
HEAD = f'<script src="{PLOTLY_URL}" charset="utf-8"></script>'   # fallback sem o pacote `plotly`
_MARCA_EMBUTIDO = '<script id="plotly-embutido" charset="utf-8">'


@lru_cache(maxsize=1)
def plotly_js() -> str | None:
    """Código da biblioteca Plotly do pacote Python instalado (None se o pacote não existir)."""
    try:
        from plotly.offline import get_plotlyjs  # noqa: PLC0415 - opcional
    except Exception:  # noqa: BLE001
        return None
    js = get_plotlyjs()
    return re.sub(r"</(script)", r"<\\/\1", js, flags=re.I)   # nunca fecha a tag <script> antes da hora


def head() -> str:
    """<head> dos relatórios: Plotly embutido (abre sem internet); sem o pacote `plotly`, a CDN."""
    js = plotly_js()
    return f"{_MARCA_EMBUTIDO}{js}</script>" if js else HEAD


def origem_plotly() -> str:
    """Texto curto para o log do notebook: de onde vem a biblioteca de gráficos."""
    js = plotly_js()
    if not js:
        return f"CDN ({PLOTLY_URL}): o pacote plotly não está instalado; o relatório precisa de internet"
    m = re.search(r"plotly\.js v([\d.]+)", js[:300])
    return f"embutido (plotly.js {m.group(1) if m else '?'}, {len(js) // 1024} KB)"


def para_notebook(pagina: str) -> str:
    """Mesma página com o Plotly da CDN no lugar do embutido (só para `displayHTML`; o arquivo gravado não muda)."""
    i = pagina.find(_MARCA_EMBUTIDO)
    if i < 0:
        return pagina
    j = pagina.find("</script>", i)
    return pagina[:i] + HEAD + pagina[j + len("</script>"):]

CORES = {
    "real": "#0057B8", "prev": "#D97941", "faixa": "rgba(217,121,65,.18)", "pot": "#546E7A", "navy": "#003DA5",
    "claro": "#86B6EF", "ok": "#1d7a46", "warn": "#9a6200", "bad": "#b3302f", "grade": "#E1E5EB", "neutro": "#9AA3AF",
    "heat": [[0, "#DCE8F8"], [0.35, "#86B6EF"], [0.7, "#0057B8"], [1, "#00224F"]],
    "paleta": ["#003DA5", "#F28E00", "#2CA02C", "#D62728", "#8E44AD", "#17BECF", "#8C564B", "#E377C2", "#7F7F7F",
               "#BCBD22", "#1B3A5C", "#D4A017", "#00838F", "#CD5C5C", "#5B8C5A", "#546E7A"],
}


def _json(obj) -> str:
    """JSON seguro dentro de <script> (sem `</` que fecharia a tag)."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")


JS_BASE = ("<script>window.ALS=(function(){'use strict';const C=" + _json(CORES) + ",G="
           + json.dumps(glossario.ROTULOS_JS, ensure_ascii=False) + r""";
const LOC='pt-BR',MES=['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'];
const ok=v=>v!=null&&isFinite(v);
const fmtInt=v=>ok(v)?Math.round(v).toLocaleString(LOC):'—';
const fmtPct=(v,sinal)=>ok(v)?((sinal&&v>0?'+':'')+Math.round(100*v).toLocaleString(LOC)+'%'):'—';
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const mesAno=iso=>MES[+iso.slice(5,7)-1]+'/'+iso.slice(2,4);
const fmtData=iso=>iso?iso.slice(8,10)+'/'+iso.slice(5,7)+'/'+iso.slice(0,4):'—';
function registerLocale(){if(!window.Plotly)return;const cap=s=>s.charAt(0).toUpperCase()+s.slice(1);
const months=[],short=[],days=[],sdays=[];for(let m=0;m<12;m++){const d=Date.UTC(2000,m,1);
months.push(cap(new Intl.DateTimeFormat(LOC,{month:'long',timeZone:'UTC'}).format(d)));short.push(cap(MES[m]));}
for(let i=0;i<7;i++){const d=Date.UTC(2000,0,2+i);days.push(cap(new Intl.DateTimeFormat(LOC,{weekday:'long',timeZone:'UTC'}).format(d)));
sdays.push(cap(new Intl.DateTimeFormat(LOC,{weekday:'short',timeZone:'UTC'}).format(d).replace('.','')));}
Plotly.register({moduleType:'locale',name:LOC,dictionary:{},format:{months,shortMonths:short,days,shortDays:sdays,decimal:',',thousands:'.'}});}
const cfg=()=>({responsive:true,displaylogo:false,locale:LOC,modeBarButtonsToRemove:['select2d','lasso2d','autoScale2d','toggleSpikelines']});
const FONT='Avenir Next, Segoe UI, Arial, sans-serif';
function layout(extra){const y={gridcolor:C.grade,zeroline:false,rangemode:'tozero',separatethousands:true,tickformat:',d'};
const o=Object.assign({margin:{l:60,r:20,t:10,b:40},font:{family:FONT,size:12,color:'#1A1A1A'},
paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',separators:',.',legend:{orientation:'h',y:-0.18},
hoverlabel:{font:{family:FONT}}},extra||{});o.yaxis=Object.assign({},y,(extra&&extra.yaxis)||{});return o;}
const SEM_PLOTLY='Gráfico indisponível: o navegador não carregou a biblioteca de gráficos (precisa de internet). Os números estão nas tabelas.';
function draw(el,traces,lay,vazio){if(typeof el==='string')el=document.getElementById(el);if(!el)return;
if(!window.Plotly){el.innerHTML='<div class="empty-msg">'+esc(SEM_PLOTLY)+'</div>';return;}
if(!traces||!traces.length){Plotly.purge(el);el.innerHTML='<div class="empty-msg">'+esc(vazio||'Sem dados para os filtros selecionados.')+'</div>';return;}
if(el.querySelector('.empty-msg'))el.innerHTML='';Plotly.react(el,traces,lay,cfg());}
function renderStatic(){document.querySelectorAll('script[type="application/json"][data-plot]').forEach(s=>{
const d=JSON.parse(s.textContent);draw(s.dataset.plot,d.data,layout(d.layout));});}
async function gunzipJson(id){const b64=document.getElementById(id).textContent.trim();const bin=atob(b64);
const bytes=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);
const st=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));return JSON.parse(await new Response(st).text());}
const PRINT_W=670,PRINT_H=269*96/25.4,PRINT_EXTRA=110;
function setupPrint(){const plots=()=>[...document.querySelectorAll('.plot')].filter(el=>el.data&&el.offsetParent);
window.addEventListener('beforeprint',()=>plots().forEach(el=>{const h=(el._fullLayout&&el._fullLayout.height)||el.offsetHeight;
const b=el.closest('.chart-block');if(b)b.classList.toggle('print-tall',h+PRINT_EXTRA>PRINT_H);Plotly.relayout(el,{width:PRINT_W});}));
window.addEventListener('afterprint',()=>plots().forEach(el=>Plotly.relayout(el,{width:null}).then(()=>Plotly.Plots.resize(el))));}
function iniciar(){if(window.Plotly){registerLocale();setupPrint();}renderStatic();}
return {C,G,ok,fmtInt,fmtPct,esc,mesAno,fmtData,layout,draw,gunzipJson,iniciar,MES};})();</script>""")


def figura(pid: str, titulo: str, traces: list[dict], layout: dict | None = None, nota: str = "",
           altura: int = 340) -> str:
    """Bloco de gráfico estático (padrão `.chart-block` da referência): título, nota e o Plotly desenhado no load."""
    lay = {"height": altura, **(layout or {})}
    sub = f'<p class="chart-sub">{_h.escape(nota)}</p>' if nota else ""
    return (f'<figure class="chart-block"><div class="chart-head"><figcaption>{_h.escape(titulo)}</figcaption></div>'
            f'{sub}<div class="plot" id="{pid}" style="min-height:{altura}px"></div>'
            f'<script type="application/json" data-plot="{pid}">{_json({"data": traces, "layout": lay})}</script></figure>')


INICIAR = "<script>window.ALS.iniciar();</script>"
