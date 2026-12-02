"""T66: calibração do cliente por faixa de volume, faixa do total calibrada no total e G5 na cobertura calibrada."""
import numpy as np
import pandas as pd

from src.models import calibracao
from src.serving import contrato as ct


def clientes(n=6000, seed=0):
    """Três faixas de volume com dispersão relativa muito diferente (pequeno é ruidoso), modelo sem faixa."""
    rng = np.random.default_rng(seed)
    yhat = np.repeat([2.0, 20.0, 200.0], n // 3)
    disp = np.repeat([1.5, 0.4, 0.1], n // 3)
    y = yhat * np.exp(rng.normal(0, disp))
    return pd.DataFrame({"nivel": "cliente", "horizonte": 1, "modelo": "mm3", "y": y, "yhat": yhat})


def test_faixa_de_volume_acerta_cobertura_em_cada_faixa_e_sem_teto():
    p = clientes()
    cal = calibracao.fatores(p)
    assert set(cal["faixa"]) == {1, 2, 3} and cal["vol_max"].notna().sum() == 2
    assert (cal["cobertura_depois"].between(0.77, 0.83)).all()
    q = cal.sort_values("faixa")
    assert q["q_hi"].iat[0] / q["q_lo"].iat[0] > 5 * q["q_hi"].iat[2] / q["q_lo"].iat[2]   # faixa pequena bem mais larga
    assert q["q_hi"].iat[0] > 3.0                                                         # sem teto fixo

    novo = calibracao.aplicar(p.drop(columns="y"), cal)
    dentro = (p["y"] >= novo["yhat_lo"]) & (p["y"] <= novo["yhat_hi"])
    for _, g in p.groupby("yhat"):
        assert 0.77 < dentro[g.index].mean() < 0.83                                       # cobertura por faixa na aplicação


def test_sem_faixa_para_outros_niveis_e_tabela_antiga():
    p = clientes().assign(nivel="segmento")
    cal = calibracao.fatores(p)
    assert (cal["faixa"] == 0).all() and cal["vol_max"].isna().all()
    antiga = cal.drop(columns=["faixa", "vol_max"])
    a, b = calibracao.aplicar(p.drop(columns="y"), cal), calibracao.aplicar(p.drop(columns="y"), antiga)
    assert np.allclose(a["yhat_hi"], b["yhat_hi"])


def test_celula_ausente_nao_desloca_as_bordas():
    """Tabela sem a faixa 2 (poucas amostras): as faixas 1 e 3 seguem achando a sua célula pelas bordas."""
    cal = pd.DataFrame({"modelo": "mm3", "nivel": "cliente", "horizonte": 1, "faixa": [1, 3],
                        "vol_min": [np.nan, 50.0], "vol_max": [5.0, np.nan], "modo": "razao", "s": np.nan,
                        "q_lo": [0.1, 0.9], "q_hi": [4.0, 1.1], "n": 100})
    p = pd.DataFrame({"nivel": "cliente", "horizonte": 1, "modelo": "mm3", "yhat": [2.0, 20.0, 200.0]})
    novo = calibracao.aplicar(p, cal)
    assert np.isclose(novo["yhat_hi"].iat[0], 8.0) and np.isclose(novo["yhat_lo"].iat[0], 0.2)
    assert novo[["yhat_lo", "yhat_hi"]].iloc[1].isna().all()          # faixa 2 sem célula: segue sem faixa (prever usa o p50)
    assert np.isclose(novo["yhat_hi"].iat[2], 220.0) and np.isclose(novo["yhat_lo"].iat[2], 180.0)


def totais(n_orig=12, h=6, seed=1):
    rng = np.random.default_rng(seed)
    linhas = []
    for o in range(n_orig):
        for hh in range(1, h + 1):
            for s in ("A", "B", "C"):
                base = 100.0 * (1 + "ABC".index(s))
                linhas.append({"nivel": "segmento", "id": s, "modelo": "theta", "origem": o, "periodo": o + hh,
                               "horizonte": hh, "yhat": base, "y": base * rng.lognormal(0, 0.15 * hh)})
    return pd.DataFrame(linhas)


def test_total_calibrado_no_proprio_total_e_juntando_horizontes():
    prev = totais()
    tot = calibracao.agregar_total(prev, "theta")
    assert set(tot["nivel"]) == {"total"} and len(tot) == 12 * 6
    assert np.isclose(tot["yhat"].iat[0], 600.0)
    cal = calibracao.fatores(tot)
    # T132: os horizontes juntos estimam um modelo só, que dá uma razão por horizonte (1 a 12)
    assert set(cal["nivel"]) == {"total"} and list(cal["horizonte"]) == list(range(1, calibracao.H_MAX + 1))
    novo = calibracao.aplicar(tot.drop(columns="y"), cal)
    assert ((tot["y"] >= novo["yhat_lo"]) & (tot["y"] <= novo["yhat_hi"])).mean() > 0.75
    # mais estreita que somar as faixas dos segmentos (erros dos segmentos não andam juntos)
    seg = calibracao.fatores(prev[prev["nivel"] == "segmento"], min_n=10)
    soma = calibracao.aplicar(prev.drop(columns="y"), seg).groupby(["origem", "periodo"])[["yhat_lo", "yhat_hi"]].sum()
    assert (novo["yhat_hi"] - novo["yhat_lo"]).mean() < (soma["yhat_hi"] - soma["yhat_lo"]).mean()


def test_total_ignora_origem_com_segmento_faltando():
    prev = totais(n_orig=3)
    prev = prev.drop(prev[(prev["id"] == "C") & (prev["origem"] == 0)].index)
    tot = calibracao.agregar_total(prev, "theta")
    assert not (tot["origem"] == 0).any()


def cob(**kw):
    return pd.DataFrame({"nivel": ["segmento", "cliente", "total"], "horizonte": [1, 1, 0],
                         "cobertura_calibrada": [0.80, kw.get("cli", 0.82), 0.78]})


def test_g5_le_cobertura_calibrada_do_adotado():
    bm = pd.DataFrame([{"kpi": "consumo_real", "modelo": "lgbm", "nivel": "cliente", "segmento": "todos", "horizonte": 1,
                        "data_corte": pd.Timestamp("2026-10-01"), "versao_modelo": "v", "n": 10, "wape": .2, "mae": 1.0,
                        "bias_pct": 0.0, "smape": .1, "cobertura": 0.40}])
    bruto = ct.validar("backtest_metricas", bm)
    assert any(r["gate"] == "G5" and not r["ok"] for r in bruto)                   # sem a calibrada, lê a bruta
    ok = ct.validar("backtest_metricas", bm, cobertura_calibrada=cob())
    g5 = [r for r in ok if r["gate"] == "G5"]
    assert len(g5) == 1 and g5[0]["ok"] and "cobertura_calibrada" in g5[0]["alvo"]
    ruim = [r for r in ct.validar("backtest_metricas", bm, cobertura_calibrada=cob(cli=0.93)) if r["gate"] == "G5"]
    assert not ruim[0]["ok"] and "1/3" in ruim[0]["detalhe"]
    assert ct.aprovado(ct.validar("backtest_metricas", bm, cobertura_calibrada=cob(cli=0.93)))   # G5 segue aviso


def test_empate_em_zero_nao_infla_a_cobertura_nem_manda_q_hi_ao_teto():
    """Contagem pequena: metade dos meses tem y = 0 (razão 0). O limite inferior empata em 0 e o superior sobe só o
    quanto a cauda de baixo excluiu: a cobertura fica em 80% e q_hi é o quantil 0,8 da razão, não o 0,9."""
    rng = np.random.default_rng(3)
    y = np.where(rng.random(5000) < 0.5, 0.0, rng.exponential(2.0, 5000) + 0.1)
    p = pd.DataFrame({"nivel": "segmento", "horizonte": 1, "modelo": "m", "y": y, "yhat": 2.0})
    cal = calibracao.fatores(p)
    assert cal["q_lo"].iat[0] == 0.0 and abs(cal["cobertura_depois"].iat[0] - 0.8) < 0.03
    assert cal["q_hi"].iat[0] <= np.quantile(y / 2.0, 0.8) + 1e-9
