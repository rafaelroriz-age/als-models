"""T127: candidatos sazonais no backtest (total, segmento, cliente) e o mês do ano/índice sazonal no LightGBM."""
import json

import numpy as np
import pandas as pd
import pytest

from src.models import baselines, ml_global
from src.pipeline import backtest_fabric as bf

CORTE = pd.Timestamp("2026-10-01")
PADRAO = np.array([0.6, 0.7, 1.0, 1.1, 1.2, 1.1, 1.0, 1.1, 1.2, 1.2, 0.9, 0.6])   # jan..dez, vale em dez–fev


def serie(ids=("a", "b"), meses=48, crescimento=0.0, fim=pd.Timestamp("2026-03-01"), ruido=0.0, seed=0):
    """Série multiplicativa: nível × padrão do mês × (1 + crescimento) por ano. [id, periodo, y, segmento]."""
    rng = np.random.default_rng(seed)
    per = pd.date_range(fim - pd.DateOffset(months=meses - 1), fim, freq="MS")
    linhas = []
    for j, i in enumerate(ids):
        nivel = 100.0 * (j + 1)
        for t, m in enumerate(per):
            y = nivel * PADRAO[m.month - 1] * (1 + crescimento) ** (t / 12)
            linhas.append((i, m, max(y * (1 + ruido * rng.standard_normal()), 0.0), "A" if j % 2 else "B"))
    return pd.DataFrame(linhas, columns=["id", "periodo", "y", "segmento"])


def _real(s, prev):
    return prev.merge(s, on=["id", "periodo"])


# ------------------------------------------------------------------ (a) ingênuo sazonal × tendência a/a
def test_sazonal_tendencia_reproduz_crescimento_anual():
    s = serie(crescimento=0.10, meses=60)
    treino, teste = s[s["periodo"] <= "2025-09-01"], s[s["periodo"] > "2025-09-01"]
    p = baselines.sazonal_tendencia(treino, 6)
    m = _real(teste, p)
    assert len(m) == 12 and np.allclose(m["yhat"], m["y"], rtol=1e-6)     # y(t−12) × 1,10 = y(t)


def test_sazonal_tendencia_queda_e_limite_do_fator():
    s = serie(crescimento=-0.06, meses=36)
    treino = s[s["periodo"] <= "2025-09-01"]
    p = baselines.sazonal_tendencia(treino, 3).merge(
        treino.assign(periodo=treino["periodo"] + pd.DateOffset(months=12)), on=["id", "periodo"])
    assert np.allclose(p["yhat"] / p["y"], 0.94, rtol=1e-6)              # "ano anterior × −6%"
    explode = pd.DataFrame({"id": "x", "periodo": pd.date_range("2024-01-01", periods=24, freq="MS"),
                            "y": [1.0] * 18 + [100.0] * 6})
    f = baselines.sazonal_tendencia(explode, 1)["yhat"].iat[0] / 1.0
    assert f == pytest.approx(bf.FATOR_VIES_LIM[1])                       # fator a/a limitado (2,0)


def test_sazonal_tendencia_ignora_meses_imaturos():
    s = serie(crescimento=0.0, meses=36)
    ult = s["periodo"].max()
    s.loc[s["periodo"] == ult, "y"] *= 0.3                                # último mês ainda incompleto
    sem = baselines.sazonal_tendencia(s, 2, descartar=1)
    base = s.assign(periodo=s["periodo"] + pd.DateOffset(months=12)).merge(sem, on=["id", "periodo"])
    assert np.allclose(base["yhat"], base["y"])                           # tendência só com meses maduros: 1,0


def test_sazonal_tendencia_sem_12_meses_usa_media_3():
    s = serie(meses=8)
    p = baselines.sazonal_tendencia(s, 2)
    esperado = s.sort_values("periodo").groupby("id")["y"].apply(lambda x: x.tail(3).mean())
    assert np.allclose(p.groupby("id")["yhat"].first().sort_index(), esperado.sort_index())


# ------------------------------------------------------------------ (b) média 12m × índice sazonal mensal
def test_media12_indice_reproduz_padrao_estavel():
    s = serie(crescimento=0.0, meses=48)
    treino, teste = s[s["periodo"] <= "2025-09-01"], s[s["periodo"] > "2025-09-01"]
    m = _real(teste, baselines.media12_indice(treino, 6))
    assert len(m) == 12 and np.allclose(m["yhat"], m["y"], rtol=1e-6)
    dez = m[m["periodo"].dt.month == 12]
    assert (dez["yhat"] < m.groupby("id")["y"].transform("mean")[dez.index]).all()   # o vale aparece


def test_media12_indice_usa_ate_3_anos_e_cai_na_media_sem_historico():
    s = serie(meses=60, crescimento=0.0)
    antigo = s["periodo"] < s["periodo"].max() - pd.DateOffset(months=35)
    s.loc[antigo, "y"] = 1e6                                              # fora dos 3 anos: não pode pesar
    p = baselines.media12_indice(s, 3)
    assert p["yhat"].max() < 1e3
    curta = serie(meses=10)                                               # < 12 meses: média simples, índice 1
    q = baselines.media12_indice(curta, 2)
    assert np.allclose(q.groupby("id")["yhat"].first().sort_index(), curta.groupby("id")["y"].mean().sort_index())


def test_media12_indice_serie_zerada_nao_quebra():
    z = pd.DataFrame({"id": "z", "periodo": pd.date_range("2023-01-01", periods=36, freq="MS"), "y": 0.0})
    assert (baselines.media12_indice(z, 4)["yhat"] == 0).all()
    assert (baselines.sazonal_tendencia(z, 4)["yhat"] == 0).all()


# ------------------------------------------------------------------ backtest: candidatos e nível total
def test_candidatos_sazonais_entram_no_segmento_e_no_cliente():
    for nivel in ("segmento", "cliente"):
        assert {"sazonal_tendencia", "media12_indice"} <= set(bf.MODELOS_POR_NIVEL[nivel])
    for nome in ("sazonal_tendencia", "media12_indice"):
        p = bf.modelo(nome)(serie(meses=30), 3)
        assert list(p.columns[:3]) == ["id", "periodo", "yhat"] and len(p) == 6


@pytest.fixture(scope="module")
def res_sazonal():
    s = serie(ids=tuple("abcdefgh"), meses=60, crescimento=-0.05, fim=CORTE - pd.DateOffset(months=1),
              ruido=0.03, seed=3)
    cli = s.assign(nivel="cliente")
    seg = s.groupby(["segmento", "periodo"], as_index=False)["y"].sum().assign(id=lambda d: d["segmento"],
                                                                             nivel="segmento")
    series = {"segmento": seg[["id", "periodo", "y", "segmento"]], "cliente": cli[["id", "periodo", "y", "segmento"]]}
    mods = bf.BASELINES + ("sazonal_tendencia", "media12_indice")
    prev = bf.rodar(series, bf.origens_padrao(CORTE, n=4, h=6), h=6,
                    modelos_por_nivel={"segmento": mods, "cliente": mods}, log=lambda *_: None)
    return prev, bf.avaliar(prev, CORTE, h=6)


def test_backtest_compara_total_segmento_e_cliente(res_sazonal):
    _, res = res_sazonal
    tt = res["tabela_total"]
    assert set(tt["nivel"]) == {"total"} and set(tt["horizonte"]) == set(range(1, 7))
    assert {"sazonal_tendencia", "media12_indice", "media_movel_12"} <= set(tt["modelo"])
    vt = res["vencedor_total"]
    assert len(vt) == 1 and vt["nivel"].iat[0] == "total"
    # série com padrão sazonal estável e queda a/a: os sazonais vencem a régua plana em todos os níveis
    assert vt["modelo"].iat[0] in ("sazonal_tendencia", "media12_indice")
    v = res["vencedores"].set_index("nivel")["modelo"]
    assert v["segmento"] in ("sazonal_tendencia", "media12_indice") and v["cliente"] in ("sazonal_tendencia", "media12_indice")


def test_total_fica_fora_do_vencedores_json_e_dos_contratos(res_sazonal, tmp_path):
    from src.serving.contrato import aprovado, validar
    _, res = res_sazonal
    assert set(res["vencedores"]["nivel"]) == {"segmento", "cliente"}  # total = soma do segmento adotado
    bf.gravar(res, tmp_path)
    assert set(json.loads((tmp_path / "vencedores.json").read_text(encoding="utf-8"))) == {"segmento", "cliente"}
    assert (tmp_path / "tabela_total.parquet").exists()
    assert aprovado([r for r in validar("backtest_metricas", res["backtest_metricas"]) if r["gate"] == "G4"])


def test_tabela_nivel_horizonte_modelo(res_sazonal):
    _, res = res_sazonal
    t = bf.tabela_nivel_horizonte(res)
    assert {"nivel", "horizonte", "modelo", "wape", "bias_pct", "vencedor"} <= set(t.columns)
    assert set(t["nivel"]) == {"total", "segmento", "cliente"}
    assert t.groupby(["nivel", "horizonte"])["vencedor"].sum().eq(1).all()  # um vencedor (menor WAPE) por célula


def test_prever_producao_com_candidato_sazonal():
    s = serie(meses=40, fim=CORTE - pd.DateOffset(months=1))
    p = bf.prever(s, "media12_indice", 3)
    assert len(p) == 6 and (p["yhat_lo"] <= p["yhat"]).all() and (p["yhat"] <= p["yhat_hi"]).all()


# ------------------------------------------------------------------ LightGBM: mês do ano e índice sazonal do alvo
def test_lgbm_tem_mes_alvo_e_ano_anterior_do_alvo():
    s = serie(ids=("a",), meses=36, crescimento=0.0)
    base, fut = ml_global.montar_base(s, 6)
    cols = ml_global.colunas_features(base)
    assert "mes_alvo" in cols and "lag_12_alvo" in cols
    assert base["mes_alvo"].between(1, 12).all()
    assert (base["mes_alvo"] == base["periodo_alvo"].dt.month).all()
    # lag_12_alvo × escala = y do mesmo mês do ano anterior ao mês previsto (h > 1 não é o lag_12 da origem)
    y = s.set_index("periodo")["y"]
    for _, r in fut.iterrows():
        assert r["lag_12_alvo"] * r["escala"] == pytest.approx(y[r["periodo_alvo"] - pd.DateOffset(months=12)])


def test_lgbm_sem_vazamento_no_ano_anterior_do_alvo():
    s = serie(ids=("a", "b"), meses=36)
    base, fut = ml_global.montar_base(s, 6)
    origem = s["periodo"].max()
    alvo_ant = pd.concat([base, fut])["periodo_alvo"] - pd.DateOffset(months=12)
    assert (alvo_ant <= origem).all()


def test_lgbm_aprende_o_vale_sazonal():
    s = serie(ids=tuple(f"c{i}" for i in range(30)), meses=48, crescimento=0.0, ruido=0.02, seed=1,
              fim=pd.Timestamp("2025-11-01"))
    p = ml_global.ml_global(s, 4)                                         # dez, jan, fev, mar
    r = p.assign(m=p["periodo"].dt.month).groupby("m")["yhat"].sum()
    assert r[1] < 0.8 * r[3] and r[12] < 0.8 * r[3]
