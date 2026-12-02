"""T129: auditoria de 01/12 19:49 no relatório de vendas (card de 12 meses, realizado antes do Protheus, filtros
"sem país"/"sem laboratório", churn 183 × 222 mil e frase H1 sem "—")."""
import numpy as np
import pandas as pd
import pytest

from src.serving import relatorio_vendas as rv
from tests.test_relatorio_vendas import _h1, tabelas  # noqa: F401  (fixture)
from tests.test_vendas import CORTE, dados  # noqa: F401  (fixture)


def _tab(corte="2026-12-01", prev=6_464_174.0, churn=183_245.0, real_mes=6_947_000.0, real_escopo=79_770_000.0,
         churn_classe=222_485.0, comeco_protheus="2024-08-01"):
    """Tabelas mínimas com os números da rodada de 01/12 (R$ 77,57 mi previstos; 83,33 mi realizados)."""
    meses = pd.date_range("2023-12-01", periods=36, freq="MS")
    fat = [0.0 if m < pd.Timestamp(comeco_protheus) else real_mes for m in meses]
    vm = pd.DataFrame({"periodo": meses, "amostras": 70000.0, "faturamento": fat})
    per = pd.date_range(corte, periods=12, freq="MS")
    tot = pd.DataFrame({"nivel": "total", "entidade_id": "total", "data_corte": pd.Timestamp(corte), "periodo": per,
                        "h": range(1, 13), "recorrente_base": 4_925_098.0, "nao_recorrente": 1_722_321.0,
                        "churn": churn, "faturamento_p10": prev * 0.9, "faturamento_p50": prev,
                        "faturamento_p90": prev * 1.09, "versao_modelo": "t"})
    cl = pd.DataFrame({"classe": ["churn", "nao_recorrente_ativo", "novo", "reativado", "recorrente"],
                       "clientes": [823, 712, 141, 30, 222],
                       "receita_12m": [churn_classe * 12, 20_667_855.0, 700_453.0, 187_563.0,
                                       real_escopo - 20_667_855.0],
                       "receita_mensal": [churn_classe, 1_722_321.0, 58_371.0, 15_630.0, 4_925_098.0],
                       "pct_receita": [0.03, 0.25, 0.008, 0.002, 0.71],
                       "em_escopo": [False, True, False, False, True]})
    return {"forecast_vendas": tot, "vendas_mensal": vm, "vendas_classes": cl}


# (1) card de 12 meses
def test_comparacao_12m_traz_as_duas_leituras():
    c = rv.comparacao_12m(_tab())
    assert c["prev"] == pytest.approx(6_464_174.0 * 12)
    assert c["var_total"] == pytest.approx(c["prev"] / c["real_total"] - 1)
    assert c["real_escopo"] == pytest.approx(79_770_000.0)
    assert c["var_escopo"] == pytest.approx(c["prev"] / 79_770_000.0 - 1)
    assert c["var_escopo"] > c["var_total"]          # a queda "só do escopo" some na base comparável


def test_card_12m_nao_sugere_queda_so_do_escopo():
    h = rv.html_executivo(_tab())
    assert "vs últimos 12 meses (total" in h
    assert "mesma base" in h and "sem novos" in h     # leitura de mesmo escopo (D3), ao lado da total


def test_comparacao_12m_sem_classes_so_total():
    t = _tab()
    t.pop("vendas_classes")
    c = rv.comparacao_12m(t)
    assert c["var_escopo"] is None and c["var_total"] is not None
    assert "mesma base" not in rv.html_executivo(t)


# (2) realizado vazio antes do Protheus
def test_hist_deixa_vazio_o_realizado_antes_do_protheus():
    p = rv._payload(_tab())
    h = p["hist"]
    i = h["m"].index("2024-08-01")
    assert all(v is None for v in h["r"][:i]) and len(h["r"][:i]) == 8     # dez/23 a jul/24
    assert all(v is not None and v > 0 for v in h["r"][i:])


def test_hist_mantem_zero_real_depois_do_inicio():
    t = _tab()
    t["vendas_mensal"].loc[20, "faturamento"] = 0.0
    assert rv._payload(t)["hist"]["r"][20] == 0.0


def test_pagina_explica_inicio_do_protheus():
    assert "ago/24" in rv.html_executivo(_tab()) or "Ago/24" in rv.html_executivo(_tab())


# (3) opções sem país / sem laboratório somam o total
def test_opcoes_sem_pais_e_sem_lab_somam_o_total(tabelas):  # noqa: F811
    rc = pd.DataFrame({"cliente_id": tabelas["resumo_cliente"]["cliente_id"], "pais": ["Brasil", None]})
    p = rv._payload({**tabelas, "resumo_cliente": rc})
    tot = np.array(p["total"]["p50"], float)
    for k, sem in (("pais", rv.SEM_PAIS), ("lab", rv.SEM_LAB)):
        assert sem in p["dims"][k]
        por_opcao = sum(np.array(c["p50"], float) for c in p["cubo"])
        assert por_opcao == pytest.approx(tot, rel=1e-6)
        soma = sum(np.array(c["p50"], float) for i in range(len(p["dims"][k])) for c in p["cubo"] if c[k] == i)
        assert soma == pytest.approx(tot, rel=1e-6)


def test_pagina_lista_o_peso_do_sem_pais_e_sem_lab(tabelas):  # noqa: F811
    rc = pd.DataFrame({"cliente_id": tabelas["resumo_cliente"]["cliente_id"], "pais": ["Brasil", None]})
    h = rv.html_executivo({**tabelas, "resumo_cliente": rc})
    assert "sem país" in h and "sem laboratório" in h and "somam o total" in h


# (4) churn por componente × churn das classes
def test_frase_churn_explica_183_x_222():
    s = rv.frase_churn(_tab())
    assert "183" in s and "222" in s and "823" in s
    assert "perda esperada" in s and "já pararam" in s
    assert rv.frase_churn({"forecast_vendas": _tab()["forecast_vendas"]}) is None


def test_tecnico_traz_a_frase_do_churn(tabelas):  # noqa: F811
    t = _tab()
    t.update(tabelas, forecast_vendas=t["forecast_vendas"], vendas_classes=t["vendas_classes"],
             vendas_mensal=t["vendas_mensal"])
    assert "perda esperada" in rv.html_tecnico(t)


# (5) H1 sem "—"
def _cob(motivo, texto, dc):
    return {"limiar_oportunidade": 80, "dupla_contagem": dc,
            "h1_diagnostico": {"limiar": 80, "motivo": motivo, "motivo_texto": texto, "vivos_no_corte": 40,
                               "vivos_acima_limiar": 1, "vivos_no_limiar": 30, "negocios_no_horizonte": 1,
                               "entidades_no_horizonte": 1, "entidades_em_escopo": 0, "opp_total": 70.0}}


def test_h1_sem_numero_diz_por_que_sem_traco():
    for motivo, texto, dc in (
            ("poucas_oportunidades", "só 1 oportunidade(s) viva(s) acima de 80% no horizonte",
             {"opp_total": 70.0, "pct_em_escopo": 0.0, "pct_ja_projetada": 0.0}),
            ("sem_oportunidade_acima_do_limiar", "nenhuma viva",
             {"opp_total": 0.0, "pct_em_escopo": None, "pct_ja_projetada": None})):
        linhas = rv.itens_h1(_cob(motivo, texto, dc))
        s = " ".join(linhas)
        assert "—" not in s.replace("R$ —", "")
        assert texto in s and "não" in s.lower()
        assert not any("são de clientes" in x for x in linhas)


def test_h1_com_numero_continua_igual():
    s = " ".join(rv.itens_h1(_cob("ok", "", {"opp_total": 9e5, "pct_em_escopo": 63.18, "pct_ja_projetada": 12.7})))
    assert "63%" in s and "13%" in s and "são de clientes" in s
