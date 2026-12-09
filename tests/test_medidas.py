"""D40 (T98/T99): camada de medidas nos notebooks, no lugar das medidas DAX dos semânticos."""
import numpy as np
import pandas as pd
import pytest

from src.serving import medidas, totais_relatorio
from src.serving.contrato import aprovado, validar
from src.serving.semantico import gerar
from tests.test_relatorio_executivo import tabelas as tab_consumo  # noqa: F401  (fixture)
from tests.test_vendas import CORTE as CORTE_V, dados  # noqa: F401  (fixture)

C = pd.Timestamp("2026-11-01")


@pytest.fixture
def tab_vendas(dados):  # noqa: F811
    from src.pipeline import vendas
    r = vendas.montar(**dados, corte=CORTE_V, h_forecast=12)
    t = vendas.saidas_contrato(r, CORTE_V)
    t["backtest_vendas_metricas"] = r["backtest_vendas_metricas"]
    return t


def test_catalogo_igual_ao_do_semantico():
    """Mesmos nomes, pastas e formatos das 70 medidas DAX (o semântico fica congelado; os nomes não mudam)."""
    dax = [(m.nome, m.pasta, m.formato) for m in gerar.MEDIDAS]
    py = [(m.nome, m.pasta, m.formato) for m in medidas.CATALOGO if m.nome not in medidas.SO_PYTHON]
    assert py == dax
    ocultas = {m.nome for m in gerar.MEDIDAS if m.oculta}
    assert ocultas <= {m.nome for m in medidas.CATALOGO if not m.materializada}


def test_regras_do_dax_a_mao():
    fc = pd.DataFrame({
        "nivel": ["segmento"] * 4 + ["cliente"], "entidade_id": ["A", "A", "B", "B", "x"],
        "segmento": ["A", "A", "B", "B", "A"], "granularidade": "mes",
        "periodo": [C - pd.DateOffset(months=1), C, C - pd.DateOffset(months=1), C, C],
        "realizado": [10.0, np.nan, 5.0, np.nan, 99.0], "prev_p10": [np.nan, 8.0, np.nan, 3.0, 1.0],
        "prev_p50": [np.nan, 12.0, np.nan, 4.0, 99.0], "prev_p90": [np.nan, 15.0, np.nan, 6.0, 99.0],
        "potencial": [20.0, 20.0, 10.0, 10.0, 99.0], "potencial_p10": np.nan, "potencial_p90": np.nan,
        "data_corte": C})
    antigo = fc.assign(data_corte=C - pd.DateOffset(months=1), realizado=1000.0)
    pa = pd.DataFrame({"nivel": "segmento", "segmento": ["A", "B", "C"], "realizado_12m": [50.0, 30.0, 7.0],
                       "potencial_12m": [100.0, 100.0, 0.0], "data_corte": C})
    al = pd.DataFrame({"tipo": ["queda", "queda", "churn"], "entidade_id": ["c1", "c2", "e1"], "segmento": "A",
                       "variacao_pct": [-0.3, -0.5, np.nan]})
    bt = pd.DataFrame({"kpi": ["consumo_real", "consumo_real", "faturamento"], "n": [10, 30, 5],
                       "wape": [0.1, 0.3, 0.9], "bias_pct": [0.0, 0.1, 0.0], "cobertura": [0.8, 0.9, 0.1],
                       "data_corte": C})
    m = medidas.consumo({"forecast_consumo": pd.concat([antigo, fc]), "pct_achieved": pa, "alertas": al,
                         "backtest_metricas": bt})
    v = lambda *a, **k: medidas.valor(m, *a, **k)  # noqa: E731
    assert v("Consumo realizado") == 15.0                      # só segmento, só a última rodada
    assert v("Consumo previsto p50") == 16.0 and v("Consumo Real") == 31.0
    assert np.isnan(v("Consumo previsto p10"))                 # quantil no total: vazio
    assert v("Consumo previsto p10", "segmento", "A", periodo=C) == 8.0
    assert v("Amplitude do intervalo", "segmento", "A", periodo=C) == 7.0
    assert v("Gap para o potencial") == 60.0 - 31.0
    assert v("% Achieved") == pytest.approx(80 / 200)          # só potencial > 0, razão das somas
    assert v("Alertas de queda") == 2 and v("Queda média") == pytest.approx(-0.4) and v("Equipamentos em churn") == 1
    assert v("WAPE (backtest)") == pytest.approx((0.1 * 10 + 0.3 * 30) / 40)   # ponderado, só KPIs de consumo
    assert v("Cobertura declarada") == 0.8
    assert (pd.to_datetime(m["data_corte"]) == C).all()
    assert aprovado(validar("medidas_consumo", m))


def test_consumo_vendas_e_diario_passam_no_g4_e_batem_com_os_totais(tab_consumo, tab_vendas, tmp_path):  # noqa: F811
    mc = medidas.consumo(tab_consumo)
    mv = medidas.vendas(tab_vendas)
    md = medidas.diario(tab_consumo["acompanhamento_diario"])
    rel = medidas.gravar({"medidas_consumo": mc, "medidas_vendas": mv, "medidas_diario": md}, tmp_path)
    assert rel["reprovadas"] == [], rel["falhas_g4"][:3]
    assert {g["saida"] for g in rel["gravadas"]} == {"medidas_consumo", "medidas_vendas", "medidas_diario"}
    # a mesma regra dos totais dos relatórios (T96): previsão p50 dos 3 meses a partir do corte, nível segmento
    tot = totais_relatorio.consumo(tab_consumo["forecast_consumo"], tab_consumo["acompanhamento_diario"])
    corte = pd.Timestamp(tot["data_corte"])
    p3 = sum(medidas.valor(mc, "Consumo previsto p50", periodo=corte + pd.DateOffset(months=i)) for i in range(3))
    assert p3 == pytest.approx(tot["prev_3m_p50"], abs=0.01)
    assert medidas.valor(md, "Realizado no mês") == pytest.approx(tot["realizado_mes"], abs=0.01)
    tv = totais_relatorio.vendas(tab_vendas["forecast_vendas"])
    assert medidas.valor(mv, "Faturamento previsto 3 meses") == pytest.approx(tv["fat_3m_p50"], abs=0.01)
    assert set(mv["recorte"]) >= {"total", "segmento"} and set(mc["recorte"]) >= {"total", "segmento"}


def test_vazio_nao_quebra():
    assert set(medidas.consumo({})["medida"]) == {"Cobertura declarada"}
    assert medidas.diario(pd.DataFrame()).empty
