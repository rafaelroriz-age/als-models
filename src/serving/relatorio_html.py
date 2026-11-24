"""HTML do relatório das saídas (src/serving/relatorio.py): cartões, gráfico SVG e tabelas, sem bibliotecas externas
(roda no `displayHTML` do Fabric e abre em qualquer navegador)."""
from __future__ import annotations

import html as _h
import re

import numpy as np
import pandas as pd

from src.serving.relatorio_texto import (
    MESES_PREV,
    TOP,
    _faixa,
    _fmt,
    _ingenuo,
    _mes,
    _mil,
    _n,
    _pct,
    _vazio,
    como_chegamos,
    como_ler,
    cuidados,
    frases_resumo,
)


def _svg(serie: pd.DataFrame, corte, largura: int = 760, altura: int = 230) -> str:
    """Gráfico do total mensal: realizado (24 meses) + previsão p50 com faixa p10–p90. SVG puro (sem biblioteca)."""
    s = serie[serie["periodo"] >= pd.Timestamp(corte) - pd.DateOffset(months=24)].reset_index(drop=True)
    if len(s) < 2:
        return ""
    vals = s[["realizado", "prev_p10", "prev_p50", "prev_p90"]].to_numpy(dtype=float)
    top = np.nanmax(vals) * 1.08 if np.isfinite(np.nanmax(vals)) else 1.0
    m_esq, m_inf, m_sup = 56, 26, 12
    w, h = largura - m_esq - 30, altura - m_inf - m_sup
    x = lambda i: m_esq + i * w / (len(s) - 1)                     # noqa: E731
    y = lambda v: m_sup + h - (v / top) * h                         # noqa: E731
    pts = lambda col: " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(s[col]) if pd.notna(v))  # noqa: E731
    fut = s.index[s["prev_p50"].notna()]
    banda = ""
    if len(fut):
        up = [f"{x(i):.1f},{y(s.at[i, 'prev_p90']):.1f}" for i in fut]
        lo = [f"{x(i):.1f},{y(s.at[i, 'prev_p10']):.1f}" for i in fut[::-1]]
        banda = f"<polygon points='{' '.join(up + lo)}' fill='var(--als-banda)' stroke='none'/>"
        # liga o último realizado ao 1º mês previsto
        ult = s.index[s["realizado"].notna()]
        if len(ult):
            i0, i1 = ult[-1], fut[0]
            banda += (f"<line x1='{x(i0):.1f}' y1='{y(s.at[i0, 'realizado']):.1f}' x2='{x(i1):.1f}' "
                      f"y2='{y(s.at[i1, 'prev_p50']):.1f}' stroke='var(--als-prev)' stroke-width='2' stroke-dasharray='4 3'/>")
    grade = ""
    for k in range(5):
        v = top * k / 4
        grade += (f"<line x1='{m_esq}' x2='{m_esq + w}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='var(--als-grade)'/>"
                  f"<text x='{m_esq - 6}' y='{y(v) + 4:.1f}' text-anchor='end'>{_mil(v)}</text>")
    rot = "".join(f"<text x='{x(i):.1f}' y='{altura - 8}' text-anchor='middle'>{_mes(m)}</text>"
                  for i, m in enumerate(s["periodo"]) if i % 3 == 0 or i == len(s) - 1)
    return (f"<svg viewBox='0 0 {largura} {altura}' width='100%' style='max-width:{largura}px' role='img' "
            f"aria-label='Total mensal de amostras: realizado e previsão'>{grade}{banda}"
            f"<polyline points='{pts('realizado')}' fill='none' stroke='var(--als-real)' stroke-width='2.2'/>"
            f"<polyline points='{pts('prev_p50')}' fill='none' stroke='var(--als-prev)' stroke-width='2.2' "
            f"stroke-dasharray='5 3'/>{rot}</svg>"
            "<div class='leg'><span class='sw r'></span>realizado <span class='sw p'></span>previsão (p50) "
            "<span class='sw b'></span>faixa provável (p10–p90)</div>")


def _tab_html(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "<p><i>(vazio)</i></p>"
    cab = "".join(f"<th>{_h.escape(str(c))}</th>" for c in df.columns)
    lin = "".join("<tr>" + "".join(f"<td>{_h.escape(_fmt(v))}</td>" for v in r) + "</tr>"
                  for r in df.itertuples(index=False))
    return f"<table><thead><tr>{cab}</tr></thead><tbody>{lin}</tbody></table>"


def _md_inline(txt: str) -> str:
    """**negrito** e `código` do texto narrativo para HTML."""
    t = _h.escape(txt)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", t)


def _cartoes(f: dict) -> str:
    c = []
    if f.get("n_3m"):
        sub = ("= mesmo período do ano anterior" if _ingenuo(f) else
               f"{_pct(f['prev_3m'] / f['aa_3m'] - 1, 1, True)} vs ano anterior" if f.get("aa_3m") else "")
        c.append(("Previsão próximos 3 meses", _mil(f["prev_3m"]), f"faixa {_faixa(f['prev_3m_p10'], f['prev_3m_p90'])}", sub))
    if not _vazio(f.get("real_12m")):
        sub = (f"{_pct(f['real_12m'] / f['real_12m_ant'] - 1, 1, True)} vs 12m anteriores" if f.get("real_12m_ant") else "")
        c.append(("Realizado últimos 12 meses", _mil(f["real_12m"]), "amostras", sub))
    if f.get("pot_12m_pa"):
        c.append(("% Achieved", _pct(f["real_12m_pa"] / f["pot_12m_pa"]), f"potencial {_mil(f['pot_12m_pa'])}/ano",
                  f"{_mil(f.get('gap_total'))} não capturadas"))
    if f.get("alertas") is not None:
        c.append(("Alertas de queda > 20%", _n(f["alertas"]), f"clientes em {_mes(f['alerta_mes'])}" if f.get("alertas") else "",
                  (f"−{_mil(f.get('alerta_perda'))} amostras" if f.get("alertas") else "")
                  + (f" · {f['alertas_sem_envio']} sem envio" if f.get("alertas_sem_envio") else "")))
    return "<div class='cards'>" + "".join(
        f"<div class='card'><div class='k'>{_h.escape(a)}</div><div class='v'>{_h.escape(b)}</div>"
        f"<div class='s'>{_h.escape(d)}</div><div class='s2'>{_h.escape(e)}</div></div>" for a, b, d, e in c) + "</div>"


def render(t: dict) -> str:
    """HTML do relatório a partir de `relatorio.resumo(...)`: cartões, gráfico e tabelas (para `displayHTML`)."""
    f = t["fatos"]
    ok = f["g4_ok"]
    li = lambda xs: "<ul>" + "".join(f"<li>{_md_inline(x)}</li>" for x in xs) + "</ul>"  # noqa: E731
    corte = f" · corte {f['corte']:%d/%m/%Y}" if f.get("corte") is not None else ""
    corpo = [f"<h2>ALS OilModel · previsão de consumo de amostras{corte}</h2>",
             f"<p class='g4 {'ok' if ok else 'nok'}'>Contrato G4: <b>{'APROVADO' if ok else 'REPROVADO'}</b> "
             f"({f['g4_total'] - f['g4_falhas']}/{f['g4_total']} checagens ok)</p>",
             "<div class='como-ler'><b>Como ler</b><ol>" + "".join(f"<li>{_md_inline(x)}</li>" for x in como_ler(f))
             + "</ol></div>",
             _cartoes(f), "<h3>1. Em resumo</h3>", li(frases_resumo(f)),
             "<h3>2. Como chegamos aqui</h3>", li(como_chegamos(f))]
    if "serie_grafico" in t and f.get("corte") is not None:
        corpo.append("<h3>3. Total mensal: o que esperar</h3>" + _svg(t["serie_grafico"], f["corte"]))
        pm = t["previsao_mensal"]
        tab = pd.DataFrame({"mês": [_mes(m) for m in pm["periodo"]], "previsão (p50)": pm["prev_p50"],
                            "p10": pm["prev_p10"], "p90": pm["prev_p90"], "mesmo mês ano anterior": pm["ano_anterior"],
                            "variação": [_pct(v, 1, True) for v in pm["var_aa"]]})
        if pm["var_aa"].abs().max() < 0.005:   # ingênuo sazonal: previsão = ano anterior, a coluna não informa
            tab = tab.drop(columns="variação")
        corpo.append(_tab_html(tab))
    if "segmentos" in t:
        corpo.append("<h3>4. Segmentos: volume e espaço para crescer</h3>" + _tab_html(t["segmentos"].head(15)))
    elif "prev_por_segmento" in t:
        corpo.append(f"<h3>4. Previsão p50 dos próximos {MESES_PREV} meses por segmento</h3>"
                     + _tab_html(t["prev_por_segmento"].head(15)))
    if "pct_faixas" in t:
        corpo.append("<h3>5. Clientes: % Achieved e maior potencial não capturado</h3>" + _tab_html(t["pct_faixas"])
                     + "<p></p>" + _tab_html(t["maior_gap_potencial"]))
    if "maiores_quedas" in t:
        corpo.append("<h3>6. Alertas de queda e sem envio</h3>" + _tab_html(t["alertas_por_tipo"].head(10))
                     + f"<p>Top {TOP} quedas (maior base):</p>" + _tab_html(t["maiores_quedas"]))
    corpo.append("<h3>7. Cuidados de leitura</h3>" + li(cuidados(f)))
    apend = _tab_html(t["tabelas"]) + (_tab_html(t["niveis"]) if "niveis" in t else "")
    if not t["checagens"].empty:
        apend += "<p>Checagens com falha:</p>" + _tab_html(t["checagens"])
    corpo.append(f"<details><summary><b>8. Apêndice técnico</b></summary>{apend}</details>")
    estilo = (
        "<style>.alsr{--als-real:#1f6feb;--als-prev:#d4761c;--als-banda:rgba(212,118,28,.18);--als-grade:#e3e3e3;"
        "--als-borda:#ddd;--als-fundo:#f6f8fa;font:14px/1.45 'Segoe UI',sans-serif;color:#1f2328;max-width:980px}"
        ".alsr h2{margin:4px 0}.alsr h3{margin:18px 0 6px;border-bottom:1px solid var(--als-borda);padding-bottom:3px}"
        ".alsr table{border-collapse:collapse;font-size:13px;margin:4px 0}.alsr td,.alsr th{padding:3px 9px;"
        "border-bottom:1px solid var(--als-borda);text-align:right}.alsr td:first-child,.alsr th:first-child"
        "{text-align:left}.alsr th{background:var(--als-fundo)}.alsr .g4.ok{color:#1a7f37}.alsr .g4.nok{color:#cf222e}.alsr .como-ler{border:1px solid #d0d7de;border-radius:6px;padding:8px 12px;margin:8px 0}"
        ".alsr .cards{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0}.alsr .card{flex:1 1 200px;border:1px solid "
        "var(--als-borda);border-radius:8px;padding:10px 12px;background:var(--als-fundo)}.alsr .k{font-size:12px;"
        "color:#59636e}.alsr .v{font-size:26px;font-weight:600}.alsr .s,.alsr .s2{font-size:12px;color:#59636e}"
        ".alsr svg text{font-size:11px;fill:#59636e}.alsr .leg{font-size:12px;color:#59636e}.alsr .sw{display:inline-block;"
        "width:14px;height:4px;margin:0 4px 2px 10px;vertical-align:middle}.alsr .sw.r{background:var(--als-real)}"
        ".alsr .sw.p{background:var(--als-prev)}.alsr .sw.b{background:var(--als-banda);height:10px}"
        ".alsr code{background:var(--als-fundo);padding:0 3px;border-radius:3px}</style>")
    return estilo + "<div class='alsr'>" + "".join(corpo) + "</div>"
