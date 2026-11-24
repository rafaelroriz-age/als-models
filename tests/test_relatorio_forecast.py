"""T82: HTML de forecast gerado das tabelas als_fc_* (Gold via Spark ou parquet do contrato), sem colagem."""
import re

import numpy as np
import pandas as pd
import pytest

from src.pipeline import acompanhamento as ac
from src.pipeline import dev
from src.serving import relatorio_forecast as rf
from tests.test_dev import CORTE, DESDE, entradas


@pytest.fixture(scope="module")
def tabelas():
    amostras, clientes, accounts = entradas()
    serie = dev.series_mensais(amostras, clientes, accounts, DESDE, CORTE)
    s = dev.gerar(serie, CORTE, h=12, base_min_alerta=0, n_boot=20)
    fc = s["forecast_consumo"]
    mes = fc[(fc["periodo"] == CORTE) & fc["nivel"].isin(["segmento", "cliente"])]
    parcial = mes.assign(y=(mes["prev_p50"] * 0.3).round())[["nivel", "entidade_id", "entidade_nome", "cliente_id",
                                                             "segmento", "periodo", "y"]]
    diario = ac.acompanhamento_diario(parcial, fc, CORTE + pd.Timedelta(days=14), base_min=0)
    return {"forecast_consumo": fc, "resumo_cliente": s["resumo_cliente"], "alertas": s["alertas"],
            "acompanhamento_diario": diario}


def test_entrada_exige_forecast_e_resumo_com_colunas_do_contrato(tabelas):
    rf.validar_entrada(tabelas)
    sem_diario = {k: v for k, v in tabelas.items() if k != "acompanhamento_diario"}
    rf.validar_entrada(sem_diario)                                  # diário e alertas são opcionais
    with pytest.raises(rf.EntradaInvalida, match="resumo_cliente"):
        rf.validar_entrada({"forecast_consumo": tabelas["forecast_consumo"]})
    with pytest.raises(rf.EntradaInvalida, match="prev_p50"):
        rf.validar_entrada({**tabelas, "forecast_consumo": tabelas["forecast_consumo"].drop(columns="prev_p50")})
    with pytest.raises(rf.EntradaInvalida, match="acao_sugerida"):
        rf.validar_entrada({**tabelas, "resumo_cliente": tabelas["resumo_cliente"].drop(columns="acao_sugerida")})
    with pytest.raises(rf.EntradaInvalida, match="pct_previsto"):
        rf.validar_entrada({**tabelas, "acompanhamento_diario": tabelas["acompanhamento_diario"].drop(columns="pct_previsto")})


def test_entrada_colunas_exigidas_existem_no_contrato():
    from src.serving.contrato import contrato
    for nome, cols in rf.COLUNAS_ENTRADA.items():
        assert set(cols) <= set(contrato(nome).nomes()), nome


def test_html_uma_pagina_para_celular_com_as_secoes(tabelas):
    h = rf.html(tabelas)
    assert h.startswith("<!DOCTYPE html>") and 'name="viewport"' in h
    for s in ("Próximos 3 meses", "Próximos 12 meses", "Mês corrente", "Alertas", "Clientes para agir"):
        assert s in h, s
    assert "nan" not in re.sub(r"<[^>]+>", " ", h).lower().split()      # nenhum valor vazio vira 'nan'
    assert "http://" not in h and "https://" not in h and "<script" not in h   # autocontido, sem JS
    assert "max-width" in h and "min-width:560px" not in h
    r = tabelas["resumo_cliente"]
    agir = r[r["acao_sugerida"] != "Manter acompanhamento"]
    if len(agir):
        top = agir.sort_values("realizado_12m", ascending=False).iloc[0]
        assert top["acao_sugerida"] in h
    assert len(h) < 120_000


def test_html_estavel_e_sem_diario(tabelas):
    assert rf.html(tabelas) == rf.html({k: v.copy() for k, v in tabelas.items()})
    sem = rf.html({k: v for k, v in tabelas.items() if k != "acompanhamento_diario"})
    assert "sem leitura diária" in sem


def test_html_mostra_mes_corrente_do_diario(tabelas):
    d = tabelas["acompanhamento_diario"]
    tot = d[d["nivel"] == "total"].iloc[0]
    h = rf.html(tabelas)
    assert f"{100 * tot['pct_previsto']:.0f}%" in h
    assert "15/10/2026" in h                                           # data de leitura


def test_ler_tabelas_local_pega_o_ultimo_corte_e_so_o_necessario(tabelas, tmp_path):
    fc = tabelas["forecast_consumo"]
    velho = fc.assign(data_corte=CORTE - pd.DateOffset(months=1))
    pd.concat([velho, fc]).to_parquet(tmp_path / "forecast_consumo.parquet")
    tabelas["resumo_cliente"].to_parquet(tmp_path / "resumo_cliente.parquet")
    t = rf.ler_tabelas(pasta=tmp_path)
    assert set(t) == {"forecast_consumo", "resumo_cliente"}           # alertas e diário ausentes: opcionais
    assert (t["forecast_consumo"]["data_corte"] == CORTE).all()
    assert set(t["forecast_consumo"]["nivel"]) == {"segmento"}
    with pytest.raises(rf.EntradaInvalida):
        rf.ler_tabelas(pasta=tmp_path / "vazia")
    with pytest.raises(ValueError):
        rf.ler_tabelas()


class _DF:
    def __init__(self, df):
        self.df = df

    def toPandas(self):  # noqa: N802
        return self.df


class _Spark:
    """Spark falso: só as tabelas Gold registradas existem; guarda o SQL pedido."""

    def __init__(self, tabelas):
        self.tabelas, self.sqls = tabelas, []
        spark = self

        class _Cat:
            def tableExists(self, nome):  # noqa: N802
                return nome in spark.tabelas

        self.catalog = _Cat()

    def sql(self, q):
        self.sqls.append(q)
        nome = re.search(r"FROM (\S+)", q).group(1)
        return _DF(self.tabelas[nome])


def test_ler_tabelas_da_gold_por_spark(tabelas):
    fc = tabelas["forecast_consumo"]
    sp = _Spark({"gold.als_fc_forecast_consumo": fc[fc["nivel"] == "segmento"],
                 "gold.als_fc_resumo_cliente": tabelas["resumo_cliente"],
                 "gold.als_fc_acompanhamento_diario": tabelas["acompanhamento_diario"]})
    t = rf.ler_tabelas(spark=sp, schema_gold="gold")
    assert set(t) == {"forecast_consumo", "resumo_cliente", "acompanhamento_diario"}
    q = {re.search(r"FROM (\S+)", s).group(1): s for s in sp.sqls}
    assert "nivel = 'segmento'" in q["gold.als_fc_forecast_consumo"]
    assert "MAX(data_corte)" in q["gold.als_fc_forecast_consumo"]
    assert "MAX(data_leitura)" in q["gold.als_fc_acompanhamento_diario"]
    with pytest.raises(ValueError):
        rf.ler_tabelas(spark=sp, schema_gold="gold; DROP")


def test_gerar_grava_o_arquivo(tabelas, tmp_path):
    for nome, df in tabelas.items():
        df.to_parquet(tmp_path / f"{nome}.parquet")
    out = rf.gerar(tmp_path / "saida" / "relatorio_forecast.html", pasta=tmp_path)
    txt = out.read_text(encoding="utf-8")
    assert txt == rf.html(rf.ler_tabelas(pasta=tmp_path), "parquets do contrato (als_fc_*)")
    assert rf.gerar(out, pasta=tmp_path).read_text(encoding="utf-8") == txt          # estável
    assert out.name == rf.ARQUIVO_HTML


def test_numeros_dos_cartoes_batem_com_a_gold(tabelas):
    fc = tabelas["forecast_consumo"]
    seg = fc[(fc["nivel"] == "segmento") & (fc["periodo"] >= CORTE)]
    f = rf.fatos(rf._preparar(tabelas))
    assert f["prev_3m"] == pytest.approx(seg[seg["periodo"] < CORTE + pd.DateOffset(months=3)]["prev_p50"].sum())
    assert f["prev_12m"] == pytest.approx(seg["prev_p50"].sum())
    assert np.isfinite(f["prev_3m_p10"]) and f["prev_3m_p10"] <= f["prev_3m"] <= f["prev_3m_p90"]
