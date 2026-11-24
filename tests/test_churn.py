"""T76 (M4): risco de churn por cliente, com dados sintéticos."""
import builtins

import numpy as np
import pandas as pd
import pytest

from src.features.regras import ParametrosRecorrencia, classificar_clientes
from src.models import churn as ch
from src.serving import resumo_cliente as rc

INICIO = pd.Timestamp("2021-01-01")
MESES = 60


def sintetico(n: int = 400, seed: int = 0) -> pd.DataFrame:
    """Clientes com taxa própria; parte para de mandar num mês sorteado e cai antes de parar (sinal aprendível)."""
    rng = np.random.default_rng(seed)
    per = pd.date_range(INICIO, periods=MESES, freq="MS")
    segs = ["Construction", "Sugar cane", "Mining", None]
    linhas = []
    for i in range(n):
        taxa = rng.gamma(2.0, 6.0) + 0.5
        inicio = int(rng.integers(0, 20))
        para = int(rng.integers(26, MESES + 15)) if rng.random() < 0.5 else 10 ** 6
        seg = segs[i % len(segs)]
        for t in range(inicio, MESES):
            if t >= para:
                y = 0.0
            else:
                fator = 0.25 if para - t <= 4 else 1.0
                y = float(rng.poisson(taxa * fator))
            linhas.append({"cliente": f"c{i:03d}", "periodo": per[t], "valor": y, "segmento": seg})
    return pd.DataFrame(linhas)


@pytest.fixture(scope="module")
def mensal():
    return sintetico()


# ------------------------------------------------------------ rótulo e atributos
def test_ativo_bate_com_classificar_clientes(mensal):
    W, _ = ch.matriz(mensal)
    for corte in (pd.Timestamp("2023-06-01"), pd.Timestamp("2024-02-01")):
        cl = classificar_clientes(mensal[mensal["periodo"] < corte], corte - pd.Timedelta(days=1),
                                  ParametrosRecorrencia())
        esperado = set(cl.loc[cl["classe"] != "churn", "cliente"])
        assert set(W.index[ch.ativos(W, corte)]) == esperado


def test_rotulo_tres_meses_seguintes():
    per = pd.date_range("2022-01-01", periods=12, freq="MS")
    a = [1, 1, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0]   # para em jul, volta em out
    b = [1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0]   # para em jul
    m = pd.DataFrame({"cliente": ["a"] * 12 + ["b"] * 12, "periodo": list(per) * 2, "valor": a + b})
    W, _ = ch.matriz(m)
    y = ch.rotulo(W, pd.Timestamp("2022-07-01"))
    assert y["a"] == 1 and y["b"] == 1
    y = ch.rotulo(W, pd.Timestamp("2022-08-01"))
    assert y["a"] == 0 and y["b"] == 1
    with pytest.raises(ValueError):          # janela do rótulo além dos dados
        ch.rotulo(W, pd.Timestamp("2022-11-01"))


def test_atributos_sem_vazamento(mensal):
    corte = pd.Timestamp("2024-01-01")
    W, seg = ch.matriz(mensal)
    X = ch.atributos(W, seg, corte)
    futuro = mensal.copy()
    futuro.loc[futuro["periodo"] >= corte, "valor"] = 999.0
    W2, seg2 = ch.matriz(futuro)
    pd.testing.assert_frame_equal(X, ch.atributos(W2, seg2, corte))
    assert set(X.index) == set(W.index[ch.ativos(W, corte)])
    assert (X["meses_sem_amostra"] <= ch.ParametrosChurn().meses_ativo).all()
    assert X[ch.NUMERICOS].notna().all().all()


def test_segmento_normalizado():
    s = pd.Series(["Mid-stream", "Mid Stream", "Cementand Aggregates", "Cement and Aggregates", "-", "--", None,
                   "Consumer products."])
    n = ch.normalizar_segmento(s)
    assert n[0] == n[1] and n[2] == n[3] and n[4] == n[5] == n[6] == "sem" and n[7] == "consumerproducts"


# ------------------------------------------------------------ métricas
def test_metricas_basicas():
    y = np.array([0, 0, 1, 1])
    assert ch.auc(y, np.array([0.1, 0.2, 0.8, 0.9])) == 1.0
    assert ch.auc(y, np.array([0.9, 0.8, 0.2, 0.1])) == 0.0
    assert ch.auc(y, np.array([0.5, 0.5, 0.5, 0.5])) == 0.5
    assert np.isnan(ch.auc(np.array([0, 0]), np.array([0.1, 0.2])))
    assert ch.brier(y, np.array([0.0, 0.0, 1.0, 1.0])) == 0.0
    pr = ch.top_k(y, np.array([0.1, 0.9, 0.8, 0.2]), 2)
    assert pr == {"precisao": 0.5, "recall": 0.5}
    m = ch.prf(y, np.array([0.1, 0.6, 0.7, 0.4]), 0.5)
    assert m["precisao"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5 and m["previstos"] == 2
    assert np.isnan(ch.prf(y, np.zeros(4), 0.5)["precisao"])
    cc = ch.curva_calibracao(y, np.array([0.05, 0.15, 0.85, 0.95]), bins=10)
    assert cc["n"].sum() == 4 and cc.loc[cc["taxa_observada"] == 1, "prob_media"].min() >= 0.8


def test_limiar_f1_do_treino():
    y = np.array([0, 0, 0, 1, 1])
    p = np.array([0.1, 0.2, 0.3, 0.6, 0.7])
    assert 0.3 < ch.limiar_f1(y, p) <= 0.6


# ------------------------------------------------------------ modelos
@pytest.mark.parametrize("modelo", ["logistica", "lightgbm"])
def test_treinar_e_prever(mensal, modelo):
    if modelo == "lightgbm":
        pytest.importorskip("lightgbm")
    corte = pd.Timestamp("2025-06-01")
    out = ch.prever(mensal, corte, modelo=modelo)
    assert list(out.columns[:3]) == ["cliente_id", "prob_churn_3m", "fatores_churn"]
    W, _ = ch.matriz(mensal[mensal["periodo"] < corte])
    assert set(out["cliente_id"]) == set(W.index[ch.ativos(W, corte)])
    assert out["prob_churn_3m"].between(0, 1).all()
    assert (out["fatores_churn"].str.count("; ") <= 2).all() and out["fatores_churn"].str.len().gt(0).all()
    assert (out["modelo"] == modelo).all()
    assert (pd.to_datetime(out["ultimo_corte_treino"]) <= corte - pd.DateOffset(months=3)).all()


def test_sem_lightgbm_cai_na_logistica(mensal, monkeypatch):
    real = builtins.__import__

    def falso(nome, *a, **k):
        if nome.startswith("lightgbm"):
            raise ImportError("sem lightgbm")
        return real(nome, *a, **k)

    monkeypatch.setattr(builtins, "__import__", falso)
    out = ch.prever(mensal, pd.Timestamp("2025-06-01"), modelo="lightgbm")
    assert (out["modelo"] == "logistica").all() and len(out)


def test_historico_curto_devolve_vazio():
    m = sintetico(30).query("periodo < '2021-08-01'")
    out = ch.prever(m, pd.Timestamp("2021-08-01"))
    assert out.empty and list(out.columns[:3]) == ["cliente_id", "prob_churn_3m", "fatores_churn"]


# ------------------------------------------------------------ backtest
@pytest.fixture(scope="module")
def bt(mensal):
    cortes = pd.date_range("2024-06-01", periods=4, freq="MS")
    return ch.backtest(mensal, cortes, modelos=("logistica", "regra"))


def test_backtest_metricas_por_corte(bt):
    met, cal = bt
    assert set(met["modelo"]) == {"logistica", "regra"} and met["corte"].nunique() == 4
    lg = met[met["modelo"] == "logistica"]
    assert (lg["ultimo_corte_treino"] <= lg["corte"] - pd.DateOffset(months=3)).all()
    assert (lg["taxa_base"] == lg["positivos"] / lg["n"]).all()
    assert lg["auc"].mean() > 0.7
    for c in ("brier", "precisao_top50", "recall_top50", "precisao_limiar", "recall_limiar", "f1_limiar",
              "limiar_treino", "f1_limiar_treino"):
        assert lg[c].notna().all(), c
    assert (lg["limiar"] == ch.ParametrosChurn().limiar).all()
    assert met.loc[met["modelo"] == "regra", "brier"].isna().all()
    assert set(cal["modelo"]) == {"logistica"} and cal["n"].sum() == lg["n"].sum()


def test_limiar_nao_olha_o_corte_avaliado(mensal, bt):
    """Mudar o futuro do corte avaliado muda o rótulo e as métricas, nunca o limiar nem as probabilidades."""
    corte = pd.Timestamp("2024-09-01")
    m2 = mensal.copy()
    m2.loc[m2["periodo"] >= corte, "valor"] = 0.0
    met2, _ = ch.backtest(m2, [corte], modelos=("logistica",))
    met1 = bt[0][(bt[0]["corte"] == corte) & (bt[0]["modelo"] == "logistica")]
    assert met2["limiar_treino"].iat[0] == pytest.approx(met1["limiar_treino"].iat[0])
    assert met2["taxa_base"].iat[0] == 1.0


# ------------------------------------------------------------ resumo por cliente
def test_resumo_cliente_recebe_probabilidade_e_fatores(mensal):
    corte = pd.Timestamp("2025-06-01")
    pr = ch.prever(mensal, corte, modelo="logistica")
    hist = mensal[mensal["periodo"] < corte]
    fc = pd.DataFrame({"nivel": "cliente", "granularidade": "mes", "entidade_id": hist["cliente"],
                       "entidade_nome": hist["cliente"], "segmento": "x", "periodo": hist["periodo"],
                       "realizado": hist["valor"], "prev_p10": np.nan, "prev_p50": np.nan, "prev_p90": np.nan,
                       "versao_modelo": "t"})
    r = rc.montar({"forecast_consumo": fc}, corte, churn=pr).set_index("cliente_id")
    alvo = pr.sort_values("prob_churn_3m").iloc[-1]
    assert r.at[alvo["cliente_id"], "prob_churn_3m"] == pytest.approx(alvo["prob_churn_3m"])
    assert r.at[alvo["cliente_id"], "fatores_churn"] == alvo["fatores_churn"]
    assert r["faixa_risco_churn"].notna().sum() == len(pr)
