"""Baselines obrigatórios do backtest: ingênuo sazonal, média móvel e a regra atual do Forecast 27.
T127: dois candidatos sazonais simples, `sazonal_tendencia` e `media12_indice` (vetorizados).

Assinatura comum dos modelos de série: f(treino, h) -> previsão,
treino = DataFrame [id, periodo, y] (mensal, contínuo), previsão = DataFrame [id, periodo, yhat].
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _futuro(ultimo: pd.Timestamp, h: int) -> pd.DatetimeIndex:
    return pd.date_range(ultimo + pd.offsets.MonthBegin(1), periods=h, freq="MS")


def _largo(treino: pd.DataFrame) -> pd.DataFrame:
    """[id, periodo, y] → matriz id × mês contínuo (NaN onde a série não tem o mês)."""
    w = treino.pivot_table(index="id", columns="periodo", values="y", aggfunc="sum", dropna=False)
    return w.reindex(columns=pd.date_range(w.columns.min(), w.columns.max(), freq="MS"))


def _media_ultimos(v: np.ndarray, k: int) -> np.ndarray:
    """Média dos últimos k meses com dado de cada linha de `v` (NaN = sem dado)."""
    ok = ~np.isnan(v)
    rank = np.cumsum(ok[:, ::-1], axis=1)[:, ::-1]               # 1 = último mês com dado
    sel = ok & (rank <= k)
    with np.errstate(invalid="ignore"):
        return np.where(sel, v, 0.0).sum(axis=1) / sel.sum(axis=1)


def _saida(ids: np.ndarray, fut: pd.DatetimeIndex, yhat: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame({"id": np.repeat(ids, len(fut)), "periodo": np.tile(fut, len(ids)),
                         "yhat": np.nan_to_num(yhat.ravel())})


def sazonal_tendencia(treino: pd.DataFrame, h: int, janela: int = 6, descartar: int = 0,
                      lim: tuple[float, float] = (0.5, 2.0)) -> pd.DataFrame:
    """(a) Ingênuo sazonal × tendência a/a: yhat(t) = y(t − 12) × fator, com fator = Σ dos últimos `janela` meses
    maduros ÷ Σ dos mesmos meses do ano anterior, limitado a `lim` (sem base ou base 0: 1,0). `descartar` = meses
    finais ainda imaturos, que ficam fora da tendência. Série sem o mês t − 12: média dos últimos 3 meses."""
    w = _largo(treino)
    ult = w.columns.max()
    rec = pd.date_range(ult - pd.DateOffset(months=descartar + janela - 1), periods=janela, freq="MS")
    num = w.reindex(columns=rec).sum(axis=1, min_count=1)
    den = w.reindex(columns=rec - pd.DateOffset(months=12)).sum(axis=1, min_count=1)
    fator = (num / den.where(den > 0)).clip(*lim).fillna(1.0).to_numpy()
    v = w.to_numpy(dtype=float)
    fut = _futuro(ult, h)
    base = w.reindex(columns=fut - pd.DateOffset(months=12)).to_numpy(dtype=float)
    yhat = np.where(np.isnan(base), _media_ultimos(v, 3)[:, None], base * fator[:, None])
    return _saida(w.index.to_numpy(), fut, yhat)


def media12_indice(treino: pd.DataFrame, h: int, anos: int = 3) -> pd.DataFrame:
    """(b) Média 12m × índice sazonal mensal: yhat(t) = média dos últimos 12 meses × índice do mês de t.
    Índice do mês m = média de y nos meses m dos últimos k anos completos ÷ média de y nesses 12·k meses,
    k = min(`anos`, anos completos da série). Sem 1 ano completo ou média 0: índice 1 (média simples)."""
    w = _largo(treino)
    ult = w.columns.max()
    v = w.to_numpy(dtype=float)
    k = np.minimum(anos, np.sum(~np.isnan(v), axis=1) // 12)
    pos = np.arange(v.shape[1])[::-1]                              # 0 = último mês
    vj = np.where(pos[None, :] < (12 * k)[:, None], v, np.nan)
    meses = w.columns.month.to_numpy()
    idx = np.ones((len(w), 12))
    with np.errstate(invalid="ignore", divide="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)           # linha toda NaN (k = 0): tratada abaixo
            media = np.nanmean(vj, axis=1)
            for m in range(1, 13):
                if (meses == m).any():
                    idx[:, m - 1] = np.nanmean(vj[:, meses == m], axis=1) / media
    idx = np.where(np.isfinite(idx) & (k[:, None] >= 1), idx, 1.0)
    fut = _futuro(ult, h)
    yhat = _media_ultimos(v, 12)[:, None] * idx[:, fut.month.to_numpy() - 1]
    return _saida(w.index.to_numpy(), fut, yhat)


def ingenuo_sazonal(treino: pd.DataFrame, h: int, m: int = 12) -> pd.DataFrame:
    """yhat(t) = y(t − m); sem histórico de m meses, repete o último valor."""
    partes = []
    for k, g in treino.sort_values("periodo").groupby("id", sort=False):
        y = g.set_index("periodo")["y"]
        fut = _futuro(y.index.max(), h)
        yhat = [y.get(t - pd.DateOffset(months=m), y.iloc[-1]) if len(y) >= m else y.iloc[-1] for t in fut]
        partes.append(pd.DataFrame({"id": k, "periodo": fut, "yhat": yhat}))
    return pd.concat(partes, ignore_index=True)


def media_movel(treino: pd.DataFrame, h: int, k: int = 3) -> pd.DataFrame:
    partes = []
    for i, g in treino.sort_values("periodo").groupby("id", sort=False):
        fut = _futuro(g["periodo"].max(), h)
        partes.append(pd.DataFrame({"id": i, "periodo": fut, "yhat": g["y"].tail(k).mean()}))
    return pd.concat(partes, ignore_index=True)


def regra_forecast27(componentes: pd.DataFrame, lag_conversao: int = 3, fracao_conversao: float = 0.5) -> pd.DataFrame:
    """Réplica da aba 'Projeção Receita' do Forecast 27.

    componentes: uma linha por mês, colunas recorrente_base, nao_recorrente, novos, reativados, churn, var_mercado.
    Recorrente(t) = base(t) + fração × (novos + reativados)(t − lag); Total = (rec + não rec + novos + reat) − churn;
    Novo total = Total × (1 + var_mercado).
    """
    c = componentes.reset_index(drop=True).copy()
    conv = (c["novos"] + c["reativados"]).shift(lag_conversao).fillna(0) * fracao_conversao
    c["recorrente"] = c["recorrente_base"] + conv
    c["total"] = c["recorrente"] + c["nao_recorrente"] + c["novos"] + c["reativados"] - c["churn"]
    c["total_ajustado"] = c["total"] * (1 + c["var_mercado"])
    return c


def ler_forecast27(path) -> pd.DataFrame:
    """Lê os componentes e os totais da planilha (valores calculados) para validar a réplica."""
    df = pd.read_excel(path, sheet_name="Projeção Receita", header=0, nrows=7)
    df = df.rename(columns={df.columns[0]: "mes", df.columns[1]: "recorrente_base"})
    return pd.DataFrame({
        "mes": df["mes"],
        "recorrente_base": df["recorrente_base"],
        "recorrente_planilha": df["Receita Recorrente Estimada"],
        "nao_recorrente": df["Receita Não Recorrente Ativa Estimada"],
        "novos": df["Receita Novos Clientes (Média)"],
        "reativados": df["Receita Clientes Reativados (Média)"],
        "churn": df["Perda de Receita (Churn)"],
        "total_planilha": df["Receita Total Estimada"],
        "var_mercado": df["Variaveis de Mercado/Cenário"],
        "total_ajustado_planilha": df["Novo Total Estimado"],
        "projecao_amostras": df[[c for c in df.columns if str(c).startswith("Projeção")][0]],
        "budget": df["BUDGET"],
    })
