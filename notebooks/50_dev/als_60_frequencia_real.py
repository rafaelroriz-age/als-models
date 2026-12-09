"""T153: frequência real de coleta no S360 (docs_fabric/38 §3 e §4, perguntas 1 a 3; módulo
src/pipeline/frequencia_real.py).

Só leitura do lakehouse (um SELECT em bronze_s360: amostra, compartimento, equipamento e
tipo_compartimento_traducao). Mede, por tipo de compartimento e por `familia_equipamento_id`, `horas_oleo` e o salto
do horímetro entre coletas (mediana, quartis, P90 e parcela perto de 250 h e de 500 h), as horas por ano por
equipamento, os equipamentos ativos e os modelos mais frequentes (entrada do de-para da T154), com a cobertura de
`horimetro_equipado` e `horas_oleo`. Negativos e valores acima do P99 são descartados. Grava só CSV agregados e
`resumo.json` em Files/als_oilmodel/saida/frequencia_real/ (sem cliente nem equipamento individual). Nenhuma tabela.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")             # vazio = 1º dia do mês corrente
meses_recente = int(os.environ.get("ALS_FREQ_RECENTE", "12"))
meses_anterior = int(os.environ.get("ALS_FREQ_ANTERIOR", "36"))

# %%
# Etapa F1: sessão, código embutido e janela
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "pipeline" / "frequencia_real.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/pipeline/frequencia_real.py ausente: rode TODAS as células do pacote, a partir da 1.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.pipeline import dev, frequencia_real as fr  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402

spark = SparkSession.builder.getOrCreate()
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
_, CORTE = dev.janela(data_corte or None, int(meses_recente) + int(meses_anterior))
P = fr.ParametrosFrequencia(meses_recente=int(meses_recente), meses_anterior=int(meses_anterior))
SAIDA = pasta_dados(RAIZ) / "saida" / "frequencia_real"
SAIDA.mkdir(parents=True, exist_ok=True)
T0 = time.perf_counter()
print(f"lakehouse={LH} corte={CORTE.date()} janela={P.meses_recente}m + {P.meses_anterior}m anteriores saída={SAIDA}")

# %%
# Etapa F2: leitura (só SELECT) das amostras da janela, uma linha por amostra
amostras = spark.sql(fr.sql_amostras(LH, CORTE, P)).toPandas()
print({"amostras": len(amostras), "equipamentos": amostras["equipamento_id"].nunique(),
       "tempo_s": round(time.perf_counter() - T0)})

# %%
# Etapa F3: limpeza (negativos e P99), saltos, distribuições, horas por ano, ativos, modelos e cobertura
tab, resumo = fr.calcular(amostras, CORTE, P)
q = resumo["qualidade"]
print("qualidade:", json.dumps(q, ensure_ascii=False))
print(f"saltos válidos: {resumo['saltos_validos']:,} | equipamentos com horas/ano: {resumo['equipamentos_com_horas_ano']:,}")

# %%
# Etapa F4: leitura rápida (só agregados): tipo de compartimento, horas por ano e ativos por família
_f = lambda d: d.round(3).to_string(index=False)  # noqa: E731
print("\nPor tipo de compartimento, últimos 12 meses (os 12 com mais coletas): horas_oleo e salto do horímetro")
for nome in ("horas_oleo_tipo", "salto_horimetro_tipo"):
    d = tab[nome]
    print(nome); print(_f(d[d["periodo"] == fr.RECENTE].sort_values("n", ascending=False).head(12)))
print("\nHoras por ano por família (as 12 de mais equipamentos):")
print(_f(tab["horas_ano_familia"].sort_values("equipamentos", ascending=False).head(12)))
at = tab["equipamentos_ativos_familia"]
at = at[at["periodo"] == fr.RECENTE].sort_values("equipamentos", ascending=False)
print(f"\nEquipamentos ativos em 12 meses: {int(at['equipamentos'].sum()):,} em {len(at)} famílias; as 12 maiores:")
print(_f(at.head(12)))

# %%
# Etapa F5: grava só CSV agregados e resumo.json em saida/frequencia_real/
for nome, d in tab.items():
    d.to_csv(SAIDA / f"{nome}.csv", index=False, encoding="utf-8")
(SAIDA / "resumo.json").write_text(json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"gravados {len(tab)} CSV + resumo.json em {SAIDA} | tempo total {round(time.perf_counter() - T0)} s")
