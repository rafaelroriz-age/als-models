import pandas as pd
import pytest

from src.pipeline.segmento import (classificar_causas, concordancia, funil, limpar_rotulo, lista_valida,
                                   segmento_atual)

# Contas Zoho sintéticas (CNPJ de 14 dígitos → entidade = raiz de 8 dígitos)
CNPJ = {k: f"{i:08d}000199" for i, k in enumerate(["ok", "c2", "c3", "c4", "c5"], start=11111111)}
RAIZ = {k: v[:8] for k, v in CNPJ.items()}


@pytest.fixture
def contas():
    linhas = [
        ("1", CNPJ["ok"], "Grains"),             # tem segmento: não entra
        ("2", CNPJ["c2"], None), ("3", CNPJ["c2"], "--"),           # C2: vazio e traço
        ("4", CNPJ["c3"], "N/A"),                                   # C3: texto fora da lista
        ("5", CNPJ["c4"], "-"), ("6", CNPJ["c4"], "-"), ("7", CNPJ["c4"], "Road"),  # C4: conflito
        ("8", CNPJ["c5"], ""),                                      # vazio, mas a planilha tem (C5)
    ]
    return pd.DataFrame(linhas, columns=["zoho_id", "cnpj", "segmento"]).assign(
        erp_id=None, conta="x", razao_social="x")


@pytest.fixture
def lista():
    return lista_valida(pd.Series(["Grains", "Road", "Sugar cane", "'-", None, "Consumer products."]))


def test_limpar_rotulo():
    s = limpar_rotulo(pd.Series([" Grains ", "-", "--", "", None, "Consumer products.", "Mid stream"]))
    assert s.iloc[0] == "Grains" and s.iloc[1:5].isna().all()
    assert s.iloc[5] == "Consumer products" and s.iloc[6] == "Mid-stream"


def test_lista_valida_sem_traco(lista):
    assert lista == {"Grains", "Road", "Sugar cane", "Consumer products"}


def test_segmento_atual_igual_ao_pipeline(contas):
    seg = segmento_atual(contas)
    assert seg[RAIZ["ok"]] == "Grains"
    assert seg[RAIZ["c4"]] == "sem_segmento"   # moda "-" ganha de "Road"
    assert seg[RAIZ["c2"]] == "sem_segmento"


def test_uma_causa_por_cliente(contas, lista):
    ents = pd.Series([RAIZ[k] for k in ["ok", "c2", "c3", "c4", "c5"]] + ["s360:99"])
    outros = pd.DataFrame({"entidade": [RAIZ["c5"]], "origem": ["planilha"], "segmento": ["Sugar cane"]})
    c = classificar_causas(ents, contas, lista, outros).set_index("entidade")
    assert RAIZ["ok"] not in c.index          # cliente com segmento não entra
    assert c.loc["s360:99", "causa"] == "C1"
    assert c.loc[RAIZ["c2"], "causa"] == "C2"
    assert c.loc[RAIZ["c3"], "causa"] == "C3"
    assert c.loc[RAIZ["c4"], "causa"] == "C4"
    assert c.loc[RAIZ["c4"], "segmento_sugerido"] == "Road"
    assert c.loc[RAIZ["c5"], "causa_zoho"] == "C2" and c.loc[RAIZ["c5"], "causa"] == "C5"
    assert c.loc[RAIZ["c5"], "outro_campo"] == "planilha"
    assert c.loc[RAIZ["c5"], "segmento_sugerido"] == "Sugar cane"


def test_outro_campo_fora_da_lista_nao_vira_c5(contas, lista):
    outros = pd.DataFrame({"entidade": [RAIZ["c2"]], "origem": ["planilha"], "segmento": ["-"]})
    c = classificar_causas(pd.Series([RAIZ["c2"]]), contas, lista, outros)
    assert c["causa"].iloc[0] == "C2"


def test_funil_faixas_e_classes(contas, lista):
    ents = pd.Series([RAIZ[k] for k in ["ok", "c2", "c3", "c4"]] + ["s360:99"])
    c = classificar_causas(ents, contas, lista)
    consumo = pd.DataFrame({"entidade": list(ents), "amostras_12m": [1000.0, 400, 300, 200, 100],
                            "classe": ["recorrente", "recorrente", "esporadico", "esporadico", "recorrente"]})
    r = funil(c, consumo, faixas=(1, 2))
    tot = r["geral"].set_index("medida")
    assert tot.loc["clientes", "valor"] == 5 and tot.loc["sem_segmento_clientes", "valor"] == 4
    assert tot.loc["sem_segmento_amostras", "valor"] == 1000
    causas = r["por_causa"].set_index("causa")
    assert causas.loc["C2", "amostras"] == 400 and causas.loc["C1", "clientes"] == 1
    assert causas["pct_amostras_grupo"].sum() == pytest.approx(1.0)
    faixa = r["por_faixa"].set_index("faixa")
    assert faixa.loc["top 1", "amostras"] == 400 and faixa.loc["top 2", "pct_amostras_grupo"] == pytest.approx(0.7)
    classe = r["por_classe"].set_index("classe")
    assert classe.loc["esporadico", "clientes"] == 2


def test_concordancia():
    zoho = pd.Series({"a": "Grains", "b": "Road", "c": "sem_segmento", "d": "Grains"})
    cs = pd.Series({"a": "Grains", "b": "Mobile", "c": "Road"})
    r = concordancia(zoho, cs)
    assert r["ambos"] == 2 and r["iguais"] == 1 and r["pct"] == pytest.approx(0.5)


# ---------------------------------------------------------------- T50: segmento final com origem
from src.pipeline.segmento import (ORIGENS, ParametrosSegmento, herdar_grupo, inferir_pela_frota,  # noqa: E402
                                   resumo_origem, segmento_final)


def _fontes(*linhas):
    return pd.DataFrame(list(linhas), columns=["entidade", "origem", "segmento"])


def test_origens_na_ordem_do_doc20():
    assert ORIGENS == ("zoho", "outro_campo_zoho", "planilha", "s360", "grupo", "inferido", "sem_segmento")


def test_segmento_final_ordem_de_confianca(contas, lista):
    ents = pd.Series([RAIZ[k] for k in ["ok", "c2", "c3", "c4", "c5"]] + ["s360:1", "s360:2", "s360:3"])
    fontes = _fontes(
        (RAIZ["ok"], "planilha", "Road"),              # Zoho vale mais que a planilha
        (RAIZ["c2"], "s360", "Road"), (RAIZ["c2"], "outro_campo_zoho", "Sugar cane"),  # outro campo > S360
        (RAIZ["c3"], "planilha", "Grains"), (RAIZ["c3"], "s360", "Road"),               # planilha > S360
        ("s360:1", "s360", "Road"),
        ("s360:2", "planilha", "N/A"),                 # N/A nunca conta como segmento
    )
    r = segmento_final(ents, contas, fontes, lista=lista).set_index("entidade")
    assert (r.loc[RAIZ["ok"], "segmento"], r.loc[RAIZ["ok"], "segmento_origem"]) == ("Grains", "zoho")
    assert (r.loc[RAIZ["c2"], "segmento"], r.loc[RAIZ["c2"], "segmento_origem"]) == ("Sugar cane", "outro_campo_zoho")
    assert (r.loc[RAIZ["c3"], "segmento"], r.loc[RAIZ["c3"], "segmento_origem"]) == ("Grains", "planilha")
    assert (r.loc["s360:1", "segmento"], r.loc["s360:1", "segmento_origem"]) == ("Road", "s360")
    for e in ("s360:2", "s360:3"):
        assert (r.loc[e, "segmento"], r.loc[e, "segmento_origem"]) == ("sem_segmento", "sem_segmento")
    assert set(r["segmento_origem"]) <= set(ORIGENS)


def test_zoho_traco_nao_ganha_de_segmento_valido(contas):
    """C4: duas contas com traço e uma com Road → o traço é vazio, vale Road (origem zoho)."""
    r = segmento_final(pd.Series([RAIZ["c4"]]), contas).set_index("entidade")
    assert (r.loc[RAIZ["c4"], "segmento"], r.loc[RAIZ["c4"], "segmento_origem"]) == ("Road", "zoho")


def test_sem_fontes_reproduz_o_zoho_do_pipeline(contas):
    ents = pd.Series([RAIZ[k] for k in ["ok", "c2", "c3", "c5"]] + ["s360:9"])
    r = segmento_final(ents, contas).set_index("entidade")["segmento"]
    atual = segmento_atual(contas).reindex(ents).fillna("sem_segmento")
    assert r.reindex(ents).tolist() == atual.tolist()


def test_lista_descarta_rotulo_fora_e_unifica_grafia(contas, lista):
    fontes = _fontes((RAIZ["c2"], "planilha", "Mining"), (RAIZ["c3"], "planilha", "grains"))
    r = segmento_final(pd.Series([RAIZ["c2"], RAIZ["c3"]]), contas, fontes, lista=lista).set_index("entidade")
    assert r.loc[RAIZ["c2"], "segmento_origem"] == "sem_segmento"       # "Mining" fora da lista
    assert r.loc[RAIZ["c3"], "segmento"] == "Grains"                     # grafia da lista


def test_nao_altera_dados_de_origem(contas, lista):
    fontes = _fontes((RAIZ["c2"], "planilha", "Road"))
    grupos = pd.DataFrame({"entidade": [RAIZ["c2"], RAIZ["c3"]], "grupo": ["g", "g"]})
    c0, f0, g0 = contas.copy(), fontes.copy(), grupos.copy()
    segmento_final(pd.Series([RAIZ["c2"], RAIZ["c3"]]), contas, fontes, lista=lista, grupos=grupos,
                   p=ParametrosSegmento(usar_grupo=True))
    pd.testing.assert_frame_equal(contas, c0)
    pd.testing.assert_frame_equal(fontes, f0)
    pd.testing.assert_frame_equal(grupos, g0)


def test_heranca_por_grupo_desligada_por_padrao(contas):
    ents = pd.Series([RAIZ["ok"], RAIZ["c2"]])
    grupos = pd.DataFrame({"entidade": [RAIZ["ok"], RAIZ["c2"]], "grupo": ["g1", "g1"]})
    r = segmento_final(ents, contas, grupos=grupos).set_index("entidade")
    assert r.loc[RAIZ["c2"], "segmento_origem"] == "sem_segmento"
    r = segmento_final(ents, contas, grupos=grupos, p=ParametrosSegmento(usar_grupo=True)).set_index("entidade")
    assert (r.loc[RAIZ["c2"], "segmento"], r.loc[RAIZ["c2"], "segmento_origem"]) == ("Grains", "grupo")


def test_herdar_grupo_so_de_cadastro_e_moda():
    conhecidos = pd.DataFrame({"entidade": ["a", "b", "c"], "segmento": ["Road", "Road", "Grains"],
                               "segmento_origem": ["zoho", "planilha", "inferido"]})
    grupos = pd.DataFrame({"entidade": ["a", "b", "c", "x", "y"], "grupo": ["g", "g", "g", "g", "h"]})
    h = herdar_grupo(pd.Series(["x", "y"]), grupos, conhecidos).set_index("entidade")["segmento"]
    assert h.to_dict() == {"x": "Road"}        # y: grupo sem nenhum segmento de cadastro


def _frota_conhecida():
    # 3 clientes de cana com tratores (fam 1) e 1 de mineração com caminhões (fam 2)
    return pd.DataFrame({"entidade": ["a", "b", "c", "d", "x", "y", "z"],
                         "familia": ["1", "1", "1", "2", "1", "2", "1"],
                         "n_equip": [10, 8, 5, 20, 6, 2, 4]})


def test_inferir_pela_frota_com_limiar_e_frota_minima():
    seg = pd.DataFrame({"entidade": ["a", "b", "c", "d"], "segmento": ["Sugar cane"] * 3 + ["Mining"],
                        "segmento_origem": ["zoho"] * 4})
    frota = _frota_conhecida()
    frota = pd.concat([frota, pd.DataFrame({"entidade": ["w", "w"], "familia": ["1", "2"], "n_equip": [3, 3]})])
    inf = inferir_pela_frota(pd.Series(["x", "y", "z", "w"]), frota, seg,
                             ParametrosSegmento(usar_inferido=True, limiar_inferido=0.6, min_equip_inferido=3))
    inf = inf.set_index("entidade")["segmento"]
    assert inf.get("x") == "Sugar cane" and inf.get("z") == "Sugar cane"
    assert "y" not in inf                       # só 2 equipamentos (< min_equip)
    assert "w" not in inf                       # metade cana, metade mineração: abaixo do limiar


def test_inferido_desligado_por_padrao_e_marcado_quando_ligado(contas):
    ents = pd.Series([RAIZ["ok"], "s360:7"])
    frota = pd.DataFrame({"entidade": [RAIZ["ok"], "s360:7"], "familia": ["1", "1"], "n_equip": [5, 5]})
    r = segmento_final(ents, contas, frota=frota).set_index("entidade")
    assert r.loc["s360:7", "segmento_origem"] == "sem_segmento"
    r = segmento_final(ents, contas, frota=frota,
                       p=ParametrosSegmento(usar_inferido=True)).set_index("entidade")
    assert (r.loc["s360:7", "segmento"], r.loc["s360:7", "segmento_origem"]) == ("Grains", "inferido")


def test_resumo_origem_mostra_todas_as_origens_e_sem_segmento():
    tab = pd.DataFrame({"entidade": ["a", "b", "c"], "segmento_origem": ["zoho", "planilha", "zoho"]})
    r = resumo_origem(tab, pd.Series({"a": 60.0, "b": 40.0, "c": 0.0})).set_index("segmento_origem")
    assert list(r.index) == list(ORIGENS)
    assert r.loc["sem_segmento", "clientes"] == 0 and r.loc["sem_segmento", "amostras"] == 0
    assert r.loc["zoho", "clientes"] == 2 and r.loc["zoho", "pct_amostras"] == pytest.approx(0.6)
    assert r["pct_amostras"].sum() == pytest.approx(1.0)
