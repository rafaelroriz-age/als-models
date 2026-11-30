"""D40 (T101): verificação da Gold dentro dos notebooks, no lugar do `verificar_gold.py` e da `conferencia_dax.md`
que o `scripts/semantico_pacote.py` gerava para os semânticos (congelados).

Duas checagens, só leitura (`spark.catalog.tableExists` e `SELECT`), que **falham a execução** quando há problema:
- `verificar(spark, schema, grupo)`: as tabelas `als_fc_*` que cada notebook grava existem, têm as colunas do
  contrato, não estão vazias e mostram a rodada mais recente (`consumo` e `vendas` no fim do mensal; `diario` no fim
  do diário). Substitui o "PRONTO als_consumo / als_vendas".
- `conferir(spark, schema)`: cada medida-chave gravada em `als_fc_medidas_*` (camada de medidas, `medidas.py`) é
  igual ao SELECT agregado independente na tabela de origem. Substitui a conferência "DAX × SQL".
"""
from __future__ import annotations

import math

from src.serving.contrato import contrato
from src.serving.gold import nome_tabela, validar_schema

GRUPOS: dict[str, tuple[str, ...]] = {
    "consumo": ("forecast_consumo", "pct_achieved", "alertas", "resumo_cliente", "cenarios", "mix_laboratorio",
                "backtest_metricas", "dim_entidade", "dim_cliente", "dim_segmento", "dim_periodo", "medidas_consumo"),
    "vendas": ("vendas_mensal", "vendas_parametros", "vendas_classes", "forecast_vendas", "medidas_vendas"),
    "diario": ("acompanhamento_diario", "medidas_diario"),
}
# só existe quando o backtest (als_kpi_backtest) já rodou; sem ele o mensal usa o ingênuo sazonal e não grava
OPCIONAIS = {"backtest_metricas"}

_ULT = "{col} = (SELECT MAX({col}) FROM {t})"
# medida (recorte total, todos os períodos) → (tabela de medidas, tabela de origem, SELECT independente com {t})
CONFERENCIAS: tuple[tuple[str, str, str, str], ...] = (
    ("Clientes no resumo", "medidas_consumo", "resumo_cliente",
     "SELECT COUNT(*) FROM {t} WHERE " + _ULT.format(col="data_corte", t="{t}")),
    ("Previsão 3 meses (clientes)", "medidas_consumo", "resumo_cliente",
     "SELECT SUM(prev_3m_p50) FROM {t} WHERE " + _ULT.format(col="data_corte", t="{t}")),
    ("Realizado 12m (clientes)", "medidas_consumo", "resumo_cliente",
     "SELECT SUM(realizado_12m) FROM {t} WHERE " + _ULT.format(col="data_corte", t="{t}")),
    ("Alertas de queda", "medidas_consumo", "alertas", "SELECT COUNT(*) FROM {t} WHERE tipo = 'queda'"),
    ("Consumo realizado", "medidas_consumo", "forecast_consumo",
     "SELECT SUM(realizado) FROM {t} WHERE nivel = 'segmento' AND granularidade = 'mes' AND "
     + _ULT.format(col="data_corte", t="{t}")),
    ("Faturamento realizado", "medidas_vendas", "vendas_mensal",
     "SELECT SUM(faturamento) FROM {t} WHERE " + _ULT.format(col="data_corte", t="{t}")),
    ("Faturamento de kits", "medidas_vendas", "vendas_mensal",
     "SELECT SUM(kit) FROM {t} WHERE " + _ULT.format(col="data_corte", t="{t}")),
    ("R$ por amostra (faturamento)", "medidas_vendas", "vendas_parametros",
     "SELECT MAX(receita_por_amostra) FROM {t} WHERE alvo = 'faturamento' AND "
     + _ULT.format(col="data_corte", t="{t}")),
    ("Faturamento previsto 3 meses", "medidas_vendas", "forecast_vendas",
     "SELECT SUM(faturamento_p50) FROM {t} WHERE nivel = 'total' AND h <= 3 AND "
     + _ULT.format(col="data_corte", t="{t}")),
    ("Receita 12m por classe", "medidas_vendas", "vendas_classes",
     "SELECT SUM(receita_12m) FROM {t} WHERE " + _ULT.format(col="data_corte", t="{t}")),
    ("Realizado no mês", "medidas_diario", "acompanhamento_diario",
     "SELECT SUM(realizado_mes) FROM {t} WHERE nivel = 'total' AND " + _ULT.format(col="data_leitura", t="{t}")),
    ("Previsto do mês (p50)", "medidas_diario", "acompanhamento_diario",
     "SELECT SUM(prev_p50) FROM {t} WHERE nivel = 'total' AND " + _ULT.format(col="data_leitura", t="{t}")),
)


def _tab(s: str, saida: str) -> str:
    return f"{s}.{nome_tabela(saida)}"


def verificar(spark, schema_gold: str, grupos=("consumo", "vendas")) -> list[str]:
    """Problemas nas tabelas dos `grupos` (lista vazia = Gold pronta). Imprime uma linha por tabela."""
    s = validar_schema(schema_gold)
    problemas: list[str] = []
    for grupo in ([grupos] if isinstance(grupos, str) else grupos):
        for saida in GRUPOS[grupo]:
            t = _tab(s, saida)
            if not spark.catalog.tableExists(t):
                if saida not in OPCIONAIS:
                    problemas.append(f"FALTA a tabela {t}")
                print(f"{grupo:8} {t:44} ausente" + (" (opcional)" if saida in OPCIONAIS else ""))
                continue
            k = contrato(saida)
            cols = list(spark.sql(f"SELECT * FROM {t} LIMIT 0").columns)
            faltam = [c for c in k.nomes() if c not in cols]
            if faltam:
                problemas.append(f"{t}: faltam colunas {faltam}")
            rod = k.coluna_particao if k.coluna_particao in k.nomes() and k.coluna_particao not in faltam else None
            r = spark.sql("SELECT COUNT(*) AS n" + (f", MAX({rod}) AS r" if rod else "") + f" FROM {t}").first()
            n = int(r[0])
            if n == 0:
                problemas.append(f"{t}: vazia")
            print(f"{grupo:8} {t:44} linhas={n:>9} rodada={r[1] if rod else '-'}")
    return problemas


def _num(v) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def igual(a, b) -> bool:
    a, b = _num(a), _num(b)
    if a is None or b is None:   # BLANK da medida = COUNT/SUM zero ou nulo na origem
        return (a or 0.0) == (b or 0.0)
    return abs(a - b) <= max(0.5, 1e-6 * abs(b))


def valores_medidas(spark, schema_gold: str, tabela: str) -> dict[str, float | None]:
    """{medida: valor} do recorte total, todos os períodos, da rodada mais recente de `als_fc_<tabela>`."""
    t = _tab(validar_schema(schema_gold), tabela)
    col = contrato(tabela).coluna_particao
    rows = spark.sql(f"SELECT medida, valor FROM {t} WHERE recorte = 'total' AND periodo IS NULL AND "
                     + _ULT.format(col=col, t=t)).collect()
    return {r[0]: _num(r[1]) for r in rows}


def conferir(spark, schema_gold: str, tabelas=("medidas_consumo", "medidas_vendas", "medidas_diario")) -> list[str]:
    """Problemas entre a camada de medidas e a origem (lista vazia = tudo bate). Imprime a tabela de conferência."""
    s = validar_schema(schema_gold)
    problemas: list[str] = []
    cache: dict[str, dict] = {}
    for medida, tab_med, origem, sql in CONFERENCIAS:
        if tab_med not in tabelas:
            continue
        if tab_med not in cache:
            existe = spark.catalog.tableExists(_tab(s, tab_med))
            cache[tab_med] = valores_medidas(spark, s, tab_med) if existe else None
        if cache[tab_med] is None:
            problemas.append(f"FALTA a tabela {_tab(s, tab_med)}")
            continue
        m = cache[tab_med].get(medida)
        q = _num(spark.sql(sql.format(t=_tab(s, origem))).first()[0])
        ok = igual(m, q)
        print(f"{'ok ' if ok else 'ERRO'} {medida:34} medida={m} origem={q}")
        if not ok:
            problemas.append(f"{medida}: medida {m} ≠ origem {q} ({_tab(s, origem)})")
    return problemas
