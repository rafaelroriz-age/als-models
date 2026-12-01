"""T58: KPI 2 (vendas) no Fabric: tabelas a partir de Protheus + S360 + Zoho, só agregados no relatório."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

from fabric_guard import violacoes  # noqa: E402
from src.pipeline import vendas  # noqa: E402

CORTE = pd.Timestamp("2026-10-01")
MESES = pd.date_range("2024-10-01", "2026-09-01", freq="MS")


@pytest.fixture
def dados():
    accounts = pd.DataFrame({"zoho_id": ["z1", "z2"], "cnpj": ["11111111000199", "22222222000199"],
                             "erp_id": ["A00001", "A00002"], "conta": ["x", "y"],
                             "razao_social": ["CLIENTE SECRETO UM LTDA", "CLIENTE SECRETO DOIS SA"],
                             "segmento": ["Grains", None]})
    clientes = pd.DataFrame({"cliente_id": [1, 2], "id_cigam": ["A00001", "A00002"], "codigo_legado": [None, None],
                             "ativo": [1, 1]})
    am, fat = [], []
    for i, m in enumerate(MESES):
        am += [(1, 10, 5, 7, m.year, m.month, 100), (2, 20, 5, 7, m.year, m.month, 10 + i % 3)]
        fat += [("A00001", "5933", m.year, m.month, 3, "5000.0"), ("A00001", "5102", m.year, m.month, 1, "1000"),
                ("A00001", "5554", m.year, m.month, 1, "999999"),   # remessa de ativo: fora do faturamento
                ("A00002", "6933", m.year, m.month, 1, "400")]
    amostras = pd.DataFrame(am, columns=["cliente_id", "equipamento_id", "familia", "laboratorio", "ano", "mes",
                                         "amostras"])
    faturamento = pd.DataFrame(fat, columns=["cod_cliente", "cfop", "ano", "mes", "itens", "total"])
    nomes = pd.DataFrame({"cod_cliente": ["A00001", "A00002"], "nome_cliente": ["CLIENTE SECRETO UM", "OUTRO"]})
    deals = pd.DataFrame({"zoho_id": ["d1", "d2", "d3"], "conta_id": ["z1", "z2", "z9"],
                          "estagio": ["Negotiation", "Negotiation", "Closed Lost"], "probabilidade": [90, 50, 90],
                          "valor": ["7000", "1000", "500"], "prazo_meses": [1, 1, 1],
                          "data_criacao": pd.to_datetime(["2026-08-01"] * 3),
                          "data_fechamento_prevista": ["2026-10-15", "2026-10-15", "2026-10-15"],
                          "data_fechamento_real": [None, None, None]})
    return dict(amostras_mes=amostras, clientes=clientes, accounts=accounts, faturamento=faturamento, deals=deals,
                nomes=nomes)


def test_sql_so_leitura_e_passa_na_barreira():
    sqls = {**vendas.sql_fontes("LakehouseOel"), "fat": vendas.sql_faturamento_mes(MESES[0], CORTE),
            "nomes": vendas.SQL_NOMES, "deals": vendas.SQL_DEALS}
    assert {"v_als_src_notassaida", "v_als_src_zoho_deals", "v_als_src_amostra"} <= set(sqls)
    for s in sqls.values():
        assert s.strip().upper().startswith("SELECT") and not violacoes(s)
    assert "silver_protheus.notassaida" in sqls["v_als_src_notassaida"]


def test_mensal_por_tipo_e_cfop_excluido(dados):
    r = vendas.montar(**dados, corte=CORTE)
    m = r["mensal"]
    assert len(m) == len(MESES) and m["periodo"].max() < CORTE
    ult = m.iloc[-1]
    assert ult["faturamento"] == pytest.approx(6400.0)       # 5000 + 1000 + 400, sem a remessa 554
    assert ult["analise"] == pytest.approx(5400.0) and ult["kit"] == pytest.approx(1000.0)
    assert ult["amostras"] == 100 + 10 + (len(MESES) - 1) % 3


def test_receita_por_amostra_e_correlacao(dados):
    r = vendas.montar(**dados, corte=CORTE)
    rpa = r["receita_por_amostra"].set_index("alvo")
    am12 = 12 * 100 + sum(10 + i % 3 for i in range(len(MESES) - 12, len(MESES)))
    assert rpa.loc["faturamento", "receita_por_amostra"] == pytest.approx(12 * 6400 / am12)
    assert rpa.loc["analise", "receita"] == pytest.approx(12 * 5400)
    assert set(r["correlacao"]["lag"]) == {0, 1, 2, 3}


def test_previsao_com_oportunidades_e_classes(dados):
    r = vendas.montar(**dados, corte=CORTE, h=3)
    p = r["previsao"]
    assert len(p) == 3 * 4 and set(p["variante"]) == {"base", "soma", "desconta_escopo", "desconta_parcial"}
    out = p[p["h"] == 1].set_index("variante")["previsto"]
    assert out["soma"] == pytest.approx(out["base"] + 7000)       # só a z1 (>80%); a perdida e a de 50% saem
    assert out["desconta_escopo"] == pytest.approx(out["base"])     # z1 é recorrente: já está na base
    assert "recorrente" in set(r["classes"]["classe"])
    cob = r["cobertura"]
    assert cob["faturamento_12m"] == pytest.approx(12 * 6400) and cob["pct_faturamento_com_entidade"] == 1.0


def test_cobertura_traz_diagnostico_h1(dados):
    """T112: o funil do H1 vai para a cobertura (cobertura.json) para explicar um 0% ou um vazio."""
    dg = vendas.montar(**dados, corte=CORTE, h=3)["cobertura"]["h1_diagnostico"]
    assert dg["negocios_no_horizonte"] == 1 and dg["entidades_em_escopo"] == 1   # só a z1 (90%, viva)
    assert dg["vivos_no_corte"] == 2 and dg["deals_sem_entidade"] == 1          # z9 não casa com conta da ponte
    assert dg["motivo"] == "poucas_oportunidades" and dg["opp_total"] == pytest.approx(7000)
    d = dados["deals"].assign(conta_id=[7, 8, 9])                                 # conta_id de outro tipo: não casa
    dg = vendas.montar(**{**dados, "deals": d}, corte=CORTE, h=3)["cobertura"]["h1_diagnostico"]
    assert dg["motivo"] == "deals_sem_entidade"


def test_relatorio_so_agregados_e_gravar(dados, tmp_path):
    r = vendas.montar(**dados, corte=CORTE)
    md = vendas.relatorio_markdown(r)
    assert "SECRETO" not in md and "OUTRO" not in md and "nan" not in md.lower()
    assert "R$ por amostra" in md and "Previsão" in md
    arqs = vendas.gravar(r, tmp_path / "vendas")
    assert (tmp_path / "vendas" / "relatorio_vendas.md").exists()
    assert {"mensal", "previsao", "classes"} <= {Path(a).stem for a in arqs}
    for a in arqs:
        if a.endswith(".parquet"):
            t = pd.read_parquet(a)
            assert not any(c in t.columns for c in ("nome", "razao_social", "entidade"))


def test_saidas_no_contrato_do_semantico_de_vendas(dados, tmp_path):
    """T85 (D35): o que o semântico als_vendas lê passa no G4 e vira parquet com o nome do contrato."""
    from src.serving.contrato import CONTRATOS_VENDAS, aprovado, validar
    r = vendas.montar(**dados, corte=CORTE)
    s = vendas.saidas_contrato(r, CORTE)
    assert set(s) == set(CONTRATOS_VENDAS) | {"forecast_vendas"}       # T60: o forecast também sai no contrato
    fv = s.pop("forecast_vendas")
    res = validar("forecast_vendas", fv)
    assert aprovado(res), [g for g in res if not g["ok"]]
    for nome, df in s.items():
        res = validar(nome, df)
        assert aprovado(res), [g for g in res if not g["ok"]]
        assert list(df.columns) == CONTRATOS_VENDAS[nome].nomes()
        assert (pd.to_datetime(df["data_corte"]) == CORTE).all()
    vm = s["vendas_mensal"]
    assert vm["periodo"].max() < CORTE and len(vm) == len(MESES)
    assert vm["faturamento"].iloc[-1] == pytest.approx(6400.0)
    assert set(s["vendas_parametros"]["alvo"]) == {"faturamento", "analise"}
    rel = vendas.gravar_saidas(s, tmp_path)
    assert not rel["reprovadas"] and {g["arquivo"] for g in rel["gravadas"]} == {c.arquivo for c in CONTRATOS_VENDAS.values()}
    lido = pd.read_parquet(tmp_path / "vendas_mensal.parquet")
    assert not any(c in lido.columns for c in ("nome", "razao_social", "entidade", "cliente_id"))


def test_saida_reprovada_no_g4_nao_e_gravada(dados, tmp_path):
    r = vendas.montar(**dados, corte=CORTE)
    s = vendas.saidas_contrato(r, CORTE)
    s["vendas_mensal"] = s["vendas_mensal"].assign(analise=lambda d: d["analise"] + 500.0)   # componentes ≠ total
    rel = vendas.gravar_saidas(s, tmp_path)
    assert rel["reprovadas"] == ["vendas_mensal"] and not (tmp_path / "vendas_mensal.parquet").exists()
    assert (tmp_path / "vendas_parametros.parquet").exists()


def test_forecast_vendas_t60(dados):
    """T60: total = regra do Forecast 27; segmentos somam o total; faixa do backtest envolve o p50."""
    from src.pipeline import forecast_vendas
    from src.serving.contrato import aprovado, validar
    r = vendas.montar(**dados, corte=CORTE, h_forecast=6)
    fv = r["forecast_vendas"]
    assert aprovado(validar("forecast_vendas", fv))
    assert set(fv["nivel"]) == {"total", "segmento", "cliente"} and fv["h"].max() == 6
    assert pd.to_datetime(fv["periodo"]).min() == CORTE
    tot = fv[fv["nivel"] == "total"].set_index("h")["faturamento_p50"]
    seg = fv[fv["nivel"] == "segmento"].groupby("h")["faturamento_p50"].sum()
    assert np.allclose(tot, seg.reindex(tot.index), rtol=1e-6)
    assert (fv["faturamento_p10"] <= fv["faturamento_p50"]).all() and (fv["faturamento_p50"] <= fv["faturamento_p90"]).all()
    # cliente recorrente estável: previsão ≈ média de 12 meses (5.000 análise + 1.000 kit)
    c1 = fv[(fv["nivel"] == "cliente") & (fv["faturamento_p50"] > 5000)]
    assert len(c1) and c1["faturamento_p50"].iloc[0] == pytest.approx(6000.0)
    btm = r["backtest_vendas_metricas"]
    assert len(btm) and set(btm["kpi"]) == {"faturamento"} and aprovado(validar("backtest_metricas", btm))
    assert forecast_vendas.faixa(pd.DataFrame(columns=["previsto", "realizado"])) == forecast_vendas.FAIXA_PADRAO
