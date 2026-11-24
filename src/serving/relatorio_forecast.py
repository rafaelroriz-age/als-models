"""T82 (D34): relatório HTML de forecast gerado das tabelas `als_fc_*`, numa página só que cabe na tela do celular.

Entrada única (`ler_tabelas`): no Fabric, as tabelas Gold `<schema_gold>.als_fc_*` por Spark SQL (só o último corte e
só o que o relatório usa); local, os parquets do contrato em `Files/als_oilmodel/saida/` (ou `data/serving`). Não
depende do pacote de colagem nem das saídas na memória do notebook: qualquer notebook ou script com acesso às
tabelas gera o mesmo HTML. `html(tabelas)` é determinístico (mesma entrada → mesmo texto, sem hora de geração), para
o arquivo publicado no SharePoint (T83) só mudar quando os dados mudam.

Conteúdo: previsão de 3 e 12 meses (total, faixa p10–p90 e comparação com o mesmo período do ano anterior), gráfico
do total mensal, mês corrente da leitura diária (T81: realizado, % do previsto, projeção), previsão por segmento,
alertas (do mês parcial e do último mês fechado) e clientes para agir (ação sugerida e explicação do
`resumo_cliente`, T72). HTML e CSS puros, sem script e sem recurso externo.
Uso local: python -m src.serving.relatorio_forecast --pasta data/serving --saida relatorio_forecast.html
"""
from __future__ import annotations

import argparse
import html as _h
from pathlib import Path

import numpy as np
import pandas as pd

from src.serving.contrato import contrato

ARQUIVO_HTML = "relatorio_forecast.html"
OBRIGATORIAS = ("forecast_consumo", "resumo_cliente")
OPCIONAIS = ("acompanhamento_diario", "alertas")
COLUNAS_ENTRADA: dict[str, tuple[str, ...]] = {
    "forecast_consumo": ("nivel", "entidade_id", "entidade_nome", "segmento", "periodo", "realizado", "prev_p10",
                         "prev_p50", "prev_p90", "data_corte", "versao_modelo"),
    "resumo_cliente": ("cliente_id", "cliente_nome", "segmento", "realizado_12m", "prev_3m_p50", "prev_12m_p50",
                       "alerta_tipo", "acao_sugerida", "explicacao", "data_corte"),
    "acompanhamento_diario": ("nivel", "entidade_id", "entidade_nome", "periodo", "data_leitura", "realizado_mes",
                              "prev_p50", "pct_previsto", "projecao_mes", "situacao", "alerta_tipo",
                              "alerta_variacao_pct", "data_corte_previsao"),
    "alertas": ("tipo", "entidade_id", "entidade_nome", "segmento", "periodo", "valor_atual", "valor_base",
                "variacao_pct"),
}
TOP_SEGMENTOS = 8
TOP_ALERTAS = 8
TOP_CLIENTES = 10
MANTER = "Manter acompanhamento"
_MES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
_SITUACAO = {"abaixo": ("abaixo da faixa", "bad"), "dentro": ("dentro da faixa", "ok"),
             "acima": ("acima da faixa", "warn"), "sem_previsao": ("sem previsão", "neutral")}
_ALERTA = {"queda_no_mes": "ritmo abaixo", "sem_envio_no_mes": "sem envio no mês", "queda": "queda > 20%",
           "sem_envio": "sem envio", "churn": "churn"}


class EntradaInvalida(ValueError):
    """Tabela obrigatória ausente ou coluna do contrato faltando na entrada do relatório."""


# ---------------------------------------------------------------- leitura (função única: Gold ou parquet)
def sql_entrada(nome: str, tabela: str) -> str:
    """SQL que lê da Gold só o que o relatório usa: último corte (ou última leitura) e, no forecast, o nível segmento."""
    if nome == "forecast_consumo":
        return (f"SELECT * FROM {tabela} WHERE nivel = 'segmento' AND granularidade = 'mes' "
                f"AND data_corte = (SELECT MAX(data_corte) FROM {tabela})")
    if nome == "resumo_cliente":
        return f"SELECT * FROM {tabela} WHERE data_corte = (SELECT MAX(data_corte) FROM {tabela})"
    if nome == "acompanhamento_diario":
        return f"SELECT * FROM {tabela} WHERE data_leitura = (SELECT MAX(data_leitura) FROM {tabela})"
    return f"SELECT * FROM {tabela}"


def _filtrar(nome: str, df: pd.DataFrame) -> pd.DataFrame:
    """Mesmo recorte de `sql_entrada`, em pandas (parquet local ou tabela já lida)."""
    if nome == "forecast_consumo":
        df = df[df["nivel"] == "segmento"]
        if "granularidade" in df:
            df = df[df["granularidade"] == "mes"]
    col = {"forecast_consumo": "data_corte", "resumo_cliente": "data_corte",
           "acompanhamento_diario": "data_leitura"}.get(nome)
    if col and col in df and len(df):
        d = pd.to_datetime(df[col])
        df = df[d == d.max()]
    return df.reset_index(drop=True)


def ler_tabelas(spark=None, schema_gold: str | None = None, pasta: str | Path | None = None) -> dict[str, pd.DataFrame]:
    """Lê as entradas do relatório. Com `spark` + `schema_gold`: tabelas Gold `<schema>.als_fc_<nome>` (as opcionais
    que não existirem ficam de fora). Com `pasta`: parquets do contrato. Valida o contrato de entrada no fim."""
    nomes = (*OBRIGATORIAS, *OPCIONAIS)
    out: dict[str, pd.DataFrame] = {}
    if spark is not None:
        from src.serving import gold
        schema = gold.validar_schema(schema_gold)
        for nome in nomes:
            tabela = f"{schema}.{gold.nome_tabela(nome)}"
            if spark.catalog.tableExists(tabela):
                out[nome] = _filtrar(nome, spark.sql(sql_entrada(nome, tabela)).toPandas())
    elif pasta is not None:
        for nome in nomes:
            arq = Path(pasta) / contrato(nome).arquivo
            if arq.exists():
                out[nome] = _filtrar(nome, pd.read_parquet(arq))
    else:
        raise ValueError("informe spark + schema_gold (Fabric) ou pasta (parquets do contrato)")
    validar_entrada(out)
    return out


def validar_entrada(tabelas: dict[str, pd.DataFrame]) -> None:
    """Contrato de entrada: forecast_consumo e resumo_cliente obrigatórios; em toda tabela presente, as colunas que o
    relatório usa (subconjunto do contrato G4)."""
    erros = [f"tabela obrigatória ausente: {n}" for n in OBRIGATORIAS if n not in tabelas or tabelas[n] is None]
    for nome, cols in COLUNAS_ENTRADA.items():
        df = tabelas.get(nome)
        if df is None:
            continue
        falta = [c for c in cols if c not in df.columns]
        if falta:
            erros.append(f"{nome}: colunas ausentes {falta}")
    if not erros and tabelas["forecast_consumo"].empty:
        erros.append("forecast_consumo: sem linhas no nível segmento")
    if erros:
        raise EntradaInvalida("; ".join(erros))


# ---------------------------------------------------------------- números
def _ok(v) -> bool:
    return v is not None and not (isinstance(v, float) and np.isnan(v)) and not pd.isna(v)


def _n(v) -> str:
    return f"{float(v):,.0f}".replace(",", ".") if _ok(v) else "–"


def _p(v, sinal: bool = False) -> str:
    if not _ok(v):
        return "–"
    r = round(100 * float(v))
    return f"+{r}%" if sinal and r > 0 else f"{r}%"   # round antes do sinal: nunca "-0%"


def _m(d) -> str:
    d = pd.Timestamp(d)
    return f"{_MES[d.month - 1]}/{d.year % 100:02d}"


def _d(d) -> str:
    return f"{pd.Timestamp(d):%d/%m/%Y}"


def _e(v) -> str:
    return _h.escape("" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v))


def _preparar(tabelas: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Valida, aplica o recorte (último corte/leitura) e normaliza as datas (Spark devolve `datetime.date`)."""
    validar_entrada(tabelas)
    out = {}
    for nome, df in tabelas.items():
        if df is None or nome not in COLUNAS_ENTRADA:
            continue
        df = df.copy()
        for c in ("periodo", "data_corte", "data_leitura", "data_corte_previsao"):
            if c in df:
                df[c] = pd.to_datetime(df[c])
        out[nome] = _filtrar(nome, df)
    return out


def _total_mensal(fc: pd.DataFrame) -> pd.DataFrame:
    g = fc.groupby("periodo")[["realizado", "prev_p10", "prev_p50", "prev_p90"]].sum(min_count=1)
    return g.sort_index().reset_index()


def fatos(t: dict[str, pd.DataFrame]) -> dict:
    """Números do relatório a partir das tabelas preparadas (`_preparar`)."""
    fc = t["forecast_consumo"]
    corte = fc["data_corte"].max()
    tot = _total_mensal(fc)
    f: dict = {"corte": corte, "versao": str(fc["versao_modelo"].iat[0]).split("+")[0], "total": tot}
    for n in (3, 12):
        jan = tot[(tot["periodo"] >= corte) & (tot["periodo"] < corte + pd.DateOffset(months=n))]
        aa = tot[(tot["periodo"] >= corte - pd.DateOffset(months=12)) &
                 (tot["periodo"] < corte - pd.DateOffset(months=12 - n))]
        f[f"prev_{n}m"] = float(jan["prev_p50"].sum())
        f[f"prev_{n}m_p10"] = float(jan["prev_p10"].sum())
        f[f"prev_{n}m_p90"] = float(jan["prev_p90"].sum())
        f[f"aa_{n}m"] = float(aa["realizado"].sum()) if aa["realizado"].notna().any() else np.nan
        f[f"fim_{n}m"] = corte + pd.DateOffset(months=n - 1)
    d = t.get("acompanhamento_diario")
    f["diario"] = None
    if d is not None and len(d) and (d["nivel"] == "total").any():
        f["diario"] = d[d["nivel"] == "total"].iloc[0].to_dict()
    f["alertas_dia"] = int(d["alerta_tipo"].notna().sum()) if d is not None and len(d) else 0
    al = t.get("alertas")
    f["alertas_mes"] = int(len(al)) if al is not None else 0
    f["alertas_mes_periodo"] = al["periodo"].max() if al is not None and len(al) else None
    return f


# ---------------------------------------------------------------- HTML
CSS = """
:root{--navy:#003DA5;--accent:#0057B8;--text:#1A1A1A;--muted:#5F6672;--bg:#F5F7FA;--card:#fff;--line:#E1E5EB;
--ok:#1d7a46;--ok-soft:#e3f2e8;--warn:#9a6200;--warn-soft:#FFF7E6;--bad:#b3302f;--bad-soft:#f9e3e2;--real:#0057B8;
--prev:#eb6834;--band:rgba(235,104,52,.18)}
*{box-sizing:border-box}html,body{margin:0;padding:0}
body{font:14px/1.45 "Segoe UI","Helvetica Neue",Arial,sans-serif;color:var(--text);background:var(--bg)}
main{max-width:720px;margin:0 auto;padding:12px}
header{border-bottom:3px solid var(--navy);padding:4px 2px 10px;margin-bottom:12px}
.eyebrow{font-size:11px;font-weight:600;letter-spacing:.5px;text-transform:uppercase;color:var(--muted)}
h1{font-size:20px;color:var(--navy);margin:2px 0 4px}h2{font-size:16px;color:var(--navy);margin:0 0 8px}
.meta{font-size:12px;color:var(--muted)}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:12px}
.kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-bottom:12px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;min-width:0}
.kpi .k{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.3px;color:var(--muted)}
.kpi .v{font-size:22px;font-weight:700;font-variant-numeric:tabular-nums}
.kpi .s{font-size:12px;color:var(--muted)}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th{font-size:11px;text-transform:uppercase;color:var(--muted);text-align:left;padding:5px 4px;border-bottom:2px solid var(--line)}
td{padding:5px 4px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
.r{text-align:right}
.tag{display:inline-block;padding:0 6px;border-radius:5px;font-size:11.5px;font-weight:600;white-space:nowrap}
.tag.ok{color:var(--ok);background:var(--ok-soft)}.tag.warn{color:var(--warn);background:var(--warn-soft)}
.tag.bad{color:var(--bad);background:var(--bad-soft)}.tag.neutral{color:var(--muted);background:var(--bg)}
.cli{border-top:1px solid var(--line);padding:8px 0}.cli:first-of-type{border-top:0}
.cli b{color:var(--navy)}.cli .a{font-weight:600;margin:2px 0}.cli .x{font-size:12.5px;color:var(--muted)}
svg{width:100%;height:auto;display:block}svg text{font-size:10px;fill:var(--muted)}
.leg{font-size:11.5px;color:var(--muted);margin-top:4px}.sw{display:inline-block;width:12px;height:3px;margin:0 4px 2px 8px;vertical-align:middle}
p{margin:0 0 6px}.muted{color:var(--muted)}footer{font-size:11.5px;color:var(--muted);padding:4px 2px 24px}
@media (max-width:380px){.kpi .v{font-size:19px}main{padding:8px}}
"""


def _kpi(k: str, v: str, s: str = "") -> str:
    return f"<div class='kpi'><div class='k'>{_e(k)}</div><div class='v'>{_e(v)}</div><div class='s'>{_e(s)}</div></div>"


def _tab(cab: list[str], linhas: list[list[str]], direita: set[int]) -> str:
    th = "".join(f"<th class='r'>{_e(c)}</th>" if i in direita else f"<th>{_e(c)}</th>" for i, c in enumerate(cab))
    tr = "".join("<tr>" + "".join(f"<td class='r'>{c}</td>" if i in direita else f"<td>{c}</td>"
                                  for i, c in enumerate(r)) + "</tr>" for r in linhas)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


def _eixo(v: float, top: float) -> str:
    return f"{_n(v / 1000)}k" if top >= 10_000 else _n(v)


def _svg(tot: pd.DataFrame, corte: pd.Timestamp) -> str:
    """Total mensal: realizado dos 12 meses antes do corte e previsão p50 com faixa p10–p90 (até 12 meses)."""
    s = tot[(tot["periodo"] >= corte - pd.DateOffset(months=12)) &
            (tot["periodo"] < corte + pd.DateOffset(months=12))].reset_index(drop=True)
    if len(s) < 2:
        return ""
    W, H, e, b, t = 360, 150, 34, 18, 6
    top = float(np.nanmax(s[["realizado", "prev_p90", "prev_p50"]].to_numpy(dtype=float))) * 1.08 or 1.0
    x = lambda i: e + i * (W - e - 6) / (len(s) - 1)          # noqa: E731
    y = lambda v: t + (H - b - t) * (1 - v / top)              # noqa: E731

    def linha(col):
        return " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(s[col]) if pd.notna(v))

    fut = [i for i in s.index if pd.notna(s.at[i, "prev_p50"])]
    banda = ""
    if fut:
        pts = [f"{x(i):.1f},{y(s.at[i, 'prev_p90']):.1f}" for i in fut]
        pts += [f"{x(i):.1f},{y(s.at[i, 'prev_p10']):.1f}" for i in reversed(fut)]
        banda = f"<polygon points='{' '.join(pts)}' fill='var(--band)'/>"
    grade = "".join(f"<line x1='{e}' x2='{W - 6}' y1='{y(top * k / 3):.1f}' y2='{y(top * k / 3):.1f}' stroke='#E1E5EB'/>"
                    f"<text x='{e - 3}' y='{y(top * k / 3) + 3:.1f}' text-anchor='end'>{_eixo(top * k / 3, top)}</text>"
                    for k in range(4))
    rot = "".join(f"<text x='{x(i):.1f}' y='{H - 4}' text-anchor='middle'>{_m(p)}</text>"
                  for i, p in enumerate(s["periodo"]) if i % 4 == 0)
    return (f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='Total mensal de amostras: realizado e previsão'>"
            f"{grade}{banda}<polyline points='{linha('realizado')}' fill='none' stroke='var(--real)' stroke-width='2'/>"
            f"<polyline points='{linha('prev_p50')}' fill='none' stroke='var(--prev)' stroke-width='2' "
            f"stroke-dasharray='4 3'/>{rot}</svg><div class='leg'><span class='sw' style='background:var(--real)'></span>"
            "realizado<span class='sw' style='background:var(--prev)'></span>previsão<span class='sw' "
            "style='background:var(--band);height:9px'></span>faixa provável (p10–p90)</div>")


def _sec_mes(t: dict, f: dict) -> str:
    dia = f["diario"]
    if dia is None:
        return ("<section><h2>Mês corrente</h2><p class='muted'>Ainda sem leitura diária "
                "(<code>als_fc_acompanhamento_diario</code>): sem leitura diária, o relatório mostra só a rodada mensal.</p></section>")
    sit, cls = _SITUACAO.get(dia["situacao"], (dia["situacao"], "neutral"))
    txt = (f"Até {_d(dia['data_leitura'])}: <b>{_n(dia['realizado_mes'])}</b> amostras, "
           f"<b>{_p(dia['pct_previsto'])}</b> da previsão de {_n(dia['prev_p50'])} para {_m(dia['periodo'])}. "
           f"No ritmo atual o mês fecha em cerca de {_n(dia['projecao_mes'])} "
           f"<span class='tag {cls}'>{_e(sit)}</span>")
    d = t["acompanhamento_diario"]
    seg = d[d["nivel"] == "segmento"].sort_values(["prev_p50", "entidade_id"], ascending=[False, True]).head(TOP_SEGMENTOS)
    linhas = [[_e(r.entidade_nome), _n(r.realizado_mes), _p(r.pct_previsto),
               f"<span class='tag {_SITUACAO.get(r.situacao, ('', 'neutral'))[1]}'>"
               f"{_e(_SITUACAO.get(r.situacao, (r.situacao,))[0])}</span>"] for r in seg.itertuples()]
    return (f"<section><h2>Mês corrente</h2><p>{txt}</p>"
            + _tab(["Segmento", "Realizado", "% prev.", "Projeção"], linhas, {1, 2}) + "</section>")


def _sec_segmentos(t: dict, f: dict) -> str:
    fc, corte = t["forecast_consumo"], f["corte"]
    fut = fc[fc["periodo"] >= corte]
    g = pd.DataFrame({
        "nome": fc.groupby("entidade_id")["entidade_nome"].first(),
        "p3": fut[fut["periodo"] < corte + pd.DateOffset(months=3)].groupby("entidade_id")["prev_p50"].sum(),
        "p12": fut.groupby("entidade_id")["prev_p50"].sum(),
        "aa": fc[(fc["periodo"] >= corte - pd.DateOffset(months=12)) & (fc["periodo"] < corte)]
        .groupby("entidade_id")["realizado"].sum(min_count=1)}).reset_index()
    g = g.sort_values(["p12", "entidade_id"], ascending=[False, True]).head(TOP_SEGMENTOS)
    linhas = [[_e(r.nome), _n(r.p3), _n(r.p12), _p(r.p12 / r.aa - 1, True) if _ok(r.aa) and r.aa > 0 else "–"]
              for r in g.itertuples()]
    return ("<section><h2>Próximos meses por segmento</h2>"
            + _tab(["Segmento", "3 meses", "12 meses", "vs 12m ant."], linhas, {1, 2, 3}) + "</section>")


def _sec_alertas(t: dict, f: dict) -> str:
    partes = []
    d = t.get("acompanhamento_diario")
    if d is not None and d["alerta_tipo"].notna().any():
        a = d[d["alerta_tipo"].notna()].sort_values(["prev_p50", "entidade_id"], ascending=[False, True]).head(TOP_ALERTAS)
        linhas = [[_e(r.entidade_nome), _e(_ALERTA.get(r.alerta_tipo, r.alerta_tipo)), _p(r.alerta_variacao_pct),
                   _n(r.realizado_mes)] for r in a.itertuples()]
        partes.append(f"<p><b>No mês corrente</b> ({f['alertas_dia']} clientes, maiores previsões primeiro):</p>"
                      + _tab(["Cliente", "Sinal", "abaixo", "Realizado"], linhas, {2, 3}))
    al = t.get("alertas")
    if al is not None and len(al):
        a = al.sort_values(["valor_base", "entidade_id"], ascending=[False, True]).head(TOP_ALERTAS)
        linhas = [[_e(r.entidade_nome), _e(_ALERTA.get(r.tipo, r.tipo)), _n(r.valor_atual), _n(r.valor_base)]
                  for r in a.itertuples()]
        partes.append(f"<p><b>Último mês fechado</b> ({_m(f['alertas_mes_periodo'])}, {f['alertas_mes']} alertas, "
                      "maior base primeiro):</p>" + _tab(["Cliente", "Sinal", "No mês", "Base"], linhas, {2, 3}))
    if not partes:
        partes.append("<p class='muted'>Nenhum alerta aberto.</p>")
    return "<section><h2>Alertas</h2>" + "".join(partes) + "</section>"


def _sec_clientes(t: dict) -> str:
    r = t["resumo_cliente"]
    agir = r[r["acao_sugerida"].fillna(MANTER) != MANTER]
    agir = agir.sort_values(["realizado_12m", "cliente_id"], ascending=[False, True]).head(TOP_CLIENTES)
    if agir.empty:
        return "<section><h2>Clientes para agir</h2><p class='muted'>Nenhum cliente com ação sugerida.</p></section>"
    itens = "".join(f"<div class='cli'><b>{_e(c.cliente_nome)}</b> <span class='muted'>· {_e(c.segmento)}</span>"
                    f"<div class='a'>{_e(c.acao_sugerida)}</div><div class='x'>{_e(c.explicacao)}</div></div>"
                    for c in agir.itertuples())
    return (f"<section><h2>Clientes para agir</h2><p class='muted'>{len(agir)} maiores clientes (amostras em 12 meses) "
            f"com ação sugerida, de {int((r['acao_sugerida'].fillna(MANTER) != MANTER).sum())} no total.</p>{itens}</section>")


def html(tabelas: dict[str, pd.DataFrame], fonte: str = "") -> str:
    """Página HTML completa e estável (sem hora de geração) a partir das tabelas `als_fc_*`."""
    t = _preparar(tabelas)
    f = fatos(t)
    corte = f["corte"]
    cards = []
    for n in (3, 12):
        var = (f"{_p(f[f'prev_{n}m'] / f[f'aa_{n}m'] - 1, True)} vs mesmo período do ano anterior"
               if _ok(f[f"aa_{n}m"]) and f[f"aa_{n}m"] > 0 else "")
        cards.append(_kpi(f"Próximos {n} meses", _n(f[f"prev_{n}m"]),
                          f"{_m(corte)}–{_m(f[f'fim_{n}m'])} · faixa {_n(f[f'prev_{n}m_p10'])}–{_n(f[f'prev_{n}m_p90'])}"
                          + (f" · {var}" if var else "")))
    dia = f["diario"]
    if dia is not None:
        cards.append(_kpi("Mês corrente", _p(dia["pct_previsto"]),
                          f"{_n(dia['realizado_mes'])} de {_n(dia['prev_p50'])} previstas até {_d(dia['data_leitura'])}"))
    else:
        cards.append(_kpi("Mês corrente", "–", "sem leitura diária"))
    cards.append(_kpi("Alertas", _n(f["alertas_dia"] + f["alertas_mes"]),
                      f"{f['alertas_dia']} no mês corrente · {f['alertas_mes']} no último mês fechado"))
    leitura = f" · leitura diária {_d(dia['data_leitura'])}" if dia is not None else ""
    corpo = (f"<header><div class='eyebrow'>ALS OilModel · consumo de amostras</div>"
             f"<h1>Previsão de consumo de amostras</h1><div class='meta'>Rodada mensal de {_m(corte)} "
             f"(corte {_d(corte)}) · modelo {_e(f['versao'])}{leitura}</div></header>"
             f"<div class='kpis'>{''.join(cards)}</div>"
             f"<section><h2>Total mensal: o que esperar</h2>{_svg(f['total'], corte)}</section>"
             + _sec_mes(t, f) + _sec_segmentos(t, f) + _sec_alertas(t, f) + _sec_clientes(t)
             + "<footer>Previsão = cenário central (p50); faixa provável = p10 a p90 (8 em 10 meses caem dentro). "
               "Mês corrente: realizado até a data de leitura contra a previsão do mês inteiro; o ritmo assume coleta "
               "uniforme nos dias do mês. Fonte: " + _e(fonte or "tabelas als_fc_*") + ".</footer>")
    return ('<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>Previsão de consumo · {_m(corte)}</title><style>{CSS}</style></head>"
            f"<body><main>{corpo}</main></body></html>\n")


def gerar(destino: str | Path, spark=None, schema_gold: str | None = None, pasta: str | Path | None = None) -> Path:
    """Lê as tabelas (`ler_tabelas`) e grava o HTML em `destino` (no Fabric:
    Files/als_oilmodel/saida/relatorio_forecast.html, de onde o fluxo do SharePoint da T83 publica)."""
    tabelas = ler_tabelas(spark=spark, schema_gold=schema_gold, pasta=pasta)
    fonte = (f"Gold {schema_gold}.als_fc_*" if spark is not None else "parquets do contrato (als_fc_*)")
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html(tabelas, fonte), encoding="utf-8")
    return destino


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser(description="Relatório HTML de forecast a partir dos parquets als_fc_* (T82)")
    ap.add_argument("--pasta", required=True, help="pasta com os parquets do contrato (ex.: data/serving)")
    ap.add_argument("--saida", default=ARQUIVO_HTML)
    a = ap.parse_args(argv)
    out = gerar(a.saida, pasta=a.pasta)
    print(out)
    return out


if __name__ == "__main__":
    main()
