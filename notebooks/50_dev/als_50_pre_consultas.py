"""T30: pré-consultas `v_als_*` em temp views e saídas do contrato (T28) em Files/als_oilmodel/saida/.

Roda só no Fabric (Spark). Lê o lakehouse do parâmetro `lakehouse` (padrão LakehouseOel; local/env: ALS_LAKEHOUSE)
somente com SELECT e monta:
  v_als_src_*            projeção das tabelas de origem (S360 em bronze_s360, Zoho em silver_zoho)
  v_als_amostras_mes     amostras por cliente S360 × equipamento × laboratório × mês, sem avulsas (regras da T14)
  v_als_forecast_consumo, v_als_pct_achieved, v_als_alertas   saídas no contrato (src/serving/contrato.py)
Grava no Files do lakehouse padrão do notebook (o anexado no deploy): forecast_consumo.parquet, pct_achieved.parquet,
alertas.parquet, resumo_cliente.parquet (T72) (só as aprovadas no G4) e relatorio_dev.json. Com `gravar_gold` ligado e `schema_gold` informado (D31),
grava também as aprovadas como Delta `<schema_gold>.als_fc_*` (T56, src/serving/gold.py); fora isso, nenhuma tabela
permanente e nenhuma escrita na área de tabelas.
Forecast = modelo vencedor do backtest por nível (saida/backtest/vencedores.json, notebook als_52) com a faixa
calibrada; sem backtest, ingênuo sazonal. Também grava saida/snapshots/, erro_snapshots.parquet, completude.parquet
e mix_laboratorio.parquet (laboratório e país por cliente, 12 meses; saída do contrato desde a T53).
Publicar/rodar: python scripts/fabric_deploy.py [--aplicar] e python scripts/fabric_run.py als_50_pre_consultas.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")      # vazio = 1º dia do mês corrente
horizonte = int(os.environ.get("ALS_HORIZONTE", "12"))
meses_historico = int(os.environ.get("ALS_MESES_HISTORICO", "36"))
base_alerta = os.environ.get("ALS_BASE_ALERTA", "ano_anterior")
confirmar_alerta = os.environ.get("ALS_CONFIRMAR_ALERTA", "")   # meses seguidos em queda (T67); vazio = padrão (3)
gravar_gold = os.environ.get("ALS_GRAVAR_GOLD", "0")     # "1"/"true" grava as tabelas als_fc_* (T56, D27); padrão: não grava
schema_gold = os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")   # schema da Gold no lakehouse (D38)
segmento_extra = os.environ.get("ALS_SEGMENTO_EXTRA", "0")   # T50: "1" completa o segmento com entrada/segmento_fontes e o S360 do als_58 (padrão: só o Zoho)
segmentos_sazonais = os.environ.get("ALS_SEGMENTOS_SAZONAIS", "Sugar cane,Power Plants")   # T165: índice do mês só onde ganhou no teste (43 §3); vazio = desliga

# %%
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
# módulos `src` de uma sessão anterior (ou de um embutido parcial) não podem sobreviver: viram ModuleNotFoundError
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "gates" / "checks.py"   # um módulo que o notebook importa de fato (não só a pasta src/)
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")  # cwd mudou, mas o código embutido completo ainda está em /tmp
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/gates/checks.py ausente: o código embutido está incompleto (sessão reiniciada ou "
                       "células de fontes não rodaram). Reinicie a sessão e rode TODAS as células, a partir da 1.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.pipeline import acompanhamento, backtest_fabric, dev  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving.contrato import CONTRATOS  # noqa: E402

PASTA_FABRIC = "saida"  # subpasta de Files/als_oilmodel/ que scripts/fabric_run.py baixa
spark = SparkSession.builder.getOrCreate()
# O Fabric liga o autolog do MLflow por padrão: cada .fit() do LightGBM tenta criar um experimento, recebe
# 403 FeatureNotAvailable (ML experiments desligado na capacidade), enche a saída de ERROR e perde ~3 s por ajuste.
try:
    import mlflow  # noqa: E402

    mlflow.autolog(disable=True)
except Exception:  # noqa: BLE001
    pass
# Datas antigas (ex.: 0001-01-01 em data_coleta) fazem o Spark 3 abortar a leitura do Parquet por ambiguidade de calendário
# (INCONSISTENT_BEHAVIOR_CROSS_VERSION.READ_ANCIENT_DATETIME). CORRECTED lê o valor como está; a janela de datas
# plausíveis da T14 (data_min) descarta essas linhas depois.
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
H = int(horizonte)  # parâmetro injetado pelo job chega como texto
DESDE, CORTE = dev.janela(data_corte or None, int(meses_historico))
print(f"lakehouse={LH} corte={CORTE.date()} histórico desde {DESDE.date()} h={H}")

# %%
# pré-consultas: temp views (só na sessão), leitura somente SELECT no lakehouse de origem
for nome, sql in dev.sql_fontes(LH).items():
    spark.sql(sql).createOrReplaceTempView(nome)
spark.sql(dev.sql_amostras_mes(DESDE, CORTE)).createOrReplaceTempView("v_als_amostras_mes")

amostras = spark.sql("SELECT * FROM v_als_amostras_mes").toPandas()
clientes = spark.sql("SELECT * FROM v_als_src_cliente").toPandas()
accounts = spark.sql("SELECT * FROM v_als_src_zoho_accounts").toPandas()
labs = spark.sql("SELECT * FROM v_als_src_laboratorio").toPandas()   # país pelo operacao_id (T53)
defasagem = spark.sql(acompanhamento.sql_defasagem(DESDE, CORTE)).toPandas()
print(f"amostras_mes: {len(amostras)} linhas, {int(amostras['amostras'].sum())} amostras")

# %%
serie = dev.series_mensais(amostras, clientes, accounts, DESDE, CORTE,
                           segmentos=dev.fontes_segmento(pasta_dados(RAIZ)) if dev.ligado(segmento_extra) else None)
print("segmento por origem (clientes):", serie.loc[serie["nivel"] == "cliente"].drop_duplicates("entidade_id")["segmento_origem"].value_counts().to_dict())   # T50
SAIDA = pasta_dados(RAIZ) / PASTA_FABRIC
# modelo por nível e faixa calibrada da última rodada do backtest (als_52); sem ela, ingênuo sazonal
MODELOS, CALIB, BT = backtest_fabric.ler_escolha(SAIDA / "backtest")
COB_CAL = backtest_fabric.ler_cobertura_calibrada(SAIDA / "backtest")   # G5 lê a cobertura calibrada do adotado (T66)
print("modelos:", MODELOS or "ingênuo sazonal (backtest ainda não rodou)")
# curva de lançamento: completa os meses ainda chegando antes dos modelos e dos alertas (T63)
COMPLETUDE = acompanhamento.completude(defasagem, CORTE)
# T126: o fator da curva passa pelo teto de sanidade (D45) também na entrada dos modelos; mês a mês: fração, fator, corte
print("completude da entrada dos modelos (fração lançada, fator da curva, fator aplicado, teto):")
for _l in acompanhamento.texto_log_completude(acompanhamento.log_completude(serie, CORTE, COMPLETUDE)):
    print("  " + _l)
# laboratório e país por cliente (12 meses antes do corte): participação, principal, nome, país, grupo (T53)
MIX_LAB = dev.mix_laboratorio(amostras, clientes, accounts, CORTE, labs=labs)
ATRIB = dev.atributos_cliente(MIX_LAB, clientes, accounts)   # país, moeda e laboratório principal do cliente
print(f"mix_laboratorio: {MIX_LAB['laboratorio_id'].nunique()} laboratórios, {MIX_LAB['cliente_id'].nunique()} clientes")
print("amostras 12m por país:", MIX_LAB.groupby(MIX_LAB["pais"].fillna("sem país"))["amostras_12m"].sum()
      .sort_values(ascending=False).round(0).to_dict())
saidas = dev.gerar(serie, CORTE, H, base_alerta, modelos=MODELOS or None, calibracao=CALIB, backtest_metricas=BT,
                   completude=COMPLETUDE, mix_lab=MIX_LAB, atributos=ATRIB,   # resumo_cliente (T72) e mix (T53)
                   confirmar_alerta=int(confirmar_alerta or dev.CONFIRMAR_MESES),   # T67
                   segmentos_sazonais=[x for x in str(segmentos_sazonais).split(",") if x.strip()])   # T165
rel = dev.gravar(saidas, SAIDA, COB_CAL)   # grava primeiro: a view é só conveniência
print("versão do modelo:", saidas["forecast_consumo"]["versao_modelo"].iat[0])   # T165: indice_sazonal=...
# snapshot desta previsão e erro das previsões dos meses anteriores (doc 05); completude do último mês
acompanhamento.gravar_snapshot(saidas["forecast_consumo"], SAIDA / "snapshots")
_err = acompanhamento.erro_snapshots(SAIDA / "snapshots", serie, CORTE)
if len(_err):
    _err.to_parquet(SAIDA / "erro_snapshots.parquet", index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
COMPLETUDE.to_parquet(SAIDA / "completude.parquet", index=False)
for nome, df in saidas.items():
    if len(df):
        try:
            dev.criar_view(spark, df, CONTRATOS[nome].pre_consulta)
        except Exception as e:  # noqa: BLE001 - não perder a saída gravada por causa da view
            print(f"aviso: view {CONTRATOS[nome].pre_consulta} não criada: {type(e).__name__}: {str(e)[:200]}")
rel_resumo = {"lakehouse": LH, "data_corte": str(CORTE.date()), "gravadas": rel["gravadas"],
              "reprovadas": rel["reprovadas"],
              "falhas_g4": [g for g in rel["gates"] if not g["ok"]]}
print(rel_resumo)
# Gold (T56, D27/D31): só com gravar_gold ligado e o schema informado; só as saídas aprovadas no G4
rel_resumo["gold"] = []
if str(gravar_gold).strip().lower() in ("1", "true", "sim"):
    from src.serving import gold  # noqa: E402
    rel_resumo["gold"] = gold.gravar(spark, saidas, schema_gold, aprovadas=[g["saida"] for g in rel["gravadas"]])
    print("gold:", rel_resumo["gold"])
else:
    print("gold: não gravado (gravar_gold desligado)")
if rel["reprovadas"]:
    raise RuntimeError(f"saídas reprovadas no G4: {rel['reprovadas']} (ver relatorio_dev.json)")

# %%
# Etapa 1b (D40): camada de medidas do consumo (as medidas do antigo semântico als_consumo, em Python) em
# saida/medidas_consumo.parquet e, com a Gold ligada, em <schema_gold>.als_fc_medidas_consumo
from src.serving import medidas  # noqa: E402

_aprov = {g["saida"]: saidas[g["saida"]] for g in rel["gravadas"]}
# T143/T152: aderência e perda progressiva do als_60 (saida/aderencia/), quando existirem; sem elas nada muda
from src.serving.contrato import CONTRATOS_ADERENCIA  # noqa: E402

for _k in CONTRATOS_ADERENCIA.values():
    _arq = SAIDA / ("aderencia/" + _k.arquivo.split("/")[-1])
    if _arq.exists():
        _aprov[_k.nome] = pd.read_parquet(_arq)
        print(f"medidas: {_k.nome} do corte {pd.to_datetime(_aprov[_k.nome]['data_corte']).max():%Y-%m-%d} (als_60)")
med_consumo = medidas.consumo(_aprov)
rel_med = medidas.gravar({"medidas_consumo": med_consumo}, SAIDA)
if rel_med["reprovadas"]:
    raise RuntimeError(f"medidas_consumo reprovada no G4: {rel_med['falhas_g4'][:5]}")
if str(gravar_gold).strip().lower() in ("1", "true", "sim"):
    from src.serving import gold  # noqa: E402
    print("gold:", gold.gravar(spark, {"medidas_consumo": med_consumo}, schema_gold, aprovadas=["medidas_consumo"]))
print(f"medidas de consumo: {len(med_consumo)} linhas, {med_consumo['medida'].nunique()} medidas")
print(med_consumo[(med_consumo["recorte"] == "total") & med_consumo["periodo"].isna()][["medida", "valor"]]
      .to_string(index=False))
