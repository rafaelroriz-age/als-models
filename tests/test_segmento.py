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
