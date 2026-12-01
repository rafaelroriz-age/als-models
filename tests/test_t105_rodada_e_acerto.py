"""T105: KPI 1 não valida o forecast_vendas de outra rodada; "Como acertamos" sem mês incompleto nem previsão
retroativa."""
import os
import time

import pandas as pd
import pytest

from src.pipeline import acompanhamento as ac
from src.serving import relatorio
from src.serving.relatorio_texto import cuidados, frases_resumo

CORTE = pd.Timestamp("2026-12-01")
NOV = pd.Timestamp("2026-11-01")


def test_da_rodada_descarta_forecast_vendas_de_outro_corte():
    fc = pd.DataFrame({"data_corte": [CORTE, CORTE]})
    fv_velho = pd.DataFrame({"data_corte": [NOV]})
    bt = pd.DataFrame({"data_corte": [NOV]})                 # backtest roda à mão: corte antigo é normal
    s, fora = relatorio.da_rodada({"forecast_consumo": fc, "forecast_vendas": fv_velho, "backtest_metricas": bt})
    assert "forecast_vendas" not in s and fora == {"forecast_vendas": "2026-11-01"}
    assert "backtest_metricas" in s and "forecast_consumo" in s
    s2, fora2 = relatorio.da_rodada({"forecast_consumo": fc, "forecast_vendas": pd.DataFrame({"data_corte": [CORTE]})})
    assert "forecast_vendas" in s2 and fora2 == {}
    s3, _ = relatorio.da_rodada({"forecast_vendas": fv_velho})   # sem forecast_consumo: não há referência
    assert "forecast_vendas" in s3


def _snap(raiz, corte, gerado_em=None):
    fc = pd.DataFrame({"nivel": ["segmento", "cliente"], "entidade_id": ["A", "c1"], "segmento": ["A", "A"],
                       "periodo": [corte, corte], "prev_p50": [100.0, 50.0], "prev_p10": [80.0, 40.0],
                       "prev_p90": [120.0, 60.0], "data_corte": [corte, corte], "versao_modelo": ["m+v"] * 2})
    return ac.gravar_snapshot(fc, raiz, gerado_em=gerado_em)


def _serie(y_seg=60.0):
    return pd.DataFrame({"nivel": ["segmento", "cliente"], "entidade_id": ["A", "c1"], "periodo": [NOV, NOV],
                         "y": [y_seg, y_seg / 2]})


def test_snapshot_marca_retroativo(tmp_path):
    _snap(tmp_path, NOV, gerado_em=pd.Timestamp("2026-12-01 10:00"))       # previsão de nov feita em 01/12
    err = ac.erro_snapshots(tmp_path, _serie(), CORTE)
    assert err["retroativo"].all()
    assert set(err["gerado_em"].dt.date.astype(str)) == {"2026-12-01"}
    _snap(tmp_path, NOV, gerado_em=pd.Timestamp("2026-11-01 05:30"))       # rodada no dia 1: vale
    assert not ac.erro_snapshots(tmp_path, _serie(), CORTE)["retroativo"].any()


def test_snapshot_antigo_sem_gerado_em_usa_data_do_arquivo(tmp_path):
    arq = _snap(tmp_path, NOV)
    snap = pd.read_parquet(arq).drop(columns="gerado_em")
    snap.to_parquet(arq, index=False)
    t = pd.Timestamp("2026-12-01 09:00").timestamp()
    os.utime(arq, (t, t))
    assert ac.erro_snapshots(tmp_path, _serie(), CORTE)["retroativo"].all()
    t = pd.Timestamp("2026-11-01 06:00").timestamp()
    os.utime(arq, (t, t))
    assert not ac.erro_snapshots(tmp_path, _serie(), CORTE)["retroativo"].any()


def _fatos(erro, fracao_rel):
    f = {"ultimo_mes": NOV, "ultimo_real": 56_800.0, "g4_ok": True, "g4_total": 1, "g4_falhas": 0}
    comp = pd.DataFrame({"dias": [0, 90], "fracao": [fracao_rel * 0.9, 0.9]})   # relativa ao fim = fracao_rel
    relatorio._extras(f, {"erro_snapshots": erro, "completude": comp}, hoje=pd.Timestamp("2026-11-30"))
    return f


def _erro(retro=False):
    return pd.DataFrame({"corte": [NOV, NOV], "nivel": ["cliente", "segmento"], "horizonte": [0, 0],
                         "wape": [0.601, 0.343], "bias_pct": [0.338, 0.335], "retroativo": [retro, retro],
                         "gerado_em": [pd.Timestamp("2026-12-01")] * 2})


def test_como_acertamos_some_com_mes_incompleto():
    f = _fatos(_erro(), fracao_rel=0.57)
    assert "erro_snap" not in f and f["erro_snap_pendente"]["mes"] == NOV
    assert not any("Como acertamos" in s for s in frases_resumo(f))
    assert any("acerto da previsão de nov/26" in s for s in cuidados(f))


def test_como_acertamos_some_com_previsao_retroativa():
    f = _fatos(_erro(retro=True), fracao_rel=0.99)
    assert "erro_snap" not in f and f["erro_snap_retro"]["corte"] == NOV
    assert not any("Como acertamos" in s for s in frases_resumo(f))
    assert any("gerada em 01/12/2026" in s for s in cuidados(f))


def test_como_acertamos_fica_com_mes_completo_e_previsao_no_prazo():
    f = _fatos(_erro(), fracao_rel=0.99)
    frases = [s for s in frases_resumo(f) if "Como acertamos" in s]
    assert len(frases) == 2 and "para nov/26" in frases[0]
