"""Backtest do KPI 1 Real no Fabric (T41) e previsão de produção com o modelo vencedor (T43).

Recebe a mesma série do pipeline mensal (`dev.series_mensais`: nivel, entidade_id, segmento, periodo, y), roda os
candidatos do doc 16 contra os baselines por origem móvel (`harness.rolling_origin`), monta a tabela modelo × nível
× segmento × horizonte (`comparacao.tabela_comparativa`), aplica o gate G3 com a regra do viés (doc 16 §3) e escolhe
o vencedor de cada nível. Também mede MAPE/MAE por mês, segmento e cliente (doc 05) e calibra a faixa p10–p90
(`src.models.calibracao`). Pandas puro + lightgbm/statsmodels (existem no runtime do Fabric; `als_49` confere).

Modelos (nomes fixos, os três primeiros são os baselines de `comparacao.BASELINES`):
  ingenuo_sazonal, media_movel_3, media_movel_12   régua
  theta                                             estatístico barato (segmento e cliente)
  tsb                                               demanda intermitente (equipamento)
  lgbm                                              LightGBM global com quantis (todos os níveis)
  sazonal_tendencia, media12_indice                 T127: sazonais simples (segmento e cliente), `baselines`
O nível total (soma dos segmentos de cada modelo) é comparado à parte (`tabela_total`, `vencedor_total`): em
produção o total é a soma do segmento adotado, então não entra em `vencedores`/vencedores.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest.comparacao import TODOS, avaliar_g3, resumo_g3, tabela_comparativa
from src.backtest.harness import resumir, rolling_origin
from src.models import calibracao
from src.serving.saidas import backtest_metricas

BASELINES = ("ingenuo_sazonal", "media_movel_3", "media_movel_12")
SAZONAIS = ("sazonal_tendencia", "media12_indice")   # T127
MODELOS_POR_NIVEL = {"segmento": BASELINES + ("theta", "lgbm") + SAZONAIS,
                     "cliente": BASELINES + ("theta", "lgbm") + SAZONAIS,
                     "equipamento": BASELINES + ("tsb", "lgbm")}
MIN_N_TOTAL = 12                  # pares mínimos para calibrar a faixa do total
TREINO_MAX_SERIES_LGBM = 30_000   # séries no treino do LightGBM (amostra estável); a previsão cobre todas
LOTE_PREVISAO = 20_000
FATOR_VIES_LIM = (0.5, 2.0)       # T64: limites do fator multiplicativo de correção do viés
DERIVADOS_SO_BACKTEST = ("lgbm_cv",)   # precisam do histórico de previsões do backtest; não são adotáveis em produção
CANDIDATOS_VIES = ("lgbm_cv", "lgbm_mm3")   # derivados do LightGBM (cliente), calculados sobre as previsões do backtest


# ---------------------------------------------------------------- modelos (assinatura do harness: f(treino, h))
def _futuro(treino: pd.DataFrame, h: int) -> tuple[np.ndarray, pd.DatetimeIndex]:
    ult = treino["periodo"].max()
    return treino["id"].unique(), pd.date_range(ult + pd.offsets.MonthBegin(1), periods=h, freq="MS")


def ingenuo_sazonal(treino: pd.DataFrame, h: int) -> pd.DataFrame:
    """y(t − 12); série com < 12 meses ou sem o mês repete o último valor. Vetorizado (equivale a baselines.ingenuo_sazonal)."""
    ids, fut = _futuro(treino, h)
    t = treino[["id", "periodo", "y"]]
    ult = t.sort_values("periodo").groupby("id")["y"].last()
    n = t.groupby("id")["periodo"].size()
    grade = pd.MultiIndex.from_product([ids, fut], names=["id", "periodo"]).to_frame(index=False)
    base = t.assign(periodo=t["periodo"] + pd.DateOffset(months=12))
    g = grade.merge(base, on=["id", "periodo"], how="left")
    usa = g["id"].map(n).ge(12) & g["y"].notna()
    g["yhat"] = np.where(usa, g["y"], g["id"].map(ult)).astype(float)
    return g[["id", "periodo", "yhat"]]


def media_movel(treino: pd.DataFrame, h: int, k: int) -> pd.DataFrame:
    ids, fut = _futuro(treino, h)
    m = treino.sort_values("periodo").groupby("id")["y"].apply(lambda s: s.tail(k).mean())
    grade = pd.MultiIndex.from_product([ids, fut], names=["id", "periodo"]).to_frame(index=False)
    return grade.assign(yhat=grade["id"].map(m).astype(float))


def _lgbm(treino: pd.DataFrame, h: int) -> pd.DataFrame:
    from src.models import ml_global

    ids = treino["id"].unique()
    if len(ids) > TREINO_MAX_SERIES_LGBM:   # amostra estável para treinar; prevê todas em lotes
        amostra = pd.Series(ids).sample(TREINO_MAX_SERIES_LGBM, random_state=0)
        modelos, cols = ml_global.treinar(treino[treino["id"].isin(amostra)], h)
        hist = treino[treino["periodo"] > treino["periodo"].max() - pd.DateOffset(months=13)]
        return ml_global.prever(modelos, cols, hist, h, lote=LOTE_PREVISAO)
    return ml_global.ml_global(treino, h)


def _media_de(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """Média do p50 de duas previsões [id, periodo, yhat(_lo/_hi)]; a faixa de `a` acompanha o deslocamento do p50."""
    m = a.merge(b[["id", "periodo", "yhat"]].rename(columns={"yhat": "_b"}), on=["id", "periodo"], how="inner")
    novo = (m["yhat"] + m["_b"]) / 2
    for c in ("yhat_lo", "yhat_hi"):
        if c in m:
            m[c] = m[c] + (novo - m["yhat"])
    m["yhat"] = novo
    return m.drop(columns="_b")


def modelo(nome: str):
    """Função f(treino, h) do modelo `nome`."""
    from src.models import baselines, estatisticos

    tabela = {
        "sazonal_tendencia": baselines.sazonal_tendencia,
        "media12_indice": baselines.media12_indice,
        "ingenuo_sazonal": ingenuo_sazonal,
        "media_movel_3": lambda t, h: media_movel(t, h, 3),
        "media_movel_12": lambda t, h: media_movel(t, h, 12),
        "theta": estatisticos.theta,
        "tsb": estatisticos.tsb,
        "lgbm": _lgbm,
        "lgbm_mm3": lambda t, h: _media_de(_lgbm(t, h), media_movel(t, h, 3)),
    }
    if nome not in tabela:
        raise ValueError(f"modelo desconhecido: {nome!r}; use um de {sorted(tabela)}")
    return tabela[nome]


# ---------------------------------------------------------------- séries
def rotulos_unificados(seg: pd.Series) -> pd.Series:
    """Rótulo único de segmento (T135): `comparacao.rotular_segmento` (nulo, vazio, '-' → sem_segmento; sem ponto
    final) e depois `potencial.normalizar_segmento` (T115: 'Mid Stream' = 'Mid-stream'). Calcula só nos valores
    distintos: a série do cliente/equipamento tem milhões de linhas e poucas dezenas de segmentos."""
    from src.backtest.comparacao import rotular_segmento
    from src.models.potencial import normalizar_segmento

    codigos, distintos = pd.factorize(seg, use_na_sentinel=True)
    rot = rotular_segmento(pd.Series(list(distintos) + [None], dtype=object)).map(normalizar_segmento).to_numpy()
    return pd.Series(rot[codigos], index=seg.index, dtype=object)   # código −1 (nulo) cai no último: sem_segmento


def unificar_segmentos(s: pd.DataFrame, nivel: str) -> pd.DataFrame:
    """[id, periodo, y, segmento] com o rótulo único (T135). No nível segmento o id também é o rótulo, e as séries de
    grafias diferentes do mesmo segmento são somadas mês a mês; nos outros níveis só a coluna `segmento` muda."""
    if s.empty or "segmento" not in s:
        return s
    s = s.assign(segmento=rotulos_unificados(s["segmento"]))
    if nivel != "segmento":
        return s
    s = s.assign(id=rotulos_unificados(s["id"]))
    s = s.assign(segmento=s["id"])
    return s.groupby(["id", "periodo", "segmento"], as_index=False, sort=True)["y"].sum()[["id", "periodo", "y", "segmento"]]


def series_por_nivel(serie: pd.DataFrame, niveis=("segmento", "cliente", "equipamento"),
                     amostra_equip: int | None = 20_000, ate: pd.Timestamp | None = None,
                     seed: int = 0) -> dict[str, pd.DataFrame]:
    """`dev.series_mensais` → {nivel: [id, periodo, y, segmento]}. Equipamento: só os com coleta nos 12 meses até
    `ate` (ou o fim da série) e, com `amostra_equip`, uma amostra estratificada por segmento (proporcional)."""
    out = {}
    for nivel in niveis:
        s = serie[serie["nivel"] == nivel].rename(columns={"entidade_id": "id"})[["id", "periodo", "y", "segmento"]]
        s = unificar_segmentos(s, nivel)   # T135: estrato da amostra e recorte por segmento com o rótulo único
        if nivel == "equipamento" and len(s):
            fim = pd.Timestamp(ate) if ate is not None else s["periodo"].max()
            jan = s[(s["periodo"] > fim - pd.DateOffset(months=12)) & (s["periodo"] <= fim)]
            ativos = jan.groupby("id")["y"].sum().loc[lambda x: x > 0].index
            s = s[s["id"].isin(ativos)]
            if amostra_equip and s["id"].nunique() > amostra_equip:
                seg = s.drop_duplicates("id").set_index("id")["segmento"]
                frac = amostra_equip / len(seg)
                ids = seg.groupby(seg, group_keys=False).apply(
                    lambda g: g.sample(max(1, round(len(g) * frac)), random_state=seed)).index
                s = s[s["id"].isin(ids)]
        out[nivel] = s.reset_index(drop=True)
    return out


def origens_padrao(corte: pd.Timestamp, n: int = 6, h: int = 6) -> list[pd.Timestamp]:
    """n origens mensais terminando h meses antes do último mês fechado (todas avaliáveis em h1..h).
    Origem = último mês do treino."""
    ultimo = pd.Timestamp(corte) - pd.DateOffset(months=1)
    fim = ultimo - pd.DateOffset(months=h)
    return [fim - pd.DateOffset(months=i) for i in range(n - 1, -1, -1)]


# ---------------------------------------------------------------- backtest
def rodar(series: dict[str, pd.DataFrame], origens: list, h: int = 6,
          modelos_por_nivel: dict[str, tuple[str, ...]] | None = None, log=print) -> pd.DataFrame:
    """Previsões longas de todos os níveis: nivel, modelo, origem, id, periodo, horizonte, segmento, y, yhat(_lo/_hi)."""
    mpn = modelos_por_nivel or MODELOS_POR_NIVEL
    partes = []
    for nivel, s in series.items():
        if s.empty:
            continue
        s = unificar_segmentos(s, nivel)   # T135: idempotente; cobre séries montadas fora de `series_por_nivel`
        for nome in mpn.get(nivel, BASELINES):
            t0 = pd.Timestamp.now()
            p = rolling_origin(s, {nome: modelo(nome)}, origens, h=h)
            if len(p):
                partes.append(p.assign(nivel=nivel))
            log(f"{nivel:<12} {nome:<16} {len(p):>9} previsões  {(pd.Timestamp.now() - t0).total_seconds():6.1f} s")
    prev = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
    if len(prev) and "lgbm" in set(prev["modelo"]):   # T64: candidatos corrigidos, só no nível cliente
        cli = prev[prev["nivel"] == "cliente"]
        if len(cli):
            prev = pd.concat([prev, adicionar_candidatos_vies(cli)[lambda d: d["modelo"].isin(CANDIDATOS_VIES)]],
                             ignore_index=True)
    if len(prev):
        prev["segmento"] = rotulos_unificados(prev["segmento"]).astype(str)
    return prev


def fatores_vies(p: pd.DataFrame, lim: tuple[float, float] = FATOR_VIES_LIM) -> pd.DataFrame:
    """Fator multiplicativo de correção do viés por (nivel, origem, horizonte), sem vazamento (T64).

    Para a origem o só entram pares (origem', horizonte') cujo alvo (`periodo`) já estava realizado em o
    (periodo ≤ o). Fator = Σy ÷ Σyhat do mesmo horizonte; sem par no horizonte (acontece em h altos nas primeiras
    origens), usa todos os horizontes; sem nenhum par, 1,0 (não corrige). Limitado a `lim`.
    `p`: previsões longas de um único modelo."""
    linhas = []
    for nivel, g in p.groupby("nivel"):
        for o in sorted(g["origem"].unique()):
            ant = g[g["periodo"] <= o]
            geral = ant["y"].sum() / ant["yhat"].sum() if len(ant) and ant["yhat"].sum() > 0 else 1.0
            por_h = ant.groupby("horizonte").agg(y=("y", "sum"), yhat=("yhat", "sum"))
            for h in sorted(g[g["origem"] == o]["horizonte"].unique()):
                f = por_h.at[h, "y"] / por_h.at[h, "yhat"] if h in por_h.index and por_h.at[h, "yhat"] > 0 else geral
                linhas.append({"nivel": nivel, "origem": o, "horizonte": h,
                               "fator": float(np.clip(f, *lim)) if len(ant) else 1.0})
    return pd.DataFrame(linhas, columns=["nivel", "origem", "horizonte", "fator"])


def adicionar_candidatos_vies(prev: pd.DataFrame, base: str = "lgbm") -> pd.DataFrame:
    """Acrescenta a `prev` os candidatos derivados do LightGBM (T64), sem retreinar:
    `lgbm_cv` = lgbm × fator de viés (faixa escalada junto) e `lgbm_mm3` = média do lgbm e da MM3.
    Cada um só nos níveis em que `base` existe; linhas idênticas às do lgbm."""
    if prev.empty or base not in set(prev["modelo"]):
        return prev
    b = prev[prev["modelo"] == base]
    f = fatores_vies(b)
    cv = b.merge(f, on=["nivel", "origem", "horizonte"], how="left")
    cv["fator"] = cv["fator"].fillna(1.0)
    for c in ("yhat", "yhat_lo", "yhat_hi"):
        if c in cv:
            cv[c] = cv[c] * cv["fator"]
    cv = cv.drop(columns="fator").assign(modelo="lgbm_cv")
    partes = [prev, cv]
    mm = prev[prev["modelo"] == "media_movel_3"][["nivel", "origem", "id", "periodo", "yhat"]].rename(columns={"yhat": "_mm3"})
    if len(mm):
        c = b.merge(mm, on=["nivel", "origem", "id", "periodo"], how="inner")
        c["yhat"] = (c["yhat"] + c["_mm3"]) / 2
        for k in ("yhat_lo", "yhat_hi"):   # faixa do lgbm deslocada junto com o p50
            if k in c:
                c[k] = c[k] + (c["yhat"] - b.set_index(["nivel", "origem", "id", "periodo"]).loc[
                    pd.MultiIndex.from_frame(c[["nivel", "origem", "id", "periodo"]]), "yhat"].to_numpy())
        partes.append(c.drop(columns="_mm3").assign(modelo="lgbm_mm3"))
    return pd.concat(partes, ignore_index=True)


def erro_por(prev: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """MAPE (ignora y = 0), WAPE, MAE, viés (e cobertura) por `por` (doc 05: por mês, segmento e cliente)."""
    r = resumir(prev, por)
    ape = (prev["yhat"] - prev["y"]).abs() / prev["y"].where(prev["y"] != 0)
    mape = prev.assign(_ape=ape).groupby(por, as_index=False)["_ape"].mean().rename(columns={"_ape": "mape"})
    return r.merge(mape, on=por, how="left")


def vencedores(tabela: pd.DataFrame, g3: pd.DataFrame, resumo: pd.DataFrame) -> pd.DataFrame:
    """Modelo adotado por nível (doc 16 §3): o candidato que passa o G3 (vence o melhor baseline em todos os
    horizontes, segmento TODOS) **e** não piora o viés absoluto médio além do baseline; entre os que passam, o de
    maior ganho médio. Sem candidato aprovado, fica o baseline de menor WAPE médio."""
    linhas = []
    geral = tabela[tabela["segmento"] == TODOS]
    for nivel in geral["nivel"].unique():
        r = resumo[resumo["nivel"] == nivel]
        base = geral[(geral["nivel"] == nivel) & geral["modelo"].isin(BASELINES)]
        melhor_base = base.groupby("modelo")["wape"].mean().idxmin() if len(base) else "ingenuo_sazonal"
        vies_base = base[base["modelo"] == melhor_base]["bias_pct"].abs().mean()
        escolhido, motivo = melhor_base, "nenhum candidato passou o G3 + viés"
        for _, c in r[r["passa_g3"] & ~r["modelo"].isin(DERIVADOS_SO_BACKTEST)].sort_values("ganho_medio", ascending=False).iterrows():
            vies = geral[(geral["nivel"] == nivel) & (geral["modelo"] == c["modelo"])]["bias_pct"].abs().mean()
            if pd.isna(vies_base) or vies <= vies_base + 1e-9:
                ganho = f"{c['ganho_medio']:.1%}".replace(".", ",")
                escolhido, motivo = c["modelo"], f"passa G3 (ganho médio {ganho}) e viés ≤ baseline"
                break
        m = geral[(geral["nivel"] == nivel) & (geral["modelo"] == escolhido)]
        linhas.append({"nivel": nivel, "modelo": escolhido, "baseline": melhor_base, "motivo": motivo,
                       "wape_medio": m["wape"].mean(), "vies_medio": m["bias_pct"].mean(),
                       "wape_baseline": base[base["modelo"] == melhor_base]["wape"].mean()})
    return pd.DataFrame(linhas)


def com_corte(df: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Marca a tabela com o corte da rodada do backtest (T131): sem a coluna não dá para saber de que rodada ela é."""
    return df.assign(data_corte=pd.Timestamp(corte))


def comparar_total(prev: pd.DataFrame, h: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """T127: nível total = soma dos segmentos de cada modelo por origem × mês (`calibracao.agregar_total`, descarta
    o par com segmento faltando). Devolve a tabela modelo × horizonte e o vencedor pela mesma regra (G3 + viés)."""
    tot = calibracao.agregar_total(prev)
    if tot.empty:
        return pd.DataFrame(), pd.DataFrame()
    tab = (tabela_comparativa(tot, horizontes=tuple(range(1, h + 1)))   # o total já é o recorte TODOS: sem duplicar
           .drop_duplicates(["nivel", "segmento", "modelo", "horizonte"], ignore_index=True))
    g3 = avaliar_g3(tab)
    return tab, vencedores(tab, g3, resumo_g3(g3))


def tabela_nivel_horizonte(res: dict) -> pd.DataFrame:
    """T127: WAPE e viés por nível × horizonte × modelo (segmento = TODOS; total da `tabela_total`), com o vencedor
    da célula (menor WAPE) e o adotado do nível (`vencedores`/`vencedor_total`, regra G3 + viés)."""
    partes = [res["tabela"]] + ([res["tabela_total"]] if len(res.get("tabela_total", [])) else [])
    t = pd.concat(partes, ignore_index=True)
    t = t[t["segmento"] == TODOS][["nivel", "horizonte", "modelo", "wape", "bias_pct", "n"]].copy()
    t["vencedor"] = t.index.isin(t.groupby(["nivel", "horizonte"])["wape"].idxmin())   # empate: o primeiro
    adot = pd.concat([res["vencedores"]] + ([res["vencedor_total"]] if len(res.get("vencedor_total", [])) else []))
    t["adotado"] = t.set_index(["nivel", "modelo"]).index.isin(adot.set_index(["nivel", "modelo"]).index)
    ordem = {"total": 0, "segmento": 1, "cliente": 2, "equipamento": 3}
    return t.sort_values(["nivel", "horizonte", "wape"], key=lambda c: c.map(ordem) if c.name == "nivel" else c,
                         ignore_index=True)


def fixar_vencedores(venc: pd.DataFrame, tabela: pd.DataFrame, fixos: dict[str, str]) -> pd.DataFrame:
    """T132: adotado de cada nível em `fixos` imposto (ex.: o da rodada h1–h6, para medir a cobertura dele até h12
    sem refazer a escolha). WAPE e viés médios do modelo fixo vêm da mesma tabela; nível fora de `fixos` não muda."""
    geral = tabela[tabela["segmento"] == TODOS]
    linhas = []
    for nivel in dict.fromkeys([*venc["nivel"], *[n for n in fixos if n in set(geral["nivel"])]]):
        atual = venc[venc["nivel"] == nivel]
        if nivel not in fixos:
            linhas.append(atual.iloc[0].to_dict())
            continue
        m = geral[(geral["nivel"] == nivel) & (geral["modelo"] == fixos[nivel])]
        base = atual["baseline"].iat[0] if len(atual) else ""
        linhas.append({"nivel": nivel, "modelo": fixos[nivel], "baseline": base, "motivo": "fixo (T132)",
                       "wape_medio": m["wape"].mean(), "vies_medio": m["bias_pct"].mean(),
                       "wape_baseline": atual["wape_baseline"].iat[0] if len(atual) else np.nan})
    return pd.DataFrame(linhas, columns=venc.columns if len(venc.columns) else None)


def calibrar(prev: pd.DataFrame, venc: pd.DataFrame, h_cal: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(calibração, cobertura calibrada por nível × horizonte) do adotado de cada nível em `venc`.
    T66: faixa do total calibrada no próprio total (soma dos segmentos do modelo adotado); T132: por horizonte.
    `h_cal` (T132, validação): calibra só com h ≤ h_cal e mede a cobertura em todos os horizontes de `prev`, como a
    previsão de h7–h12 de um backtest que só mediu h1–h6 (`calibracao.estender`)."""
    alvo = prev.merge(venc[["nivel", "modelo"]], on=["nivel", "modelo"])
    seg = venc.loc[venc["nivel"] == "segmento", "modelo"]
    tot = calibracao.agregar_total(alvo, seg.iat[0]) if len(seg) else pd.DataFrame()
    base = prev if h_cal is None else prev[prev["horizonte"] <= h_cal]
    cal = calibracao.fatores(base[base["modelo"].isin(venc["modelo"].unique())])
    if len(tot):    # 6 origens × 6 horizontes = 36 pares do total (horizontes juntos): piso menor que o dos demais níveis
        t = tot if h_cal is None else tot[tot["horizonte"] <= h_cal]
        cal = pd.concat([cal, calibracao.fatores(t, min_n=MIN_N_TOTAL)], ignore_index=True)
    cal_alvo = calibracao.aplicar(pd.concat([alvo, tot], ignore_index=True), cal)
    # só previsões > 0 entram na cobertura (`calibracao.cobertura`): com yhat = 0 a faixa é [0, 0] e o y = 0
    cob = calibracao.cobertura(cal_alvo) if "yhat_lo" in cal_alvo else pd.DataFrame(
        columns=["nivel", "horizonte", "cobertura_calibrada"])
    return cal, cob


def avaliar(prev: pd.DataFrame, corte: pd.Timestamp, h: int = 6, versao: str = "backtest_dev",
            fixos: dict[str, str] | None = None) -> dict:
    """Tabelas do backtest a partir das previsões longas. A escolha do modelo (G3) usa h1..`h`; a calibração e a
    cobertura usam todos os horizontes de `prev` (T132: com o backtest em h12, a faixa de h7–h12 é medida).
    `fixos` {nivel: modelo} impõe o adotado (`fixar_vencedores`)."""
    tab = tabela_comparativa(prev, horizontes=tuple(range(1, h + 1)))
    g3 = avaliar_g3(tab)
    res = resumo_g3(g3)
    venc = vencedores(tab, g3, res)
    if fixos:
        venc = fixar_vencedores(venc, tab, fixos)
    cal, cob = calibrar(prev, venc)
    cli = prev[(prev["nivel"] == "cliente")]
    top = cli.groupby("id")["y"].sum().nlargest(50).index
    tab_tot, venc_tot = comparar_total(prev, h)
    return {
        "tabela": tab, "g3": g3, "resumo_g3": res, "vencedores": venc, "calibracao": cal, "cobertura_calibrada": com_corte(cob, corte),
        "tabela_total": tab_tot, "vencedor_total": venc_tot,
        "backtest_metricas": backtest_metricas(tab, "consumo_real", corte, versao),
        "erro_por_mes": erro_por(prev, ["nivel", "modelo", "periodo"]),
        "erro_por_segmento": erro_por(prev, ["nivel", "modelo", "segmento"]),
        "erro_por_cliente": erro_por(cli[cli["id"].isin(top)], ["modelo", "id"]) if len(cli) else pd.DataFrame(),
    }


def gravar(res: dict, pasta: Path) -> list[str]:
    """Parquet de cada tabela em `pasta` (Files/als_oilmodel/saida/backtest/) e vencedores.json."""
    pasta.mkdir(parents=True, exist_ok=True)
    nomes = []
    for k, df in res.items():
        if isinstance(df, pd.DataFrame) and len(df):
            df.to_parquet(pasta / f"{k}.parquet", index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
            nomes.append(k)
    if "vencedores" in res:
        (pasta / "vencedores.json").write_text(json.dumps(
            {r["nivel"]: r["modelo"] for _, r in res["vencedores"].iterrows()}, indent=2), encoding="utf-8")
    return nomes


def ler_cobertura_calibrada(pasta: Path) -> pd.DataFrame | None:
    """Cobertura calibrada (nível × horizonte) do modelo adotado, da última rodada; None se não houver (entra no G5)."""
    p = Path(pasta) / "cobertura_calibrada.parquet"
    return pd.read_parquet(p) if p.exists() else None


def ler_escolha(pasta: Path) -> tuple[dict[str, str], pd.DataFrame | None, pd.DataFrame | None]:
    """(modelo por nível, calibração, backtest_metricas) da última rodada de backtest em `pasta`; vazio se não houver."""
    p = Path(pasta)
    venc = json.loads((p / "vencedores.json").read_text(encoding="utf-8")) if (p / "vencedores.json").exists() else {}
    cal = pd.read_parquet(p / "calibracao.parquet") if (p / "calibracao.parquet").exists() else None
    bm = pd.read_parquet(p / "backtest_metricas.parquet") if (p / "backtest_metricas.parquet").exists() else None
    return venc, cal, bm


# ---------------------------------------------------------------- previsão de produção
def prever(s: pd.DataFrame, nome: str, h: int, calib: pd.DataFrame | None = None, nivel: str | None = None) -> pd.DataFrame:
    """Previsão dos h meses após o fim de `s` [id, periodo, y, segmento] com o modelo `nome`, faixa calibrada.
    Devolve [id, periodo, yhat, yhat_lo, yhat_hi]."""
    p = modelo(nome)(s, h)
    ult = s["periodo"].max()
    p = p.assign(horizonte=(p["periodo"].dt.year - ult.year) * 12 + p["periodo"].dt.month - ult.month,
                 modelo=nome, nivel=nivel)
    if calib is not None and len(calib):
        p = calibracao.aplicar(p, calib)
    for c in ("yhat_lo", "yhat_hi"):
        if c not in p:
            p[c] = p["yhat"]
    p["yhat_lo"] = p["yhat_lo"].fillna(p["yhat"])
    p["yhat_hi"] = p["yhat_hi"].fillna(p["yhat"])
    return p[["id", "periodo", "yhat", "yhat_lo", "yhat_hi"]]


# ---------------------------------------------------------------- alertas: taxa de falso positivo (T45)
def falso_positivo_alertas(cli: pd.DataFrame, meses: list, limiar: float = 0.20, base_min: float = 50.0,
                           recupera: float = 0.80, janela: int = 2, confirmar: int = 1) -> pd.DataFrame:
    """Para cada mês passado em `meses`, os clientes que teriam alerta de queda (> `limiar` contra o mesmo mês do ano
    anterior, base ≥ `base_min`) e quantos voltaram a ≥ `recupera` × base em até `janela` meses (falso positivo:
    a queda não se sustentou). `confirmar` = n > 1 (T67): a queda só conta se os n − 1 meses anteriores também
    estiveram > `limiar` abaixo do próprio mês do ano anterior (mês sem linha não confirma; o sem envio não muda).
    `cli`: [id, periodo, y] do nível cliente. Uma linha por mês e tipo (queda/sem_envio)."""
    s = cli.set_index(["id", "periodo"])["y"]
    linhas = []

    def caiu(i, m):
        y, b = s.get((i, m), np.nan), s.get((i, m - pd.DateOffset(months=12)), np.nan)
        return bool(pd.notna(y) and pd.notna(b) and b > 0 and 1 - y / b > limiar)

    for m in pd.to_datetime(meses):
        atual = cli[cli["periodo"] == m].set_index("id")["y"]
        base = atual.index.to_series().map(lambda i: s.get((i, m - pd.DateOffset(months=12)), np.nan))
        ok = base >= base_min
        queda = 1 - atual / base
        sel_q = ok & (atual > 1) & (queda > limiar)
        if confirmar > 1:
            conf = [all(caiu(i, m - pd.DateOffset(months=j)) for j in range(1, confirmar)) for i in atual.index]
            sel_q = sel_q & pd.Series(conf, index=atual.index, dtype=bool)
        for tipo, sel in (("queda", sel_q), ("sem_envio", ok & (atual <= 1))):
            ids = atual.index[sel]
            if not len(ids):
                linhas.append({"mes": m, "tipo": tipo, "alertas": 0, "recuperaram": 0, "taxa_falso_positivo": np.nan,
                               "confirmar": confirmar})
                continue
            depois = [cli[(cli["id"] == i) & (cli["periodo"] > m) & (cli["periodo"] <= m + pd.DateOffset(months=janela))]
                      ["y"].max() for i in ids]
            rec = int(sum((pd.notna(d) and d >= recupera * b) for d, b in zip(depois, base[ids], strict=True)))
            linhas.append({"mes": m, "tipo": tipo, "alertas": len(ids), "recuperaram": rec,
                           "taxa_falso_positivo": rec / len(ids), "confirmar": confirmar})
    return pd.DataFrame(linhas)
