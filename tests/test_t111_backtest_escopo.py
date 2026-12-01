"""T111 (D44): o backtest de vendas compara a regra do Forecast 27 com o realizado de quem estava no escopo na origem
(recorrente + não recorrente ativo); novos e reativados (D3, fora da previsão) saem à parte como `pct_fora_escopo`."""
import numpy as np
import pandas as pd
import pytest

from src.pipeline import forecast_vendas as fv
from src.serving.contrato import aprovado, validar

CORTE = pd.Timestamp("2026-12-01")


def _serie(novo: bool = True, inicio: str = "2026-11-01") -> pd.DataFrame:
    meses = pd.date_range("2024-01-01", "2026-11-01", freq="MS")
    partes = [pd.DataFrame({"cliente": "R", "periodo": meses, "valor": 1000.0})]      # recorrente estável
    if novo:   # cliente novo a partir de `inicio`: fora do escopo de toda origem anterior, a regra zera (D3)
        partes.append(pd.DataFrame({"cliente": "NOVO", "periodo": meses[meses >= inicio], "valor": 500.0}))
    return pd.concat(partes, ignore_index=True)


def test_backtest_compara_com_o_realizado_em_escopo():
    bt = fv.backtest(_serie(), CORTE, 3)
    assert len(bt) and {"realizado", "realizado_total", "pct_fora_escopo"} <= set(bt.columns)
    # o realizado do backtest é o do escopo: o recorrente R, que a regra acerta
    assert np.allclose(bt["realizado"], 1000.0) and np.allclose(bt["previsto"], 1000.0)
    com_novo = bt[bt["periodo"] == "2026-11-01"]
    assert len(com_novo) == 3 and np.allclose(com_novo["realizado_total"], 1500.0)
    assert np.allclose(com_novo["pct_fora_escopo"], 500 / 1500)
    assert np.allclose(bt.loc[bt["periodo"] < "2026-11-01", "pct_fora_escopo"], 0.0)


def test_quem_ja_estava_no_escopo_na_origem_conta_no_realizado():
    """Quem já é não recorrente ativo na origem entra no realizado (e na previsão); fora só o que era novo nela."""
    bt = fv.backtest(_serie(inicio="2026-06-01"), CORTE, 3)
    tardio = bt[bt["origem"] >= "2026-10-01"]              # NOVO com 4+ meses: já não recorrente ativo
    assert len(tardio) and np.allclose(tardio["realizado"], 1500.0) and np.allclose(tardio["pct_fora_escopo"], 0.0)
    cedo = bt[(bt["origem"] <= "2026-05-01") & (bt["periodo"] >= "2026-06-01")]
    assert len(cedo) and np.allclose(cedo["realizado"], 1000.0) and np.allclose(cedo["realizado_total"], 1500.0)


def test_faixa_e_vies_vem_do_erro_no_escopo():
    bt = fv.backtest(_serie(), CORTE, 3)
    mult = fv.faixa(bt)
    assert mult == pytest.approx((1.0, 1.0))      # sem erro no escopo, a faixa não abre por causa do novo
    btm = fv.metricas_backtest(bt, mult, CORTE, "v")
    assert aprovado(validar("backtest_metricas", btm))    # contrato inalterado
    assert np.allclose(btm["bias_pct"], 0.0)


def test_fora_escopo_por_horizonte():
    bt = fv.backtest(_serie(), CORTE, 3)
    fe = fv.fora_escopo_por_horizonte(bt)
    assert list(fe.columns) == fv.COLS_FORA_ESCOPO
    assert sorted(fe["horizonte"]) == [1, 2, 3]
    for r in fe.itertuples(index=False):
        g = bt[bt["h"] == r.horizonte]
        assert r.n == len(g)
        assert r.pct_fora_escopo == pytest.approx(1 - g["realizado"].sum() / g["realizado_total"].sum())
        assert r.bias_total_pct == pytest.approx((g["previsto"].sum() - g["realizado_total"].sum())
                                                 / g["realizado_total"].sum())
        assert r.pct_fora_escopo > 0 and r.bias_total_pct < 0


def test_sem_novos_nada_fora_do_escopo_e_vazio_seguro():
    bt = fv.backtest(_serie(novo=False), CORTE, 3)
    assert np.allclose(bt["realizado"], bt["realizado_total"]) and np.allclose(bt["pct_fora_escopo"], 0.0)
    vazio = fv.fora_escopo_por_horizonte(pd.DataFrame(columns=fv.COLS_BACKTEST))
    assert list(vazio.columns) == fv.COLS_FORA_ESCOPO and vazio.empty
    sem = fv.backtest(_serie().iloc[:0], CORTE, 3)
    assert list(sem.columns) == fv.COLS_BACKTEST and sem.empty
