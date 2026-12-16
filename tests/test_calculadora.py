import os
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from conftest import CALCULADORA_V8, CALCULADORA_V9, RAIZ, exige
from src.features.calculadora import (achar_calculadora, amostras_3_por_compartimento, amostras_ano,
                                      calculadoras, coletas_compartimento, faturamento_dealer, ler_calculadora,
                                      msc_amostras_ano, versao_da_planilha)

SETORES_SD = ["Construção/Mineração", "Agro", "Florestal"]


def test_retroescavadeira_1000h():
    assert amostras_ano(1, 1000, [250, 1000, 500, 500, 500, 500]) == 13


def test_frota_multiplica():
    assert amostras_ano(556, 2000, [250, 1000, 500, 500, 500]) == 556 * 22


def test_arredonda_para_baixo_e_ignora_intervalo_invalido():
    assert coletas_compartimento(999, 250) == 3
    assert coletas_compartimento(1000, 0) == 0
    assert coletas_compartimento(1000, None) == 0


def test_faturamento_dealer_padrao():
    assert faturamento_dealer(12279) == pytest.approx(12279 * 0.05 * 1950)


def test_msc_e_tres_por_compartimento():
    assert msc_amostras_ano(100) == 600
    assert amostras_3_por_compartimento(1, 7) == 21


# --- versão e escolha do arquivo (sem planilha real) ---

def test_versao_do_nome_da_planilha():
    assert versao_da_planilha(Path("Calculadora de amostras v9 - horimetros preventiva - maio.2026 (1).xlsx")) == "v9"
    assert versao_da_planilha("Calculadora de amostras v8 - horimetros preventiva - out.2022.xlsx") == "v8"


def test_sem_versao_no_nome_falha():
    with pytest.raises(ValueError):
        versao_da_planilha("Calculadora.xlsx")


def _toque(pasta: Path, nomes: list[str]) -> None:
    for n in nomes:
        (pasta / n).touch()


def test_escolhe_versao_mais_nova_por_numero(tmp_path, monkeypatch):
    monkeypatch.delenv("ALS_CALCULADORA", raising=False)
    _toque(tmp_path, ["Calculadora de amostras v8 - a.xlsx", "Calculadora de amostras v9 - b.xlsx",
                      "Calculadora de amostras v10 - c.xlsx"])
    assert versao_da_planilha(achar_calculadora(tmp_path)) == "v10"  # 10 > 9, não ordem alfabética
    assert versao_da_planilha(achar_calculadora(tmp_path, versao="v8")) == "v8"
    assert list(calculadoras(tmp_path)) == ["v8", "v9", "v10"]


def test_versao_repetida_na_pasta_falha(tmp_path, monkeypatch):
    monkeypatch.delenv("ALS_CALCULADORA", raising=False)
    _toque(tmp_path, ["Calculadora de amostras v9 - a.xlsx", "Calculadora de amostras v9 - a (1).xlsx"])
    with pytest.raises(ValueError):
        calculadoras(tmp_path)


def test_variavel_de_ambiente_escolhe_o_arquivo(tmp_path, monkeypatch):
    arquivo = tmp_path / "Calculadora de amostras v8 - x.xlsx"
    arquivo.touch()
    monkeypatch.setenv("ALS_CALCULADORA", str(arquivo))
    assert achar_calculadora(tmp_path) == arquivo


# --- números da planilha real (v9 e v8) ---

@exige(CALCULADORA_V9)
def test_totais_v9():
    b, _ = ler_calculadora(CALCULADORA_V9)
    assert set(b["versao"]) == {"v9"} and len(b) == 50
    sd = b[b["variante"] == "sem_diesel"].groupby("setor")["amostras_ano_planilha"].sum()
    assert sd["Construção/Mineração"] == 10048
    assert sd["Agro"] == 1520
    assert sd["Florestal"] == 87
    assert sd.sum() == 11655
    com = b[b["variante"] == "com_diesel"]
    assert com["amostras_ano_planilha"].sum() == 12656
    assert com["amostras_3_por_comp_planilha"].sum() == 10095 + 1062 + 168 == 11325


@exige(CALCULADORA_V8)
def test_totais_v8():
    b, _ = ler_calculadora(CALCULADORA_V8)
    sd = b[b["variante"] == "sem_diesel"].groupby("setor")["amostras_ano_planilha"].sum()
    assert sd["Construção/Mineração"] == 12279
    assert sd["Agro"] == 2117
    assert sd["Florestal"] == 91
    assert sd.sum() == 14487


@exige(CALCULADORA_V8)
@exige(CALCULADORA_V9)
def test_diff_v8_para_v9():
    b8, _ = ler_calculadora(CALCULADORA_V8)
    b9, _ = ler_calculadora(CALCULADORA_V9)
    t8 = b8[b8["variante"] == "sem_diesel"].groupby("setor")["amostras_ano_planilha"].sum()
    t9 = b9[b9["variante"] == "sem_diesel"].groupby("setor")["amostras_ano_planilha"].sum()
    variacao = (t9 / t8 - 1).round(3)
    assert variacao["Construção/Mineração"] == -0.182
    assert variacao["Agro"] == -0.282
    assert variacao["Florestal"] == -0.044
    assert round(t9.sum() / t8.sum() - 1, 3) == -0.195
    # efeito do piso ⌊uso ÷ intervalo⌋: colheitadeira de 300 h/ano vai de 3 para 0 amostras
    col8 = b8[(b8["setor"] == "Agro") & (b8["familia"] == "COLHEITADEIRA") & (b8["variante"] == "sem_diesel")]
    col9 = b9[(b9["setor"] == "Agro") & (b9["familia"] == "COLHEITADEIRA") & (b9["variante"] == "sem_diesel")]
    assert col8["amostras_ano_planilha"].item() == 3 and col9["amostras_ano_planilha"].item() == 0


@exige(CALCULADORA_V8)
def test_reproduz_planilha_v8():
    _confere_reproducao(CALCULADORA_V8)


@exige(CALCULADORA_V9)
def test_reproduz_planilha_v9():
    _confere_reproducao(CALCULADORA_V9)


def _confere_reproducao(path: Path) -> None:
    blocos, comps = ler_calculadora(path)
    assert len(blocos) == 50
    divergentes = blocos[~blocos["reproduz"]]
    # Únicos blocos que não batem: caminhões do agro "com diesel", com células da planilha quebradas.
    assert set(divergentes["familia"]) <= {"CAMINHÕES", "CAMINHÕES CANA"}
    assert set(divergentes["setor"]) == {"Agro"} and set(divergentes["variante"]) == {"com_diesel"}
    assert blocos["familia"].nunique() >= 20


@exige(CALCULADORA_V9)
def test_causa_das_divergencias_agro_v9():
    """Documenta a causa (docs_fabric/38 §4, pergunta 4): a planilha tem zeros digitados e uma referência errada."""
    ws = openpyxl.load_workbook(CALCULADORA_V9)["AGRO-Calc Real base preventiva"]
    # CAMINHÕES com diesel: três coletas digitadas como 0 no lugar da fórmula ROUNDDOWN (6, 3 e 3 coletas)
    assert ws["AF34"].value == 0 and ws["AF38"].value == 0 and ws["AF39"].value == 0
    assert str(ws["AF35"].value).startswith("=ROUNDDOWN")
    # CAMINHÕES CANA com diesel: total copia o bloco sem diesel (=AJ10) e deixa de fora o DIESEL (3 coletas × 15)
    assert ws["AJ29"].value == "=AJ10"
    assert ws["AF29"].value == "=SUM(AF33:AF39)*AF26"


# --- arquivos versionados em specs/ ---

def test_specs_tem_v8_e_v9():
    fam = pd.read_csv(RAIZ / "specs" / "calculadora_familias.csv")
    comp = pd.read_csv(RAIZ / "specs" / "calculadora_compartimentos.csv")
    assert fam.groupby("versao").size().to_dict() == {"v8": 50, "v9": 50}
    assert set(comp["versao"]) == {"v8", "v9"}


# --- T148: frequência de coleta por família e compartimento ---

def _blocos_comps():
    from src.features.calculadora import frequencia_coleta  # noqa: F401
    b = pd.DataFrame([
        dict(versao="v9", aba="A", setor="Agro", familia="TRATOR", detalhe="x", variante="sem_diesel", maquinas=1,
             horas_ano=1000.0, km_ano=None, meses_ano=3.0, n_compartimentos=2),
        dict(versao="v9", aba="A", setor="Agro", familia="TRATOR", detalhe="y", variante="sem_diesel", maquinas=1,
             horas_ano=500.0, km_ano=None, meses_ano=12.0, n_compartimentos=1),
        dict(versao="v9", aba="A", setor="Agro", familia="CAMINHAO", detalhe=None, variante="sem_diesel", maquinas=1,
             horas_ano=0.0, km_ano=60000.0, meses_ano=None, n_compartimentos=1),
    ])
    c = pd.DataFrame([
        dict(versao="v9", aba="A", familia="TRATOR", variante="sem_diesel", linha=1, compartimento="MOTOR",
             intervalo=250.0, coletas_planilha=4.0, coletas_python=4.0),
        dict(versao="v9", aba="A", familia="TRATOR", variante="sem_diesel", linha=2, compartimento="DIFERENCIAL",
             intervalo=1000.0, coletas_planilha=1.0, coletas_python=1.0),
        dict(versao="v9", aba="A", familia="TRATOR", variante="sem_diesel", linha=1, compartimento="MOTOR",
             intervalo=500.0, coletas_planilha=1.0, coletas_python=1.0),
        dict(versao="v9", aba="A", familia="CAMINHAO", variante="sem_diesel", linha=9, compartimento="MOTOR",
             intervalo=15000.0, coletas_planilha=4.0, coletas_python=4.0),
    ])
    return b, c


def test_frequencia_separa_blocos_repetidos_pela_ordem():
    from src.features.calculadora import frequencia_coleta
    b, c = _blocos_comps()
    f = frequencia_coleta(b, c)
    assert len(f) == 4
    x = f[f["detalhe"] == "x"]
    assert x["n_compartimentos"].tolist() == [2, 2]
    assert x["coletas_ano"].tolist() == [4, 1]
    assert f[f["detalhe"] == "y"]["intervalo"].tolist() == [500.0]


def test_frequencia_unidade_sazonalidade_e_de_para_vazio():
    from src.features.calculadora import frequencia_coleta
    b, c = _blocos_comps()
    f = frequencia_coleta(b, c)
    assert set(f[f["familia"] == "CAMINHAO"]["unidade"]) == {"km"}
    assert set(f[f["familia"] == "TRATOR"]["unidade"]) == {"h"}
    assert f[f["detalhe"] == "x"]["sazonal"].all()
    assert not f[f["detalhe"] == "y"]["sazonal"].any()
    assert not f[f["familia"] == "CAMINHAO"]["sazonal"].any()  # meses desconhecidos não viram sazonal
    assert f["sem_uso_informado"].tolist() == [False] * 4
    assert f["familia_equipamento_id"].isna().all()
    assert (f["de_para"] == "sem_de_para").all()


def test_frequencia_recusa_contagem_inconsistente():
    from src.features.calculadora import frequencia_coleta
    b, c = _blocos_comps()
    with pytest.raises(ValueError):
        frequencia_coleta(b, c.iloc[:-1])


def test_spec_frequencia_coleta_familias():
    f = pd.read_csv(RAIZ / "specs" / "frequencia_coleta_familias.csv")
    assert set(f["versao"]) == {"v9"}
    assert set(f["setor"]) == set(SETORES_SD)
    assert f["familia"].nunique() >= 20
    assert (f.groupby(["aba", "familia", "detalhe", "variante"], dropna=False)["n_compartimentos"].first() > 0).all()
    assert f["coletas_ano"].min() >= 0
    assert f["intervalo"].dropna().ge(0).all() and f["intervalo"].fillna(0).le(0).sum() == 5  # compartimentos sem intervalo na planilha
    assert set(f["unidade"]) <= {"h", "km"}
    assert f.loc[f["sazonal"], "meses_ano"].between(1, 11).all()


def test_frequencia_caminhao_sem_km_infere_unidade_pelo_intervalo():
    from src.features.calculadora import frequencia_coleta
    b, c = _blocos_comps()
    b.loc[2, ["horas_ano", "km_ano"]] = [None, None]
    c.loc[3, "coletas_python"] = 0.0
    f = frequencia_coleta(b, c)
    cam = f[f["familia"] == "CAMINHAO"].iloc[0]
    assert cam["unidade"] == "km" and cam["sem_uso_informado"] and cam["coletas_ano"] == 0


# --- T155: diff v8 × v9 por compartimento (docs_fabric/38 §1) ---

def _comps_diff(linhas: list[tuple]) -> pd.DataFrame:
    """linhas: (versao, aba, familia, variante, compartimento, intervalo)."""
    return pd.DataFrame([dict(versao=v, aba=a, setor="Agro", familia=f, variante=var, linha=1,
                              compartimento=c, intervalo=i, coletas_planilha=None, coletas_python=None)
                         for v, a, f, var, c, i in linhas])


def test_diff_alinha_familia_repetida_pela_ordem():
    from src.features.calculadora import diff_versoes
    # TRATOR de pneu aparece duas vezes na aba, com MOTOR em cada bloco: o 2º MOTOR da v8 vai com o 2º da v9
    comps = _comps_diff([
        ("v8", "A", "TRATOR", "sem_diesel", "MOTOR", 250.0),
        ("v8", "A", "TRATOR", "sem_diesel", "MOTOR", 250.0),
        ("v9", "A", "TRATOR", "sem_diesel", "MOTOR", 500.0),
        ("v9", "A", "TRATOR", "sem_diesel", "MOTOR", 250.0),
    ])
    d = diff_versoes(comps)
    assert d["ordem"].tolist() == [0]
    assert d["intervalo_v8"].tolist() == [250.0] and d["intervalo_v9"].tolist() == [500.0]
    assert d["motivo"].tolist() == ["intervalo_mudou"]


def test_diff_nao_lista_compartimento_igual():
    from src.features.calculadora import diff_versoes
    comps = _comps_diff([
        ("v8", "A", "TRATOR", "sem_diesel", "ARREFECIMENTO", 1000.0),
        ("v9", "A", "TRATOR", "sem_diesel", "ARREFECIMENTO", 1000.0),
    ])
    assert diff_versoes(comps).empty


def test_diff_marca_celula_vazia_e_compartimento_so_numa_versao():
    from src.features.calculadora import diff_versoes
    comps = _comps_diff([
        ("v8", "A", "CAMINHAO", "sem_diesel", "DIESEL", None),
        ("v9", "A", "CAMINHAO", "sem_diesel", "DIESEL", 15000.0),
        ("v8", "A", "CAMINHAO", "sem_diesel", "COMANDOS", 30000.0),
        ("v9", "A", "CAMINHAO", "sem_diesel", "TRANSMISSAO", 15000.0),
        ("v8", "A", "CAMINHAO", "sem_diesel", "PARADO", None),
        ("v9", "A", "CAMINHAO", "sem_diesel", "PARADO", None),
    ])
    d = diff_versoes(comps).set_index("compartimento")["motivo"].to_dict()
    assert d == {"DIESEL": "vazio_v8", "COMANDOS": "so_v8", "TRANSMISSAO": "so_v9", "PARADO": "vazio_nas_duas"}


def test_diff_exige_versoes_presentes():
    from src.features.calculadora import diff_versoes
    comps = _comps_diff([("v9", "A", "TRATOR", "sem_diesel", "MOTOR", 500.0)])
    with pytest.raises(ValueError):
        diff_versoes(comps)


def test_spec_diff_v8_v9_bate_com_a_funcao():
    from src.features.calculadora import diff_versoes
    comps = pd.read_csv(RAIZ / "specs" / "calculadora_compartimentos.csv")
    gravado = pd.read_csv(RAIZ / "specs" / "calculadora_diff_v8_v9.csv")
    refeito = diff_versoes(comps).reset_index(drop=True)
    pd.testing.assert_frame_equal(gravado, refeito, check_dtype=False)
    # números do 38 §1: 4 células vazias nas duas versões (não mudam), o resto é diferença de intervalo
    assert gravado["motivo"].value_counts().to_dict()["vazio_nas_duas"] == 4
    assert set(gravado["motivo"]) <= {"intervalo_mudou", "vazio_nas_duas"}
    # sem diesel (a variante da tabela do 38 §1): 40 linhas, 25 de 250 → 500 h e 15 de 1.250 → 1.500 h
    mudou = gravado[(gravado["motivo"] == "intervalo_mudou") & (gravado["variante"] == "sem_diesel")]
    assert len(mudou) == 40
    assert mudou.groupby("setor").size().to_dict() == {"Agro": 16, "Construção/Mineração": 7, "Florestal": 17}
    assert mudou[["intervalo_v8", "intervalo_v9"]].value_counts().to_dict() == {(250.0, 500.0): 25, (1250.0, 1500.0): 15}


def test_efeito_sem_escavadeira_v8_v9():
    """docs_fabric/38 §1: sem a Escavadeira (556 máquinas), o sem diesel vai de 2.255 para 1.647 (−27,0%)."""
    fam = pd.read_csv(RAIZ / "specs" / "calculadora_familias.csv")
    sd = fam[fam["variante"] == "sem_diesel"]
    tot = sd.groupby("versao")["amostras_ano_planilha"].sum()
    esc = sd[sd["familia"] == "Escavadeira"].groupby("versao")["amostras_ano_planilha"].sum()
    assert (tot["v8"], tot["v9"]) == (14487, 11655)
    sem8, sem9 = tot["v8"] - esc["v8"], tot["v9"] - esc["v9"]
    assert (sem8, sem9) == (2255, 1647)
    assert round(sem9 / sem8 - 1, 3) == -0.270
    # a Escavadeira responde por 78,5% da queda total (2.832 amostras/ano)
    assert round((esc["v8"] - esc["v9"]) / (tot["v8"] - tot["v9"]), 3) == 0.785


# --- T154: de-para da família da Calculadora com familia_equipamento_id (docs_fabric/38 §3.1) ---

def _modelos():
    return pd.DataFrame([
        dict(familia=10, modelo="ESCAVADEIRA 320D", fabricante="CAT", equipamentos=80),
        dict(familia=10, modelo="PC200", fabricante="KOM", equipamentos=20),
        dict(familia=11, modelo="RETROESCAVADEIRA 416", fabricante="CAT", equipamentos=50),
        dict(familia=12, modelo="HARVESTER H8", fabricante="PONSSE", equipamentos=30),
        dict(familia=12, modelo="FORWARDER ELEPHANT", fabricante="PONSSE", equipamentos=30),
        dict(familia=13, modelo="MOTONIVELADORA 140K 6WD", fabricante="CAT", equipamentos=10),
    ])


def test_casar_modelo_palavra_inteira_e_acento():
    from src.features.calculadora import casar_modelo
    assert casar_modelo("Escavadeira 320D") == ["Escavadeira"]
    assert casar_modelo("RETROESCAVADEIRA 416") == ["Retroescavadeira"]  # "ESCAVADEIRA" dentro de outra palavra não casa
    assert casar_modelo("Pá Carregadeira 950") == ["Pá carregadeira"]
    assert casar_modelo("MOTONIVELADORA 6WD") == ["Motoniveladora com 6WD"]
    assert casar_modelo("PC200") == [] and casar_modelo(None) == []
    assert casar_modelo("CAMINHÃO TRATOR AXOR") == ["CAMINHÕES"]           # cavalo mecânico não é trator de pneu
    assert casar_modelo("BOMBA DE POLPA") == []                           # bomba industrial não é moto-bomba


def test_propor_de_para_confianca_e_cobertura():
    from src.features.calculadora import propor_de_para
    d = propor_de_para(_modelos()).set_index("familia")
    assert d.loc["Escavadeira", "familia_equipamento_ids"] == "10"
    assert d.loc["Escavadeira", "equipamentos_cobertos"] == 100     # PC200 agora casa pelo código do modelo
    assert d.loc["Escavadeira", "confianca"] == "alta"
    assert d.loc["Retroescavadeira", "confianca"] == "alta"
    assert d.loc["Motoniveladora com 6WD", "familia_equipamento_ids"] == "13"
    assert d.loc["HARVESTER", "familia_equipamento_ids"] == "12" and d.loc["FORWARDER", "familia_equipamento_ids"] == "12"
    assert d.loc["HARVESTER", "confianca"] == "baixa"          # id 12 mistura duas famílias que não são irmãs
    assert d.loc["PULVERIZADOR", "confianca"] == "sem_correspondencia" and d.loc["PULVERIZADOR", "familia_equipamento_ids"] == ""


# T154 fechada (16/12/2026): o `modelo` do S360 é quase sempre o código comercial (5080E, CH570, 310P), não o tipo.
@pytest.mark.parametrize("modelo,familia", [
    ("5080E", "TRATOR DE PNEU (5000)"), ("5090 E", "TRATOR DE PNEU (5000)"), ("7230J", "TRATOR DE PNEU"),
    ("8400R", "TRATOR DE PNEU"), ("6190J", "TRATOR DE PNEU"), ("TRATOR BH 180 4X4", "TRATOR DE PNEU"),
    ("CH570", "COLHEDORA DE CANA"), ("CH 570", "COLHEDORA DE CANA"), ("C570", "COLHEDORA DE CANA"),
    ("AUSTOFT 9900", "COLHEDORA DE CANA"), ("3520", "COLHEDORA DE CANA"), ("JOHN DEERE CH670 2L COLHE", "COLHEDORA DE CANA"),
    ("S780", "COLHEITADEIRA"), ("CR8.90", "COLHEITADEIRA"),
    ("CP770", "COTTON PICKER"), ("C690", "COTTON PICKER"), ("COLHEITADEIRA JOHN DEERE CP690", "COTTON PICKER"),
    ("M4030", "PULVERIZADOR"), ("4730", "PULVERIZADOR"), ("UNIPORT 3030", "PULVERIZADOR"),
    ("310P", "Retroescavadeira"), ("310 P", "Retroescavadeira"), ("3CX", "Retroescavadeira"), ("580N", "Retroescavadeira"),
    ("B95C", "Retroescavadeira"), ("416F2", "Retroescavadeira"),
    ("524K", "Pá carregadeira"), ("L60H", "Pá carregadeira"), ("624P", "Pá carregadeira"), ("621E", "Pá carregadeira"),
    ("W130B", "Pá carregadeira"), ("WA200-6", "Pá carregadeira"), ("644 G", "Pá carregadeira"),
    ("320", "Escavadeira"), ("210G", "Escavadeira"), ("EC140D", "Escavadeira"), ("PC210-10M0", "Escavadeira"),
    ("DX225LL", "Escavadeira"),
    ("D61EX-23M0", "Tratores de esteira"), ("D6T", "Tratores de esteira"), ("850J", "Tratores de esteira"),
    ("2050M", "Tratores de esteira"),
    ("140K", "Motoniveladora"), ("670G", "Motoniveladora"), ("RG170B", "Motoniveladora"), ("140", "Motoniveladora"),
    ("672G", "Motoniveladora com 6WD"), ("MOTONIVELADORA 140K 6WD", "Motoniveladora com 6WD"),
    ("895.2", "FORWARDER"), ("1910E", "FORWARDER"), ("ELEPHANT KING", "FORWARDER"),
    ("HARVESTER ERGO", "HARVESTER"), ("1270G", "HARVESTER"),
    ("SKIDDER 635H 6X6", "SKIDDER"), ("748H", "SKIDDER"), ("FELLER 643L", "FELLER"), ("903M", "FELLER"),
    ("L855E", "FELLER"), ("870D", "FELLER"), ("859MH", "HARVESTER"), ("2144G", "HARVESTER"), ("H855E", "HARVESTER"),
    ("540-170", "Manipulador"), ("MTX-1033", "Manipulador"),
    ("450AJ", "PLATAFORMAS?"), ("Z-45/25", "PLATAFORMAS?"), ("HA16SPX", "PLATAFORMAS?"),
    ("UTV POLARIS RANGER HD", "UTILITÁRIO"), ("MOTO BOMBA OM 447 - A", "MOTO-BOMBA"),
    ("FH 540", "CAMINHÕES"), ("M.BENZ ATEGO 2730K 6X4", "CAMINHÕES"), ("VW 26.280 CRM 6X4", "CAMINHÕES"),
    ("CAVALO MEC IVECO STRALIS 800S48TZ", "CAMINHÕES"), ("G540 A6X4 XT", "CAMINHÕES"), ("793D", "CAMINHÕES"),
    ("1097 - CAMINHÃO TRATOR AXOR 3344 S/33 6X4", "CAMINHÕES"),
    ("MB AXOR3131 8X4 TRANS.CCT", "CAMINHÕES CANA"),
])
def test_classificar_modelo_por_codigo(modelo, familia):
    from src.features.calculadora import classificar_modelo
    assert classificar_modelo(modelo) == familia


@pytest.mark.parametrize("modelo", [
    "-", "(vazio)", "SN", "MODELO", None, "D6", "X15", "DC13-72A", "S570", "L330", "BOMBA DE POLPA", "REDUTOR",
    "MB OF-1721 E6 MARCOPOLO TORINO", "SD70 ACE", "R107", "959ML", "LS855E", "PLASSER - CAMINHAO DE LINHA OBW8 12 V", "CP11GC", "DX800", "G97", "LG1750", "CS54B", "GP050MX",
])
def test_classificar_modelo_nao_inventa(modelo):
    from src.features.calculadora import classificar_modelo
    assert classificar_modelo(modelo) is None


def test_propor_de_para_parcela_irmas_e_minimo():
    from src.features.calculadora import propor_de_para
    m = pd.DataFrame([
        dict(familia=20, modelo="7230J", fabricante=1, equipamentos=70),
        dict(familia=20, modelo="5080E", fabricante=1, equipamentos=30),
        dict(familia=20, modelo="-", fabricante=2, equipamentos=500),     # sem modelo: fora da pureza
        dict(familia=21, modelo="PC200", fabricante=3, equipamentos=3),     # menos de 5 equipamentos casados: fora
        dict(familia=21, modelo="REDUTOR", fabricante=3, equipamentos=40),
        dict(familia=22, modelo="CH570", fabricante=1, equipamentos=40),
        dict(familia=22, modelo="XYZ1", fabricante=1, equipamentos=10),     # não reconhecido: pureza 0,8
    ])
    d = propor_de_para(m).set_index("familia")
    assert d.loc["TRATOR DE PNEU", "familia_equipamento_ids"] == "20" and d.loc["TRATOR DE PNEU", "confianca"] == "alta"
    # irmã no mesmo id (Trator de pneu × 5000): não é "misto", mas o id não separa as duas → no máximo média
    assert d.loc["TRATOR DE PNEU (5000)", "familia_equipamento_ids"] == "20"
    assert d.loc["TRATOR DE PNEU (5000)", "confianca"] == "média"
    assert d.loc["Escavadeira", "confianca"] == "sem_correspondencia"
    assert d.loc["COLHEDORA DE CANA", "confianca"] == "média"
    assert d.loc["COLHEDORA DE CANA", "ids_detalhe"] == "22:média:0.80"


def test_propor_de_para_compartimentos_rebaixam_e_ativos_contam():
    from src.features.calculadora import propor_de_para
    m = pd.DataFrame([dict(familia=30, modelo="CH570", fabricante=1, equipamentos=50),
                      dict(familia=31, modelo="S780", fabricante=1, equipamentos=50)])
    tipos = pd.DataFrame([
        dict(familia=30, tipo_compartimento="MOTOR DE COMBUSTÃO", n=100),
        dict(familia=30, tipo_compartimento="ENGRENAGENS", n=150),
        dict(familia=31, tipo_compartimento="ESPECIAL", n=900),          # não é máquina móvel: rebaixa
        dict(familia=31, tipo_compartimento="MOTOR DE COMBUSTÃO", n=10),
    ])
    ativos = pd.DataFrame([dict(familia=30, periodo="12m", equipamentos=400),
                           dict(familia=31, periodo="12m", equipamentos=70),
                           dict(familia=30, periodo="36m_ant", equipamentos=999)])
    d = propor_de_para(m, tipos=tipos, ativos=ativos).set_index("familia")
    assert d.loc["COLHEDORA DE CANA", "confianca"] == "alta"
    assert d.loc["COLHEDORA DE CANA", "compartimentos"] == "consistente"
    assert d.loc["COLHEDORA DE CANA", "equipamentos_cobertos"] == 400      # ativos em 12 meses dos ids
    assert d.loc["COLHEITADEIRA", "confianca"] == "média" and d.loc["COLHEITADEIRA", "compartimentos"] == "inconsistente"


def test_spec_familia_de_para_fechada_sem_dado_de_cliente():
    d = pd.read_csv(RAIZ / "specs" / "familia_de_para.csv", keep_default_na=False)
    assert "aguarda_saida_t153" not in set(d["confianca"])
    assert set(d["confianca"]) <= {"alta", "média", "baixa", "sem_correspondencia"}
    assert (d["familia_equipamento_ids"] != "").sum() >= 15
    assert not any(c in d.columns for c in ("cliente", "cliente_id", "equipamento_id", "modelo"))
    f = pd.read_csv(RAIZ / "specs" / "frequencia_coleta_familias.csv", keep_default_na=False)
    casadas = d[d["familia_equipamento_ids"] != ""].set_index("familia")
    for fam, r in casadas.iterrows():
        linhas = f[f["familia"] == fam]
        assert set(linhas["familia_equipamento_id"]) == {r["familia_equipamento_ids"]}
        assert set(linhas["de_para"]) == {f"casado_{r['confianca']}"}


def test_frequencia_coleta_preenche_de_para():
    from src.features.calculadora import frequencia_coleta, propor_de_para
    b, c = _blocos_comps()
    dp = pd.DataFrame([dict(familia="TRATOR", familia_equipamento_ids="7;9", confianca="alta")])
    f = frequencia_coleta(b, c, de_para=dp)
    t = f[f["familia"] == "TRATOR"]
    assert set(t["familia_equipamento_id"]) == {"7;9"} and set(t["de_para"]) == {"casado_alta"}
    assert set(f[f["familia"] == "CAMINHAO"]["de_para"]) == {"sem_de_para"}


def test_spec_familia_de_para_cobre_as_22_familias():
    d = pd.read_csv(RAIZ / "specs" / "familia_de_para.csv", keep_default_na=False)
    f = pd.read_csv(RAIZ / "specs" / "frequencia_coleta_familias.csv")
    assert set(d["familia"]) == set(f["familia"]) and len(d) == f["familia"].nunique()
    assert {"familia", "familia_equipamento_ids", "regra", "equipamentos_cobertos", "confianca"} <= set(d.columns)
