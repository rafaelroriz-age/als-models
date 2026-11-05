"""Diagnóstico do ambiente Fabric (rodar PRIMEIRO, antes do als_kpi_completo). Autocontido: não usa `src/`.

Só lê (SELECT ... LIMIT) e grava um arquivo pequeno em Files/als_oilmodel/saida/_diagnostico.json. Verifica:
Spark/Python, bibliotecas, lakehouse padrão anexado, leitura das tabelas de origem e escrita em Files.
Resultado: uma linha por checagem (OK/FALHA) e o JSON. Nenhuma tabela é criada. Ver docs_fabric/18.
"""
# %% [parameters]
lakehouse = "LakehouseOel"   # lakehouse de origem da leitura (o mesmo do als_kpi_completo)

# %%
import importlib
import json
import os
import platform
import sys

res = []


def checar(nome, fn):
    try:
        det = fn()
        res.append({"checagem": nome, "ok": True, "detalhe": str(det)[:300]})
    except Exception as e:  # noqa: BLE001 - o objetivo é relatar, não parar
        res.append({"checagem": nome, "ok": False, "detalhe": f"{type(e).__name__}: {str(e)[:300]}"})
    r = res[-1]
    print(("OK    " if r["ok"] else "FALHA ") + r["checagem"] + " -> " + r["detalhe"])


# %%
checar("python", lambda: f"{platform.python_version()} em {platform.system()}")
checar("spark", lambda: spark.version)  # noqa: F821 - `spark` já existe no notebook do Fabric
for lib in ("pandas", "numpy", "pyarrow", "scipy", "statsmodels", "sklearn", "lightgbm"):
    checar(f"lib:{lib}", lambda lib=lib: getattr(importlib.import_module(lib), "__version__", "ok"))

# %%
FILES = "/lakehouse/default/Files"
checar("lakehouse padrão anexado (Files montado)", lambda: os.listdir(FILES)[:10] if os.path.isdir(FILES)
       else (_ for _ in ()).throw(FileNotFoundError(f"{FILES} não existe: anexe o lakehouse ao notebook")))
checar("notebookutils (ambiente Fabric)", lambda: __import__("notebookutils").__name__)

# %%
for schema, tabela in (("bronze_s360", "amostra"), ("bronze_s360", "compartimento"), ("bronze_s360", "equipamento"),
                       ("bronze_s360", "cliente"), ("silver_zoho", "accounts")):
    alvo = f"`{lakehouse}`.{schema}.{tabela}"
    checar(f"leitura {schema}.{tabela}", lambda alvo=alvo: spark.sql(f"SELECT * FROM {alvo} LIMIT 5").columns[:6])  # noqa: F821

# %%
saida = os.path.join(FILES, "als_oilmodel", "saida")


def escrever_e_ler():
    os.makedirs(saida, exist_ok=True)
    p = os.path.join(saida, "_diagnostico.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"gravado_por": "als_49_diagnostico", "python": sys.version}, f)
    with open(p, encoding="utf-8") as f:
        return json.load(f)["gravado_por"]


checar("escrita em Files/als_oilmodel/saida", escrever_e_ler)

# %%
falhas = [r for r in res if not r["ok"]]
print(f"\nRESUMO: {len(res) - len(falhas)} OK, {len(falhas)} FALHA")
for r in falhas:
    print(f"  FALHA: {r['checagem']} -> {r['detalhe']}")
try:
    with open(os.path.join(saida, "_diagnostico.json"), "w", encoding="utf-8") as f:
        json.dump({"lakehouse": lakehouse, "resultados": res}, f, ensure_ascii=False, indent=1)
except Exception as e:  # noqa: BLE001
    print(f"não gravou o relatório: {e}")
