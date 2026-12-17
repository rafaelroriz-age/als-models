# 43 · Reunião de validação (14/12) e follow-up (17/12): o que foi feito

> Escrito em qui 17/12/2026. Atas: `Validação - Forecast consumo de amostras e vendas.docx` (14/12: Luis, Diego, Icaro, Caio) e `Follow-up with Data Scientist (1).docx` (17/12: Caio). As atas ficam fora do repositório (repositório público).
>
> Saídas: `Files/als_oilmodel/saida/reuniao_validacao/` (cópia local em `data/saida/reuniao_validacao/`, fora do Git) e Gold `ds_forecast.als_fc_unidades`, `als_fc_maquinas_reativar`, `als_fc_plano_segmento`, `als_fc_kpis_resultado` (corte 2026-12-01). Tarefas T158–T164 do [BACKLOG](../BACKLOG.md), bloco P.
>
> Como rodou: tudo pelo Claude in Chrome, numa **célula temporária** no fim do `als_kpi_backtest` (D64), gerada por `python scripts/celula_temporaria.py notebooks/50_dev/als_61_reuniao_validacao.py --param ... --clipboard`. A célula foi apagada depois e o notebook voltou a 45 células. Os relatórios diários e mensais **não foram alterados** (recolagem depende de aprovação, §9).

## 1. O que a reunião pediu

| Pedido | Tarefa | Situação |
|---|---|---|
| Ver os clientes desaglutinados (unidade dentro do grupo) | T159 | Calculado e gravado na Gold; falta pôr no relatório |
| Por que erramos tanto | T160 | Diagnóstico pronto (§4) |
| Achar terceirização pelo plano de análise | T161 | Mapa pronto; cobre pouco (§5) |
| Dashboard de máquinas a reativar | T162 | Lista e resumo por cliente na Gold; falta a página |
| KPIs para validar o que entregamos | T163 | Linha de base de 01/12 gravada (§7) |
| Diego: quem está em "sem segmento" e o realizado de out/26 | T158 | Respondido (§2) |
| Mandar respostas pelo Teams | T164 | Bloqueado: falta permissão do administrador (§8) |

## 2. Realizado de out/26: 72.859 × 80.128 (T158)

A planilha do Bahia conta **amostras finalizadas em laboratório do Brasil**, pela data de finalização. Com essa regra o S360 bate com a planilha: erro mensal médio de 0,2% em 2025 e 1,2% em 2026; abr–nov/25 625.493 × 624.979 da planilha; out/26 80.447 × 80.128.

O relatório conta outra coisa: amostras **pela data de coleta**, só as ligadas a um equipamento cadastrado. Em out/26 isso dá 83.274 em todos os países e 73.717 só no Brasil. As outras datas, no Brasil: processo 82.148, entrada 81.666, coleta 75.849 (69.470 com compartimento).

O 72.859 do print não foi reproduzido. Deve ser uma leitura anterior, já que o mês ainda recebia amostras.

**Resposta ao Diego:** os dois números estão certos, mas medem coisas diferentes. Os 80 mil são o que o laboratório processou no Brasil. O relatório mede o que foi coletado no campo e tem equipamento cadastrado, porque é isso que a previsão usa.

## 3. Unidade dentro do cliente (T159)

Hoje o cliente do relatório é a raiz do CNPJ (`src/features/base.py`). O S360 tem uma linha por unidade (`cliente_id`), com nome próprio. `src/pipeline/unidades.py` monta uma linha por unidade com: amostras dos últimos 12 meses, variação contra os 12 anteriores, participação no cliente, previsão rateada pela participação (sem modelo novo), meses sem coleta e alerta.

Corte 01/12/2026:

- 2.577 clientes e 3.639 unidades. **296 clientes têm mais de uma unidade, somam 1.358 unidades e 54,8% das amostras.** O maior tem 37 unidades.
- 326 unidades pararam em clientes ativos (31.034 amostras nos 12 meses anteriores) e 1.263 caíram mais de 20%.
- Conferência: a soma das unidades bate com o cliente do resumo com diferença de 0,6% (5.836 amostras em 901 mil). A diferença vem dos dados que chegaram depois da rodada mensal.

No relatório, o rótulo é "Unidade", nunca "obra". Falta o filtro no relatório (§9).

## 4. Por que erramos tanto (T160)

O gráfico mostrado na reunião não mede erro da previsão: mede **potencial atingido** (realizado ÷ potencial). Quando ele está longe de 100%, quem está errado é o potencial, não a previsão. O erro da previsão (1 mês à frente, por segmento) fica entre 8% e 19% nos segmentos grandes. As exceções são Sugar cane (42%) e Lubricants (52%).

`src/serving/diagnostico_erro.py` separa três causas: potencial mal calibrado, previsão plana num segmento sazonal e problema de dado. O resultado completo fica em `data/saida/diagnostico_erro_segmento.csv`.

| Segmento | Potencial atingido | Erro da previsão: média plana → com índice do mês | Causa principal | Ação |
|---|---|---|---|---|
| Sugar cane | 64% | 42% → 25% | Safra (previsão plana) e frota cadastrada que não coleta | Ligar índice sazonal; máquinas a reativar |
| Construction | 87% | 12% → 12% | Dentro do esperado | — |
| Mobile | 93% | 8% → 14% | Dentro do esperado | — |
| sem_segmento | 49% | 8% → 9% | Segmento misto; 64% do volume fora do Brasil | Segmento pelo plano (T161) e cadastro (Diego) |
| Grains | 80% | 14% → 17% | Dentro do esperado | — |
| Lubricants | 204% | 52% → 56% | Distribuidor: coleta mais do que a frota cadastrada explica | Segmento pelo plano; acompanhar por cliente |
| Railway | 244% | 13% → 18% | Potencial subestimado (20 clientes; o maior faz 38%) | Revisar frota e frequência no potencial |
| Generators | 163% | 12% → 17% | Potencial subestimado | Revisar frota e frequência no potencial |
| Road | 123% | 14% → 15% | Potencial subestimado; 59% fora do Brasil | Revisar potencial |
| Power Plants | 46% | 25% → 14% | Sazonal; frota cadastrada que não coleta | Ligar índice sazonal; máquinas a reativar |

Teste de dez/25 a nov/26, sempre 1 mês à frente: a média plana erra 22,2% (média ponderada dos segmentos). Com índice do mês em todos os segmentos, 20,6%. **Com índice só em Sugar cane e Power Plants, 18,2%.** Nos outros segmentos o índice piora a previsão, porque a variação de um ano para outro é maior que a de um mês para outro.

Proposta (§9, decisão 2): ligar o índice sazonal só nesses dois segmentos na virada de 01/01.

## 5. Terceirização pelo plano de análise (T161)

O plano de análise diz para que a amostra serve (por exemplo, diesel marítimo). `src/pipeline/plano_segmento.py` mede, nos clientes com segmento confiável, para qual segmento vai cada plano. Depois aplica esse mapa às amostras de Lubricants e de "sem segmento" como `segmento_inferido`, sem mudar o segmento oficial.

Corte 01/12, 12 meses:

- Há 902 planos. Pureza: 93 alta (≥ 90% num segmento), 26 média, 43 baixa, 162 com pouca base (< 30 amostras) e 578 sem base. Os 578 aparecem só em Lubricants ou "sem segmento", ou não aparecem em nenhum segmento.
- Das 185.990 amostras de Lubricants e "sem segmento", **só 7,6% ganham segmento pelo plano** (Lubricants 6,7%, sem segmento 8,7%). Os principais são Sugar cane 3.818, Mobile 3.362, Generators 2.958 e Grains 2.772.
- **Conclusão:** quase todos os planos dos distribuidores são genéricos (motor, hidráulico) ou só deles. O plano de análise não basta para achar a terceirização. O caminho é o cadastro do cliente final no S360 (campo de cliente ou frota do distribuidor), que é pergunta para o Diego (13 §5).

## 6. Máquinas a reativar (T162)

Regra (parâmetros em `src/pipeline/reativar.py`): máquina ativa no cadastro, com até 2 amostras na vida, a primeira nos últimos 36 meses e sem coleta há mais que a janela da família (T154; 6 meses quando a família não tem janela).

**Cliente revenda:** cliente com 20 ou mais máquinas e pelo menos 60% delas nessa situação, ou com nome de revenda (tratores, máquinas, implementos etc.).

**Oportunidade:** 2 amostras por ano por máquina, estimativa conservadora de um compartimento a cada 6 meses. A frequência da família na Calculadora soma todos os compartimentos e daria 667 mil amostras por ano, valor que não é crível.

Corte 01/12:

- Das 632.494 máquinas com amostra, 134.339 têm vida curta. **95.709 estão a reativar, em 2.382 clientes, cerca de 191 mil amostras por ano.**
- 42.338 estão em 437 clientes revenda. Por segmento: sem segmento 28.743, Lubricants 18.920, Grains 6.862, Services and Consulting 6.713, Sugar cane 6.662, Construction 6.518.
- Os maiores clientes são distribuidores de lubrificante com mais de 5 mil máquinas cada. Neles, 67% a 91% das máquinas mandaram só 1 ou 2 amostras.
- Arquivos: `maquinas_reativar.parquet` (uma linha por máquina, com cliente, família, modelo, frota e última coleta) e `maquinas_reativar_por_cliente.parquet`.

A página do relatório (dashboard) fica para a recolagem (§9). O Icaro pediu a lista por dealer. A coluna `cliente_revenda` permite filtrar, mas o nome do dealer que vendeu a máquina não está no S360.

## 7. KPIs de resultado (T163)

Uma linha por indicador e por corte na Gold `als_fc_kpis_resultado`. A linha de base é **01/12/2026, o "antes"**.

| Indicador | Como se calcula | 01/12/2026 | Meta |
|---|---|---|---|
| Acerto da previsão | 1 − erro (realizado × previsto, 1 mês à frente, soma dos segmentos) | 76,3% | — |
| Segmentos com erro até 20% | Segmentos com 1.000 amostras ou mais | 58,3% | — |
| Potencial atingido | Realizado 12 meses ÷ potencial 12 meses | 82,1% | — |
| Aderência de ativos | Compartimentos coletados ÷ compartimentos de máquinas ativas (sem as nunca coletadas) | 50,3% | 85% |
| Máquinas paradas ou com compartimento cortado | Perda progressiva (D64) | 185.521 | cair |
| Clientes parados | Perda progressiva | 1.382 | cair |
| Máquinas a reativar | §6 | 95.709 | cair |
| Amostras por ano em máquinas a reativar | §6 | 191.418 | — |
| Unidades paradas em clientes ativos | §3 | 326 | cair |
| Máquinas reativadas desde o corte anterior | Lista anterior × coleta nova | sem dado (1º corte) | subir |

"Perda evitada" e "recuperação" saem da comparação entre cortes: máquinas reativadas e queda de clientes parados. O 1º número aparece no corte de 01/01/2027.

## 8. Envio pelo Teams (T164)

O conector Microsoft 365 desta conta **lê** conversas do Teams, e-mail e transcrições de reunião. Ele **não envia** mensagens: falta a permissão `ChatMessage.Send`. Um teste de envio para o próprio chat do usuário foi recusado (FORBIDDEN). Para liberar, o administrador do Microsoft 365 da ALS precisa dar o consentimento ao aplicativo do conector.

Até lá, o agente deixa o texto pronto e o Rafael envia. Detalhes no [39](39_comandos_e_mapa_da_documentacao.md).

## 9. Decisões do Rafael (17/12)

1. **Recolar os relatórios:** feito em 17/12 (§10).
2. **Índice sazonal só em Sugar cane e Power Plants:** ligado no `als_kpi_mensal` (parâmetro `segmentos_sazonais`, padrão "Sugar cane,Power Plants"). Vale a partir da próxima rodada mensal (01/01/2027); a previsão de dezembro não foi refeita. Erro ponderado de 22,2% para 18,2% no teste.
3. **Regra de máquinas a reativar** (até 2 amostras, 36 meses, janela da família, 2 amostras por ano): **em produção antes da validação**, por pedido do Rafael. A validação com Icaro e Diego continua pendente; se a regra mudar, basta trocar `reativar_max_amostras` (ou a regra no código) e a próxima rodada regrava a Gold.
4. **Terceirização:** perguntar ao Diego se o S360 guarda o cliente final das amostras dos distribuidores (o plano de análise cobre só 7,6%). Pendente.
5. **Consentimento do administrador** para o conector enviar mensagens no Teams: com o Rafael (pedido ao TI). Pendente.

## 10. O que foi para produção (T165, 17/12)

| Notebook | Antes → depois | O que mudou |
|---|---|---|
| `als_kpi_mensal` | 73 → 84 células | Etapa 2b (`als_61`, células R1–R7) depois da etapa 2: grava todo mês `saida/reuniao_validacao/*` e as tabelas `als_fc_unidades`, `als_fc_maquinas_reativar`, `als_fc_plano_segmento`, `als_fc_kpis_resultado`. Índice sazonal seletivo no `als_50`. Relatório técnico com a seção "Resultado, máquinas a reativar e unidades". Novos parâmetros: `segmentos_sazonais`, `reativar_max_amostras` |
| `als_kpi_diario` | 56 → 57 células | Executivo regerado da Gold com o filtro "Unidade (cliente do S360)", o bloco "Resultado: indicadores para acompanhar", a seção "Unidades do cliente" e a seção "Máquinas a reativar" |

Conferência (17/12, 16:00): o `als_kpi_diario` recolado rodou inteiro na mão ("Executar tudo") e terminou com "CHECAGEM OK: 4 relatórios regravados, executivo = técnico e totais iguais aos da Gold; Gold completa e medidas conferidas". O `consumo_executivo.html` publicado (16:11, 4,28 MB, antes 4,13 MB) já tem os filtros País, Laboratório, Segmento, Classe, Porte, Alerta, Prioridade, Ação sugerida, Cliente e **Unidade (cliente do S360)**, o bloco de indicadores (aderência 50,3% contra meta de 85%; 191 mil amostras/ano em máquinas a reativar), 4.094 unidades e a lista de máquinas a reativar. O mensal não foi rodado de novo, para não refazer a previsão de dezembro no meio do mês.

Como foi feito: colagem célula a célula pelo Claude in Chrome, de baixo para cima, conferindo o número de linhas de cada célula. O executivo novo já sai na próxima execução do diário, porque a Gold de 01/12 já tem as quatro tabelas (D67). O técnico só ganha a seção nova na rodada mensal de 01/01. Os KPIs de 01/01 serão o primeiro "depois" contra a linha de base de 01/12.

Cuidado na colagem: a área de transferência é compartilhada com o computador do usuário. Uma vez ela foi trocada no meio da colagem e o texto errado entrou numa célula; a célula foi refeita na hora. Por isso cada célula colada é conferida pelo número de linhas.
