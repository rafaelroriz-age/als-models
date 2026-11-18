"""Relatórios HTML da rodada no Fabric (diagnóstico + backtest + pipeline completo), a partir da pasta baixada.

Gera duas páginas autônomas (CSS e SVG embutidos, sem rede, abrem offline e vão por e-mail):
  - relatorio_tecnico.html   → Rafael, Caio e time de dados: gates, backtest, calibração, achados e próximos passos.
  - relatorio_executivo.html → laboratório e gestão: linguagem simples, sem siglas.

Entrada (padrão `data/resultados/`): os CSVs/JSON baixados do Fabric e os dois relatórios extraídos das células finais
(`relatorio_limpo.html` do kpi_completo e `relatorio_backtest.html` do backtest, ver scripts/extrair_relatorio.py).
Os totais vêm desses dois relatórios (calculados no Fabric sobre a base inteira); CSVs com 1.000 linhas de dados
estão cortados no limite da exportação e só servem de amostra.

Saída fica fora do git (`data/` é ignorado): os relatórios têm nomes de clientes.

Uso: python scripts/relatorio_rodada.py [pasta_resultados] [pasta_saida]
"""
from __future__ import annotations

import html as _h
import io
import json
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
LIMITE_EXPORT = 1000

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
NOMES_MODELO = {"ingenuo_sazonal": "ingênuo sazonal", "media_movel_3": "média móvel 3m",
                "media_movel_12": "média móvel 12m", "theta": "Theta", "lgbm": "LightGBM"}


# ───────────────────────────── formatação pt-BR ─────────────────────────────

def n(v, casas: int = 0) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    s = f"{float(v):,.{casas}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def mil(v) -> str:
    v = float(v)
    if abs(v) >= 1e6:
        return f"{n(v / 1e6, 2)} mi"
    if abs(v) >= 1e3:
        return f"{n(v / 1e3, 1)} mil"
    return n(v)


def pct(v, casas: int = 1, sinal: bool = False) -> str:
    """v em fração (0,12 → 12%)."""
    if v is None or pd.isna(v):
        return "—"
    s = n(v * 100, casas) + "%"
    return ("+" + s) if sinal and v > 0 else s


def mes_txt(d: pd.Timestamp) -> str:
    return f"{MESES[d.month - 1]}/{str(d.year)[2:]}"


def esc(s) -> str:
    return _h.escape(str(s))


# ───────────────────────────── leitura ─────────────────────────────

def _fabric_json(p: Path):
    """Os .json baixados do Fabric vêm no formato de tabela de exibição: {fields, rows:[{"0": valor}, ...]}."""
    d = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(d, dict) and "rows" in d:
        return [r.get("0") for r in d["rows"]]
    return d


def _tabelas_html(p: Path) -> list[pd.DataFrame]:
    return pd.read_html(io.StringIO(p.read_text(encoding="utf-8")), decimal=",", thousands=".")


def _cartoes(t: str) -> dict[str, dict[str, str]]:
    out = {}
    for m in re.finditer(r'<div class="card"><div class="k">(.*?)</div><div class="v">(.*?)</div>'
                         r'<div class="s">(.*?)</div><div class="s2">(.*?)</div>', t):
        out[_h.unescape(m.group(1))] = {"v": _h.unescape(m.group(2)), "s": _h.unescape(m.group(3)),
                                         "s2": _h.unescape(m.group(4))}
    return out


def _serie_do_svg(t: str, corte: pd.Timestamp) -> pd.DataFrame:
    """Reconstrói a série mensal (realizado, p50, p10, p90) a partir do SVG do relatório do Fabric.

    O gráfico tem eixo y linear com rótulos conhecidos (0 … topo) e um ponto por mês. Precisão ≈ ±0,1 px (≈ ±0,1 mil
    amostras), suficiente para desenho; números exatos das tabelas têm prioridade quando existem.
    """
    s = t[t.find("<svg"):t.find("</svg>")]
    ys = [(float(y), txt) for y, txt in re.findall(r'<text text-anchor="end" x="50" y="([\d.]+)">(.*?)</text>', s)]
    def val(txt):
        txt = txt.strip()
        if txt == "0":
            return 0.0
        num, uni = txt.split(" ")
        return float(num.replace(".", "").replace(",", ".")) * (1e6 if uni == "mi" else 1e3)
    (y0, t0), (y1, t1) = ys[0], ys[-1]
    y0 -= 4; y1 -= 4  # o texto fica 4 px abaixo da linha de grade
    v0, v1 = val(t0), val(t1)
    conv = lambda y: v0 + (y0 - float(y)) * (v1 - v0) / (y0 - y1)
    pts = lambda attr: [tuple(map(float, p.split(","))) for p in attr.split()]
    linhas = re.findall(r'<polyline fill="none" points="([^"]+)" stroke="var\(--als-(real|prev)\)"', s)
    real = pts(next(a for a, k in linhas if k == "real"))
    prev = pts(next(a for a, k in linhas if k == "prev"))
    banda = pts(re.search(r'<polygon fill="var\(--als-banda\)" points="([^"]+)"', s).group(1))
    meio = len(banda) // 2
    hi, lo = banda[:meio], list(reversed(banda[meio:]))
    regs = []
    for i, (_, y) in enumerate(real):
        regs.append({"periodo": corte - pd.DateOffset(months=len(real) - i), "realizado": conv(y)})
    for i, (_, y) in enumerate(prev):
        regs.append({"periodo": corte + pd.DateOffset(months=i), "p50": conv(y),
                     "p90": conv(hi[i][1]) if i < len(hi) else None, "p10": conv(lo[i][1]) if i < len(lo) else None})
    return pd.DataFrame(regs)


def carregar(pasta: Path) -> dict:
    d: dict = {"pasta": pasta}
    rc = lambda nome, **kw: pd.read_csv(pasta / nome, **kw) if (pasta / nome).exists() else None
    d["linhas_csv"] = {p.name: sum(1 for _ in p.open(encoding="utf-8", errors="replace")) - 1
                       for p in sorted(pasta.glob("*.csv"))}
    # diagnóstico
    dg = _fabric_json(pasta / "diag.json") if (pasta / "diag.json").exists() else None
    d["diag_lakehouse"], d["diag"] = (dg[0], dg[1]) if dg else (None, [])
    # backtest
    d["vencedores"] = rc("vencedores.csv")
    d["resumo_g3"] = rc("resumo_g3.csv")
    d["g3"] = rc("g3_contrato.csv")
    d["calibracao"] = rc("calibracao.csv")
    d["cobertura"] = rc("cobertura_calibrada.csv")
    d["completude"] = rc("completude.csv")
    d["fp"] = rc("falso_positivo_alertas.csv", parse_dates=["mes"])
    d["erro_seg"] = rc("erro_por_segmento.csv")
    d["erro_cli"] = rc("erro_por_cliente.csv", dtype={"id": str})
    d["erro_mes"] = rc("erro_por_mes.csv", dtype={"id": str})
    d["alertas_v1"] = rc("alertas_als.csv", dtype=str)
    d["alertas_v2"] = rc("alertas_v2.csv", dtype=str)
    d["pot_v1"] = rc("potencial_alcancado.csv", dtype={"entidade_id": str})
    d["pot_v2"] = rc("potencial_alcancado_v2.csv", dtype={"entidade_id": str})
    rv = _fabric_json(pasta / "relatorio_views.json") if (pasta / "relatorio_views.json").exists() else None
    d["views"], d["views_ok"], d["views_falhas"] = (rv[0], rv[1], rv[2]) if rv else ([], None, [])
    # relatórios extraídos do Fabric
    bt = _tabelas_html(pasta / "relatorio_backtest.html")
    d["bt_decisao"], d["bt_horizonte"], d["bt_cobertura"], d["bt_segmentos"], d["bt_alertas"], d["bt_completude"] = bt[:6]
    tl = (pasta / "relatorio_limpo.html").read_text(encoding="utf-8")
    d["cartoes"] = _cartoes(tl)
    m = re.search(r"corte (\d{2})/(\d{2})/(\d{4})", tl)
    d["corte"] = pd.Timestamp(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = re.search(r"Contrato G4: <b>(\w+)</b> \((\d+)/(\d+)", tl)
    d["g4"] = (m.group(1), int(m.group(2)), int(m.group(3)))
    m = re.search(r"Dados:(?:</b>)? ([\d,]+) mi amostras de (\w+/\d+) a (\w+/\d+), de ([\d.]+) clientes e ([\d.]+) equipamentos em (\d+) segmentos", tl)
    d["base"] = m.groups() if m else None
    m = re.search(r"(\d+)% da previsão está em sem_segmento", tl)
    d["pct_sem_segmento_prev"] = int(m.group(1)) / 100 if m else None
    m = re.search(r"faixa provável é larga \(±(\d+)%", tl)
    d["largura_faixa"] = int(m.group(1)) / 100 if m else None
    m = re.search(r"só ~(\d+)% das amostras dele já estavam lançadas nesta data; o número final deve ficar perto de ([\d,]+) mil", tl)
    d["ultimo_mes_lancado"], d["ultimo_mes_final"] = ((int(m.group(1)) / 100, float(m.group(2).replace(",", ".")) * 1e3)
                                                      if m else (None, None))
    m = re.search(r"teve ([\d,]+) mil, contra média de ([\d,]+) mil", tl)
    d["ultimo_mes"], d["media_6m"] = ((float(m.group(1).replace(",", ".")) * 1e3, float(m.group(2).replace(",", ".")) * 1e3)
                                      if m else (None, None))
    m = re.search(r"O espaço se concentra em (.*?)\.<", tl)
    d["espaco_concentra"] = _h.unescape(m.group(1)) if m else ""
    tt = _tabelas_html(pasta / "relatorio_limpo.html")
    d["prev6"], d["segmentos"], d["faixas_pa"], d["top_pot"], d["alertas_seg"], d["top_quedas"], d["linhas_tab"], \
        d["linhas_nivel"], d["falhas"] = tt[:9]
    d["serie"] = _serie_do_svg(tl, d["corte"])
    return d


# ───────────────────────────── análise ─────────────────────────────

def analisar(d: dict) -> dict:
    a: dict = {}
    c = d["cartoes"]
    a["prev3"] = c["Previsão próximos 3 meses"]
    a["real12"] = c["Realizado últimos 12 meses"]
    a["achieved"] = c["% Achieved"]
    a["alertas"] = c["Alertas de queda > 20%"]
    # série: realizado exato onde a tabela traz o "mesmo mês do ano anterior"
    s = d["serie"].copy()
    p6 = d["prev6"].copy()
    a["prev6"] = p6
    a["yoy_prev6"] = p6["previsão (p50)"].sum() / p6["mesmo mês ano anterior"].sum() - 1
    # sazonalidade: quanto nov–abr do ano anterior fica abaixo da média dos 12 meses anteriores ao corte-1ano
    real = s.dropna(subset=["realizado"]).set_index("periodo")["realizado"]
    corte = d["corte"]
    ano_ant = real[(real.index >= corte - pd.DateOffset(months=24)) & (real.index < corte - pd.DateOffset(months=12))]
    a["sazon_nov_abr"] = p6["mesmo mês ano anterior"].mean() / ano_ant.mean() - 1 if len(ano_ant) else None
    # tendência recente: últimos 6 meses fechados (sem o mês incompleto) vs mesmos meses do ano anterior
    ult = real[real.index < corte - pd.DateOffset(months=1)].tail(6)
    ant = real.reindex([i - pd.DateOffset(months=12) for i in ult.index])
    a["tend_6m"] = ult.sum() / ant.sum() - 1 if ant.notna().all() and len(ult) == 6 else None
    # referência sazonal simples: mesmo mês do ano anterior × (1 + tendência)
    if a["tend_6m"] is not None:
        p6["referência sazonal"] = p6["mesmo mês ano anterior"] * (1 + a["tend_6m"])
        a["ref3"] = p6["referência sazonal"].head(3).sum()
    a["p50_plano"] = (p6["previsão (p50)"].max() / p6["previsão (p50)"].min() - 1)
    s_prev = s.dropna(subset=["p50"])
    a["banda_some_apos"] = int(((s_prev["p90"] - s_prev["p10"]).abs() > 1).sum())
    a["horizonte_prev"] = len(s_prev)
    # backtest
    v = d["vencedores"].set_index("nivel")
    a["venc"] = v
    g3 = d["g3"]
    a["vies_modelo"] = g3.groupby(["nivel", "modelo"])["bias_pct"].median()
    a["wape_modelo"] = g3.groupby(["nivel", "modelo"])["wape"].median()
    h = d["bt_horizonte"].set_index(["nivel", "modelo"])
    a["h"] = h
    lg = h.loc[("cliente", "lgbm")]
    mm3 = h.loc[("cliente", "media_movel_3")]
    a["lgbm_ganha_todos"] = bool((lg < mm3).all())
    a["lgbm_ganho_medio"] = 1 - lg.mean() / mm3.mean()
    th = h.loc[("cliente", "theta")]
    a["theta_cli_h_ganha"] = [c for c in h.columns if th[c] < lg[c]]
    # segmentos com nome duplicado (grafias diferentes do mesmo segmento)
    segs = sorted(d["erro_seg"]["segmento"].dropna().unique())
    norm = {}
    for sname in segs:
        k = re.sub(r"[^a-z]", "", sname.lower())
        norm.setdefault(k, []).append(sname)
    a["seg_duplicados"] = [v for v in norm.values() if len(v) > 1]
    es = d["erro_seg"][d["erro_seg"]["nivel"] == "segmento"].pivot_table(index="segmento", columns="modelo", values="wape")
    vol = d["segmentos"].set_index("segmento")["realizado 12m"]
    es = es.join(vol, how="left")
    a["erro_seg"] = es
    # calibração do modelo adotado em cada nível
    cal = d["calibracao"]
    a["cal"] = pd.concat([cal[(cal["nivel"] == niv) & (cal["modelo"] == v.loc[niv, "modelo"])] for niv in v.index])
    a["q_hi_teto"] = bool((a["cal"][a["cal"]["nivel"] == "cliente"]["q_hi"].round(6) == 3.0).any())
    a["cob"] = d["cobertura"]
    # alertas
    a1, a2 = d["alertas_v1"], d["alertas_v2"]
    a["alertas_v1_n"], a["alertas_v2_n"] = len(a1), len(a2)
    a["alertas_v2_tipo"] = a2["tipo"].value_counts().to_dict()
    fp = d["fp"]
    a["fp_tipo"] = fp.groupby("tipo")[["alertas", "recuperaram"]].sum().assign(
        taxa=lambda x: x["recuperaram"] / x["alertas"])
    # potencial
    pv1 = d["pot_v1"]
    a["pot_v1_vazio"] = pv1["pct_achieved"].isna().mean()
    sg = d["segmentos"]
    a["seg_acima_100"] = sg[sg["% Achieved"] > 100]["segmento"].tolist()
    # arquivos
    a["truncados"] = [k for k, v_ in d["linhas_csv"].items() if v_ == LIMITE_EXPORT]
    a["erro_mes_igual_cliente"] = (d["erro_mes"] is not None and d["erro_cli"] is not None
                                   and d["erro_mes"].equals(d["erro_cli"]))
    a["diag_ok"] = sum(1 for x in d["diag"] if x.get("ok"))
    a["diag_total"] = len(d["diag"])
    return a


# ───────────────────────────── gráficos (SVG) ─────────────────────────────

SERIES = ["--s1", "--s2", "--s3", "--s4", "--s5"]


def _escala(vmin, vmax, ticks=4):
    passo_bruto = (vmax - vmin) / ticks
    mag = 10 ** len(str(int(passo_bruto))) / 10 if passo_bruto >= 1 else 0.1
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= passo_bruto:
            passo = m * mag
            break
    topo = passo * ticks
    while topo < vmax:
        topo += passo
    return [vmin + i * passo for i in range(int(round((topo - vmin) / passo)) + 1)]


def svg_linhas(x_rot: list[str], series: list[dict], *, fmt=lambda v: n(v), altura=260, largura=720,
               banda: dict | None = None, rotulo_y: str = "", destaque_x: int | None = None, titulo: str = "",
               y0: float = 0.0, a_cada: int = 1) -> str:
    """Gráfico de linhas: series=[{nome, valores (None = sem ponto), cor, tracejado, grossa}]; banda={lo, hi, cor}."""
    esq, dir_, top, base = 58, 112, 14, 34
    vals = [v for s in series for v in s["valores"] if v is not None]
    if banda:
        vals += [v for v in banda["hi"] if v is not None]
    ticks = _escala(y0, max(vals))
    ymax = ticks[-1]
    W, H = largura - esq - dir_, altura - top - base
    nx = len(x_rot)
    X = lambda i: esq + (W * i / (nx - 1) if nx > 1 else W / 2)
    Y = lambda v: top + H - (v - y0) / (ymax - y0) * H
    out = [f'<svg class="chart" viewBox="0 0 {largura} {altura}" role="img" aria-label="{esc(titulo)}">']
    for t in ticks:
        out.append(f'<line class="grid" x1="{esq}" x2="{esq + W}" y1="{Y(t):.1f}" y2="{Y(t):.1f}"/>'
                   f'<text class="ax" x="{esq - 8}" y="{Y(t) + 4:.1f}" text-anchor="end">{esc(fmt(t))}</text>')
    if rotulo_y:
        out.append(f'<text class="ax" x="{esq}" y="{top - 2}" text-anchor="start" dy="-2"></text>')
    for i, r in enumerate(x_rot):
        if i % a_cada == 0 or (i == nx - 1 and (nx - 1) % a_cada >= a_cada / 2):
            out.append(f'<text class="ax" x="{X(i):.1f}" y="{altura - 12}" text-anchor="middle">{esc(r)}</text>')
    if destaque_x is not None:
        out.append(f'<line class="corte" x1="{X(destaque_x):.1f}" x2="{X(destaque_x):.1f}" y1="{top}" y2="{top + H}"/>'
                   f'<text class="ax" x="{X(destaque_x) + 4:.1f}" y="{top + 10}">corte</text>')
    if banda:
        pts = [(X(i), Y(v)) for i, v in enumerate(banda["hi"]) if v is not None]
        pts += [(X(i), Y(v)) for i, v in reversed(list(enumerate(banda["lo"]))) if v is not None]
        out.append(f'<polygon fill="var({banda["cor"]})" fill-opacity=".16" stroke="none" points="'
                   + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>')
    rotulos = []
    for s in series:
        pts = [(i, v) for i, v in enumerate(s["valores"]) if v is not None]
        if not pts:
            continue
        d = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in pts)
        w = 3 if s.get("grossa") else 2
        op = "" if s.get("grossa", True) else ' stroke-opacity=".75"'
        dash = ' stroke-dasharray="6 4"' if s.get("tracejado") else ""
        out.append(f'<polyline fill="none" stroke="var({s["cor"]})" stroke-width="{w}" stroke-linejoin="round"'
                   f' stroke-linecap="round"{dash}{op} points="{d}"/>')
        i_f, v_f = pts[-1]
        out.append(f'<circle cx="{X(i_f):.1f}" cy="{Y(v_f):.1f}" r="4" fill="var({s["cor"]})" stroke="var(--panel)" stroke-width="2"/>')
        if s.get("rotulo", True):
            rotulos.append([Y(v_f), s["nome"], X(i_f)])
        for i, v in pts:  # alvo de hover maior que a marca
            out.append(f'<circle class="hit" cx="{X(i):.1f}" cy="{Y(v):.1f}" r="9"><title>{esc(s["nome"])} · '
                       f'{esc(x_rot[i])}: {esc(fmt(v))}</title></circle>')
    rotulos.sort()
    ult = -99
    for r in rotulos:  # rótulos diretos sem sobreposição
        r[0] = max(r[0], ult + 13)
        ult = r[0]
        out.append(f'<text class="lbl" x="{r[2] + 8:.1f}" y="{r[0] + 4:.1f}">{esc(r[1])}</text>')
    out.append("</svg>")
    leg = "".join(f'<span><i style="background:var({s["cor"]})"></i>{esc(s["nome"])}</span>' for s in series)
    if banda:
        leg += f'<span><i class="band" style="background:var({banda["cor"]})"></i>{esc(banda["nome"])}</span>'
    return f'<figure class="fig"><div class="scroll">{"".join(out)}</div><figcaption class="legend">{leg}</figcaption></figure>'


def barras(itens: list[tuple[str, float, str]], *, fmt=lambda v: n(v), cor="--s1", ref: float | None = None,
           ref_rot: str = "") -> str:
    """Barras horizontais em HTML: itens=[(rótulo, valor, nota)]."""
    vmax = max([v for _, v, _ in itens] + ([ref] if ref else []))
    linhas = []
    for rot, v, nota in itens:
        w = 0 if vmax <= 0 else max(v / vmax * 100, .6)
        linhas.append(f'<div class="bar-row"><span class="bar-lab">{esc(rot)}</span><span class="bar-track">'
                      f'<span class="bar" style="width:{w:.1f}%;background:var({cor})"></span></span>'
                      f'<span class="bar-val">{esc(fmt(v))}</span>'
                      + (f'<span class="bar-note">{esc(nota)}</span>' if nota else "") + "</div>")
    refh = ""
    if ref:
        refh = (f'<div class="bar-ref" style="--x:{ref / vmax * 100:.1f}%"><span>{esc(ref_rot)}</span></div>')
    return f'<div class="bars">{refh}{"".join(linhas)}</div>'


def tabela(df: pd.DataFrame, fmts: dict | None = None, *, num: set | None = None, classe: str = "") -> str:
    fmts = fmts or {}
    num = num if num is not None else {c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])}
    cab = "".join(f'<th class="{"r" if c in num else ""}">{esc(c)}</th>' for c in df.columns)
    corpo = []
    for _, row in df.iterrows():
        tds = []
        for c in df.columns:
            v = row[c]
            txt = fmts[c](v) if c in fmts else ("—" if v is None or (isinstance(v, float) and pd.isna(v)) else
                                                (n(v) if isinstance(v, (int, float)) else str(v)))
            tds.append(f'<td class="{"r" if c in num else ""}">{txt if c in fmts and str(txt).startswith("<") else esc(txt)}</td>')
        corpo.append("<tr>" + "".join(tds) + "</tr>")
    return f'<div class="scroll"><table class="{classe}"><thead><tr>{cab}</tr></thead><tbody>{"".join(corpo)}</tbody></table></div>'


# ───────────────────────────── estilo comum ─────────────────────────────

CSS = """
/* Layout: coluna de leitura de ~980px; cabeçalho com status; seções numeradas só onde a ordem é a da análise. */
:root{
  --bg:#f5f6f4; --panel:#ffffff; --fg:#15191e; --muted:#59616b; --line:#dfe2e0; --soft:#eef0ec;
  --accent:#1f5d63; --accent-soft:#e2eeee;
  --ok:#1d7a46; --ok-soft:#e3f2e8; --warn:#9a6200; --warn-soft:#fbf0d9; --bad:#b3302f; --bad-soft:#f9e3e2;
  --s1:#2a78d6; --s2:#eb6834; --s3:#1baf7a; --s4:#eda100; --s5:#6250d6; --ink:#15191e;
  --f-display:"Archivo","Segoe UI",system-ui,sans-serif; --f-body:"Source Sans 3","Segoe UI",system-ui,sans-serif;
  --f-mono:"JetBrains Mono",ui-monospace,"Cascadia Mono",Consolas,monospace;
}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
  --bg:#101315; --panel:#171b1e; --fg:#e7eae8; --muted:#9ba4a8; --line:#2a3034; --soft:#1e2326;
  --accent:#6fb9bf; --accent-soft:#1b2c2e;
  --ok:#4cc27e; --ok-soft:#16281e; --warn:#e2a93b; --warn-soft:#2c2414; --bad:#ef6b6b; --bad-soft:#2f1a1a;
  --s1:#3987e5; --s2:#d95926; --s3:#199e70; --s4:#c98500; --s5:#9085e9; --ink:#e7eae8; color-scheme:dark}}
:root[data-theme="dark"]{
  --bg:#101315; --panel:#171b1e; --fg:#e7eae8; --muted:#9ba4a8; --line:#2a3034; --soft:#1e2326;
  --accent:#6fb9bf; --accent-soft:#1b2c2e;
  --ok:#4cc27e; --ok-soft:#16281e; --warn:#e2a93b; --warn-soft:#2c2414; --bad:#ef6b6b; --bad-soft:#2f1a1a;
  --s1:#3987e5; --s2:#d95926; --s3:#199e70; --s4:#c98500; --s5:#9085e9; --ink:#e7eae8; color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 var(--f-body);
  padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));padding-block:28px 64px}
.wrap{max-width:980px;margin:0 auto;display:flex;flex-direction:column;gap:28px}
.wrap>*,.grid>*,.grid2>*{min-width:0}
h1,h2,h3{font-family:var(--f-display);text-wrap:balance;margin:0;letter-spacing:-.01em}
h1{font-size:clamp(26px,4vw,36px);line-height:1.15;font-weight:700}
h2{font-size:22px;font-weight:650;display:flex;gap:10px;align-items:baseline}
h2 .num{font-family:var(--f-mono);font-size:13px;color:var(--accent);font-weight:500}
h3{font-size:16px;font-weight:650;margin-top:6px}
p{margin:0;max-width:72ch} .muted{color:var(--muted)} small{font-size:13px}
.eyebrow{font:500 12px/1 var(--f-mono);letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}
header.top{display:flex;flex-direction:column;gap:10px;padding-bottom:18px;border-bottom:1px solid var(--line)}
section{display:flex;flex-direction:column;gap:14px;min-width:0}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:18px 20px;min-width:0}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr))}
.grid2{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr))}
.kpi{display:flex;flex-direction:column;gap:4px}
.kpi .k{font-size:13px;color:var(--muted)} .kpi .v{font:700 30px/1.1 var(--f-display);font-variant-numeric:tabular-nums}
.kpi .s{font-size:14px;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;font-size:13px;font-weight:600;border:1px solid transparent}
.chip::before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
.chip.ok{color:var(--ok);background:var(--ok-soft)} .chip.warn{color:var(--warn);background:var(--warn-soft)}
.chip.bad{color:var(--bad);background:var(--bad-soft)} .chip.neutral{color:var(--muted);background:var(--soft)}
ul.tight{margin:0;padding-left:20px;display:flex;flex-direction:column;gap:6px;max-width:80ch}
.scroll{overflow-x:auto;max-width:100%}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th{font:600 12px/1.3 var(--f-body);text-transform:uppercase;letter-spacing:.04em;color:var(--muted);text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
tbody tr:last-child td{border-bottom:none}
.r{text-align:right}
.tag{display:inline-block;white-space:nowrap;padding:1px 7px;border-radius:5px;font-size:12px;font-weight:600}
.tag.ok{color:var(--ok);background:var(--ok-soft)} .tag.warn{color:var(--warn);background:var(--warn-soft)}
.tag.bad{color:var(--bad);background:var(--bad-soft)} .tag.neutral{color:var(--muted);background:var(--soft)}
code,.mono{font-family:var(--f-mono);font-size:.88em}
code{background:var(--soft);padding:1px 5px;border-radius:4px}
.fig{margin:0;display:flex;flex-direction:column;gap:8px}
svg.chart{width:100%;min-width:560px;height:auto;display:block}
svg .grid{stroke:var(--line);stroke-width:1}
svg .corte{stroke:var(--muted);stroke-dasharray:3 3}
svg .ax{fill:var(--muted);font:12px var(--f-body)}
svg .lbl{fill:var(--fg);font:600 12px var(--f-body)}
svg .hit{fill:transparent;stroke:none;cursor:default}
svg .hit:hover{fill:var(--fg);fill-opacity:.12}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{width:14px;height:3px;border-radius:2px;display:inline-block}
.legend i.band{height:10px;opacity:.3}
.bars{display:flex;flex-direction:column;gap:7px;position:relative}
.bar-row{display:grid;grid-template-columns:minmax(110px,190px) 1fr 74px;gap:10px;align-items:center;font-size:14px}
.bar-row .bar-note{grid-column:2/4;font-size:12px;color:var(--muted);margin-top:-4px}
.bar-lab{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bar-track{height:12px;background:var(--soft);border-radius:0 4px 4px 0;position:relative}
.bar{display:block;height:100%;border-radius:0 4px 4px 0}
.bar-val{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.callout{border-left:3px solid var(--accent);background:var(--accent-soft);padding:12px 16px;border-radius:0 8px 8px 0}
.callout.warn{border-color:var(--warn);background:var(--warn-soft)}
.callout.bad{border-color:var(--bad);background:var(--bad-soft)}
.steps{counter-reset:p;display:flex;flex-direction:column;gap:12px;margin:0;padding:0;list-style:none}
.steps>li{counter-increment:p;display:grid;grid-template-columns:34px 1fr;gap:12px}
.steps>li::before{content:counter(p);font:600 14px/32px var(--f-mono);text-align:center;width:32px;height:32px;border-radius:50%;background:var(--accent-soft);color:var(--accent)}
.steps h3{margin:4px 0 2px}
footer{font-size:13px;color:var(--muted);border-top:1px solid var(--line);padding-top:14px}
a{color:var(--accent)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:520px){.bar-row{grid-template-columns:96px 1fr 62px}.panel{padding:14px}}
"""

FONTES = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
          '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@500;600;700'
          '&family=Source+Sans+3:wght@400;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap">')


def pagina(titulo: str, corpo: str) -> str:
    return ("<!DOCTYPE html>\n<html lang=\"pt-BR\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">"
            f"<title>{esc(titulo)}</title>{FONTES}<style>{CSS}</style></head><body><div class=\"wrap\">"
            + corpo + "</div></body></html>\n")


# ───────────────────────────── relatório técnico ─────────────────────────────

def _chip(txt, cls):
    return f'<span class="chip {cls}">{esc(txt)}</span>'


def tecnico(d: dict, a: dict) -> str:
    corte = d["corte"]
    v = a["venc"]
    g4s, g4ok, g4tot = d["g4"]
    h = a["h"]
    cols_h = list(h.columns)
    falhas = d["falhas"]
    g5 = falhas[falhas["gate"] == "G5"]
    b = d["base"]
    out = []
    # cabeçalho
    out.append(f'''<header class="top"><span class="eyebrow">ALS OilModel · Rodada 2 no Fabric · leitura técnica</span>
<h1>Backtest, modelo adotado e primeira previsão escolhida por teste</h1>
<p class="muted">Corte de dados {corte:%d/%m/%Y} · diagnóstico (als_49), backtest (als_kpi_backtest, níveis segmento e cliente) e
pipeline mensal (als_kpi_completo) · gerado em {date.today():%d/%m/%Y} por <code>scripts/relatorio_rodada.py</code></p>
<div class="chips">
{_chip(f"Diagnóstico {a['diag_ok']}/{a['diag_total']} OK", "ok" if a['diag_ok'] == a['diag_total'] else "bad")}
{_chip("Backtest segmento + cliente", "ok")}
{_chip("Backtest equipamento: não rodado", "warn")}
{_chip(f"G4 {g4ok}/{g4tot}", "ok" if g4s == "APROVADO" else "bad")}
{_chip("G5 cobertura: falhou" if len(g5) else "G5 OK", "bad" if len(g5) else "ok")}
{_chip("KPI 2 (vendas): fora desta versão", "neutral")}
</div></header>''')

    # 1. resumo
    vc, vs = v.loc["cliente"], v.loc["segmento"]
    vies_lgbm = a["vies_modelo"].loc[("cliente", "lgbm")]
    bullets = [
        f'<b>Segmento: Theta adotado.</b> Erro médio {pct(vs["wape_medio"])} contra {pct(vs["wape_baseline"])} da régua '
        f'(média móvel 12m), viés {pct(vs["vies_medio"], sinal=True)}. Ganha nos 6 horizontes (G3, ganho médio '
        f'{pct(d["resumo_g3"].query("nivel==\'segmento\' and modelo==\'theta\'")["ganho_medio"].iloc[0])}).',
        f'<b>Cliente: ficou a média móvel 3m</b> ({pct(vc["wape_medio"])}). O LightGBM erra menos em todos os horizontes '
        f'({n(h.loc[("cliente","lgbm")].iloc[0],1)}% em h1 → {n(h.loc[("cliente","lgbm")].iloc[-1],1)}% em h6, '
        f'{pct(a["lgbm_ganho_medio"])} menos erro que a MM3), passou o G3, mas foi barrado pelo viés: mediana '
        f'{pct(vies_lgbm, sinal=True)} contra {pct(vc["vies_medio"], sinal=True)} da régua. Subprevê de forma sistemática.',
        f'<b>A previsão mensal ficou plana.</b> p50 de {mil(a["prev6"]["previsão (p50)"].min())} a '
        f'{mil(a["prev6"]["previsão (p50)"].max())}/mês nos 6 meses ({pct(a["p50_plano"])} de variação), enquanto '
        f'nov–abr do ano anterior ficou {pct(abs(a["sazon_nov_abr"]))} abaixo da média anual. Daí o {a["prev3"]["s2"]} '
        f'nos 3 próximos meses, com o realizado de 12 meses em {a["real12"]["s2"].split(" vs")[0]}. '
        f'O total é a soma dos segmentos (Theta), e o Theta saiu sem sazonalidade: o teste automático do statsmodels '
        f'não a detecta em séries de segmento com 36 meses.',
        f'<b>A faixa p10–p90 do total é larga demais</b> (±{pct(d["largura_faixa"], 0)} do p50): é a soma das faixas '
        f'dos segmentos, cada uma com a razão p10/p90 calibrada em conjunto para todos os segmentos (0,37–1,92), '
        f'como se os erros andassem juntos. No nível cliente a cobertura calibrada ficou em {pct(a["cob"].query("nivel==\'cliente\'")["cobertura_calibrada"].min(),0)}–'
        f'{pct(a["cob"].query("nivel==\'cliente\'")["cobertura_calibrada"].max(),0)} (alvo 80%); no segmento, '
        f'{pct(a["cob"].query("nivel==\'segmento\'")["cobertura_calibrada"].mean(),0)}. '
        + (f'O G5 reprovou: {esc(g5["detalhe"].iloc[0])}.' if len(g5) else ""),
        f'<b>O último mês entra incompleto.</b> No dia do fechamento só {pct(d["completude"].iloc[0]["fracao"],0)} das '
        f'amostras estão lançadas; out/26 aparece com {mil(d["ultimo_mes"])} e deve fechar perto de '
        f'{mil(d["ultimo_mes_final"])}. Isso puxa a média móvel para baixo e infla os alertas de queda.',
        f'<b>Alertas caíram de {a["alertas_v1_n"]} para {a["alertas_v2_n"]}</b> (base mínima de 50 amostras; '
        f'{a["alertas_v2_tipo"].get("queda",0)} queda + {a["alertas_v2_tipo"].get("sem_envio",0)} sem envio). No passado, '
        f'{pct(a["fp_tipo"].loc["queda","taxa"],0)} das quedas se recuperaram sozinhas em 2 meses.',
        f'<b>Potencial passou a existir:</b> % Achieved {a["achieved"]["v"]} ({a["achieved"]["s"]}, '
        f'{a["achieved"]["s2"]}). Antes, {pct(a["pot_v1_vazio"],0)} vazio. Segmentos acima de 100%: '
        f'{", ".join(a["seg_acima_100"])}; o benchmark desses grupos precisa de revisão.',
    ]
    out.append('<section><h2><span class="num">1</span>Resumo técnico</h2><div class="panel"><ul class="tight">'
               + "".join(f"<li>{x}</li>" for x in bullets) + "</ul></div></section>")

    # 2. diagnóstico
    dg = pd.DataFrame(d["diag"])
    if len(dg):
        dg["ok"] = dg["ok"].map(lambda x: '<span class="tag ok">OK</span>' if x else '<span class="tag bad">FALHA</span>')
        dg = dg.rename(columns={"checagem": "checagem", "ok": "status", "detalhe": "detalhe"})
        out.append(f'''<section><h2><span class="num">2</span>Diagnóstico do ambiente</h2>
<p>Lakehouse padrão <code>{esc(d["diag_lakehouse"])}</code>. Ambiente, bibliotecas, leitura das fontes S360 e Zoho e escrita em
<code>Files/als_oilmodel/saida</code> confirmados antes do backtest.</p>
<details class="panel"><summary>{a["diag_ok"]} de {a["diag_total"]} checagens OK (abrir lista)</summary>
{tabela(dg[["checagem", "status", "detalhe"]], {"status": lambda x: x}, num=set())}</details></section>''')

    # 3. backtest
    def serie_h(nivel):
        ss = []
        ordem = ["ingenuo_sazonal", "media_movel_12", "media_movel_3", "theta", "lgbm"]
        for i, m in enumerate(ordem):
            if (nivel, m) not in h.index:
                continue
            adot = v.loc[nivel, "modelo"] == m
            ss.append({"nome": NOMES_MODELO[m] + (" ★" if adot else ""), "valores": list(h.loc[(nivel, m)].values),
                       "cor": SERIES[i], "grossa": adot or m == "lgbm", "rotulo": False})
        return svg_linhas([c.upper() for c in cols_h], ss, fmt=lambda x: n(x, 0) + "%", altura=270,
                          titulo=f"Erro (WAPE) por horizonte, nível {nivel}")
    rg = d["resumo_g3"].copy()
    rg["passa_g3"] = rg["passa_g3"].map(lambda x: '<span class="tag ok">passa</span>' if x == 1 else '<span class="tag neutral">não</span>')
    rg["viés mediano"] = [a["vies_modelo"].get((r.nivel, r.modelo)) for r in rg.itertuples()]
    rg = rg.rename(columns={"horizontes_ganhos": "horizontes ganhos", "ganho_medio": "ganho médio",
                            "recortes_segmento_ganhos": "recortes ganhos", "recortes_segmento": "recortes"})
    out.append(f'''<section><h2><span class="num">3</span>Backtest: quem erra menos</h2>
<p>Origens de nov/25 a abr/26, horizontes de 1 a 6 meses. Erro = WAPE. Régua = melhor ingênuo/média do nível. Regra (doc 16 §3):
adota quem bate a régua nos 6 horizontes <b>e</b> não piora o viés absoluto médio. ★ = modelo adotado.</p>
<div class="panel"><h3>Nível segmento · erro por horizonte</h3>{serie_h("segmento")}</div>
<div class="panel"><h3>Nível cliente · erro por horizonte</h3>{serie_h("cliente")}</div>
<div class="panel"><h3>Decisão por nível</h3>{tabela(d["bt_decisao"], {"erro (WAPE)": lambda x: n(x,1)+"%", "erro da régua": lambda x: n(x,1)+"%", "viés": lambda x: n(x,1)+"%"})}</div>
<div class="panel"><h3>Gate G3 por candidato</h3>{tabela(rg[["nivel","modelo","horizontes ganhos","horizontes","ganho médio","recortes ganhos","recortes","passa_g3","viés mediano"]],
    {"ganho médio": lambda x: pct(x), "viés mediano": lambda x: pct(x, sinal=True), "passa_g3": lambda x: x})}
<p class="muted"><small>Viés mediano entre os recortes segmento × horizonte de <code>g3_contrato.csv</code>. Negativo = prevê abaixo do realizado.</small></p></div>
<div class="callout"><b>Leitura.</b> No cliente, o LightGBM é o melhor modelo em erro, mas subprevê em ~{pct(abs(vies_lgbm),0)}.
O Theta ganha do LightGBM em {", ".join(c.upper() for c in a["theta_cli_h_ganha"]) or "nenhum horizonte"} e perde a partir daí.
Um LightGBM com correção de viés por horizonte (ou combinado com a MM3) tende a passar a regra e cortar o erro do cliente em
~{pct(a["lgbm_ganho_medio"],0)}. É a melhoria J2.</div></section>''')

    # 4. erro por segmento
    es = a["erro_seg"].copy()
    es = es.sort_values("realizado 12m", ascending=False)
    es_t = es.reset_index()[["segmento", "realizado 12m", "theta", "media_movel_12", "lgbm"]].rename(
        columns={"theta": "Theta ★", "media_movel_12": "MM12 (régua)", "lgbm": "LightGBM"})
    es_t["realizado 12m"] = es_t["realizado 12m"].astype("float")
    dup = "; ".join(" × ".join(f"<code>{esc(x)}</code>" for x in g) for g in a["seg_duplicados"])
    out.append(f'''<section><h2><span class="num">4</span>Erro do nível segmento, por segmento</h2>
<p>Os segmentos grandes estão bem previstos (Sugar cane, Mobile, Grains abaixo de 10%). O erro alto se concentra em segmentos pequenos,
que pesam pouco no total. Ordenado pelo volume dos últimos 12 meses.</p>
<div class="panel">{tabela(es_t, {"realizado 12m": lambda x: "—" if pd.isna(x) else n(x), "Theta ★": lambda x: pct(x,0), "MM12 (régua)": lambda x: pct(x,0), "LightGBM": lambda x: pct(x,0)})}</div>
{f'<div class="callout warn"><b>Mesmo segmento com grafias diferentes:</b> {dup}. Viram séries separadas, pequenas e ruidosas. Normalizar o nome antes de agregar (entra na T50).</div>' if dup else ""}
</section>''')

    # 5. calibração
    cal = a["cal"].merge(a["cob"], on=["nivel", "horizonte"], how="left")
    cal_t = cal[["nivel", "modelo", "horizonte", "q_lo", "q_hi", "n", "cobertura_depois", "cobertura_calibrada"]].rename(
        columns={"cobertura_depois": "cobertura no ajuste", "cobertura_calibrada": "cobertura validada"})
    out.append(f'''<section><h2><span class="num">5</span>Faixa p10–p90: calibração e gate G5</h2>
<p>A faixa é recalibrada pela razão realizado/previsto no backtest (modo <code>razao</code>): <code>p10 = p50 × q_lo</code>,
<code>p90 = p50 × q_hi</code>. Alvo: 80% dos realizados dentro da faixa.</p>
<div class="panel">{tabela(cal_t, {"modelo": lambda x: NOMES_MODELO.get(x, x), "q_lo": lambda x: n(x,2), "q_hi": lambda x: n(x,2),
    "cobertura no ajuste": lambda x: pct(x,1), "cobertura validada": lambda x: pct(x,1)})}</div>
<div class="grid2">
<div class="callout{' bad' if a['q_hi_teto'] else ''}"><b>Cliente: faixa larga demais.</b> <code>q_lo = 0</code> e <code>q_hi</code>
chega ao teto de 3,0. Com contagens pequenas e muitos zeros, os quantis da razão empatam e a cobertura sobe para ~93%.
Calibrar por faixa de volume do cliente e sem teto fixo (melhoria J4).</div>
<div class="callout{' bad' if len(g5) else ''}"><b>G5 reprovado</b>: {esc(g5["detalhe"].iloc[0]) if len(g5) else "—"}. O gate lê a cobertura
<i>bruta</i> de todos os modelos e recortes em <code>backtest_metricas</code>, não a cobertura calibrada do modelo adotado.
Corrigir o alvo do gate junto com a J4.</div></div></section>''')

    # 6. previsão
    s = d["serie"]
    rot = [mes_txt(p) for p in s["periodo"]]
    real = [x if pd.notna(x) else None for x in s["realizado"]]
    p50 = [x if pd.notna(x) else None for x in s["p50"]]
    i_corte = next(i for i, x in enumerate(p50) if x is not None)
    p50[i_corte - 1] = real[i_corte - 1]
    lo = [x if pd.notna(x) else None for x in s["p10"]]
    hi = [x if pd.notna(x) else None for x in s["p90"]]
    ref = [None] * len(rot)
    if "referência sazonal" in a["prev6"]:
        for j, val in enumerate(a["prev6"]["referência sazonal"]):
            ref[i_corte + j] = val
        ref[i_corte - 1] = real[i_corte - 1]
    serie_svg = svg_linhas(rot, [
        {"nome": "realizado", "valores": real, "cor": "--ink", "grossa": True, "rotulo": False},
        {"nome": "previsão p50", "valores": p50, "cor": "--s2", "tracejado": True, "grossa": True},
        {"nome": "ref. sazonal", "valores": ref, "cor": "--s1", "tracejado": True, "grossa": False},
    ], banda={"lo": lo, "hi": hi, "cor": "--s2", "nome": "faixa p10–p90"}, fmt=mil, altura=300, largura=760,
        destaque_x=i_corte, titulo="Total mensal de amostras: realizado, previsão e faixa", a_cada=3)
    p6 = a["prev6"].copy()
    p6t = p6.rename(columns={"previsão (p50)": "p50", "mesmo mês ano anterior": "ano anterior"})
    fm = {"p50": mil, "p10": mil, "p90": mil, "ano anterior": mil, "referência sazonal": mil}
    out.append(f'''<section><h2><span class="num">6</span>Previsão do total: o que saiu do pipeline</h2>
<p>Realizado (série do relatório da célula final) e previsão total = soma dos segmentos (Theta). A linha azul tracejada é uma referência
simples, não um modelo: mesmo mês do ano anterior × tendência dos últimos 6 meses fechados ({pct(a["tend_6m"], sinal=True)}
contra os mesmos meses do ano anterior).</p>
<div class="panel">{serie_svg}
<p class="muted"><small>Série reconstruída do gráfico do Fabric (±0,1 mil); números exatos na tabela. A faixa só existe nos 6 horizontes
calibrados; do 7º mês em diante p10 = p90 = p50.</small></p></div>
<div class="panel">{tabela(p6t, fm)}</div>
<div class="callout warn"><b>Por que está plana.</b> O Theta do segmento roda com <code>use_test=True</code>: o statsmodels só
dessazonaliza quando um teste de autocorrelação aprova, e com 36 meses de cada segmento o teste não aprovou. Resultado: tendência sem
sazonalidade. Referência sazonal para nov–jan: {mil(a.get("ref3", float("nan")))} contra {a["prev3"]["v"]} do p50. Corrigido na T65
(sazonalidade forçada; no backtest local o erro do segmento cai de 30% para 24% e o do total de 19% para 11%).
<br><b>Teste local da T65</b> (dados locais, mesmo período do Fabric, 1 a 6 meses à frente; <u>não é resultado do Fabric</u>):
Theta com sazonalidade 24,4% de erro no segmento, viés +8,5%, erro no total 11,2%; Theta antigo 30,3%, −3,7%, 19,1%; MM12 25,7%, +10,0%, 13,5%.
Clientes reconciliados ao segmento: erro de 49,7% para 48,4% e viés +8,5% (herdado do segmento). Previsão local nov–fev: 60,6 / 46,5 / 48,1 / 49,1 mil
(a base local não tem o último mês completo; no Fabric a T63 corrige o nível). O diagnóstico anterior que atribuía a linha plana à soma das MM3 dos
clientes estava errado: o total sempre foi a soma dos segmentos. A faixa do total continua larga (J4). Só vale como resultado depois da nova rodada.</div></section>''')

    # 7. potencial
    sg = d["segmentos"].copy()
    out.append(f'''<section><h2><span class="num">7</span>Potencial e % Achieved</h2>
<p>% Achieved = realizado 12m ÷ potencial anual (D6). Potencial = ritmo do quantil 75% dos clientes parecidos (segmento, família, porte).
{esc(a["achieved"]["s"])}; {esc(a["achieved"]["s2"])}. Espaço concentrado em {esc(d["espaco_concentra"])}.</p>
<div class="grid2"><div class="panel"><h3>Clientes por faixa de % Achieved</h3>
{barras([(r["faixa de % Achieved"], r["clientes"], f'{n(r["% dos clientes"],1)}% dos clientes · {mil(r["potencial não capturado"])} não capturadas') for _, r in d["faixas_pa"].iterrows()], cor="--s1")}</div>
<div class="panel"><h3>Segmentos acima de 100%</h3><p>{", ".join(f"<code>{esc(x)}</code>" for x in a["seg_acima_100"])}.</p>
<p class="muted">Grupo inteiro acima do próprio benchmark indica grupo pequeno ou mal formado (Lubricants em 200%) ou mistura de
clientes sem segmento. Melhoria J6: tamanho mínimo do grupo e <code>sem_segmento</code> fora do benchmark.</p></div></div>
<div class="panel">{tabela(sg, {"% Achieved": lambda x: n(x,0)+"%"})}</div></section>''')

    # 8. alertas
    fp = d["fp"].copy()
    fp["mes"] = fp["mes"].map(mes_txt)
    fpt = fp.rename(columns={"taxa_falso_positivo": "voltou em 2 meses"})
    tq = d["top_quedas"]
    out.append(f'''<section><h2><span class="num">8</span>Alertas</h2>
<div class="grid">
<div class="panel kpi"><span class="k">11/11 (versão anterior)</span><span class="v">{a["alertas_v1_n"]}</span><span class="s">todos “queda”, sem base mínima</span></div>
<div class="panel kpi"><span class="k">Agora · queda</span><span class="v">{a["alertas_v2_tipo"].get("queda",0)}</span><span class="s">base ≥ 50 amostras, &gt; 20% abaixo do ano anterior</span></div>
<div class="panel kpi"><span class="k">Agora · sem envio</span><span class="v">{a["alertas_v2_tipo"].get("sem_envio",0)}</span><span class="s">0 ou 1 amostra no mês</span></div>
<div class="panel kpi"><span class="k">Falso positivo histórico · queda</span><span class="v">{pct(a["fp_tipo"].loc["queda","taxa"],0)}</span><span class="s">voltaram a ≥ 80% da base em 2 meses</span></div>
</div>
<div class="panel">{tabela(fpt, {"voltou em 2 meses": lambda x: pct(x,1)})}</div>
<div class="callout warn"><b>Parte das quedas é atraso de lançamento.</b> O alerta usa out/26, que tinha ~{pct(d["ultimo_mes_lancado"],0)} lançado.
Ajustar o mês pela curva de defasagem antes de comparar, ou confirmar em 2 meses (J5). Meta: falso positivo de queda abaixo de 20%.</div>
<div class="panel"><h3>Maiores quedas (base)</h3>{tabela(tq, {"queda %": lambda x: n(x,1)+"%"})}</div></section>''')

    # 9. defasagem
    cp = d["completude"]
    out.append(f'''<section><h2><span class="num">9</span>Defasagem de lançamento</h2>
<div class="panel">{barras([(f"{int(r.dias)} dias", r.fracao*100, "") for r in cp.itertuples()], fmt=lambda x: n(x,1)+"%", cor="--s3")}
<p class="muted"><small>Fração do mês já lançada X dias após o fim do mês (data de entrada no laboratório vs data de coleta).</small></p></div></section>''')

    # 10. arquivos e saídas
    lt = d["linhas_tab"]
    ln = d["linhas_nivel"]
    trunc = ", ".join(f"<code>{esc(x)}</code>" for x in a["truncados"])
    out.append(f'''<section><h2><span class="num">10</span>Saídas e qualidade dos arquivos baixados</h2>
<div class="grid2"><div class="panel"><h3>Tabelas geradas</h3>{tabela(lt)}</div><div class="panel"><h3>forecast_consumo por nível</h3>{tabela(ln)}</div></div>
<div class="callout warn"><ul class="tight">
<li><b>CSVs cortados em {LIMITE_EXPORT} linhas</b> (limite da exportação): {trunc}. Servem de amostra, não de total.</li>
{"<li><b><code>erro_por_mes.csv</code> é idêntico a <code>erro_por_cliente.csv</code></b>: a exportação gravou a tabela errada. O erro por mês (doc 05) ainda não foi lido.</li>" if a["erro_mes_igual_cliente"] else ""}
<li><code>forecast_vendas</code> (KPI 2) não gerada: esperado nesta versão. Views criadas: {", ".join(f"<code>{esc(x)}</code>" for x in d["views"])}.</li>
<li>Linhas de <code>forecast_consumo</code>: {n(lt.iloc[0]["linhas"])} (meta ~4 mi; eram 10,7 mi em 11/11).</li></ul></div></section>''')

    # 11. próximos passos
    passos = [
        ("Registrar a Rodada 2", "Números em docs 09 §0, 16, 05 e 19; descobertas no 13 §3; T41 (segmento/cliente) e T47 fechadas no BACKLOG. Local, automático."),
        ("J1 · Completar o último mês (feito, T63)", "Fator da curva de defasagem aplicado aos meses ainda chegando antes dos modelos e dos alertas. out/26 78,7 → 91,4 mil."),
        ("J2 · LightGBM do cliente sem viés", f"Fator multiplicativo por horizonte estimado fora da amostra (ou média LGBM+MM3). Reavaliar na regra G3 + viés. Ganho esperado ~{pct(a['lgbm_ganho_medio'],0)} no erro do cliente."),
        ("J3 · Theta sazonal e clientes reconciliados (feito, T65)", "Theta com sazonalidade forçada (segmento 30% → 24% de erro no backtest local, total 19% → 11%, viés do segmento −3,7% → +8,5%) e clientes escalados para somar o segmento (erro 49,7% → 48,4%). A faixa do total passa para a J4."),
        ("J4 · Calibração do cliente, faixa do total e G5", "Quantis por faixa de volume, sem teto fixo; faixa do total calibrada no próprio total; G5 lê a cobertura calibrada do modelo adotado."),
        ("J5 · Alertas com mês ajustado", "Queda medida sobre o mês completado pela defasagem ou confirmada em 2 meses; medir o novo falso positivo."),
        ("J6 · Benchmark do potencial", "Tamanho mínimo do grupo; sem_segmento fora; normalizar grafias de segmento."),
        ("Pacote e recolagem (humano)", "Regerar com scripts/fabric_colar.py; Rafael roda o backtest de novo (segmento,cliente e depois equipamento) e o completo; exportar erro_por_mes de novo."),
    ]
    out.append('<section><h2><span class="num">11</span>Próximos passos</h2><ol class="steps">'
               + "".join(f"<li><div><h3>{esc(t)}</h3><p>{esc(x)}</p></div></li>" for t, x in passos) + "</ol></section>")
    out.append(f'<footer>Fonte: arquivos baixados do Fabric em <code>data/resultados/</code>; totais da célula final do als_kpi_completo e '
               f'do als_kpi_backtest. Base: {esc(b[0]) if b else "—"} mi amostras ({esc(b[1]) if b else ""}–{esc(b[2]) if b else ""}), '
               f'{esc(b[3]) if b else "—"} clientes, {esc(b[4]) if b else "—"} equipamentos, {esc(b[5]) if b else "—"} segmentos.</footer>')
    return pagina("ALS OilModel · Rodada 2 técnica", "".join(out))


# ───────────────────────────── relatório executivo ─────────────────────────────

def _o_que_fazer(q: float) -> tuple[str, str]:
    if q >= 60:
        return "Ligar esta semana", "bad"
    if q >= 30:
        return "Conversar com o cliente", "warn"
    return "Acompanhar no próximo mês", "neutral"


def executivo(d: dict, a: dict) -> str:
    corte = d["corte"]
    p6 = a["prev6"]
    s = d["serie"]
    vs = a["venc"].loc["segmento"]
    vc = a["venc"].loc["cliente"]
    out = []
    mes_prox = [mes_txt(corte + pd.DateOffset(months=i)) for i in range(3)]
    out.append(f'''<header class="top"><span class="eyebrow">ALS · Análise de óleo · previsão de amostras</span>
<h1>Quantas amostras esperar de {mes_prox[0]} a {mes_prox[2]}</h1>
<p class="muted">Dados até {mes_txt(corte - pd.DateOffset(months=1))}. Primeira previsão em que o método foi escolhido por teste:
cada método previu meses do passado e ficou o que errou menos.</p></header>''')

    real12 = a["real12"]
    out.append(f'''<section class="grid">
<div class="panel kpi"><span class="k">Previsão para os próximos 3 meses</span><span class="v">{esc(a["prev3"]["v"])}</span>
<span class="s">amostras. Deve ficar entre {mil(p6["p10"].head(3).sum())} e {mil(p6["p90"].head(3).sum())}</span></div>
<div class="panel kpi"><span class="k">Últimos 12 meses</span><span class="v">{esc(real12["v"])}</span>
<span class="s">amostras, {esc(real12["s2"].replace("vs 12m anteriores","em relação aos 12 meses antes"))}</span></div>
<div class="panel kpi"><span class="k">Quanto do potencial já usamos</span><span class="v">{esc(a["achieved"]["v"])}</span>
<span class="s">faltam cerca de {esc(a["achieved"]["s2"].replace(" não capturadas",""))} amostras por ano</span></div>
<div class="panel kpi"><span class="k">Clientes que pediram atenção em {mes_txt(corte - pd.DateOffset(months=1))}</span>
<span class="v">{a["alertas_v2_tipo"].get("queda",0) + a["alertas_v2_tipo"].get("sem_envio",0)}</span>
<span class="s">{a["alertas_v2_tipo"].get("queda",0)} mandaram bem menos que há um ano; {a["alertas_v2_tipo"].get("sem_envio",0)} não mandaram nada</span></div>
</section>''')

    out.append(f'''<section><h2>Em poucas palavras</h2><div class="panel"><ul class="tight">
<li>O laboratório deve receber perto de <b>{mil(p6["previsão (p50)"].iloc[0])} amostras por mês</b> nos próximos meses.
Em {mes_prox[0]} isso é {pct(p6["previsão (p50)"].iloc[0]/p6["mesmo mês ano anterior"].iloc[0]-1, 0, sinal=True)} contra o mesmo mês do ano passado.</li>
<li><b>Dezembro a fevereiro costumam ser mais fracos</b>: no ano passado ficaram em torno de {mil(p6["mesmo mês ano anterior"].iloc[1:4].mean())}/mês.
A previsão desta rodada ainda não enxerga essa queda (a correção já foi feita e será conferida na próxima rodada). Para esses meses, trate a previsão como teto: um número mais provável está perto de
{mil(a.get("ref3", float("nan")))} somando {mes_prox[0]} a {mes_prox[2]}.</li>
<li>Os clientes ativos poderiam mandar <b>{esc(a["achieved"]["s2"].replace(" não capturadas",""))} amostras a mais por ano</b>
se amostrassem como os melhores clientes parecidos. Esse espaço está principalmente em cana-de-açúcar.</li>
</ul></div></section>''')

    # gráfico simples
    rot = [mes_txt(p) for p in s["periodo"]]
    n_hist = s["realizado"].notna().sum()
    corte_i = n_hist
    fim = corte_i + 6
    real = [x if pd.notna(x) else None for x in s["realizado"]][:fim]
    prev = [x if pd.notna(x) else None for x in s["p50"]][:fim]
    prev[corte_i - 1] = real[corte_i - 1]
    lo = [x if pd.notna(x) else None for x in s["p10"]][:fim]
    hi = [x if pd.notna(x) else None for x in s["p90"]][:fim]
    out.append(f'''<section><h2>Mês a mês</h2><div class="panel">{svg_linhas(rot[:fim], [
        {"nome": "amostras recebidas", "valores": real, "cor": "--ink", "grossa": True, "rotulo": False},
        {"nome": "previsão", "valores": prev, "cor": "--s2", "tracejado": True, "grossa": True}],
        banda={"lo": lo, "hi": hi, "cor": "--s2", "nome": "faixa provável"}, fmt=mil, altura=280, largura=760,
        destaque_x=corte_i, titulo="Amostras por mês: recebidas e previstas", a_cada=3)}
<p class="muted"><small>O último mês fechado ({mes_txt(corte - pd.DateOffset(months=1))}) ainda está chegando: parte das amostras entra no sistema dias
depois. Ele deve fechar perto de {mil(d["ultimo_mes_final"])}.</small></p></div></section>''')

    # segmentos
    sg = d["segmentos"].copy()
    linhas = []
    for _, r in sg.iterrows():
        nome = "Clientes sem segmento cadastrado" if r["segmento"] == "sem_segmento" else r["segmento"]
        ritmo = r["previsão 6m"] * 2 / r["realizado 12m"] - 1 if r["realizado 12m"] else 0
        seta, cls = ("↑", "ok") if ritmo > .05 else (("↓", "bad") if ritmo < -.05 else ("→", "neutral"))
        espaco = f'{mil(r["não capturado"])}' if r["não capturado"] > 0 else "—"
        linhas.append({"segmento": nome, "amostras em 12 meses": r["realizado 12m"],
                       "próximos 6 meses": f'<span class="tag {cls}">{seta} {mil(r["previsão 6m"])}</span>',
                       "potencial já usado": f'{n(min(r["% Achieved"], 999),0)}%', "espaço para crescer (ano)": espaco})
    out.append(f'''<section><h2>Por segmento</h2>
<p>A seta compara o ritmo previsto para os próximos 6 meses com o do último ano. “Potencial já usado” acima de 100% quer dizer que o
segmento já amostra mais que a referência.</p>
<div class="panel">{tabela(pd.DataFrame(linhas), {"próximos 6 meses": lambda x: x}, num={"amostras em 12 meses", "próximos 6 meses", "potencial já usado", "espaço para crescer (ano)"})}</div></section>''')

    # oportunidades
    tp = d["top_pot"].copy()
    tp_t = pd.DataFrame({"cliente": tp["cliente"], "segmento": tp["segmento"], "amostras em 12 meses": tp["realizado 12m"],
                         "poderia mandar por ano": tp["potencial anual"], "espaço": tp["não capturado"]})
    out.append(f'''<section><h2>Onde há mais espaço para crescer</h2>
<p>Clientes que mandam bem menos amostras do que clientes parecidos (mesmo segmento, tipo de equipamento e tamanho de frota).
É uma referência para conversa comercial, não uma meta.</p>
<div class="panel">{tabela(tp_t, num={"amostras em 12 meses", "poderia mandar por ano", "espaço"})}</div></section>''')

    # quedas
    tq = d["top_quedas"]
    q_t = []
    for _, r in tq.iterrows():
        acao, cls = _o_que_fazer(r["queda %"])
        q_t.append({"cliente": r["cliente"], "segmento": "sem segmento cadastrado" if r["segmento"] == "sem_segmento" else r["segmento"],
                    "há um ano": r["mesmo mês ano anterior"], "agora": r["mês atual"], "queda": f'{n(r["queda %"],0)}%',
                    "o que fazer": f'<span class="tag {cls}">{acao}</span>'})
    out.append(f'''<section><h2>Clientes em queda</h2>
<p>Os maiores clientes que mandaram mais de 20% menos amostras em {mes_txt(corte - pd.DateOffset(months=1))} do que no mesmo mês do ano passado.
No histórico, cerca de <b>1 em cada 3</b> volta ao normal sozinho em até 2 meses, muitas vezes porque as amostras ainda estavam a caminho.
Antes de tratar como perda, confirme com o cliente.</p>
<div class="panel">{tabela(pd.DataFrame(q_t), {"o que fazer": lambda x: x}, num={"há um ano", "agora", "queda"})}</div>
<p class="muted"><small>Ligar esta semana: queda de 60% ou mais. Conversar: 30% a 60%. Acompanhar: menos de 30%.</small></p></section>''')

    # confiança
    out.append(f'''<section><h2>O quanto confiar</h2><div class="grid2">
<div class="panel"><h3>Total e segmentos: boa base para planejar</h3><p>Testado em meses passados, o método errou em média
<b>{n(vs["wape_medio"]*100,0)} amostras a cada 100</b> por segmento, contra {n(vs["wape_baseline"]*100,0)} do método simples que usávamos de referência.
Nos segmentos grandes (cana, mobile, grãos), menos de 10.</p></div>
<div class="panel"><h3>Cliente a cliente: use como tendência</h3><p>Por cliente o erro médio é de <b>{n(vc["wape_medio"]*100,0)} a cada 100</b>.
Bom para ver quem sobe e quem cai, não para cravar o número de um cliente.</p></div></div>
<div class="callout"><b>Cuidados:</b> {d["pct_sem_segmento_prev"] and pct(d["pct_sem_segmento_prev"],0)} da previsão é de clientes sem segmento
cadastrado; completar esse cadastro melhora a leitura por segmento. A faixa provável ainda é larga e está sendo ajustada. A previsão de
faturamento ainda não entra nesta versão.</div></section>''')

    out.append('''<section><h2>Próximos passos</h2><div class="panel"><ul class="tight">
<li>Conferir, na próxima rodada, a correção que já faz a previsão enxergar a queda de dezembro a fevereiro; e fazer a previsão não contar como queda as amostras ainda a caminho.</li>
<li>Melhorar a previsão por cliente (já existe um método que erra menos e está sendo ajustado).</li>
<li>Completar o segmento dos clientes sem cadastro, com ajuda do time comercial.</li>
<li>Próxima versão deste relatório depois da nova rodada no sistema.</li></ul></div></section>''')
    out.append(f'<footer>Previsão de amostras de análise de óleo · dados até {mes_txt(corte - pd.DateOffset(months=1))} · gerado em {date.today():%d/%m/%Y}.</footer>')
    return pagina("Previsão de Amostras ALS", "".join(out))


def main(argv: list[str] | None = None) -> list[Path]:
    a_ = list(sys.argv[1:] if argv is None else argv)
    pasta = Path(a_[0]) if a_ else RAIZ / "data" / "resultados"
    saida = Path(a_[1]) if len(a_) > 1 else pasta / "relatorios"
    saida.mkdir(parents=True, exist_ok=True)
    d = carregar(pasta)
    an = analisar(d)
    arquivos = []
    for nome, fn in (("relatorio_tecnico.html", tecnico), ("relatorio_executivo.html", executivo)):
        p = saida / nome
        p.write_text(fn(d, an), encoding="utf-8")
        arquivos.append(p)
        print(f"{p} ({p.stat().st_size / 1024:.0f} KB)")
    return arquivos


if __name__ == "__main__":
    main()
