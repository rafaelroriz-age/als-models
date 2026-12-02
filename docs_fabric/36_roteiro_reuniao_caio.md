# Roteiro da reunião com o Caio: problemas da rodada de 01/12 (02/12/2026)

Para usar ao vivo. Números da rodada de 01/12 às 19:49 (`data/resultados/resultados_0112_1949`), conferidos na auditoria de 02/12 ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3). O que depende da rodada nova está marcado como **a confirmar**, com a tarefa que fecha. Preparação completa: [35](35_preparacao_reuniao_entrega.md).

**Termos usados:** *faixa de 10% a 90%* (p10–p90) = intervalo em que a previsão diz que o valor real cai 8 em cada 10 vezes; *teste com o passado* (backtest) = prever meses já fechados e comparar com o real; *% do potencial atingido* (% Achieved) = amostras realizadas ÷ potencial anual.

## Objetivo

Sair com as cinco decisões do fim deste roteiro e uma data para a rodada nova no Fabric.

## Situação

1. A rodada de 01/12 rodou com os cortes certos, mas a auditoria achou previsões infladas e números diferentes entre os relatórios técnico e executivo.
2. Três correções estão prontas (T126, T130, T131); cinco estão em andamento ou na fila (T127, T128, T129, T137 em andamento; T132, T135, T136 na fila).
3. Nada disso aparece no Fabric até uma rodada nova, com o mesmo corte, nos três notebooks.

## Problemas, por ordem de impacto no que o Caio vê

| # | Problema e número | Já corrigido | Falta |
|---|---|---|---|
| 1 | **Previsão de consumo sem efeito das estações.** Dez–fev somou 169,2 / 183,7 / 186,2 mil amostras nos últimos 3 anos; a previsão é de 234,9 mil (mínimo da faixa: 185,0 mil). Repetir o ano anterior com queda de 6% dá ~175 mil, abaixo do mínimo da faixa. | — | T127 em andamento. Novo número **a confirmar** (T127). |
| 2 | **Novembro incompleto entrava no modelo sem limite.** Nov/26 entrava com ~102 mil, acima do teto de 81,6 mil, que valia só para o texto. Inflava a média do total em +3,9%. | T126: teto também na entrada do modelo. | Ver o efeito na rodada nova. |
| 3 | **Técnico e executivo mostram números diferentes.** Previsão de 3 meses: +3,9% no técnico, +26,1% no executivo. Realizado de 12 meses: 903,9 mil contra 889,5 mil. Faixa "8 em cada 10" sem base. % do potencial atingido: 82% com novembro incompleto; 83,6% com os 12 meses fechados. | — | T128 em andamento: uma só janela de 12 meses e a mesma comparação nos dois. Números finais **a confirmar** (T128). |
| 4 | **Clientes de fora do Brasil aparecem só pelo código `s360:`.** 1.036 clientes, 999 de Chile, México, Tchéquia e Turquia. O nome vem só do Zoho (sistema de vendas). O S360 (sistema do laboratório) tem `nome` e `razao_social`, mas o processo não lê. **Não sabemos se o nome está preenchido para esses países.** | — | T137 em andamento. Consulta de medição pronta ([15](15_pauta_decisoes_time.md) §9). **Precisa do Caio** (decisões 1 e 2). |
| 5 | **Card de vendas em 12 meses mostra −6,9%.** A queda vem da regra que deixa clientes novos e reativados fora da previsão (D3), não da tendência. | — | T129 em andamento. |
| 6 | **Vendas, outros pontos.** Realizado aparece como R$ 0 antes do início do Protheus (ERP de faturamento, ago/24). Filtros perdem 14% da previsão (sem país e sem laboratório). Perda de clientes: R$ 183 mil contra R$ 222 mil por mês, sem explicação. Frase do primeiro semestre sai com "—". | — | T129 em andamento. |
| 7 | **Ações sugeridas erradas.** "2.580 com ação" incluía inativos e parados (~1.250 de ação real). Raízen (−44% em 12 meses) aparecia como "Manter, risco 1%". Cosan, zerada desde jul/26, aparecia como "Não recorrente ativo". | T130: 1.274 com ação; nova ação para queda em 12 meses (Raízen); nova classe "zerado" (Cosan). | Aparece na rodada nova. |
| 8 | **Faixas de previsão sem sentido depois de 6 meses** e faixa do cliente estreita demais: no teste com o passado, o valor real caiu na faixa em 53–55% das vezes, contra 80% esperados. | — | T132 na fila (depende de T127 e T128). |
| 9 | **Modelos rejeitados sem explicação no segmento.** O LightGBM (modelo de árvores) erra menos que a média de 12 meses em todos os prazos; foi rejeitado por erro sistemático para um lado, e o relatório não diz isso. | — | T135 na fila. |
| 10 | **Versão das tabelas misturada.** O teste com o passado de 01/11 estava dentro da rodada de 01/12; faltava `data_corte` em alertas e outras tabelas. | T131: manifesto da rodada, mesmo corte em todas as tabelas. | Rodar o teste com o passado no corte novo. |
| 11 | **Linguagem difícil** nos executivos (estrangeirismos e siglas). | — | T136 na fila (depende de T128, T129, T132, T133). |

## Decisões que precisamos do Caio

1. Os clientes de Chile, México, Tchéquia e Turquia têm nome no S360 (`nome` ou `razao_social`)? Se sim, podemos mostrar esse nome quando não houver conta no Zoho? Se não, de qual sistema vem o nome deles?
2. Existe outro cadastro (outro Zoho, outro ERP) para esses países? Qual tabela e qual chave ligam ao S360?
3. Meta de erro por KPI e prazo da previsão ([15](15_pauta_decisoes_time.md) §1): sem meta, não há critério para escolher o modelo.
4. Destino da publicação: produção ou desenvolvimento ([15](15_pauta_decisoes_time.md) §7).
5. Quem roda a rodada nova no Fabric (teste com o passado → mensal → diário, com o mesmo corte) e em que data.

## O que fica para depois

- T133 (consumo: "não capturado" com duas definições, potencial por filtro, alertas cortados em 10) e T134 (referências externas: Protheus/financeiro, Forecast 27, Zoho, S360).
- Itens abertos de [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §5 que não bloqueiam a entrega: cadência semanal, hierarquia matriz/filial, janela de capacidade, upload em `Files/` (T62).

Índice: [LEIA-ME](LEIA-ME.md).
