"""T74 (E3 do doc 25): consultas-exemplo pergunta → SQL sobre as tabelas Gold `als_fc_*` para o Fabric Data Agent.

O SQL é o dialeto comum ao endpoint SQL do lakehouse (T-SQL) e ao DuckDB (onde os testes rodam): sem TOP/LIMIT (o
"top N" usa ROW_NUMBER), sem funções de data e sem `;`. Toda consulta filtra a rodada mais recente (`data_corte`
máxima), porque a Gold acumula rodadas. Valores entre aspas como 'NOME DO CLIENTE' são exemplos que o agente troca.
"""
from __future__ import annotations

from src.serving.gold import PREFIXO

TABELAS = ("forecast_consumo", "pct_achieved", "alertas", "forecast_vendas", "backtest_metricas", "resumo_cliente",
           "cenarios")


def _top(sql_interno: str, ordem: str, n: int, colunas: str) -> str:
    return (f"SELECT {colunas}\nFROM (\n    SELECT x.*, ROW_NUMBER() OVER (ORDER BY {ordem}) AS posicao\n"
            f"    FROM ({sql_interno}) x\n) r\nWHERE posicao <= {n}\nORDER BY posicao")


def _ult(t: str) -> str:
    return f"data_corte = (SELECT MAX(data_corte) FROM {t})"


def exemplos(schema: str) -> list[dict]:
    """[{pergunta, tabela, sql}] com as tabelas qualificadas por `schema`."""
    t = {n: f"{schema}.{PREFIXO}{n}" for n in TABELAS}
    rc, fc, pa, al, fv, bt, ce = (t[n] for n in ("resumo_cliente", "forecast_consumo", "pct_achieved", "alertas",
                                                 "forecast_vendas", "backtest_metricas", "cenarios"))
    ex = [
        ("Quanto o cliente NOME DO CLIENTE vai mandar de amostras nos próximos 3 meses?", "resumo_cliente",
         f"SELECT cliente_nome, prev_3m_p10, prev_3m_p50, prev_3m_p90, realizado_3m_ano_anterior, variacao_prev_3m\n"
         f"FROM {rc}\nWHERE {_ult(rc)} AND cliente_nome LIKE '%NOME DO CLIENTE%'"),
        ("Como está o cliente NOME DO CLIENTE?", "resumo_cliente",
         f"SELECT cliente_nome, segmento, classe, explicacao, acao_sugerida\nFROM {rc}\n"
         f"WHERE {_ult(rc)} AND cliente_nome LIKE '%NOME DO CLIENTE%'"),
        ("Quais os 10 clientes com maior previsão de amostras nos próximos 3 meses?", "resumo_cliente",
         _top(f"SELECT cliente_nome, segmento, prev_3m_p50, variacao_prev_3m FROM {rc} WHERE {_ult(rc)}",
              "prev_3m_p50 DESC", 10, "cliente_nome, segmento, prev_3m_p50, variacao_prev_3m")),
        ("Quais clientes estão mais abaixo do potencial?", "resumo_cliente",
         _top(f"SELECT cliente_nome, segmento, realizado_12m, potencial_12m, pct_achieved FROM {rc} "
              f"WHERE {_ult(rc)} AND potencial_12m > 0", "pct_achieved ASC", 20,
              "cliente_nome, segmento, realizado_12m, potencial_12m, pct_achieved")),
        ("Quem caiu mais de 20% no último mês?", "resumo_cliente",
         f"SELECT cliente_nome, segmento, ultimo_mes, realizado_ultimo_mes, alerta_variacao_pct, acao_sugerida\n"
         f"FROM {rc}\nWHERE {_ult(rc)} AND alerta_tipo = 'queda'\nORDER BY alerta_variacao_pct DESC"),
        ("Quais clientes grandes não mandaram amostra no último mês?", "resumo_cliente",
         f"SELECT cliente_nome, segmento, ultimo_mes, realizado_ultimo_mes, realizado_12m\n"
         f"FROM {rc}\nWHERE {_ult(rc)} AND alerta_tipo = 'sem_envio'\nORDER BY realizado_12m DESC"),
        ("Quais clientes têm risco alto de parar de mandar amostra?", "resumo_cliente",
         f"SELECT cliente_nome, segmento, prob_churn_3m, fatores_churn, acao_sugerida\n"
         f"FROM {rc}\nWHERE {_ult(rc)} AND faixa_risco_churn = 'alto'\nORDER BY prob_churn_3m DESC"),
        ("Quais clientes pararam de mandar amostra e eram os maiores?", "resumo_cliente",
         _top(f"SELECT cliente_nome, segmento, realizado_12m, realizado_12m_anterior FROM {rc} "
              f"WHERE {_ult(rc)} AND classe = 'churn'", "realizado_12m_anterior DESC", 20,
              "cliente_nome, segmento, realizado_12m, realizado_12m_anterior")),
        ("Quantos clientes há em cada classe de recorrência?", "resumo_cliente",
         f"SELECT classe, COUNT(*) AS clientes, SUM(realizado_12m) AS amostras_12m\nFROM {rc}\n"
         f"WHERE {_ult(rc)}\nGROUP BY classe\nORDER BY clientes DESC"),
        ("Quantos clientes estão em cada ação sugerida?", "resumo_cliente",
         f"SELECT acao_sugerida, COUNT(*) AS clientes\nFROM {rc}\nWHERE {_ult(rc)}\n"
         f"GROUP BY acao_sugerida\nORDER BY clientes DESC"),
        ("Quais clientes mais cresceram nos últimos 12 meses?", "resumo_cliente",
         _top(f"SELECT cliente_nome, segmento, realizado_12m, realizado_12m_anterior, variacao_12m FROM {rc} "
              f"WHERE {_ult(rc)} AND realizado_12m_anterior >= 100", "variacao_12m DESC", 20,
              "cliente_nome, segmento, realizado_12m, realizado_12m_anterior, variacao_12m")),
        ("Quais clientes mais caíram nos últimos 12 meses?", "resumo_cliente",
         _top(f"SELECT cliente_nome, segmento, realizado_12m, realizado_12m_anterior, variacao_12m FROM {rc} "
              f"WHERE {_ult(rc)} AND realizado_12m_anterior >= 100", "variacao_12m ASC", 20,
              "cliente_nome, segmento, realizado_12m, realizado_12m_anterior, variacao_12m")),
        ("Quantas amostras cada laboratório processa dos clientes (laboratório principal)?", "resumo_cliente",
         f"SELECT laboratorio_principal, COUNT(*) AS clientes, SUM(realizado_12m) AS amostras_12m\nFROM {rc}\n"
         f"WHERE {_ult(rc)}\nGROUP BY laboratorio_principal\nORDER BY amostras_12m DESC"),
        ("Quais clientes vão ficar sem frascos nos próximos 30 dias?", "resumo_cliente",
         f"SELECT cliente_nome, frascos_saldo_estimado, frascos_dias_ate_acabar\nFROM {rc}\n"
         f"WHERE {_ult(rc)} AND frascos_dias_ate_acabar <= 30\nORDER BY frascos_dias_ate_acabar"),
        ("Qual a previsão de consumo do segmento Mineração para os próximos meses?", "forecast_consumo",
         f"SELECT periodo, prev_p10, prev_p50, prev_p90\nFROM {fc}\nWHERE {_ult(fc)} AND nivel = 'segmento'\n"
         f"  AND granularidade = 'mes' AND entidade_id = 'Mineração' AND prev_p50 IS NOT NULL\nORDER BY periodo"),
        ("Quantas amostras a ALS vai receber por mês nos próximos 12 meses?", "forecast_consumo",
         f"SELECT periodo, SUM(prev_p50) AS previsao, SUM(prev_p10) AS faixa_baixa_aprox, "
         f"SUM(prev_p90) AS faixa_alta_aprox\nFROM {fc}\nWHERE {_ult(fc)} AND nivel = 'segmento' "
         f"AND granularidade = 'mes' AND prev_p50 IS NOT NULL\nGROUP BY periodo\nORDER BY periodo"),
        ("Como foi o realizado mês a mês contra o mesmo mês do ano anterior?", "forecast_consumo",
         f"SELECT a.periodo, SUM(a.realizado) AS realizado, SUM(b.realizado) AS realizado_ano_anterior\n"
         f"FROM {fc} a\nLEFT JOIN {fc} b ON b.data_corte = a.data_corte AND b.nivel = a.nivel "
         f"AND b.entidade_id = a.entidade_id\n  AND b.granularidade = a.granularidade "
         f"AND YEAR(b.periodo) = YEAR(a.periodo) - 1 AND MONTH(b.periodo) = MONTH(a.periodo)\n"
         f"WHERE a.{_ult(fc)} AND a.nivel = 'segmento' AND a.granularidade = 'mes' AND a.realizado IS NOT NULL\n"
         f"GROUP BY a.periodo\nORDER BY a.periodo"),
        ("Quais equipamentos do cliente NOME DO CLIENTE mais mandam amostra?", "forecast_consumo",
         f"SELECT f.entidade_id AS equipamento, SUM(f.realizado) AS amostras_13m\nFROM {fc} f\n"
         f"JOIN {rc} r ON r.cliente_id = f.cliente_id AND r.data_corte = f.data_corte\n"
         f"WHERE f.{_ult(fc)} AND f.nivel = 'equipamento' AND r.cliente_nome LIKE '%NOME DO CLIENTE%'\n"
         f"GROUP BY f.entidade_id\nORDER BY amostras_13m DESC"),
        ("Qual o % Achieved por segmento?", "pct_achieved",
         f"SELECT entidade_nome AS segmento, realizado_12m, potencial_12m, pct_achieved, n_equip\nFROM {pa}\n"
         f"WHERE {_ult(pa)} AND nivel = 'segmento'\nORDER BY pct_achieved"),
        ("Em quais segmentos há mais amostras não capturadas (gap para o potencial)?", "pct_achieved",
         f"SELECT entidade_nome AS segmento, potencial_12m - realizado_12m AS gap_12m, pct_achieved\nFROM {pa}\n"
         f"WHERE {_ult(pa)} AND nivel = 'segmento' AND potencial_12m > realizado_12m\nORDER BY gap_12m DESC"),
        ("Quais equipamentos estão sem coleta além do intervalo esperado (churn de compartimento)?", "alertas",
         f"SELECT entidade_nome, cliente_id, segmento, valor_atual AS horas_sem_coleta, "
         f"valor_base AS intervalo_esperado, detalhe\nFROM {al}\nWHERE tipo = 'churn'\nORDER BY valor_atual DESC"),
        ("Quantos alertas há por tipo e segmento?", "alertas",
         f"SELECT tipo, segmento, COUNT(*) AS alertas\nFROM {al}\nGROUP BY tipo, segmento\nORDER BY alertas DESC"),
        ("Quanto erra a previsão de consumo por nível e horizonte?", "backtest_metricas",
         f"SELECT modelo, nivel, horizonte, wape, bias_pct, cobertura, n\nFROM {bt}\n"
         f"WHERE {_ult(bt)} AND kpi = 'consumo_real' AND segmento = 'todos'\nORDER BY nivel, modelo, horizonte"),
        ("Qual modelo gerou a previsão atual e quando foi a última rodada?", "forecast_consumo",
         f"SELECT DISTINCT data_corte, versao_modelo\nFROM {fc}\nWHERE {_ult(fc)}"),
        ("Quanto a ALS vai faturar nos próximos meses?", "forecast_vendas",
         f"SELECT periodo, faturamento_p10, faturamento_p50, faturamento_p90\nFROM {fv}\n"
         f"WHERE {_ult(fv)} AND nivel = 'total'\nORDER BY periodo"),
        ("Qual o faturamento previsto por segmento no próximo trimestre?", "forecast_vendas",
         f"SELECT entidade_id AS segmento, SUM(faturamento_p50) AS faturamento_3m\nFROM {fv}\n"
         f"WHERE {_ult(fv)} AND nivel = 'segmento' AND h <= 3\nGROUP BY entidade_id\nORDER BY faturamento_3m DESC"),
        ("Quanto da receita prevista vem de clientes recorrentes e quanto se perde com churn?", "forecast_vendas",
         f"SELECT periodo, recorrente_base, nao_recorrente, churn, faturamento_p50\nFROM {fv}\n"
         f"WHERE {_ult(fv)} AND nivel = 'total'\nORDER BY periodo"),
        ("O que acontece com o consumo se a frota de Mineração crescer 10% nos próximos 6 meses?", "cenarios",
         f"SELECT segmento, consumo_base_p50, consumo_cenario_p50, delta_amostras, delta_faturamento, descricao\n"
         f"FROM {ce}\nWHERE {_ult(ce)} AND nivel = 'segmento' AND segmento = 'Mineração' AND horizonte_meses = 6\n"
         f"  AND tipo_variacao = 'frota' AND variacao_pct = 0.1"),
        ("Se as coletas por equipamento caírem 20%, quanto perdemos de amostras em 12 meses?", "cenarios",
         f"SELECT consumo_base_p50, consumo_cenario_p50, delta_amostras, delta_faturamento, descricao\nFROM {ce}\n"
         f"WHERE {_ult(ce)} AND nivel = 'total' AND horizonte_meses = 12 AND tipo_variacao = 'coletas'\n"
         f"  AND variacao_pct = -0.2"),
    ]
    return [{"pergunta": p, "tabela": tab, "sql": sql} for p, tab, sql in ex]
