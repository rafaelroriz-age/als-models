"""T138: laboratório e país inferidos por outras tabelas; o medido não muda e os totais também não."""
import pandas as pd

from src.pipeline.laboratorio import (SEM_LAB, completar_laboratorio, fontes_laboratorio)

LABS = pd.DataFrame({"id": [1, 11, 99], "nome": ["Contagem", "Chile Lab", "Outro"],
                     "operacao_id": ["BRASIL", "CHILE", "MEXICO"]})


def _mix():
    return pd.DataFrame({"cliente_id": ["A", "B"], "laboratorio_id": ["1", SEM_LAB], "principal": [True, True],
                         "participacao": [1.0, 1.0], "amostras_12m": [10.0, 5.0]})


def _atrib():
    return pd.DataFrame({"pais": ["Brasil", None], "laboratorio_principal_nome": ["Contagem", "sem laboratório"],
                         "grupo_lab": ["Contagem", "sem_laboratorio"]}, index=pd.Index(["A", "B"], name="cliente_id"))


def test_medido_nunca_muda_e_inferido_segue_a_ordem():
    f = fontes_laboratorio(
        recebimento=pd.DataFrame({"cliente_id": ["A", "B"], "laboratorio_id": [11, 11], "amostras": [3, 4]}),
        historico=pd.DataFrame({"cliente_id": ["B", "C"], "laboratorio_id": [99, 99], "amostras": [9, 9]}))
    out, cob = completar_laboratorio(_atrib(), _mix(), LABS, f, entidades=["C"])
    assert out.loc["A", "origem_laboratorio"] == "medido" and out.loc["A", "laboratorio_principal_nome"] == "Contagem"
    assert out.loc["B", "origem_laboratorio"] == "inferido" and out.loc["B", "fonte_laboratorio"] == "recebimento"
    assert out.loc["B", "laboratorio_principal_nome"] == "Chile Lab" and out.loc["B", "pais"] == "Chile"
    assert out.loc["C", "fonte_laboratorio"] == "historico_cliente" and out.loc["C", "pais"] == "México"
    assert cob.query("campo=='laboratorio' and fonte=='recebimento'")["clientes"].iat[0] == 1


def test_pais_cai_para_operacao_e_zoho_sem_laboratorio():
    out, _ = completar_laboratorio(_atrib(), _mix(), LABS, {}, entidades=["C", "D"],
                                   operacao_cliente=pd.Series({"B": "Chile", "C": "Brasil"}),
                                   pais_zoho=pd.Series({"C": "Argentina", "D": "Peru"}))
    assert out.loc["B", "pais"] == "Chile" and out.loc["B", "fonte_pais"] == "operacao_cliente"
    assert out.loc["C", "pais"] == "Brasil" and out.loc["D", "fonte_pais"] == "zoho_pais"
    assert out["origem_laboratorio"].isna().loc[["B", "C", "D"]].all()     # país não vira laboratório


def test_filial_so_com_tabela_e_usuario_por_ultimo():
    f = fontes_laboratorio(
        filial_cliente=pd.DataFrame({"cliente_id": ["B", "C"], "filial": ["01", "02"], "valor": [5, 1]}),
        filial_lab=pd.DataFrame({"filial": ["01"], "laboratorio_id": [11]}),
        usuario=pd.DataFrame({"cliente_id": ["B", "C"], "laboratorio_id": [1, 99]}))
    out, _ = completar_laboratorio(_atrib(), _mix(), LABS, f, entidades=["C"])
    assert out.loc["B", "fonte_laboratorio"] == "filial_protheus"
    assert out.loc["C", "fonte_laboratorio"] == "usuario_padrao"
    sem_tabela = fontes_laboratorio(filial_cliente=pd.DataFrame({"cliente_id": ["B"], "filial": ["01"]}))
    assert sem_tabela["filial_protheus"].empty


def test_totais_antes_e_depois_iguais_e_cobertura_pondera():
    venda = pd.Series({"A": 100.0, "B": 40.0, "C": 60.0})
    antes = _atrib()
    f = fontes_laboratorio(recebimento=pd.DataFrame({"cliente_id": ["B"], "laboratorio_id": [11], "amostras": [1]}))
    out, cob = completar_laboratorio(antes, _mix(), LABS, f, entidades=["C"], peso=venda)
    assert venda.reindex(out.index).sum() == venda.sum()          # sem filtro nada some nem duplica
    assert len(out) == 3 and out.index.is_unique
    assert abs(cob.query("fonte=='recebimento'")["pct_peso"].iat[0] - 0.2) < 1e-9
    assert antes.loc["A"].tolist() == out.loc["A", antes.columns].tolist()   # o medido é idêntico
