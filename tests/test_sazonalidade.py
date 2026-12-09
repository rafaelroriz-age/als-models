"""T156 (37 R3): índice sazonal por segmento e cruzamento com os meses de uso da Calculadora (série sintética)."""
import numpy as np
import pandas as pd

from src.features import sazonalidade as sz

MESES = pd.date_range("2023-10-01", periods=36, freq="MS")


def base() -> pd.DataFrame:
    linhas = []
    for c in range(40):  # cana: 3 meses (dez–fev) a 20% do normal
        for m in MESES:
            linhas.append(("cana_%d" % c, m, 2.0 if m.month in (12, 1, 2) else 10.0, "Sugar cane"))
    for c in range(40):  # contínuo
        for m in MESES:
            linhas.append(("obra_%d" % c, m, 5.0, "Construction"))
    for c in range(3):   # segmento pequeno
        for m in MESES:
            linhas.append(("p_%d" % c, m, 1.0 if m.month == 1 else 3.0, "Pequeno"))
    for c in range(40):  # sem segmento
        for m in MESES:
            linhas.append(("n_%d" % c, m, 4.0, None))
    return pd.DataFrame(linhas, columns=["entidade", "periodo", "amostras", "segmento"])


def test_indice_media_do_mes_sobre_media_geral():
    idx = sz.indice_sazonal(base())
    cana = idx[idx.segmento == "Sugar cane"].set_index("mes")
    media = (9 * 10 + 3 * 2) / 12
    assert len(cana) == 12
    assert np.isclose(cana.loc[12, "indice"], 2.0 / media)
    assert np.isclose(cana.loc[5, "indice"], 10.0 / media)
    assert np.isclose(cana["indice"].mean(), 1.0)
    assert cana.loc[12, "amostras"] == 40 * 2.0 * 3


def test_continuo_fica_em_um_e_nao_e_sazonal():
    idx = sz.indice_sazonal(base())
    obra = idx[idx.segmento == "Construction"]
    assert np.allclose(obra["indice"], 1.0)
    assert not obra["sazonal_real"].any()
    assert idx[idx.segmento == "Sugar cane"]["sazonal_real"].all()


def test_segmento_vazio_ou_hifen_vira_sem_segmento_e_pequeno_nao_e_confiavel():
    d = base()
    d.loc[d.segmento.isna(), "segmento"] = "-"
    idx = sz.indice_sazonal(d)
    assert "sem_segmento" in set(idx.segmento) and "-" not in set(idx.segmento)
    peq = idx[idx.segmento == "Pequeno"]
    assert not peq["confiavel"].any()           # 3 clientes < mínimo
    assert idx[idx.segmento == "Sugar cane"]["confiavel"].all()


def test_usa_so_os_36_meses_finais():
    d = base()
    antigo = d.copy()
    antigo["periodo"] = antigo["periodo"] - pd.DateOffset(years=5)
    antigo["amostras"] = 999.0
    idx = sz.indice_sazonal(pd.concat([antigo, d]), meses=36)
    obra = idx[idx.segmento == "Construction"]
    assert np.allclose(obra["indice"], 1.0)


def test_indice_ajustado_remove_tendencia():
    linhas = [("a", m, 10.0 + i, "Grains") for i, m in enumerate(MESES)] * 1
    d = pd.DataFrame(linhas, columns=["entidade", "periodo", "amostras", "segmento"])
    idx = sz.indice_sazonal(d, min_clientes=1, min_amostras=1)
    assert idx["indice_ajustado"].between(0.97, 1.03).all()


def test_regra_padrao_meses_vazios_e_sem_uso():
    f = pd.DataFrame({
        "setor": ["Agro"] * 4, "familia": list("ABCD"),
        "meses_ano": [3.0, np.nan, 0.0, 9.0], "sem_uso_informado": [False, False, True, False],
        "coletas_ano": [2.0, 4.0, 0.0, 1.0]})
    r = sz.aplicar_regra_padrao(f)
    assert list(r["meses_uso_efetivo"]) == [3.0, 12.0, 12.0, 9.0]
    assert list(r["sazonal_efetivo"]) == [True, False, False, True]
    assert pd.isna(r.loc[2, "coletas_ano_efetivo"])      # nunca vira "não coleta"
    assert r.loc[1, "coletas_ano_efetivo"] == 4.0


def test_cruzamento_concordancia():
    idx = sz.indice_sazonal(base())
    freq = pd.DataFrame({
        "setor": ["Agro", "Agro", "Construção/Mineração"], "familia": ["Colhedora de cana", "Trator", "Pá"],
        "meses_ano": [9.0, 12.0, 12.0], "sem_uso_informado": [False, False, False], "coletas_ano": [1.0, 1.0, 1.0]})
    cruz = sz.cruzar_calculadora(idx, freq, {"Sugar cane": "Agro", "Construction": "Construção/Mineração"})
    c = cruz.set_index("segmento")
    assert c.loc["Sugar cane", "sazonal_real"] and c.loc["Sugar cane", "calc_sazonal"]
    assert c.loc["Sugar cane", "concordancia"] == "concordam_sazonal"
    assert c.loc["Construction", "concordancia"] == "concordam_continuo"
    assert c.loc["Sugar cane", "meses_baixos_real"] == 3
    assert c.loc["Sugar cane", "meses_uso_calc_min"] == 9.0


def test_cruzamento_discorda_e_sem_calculadora():
    idx = sz.indice_sazonal(base())
    freq = pd.DataFrame({"setor": ["Agro"], "familia": ["T"], "meses_ano": [4.0],
                         "sem_uso_informado": [False], "coletas_ano": [1.0]})
    c = sz.cruzar_calculadora(idx, freq, {"Construction": "Agro"}).set_index("segmento")
    assert c.loc["Construction", "concordancia"] == "calc_sazonal_real_continuo"
    assert c.loc["Sugar cane", "concordancia"] == "sem_calculadora"


def test_cruzamento_por_familia_da_cultura_e_maioria():
    idx = sz.indice_sazonal(base())
    freq = pd.DataFrame({
        "setor": ["Agro"] * 3, "familia": ["COLHEDORA DE CANA", "TRATOR DE PNEU", "MANIPULADOR"],
        "meses_ano": [12.0, 4.0, 12.0], "sem_uso_informado": [False] * 3, "coletas_ano": [1.0] * 3})
    c = sz.cruzar_calculadora(idx, freq, {"Sugar cane": "Agro", "Construction": "Agro"}).set_index("segmento")
    # cana só olha famílias com "CANA": contínua (12) na Calculadora, sazonal no real
    assert c.loc["Sugar cane", "concordancia"] == "real_sazonal_calc_continuo"
    # setor: 1 de 3 famílias sazonais (< metade) = contínuo
    assert not c.loc["Construction", "calc_sazonal"]
