"""Relatório do backtest (notebook als_52, T41) para ler no Fabric e copiar: quão bem cada modelo previu o passado.

Conta a história na ordem da decisão: (1) qual modelo fica em cada nível e por quê, (2) quanto ele erra por
horizonte contra a régua (ingênuo/médias), (3) se a faixa p10–p90 cobre o realizado 80% das vezes (antes e depois
da calibração), (4) onde erra mais (segmentos), (5) quanto do último mês ainda falta chegar (defasagem).
Entrada: o dicionário de `backtest_fabric.avaliar` (+ `completude` opcional). Pandas puro.
"""
from __future__ import annotations

import pandas as pd

from src.backtest.comparacao import TODOS
from src.serving.relatorio_html import _md_inline, _tab_html
from src.serving.relatorio_texto import _md, _pct

_NOMES = {"ingenuo_sazonal": "ingênuo sazonal (repete o ano anterior)", "media_movel_3": "média dos últimos 3 meses",
          "media_movel_12": "média dos últimos 12 meses", "theta": "Theta", "tsb": "TSB (demanda intermitente)",
          "lgbm": "LightGBM global com faixa",
          "sazonal_tendencia": "ano anterior × tendência a/a", "media12_indice": "média 12 meses × índice sazonal"}


def _nome(m: str) -> str:
    return _NOMES.get(m, m)


def tabelas(res: dict) -> dict[str, pd.DataFrame]:
    """Tabelas curtas do relatório."""
    out = {}
    v = res["vencedores"]
    out["decisao"] = pd.DataFrame({
        "nível": v["nivel"], "modelo adotado": v["modelo"].map(_nome), "erro (WAPE)": v["wape_medio"] * 100,
        "régua": v["baseline"].map(_nome), "erro da régua": v["wape_baseline"] * 100,
        "viés": v["vies_medio"] * 100, "por quê": v["motivo"]})
    t = res["tabela"]
    g = t[t["segmento"] == TODOS]
    out["por_horizonte"] = (g.pivot_table(index=["nivel", "modelo"], columns="horizonte", values="wape") * 100
                            ).round(1).rename(columns=lambda h: f"h{h}").reset_index()
    cal = res.get("cobertura_calibrada")
    antes = t[(t["segmento"] == TODOS) & t["cobertura"].notna()]
    antes = antes.merge(v[["nivel", "modelo"]], on=["nivel", "modelo"])[["nivel", "horizonte", "cobertura"]]
    if cal is not None and len(cal):
        c = cal.merge(antes, on=["nivel", "horizonte"], how="left")
        out["cobertura"] = pd.DataFrame({"nível": c["nivel"], "horizonte": c["horizonte"],
                                         "cobertura antes %": c["cobertura"] * 100,
                                         "cobertura calibrada %": c["cobertura_calibrada"] * 100})
    es = res.get("erro_por_segmento")
    if es is not None and len(es):
        e = es.merge(v[["nivel", "modelo"]], on=["nivel", "modelo"])
        e = e[e["nivel"] == "cliente"] if (e["nivel"] == "cliente").any() else e
        out["segmentos"] = (e.sort_values("wape", ascending=False)
                            .assign(wape=lambda d: d["wape"] * 100, mape=lambda d: d["mape"] * 100,
                                    bias_pct=lambda d: d["bias_pct"] * 100)
                            [["segmento", "n", "wape", "mape", "bias_pct"]]
                            .rename(columns={"wape": "WAPE %", "mape": "MAPE %", "bias_pct": "viés %"}).head(12))
    fp = res.get("falso_positivo_alertas")
    if fp is not None and len(fp):
        out["alertas"] = fp.assign(mes=pd.to_datetime(fp["mes"]), taxa_falso_positivo=fp["taxa_falso_positivo"] * 100
                                   ).rename(columns={"taxa_falso_positivo": "% que voltou em 2 meses"})
    comp = res.get("completude")
    if comp is not None and len(comp):
        out["completude"] = comp.assign(fracao=comp["fracao"] * 100).rename(
            columns={"dias": "dias após o fim do mês", "fracao": "% do mês já lançado"})
    return out


def frases(res: dict) -> list[str]:
    v = res["vencedores"]
    s = []
    for _, r in v.iterrows():
        if r["modelo"] in ("ingenuo_sazonal", "media_movel_3", "media_movel_12"):
            s.append(f"**{r['nivel'].capitalize()}: nenhum candidato bateu a régua** com segurança; fica "
                     f"{_nome(r['modelo'])} (erro {_pct(r['wape_medio'], 1)}).")
        else:
            ganho = 1 - r["wape_medio"] / r["wape_baseline"] if r["wape_baseline"] else float("nan")
            s.append(f"**{r['nivel'].capitalize()}: {_nome(r['modelo'])}** erra {_pct(r['wape_medio'], 1)} contra "
                     f"{_pct(r['wape_baseline'], 1)} da régua ({_nome(r['baseline'])}): {_pct(ganho)} menos erro, "
                     f"com viés de {_pct(r['vies_medio'], 1, True)}.")
    cal = res.get("cobertura_calibrada")
    if cal is not None and len(cal):
        s.append(f"**Faixa calibrada:** depois do ajuste, o realizado cai dentro de p10–p90 em "
                 f"{_pct(cal['cobertura_calibrada'].min())} a {_pct(cal['cobertura_calibrada'].max())} dos casos "
                 "(alvo 80%).")
    fp = res.get("falso_positivo_alertas")
    if fp is not None and len(fp) and fp["alertas"].sum():
        chaves = ["tipo", "confirmar"] if "confirmar" in fp else ["tipo"]
        for k, g in fp.groupby(chaves):
            tipo, conf = (k[0], k[1]) if len(chaves) == 2 else (k[0] if isinstance(k, tuple) else k, 1)
            if g["alertas"].sum() and not (tipo == "sem_envio" and conf > 1):   # sem envio não usa confirmação
                rot = f" confirmada em {int(conf)} meses" if conf > 1 else ""
                s.append(f"**Alertas `{tipo}`{rot} no passado:** {_pct(g['recuperaram'].sum() / g['alertas'].sum())} "
                         f"dos {int(g['alertas'].sum())} clientes voltaram a ≥ 80% da base em até 2 meses "
                         "(falso positivo).")
    comp = res.get("completude")
    if comp is not None and len(comp):
        d0 = comp.loc[comp["dias"] == comp["dias"].min(), "fracao"].iat[0]
        d30 = comp.loc[(comp["dias"] - 30).abs().idxmin(), "fracao"]
        s.append(f"**Defasagem de lançamento:** no dia em que o mês fecha, só {_pct(d0)} das amostras já entraram no "
                 f"laboratório; 30 dias depois, {_pct(d30)}. O último mês fechado aparece menor do que vai ser.")
    return s


def markdown(res: dict) -> str:
    t = tabelas(res)
    p = ["## ALS OilModel: backtest do consumo (quão bem cada modelo previu o passado)", "",
         "Cada modelo foi treinado em cortes passados e comparado com o que aconteceu depois (1 a 6 meses à frente). "
         "Erro = WAPE (soma dos erros ÷ soma do realizado). Só é adotado o modelo que erra menos que a régua em todos "
         "os horizontes sem aumentar o viés (doc 16).", "", "### Decisão", ""]
    p += [f"- {x}" for x in frases(res)] + ["", _md(t["decisao"]), "", "### Erro por horizonte (WAPE %)", "",
                                            _md(t["por_horizonte"]), ""]
    for chave, tit in (("cobertura", "Faixa p10–p90: cobertura antes e depois da calibração"),
                       ("segmentos", "Onde o modelo adotado erra mais (nível cliente, por segmento)"),
                       ("alertas", "Alertas: quantos voltaram ao normal (falso positivo)"),
                       ("completude", "Defasagem de lançamento")):
        if chave in t:
            p += [f"### {tit}", "", _md(t[chave]), ""]
    return "\n".join(p)


def html(res: dict) -> str:
    t = tabelas(res)
    corpo = ["<h2>ALS OilModel · backtest do consumo</h2><p>Cada modelo foi treinado em cortes passados e comparado "
             "com o que aconteceu depois. Erro = WAPE. Só é adotado o modelo que erra menos que a régua em todos os "
             "horizontes sem aumentar o viés.</p><h3>Decisão</h3><ul>"
             + "".join(f"<li>{_md_inline(x)}</li>" for x in frases(res)) + "</ul>" + _tab_html(t["decisao"]),
             "<h3>Erro por horizonte (WAPE %)</h3>" + _tab_html(t["por_horizonte"])]
    for chave, tit in (("cobertura", "Faixa p10–p90: cobertura antes e depois da calibração"),
                       ("segmentos", "Onde o modelo adotado erra mais"),
                       ("alertas", "Alertas: quantos voltaram ao normal (falso positivo)"),
                       ("completude", "Defasagem de lançamento")):
        if chave in t:
            corpo.append(f"<h3>{tit}</h3>" + _tab_html(t[chave]))
    estilo = ("<style>.alsb{font:14px/1.45 'Segoe UI',sans-serif;max-width:980px}.alsb table{border-collapse:collapse;"
              "font-size:13px}.alsb td,.alsb th{padding:3px 9px;border-bottom:1px solid #ddd;text-align:right}"
              ".alsb td:first-child,.alsb th:first-child{text-align:left}.alsb th{background:#f6f8fa}</style>")
    return estilo + "<div class='alsb'>" + "".join(corpo) + "</div>"
