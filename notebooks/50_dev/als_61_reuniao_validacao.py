"""T159, T161–T163: pedidos da reunião de validação de 14/12/2026 (docs_fabric/43).

Só leitura do lakehouse (SELECT e temp views). Calcula, no corte:
- unidades dentro do cliente (cliente desaglutinado, T159, `src/pipeline/unidades.py`);
- máquinas a reativar (T162, `src/pipeline/reativar.py`);
- segmento pelo plano de análise nos clientes Lubricants e sem segmento (T161, `src/pipeline/plano_segmento.py`);
- KPIs de resultado (T163, `src/serving/kpis_resultado.py`).
Grava arquivos em Files/als_oilmodel/saida/reuniao_validacao/ e, com `gravar_gold` ligado, as Delta `als_fc_unidades`,
`als_fc_maquinas_reativar`, `als_fc_plano_segmento` e `als_fc_kpis_resultado` (replaceWhere por data_corte, só as
aprovadas no G4; src/serving/gold.py). Imprime só agregados (nenhum nome de cliente).
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")          # vazio = 1º dia do mês corrente
gravar_gold = os.environ.get("ALS_GRAVAR_GOLD", "0")       # "1" grava as als_fc_* acima
schema_gold = os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")
janelas_familia = os.environ.get("ALS_JANELAS_FAMILIA", "")       # JSON {familia_equipamento_id: meses} (T154)
amostras_ano_familia = os.environ.get("ALS_AMOSTRAS_ANO_FAMILIA", "")   # JSON {familia_equipamento_id: amostras/ano}
reativar_max_amostras = os.environ.get("ALS_REATIVAR_MAX_AMOSTRAS", "2")   # regra das máquinas a reativar (T162)

# %%
# Etapa R1: sessão, código embutido e janela
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "pipeline" / "unidades.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.features.base import mapa_zoho, mapear_s360  # noqa: E402
from src.pipeline import dev  # noqa: E402
from src.pipeline import plano_segmento as ps  # noqa: E402
from src.pipeline import reativar as rv  # noqa: E402
from src.pipeline import unidades as un  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving import kpis_resultado as kr  # noqa: E402
from src.serving.contrato import aprovado, validar  # noqa: E402

spark = SparkSession.builder.getOrCreate()
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
DESDE_R, CORTE = dev.janela(data_corte or None, 24)
SAIDA_BASE = pasta_dados(RAIZ) / "saida"
SAIDA_R = SAIDA_BASE / "reuniao_validacao"
SAIDA_R.mkdir(parents=True, exist_ok=True)
T0_R = time.perf_counter()
print(f"lakehouse={LH} corte={CORTE.date()} desde={DESDE_R.date()} saída={SAIDA_R}")

# %%
# Etapa R2: leituras comuns (temp views, ponte cliente S360 → cliente do relatório, resumo_cliente da última rodada)
for nome, sql in dev.sql_fontes(LH).items():
    spark.sql(sql).createOrReplaceTempView(nome)
clientes = spark.sql("SELECT cliente_id, id_cigam, codigo_legado, nome_s360 FROM v_als_src_cliente").toPandas()
accounts = spark.sql("SELECT * FROM v_als_src_zoho_accounts").toPandas()
labs = spark.sql("SELECT id, nome FROM v_als_src_laboratorio").toPandas()
ponte = mapear_s360(clientes, mapa_zoho(accounts))[["cliente_id", "entidade"]]
_rc = SAIDA_BASE / "resumo_cliente.parquet"
rc = pd.read_parquet(_rc) if _rc.exists() else spark.sql(f"SELECT * FROM {schema_gold}.als_fc_resumo_cliente").toPandas()
rc = rc[pd.to_datetime(rc["data_corte"]) == pd.to_datetime(rc["data_corte"]).max()].assign(
    cliente_id=lambda x: x["cliente_id"].astype(str))
amostras = (spark.sql(dev.sql_amostras_mes(DESDE_R, CORTE))
            .groupBy("cliente_id", "ano", "mes", "laboratorio").sum("amostras")
            .withColumnRenamed("sum(amostras)", "amostras").toPandas())
print({"clientes_s360": len(clientes), "linhas_amostras": len(amostras), "resumo_cliente": len(rc),
       "corte_resumo": str(pd.to_datetime(rc["data_corte"]).max().date()), "tempo_s": round(time.perf_counter() - T0_R)})

# %%
# Etapa R3 (T159): unidades dentro do cliente
uni = un.unidades(amostras, ponte, clientes, CORTE, rc, labs)
res_uni = un.resumo(uni)
print("unidades:", json.dumps(res_uni, ensure_ascii=False))

# %%
# Etapa R4 (T162): máquinas a reativar
JF = pd.Series(json.loads(janelas_familia), dtype=float) if str(janelas_familia).strip() else pd.Series(dtype=float)
AF = (pd.Series(json.loads(amostras_ano_familia), dtype=float) if str(amostras_ano_familia).strip()
      else pd.Series(dtype=float))
JF.index, AF.index = JF.index.astype(str), AF.index.astype(str)
eq = spark.sql(rv.sql_equipamentos(LH, CORTE)).toPandas()
eq = eq.merge(ponte.rename(columns={"entidade": "entidade_id"}), on="cliente_id", how="left")
eq["entidade_id"] = eq["entidade_id"].fillna("s360:" + eq["cliente_id"].astype("int64").astype(str))
_nm = clientes.drop_duplicates("cliente_id").set_index("cliente_id")["nome_s360"]
eq["unidade_nome"] = eq["cliente_id"].map(_nm)
eq = eq.merge(rc[["cliente_id", "cliente_nome", "segmento"]].rename(columns={"cliente_id": "entidade_id"}),
              on="entidade_id", how="left")
eq["laboratorio"] = pd.to_numeric(eq["laboratorio_id"]).map(labs.set_index("id")["nome"])
P_R = rv.ParametrosReativar(max_amostras=int(reativar_max_amostras))
eq_c = rv.maquinas(eq, CORTE, JF, AF, P_R)
maq = rv.tabela(eq_c)
painel = rv.por_cliente(maq, eq_c)
res_maq = rv.resumo(maq, eq_c, P_R)
print(f"máquinas: janela da família em {len(JF)} ids, amostras/ano em {len(AF)} ids")
print("máquinas a reativar:", json.dumps(res_maq, ensure_ascii=False))

# %%
# Etapa R5 (T161): segmento pelo plano de análise (12 meses)
pc = spark.sql(ps.sql_plano_cliente(LH, CORTE - pd.DateOffset(months=12), CORTE)).toPandas()
pc["amostras"] = pc["amostras"].astype(float)
seg_cli = ponte.rename(columns={"entidade": "entidade_id"}).merge(
    rc[["cliente_id", "cliente_nome", "segmento"]].rename(columns={"cliente_id": "entidade_id"}),
    on="entidade_id", how="left")
dfp = ps.com_segmento(pc, seg_cli)
mapa_p = ps.mapa(dfp)
alvo = ps.inferir(dfp, mapa_p)
cli_alvo = ps.por_cliente(alvo)
res_pl = ps.resumo(dfp, mapa_p, alvo)
mapa_p = mapa_p.assign(data_corte=CORTE, plano_id=mapa_p["plano_id"].astype("int64").astype(str))
print("plano → segmento:", json.dumps(res_pl, ensure_ascii=False))

# %%
# Etapa R6 (T163): KPIs de resultado (linha de base no 1º corte; recuperação a partir do 2º)
_ler = lambda a: pd.read_parquet(SAIDA_BASE / a) if (SAIDA_BASE / a).exists() else None  # noqa: E731
anterior = None
if spark.catalog.tableExists(f"{schema_gold}.als_fc_maquinas_reativar"):
    anterior = spark.sql(f"SELECT * FROM {schema_gold}.als_fc_maquinas_reativar WHERE data_corte < "
                         f"DATE'{CORTE.date()}'").toPandas()
    anterior = anterior[pd.to_datetime(anterior["data_corte"]) == pd.to_datetime(anterior["data_corte"]).max()] \
        if len(anterior) else None
kpis = kr.calcular(CORTE, _ler("backtest_metricas.parquet"), _ler("pct_achieved.parquet"),
                   _ler("aderencia/churn_progressivo.parquet"), maq, uni, anterior,
                   eq_c[["equipamento_id", "ultima_coleta"]])
print(kr.texto(kpis))

# %%
# Etapa R7: contrato (G4), arquivos e Gold
saidas_r = {"unidades": uni, "maquinas_reativar": maq, "plano_segmento": mapa_p[ps.COLUNAS_GOLD], "kpis_resultado": kpis}
g4_r = {n: validar(n, df) for n, df in saidas_r.items()}
for n, r in g4_r.items():
    print(f"contrato {n} (G4):", "aprovado" if aprovado(r) else [x for x in r if not x["ok"]][:3])
for n, df in saidas_r.items():
    df.to_parquet(SAIDA_R / f"{n}.parquet", index=False)
painel.to_parquet(SAIDA_R / "maquinas_reativar_por_cliente.parquet", index=False)
cli_alvo.to_parquet(SAIDA_R / "plano_segmento_clientes.parquet", index=False)
resumo_r = {"data_corte": str(CORTE.date()), "unidades": res_uni, "maquinas_reativar": res_maq, "plano_segmento": res_pl,
          "kpis": {r.kpi: r.valor for r in kpis.itertuples()}, "g4": {n: bool(aprovado(r)) for n, r in g4_r.items()}}
(SAIDA_R / "resumo.json").write_text(json.dumps(resumo_r, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
if str(gravar_gold).strip().lower() in ("1", "true", "sim"):
    from src.serving import gold  # noqa: E402
    print("gold:", gold.gravar(spark, saidas_r, schema_gold, [n for n, r in g4_r.items() if aprovado(r)]))
else:
    print("gold: não gravado (gravar_gold desligado)")
print("gravados:", sorted(p.name for p in SAIDA_R.iterdir()), f"tempo total {round(time.perf_counter() - T0_R)} s")
