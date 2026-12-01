"""T123: a auditoria SHAP/LIME do M4 roda em dado sintético e confirma que os fatores da produção são o SHAP."""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")
pytest.importorskip("shap")
pytest.importorskip("lime")

from src.models import churn as ch  # noqa: E402
from tests.test_churn import sintetico  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("aux", RAIZ / "scripts/auditoria_xai_churn.py")
ax = importlib.util.module_from_spec(spec)
sys.modules["aux"] = ax
spec.loader.exec_module(ax)


@pytest.fixture(scope="module")
def ajuste():
    m = sintetico()
    W, seg = ch.matriz(m)
    corte = pd.Timestamp("2025-06-01")
    return ch.treinar(W, seg, corte, modelo="lightgbm"), ch.atributos(W, seg, corte), W, seg, corte


def test_fatores_da_producao_sao_o_shap(ajuste):
    aj, X, *_ = ajuste
    sv, base = ax.shap_tree(aj, X)
    assert np.abs(aj.contribuicoes(X).to_numpy() - sv).max() < 1e-6
    assert np.abs(sv.sum(1) + base - ch._logit(aj.bruto(X))).max() < 1e-6
    assert aj.platt[0] > 0                       # calibração não inverte a ordem dos fatores


def test_direcao_da_recencia(ajuste):
    aj, X, *_ = ajuste
    sv, _ = ax.shap_tree(aj, X)
    d = ax.direcao(X, sv).set_index("atributo")
    assert d.loc["meses_sem_amostra", "spearman_valor_shap"] > 0


def test_lime_concorda_nos_extremos(ajuste):
    aj, X, W, seg, corte = ajuste
    sv, _ = ax.shap_tree(aj, X)
    Xtr = pd.concat([ch.base_corte(W, seg, c) for c in ch.cortes_de_treino(W, corte)[:-1]])
    lc = ax.lime_casos(aj, Xtr, X, sv, n=6, amostras=300)
    assert len(lc) and {"top1_igual", "top3_comum", "lime_r2"} <= set(lc.columns)
    assert lc["sinal_top3_igual"].mean() >= 0.5
