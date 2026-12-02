"""T130: ações sugeridas coerentes com a queda real (casos sintéticos iguais aos exemplos da auditoria de 01/12)."""
import pandas as pd

from src.serving import resumo_cliente as rc
from src.serving.contrato import CLASSES_CLIENTE

BASE = {"alerta_tipo": None, "faixa_risco_churn": "baixo", "pct_achieved": 0.9, "variacao_prev_3m": 0.0,
        "classe": "recorrente", "realizado_12m": 1000.0}


def test_queda_forte_em_12m_de_cliente_grande_nao_e_manter():      # Raízen: 58,6 mil → 32,8 mil (−44%), risco 1%
    r = {**BASE, "realizado_12m": 32803.0, "realizado_12m_anterior": 58580.0, "variacao_12m": -0.44,
         "prob_churn_3m": 0.01}
    assert rc.acao(r) == rc.ACOES["queda_12m"]


def test_queda_12m_ignora_base_pequena_e_queda_moderada():
    pequeno = {**BASE, "realizado_12m_anterior": 20.0, "variacao_12m": -0.6}
    moderada = {**BASE, "realizado_12m_anterior": 5000.0, "variacao_12m": -0.15}
    assert rc.acao(pequeno) == rc.ACOES["manter"] and rc.acao(moderada) == rc.ACOES["manter"]


def test_queda_12m_vem_depois_dos_alertas_do_mes():
    r = {**BASE, "realizado_12m_anterior": 5000.0, "variacao_12m": -0.5, "alerta_tipo": "queda"}
    assert rc.acao(r) == rc.ACOES["queda"]


def _hist(vals, corte="2026-11-01"):
    ps = pd.date_range(end=pd.Timestamp(corte) - pd.DateOffset(months=1), periods=len(vals), freq="MS")
    return pd.DataFrame({"entidade_id": "c", "periodo": ps, "realizado": vals})


def test_cliente_zerado_ha_3_meses_depois_de_volume_nao_e_nao_recorrente_ativo():   # Cosan
    cl = rc._classe(_hist([4800.0] * 6 + [0, 0, 0, 0]), pd.Timestamp("2026-11-01"))
    assert cl["c"] == "zerado" and "zerado" in CLASSES_CLIENTE


def test_zerado_so_ha_2_meses_ou_volume_baixo_mantem_a_classe_original():
    assert rc._classe(_hist([4800.0] * 8 + [0, 0]), pd.Timestamp("2026-11-01"))["c"] != "zerado"
    assert rc._classe(_hist([1.0] * 3 + [0] * 7), pd.Timestamp("2026-11-01"))["c"] != "zerado"


def test_acao_do_parado_recente():
    r = {**BASE, "classe": "zerado", "realizado_12m_anterior": 5000.0, "variacao_12m": -0.1}
    assert rc.acao(r) == rc.ACOES["zerado"]


def test_contagem_com_acao_separa_inativos_e_parados():
    A = rc.ACOES
    acoes = pd.Series([A["inativo"]] * 3 + [A["parado"]] * 2 + [A["manter"]]
                      + [A["queda_12m"], A["churn"], A["sem_envio"]])
    assert rc.contar_acoes(acoes) == {"clientes": 9, "com_acao": 3, "inativos": 3, "parados": 2, "manter": 1}


def test_zerado_e_queda_12m_entram_na_prioridade():
    A = rc.ACOES
    df = pd.DataFrame({"cliente_id": ["a", "b"], "acao_sugerida": [A["queda_12m"], A["zerado"]],
                       "realizado_12m": [100.0, 50.0], "alerta_tipo": [None, None]})
    p = rc.priorizar(df)
    assert list(p["amostras_em_jogo"]) == [100.0, 50.0] and set(p["prioridade"]) <= {"alta", "media", "baixa"}
