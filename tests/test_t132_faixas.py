"""T132: faixas p10–p90 que abrem com o horizonte até 12 meses nos três níveis (cliente, segmento, total).

Resíduos sintéticos crescendo com o horizonte (desvio ∝ √h): o backtest mede h1–h6 e a previsão vai até h12.
"""
import json

import numpy as np
import pandas as pd
import pytest

from src.models import calibracao


def _cob(p, novo):
    return float(((p["y"] >= novo["yhat_lo"]) & (p["y"] <= novo["yhat_hi"])).mean())


def _largura(novo):
    return (novo["yhat_hi"] - novo["yhat_lo"]).to_numpy()


# ---------------------------------------------------------------- cliente: previsão zero não entra na calibração
def clientes_com_zeros(n=24_000, seed=0):
    """Como o LightGBM do cliente: 70% das linhas com previsão 0 (y = 0, faixa [0, 0]) e o resto com faixa bruta
    larga demais (cobre ~95%)."""
    rng = np.random.default_rng(seed)
    zero = rng.random(n) < 0.7
    yhat = np.where(zero, 0.0, rng.uniform(0.2, 50.0, n))
    y = np.where(zero, 0.0, yhat * rng.lognormal(0, 0.5, n))
    return pd.DataFrame({"nivel": "cliente", "horizonte": 1, "modelo": "lgbm", "y": y, "yhat": yhat,
                         "yhat_lo": yhat * 0.35, "yhat_hi": yhat * 2.6})


def test_cliente_previsao_zero_nao_aperta_a_faixa_das_pequenas():
    """Em 02/12 a faixa de volume mais baixa do cliente tinha s ≈ 0 (o quantil 0,8 do escore caía nas linhas com
    previsão 0, que acertam por construção) e a cobertura medida (só previsão > 0) ia a 54%."""
    p = clientes_com_zeros()
    cal = calibracao.fatores(p)
    assert (cal["s"] > 0.3).all(), cal[["faixa", "s"]]
    novo = calibracao.aplicar(p.drop(columns="y"), cal)
    pos = p["yhat"] > 0
    assert 0.77 < _cob(p[pos], novo[pos]) < 0.83
    for f, g in calibracao.cobertura(p.assign(yhat_lo=novo["yhat_lo"], yhat_hi=novo["yhat_hi"])).iterrows():
        assert 0.77 < g["cobertura_calibrada"] < 0.83
    assert (novo.loc[~pos, ["yhat_lo", "yhat_hi"]] == 0).all(axis=None)     # previsão 0 segue com faixa [0, 0]


# ---------------------------------------------------------------- segmento: modelo sem faixa (razão), h1–h6 → h12
def segmentos(n_seg=30, n_orig=40, horizontes=range(1, 7), seed=1, sig=0.12):
    rng = np.random.default_rng(seed)
    linhas = []
    for o in range(n_orig):
        for h in horizontes:
            for s in range(n_seg):
                base = 50.0 * (1 + s % 5)
                linhas.append({"nivel": "segmento", "modelo": "media_movel_12", "id": f"S{s}", "origem": o,
                               "periodo": o + h, "horizonte": h, "yhat": base,
                               "y": base * rng.lognormal(0, sig * np.sqrt(h))})
    return pd.DataFrame(linhas)


def test_segmento_ganha_faixa_ate_h12_e_ela_abre_com_o_horizonte():
    cal = calibracao.fatores(segmentos())
    assert cal["horizonte"].max() == 6
    fut = pd.DataFrame({"nivel": "segmento", "modelo": "media_movel_12", "id": "S0", "horizonte": range(1, 13),
                        "yhat": 100.0})
    novo = calibracao.aplicar(fut, cal)
    assert novo[["yhat_lo", "yhat_hi"]].notna().all(axis=None)               # antes: sem faixa de h7 em diante
    lar = _largura(novo)
    assert (np.diff(lar) >= -1e-9).all() and (np.diff(lar[5:]) > 0).all()   # nunca estreita; abre depois de h6
    assert (novo["yhat_lo"] < 100).all() and (novo["yhat_hi"] > 100).all()


def test_extensao_do_segmento_acerta_a_cobertura_de_h7_a_h12():
    """Calibrado só em h1–h6, a extensão por √h dá ~80% em h7–h12 quando o erro cresce como √h."""
    cal = calibracao.fatores(segmentos())
    longe = segmentos(horizontes=range(7, 13), seed=2)
    novo = calibracao.aplicar(longe.drop(columns="y"), cal)
    for h, g in longe.groupby("horizonte"):
        assert 0.72 < _cob(g, novo.loc[g.index]) < 0.88, h


def test_razao_medida_nao_estreita_com_o_horizonte():
    """Ruído de amostra pode estreitar a razão de um horizonte para o seguinte; a tabela segue o mais largo."""
    p = segmentos(n_orig=8, seed=5, sig=0.05)
    cal = calibracao.fatores(p, min_n=30).sort_values("horizonte")
    assert (np.diff(cal["q_lo"]) <= 1e-12).all() and (np.diff(cal["q_hi"]) >= -1e-12).all()


# ---------------------------------------------------------------- cliente: modelo com faixa (fator), h1–h6 → h12
def com_faixa(horizontes=range(1, 7), n=4000, seed=3):
    """Faixa bruta de quantis que já abre com o horizonte (como a do LightGBM), estreita demais (cobre ~50%)."""
    rng = np.random.default_rng(seed)
    linhas = []
    for h in horizontes:
        yhat = rng.uniform(5, 50, n)
        sd = 0.25 * np.sqrt(h)
        linhas.append(pd.DataFrame({"nivel": "cliente", "modelo": "lgbm", "horizonte": h, "yhat": yhat,
                                    "y": yhat * rng.lognormal(0, sd, n),
                                    "yhat_lo": yhat * np.exp(-0.67 * sd), "yhat_hi": yhat * np.exp(0.67 * sd)}))
    return pd.concat(linhas, ignore_index=True)


def test_fator_estende_para_h7_a_h12_sem_degenerar():
    cal = calibracao.fatores(com_faixa(), faixas={})
    longe = com_faixa(horizontes=range(7, 13), seed=4)
    novo = calibracao.aplicar(longe.drop(columns="y"), cal)
    assert (novo["yhat_lo"] > 0.2 * novo["yhat"]).all()                    # p10 não cai a ~0
    assert (novo["yhat_hi"] < 5 * novo["yhat"]).all()                      # p90 não infla
    for h, g in longe.groupby("horizonte"):
        assert 0.72 < _cob(g, novo.loc[g.index]) < 0.88, h
    rel = (novo.groupby(longe["horizonte"]).apply(lambda d: ((d["yhat_hi"] - d["yhat_lo"]) / d["yhat"]).mean()))
    assert rel.is_monotonic_increasing


def test_estender_e_idempotente_e_marca_as_linhas_sem_medida():
    cal = calibracao.fatores(segmentos())
    ext = calibracao.estender(cal)
    assert sorted(ext["horizonte"].unique()) == list(range(1, 13))
    novas = ext[ext["horizonte"] > 6]
    assert (novas["n"] == 0).all() and novas["cobertura_depois"].isna().all()
    assert len(calibracao.estender(ext)) == len(ext)


# ---------------------------------------------------------------- total: fatores por horizonte (√h), não fixos
def totais_sinteticos(n_orig=60, h=6, seed=6):
    rng = np.random.default_rng(seed)
    linhas = []
    for o in range(n_orig):
        for hh in range(1, h + 1):
            linhas.append({"nivel": "total", "modelo": "media_movel_12", "id": "total", "origem": o,
                           "periodo": o + hh, "horizonte": hh, "yhat": 1000.0,
                           "y": 1000.0 * rng.lognormal(0.01, 0.04 * np.sqrt(hh))})
    return pd.DataFrame(linhas)


def test_total_tem_fator_por_horizonte_ate_12_que_abre():
    tot = totais_sinteticos()
    cal = calibracao.fatores(tot, min_n=12).sort_values("horizonte")
    assert list(cal["horizonte"]) == list(range(1, 13))                    # antes: uma linha (horizonte 0)
    assert (np.diff(cal["q_lo"]) < 0).all() and (np.diff(cal["q_hi"]) > 0).all()
    assert (cal["q_hi"] - cal["q_lo"]).iat[-1] > 2 * (cal["q_hi"] - cal["q_lo"]).iat[0]
    novo = calibracao.aplicar(tot.drop(columns="y"), cal)
    assert 0.75 < _cob(tot, novo) < 0.85
    longe = totais_sinteticos(h=12, seed=7)
    longe = longe[longe["horizonte"] > 6]
    novo = calibracao.aplicar(longe.drop(columns="y"), cal)
    assert 0.7 < _cob(longe, novo) < 0.9


def test_tabela_antiga_do_total_com_horizonte_zero_segue_valendo():
    cal = pd.DataFrame([{"modelo": "m", "nivel": "total", "horizonte": 0, "faixa": 0, "modo": "razao",
                         "s": np.nan, "q_lo": 0.79, "q_hi": 1.09, "n": 36}])
    fut = pd.DataFrame({"nivel": "total", "modelo": "m", "horizonte": [1, 7, 12], "yhat": 100.0})
    novo = calibracao.aplicar(fut, cal)
    assert np.allclose(novo["yhat_lo"], 79.0) and np.allclose(novo["yhat_hi"], 109.0)


def test_cobertura_por_nivel_e_horizonte_so_com_previsao_positiva():
    p = pd.DataFrame({"nivel": ["cliente"] * 4 + ["total"] * 2, "horizonte": [1, 1, 1, 2, 1, 1],
                      "y": [5, 0, 9, 1, 100, 100], "yhat": [4, 0, 4, 1, 90, 120],
                      "yhat_lo": [3, 0, 3, 0, 80, 105], "yhat_hi": [6, 0, 6, 2, 110, 130]})
    c = calibracao.cobertura(p).set_index(["nivel", "horizonte"])["cobertura_calibrada"]
    assert c[("cliente", 1)] == 0.5 and c[("cliente", 2)] == 1.0 and c[("total", 0)] == 0.5


# ---------------------------------------------------------------- relatórios: total por horizonte
def test_relatorio_tecnico_usa_o_fator_do_horizonte_de_cada_mes():
    from src.serving import relatorio
    corte = pd.Timestamp("2026-12-01")
    idx = pd.date_range("2026-10-01", periods=8, freq="MS")
    tot = pd.DataFrame({"prev_p50": 100.0, "prev_p10": 50.0, "prev_p90": 150.0}, index=idx)
    cal = pd.DataFrame({"modelo": "m", "nivel": "total", "horizonte": [1, 2, 3], "faixa": 0, "modo": "razao",
                        "q_lo": [0.95, 0.9, 0.85], "q_hi": [1.05, 1.1, 1.15]})
    out = relatorio._faixa_total_calibrada(tot, corte, cal)
    assert np.allclose(out.loc[:"2026-11-01", "prev_p10"], 50.0)            # passado intocado
    p10, p90 = out.loc["2026-12-01":, "prev_p10"].to_numpy(), out.loc["2026-12-01":, "prev_p90"].to_numpy()
    assert np.allclose(p10[:3], [95, 90, 85]) and np.allclose(p90[:3], [105, 110, 115])
    assert (np.diff(p10[2:]) < 0).all() and (np.diff(p90[2:]) > 0).all()    # além do h3 medido, segue abrindo
    assert np.isclose(p10[3], 100 * 0.85 ** np.sqrt(4 / 3))


def test_executivo_leva_o_fator_por_horizonte_e_o_js_le_o_do_mes():
    from src.serving import relatorio_executivo as rx
    from src.serving import relatorio_executivo_js as js
    cal = pd.DataFrame({"modelo": "m", "nivel": "total", "horizonte": [2, 1], "faixa": 0, "modo": "razao",
                        "q_lo": [0.9, 0.95], "q_hi": [1.1, 1.05]})
    fx = rx.faixa_total(cal)
    assert fx[:2] == [[0.95, 1.05], [0.9, 1.1]] and len(fx) == calibracao.H_MAX
    assert all(a[0] >= b[0] and a[1] <= b[1] for a, b in zip(fx, fx[1:]))
    antiga = cal.iloc[:1].assign(horizonte=0, q_lo=0.79, q_hi=1.09)
    assert rx.faixa_total(antiga) == [[0.79, 1.09]]
    fonte = js.JS if hasattr(js, "JS") else json.dumps([v for v in vars(js).values() if isinstance(v, str)])
    assert "faixa_total[Math.min(" in fonte


# ---------------------------------------------------------------- backtest: adotado fixo e cobertura do total por h
def test_avaliar_com_adotados_fixos_e_total_por_horizonte():
    from src.pipeline import backtest_fabric as bf
    seg = segmentos(n_seg=6, n_orig=8)
    seg = seg.assign(periodo=pd.Timestamp("2025-01-01") + pd.to_timedelta(seg["periodo"] * 31, "D"),
                     origem=pd.Timestamp("2025-01-01") + pd.to_timedelta(seg["origem"] * 31, "D"), segmento=seg["id"])
    seg["periodo"] = seg["periodo"].dt.to_period("M").dt.to_timestamp()
    seg["origem"] = seg["origem"].dt.to_period("M").dt.to_timestamp()
    outro = seg.assign(modelo="media_movel_3", yhat=seg["yhat"] * 1.3)
    prev = pd.concat([seg, outro], ignore_index=True)
    res = bf.avaliar(prev, pd.Timestamp("2026-01-01"), h=6, fixos={"segmento": "media_movel_12"})
    assert res["vencedores"].set_index("nivel")["modelo"].to_dict() == {"segmento": "media_movel_12"}
    cob = res["cobertura_calibrada"]
    assert set(cob.loc[cob["nivel"] == "total", "horizonte"]) == {0}     # 6 pares por horizonte: mede junto
    tot = res["calibracao"][res["calibracao"]["nivel"] == "total"]
    assert sorted(tot["horizonte"]) == list(range(1, 13))


@pytest.mark.parametrize("h", [1, 6, 12])
def test_prever_produz_faixa_em_todo_horizonte(h):
    from src.pipeline import backtest_fabric as bf
    cal = calibracao.fatores(segmentos())
    meses = pd.date_range("2023-01-01", periods=36, freq="MS")
    s = pd.DataFrame({"id": "S0", "periodo": meses, "y": 100.0 + np.arange(36) % 7, "segmento": "S0"})
    p = bf.prever(s, "media_movel_12", 12, cal, nivel="segmento")
    linha = p.iloc[h - 1]
    assert linha["yhat_lo"] < linha["yhat"] < linha["yhat_hi"]
