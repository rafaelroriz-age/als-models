"""T107: relatório de consumo com comparações honestas (previsão sem sazonalidade contra o ritmo recente, 12m só com meses
maduros, alerta com o mês e a confirmação, "Fora desta versão" só com o que não existe, segmentos acima de 100%)."""
import re

import numpy as np
import pandas as pd
import pytest
from src.serving import relatorio, relatorio_html
from src.serving.relatorio_texto import como_chegamos, como_ler, cuidados, frases_resumo

CORTE = pd.Timestamp("2026-12-01")
HOJE = pd.Timestamp("2026-12-01")
MESES = pd.date_range("2023-12-01", "2026-11-01", freq="MS")          # 36 meses de histórico
FUT = pd.date_range("2026-12-01", periods=12, freq="MS")
# curva de lançamento: 1 dia após o fim do mês ~57%, 31 dias ~96% (maduro), 90 dias 100%
COMP = pd.DataFrame({"dias": [0, 30, 60, 90], "fracao": [0.57, 0.96, 0.99, 1.0]})


def _fc(modelo="cliente=lgbm,segmento=media_movel_12"):
    real = {m: 80_000.0 for m in MESES}
    for m in MESES:
        if m.month in (12, 1, 2):
            real[m] = 62_000.0                                         # verão fraco
    real[pd.Timestamp("2026-11-01")] = 45_000.0                        # novembro ainda chegando
    lin = []
    for seg, peso in (("A", 0.7), ("B", 0.3)):
        for m in MESES:
            lin.append({"periodo": m, "realizado": real[m] * peso, "prev_p10": np.nan, "prev_p50": np.nan,
                        "prev_p90": np.nan, "potencial": 90_000.0 * peso})
        for m in FUT:
            lin.append({"periodo": m, "realizado": np.nan, "prev_p10": 61_500.0 * peso, "prev_p50": 78_000.0 * peso,
                        "prev_p90": 85_000.0 * peso, "potencial": 90_000.0 * peso})
        for d in lin[-len(MESES) - len(FUT):]:
            d.update(nivel="segmento", entidade_id=seg, segmento=seg)
    fc = pd.DataFrame(lin).assign(granularidade="mes", data_corte=CORTE, versao_modelo=modelo + "+v1")
    return fc


def _alertas(detalhe="base=ano_anterior; confirmada em 3 meses", mes="2026-10-01"):
    return pd.DataFrame({"entidade_id": ["c1", "c2", "c3"], "entidade_nome": ["X", "Y", "Z"],
                         "segmento": ["A", "A", "B"], "periodo": pd.to_datetime([mes] * 3),
                         "tipo": ["queda", "queda", "sem_envio"], "valor_base": [100.0, 80.0, 60.0],
                         "valor_atual": [50.0, 40.0, 0.0], "variacao_pct": [0.5, 0.5, 1.0], "detalhe": [detalhe] * 3})


def _pa():
    return pd.DataFrame({"nivel": ["segmento", "segmento", "cliente"], "entidade_id": ["A", "B", "c1"],
                         "entidade_nome": ["A", "B", "X"], "segmento": ["A", "B", "A"],
                         "realizado_12m": [600_000.0, 200_000.0, 100.0], "potencial_12m": [700_000.0, 80_000.0, 200.0],
                         "pct_achieved": [600 / 700, 2.5, 0.5]})


def _fatos(saidas=None, **ex):
    s = saidas if saidas is not None else {"forecast_consumo": _fc()}
    return relatorio.resumo(s, extras={"completude": COMP, "hoje": HOJE, **ex})["fatos"]


# ---------------------------------------------------------------- meses maduros
def test_12m_e_ultimo_mes_so_com_meses_maduros():
    f = _fatos()
    assert f["ultimo_mes"] == pd.Timestamp("2026-10-01")                # nov/26 (~57%) fica fora
    assert f["ultimo_obs"] == pd.Timestamp("2026-11-01")
    inc = f["meses_incompletos"]
    assert [m["mes"] for m in inc] == [pd.Timestamp("2026-11-01")]
    assert inc[0]["fracao"] == pytest.approx(0.57 + 0.39 / 30, abs=0.01)
    # 12m = nov/25 a out/26: 3 meses de verão (62 mil) + 9 de 80 mil
    assert f["real_12m"] == pytest.approx(3 * 62_000 + 9 * 80_000)
    assert f["fim_12m"] == pd.Timestamp("2026-10-01")
    txt = " ".join(frases_resumo(f))
    assert "out/26" in txt and "nov/26" in txt and "incompleto" in txt
    c = " ".join(cuidados(f))
    assert "nov/26" in c and "fora dos 12 meses" in c


def test_sem_curva_de_completude_usa_todos_os_meses():
    f = relatorio.resumo({"forecast_consumo": _fc()}, extras={"hoje": HOJE})["fatos"]
    assert f["ultimo_mes"] == pd.Timestamp("2026-11-01") and not f.get("meses_incompletos")


def test_cartao_de_12m_avisa_mes_incompleto():
    r = relatorio.resumo({"forecast_consumo": _fc()}, extras={"completude": COMP, "hoje": HOJE})
    cart = relatorio_html._cartoes(r["fatos"])
    assert "até out/26" in cart and "nov/26 incompleto" in cart


# ---------------------------------------------------------------- previsão sem sazonalidade
def test_previsao_plana_compara_com_ritmo_recente_e_nao_com_ano_anterior():
    f = _fatos()
    assert f["sem_sazonalidade"] is True
    ritmo = (3 * 62_000 + 9 * 80_000) / 12 * 3                          # média dos 12 meses maduros vezes 3
    assert f["ritmo_3m"] == pytest.approx(ritmo)
    ler = como_ler(f)[0]                                                # linha da previsão
    res = frases_resumo(f)[0]
    assert "ritmo recente" in ler and "ritmo recente" in res
    for t in (ler, res):
        assert "ano anterior" not in t
    assert f"{(78_000 * 3 / ritmo - 1) * 100:.1f}".replace(".", ",") in res
    cart = relatorio_html._cartoes(f)
    assert "vs ritmo recente" in cart and "vs ano anterior" not in cart
    assert any("sem sazonalidade" in c for c in cuidados(f))


def test_tabela_mensal_mantem_ano_anterior_com_nota():
    s = {"forecast_consumo": _fc()}
    ex = {"completude": COMP, "hoje": HOJE}
    h = relatorio.html(s, extras=ex)
    sec3 = h.split("<h2>3. Total mensal")[1].split("<section")[0]
    assert "mesmo mês ano anterior" in sec3 and "previsão sem sazonalidade" in sec3.lower()
    md = relatorio.markdown(s, extras=ex)
    assert "previsão sem sazonalidade" in md.split("### 3.")[1].split("### 4.")[0].lower()


@pytest.mark.parametrize("modelo", ["cliente=lgbm,segmento=theta", "ingenuo_sazonal_dev"])
def test_modelo_sazonal_continua_comparando_com_ano_anterior(modelo):
    f = _fatos({"forecast_consumo": _fc(modelo)})
    assert not f["sem_sazonalidade"]
    assert "ritmo recente" not in " ".join(como_ler(f))
    assert "previsão sem sazonalidade" not in relatorio.html({"forecast_consumo": _fc(modelo)},
                                                            extras={"completude": COMP, "hoje": HOJE})


def test_ingenuo_nao_sazonal_conta_como_sem_sazonalidade():
    assert _fatos({"forecast_consumo": _fc("ingenuo")})["sem_sazonalidade"] is True


# ---------------------------------------------------------------- Fora desta versão
def _fora(f):
    return next(c for c in cuidados(f) if "Fora desta versão" in c)


def test_fora_desta_versao_sem_kpi2_quando_ha_vendas():
    fv = pd.DataFrame({"data_corte": [CORTE], "periodo": [CORTE]})
    f = _fatos({"forecast_consumo": _fc(), "forecast_vendas": fv})
    assert "KPI 2" not in _fora(f) and "compartimentos que deixam de ser amostrados" in _fora(f)
    assert "KPI 2" in _fora(_fatos())
    # forecast_vendas descartado por ser de outra rodada (T105): o KPI 2 existe, só não é desta leitura
    f = _fatos(fora_da_rodada={"forecast_vendas": "2026-11-01"})
    assert "KPI 2" not in _fora(f)


# ---------------------------------------------------------------- alertas
def test_alertas_citam_mes_do_periodo_e_confirmacao():
    f = _fatos({"forecast_consumo": _fc(), "alertas": _alertas()})
    assert f["alerta_mes"] == pd.Timestamp("2026-10-01") and f["alerta_confirmar"] == 3
    res = next(x for x in frases_resumo(f) if "caíram" in x)
    assert "out/26" in res and "3 meses seguidos" in res and "ago/26" in res
    assert "out/26" in " ".join(como_chegamos(f)) and "3 meses seguidos" in " ".join(como_chegamos(f))
    assert "3 meses seguidos" in " ".join(como_ler(f))
    assert "out/26" in relatorio_html._cartoes(f)


def test_alerta_sem_confirmacao_nao_inventa_meses():
    f = _fatos({"forecast_consumo": _fc(), "alertas": _alertas(detalhe="base=ano_anterior")})
    assert f["alerta_confirmar"] == 1
    assert "meses seguidos" not in " ".join(frases_resumo(f))


def test_alerta_em_mes_incompleto_ganha_cuidado():
    f = _fatos({"forecast_consumo": _fc(), "alertas": _alertas(mes="2026-11-01")})
    assert any("alertas" in c.lower() and "nov/26" in c and "lançad" in c for c in cuidados(f))


# ---------------------------------------------------------------- potencial
def test_nota_do_potencial_cita_segmentos_acima_de_100():
    f = _fatos({"forecast_consumo": _fc(), "pct_achieved": _pa()})
    assert f["seg_acima_100"] == [("B", pytest.approx(2.5))]
    nota = next(c for c in cuidados(f) if "Potencial é referência" in c)
    assert re.search(r"B \(250%\)", nota)


# ---------------------------------------------------------------- Como acertamos no mês maduro (D43)
def _erro_snap():
    c = pd.to_datetime(["2026-10-01", "2026-10-01", "2026-09-01", "2026-11-01", "2026-12-01"])
    return pd.DataFrame({"corte": c, "nivel": ["cliente", "segmento", "segmento", "segmento", "segmento"],
                         "horizonte": [0, 0, 1, 0, -1], "wape": [0.30, 0.12, 0.15, 0.34, 0.40],
                         "bias_pct": [0.02, -0.01, 0.03, 0.33, 0.35],
                         "retroativo": [False, False, False, False, True],
                         "gerado_em": pd.to_datetime(["2026-10-01", "2026-10-01", "2026-09-01", "2026-11-01",
                                                      "2026-12-01"])})


def test_como_acertamos_avalia_o_ultimo_mes_maduro():
    f = _fatos(erro_snapshots=_erro_snap())
    assert "erro_snap_pendente" not in f and "erro_snap_retro" not in f
    assert {(e["corte"], e["mes"], e["nivel"]) for e in f["erro_snap"]} == {
        (pd.Timestamp("2026-10-01"), pd.Timestamp("2026-10-01"), "cliente"),
        (pd.Timestamp("2026-10-01"), pd.Timestamp("2026-10-01"), "segmento")}   # corte mais recente para out/26
    txt = [s for s in frases_resumo(f) if "Como acertamos" in s]
    assert len(txt) == 2 and all("para out/26" in s for s in txt)


def test_como_acertamos_ignora_snapshot_retroativo_do_mes_maduro():
    e = _erro_snap()
    e.loc[e["corte"] == pd.Timestamp("2026-10-01"), "retroativo"] = True
    f = _fatos(erro_snapshots=e)
    assert [(r["corte"], r["horizonte"]) for r in f["erro_snap"]] == [(pd.Timestamp("2026-09-01"), 1)]


def test_como_acertamos_sem_mes_maduro_cai_na_regra_da_t105():
    e = _erro_snap()
    e = e[e["corte"] == pd.Timestamp("2026-11-01")]                # só a previsão de nov (ainda chegando)
    f = _fatos(erro_snapshots=e)
    assert "erro_snap" not in f and f["erro_snap_pendente"]["mes"] == pd.Timestamp("2026-11-01")
