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
  é calibrada no próprio total (soma dos segmentos por origem × mês), juntando os horizontes (`horizonte = 0`):
  com 6 origens cada horizonte teria 6 pares.
Pandas puro; usado no notebook de backtest (als_52) e no pipeline mensal (dev.forecast_consumo).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ALVO = 0.80
_EPS = 1e-9
POR = ("nivel", "horizonte")
FAIXAS_VOLUME = {"cliente": 3}          # nível -> nº de faixas de volume (tercis do yhat)
NIVEIS_AGREGADOS = ("total",)           # calibrados juntando os horizontes (horizonte 0 na tabela)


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


def fatores(prev: pd.DataFrame, alvo: float = ALVO, por: tuple[str, ...] = POR, min_n: int = 30,
            faixas: dict[str, int] | None = None) -> pd.DataFrame:
    """Tabela de calibração por `por` (+ `modelo` e `faixa`) a partir das previsões do backtest com `y`.

    Colunas: chaves, faixa (0 = nível sem faixa de volume), vol_min/vol_max (bordas da faixa no yhat), modo ('fator'
    ou 'razao'), s, q_lo, q_hi, n, cobertura_antes, cobertura_depois. Nível em `faixas` (padrão: cliente) é dividido
    em tercis do yhat; nível em `NIVEIS_AGREGADOS` junta os horizontes (horizonte 0).
    Recorte com menos de `min_n` pares fica de fora (sem calibração, a previsão segue como está).
    """
    faixas = FAIXAS_VOLUME if faixas is None else faixas
    prev = prev.copy()
    if "nivel" in prev and "horizonte" in prev:
        prev["horizonte"] = prev["horizonte"].where(~prev["nivel"].isin(NIVEIS_AGREGADOS), 0)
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
            pos = g[g["yhat"] > 0]
            if len(pos) < min_n:
                continue
            r = pos["y"] / pos["yhat"]
            q_lo, q_hi = _quantis_razao(r, alvo)
            dentro = (pos["y"] >= pos["yhat"] * q_lo) & (pos["y"] <= pos["yhat"] * q_hi)
            linhas.append({**d, "modo": "razao", "s": np.nan, "q_lo": q_lo, "q_hi": q_hi, "n": len(g),
                           "cobertura_antes": np.nan, "cobertura_depois": float(dentro.mean())})
    cols = chaves + ["vol_min", "vol_max", "modo", "s", "q_lo", "q_hi", "n", "cobertura_antes", "cobertura_depois"]
    return pd.DataFrame(linhas, columns=cols)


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
    A faixa de volume de cada linha vem das bordas `vol_min/vol_max` da tabela, sobre o yhat da própria linha."""
    if tabela is None or tabela.empty:
        return prev
    chaves = [c for c in tabela.columns if c in ("modelo", "nivel", "horizonte", "segmento") and c in prev]
    out = prev.copy()
    for c in ("yhat_lo", "yhat_hi"):
        if c not in out:
            out[c] = np.nan
    k = out[chaves].copy()
    if "horizonte" in k and "nivel" in k:
        k["horizonte"] = k["horizonte"].where(~k["nivel"].isin(NIVEIS_AGREGADOS), 0)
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
