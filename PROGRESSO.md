# Progresso — ALS OilModel

> Gerado por `python scripts/run_backlog.py status` a partir do [BACKLOG.md](BACKLOG.md). Não edite à mão.

Atualizado em 12/11/2026 14:32 · **40/62 concluídas** · 0 em andamento · 20 a fazer · 2 bloqueadas

## Próximo lote (pode rodar em paralelo)

- **T33** [humano, media → sonnet] Validar as pré-consultas e medir tempo e CU
- **T35** [humano, media → sonnet] Publicar o modelo semântico e medir
- **T41** [humano, media → sonnet] Rodar o backtest do KPI 1 no Fabric (`als_kpi_backtest`)
- **T48** [offline, media → sonnet] Investigar o `sem_segmento` na base local (funil de causas)
- **T52** [humano, media → sonnet] Mapear os laboratórios e os países
- **T57** [offline, baixa → haiku] Guia didático para o time e caixa "Como ler" no relatório
- **T58** [offline, alta → opus] Notebook `als_kpi_vendas`: receita por componente, consumo → receita e cross-check do Zoho

## Sessões em background agora

- backlog-T55: ?
- backlog-T59: ?
- backlog-T62: ?
- backlog-T68: ?
- backlog-T72: ?

## Bloco A — Acesso e Fase 0 (dados reais) (6/6)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T01** Diagnosticar a conectividade com o SQL endpoint | @engenheiro-software | offline | baixa | — |
| ✅ | **T02** Rodar o perfil de qualidade das tabelas-chave | @analista-dados | fabric | media | T01 |
| ✅ | **T03** Validar as chaves entre fontes | @analista-dados | fabric | media | T02 |
| ✅ | **T04** Preencher a matriz de cobertura dos insumos | @analista-dados | fabric | media | T02, T03 |
| ✅ | **T05** Descobrir a origem do Annual Sample Potential e o status ativo do equipamento | @especialista-dados | fabric | alta | T02 |
| ✅ | **T25** Executor de notebooks no Fabric via API (sem depender da porta 1433) | @engenheiro-software | fabric | alta | — |

## Bloco B — Código que não depende de dados reais (8/8)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T06** Testes e contrato de dados dos gates G0/G1 | @engenheiro-software | offline | media | — |
| ✅ | **T07** Features de série temporal por entidade e mês | @especialista-dados | offline | media | — |
| ✅ | **T08** Alertas de queda >20% e compartimento churn | @especialista-dados | offline | baixa | — |
| ✅ | **T09** Classificação de clientes (Fase 1b) sobre o Customer Status | @cientista-dados | offline | media | — |
| ✅ | **T10** Modelos estatísticos plugáveis no harness | @cientista-dados | offline | media | — |
| ✅ | **T11** Modelo ML global com quantis | @cientista-dados | offline | alta | T07 |
| ✅ | **T12** Snapshot mensal e reconstrução retroativa | @engenheiro-software | offline | media | — |
| ✅ | **T13** Reconciliação hierárquica Cliente → Equipamento → Compartimento | @cientista-dados | offline | alta | — |

## Bloco C — Modelagem com dados reais (6/6)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T14** Tabela-base por entidade e mês | @engenheiro-software | fabric | alta | T03, T07 |
| ✅ | **T15** Backtest do KPI 1 com os candidatos em dados reais | @cientista-dados | fabric | alta | T10, T11, T14 |
| ✅ | **T16** KPI 1 Potencial: benchmark por similares e % Achieved | @cientista-dados | fabric | alta | T05, T14 |
| ✅ | **T17** KPI 2: correlação consumo → venda e composição da receita | @cientista-dados | fabric | alta | T14 |
| ✅ | **T18** KPI 2: cross-check com Zoho sem dupla contagem | @especialista-dados | fabric | media | T17 |
| ✅ | **T19** Documento de decisão de modelos | @cientista-dados | offline | media | T15, T17 |

## Bloco D — Entrega (3/3)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T20** Protótipo H1: dashboard HTML + SQL | @engenheiro-ia | offline | media | T15 |
| ✅ | **T21** Comparativo das opções de entrega | @gestor-projetos | offline | baixa | T20 |
| ✅ | **T22** FinOps: custo em CU por experimento | @engenheiro-software | fabric | media | T15 |

## Bloco E — Decisões e comunicação (2/2)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T23** Pauta de decisões para o time | @gestor-projetos | humano | baixa | — |
| ✅ | **T24** Regerar a apresentação executiva com o escopo atual | @organizador | offline | baixa | T23 |

## Bloco F — Desenvolvimento no Fabric via notebooks (Fase 5b) (11/15)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ⛔ | **T26** Pergunta residual ao Caio: tabelas `als_dev_*` para DirectLake | @gestor-projetos | humano | baixa | — |
| ✅ | **T27** Guard para o fluxo de tabelas temporárias e pré-consultas | @engenheiro-software | offline | media | — |
| ✅ | **T28** Contrato das saídas (pré-consultas e arquivos em `saida/`) | @especialista-dados | offline | media | — |
| ✅ | **T29** Gerar as saídas reais de forecast, potencial e alertas | @cientista-dados | offline | alta | T28 |
| ✅ | **T30** Notebooks de desenvolvimento com lakehouse parametrizado | @engenheiro-software | offline | alta | T27, T28 |
| ⛔ | **T31** Publicar e rodar os notebooks de dev no Fabric | @engenheiro-software | fabric | media | T29, T30 |
| ✅ | **T32** Dashboard com dados reais e SQL como pré-consultas | @engenheiro-ia | offline | media | T28, T29 |
| ⬜ | **T33** Validar as pré-consultas e medir tempo e CU | @engenheiro-software | humano | media | T32, T40 |
| ✅ | **T34** Definição do modelo semântico | @engenheiro-ia | offline | alta | T28 |
| ⬜ | **T35** Publicar o modelo semântico e medir | @engenheiro-ia | humano | media | T34, T40 |
| ✅ | **T36** Fechamento da fase de desenvolvimento | @gestor-projetos | offline | baixa | T33, T35 |
| ✅ | **T37** Pacote de colagem, diagnóstico e conferência local | @engenheiro-software | offline | media | T30 |
| ✅ | **T38** Extensão VS Code, diagnóstico de acesso e cenário A/B/C | @engenheiro-software | humano | baixa | — |
| ✅ | **T39** Pedido ao Caio: notebooks, permissões, semântico, CU e `als_dev_*` | @gestor-projetos | humano | baixa | — |
| ✅ | **T40** Executar por colagem: diagnóstico, pipeline, download e conferência | @engenheiro-software | humano | media | T37, T38, T39 |

## Bloco G — Resultados mais próximos dos objetivos (KPI 1 primeiro, tudo no Fabric) (4/7)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ⬜ | **T41** Rodar o backtest do KPI 1 no Fabric (`als_kpi_backtest`) | @cientista-dados | humano | media | T40 |
| ✅ | **T42** Defasagem de lançamento e calibração da faixa p10–p90 | @cientista-dados | offline | media | — |
| ✅ | **T43** Pipeline mensal com o modelo vencedor e nível equipamento enxuto | @engenheiro-software | offline | media | T42 |
| ✅ | **T44** Snapshot mensal e erro das previsões anteriores | @cientista-dados | offline | baixa | — |
| ✅ | **T45** Alertas: queda × sem envio, base mínima e taxa de falso positivo | @especialista-dados | offline | baixa | — |
| ⬜ | **T46** Potencial com família de equipamento e critério validado com o negócio | @especialista-dados | humano | media | T47 |
| ⬜ | **T47** Rodar o pipeline mensal com o modelo escolhido e conferir as metas | @engenheiro-software | humano | baixa | T41 |

## Bloco H — Checklist do Caio, laboratórios fora do Brasil e `sem_segmento` (0/10)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ⬜ | **T48** Investigar o `sem_segmento` na base local (funil de causas) | @especialista-dados | offline | media | — |
| ⬜ | **T49** Diagnóstico de segmento no Fabric (campos candidatos e cruzamento com laboratório) | @analista-dados | humano | media | T48 |
| ⬜ | **T50** Segmento final com origem (`segmento_origem`) e efeito medido | @especialista-dados | offline | alta | T48, T49 |
| ⬜ | **T51** Lista dos maiores clientes sem segmento e pauta com o negócio | @gestor-projetos | humano | baixa | T48 |
| ⬜ | **T52** Mapear os laboratórios e os países | @analista-dados | humano | media | T40 |
| ⬜ | **T53** Campos de laboratório e país nas saídas, no relatório e no semântico | @engenheiro-software | offline | alta | T52 |
| ⬜ | **T54** Previsão por laboratório e comparação Brasil × exterior | @cientista-dados | humano | media | T53, T41 |
| ⬜ | **T55** Fechar o checklist com o Caio (notebooks, 2 semânticos, ordem de compra, tabelas, labs) | @gestor-projetos | humano | baixa | — |
| ⬜ | **T56** Persistência opcional das tabelas no lakehouse (desligada até o Caio confirmar) | @engenheiro-software | offline | media | T55 |
| ⬜ | **T57** Guia didático para o time e caixa "Como ler" no relatório | @organizador | offline | baixa | — |

## Bloco I — KPI 2 e operação no plano reformulado (0/5)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ⬜ | **T58** Notebook `als_kpi_vendas`: receita por componente, consumo → receita e cross-check do Zoho | @especialista-dados | offline | alta | — |
| ⬜ | **T59** Rodar o `als_kpi_vendas` no Fabric e fechar H1 e H2 | @cientista-dados | humano | media | T58 |
| ⬜ | **T60** Forecast de faturamento mensal por componente (`forecast_vendas`) | @cientista-dados | offline | alta | T59 |
| ⬜ | **T61** Rotina mensal de operação e agendamento com o Caio | @gestor-projetos | humano | baixa | T47 |
| ⬜ | **T62** Reduzir a colagem: código como arquivo em `Files/` (opcional) | @engenheiro-software | offline | media | T55 |
