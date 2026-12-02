"""T126: o teto de sanidade do fechamento (D45, T121) também vale para a série que entra nos modelos.

Caso real (rodada de 01/12/2026): a curva dizia ~56% de novembro lançado e `completar` mandava ~102 mil para os
modelos (y ÷ fração, sem limite), contra um teto de ~81,6 mil; a média de 12 meses do total saía +3,9% acima da dos
12 meses fechados. Agora o total, os segmentos e os clientes passam pelo teto (cliente limitado pelo total).
"""
import numpy as np
import pandas as pd
import pytest

from src.pipeline import acompanhamento as ac
from src.pipeline import dev

# curva de completude real (completude.parquet de 24/11/2026) e total mensal do técnico de 01/12/2026
COMP_REAL = pd.DataFrame({"dias": [0, 7, 15, 30, 45, 60, 90],
                          "fracao": [0.540591, 0.718098, 0.847251, 0.932533, 0.962626, 0.978584, 0.990410]})
REAL = {"2025-05": 94396, "2025-06": 88454, "2025-07": 92891, "2025-08": 90614, "2025-09": 88587, "2025-10": 89774,
        "2025-11": 72547, "2025-12": 62373, "2026-01": 63004, "2026-02": 60836, "2026-03": 71515, "2026-04": 69322,
        "2026-05": 80976, "2026-06": 84358, "2026-07": 86977, "2026-08": 84511, "2026-09": 85398, "2026-10": 81970,
        "2026-11": 56800}
TOTAIS = pd.Series({pd.Timestamp(k + "-01"): float(v) for k, v in REAL.items()})
CORTE = pd.Timestamp("2026-12-01")
LEITURA = pd.Timestamp("2026-12-01")
NOV, OUT = pd.Timestamp("2026-11-01"), pd.Timestamp("2026-10-01")

# curva sintética que "dobra" o mês: 50% lançado no fechamento
CURVA_DOBRA = pd.DataFrame({"dias": [0, 7, 15, 30, 45, 60, 90], "fracao": [0.5, 0.7, 0.85, 0.94, 0.97, 0.98, 1.0]})


def _serie(totais: pd.Series, partes: dict[str, tuple[str, float]], equip: bool = True) -> pd.DataFrame:
    """Série no formato de `dev.series_mensais`: clientes {id: (segmento, participação)} somando `totais`; segmento =
    soma dos clientes; um equipamento por cliente com o mesmo y."""
    linhas = []
    for cid, (seg, p) in partes.items():
        for m, v in totais.items():
            linhas.append({"nivel": "cliente", "entidade_id": cid, "entidade_nome": cid, "cliente_id": cid,
                           "segmento": seg, "periodo": m, "y": float(v) * p})
            if equip:
                linhas.append({"nivel": "equipamento", "entidade_id": f"e{cid}", "entidade_nome": f"equip e{cid}",
                               "cliente_id": cid, "segmento": seg, "periodo": m, "y": float(v) * p})
    s = pd.DataFrame(linhas)
    seg = (s[s["nivel"] == "cliente"].groupby(["segmento", "periodo"], as_index=False)["y"].sum()
           .assign(nivel="segmento", entidade_id=lambda x: x["segmento"], entidade_nome=lambda x: x["segmento"],
                   cliente_id=None))
    return pd.concat([seg, s], ignore_index=True)[["nivel", "entidade_id", "entidade_nome", "cliente_id", "segmento",
                                                   "periodo", "y"]]


def _soma(s: pd.DataFrame, nivel: str, mes) -> float:
    return float(s.loc[(s["nivel"] == nivel) & (s["periodo"] == pd.Timestamp(mes)), "y"].sum())


def _teto_real() -> float:
    maduros = TOTAIS.index[TOTAIS.index <= OUT]
    return ac.teto_fechamento(TOTAIS, NOV, maduros)


# ---------------------------------------------------------------- caso real de 01/12/2026
def test_caso_real_novembro_entra_no_teto_e_nao_nos_102_mil():
    s = _serie(TOTAIS, {"A": ("S1", 0.6), "B": ("S2", 0.4)})
    sem = ac.completar(s, CORTE, COMP_REAL, LEITURA, teto=False)
    com = ac.completar(s, CORTE, COMP_REAL, LEITURA)
    teto = _teto_real()                                                     # ~81,5 mil
    assert _soma(sem, "cliente", NOV) > 95_000                              # o comportamento antigo: ~99 mil
    for nivel in ("cliente", "segmento", "equipamento"):
        assert _soma(com, nivel, NOV) == pytest.approx(teto, rel=1e-6)
    # outubro (~94% lançado) fica abaixo do teto dele: só a curva
    assert _soma(com, "cliente", OUT) == pytest.approx(_soma(sem, "cliente", OUT))
    assert _soma(com, "cliente", OUT) > 81970
    # a média de 12 meses do total que entra nos modelos deixa de passar a dos 12 meses fechados em +3,9%
    ult12 = pd.date_range("2025-12-01", NOV, freq="MS")
    media = lambda x: np.mean([_soma(x, "cliente", m) for m in ult12])
    fechados = TOTAIS[pd.date_range("2025-11-01", OUT, freq="MS")].mean()
    assert media(sem) / fechados - 1 > 0.035
    assert media(com) / fechados - 1 < 0.02


def test_log_mes_a_mes_com_fracao_fator_e_corte():
    s = _serie(TOTAIS, {"A": ("S1", 0.6), "B": ("S2", 0.4)})
    log = ac.log_completude(s, CORTE, COMP_REAL, LEITURA)
    assert list(log.columns) == ac.COLUNAS_LOG
    log = log.set_index("mes")
    assert NOV in log.index and OUT in log.index
    assert log.at[NOV, "fracao"] == pytest.approx(np.interp(1, COMP_REAL["dias"], COMP_REAL["fracao"]) / 0.990410)
    assert log.at[NOV, "fator_curva"] == pytest.approx(1 / log.at[NOV, "fracao"])
    assert bool(log.at[NOV, "cortou"]) and not bool(log.at[OUT, "cortou"])
    assert log.at[NOV, "fator"] == pytest.approx(_teto_real() / 56800)
    assert log.at[NOV, "total_modelo"] == pytest.approx(_teto_real())
    assert log.at[OUT, "fator"] == pytest.approx(log.at[OUT, "fator_curva"])
    txt = ac.texto_log_completude(log.reset_index())
    assert len(txt) == len(log) and "2026-11" in txt[-1] and "teto cortou" in txt[-1]
    assert "teto cortou" not in [t for t in txt if "2026-10" in t][0]


# ---------------------------------------------------------------- série sintética
MESES = pd.date_range("2024-11-01", NOV, freq="MS")


def test_curva_que_dobra_o_mes_fica_no_teto():
    """Série plana de 100/mês; leitura no fechamento de novembro (50% pela curva → ×2). Entrada ≤ teto (120)."""
    tot = pd.Series(100.0, index=MESES)
    s = _serie(tot, {"A": ("S1", 0.5), "B": ("S2", 0.5)})
    leitura = NOV + pd.offsets.MonthEnd(0)
    assert ac.fatores_completude([NOV], CURVA_DOBRA, leitura)[NOV] == pytest.approx(2.0)
    c = ac.completar(s, CORTE, CURVA_DOBRA, leitura)
    teto = 100 * (1 + ac.MARGEM_TETO)
    assert _soma(c, "cliente", NOV) <= teto + 1e-9
    assert _soma(c, "cliente", NOV) == pytest.approx(teto)
    assert _soma(c, "segmento", NOV) == pytest.approx(teto)
    # outubro (30 dias, 94%) passa: 100/0,94 = 106 < 120
    assert _soma(c, "cliente", OUT) == pytest.approx(100 / 0.94)
    # meses maduros e o mês do corte em diante não mudam
    assert _soma(c, "cliente", "2026-06-01") == pytest.approx(100)


def test_sem_teto_vinculante_e_igual_ao_comportamento_antigo():
    """Novembro com só metade observada: ×2 dá 100, abaixo do teto. Nada muda em relação ao T63."""
    tot = pd.Series(100.0, index=MESES)
    tot[NOV] = 50.0
    s = _serie(tot, {"A": ("S1", 0.5), "B": ("S2", 0.5)})
    leitura = NOV + pd.offsets.MonthEnd(0)
    pd.testing.assert_frame_equal(ac.completar(s, CORTE, CURVA_DOBRA, leitura),
                                  ac.completar(s, CORTE, CURVA_DOBRA, leitura, teto=False))
    log = ac.log_completude(s, CORTE, CURVA_DOBRA, leitura).set_index("mes")
    assert not log["cortou"].any()


def test_observado_ja_acima_do_teto_fica_como_esta():
    """O teto nunca reduz o observado: fator mínimo 1."""
    tot = pd.Series(100.0, index=MESES)
    tot[NOV] = 150.0                                                        # já passa de 120
    s = _serie(tot, {"A": ("S1", 0.5), "B": ("S2", 0.5)})
    c = ac.completar(s, CORTE, CURVA_DOBRA, NOV + pd.offsets.MonthEnd(0))
    assert _soma(c, "cliente", NOV) == pytest.approx(150)
    assert _soma(c, "segmento", NOV) == pytest.approx(150)


def test_segmento_pelo_proprio_teto_cliente_pelo_total():
    """Segmento S2 (cliente B) com nov/25 baixo: o teto dele corta antes do total. O segmento S2 fica no teto dele;
    cliente e equipamento ficam com o fator do total (= curva, que não passou do teto do total)."""
    a = pd.Series(100.0, index=MESES)
    b = pd.Series(100.0, index=MESES)
    b[pd.Timestamp("2025-11-01")] = 60.0                                    # teto do S2 = 60 × 1,2 = 72
    a[NOV], b[NOV] = 30.0, 60.0                                             # ×2: A = 60, B = 120 (> 72); total 180
    linhas = []
    for cid, seg, y in (("A", "S1", a), ("B", "S2", b)):
        for nivel, eid in (("cliente", cid), ("equipamento", "e" + cid), ("segmento", seg)):
            for m, v in y.items():
                linhas.append({"nivel": nivel, "entidade_id": eid, "entidade_nome": eid,
                               "cliente_id": None if nivel == "segmento" else cid, "segmento": seg,
                               "periodo": m, "y": v})
    s = pd.DataFrame(linhas)
    leitura = NOV + pd.offsets.MonthEnd(0)
    c = ac.completar(s, CORTE, CURVA_DOBRA, leitura)
    sel = lambda nivel, eid: float(c.loc[(c["nivel"] == nivel) & (c["entidade_id"] == eid)
                                         & (c["periodo"] == NOV), "y"].iat[0])
    # total: teto = 160 × 1,2 = 192 ≥ 180: o total não corta
    log = ac.log_completude(s, CORTE, CURVA_DOBRA, leitura).set_index("mes")
    assert not bool(log.at[NOV, "cortou"]) and log.at[NOV, "segmentos_cortados"] == "S2"
    assert sel("segmento", "S2") == pytest.approx(72)
    assert sel("cliente", "B") == pytest.approx(120) and sel("equipamento", "eB") == pytest.approx(120)
    assert sel("segmento", "S1") == pytest.approx(60) and sel("cliente", "A") == pytest.approx(60)


def test_nivel_total_usa_o_fator_do_total():
    tot = pd.Series(100.0, index=MESES)
    s = pd.DataFrame({"nivel": "total", "entidade_id": "total", "segmento": "TODOS", "periodo": MESES,
                      "y": tot.to_numpy()})
    c = ac.completar(s, CORTE, CURVA_DOBRA, NOV + pd.offsets.MonthEnd(0))
    assert _soma(c, "total", NOV) == pytest.approx(120)


def test_sem_curva_nada_muda():
    s = _serie(TOTAIS, {"A": ("S1", 1.0)})
    assert ac.completar(s, CORTE, None) is s
    assert ac.log_completude(s, CORTE, None).empty


def test_gerar_manda_ao_modelo_a_serie_com_teto():
    """dev.gerar: o p50 ingênuo sazonal de nov/27 do segmento = nov/26 que entrou no modelo (já no teto)."""
    s = _serie(TOTAIS, {"A": ("S1", 0.6), "B": ("S2", 0.4)}, equip=False)
    out = dev.gerar(s, CORTE, h=12, n_boot=5, completude=COMP_REAL, leitura=LEITURA, churn_modelo=None)
    fc = out["forecast_consumo"]
    prox = fc[(fc["nivel"] == "segmento") & (fc["periodo"] == pd.Timestamp("2027-11-01"))]
    assert prox["prev_p50"].sum() == pytest.approx(_teto_real(), rel=1e-6)
    # o realizado publicado continua o observado
    real = fc[(fc["nivel"] == "segmento") & (fc["periodo"] == NOV)]["realizado"].sum()
    assert real == pytest.approx(56800)
