"""T52: diagnóstico "só aparece o Brasil" — país do laboratório, funil por etapa e veredito, com dados sintéticos."""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

from fabric_deploy import celulas_codigo  # noqa: E402

NB = RAIZ / "notebooks/50_dev/als_53_diagnostico_segmento_lab.py"


def _regras() -> dict:
    """Executa só a célula das regras puras (sem Spark)."""
    txt = next("".join(c["source"]) for c in celulas_codigo(NB.read_text(encoding="utf-8"))
               if "def sql_funil" in "".join(c["source"]))
    ns = {"re": __import__("re"), "unicodedata": __import__("unicodedata")}
    exec(txt, ns)  # noqa: S102
    return ns


def test_pais_pelo_fuso_e_depois_pelo_nome():
    pais = _regras()["pais_sugerido"]
    assert pais("Lab A", "America/Sao_Paulo") == ("Brasil", "fuso")
    assert pais("Lab B", "Europe/Istanbul") == ("Turquia", "fuso")
    assert pais("Lab C", "Europe/Prague") == ("Rep. Tcheca", "fuso")
    assert pais("Lab D", "America/Santiago") == ("Chile", "fuso")
    assert pais("Lab E", "America/Monterrey") == ("México", "fuso")
    assert pais("ALS Česká Lípa", None) == ("Rep. Tcheca", "nome")
    assert pais("ALS México", "") == ("México", "nome")
    assert pais("Lab X", "America/Lima") == ("outro/indefinido", "fuso")


def test_funil_e_veredito_mostram_onde_cada_pais_some():
    ns = _regras()
    db = sqlite3.connect(":memory:")
    # lab 1 (Brasil): uma boa e uma excluída; lab 2 (Chile): sem compartimento; lab 3 (Turquia): data velha
    tabelas = {
        "amostra": pd.DataFrame(
            [(1, 1, 1, 100, "2025-03-01", None, 0), (2, 1, 1, 100, "2025-03-01", None, 1),
             (3, 2, None, 200, "2025-03-01", None, 0), (4, 3, 1, 200, "0001-01-01", "2012-01-01", 0)],
            columns=["id", "laboratorio_id", "compartimento_id", "cliente_id", "data_coleta",
                     "data_entrada_laboratorio", "excluido"]),
        "compartimento": pd.DataFrame({"id": [1], "equipamento_id": [10]}),
        "equipamento": pd.DataFrame({"id": [10]}),
        "cliente": pd.DataFrame({"id": [100, 200], "id_cigam": [" ab1 ", None], "codigo_legado": [None, None]}),
        "accounts": pd.DataFrame({"erp_id": ["AB1", "AB1"]}),
    }
    for nome, df in tabelas.items():
        df.to_sql(nome, db, index=False)
    cur = db.execute(ns["sql_funil"](lambda _s, t: t, "2010-01-01", "2023-11-01", "2026-11-01"))
    nomes = [d[0] for d in cur.description]
    funil = [dict(zip(nomes, linha)) for linha in cur.fetchall()]
    por_lab = {f["laboratorio_id"]: f for f in funil}
    assert por_lab[1]["total"] == 2 and por_lab[1]["chave_no_zoho"] == 1   # conta Zoho repetida não duplica
    labs = [{"id": 1, "pais": "Brasil"}, {"id": 2, "pais": "Chile"}, {"id": 3, "pais": "Turquia"},
            {"id": 4, "pais": "México"}]
    v = {x["pais"]: x for x in ns["veredito"](labs, funil)}
    assert "H6" in v["Brasil"]["situacao"] and v["Brasil"]["cliente_cadastrado"] == 1
    assert "com_compartimento" in v["Chile"]["situacao"]
    assert "data_na_janela" in v["Turquia"]["situacao"]
    assert "SEM amostras" in v["México"]["situacao"]
    assert "NÃO ESTÁ" in v["Rep. Tcheca"]["situacao"]
