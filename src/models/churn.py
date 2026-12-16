"""T76 (M4, docs_fabric/25 §4): risco de o cliente parar de mandar amostra nos 3 meses seguintes ao corte.

Grão: cliente × mês de amostras (`cliente`, `periodo`, `valor` = amostras, `segmento` opcional), corte = 1º dia
do mês e histórico < corte, como no `dev.gerar`.

- População no corte: cliente **ativo** = `regras.classificar_clientes` (valor = amostras) não o classifica como
  `churn` no dia anterior ao corte. Pela comparação com o fim do mês, isso é ter amostra em algum dos 7 meses antes
  do corte (`meses_ativo` = 6 de `ParametrosRecorrencia.meses_churn`, mais o mês da última amostra).
- Rótulo: 1 se o cliente ativo não manda nenhuma amostra nos `horizonte` (3) meses a partir do corte. É o começo do
  caminho para o `churn` do Forecast 27 (6 meses parado), medido cedo para dar tempo de agir.
- Atributos só com meses < corte (sem vazamento): recência, meses com amostra em 3 e 12 meses, volume, ritmo 3m
  sobre 12m, variação sobre o ano anterior, irregularidade, maior intervalo parado, idade e segmento.
- Modelos: régua logística (numpy, L2, padronizada) e LightGBM (candidato; sem a biblioteca, cai na logística).
  Treino nos `cortes_treino` cortes cujo rótulo fecha antes do corte (≤ corte − 3 meses); o mais recente deles fica
  de fora do ajuste e calibra a probabilidade (Platt) e o limiar de F1 do treino.
- Limiar operacional fixado antes do backtest: 0,5 na probabilidade calibrada (= faixa "alto" do resumo por
  cliente, que dispara a ação de retenção). O `limiar_treino` (máximo F1 no corte de calibração) é só referência
  e também nunca vê o corte avaliado.
- Fatores: as 3 maiores contribuições que elevam o risco (coeficiente × atributo padronizado na logística,
  SHAP do LightGBM), escritas em português com o número.

Pandas/numpy puro (LightGBM opcional): roda igual local e no Fabric.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

PADRAO = "lightgbm"   # T76: AUC e Brier melhores que a logística nos 12 cortes (doc 16 §7); sem a biblioteca, logística
COLUNAS = ["cliente_id", "prob_churn_3m", "fatores_churn", "modelo", "ultimo_corte_treino", "data_corte"]
NUMERICOS = ["meses_sem_amostra", "meses_com_amostra_3m", "meses_com_amostra_12m", "log_amostras_3m",
             "log_amostras_12m", "ritmo_3m_12m", "variacao_ano", "sem_ano_anterior", "irregularidade_12m",
             "maior_intervalo_12m", "idade_meses"]


@dataclass(frozen=True)
class ParametrosChurn:
    horizonte: int = 3          # meses sem amostra a partir do corte = churn
    meses_ativo: int = 6        # ParametrosRecorrencia.meses_churn
    cortes_treino: int = 12     # cortes no treino (o mais recente calibra)
    limiar: float = 0.5         # fixado antes do backtest (faixa "alto" do resumo)
    top_k: int = 50
    min_segmento: int = 30      # linhas de treino para o segmento ter coeficiente próprio
    max_segmentos: int = 12
    l2: float = 1.0
    sazonal: bool = False       # T141: pausa esperada pelo histórico do cliente não é churn (rótulo)
    lgbm: dict = field(default_factory=lambda: dict(
        n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=50, subsample=0.8,
        subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, random_state=0, n_jobs=2, verbose=-1))


# ------------------------------------------------------------------ dados
def normalizar_segmento(s: pd.Series) -> pd.Series:
    """Chave do segmento: só letras minúsculas ('Mid-stream' = 'Mid Stream'); vazio, '-' e '--' = 'sem'."""
    k = s.astype(object).where(s.notna(), "").astype(str).str.lower().map(lambda x: re.sub(r"[^a-z]", "", x))
    return k.where(k != "", "sem")


def de_serie(serie: pd.DataFrame) -> pd.DataFrame:
    """Nível cliente da série do `dev` → [cliente, periodo, valor, segmento]."""
    c = serie[serie["nivel"] == "cliente"]
    return pd.DataFrame({"cliente": c["entidade_id"].values, "periodo": c["periodo"].values,
                         "valor": c["y"].astype(float).values,
                         "segmento": c["segmento"].values if "segmento" in c else None})


def matriz(mensal: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """(cliente × mês contínuo com zeros, segmento por cliente = último não vazio)."""
    m = mensal.assign(periodo=pd.to_datetime(mensal["periodo"]).dt.to_period("M").dt.to_timestamp())
    W = m.pivot_table(index="cliente", columns="periodo", values="valor", aggfunc="sum", fill_value=0.0)
    meses = pd.date_range(W.columns.min(), W.columns.max(), freq="MS") if len(W.columns) else pd.DatetimeIndex([])
    W = W.reindex(columns=meses, fill_value=0.0).astype(float)
    if "segmento" in m:
        s = m[m["segmento"].notna()].sort_values("periodo").groupby("cliente")["segmento"].last()
        seg = s.reindex(W.index).astype(object)
    else:
        seg = pd.Series(None, index=W.index, dtype=object)
    return W, seg


def _historico(W: pd.DataFrame, corte: pd.Timestamp, n: int) -> np.ndarray:
    """Os `n` meses antes do corte (zeros à esquerda/direita quando faltam)."""
    meses = pd.date_range(corte - pd.DateOffset(months=n), periods=n, freq="MS")
    return W.reindex(columns=meses, fill_value=0.0).to_numpy()


def _janela_ativo(corte: pd.Timestamp, p: ParametrosChurn) -> int:
    """Meses antes do corte em que uma amostra mantém o cliente fora do `churn` de `classificar_clientes`."""
    limite = (corte - pd.Timedelta(days=1)) - pd.DateOffset(months=p.meses_ativo)
    ini = limite.to_period("M").to_timestamp()
    return (corte.year - ini.year) * 12 + corte.month - ini.month


def ativos(W: pd.DataFrame, corte, p: ParametrosChurn = ParametrosChurn()) -> np.ndarray:
    corte = pd.Timestamp(corte)
    return (_historico(W, corte, _janela_ativo(corte, p)) > 0).any(axis=1)


def rotulo(W: pd.DataFrame, corte, p: ParametrosChurn = ParametrosChurn()) -> pd.Series:
    """1 = nenhuma amostra nos `horizonte` meses a partir do corte (todos os clientes de W)."""
    corte = pd.Timestamp(corte)
    fim = corte + pd.DateOffset(months=p.horizonte - 1)
    if len(W.columns) == 0 or fim > W.columns.max():
        raise ValueError(f"rótulo de {corte:%Y-%m} precisa de dados até {fim:%Y-%m}")
    fut = W.loc[:, (W.columns >= corte) & (W.columns <= fim)].to_numpy()
    y = (fut.sum(axis=1) <= 0).astype(int)
    if p.sazonal:   # T141 (37 R3): sem amostra num período em que ele sempre parou não é churn (só olha < corte)
        from src.features.churn_janela import pausa_esperada
        y = np.where(pausa_esperada(W, corte, p.horizonte).to_numpy(), 0, y)
    return pd.Series(y, index=W.index, name="churn")


def atributos(W: pd.DataFrame, seg: pd.Series, corte, p: ParametrosChurn = ParametrosChurn()) -> pd.DataFrame:
    """Atributos dos clientes ativos no corte, só com meses < corte."""
    corte = pd.Timestamp(corte)
    at = ativos(W, corte, p)
    Wa = W[at]
    h24 = _historico(Wa, corte, 24)
    h12, h3, ant = h24[:, 12:], h24[:, 21:], h24[:, :12]
    tem = h24 > 0
    ultimo = np.where(tem.any(axis=1), np.argmax(tem[:, ::-1], axis=1), 24)  # meses desde a última
    a12, a3, a12_ant = h12.sum(axis=1), h3.sum(axis=1), ant.sum(axis=1)
    run = best = np.zeros(len(Wa))
    for j in range(12):
        run = np.where(h12[:, j] > 0, 0, run + 1)
        best = np.maximum(best, run)
    hist = Wa.loc[:, Wa.columns < corte].to_numpy()
    primeiro = np.where((hist > 0).any(axis=1), np.argmax(hist > 0, axis=1), hist.shape[1])
    media = h12.mean(axis=1)
    X = pd.DataFrame({
        "meses_sem_amostra": ultimo.astype(float),
        "meses_com_amostra_3m": (h3 > 0).sum(axis=1).astype(float),
        "meses_com_amostra_12m": (h12 > 0).sum(axis=1).astype(float),
        "log_amostras_3m": np.log1p(a3),
        "log_amostras_12m": np.log1p(a12),
        "ritmo_3m_12m": np.divide(a3 / 3, media, out=np.zeros(len(Wa)), where=media > 0),
        "variacao_ano": np.clip(np.divide(a12, a12_ant, out=np.ones(len(Wa)), where=a12_ant > 0) - 1, -1, 5),
        "sem_ano_anterior": (a12_ant <= 0).astype(float),
        "irregularidade_12m": np.divide(h12.std(axis=1), media, out=np.zeros(len(Wa)), where=media > 0),
        "maior_intervalo_12m": best.astype(float),
        "idade_meses": np.minimum(hist.shape[1] - primeiro, 120).astype(float),
    }, index=Wa.index)
    X["segmento"] = seg.reindex(Wa.index).values
    return X


# ------------------------------------------------------------------ métricas
def auc(y, p) -> float:
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    pos, neg = int(y.sum()), int(len(y) - y.sum())
    if pos == 0 or neg == 0:
        return np.nan
    r = pd.Series(p).rank(method="average").to_numpy()
    return float((r[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


def brier(y, p) -> float:
    return float(np.mean((np.asarray(p, dtype=float) - np.asarray(y)) ** 2))


def top_k(y, p, k: int) -> dict:
    y = np.asarray(y)
    k = min(k, len(y))
    acertos = y[np.argsort(-np.asarray(p, dtype=float), kind="stable")[:k]].sum()
    return {"precisao": float(acertos / k) if k else np.nan,
            "recall": float(acertos / y.sum()) if y.sum() else np.nan}


def prf(y, p, limiar: float) -> dict:
    y, prev = np.asarray(y), np.asarray(p, dtype=float) >= limiar
    tp = int((prev & (y == 1)).sum())
    pr = tp / prev.sum() if prev.sum() else np.nan
    rc = tp / y.sum() if y.sum() else np.nan
    f1 = 2 * pr * rc / (pr + rc) if (pr == pr and rc == rc and pr + rc > 0) else np.nan
    return {"precisao": pr, "recall": rc, "f1": f1, "previstos": int(prev.sum())}


def limiar_f1(y, p) -> float:
    """Probabilidade (das observadas) que maximiza o F1 de `p >= limiar`. Só para dados de treino."""
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    cand = np.unique(p)
    f1 = [prf(y, p, t)["f1"] for t in cand]
    f1 = np.nan_to_num(np.asarray(f1, dtype=float), nan=-1)
    return float(cand[int(np.argmax(f1))]) if len(cand) else 0.5


def curva_calibracao(y, p, bins: int = 10) -> pd.DataFrame:
    d = pd.DataFrame({"y": np.asarray(y), "p": np.asarray(p, dtype=float)})
    d["faixa"] = np.minimum((d["p"] * bins).astype(int), bins - 1)
    g = d.groupby("faixa")
    out = pd.DataFrame({"n": g.size(), "prob_media": g["p"].mean(), "taxa_observada": g["y"].mean()}).reset_index()
    out["faixa_ini"], out["faixa_fim"] = out["faixa"] / bins, (out["faixa"] + 1) / bins
    return out[["faixa_ini", "faixa_fim", "n", "prob_media", "taxa_observada"]]


# ------------------------------------------------------------------ modelos
def _sig(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


def _logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def logistica(X: np.ndarray, y: np.ndarray, l2: float = 1.0, iters: int = 100) -> np.ndarray:
    """Regressão logística com L2 (sem penalizar o intercepto) por Newton. Devolve [intercepto, coefs...]."""
    Xb = np.column_stack([np.ones(len(X)), X])
    w = np.zeros(Xb.shape[1])
    R = l2 * np.eye(Xb.shape[1])
    R[0, 0] = 0.0
    for _ in range(iters):
        pr = _sig(Xb @ w)
        g = Xb.T @ (pr - y) + R @ w
        H = (Xb * (pr * (1 - pr))[:, None]).T @ Xb + R + 1e-9 * np.eye(len(w))
        passo = np.linalg.solve(H, g)
        w -= passo
        if np.abs(passo).max() < 1e-8:
            break
    return w


@dataclass
class Ajuste:
    modelo: str
    segmentos: list
    media: np.ndarray
    desvio: np.ndarray
    coef: np.ndarray | None = None
    booster: object = None
    platt: tuple = (1.0, 0.0)
    limiar_treino: float = np.nan
    taxa_treino: float = np.nan
    ultimo_corte_treino: pd.Timestamp | None = None

    def _seg(self, X: pd.DataFrame) -> pd.Series:
        k = normalizar_segmento(X["segmento"])
        return k.where(k.isin(self.segmentos), "outros")

    def _z(self, X: pd.DataFrame) -> np.ndarray:
        z = (X[NUMERICOS].to_numpy(dtype=float) - self.media) / self.desvio
        s = self._seg(X).to_numpy()
        return np.column_stack([z] + [(s == c).astype(float) for c in self.segmentos])

    def _lgb(self, X: pd.DataFrame) -> pd.DataFrame:
        d = X[NUMERICOS].astype(float).copy()
        d["segmento"] = pd.Categorical(self._seg(X), categories=self.segmentos + ["outros"])
        return d

    def bruto(self, X: pd.DataFrame) -> np.ndarray:
        if self.modelo == "lightgbm":
            return self.booster.predict_proba(self._lgb(X))[:, 1]
        return _sig(self.coef[0] + self._z(X) @ self.coef[1:])

    def prob(self, X: pd.DataFrame) -> np.ndarray:
        a, b = self.platt
        return _sig(a * _logit(self.bruto(X)) + b)

    def contribuicoes(self, X: pd.DataFrame) -> pd.DataFrame:
        """Contribuição de cada atributo para o risco (log-odds); segmento numa coluna só."""
        if self.modelo == "lightgbm":
            c = self.booster.predict(self._lgb(X), pred_contrib=True)[:, :-1]
            return pd.DataFrame(c, index=X.index, columns=NUMERICOS + ["segmento"])
        c = self._z(X) * self.coef[1:]
        k = len(NUMERICOS)
        out = pd.DataFrame(c[:, :k], index=X.index, columns=NUMERICOS)
        out["segmento"] = c[:, k:].sum(axis=1)
        return out


def _ajustar(X: pd.DataFrame, y: np.ndarray, modelo: str, p: ParametrosChurn) -> Ajuste:
    k = normalizar_segmento(X["segmento"]).value_counts()
    segs = [s for s in k.index if k[s] >= p.min_segmento and s != "sem"][:p.max_segmentos] + ["sem"]
    num = X[NUMERICOS].to_numpy(dtype=float)
    dp = num.std(axis=0)
    aj = Ajuste(modelo, segs, num.mean(axis=0), np.where(dp > 0, dp, 1.0))
    if modelo == "lightgbm":
        try:
            from lightgbm import LGBMClassifier
        except ImportError:
            aj.modelo = modelo = "logistica"
        else:
            aj.booster = LGBMClassifier(**p.lgbm).fit(aj._lgb(X), y)
            return aj
    if modelo != "logistica":
        raise ValueError(f"modelo desconhecido: {modelo}")
    aj.coef = logistica(aj._z(X), y, p.l2)
    return aj


def base_corte(W: pd.DataFrame, seg: pd.Series, corte, p: ParametrosChurn = ParametrosChurn()) -> pd.DataFrame:
    X = atributos(W, seg, corte, p)
    X["churn"] = rotulo(W, corte, p).reindex(X.index).to_numpy()
    X["corte"] = pd.Timestamp(corte)
    return X


def cortes_de_treino(W: pd.DataFrame, corte, p: ParametrosChurn = ParametrosChurn()) -> list[pd.Timestamp]:
    """Cortes cujo rótulo fecha antes de `corte` (≤ corte − horizonte), do mais antigo ao mais recente."""
    ultimo = pd.Timestamp(corte) - pd.DateOffset(months=p.horizonte)
    cs = pd.date_range(end=ultimo, periods=p.cortes_treino, freq="MS")
    return [c for c in cs if len(W.columns) and c > W.columns.min()]


def treinar(W: pd.DataFrame, seg: pd.Series, corte, p: ParametrosChurn = ParametrosChurn(), modelo: str = PADRAO,
            cache: dict | None = None) -> Ajuste | None:
    """Ajusta nos cortes de treino menos o mais recente, que calibra (Platt) e dá o limiar de F1 do treino.
    None se não houver ao menos 2 cortes com as duas classes."""
    cache = {} if cache is None else cache
    bases = []
    for c in cortes_de_treino(W, corte, p):
        if c not in cache:
            cache[c] = base_corte(W, seg, c, p)
        if len(cache[c]):
            bases.append(cache[c])
    if len(bases) < 2:
        return None
    cal, fit = bases[-1], pd.concat(bases[:-1])
    if fit["churn"].nunique() < 2 or cal["churn"].nunique() < 2:
        return None
    aj = _ajustar(fit, fit["churn"].to_numpy(), modelo, p)
    ycal = cal["churn"].to_numpy()
    a = logistica(_logit(aj.bruto(cal))[:, None], ycal, l2=1e-6)
    aj.platt = (float(a[1]), float(a[0]))
    aj.limiar_treino = limiar_f1(ycal, aj.prob(cal))
    aj.taxa_treino = float(ycal.mean())
    aj.ultimo_corte_treino = cal["corte"].iat[0]
    return aj


# ------------------------------------------------------------------ fatores em texto
def _pct(v: float, sinal: bool = False) -> str:
    s = f"{100 * v:.0f}%"
    return ("+" + s) if sinal and v > 0 else s


def _fator(nome: str, x: pd.Series) -> str:
    v = x[nome] if nome != "segmento" else x["segmento"]
    if nome == "meses_sem_amostra":
        return "amostra no último mês" if v == 0 else f"{v:.0f} {'mês' if v == 1 else 'meses'} sem amostra"
    if nome == "meses_com_amostra_3m":
        return "nenhuma amostra nos últimos 3 meses" if v == 0 else f"amostra em {v:.0f} dos últimos 3 meses"
    if nome == "meses_com_amostra_12m":
        return f"amostra em {v:.0f} dos últimos 12 meses"
    if nome == "log_amostras_3m":
        return f"{np.expm1(v):.0f} amostras nos últimos 3 meses"
    if nome == "log_amostras_12m":
        return f"{np.expm1(v):.0f} amostras nos últimos 12 meses"
    if nome == "ritmo_3m_12m":
        return f"ritmo dos últimos 3 meses em {_pct(v)} da média de 12 meses"
    if nome == "variacao_ano":
        return f"{_pct(v, True)} em 12 meses sobre os 12 anteriores"
    if nome == "sem_ano_anterior":
        return "sem amostra nos 12 meses anteriores" if v else "com histórico no ano anterior"
    if nome == "irregularidade_12m":
        return f"envio irregular (variação mensal de {_pct(v)} da média)"
    if nome == "maior_intervalo_12m":
        return f"{v:.0f} {'mês' if v == 1 else 'meses seguidos'} sem amostra no último ano"
    if nome == "idade_meses":
        return f"cliente com amostras há {v:.0f} meses"
    return f"segmento {v}" if isinstance(v, str) and v.strip() else "segmento não informado"


SEM_FATOR = "sem fator de risco relevante"
PROB_MIN_FATORES = 0.2   # início da faixa "medio" de resumo_cliente.FAIXAS_CHURN (T124)


def fatores(aj: Ajuste, X: pd.DataFrame, n: int = 3, prob_min: float = PROB_MIN_FATORES) -> pd.Series:
    """Até `n` atributos que elevam o risco de cada cliente (contribuição > 0), em texto separado por '; '.

    T124 (achados 1 e 2 do doc 33 §9): atributo com contribuição ≤ 0 reduz o risco e nunca vira fator; sem
    nenhuma contribuição positiva, ou com probabilidade calibrada < `prob_min` (faixa baixa), o texto é `SEM_FATOR`.
    """
    c = aj.contribuicoes(X)
    prob = np.asarray(aj.prob(X), float)
    nomes = c.columns.to_numpy()
    v = c.to_numpy()
    ordem = np.argsort(-v, axis=1)[:, :n]
    out = []
    for i, (_, x) in enumerate(X.iterrows()):
        sel = [nomes[j] for j in ordem[i] if v[i, j] > 0]
        out.append("; ".join(_fator(s, x) for s in sel) if sel and prob[i] >= prob_min else SEM_FATOR)
    return pd.Series(out, index=X.index)


# ------------------------------------------------------------------ produção e backtest
def prever(mensal: pd.DataFrame, corte, p: ParametrosChurn = ParametrosChurn(), modelo: str = PADRAO) -> pd.DataFrame:
    """Probabilidade calibrada e até 3 fatores de risco por cliente ativo no corte (vazio se o histórico não dá treino)."""
    corte = pd.Timestamp(corte)
    m = mensal[pd.to_datetime(mensal["periodo"]) < corte]
    if m.empty:
        return pd.DataFrame(columns=COLUNAS)
    W, seg = matriz(m)
    aj = treinar(W, seg, corte, p, modelo)
    X = atributos(W, seg, corte, p)
    if aj is None or X.empty:
        return pd.DataFrame(columns=COLUNAS)
    return pd.DataFrame({"cliente_id": X.index.astype(str), "prob_churn_3m": aj.prob(X),
                         "fatores_churn": fatores(aj, X).to_numpy(), "modelo": aj.modelo,
                         "ultimo_corte_treino": aj.ultimo_corte_treino, "data_corte": corte}).reset_index(drop=True)


def regra(X: pd.DataFrame) -> np.ndarray:
    """Referência sem modelo: mais meses parado primeiro; empate, menos meses com amostra em 12m."""
    return X["meses_sem_amostra"].to_numpy() + (12 - X["meses_com_amostra_12m"].to_numpy()) / 13


def backtest(mensal: pd.DataFrame, cortes, p: ParametrosChurn = ParametrosChurn(),
             modelos=("logistica", "lightgbm", "regra")) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Métricas por corte × modelo e curva de calibração (todos os cortes juntos) por modelo probabilístico.
    `*_recentes`: só clientes com amostra no mês anterior ao corte (onde a recência não entrega a resposta)."""
    W, seg = matriz(mensal)
    cache, linhas, probs = {}, [], []
    for corte in pd.to_datetime(list(cortes)):
        te = base_corte(W, seg, corte, p)
        y = te["churn"].to_numpy()
        for mod in modelos:
            r = {"modelo": mod, "corte": corte, "n": len(te), "positivos": int(y.sum()),
                 "taxa_base": float(y.mean()) if len(y) else np.nan, "auc": np.nan, "brier": np.nan,
                 "brier_ref": np.nan, "limiar": p.limiar, "limiar_treino": np.nan, "ultimo_corte_treino": pd.NaT}
            if mod == "regra":
                s = regra(te)
            else:
                aj = treinar(W, seg, corte, p, mod, cache)
                if aj is None:
                    continue
                s = aj.prob(te)
                r.update(modelo=aj.modelo, brier=brier(y, s), brier_ref=brier(y, np.full(len(y), aj.taxa_treino)),
                         limiar_treino=aj.limiar_treino, ultimo_corte_treino=aj.ultimo_corte_treino)
                for nome, lim in (("limiar", p.limiar), ("limiar_treino", aj.limiar_treino)):
                    m = prf(y, s, lim)
                    r.update({f"precisao_{nome}": m["precisao"], f"recall_{nome}": m["recall"],
                              f"f1_{nome}": m["f1"], f"previstos_{nome}": m["previstos"]})
                probs.append(pd.DataFrame({"modelo": aj.modelo, "y": y, "p": s}))
            t = top_k(y, s, p.top_k)
            rec = te["meses_sem_amostra"].to_numpy() == 0      # mandou no último mês: churn "surpresa"
            r.update(n_recentes=int(rec.sum()), positivos_recentes=int(y[rec].sum()), auc_recentes=auc(y[rec], s[rec]))
            r.update(auc=auc(y, s), **{f"precisao_top{p.top_k}": t["precisao"], f"recall_top{p.top_k}": t["recall"]})
            linhas.append(r)
    met = pd.DataFrame(linhas)
    cal = (pd.concat([curva_calibracao(d["y"], d["p"]).assign(modelo=mod)
                      for mod, d in pd.concat(probs).groupby("modelo")], ignore_index=True)
           if probs else pd.DataFrame(columns=["modelo", "faixa_ini", "faixa_fim", "n", "prob_media", "taxa_observada"]))
    return met, cal


# ------------------------------------------------------------------ churn progressivo (T152, docs_fabric/37 R1–R3)
# O cliente corta compartimentos, depois equipamentos, depois para de enviar (R1). Aqui cada compartimento e cada
# equipamento recebe a sua etapa nessa escada, com a janela de silêncio da família (sazonalidade da Calculadora v9,
# R3) ou do segmento, e a aderência hierárquica (R2: compartimentos coletados em 12 meses ÷ cadastrados) vai junto.
# Pandas puro; a tabela de saída é o contrato `churn_progressivo` (Gold `als_fc_churn_progressivo`).
TODOS = "todos"
SEM = "sem_informacao"
SEM_SEGMENTO = "sem_segmento"
NIVEIS_PROGRESSIVO = ("total", "segmento", "familia", "compartimento")
SITUACOES_COMPARTIMENTO = ("ativo", "cortado", "parado", "pausa", "nunca_coletado")
ETAPAS_EQUIPAMENTO = ("ativo", "corte_compartimento", "equipamento_parado", "cliente_parado", "pausa_sazonal",
                      "nunca_coletado")
ROTULOS_ETAPA = {"ativo": "em uso", "corte_compartimento": "com compartimento cortado",
                 "equipamento_parado": "equipamento parado (cliente ainda envia)", "cliente_parado": "cliente parado",
                 "pausa_sazonal": "em pausa sazonal", "nunca_coletado": "nunca coletado"}
_COL_ETAPA = {"ativo": "equipamentos_ativos", "corte_compartimento": "equipamentos_corte_compartimento",
              "equipamento_parado": "equipamentos_parados", "cliente_parado": "equipamentos_cliente_parado",
              "pausa_sazonal": "equipamentos_pausa_sazonal", "nunca_coletado": "equipamentos_nunca_coletados"}
_COL_SITUACAO = {"ativo": "compartimentos_ativos", "cortado": "compartimentos_cortados",
                 "parado": "compartimentos_parados", "pausa": "compartimentos_pausa",
                 "nunca_coletado": "compartimentos_nunca_coletados"}
COLUNAS_PROGRESSIVO = [
    "nivel", "segmento", "familia", "tipo_compartimento",
    "clientes", "clientes_reduzindo", "clientes_corte_compartimento", "clientes_equipamento_parado", "clientes_parados",
    "equipamentos", *_COL_ETAPA.values(),
    "compartimentos_cadastrados", "compartimentos_coletados", "aderencia", *_COL_SITUACAO.values(),
    "compartimentos_janela_familia", "base", "data_corte"]


@dataclass(frozen=True)
class ParametrosProgressivo:
    janela_base: int = 6          # meses sem amostra sem janela de família nem de segmento (régua do Forecast 27)
    janela_aderencia: int = 12    # "coletado" da aderência hierárquica (T143)
    historico_meses: int = 36     # proxy: meses olhados para achar os compartimentos do equipamento
    folga: int = 3                # janela da família = 12 − meses de uso + folga (churn_janela.janela_familia)
    min_meses: int = 4
    max_meses: int = 12


def _texto(s: pd.Series, vazio: str) -> pd.Series:
    t = s.astype("string").str.strip()
    return t.where(t.notna() & (t != "") & (t.str.lower() != "<na>"), vazio).astype(object)


def meses_desde(ultima: pd.Series, corte) -> pd.Series:
    """Meses de calendário entre a última amostra e o corte (amostra no mês anterior ao corte = 1). Sem amostra, ou
    amostra no corte ou depois (não pode ser vista no corte), = NaN."""
    corte = pd.Timestamp(corte)
    u = pd.to_datetime(ultima)
    m = (corte.year * 12 + corte.month) - (u.dt.year * 12 + u.dt.month)
    return m.where(u.notna() & (u < corte)).astype(float)


def janela_meses_familia(meses_uso: float, p: ParametrosProgressivo = ParametrosProgressivo()) -> float:
    """12 − meses de uso + folga, limitada a [min, max]; família contínua (12) ou sem dado de uso fica na base.
    Mesma conta de `features.churn_janela.janela_familia` (repetida aqui para o pacote do Fabric não depender dela)."""
    if meses_uso is None or not np.isfinite(meses_uso) or meses_uso <= 0 or meses_uso >= 12:
        return float(p.janela_base)
    return float(np.clip(12 - meses_uso + p.folga, p.min_meses, p.max_meses))


def janelas_familia(freq: pd.DataFrame | None, p: ParametrosProgressivo = ParametrosProgressivo()) -> pd.Series:
    """Janela em meses por `familia_equipamento_id` (índice texto), da tabela `specs/frequencia_coleta_familias.csv`
    (T148/T154: `familia_equipamento_id` com ids separados por ';' e `meses_ano`). O bloco mais sazonal da família
    manda (menor `meses_ano`, maior janela). Linha sem de-para fica de fora, e também a de de-para baixo
    (`de_para = casado_baixa`, lista de validação da Bianca, docs_fabric/38 §3.1); sem tabela, série vazia."""
    if freq is None or not len(freq) or "familia_equipamento_id" not in freq:
        return pd.Series(dtype=float, name="janela_meses")
    if "de_para" in freq:
        freq = freq[freq["de_para"].astype(str) != "casado_baixa"]
    f = freq.assign(_id=freq["familia_equipamento_id"].astype("string").fillna("").str.split(";"),
                    _m=pd.to_numeric(freq.get("meses_ano"), errors="coerce"))
    f = f.explode("_id")
    f["_id"] = f["_id"].astype(str).str.strip()
    f = f[(f["_id"] != "") & (f["_id"].str.lower() != "<na>")]
    m = f.assign(_m=f["_m"].where(f["_m"] > 0)).groupby("_id")["_m"].min()
    return pd.Series({k: janela_meses_familia(v, p) for k, v in m.items()}, dtype=float, name="janela_meses")


def compartimentos_proxy(base: pd.DataFrame, corte, p: ParametrosProgressivo = ParametrosProgressivo()) -> pd.DataFrame:
    """Sem o cadastro (base local equipamento × mês [equipamento_id, periodo, compartimentos, entidade]): o equipamento
    tem o máximo de compartimentos coletados num mês em `historico_meses`, e o k-ésimo compartimento conta como
    coletado no último mês em que o equipamento teve k ou mais compartimentos. Família e tipo ficam sem informação.
    Saída no formato de `classificar_progressivo` (sem `segmento`: quem chama põe)."""
    corte = pd.Timestamp(corte)
    b = base.assign(periodo=pd.to_datetime(base["periodo"]))
    b = b[(b["periodo"] < corte) & (b["periodo"] >= corte - pd.DateOffset(months=p.historico_meses))
          & (b["compartimentos"] > 0)]
    cols = ["compartimento_id", "equipamento_id", "entidade", "familia", "tipo_compartimento", "ultima"]
    if not len(b):
        return pd.DataFrame(columns=cols)
    ent = b.sort_values("periodo").groupby("equipamento_id")["entidade"].last()
    g = (b.groupby(["equipamento_id", "compartimentos"])["periodo"].max().rename("ultima").reset_index()
         .sort_values(["equipamento_id", "compartimentos"], ascending=[True, False]).reset_index(drop=True))
    g["ultima"] = g.groupby("equipamento_id")["ultima"].cummax()
    g["ate"] = g.groupby("equipamento_id")["compartimentos"].shift(-1).fillna(0).astype(int)
    r = g.loc[g.index.repeat((g["compartimentos"] - g["ate"]).astype(int))].copy()
    r["k"] = r.groupby(level=0).cumcount() + r["ate"] + 1
    eq = r["equipamento_id"].astype(str)
    return pd.DataFrame({"compartimento_id": eq + "#" + r["k"].astype(str), "equipamento_id": eq,
                         "entidade": r["equipamento_id"].map(ent).values, "familia": SEM, "tipo_compartimento": SEM,
                         "ultima": r["ultima"].values}).reset_index(drop=True)[cols]


def classificar_progressivo(comp: pd.DataFrame, corte, janelas_familia: pd.Series | None = None,
                            janelas_segmento: pd.Series | None = None, pausa=None,
                            p: ParametrosProgressivo = ParametrosProgressivo()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(compartimentos, equipamentos) com a etapa do churn progressivo no corte.

    `comp`: uma linha por compartimento cadastrado [compartimento_id, equipamento_id, entidade, segmento, familia,
    tipo_compartimento, ultima] (`ultima` = data da última amostra antes do corte; vazia se nunca coletado).
    Janela de silêncio de cada compartimento: a da família (`janelas_familia`, por `familia`), senão a do segmento
    (`janelas_segmento`), senão `janela_base`. `pausa`: entidades em pausa sazonal (classe `pausa_sazonal` da T141).

    Compartimento: `ativo` (amostra dentro da janela), `cortado` (fora da janela com o equipamento ainda ativo, o
    corte de compartimento da R1), `parado` (o equipamento todo parou), `pausa` (cliente em pausa sazonal) ou
    `nunca_coletado` (fora do churn; entra só no denominador da aderência). Equipamento: `ativo`,
    `corte_compartimento`, `equipamento_parado` (o cliente ainda envia de outro equipamento), `cliente_parado`,
    `pausa_sazonal` ou `nunca_coletado`."""
    corte = pd.Timestamp(corte)
    c = comp.drop_duplicates("compartimento_id").copy()
    for col, vazio in (("entidade", SEM), ("segmento", SEM_SEGMENTO), ("familia", SEM), ("tipo_compartimento", SEM)):
        c[col] = _texto(c[col] if col in c else pd.Series(pd.NA, index=c.index), vazio)
    c["compartimento_id"] = c["compartimento_id"].astype(str)
    c["equipamento_id"] = c["equipamento_id"].astype(str)
    c["meses_sem"] = meses_desde(c["ultima"], corte).values
    jf = c["familia"].map(janelas_familia) if janelas_familia is not None and len(janelas_familia) else \
        pd.Series(np.nan, index=c.index)
    js = c["segmento"].map(janelas_segmento) if janelas_segmento is not None and len(janelas_segmento) else \
        pd.Series(np.nan, index=c.index)
    c["janela_meses"] = jf.fillna(js).fillna(float(p.janela_base)).astype(float)
    c["origem_janela"] = np.where(jf.notna(), "familia", np.where(js.notna(), "segmento", "base"))
    ativo = (c["meses_sem"] <= c["janela_meses"]).fillna(False).astype(bool)
    c["coletado_12m"] = (c["meses_sem"] <= p.janela_aderencia).fillna(False).astype(bool)
    eq_ativo = ativo.groupby(c["equipamento_id"]).transform("any").astype(bool)
    em_pausa = c["entidade"].isin({str(x) for x in (pausa or ())}) & (c["entidade"] != SEM)
    c["situacao"] = np.select([c["meses_sem"].isna(), ativo, em_pausa, eq_ativo],
                              ["nunca_coletado", "ativo", "pausa", "cortado"], "parado")
    g = c.groupby("equipamento_id", sort=True)
    eq = g.agg(entidade=("entidade", "first"), segmento=("segmento", "first"), familia=("familia", "first"),
               cadastrados=("compartimento_id", "size"), coletados=("coletado_12m", "sum")).reset_index()
    for s in SITUACOES_COMPARTIMENTO:
        eq[s] = (c["situacao"] == s).groupby(c["equipamento_id"], sort=True).sum().values
    eq["visto"] = eq["nunca_coletado"] < eq["cadastrados"]
    eq["ativo_eq"] = eq["ativo"] > 0
    ent_ativa = eq[eq["ativo_eq"] & (eq["entidade"] != SEM)].groupby("entidade").size()
    cliente_ativo = eq["entidade"].map(ent_ativa).fillna(0).gt(0) | (eq["entidade"] == SEM)
    pausa_eq = eq["pausa"] > 0
    eq["etapa"] = np.select(
        [~eq["visto"], eq["ativo_eq"] & (eq["cortado"] > 0), eq["ativo_eq"], pausa_eq, cliente_ativo],
        ["nunca_coletado", "corte_compartimento", "ativo", "pausa_sazonal", "equipamento_parado"], "cliente_parado")
    eq = eq.rename(columns={s: f"compartimentos_{s}" for s in SITUACOES_COMPARTIMENTO})
    eq = eq.drop(columns=["visto", "ativo_eq"])
    cols = ["compartimento_id", "equipamento_id", "entidade", "segmento", "familia", "tipo_compartimento", "ultima",
            "meses_sem", "janela_meses", "origem_janela", "coletado_12m", "situacao"]
    return c[cols].reset_index(drop=True), eq


def _agregar(c: pd.DataFrame, nivel: str) -> pd.DataFrame:
    """Uma linha por (segmento, familia, tipo_compartimento) de `c` (compartimentos com a etapa do equipamento)."""
    k = ["segmento", "familia", "tipo_compartimento"]
    chaves = [c[x] for x in k]
    g = c.groupby(chaves, sort=True)
    out = pd.DataFrame({"equipamentos": g["equipamento_id"].nunique(),
                        "compartimentos_cadastrados": g.size(),
                        "compartimentos_coletados": g["coletado_12m"].sum(),
                        "compartimentos_janela_familia": (c["origem_janela"] == "familia").groupby(chaves).sum()})
    for etapa, col in _COL_ETAPA.items():
        m = c["etapa"] == etapa
        out[col] = c[m].groupby([x[m] for x in chaves])["equipamento_id"].nunique().reindex(out.index, fill_value=0)
    for sit, col in _COL_SITUACAO.items():
        out[col] = (c["situacao"] == sit).groupby(chaves).sum()
    ent = c["entidade"] != SEM
    for col, etapas in (("clientes", ETAPAS_EQUIPAMENTO), ("clientes_reduzindo", ("corte_compartimento",
                                                                               "equipamento_parado")),
                        ("clientes_corte_compartimento", ("corte_compartimento",)),
                        ("clientes_equipamento_parado", ("equipamento_parado",)),
                        ("clientes_parados", ("cliente_parado",))):
        m = ent & c["etapa"].isin(etapas)
        out[col] = c[m].groupby([x[m] for x in chaves])["entidade"].nunique().reindex(out.index, fill_value=0)
    out = out.fillna(0).astype(int)
    out["aderencia"] = (out["compartimentos_coletados"] / out["compartimentos_cadastrados"]).where(
        out["compartimentos_cadastrados"] > 0)
    out.index.names = k
    return out.reset_index().assign(nivel=nivel)


def tabela_progressivo(comp: pd.DataFrame, eq: pd.DataFrame, corte, base: str = "cadastro") -> pd.DataFrame:
    """Saída no contrato `churn_progressivo`: total, segmento, família e tipo de compartimento. Família e
    compartimento vêm por segmento (somáveis: o filtro de segmento dos relatórios soma estas linhas) e também com
    `segmento = todos`. Contagens de equipamento e cliente são distintas dentro da linha."""
    c = comp.merge(eq[["equipamento_id", "etapa"]], on="equipamento_id", how="left")
    partes = [_agregar(c.assign(segmento=TODOS, familia=TODOS, tipo_compartimento=TODOS), "total"),
              _agregar(c.assign(familia=TODOS, tipo_compartimento=TODOS), "segmento")]
    for seg in (None, TODOS):
        x = c if seg is None else c.assign(segmento=TODOS)
        partes.append(_agregar(x.assign(tipo_compartimento=TODOS), "familia"))
        partes.append(_agregar(x.assign(familia=TODOS), "compartimento"))
    out = pd.concat(partes, ignore_index=True)
    out["base"] = base
    out["data_corte"] = pd.Timestamp(corte)
    ordem = {n: i for i, n in enumerate(NIVEIS_PROGRESSIVO)}
    out = out.sort_values(["nivel", "segmento", "familia", "tipo_compartimento"],
                          key=lambda s: s.map(ordem) if s.name == "nivel" else s).reset_index(drop=True)
    return out[COLUNAS_PROGRESSIVO]
