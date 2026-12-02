"""T58: KPI 2 (vendas derivadas do consumo) no Fabric, só leitura (docs_fabric/06 §2–§6, 13 §2 H1/H2).

Lê o lakehouse do parâmetro `lakehouse` só com SELECT (temp views `v_als_src_*`): Protheus (notas de saída e nomes
para a ponte), S360 (amostras por cliente e mês) e Zoho (contas e oportunidades). Monta a receita por tipo de CFOP,
R$/amostra, a defasagem amostras → faturamento, as classes do Forecast 27 e a previsão de faturamento com as
oportunidades do Zoho (quatro variantes). Grava só agregados em Files/als_oilmodel/saida/vendas/ e mostra o relatório.
Com `gravar_gold` ligado e `schema_gold` informado (D31), grava também as saídas de vendas (vendas_mensal,
vendas_parametros, vendas_classes, forecast_vendas; T85) e a camada de medidas `medidas_vendas` (D40) como Delta
`<schema_gold>.als_fc_*`; fora isso, nenhuma tabela. No fim (etapa V6), com a Gold ligada, confere a Gold do mensal
(consumo e vendas) e as medidas contra a origem: problema = a execução falha.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")     # vazio = 1º dia do mês corrente
meses_historico_vendas = int(os.environ.get("ALS_MESES_VENDAS", "36"))   # nome próprio: o mensal junta com o KPI 1 (T93)
horizonte_vendas = int(os.environ.get("ALS_HORIZONTE_VENDAS", "3"))       # meses da comparação com o Zoho (H1)
horizonte_forecast = int(os.environ.get("ALS_HORIZONTE_FORECAST", "12"))   # meses do forecast_vendas (T60)
limiar_oportunidade = float(os.environ.get("ALS_LIMIAR_OPP", "80"))
gravar_gold = os.environ.get("ALS_GRAVAR_GOLD", "0")     # "1"/"true" grava as tabelas als_fc_vendas_* (T85, D27)
schema_gold = os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")   # schema da Gold no lakehouse (D38)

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
DESDE, CORTE = dev.janela(data_corte or None, int(meses_historico_vendas))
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
# T128: amostras de 12 meses só com os meses maduros, pela curva de completude do als_50 (sem ela, 12 meses antes do corte)
_COMP = SAIDA_VENDAS.parent / "completude.parquet"
import pandas as pd  # noqa: E402
COMPLETUDE = pd.read_parquet(_COMP) if _COMP.exists() else None
res_vendas = vendas.montar(amostras, clientes, accounts, faturamento, deals, CORTE, nomes=nomes,
                    h=int(horizonte_vendas), limiar=float(limiar_oportunidade), h_forecast=int(horizonte_forecast),
                    completude=COMPLETUDE)
gravados = vendas.gravar(res_vendas, SAIDA_VENDAS)
print("gravados:", [Path(g).name for g in gravados])
print({k: v for k, v in res_vendas["cobertura"].items() if k != "dupla_contagem"})

# Saídas do contrato do semântico als_vendas (T85, D35): G4 + parquet na raiz de saida/ e, se ligado, a Gold als_fc_*
SAIDA_RAIZ = pasta_dados(RAIZ) / "saida"
saidas_vendas = vendas.saidas_contrato(res_vendas, CORTE)
rel_vendas = vendas.gravar_saidas(saidas_vendas, SAIDA_RAIZ)
rel_vendas["gold"] = []
if str(gravar_gold).strip().lower() in ("1", "true", "sim") and rel_vendas["gravadas"]:
    from src.serving import gold  # noqa: E402
    rel_vendas["gold"] = gold.gravar(spark, saidas_vendas, schema_gold,
                                     aprovadas=[g["saida"] for g in rel_vendas["gravadas"]])
else:
    print("gold: não gravado (gravar_gold desligado)")
print({k: v for k, v in rel_vendas.items() if k != "falhas_g4"})
if rel_vendas["reprovadas"]:
    raise RuntimeError(f"saídas de vendas reprovadas no G4: {rel_vendas['falhas_g4'][:5]}")
print(f"tempo total: {time.perf_counter() - T0:.0f} s")

# %%
# Etapa V3b (D40): camada de medidas de vendas (as medidas do antigo semântico als_vendas, em Python) em
# saida/medidas_vendas.parquet e, com a Gold ligada, em <schema_gold>.als_fc_medidas_vendas
from src.serving import medidas  # noqa: E402

med_vendas = medidas.vendas({**saidas_vendas, "backtest_vendas_metricas": res_vendas["backtest_vendas_metricas"]})
rel_med_v = medidas.gravar({"medidas_vendas": med_vendas}, SAIDA_RAIZ)
if rel_med_v["reprovadas"]:
    raise RuntimeError(f"medidas_vendas reprovada no G4: {rel_med_v['falhas_g4'][:5]}")
if str(gravar_gold).strip().lower() in ("1", "true", "sim"):
    from src.serving import gold  # noqa: E402
    print("gold:", gold.gravar(spark, {"medidas_vendas": med_vendas}, schema_gold, aprovadas=["medidas_vendas"]))
print(f"medidas de vendas: {len(med_vendas)} linhas, {med_vendas['medida'].nunique()} medidas")

# %%
# Etapa V4 (T89): relatórios R3 (vendas executivo) e R4 (vendas técnico) em saida/relatorios/
from src.serving import relatorio_vendas  # noqa: E402

_t = {**saidas_vendas, "cobertura": res_vendas["cobertura"], "backtest_vendas": res_vendas["backtest_vendas"],
      "backtest_vendas_metricas": res_vendas["backtest_vendas_metricas"]}
if (SAIDA_RAIZ / "resumo_cliente.parquet").exists():     # país do cliente (T53), da rodada de consumo
    import pandas as pd  # noqa: E402
    _t["resumo_cliente"] = pd.read_parquet(SAIDA_RAIZ / "resumo_cliente.parquet")
if "forecast_vendas" in saidas_vendas:
    for _arq in relatorio_vendas.gerar(SAIDA_RAIZ / "relatorios", _t, fonte="als_kpi_vendas (rodada mensal)"):
        print("relatório:", _arq)
else:
    print("forecast_vendas vazio: R3/R4 não gerados")

# %%
# Etapa V5: RELATÓRIO do KPI 2 na tela (copiar para o Teams/e-mail)
print("=" * 30, "COPIE DAQUI PARA O TEAMS/E-MAIL", "=" * 30)
print(vendas.relatorio_markdown(res_vendas))

# %%
# Etapa V6 (D40): Gold do mês pronta (substitui o "PRONTO" dos semânticos). Só leitura; falha a execução (e dispara o
# e-mail de falha da pipeline) se faltar tabela ou coluna, ou se uma medida não bater com a tabela de origem
if str(gravar_gold).strip().lower() in ("1", "true", "sim"):
    from src.serving import verificar_gold  # noqa: E402

    _probs = verificar_gold.verificar(spark, schema_gold, ("consumo", "vendas"))
    _probs += verificar_gold.conferir(spark, schema_gold, ("medidas_consumo", "medidas_vendas"))
    if _probs:
        raise RuntimeError("Gold do mensal não confere (D40): " + " | ".join(_probs))
    print("GOLD PRONTA: consumo e vendas gravados e medidas conferidas com a origem")
else:
    print("Gold desligada: verificação da Gold não feita")
