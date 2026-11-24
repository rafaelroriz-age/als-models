"""T81 (D34): acompanhamento diário leve, sem retreinar. Vira o notebook `als_kpi_diario` no pacote de colagem.

Agendado pelo Caio depois da carga diária da Silver. Lê o lakehouse do parâmetro `lakehouse` só com SELECT (mesmas
pré-consultas do als_kpi_completo, só o mês da leitura), monta o realizado do mês corrente até `data_leitura`
(padrão: ontem) e compara com a previsão do mês inteiro da última rodada mensal (Gold `als_fc_forecast_consumo` se
`schema_gold` informado; senão o parquet `forecast_consumo.parquet` da saída). Calcula % do previsto, ritmo,
projeção do mês e os alertas do mês parcial (src/pipeline/acompanhamento.py).
Grava em Files/als_oilmodel/saida/: acompanhamento_diario.parquet (a leitura do dia) e relatorio_diario.json. Com
`gravar_gold` ligado e `schema_gold` informado, grava também a Delta `<schema_gold>.als_fc_acompanhamento_diario`
com replaceWhere por `data_leitura` (só o dia lido é substituído). Não toca nas tabelas da rodada mensal.
No fim regrava Files/als_oilmodel/saida/relatorio_executivo.html (D35: relatório executivo com filtros, agora com a
seção "Mês corrente" desta leitura) a partir das tabelas `als_fc_*` (Gold com `gravar_gold` ligado; senão os parquets
da saída), para o fluxo do SharePoint (T83) publicar.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_leitura = os.environ.get("ALS_DATA_LEITURA", "")     # vazio = ontem (último dia carregado na Silver)
dias_defasagem = int(os.environ.get("ALS_DIAS_DEFASAGEM", "0"))  # dias coletados que ainda não entraram na base
gravar_gold = os.environ.get("ALS_GRAVAR_GOLD", "0")       # "1"/"true" grava als_fc_acompanhamento_diario (D27)
schema_gold = os.environ.get("ALS_SCHEMA_GOLD", "")        # schema Gold (D31); vazio = lê a previsão do parquet

# %%
# Etapa D1: sessão, lakehouse e janela do mês da leitura
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "pipeline" / "acompanhamento.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")  # cwd mudou, mas o código embutido completo ainda está em /tmp
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/pipeline/acompanhamento.py ausente: o código embutido está incompleto. Reinicie a sessão "
                       "e rode TODAS as células, a partir da 1.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.pipeline import acompanhamento, dev  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402

spark = SparkSession.builder.getOrCreate()
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
MES, LIMITE_SQL, CORTE_SERIE, LEITURA = acompanhamento.janela_diaria(data_leitura or None)
SAIDA = pasta_dados(RAIZ) / "saida"
GOLD = str(gravar_gold).strip().lower() in ("1", "true", "sim")
print(f"lakehouse={LH} mês={MES:%Y-%m} leitura={LEITURA.date()} defasagem={dias_defasagem}d gold={GOLD}")

# %%
# Etapa D2: realizado do mês até a leitura (só SELECT) e previsão do mês da última rodada mensal
for nome, sql in dev.sql_fontes(LH).items():
    spark.sql(sql).createOrReplaceTempView(nome)
amostras = spark.sql(dev.sql_amostras_mes(MES, LIMITE_SQL)).toPandas()
clientes = spark.sql("SELECT * FROM v_als_src_cliente").toPandas()
accounts = spark.sql("SELECT * FROM v_als_src_zoho_accounts").toPandas()
serie = dev.series_mensais(amostras, clientes, accounts, MES, CORTE_SERIE)
if schema_gold.strip():
    from src.serving import gold  # noqa: E402
    _tab = f"{gold.validar_schema(schema_gold)}.{gold.nome_tabela('forecast_consumo')}"
    previsao = spark.sql(acompanhamento.sql_previsao_mes(_tab, MES)).toPandas()
    print(f"previsão: {_tab} ({len(previsao)} linhas do mês)")
else:
    previsao = pd.read_parquet(SAIDA / "forecast_consumo.parquet")
    print(f"previsão: {SAIDA / 'forecast_consumo.parquet'}")
print(f"amostras do mês: {int(amostras['amostras'].sum()) if len(amostras) else 0}")

# %%
# Etapa D3: % do previsto, ritmo e alertas do mês parcial; grava Files e (se ligado) a Gold
diario = acompanhamento.acompanhamento_diario(serie, previsao, LEITURA, dias_defasagem=dias_defasagem)
rel_diario = acompanhamento.gravar_diario(diario, SAIDA)
rel_diario["gold"] = []
if GOLD and rel_diario["aprovado"]:
    from src.serving import gold  # noqa: E402
    rel_diario["gold"] = gold.gravar(spark, {"acompanhamento_diario": diario}, schema_gold,
                                     aprovadas=["acompanhamento_diario"])
print({k: v for k, v in rel_diario.items() if k != "falhas_g4"})
dev.criar_view(spark, diario, "v_als_acompanhamento_diario")
if not rel_diario["aprovado"]:
    raise RuntimeError(f"acompanhamento_diario reprovado no G4: {rel_diario['falhas_g4'][:5]}")

# %%
# Etapa D4 (D35): relatório executivo com filtros a partir das tabelas als_fc_* (Gold, ou os parquets da saída)
from src.serving import relatorio_executivo  # noqa: E402

_html = relatorio_executivo.gerar(SAIDA / relatorio_executivo.ARQUIVO_HTML, spark=spark if GOLD else None,
                                  schema_gold=schema_gold if GOLD else None, pasta=None if GOLD else SAIDA)
print(f"relatório: {_html} ({_html.stat().st_size // 1024} KB)")
