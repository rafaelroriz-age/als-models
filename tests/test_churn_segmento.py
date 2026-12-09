"""T151: clientes perdidos e em risco alto por segmento, nos relatórios técnico e executivo de consumo."""
import base64
import gzip
import json
import re

import numpy as np
import pandas as pd
import pytest

from src.pipeline import dev
from src.serving import churn_segmento as cs
from src.serving import glossario
from src.serving import relatorio as rel
from src.serving import relatorio_executivo as rx
from tests.test_dev import CORTE, DESDE, entradas


def _rc() -> pd.DataFrame:
    """8 clientes em 3 segmentos: perdidos, risco alto, e os dois casos que ficam fora do churn."""
    linhas = [  # id, segmento, classe, r12, r12 anterior, prob
        ("a", "mining", "churn", 0.0, 100.0, np.nan),                 # perdido: 100 amostras/ano
        ("b", "mining", "churn", 10.0, 50.0, np.nan),                 # perdido: 50
        ("c", "mining", "recorrente", 200.0, 150.0, 0.7),             # risco alto
        ("d", "mining", "recorrente", 80.0, 100.0, 0.1),              # nada
        ("e", "grains", "pausa_sazonal", 0.0, 60.0, 0.9),             # sazonal: fora do churn e do risco
        ("f", "grains", "sem_primeiro_envio", 0.0, np.nan, np.nan),   # onboarding: fora
        ("g", "grains", "recorrente", 40.0, 40.0, 0.5),               # risco alto (prob ≥ 0,5)
        ("h", "sem_segmento", "churn", 0.0, np.nan, np.nan),          # perdido sem ano anterior: 0 amostras
    ]
    rc = pd.DataFrame(linhas, columns=["cliente_id", "segmento", "classe", "realizado_12m", "realizado_12m_anterior",
                                       "prob_churn_3m"])
    rc["faixa_risco_churn"] = np.where(rc["prob_churn_3m"] >= 0.5, "alto", np.where(rc["prob_churn_3m"].notna(),
                                                                                    "baixo", None))
    return rc


def test_marcar_separa_perdido_risco_e_os_dois_casos_fora_do_churn():
    m = cs.marcar(_rc())
    assert list(m["status"]) == [cs.PERDIDO, cs.PERDIDO, cs.RISCO_ALTO, cs.NENHUM, cs.SAZONAL, cs.SEM_PRIMEIRO_ENVIO,
                                 cs.RISCO_ALTO, cs.PERDIDO]
    assert list(m["perdidas"]) == [100.0, 50.0, 0, 0, 0, 0, 0, 0]


def test_por_segmento_conta_e_calcula_percentual_sobre_a_base_do_segmento():
    t = cs.por_segmento(_rc()).set_index("segmento")
    mi = t.loc["mining"]
    assert mi[glossario.CLIENTES_PERDIDOS] == 2 and mi[cs.COL_RISCO] == 1 and mi[cs.COL_PERDIDAS] == 150
    assert mi[cs.COL_PCT] == pytest.approx(150 / (100 + 50 + 150 + 100) * 100)   # ano anterior do segmento = 400
    gr = t.loc["grains"]
    assert gr[glossario.CLIENTES_PERDIDOS] == 0 and gr[cs.COL_RISCO] == 1 and gr[cs.COL_PERDIDAS] == 0
    assert gr[cs.COL_SEM_ENVIO] == 1 and gr[cs.COL_SAZONAL] == 1          # rótulo próprio, fora do churn
    assert gr[cs.COL_PCT] == 0
    assert t.loc["sem_segmento", glossario.CLIENTES_PERDIDOS] == 1


def test_sem_colunas_de_churn_devolve_none():
    assert cs.por_segmento(_rc().drop(columns=["classe"])) is None
    assert cs.por_segmento(pd.DataFrame()) is None


def test_por_segmento_sem_prob_nem_ano_anterior_nao_quebra():
    t = cs.por_segmento(_rc().drop(columns=["prob_churn_3m", "faixa_risco_churn", "realizado_12m_anterior"]))
    assert t[cs.COL_RISCO].sum() == 0 and t[cs.COL_PERDIDAS].sum() == 0 and t[glossario.CLIENTES_PERDIDOS].sum() == 3


def test_rotulos_em_portugues_claro():
    for r in (cs.COL_RISCO, cs.COL_PERDIDAS, cs.COL_PCT, cs.COL_SEM_ENVIO, cs.COL_SAZONAL):
        assert not glossario.achados(r, executivo=True)
    assert set(cs.ROTULOS_JS) <= set(glossario.ROTULOS_JS)


# ---------------------------------------------------------------- relatórios
@pytest.fixture(scope="module")
def saidas():
    a, c, ac = entradas()
    s = dev.gerar(dev.series_mensais(a, c, ac, DESDE, CORTE), CORTE, h=12, base_min_alerta=0, n_boot=20)
    rc = s["resumo_cliente"].copy()
    # força um perdido (classe parado) e um risco alto no resumo da fixture
    rc.loc[rc.index[0], ["classe", "realizado_12m_anterior"]] = ["churn", 40.0]
    rc.loc[rc.index[1], ["prob_churn_3m", "faixa_risco_churn"]] = [0.8, "alto"]
    return {"forecast_consumo": s["forecast_consumo"], "resumo_cliente": rc, "alertas": s["alertas"],
            "pct_achieved": s["pct_achieved"]}


def _sem_churn(monkeypatch):
    monkeypatch.setattr(cs, "por_segmento", lambda *a, **k: None)
    monkeypatch.setattr(cs, "marcar", lambda rc: pd.DataFrame({"status": cs.NENHUM, "perdidas": 0.0}, index=rc.index))


def test_tecnico_tem_churn_na_tabela_de_segmentos(saidas):
    r = rel.resumo(saidas)
    s = r["segmentos"]
    for c in (glossario.CLIENTES_PERDIDOS, cs.COL_RISCO, cs.COL_PERDIDAS, cs.COL_PCT):
        assert c in s.columns
    assert s[glossario.CLIENTES_PERDIDOS].sum() == 1 and s[cs.COL_RISCO].sum() == 1
    assert s[cs.COL_PERDIDAS].sum() == 40
    assert r["fatos"]["churn_perdidos"] == 1 and r["fatos"]["churn_risco_alto"] == 1


def test_tecnico_demais_numeros_nao_mudam(saidas, monkeypatch):
    com = rel.resumo(saidas)
    _sem_churn(monkeypatch)
    antes = rel.resumo(saidas)
    novas = {glossario.CLIENTES_PERDIDOS, cs.COL_RISCO, cs.COL_PERDIDAS, cs.COL_PCT, cs.COL_SEM_ENVIO, cs.COL_SAZONAL}
    assert set(com) - set(antes) <= {"churn_segmento"}
    for k in antes:
        if k == "fatos":
            assert {x: v for x, v in com[k].items() if not x.startswith("churn_")} == antes[k]
        elif k == "segmentos":
            pd.testing.assert_frame_equal(com[k].drop(columns=list(novas & set(com[k].columns))), antes[k])
        else:
            pd.testing.assert_frame_equal(com[k], antes[k]) if isinstance(antes[k], pd.DataFrame) else None


def test_tecnico_html_e_markdown_mostram_a_tabela(saidas):
    assert cs.COL_RISCO in rel.html(saidas) and cs.COL_PERDIDAS in rel.markdown(saidas)


def _dados(h: str) -> dict:
    b64 = re.search(r'<script id="payload" type="text/plain">([^<]+)</script>', h).group(1)
    return json.loads(gzip.decompress(base64.b64decode(b64)))


def test_executivo_payload_leva_o_churn_por_cliente_com_os_mesmos_numeros(saidas):
    p = rx.payload(rx.de_saidas(saidas))
    c = p["cli"]
    assert sum(1 for v in c["ch"] if v == p["churn"]["codigos"]["perdido"]) == 1
    assert sum(1 for v in c["ch"] if v == p["churn"]["codigos"]["risco_alto"]) == 1
    assert sum(c["ch_perd"]) == 40
    assert len(c["ch"]) == len(c["id"]) == len(c["ch_ant"])
    tec = rel.resumo(saidas)["segmentos"]
    assert tec[glossario.CLIENTES_PERDIDOS].sum() == sum(1 for v in c["ch"] if v == p["churn"]["codigos"]["perdido"])


def test_executivo_demais_numeros_nao_mudam(saidas, monkeypatch):
    com = rx.payload(rx.de_saidas(saidas))
    _sem_churn(monkeypatch)
    antes = rx.payload(rx.de_saidas(saidas))
    novas = {"ch", "ch_perd", "ch_ant"}
    assert {k: v for k, v in com["cli"].items() if k not in novas} == {k: v for k, v in antes["cli"].items()
                                                                       if k not in novas}
    assert {k: v for k, v in com.items() if k not in ("cli", "churn")} == {k: v for k, v in antes.items()
                                                                           if k not in ("cli", "churn")}


def test_executivo_pagina_tem_o_bloco_e_o_js_respeita_os_filtros(saidas):
    h = rx.html(rx.de_saidas(saidas))
    assert 'id="g-churn"' in h
    assert "renderChurn" in h and "st.mask[i]" in h.split("function renderChurn")[1].split("\n}")[0]
    assert _dados(h)["churn"]["rotulos"]["perdidos"] == glossario.CLIENTES_PERDIDOS

