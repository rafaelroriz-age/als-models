"""T149: medição do efeito da Calculadora v9 no Potencial (dados sintéticos; sem tocar relatório, Gold ou medidas)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("medir_potencial_v9", RAIZ / "scripts" / "medir_potencial_v9.py")
m = importlib.util.module_from_spec(_spec)
sys.modules["medir_potencial_v9"] = m
_spec.loader.exec_module(m)


def _bloco(versao, setor, familia, maq, amostras, variante="sem_diesel", detalhe=""):
    return dict(versao=versao, setor=setor, familia=familia, detalhe=detalhe, variante=variante, maquinas=maq,
                amostras_ano_python=amostras)


@pytest.fixture
def blocos():
    return pd.DataFrame([
        _bloco("v8", "Agro", "COLHEITADEIRA", 3, 3), _bloco("v9", "Agro", "COLHEITADEIRA", 3, 0),
        _bloco("v8", "Agro", "TRATOR", 10, 100), _bloco("v9", "Agro", "TRATOR", 10, 60),
        _bloco("v8", "Florestal", "FELLER", 1, 10), _bloco("v9", "Florestal", "FELLER", 1, 8),
        _bloco("v8", "Agro", "TRATOR", 10, 150, variante="com_diesel"),     # com diesel fica de fora
        _bloco("v9", "Agro", "TRATOR", 10, 90, variante="com_diesel"),
        _bloco("v8", "Agro", "COTTON PICKER", 0, 0), _bloco("v9", "Agro", "COTTON PICKER", 0, 0),  # sem máquina
    ])


def test_taxas_por_familia_sem_diesel(blocos):
    t = m.taxas_calculadora(blocos).set_index("familia")
    assert set(t.index) == {"COLHEITADEIRA", "TRATOR", "FELLER"}        # com diesel e sem máquina saem
    assert t.loc["TRATOR", "taxa_v8"] == 10 and t.loc["TRATOR", "taxa_v9"] == 6
    assert t.loc["COLHEITADEIRA", "taxa_v9"] == 0
    assert t.loc["TRATOR", "var_pct"] == pytest.approx(-0.4)


def test_fatores_setor_e_total(blocos):
    f = m.fatores_setor(blocos)
    assert f["Agro"] == pytest.approx(60 / 103)
    assert f["Florestal"] == pytest.approx(0.8)
    assert m.fator_total(blocos) == pytest.approx(68 / 113)


def test_segmento_para_setor():
    assert m.setor_do_segmento("Sugar cane") == "Agro"
    assert m.setor_do_segmento("Forestry") == "Florestal"
    assert m.setor_do_segmento("Construction") == "Construção/Mineração"
    assert m.setor_do_segmento("sem_segmento") is None
    assert m.setor_do_segmento(None) is None


def test_real_passa_do_esperado(blocos):
    eq = pd.DataFrame({"setor": ["Agro"] * 4, "amostras_12m": [0, 4, 7, 12]})
    r = m.familias_vs_real(m.taxas_calculadora(blocos), eq).set_index("familia")
    # TRATOR v8 = 10 amostras, v9 = 6: só o equipamento de 12 passa da v8; os de 7 e 12 passam da v9
    assert r.loc["TRATOR", "pct_real_acima_v8"] == pytest.approx(0.25)
    assert r.loc["TRATOR", "pct_real_acima_v9"] == pytest.approx(0.5)
    assert "FELLER" not in r.index or np.isnan(r.loc["FELLER", "pct_real_acima_v9"])   # sem equipamento no setor


def test_efeito_no_potencial_por_segmento(blocos):
    cli = pd.DataFrame({"segmento": ["Sugar cane", "Sugar cane", "Forestry", "sem_segmento"],
                        "potencial": [100.0, 50.0, 10.0, 40.0], "realizado_12m": [90.0, 45.0, 9.0, 41.0]})
    e = m.efeito_potencial(cli, m.fatores_setor(blocos), m.fator_total(blocos)).set_index("segmento")
    assert e.loc["Sugar cane", "potencial_atual"] == 150
    assert e.loc["Sugar cane", "efeito_setor"] == pytest.approx(150 * (60 / 103 - 1))
    assert e.loc["Forestry", "efeito_setor"] == pytest.approx(-2.0)
    assert e.loc["sem_segmento", "efeito_setor"] == 0                      # fora da Calculadora: sem setor
    assert e.loc["sem_segmento", "efeito_uniforme"] == pytest.approx(40 * (68 / 113 - 1))
    assert e.loc["Sugar cane", "efeito_uniforme"] == pytest.approx(150 * (68 / 113 - 1))


def test_clientes_abaixo_do_realizado_cresce_com_a_queda(blocos):
    cli = pd.DataFrame({"segmento": ["Sugar cane"] * 3, "potencial": [100.0, 100.0, 100.0],
                        "realizado_12m": [50.0, 90.0, 120.0]})
    e = m.efeito_potencial(cli, m.fatores_setor(blocos), m.fator_total(blocos)).iloc[0]
    assert e["pct_clientes_real_acima_atual"] == pytest.approx(1 / 3)
    # fator Agro 0,58: potencial 58 → os de 90 e 120 passam
    assert e["pct_clientes_real_acima_v9"] == pytest.approx(2 / 3)


def test_valor_em_reais():
    assert m.reais(1000, ticket=1950, conversao=0.05) == pytest.approx(97_500)


def test_specs_reais_dao_19_5_por_cento():
    p = RAIZ / "specs" / "calculadora_familias.csv"
    b = pd.read_csv(p)
    assert m.fator_total(b) == pytest.approx(11655 / 14487, abs=1e-4)
    f = m.fatores_setor(b)
    assert f["Construção/Mineração"] == pytest.approx(10048 / 12279, abs=1e-4)
    assert f["Agro"] == pytest.approx(1520 / 2117, abs=1e-4)
    assert f["Florestal"] == pytest.approx(87 / 91, abs=1e-4)
