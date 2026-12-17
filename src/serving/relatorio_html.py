"""Relatório TÉCNICO das saídas (src/serving/relatorio.py) em HTML, no padrão ALS (layout_als + viz_als).

Mesmo conteúdo do relatório do notebook (G4, Como ler, resumo, como chegamos, total mensal, segmentos, % Achieved,
alertas, cuidados e apêndice técnico), com o cabeçalho, a navegação, os cartões e a capa de PDF do layout ALS e os
gráficos em Plotly no estilo da referência (`relatorio_entrada_producao.html`). Grava `relatorio_tecnico.html`.
Sem internet o Plotly não carrega: os gráficos mostram um aviso e as tabelas continuam com todos os números.
T136: rótulos do glossário único (`glossario`), sem estrangeirismo; nomes de tabela e de checagem do apêndice vão em
<code> (identificadores, não texto).
"""
from __future__ import annotations

import html as _h
import re

import numpy as np
import pandas as pd

from src.serving import glossario, layout_als, medidas, totais_relatorio, viz_als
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
    _ritmo,
    _vazio,
    como_chegamos,
    como_ler,
    cuidados,
    frases_resumo,
    nota_churn,
    nota_perda_progressiva,
    nota_sem_sazonalidade,
)

ARQUIVO_HTML = "relatorio_tecnico.html"
C = viz_als.CORES


def _tab_html(df: pd.DataFrame, codigo: tuple[str, ...] = ()) -> str:
    """Tabela HTML; as colunas de `codigo` (identificadores: nome de tabela, checagem) vão em <code>."""
    if df is None or df.empty:
        return "<p><i>(vazio)</i></p>"
    num = [" class='r'" if pd.api.types.is_numeric_dtype(df[c]) else "" for c in df.columns]
    cod = [c in codigo for c in df.columns]
    cab = "".join(f"<th{n}>{_h.escape(str(c))}</th>" for c, n in zip(df.columns, num))
    cel = lambda v, k: f"<code>{_h.escape(_fmt(v))}</code>" if k and not _vazio(v) else _h.escape(_fmt(v))  # noqa: E731
    lin = "".join("<tr>" + "".join(f"<td{n}>{cel(v, k)}</td>" for v, n, k in zip(r, num, cod))
                  + "</tr>" for r in df.itertuples(index=False))
    return f"<div class='scroll'><table><thead><tr>{cab}</tr></thead><tbody>{lin}</tbody></table></div>"


def _md_inline(txt: str) -> str:
    """**negrito** e `código` do texto narrativo para HTML."""
    t = _h.escape(txt)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", t)


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) or not np.isfinite(float(v)) else round(float(v), 1)


def _kpi(rot: str, valor: str, *subs: str) -> str:
    s = " · ".join(x for x in subs if x)
    return (f"<div class='kpi'><div class='kpi-label'>{_h.escape(rot)}</div><div class='kpi-value'>{_h.escape(valor)}"
            f"</div><div class='kpi-sub'>{_h.escape(s)}</div></div>")


def _cartoes(f: dict) -> str:
    c = []
    if f.get("n_3m"):
        r = medidas.ROTULO_3M          # T128: os mesmos rótulos do executivo
        sub = (r["igual"] if _ingenuo(f) else
               f"{_pct(f['prev_3m'] / f['ritmo_3m'] - 1, 1, True)} {r['ritmo']}" if _ritmo(f) else
               f"{_pct(f['prev_3m'] / f['aa_3m'] - 1, 1, True)} {r['ano_anterior']}" if f.get("aa_3m") else "")
        c.append(_kpi("Previsão próximos 3 meses", _mil(f["prev_3m"]), f"faixa {_faixa(f['prev_3m_p10'], f['prev_3m_p90'])}", sub))
    if not _vazio(f.get("real_12m")):
        sub = (f"{_pct(f['real_12m'] / f['real_12m_ant'] - 1, 1, True)} vs 12m anteriores" if f.get("real_12m_ant") else "")
        inc = ", ".join(_mes(m["mes"]) for m in f.get("meses_incompletos") or [])
        sub = " · ".join(x for x in (sub, f"{inc} incompleto" if inc else "") if x)
        ate = f"amostras até {_mes(f['fim_12m'])}" if f.get("fim_12m") is not None else "amostras"
        c.append(_kpi("Realizado últimos 12 meses", _mil(f["real_12m"]), ate, sub))
    if f.get("pot_12m_pa"):
        c.append(_kpi(glossario.PCT_POTENCIAL, _pct(f["real_12m_pa"] / f["pot_12m_pa"]),
                      f"potencial {_mil(f['pot_12m_pa'])}/ano", f"{_mil(f.get('gap_total'))} não capturadas"))
    if f.get("alertas") is not None:
        conf = f", {f['alerta_confirmar']} meses seguidos" if (f.get("alerta_confirmar") or 1) > 1 else ""
        c.append(_kpi("Alertas de queda > 20%", _n(f["alertas"]),
                      f"clientes em {_mes(f['alerta_mes'])}{conf}" if f.get("alertas") else "",
                      (f"−{_mil(f.get('alerta_perda'))} amostras" if f.get("alertas") else "")
                      + (f" · {f['alertas_sem_envio']} sem envio" if f.get("alertas_sem_envio") else "")))
    return "<div class='kpi-row'>" + "".join(c) + "</div>"


def _grafico_total(serie: pd.DataFrame, corte) -> str:
    """Total mensal: realizado (24 meses), previsão p50 tracejada, faixa p10–p90 e potencial pontilhado."""
    s = serie[serie["periodo"] >= pd.Timestamp(corte) - pd.DateOffset(months=24)].reset_index(drop=True)
    if len(s) < 2:
        return ""
    x = [f"{p:%Y-%m-%d}" for p in s["periodo"]]
    h = s["realizado"].notna()
    fut = s["prev_p50"].notna()
    xs = [x[i] for i in range(len(s)) if fut[i]]
    ult = [i for i in range(len(s)) if h[i]]
    x50, y50 = list(xs), [_num(v) for v in s.loc[fut, "prev_p50"]]
    if ult and xs:                       # liga o último realizado ao 1º mês previsto
        x50, y50 = [x[ult[-1]], *x50], [_num(s.at[ult[-1], "realizado"]), *y50]
    hv = "<b>%{fullData.name}</b><br>%{x|%b/%Y}: %{y:,.0f}<extra></extra>"
    tr = [
        {"type": "scatter", "mode": "lines", "x": xs, "y": [_num(v) for v in s.loc[fut, "prev_p90"]], "name": "p90",
         "line": {"width": 0}, "showlegend": False, "hoverinfo": "skip"},
        {"type": "scatter", "mode": "lines", "x": xs, "y": [_num(v) for v in s.loc[fut, "prev_p10"]],
         "name": "faixa provável (p10–p90)", "fill": "tonexty", "fillcolor": C["faixa"], "line": {"width": 0},
         "hoverinfo": "skip"},
        {"type": "scatter", "mode": "lines+markers", "x": [x[i] for i in ult], "y": [_num(s.at[i, "realizado"]) for i in ult],
         "name": "realizado", "line": {"color": C["real"], "width": 2.4}, "marker": {"size": 5}, "hovertemplate": hv},
        {"type": "scatter", "mode": "lines+markers", "x": x50, "y": y50, "name": "previsão (p50)",
         "line": {"color": C["prev"], "width": 2.4, "dash": "dash"}, "marker": {"size": 5}, "hovertemplate": hv},
    ]
    if "potencial" in s and s["potencial"].notna().any():
        tr.append({"type": "scatter", "mode": "lines", "x": x, "y": [_num(v) for v in s["potencial"]], "name": "potencial",
                   "line": {"color": C["pot"], "width": 1.6, "dash": "dot"}, "visible": "legendonly", "hovertemplate": hv})
    lay = {"xaxis": {"type": "date", "tickformat": "%b/%y", "hoverformat": "%b/%Y"},
           "yaxis": {"title": {"text": "amostras"}}, "margin": {"l": 70, "r": 20, "t": 10, "b": 40},
           "shapes": [{"type": "line", "xref": "x", "yref": "paper", "x0": f"{pd.Timestamp(corte):%Y-%m-%d}",
                       "x1": f"{pd.Timestamp(corte):%Y-%m-%d}", "y0": 0, "y1": 1,
                       "line": {"color": C["neutro"], "width": 1, "dash": "dot"}}]}
    return viz_als.figura("g-total", "Total mensal: realizado e previsão", tr, lay, altura=360,
                          nota="Linha azul: amostras realizadas. Tracejado laranja: previsão (cenário provável). Área "
                               "laranja: faixa provável (p10–p90). O potencial aparece ao clicar na legenda.")


def _grafico_segmentos(seg: pd.DataFrame) -> str:
    """Segmentos: realizado 12m, previsão e potencial anual em barras horizontais (maior volume no topo)."""
    s = seg.head(15).iloc[::-1]
    y = [str(v) for v in s["segmento"]]
    hv = "<b>%{y}</b><br>%{fullData.name}: %{x:,.0f}<extra></extra>"
    tr = [{"type": "bar", "orientation": "h", "y": y, "x": [_num(v) for v in s["realizado 12m"]], "name": "realizado 12m",
           "marker": {"color": C["real"]}, "hovertemplate": hv}]
    prev = next((c for c in s.columns if str(c).startswith("previsão")), None)
    if prev:
        tr.append({"type": "bar", "orientation": "h", "y": y, "x": [_num(v) for v in s[prev]], "name": prev,
                   "marker": {"color": C["prev"]}, "hovertemplate": hv})
    if "potencial anual" in s:
        tr.append({"type": "bar", "orientation": "h", "y": y, "x": [_num(v) for v in s["potencial anual"]],
                   "name": "potencial anual", "marker": {"color": C["claro"]}, "hovertemplate": hv})
    lay = {"barmode": "group", "bargap": 0.25, "margin": {"l": 10, "r": 20, "t": 10, "b": 40},
           "yaxis": {"automargin": True, "rangemode": "normal", "tickformat": ""},
           "xaxis": {"gridcolor": C["grade"], "separatethousands": True, "tickformat": ",d"},
           "legend": {"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"}}
    return viz_als.figura("g-seg", "Segmentos: volume, previsão e potencial", tr, lay, altura=max(300, 34 * len(s) + 90),
                          nota="Barras por segmento, do maior volume (topo) para o menor; a diferença entre o potencial e "
                               "o realizado é o espaço para crescer.")


def _grafico_faixas(fx: pd.DataFrame) -> str:
    cores = [C["bad"], C["warn"], C["ok"], C["navy"]]
    from src.serving.relatorio import COL_FAIXA
    tr = [{"type": "bar", "x": [str(v) for v in fx[COL_FAIXA]], "y": [int(v) for v in fx["clientes"]],
           "marker": {"color": cores[:len(fx)]}, "text": [_n(v) for v in fx["clientes"]], "textposition": "outside",
           "cliponaxis": False, "hovertemplate": "%{x}: %{y:,.0f} clientes<extra></extra>"}]
    return viz_als.figura("g-faixas", f"Clientes por faixa de {glossario.ROTULOS_JS['pct_pot']}", tr,
                          {"showlegend": False, "margin": {"l": 60, "r": 20, "t": 24, "b": 40},
                           "yaxis": {"title": {"text": "clientes"}}}, altura=300)


_COLS_APENDICE = {"periodo min": "primeiro mês", "periodo max": "último mês", "data_corte min": "corte (mín.)",
                  "data_corte max": "corte (máx.)", "nivel": "nível", "gate": "validação"}


def _sec(titulo: str, corpo: str, sid: str = "") -> str:
    a = f' id="{sid}"' if sid else ""
    return f"<section{a}><h2>{_h.escape(titulo)}</h2>{corpo}</section>"


def _aviso_corte_html(f: dict) -> str:
    n, m = f.get("alertas_seg_total", 0), f.get("alertas_seg_mostrados", 0)
    return f"<p class='nota'><i>Mostrando {m} de {n} combinações de tipo e segmento (as mais frequentes).</i></p>" if n > m else ""


def render(t: dict) -> str:
    """Página do relatório técnico a partir de `relatorio.resumo(...)` (para gravar e para o `displayHTML`)."""
    f = t["fatos"]
    ok = f["g4_ok"]
    li = lambda xs: "<ul class='tight'>" + "".join(f"<li>{_md_inline(x)}</li>" for x in xs) + "</ul>"  # noqa: E731
    corte = f"{f['corte']:%d/%m/%Y}" if f.get("corte") is not None else ""
    chip = (f"<span class='chip {'ok' if ok else 'bad'}'>Formato das saídas (G4): {'APROVADO' if ok else 'REPROVADO'} "
            f"({f['g4_total'] - f['g4_falhas']}/{f['g4_total']} checagens ok)</span>")
    topo = (f"<header class='top'><div class='eyebrow'>ALS OilModel · relatório técnico</div>"
            f"<h1>Previsão de consumo de amostras{' · corte ' + corte if corte else ''}</h1>"
            f"<div class='chips'>{chip}"
            + (f"<span class='chip neutral'>versão do modelo <code>{_h.escape(str(f['modelo']))}</code></span>"
               if f.get("modelo") else "")
            + "</div></header>")
    corpo = [topo,
             _sec("Visão geral", _cartoes(f) + "<div class='purpose'><b>Como ler</b><ol>"
                  + "".join(f"<li>{_md_inline(x)}</li>" for x in como_ler(f)) + "</ol></div>", "sec-geral"),
             _sec("1. Em resumo", li(frases_resumo(f))),
             _sec("2. Como chegamos aqui", li(como_chegamos(f)))]
    if "serie_grafico" in t and f.get("corte") is not None:
        pm = t["previsao_mensal"]
        tab = pd.DataFrame({"mês": [_mes(m) for m in pm["periodo"]], "previsão (p50)": pm["prev_p50"],
                            "cenário baixo (p10)": pm["prev_p10"], "cenário alto (p90)": pm["prev_p90"],
                            "mesmo mês ano anterior": pm["ano_anterior"],
                            "variação": [_pct(v, 1, True) for v in pm["var_aa"]]})
        if pm["var_aa"].abs().max() < 0.005:   # ingênuo sazonal: previsão = ano anterior, a coluna não informa
            tab = tab.drop(columns="variação")
        nota = nota_sem_sazonalidade(f)
        corpo.append(_sec("3. Total mensal: o que esperar", _grafico_total(t["serie_grafico"], f["corte"]) + _tab_html(tab)
                          + (f"<p class='nota'><i>{_md_inline(nota)}</i></p>" if nota else "")))
    if "segmentos" in t:
        corpo.append(_sec("4. Segmentos: volume e espaço para crescer",
                          _grafico_segmentos(t["segmentos"]) + _tab_html(t["segmentos"].head(15))
                          + (f"<p class='nota'><i>{_md_inline(nota_churn(f))}</i></p>" if "churn_perdidos" in f else "")))
    elif "prev_por_segmento" in t:
        corpo.append(_sec(f"4. Previsão dos próximos {MESES_PREV} meses por segmento",
                          _tab_html(t["prev_por_segmento"].head(15))))
    if "origem_segmento" in t:   # T50: de onde vem o segmento, sem_segmento sempre visível
        from src.serving.relatorio import origem_texto, tabela_origem
        corpo.append(_sec("De onde vem o segmento", f"<p>{_md_inline(origem_texto(f))}</p>"
                          + _tab_html(tabela_origem(t["origem_segmento"])), "sec-origem-segmento"))
    if "perda_prog_segmento" in t:   # T152: perda progressiva (família → equipamento → compartimento)
        corpo.append(_sec(f"{glossario.PERDA_PROGRESSIVA.capitalize()}: família, equipamento e compartimento",
                          f"<p>{_md_inline(nota_perda_progressiva(f))}</p><h3>Por segmento</h3>"
                          + _tab_html(t["perda_prog_segmento"])
                          + f"<h3>Por família ({glossario.maiores(TOP)})</h3>" + _tab_html(t["perda_prog_familia"])
                          + f"<h3>Por tipo de compartimento ({glossario.maiores(TOP)})</h3>"
                          + _tab_html(t["perda_prog_compartimento"]), "sec-perda-progressiva"))
    if "pct_faixas" in t:
        corpo.append(_sec(f"5. Clientes: {glossario.PCT_POTENCIAL} e potencial não capturado",
                          _grafico_faixas(t["pct_faixas"]) + _tab_html(t["pct_faixas"])
                          + f"<h3>Os {TOP} clientes com mais potencial não capturado</h3>"
                          + _tab_html(t["maior_gap_potencial"])))
    if "maiores_quedas" in t:
        corpo.append(_sec("6. Alertas de queda e sem envio", _tab_html(t["alertas_por_tipo"].head(TOP)) + _aviso_corte_html(f)
                          + f"<h3>As {glossario.maiores(TOP)} quedas (clientes de maior base)</h3>"
                          + _tab_html(t["maiores_quedas"])))
    rr = t.get("resultado") or {}   # T165 (docs_fabric/43): KPIs de resultado, máquinas a reativar e unidades
    if rr:
        from src.serving.resultado_relatorio import NOTA_UNIDADE, REGRA_REATIVAR
        b = ""
        if "kpis" in rr:
            b += ("<h3>Indicadores de resultado</h3><p>Números para comparar mês a mês; o primeiro corte é a linha de "
                  "base.</p>" + _tab_html(rr["kpis"]))
        if "maquinas_segmento" in rr:
            b += (f"<h3>Máquinas a reativar por segmento</h3><p>{_h.escape(REGRA_REATIVAR)}</p>"
                  + _tab_html(rr["maquinas_segmento"])
                  + f"<h3>Clientes com mais máquinas a reativar ({glossario.maiores(TOP)})</h3>"
                  + _tab_html(rr["maquinas_clientes"]))
        if "unidades_resumo" in rr:
            b += (f"<h3>Unidades do cliente</h3><p>{_h.escape(NOTA_UNIDADE.split(' O filtro')[0])}</p>"
                  + _tab_html(rr["unidades_resumo"])
                  + f"<h3>Unidades paradas ou em queda ({glossario.maiores(TOP)}, pela maior base)</h3>"
                  + _tab_html(rr["unidades_alerta"]))
        corpo.append(_sec("Resultado, máquinas a reativar e unidades", b, "sec-resultado"))
    corpo.append(_sec("7. Cuidados de leitura", li(cuidados(f))))
    if "pendencias_cadastro" in t:   # T114: o que corrigir no Zoho/S360, top 10 de cada lista
        from src.serving import pendencias_cadastro as pc
        from src.serving.relatorio import pendencias_texto
        tabs = "".join(f"<h3>{_h.escape(pc.TITULOS[k])} ({glossario.maiores(TOP)})</h3>" + _tab_html(v)
                       for k, v in pc.top(t["pendencias_cadastro"], TOP).items())
        corpo.append(_sec("8. Pendências de cadastro", f"<p>{_md_inline(pendencias_texto(f))}</p>" + tabs, "sec-pendencias"))
    apend = (_tab_html(t["tabelas"].rename(columns=_COLS_APENDICE), ("tabela",))
             + (_tab_html(t["niveis"].rename(columns=_COLS_APENDICE)) if "niveis" in t else ""))
    if not t["checagens"].empty:
        apend += ("<p>Checagens com falha (G4 = formato das saídas; G5 = faixa provável):</p>"
                  + _tab_html(t["checagens"].rename(columns=_COLS_APENDICE), ("validação", "checagem", "alvo", "detalhe")))
    corpo.append(_sec("9. Apêndice técnico", f"<details><summary>Tabelas, níveis e checagens</summary>{apend}</details>"))
    corpo.append("<footer>Previsão = cenário provável (p50); faixa provável = cenário baixo (p10) a alto (p90). Gerado "
                 "pelo notebook <code>als_kpi_completo</code> a partir de <code>Files/als_oilmodel/saida/</code>.</footer>")
    return layout_als.pagina("Relatório técnico · previsão de consumo", "".join(corpo),
                             eyebrow="ALS OilModel · relatório técnico", data=f"Corte {corte}" if corte else "",
                             head=viz_als.head() + totais_relatorio.tag(t.get("totais")),
                             scripts=viz_als.JS_BASE + viz_als.INICIAR)
