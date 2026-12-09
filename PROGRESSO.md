# Progresso — ALS OilModel

> Gerado por `python scripts/run_backlog.py status` a partir do [BACKLOG.md](BACKLOG.md). Não edite à mão.

Atualizado em 09/12/2026 10:05 · **136/155 concluídas** · 5 em andamento · 7 a fazer · 7 bloqueadas

## Próximo lote (pode rodar em paralelo)

- **T151** [offline, média → sonnet] Consumo: churn por segmento nos relatórios técnico e executivo

## Sessões em background agora

- backlog-T55: ?
- backlog-T59: ?
- backlog-T62: ?
- backlog-T68: ?
- backlog-T72: ?
- backlog-T78: ?
- backlog-T64: ?
- backlog-T138: ?
- backlog-T55: ?
- backlog-T134: ?
- backlog-T83: ?
- backlog-T132: ?
- backlog-T133: ?
- backlog-T140: ?
- backlog-T142: ?
- backlog-T145: ?
- backlog-T136: ?
- backlog-GT183: ?
- backlog-GT184: ?
- backlog-T49: ?
- backlog-T50: busy
- backlog-T157: idle
- backlog-T155: idle
- backlog-T62: idle
- backlog-T143: idle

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

## Bloco F — Desenvolvimento no Fabric via notebooks (Fase 5b) (13/15)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T26** Pergunta residual ao Caio: tabelas `als_dev_*` para DirectLake | @gestor-projetos | humano | baixa | — |
| ✅ | **T27** Guard para o fluxo de tabelas temporárias e pré-consultas | @engenheiro-software | offline | media | — |
| ✅ | **T28** Contrato das saídas (pré-consultas e arquivos em `saida/`) | @especialista-dados | offline | media | — |
| ✅ | **T29** Gerar as saídas reais de forecast, potencial e alertas | @cientista-dados | offline | alta | T28 |
| ✅ | **T30** Notebooks de desenvolvimento com lakehouse parametrizado | @engenheiro-software | offline | alta | T27, T28 |
| ⛔ | **T31** Publicar e rodar os notebooks de dev no Fabric | @engenheiro-software | fabric | media | T29, T30 |
| ✅ | **T32** Dashboard com dados reais e SQL como pré-consultas | @engenheiro-ia | offline | media | T28, T29 |
| ✅ | **T33** Validar as pré-consultas e medir tempo e CU | @engenheiro-software | humano | media | T32, T40 |
| ✅ | **T34** Definição do modelo semântico | @engenheiro-ia | offline | alta | T28 |
| ⛔ | **T35** Publicar o modelo semântico e medir | @engenheiro-ia | humano | media | T34, T40, T56, T73 |
| ✅ | **T36** Fechamento da fase de desenvolvimento | @gestor-projetos | offline | baixa | T33, T35 |
| ✅ | **T37** Pacote de colagem, diagnóstico e conferência local | @engenheiro-software | offline | media | T30 |
| ✅ | **T38** Extensão VS Code, diagnóstico de acesso e cenário A/B/C | @engenheiro-software | humano | baixa | — |
| ✅ | **T39** Pedido ao Caio: notebooks, permissões, semântico, CU e `als_dev_*` | @gestor-projetos | humano | baixa | — |
| ✅ | **T40** Executar por colagem: diagnóstico, pipeline, download e conferência | @engenheiro-software | humano | media | T37, T38, T39 |

## Bloco G — Resultados mais próximos dos objetivos (KPI 1 primeiro, tudo no Fabric) (7/7)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T41** Rodar o backtest do KPI 1 no Fabric (`als_kpi_backtest`) | @cientista-dados | humano | media | T40 |
| ✅ | **T42** Defasagem de lançamento e calibração da faixa p10–p90 | @cientista-dados | offline | media | — |
| ✅ | **T43** Pipeline mensal com o modelo vencedor e nível equipamento enxuto | @engenheiro-software | offline | media | T42 |
| ✅ | **T44** Snapshot mensal e erro das previsões anteriores | @cientista-dados | offline | baixa | — |
| ✅ | **T45** Alertas: queda × sem envio, base mínima e taxa de falso positivo | @especialista-dados | offline | baixa | — |
| ✅ | **T46** Potencial com família de equipamento e critério validado com o negócio | @especialista-dados | humano | media | T47 |
| ✅ | **T47** Rodar o pipeline mensal com o modelo escolhido e conferir as metas | @engenheiro-software | humano | baixa | T41 |

## Bloco H — Checklist do Caio, laboratórios fora do Brasil e `sem_segmento` (8/10)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T48** Investigar o `sem_segmento` na base local (funil de causas) | @especialista-dados | offline | media | — |
| ✅ | **T49** Diagnóstico de segmento no Fabric (campos candidatos e cruzamento com laboratório) | @analista-dados | humano | media | T48 |
| 🔄 | **T50** Segmento final com origem (`segmento_origem`) e efeito medido | @especialista-dados | offline | alta | T48, T49 |
| ✅ | **T51** Lista dos maiores clientes sem segmento e pauta com o negócio | @gestor-projetos | humano | baixa | T48 |
| ✅ | **T52** Mapear os laboratórios e os países | @analista-dados | humano | media | T40 |
| ✅ | **T53** Campos de laboratório e país nas saídas, no relatório e no semântico | @engenheiro-software | offline | alta | T52 |
| ⛔ | **T54** Previsão por laboratório e comparação Brasil × exterior | @cientista-dados | humano | media | T53, T41 |
| ✅ | **T55** Fechar o checklist com o Caio (notebooks, 2 semânticos, ordem de compra, tabelas, labs) | @gestor-projetos | humano | baixa | — |
| ✅ | **T56** Gravar as saídas como tabelas Gold Delta `als_fc_*` (D27) | @engenheiro-software | offline | media | T71 |
| ✅ | **T57** Guia didático para o time e caixa "Como ler" no relatório | @organizador | offline | baixa | — |

## Bloco I — KPI 2 e operação no plano reformulado (4/5)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T58** Notebook `als_kpi_vendas`: receita por componente, consumo → receita e cross-check do Zoho | @especialista-dados | offline | alta | — |
| ✅ | **T59** Rodar o `als_kpi_vendas` no Fabric e fechar H1 e H2 | @cientista-dados | humano | media | T58 |
| ✅ | **T60** Forecast de faturamento mensal por componente (`forecast_vendas`) | @cientista-dados | offline | alta | T59 |
| ✅ | **T61** Rotina mensal de operação e agendamento com o Caio | @gestor-projetos | humano | baixa | T47 |
| 🔄 | **T62** Reduzir a colagem: código como arquivo em `Files/` (depois de 03/12) | @engenheiro-software | offline | media | T91 |

## Bloco J — Ajustes do modelo depois da Rodada 2 (5/6)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T63** Completar o último mês pela defasagem (nowcast) | @cientista-dados | offline | media | — |
| ⛔ | **T64** LightGBM do cliente com correção de viés | @cientista-dados | offline | media | — |
| ✅ | **T65** Reconciliar cliente → segmento → total | @cientista-dados | offline | media | — |
| ✅ | **T66** Calibração do cliente por faixa de volume, faixa do total e G5 na cobertura calibrada | @cientista-dados | offline | media | — |
| ✅ | **T67** Alertas de queda com mês completado ou confirmação em 2 meses | @cientista-dados | offline | media | — |
| ✅ | **T68** Benchmark do potencial: grupo mínimo, sem_segmento fora e grafias normalizadas | @cientista-dados | offline | media | — |

## Bloco K — Auditoria das tabelas para o medalhão (2/2)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T69** Validador e pacote de auditoria do medalhão (local) | @engenheiro-software | offline | media | — |
| ✅ | **T70** Auditoria do medalhão como célula final do `als_kpi_completo` (dados completos) | @engenheiro-software | offline | baixa | T69 |

## Bloco L — Modelos integrados ao Fabric Data Agent (plano de 18/11) (10/13)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T71** Rodada 0: alinhar com o Caio o Data Agent, as tabelas e o sob demanda | @gestor-projetos | humano | baixa | — |
| ✅ | **T72** Tabela larga `als_fc_resumo_cliente` com explicação em texto | @especialista-dados | offline | media | T56 |
| ✅ | **T73** Semântico DirectLake preparado para IA (descrições, sinônimos, Prep data for AI) | @engenheiro-ia | offline | media | T72 |
| ✅ | **T74** Pacote de configuração do Data Agent (`scripts/agente_pacote.py`) | @engenheiro-ia | offline | media | T73 |
| ✅ | **T75** Perguntas-ouro e gate G6 (avaliação do Data Agent) | @cientista-dados | offline | media | T74 |
| ✅ | **T76** Modelo M4: risco de churn por cliente | @cientista-dados | offline | alta | T72 |
| ⛔ | **T77** Modelo M6: frascos e recompra | @especialista-dados | offline | media | T72, T80 |
| ✅ | **T78** Cenários pré-calculados `als_fc_cenarios` (sob demanda, degrau 1) | @cientista-dados | offline | media | T75 |
| ✅ | **T79** Função `prever_cenario` com MLflow (sob demanda, degrau 2, se habilitado) | @engenheiro-ia | offline | alta | T71, T78 |
| ⛔ | **T80** Descobrir a tabela de "ordem de compra" no S360 (M6) | @analista-dados | fabric | baixa | — |
| ✅ | **T81** Notebook diário leve: realizado do mês, % do previsto e alertas | @engenheiro-software | offline | media | T56, T72 |
| ✅ | **T82** Relatório HTML automatizado a partir da Gold | @engenheiro-ia | offline | media | T72, T81 |
| ⛔ | **T83** Entrega do HTML no SharePoint (a confirmar com o Caio) | @gestor-projetos | humano | media | T82 |

## Bloco M — Entrega final: 4 relatórios de 2 semânticos, diário (D35, prazo 03/12/2026) (40/40)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T84** Dividir o semântico em `als_consumo` (KPI 1) e `als_vendas` (KPI 2) | @engenheiro-ia | offline | media | — |
| ✅ | **T85** Gold de vendas (`als_fc_vendas_mensal`, `als_fc_vendas_parametros`, `als_fc_vendas_classes`) | @engenheiro-software | offline | media | — |
| ✅ | **T86** Leitor dos semânticos para os relatórios (`leitor_semantico.py`) | @engenheiro-software | offline | media | T84 |
| ✅ | **T87** Relatório R1 · Consumo executivo | @cientista-dados | offline | baixa | T86 |
| ✅ | **T88** Relatório R2 · Consumo técnico | @cientista-dados | offline | media | T86 |
| ✅ | **T89** Relatórios R3 e R4 · Vendas executivo e técnico | @cientista-dados | offline | media | T85, T86, T60 |
| ✅ | **T90** Diário completo: faturamento do mês, semânticos e 4 HTML | @engenheiro-software | offline | media | T85, T87, T88, T89 |
| ✅ | **T92** Estilo final dos relatórios: técnico e executivo com filtros (D37) | @engenheiro-ia | offline | media | — |
| ✅ | **T93** Notebook mensal único (KPI 1 + KPI 2) no pacote de colagem | @engenheiro-software | offline | media | — |
| ✅ | **T94** Pacote só com os 3 notebooks e os parâmetros de produção | @engenheiro-software | offline | baixa | T93 |
| ✅ | **T95** Roteiro do semântico corrigido (DirectLake sem "publicar pelo Desktop") | @engenheiro-ia | offline | baixa | — |
| ✅ | **T96** Diário falha quando os HTML faltam ou divergem da Gold; conferência dos 4 HTML | @engenheiro-software | offline | media | T93 |
| ✅ | **T97** (Opcional) Plotly embutido nos relatórios executivos | @engenheiro-software | offline | baixa | — |
| ✅ | **T98** Camada de medidas em Python (as 70 medidas dos semânticos) | @especialista-dados | offline | media | — |
| ✅ | **T99** Gold: als_fc_medidas_consumo, _vendas e _diario | @engenheiro-software | offline | baixa | T98 |
| ✅ | **T100** Semântico fora do caminho de execução | @engenheiro-software | offline | baixa | — |
| ✅ | **T101** Verificação da Gold e das medidas dentro dos notebooks | @engenheiro-software | offline | media | T98, T99 |
| ✅ | **T102** Pacote regerado e semânticos congelados | @engenheiro-software | offline | baixa | T98, T99, T100, T101 |
| ✅ | **T103** Pipelines als_pl_mensal e als_pl_diaria no Fabric, agendadas | @gestor-projetos | humano | media | T102 |
| ✅ | **T104** Diário desconta o atraso de lançamento (curva de completude) | @especialista-dados | offline | media | T101 |
| ✅ | **T105** Mensal: KPI 1 sem o forecast_vendas de outra rodada; "Como acertamos" sem mês incompleto | @engenheiro-software | offline | baixa | T101 |
| ✅ | **T106** Alertas mensais no último mês maduro | @especialista-dados | offline | media | T105 |
| ✅ | **T107** Relatório de consumo: comparações honestas e textos atualizados | @cientista-dados | offline | media | T105 |
| ✅ | **T109** Auditoria sem texto de semântico | @engenheiro-software | offline | baixa | — |
| ✅ | **T111** Vendas: viés medido no escopo e faixa p10–p90 | @cientista-dados | offline | media | — |
| ✅ | **T112** Vendas: diagnóstico do H1 do Zoho, formatação e frases | @engenheiro-software | offline | media | — |
| ✅ | **T113** Ações sugeridas priorizadas no executivo | @especialista-dados | offline | media | — |
| ✅ | **T115** Segmentos padronizados na entrada | @analista-dados | offline | baixa | — |
| ✅ | **T114** Pendências de cadastro para o Caio | @analista-dados | offline | media | T107, T115 |
| ✅ | **T116** Conferência automática da qualidade dos relatórios | @engenheiro-software | offline | media | T106, T107, T112 |
| ✅ | **T117** Fechamento do lote T106–T116 | @organizador | offline | baixa | T106, T107, T109, T111, T112, T113, T114, T115, T116 |
| ✅ | **T118** Executivo de consumo: faixa do total calibrada também na leitura pela Gold | @engenheiro-software | offline | media | — |
| ✅ | **T119** Rótulo único para cliente sem laboratório | @engenheiro-software | offline | baixa | — |
| ✅ | **T120** Vendas: mês corrente contra a previsão do próprio mês, filtro sem salto e dezembro | @cientista-dados | offline | baixa | T111, T112 |
| ✅ | **T121** Sanidade do fechamento estimado do mês incompleto | @analista-dados | offline | media | — |
| ✅ | **T122** Pendências de cadastro e potencial: itens além do top 10 | @analista-dados | offline | baixa | T114 |
| ✅ | **T91** Aceite da entrega final (03/12) | @gestor-projetos | humano | baixa | T90, T96, T103 |
| ✅ | **T123** Auditoria de explicabilidade do M4 (SHAP e LIME) | @cientista-dados | offline | media | T76 |
| ✅ | **T124** Texto dos fatores de churn sem "fator" que reduz o risco | @cientista-dados | offline | baixa | T123 |
| ✅ | **T125** Consumo: aviso de sazonalidade e "recorrente" com o universo explícito | @cientista-dados | offline | baixa | T107, T120 |

## Bloco N — Auditoria da rodada de 01/12 19:49 (`data/resultados/resultados_0112_1949`) (19/21)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T126** Completude com teto também na entrada dos modelos | @cientista-dados | offline | alta | T121 |
| ✅ | **T127** Sazonalidade no forecast de consumo | @cientista-dados | offline | alta | T126 |
| ✅ | **T128** Consumo: uma janela de 12 meses e a mesma comparação no técnico e no executivo | @engenheiro-software | offline | alta | T125 |
| ✅ | **T129** Vendas: card de 12 meses comparável, gráfico, filtros, churn e H1 | @cientista-dados | offline | media | T120 |
| ✅ | **T130** Ações sugeridas e risco coerentes com a queda real | @especialista-dados | offline | media | T124 |
| ✅ | **T131** Versão da rodada: manifesto, cortes iguais e backtest do mesmo corte | @engenheiro-software | offline | media | T116 |
| ✅ | **T132** Faixas p10–p90 que abrem com o horizonte em todos os níveis | @cientista-dados | offline | alta | T127, T128 |
| ✅ | **T133** Consumo: "não capturado", potencial por filtro, alertas e borda de 20% | @especialista-dados | offline | media | T128 |
| ✅ | **T134** Referências externas e artefatos para fechar a auditoria | @gestor-projetos | humano | baixa | — |
| ✅ | **T135** Backtest com os segmentos unificados e régua de segmento revista | @cientista-dados | offline | alta | T127 |
| ✅ | **T136** Relatórios em português claro, sem estrangeirismo nem jargão | @engenheiro-software | offline | alta | T128, T129, T132, T133 |
| ✅ | **T137** Nome do S360 para cliente sem ponte com o Zoho (clientes de fora do Brasil) | @engenheiro-software | offline | baixa | — |
| ✅ | **T138** Laboratório e país inferidos por outras tabelas (vendas sem laboratório) | @especialista-dados | offline | média | — |
| ✅ | **T139** Rascunho de previsão + aderência por cliente/família/compartimento (Icaro) | @cientista-dados | humano | média | — |
| ✅ | **T140** Planilha de frequência de coleta da Bianca (Caio solicita) | @analista-dados | humano | média | — |
| ✅ | **T141** Regras de churn por compartimento/equipamento com frequência, segmento e sazonalidade | @especialista-dados | humano | média | T142 |
| ✅ | **T142** Alinhar setor/segmento Zoho × S360 (Diego) | @analista-dados | offline | alta | — |
| 🔄 | **T143** Piloto de aderência hierárquica (compartimentos coletados ÷ cadastrados) | @especialista-dados | fabric | média | T141 |
| ⬜ | **T144** Alertas automáticos de queda e compartimento não monitorado para CRM/S360 | @engenheiro-ia | humano | média | T141, T143 |
| ✅ | **T145** Onboarding de clientes que compraram e não enviaram (Max) | @gestor-projetos | offline | alta | — |
| ✅ | **T146** Célula do manifesto (T131) falhando no `als_kpi_mensal` do Fabric | @engenheiro-software | offline | baixa | — |

## Bloco O — Calculadora v9 da Bianca (05/12/2026) (3/11)

| | Tarefa | Papel | Ambiente | Dificuldade | Depende |
|---|---|---|---|---|---|
| ✅ | **T147** Calculadora v9: ler, regenerar os specs e travar a diferença contra a v8 | @analista-dados | offline | baixa | — |
| ✅ | **T148** Frequência de coleta e meses de uso por família, em tabela de apoio para o churn (insumo da T141) | @especialista-dados | offline | média | T147 |
| ✅ | **T149** Potencial: medir o efeito da v9 (−19,5% no total) antes de mudar qualquer número | @cientista-dados | offline | média | T147 |
| ⬜ | **T150** Mensagem curta à Bianca e ao Caio sobre a Calculadora v9 (rascunho; não enviar) | @gestor-projetos | humano | baixa | T155 |
| ⬜ | **T151** Consumo: churn por segmento nos relatórios técnico e executivo | @cientista-dados | offline | média | — |
| ⬜ | **T152** Consumo: churn por equipamento/família/compartimento nos relatórios | @especialista-dados | fabric | alta | T141, T143, T154 |
| ⬜ | **T153** Frequência real de coleta no S360: horas de troca por tipo de compartimento e família (notebook `als_60`) | @analista-dados | fabric | média | — |
| ⬜ | **T154** De-para da família da Calculadora com `familia_equipamento_id` do S360 | @especialista-dados | offline | média | T153 |
| 🔄 | **T155** Calculadora v8 × v9 por compartimento: corrigir o 38 §1 e travar o efeito sem a Escavadeira | @analista-dados | offline | baixa | — |
| ⬜ | **T156** Sazonalidade por segmento no consumo real, cruzada com os meses de uso da Calculadora (insumo da T141) | @especialista-dados | offline | média | T148 |
| 🔄 | **T157** Relatórios com data e hora no nome e limpeza dos antigos (cópia manual para o SharePoint) | @engenheiro-software | offline | média | — |
