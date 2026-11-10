"""Relatório das saídas para ler DENTRO do notebook do Fabric (sem baixar arquivos; docs_fabric/18).

Quem roda o notebook não consegue baixar `Files/als_oilmodel/saida/` (OneLake sem sincronizar, sem licença). Este
módulo resume as saídas do contrato em tabelas pequenas e num texto Markdown curto, que se copia da saída da
célula e se cola no Teams/e-mail. Também grava `relatorio.md` e `relatorio.html` na pasta de saída (para quem tem
acesso ao lakehouse). Pandas puro, roda igual local e no Fabric.
"""
from __future__ import annotations

import pandas as pd

from src.serving.contrato import aprovado, validar_todas

MESES_PREV = 6
AUSENTES_NA_DEV = ("forecast_vendas", "backtest_metricas")   # não geradas na versão dev (docs_fabric/09 §6)
TOP = 10


def _fmt(v) -> str:
    try:
        if v is None or pd.isna(v):
            return "—"
    except (TypeError, ValueError):
        pass
    if isinstance(v, float):
        return f"{v:,.0f}".replace(",", ".") if abs(v) >= 100 else f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    return str(v)


def _md(df: pd.DataFrame) -> str:
    """Tabela Markdown sem depender de `tabulate` (pode não existir no Fabric)."""
    if df.empty:
        return "_(vazio)_"
    cab = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    lin = ["| " + " | ".join(_fmt(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join([cab, sep, *lin])


def checagens(saidas: dict[str, pd.DataFrame]) -> list[dict]:
    """validar_todas sem a ausência esperada das saídas que a versão dev não gera (mesma regra do conferir_saida)."""
    return [r for r in validar_todas(saidas)
            if not (r["checagem"] == "saida_presente" and r["alvo"] in AUSENTES_NA_DEV)]


def resumo(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None) -> dict[str, pd.DataFrame]:
    """Tabelas pequenas do relatório, por nome. `resultados` = validar_todas(saidas) (recalcula se None)."""
    res = checagens(saidas) if resultados is None else resultados
    out: dict[str, pd.DataFrame] = {}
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
        out["niveis"] = fc.groupby(["nivel", "granularidade"]).agg(
            entidades=("entidade_id", "nunique"), linhas=("periodo", "size")).reset_index()
        # total = soma dos segmentos (nível mais agregado), série mensal
        base = fc[(fc["granularidade"] == "mes") & (fc["nivel"] == "segmento")]
        if base.empty:
            base = fc[fc["granularidade"] == "mes"]
        tot = base.groupby("periodo")[["realizado", "prev_p10", "prev_p50", "prev_p90", "potencial"]].sum(min_count=1)
        corte = pd.to_datetime(fc["data_corte"]).max()
        hist = tot[tot.index < corte].tail(6)
        prev = tot[tot.index >= corte].head(MESES_PREV)
        out["total_mensal"] = pd.concat([hist, prev]).reset_index()
        if "segmento" in base and prev.size:
            seg = base[base["periodo"].isin(prev.index)].groupby("segmento")[["prev_p50", "potencial"]].sum(min_count=1)
            out["prev_por_segmento"] = seg.sort_values("prev_p50", ascending=False).reset_index()

    pa = saidas.get("pct_achieved")
    if pa is not None and len(pa):
        cli = pa[pa["nivel"] == "cliente"] if "nivel" in pa else pa
        com = cli.dropna(subset=["pct_achieved"])
        out["pct_achieved_resumo"] = pd.DataFrame([{
            "clientes": len(cli), "com potencial": len(com),
            "mediana %": com["pct_achieved"].median() * 100 if len(com) else None,
            "abaixo de 50%": int((com["pct_achieved"] < 0.5).sum()),
            "acima de 100%": int((com["pct_achieved"] > 1).sum())}])
        cols = ["entidade_nome", "segmento", "realizado_12m", "potencial_12m", "pct_achieved"]
        gap = com.assign(gap=com["potencial_12m"] - com["realizado_12m"]).nlargest(TOP, "gap")
        out["maior_gap_potencial"] = gap[cols + ["gap"]].reset_index(drop=True)

    al = saidas.get("alertas")
    if al is not None:
        out["alertas_por_tipo"] = (al.groupby(["tipo", "segmento"]).size().rename("alertas").reset_index()
                                   .sort_values("alertas", ascending=False) if len(al) else
                                   pd.DataFrame(columns=["tipo", "segmento", "alertas"]))
        q = al[al["tipo"] == "queda"].nlargest(TOP, "valor_base") if len(al) else al
        q = q.assign(variacao_pct=q["variacao_pct"] * 100).rename(columns={"variacao_pct": "queda %"})
        out["maiores_quedas"] = q[["entidade_nome", "segmento", "periodo", "valor_base", "valor_atual", "queda %"]
                                  ].reset_index(drop=True)
    return out


def markdown(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None, titulo: str = "") -> str:
    """Texto curto para colar no Teams/e-mail."""
    res = checagens(saidas) if resultados is None else resultados
    t = resumo(saidas, res)
    ok = aprovado(res)
    falhas = len(t["checagens"])
    partes = [f"## {titulo or 'ALS OilModel: resultado da execução'}", "",
              f"**Contrato G4: {'APROVADO' if ok else 'REPROVADO'}** ({len(res) - falhas}/{len(res)} checagens ok)", ""]
    secoes = [("Tabelas geradas", "tabelas"), ("Checagens com falha", "checagens"),
              ("Total mensal (soma dos segmentos): 6 meses de histórico + previsão", "total_mensal"),
              (f"Previsão p50 dos próximos {MESES_PREV} meses por segmento", "prev_por_segmento"),
              ("% Achieved (clientes)", "pct_achieved_resumo"),
              (f"Top {TOP} clientes com maior potencial não capturado (12m)", "maior_gap_potencial"),
              ("Alertas por tipo e segmento", "alertas_por_tipo"), (f"Top {TOP} quedas (maior base)", "maiores_quedas")]
    for tit, chave in secoes:
        if chave in t and not (chave == "checagens" and t[chave].empty):
            partes += [f"### {tit}", "", _md(t[chave].head(15)), ""]
    return "\n".join(partes)


def html(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None) -> str:
    """Mesmo conteúdo em HTML simples (para `displayHTML` no Fabric)."""
    res = checagens(saidas) if resultados is None else resultados
    t = resumo(saidas, res)
    ok = aprovado(res)
    cor = "#1a7f37" if ok else "#cf222e"
    corpo = [f"<h2>ALS OilModel: resultado da execução</h2><p style='font-size:16px;color:{cor}'><b>Contrato G4: "
             f"{'APROVADO' if ok else 'REPROVADO'}</b> ({len(res) - len(t['checagens'])}/{len(res)} checagens ok)</p>"]
    for nome, df in t.items():
        if nome == "checagens" and df.empty:
            continue
        corpo.append(f"<h3>{nome.replace('_', ' ')}</h3>" + df.head(15).to_html(index=False, na_rep="—",
                     float_format=lambda v: f"{v:,.2f}", border=0))
    estilo = ("<style>.alsr table{border-collapse:collapse;font:13px sans-serif}.alsr td,.alsr th{padding:3px 8px;"
              "border-bottom:1px solid #ddd;text-align:right}.alsr th{background:#f3f3f3}</style>")
    return estilo + "<div class='alsr'>" + "".join(corpo) + "</div>"
