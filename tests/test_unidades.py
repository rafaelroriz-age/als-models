import pandas as pd

from src.pipeline import unidades as un

CORTE = pd.Timestamp("2026-12-01")


def _amostras():
    linhas = []
    for m in pd.date_range("2025-01-01", "2026-11-01", freq="MS"):
        linhas.append((1, m.year, m.month, 10, 7))          # unidade A, constante
        if m < pd.Timestamp("2026-06-01"):
            linhas.append((2, m.year, m.month, 5, 8))        # unidade B, parou em mai/26
        linhas.append((3, m.year, m.month, 4 if m >= pd.Timestamp("2025-12-01") else 8, 7))  # C caiu 50%
    return pd.DataFrame(linhas, columns=["cliente_id", "ano", "mes", "amostras", "laboratorio"])


def _base():
    mapa = pd.DataFrame({"cliente_id": [1, 2, 3], "entidade": ["111", "111", "222"]})
    clientes = pd.DataFrame({"cliente_id": [1, 2, 3], "nome_s360": ["GRUPO X TABOAO", "GRUPO X ITABIRITO", "Y"]})
    resumo = pd.DataFrame({"cliente_id": ["111", "222"], "cliente_nome": ["GRUPO X", "Y"],
                           "segmento": ["Mining", "Road"], "pais": ["Brasil", "Brasil"],
                           "prev_12m_p50": [150.0, 60.0]})
    labs = pd.DataFrame({"id": [7, 8], "nome": ["Contagem", "Cuiaba"]})
    return mapa, clientes, resumo, labs


def test_rateio_soma_a_previsao_da_entidade_e_alertas():
    mapa, clientes, resumo, labs = _base()
    u = un.unidades(_amostras(), mapa, clientes, CORTE, resumo, labs)
    assert list(u.columns) == un.COLUNAS_GOLD
    g = u.groupby("entidade_id")["prev_12m_p50_rateada"].sum()
    assert g["111"] == 150.0 and g["222"] == 60.0
    a = u.set_index("unidade_nome")
    assert a.loc["GRUPO X TABOAO", "amostras_12m"] == 120
    assert a.loc["GRUPO X ITABIRITO", "alerta"] == "unidade parada"
    assert a.loc["GRUPO X ITABIRITO", "meses_sem_coleta"] == 6
    assert a.loc["GRUPO X ITABIRITO", "laboratorio_principal"] == "Cuiaba"
    assert a.loc["Y", "alerta"] == "queda > 20%"
    assert a.loc["GRUPO X TABOAO", "alerta"] == ""
    assert a.loc["GRUPO X TABOAO", "n_unidades"] == 2


def test_resumo_mede_volume_em_entidades_com_varias_unidades():
    mapa, clientes, resumo, labs = _base()
    r = un.resumo(un.unidades(_amostras(), mapa, clientes, CORTE, resumo, labs))
    assert r["entidades"] == 2 and r["unidades"] == 3 and r["entidades_multi_unidade"] == 1
    assert r["alertas"] == {"unidade parada": 1, "queda > 20%": 1}
    assert 0 < r["pct_amostras_em_multi"] < 1


def test_unidade_sem_mapa_vira_entidade_propria():
    _, clientes, _, _ = _base()
    u = un.unidades(_amostras(), pd.DataFrame({"cliente_id": [], "entidade": []}), clientes, CORTE)
    assert set(u["entidade_id"]) == {"s360:1", "s360:2", "s360:3"}
    assert u["prev_12m_p50_rateada"].isna().all()
