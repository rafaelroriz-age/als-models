"""T75: avaliação do Fabric Data Agent pelas perguntas-ouro (gate G6, meta ≥ 80%; docs_fabric/05 e 25 §3 E4).

Lê a rodada mais recente das tabelas Gold `<schema_gold>.als_fc_*` (só SELECT), calcula a resposta esperada de cada
pergunta (`src/gates/agente.py`), envia as perguntas ao Data Agent publicado pelo Caio (SDK do Data Agent no Fabric,
`fabric-data-agent-sdk`) e compara com tolerância. Mostra o placar na tela e grava em
Files/als_oilmodel/saida/g6/ (placar.parquet e g6.json). Nenhuma tabela permanente; não altera o agente.
"""
# %% [parameters]
import os

schema_gold = os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")   # schema da Gold no lakehouse (D38)
data_agent = os.environ.get("ALS_DATA_AGENT", "")          # nome do item Data agent publicado (T74)
max_perguntas = int(os.environ.get("ALS_MAX_PERGUNTAS", "30"))
espera_s = int(os.environ.get("ALS_ESPERA_AGENTE", "120"))  # tempo máximo por pergunta

# %%
# Etapa A1: sessão e código embutido
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "gates" / "agente.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/gates/agente.py ausente: rode TODAS as células do pacote, a partir da 1.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.gates import agente  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving.gold import nome_tabela, validar_schema  # noqa: E402

spark = SparkSession.builder.getOrCreate()
SCHEMA = validar_schema(schema_gold)
if not data_agent.strip():
    raise ValueError("data_agent vazio: informe o nome do Data agent publicado pelo Caio (T74)")
TABELAS = ("resumo_cliente", "forecast_consumo", "pct_achieved", "forecast_vendas", "backtest_metricas")

# %%
# Etapa A2: rodada mais recente das tabelas Gold (só leitura)
saidas = {}
for t in TABELAS:
    nome = f"{SCHEMA}.{nome_tabela(t)}"
    if not spark.catalog.tableExists(nome):
        print(f"aviso: {nome} não existe; perguntas desse tema ficam de fora")
        continue
    saidas[t] = spark.sql(f"SELECT * FROM {nome} WHERE data_corte = (SELECT MAX(data_corte) FROM {nome})").toPandas()
    print(f"{nome}: {len(saidas[t])} linhas")
PERGUNTAS = agente.perguntas_ouro(saidas, max_perguntas)
print(f"{len(PERGUNTAS)} perguntas-ouro:", pd.Series([p.tema for p in PERGUNTAS]).value_counts().to_dict())

# %%
# Etapa A3: pergunta ao Data Agent (SDK do Data Agent; uma conversa nova por pergunta)
try:
    from fabric.dataagent.client import FabricOpenAI
except ImportError:  # o SDK não vem no runtime padrão
    raise ImportError("instale o SDK nesta sessão: %pip install fabric-data-agent-sdk") from None

cliente = FabricOpenAI(artifact_name=data_agent)
assistente = cliente.beta.assistants.create(model="not used")


def perguntar(texto: str) -> str:
    conversa = cliente.beta.threads.create()
    cliente.beta.threads.messages.create(thread_id=conversa.id, role="user", content=texto)
    run = cliente.beta.threads.runs.create(thread_id=conversa.id, assistant_id=assistente.id)
    ini = time.time()
    while run.status in ("queued", "in_progress") and time.time() - ini < espera_s:
        time.sleep(2)
        run = cliente.beta.threads.runs.retrieve(thread_id=conversa.id, run_id=run.id)
    msgs = cliente.beta.threads.messages.list(thread_id=conversa.id, order="asc")
    resp = [c.text.value for m in msgs if m.role == "assistant" for c in m.content if getattr(c, "text", None)]
    return "\n".join(resp) if resp else f"(sem resposta: {run.status})"


RESPOSTAS = {}
for p in PERGUNTAS:
    try:
        RESPOSTAS[p.id] = perguntar(p.pergunta)
    except Exception as e:  # noqa: BLE001 - uma pergunta que falha conta como erro, não derruba a avaliação
        RESPOSTAS[p.id] = f"(erro: {type(e).__name__}: {str(e)[:200]})"
    print(p.id, "ok" if RESPOSTAS[p.id] else "vazio")

# %%
# Etapa A4: placar e G6
PLACAR = agente.avaliar(PERGUNTAS, RESPOSTAS)
G6 = agente.g6(PLACAR)
pd.set_option("display.max_colwidth", 120)
print(PLACAR[["id", "tema", "pergunta", "esperado", "acerto", "detalhe"]].to_string(index=False))
for r in G6:
    print(("OK   " if r["ok"] else "FALHA"), r["checagem"], r["alvo"], r["detalhe"])
SAIDA = pasta_dados(RAIZ) / "saida" / "g6"
SAIDA.mkdir(parents=True, exist_ok=True)
PLACAR.astype({"esperado": str, "resposta": str}).to_parquet(SAIDA / "placar.parquet", index=False)
(SAIDA / "g6.json").write_text(json.dumps(G6, ensure_ascii=False, indent=2), encoding="utf-8")
print("gravado em", SAIDA)
