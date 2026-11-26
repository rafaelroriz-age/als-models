"""T74: pacote do Data Agent; cada consulta-exemplo roda no DuckDB sobre saídas sintéticas do contrato."""
import json

import pytest

from scripts import agente_pacote as ap
from src.pipeline import dev
from src.serving.consultas_agente import TABELAS, exemplos
from src.serving.contrato import CONTRATOS
from tests.test_contrato import backtest, vendas
from tests.test_dev import CORTE, DESDE, entradas


@pytest.fixture(scope="module")
def pasta(tmp_path_factory):
    p = tmp_path_factory.mktemp("saida")
    serie = dev.series_mensais(*entradas(), DESDE, CORTE)
    saidas = dev.gerar(serie, CORTE, h=12, base_min_alerta=0, n_boot=20)
    saidas["forecast_vendas"] = vendas()
    saidas["backtest_metricas"] = backtest()
    for nome, df in saidas.items():
        df.to_parquet(p / CONTRATOS[nome].arquivo, index=False)
    return p


def test_entre_20_e_30_exemplos_cobrindo_as_tabelas():
    ex = exemplos("gold")
    assert 20 <= len(ex) <= 30
    assert {e["tabela"] for e in ex} == set(TABELAS)
    assert len({e["pergunta"] for e in ex}) == len(ex)
    for e in ex:
        sql = e["sql"].upper()
        assert sql.lstrip().startswith("SELECT") and ";" not in sql
        assert " TOP " not in sql and "LIMIT" not in sql, e["pergunta"]
        assert "GOLD.ALS_FC_" in sql
        for t in ("INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "MERGE"):
            assert t not in sql.split(), e["pergunta"]


def test_toda_consulta_roda_no_duckdb(pasta):
    res = ap.validar(pasta)
    falhas = [r for r in res if not r["ok"]]
    assert not falhas, falhas
    linhas = {r["pergunta"]: r["linhas"] for r in res}
    assert linhas["Quais os 10 clientes com maior previsão de amostras nos próximos 3 meses?"] == 3
    assert linhas["Quantas amostras a ALS vai receber por mês nos próximos 12 meses?"] == 12
    assert linhas["Quanto a ALS vai faturar nos próximos meses?"] == 2


def test_pacote_gerado_com_schema(tmp_path):
    arqs = ap.gerar(tmp_path, "gold_als")
    assert set(arqs) == {"instrucoes_agente.md", "instrucoes_fontes.md", "consultas_exemplo.json", "glossario.md",
                         "roteiro_caio.md"}
    ex = json.loads(arqs["consultas_exemplo.json"].read_text(encoding="utf-8"))
    assert all("gold_als.als_fc_" in e["sql"] for e in ex)
    fontes = arqs["instrucoes_fontes.md"].read_text(encoding="utf-8")
    for nome in TABELAS:
        assert f"gold_als.als_fc_{nome}" in fontes
        for c in CONTRATOS[nome].nomes():
            assert f"`{c}`" in fontes, f"{nome}.{c}"
    instr = arqs["instrucoes_agente.md"].read_text(encoding="utf-8")
    assert "als_fc_resumo_cliente" in instr and "TAT" in instr and len(instr) < 15_000
    assert "Risco de churn" in arqs["glossario.md"].read_text(encoding="utf-8")


def test_padrao_usa_o_schema_ds_forecast(tmp_path):
    arqs = ap.gerar(tmp_path)
    assert "ds_forecast.als_fc_resumo_cliente" in arqs["consultas_exemplo.json"].read_text(encoding="utf-8")
