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


# ---------------------------------------------------------------- T113: inativos fora da lista e prioridade
def test_acao_inativo_sem_amostra_em_12_meses():
    base = {"alerta_tipo": None, "faixa_risco_churn": None, "pct_achieved": 0.0, "variacao_prev_3m": 0.0}
    assert rc.acao({**base, "classe": "churn", "realizado_12m": 0.0}) == rc.ACOES["inativo"]
    assert rc.acao({**base, "classe": "churn", "realizado_12m": 4.0}) == rc.ACOES["parado"]
    assert rc.acao({**base, "realizado_12m": np.nan}) == rc.ACOES["inativo"]


def _linhas(**cols):
    n = len(cols["acao_sugerida"])
    base = {"cliente_id": [f"c{i}" for i in range(n)], "alerta_tipo": [None] * n, "prob_churn_3m": [np.nan] * n,
            "potencial_12m": [np.nan] * n, "prev_3m_p50": [np.nan] * n, "realizado_3m_ano_anterior": [np.nan] * n}
    return pd.DataFrame({**base, **cols})


def test_amostras_em_jogo_por_acao():
    A = rc.ACOES
    df = _linhas(acao_sugerida=[A["queda"], A["parado"], A["churn"], A["potencial"], A["previsao"], A["manter"],
                                A["inativo"], A["sem_envio"]],
                 realizado_12m=[300.0, 12.0, 100.0, 40.0, 50.0, 80.0, 0.0, 60.0],
                 prob_churn_3m=[np.nan, np.nan, 0.6, np.nan, np.nan, np.nan, np.nan, np.nan],
                 potencial_12m=[np.nan, np.nan, np.nan, 200.0, np.nan, np.nan, np.nan, np.nan],
                 prev_3m_p50=[np.nan, np.nan, np.nan, np.nan, 10.0, np.nan, np.nan, np.nan],
                 realizado_3m_ano_anterior=[np.nan, np.nan, np.nan, np.nan, 16.0, np.nan, np.nan, np.nan],
                 alerta_tipo=["queda"] + [None] * 6 + ["sem_envio"])
    p = rc.priorizar(df)
    assert list(p["amostras_em_jogo"]) == pytest.approx([300, 12, 60, 160, 24, 0, 0, 60])
    assert p.loc[5, "prioridade"] == "manter" and p.loc[6, "prioridade"] == "inativo"
    assert pd.isna(p.loc[5, "ordem_prioridade"]) and pd.isna(p.loc[6, "ordem_prioridade"])


def test_prioridade_pareto_e_alerta_sempre_alta():
    A = rc.ACOES
    # 10 clientes de potencial: em jogo 500, 300, 100, 50, 20, 10, 10, 5, 3, 1 (+ 1 do alerta = 1000)
    jogo = [500.0, 300.0, 100.0, 50.0, 20.0, 10.0, 10.0, 5.0, 3.0, 1.0]
    df = _linhas(acao_sugerida=[A["potencial"]] * 10 + [A["sem_envio"]], realizado_12m=[1.0] * 10 + [1.0],
                 potencial_12m=[j + 1 for j in jogo] + [np.nan], alerta_tipo=[None] * 10 + ["sem_envio"])
    p = rc.priorizar(df)
    # alta: os que entram antes de acumular 80% do em jogo (500 → 50%, 300 → 80%: até o 2º);
    # média: antes de 95% (100 → 90%, 50 → 95%: 3º e 4º); o alerta do mês é sempre alta (mesmo com 1 amostra em jogo)
    assert list(p["prioridade"]) == ["alta", "alta", "media", "media"] + ["baixa"] * 6 + ["alta"]
    assert list(p["ordem_prioridade"]) == [1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 3]


def test_prioridade_sai_no_resumo_e_no_contrato(saidas):
    r = saidas["resumo_cliente"]
    assert set(r["prioridade"]) <= set(rc.PRIORIDADES)
    com = r[r["prioridade"].isin(["alta", "media", "baixa"])]
    assert sorted(com["ordem_prioridade"].astype(int)) == list(range(1, len(com) + 1))
    assert (r["amostras_em_jogo"] >= 0).all()
    ruim = r.copy()
    ruim.loc[0, "realizado_12m"], ruim.loc[0, "prioridade"] = 0.0, "alta"
    falhas = {x["checagem"] for x in validar("resumo_cliente", ruim) if not x["ok"]}
    assert "inativo_sem_amostra_12m" in falhas


def test_alerta_usa_o_mes_do_alerta(saidas):
    """T106: o alerta pode ser de corte − 2 (último mês maduro); o resumo leva o mês do alerta, não o corte − 1."""
    mes = CORTE - pd.DateOffset(months=2)
    al = pd.DataFrame({"tipo": ["queda", "queda"], "nivel": ["cliente", "cliente"],
                       "entidade_id": ["11111111", "11111111"], "cliente_id": ["11111111", "11111111"],
                       "segmento": ["x", "x"], "periodo": [mes, mes - pd.DateOffset(months=1)],
                       "valor_atual": [5.0, 3.0], "valor_base": [40.0, 40.0], "variacao_pct": [0.875, 0.925],
                       "detalhe": ["", ""]})
    r = rc.montar({**saidas, "alertas": al}, CORTE).set_index("cliente_id")
    assert r.at["11111111", "alerta_mes"] == mes and r.at["11111111", "alerta_variacao_pct"] == pytest.approx(0.875)
    assert r.at["11111111", "ultimo_mes"] == CORTE - pd.DateOffset(months=1)
    assert "Em ago/26 caiu 88%" in r.at["11111111", "explicacao"]
    assert pd.isna(r.at["22222222", "alerta_mes"])
    assert aprovado(validar("resumo_cliente", r.reset_index()[CONTRATOS["resumo_cliente"].nomes()]))
