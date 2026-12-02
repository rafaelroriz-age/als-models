"""T145: clientes "sem primeiro envio" (37 R4): compraram no Protheus e nunca enviaram amostra ao S360.

Só leitura: Protheus (notas de saída e vendedor do contas a receber), Zoho (contas, com o dono da conta) e S360
(cadastro de clientes e contagem de amostras por cliente, em qualquer data) viram temp views `v_als_spe_*` e
`v_als_src_cliente`. Monta a lista com `src/serving/sem_primeiro_envio.py` e grava só o HTML autocontido em
Files/als_oilmodel/saida/relatorios/sem_primeiro_envio.html (filtros, ordenação, Baixar XLSX e Baixar PDF).
Nenhuma tabela é criada. O HTML tem nome de cliente: não sai do lakehouse para o repositório.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
meses_compra = int(os.environ.get("ALS_MESES_COMPRA", "0"))   # 0 = toda a base de notas; N = só os últimos N meses

# %%
# Etapa S1: sessão, lakehouse e janela de compras
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "serving" / "sem_primeiro_envio.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/serving/sem_primeiro_envio.py ausente: o código embutido está incompleto (sessão "
                       "reiniciada ou células de fontes não rodaram). Reinicie a sessão e rode TODAS as células.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402
from src.pipeline import dev  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving import sem_primeiro_envio  # noqa: E402

spark = SparkSession.builder.getOrCreate()
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
HOJE = pd.Timestamp.now().normalize()
DESDE = (HOJE.replace(day=1) - pd.DateOffset(months=int(meses_compra))) if int(meses_compra) > 0 else None
SAIDA = pasta_dados(RAIZ) / "saida"
T0 = time.perf_counter()
print(f"lakehouse={LH} hoje={HOJE.date()} compras desde={DESDE.date() if DESDE is not None else 'início'} saída={SAIDA}")

# %%
# Etapa S2: temp views (só SELECT) e leitura (toPandas). O vendedor e o dono da conta são opcionais: se a coluna
# não existir na origem, a view é recriada sem ela e a lista sai com "não informado".
_FONTES = {**{v: s for v, s in dev.sql_fontes(LH).items() if v == "v_als_src_cliente"},
           **sem_primeiro_envio.sql_fontes(LH)}
_OPCIONAL = {"v_als_spe_vendedor": ("nome_vendedor", "NULL AS nome_vendedor"),
             "v_als_spe_contas": ("proprietario", "NULL AS proprietario")}
for nome, sql in _FONTES.items():
    try:
        spark.sql(sql).createOrReplaceTempView(nome)
    except Exception as erro:
        if nome not in _OPCIONAL:
            raise
        _col, _nulo = _OPCIONAL[nome]
        print(f"{nome}: sem a coluna {_col} ({type(erro).__name__}); segue com {_nulo}")
        spark.sql(sql.replace(_col, _nulo, 1)).createOrReplaceTempView(nome)

notas = spark.sql(sem_primeiro_envio.sql_notas(DESDE)).toPandas()
amostras = spark.sql(sem_primeiro_envio.SQL_AMOSTRAS_CLIENTE).toPandas()
clientes = spark.sql("SELECT * FROM v_als_src_cliente").toPandas()
contas = spark.sql(sem_primeiro_envio.SQL_CONTAS).toPandas()
nomes = spark.sql(sem_primeiro_envio.SQL_VENDEDOR).toPandas()
print({"linhas_nota": len(notas), "clientes_com_amostra": len(amostras), "clientes_s360": len(clientes),
       "contas_zoho": len(contas), "codigos_protheus": len(nomes), "tempo_s": round(time.perf_counter() - T0)})

# %%
# Etapa S3: lista "sem primeiro envio" e HTML em saida/relatorios/ (único arquivo gravado)
lista = sem_primeiro_envio.montar(notas, amostras, clientes, contas, nomes=nomes, hoje=HOJE, desde=DESDE)
arquivo = sem_primeiro_envio.gravar(lista, SAIDA, data_rodada=HOJE.strftime("%d/%m/%Y"),
                                    fonte=f"{LH}: Protheus (notas de saída), S360 (amostras) e Zoho (contas)")
print(f"clientes sem primeiro envio: {len(lista)} | valor comprado: R$ {lista['valor_comprado'].sum():,.2f}")
print("por observação:", lista["observacao"].str.replace(" Compra recente (menos de 30 dias).", "", regex=False)
      .value_counts().to_dict())
print(f"relatório: {arquivo} | tempo total: {time.perf_counter() - T0:.0f} s")
