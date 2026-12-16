"""T143: piloto de aderência hierárquica = compartimentos coletados ÷ cadastrados (docs_fabric/37 R2; módulo
src/features/aderencia.py).

Só leitura do lakehouse (SELECT em bronze_s360 e nas temp views `v_als_src_*`). Cadastro real: compartimentos ativos
de `bronze_s360.compartimento` com a família do equipamento e o nome do tipo; coletado = compartimento com amostra
nos 12 meses antes do corte. O cliente do equipamento vem da coleta de 36 meses (equipamento que parou ainda é do
cliente) e da ponte da T14. Escolhe o grupo-piloto (clientes de maior volume com corte parcial possível), imprime só
agregados e códigos C01..Cnn (nenhum nome de cliente) e grava só arquivos em
Files/als_oilmodel/saida/aderencia/ (`aderencia_hierarquica.parquet` no contrato da T143, `piloto_clientes.csv`,
`resumo.json`).

T152 (37 R1–R3): no mesmo notebook, o churn progressivo (família → equipamento → compartimento; `src/models/churn.py`,
`classificar_progressivo` e `tabela_progressivo`), com a janela de silêncio da família (sazonalidade da Calculadora,
parâmetro `janelas_familia`; desde a T154, 16/12/2026, o pacote traz no padrão as janelas do de-para alto e médio) e o segmento e a pausa sazonal do
`resumo_cliente` da última rodada mensal. Grava `saida/aderencia/churn_progressivo.parquet` e, com `gravar_gold`
ligado e `schema_gold` informado, as Delta `als_fc_aderencia_hierarquica` e `als_fc_churn_progressivo`
(replaceWhere por `data_corte`, só as aprovadas no G4; src/serving/gold.py). Fora isso, nenhuma tabela.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_corte = os.environ.get("ALS_DATA_CORTE", "")            # vazio = 1º dia do mês corrente
janela_meses = int(os.environ.get("ALS_ADERENCIA_JANELA", "12"))
historico_meses = int(os.environ.get("ALS_ADERENCIA_HISTORICO", "36"))   # só para achar o cliente do equipamento
n_piloto = int(os.environ.get("ALS_ADERENCIA_PILOTO", "10"))
janelas_familia = os.environ.get("ALS_JANELAS_FAMILIA", "")   # T152/T154: JSON {familia_equipamento_id: meses}; o pacote preenche; vazio = specs/
gravar_gold = os.environ.get("ALS_GRAVAR_GOLD", "0")     # "1"/"true" grava als_fc_aderencia_hierarquica e als_fc_churn_progressivo
schema_gold = os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")   # schema da Gold no lakehouse (D38)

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
from src.models import churn as ch  # noqa: E402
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
print("gravados: aderencia_hierarquica.parquet, piloto_clientes.csv, resumo.json", f"tempo {round(time.perf_counter() - T0)} s")

# %%
# Etapa A6 (T152): churn progressivo. Segmento e pausa sazonal vêm do resumo_cliente da última rodada mensal
# (saida/resumo_cliente.parquet; sem ele, a Gold); a janela da família vem do parâmetro ou de specs/ (T148/T154)
_rc_arq = pasta_dados(RAIZ) / "saida" / "resumo_cliente.parquet"
if _rc_arq.exists():
    rc = pd.read_parquet(_rc_arq)
elif spark.catalog.tableExists(f"{schema_gold}.als_fc_resumo_cliente"):
    rc = spark.sql(f"SELECT * FROM {schema_gold}.als_fc_resumo_cliente").toPandas()
else:
    rc = pd.DataFrame(columns=["cliente_id", "segmento", "classe", "data_corte"])
    print("aviso: sem resumo_cliente; todos os clientes ficam 'sem_segmento' e nenhum em pausa sazonal")
if len(rc) and "data_corte" in rc:
    rc = rc[pd.to_datetime(rc["data_corte"]) == pd.to_datetime(rc["data_corte"]).max()]
rc = rc.assign(cliente_id=rc["cliente_id"].astype(str))
SEG = rc.drop_duplicates("cliente_id").set_index("cliente_id")["segmento"]
PAUSA = set(rc.loc[rc["classe"].astype(str) == "pausa_sazonal", "cliente_id"]) if "classe" in rc else set()
if str(janelas_familia).strip():
    JF = pd.Series(json.loads(janelas_familia), dtype=float)
    JF.index = JF.index.astype(str)
elif (RAIZ / "specs" / "frequencia_coleta_familias.csv").exists():
    JF = ch.janelas_familia(pd.read_csv(RAIZ / "specs" / "frequencia_coleta_familias.csv", dtype={"familia_equipamento_id": str}))
else:
    JF = pd.Series(dtype=float)
ult = coleta.assign(data=pd.to_datetime(coleta["data"])).groupby("compartimento_id")["data"].max().rename("ultima")
comp_pp = cadastro.merge(ult, left_on="compartimento_id", right_index=True, how="left")
comp_pp["segmento"] = comp_pp["entidade"].astype(str).map(SEG)
comp_c, eq_c = ch.classificar_progressivo(comp_pp, CORTE, janelas_familia=JF, pausa=PAUSA)
cp = ch.tabela_progressivo(comp_c, eq_c, CORTE, base="cadastro")
res_cp = validar("churn_progressivo", cp)
print("contrato churn_progressivo (G4):", "aprovado" if aprovado(res_cp) else [r for r in res_cp if not r["ok"]])
print(f"janela da família em {len(JF)} famílias; segmento em {comp_pp['segmento'].notna().mean():.1%} dos compartimentos; "
      f"{len(PAUSA)} clientes em pausa sazonal")
print(eq_c["etapa"].value_counts().to_string())
print(cp[cp["nivel"] == "segmento"][["segmento", "equipamentos", "aderencia", "equipamentos_corte_compartimento",
                                      "equipamentos_parados", "compartimentos_cortados", "clientes_reduzindo",
                                      "clientes_parados"]].round(3).to_string(index=False))
_arq_cp = pasta_dados(RAIZ) / "saida" / "aderencia" / "churn_progressivo.parquet"
cp.to_parquet(_arq_cp, index=False)
resumo["churn_progressivo"] = {"g4_aprovado": bool(aprovado(res_cp)), "linhas": int(len(cp)),
                               "etapas": {k: int(v) for k, v in eq_c["etapa"].value_counts().items()},
                               "familias_com_janela": int(len(JF)), "clientes_pausa": int(len(PAUSA))}
(SAIDA / "resumo.json").write_text(json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8")

# %%
# Etapa A7 (T152): Gold. Só com gravar_gold ligado e o schema informado; só as tabelas aprovadas no G4
if str(gravar_gold).strip().lower() in ("1", "true", "sim"):
    from src.serving import gold  # noqa: E402
    _aprov = [n for n, r in (("aderencia_hierarquica", res), ("churn_progressivo", res_cp)) if aprovado(r)]
    print("gold:", gold.gravar(spark, {"aderencia_hierarquica": tab, "churn_progressivo": cp}, schema_gold,
                               aprovadas=_aprov))
else:
    print("gold: não gravado (gravar_gold desligado)")
print(f"tempo total {round(time.perf_counter() - T0)} s")
