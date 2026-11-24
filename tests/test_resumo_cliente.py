import numpy as np
import pandas as pd
import pytest

from src.pipeline import dev
from src.serving import resumo_cliente as rc
from src.serving.contrato import CONTRATOS, aprovado, validar
from tests.test_dev import CORTE, DESDE, entradas


@pytest.fixture(scope="module")
def saidas():
    amostras, clientes, accounts = entradas()
    lab = amostras.assign(laboratorio=np.where(amostras["cliente_id"] == 2, 7, 3))
    serie = dev.series_mensais(lab, clientes, accounts, DESDE, CORTE)
    mix = dev.mix_laboratorio(lab, clientes, accounts, CORTE)
    return dev.gerar(serie, CORTE, h=12, base_min_alerta=0, confirmar_alerta=1, n_boot=20, mix_lab=mix)


def test_uma_linha_por_cliente_e_passa_no_g4(saidas):
    r = saidas["resumo_cliente"]
    fc = saidas["forecast_consumo"]
    assert list(r.columns) == CONTRATOS["resumo_cliente"].nomes()
    assert set(r["cliente_id"]) == set(fc.loc[fc["nivel"] == "cliente", "entidade_id"])
    assert r["cliente_id"].is_unique and (r["data_corte"] == CORTE).all()
    res = validar("resumo_cliente", r)
    assert aprovado(res), [x for x in res if not x["ok"]]


def test_somas_batem_com_o_forecast(saidas):
    r = saidas["resumo_cliente"].set_index("cliente_id")
    fc = saidas["forecast_consumo"]
    c = fc[(fc["nivel"] == "cliente") & (fc["entidade_id"] == "11111111")]
    fut = c[c["periodo"] >= CORTE].sort_values("periodo")
    assert r.at["11111111", "prev_3m_p50"] == pytest.approx(fut["prev_p50"].iloc[:3].sum())
    assert r.at["11111111", "prev_12m_p90"] == pytest.approx(fut["prev_p90"].sum())
    hist = c[(c["periodo"] < CORTE) & (c["periodo"] >= CORTE - pd.DateOffset(months=12))]
    assert r.at["11111111", "realizado_12m"] == pytest.approx(hist["realizado"].sum())
    pa = saidas["pct_achieved"].set_index("entidade_id")
    assert r.at["11111111", "potencial_12m"] == pytest.approx(pa.at["11111111", "potencial_12m"])
    assert r.at["11111111", "pct_achieved"] == pytest.approx(pa.at["11111111", "pct_achieved"])


def test_cliente_novo_sem_comparacao_anual(saidas):
    r = saidas["resumo_cliente"].set_index("cliente_id")
    assert np.isnan(r.at["s360:3", "realizado_12m_anterior"]) and np.isnan(r.at["s360:3", "variacao_12m"])
    assert np.isnan(r.at["s360:3", "variacao_prev_3m"])
    assert "nan" not in r.at["s360:3", "explicacao"] and "sobre os 12 meses anteriores" not in r.at["s360:3", "explicacao"]


def test_classe_alerta_laboratorio_e_acao(saidas):
    r = saidas["resumo_cliente"].set_index("cliente_id")
    assert r.at["22222222", "classe"] == "recorrente" and r.at["s360:3", "classe"] in ("novo", "recorrente",
                                                                                         "nao_recorrente_ativo")
    assert r.at["11111111", "alerta_tipo"] == "queda" and r.at["11111111", "acao_sugerida"] == rc.ACOES["queda"]
    assert "caiu" in r.at["11111111", "explicacao"]
    assert r.at["22222222", "laboratorio_principal"] == "7" and r.at["22222222", "pct_laboratorio_principal"] == 1.0
    assert r["prob_churn_3m"].isna().all() and r["frascos_dias_ate_acabar"].isna().all()


def test_acao_por_prioridade():
    base = {"alerta_tipo": None, "faixa_risco_churn": None, "pct_achieved": 0.9, "variacao_prev_3m": 0.0}
    assert rc.acao({**base, "alerta_tipo": "sem_envio", "faixa_risco_churn": "alto"}) == rc.ACOES["sem_envio"]
    assert rc.acao({**base, "faixa_risco_churn": "alto", "pct_achieved": 0.1}) == rc.ACOES["churn"]
    assert rc.acao({**base, "classe": "churn", "faixa_risco_churn": "alto"}) == rc.ACOES["parado"]
    assert rc.acao({**base, "pct_achieved": 0.3, "variacao_prev_3m": -0.5}) == rc.ACOES["potencial"]
    assert rc.acao({**base, "variacao_prev_3m": -0.3}) == rc.ACOES["previsao"]
    assert rc.acao({**base, "pct_achieved": np.nan}) == rc.ACOES["manter"]


def test_churn_e_frascos_entram_quando_existem(saidas):
    ids = saidas["resumo_cliente"]["cliente_id"].tolist()
    churn = pd.DataFrame({"cliente_id": ids, "prob_churn_3m": [0.7, 0.1, 0.3],
                          "fatores_churn": ["queda recente; poucos meses; recência"] * 3})
    fr = pd.DataFrame({"cliente_id": ids[:1], "frascos_saldo_estimado": [120.0], "frascos_dias_ate_acabar": [45.0]})
    r = rc.montar(saidas, CORTE, churn=churn, frascos=fr).set_index("cliente_id")
    assert list(r.loc[ids, "faixa_risco_churn"]) == ["alto", "baixo", "medio"]
    assert "Risco de parar de mandar amostra em 3 meses: 70% (alto)" in r.at[ids[0], "explicacao"]
    assert r.at[ids[0], "frascos_dias_ate_acabar"] == 45.0 and np.isnan(r.at[ids[1], "frascos_saldo_estimado"])
    assert aprovado(validar("resumo_cliente", r.reset_index()[CONTRATOS["resumo_cliente"].nomes()]))


def test_g4_pega_probabilidade_fora_e_frase_vazia(saidas):
    r = saidas["resumo_cliente"].copy()
    r.loc[0, "prob_churn_3m"] = 1.4
    r.loc[1, "explicacao"] = "Previsão de nan amostras."
    falhas = {x["checagem"] for x in validar("resumo_cliente", r) if not x["ok"]}
    assert {"probabilidade_entre_0_e_1", "faixa_com_probabilidade", "explicacao_sem_vazio"} <= falhas


def test_sem_cliente_devolve_vazio_no_contrato(saidas):
    fc = saidas["forecast_consumo"]
    r = rc.montar({"forecast_consumo": fc[fc["nivel"] == "segmento"]}, CORTE)
    assert r.empty and list(r.columns) == CONTRATOS["resumo_cliente"].nomes()
