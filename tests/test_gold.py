"""T56: plano de gravação das tabelas Gold als_fc_* (sem Spark real). O guard está em test_fabric_guard.py."""
import pandas as pd
import pytest

from src.serving import gold
from src.serving.contrato import ALERTAS, FORECAST_CONSUMO, PCT_ACHIEVED


def _forecast(corte="2026-11-01"):
    return pd.DataFrame([{
        "nivel": "cliente", "entidade_id": "123", "entidade_nome": "X", "cliente_id": "123", "segmento": "Mineração",
        "segmento_origem": "zoho", "granularidade": "mes", "periodo": pd.Timestamp("2026-12-01"), "realizado": None, "prev_p10": 1.0,
        "prev_p50": 2.0, "prev_p90": 3.0, "potencial": None, "potencial_p10": None, "potencial_p90": None,
        "data_corte": pd.Timestamp(corte), "versao_modelo": "m-abc"}])


def test_schema_vazio_ou_invalido_nao_grava():
    for ruim in (None, "", "  ", "gold; DROP", "a.b.c", "1gold"):
        with pytest.raises(gold.GoldNaoConfigurado):
            gold.especificar("forecast_consumo", _forecast(), ruim)


def test_plano_forecast_com_replacewhere():
    p = gold.especificar("forecast_consumo", _forecast(), "gold")
    assert p.tabela == "gold.als_fc_forecast_consumo"
    assert p.condicao == "data_corte = DATE'2026-11-01'" and p.data_corte == "2026-11-01"
    assert [c[0] for c in p.colunas] == FORECAST_CONSUMO.nomes()
    assert {c[0]: c[1] for c in p.colunas}["prev_p50"] == "DOUBLE"
    assert {c[0]: c[3] for c in p.colunas}["prev_p50"]    # descrição do contrato vira comentário da coluna


def test_lakehouse_ponto_schema_aceito():
    p = gold.especificar("forecast_consumo", _forecast(), "LakehouseOel.gold")
    assert p.tabela == "LakehouseOel.gold.als_fc_forecast_consumo"


def test_saida_sem_data_corte_substitui_tabela():
    df = pd.DataFrame([{c.nome: ("queda" if c.nome == "tipo" else "x") for c in ALERTAS.colunas}])
    p = gold.especificar("alertas", df, "gold")
    assert p.condicao is None and p.data_corte is None


def test_varios_cortes_ou_vazia_erro():
    df = pd.concat([_forecast("2026-11-01"), _forecast("2026-10-01")])
    with pytest.raises(gold.GoldNaoConfigurado):
        gold.especificar("forecast_consumo", df, "gold")
    with pytest.raises(gold.GoldNaoConfigurado):
        gold.especificar("forecast_consumo", _forecast().iloc[0:0], "gold")


def test_registros_tipos_nativos_e_nulos():
    df = _forecast()
    p = gold.especificar("forecast_consumo", df, "gold")
    reg = dict(zip(FORECAST_CONSUMO.nomes(), gold.registros(p, df)[0]))
    assert reg["realizado"] is None and reg["potencial"] is None
    assert reg["prev_p50"] == 2.0 and isinstance(reg["prev_p50"], float)
    assert str(reg["data_corte"]) == "2026-11-01" and not isinstance(reg["data_corte"], pd.Timestamp)


def test_pct_achieved_n_equip_int():
    df = pd.DataFrame([{"nivel": "cliente", "entidade_id": "1", "entidade_nome": "a", "segmento": "s", "segmento_origem": "planilha", "porte": None,
                        "n_equip": 3.0, "data_corte": pd.Timestamp("2026-11-01"), "realizado_12m": 10.0,
                        "potencial_12m": None, "pct_achieved": None}])
    p = gold.especificar("pct_achieved", df, "gold")
    r = dict(zip(PCT_ACHIEVED.nomes(), gold.registros(p, df)[0]))
    assert r["n_equip"] == 3 and isinstance(r["n_equip"], int) and r["porte"] is None


class _Cat:
    def __init__(self, existe):
        self.existe = existe

    def databaseExists(self, _):
        return self.existe


class _Spark:
    def __init__(self, existe):
        self.catalog = _Cat(existe)


def test_gravar_exige_schema_existente_antes_de_tocar_em_tabela():
    with pytest.raises(gold.GoldNaoConfigurado, match="não existe"):
        gold.gravar(_Spark(False), {"forecast_consumo": _forecast()}, "gold")
    with pytest.raises(gold.GoldNaoConfigurado, match="vazio"):
        gold.gravar(_Spark(True), {"forecast_consumo": _forecast()}, "")


def test_nome_da_tabela():
    assert gold.nome_tabela("alertas") == "als_fc_alertas"
