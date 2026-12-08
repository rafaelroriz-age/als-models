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
