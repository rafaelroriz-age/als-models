"""Layout padrão dos relatórios HTML do projeto (padrão ALS, extraído de relatorio_entrada_producao.html).

Cabeçalho fixo com logo + título + botão de PDF, navegação por seções, `main` de 1320px, seções em cartão com
título sublinhado em azul ALS, caixa de propósito, linha de KPIs, capa de impressão (A4). Só tema claro.
Os geradores (`src/serving/relatorio_html.py` = relatório técnico, `src/serving/relatorio_executivo.py` = relatório
executivo, `scripts/relatorio_rodada.py`, `src/serving/auditoria_html.py`, `scripts/extrair_relatorio.py`) montam o corpo
e chamam `pagina(...)`; as classes de componente (tabela, chip, barras, SVG) ficam em `CSS_COMPONENTES` e as do painel
interativo da referência (filtros com busca, blocos de gráfico Plotly, seletor de granularidade, KPIs) em `CSS_PAINEL`.

Logo: o repositório é público, então o PNG não é versionado. `LOGO_PNG_B64` fica com o marcador `__LOGO__`; o pacote de
colagem (scripts/fabric_bundle.py) troca o marcador pelo arquivo local `data/assets/logo_als.png` (fora do git) e, rodando
local, `pagina` lê o mesmo arquivo. Sem o arquivo, o cabeçalho mostra o texto "ALS" no lugar da imagem.
"""
from __future__ import annotations

import base64
import html as _h
import re
from pathlib import Path

LOGO_PNG_B64 = "__LOGO__"
LOGO_LOCAL = Path(__file__).resolve().parents[2] / "data" / "assets" / "logo_als.png"

CSS_BASE = """
:root{--als-navy:#003DA5;--als-accent:#0057B8;--text:#1A1A1A;--muted:#6B7280;--section-bg:#F5F7FA;--card-bg:#FFFFFF;
--border:#E1E5EB;--zebra:#FAFBFC;--hover:#EEF3FA;
--bg:var(--section-bg);--panel:var(--card-bg);--fg:var(--text);--line:var(--border);--soft:var(--section-bg);
--accent:var(--als-navy);--accent-soft:#E6EEF9;--ok:#1d7a46;--ok-soft:#e3f2e8;--warn:#9a6200;--warn-soft:#FFF7E6;
--bad:#b3302f;--bad-soft:#f9e3e2;--s1:#0057B8;--s2:#eb6834;--s3:#1baf7a;--s4:#eda100;--s5:#6250d6;--ink:#1A1A1A;
--f-display:"Avenir Next","Avenir","Segoe UI","Helvetica Neue",Arial,sans-serif;--f-body:var(--f-display);
--f-mono:ui-monospace,"Cascadia Mono",Consolas,monospace}
*{box-sizing:border-box}html,body{margin:0;padding:0}
body{font-family:var(--f-body);color:var(--text);background:var(--section-bg);line-height:1.5;font-size:14px}
.app-header{position:sticky;top:0;z-index:100;background:#fff;border-bottom:2px solid var(--als-navy);box-shadow:0 2px 4px rgba(0,0,0,.04)}
.site-header{display:flex;align-items:center;justify-content:space-between;padding:14px 26px;gap:16px}
.hdr-title{display:flex;align-items:center;gap:14px}.hdr-logo{height:44px;width:auto;display:block}
.site-header h1{margin:0;font-size:22px;font-weight:700;color:var(--als-navy)}
.hdr-controls{display:flex;align-items:center}
.btn{padding:7px 14px;background:#fff;color:var(--als-navy);border:1px solid var(--als-navy);border-radius:6px;font-weight:600;cursor:pointer;font-size:13px;font-family:inherit}
.btn:hover{background:var(--als-accent);color:#fff;border-color:var(--als-accent)}
.btn-primary{background:var(--als-navy);color:#fff}
.top-nav{background:#fff;border-top:1px solid var(--border);padding:8px 26px;display:flex;gap:12px;flex-wrap:wrap;overflow-x:auto;font-size:13px}
.top-nav a{text-decoration:none;color:var(--muted);padding:6px 12px;border-radius:4px;white-space:nowrap;font-weight:500}
.top-nav a:hover{background:var(--hover);color:var(--als-navy)}.top-nav a.active{background:var(--als-navy);color:#fff}
section[id]{scroll-margin-top:130px}
main{max-width:1320px;margin:0 auto;padding:22px}
main>section,main>header.top{background:var(--card-bg);border:1px solid var(--border);border-radius:10px;padding:22px 28px;margin-bottom:22px;box-shadow:0 1px 3px rgba(0,0,0,.04)}
main>section>h2{margin:0 0 14px 0;padding-bottom:10px;font-size:19px;font-weight:700;color:var(--als-navy);display:flex;gap:10px;align-items:baseline;background:linear-gradient(var(--als-navy),var(--als-navy)) left bottom/54px 3px no-repeat}
h1,h2,h3{font-family:var(--f-display);margin:0}
h3{font-size:15px;font-weight:650;color:var(--als-navy);margin-top:6px}
.purpose,.callout{background:var(--section-bg);border-left:4px solid var(--als-navy);padding:12px 16px;border-radius:4px;margin:0 0 6px 0}
.kpi-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:4px 0 6px 0}
.eyebrow{font-size:11px;font-weight:600;letter-spacing:.5px;text-transform:uppercase;color:var(--muted)}
main>header.top h1{font-size:24px;color:var(--als-navy);margin:2px 0 6px}
main>header.top{display:flex;flex-direction:column;gap:8px}
footer{font-size:12px;color:var(--muted);padding:6px 4px 30px}
@media (max-width:720px){.site-header{flex-direction:column;align-items:flex-start}section[id]{scroll-margin-top:180px}main{padding:12px}main>section,main>header.top{padding:16px}}
.print-only{display:none}
@media print{
@page{size:A4 portrait;margin:14mm 12mm}
html,body{background:#fff!important}.app-header{display:none!important}.print-only{display:block!important}
main{max-width:none;padding:0}body{line-height:1.35}
main>section,main>header.top{break-inside:auto;box-shadow:none;border:0;padding:0;margin:0 0 4mm 0}
h2{break-after:avoid}.panel,table,.fig{break-inside:avoid}
#print-cover{display:flex!important;align-items:center;gap:5mm;border-bottom:2px solid var(--als-navy);padding-bottom:3mm;margin-bottom:4mm}
#print-cover .pc-logo{height:20mm;width:auto}
#print-cover .pc-eyebrow{font-size:9pt;letter-spacing:4px;text-transform:uppercase;color:var(--als-navy);font-weight:700}
#print-cover .pc-title{font-size:24pt;font-weight:700;color:#00224F;margin:2mm 0}
#print-cover .pc-meta{font-size:10pt;color:#1B2A3A}}
"""

# Componentes usados pelos geradores (cartões, chips, tabelas, barras e gráficos em SVG), nas cores ALS.
CSS_COMPONENTES = """
.wrap>*,.grid>*,.grid2>*{min-width:0}
p{margin:0 0 6px;max-width:90ch}.muted,.mut{color:var(--muted)}small{font-size:13px}
h2 .num{font-family:var(--f-mono);font-size:13px;color:var(--als-accent);font-weight:500}
section{display:flex;flex-direction:column;gap:14px;min-width:0}
.panel,.card{background:#fff;border:1px solid var(--border);border-radius:8px;padding:14px 16px;min-width:0}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr))}
.grid2{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr))}
.kpi{display:flex;flex-direction:column;gap:2px}
.kpi .k{font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.4px}
.kpi .v{font-size:24px;font-weight:700;line-height:1.3;font-variant-numeric:tabular-nums}
.kpi .s{font-size:11.5px;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid transparent}
.chip::before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
.chip.ok{color:var(--ok);background:var(--ok-soft)}.chip.warn{color:var(--warn);background:var(--warn-soft)}
.chip.bad{color:var(--bad);background:var(--bad-soft)}.chip.neutral{color:var(--muted);background:var(--soft)}
ul.tight{margin:0;padding-left:20px;display:flex;flex-direction:column;gap:6px;max-width:100ch}
.scroll{overflow-x:auto;max-width:100%}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.4px;color:var(--muted);text-align:left;padding:8px 10px;border-bottom:2px solid var(--border);white-space:nowrap}
td{padding:6px 10px;border-bottom:1px solid var(--border);vertical-align:top}
tbody tr:nth-child(even){background:var(--zebra)}tbody tr:hover{background:var(--hover)}
tbody tr:last-child td{border-bottom:none}.r,.num{text-align:right}
.tag,.st{display:inline-block;white-space:nowrap;padding:1px 7px;border-radius:5px;font-size:12px;font-weight:600}
.tag.ok,.st-ok{color:var(--ok);background:var(--ok-soft)}.tag.warn,.st-aviso{color:var(--warn);background:var(--warn-soft)}
.tag.bad,.st-falha{color:var(--bad);background:var(--bad-soft)}.tag.neutral,.st-inconclusivo{color:var(--muted);background:var(--soft)}
code,.mono{font-family:var(--f-mono);font-size:.88em}code{background:var(--soft);padding:1px 5px;border-radius:4px}
.fig{margin:0;display:flex;flex-direction:column;gap:8px}
svg.chart{width:100%;min-width:560px;height:auto;display:block}
svg .grid{stroke:var(--border);stroke-width:1}svg .corte{stroke:var(--muted);stroke-dasharray:3 3}
svg .ax{fill:var(--muted);font:12px var(--f-body)}svg .lbl{fill:var(--text);font:600 12px var(--f-body)}
svg .hit{fill:transparent;stroke:none;cursor:default}svg .hit:hover{fill:var(--text);fill-opacity:.12}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{width:14px;height:3px;border-radius:2px;display:inline-block}.legend i.band{height:10px;opacity:.3}
.bars{display:flex;flex-direction:column;gap:7px;position:relative}
.bar-row{display:grid;grid-template-columns:minmax(110px,190px) 1fr 74px;gap:10px;align-items:center;font-size:13px}
.bar-row .bar-note{grid-column:2/4;font-size:12px;color:var(--muted);margin-top:-4px}
.bar-lab{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bar-track{height:12px;background:var(--soft);border-radius:0 4px 4px 0;position:relative}
.bar{display:block;height:100%;border-radius:0 4px 4px 0}
.bar-val{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.callout.warn{border-color:var(--warn);background:var(--warn-soft)}.callout.bad{border-color:var(--bad);background:var(--bad-soft)}
.steps{counter-reset:p;display:flex;flex-direction:column;gap:12px;margin:0;padding:0;list-style:none}
.steps>li{counter-increment:p;display:grid;grid-template-columns:34px 1fr;gap:12px}
.steps>li::before{content:counter(p);font:600 14px/32px var(--f-mono);text-align:center;width:32px;height:32px;border-radius:50%;background:var(--accent-soft);color:var(--als-navy)}
.steps h3{margin:4px 0 2px}
details{background:#fff;border:1px solid var(--border);border-radius:8px;margin:10px 0;padding:0 14px}
summary{cursor:pointer;padding:10px 0;font-weight:600}summary .mut{font-weight:400}
a{color:var(--als-accent)}:focus-visible{outline:2px solid var(--als-accent);outline-offset:2px}
@media (max-width:520px){.bar-row{grid-template-columns:96px 1fr 62px}.panel{padding:12px}}
"""

# Painel interativo da referência (relatorio_entrada_producao.html): filtros com lista e busca, blocos de gráfico
# Plotly, seletor de granularidade e KPIs em cartão. O chip do filtro é `.fchip` (o `.chip` acima é o de status).
CSS_PAINEL = """
[hidden]{display:none!important}
.hdr-badge{font:800 22px/44px var(--f-display);color:#fff;background:var(--als-navy);padding:0 12px;border-radius:6px;letter-spacing:1px}
.btn-sm{padding:4px 10px;font-size:12px}
.chart-block{margin:0;background:#fff;border:1px solid var(--border);border-radius:8px;padding:14px;min-width:0}
.chart-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:8px;flex-wrap:wrap}
.chart-block figcaption{font-size:12px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.5px}
.chart-sub{font-size:11.5px;color:var(--muted);margin:-4px 0 6px 0;max-width:none}
.plot{width:100%;min-height:320px}.plot-scroll{overflow-x:auto;overflow-y:hidden}
.head-controls{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:6px;overflow:hidden}
.seg button{background:#fff;color:var(--muted);border:0;border-right:1px solid var(--border);padding:3px 10px;font-size:11.5px;font-weight:600;cursor:pointer;font-family:inherit}
.seg button:last-child{border-right:0}.seg button:hover{background:var(--hover);color:var(--als-navy)}
.seg button.active{background:var(--als-navy);color:#fff}
.empty-msg{color:var(--muted);font-size:13px;padding:40px 12px;text-align:center}
.section-note{font-size:12px;color:var(--muted);margin:8px 0 0 0}
.notice{margin-top:12px;padding:8px 12px;border-radius:6px;font-size:12.5px;background:#FFF7E6;border:1px solid #F3D9A4;color:#6B4E16}
#loading{text-align:center;color:var(--muted);padding:60px 0}
.kpi-row .kpi{border:1px solid var(--border);border-radius:8px;padding:12px 14px;background:#fff;gap:0}
.kpi-label{font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.4px}
.kpi-value{font-size:24px;font-weight:700;line-height:1.3;margin-top:2px;font-variant-numeric:tabular-nums}
.kpi-sub{font-size:11.5px;color:var(--muted)}
.kpi-value.ok{color:var(--ok)}.kpi-value.warn{color:var(--warn)}.kpi-value.bad{color:var(--bad)}
.filter-bar{background:#fff;border:1px solid var(--border);border-radius:10px;padding:16px 20px;margin-bottom:22px;box-shadow:0 1px 3px rgba(0,0,0,.04)}
.filter-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px}
.filter-bar h3{margin:0;font-size:14px;color:var(--als-navy);text-transform:uppercase;letter-spacing:.5px}
.filter-actions{display:flex;gap:8px}
.filter-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px}
.filter-group{display:flex;flex-direction:column;gap:4px;position:relative}
.field-label{font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.4px}
.field-hint{font-size:10.5px;color:var(--muted)}
.cbx{position:relative}
.cbx-trigger{width:100%;min-height:36px;padding:6px 30px 6px 8px;border:1px solid var(--border);border-radius:6px;background:#fff;cursor:pointer;text-align:left;font-family:inherit;font-size:12px;display:flex;flex-wrap:wrap;gap:4px;align-items:center;position:relative}
.cbx-trigger:focus{outline:2px solid var(--als-accent);outline-offset:1px}
.cbx-trigger::after{content:"\\25BE";position:absolute;right:10px;top:50%;transform:translateY(-50%);color:var(--muted);pointer-events:none}
.cbx-trigger.has-selection{border-color:var(--als-accent)}.cbx-placeholder{color:var(--muted)}
.fchip{display:inline-flex;align-items:center;gap:4px;background:var(--als-navy);color:#fff;font-size:11px;padding:2px 6px 2px 8px;border-radius:12px;max-width:180px}
.fchip-text{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fchip-x{background:rgba(255,255,255,.25);width:14px;height:14px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:11px;cursor:pointer;line-height:1}
.fchip-x:hover{background:rgba(255,255,255,.45)}
.cbx-panel{position:absolute;top:calc(100% + 4px);left:0;right:0;z-index:50;min-width:240px;background:#fff;border:1px solid var(--border);border-radius:6px;box-shadow:0 6px 18px rgba(0,0,0,.10);max-height:300px;overflow:hidden;display:none;flex-direction:column}
.cbx-panel.open{display:flex}
.cbx-search{border:0;border-bottom:1px solid var(--border);padding:8px 10px;font-size:12px;font-family:inherit;outline:none}
.cbx-search:focus{background:var(--hover)}
.cbx-list{flex:1 1 auto;overflow:auto;padding:4px 0;overscroll-behavior:contain}
.cbx-item{display:flex;align-items:center;gap:8px;padding:5px 10px;font-size:12px;cursor:pointer;user-select:none}
.cbx-item:hover{background:var(--hover)}.cbx-item input{margin:0}.cbx-item.unavailable{color:#9AA3AF}
.cbx-more{padding:6px 10px;font-size:11px;color:var(--muted)}
.cbx-actions{border-top:1px solid var(--border);padding:6px 10px;display:flex;justify-content:space-between;font-size:11px}
.cbx-actions a{color:var(--als-navy);cursor:pointer;text-decoration:none;font-weight:600}
.cbx-actions a:hover{text-decoration:underline}
th.sort{cursor:pointer;user-select:none}th.sort:hover,th.sort.on{color:var(--als-navy)}
td.expl{min-width:260px;color:var(--muted);font-size:12px}
@media print{.filter-bar,.seg,.filter-actions,.head-controls{display:none!important}
.chart-block{break-inside:avoid;margin:0 0 3mm 0;padding:2.5mm 3mm}.chart-block.print-tall{break-inside:auto}
.plot{min-height:0!important}.plot-scroll{overflow:visible}.kpi-row{grid-template-columns:repeat(3,1fr);gap:2.5mm}
.kpi-row .kpi{padding:2mm 3mm}.kpi-value{font-size:17pt}
#print-cover .pc-meta .k{color:#6B7785;text-transform:uppercase;letter-spacing:1px;font-size:8.5pt;margin-right:6px;font-weight:600}}
"""

_SEC = re.compile(r"<section(?P<a>[^>]*)>(?P<ws>\s*)<h2>(?P<h>.*?)</h2>", re.S)
_TAG = re.compile(r"<[^>]+>")
_NAV_JS = (
    "<script>(function(){var L=[].slice.call(document.querySelectorAll('.top-nav a'));"
    "var S=L.map(function(a){return document.getElementById(a.dataset.target)});"
    "function f(){var y=window.scrollY+160,k=0;S.forEach(function(s,i){if(s&&s.offsetTop<=y)k=i});"
    "L.forEach(function(a,i){a.classList.toggle('active',i===k)})}"
    "window.addEventListener('scroll',f,{passive:true});f();"
    "var b=document.getElementById('btn-print');if(b)b.onclick=function(){window.print()}})();</script>"
)


def esc(v) -> str:
    return _h.escape("" if v is None else str(v))


def _numerar(corpo: str) -> tuple[str, list[tuple[str, str]]]:
    """Dá id às `<section><h2>` sem id e devolve (corpo, [(id, rótulo)]) para a navegação."""
    nav: list[tuple[str, str]] = []

    def troca(m: re.Match) -> str:
        rot = _TAG.sub("", m.group("h")).strip()
        a = m.group("a")
        if 'id="' in a:
            sid = re.search(r'id="([^"]+)"', a).group(1)
        else:
            sid = f"sec-{len(nav) + 1}"
            a = f'{a} id="{sid}"'
        nav.append((sid, rot))
        return f'<section{a}>{m.group("ws")}<h2>{m.group("h")}</h2>'

    return _SEC.sub(troca, corpo), nav


def logo_b64() -> str:
    """PNG do logo em base64: o embutido pelo pacote de colagem ou, local, `data/assets/logo_als.png`; "" sem logo."""
    if LOGO_PNG_B64 and LOGO_PNG_B64 != "__" + "LOGO__":
        return LOGO_PNG_B64
    try:
        return base64.b64encode(LOGO_LOCAL.read_bytes()).decode()
    except OSError:
        return ""


def _logo(classe: str) -> str:
    b64 = logo_b64()
    if b64:
        return f'<img class="{classe}" src="data:image/png;base64,{b64}" alt="ALS">'
    return '<span class="hdr-badge">ALS</span>' if classe == "hdr-logo" else ""


def pagina(titulo: str, corpo: str, *, eyebrow: str = "ALS OilModel", data: str = "",
           css_extra: str = "", scripts: str = "", head: str = "", capa_meta: str = "") -> str:
    """Página completa no padrão ALS. `corpo` = <header class="top">, <section><h2>…</h2>…</section>, <footer>.
    `head`: HTML extra no <head> (ex.: a biblioteca de gráficos); `capa_meta`: HTML extra na capa de impressão."""
    corpo, nav = _numerar(corpo)
    links = "".join(f'<a href="#{i}" data-target="{i}">{esc(r)}</a>' for i, r in nav)
    meta = (f'<div class="pc-meta">{esc(data)}</div>' if data else "") + capa_meta
    return (
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{esc(titulo)}</title><style>{CSS_BASE}{CSS_COMPONENTES}{CSS_PAINEL}{css_extra}</style>{head}</head><body>"
        '<header class="app-header"><div class="site-header"><div class="hdr-title">'
        f'{_logo("hdr-logo")}<h1>{esc(titulo)}</h1></div>'
        '<div class="hdr-controls"><button id="btn-print" class="btn btn-primary" type="button">Imprimir / PDF</button></div></div>'
        + (f'<nav class="top-nav">{links}</nav>' if nav else "") + "</header>"
        f'<main><div id="print-cover" class="print-only">{_logo("pc-logo")}<div>'
        f'<div class="pc-eyebrow">{esc(eyebrow)}</div><div class="pc-title">{esc(titulo)}</div>'
        + meta + f"</div></div>{corpo}</main>{_NAV_JS}{scripts}</body></html>\n"
    )
