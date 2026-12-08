"""T96/T97 (docs_fabric/29): totais de conferência nos 4 relatórios, checagem final do diário e Plotly embutido."""
import time

import pandas as pd
import pytest

from src.serving import relatorio, relatorio_executivo, relatorio_vendas, totais_relatorio, viz_als
from tests.test_relatorio_executivo import tabelas as tab_consumo  # noqa: F401  (fixture)
from tests.test_vendas import CORTE as CORTE_V, dados  # noqa: F401  (fixture)


@pytest.fixture
def tab_vendas(dados):  # noqa: F811
    from src.pipeline import vendas
    r = vendas.montar(**dados, corte=CORTE_V, h_forecast=12)
    t = vendas.saidas_contrato(r, CORTE_V)
    t.update(cobertura=r["cobertura"], backtest_vendas=r["backtest_vendas"],
             backtest_vendas_metricas=r["backtest_vendas_metricas"])
    return t


@pytest.fixture
def quatro(tab_consumo, tab_vendas, tmp_path):  # noqa: F811
    """Os 4 HTML gerados pelos mesmos caminhos do diário (executivo de consumo com o mês corrente)."""
    pasta = tmp_path / "relatorios"
    pasta.mkdir()
    (pasta / "consumo_tecnico.html").write_text(relatorio.html(tab_consumo), encoding="utf-8")
    relatorio_executivo.gerar(pasta / "consumo_executivo.html", tabelas=relatorio_executivo.de_saidas(tab_consumo))
    mc = {"data_leitura": CORTE_V + pd.Timedelta(days=9), "faturado_mes": 1500.0}
    relatorio_vendas.gerar(pasta, {**tab_vendas, "mes_corrente": mc})
    return pasta


def test_regra_dos_totais_de_consumo(tab_consumo):  # noqa: F811
    fc = tab_consumo["forecast_consumo"]
    t = totais_relatorio.consumo(fc, tab_consumo["acompanhamento_diario"])
    corte = pd.to_datetime(fc["data_corte"]).max()
    seg = fc[(fc["nivel"] == "segmento") & (fc["granularidade"] == "mes")]
    p = pd.to_datetime(seg["periodo"])
    esperado = seg.loc[(p >= corte) & (p < corte + pd.DateOffset(months=3)), "prev_p50"].sum()
    assert t["data_corte"] == f"{corte:%Y-%m-%d}" and t["prev_3m_p50"] == pytest.approx(esperado, abs=0.01)
    assert t["data_leitura"] and t["realizado_mes"] is not None
    assert totais_relatorio.ler(totais_relatorio.tag(t)) == t


def test_os_4_relatorios_conferem_entre_si_e_com_os_parquets(quatro, tab_consumo, tab_vendas, tmp_path):  # noqa: F811
    assert totais_relatorio.conferir(quatro) == []
    # esperado refeito dos parquets do contrato, pelo mesmo caminho do conferir_saida e do diário sem Gold
    tab_consumo["forecast_consumo"].to_parquet(tmp_path / "forecast_consumo.parquet")
    tab_vendas["forecast_vendas"].to_parquet(tmp_path / "forecast_vendas.parquet")
    esp = totais_relatorio.esperado_pasta(tmp_path)
    assert set(esp) == {"consumo", "vendas"}
    assert totais_relatorio.conferir(quatro, esp) == []
    mes = {"vendas": {"faturado_mes": 1500.0}}
    assert totais_relatorio.conferir(quatro, esp, mes=mes) == []


def test_checagem_acusa_divergencia_falta_e_arquivo_velho(quatro):
    esp = {"consumo": {"prev_3m_p50": 1.0}}
    assert any("prev_3m_p50" in p for p in totais_relatorio.conferir(quatro, esp))
    (quatro / "vendas_tecnico.html").unlink()
    assert any("vendas_tecnico.html: não existe" in p for p in totais_relatorio.conferir(quatro))
    assert any("não foi regravado" in p for p in totais_relatorio.conferir(quatro, desde=time.time() + 60))
    assert any("faturado_mes" in p for p in totais_relatorio.conferir(quatro, mes={"vendas": {"faturado_mes": 9.0}}))
    (quatro / "consumo_tecnico.html").write_text("<html>versão antiga</html>", encoding="utf-8")
    assert any("sem o bloco de totais" in p for p in totais_relatorio.conferir(quatro))


def test_exige_data_leitura_no_executivo(quatro):  # noqa: F811
    assert totais_relatorio.conferir(quatro, exige_leitura=True) == []
    # tira a data da leitura do bloco do executivo de vendas: a checagem tem de acusar só esse arquivo
    p = quatro / "vendas_executivo.html"
    t = totais_relatorio.ler(p.read_text(encoding="utf-8"))
    sem = {k: v for k, v in t.items() if k != "data_leitura"}
    p.write_text(p.read_text(encoding="utf-8").replace(totais_relatorio.tag(t), totais_relatorio.tag(sem)),
                 encoding="utf-8")
    probs = totais_relatorio.conferir(quatro, exige_leitura=True)
    assert "vendas_executivo.html: sem a data da leitura no bloco de totais" in probs
    # o técnico ainda traz a data: a divergência também aparece (executivo None × técnico)
    assert any("data_leitura difere" in p for p in probs) and len(probs) == 2
    # sem a exigência, a ausência não é problema, mas a divergência continua sendo
    assert not any("sem a data" in p for p in totais_relatorio.conferir(quatro))


def test_sql_do_esperado_so_le():
    from fabric_guard import violacoes   # scripts/ no sys.path pelo conftest dos testes do pacote
    for sql in (totais_relatorio.sql_consumo("ds_forecast.als_fc_forecast_consumo"),
                totais_relatorio.sql_vendas("ds_forecast.als_fc_forecast_vendas")):
        assert sql.startswith("SELECT") and not violacoes(sql)


def test_plotly_embutido_abre_sem_internet(quatro):
    js = viz_als.plotly_js()
    if js is None:
        pytest.skip("pacote plotly ausente: o relatório cai para a CDN")
    for arq in quatro.glob("*.html"):
        h = arq.read_text(encoding="utf-8")
        assert 'id="plotly-embutido"' in h and viz_als.PLOTLY_URL not in h, arq.name
        assert h.lower().count("</script") == h.lower().count("<script")       # nenhuma tag fechada antes da hora
    leve = viz_als.para_notebook((quatro / "consumo_tecnico.html").read_text(encoding="utf-8"))
    assert viz_als.PLOTLY_URL in leve and 'id="plotly-embutido"' not in leve and len(leve) < len(js)
    assert "embutido" in viz_als.origem_plotly()
