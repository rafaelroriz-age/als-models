"""T143 (37 R2): aderência hierárquica = compartimentos coletados ÷ cadastrados. Dados sintéticos."""
import numpy as np
import pandas as pd
import pytest

from src.features import aderencia as ad
from src.serving import contrato as ct
from src.serving import medidas

CORTE = pd.Timestamp("2026-10-01")


def cadastro():
    """Colheitadeira E1 (6 compartimentos) do cliente A, caminhão E2 (2) do A, trator E3 (3) do B, bomba E4 (1) do B."""
    linhas = []
    for eq, fam, ent, tipos in [(1, "colheitadeira", "A", ["motor", "h", "t", "r", "d", "p"]), (2, "caminhao", "A", ["motor", "diferencial"]),
                                (3, "trator", "B", ["motor", "hidraulico", "transmissao"]), (4, "bomba", "B", ["motor"])]:
        for i, t in enumerate(tipos):
            linhas.append({"compartimento_id": eq * 10 + i, "equipamento_id": eq, "familia": fam, "tipo_compartimento": t})
    return pd.DataFrame(linhas)


def coleta():
    d = pd.Timestamp("2026-06-15")
    ant = pd.Timestamp("2024-01-10")                 # fora da janela de 12 meses
    return pd.DataFrame({"compartimento_id": [10, 20, 21, 30, 31, 32, 40, 11],
                         "data": [d, d, d, d, d, d, ant, ant], "cliente_id": [1, 1, 1, 2, 2, 2, 2, 1]})


MAPA = pd.DataFrame({"cliente_id": [1, 2], "entidade": ["A", "B"]})


def eq_comp():
    c = ad.atribuir_entidade(cadastro(), coleta(), MAPA)
    return ad.equipamentos_do_cadastro(c, coleta(), CORTE)


def test_seis_compartimentos_um_coletado_da_17_por_cento():
    eq, _ = eq_comp()
    e1 = eq[eq["equipamento_id"] == 1].iloc[0]
    assert (e1["cadastrados"], e1["coletados"]) == (6, 1)
    assert e1["coletados"] / e1["cadastrados"] == pytest.approx(1 / 6)


def test_coleta_fora_da_janela_nao_conta_e_equipamento_parado_fica_no_cliente():
    eq, _ = eq_comp()
    e4 = eq[eq["equipamento_id"] == 4].iloc[0]
    assert e4["coletados"] == 0 and e4["entidade"] == "B"     # coletou só em 2024: parou, mas segue sendo do B
    assert ad.faixa(eq["cadastrados"], eq["coletados"]).tolist() == ["parcial", "pleno", "pleno", "parou"]


def test_atribuir_entidade_usa_o_cliente_de_mais_amostras_e_deixa_vazio_sem_amostra():
    cad = pd.concat([cadastro(), pd.DataFrame({"compartimento_id": [99], "equipamento_id": [9], "familia": "x",
                                               "tipo_compartimento": "motor"})])
    c = ad.atribuir_entidade(cad, coleta(), MAPA).drop_duplicates("equipamento_id").set_index("equipamento_id")["entidade"]
    assert c[1] == "A" and c[3] == "B" and pd.isna(c[9])
    eq, _ = ad.equipamentos_do_cadastro(ad.atribuir_entidade(cad, coleta(), MAPA), coleta(), CORTE)
    assert eq.loc[eq["equipamento_id"] == 9, "entidade"].iloc[0] == ad.SEM


def test_tabela_fecha_os_niveis_e_a_razao_sai_da_soma():
    eq, comp = eq_comp()
    t = ad.tabela(eq, CORTE, comp, p=ad.ParametrosAderencia(n_piloto=2, min_equipamentos=1))
    g = t[t["nivel"] == "geral"].iloc[0]
    assert (g["compartimentos_cadastrados"], g["compartimentos_coletados"]) == (12, 6)
    assert g["aderencia"] == pytest.approx(0.5)
    assert g["equipamentos_parciais"] == 1 and g["equipamentos_parados"] == 1 and g["equipamentos_plenos"] == 2
    cli = t[t["nivel"] == "cliente"].set_index("entidade_id")
    assert cli["compartimentos_cadastrados"].sum() == g["compartimentos_cadastrados"]   # os clientes somam o geral
    assert cli.loc["A", "aderencia"] == pytest.approx(3 / 8)
    fam = t[(t["nivel"] == "familia") & (t["entidade_id"] == ad.TODOS)]
    assert fam["compartimentos_cadastrados"].sum() == 12 and set(fam["familia"]) == {"colheitadeira", "caminhao",
                                                                                      "trator", "bomba"}
    tipos = t[t["nivel"] == "compartimento"].set_index("tipo_compartimento")
    assert tipos.loc["motor", "compartimentos_cadastrados"] == 4 and tipos.loc["motor", "compartimentos_coletados"] == 3
    assert tipos["compartimentos_cadastrados"].sum() == 12
    assert (t["base"] == "cadastro").all() and t["piloto"].sum() == (t["nivel"].isin(["cliente"]) | (t["entidade_id"] != ad.TODOS)).sum()


def test_piloto_pega_os_de_maior_volume_com_corte_possivel_e_e_estavel():
    eq = pd.DataFrame({"equipamento_id": range(1, 9), "familia": ad.SEM,
                       "entidade": ["G", "G", "G", "P", "P", "P", "U", ad.SEM], "cadastrados": [6, 6, 4, 3, 3, 3, 1, 9],
                       "coletados": [1, 0, 4, 3, 1, 0, 1, 2]})
    p = ad.ParametrosAderencia(n_piloto=5, min_equipamentos=3)
    assert ad.escolher_piloto(eq, p) == ["G", "P"]            # U tem 1 equipamento de 1 compartimento; sem id fica de fora
    assert ad.escolher_piloto(eq.sample(frac=1, random_state=1), p) == ["G", "P"]
    assert ad.escolher_piloto(eq, ad.ParametrosAderencia(n_piloto=1, min_equipamentos=3)) == ["G"]
    r = ad.resumo_piloto(eq, ["G", "P"]).set_index("entidade_id")
    assert r.loc["G", "aderencia"] == pytest.approx(5 / 16) and r.loc["P", "equipamentos_parciais"] == 1


def test_proxy_usa_o_maximo_em_36_meses_e_o_maximo_em_12():
    m = pd.date_range("2024-01-01", periods=24, freq="MS")
    base = pd.concat([
        pd.DataFrame({"equipamento_id": 1, "periodo": m, "compartimentos": [4] * 12 + [1] * 12, "entidade": "A"}),
        pd.DataFrame({"equipamento_id": 2, "periodo": m[:6], "compartimentos": 3, "entidade": "A"}),   # parou
        pd.DataFrame({"equipamento_id": 3, "periodo": [pd.Timestamp("2026-10-01")], "compartimentos": 9, "entidade": "A"}),
    ])   # o mês do corte não entra (histórico < corte)
    plano = ad.equipamentos_proxy(base, CORTE)
    eq = plano.set_index("equipamento_id")
    assert eq.loc[1, "cadastrados"] == 4 and eq.loc[1, "coletados"] == 1
    assert eq.loc[2, "cadastrados"] == 3 and eq.loc[2, "coletados"] == 0
    assert 3 not in eq.index and (eq["familia"] == ad.SEM).all()
    t = ad.tabela(plano, CORTE, base="proxy", p=ad.ParametrosAderencia(min_equipamentos=1))
    assert set(t["nivel"]) == {"geral", "cliente"} and (t["base"] == "proxy").all()   # sem família nem tipo


def test_saida_passa_no_contrato_e_vira_medidas():
    eq, comp = eq_comp()
    t = ad.tabela(eq, CORTE, comp, p=ad.ParametrosAderencia(n_piloto=2, min_equipamentos=1))
    k = ct.contrato("aderencia_hierarquica")
    assert list(t.columns) == k.nomes()
    res = ct.validar("aderencia_hierarquica", t)
    assert res and ct.aprovado(res), [r for r in res if not r["ok"]]
    m = medidas.consumo({"aderencia_hierarquica": t})
    assert set(m.loc[m["medida"].isin(medidas.SO_PYTHON), "pasta"]) == {"Aderência"}
    v = lambda nome, rec="total", val=medidas.TODOS: medidas.valor(m, nome, rec, val)  # noqa: E731
    assert v("Aderência hierárquica") == pytest.approx(0.5)
    assert v("Aderência hierárquica", "cliente", "A") == pytest.approx(3 / 8)
    assert v("Compartimentos cadastrados", "compartimento", "motor") == 4
    assert v("Equipamentos parados (aderência)") == 1
    assert np.isnan(v("Equipamentos com corte parcial", "cliente", "B"))   # zero vira vazio, como nos alertas
    assert {x.nome for x in medidas.CATALOGO if x.pasta in ("Aderência", "Perda progressiva")} == set(medidas.SO_PYTHON)


def test_sem_tabela_de_aderencia_a_rodada_nao_muda():
    assert not medidas.consumo({})["medida"].isin(medidas.SO_PYTHON).any()


def test_sql_so_de_leitura_e_com_a_janela():
    s = ad.sql_cadastro("LakehouseOel") + ad.sql_coleta(CORTE, 36)
    assert "`LakehouseOel`.bronze_s360.compartimento" in s and "2023-10-01" in s and "2026-10-01" in s
    assert not any(w in s.upper() for w in ("INSERT", "CREATE", "DROP", "DELETE", "UPDATE"))


def test_notebook_als60_empacota_com_o_modulo_e_passa_na_barreira():
    import sys
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(raiz / "scripts"))
    import fabric_bundle
    from fabric_guard import violacoes
    nb = fabric_bundle.construir_aderencia()
    texto = "\n".join("".join(c["source"]) if isinstance(c["source"], list) else c["source"] for c in nb["cells"])
    assert "def escolher_piloto(" in texto and "def mapear_s360(" in texto
    # T152: a escrita na Gold (als_fc_aderencia_hierarquica, als_fc_churn_progressivo) só pelo src/serving/gold.py
    assert violacoes(texto) == [] and "def gravar(spark" in texto
    fonte = (raiz / "notebooks/50_dev/als_60_aderencia_hierarquica.py").read_text(encoding="utf-8")
    assert violacoes(fonte) == []
    assert "aderencia_hierarquica" in fonte and "saveAsTable" not in fonte


def test_coleta_agregada_atribui_entidade_pela_soma_de_amostras():
    cad = pd.DataFrame({"compartimento_id": [1, 2], "equipamento_id": [7, 7], "familia": "f", "tipo_compartimento": "m"})
    col = pd.DataFrame({"compartimento_id": [1, 2], "cliente_id": [1, 2], "n": [1, 5],
                        "data": [pd.Timestamp("2026-05-01")] * 2})
    c = ad.atribuir_entidade(cad, col, MAPA)
    assert set(c["entidade"]) == {"B"}        # o cliente 2 tem 5 amostras no equipamento, o 1 tem 1
