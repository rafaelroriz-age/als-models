"""T58: KPI 2 (vendas derivadas do consumo) no Fabric, só leitura (docs_fabric/06 §2–§6, 13 §2 H1/H2).

Lê o lakehouse do parâmetro `lakehouse` só com SELECT (temp views `v_als_src_*`): Protheus (notas de saída e nomes
para a ponte), S360 (amostras por cliente e mês) e Zoho (contas e oportunidades). Monta a receita por tipo de CFOP,
R$/amostra, a defasagem amostras → faturamento, as classes do Forecast 27 e a previsão de faturamento com as
oportunidades do Zoho (quatro variantes). Grava só agregados em Files/als_oilmodel/saida/vendas/ e mostra o relatório.
Nenhuma tabela permanente.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")     # vazio = 1º dia do mês corrente
meses_historico = int(os.environ.get("ALS_MESES_VENDAS", "36"))
horizonte_vendas = int(os.environ.get("ALS_HORIZONTE_VENDAS", "3"))
limiar_oportunidade = float(os.environ.get("ALS_LIMIAR_OPP", "80"))

# %%
# Etapa V1: sessão, lakehouse e janela
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "pipeline" / "vendas.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/pipeline/vendas.py ausente: o código embutido está incompleto (sessão reiniciada ou "
                       "células de fontes não rodaram). Reinicie a sessão e rode TODAS as células, a partir da 1.")
sys.path.insert(0, str(RAIZ))

from pyspark.sql import SparkSession  # noqa: E402
from src.pipeline import dev, vendas  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402

spark = SparkSession.builder.getOrCreate()
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
DESDE, CORTE = dev.janela(data_corte or None, int(meses_historico))
SAIDA_VENDAS = pasta_dados(RAIZ) / "saida" / "vendas"
T0 = time.perf_counter()
print(f"lakehouse={LH} corte={CORTE.date()} desde={DESDE.date()} saída={SAIDA_VENDAS}")

# %%
# Etapa V2: temp views (só SELECT) e leitura dos agregados (toPandas)
for nome, sql in vendas.sql_fontes(LH).items():
    spark.sql(sql).createOrReplaceTempView(nome)
amostras = spark.sql(dev.sql_amostras_mes(DESDE, CORTE)).toPandas()
clientes = spark.sql("SELECT * FROM v_als_src_cliente").toPandas()
accounts = spark.sql("SELECT * FROM v_als_src_zoho_accounts").toPandas()
faturamento = spark.sql(vendas.sql_faturamento_mes(DESDE, CORTE)).toPandas()
nomes = spark.sql(vendas.SQL_NOMES).toPandas()
deals = spark.sql(vendas.SQL_DEALS).toPandas()
print({"amostras_linhas": len(amostras), "faturamento_linhas": len(faturamento), "deals": len(deals),
       "tempo_s": round(time.perf_counter() - T0)})

# %%
# Etapa V3: monta as tabelas do KPI 2 e grava em saida/vendas/ (só agregados)
res = vendas.montar(amostras, clientes, accounts, faturamento, deals, CORTE, nomes=nomes,
                    h=int(horizonte_vendas), limiar=float(limiar_oportunidade))
gravados = vendas.gravar(res, SAIDA_VENDAS)
print("gravados:", [Path(g).name for g in gravados])
print({k: v for k, v in res["cobertura"].items() if k != "dupla_contagem"})
print(f"tempo total: {time.perf_counter() - T0:.0f} s")

# %%
# Etapa V4: RELATÓRIO do KPI 2 na tela (copiar para o Teams/e-mail)
print("=" * 30, "COPIE DAQUI PARA O TEAMS/E-MAIL", "=" * 30)
print(vendas.relatorio_markdown(res))
