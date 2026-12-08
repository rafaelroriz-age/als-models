"""T141 (37 R3/R4): janela por segmento, pausa sazonal e 'sem primeiro envio' (dados sintéticos)."""
import numpy as np
import pandas as pd

from src.features import churn_janela as cj
from src.models import churn as ch

MESES = pd.date_range("2020-01-01", periods=60, freq="MS")


def matriz() -> tuple[pd.DataFrame, pd.Series]:
    d = {}
    d["continuo"] = np.full(60, 5.0)
    d["soja"] = np.array([8.0 if m.month in (10, 11, 12, 1) else 0.0 for m in MESES])  # 4 meses de uso/ano
    d["parou"] = np.array([5.0 if i < 50 else 0.0 for i in range(60)])                  # parou há 10 meses
    d["soja_parou"] = np.array([8.0 if (m.month in (10, 11, 12, 1) and i < 36) else 0.0 for i, m in enumerate(MESES)])
    W = pd.DataFrame(d, index=MESES).T
    seg = pd.Series({"continuo": "mining", "soja": "grains", "parou": "mining", "soja_parou": "grains"})
    return W, seg


def test_cliente_sazonal_na_entressafra_nao_vira_churn():
    W, seg = matriz()
    corte = pd.Timestamp("2024-07-01")            # jul: entressafra; última amostra em jan (6 meses)
    c = cj.classificar(W.loc[:, W.columns < corte], seg, corte, janelas=pd.Series({"mining": 4.0, "grains": 4.0})).set_index("cliente")
    assert c.loc["soja", "classe"] == "pausa_sazonal"
    assert c.loc["continuo", "classe"] == "ativo"
    assert c.loc["parou", "classe"] == "churn"


def test_sazonal_que_nao_volta_na_safra_vira_churn():
    W, seg = matriz()
    corte = pd.Timestamp("2024-11-01")            # safra: em todo ano anterior mandou em nov, agora silêncio
    Wc = W.loc[:, W.columns < corte]
    c = cj.classificar(Wc, seg, corte, janelas=pd.Series({"mining": 4.0, "grains": 4.0})).set_index("cliente")
    assert c.loc["soja_parou", "classe"] == "churn"
    assert not cj.pausa_esperada(Wc, corte, 1).loc["soja_parou"]


def test_sem_historico_de_ano_anterior_nao_assume_pausa():
    W, _ = matriz()
    novo = W.loc[["soja"]].copy()
    novo.loc[:, novo.columns < "2023-06-01"] = 0.0     # só 1 ano de histórico: sem ano comparável
    # só o ano de 2023 e 2024 com atividade: abr/2024 tem ano anterior ativo e parado -> pausa esperada
    assert cj.pausa_esperada(novo.loc[:, novo.columns < "2024-07-01"], pd.Timestamp("2024-07-01"), 1).iloc[0]
    # nenhum ano comparável com atividade -> False
    zero = pd.DataFrame(0.0, index=["z"], columns=MESES)
    assert not cj.pausa_esperada(zero, pd.Timestamp("2024-07-01"), 3).iloc[0]


def test_sem_primeiro_envio_fica_separado_e_nunca_e_churn():
    W, seg = matriz()
    corte = pd.Timestamp("2024-07-01")
    c = cj.classificar(W.loc[:, W.columns < corte], seg, corte, janelas=pd.Series({"mining": 4.0}), comprou_sem_envio={"novo1", "parou"})
    c = c.set_index("cliente")
    assert c.loc["novo1", "classe"] == "sem_primeiro_envio"
    assert c.loc["parou", "classe"] == "churn"      # tem amostra: segue a régua, não é onboarding
    assert set(c["classe"]) <= set(cj.CLASSES)


def test_janela_por_segmento_e_por_familia():
    rng = np.random.default_rng(0)
    linhas = {}
    for i in range(40):   # segmento com pausas de ~7 meses que voltam; outro contínuo
        v = np.full(60, 3.0); v[20:27] = 0
        linhas[f"g{i}"] = v
        linhas[f"m{i}"] = np.full(60, 3.0)
    W = pd.DataFrame(linhas, index=MESES).T
    seg = pd.Series({k: ("grains" if k[0] == "g" else "mining") for k in linhas})
    j = cj.calibrar_janelas(W, seg, "2025-01-01")
    assert j["grains"] == 8 and j["mining"] == cj.ParametrosJanela().min_meses
    assert cj.janela_familia(12) == 6 and cj.janela_familia(9) == 6 and cj.janela_familia(2) == 12
    assert cj.janela_familia(np.nan) == 6


def test_m4_rotulo_com_sazonal_zera_pausa_esperada_e_nao_olha_o_futuro():
    W, _ = matriz()
    corte = pd.Timestamp("2024-04-01")           # abr–jun: entressafra de todo ano
    base = ch.rotulo(W, corte)
    saz = ch.rotulo(W, corte, ch.ParametrosChurn(sazonal=True))
    assert base["soja"] == 1 and saz["soja"] == 0
    assert saz["continuo"] == base["continuo"] == 0
    # o rótulo sazonal usa só meses < corte: apagar o futuro não muda a flag
    W2 = W.copy(); W2.loc[:, W2.columns >= corte] = 0.0
    assert cj.pausa_esperada(W2.loc[:, W2.columns < corte], corte, 3).equals(cj.pausa_esperada(W, corte, 3))
    assert saz["parou"] == base["parou"]
