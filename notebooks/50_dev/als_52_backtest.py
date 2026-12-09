"""T41/T42: backtest do KPI 1 Real no Fabric e escolha do modelo por nível (docs_fabric/16 §3, docs_fabric/05).

Lê o lakehouse do parâmetro `lakehouse` só com SELECT (mesmas pré-consultas do als_50), monta as séries por nível,
roda os candidatos contra a régua por origem móvel e grava em Files/als_oilmodel/saida/backtest/:
  tabela, g3, resumo_g3, vencedores (+ vencedores.json), calibracao, cobertura_calibrada, backtest_metricas,
  erro_por_mes, erro_por_segmento, erro_por_cliente, completude
O pipeline mensal (als_kpi_completo) lê vencedores.json e calibracao.parquet e passa a usar o modelo escolhido.
Rodar em duas vezes para controlar o CU: primeiro `niveis = "segmento,cliente"`, depois `niveis = "equipamento"`
(cada rodada regrava só os níveis dela e junta com o que já existe). Nenhuma tabela permanente.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")          # vazio = 1º dia do mês corrente
niveis = os.environ.get("ALS_NIVEIS", "segmento,cliente")    # depois: "equipamento"
n_origens = int(os.environ.get("ALS_ORIGENS", "6"))
horizonte_bt = int(os.environ.get("ALS_HORIZONTE_BT", "6"))
amostra_equip = int(os.environ.get("ALS_AMOSTRA_EQUIP", "20000"))
segmento_extra = os.environ.get("ALS_SEGMENTO_EXTRA", "0")   # T50: "1" completa o segmento com entrada/segmento_fontes e o S360 do als_58 (padrão: só o Zoho)

# %%
# Etapa B1: sessão, lakehouse e janela (36 meses de histórico + o horizonte do backtest)
import sys  # noqa: E402
import time  # noqa: E402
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
from src.pipeline import backtest_fabric as bf  # noqa: E402
from src.pipeline import acompanhamento, dev  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402

spark = SparkSession.builder.getOrCreate()
# O Fabric liga o autolog do MLflow por padrão: cada .fit() do LightGBM tenta criar um experimento, recebe
# 403 FeatureNotAvailable (ML experiments desligado na capacidade), enche a saída de ERROR e perde ~3 s por ajuste.
try:
    import mlflow  # noqa: E402

    mlflow.autolog(disable=True)
except Exception:  # noqa: BLE001
    pass
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
DESDE, CORTE = dev.janela(data_corte or None, 36 + int(horizonte_bt) + int(n_origens))
NIVEIS = tuple(n.strip() for n in str(niveis).split(",") if n.strip())
SAIDA_BT = pasta_dados(RAIZ) / "saida" / "backtest"
T0 = time.perf_counter()
print(f"lakehouse={LH} corte={CORTE.date()} desde={DESDE.date()} niveis={NIVEIS}")

# %%
# Etapa B2: lê as tabelas (toPandas) e monta as séries por nível
for nome, sql in dev.sql_fontes(LH).items():
    spark.sql(sql).createOrReplaceTempView(nome)
spark.sql(dev.sql_amostras_mes(DESDE, CORTE)).createOrReplaceTempView("v_als_amostras_mes")
amostras = spark.sql("SELECT * FROM v_als_amostras_mes").toPandas()
clientes = spark.sql("SELECT * FROM v_als_src_cliente").toPandas()
accounts = spark.sql("SELECT * FROM v_als_src_zoho_accounts").toPandas()
defasagem = spark.sql(acompanhamento.sql_defasagem(DESDE, CORTE)).toPandas()
serie = dev.series_mensais(amostras, clientes, accounts, DESDE, CORTE,
                           segmentos=dev.fontes_segmento(pasta_dados(RAIZ)) if dev.ligado(segmento_extra) else None)
ORIGENS = bf.origens_padrao(CORTE, int(n_origens), int(horizonte_bt))
SERIES = bf.series_por_nivel(serie, NIVEIS, amostra_equip=int(amostra_equip), ate=ORIGENS[0])
print({k: (v["id"].nunique(), len(v)) for k, v in SERIES.items()}, "origens:", [o.date() for o in ORIGENS])
print(f"tempo até aqui: {time.perf_counter() - T0:.0f} s")

# %%
# Etapa B3: roda os modelos por origem móvel (a parte pesada; uma linha por nível × modelo)
# Grava um checkpoint em Files/: se a sessão expirar antes da B4, rodar tudo de novo reaproveita as previsões.
CKPT = SAIDA_BT / (f"_prev_{'_'.join(NIVEIS)}_{CORTE:%Y%m}_o{int(n_origens)}_h{int(horizonte_bt)}"
                   f"_a{int(amostra_equip)}.parquet")
if CKPT.exists():
    prev = pd.read_parquet(CKPT)
    print(f"checkpoint reaproveitado: {CKPT.name}")
else:
    prev = bf.rodar(SERIES, ORIGENS, h=int(horizonte_bt))
    SAIDA_BT.mkdir(parents=True, exist_ok=True)
    prev.to_parquet(CKPT, index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
print(f"{len(prev)} previsões; tempo até aqui: {time.perf_counter() - T0:.0f} s")

# %%
# Etapa B4: avalia (G3 + viés), calibra a faixa e grava em saida/backtest/ (junta com os níveis de rodadas anteriores)
anterior = SAIDA_BT / "previsoes.parquet"
if anterior.exists():
    velho = pd.read_parquet(anterior)
    prev = pd.concat([velho[~velho["nivel"].isin(NIVEIS)], prev], ignore_index=True)
SAIDA_BT.mkdir(parents=True, exist_ok=True)
prev.to_parquet(anterior, index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
res = bf.avaliar(prev, CORTE, h=int(horizonte_bt))
res["completude"] = acompanhamento.completude(defasagem, CORTE)
if "cliente" in SERIES:   # T45: quantos alertas de meses passados não se sustentaram (cliente voltou em 2 meses)
    _meses_fp = [o + pd.DateOffset(months=k) for o in ORIGENS[-1:] for k in range(1, 5)]
    res["falso_positivo_alertas"] = pd.concat([bf.falso_positivo_alertas(SERIES["cliente"], _meses_fp, confirmar=k)
                                               for k in sorted({1, dev.CONFIRMAR_MESES})], ignore_index=True)  # T67
gravados = bf.gravar(res, SAIDA_BT)
print("gravados:", gravados)
print(res["vencedores"].to_string(index=False))
print(f"tempo total: {time.perf_counter() - T0:.0f} s")

# %%
# Etapa B5: RELATÓRIO do backtest na tela (copiar para o Teams/e-mail)
from src.serving import relatorio_backtest  # noqa: E402

(SAIDA_BT / "relatorio_backtest.md").write_text(relatorio_backtest.markdown(res), encoding="utf-8")
try:
    displayHTML(relatorio_backtest.html(res))  # noqa: F821  (existe no Fabric)
except NameError:
    pass
print("=" * 30, "COPIE DAQUI PARA O TEAMS/E-MAIL", "=" * 30)
print(relatorio_backtest.markdown(res))
