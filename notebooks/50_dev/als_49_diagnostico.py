"""Diagnóstico do ambiente Fabric (rodar PRIMEIRO, antes do als_kpi_completo). Autocontido: não usa `src/`.

Só lê (SELECT ... LIMIT) e grava um arquivo pequeno em Files/als_oilmodel/saida/_diagnostico.json. Verifica:
Spark/Python, bibliotecas, lakehouse padrão anexado, leitura das tabelas de origem e escrita em Files.
T80: varre o catálogo (SHOW SCHEMAS/TABLES e colunas) atrás de pedido/ordem/compra/kit/frasco e grava
_catalogo_pedidos.json (tabela, colunas casadas, linhas, min/max das datas).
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
# T80 (M6, frascos): varredura SÓ DE LEITURA do catálogo atrás de "ordem de compra", kit e frasco.
# Lista schemas e tabelas (SHOW), lê só o schema (colunas) das tabelas do S360 e das que casam pelo nome, e conta
# linhas e min/max das datas só das que casam. Grava Files/als_oilmodel/saida/_catalogo_pedidos.json.
import re  # noqa: E402

PADRAO_PEDIDO = re.compile(r"pedido|ordem|compra|order|purchase|kit|frasco|bottle", re.I)
SCHEMA_S360 = "bronze_s360"
SCHEMAS_CONHECIDOS = ["bronze_s360", "silver_zoho", "silver_protheus"]
TIPOS_DATA = ("date", "timestamp", "timestamp_ntz")


def _q(*partes):
    return ".".join([f"`{lakehouse}`"] + [f"`{p}`" for p in partes])


def varrer_catalogo():
    try:
        schemas = [str(r[0]).split(".")[-1] for r in spark.sql(f"SHOW SCHEMAS IN `{lakehouse}`").collect()]  # noqa: F821
    except Exception:  # noqa: BLE001 - lakehouse sem schemas listáveis: usa os conhecidos
        schemas = SCHEMAS_CONHECIDOS
    resumo = {"schemas": {}, "achados": []}
    for sch in schemas:
        try:
            tabs = [r["tableName"] for r in spark.sql(f"SHOW TABLES IN {_q(sch)}").collect()  # noqa: F821
                    if not r["isTemporary"]]
        except Exception as e:  # noqa: BLE001
            resumo["schemas"][sch] = f"erro: {type(e).__name__}"
            continue
        resumo["schemas"][sch] = len(tabs)
        for t in tabs:
            casa_nome = bool(PADRAO_PEDIDO.search(t))
            if not (casa_nome or sch == SCHEMA_S360):
                continue
            try:
                campos = spark.table(_q(sch, t)).schema.fields  # noqa: F821
            except Exception:  # noqa: BLE001
                campos = []
            cols = [f.name for f in campos if PADRAO_PEDIDO.search(f.name)]
            if casa_nome or cols:
                datas = [f.name for f in campos if f.dataType.typeName() in TIPOS_DATA][:3]
                resumo["achados"].append({"schema": sch, "tabela": t, "casa_nome": casa_nome,
                                          "colunas_casadas": cols, "colunas_data": datas})
    for a in resumo["achados"]:
        alvo = _q(a["schema"], a["tabela"])
        try:
            a["linhas"] = int(spark.sql(f"SELECT COUNT(*) AS n FROM {alvo}").collect()[0]["n"])  # noqa: F821
            for c in a["colunas_data"]:
                r = spark.sql(f"SELECT MIN(`{c}`) AS mi, MAX(`{c}`) AS ma FROM {alvo}").collect()[0]  # noqa: F821
                a[f"min_{c}"], a[f"max_{c}"] = str(r["mi"]), str(r["ma"])
        except Exception as e:  # noqa: BLE001
            a["erro"] = f"{type(e).__name__}: {str(e)[:120]}"
    os.makedirs(saida, exist_ok=True)
    with open(os.path.join(saida, "_catalogo_pedidos.json"), "w", encoding="utf-8") as f:
        json.dump({"lakehouse": lakehouse, "padrao": PADRAO_PEDIDO.pattern, **resumo}, f, ensure_ascii=False,
                  indent=1, default=str)
    for a in resumo["achados"]:
        print(f"  {a['schema']}.{a['tabela']}: linhas={a.get('linhas')} colunas={a['colunas_casadas']}")
    return f"{len(resumo['achados'])} tabelas casadas em {len(resumo['schemas'])} schemas"


checar("catálogo: pedido/ordem/compra/kit/frasco (T80)", varrer_catalogo)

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
