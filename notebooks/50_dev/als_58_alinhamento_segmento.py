"""T142: alinhamento de setor/segmento Zoho × S360 (docs_fabric/37 §1–§3; módulo src/pipeline/segmento_alinhamento.py).

Só leitura do lakehouse (SELECT em temp views `v_als_src_*`/`v_als_seg_*`). Relaciona o cliente S360 à conta Zoho pela
ponte da T14 (id_cigam/codigo_legado → erp_id), mede a cobertura de segmento antes (S360 só, Zoho só = pipeline atual)
e depois (alinhado), lista os conflitos e usa o segmento do Zoho onde o do S360 falta, com a coluna `origem`
(s360/zoho/conflito/sem_segmento). Prioriza clientes antigos (1ª amostra antes da janela de 12 meses) e, dentro de
cada grupo, o maior volume 12m. Grava só arquivos em Files/als_oilmodel/saida/segmento_alinhamento/ e imprime só
agregados e categorias (nenhum nome de cliente). Nenhuma tabela permanente; nada é alterado no S360 nem no Zoho.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")       # vazio = 1º dia do mês corrente
meses_historico = int(os.environ.get("ALS_MESES_SEGMENTO", "36"))   # para saber se o cliente é antigo
filtrar_lista = os.environ.get("ALS_SEG_FILTRAR_LISTA", "1")   # "1": valor do S360 fora do vocabulário do Zoho não conta
tabela_dominio = os.environ.get("ALS_SEG_DOMINIO", "")   # "schema.tabela.coluna" dos nomes de seguimento_cliente_id; vazio = procurar
de_para_json = os.environ.get("ALS_SEG_DE_PARA", "{}")   # {"valor do S360": "segmento do Zoho"} depois de ler o vocabulário

# %%
# Etapa S1: sessão, código embutido e janela
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "pipeline" / "segmento_alinhamento.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/pipeline/segmento_alinhamento.py ausente: rode TODAS as células do pacote, a partir da 1.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.features.base import mapa_zoho  # noqa: E402
from src.pipeline import dev, segmento_alinhamento as sa  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402

spark = SparkSession.builder.getOrCreate()
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
DESDE, CORTE = dev.janela(data_corte or None, int(meses_historico))
SAIDA = pasta_dados(RAIZ) / "saida" / "segmento_alinhamento"
DE_PARA = json.loads(de_para_json or "{}")
T0 = time.perf_counter()
print(f"lakehouse={LH} corte={CORTE.date()} desde={DESDE.date()} saída={SAIDA}")

# %%
# Etapa S2: temp views (só SELECT) e tabela de nomes do segmento do S360, se existir
for nome, sql in {**dev.sql_fontes(LH), **sa.sql_fontes_extra(LH)}.items():
    spark.sql(sql).createOrReplaceTempView(nome)

DOMINIO = None
if tabela_dominio.strip():
    _p = tabela_dominio.strip().split(".")
    if len(_p) != 3:
        raise ValueError("tabela_dominio = 'schema.tabela.coluna'")
    DOMINIO = tuple(_p)
else:
    _cands = []
    for _sch in ("bronze_s360", "silver_s360"):
        try:
            _tabs = [r.tableName for r in spark.sql(f"SHOW TABLES IN `{LH}`.{_sch}").collect()]
        except Exception as e:  # noqa: BLE001 - schema ausente não para o resto
            print(f"aviso: SHOW TABLES em {_sch}: {type(e).__name__}")
            continue
        for _t in _tabs:
            if any(p in _t.lower() for p in ("segu", "segm", "setor")) and _t.lower() != "cliente":
                _cols = [c.name for c in spark.table(f"`{LH}`.{_sch}.{_t}").schema]
                _cands.append((_sch, _t, _cols))
    print("candidatas a tabela de nomes:", [(s, t) for s, t, _ in _cands] or "nenhuma")
    DOMINIO = sa.escolher_dominio(_cands)
print("segmento do S360 =", f"nomes de {DOMINIO[0]}.{DOMINIO[1]}.{DOMINIO[2]}, senão " if DOMINIO else "",
      "equipamento.setor de mais amostras (12m)")

# %%
# Etapa S3: consultas que relacionam S360 e Zoho (agregados, sem nomes)
spark.sql(sa.sql_segmento_s360(CORTE, 12, DOMINIO, LH)).createOrReplaceTempView("v_als_seg_s360")
s360 = spark.sql("SELECT cliente_id, segmento_s360, fonte_s360 FROM v_als_seg_s360").toPandas()
print("fonte do segmento S360 (clientes com amostra 12m):", s360["fonte_s360"].fillna("vazio").value_counts().to_dict())
print("\nConferência em SQL (cliente S360 × conta Zoho por erp_id = id_cigam/codigo_legado):")
print(spark.sql(sa.sql_relacao_zoho_s360(CORTE, 12)).toPandas().to_string(index=False))

amostras = (spark.sql(dev.sql_amostras_mes(DESDE, CORTE))
            .groupBy("cliente_id", "ano", "mes").sum("amostras").withColumnRenamed("sum(amostras)", "amostras")
            .toPandas())
clientes = spark.sql("SELECT cliente_id, id_cigam, codigo_legado FROM v_als_src_cliente").toPandas()
accounts = spark.sql("SELECT * FROM v_als_src_zoho_accounts").toPandas()
print({"amostras_linhas": len(amostras), "clientes_s360": len(clientes), "contas_zoho": len(accounts),
       "tempo_s": round(time.perf_counter() - T0)})

# %%
# Etapa S4: ponte, decisão por entidade, cobertura antes/depois, conflitos e vocabulário
LISTA = None   # vocabulário do Zoho (+ destinos do de_para): valor do S360 fora dele não vira conflito
if str(filtrar_lista).strip().lower() in ("1", "true", "sim"):
    LISTA = sorted(set(mapa_zoho(accounts)["segmento"].dropna()) | set(DE_PARA.values()))
res = sa.alinhar(clientes, accounts, amostras, s360, CORTE, 12, LISTA, DE_PARA)
al = res["alinhamento"]
print("Cobertura de segmento (antes: s360 e zoho; depois: alinhado):")
print(res["cobertura"].round(2).to_string(index=False))
print("\nPor origem (clientes, amostras 12m):")
print(al.groupby(["cliente_antigo", "origem"]).agg(clientes=("entidade", "size"), amostras_12m=("amostras_12m", "sum"))
      .to_string())
print("\nRegra da ponte S360 → Zoho:", al["regra_ponte"].value_counts().to_dict())
print(f"\nConflitos: {len(res['conflitos'])} clientes, "
      f"{res['conflitos']['amostras_12m'].sum():,.0f} amostras 12m. Pares mais comuns (S360 → Zoho):")
print(res["conflitos"].groupby(["segmento_s360", "segmento_zoho"]).size().sort_values(ascending=False).head(20)
      .to_string())
print("\nVocabulário do S360 fora da lista (candidatos ao de_para):")
v = res["vocabulario_s360"]
print(v[~v["na_lista"]].head(30).to_string(index=False) if len(v) else "  (vazio)")

# %%
# Etapa S5: grava só arquivos em saida/segmento_alinhamento/
arquivos = sa.gravar(res, SAIDA)
res["resumo"]["dominio_s360"] = ".".join(DOMINIO) if DOMINIO else None
res["resumo"]["fonte_s360"] = s360["fonte_s360"].fillna("vazio").value_counts().to_dict()
(SAIDA / "resumo.json").write_text(json.dumps(res["resumo"], indent=2, ensure_ascii=False, default=str),
                                    encoding="utf-8")
print(json.dumps(res["resumo"], indent=2, ensure_ascii=False, default=str))
print("gravados:", [Path(a).name for a in arquivos], f"tempo total {round(time.perf_counter() - T0)} s")
