"""Calibração da faixa p10–p90 pelos resíduos do backtest (conformal split, docs_fabric/05 "calibração de incerteza").

A faixa declarada é de 80% (p10 a p90). O backtest mostra quanto o realizado caiu fora dela por nível × horizonte;
aqui se calcula, para cada recorte, um fator que alarga ou estreita a faixa até a cobertura alvo e se aplica esse
fator nas previsões futuras do mesmo modelo.

- Modelo **com** faixa (yhat_lo/yhat_hi): escore = quanto o erro ocupa da meia-faixa do lado em que caiu,
  max((yhat − y)/(yhat − lo), (y − yhat)/(hi − yhat)). O fator `s` é o quantil `alvo` do escore: a nova faixa é
  yhat ∓ s × meia-faixa. s > 1 alarga (faixa estreita demais), s < 1 estreita.
- Modelo **sem** faixa: a faixa vem dos quantis da razão y ÷ yhat no backtest (multiplicativa, lado a lado):
  lo = yhat × q_(1−alvo)/2, hi = yhat × q_(1+alvo)/2.
- T66: o cliente é calibrado por **faixa de volume** (tercis do yhat; `FAIXAS_VOLUME`): contagens pequenas têm razão
  y ÷ yhat muito mais dispersa que as grandes e uma razão só empurrava a cobertura para ~93%. A faixa do **total**
  é calibrada no próprio total (soma dos segmentos por origem × mês).
- T132 (faixas até 12 meses que abrem com o horizonte):
  * só previsões > 0 entram na calibração, a mesma população da cobertura medida (`cobertura`). Com as previsões 0
    (faixa [0, 0], acerto por construção; ~80% das linhas do cliente) o quantil 0,8 do escore da faixa de volume
    mais baixa caía em 0 e a faixa das previsões pequenas sumia: cobertura de 54% contra o alvo de 80%.
  * modo razão: a razão de um horizonte nunca é mais estreita que a do anterior (ruído de amostra não fecha a faixa).
  * total: um modelo só para todos os horizontes, log(y ÷ yhat) = m + z × h^`EXPOENTE_H`, com m = mediana e os
    quantis de z juntando os pares de todos os horizontes; dá uma linha por horizonte de 1 a `H_MAX` (antes, uma
    razão fixa no horizonte 0: 0,79/1,09 na rodada de 01/12).
  * `estender`: horizonte além do último medido no backtest (que mede h1–h6) herda o último. Razão: abre em escala
    log por (h ÷ h_m)^`EXPOENTE_H`. Fator: mantém o s (`EXPOENTE_FATOR` = 0), porque a faixa bruta do modelo de
    quantis já abre com o horizonte. `aplicar` estende sozinho, então tabela antiga também cobre h7–h12.
Pandas puro; usado no notebook de backtest (als_52) e no pipeline mensal (dev.forecast_consumo).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ALVO = 0.80
_EPS = 1e-9
POR = ("nivel", "horizonte")
FAIXAS_VOLUME = {"cliente": 3}          # nível -> nº de faixas de volume (tercis do yhat)
NIVEIS_AGREGADOS = ("total",)           # calibrados juntando os horizontes, com a faixa crescendo como h^EXPOENTE_H
H_MAX = 12                              # T132: a previsão vai até 12 meses; a tabela aplicada cobre h1..H_MAX
EXPOENTE_H = 0.5                        # meia-faixa (em log) ∝ h^0,5: erro que se acumula mês a mês
EXPOENTE_FATOR = 0.0                    # modo fator: s do último horizonte medido (a faixa bruta já abre com h)
_INTEIRAS = ("horizonte", "faixa", "n")


def _escore(g: pd.DataFrame) -> pd.Series:
    baixo = (g["yhat"] - g["yhat_lo"]).clip(lower=_EPS)
    alto = (g["yhat_hi"] - g["yhat"]).clip(lower=_EPS)
    return np.maximum((g["yhat"] - g["y"]) / baixo, (g["y"] - g["yhat"]) / alto)


def _bordas(yhat: pd.Series, n: int) -> np.ndarray:
    pos = yhat[yhat > 0]
    if n < 2 or len(pos) < n:
        return np.array([])
    return np.unique(np.quantile(pos, [i / n for i in range(1, n)]))


def _chave(k, nomes):
    return dict(zip(nomes, k if isinstance(k, tuple) else (k,)))


def _inteiras(df: pd.DataFrame) -> pd.DataFrame:
    for c in _INTEIRAS:
        if c in df and len(df):
            df[c] = df[c].astype(int)
    return df


def fatores(prev: pd.DataFrame, alvo: float = ALVO, por: tuple[str, ...] = POR, min_n: int = 30,
            faixas: dict[str, int] | None = None) -> pd.DataFrame:
    """Tabela de calibração por `por` (+ `modelo` e `faixa`) a partir das previsões do backtest com `y`.

    Colunas: chaves, faixa (0 = nível sem faixa de volume), vol_min/vol_max (bordas da faixa no yhat), modo ('fator'
    ou 'razao'), s, q_lo, q_hi, n, cobertura_antes, cobertura_depois. Nível em `faixas` (padrão: cliente) é dividido
    em tercis do yhat; nível em `NIVEIS_AGREGADOS` junta os horizontes num modelo h^`EXPOENTE_H` e sai com uma linha
    por horizonte de 1 a `H_MAX` (n = pares medidos naquele horizonte; 0 além do backtest).
    Só previsões > 0 entram (T132). Recorte com menos de `min_n` pares fica de fora (a previsão segue como está).
    """
    faixas = FAIXAS_VOLUME if faixas is None else faixas
    prev = prev[prev["yhat"] > 0].copy()
    agregadas = []
    if "nivel" in prev and "horizonte" in prev:
        ag = prev["nivel"].isin(NIVEIS_AGREGADOS)
        gk = [c for c in ("modelo", "nivel") if c in prev]
        for k, g in prev[ag].groupby(gk):
            agregadas += _por_horizonte(g, _chave(k, gk), alvo, min_n)
        prev = prev[~ag].copy()
    prev["faixa"] = 0
    lim = {}   # (modelo, nivel) -> bordas
    grupos = [c for c in ("modelo", "nivel") if c in prev]
    if "nivel" in prev:
        for k, g in prev.groupby(grupos):
            d = _chave(k, grupos)
            b = _bordas(g["yhat"], faixas.get(d["nivel"], 0))
            if len(b):
                lim[k if isinstance(k, tuple) else (k,)] = b
                prev.loc[g.index, "faixa"] = np.searchsorted(b, g["yhat"].to_numpy(), side="left") + 1
    chaves = [c for c in ("modelo", *por) if c in prev] + ["faixa"]
    linhas = []
    anterior = {}   # recorte sem o horizonte -> (q_lo, q_hi) do horizonte anterior: a razão não estreita com h
    for k, g in prev.groupby(chaves):
        g = g.dropna(subset=["y", "yhat"])
        if len(g) < min_n:
            continue
        d = _chave(k, chaves)
        b = lim.get(tuple(d[c] for c in grupos), np.array([]))
        f = int(d["faixa"])
        d["vol_min"] = float(b[f - 2]) if f >= 2 else np.nan
        d["vol_max"] = float(b[f - 1]) if 1 <= f <= len(b) else np.nan
        tem = {"yhat_lo", "yhat_hi"} <= set(g) and g[["yhat_lo", "yhat_hi"]].notna().all(axis=None)
        if tem:
            esc = _escore(g)
            s = float(np.quantile(esc, alvo))
            antes = float(((g["y"] >= g["yhat_lo"]) & (g["y"] <= g["yhat_hi"])).mean())
            lo, hi = _faixa_fator(g, s)
            linhas.append({**d, "modo": "fator", "s": s, "q_lo": np.nan, "q_hi": np.nan, "n": len(g),
                           "cobertura_antes": antes, "cobertura_depois": float(((g["y"] >= lo) & (g["y"] <= hi)).mean())})
        else:
            r = g["y"] / g["yhat"]
            q_lo, q_hi = _quantis_razao(r, alvo)
            sem_h = tuple(d[c] for c in chaves if c != "horizonte")
            if "horizonte" in chaves and sem_h in anterior:
                q_lo, q_hi = min(q_lo, anterior[sem_h][0]), max(q_hi, anterior[sem_h][1])
            anterior[sem_h] = (q_lo, q_hi)
            dentro = (g["y"] >= g["yhat"] * q_lo) & (g["y"] <= g["yhat"] * q_hi)
            linhas.append({**d, "modo": "razao", "s": np.nan, "q_lo": q_lo, "q_hi": q_hi, "n": len(g),
                           "cobertura_antes": np.nan, "cobertura_depois": float(dentro.mean())})
    cols = chaves + ["vol_min", "vol_max", "modo", "s", "q_lo", "q_hi", "n", "cobertura_antes", "cobertura_depois"]
    return _inteiras(pd.DataFrame(linhas + agregadas, columns=cols))


def _por_horizonte(g: pd.DataFrame, d: dict, alvo: float, min_n: int, h_max: int = H_MAX) -> list[dict]:
    """T132: nível agregado (total) com fator por horizonte. log(y ÷ yhat) = m + z × h^EXPOENTE_H: m é a mediana e
    z_lo/z_hi os quantis (1 ∓ alvo)/2 de (log r − m) ÷ h^EXPOENTE_H, juntando os pares de todos os horizontes (com 6
    origens cada horizonte teria 6 pares). q(h) = exp(m + z × h^EXPOENTE_H) abre com o horizonte até `h_max`."""
    g = g.dropna(subset=["y", "yhat"])
    if len(g) < min_n or "horizonte" not in g:
        return []
    h = g["horizonte"].clip(lower=1).astype(float)
    lr = np.log(np.maximum(g["y"] / g["yhat"], 1e-12))
    m = float(np.median(lr))
    z = (lr - m) / h ** EXPOENTE_H
    z_lo, z_hi = float(np.quantile(z, (1 - alvo) / 2)), float(np.quantile(z, (1 + alvo) / 2))
    linhas = []
    for hh in range(1, max(h_max, int(h.max())) + 1):
        q_lo, q_hi = float(np.exp(m + z_lo * hh ** EXPOENTE_H)), float(np.exp(m + z_hi * hh ** EXPOENTE_H))
        gh = g[h == hh]
        cob = float(((gh["y"] >= gh["yhat"] * q_lo) & (gh["y"] <= gh["yhat"] * q_hi)).mean()) if len(gh) else np.nan
        linhas.append({**d, "horizonte": hh, "faixa": 0, "vol_min": np.nan, "vol_max": np.nan, "modo": "razao",
                       "s": np.nan, "q_lo": q_lo, "q_hi": q_hi, "n": len(gh), "cobertura_antes": np.nan,
                       "cobertura_depois": cob})
    return linhas


def estender(tabela: pd.DataFrame | None, h_max: int = H_MAX) -> pd.DataFrame | None:
    """T132: linhas para os horizontes além do último medido, até `h_max`, por (modelo, nível, faixa). Partem do
    último horizonte medido (h_m): razão abre em escala log, q(h) = q(h_m)^((h ÷ h_m)^EXPOENTE_H), sem nunca estreitar;
    fator usa s × (h ÷ h_m)^EXPOENTE_FATOR. Linha nova tem n = 0 e cobertura vazia. Horizonte 0 (tabela antiga do
    total, horizontes juntos) não é estendido. Idempotente."""
    if tabela is None or tabela.empty or "horizonte" not in tabela:
        return tabela
    t = tabela[tabela["horizonte"] > 0]
    grupos = [c for c in ("modelo", "nivel", "faixa") if c in t]
    novas = []
    for _, g in (t.groupby(grupos) if grupos and len(t) else []):
        hm = int(g["horizonte"].max())
        base = g[g["horizonte"] == hm].iloc[0]
        for hh in range(hm + 1, h_max + 1):
            r = base.copy()
            r["horizonte"] = hh
            if "n" in r:
                r["n"] = 0
            for c in ("cobertura_antes", "cobertura_depois"):
                if c in r:
                    r[c] = np.nan
            if base.get("modo") == "razao":
                k = (hh / hm) ** EXPOENTE_H
                lo, hi = float(base["q_lo"]), float(base["q_hi"])
                r["q_lo"] = min(lo, lo ** k) if 0 < lo < 1 else lo
                r["q_hi"] = max(hi, hi ** k) if hi > 1 else hi
            elif base.get("modo") == "fator":
                r["s"] = float(base["s"]) * (hh / hm) ** EXPOENTE_FATOR
            novas.append(r)
    if not novas:
        return tabela
    return _inteiras(pd.concat([tabela, pd.DataFrame(novas)], ignore_index=True))


def cobertura(prev: pd.DataFrame, juntar: tuple[str, ...] = NIVEIS_AGREGADOS) -> pd.DataFrame:
    """Cobertura p10–p90 por nível × horizonte, só com previsão > 0 e faixa completa (com yhat = 0 a faixa é [0, 0] e
    o y = 0, quase sempre, conta como acerto trivial: na base local 79% das linhas do cliente são assim).
    Nível em `juntar` (o total) sai com os horizontes juntos (horizonte 0): com 6 origens cada horizonte tem 6 pares
    e um par vale 16,7 p.p. de cobertura."""
    tem = prev[["yhat_lo", "yhat_hi"]].notna().all(axis=1) & (prev["yhat"] > 0) & prev["y"].notna()
    prev = prev.assign(horizonte=prev["horizonte"].where(~prev["nivel"].isin(juntar), 0))
    return (prev[tem].assign(dentro=lambda d: (d["y"] >= d["yhat_lo"]) & (d["y"] <= d["yhat_hi"]))
            .groupby(["nivel", "horizonte"])["dentro"].mean().rename("cobertura_calibrada").reset_index())


def razoes_total(cal: pd.DataFrame | None, nivel: str = "total") -> np.ndarray | None:
    """[[q_lo, q_hi], ...] do nível agregado por horizonte (linha i = horizonte i + 1), já estendido até `H_MAX`,
    com q_lo ≤ 1 ≤ q_hi. Tabela antiga (só horizonte 0) dá uma linha, que vale para todos os meses. None sem a linha."""
    if cal is None or not len(cal) or "nivel" not in cal:
        return None
    c = cal[(cal["nivel"] == nivel) & cal["q_lo"].notna() & cal["q_hi"].notna()]
    if c.empty:
        return None
    if "modelo" in c:
        c = c[c["modelo"] == c["modelo"].iat[0]]
    if "horizonte" in c and (c["horizonte"] > 0).any():
        c = estender(c[c["horizonte"] > 0])
        c = c.drop_duplicates("horizonte").sort_values("horizonte")
    else:
        c = c.iloc[:1]
    return np.column_stack([np.minimum(c["q_lo"].to_numpy(float), 1.0), np.maximum(c["q_hi"].to_numpy(float), 1.0)])


def _quantis_razao(r: pd.Series, alvo: float) -> tuple[float, float]:
    """Quantis da razão y ÷ yhat que dão cobertura `alvo`, mesmo com empates. Em contagens pequenas muitos meses têm
    y = 0 (razão 0) e o quantil inferior empata em 0: a cauda de baixo não exclui nada e a faixa simétrica cobriria
    bem mais que `alvo` (e o limite superior ia ao teto da razão). O nível do limite superior sobe só o quanto a cauda
    de baixo realmente excluiu: sem empates dá (1+alvo)/2, como antes; com a cauda em 0, dá `alvo`."""
    q_lo = float(np.quantile(r, (1 - alvo) / 2))
    excluido = float((r < q_lo).mean())
    return q_lo, float(np.quantile(r, min(1.0, alvo + excluido)))


def agregar_total(prev: pd.DataFrame, modelo_segmento: str | None = None) -> pd.DataFrame:
    """Previsões do nível `total`: soma dos segmentos por modelo × origem × mês previsto (a mesma soma que o relatório
    faz). Descarta o par em que falta algum segmento, para não comparar totais incompletos."""
    s = prev[prev["nivel"] == "segmento"]
    if modelo_segmento is not None:
        s = s[s["modelo"] == modelo_segmento]
    chaves = [c for c in ("modelo", "origem", "periodo", "horizonte") if c in s]
    g = s.groupby(chaves)
    out = g[["y", "yhat"]].sum(min_count=1)
    out = out[g.size() == g.size().max()].reset_index()
    return out.assign(nivel="total", id="total", segmento="TODOS")


def _faixa_fator(g: pd.DataFrame, s) -> tuple[pd.Series, pd.Series]:
    lo = g["yhat"] - s * (g["yhat"] - g["yhat_lo"]).clip(lower=0)
    hi = g["yhat"] + s * (g["yhat_hi"] - g["yhat"]).clip(lower=0)
    return lo.clip(lower=0), hi


def aplicar(prev: pd.DataFrame, tabela: pd.DataFrame) -> pd.DataFrame:
    """Recalcula yhat_lo/yhat_hi de `prev` (previsão futura, com as mesmas chaves da tabela) pela calibração.
    Linha sem recorte calibrado fica como está; yhat (p50) nunca muda e a faixa sempre o contém.
    A faixa de volume de cada linha vem das bordas `vol_min/vol_max` da tabela, sobre o yhat da própria linha.
    T132: horizonte além do medido usa `estender`; nível com linha de horizonte 0 (tabela antiga) usa essa linha."""
    if tabela is None or tabela.empty:
        return prev
    tabela = estender(tabela)
    chaves = [c for c in tabela.columns if c in ("modelo", "nivel", "horizonte", "segmento") and c in prev]
    out = prev.copy()
    for c in ("yhat_lo", "yhat_hi"):
        if c not in out:
            out[c] = np.nan
    k = out[chaves].copy()
    if "horizonte" in k and "nivel" in k and "nivel" in tabela:
        zero = set(tabela.loc[tabela["horizonte"] == 0, "nivel"])
        k["horizonte"] = k["horizonte"].where(~k["nivel"].isin(zero), 0)
    if "faixa" in tabela:
        k["faixa"] = 0
        chaves = chaves + ["faixa"]
        grupos = [c for c in ("modelo", "nivel") if c in tabela and c in out]
        for g, sub in tabela[tabela["faixa"] > 0].groupby(grupos):
            m = np.ones(len(out), dtype=bool)
            for c, v in _chave(g, grupos).items():
                m &= (out[c] == v).to_numpy()
            b = np.sort(pd.concat([sub["vol_min"], sub["vol_max"]]).dropna().unique())
            k.loc[m, "faixa"] = np.searchsorted(b, out.loc[m, "yhat"].to_numpy(), side="left") + 1
    m = k.merge(tabela, on=chaves, how="left").set_index(out.index)
    fat = m["modo"].eq("fator") & out[["yhat_lo", "yhat_hi"]].notna().all(axis=1)
    if fat.any():
        lo, hi = _faixa_fator(out.loc[fat], m.loc[fat, "s"])
        out.loc[fat, "yhat_lo"], out.loc[fat, "yhat_hi"] = lo, hi
    raz = m["modo"].eq("razao")
    out.loc[raz, "yhat_lo"] = out.loc[raz, "yhat"] * m.loc[raz, "q_lo"]
    out.loc[raz, "yhat_hi"] = out.loc[raz, "yhat"] * m.loc[raz, "q_hi"]
    out["yhat_lo"] = np.minimum(out["yhat_lo"], out["yhat"]).clip(lower=0)
    out["yhat_hi"] = np.maximum(out["yhat_hi"], out["yhat"])
    return out
