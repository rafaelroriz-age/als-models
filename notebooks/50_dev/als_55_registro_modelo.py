"""T79: registra a função `prever_cenario` como modelo MLflow (pyfunc) no Fabric (degrau 2 do sob demanda, D30).

Lê a rodada mais recente de `<schema_gold>.als_fc_forecast_consumo` (só SELECT), grava o artefato em /tmp e registra
`als_fc_prever_cenario` com tags de versão (commit e versao_dados). Não altera tabela nenhuma; o item de modelo ML é
novo e só é criado com `registrar` ligado. O Caio liga o modelo a um endpoint ou User Data Function e ao orquestrador
(Azure AI Foundry), pelo roteiro do doc 07.
"""
# %% [parameters]
import os

schema_gold = os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")   # schema da Gold no lakehouse (D38)
registrar = os.environ.get("ALS_REGISTRAR", "0")      # 1 para registrar; 0 só testa a função localmente
commit = os.environ.get("ALS_COMMIT", "")             # commit do pacote colado (dist/colar/*/MANIFESTO.md)

# %%
# Etapa R1: sessão e código embutido
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "serving" / "funcao_cenario.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/serving/funcao_cenario.py ausente: rode TODAS as células do pacote, a partir da 1.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.serving import funcao_cenario  # noqa: E402
from src.serving.gold import nome_tabela, validar_schema  # noqa: E402

spark = SparkSession.builder.getOrCreate()
SCHEMA = validar_schema(schema_gold)
TAB = f"{SCHEMA}.{nome_tabela('forecast_consumo')}"

# %%
# Etapa R2: rodada mais recente e teste da função
fc = spark.sql(f"SELECT * FROM {TAB} WHERE data_corte = (SELECT MAX(data_corte) FROM {TAB}) "
               "AND nivel IN ('segmento', 'cliente') AND granularidade = 'mes'").toPandas()
print(f"{TAB}: {len(fc)} linhas, corte {fc['data_corte'].max()}")
print(funcao_cenario.prever_cenario(fc, "total", 3, 0.1)["explicacao"])
ARTEFATO = Path("/tmp/als_cenario/forecast.parquet")
ARTEFATO.parent.mkdir(parents=True, exist_ok=True)
fc.to_parquet(ARTEFATO, index=False)

# %%
# Etapa R3: registro MLflow (só com registrar = 1)
if str(registrar).strip() in ("1", "true", "sim"):
    import mlflow  # noqa: E402
    versao_dados = str(fc["versao_modelo"].iat[0]).split("+")[-1]
    with mlflow.start_run(run_name="als_fc_prever_cenario"):
        mlflow.set_tags({"commit": commit or "nao_informado", "versao_dados": versao_dados,
                         "data_corte": str(fc["data_corte"].max())})
        info = mlflow.pyfunc.log_model("modelo", python_model=funcao_cenario.modelo_pyfunc()(),
                                       artifacts={"forecast": str(ARTEFATO)},
                                       registered_model_name="als_fc_prever_cenario",
                                       input_example=pd.DataFrame({"entidade": ["total"], "horizonte": [3],
                                                                   "variacao": [0.1], "tipo": ["frota"]}))
    print("registrado:", info.model_uri)
else:
    print("registro desligado (registrar = 0): só a função foi testada")
