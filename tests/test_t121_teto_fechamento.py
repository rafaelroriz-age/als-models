"""T121: teto de sanidade do fechamento estimado do mês incompleto (relatório técnico mensal e projeção do diário).

Caso real (rodada de 01/12/2026): a curva de completude dizia ~56% de novembro lançado e o técnico escreveu "o número
final deve ficar perto de 101,0 mil", contra 72,5 mil em nov/25, com ago–out/26 6% abaixo do ano anterior.
"""
import numpy as np
import pandas as pd
import pytest
from src.pipeline import acompanhamento as ac
from src.serving import relatorio
from src.serving import relatorio_executivo as rx
from src.serving.contrato import aprovado, validar
from src.serving.relatorio_texto import cuidados

# curva de completude real (completude.parquet de 24/11/2026)
COMP_REAL = pd.DataFrame({"dias": [0, 7, 15, 30, 45, 60, 90],
                          "fracao": [0.540591, 0.718098, 0.847251, 0.932533, 0.962626, 0.978584, 0.990410]})
# total mensal do técnico de 01/12/2026 (resultados_0112_1520)
REAL = {"2025-05": 94396, "2025-06": 88454, "2025-07": 92891, "2025-08": 90614, "2025-09": 88587, "2025-10": 89774,
        "2025-11": 72547, "2025-12": 62373, "2026-01": 63004, "2026-02": 60836, "2026-03": 71515, "2026-04": 69322,
        "2026-05": 80976, "2026-06": 84358, "2026-07": 86977, "2026-08": 84511, "2026-09": 85398, "2026-10": 81970,
        "2026-11": 56800}
TOTAIS = pd.Series({pd.Timestamp(k + "-01"): float(v) for k, v in REAL.items()})
NOV = pd.Timestamp("2026-11-01")
REF_NOV = 72547 * (84511 + 85398 + 81970) / (90614 + 88587 + 89774)      # nov/25 × tendência a/a de ago–out


# ---------------------------------------------------------------- referência e teto
def test_referencia_e_o_mesmo_mes_do_ano_anterior_com_a_tendencia_dos_maduros():
    maduros = TOTAIS.index[TOTAIS.index <= "2026-10-01"]
    assert ac.referencia_fechamento(TOTAIS, NOV, maduros) == pytest.approx(REF_NOV)     # ~67,9 mil
    teto = ac.teto_fechamento(TOTAIS, NOV, maduros)
    assert teto == pytest.approx(REF_NOV * (1 + ac.MARGEM_TETO))                         # ~81,5 mil
    assert 56800 / 0.5624 > teto                                                         # os 101 mil passam do teto


def test_sem_ano_anterior_usa_a_media_dos_meses_maduros():
    s = TOTAIS["2026-01-01":]
    maduros = s.index[s.index <= "2026-10-01"]
    assert ac.referencia_fechamento(s, NOV, maduros) == pytest.approx(s["2026-05-01":"2026-10-01"].mean())


def test_sem_historico_nao_ha_teto():
    assert np.isnan(ac.teto_fechamento(pd.Series(dtype=float), NOV, []))
    assert np.isnan(ac.teto_fechamento(TOTAIS, NOV, []))


def test_dia_de_conferir_e_quando_a_curva_espera_85_por_cento():
    assert ac.dia_conferir(COMP_REAL, NOV) == pd.Timestamp("2026-12-15")
    assert ac.dia_conferir(None, NOV) is None


def test_fracao_mes_lancada_generaliza_a_do_mes_corrente():
    dez = ac.curva_atraso(pd.DataFrame({"dias": [10], "amostras": [1]}))               # toda amostra leva 10 dias
    leitura = pd.Timestamp("2026-11-30")
    assert ac.fracao_mes_lancada(dez, NOV, leitura) == pytest.approx(ac.fracao_chegada_mes(dez, 30, 30))
    assert ac.fracao_mes_lancada(dez, pd.Timestamp("2026-10-01"), leitura) == pytest.approx(1.0)
    assert ac.fracao_mes_lancada(None, NOV, pd.Timestamp("2026-11-15")) == pytest.approx(0.5)


# ---------------------------------------------------------------- relatório técnico mensal (cuidados)
def _fc_real():
    lin = []
    for m, v in TOTAIS.items():
        lin.append({"nivel": "segmento", "entidade_id": "A", "segmento": "A", "periodo": m, "realizado": v,
                    "prev_p10": np.nan, "prev_p50": np.nan, "prev_p90": np.nan, "potencial": np.nan})
    for m in pd.date_range("2026-12-01", periods=6, freq="MS"):
        lin.append({"nivel": "segmento", "entidade_id": "A", "segmento": "A", "periodo": m, "realizado": np.nan,
                    "prev_p10": 60000.0, "prev_p50": 76000.0, "prev_p90": 110000.0, "potencial": np.nan})
    return pd.DataFrame(lin).assign(granularidade="mes", data_corte=pd.Timestamp("2026-12-01"),
                                    versao_modelo="cliente=lgbm,segmento=media_movel_12+v1")


def _fatos_real():
    return relatorio.resumo({"forecast_consumo": _fc_real()},
                            extras={"completude": COMP_REAL, "hoje": pd.Timestamp("2026-12-01")})["fatos"]


def test_mes_incompleto_guarda_referencia_teto_e_data_de_conferir():
    inc = _fatos_real()["meses_incompletos"]
    nov = next(m for m in inc if m["mes"] == NOV)
    assert nov["final"] > 95000                                       # a conta direta da curva (~101 mil)
    assert nov["teto"] == pytest.approx(REF_NOV * (1 + ac.MARGEM_TETO))
    assert nov["acima_teto"] is True
    assert nov["conferir"] == pd.Timestamp("2026-12-15")


def test_cuidado_acima_do_teto_da_faixa_e_manda_aguardar_sem_numero_final():
    c = " ".join(cuidados(_fatos_real()))
    assert "nov/26" in c and "perto de" not in c
    assert "faixa" in c and "aguardar" in c.lower() and "15/12" in c
    assert "56,8 mil" in c and "81,5 mil" in c                         # faixa: já lançado → teto
    assert "101" not in c


def test_cuidado_abaixo_do_teto_continua_com_o_numero():
    fc = _fc_real()
    fc.loc[fc["periodo"] == NOV, "realizado"] = 40000.0              # 40 mil ÷ 56% ≈ 70 mil, abaixo do teto
    f = relatorio.resumo({"forecast_consumo": fc},
                         extras={"completude": COMP_REAL, "hoje": pd.Timestamp("2026-12-01")})["fatos"]
    c = " ".join(cuidados(f))
    assert "perto de 70,0 mil" in c and "aguardar" not in c.lower()


# ---------------------------------------------------------------- diário (T104)
def _serie_diario(nov: dict[str, float], hist: bool = True) -> pd.DataFrame:
    seg = {"c1": "Mineração", "c2": "Mineração", "c3": "Transporte"}
    cli = pd.DataFrame({"nivel": "cliente", "entidade_id": list(nov), "entidade_nome": list(nov), "cliente_id": list(nov),
                        "segmento": [seg[c] for c in nov], "periodo": NOV, "y": [float(v) for v in nov.values()]})
    s = cli.groupby("segmento", as_index=False)["y"].sum().assign(
        nivel="segmento", entidade_id=lambda d: d["segmento"], entidade_nome=lambda d: d["segmento"], cliente_id=None,
        periodo=NOV)
    return pd.concat([s[cli.columns], cli], ignore_index=True)


def _previsao() -> pd.DataFrame:
    linhas = []
    for nivel, ent, seg, p in (("segmento", "Mineração", "Mineração", 200.0), ("segmento", "Transporte", "Transporte", 100.0),
                               ("cliente", "c1", "Mineração", 100.0), ("cliente", "c2", "Mineração", 100.0),
                               ("cliente", "c3", "Transporte", 100.0)):
        linhas.append({"nivel": nivel, "entidade_id": ent, "entidade_nome": ent, "cliente_id": ent if nivel == "cliente" else None,
                       "segmento": seg, "granularidade": "mes", "periodo": NOV, "realizado": None, "prev_p10": 0.8 * p,
                       "prev_p50": p, "prev_p90": 1.5 * p, "potencial": None, "potencial_p10": None, "potencial_p90": None,
                       "data_corte": pd.Timestamp("2026-11-01"), "versao_modelo": "theta+abc"})
    return pd.DataFrame(linhas)


def _historico(nov25=300.0, tendencia=1.0) -> pd.Series:
    """Total mensal de ago/25 a out/26 (formato de `total_mensal`): 300/mês, ago–out/26 × `tendencia`."""
    s = pd.Series(300.0, index=pd.date_range("2025-08-01", "2026-10-01", freq="MS"))
    s[pd.Timestamp("2025-11-01")] = nov25
    s[pd.date_range("2026-08-01", "2026-10-01", freq="MS")] *= tendencia
    return s


def test_sql_total_mensal_agrega_por_mes():
    sql = ac.sql_total_mensal(NOV)
    assert "GROUP BY ano, mes" in sql and "2025-10-01" in sql


def test_total_mensal_vira_serie_por_periodo():
    t = ac.total_mensal(pd.DataFrame({"ano": [2026, 2026], "mes": [9, 10], "amostras": [5, 7]}))
    assert t[pd.Timestamp("2026-10-01")] == 7 and t.index.is_monotonic_increasing


def test_diario_acima_do_teto_nao_projeta_numero():
    """Leitura de 30/11 com 10 dias de atraso: fração 2/3, realizado 270 → projeção 405, contra teto 300 × 1,2 = 360."""
    dez = ac.curva_atraso(pd.DataFrame({"dias": [10], "amostras": [1]}))
    serie = _serie_diario({"c1": 90, "c2": 90, "c3": 90})
    d = ac.acompanhamento_diario(serie, _previsao(), pd.Timestamp("2026-11-30"), curva_atraso=dez,
                                 historico=_historico())
    assert d["projecao_mes"].isna().all()
    assert (d["situacao"] != "acima").all()                       # acima da faixa vinha só da projeção inflada
    assert aprovado(validar("acompanhamento_diario", d))
    sem = ac.acompanhamento_diario(serie, _previsao(), pd.Timestamp("2026-11-30"), curva_atraso=dez)
    assert sem.set_index("entidade_id").at["total", "projecao_mes"] == pytest.approx(405)


def test_diario_abaixo_do_teto_mantem_a_projecao():
    dez = ac.curva_atraso(pd.DataFrame({"dias": [10], "amostras": [1]}))
    d = ac.acompanhamento_diario(_serie_diario({"c1": 66, "c2": 66, "c3": 66}), _previsao(), pd.Timestamp("2026-11-30"),
                                 curva_atraso=dez, historico=_historico())
    assert d.set_index("entidade_id").at["total", "projecao_mes"] == pytest.approx(297)


def test_diario_acima_do_teto_mantem_abaixo_e_acima_certos():
    """Sem projeção, `abaixo` continua valendo (a projeção inflada já está abaixo de p10) e `acima` só com o realizado
    já acima de p90."""
    dez = ac.curva_atraso(pd.DataFrame({"dias": [10], "amostras": [1]}))
    d = ac.acompanhamento_diario(_serie_diario({"c1": 160, "c2": 50, "c3": 90}), _previsao(),
                                 pd.Timestamp("2026-11-30"), curva_atraso=dez, historico=_historico()).set_index("entidade_id")
    assert d["projecao_mes"].isna().all()
    assert d.at["c1", "situacao"] == "acima"                      # 160 já lançado > p90 150
    assert d.at["c2", "situacao"] == "abaixo"                     # 50 ÷ 2/3 = 75 < p10 80


def test_executivo_mostra_aguardar_quando_o_diario_nao_projeta():
    dez = ac.curva_atraso(pd.DataFrame({"dias": [10], "amostras": [1]}))
    d = ac.acompanhamento_diario(_serie_diario({"c1": 90, "c2": 90, "c3": 90}), _previsao(), pd.Timestamp("2026-11-30"),
                                 curva_atraso=dez, historico=_historico())
    out = rx._diario(d, {"Mineração": 0, "Transporte": 1}, {"c1": 0, "c2": 1, "c3": 2})
    assert out["semproj"] is True
    from src.serving import relatorio_executivo_js
    js = " ".join(v for v in vars(relatorio_executivo_js).values() if isinstance(v, str))
    assert "d.semproj" in js and "aguardar" in js
