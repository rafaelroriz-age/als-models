"""T49: diagnóstico de segmento no Fabric (als_53): regras puras e SQL por cliente, com dados sintéticos (sem Spark)."""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

from fabric_deploy import celulas_codigo  # noqa: E402

NB = RAIZ / "notebooks/50_dev/als_53_diagnostico_segmento_lab.py"


def _regras() -> dict:
    ns = {"re": __import__("re"), "unicodedata": __import__("unicodedata")}
    cels = ["".join(c["source"]) for c in celulas_codigo(NB.read_text(encoding="utf-8"))]
    for chave in ("def sql_funil", "def sql_clientes_segmento"):   # país/_simples e regras do T49
        exec(next(c for c in cels if chave in c), ns)  # noqa: S102
    return ns


def _q(schema, tab):
    return f"{schema}_{tab}"


def _banco():
    db = sqlite3.connect(":memory:")
    # cliente 1: 3 amostras (2 no lab 7, 1 no lab 8); 2: 1; 3: 2 (uma excluída); 4: fora da janela
    tabelas = {
        "bronze_s360_amostra": pd.DataFrame(
            [(1, 1, 7, "2026-05-10", None, 0), (2, 1, 7, "2026-06-10", None, 0), (3, 1, 8, None, "2026-07-01", 0),
             (4, 2, 7, "2026-05-02", None, 0), (5, 3, 8, "2026-08-02", None, 0), (6, 3, 8, "2026-08-03", None, 1),
             (7, 3, 8, "2026-08-04", None, 0), (8, 4, 7, "2024-01-01", None, 0)],
            columns=["id", "cliente_id", "laboratorio_id", "data_coleta", "data_entrada_laboratorio", "excluido"]),
        "bronze_s360_cliente": pd.DataFrame(
            {"id": [1, 2, 3, 4], "id_cigam": ["C1", "C2", "XX", None], "codigo_legado": [None, None, None, "L4"],
             "seguimento_cliente_id": [10, None, 10, None], "setor_cliente_id": [None, 5, 5, None]}),
        "silver_zoho_accounts": pd.DataFrame(
            {"erp_id": ["c1", "c2", "L4", "l4"], "segmento": ["Mining", "-", None, ""],
             "setor": ["Mineração", "Cana", None, " Grãos "]}),
    }
    for nome, df in tabelas.items():
        df.to_sql(nome, db, index=False)
    return db


def test_sql_um_registro_por_cliente_com_lab_dominante_e_ponte_zoho():
    ns = _regras()
    sql = ns["sql_clientes_segmento"](_q, "2026-01-01", "2026-09-01", ["segmento", "setor"],
                                      ["seguimento_cliente_id", "setor_cliente_id"])
    df = pd.read_sql(sql, _banco()).set_index("cliente_id")
    assert sorted(df.index) == [1, 2, 3]                       # 4 está fora da janela
    assert df.loc[1, "amostras"] == 3 and df.loc[1, "laboratorio_id"] == 7 and df.loc[1, "n_labs"] == 2
    assert df.loc[3, "amostras"] == 2                          # a excluída não conta
    assert df.loc[1, "casa_zoho"] == 1 and df.loc[3, "casa_zoho"] == 0   # erp_id casa sem diferença de caixa
    assert df.loc[1, "z_segmento"] == "Mining" and df.loc[3, "z_segmento"] is None
    assert df.loc[2, "z_setor"] == "Cana" and df.loc[1, "s_seguimento_cliente_id"] == 10


def _quadro_preparado():
    ns = _regras()
    df = pd.DataFrame({"cliente_id": [1, 2, 3], "amostras": [10, 5, 2], "laboratorio_id": [7, 7, 8],
                       "casa_zoho": [1, 1, 0], "z_segmento": ["Mining", "-", None], "z_setor": [None, "Cana", None],
                       "s_seguimento_cliente_id": [10.0, None, 11]})
    d, campos = ns["preparar"](df, {"seguimento_cliente_id": {"10": "Mining"}})
    return ns, d, campos


def test_vazio_e_preparar_com_nomes_do_dominio():
    ns, d, campos = _quadro_preparado()
    assert all(ns["vazio"](v) for v in (None, float("nan"), "", " - ", "--", "N/A"))
    assert not ns["vazio"]("Mining")
    assert campos == ["zoho_segmento", "zoho_setor", "s360_seguimento_cliente_id"]
    assert list(d["sem_segmento"]) == [False, True, True]       # traço e nulo = sem segmento
    assert list(d["p_s360_seguimento_cliente_id"]) == ["Mining", None, "cod:11"]


def test_preenchimento_entre_os_sem_segmento():
    ns, d, campos = _quadro_preparado()
    p = {x["campo"]: x for x in ns["preenchimento"](d, campos)}
    assert p["(todos sem segmento)"]["clientes"] == 2 and p["(todos sem segmento)"]["amostras"] == 7
    assert p["zoho_setor"]["clientes"] == 1 and p["zoho_setor"]["pct_amostras"] == round(100 * 5 / 7, 1)
    assert p["s360_seguimento_cliente_id"]["amostras"] == 2     # só o cliente 3 (cod:11)
    assert p["ALGUM campo candidato"]["clientes"] == 2 and p["NENHUM campo candidato"]["clientes"] == 0


def test_concordancia_ignora_acento_e_caixa_e_so_conta_quem_tem_os_dois():
    ns = _regras()
    d = pd.DataFrame({"amostras": [1, 2, 4, 8], "p_zoho_segmento": ["Mineração", "Cana", "Grãos", None],
                      "p_zoho_setor": ["mineracao", "Soja", None, "X"]})
    r = ns["concordancia"](d, ["zoho_segmento", "zoho_setor"])
    assert len(r) == 1 and r[0]["clientes_com_os_dois"] == 2
    assert r[0]["iguais"] == 1 and r[0]["diferentes"] == 1 and r[0]["amostras_diferentes"] == 2
    assert ns["concordancia"](d.assign(p_zoho_setor=None), ["zoho_segmento", "zoho_setor"]) == []


def test_mapa_codigo_zoho_e_cruzamento_com_laboratorio():
    ns = _regras()
    d = pd.DataFrame({"cliente_id": [1, 2, 3, 4], "amostras": [10, 20, 30, 40], "laboratorio_id": [7, 7, 8, 8],
                      "casa_zoho": [1, 1, 0, 0], "sem_segmento": [False, False, True, True],
                      "p_zoho_segmento": ["Cana", "Cana", None, None],
                      "p_s360_seguimento_cliente_id": ["cod:1", "cod:1", "cod:2", None]})
    campos = ["zoho_segmento", "s360_seguimento_cliente_id"]
    m = ns["mapa_codigo_zoho"](d, campos)
    assert m == [{"campo": "s360_seguimento_cliente_id", "valor": "cod:1", "clientes": 2,
                  "segmento_zoho_mais_comum": "Cana", "pct": 100.0, "segmentos_zoho_distintos": 1}]
    labs = [{"id": 7, "nome": "Lab BR", "pais": "Brasil", "operacao_id": 1},
            {"id": 8, "nome": "Lab CL", "pais": "Chile", "operacao_id": 2}]
    x = {r["laboratorio_id"]: r for r in ns["cruzamento_lab"](d, campos, labs)}
    assert x["7"]["amostras_sem_segmento"] == 0 and x["7"]["pct_sem_segmento"] == 0
    assert x["8"]["amostras_sem_segmento"] == 70 and x["8"]["sem_segmento_com_candidato"] == 30
    assert x["8"]["sem_segmento_sem_zoho"] == 70 and x["8"]["pais"] == "Chile"
    paises = {p["pais"]: p for p in ns["por_pais"](list(x.values()))}
    assert paises["Chile"]["pct_sem_segmento"] == 100.0 and paises["Brasil"]["laboratorios"] == 1
