"""Calibração da faixa p10–p90 pelos resíduos do backtest (conformal split, docs_fabric/05 "calibração de incerteza").

A faixa declarada é de 80% (p10 a p90). O backtest mostra quanto o realizado caiu fora dela por nível × horizonte;
aqui se calcula, para cada recorte, um fator que alarga ou estreita a faixa até a cobertura alvo e se aplica esse
fator nas previsões futuras do mesmo modelo.

- Modelo **com** faixa (yhat_lo/yhat_hi): escore = quanto o erro ocupa da meia-faixa do lado em que caiu,
  max((yhat − y)/(yhat − lo), (y − yhat)/(hi − yhat)). O fator `s` é o quantil `alvo` do escore: a nova faixa é
  yhat ∓ s × meia-faixa. s > 1 alarga (faixa estreita demais), s < 1 estreita.
- Modelo **sem** faixa: a faixa vem dos quantis da razão y ÷ yhat no backtest (multiplicativa, lado a lado):
  lo = yhat × q_(1−alvo)/2, hi = yhat × q_(1+alvo)/2.
Pandas puro; usado no notebook de backtest (als_52) e no pipeline mensal (dev.forecast_consumo).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ALVO = 0.80
_EPS = 1e-9
POR = ("nivel", "horizonte")


def _escore(g: pd.DataFrame) -> pd.Series:
    baixo = (g["yhat"] - g["yhat_lo"]).clip(lower=_EPS)
    alto = (g["yhat_hi"] - g["yhat"]).clip(lower=_EPS)
    return np.maximum((g["yhat"] - g["y"]) / baixo, (g["y"] - g["yhat"]) / alto)


def fatores(prev: pd.DataFrame, alvo: float = ALVO, por: tuple[str, ...] = POR, min_n: int = 30) -> pd.DataFrame:
    """Tabela de calibração por `por` (+ `modelo` se houver) a partir das previsões do backtest com `y`.

    Colunas: chaves, modo ('fator' ou 'razao'), s, q_lo, q_hi, n, cobertura_antes, cobertura_depois.
    Recorte com menos de `min_n` pares fica de fora (sem calibração, a previsão segue como está).
    """
    chaves = [c for c in ("modelo", *por) if c in prev]
    linhas = []
    for k, g in prev.groupby(chaves):
        g = g.dropna(subset=["y", "yhat"])
        if len(g) < min_n:
            continue
        d = dict(zip(chaves, k if isinstance(k, tuple) else (k,)))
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
            q_lo, q_hi = (float(np.quantile(r, (1 - alvo) / 2)), float(np.quantile(r, (1 + alvo) / 2)))
            dentro = (pos["y"] >= pos["yhat"] * q_lo) & (pos["y"] <= pos["yhat"] * q_hi)
            linhas.append({**d, "modo": "razao", "s": np.nan, "q_lo": q_lo, "q_hi": q_hi, "n": len(g),
                           "cobertura_antes": np.nan, "cobertura_depois": float(dentro.mean())})
    cols = chaves + ["modo", "s", "q_lo", "q_hi", "n", "cobertura_antes", "cobertura_depois"]
    return pd.DataFrame(linhas, columns=cols)


def _faixa_fator(g: pd.DataFrame, s) -> tuple[pd.Series, pd.Series]:
    lo = g["yhat"] - s * (g["yhat"] - g["yhat_lo"]).clip(lower=0)
    hi = g["yhat"] + s * (g["yhat_hi"] - g["yhat"]).clip(lower=0)
    return lo.clip(lower=0), hi


def aplicar(prev: pd.DataFrame, tabela: pd.DataFrame) -> pd.DataFrame:
    """Recalcula yhat_lo/yhat_hi de `prev` (previsão futura, com as mesmas chaves da tabela) pela calibração.
    Linha sem recorte calibrado fica como está; yhat (p50) nunca muda e a faixa sempre o contém."""
    if tabela is None or tabela.empty:
        return prev
    chaves = [c for c in tabela.columns if c in ("modelo", "nivel", "horizonte", "segmento") and c in prev]
    out = prev.copy()
    for c in ("yhat_lo", "yhat_hi"):
        if c not in out:
            out[c] = np.nan
    m = out[chaves].merge(tabela, on=chaves, how="left").set_index(out.index)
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
