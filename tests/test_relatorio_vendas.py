"""T86 (leitor) e T89 (R3 e R4): relatórios de vendas a partir das tabelas do contrato."""
import json

import pandas as pd
import pytest

from src.pipeline import vendas
from src.serving import leitor_gold, relatorio_vendas
from tests.test_vendas import CORTE, dados  # noqa: F401  (fixture)


@pytest.fixture
def tabelas(dados):  # noqa: F811
    r = vendas.montar(**dados, corte=CORTE, h_forecast=12)
    t = vendas.saidas_contrato(r, CORTE)
    t.update(cobertura=r["cobertura"], backtest_vendas=r["backtest_vendas"],
             backtest_vendas_metricas=r["backtest_vendas_metricas"])
    ids = sorted(set(t["forecast_vendas"].query("nivel == 'cliente'")["entidade_id"]))
    t["resumo_cliente"] = pd.DataFrame({"cliente_id": ids, "pais": ["Brasil", "Chile"][: len(ids)]})
    return t


def test_executivo_tem_previsao_recortes_e_e_estavel(tabelas):
    h1 = relatorio_vendas.html_executivo(tabelas, fonte="parquet")
    assert h1 == relatorio_vendas.html_executivo(tabelas, fonte="parquet")
    assert "Faturamento previsto · 3 meses" in h1 and "filter-grid" in h1 and "g-prev" in h1
    assert all(i in h1 for i in ("tab-seg", "tab-pais", "tab-lab")) and "Chile" in h1
    assert "CLIENTE SECRETO" not in h1                     # só agregados
    t = {**tabelas, "mes_corrente": {"data_leitura": CORTE + pd.Timedelta(days=9), "faturado_mes": 1500.0}}
    assert "Mês corrente (até 10/" in relatorio_vendas.html_executivo(t)


def test_executivo_filtra_por_segmento_pais_e_laboratorio(tabelas):
    rc = tabelas["resumo_cliente"]
    rc = rc.assign(laboratorio_principal="1", laboratorio_principal_nome=["Lab Santiago", None][: len(rc)])
    p = relatorio_vendas._payload({**tabelas, "resumo_cliente": rc})
    assert {"pais", "lab"} <= {f["key"] for f in p["filtros"]}
    assert "Lab Santiago" in p["dims"]["lab"] and "Chile" in p["dims"]["pais"]
    fv = tabelas["forecast_vendas"]
    soma_cli = fv.loc[fv["nivel"] == "cliente", "faturamento_p50"].sum()
    assert sum(sum(c["p50"]) for c in p["cubo"]) == pytest.approx(soma_cli, abs=1)   # o cubo não perde nem duplica
    assert all(set(c) == {"seg", "pais", "lab", "p10", "p50", "p90", "rec", "nrec", "churn"} for c in p["cubo"])
    sem_rc = relatorio_vendas._payload({k: v for k, v in tabelas.items() if k != "resumo_cliente"})
    assert sem_rc["dims"]["pais"] == ["sem país"] and sem_rc["dims"]["lab"] == ["sem laboratório"]


def test_tecnico_tem_backtest_h1_e_limitacoes(tabelas):
    h = relatorio_vendas.html_tecnico(tabelas)
    for txt in ("Componentes do total", "Backtest da regra", "Limitações", "Ponte e cobertura", "EBIT fora"):
        assert txt in h, txt
    assert "CLIENTE SECRETO" not in h


def test_sem_forecast_e_entrada_invalida(tabelas):
    t = {k: v for k, v in tabelas.items() if k != "forecast_vendas"}
    with pytest.raises(relatorio_vendas.EntradaInvalida):
        relatorio_vendas.html_executivo(t)


def test_leitor_parquet_ultima_rodada_e_gerar(tabelas, tmp_path):
    fv = tabelas["forecast_vendas"]
    antigo = fv.assign(data_corte=CORTE - pd.DateOffset(months=1))
    pd.concat([antigo, fv]).to_parquet(tmp_path / "forecast_vendas.parquet", index=False)
    for nome in ("vendas_mensal", "vendas_parametros", "vendas_classes", "resumo_cliente"):
        tabelas[nome].to_parquet(tmp_path / f"{nome}.parquet", index=False)
    (tmp_path / "vendas").mkdir()
    tabelas["backtest_vendas_metricas"].to_parquet(tmp_path / "vendas" / "backtest_vendas_metricas.parquet")
    (tmp_path / "vendas" / "cobertura.json").write_text(json.dumps(tabelas["cobertura"], default=float), encoding="utf-8")

    t, origem = leitor_gold.ler(["forecast_vendas", "nao_existe"], pasta=tmp_path)
    assert set(t) == {"forecast_vendas"} and origem == {"forecast_vendas": "parquet"}   # sem Spark: cai no parquet
    assert (pd.to_datetime(t["forecast_vendas"]["data_corte"]) == CORTE).all()

    tt, fonte = relatorio_vendas.ler(pasta=tmp_path)
    assert fonte == "parquet" and "cobertura" in tt and "backtest_vendas_metricas" in tt
    arqs = relatorio_vendas.gerar(tmp_path / "relatorios", tt, fonte)
    assert [a.name for a in arqs] == [relatorio_vendas.ARQ_EXECUTIVO, relatorio_vendas.ARQ_TECNICO]
    assert all(a.stat().st_size > 1000 for a in arqs)


def test_sql_faturado_mes_so_leitura():
    sql = vendas.sql_faturado_mes(pd.Timestamp("2026-11-01"), pd.Timestamp("2026-11-25"))
    assert sql.lstrip().upper().startswith("SELECT") and "'554'" in sql and "emissao < '2026-11-25'" in sql
