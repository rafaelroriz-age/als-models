"""T139: rascunho de aderência hierárquica (proxy) com a base local de equipamento-mês.

Sem cadastro de compartimentos nem família por equipamento (só no Fabric), usa como "cadastrado" o
máximo de compartimentos coletados num mês em 36 meses e como "coletado" o máximo nos últimos 12 meses.
Uso: ALS_PASTA_DADOS=<data> python scripts/rascunho_aderencia_t139.py
"""
import os

import pandas as pd

d = os.environ["ALS_PASTA_DADOS"]
b = pd.read_parquet(f"{d}/base/base_equipamento_mes.parquet")
fim = b.periodo.max()
b36 = b[b.periodo > fim - pd.DateOffset(months=36)]
b12 = b36[b36.periodo > fim - pd.DateOffset(months=12)]
cad = b36.groupby("equipamento_id").agg(entidade=("entidade", "last"), cad=("compartimentos", "max"))
col = b12.groupby("equipamento_id").compartimentos.max().rename("col")
e = cad.join(col).fillna({"col": 0})
e["ader"] = e.col / e.cad
print("fim", fim.date(), "equipamentos 36m", len(e), "com coleta 12m", int((e.col > 0).sum()))
print("aderência geral (soma col / soma cad):", round(e.col.sum() / e.cad.sum(), 3))
multi = e[e.cad >= 2]
print("equip. com >=2 compartimentos:", len(multi), "aderência:", round(multi.col.sum() / multi.cad.sum(), 3))
print("faixas (equip. multi-compartimento):")
print(pd.cut(multi.ader, [-0.01, 0, .34, .67, 1.0], labels=["0 (parou)", "1-34%", "35-67%", "68-100%"]).value_counts().sort_index().to_string())
parc = multi[(multi.col > 0) & (multi.col < multi.cad)]
print("com corte parcial (0<col<cad):", len(parc), f"({len(parc)/len(multi):.1%})")
c = e.groupby("entidade").agg(n=("cad", "size"), cad=("cad", "sum"), col=("col", "sum"))
c["ader"] = c.col / c.cad
g = c[c.n >= 5]
print("clientes com >=5 equip.:", len(g), "mediana aderência:", round(g.ader.median(), 3), "<50%:", int((g.ader < .5).sum()))
