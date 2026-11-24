"""T73: linguagem do semântico para o Data Agent e o Copilot (sinônimos em português, instruções de IA e respostas
verificadas do *Prep data for AI*). Uma fonte só: `gerar.py` grava daqui a cultura `pt-BR` (linguisticMetadata) e a
pasta `prep_ai/`. Nada aqui tem dado de cliente: só nomes de tabela, coluna e medida.
"""
from __future__ import annotations

import json

# termo do negócio → objeto do modelo. Chave: tabela, "tabela.coluna" ou "Medidas.<medida>".
SINONIMOS: dict[str, tuple[str, ...]] = {
    "forecast_consumo": ("previsão de consumo", "forecast de amostras", "consumo de amostras", "previsão de amostras"),
    "forecast_consumo.realizado": ("amostras realizadas", "consumo realizado", "amostras coletadas"),
    "forecast_consumo.prev_p50": ("previsão", "cenário central", "previsão central", "mediana da previsão"),
    "forecast_consumo.prev_p10": ("cenário pessimista", "limite inferior", "piso da previsão"),
    "forecast_consumo.prev_p90": ("cenário otimista", "limite superior", "teto da previsão"),
    "forecast_consumo.potencial": ("potencial", "consumo potencial", "potencial de amostras"),
    "forecast_consumo.periodo": ("mês", "período", "competência"),
    "forecast_consumo.data_corte": ("data de corte", "rodada", "data da previsão"),
    "pct_achieved": ("percentual atingido", "% atingido", "aproveitamento do potencial", "achieved"),
    "pct_achieved.pct_achieved": ("% achieved", "percentual do potencial", "atingimento", "aproveitamento"),
    "pct_achieved.potencial_12m": ("potencial anual", "potencial de 12 meses"),
    "pct_achieved.realizado_12m": ("realizado anual", "amostras dos últimos 12 meses"),
    "alertas": ("alertas", "quedas", "clientes em queda", "sinais de risco"),
    "alertas.variacao_pct": ("queda percentual", "variação", "tamanho da queda"),
    "alertas.tipo": ("tipo de alerta",),
    "forecast_vendas": ("previsão de vendas", "forecast de faturamento", "previsão de faturamento", "KPI 2"),
    "forecast_vendas.faturamento_p50": ("faturamento previsto", "receita prevista", "vendas previstas"),
    "forecast_vendas.ebit_p50": ("EBIT previsto", "resultado operacional previsto"),
    "backtest_metricas": ("erro do modelo", "qualidade da previsão", "acurácia", "backtest"),
    "backtest_metricas.wape": ("erro percentual", "WAPE", "erro médio"),
    "backtest_metricas.bias_pct": ("viés", "tendência do erro"),
    "backtest_metricas.cobertura": ("cobertura da faixa", "acerto da faixa"),
    "resumo_cliente": ("resumo do cliente", "situação do cliente", "ficha do cliente", "visão do cliente",
                       "como está o cliente"),
    "resumo_cliente.prev_3m_p50": ("previsão do trimestre", "previsão dos próximos 3 meses", "próximo trimestre"),
    "resumo_cliente.prev_12m_p50": ("previsão do ano", "previsão dos próximos 12 meses", "próximo ano"),
    "resumo_cliente.realizado_12m": ("amostras do último ano", "consumo dos últimos 12 meses"),
    "resumo_cliente.variacao_12m": ("crescimento anual", "variação anual"),
    "resumo_cliente.pct_achieved": ("% do potencial", "percentual do potencial"),
    "resumo_cliente.classe": ("classe do cliente", "status do cliente", "recorrência"),
    "resumo_cliente.prob_churn_3m": ("risco de churn", "probabilidade de churn", "chance de parar",
                                     "risco de perder o cliente"),
    "resumo_cliente.faixa_risco_churn": ("nível de risco", "faixa de risco"),
    "resumo_cliente.acao_sugerida": ("ação recomendada", "próximo passo", "o que fazer", "recomendação"),
    "resumo_cliente.explicacao": ("explicação", "resumo em texto", "por quê"),
    "resumo_cliente.laboratorio_principal": ("laboratório", "lab principal"),
    "resumo_cliente.frascos_dias_ate_acabar": ("dias de frasco", "quando acabam os frascos", "estoque de frascos"),
    "cenarios": ("cenários", "e se", "simulação", "o que acontece se", "cenário de frota", "cenário de coletas"),
    "cenarios.variacao_pct": ("variação", "aumento", "redução"),
    "cenarios.delta_amostras": ("diferença de amostras", "efeito no consumo"),
    "cenarios.delta_faturamento": ("efeito no faturamento", "diferença de receita"),
    "acompanhamento_diario": ("acompanhamento do mês", "mês corrente", "realizado do mês", "leitura diária"),
    "acompanhamento_diario.realizado_mes": ("realizado no mês", "amostras do mês até hoje"),
    "acompanhamento_diario.pct_previsto": ("% do previsto", "quanto do previsto já chegou"),
    "acompanhamento_diario.pct_ritmo": ("ritmo do mês", "ritmo da previsão"),
    "acompanhamento_diario.projecao_mes": ("projeção do mês", "fechamento projetado do mês"),
    "acompanhamento_diario.situacao": ("situação do mês", "dentro da faixa"),
    "acompanhamento_diario.data_leitura": ("data da leitura", "última leitura", "atualizado em"),
    "vendas_mensal": ("faturamento realizado", "vendas realizadas", "faturamento por mês", "histórico de faturamento"),
    "vendas_mensal.faturamento": ("faturamento", "receita", "vendas em R$"),
    "vendas_mensal.analise": ("faturamento de análises", "receita de análises"),
    "vendas_mensal.kit": ("faturamento de kits", "receita de kits", "venda de frascos"),
    "vendas_parametros": ("R$ por amostra", "receita por amostra", "preço médio por amostra", "ticket por amostra"),
    "vendas_parametros.receita_por_amostra": ("valor por amostra", "faturamento por amostra"),
    "vendas_classes": ("classes de cliente", "recorrência da receita", "receita por classe"),
    "vendas_classes.classe": ("classe", "tipo de cliente", "recorrência"),
    "vendas_classes.pct_receita": ("fatia da receita", "% da receita"),
    "Medidas.Realizado no mês": ("amostras do mês", "quanto já chegou no mês"),
    "Medidas.% do previsto no mês": ("percentual do previsto", "quanto falta para o previsto"),
    "Medidas.Faturamento realizado": ("faturamento", "vendas", "receita realizada"),
    "Medidas.Faturamento previsto 3 meses": ("faturamento do trimestre", "vendas dos próximos 3 meses"),
    "Medidas.Faturamento previsto 12 meses": ("faturamento do ano", "vendas dos próximos 12 meses"),
    "Medidas.R$ por amostra (faturamento)": ("valor por amostra", "receita por amostra"),
    "dim_cliente": ("cliente", "clientes", "conta", "contas"),
    "dim_cliente.cliente_nome": ("nome do cliente", "razão social", "cliente"),
    "dim_segmento": ("segmento", "segmentos", "mercado", "setor"),
    "dim_periodo": ("calendário", "data", "mês", "ano"),
    "dim_entidade": ("entidade", "nível"),
    "Medidas.Consumo Real": ("consumo", "amostras", "volume de amostras"),
    "Medidas.Consumo previsto p50": ("previsão de consumo", "amostras previstas"),
    "Medidas.% Achieved": ("percentual atingido", "aproveitamento do potencial", "atingimento"),
    "Medidas.Alertas de queda": ("quantos alertas de queda", "número de quedas"),
    "Medidas.Clientes em queda": ("clientes caindo", "clientes com queda"),
    "Medidas.Faturamento p50": ("faturamento previsto", "receita prevista"),
    "Medidas.Previsão 3 meses (clientes)": ("previsão do trimestre", "amostras dos próximos 3 meses"),
    "Medidas.Clientes em risco alto": ("clientes em risco", "clientes com risco alto de churn"),
}

INSTRUCOES_IA = """Você responde sobre previsão de consumo de amostras (KPI 1) e de faturamento (KPI 2) da ALS.

Termos fixos:
- "Consumo" é o número de amostras de óleo enviadas pelo cliente ao laboratório.
- "Previsão" sem qualificador é o cenário central (p50). A faixa provável vai do p10 ao p90 (80% de chance).
- "Potencial" é quanto a frota ativa do cliente comportaria, pelo benchmark de clientes parecidos.
- "% Achieved" é o realizado dos últimos 12 meses dividido pelo potencial anual (pode passar de 100%).
- "Queda" é um mês mais de 20% abaixo da base; "sem envio" é um mês com até 1 amostra.
- "Cenário" (e se) vem da tabela cenarios: variação de frota ou de coletas de ±10% e ±20% sobre a previsão central,
  por segmento ou total, em 3, 6 ou 12 meses. Variação fora da grade: diga que só há essas e use a mais próxima.
- "Churn" no resumo do cliente é a probabilidade de o cliente parar de mandar amostra nos próximos 3 meses.

Como responder:
- Pergunta sobre um cliente: use a tabela resumo_cliente (uma linha por cliente, última data_corte) e cite a coluna
  explicacao e a acao_sugerida.
- Sempre filtre a data_corte mais recente, a menos que o usuário peça outra rodada.
- Nas tabelas forecast_consumo, pct_achieved e alertas há vários níveis empilhados (segmento, cliente, equipamento):
  filtre sempre um nível só e nunca some níveis diferentes.
- Quantis (p10, p90) não se somam entre clientes ou meses: para totais use o p50; para faixa, diga que é aproximada.
- Mostre todo número com uma comparação (ano anterior, potencial ou base) e diga o mês de referência.
- Valores em amostras são inteiros; percentuais com no máximo uma casa decimal; faturamento em R$.

O que não responder:
- Prazos do laboratório (TAT): fora do escopo do projeto.
- Dados individuais de pessoas; nunca exponha CNPJ completo.
- Previsão de clientes novos ou reativados (fora do escopo, D3).
- Se a coluna estiver vazia (por exemplo churn ou frascos ainda não calculados), diga que o modelo ainda não produziu
  esse número em vez de estimar.
"""

# Respostas verificadas: a pergunta, o que o agente deve usar e o filtro. O Caio cria cada uma no "Prep data for AI"
# a partir de um visual com esses campos (o serviço não importa arquivo).
RESPOSTAS_VERIFICADAS = (
    {"pergunta": "Quanto o cliente X vai mandar de amostras nos próximos 3 meses?",
     "tabela": "resumo_cliente", "campos": ["cliente_nome", "prev_3m_p10", "prev_3m_p50", "prev_3m_p90",
                                             "variacao_prev_3m", "explicacao"],
     "filtro": "data_corte mais recente; cliente_nome = X"},
    {"pergunta": "Quais clientes estão mais abaixo do potencial?",
     "tabela": "resumo_cliente", "campos": ["cliente_nome", "segmento", "pct_achieved", "potencial_12m",
                                             "realizado_12m"],
     "filtro": "data_corte mais recente; potencial_12m > 0; ordenar por pct_achieved crescente"},
    {"pergunta": "Quem caiu mais de 20% no último mês?",
     "tabela": "resumo_cliente", "campos": ["cliente_nome", "alerta_variacao_pct", "ultimo_mes", "acao_sugerida"],
     "filtro": "data_corte mais recente; alerta_tipo = queda; ordenar por alerta_variacao_pct decrescente"},
    {"pergunta": "Qual a previsão de consumo do segmento Y para os próximos meses?",
     "tabela": "forecast_consumo", "campos": ["periodo", "prev_p10", "prev_p50", "prev_p90"],
     "filtro": "data_corte mais recente; nivel = segmento; entidade_id = Y; periodo >= data_corte"},
    {"pergunta": "Qual o % Achieved por segmento?",
     "tabela": "pct_achieved", "campos": ["entidade_nome", "realizado_12m", "potencial_12m", "pct_achieved"],
     "filtro": "data_corte mais recente; nivel = segmento"},
    {"pergunta": "Quais clientes têm risco alto de parar de mandar amostra?",
     "tabela": "resumo_cliente", "campos": ["cliente_nome", "prob_churn_3m", "fatores_churn", "acao_sugerida"],
     "filtro": "data_corte mais recente; faixa_risco_churn = alto; ordenar por prob_churn_3m decrescente"},
    {"pergunta": "Quanto erra a previsão de consumo?",
     "tabela": "backtest_metricas", "campos": ["modelo", "nivel", "horizonte", "wape", "bias_pct", "cobertura"],
     "filtro": "kpi = consumo_real"},
    {"pergunta": "Quanto vamos faturar nos próximos meses?",
     "tabela": "forecast_vendas", "campos": ["periodo", "faturamento_p10", "faturamento_p50", "faturamento_p90"],
     "filtro": "data_corte mais recente; nivel = total"},
)

INSTRUCOES_CONSUMO = """Você responde sobre a previsão de consumo de amostras de óleo (KPI 1) da ALS.

Termos fixos:
- "Consumo" é o número de amostras de óleo enviadas pelo cliente ao laboratório.
- "Previsão" sem qualificador é o cenário central (p50). A faixa provável vai do p10 ao p90 (80% de chance).
- "Potencial" é quanto a frota ativa do cliente comportaria, pelo benchmark de clientes parecidos.
- "% Achieved" é o realizado dos últimos 12 meses dividido pelo potencial anual (pode passar de 100%).
- "Queda" é um mês mais de 20% abaixo da base; "sem envio" é um mês com até 1 amostra.
- "Mês corrente" (acompanhamento diário) compara o realizado do mês até a última leitura com a previsão do mês:
  "ritmo" 100% quer dizer exatamente no ritmo da previsão. A previsão é mensal; só o realizado muda a cada dia.
- "Churn" no resumo do cliente é a probabilidade de o cliente parar de mandar amostra nos próximos 3 meses.

Como responder:
- Pergunta sobre um cliente: use a tabela resumo_cliente (uma linha por cliente, última data_corte) e cite a coluna
  explicacao e a acao_sugerida.
- Sempre use a rodada mais recente (data_corte; data_leitura no acompanhamento diário), a menos que o usuário peça outra.
- Nas tabelas forecast_consumo, pct_achieved e alertas há vários níveis empilhados (segmento, cliente, equipamento):
  use sempre um nível só e nunca some níveis diferentes. As medidas já fazem isso.
- Quantis (p10, p90) não se somam entre clientes ou meses: para totais use o p50; para faixa, diga que é aproximada.
- Mostre todo número com uma comparação (ano anterior, potencial ou base) e diga o mês de referência.
- Valores em amostras são inteiros; percentuais com no máximo uma casa decimal.

O que não responder:
- Prazos do laboratório (TAT): fora do escopo do projeto.
- Faturamento: está no modelo de vendas (als_vendas), não aqui.
- Dados individuais de pessoas; nunca exponha CNPJ completo.
- Previsão de clientes novos ou reativados (fora do escopo, D3).
- Se a coluna estiver vazia (por exemplo churn ou frascos ainda não calculados), diga que o modelo ainda não produziu
  esse número em vez de estimar.
"""

INSTRUCOES_VENDAS = """Você responde sobre faturamento e vendas da ALS (KPI 2), derivados do consumo de amostras.

Termos fixos:
- "Faturamento" é o valor das notas de saída em R$, sem os CFOP excluídos da tabela-base.
- "Análise" e "kit" são as duas partes do faturamento por CFOP (kit = frascos e materiais de coleta).
- "R$ por amostra" é o faturamento dividido pelas amostras dos 12 meses antes do corte (razão das somas); a mediana
  entre clientes é menos sensível a cliente grande.
- "Previsão" sem qualificador é o cenário central (p50). A faixa vai do p10 ao p90.
- A previsão tem componentes: receita recorrente (base), não recorrente e perda por churn (valor positivo, subtraído).
  Clientes novos e reativados ficam fora do escopo (D3).
- "Classe" é a recorrência do cliente no Forecast 27: recorrente, não recorrente ativo, novo, reativado e churn.
- EBIT não tem fonte nesta fase: não responda EBIT.

Como responder:
- Sempre use a rodada mais recente (data_corte), a menos que o usuário peça outra.
- Em forecast_vendas há três níveis (total, segmento, cliente): use um só e nunca some níveis diferentes. As medidas
  já fazem isso: sem filtro de cliente ou segmento, o total.
- Quantis (p10, p90) não se somam entre meses ou clientes: para totais use o p50.
- Mostre todo número com uma comparação (mesmo mês do ano anterior ou realizado) e diga o mês de referência.
- Faturamento em R$ sem casas decimais; R$ por amostra com 2 casas; percentuais com no máximo uma casa decimal.
- A relação entre amostras e faturamento é uma aproximação: diga quando a resposta depender da defasagem
  amostra → faturamento.

O que não responder:
- Prazos do laboratório (TAT): fora do escopo do projeto.
- Consumo de amostras por cliente, equipamento ou potencial: está no modelo de consumo (als_consumo).
- Dados individuais de pessoas; nunca exponha CNPJ completo.
"""

RESPOSTAS_VENDAS = (
    {"pergunta": "Quanto vendemos nos últimos meses?",
     "tabela": "vendas_mensal", "campos": ["periodo", "faturamento", "analise", "kit", "outros"],
     "filtro": "data_corte mais recente; ordenar por periodo decrescente"},
    {"pergunta": "Quanto a ALS fatura por amostra?",
     "tabela": "vendas_parametros", "campos": ["alvo", "receita_por_amostra", "mediana_por_entidade", "amostras"],
     "filtro": "data_corte mais recente"},
    {"pergunta": "Quanto da receita vem de clientes recorrentes?",
     "tabela": "vendas_classes", "campos": ["classe", "clientes", "receita_12m", "pct_receita"],
     "filtro": "data_corte mais recente; ordenar por receita_12m decrescente"},
    {"pergunta": "Quanto erra a previsão de faturamento?",
     "tabela": "backtest_metricas", "campos": ["modelo", "nivel", "horizonte", "wape", "bias_pct", "cobertura"],
     "filtro": "kpi = faturamento"},
)


def instrucoes_ia(modelo: str) -> str:
    """Instruções de IA do semântico `consumo` ou `vendas` (o INSTRUCOES_IA completo segue no pacote do agente)."""
    return {"consumo": INSTRUCOES_CONSUMO, "vendas": INSTRUCOES_VENDAS}[modelo]


def respostas(modelo: str) -> tuple[dict, ...]:
    """Respostas verificadas do semântico: as de consumo sem a de vendas, e as de vendas com as novas."""
    antigas = [r for r in RESPOSTAS_VERIFICADAS if (r["tabela"] == "forecast_vendas") == (modelo == "vendas")]
    return tuple(antigas) + (RESPOSTAS_VENDAS if modelo == "vendas" else ())


# Colunas técnicas fora do esquema de IA (o agente não precisa delas e elas confundem a geração de consultas).
FORA_DO_ESQUEMA_IA = ("versao_modelo", "entidade_chave", "cliente_chave", "segmento_chave")


def _chave(alvo: str) -> str:
    return alvo.lower().replace(" ", "_").replace("%", "pct")


def linguistic_metadata(tabelas: dict[str, list[str]], medidas: list[str]) -> dict:
    """JSON do esquema linguístico (Q&A/Copilot) com os sinônimos; só objetos que existem no modelo."""
    ent: dict[str, dict] = {}
    for alvo, termos in SINONIMOS.items():
        tabela, _, prop = alvo.partition(".")
        if tabela == "Medidas":
            if prop not in medidas:
                continue
        elif tabela not in tabelas or (prop and prop not in tabelas[tabela]):
            continue
        binding = {"ConceptualEntity": tabela, **({"ConceptualProperty": prop} if prop else {})}
        ent[_chave(alvo)] = {"Definition": {"Binding": binding}, "State": "Authored",
                             "Terms": [{t: {"State": "Authored"}} for t in termos]}
    return {"Version": "1.0.0", "Language": "pt-BR", "DynamicImprovement": "HighConfidence", "Entities": ent}


def cultura(tabelas: dict[str, list[str]], medidas: list[str]) -> str:
    js = json.dumps(linguistic_metadata(tabelas, medidas), ensure_ascii=False, indent=2)
    corpo = "\n".join("\t\t\t" + linha for linha in js.splitlines())
    return f"cultureInfo pt-BR\n\n\tlinguisticMetadata =\n{corpo}\n\t\tcontentType: json\n"


def esquema_ia(tabelas: dict[str, list[str]], medidas: list[str]) -> dict:
    return {"tabelas": {t: [c for c in cols if c not in FORA_DO_ESQUEMA_IA] for t, cols in tabelas.items()},
            "medidas": [m for m in medidas], "fora": list(FORA_DO_ESQUEMA_IA)}
