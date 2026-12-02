"""T41/T43: backtest do KPI 1 no Fabric (src/pipeline/backtest_fabric.py) e calibração (src/models/calibracao.py)."""
import numpy as np
import pandas as pd
import pytest

from src.backtest.comparacao import TODOS
from src.models import calibracao
from src.pipeline import backtest_fabric as bf
from src.serving.contrato import aprovado, validar

CORTE = pd.Timestamp("2026-10-01")


def serie_sintetica(n_cli=40, n_eq=3, meses=40, seed=1):
    """Formato de dev.series_mensais: clientes com sazonalidade e tendência de queda, equipamentos e segmentos."""
    rng = np.random.default_rng(seed)
    per = pd.date_range(CORTE - pd.DateOffset(months=meses), CORTE - pd.DateOffset(months=1), freq="MS")
    linhas = []
    for c in range(n_cli):
        seg = "A" if c % 2 else "B"
        nivel_c = rng.uniform(20, 200)
        for e in range(n_eq):
            for i, m in enumerate(per):
                mu = nivel_c / n_eq * (1 + 0.3 * np.sin(2 * np.pi * m.month / 12)) * (1 - 0.004 * i)
                linhas.append(("equipamento", f"e{c}_{e}", f"c{c}", seg, m, float(rng.poisson(max(mu, 0.1)))))
    eq = pd.DataFrame(linhas, columns=["nivel", "entidade_id", "cliente_id", "segmento", "periodo", "y"])
    cli = eq.groupby(["cliente_id", "segmento", "periodo"], as_index=False)["y"].sum().assign(nivel="cliente")
    cli["entidade_id"] = cli["cliente_id"]
    sg = cli.groupby(["segmento", "periodo"], as_index=False)["y"].sum().assign(nivel="segmento", cliente_id=None)
    sg["entidade_id"] = sg["segmento"]
    out = pd.concat([sg, cli, eq], ignore_index=True)
    out["entidade_nome"] = out["entidade_id"]
    return out[["nivel", "entidade_id", "entidade_nome", "cliente_id", "segmento", "periodo", "y"]]


@pytest.fixture(scope="module")
def resultado():
    serie = serie_sintetica()
    series = bf.series_por_nivel(serie, amostra_equip=60, ate=CORTE - pd.DateOffset(months=1))
    origens = bf.origens_padrao(CORTE, n=3, h=3)
    mpn = {"segmento": bf.BASELINES, "cliente": bf.BASELINES + ("lgbm",), "equipamento": bf.BASELINES + ("tsb",)}
    prev = bf.rodar(series, origens, h=3, modelos_por_nivel=mpn, log=lambda *_: None)
    return series, prev, bf.avaliar(prev, CORTE, h=3)


def test_ingenuo_vetorizado_igual_ao_baseline():
    from src.models.baselines import ingenuo_sazonal
    s = serie_sintetica(n_cli=3, n_eq=1, meses=20)
    s = s[s["nivel"] == "cliente"].rename(columns={"entidade_id": "id"})[["id", "periodo", "y"]]
    a = bf.ingenuo_sazonal(s, 4).sort_values(["id", "periodo"], ignore_index=True)
    b = ingenuo_sazonal(s, 4).sort_values(["id", "periodo"], ignore_index=True)
    assert np.allclose(a["yhat"], b["yhat"]) and (a["periodo"].to_numpy() == b["periodo"].to_numpy()).all()


def test_series_e_origens(resultado):
    series, prev, _ = resultado
    assert set(series) == {"segmento", "cliente", "equipamento"}
    assert series["equipamento"]["id"].nunique() <= 62          # amostra estratificada (arredondamento por segmento)
    o = bf.origens_padrao(CORTE, n=6, h=6)
    assert o[-1] == pd.Timestamp("2026-03-01") and len(o) == 6   # origem + 6 ≤ último mês fechado (set/26)
    assert {"nivel", "modelo", "origem", "horizonte", "segmento", "y", "yhat"} <= set(prev.columns)
    assert prev["horizonte"].between(1, 3).all()


def test_avaliar_gera_g3_vencedores_e_metricas_validas(resultado):
    _, prev, res = resultado
    assert set(res["vencedores"]["nivel"]) == {"segmento", "cliente", "equipamento"}
    seg = res["vencedores"].set_index("nivel").loc["segmento", "modelo"]
    assert seg in bf.BASELINES                                    # só baselines no segmento: vence o melhor deles
    assert (res["tabela"]["segmento"] == TODOS).any()
    assert aprovado([r for r in validar("backtest_metricas", res["backtest_metricas"]) if r["gate"] == "G4"])
    assert {"mape", "wape", "mae", "bias_pct"} <= set(res["erro_por_segmento"].columns)
    assert len(res["erro_por_cliente"]) > 0


def test_vencedor_respeita_g3_e_vies():
    tab = pd.DataFrame({"nivel": "cliente", "segmento": TODOS, "horizonte": [1, 1, 1, 2, 2, 2],
                        "modelo": ["ingenuo_sazonal", "lgbm", "theta"] * 2,
                        "wape": [0.30, 0.20, 0.25, 0.32, 0.22, 0.26], "bias_pct": [0.02, 0.10, 0.01, 0.02, 0.12, 0.01],
                        "cobertura": np.nan, "mae": 1.0, "n": 10, "smape": 0.1})
    from src.backtest.comparacao import avaliar_g3, resumo_g3
    g3 = avaliar_g3(tab)
    v = bf.vencedores(tab, g3, resumo_g3(g3))
    assert v["modelo"].iat[0] == "theta"                          # lgbm ganha mais, mas piora o viés


def test_calibracao_atinge_cobertura_alvo():
    rng = np.random.default_rng(0)
    y = rng.normal(100, 20, 4000)
    p = pd.DataFrame({"nivel": "cliente", "horizonte": 1, "modelo": "m", "y": y, "yhat": 100.0,
                      "yhat_lo": 95.0, "yhat_hi": 105.0})          # faixa estreita demais (cobre ~20%)
    cal = calibracao.fatores(p)
    assert cal["cobertura_antes"].iat[0] < 0.3 and abs(cal["cobertura_depois"].iat[0] - 0.8) < 0.02
    novo = calibracao.aplicar(p.drop(columns="y"), cal)
    assert ((novo["yhat_lo"] <= novo["yhat"]) & (novo["yhat"] <= novo["yhat_hi"])).all()
    sem = p.drop(columns=["yhat_lo", "yhat_hi"])                 # modelo sem faixa: razão y ÷ yhat
    cal2 = calibracao.fatores(sem)
    assert cal2["modo"].iat[0] == "razao" and abs(cal2["cobertura_depois"].iat[0] - 0.8) < 0.02


def test_prever_producao_com_faixa(resultado):
    series, _, res = resultado
    p = bf.prever(series["cliente"], "ingenuo_sazonal", 3, res["calibracao"], nivel="cliente")
    assert len(p) == series["cliente"]["id"].nunique() * 3
    assert (p["yhat_lo"] <= p["yhat"]).all() and (p["yhat"] <= p["yhat_hi"]).all()


def test_gravar_e_ler_escolha(resultado, tmp_path):
    _, _, res = resultado
    nomes = bf.gravar(res, tmp_path)
    assert "backtest_metricas" in nomes and (tmp_path / "vencedores.json").exists()
    venc, cal, bm = bf.ler_escolha(tmp_path)
    assert set(venc) == {"segmento", "cliente", "equipamento"} and bm is not None


def test_relatorios_do_backtest_e_confiabilidade(resultado):
    from src.serving import relatorio, relatorio_backtest
    from src.serving.dashboard import gerar_sintetico
    _, _, res = resultado
    res = {**res, "completude": pd.DataFrame({"dias": [0, 7, 30, 90], "fracao": [0.5, 0.8, 0.97, 1.0]})}
    md = relatorio_backtest.markdown(res)
    assert "Decisão" in md and "WAPE" in md and "Defasagem" in md and "nan" not in md.lower()
    assert "<table" in relatorio_backtest.html(res)
    fc, al = gerar_sintetico()
    ex = {"vencedores": res["vencedores"], "cobertura_calibrada": res["cobertura_calibrada"],
          "completude": res["completude"]}
    texto = relatorio.markdown({"forecast_consumo": fc, "alertas": al}, extras=ex)
    assert "Confiabilidade (cliente)" in texto and "métricas de backtest (rodar" not in texto


def test_falso_positivo_dos_alertas():
    per = pd.date_range("2024-01-01", "2025-12-01", freq="MS")
    y = {"a": [100.0] * 24, "b": [100.0] * 24, "c": [100.0] * 24}
    y["a"][18] = 50   # jul/25: queda; volta a 100 em ago/25 -> falso positivo
    y["b"][18], y["b"][19], y["b"][20] = 50, 40, 30   # queda que se sustenta
    y["c"][18] = 0    # sem envio; volta depois
    cli = pd.concat([pd.DataFrame({"id": k, "periodo": per, "y": v}) for k, v in y.items()], ignore_index=True)
    fp = bf.falso_positivo_alertas(cli, [pd.Timestamp("2025-07-01")]).set_index("tipo")
    assert fp.loc["queda", "alertas"] == 2 and fp.loc["queda", "taxa_falso_positivo"] == 0.5
    assert fp.loc["sem_envio", "alertas"] == 1 and fp.loc["sem_envio", "recuperaram"] == 1


def test_falso_positivo_com_confirmacao_em_2_meses():
    """T67: com confirmar=2 o alerta de jul/25 exige queda também em jun/25; a queda isolada sai da conta."""
    per = pd.date_range("2024-01-01", "2025-12-01", freq="MS")
    y = {k: [100.0] * 24 for k in "abcd"}
    y["a"][18] = 50                                       # queda isolada em jul/25: não confirma
    y["b"][17:22] = [60, 50, 40, 30, 30]                  # jun e jul em queda, se sustenta
    y["c"][17], y["c"][18], y["c"][19] = 70, 50, 100      # jun e jul em queda, volta em ago -> falso positivo
    y["d"][18] = 0                                        # sem envio: não muda com a confirmação
    cli = pd.concat([pd.DataFrame({"id": k, "periodo": per, "y": v}) for k, v in y.items()], ignore_index=True)
    um = bf.falso_positivo_alertas(cli, [pd.Timestamp("2025-07-01")]).set_index("tipo")
    dois = bf.falso_positivo_alertas(cli, [pd.Timestamp("2025-07-01")], confirmar=2).set_index("tipo")
    assert um.loc["queda", "alertas"] == 3 and um.loc["queda", "recuperaram"] == 2
    assert dois.loc["queda", "alertas"] == 2 and dois.loc["queda", "taxa_falso_positivo"] == 0.5
    assert dois.loc["sem_envio", "alertas"] == 1 and dois.loc["sem_envio", "recuperaram"] == 1
    assert (dois["confirmar"] == 2).all()


def test_frases_do_relatorio_separam_a_confirmacao():
    from src.serving import relatorio_backtest
    fp = pd.DataFrame({"mes": pd.Timestamp("2026-05-01"), "tipo": ["queda", "sem_envio", "queda", "sem_envio"],
                       "alertas": [100, 10, 40, 10], "recuperaram": [35, 1, 7, 1],
                       "taxa_falso_positivo": [0.35, 0.1, 0.175, 0.1], "confirmar": [1, 1, 3, 3]})
    s = relatorio_backtest.frases({"vencedores": pd.DataFrame(columns=["nivel", "modelo"]), "falso_positivo_alertas": fp})
    assert any("`queda` no passado" in x and "100" in x for x in s)
    assert any("confirmada em 3 meses" in x and "40" in x for x in s)
    assert sum("sem_envio" in x for x in s) == 1


@pytest.fixture(scope="module")
def resultado_baselines():
    """6 origens só com baselines (rápido): pares suficientes para calibrar o total e as faixas do cliente."""
    series = bf.series_por_nivel(serie_sintetica(), amostra_equip=10, ate=CORTE - pd.DateOffset(months=1))
    series = {k: v for k, v in series.items() if k != "equipamento"}
    prev = bf.rodar(series, bf.origens_padrao(CORTE, n=6, h=3), h=3, modelos_por_nivel={"segmento": bf.BASELINES,
                    "cliente": bf.BASELINES}, log=lambda *_: None)
    return bf.avaliar(prev, CORTE, h=3)


def test_avaliar_calibra_cliente_por_faixa_e_total_no_proprio_total(resultado_baselines):
    """T66: a calibração traz faixas de volume no cliente e o total calibrado no próprio total; T132: uma linha do
    total por horizonte (1 a 12) e a cobertura do total por horizonte medido; os artefatos seguem o contrato (G4) e o
    G5 lê a cobertura calibrada do adotado."""
    from src.serving import contrato_backtest as cb
    res = resultado_baselines
    cal, cob = res["calibracao"], res["cobertura_calibrada"]
    assert {"faixa", "vol_min", "vol_max"} <= set(cal.columns)
    assert (cal.loc[cal["nivel"] == "cliente", "faixa"] > 0).all()
    tot = cal[cal["nivel"] == "total"]
    assert list(tot["horizonte"]) == list(range(1, calibracao.H_MAX + 1)) and (tot["modo"] == "razao").all()
    assert set(cob.loc[cob["nivel"] == "total", "horizonte"]) == {0}     # cobertura do total: horizontes juntos
    assert aprovado([r for r in validar("calibracao", cal) if r["gate"] == "G4"]), cb.CALIBRACAO.nomes()
    g5 = [r for r in validar("backtest_metricas", res["backtest_metricas"], cob) if r["gate"] == "G5"]
    assert len(g5) == 1 and "cobertura_calibrada" in g5[0]["alvo"]


def test_relatorio_usa_a_faixa_calibrada_do_total():
    from src.serving import relatorio
    from src.serving.dashboard import gerar_sintetico
    fc, al = gerar_sintetico()
    base = relatorio.resumo({"forecast_consumo": fc, "alertas": al})
    cal = pd.DataFrame([{"modelo": "theta", "nivel": "total", "horizonte": 0, "faixa": 0, "q_lo": 0.9, "q_hi": 1.1,
                         "modo": "razao"}])
    novo = relatorio.resumo({"forecast_consumo": fc, "alertas": al}, extras={"calibracao": cal})
    p = novo["previsao_mensal"]
    assert np.allclose(p["prev_p10"], p["prev_p50"] * 0.9) and np.allclose(p["prev_p90"], p["prev_p50"] * 1.1)
    assert not np.allclose(base["previsao_mensal"]["prev_p90"], p["prev_p90"])


# ---------------------------------------------------------------- T64: LightGBM do cliente com correção de viés
def _prev_lgbm(vies=0.8, n_orig=5, h=3, ids=("a", "b")):
    """Previsões longas sintéticas: lgbm subprevê por `vies`; a MM3 superprevê 10%."""
    linhas = []
    for o in pd.date_range("2025-11-01", periods=n_orig, freq="MS"):
        for i in ids:
            for k in range(1, h + 1):
                y = 100.0 + 10 * (i == "b")
                base = dict(nivel="cliente", origem=o, id=i, horizonte=k, y=y, segmento="S",
                            periodo=o + pd.DateOffset(months=k))
                linhas.append({**base, "modelo": "lgbm", "yhat": y * vies, "yhat_lo": y * vies * .5, "yhat_hi": y * vies * 1.5})
                linhas.append({**base, "modelo": "media_movel_3", "yhat": y * 1.1})
    return pd.DataFrame(linhas)


def test_fator_vies_so_usa_origens_anteriores():
    prev = _prev_lgbm()
    f = bf.fatores_vies(prev[prev["modelo"] == "lgbm"])
    o0 = prev["origem"].min()
    assert (f[f["origem"] == o0]["fator"] == 1.0).all()                      # sem histórico: não corrige
    o2 = sorted(prev["origem"].unique())[2]
    alt = prev.copy()
    alt.loc[alt["periodo"] > o2, "y"] *= 10                                  # alvos ainda não realizados na origem 2
    f2 = bf.fatores_vies(alt[alt["modelo"] == "lgbm"])
    a = f[f["origem"] == o2].set_index("horizonte")["fator"]
    b = f2[f2["origem"] == o2].set_index("horizonte")["fator"]
    assert np.allclose(a, b)


def test_lgbm_cv_remove_o_vies_e_lgbm_mm3_e_a_media():
    prev = _prev_lgbm(vies=0.8)
    ext = bf.adicionar_candidatos_vies(prev)
    assert {"lgbm_cv", "lgbm_mm3"} <= set(ext["modelo"])
    cv = ext[ext["modelo"] == "lgbm_cv"]
    tardio = cv[cv["origem"] == cv["origem"].max()]
    assert np.allclose(tardio["yhat"] / tardio["y"], 1.0, atol=1e-6)         # 0,8 × (1/0,8)
    assert (tardio["yhat_lo"] < tardio["yhat"]).all()                        # faixa escalada junto
    mm = ext[ext["modelo"] == "lgbm_mm3"]
    assert np.allclose(mm["yhat"] / mm["y"], (0.8 + 1.1) / 2)
    assert len(cv) == len(prev[prev["modelo"] == "lgbm"])                    # mesmas linhas do lgbm


def test_adicionar_candidatos_sem_lgbm_nao_muda_nada():
    prev = _prev_lgbm()
    prev = prev[prev["modelo"] != "lgbm"]
    assert len(bf.adicionar_candidatos_vies(prev)) == len(prev)


def test_modelo_lgbm_mm3_existe_e_lgbm_cv_so_backtest():
    assert callable(bf.modelo("lgbm_mm3"))
    assert "lgbm_cv" in bf.DERIVADOS_SO_BACKTEST


def test_vencedor_nao_adota_derivado_so_backtest():
    from src.backtest.comparacao import avaliar_g3, resumo_g3
    tab = pd.DataFrame({"nivel": "cliente", "segmento": TODOS, "horizonte": [1, 1, 2, 2],
                        "modelo": ["media_movel_3", "lgbm_cv"] * 2, "wape": [0.5, 0.3, 0.5, 0.3],
                        "bias_pct": [-0.07, -0.01, -0.07, -0.01], "cobertura": np.nan, "mae": 1.0, "n": 10, "smape": 0.1})
    g3 = avaliar_g3(tab)
    v = bf.vencedores(tab, g3, resumo_g3(g3))
    assert v["modelo"].iat[0] == "media_movel_3"
