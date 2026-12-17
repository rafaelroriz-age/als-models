"""T165: unidades, máquinas a reativar e KPIs de resultado nos relatórios de consumo."""
import pandas as pd

from src.serving import relatorio_executivo, relatorio_html, resultado_relatorio as rr
from tests.test_relatorio_executivo import tabelas  # noqa: F401  (fixture)

CORTE = pd.Timestamp("2026-12-01")


def reuniao():
    uni = pd.DataFrame({"data_corte": CORTE, "entidade_id": ["E1", "E1", "E2", "X9"],
                        "entidade_nome": ["Alfa", "Alfa", "Beta", "Fora"], "unidade_id": ["10", "11", "20", "90"],
                        "unidade_nome": ["Alfa Sul", "Alfa Norte", "Beta", "Fora"],
                        "laboratorio_principal": ["Lab A", "Lab A", "Lab B", "Lab B"],
                        "amostras_12m": [100, 0, 50, 5], "amostras_12m_anterior": [90, 40, 80, 5],
                        "participacao": [1.0, 0.0, 1.0, 1.0], "prev_12m_p50_rateada": [110.0, 0.0, 45.0, 5.0],
                        "meses_sem_coleta": [0, 7, 0, 0], "n_unidades": [2, 2, 1, 1],
                        "alerta": ["", "unidade parada", "queda > 20%", ""]})
    maq = pd.DataFrame({"data_corte": CORTE, "equipamento_id": ["1", "2", "3"], "entidade_id": ["E1", "E2", "E2"],
                        "cliente_nome": ["Alfa", "Beta", "Beta"], "unidade_id": ["12", "20", "20"],
                        "unidade_nome": ["Alfa Oeste", "Beta", "Beta"], "segmento": ["Mining", None, None],
                        "ultima_coleta": pd.to_datetime(["2025-01-10", "2025-03-01", "2025-05-01"]),
                        "amostras_ano_estimadas": [2.0, 2.0, 2.0], "cliente_revenda": [False, True, True]})
    kp = pd.DataFrame({"data_corte": [pd.Timestamp("2026-12-01"), pd.Timestamp("2027-01-01")] * 2,
                       "kpi": ["clientes_parados"] * 2 + ["aderencia_ativos"] * 2,
                       "rotulo": ["Clientes parados"] * 2 + ["Aderência"] * 2, "valor": [10.0, 8.0, 0.5, 0.6],
                       "unidade": ["clientes", "clientes", "%", "%"], "meta": [None, None, 0.85, 0.85],
                       "sentido": ["menor", "menor", "maior", "maior"], "fonte": "x"})
    return {"unidades": uni, "maquinas_reativar": maq, "kpis_resultado": kp}


def test_payload_unidades_maquinas_e_kpis():
    p = rr.payload(reuniao(), {"E1": 0, "E2": 1}, {})
    assert p["uni"]["id"] == ["10", "11", "20", "12"]          # X9 fora da lista de clientes; 12 só nas máquinas
    assert p["uni"]["c"] == [0, 0, 1, 0] and p["uni"]["tab"] == [1, 1, 1, 0] and p["uni"]["fora"] == 1
    assert p["uni"]["al"] == [0, 1, 2, 0] and p["uni"]["a12"][3] is None
    assert p["mr"]["n"] == [2, 1] and p["mr"]["u"] == [2, 3] and p["mr"]["rev"] == [1, 0]
    k = {x["kpi"]: x for x in p["kr"]}
    assert k["clientes_parados"]["v"] == 8 and k["clientes_parados"]["base"] == 10 and p["kr_corte"] == "2027-01-01"


def test_tabelas_do_tecnico():
    t = rr.tabelas_tecnico(reuniao())
    assert list(t["kpis"]["linha de base"]) == ["10", "50,0%"]
    assert t["maquinas_segmento"]["segmento"].tolist()[0] == "Sem segmento"
    assert t["unidades_alerta"]["alerta"].tolist() == ["Queda acima de 20%", "Parada"]
    html = relatorio_html.render({"fatos": {"g4_ok": True, "g4_total": 1, "g4_falhas": 0}, "checagens": pd.DataFrame(),
                                  "tabelas": pd.DataFrame({"tabela": []}), "resultado": t})
    assert "sec-resultado" in html and "Máquinas a reativar por segmento" in html


def test_executivo_tem_filtro_de_unidade_e_secoes(tabelas):  # noqa: F811
    t = {**relatorio_executivo.de_saidas(tabelas), **reuniao()}
    cli = t["resumo_cliente"]["cliente_id"].astype(str).tolist()[:2]
    for n in ("unidades", "maquinas_reativar"):
        t[n]["entidade_id"] = t[n]["entidade_id"].map({"E1": cli[0], "E2": cli[1]}).fillna("X9")
    p = relatorio_executivo.payload(t)
    assert {"key": "uni", "label": "Unidade (cliente do S360)"} in p["filtros"] and "mr" in p and "kr" in p
    h = relatorio_executivo.html(t)
    assert all(s in h for s in ("sec-kr", "sec-uni", "sec-mr"))
    sem = relatorio_executivo.payload({k: v for k, v in t.items() if k not in rr.TABELAS})
    assert "uni" not in sem and all(f["key"] != "uni" for f in sem["filtros"])
