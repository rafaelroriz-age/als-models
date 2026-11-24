"""T79: função prever_cenario (validação, cálculo) e o empacotamento mlflow.pyfunc."""
import numpy as np
import pandas as pd
import pytest

from src.pipeline import dev
from src.serving import funcao_cenario as fcn
from tests.test_dev import CORTE, DESDE, entradas


@pytest.fixture(scope="module")
def fc():
    serie = dev.series_mensais(*entradas(), DESDE, CORTE)
    return dev.gerar(serie, CORTE, h=12, base_min_alerta=0, n_boot=20, churn_modelo=None)["forecast_consumo"]


def test_cliente_por_nome_segmento_e_total(fc):
    r = fcn.prever_cenario(fc, "mineradora alfa", 3, 0.15)
    fut = fc[(fc["entidade_id"] == "11111111") & (fc["periodo"] >= CORTE)].sort_values("periodo").head(3)
    assert r["nivel"] == "cliente" and r["consumo_base_p50"] == pytest.approx(fut["prev_p50"].sum())
    assert r["consumo_cenario_p50"] == pytest.approx(1.15 * r["consumo_base_p50"])
    assert set(r) == set(fcn.SAIDA) and "+15%" in r["explicacao"] and r["delta_faturamento"] is None
    s = fcn.prever_cenario(fc, "Transporte", 12, -0.3, "coletas", receita_por_amostra=200.0)
    assert s["nivel"] == "segmento" and s["delta_faturamento"] == pytest.approx(s["delta_amostras"] * 200)
    t = fcn.prever_cenario(fc, "total", 6, 0.0)
    seg = fc[(fc["nivel"] == "segmento") & (fc["periodo"] >= CORTE) & (fc["periodo"] < CORTE + pd.DateOffset(months=6))]
    assert t["consumo_base_p50"] == pytest.approx(seg["prev_p50"].sum()) and t["delta_amostras"] == 0


@pytest.mark.parametrize("args,msg", [
    (("", 3, 0.1), "entidade vazia"), (("total", 0, 0.1), "fora de 1 a 12"), (("total", 13, 0.1), "fora de 1 a 12"),
    (("total", 2.5, 0.1), "horizonte inválido"), (("total", 3, 2.0), "fora de -50%"),
    (("total", 3, "x"), "variação inválida"), (("nao existe", 3, 0.1), "não encontrado")])
def test_entrada_invalida(fc, args, msg):
    with pytest.raises(fcn.EntradaInvalida, match=msg):
        fcn.prever_cenario(fc, *args)
    with pytest.raises(fcn.EntradaInvalida, match="frota ou coletas"):
        fcn.prever_cenario(fc, "total", 3, 0.1, "preço")


def test_pyfunc_salva_carrega_e_preve(fc, tmp_path):
    mlflow = pytest.importorskip("mlflow")
    arq = tmp_path / "forecast.parquet"
    fc.to_parquet(arq, index=False)
    destino = tmp_path / "modelo"
    mlflow.pyfunc.save_model(str(destino), python_model=fcn.modelo_pyfunc()(), artifacts={"forecast": str(arq)})
    m = mlflow.pyfunc.load_model(str(destino))
    out = m.predict(pd.DataFrame({"entidade": ["total", "ninguém"], "horizonte": [3, 3], "variacao": [0.1, 0.1],
                                  "tipo": ["frota", "frota"]}))
    assert list(out.columns) == [*fcn.SAIDA, "erro"]
    assert np.isclose(out.loc[0, "consumo_cenario_p50"], 1.1 * out.loc[0, "consumo_base_p50"])
    assert out.loc[0, "erro"] is None and "não encontrado" in out.loc[1, "erro"]
