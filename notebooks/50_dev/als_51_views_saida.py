"""T30: recarrega as saídas de Files/als_oilmodel/saida/ como temp views `v_als_*` e revalida o contrato (G4/G5).

Para consultar as saídas em SQL numa sessão nova (temp view só vive na sessão que a criou), sem tabela permanente.
Lê só do Files do lakehouse padrão do notebook; grava apenas saida/relatorio_views.json e (T114)
saida/pendencias_cadastro.csv.
"""
# %% [parameters]
import os

pasta = os.environ.get("ALS_PASTA_SAIDA", "")    # vazio = <Files do lakehouse padrão>/als_oilmodel/saida

# %%
import json  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.pipeline import dev  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving.contrato import CONTRATOS, aprovado  # noqa: E402
from src.serving.relatorio import AUSENTES_NA_DEV, checagens, da_rodada  # noqa: E402

PASTA_FABRIC = "saida"
spark = SparkSession.builder.getOrCreate()
SAIDA = Path(pasta) if pasta else pasta_dados(RAIZ) / PASTA_FABRIC

saidas = {k.nome: pd.read_parquet(SAIDA / k.arquivo) for k in CONTRATOS.values() if (SAIDA / k.arquivo).exists()}
# T105: o forecast_vendas ainda é o da rodada anterior (o KPI 2 regrava depois, com G4 próprio): fica fora daqui
saidas, _outra_rodada = da_rodada(saidas)
for _n, _c in _outra_rodada.items():
    print(f"{CONTRATOS[_n].pre_consulta}: fora (corte {_c}, de outra rodada; o KPI 2 regrava e valida)")
for k in CONTRATOS.values():
    if k.nome in saidas:
        try:
            dev.criar_view(spark, saidas[k.nome], k.pre_consulta)
        except Exception as e:  # noqa: BLE001
            print(f"aviso: view {k.pre_consulta} não criada: {type(e).__name__}: {str(e)[:200]}")
        print(f"{k.pre_consulta}: {len(saidas[k.nome])} linhas")

# mesma regra do relatório e do conferir_saida: saídas que a versão dev ainda não gera não contam como falha
_cob = SAIDA / "backtest" / "cobertura_calibrada.parquet"   # G5 lê a cobertura calibrada do adotado (T66)
res = checagens(saidas, pd.read_parquet(_cob) if _cob.exists() else None)
ausentes = [n for n in AUSENTES_NA_DEV if n not in saidas]
(SAIDA / "relatorio_views.json").write_text(json.dumps(
    {"views": [CONTRATOS[n].pre_consulta for n in saidas], "g4_aprovado": aprovado(res), "ausentes_na_dev": ausentes,
     "falhas": [r for r in res if not r["ok"]]}, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
print(f"G4 aprovado (todas as saídas): {aprovado(res)}; falhas: {sum(not r['ok'] for r in res)}"
      + (f"; ainda não geradas (esperado na dev): {', '.join(ausentes)}" if ausentes else ""))

# %%
# T114: pendências de cadastro (s360 sem ponte, sem_segmento, rótulos de segmento quase duplicados) para o Caio, em
# saida/pendencias_cadastro.csv. Aqui (e não no als_50) porque as listas saem das saídas validadas da rodada
# (resumo_cliente: cliente_id `s360:<id>` = regra sem_ponte, segmento, volume 12m); no mensal a sessão ainda tem
# `accounts` (Zoho cru) e `clientes` (S360) do als_50, que dão os rótulos da origem e os códigos que não casaram.
from src.serving import pendencias_cadastro as pc  # noqa: E402

_pend = pc.gerar(saidas, contas=globals().get("accounts"), clientes=globals().get("clientes"))
_arq_pend = pc.gravar(_pend, SAIDA)
_rp = pc.resumo(_pend)
print(f"pendências de cadastro: {_arq_pend} · " + " · ".join(
    f"{k}: {v['n']} ({v['pct'] * 100:.1f}% das amostras 12m)" for k, v in _rp.items()))
