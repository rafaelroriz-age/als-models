# ALS OilModel · Documento de finalização das entregas

> **Versão preliminar de 30/11/2026.** Fecha no aceite de qui 03/12/2026. Os itens marcados com ☐ ainda não aconteceram e não devem ser lidos como entregues.

## 1. O que o projeto entrega

Duas previsões, atualizadas no Microsoft Fabric:

- **KPI 1, consumo de amostras:** previsão com faixa provável (p10 a p90), potencial da frota, % Achieved (realizado ÷ potencial anual), alertas de queda e uma linha por cliente com ação sugerida.
- **KPI 2, vendas:** faturamento previsto, derivado do consumo.

### 1.1 Quatro relatórios HTML

| Relatório | Para quem | Arquivo | Atualização |
|---|---|---|---|
| Consumo executivo | gestão, comercial, laboratório | `consumo_executivo.html` | diária (mês corrente) |
| Consumo técnico | time de dados | `consumo_tecnico.html` | **mensal** (o diário copia o da última rodada) |
| Vendas executivo | gestão, comercial | `vendas_executivo.html` | diária |
| Vendas técnico | time de dados | `vendas_tecnico.html` | diária |

Ficam em `Files/als_oilmodel/saida/relatorios/`, no `LakehouseOel`. Cada um é um arquivo único, com os gráficos embutidos. **Têm nomes de clientes: circular só em grupos internos.**

### 1.2 Três notebooks e duas pipelines

| Item | O que faz | Quando |
|---|---|---|
| `als_kpi_mensal` | previsão de consumo e de vendas, relatórios, conferência da Gold | dia 1 |
| `als_kpi_diario` | realizado do mês, % do previsto, alertas, os 4 HTML, conferência | todo dia |
| `als_kpi_backtest` | testa os modelos contra o passado e escolhe qual usar | à mão, a cada trimestre |
| `als_pl_mensal` | mensal e, ao concluir, diário | dia 1, 05:00 |
| `als_pl_diaria` | diário (pula o dia 1) | todo dia, 07:00 |

### 1.3 Dezenove tabelas no schema `ds_forecast`

Todas com o prefixo `als_fc_`.

| Grupo | Tabelas (`als_fc_…`) | Quem grava |
|---|---|---|
| Consumo | `forecast_consumo`, `pct_achieved`, `alertas`, `resumo_cliente`, `cenarios`, `mix_laboratorio` | mensal |
| Vendas | `forecast_vendas`, `vendas_mensal`, `vendas_parametros`, `vendas_classes` | mensal |
| Apoio | `backtest_metricas`, `dim_entidade`, `dim_cliente`, `dim_segmento`, `dim_periodo` | mensal |
| Acompanhamento | `acompanhamento_diario` | diário |
| Medidas prontas | `medidas_consumo`, `medidas_vendas` | mensal |
| Medidas prontas | `medidas_diario` | diário |

- `alertas` e as `dim_*` são substituídas inteiras a cada rodada. As demais guardam o histórico por data de corte (diárias: por data de leitura).
- `backtest_metricas` só existe depois que o `als_kpi_backtest` rodar, e traz só o consumo.
- **Não há modelo semântico do Power BI** (sem licença para editá-lo). Os 70 indicadores são calculados nos notebooks e gravados nas tabelas `medidas_*`, que podem ser consultadas pelo endpoint SQL.

## 2. Situação em 30/11

| Item | Situação |
|---|---|
| Código e testes automáticos | pronto: 566 testes passando |
| Previsão de consumo no Fabric | já rodou (arquivos baixados em 24/11), com versão anterior do código |
| Rodada oficial com a versão final (consumo, vendas, diário) | ☐ prevista para 01/12 |
| Gravação das tabelas em `ds_forecast` | ☐ 01/12 |
| Previsão de vendas rodando no Fabric | ☐ 01/12 (nunca rodou lá) |
| Pipelines criadas e agendadas | ☐ 01/12 |
| Primeira execução agendada sozinha | ☐ 02/12 |
| Cópia dos relatórios para o SharePoint | ☐ a definir |
| Confirmação escrita de lakehouse, schema e política de gravação | ☐ pendente |

## 3. Qualidade das previsões

Fonte: execução no Fabric baixada em 24/11, corte 01/11/2026. Erro = soma dos erros ÷ soma do realizado, de 1 a 6 meses à frente. **Atualizar com a rodada de 01/12.**

| Nível | Modelo em uso | Erro | Referência simples | Erro da referência |
|---|---|---|---|---|
| Cliente | LightGBM | 40,9% | média dos últimos 3 meses | 46,6% |
| Segmento | média dos últimos 12 meses | 21,3% | a própria | 21,3% |

Limitações que o leitor precisa conhecer:

1. **A previsão total é igual em todos os meses** (nov/26 a abr/27 na execução de 24/11). No segmento, nenhum modelo superou a média de 12 meses com segurança, e ela não tem sazonalidade. Dez a fev tendem a ficar abaixo do previsto.
2. **A faixa do cliente é estreita demais:** o realizado caiu dentro dela em 54% a 55% dos casos, contra a meta de 80%. No segmento (80%) e no total (78%) ela está no alvo. A checagem automática de calibração reprova por isso.
3. **Alerta de queda:** com 1 mês de queda, 33% dos clientes voltaram ao normal em 2 meses. A versão final exige 3 meses seguidos (18,8% em teste local, ainda não medido no Fabric). Em troca, o aviso chega 2 meses depois.
4. **Cerca de 17% da previsão está sem segmento**, por falta de cadastro no Zoho.
5. **O último mês fechado ainda está incompleto** no dia 1: só 56% das amostras foram lançadas; 94% depois de 30 dias.
6. **Potencial é referência, não meta:** é o ritmo dos 25% melhores clientes parecidos. O critério ainda não foi validado com o negócio.
7. **Vendas não tem qualidade medida no Fabric.** Em teste local, a ligação entre amostras e faturamento é fraca (correlação perto de 0,2): ler o KPI 2 como indicação de ordem de grandeza.

## 4. Fora desta entrega

- Tempo de resposta do laboratório (TAT).
- Clientes novos e reativados.
- EBIT sem fonte de dado confirmada.
- Fabric Data Agent, modelos semânticos e relatório Power BI.
- Previsão semanal como requisito, previsão por laboratório e estoque de frascos.

## 5. Operação depois da entrega

| Quando | O que fazer | Quem |
|---|---|---|
| Todo dia | e-mail de falha ou Monitor do Fabric; conferir a data de leitura no relatório | ☐ definir |
| Dia 2 | conferir que o mensal terminou com `GOLD PRONTA` | ☐ definir |
| A cada trimestre | rodar o `als_kpi_backtest`; manutenção das tabelas pela interface do lakehouse | ☐ definir |
| Até 31/12/2027 | renovar o agendamento das pipelines | dono do workspace |

- **Identidade:** as execuções usam a conta de quem salvou a pipeline por último. Se esse acesso cair, outra pessoa assume o item e salva de novo.
- **Falha:** o notebook para com erro se faltar tabela, relatório ou se uma medida não bater com a origem. Copiar o fim da mensagem e enviar a quem mantém o código.
- **Aviso sem falha:** se o diário não ler o faturamento do mês ou não gerar os relatórios de vendas, ele imprime `aviso:`. Tratar como falha.
- **Mudança de código:** é feita no repositório, testada e recolada. Não editar direto no Fabric.

## 6. Aceite (qui 03/12)

- ☐ Mensal terminou com `GOLD PRONTA`.
- ☐ Diário terminou com `CHECAGEM OK`.
- ☐ As 19 tabelas existem em `ds_forecast` (`backtest_metricas` depende do backtest).
- ☐ Os 4 relatórios têm a data de leitura de 02/12.
- ☐ As duas pipelines estão agendadas, com aviso de falha, e uma execução agendada rodou sozinha.
- ☐ Confirmação escrita da política de gravação arquivada.
- ☐ Forma de acesso aos relatórios definida.
- ☐ Responsáveis da seção 5 definidos.

| Papel | Nome | Data | De acordo |
|---|---|---|---|
| Responsável pela entrega | | | |
| Dono do workspace | | | |
| Área que recebe | | | |

Detalhe técnico e passo a passo: [31](31_notebooks_sem_semantico_e_pipelines.md). Decisões: [13](13_revisao_alinhamento_reuniao_2026-10-21.md).
