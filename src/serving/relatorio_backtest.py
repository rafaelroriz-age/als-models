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


_REGUAS = ("ingenuo_sazonal", "media_movel_3", "media_movel_12")
_SO_BACKTEST = ("lgbm_cv",)   # derivado que não é adotável em produção (backtest_fabric.DERIVADOS_SO_BACKTEST)


def _faixa(s: pd.Series) -> str:
    """'17–22%' (mínimo e máximo de WAPE por horizonte); um número só quando iguais."""
    a, b = _pct(s.min()), _pct(s.max())
    return a if a == b else f"{a[:-1]}–{b}"


def _par(a: float, b: float) -> str:
    """'22,7% contra 22,6%'; com duas casas quando uma casa não mostra a diferença."""
    casas = 1 if _pct(a, 1) != _pct(b, 1) else 2
    return f"{_pct(a, casas)} contra {_pct(b, casas)}"


def _geral(tabela: pd.DataFrame) -> pd.DataFrame:
    """Linhas do recorte 'todos os segmentos': TODOS no backtest, 'todos' no contrato `backtest_metricas`.
    Com várias rodadas (data_corte), fica a mais recente; com vários KPIs, o consumo real."""
    t = tabela[tabela["segmento"].astype(str).str.upper() == TODOS]
    if "kpi" in t and (t["kpi"] == "consumo_real").any():
        t = t[t["kpi"] == "consumo_real"]
    if "data_corte" in t and len(t):
        t = t[pd.to_datetime(t["data_corte"]) == pd.to_datetime(t["data_corte"]).max()]
    return t


def _regua(g: pd.DataFrame, venc: pd.DataFrame, nivel: str) -> str | None:
    v = venc[venc["nivel"] == nivel] if len(venc) and "baseline" in venc else pd.DataFrame()
    if len(v) and pd.notna(v["baseline"].iat[0]) and v["baseline"].iat[0] in set(g["modelo"]):
        return v["baseline"].iat[0]
    b = g[g["modelo"].isin(_REGUAS)]
    return b.groupby("modelo")["wape"].mean().idxmin() if len(b) else None


def _rejeitados(g: pd.DataFrame, adotado: str, regua: str) -> list[str]:
    """Candidatos (não régua, adotáveis) com WAPE médio menor que o do adotado: os que precisam de explicação."""
    w = g.groupby("modelo")["wape"].mean()
    if adotado not in w:
        return []
    cand = w[~w.index.isin(_REGUAS + _SO_BACKTEST) & (w.index != adotado) & (w < w[adotado])]
    return list(cand.sort_values().index[:3])


def _por_que_nao(g: pd.DataFrame, nome: str, adotado: str, regua: str) -> str:
    """Uma frase: o candidato erra menos que o adotado na média, mas não passou o G3 (horizonte perdido para a
    melhor régua daquele horizonte) e/ou tem viés maior que o da régua. O viés é comparado como em
    `backtest_fabric.vencedores` (média do módulo do viés de cada horizonte, doc 16 §3)."""
    c = g[g["modelo"] == nome].set_index("horizonte")
    melhor = g[g["modelo"].isin(_REGUAS)].groupby("horizonte")["wape"].min()
    r = g[g["modelo"] == regua]
    perdeu = [h for h in c.index if h in melhor.index and not c.at[h, "wape"] < melhor.at[h]]
    vc, vr = c["bias_pct"].mean(), r["bias_pct"].mean()
    mc, mr = c["bias_pct"].abs().mean(), r["bias_pct"].abs().mean()
    vies_pior = mc > mr + 1e-9
    a = g[g["modelo"] == adotado]["wape"]
    txt = (f"{_nome(nome)} erra {_faixa(c['wape'])} conforme o horizonte (média {_pct(c['wape'].mean(), 1)}), "
           f"menos que o adotado, {_nome(adotado)} ({_faixa(a)}, média {_pct(a.mean(), 1)}), mas ficou de fora: ")
    vies = f"viés médio {_pct(vc, 1, True)} contra {_pct(vr, 1, True)} na régua"
    if abs(abs(vc) - mc) > 5e-4 or abs(abs(vr) - mr) > 5e-4:   # o sinal muda entre horizontes: a regra usa o módulo
        casas = 1 if _pct(mc, 1) != _pct(mr, 1) else 2          # empate no arredondamento: mostra a diferença
        vies += f"; em módulo, horizonte a horizonte, {_pct(mc, casas)} contra {_pct(mr, casas)}"
    motivos = []
    if perdeu:
        lst = ", ".join(f"h{int(h)} ({_par(c.at[h, 'wape'], melhor.at[h])})" for h in perdeu)
        motivos.append(f"perde para a régua em {lst}, e a regra exige ganhar em todos os horizontes (G3)")
    if vies_pior:
        motivos.append(f"tem viés maior que o da régua ({vies}), e a regra não aceita trocar a régua por um "
                       f"modelo mais puxado para {'cima' if vc > 0 else 'baixo'}")
    else:
        motivos.append(f"o viés não foi o problema ({vies})")
    return txt + "; ".join(motivos) + "."


def explicacao_niveis(res: dict) -> list[str]:
    """T135: por que cada nível ficou com o modelo que ficou, com os números do backtest.
    (1) candidato que erra menos que o adotado na média e foi recusado: qual condição falhou (G3 por horizonte e/ou
    viés), com o viés de cada um; (2) por que a régua do segmento e a do cliente são diferentes; (3) o ingênuo
    sazonal (repetir o ano anterior) contra a régua de cada nível: a sazonalidade entra como índice sobre o nível.
    `res`: {tabela (backtest ou contrato `backtest_metricas`), vencedores}. Lista vazia sem dados."""
    tab, venc = res.get("tabela"), res.get("vencedores")
    if tab is None or not len(tab):
        return []
    venc = venc if venc is not None else pd.DataFrame()
    geral = _geral(tab)
    s, reguas = [], {}
    for nivel in [n for n in ("segmento", "cliente", "equipamento") if n in set(geral["nivel"])]:
        g = geral[geral["nivel"] == nivel]
        regua = _regua(g, venc, nivel)
        if regua is None:
            continue
        reguas[nivel] = (regua, g)
        v = venc[venc["nivel"] == nivel] if len(venc) else pd.DataFrame()
        adotado = v["modelo"].iat[0] if len(v) else regua
        for nome in _rejeitados(g, adotado, regua):
            s.append(f"**{nivel.capitalize()}, por que não {_nome(nome)}:** " + _por_que_nao(g, nome, adotado, regua))
    if len({r for r, _ in reguas.values()}) > 1:
        partes = []
        for nivel, (regua, g) in reguas.items():
            w = g[g["modelo"].isin(_REGUAS)].groupby("modelo")["wape"].mean()
            outras = ", ".join(f"{_nome(m)} {_pct(x, 1)}" for m, x in w.drop(regua).sort_values().items())
            partes.append(f"no {nivel}, {_nome(regua)} (erro médio {_pct(w[regua], 1)}; {outras})")
        s.append("**Por que a régua muda de um nível para outro:** a régua de cada nível é a previsão simples que "
                 "menos errou nele, medida no mesmo backtest: " + "; ".join(partes) + ". O segmento soma muitos "
                 "clientes e varia pouco de um mês para outro: a média longa filtra o ruído. O cliente muda de "
                 "patamar (entra, sai, cresce ou encolhe): a média curta acompanha o patamar atual.")
    ing = [(n, g[g["modelo"] == "ingenuo_sazonal"]["wape"], g[g["modelo"] == r]["wape"], g)
           for n, (r, g) in reguas.items() if r != "ingenuo_sazonal" and (g["modelo"] == "ingenuo_sazonal").any()]
    if ing and all(i.mean() > r.mean() for _, i, r, _ in ing):
        def _pior(i, g):
            return i.mean() >= g.groupby("modelo")["wape"].mean().max() - 1e-12

        partes = [f"{n} {_faixa(i)} contra {_faixa(r)} da régua" + (", o pior dos modelos" if _pior(i, g) else "")
                  for n, i, r, g in ing]
        s.append("**Repetir o ano anterior (ingênuo sazonal):** erra mais que a régua em todos os níveis ("
                 + "; ".join(partes) + "). Repetir o mês do ano anterior carrega o ruído daquele mês; por isso a "
                 "sazonalidade entra como índice sobre o nível (média dos últimos 12 meses × índice do mês, "
                 "`media12_indice`), e não como repetição do ano anterior.")
    return s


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
    s += explicacao_niveis(res)   # T135: candidato recusado (G3/viés), régua por nível, ingênuo sazonal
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
