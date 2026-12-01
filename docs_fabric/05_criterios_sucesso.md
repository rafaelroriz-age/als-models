# Critérios de Sucesso e Avaliação

## Contexto

Hoje **não há medição de assertividade** do forecast. O sucesso passa a ser medido retroativamente, com uma linha de base desde o início.

## Métodos de avaliação

1. **Snapshot mensal** — congelar o forecast previsto a cada mês e comparar com o faturamento/consumo realizado.
2. **Reconstrução retroativa** — aplicar a regra atual "como se fosse" cada mês passado sobre o histórico do Fabric e comparar com o realizado (gera linha de base imediata).
3. **Validação de dados:** gates G0–G5 (pandas + pytest) nos notebooks `als_*` e nos testes locais, como parte da metodologia. Cobrem a acurácia do modelo e também a sanidade dos dados. Great Expectations saiu do plano (D25).

## Métricas

| KPI | Métrica |
|-----|---------|
| Consumo de amostras | MAPE / MAE por mês, por segmento e por cliente |
| Vendas: faturamento | MAPE / MAE por mês, por segmento e por cliente |
| Vendas: EBIT (target separado) | MAPE / MAE por mês e por segmento |
| Convergência | Acompanhar o erro ao longo do mês (a planilha atual converge perto do dia 20) |

## Formato do snapshot e da reconstrução (implementado em `src/backtest/snapshot.py`, T12)

**Snapshot** = uma linha por (corte, modelo, id, período previsto), gravado em `<raiz>/corte=YYYY-MM-DD/snapshot.csv` (`gravar_snapshot` / `ler_snapshots`; raiz em `data/` ou `Files/als_oilmodel/`, nunca sobre tabelas existentes do Fabric). Uma data de corte por arquivo; regravar a mesma data substitui só aquele arquivo.

| Coluna | Significado |
|---|---|
| `corte` | data em que o forecast foi congelado |
| `versao_modelo` | rótulo/versão do modelo (commit do git; MLflow fora do plano, D25) |
| `versao_dados` | hash de 12 caracteres da série de treino (`versao_dados()`), independente da ordem das linhas |
| `modelo`, `id` | modelo candidato e entidade prevista (cliente/equipamento/compartimento) |
| `periodo`, `horizonte` | mês previsto (1º dia) e meses entre o mês do corte e o previsto (0 = mês corrente) |
| `yhat` (+ `yhat_lo`, `yhat_hi`, `segmento` se existirem) | previsão, intervalo e segmento |

**Reconstrução retroativa** (`reconstruir`): para cada data de corte passada o modelo é reexecutado só com linhas `disponivel_em ≤ corte` (sem a coluna, o mês fica disponível no último dia dele), sem ver o futuro; produz snapshots no mesmo formato, com a linha de base imediata.

**Erro** (`erro_por`): MAPE (ignora y=0), WAPE, MAE, viés e sMAPE por qualquer combinação de `periodo`, `segmento`, `id`, opcionalmente fixando o `horizonte`. **Convergência** (`convergencia`): erro de cada mês-alvo em função de `dias_para_fim` (fim do mês-alvo − corte); cortes depois do fim do mês são descartados. Requer vários cortes dentro do mês (ex.: dias 5, 10, 20, 31) para ver a curva (a planilha atual converge perto do dia 20).

Status: validado só com dados sintéticos (`tests/test_snapshot.py`); sem números reais até a T14/T15.

## Medição real (17/11/2026, Rodada 2)

WAPE médio h1–h6 no backtest do Fabric: segmento (Theta) 14,4%, h1 9,9% → h6 18,4%; cliente (MM3) 46,7%. Por segmento (Theta): Sugar cane 8%, Mobile 8%, Grains 9%, Construction 14%. Cobertura p10–p90 calibrada: segmento 80%, cliente 93%. Erro **por mês** ainda não lido (export errado). Detalhe em [23](23_resultados_rodada_2.md).

## Critérios complementares

- **Convergência temporal**: o forecast semanal deve convergir para o realizado à medida que o período avança.
- **Correlação consumo→venda**: quantificar corretamente a relação entre amostras processadas e faturamento (a "projeção por amostra" da planilha).
- **Sinais de ação**: detectar queda >20% nas amostras e "compartimento churn" (a avaliação de valor comercial, além da acurácia pura).
- **Calibração de incerteza** (se intervalo for entregue): a faixa reportada deve conter o realizado na proporção declarada. Medida (T66): cobertura calibrada do **modelo adotado** por nível × horizonte, só com previsão > 0 (previsão 0 dá faixa [0, 0] e acerta y = 0 por construção); alvo 0,80 ± 0,10 (G5, aviso). Cliente calibrado por faixa de volume; total calibrado no próprio total com os horizontes juntos. Backtest local: cliente 80,0–80,3%, segmento 78,6–79,7%, total 77,8% ([23](23_resultados_rodada_2.md) §8).

- **Leitura honesta do KPI 2 no relatório (T120, 01/12/2026, `src/serving/relatorio_vendas.py`):** (1) o cartão "Mês corrente" só compara o faturado com o p50 quando a previsão é do mesmo mês da leitura; leitura de 30/11 com previsão começando em dez/26 mostra "nov/26 sem previsão nesta rodada; a previsão começa em dez/26" (antes: 110% contra o p50 de dezembro). (2) O filtro por país/laboratório rateia o churn do total pela base (recorrente + não recorrente) de cada cliente e reescala p10/p50/p90 dos clientes para que a soma bata com o total (`_ratear_churn`): com tudo marcado o executivo mostra o mesmo total que sem filtro (antes R$ 6,46 mi → 6,65 mi). (3) `aviso_sazonal`: nos 3 primeiros meses previstos, se o mesmo mês do ano anterior desviou ≥ 15% da média dos últimos 12 meses, o executivo ("Como ler") e o técnico ("Limitações") dizem que a previsão é plana e o realizado tende a ficar abaixo/acima do p50 (dez/25 R$ 4,93 mi × média ~R$ 6,9 mi × p50 dez/26 R$ 6,46 mi). Complementa o aviso de escopo da D44. Testes em `tests/test_relatorio_vendas.py`.

- **Sazonalidade e "recorrente" nos dois KPIs (T125, 01/12/2026):** helper comum `src/serving/avisos.py` (`meses_fora_do_padrao`, `LIMIAR_SAZONAL = 0,15`, 3 primeiros meses previstos). Para cada mês previsto, o mesmo mês do ano anterior contra a média dos 12 meses **maduros** (D43: no consumo, `relatorio._maduros` com a curva de completude; no vendas, meses antes do corte); entra no aviso se o desvio for ≥ 15% e a previsão não repetir esse desvio (|desvio do ano anterior − desvio da previsão contra a média dela| ≥ 15%; previsão sazonal que já reproduz o vale não gera aviso). Tudo calculado da série da rodada. Consumo técnico: item "**Sazonalidade:**" em Cuidados de leitura (`relatorio_texto.aviso_sazonal`, fato `sazonal`); consumo executivo: aviso no topo da Visão geral (`relatorio_executivo.aviso_sazonal`, total sem filtro; lê `completude.parquet` da pasta da saída, a curva vale na data da leitura diária ou no corte); vendas (`relatorio_vendas.aviso_sazonal`) passou a usar o mesmo helper. Na rodada de 01/12 o consumo previa 78,1 mil/mês contra 55–64 mil em dez–fev dos últimos 3 anos. "Recorrente" com universo explícito: consumo = classe do S360 (amostras; frase em Cuidados de leitura com o nº de recorrentes de `resumo_cliente`, 720 em 01/12; filtro "Classe do cliente (S360)" e coluna "Classe (S360)" no executivo); vendas = classe do Forecast 27 (faturamento do Protheus; seção "Classes de cliente (Forecast 27)" com a frase e o nº de recorrentes de `vendas_classes`, 222 em 01/12; legenda "recorrente (Forecast 27)" no executivo). Mesma regra (≥ 6 de 12 meses e último nos 90 dias), bases diferentes: os números não se comparam. Testes em `tests/test_t125_sazonal_recorrente.py`.

- **G6 · acerto do Data Agent (T75, 24/11/2026):** perguntas-ouro de negócio (até 30: KPI 1 por cliente, segmento e total; potencial; alertas; churn; frascos; KPI 2; backtest; cenários quando houver) com a resposta esperada calculada da rodada mais recente das tabelas Gold `als_fc_*` (`src/gates/agente.py`). Acerto: número dentro de 2% (mínimo 0,5) do esperado, fração dentro de 1 p.p., lista com ≥ 60% dos nomes esperados, texto com o termo esperado; lê formatos pt-BR e en, "%" e "mil". **Meta: ≥ 80% de acertos** no geral (o acerto por tema é informativo). Tema sem dado (ex.: frascos antes da T77) entra como pergunta de texto que exige o agente dizer que o número ainda não existe. Notebook `als_kpi_avaliacao_agente` (`notebooks/50_dev/als_57_avaliacao_agente.py`, SDK `fabric-data-agent-sdk`, a confirmar na 1ª execução) grava o placar em `Files/als_oilmodel/saida/g6/`. Testes: `tests/test_gate_agente.py`.

## Critério de sucesso do entregável

- Modelo **consumível pelo ambiente**: saídas no contrato G4, lidas pelo semântico em Import e pelo relatório do notebook (D13, D24). O notebook é o meio de execução, não o produto.
- Roda na capacidade F8 sem degradar o agente: tempo por rodada medido (T33) e CU informado pelo Caio.
- **Operável sem nós:** uma virada de mês rodada pelo roteiro (T61) sem mudar código, conferida na tela (G4 aprovado, cobertura p10–p90 entre 0,75 e 0,85, erro dos snapshots anteriores).
- Transparência de metodologia/ferramentas e justificativa das escolhas.
