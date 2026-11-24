"""T78: grade de cenários pré-calculada (als_fc_cenarios)."""
import numpy as np
import pandas as pd

from src.models import cenarios
from src.pipeline import dev
from src.serving.contrato import aprovado, validar
from tests.test_dev import CORTE, DESDE, entradas


def _fc():
    serie = dev.series_mensais(*entradas(), DESDE, CORTE)
    return dev.gerar(serie, CORTE, h=12, base_min_alerta=0, n_boot=20, churn_modelo=None)


def test_grade_completa_e_no_contrato():
    s = _fc()
    c = s["cenarios"]
    assert aprovado(validar("cenarios", c))
    n_seg = s["forecast_consumo"].query("nivel == 'segmento'")["entidade_id"].nunique()
    assert len(c) == (n_seg + 1) * 3 * 2 * 4
    tot = c[(c["nivel"] == "total") & (c["horizonte_meses"] == 3) & (c["tipo_variacao"] == "frota")
            & np.isclose(c["variacao_pct"], 0.1)].iloc[0]
    fc = s["forecast_consumo"]
    base = fc[(fc["nivel"] == "segmento") & (fc["periodo"] >= CORTE)
              & (fc["periodo"] < CORTE + pd.DateOffset(months=3))]["prev_p50"].sum()
    assert tot["consumo_base_p50"] == base and np.isclose(tot["consumo_cenario_p50"], 1.1 * base)
    assert c["delta_faturamento"].isna().all() and "nan" not in " ".join(c["descricao"])


def test_faturamento_pela_taxa_do_segmento():
    fc = _fc()["forecast_consumo"]
    taxa = pd.DataFrame({"segmento": ["total", "Mineração"], "receita_por_amostra": [100.0, 300.0]})
    c = cenarios.gerar(fc, CORTE, taxa)
    m = c[c["segmento"] == "Mineração"]
    assert np.allclose(m["delta_faturamento"], m["delta_amostras"] * 300)
    t = c[c["segmento"] == "Transporte"]
    assert np.allclose(t["delta_faturamento"], t["delta_amostras"] * 100)   # sem taxa própria usa a do total
    assert "faturamento muda cerca de R$" in m["descricao"].iat[0]


def test_g4_pega_cenario_incoerente():
    c = _fc()["cenarios"].copy()
    c.loc[0, "consumo_cenario_p50"] += 5
    assert "cenario_igual_base_vezes_variacao" in {r["checagem"] for r in validar("cenarios", c) if not r["ok"]}
