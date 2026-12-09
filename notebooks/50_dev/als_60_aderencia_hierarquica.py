"""T143: piloto de aderência hierárquica = compartimentos coletados ÷ cadastrados (docs_fabric/37 R2; módulo
src/features/aderencia.py).

Só leitura do lakehouse (SELECT em bronze_s360 e nas temp views `v_als_src_*`). Cadastro real: compartimentos ativos
de `bronze_s360.compartimento` com a família do equipamento e o nome do tipo; coletado = compartimento com amostra
nos 12 meses antes do corte. O cliente do equipamento vem da coleta de 36 meses (equipamento que parou ainda é do
cliente) e da ponte da T14. Escolhe o grupo-piloto (clientes de maior volume com corte parcial possível), imprime só
agregados e códigos C01..Cnn (nenhum nome de cliente) e grava só arquivos em
Files/als_oilmodel/saida/aderencia/ (`aderencia_hierarquica.parquet` no contrato da T143, `piloto_clientes.csv`,
`resumo.json`). Nenhuma tabela permanente nesta etapa: a tabela `als_fc_aderencia_hierarquica` entra na Gold na T152.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")            # vazio = 1º dia do mês corrente
janela_meses = int(os.environ.get("ALS_ADERENCIA_JANELA", "12"))
historico_meses = int(os.environ.get("ALS_ADERENCIA_HISTORICO", "36"))   # só para achar o cliente do equipamento
n_piloto = int(os.environ.get("ALS_ADERENCIA_PILOTO", "10"))

# %%
# Etapa A1: sessão, código embutido e janela
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "features" / "aderencia.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/features/aderencia.py ausente: rode TODAS as células do pacote, a partir da 1.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.features import aderencia as ad  # noqa: E402
from src.features.base import mapa_zoho, mapear_s360  # noqa: E402
from src.pipeline import dev  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving.contrato import aprovado, validar  # noqa: E402

spark = SparkSession.builder.getOrCreate()
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
_, CORTE = dev.janela(data_corte or None, int(historico_meses))
P = ad.ParametrosAderencia(janela_meses=int(janela_meses), historico_meses=int(historico_meses), n_piloto=int(n_piloto))
SAIDA = pasta_dados(RAIZ) / "saida" / "aderencia"
SAIDA.mkdir(parents=True, exist_ok=True)
T0 = time.perf_counter()
print(f"lakehouse={LH} corte={CORTE.date()} janela={P.janela_meses}m histórico={P.historico_meses}m saída={SAIDA}")

# %%
# Etapa A2: leituras (só SELECT): cadastro de compartimentos, coleta de 36 meses por compartimento × cliente, ponte
for nome, sql in dev.sql_fontes(LH).items():
    spark.sql(sql).createOrReplaceTempView(nome)
cadastro = spark.sql(ad.sql_cadastro(LH)).toPandas()
coleta = spark.sql(ad.sql_coleta(CORTE, P.historico_meses)).toPandas()
clientes = spark.sql("SELECT cliente_id, id_cigam, codigo_legado FROM v_als_src_cliente").toPandas()
accounts = spark.sql("SELECT * FROM v_als_src_zoho_accounts").toPandas()
print({"compartimentos_ativos": len(cadastro), "equipamentos": cadastro["equipamento_id"].nunique(),
       "coleta_linhas": len(coleta), "tempo_s": round(time.perf_counter() - T0)})

# %%
# Etapa A3: entidade do equipamento, aderência por equipamento e a tabela do contrato
ponte = mapear_s360(clientes, mapa_zoho(accounts))[["cliente_id", "entidade"]]
cadastro = ad.atribuir_entidade(cadastro, coleta, ponte)
eq, comp = ad.equipamentos_do_cadastro(cadastro, coleta, CORTE, P)
piloto = ad.escolher_piloto(eq, P)
tab = ad.tabela(eq, CORTE, comp, base="cadastro", p=P, piloto=piloto)
res = validar("aderencia_hierarquica", tab)
print("contrato (G4):", "aprovado" if aprovado(res) else [r for r in res if not r["ok"]])
g = tab[tab["nivel"] == "geral"].iloc[0]
print(f"\nGeral: {g['equipamentos']:,} equipamentos ({g['equipamentos_multi']:,} com 2+ compartimentos), "
      f"{g['compartimentos_coletados']:,} de {g['compartimentos_cadastrados']:,} coletados = {g['aderencia']:.1%}")
print(f"  parados {g['equipamentos_parados']:,} | corte parcial {g['equipamentos_parciais']:,} | "
      f"plenos {g['equipamentos_plenos']:,}")

# %%
# Etapa A4: piloto (códigos C01.., sem nome), família e tipo de compartimento
res_p = ad.resumo_piloto(eq, piloto)
codigos = {ent: f"C{i + 1:02d}" for i, ent in enumerate(piloto)}
print(f"\nGrupo-piloto: {len(piloto)} clientes de maior volume com corte parcial possível")
print(res_p.assign(codigo=res_p["entidade_id"].map(codigos)).drop(columns=["entidade_id"]).round(3).to_string(index=False))
print("\nPor família (as 15 de mais compartimentos cadastrados):")
fam = tab[(tab["nivel"] == "familia") & (tab["entidade_id"] == ad.TODOS)].sort_values(
    "compartimentos_cadastrados", ascending=False).head(15)
print(fam[["familia", "equipamentos", "compartimentos_cadastrados", "compartimentos_coletados", "aderencia",
           "equipamentos_parciais"]].round(3).to_string(index=False))
print("\nPor tipo de compartimento (os 15 mais cadastrados):")
tip = tab[tab["nivel"] == "compartimento"].sort_values("compartimentos_cadastrados", ascending=False).head(15)
print(tip[["tipo_compartimento", "compartimentos_cadastrados", "compartimentos_coletados", "aderencia"]]
      .round(3).to_string(index=False))

# %%
# Etapa A5: grava só arquivos em saida/aderencia/ (o piloto_clientes.csv leva o código interno da entidade, não o nome)
tab.to_parquet(SAIDA / "aderencia_hierarquica.parquet", index=False)
res_p.assign(codigo=res_p["entidade_id"].map(codigos)).to_csv(SAIDA / "piloto_clientes.csv", index=False)
resumo = {"data_corte": str(CORTE.date()), "base": "cadastro", "janela_meses": P.janela_meses,
          "geral": {k: (None if pd.isna(v) else (float(v) if isinstance(v, float) else int(v)))
                    for k, v in g.items() if k in ("equipamentos", "equipamentos_multi", "compartimentos_cadastrados",
                                                   "compartimentos_coletados", "aderencia", "equipamentos_parados",
                                                   "equipamentos_parciais", "equipamentos_plenos")},
          "piloto": codigos, "g4_aprovado": bool(aprovado(res)), "linhas": int(len(tab))}
(SAIDA / "resumo.json").write_text(json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8")
print("gravados: aderencia_hierarquica.parquet, piloto_clientes.csv, resumo.json", f"tempo total {round(time.perf_counter() - T0)} s")
