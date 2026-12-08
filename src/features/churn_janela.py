"""T141 (docs_fabric/37 R3/R4): janela de churn por segmento, com sazonalidade, e rótulo "sem primeiro envio".

A régua fixa de 4/6 meses sem amostra trata igual a mineração (contínua) e o cliente de soja (~2 meses de uso).
Aqui o intervalo sem amostra só vira churn quando passa da janela **do segmento** e **não é pausa esperada**:

- Janela por segmento (`calibrar_janelas`): percentil 75 dos maiores intervalos sem amostra que os clientes do
  segmento tiveram e *voltaram* (só pausas que terminaram em retorno), limitado a [`min_meses`, `max_meses`];
  segmento com menos de `min_clientes` clientes usa `base_meses` (6, a régua do Forecast 27).
- Janela por família (`janela_familia`): da tabela da T148 (`specs/frequencia_coleta_familias.csv`), a pausa
  normal é `12 − meses_uso` mais `folga` meses; família contínua (12) fica na base.
- Pausa sazonal (`pausa_esperada`, `pausa_atual_esperada`): em cada mês do silêncio atual, o cliente (ativo nesse ano) já ficou sem amostra
  no mesmo mês de calendário em **todos** os anos anteriores observados (até `anos`). Só usa meses < corte.
- Rótulo `sem_primeiro_envio` (R4): comprou e nunca enviou amostra. Nunca é churn nem entra na régua; a lista
  completa (com CFOP) é o `src/serving/sem_primeiro_envio.py`.

Pandas/numpy puro. O M4 usa `pausa_esperada` no rótulo (`ParametrosChurn.sazonal`, `src/models/churn.py`).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

CLASSES = ["ativo", "pausa_sazonal", "churn", "sem_primeiro_envio"]


@dataclass(frozen=True)
class ParametrosJanela:
    base_meses: int = 6        # régua do Forecast 27 (ParametrosRecorrencia.meses_churn)
    min_meses: int = 4
    max_meses: int = 12
    percentil: float = 75.0
    min_clientes: int = 30     # clientes com pausa observada para o segmento ter janela própria
    folga: int = 3             # meses a mais que a pausa normal da família
    anos: int = 3              # anos anteriores olhados na pausa sazonal


def _meses_sem(W: pd.DataFrame, corte: pd.Timestamp) -> np.ndarray:
    """Meses desde a última amostra antes do corte (a última amostra no mês anterior = 1; sem nenhuma = NaN)."""
    h = W.loc[:, W.columns < corte].to_numpy() > 0
    if h.shape[1] == 0:
        return np.full(len(W), np.nan)
    ult = np.where(h.any(axis=1), np.argmax(h[:, ::-1], axis=1) + 1, np.nan)
    return ult.astype(float)


def pausas_encerradas(W: pd.DataFrame, corte) -> pd.DataFrame:
    """Por cliente, o maior intervalo (meses sem amostra) entre duas amostras, antes do corte."""
    corte = pd.Timestamp(corte)
    h = (W.loc[:, W.columns < corte].to_numpy() > 0)
    out = np.zeros(len(W))
    for i in range(len(W)):
        idx = np.flatnonzero(h[i])
        if len(idx) >= 2:
            out[i] = float(np.max(np.diff(idx)) - 1)
    return pd.DataFrame({"cliente": W.index, "maior_pausa": out, "n_meses_amostra": h.sum(axis=1)})


def calibrar_janelas(W: pd.DataFrame, seg: pd.Series, corte, p: ParametrosJanela = ParametrosJanela()) -> pd.Series:
    """Janela em meses por segmento (índice = chave do segmento). Só usa histórico < corte."""
    pa = pausas_encerradas(W, corte).set_index("cliente")
    pa["segmento"] = seg.reindex(pa.index).fillna("sem").astype(str).values
    pa = pa[pa["n_meses_amostra"] >= 2]
    res = {}
    for s, g in pa.groupby("segmento"):
        if len(g) < p.min_clientes or s == "sem":
            res[s] = float(p.base_meses)
        else:
            v = np.percentile(g["maior_pausa"], p.percentil) + 1  # pausa de k meses só é churn depois de k+1
            res[s] = float(np.clip(np.ceil(v), p.min_meses, p.max_meses))
    return pd.Series(res, name="janela_meses", dtype=float)


def janela_familia(meses_uso: float, p: ParametrosJanela = ParametrosJanela()) -> float:
    """Janela da família pela sazonalidade da Calculadora v9: 12 − meses de uso + folga (contínua: base)."""
    if meses_uso is None or not np.isfinite(meses_uso) or meses_uso >= 12:
        return float(p.base_meses)
    return float(np.clip(12 - meses_uso + p.folga, p.min_meses, p.max_meses))


def _parado_esperado(W: pd.DataFrame, alvo: pd.Timestamp, corte: pd.Timestamp, p: ParametrosJanela):
    """Para o mês `alvo`: (esperado_parado, ano_comparavel) por cliente, olhando o mesmo mês até `p.anos` anos atrás.
    Ano comparável = o cliente mandou amostra em algum mês de ±6 meses daquele mês (estava ativo); só meses < corte."""
    arr, pos, n = W.to_numpy(), {c: j for j, c in enumerate(W.columns)}, len(W)
    parado_todos, valido = np.ones(n, dtype=bool), np.zeros(n, dtype=bool)
    for a in range(1, p.anos + 1):
        ref = alvo - pd.DateOffset(years=a)
        if ref not in pos or ref >= corte:
            continue
        jan = [pos[c] for c in pd.date_range(ref - pd.DateOffset(months=6), ref + pd.DateOffset(months=5), freq="MS")
               if c in pos and c < corte and c != ref]
        ativo = (arr[:, jan] > 0).any(axis=1) if jan else np.zeros(n, dtype=bool)
        valido |= ativo
        parado_todos &= ~ativo | (arr[:, pos[ref]] <= 0)   # ativo naquele ano e mandou no mês: quebra a pausa
    return parado_todos & valido


def pausa_esperada(W: pd.DataFrame, corte, meses: int = 3, p: ParametrosJanela = ParametrosJanela()) -> pd.Series:
    """True se os `meses` a partir do corte são, para o cliente, meses em que ele já ficou parado em todo ano
    anterior em que estava ativo (histórico < corte; precisa de ao menos 1 ano comparável)."""
    corte = pd.Timestamp(corte)
    ok = np.ones(len(W), dtype=bool)
    for k in range(meses):
        ok &= _parado_esperado(W, corte + pd.DateOffset(months=k), corte, p)
    return pd.Series(ok, index=W.index, name="pausa_esperada")


def pausa_atual_esperada(W: pd.DataFrame, corte, meses_sem: np.ndarray,
                         p: ParametrosJanela = ParametrosJanela()) -> np.ndarray:
    """True se **todos** os meses do silêncio atual (o mês do corte e os `meses_sem − 1` anteriores) eram pausa
    esperada. Cliente parado há mais de `max_meses` ou sem amostra nunca é pausa sazonal."""
    corte = pd.Timestamp(corte)
    sem = np.nan_to_num(meses_sem, nan=0.0)
    ok = np.isfinite(meses_sem) & (meses_sem <= p.max_meses)
    for k in range(0, int(min(p.max_meses, sem.max() if len(sem) else 0))):
        ok &= ~(k < sem) | _parado_esperado(W, corte - pd.DateOffset(months=k), corte, p)
    return ok


def classificar(W: pd.DataFrame, seg: pd.Series, corte, janelas: pd.Series | None = None,
                comprou_sem_envio: set | None = None, p: ParametrosJanela = ParametrosJanela()) -> pd.DataFrame:
    """Situação por cliente no corte: ativo, pausa_sazonal, churn ou sem_primeiro_envio.

    `churn` = meses sem amostra acima da janela do segmento e a pausa não é esperada pelo histórico do próprio
    cliente. `pausa_sazonal` = acima da janela, mas o cliente sempre parou neste período. `comprou_sem_envio`
    (ids com compra e nenhuma amostra) entra à parte e nunca é churn (R4).
    """
    corte = pd.Timestamp(corte)
    janelas = calibrar_janelas(W, seg, corte, p) if janelas is None else janelas
    s = seg.reindex(W.index).fillna("sem").astype(str)
    sem = _meses_sem(W, corte)
    jan = s.map(janelas).fillna(p.base_meses).to_numpy(dtype=float)
    acima = np.nan_to_num(sem, nan=0) > jan
    pausa = pausa_atual_esperada(W, corte, sem, p)
    cls = np.where(acima & pausa, "pausa_sazonal", np.where(acima, "churn", "ativo"))
    out = pd.DataFrame({"cliente": W.index.astype(str), "segmento": s.values, "meses_sem_amostra": sem,
                        "janela_meses": jan, "classe": cls, "data_corte": corte})
    out = out[~np.isnan(sem)]
    if comprou_sem_envio:
        ja = set(out["cliente"])
        novos = sorted(str(c) for c in comprou_sem_envio if str(c) not in ja)
        out = pd.concat([out, pd.DataFrame({"cliente": novos, "segmento": "sem", "meses_sem_amostra": np.nan,
                                            "janela_meses": np.nan, "classe": "sem_primeiro_envio",
                                            "data_corte": corte})], ignore_index=True)
    return out.reset_index(drop=True)
