# 37 · Reunião de churn progressivo, aderência e sazonalidade (02/12/2026)

Participantes: Luis, Icaro, Diego, Caio, Max. Escopo: **próxima fase**, depois da entrega de 03/12 (não muda os 4 relatórios nem o [29](29_plano_vigente_entrega_03-12.md)/[31](31_notebooks_sem_semantico_e_pipelines.md)). Tarefas abertas: T139–T145 no [BACKLOG](../BACKLOG.md).

## 1. O que foi decidido

| # | Decisão | Impacto no projeto |
|---|---|---|
| R1 | Churn é **progressivo**: o cliente corta compartimentos, depois equipamentos, depois para de enviar. A análise desce de cliente → família → equipamento → compartimento. | M4 churn (hoje por cliente, tempo desde compra/processamento) ganha nível compartimento/equipamento ([33](33_auditoria_xai_churn.md)). |
| R2 | **Aderência hierárquica** = compartimentos coletados ÷ compartimentos cadastrados (ex.: colheitadeira com 6 compartimentos e 1 coletado = 17%). Visão geral, por família e por compartimento. | Nova medida em `src/serving/medidas.py` e tabela `als_fc_*` (D27). |
| R3 | A janela de churn **depende de segmento, equipamento, região e sazonalidade**. Intervalo sem amostra não é churn automaticamente (soja: ~2 meses de uso; mineração: contínua, queda na chuva). | Revisar regra de churn de 4/6 meses; régua por segmento ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D-régua, T135). |
| R4 | **Cliente novo** que comprou e não enviou (ex.: 120 amostras em agosto, zero envios) é caso de **onboarding**, não de churn nem de nova venda. | Novo rótulo "sem primeiro envio" separado do churn. |
| R5 | A saída deve virar **alerta acionável** (CRM/S360), não só relatório. Priorizar exceções: ~1.400 CNPJs ativos tornam o atendimento manual inviável. | Alertas automáticos; vendedor vê o alerta ao abrir a conta no CRM, sem virar operador de cobrança. |
| R6 | **ROI com médias/benchmarks**, rotulado como estimativa, até haver dados de falha e intervenção (ex.: reparo de colhedora ≈ R$ 30 mil × análise ≈ R$ 50). Público: gerente/diretoria, não o técnico que deixa de coletar. | Bloco de ROI estimado no relatório executivo (fase futura). |
| R7 | Retorno de manutenção (intervenção, falha, máquina parada) **não pode depender de digitação**: confirmação em poucos cliques ou integração com ordem de serviço. Mudança crítico → normal pode ser intervenção, troca ou erro de cadastro. | Fora do escopo do forecast; registrar como dependência para ROI. |

## 2. Fatos novos de negócio

- Ordem de serviço é encerrada mesmo com coleta parcial (ex.: 2–3 de 5 amostras); as faltantes raramente voltam (sem nova janela de parada). Explica parte do consumo Real < Potencial.
- A retirada de um compartimento numa unidade (caso Suzano) pode se propagar a outras unidades e ficar mascarada no total do cliente.
- Redução no número de máquinas monitoradas sinaliza mudança de prioridade de manutenção.
- Conflito produção × manutenção: indústrias com 1–2 paradas/ano planejam diferente de equipamento móvel.
- **Bianca** tem planilha de frequência de coleta por família (colhedora de cana, caminhão, trator, colhedora de algodão). Caio vai pedir.
- Zoho já tem setor/segmento atualizado; o histórico do S360 ainda está desalinhado (Diego saneia).
- O time (Icaro) já apresentará previsão de 3 e 12 meses combinando histórico, realizado e alertas de queda — alinhar com o horizonte do M1–M6 ([25](25_plano_integracao_agente.md)).

## 3. Tarefas de acompanhamento

| Tarefa | Responsável | Backlog |
|---|---|---|
| Rascunho: previsão de consumo + aderência por cliente/família/compartimento | Icaro | T139 |
| Planilha de frequência de coleta da Bianca → regras de churn e sazonalidade | Caio | T140 |
| Regras de churn de compartimento/equipamento por frequência, segmento e sazonalidade | Icaro, Caio | T141 |
| Alinhar setor/segmento Zoho × S360 (clientes antigos primeiro) | Diego | T142 |
| Piloto de aderência num grupo de empresas/famílias com volume | Icaro, Diego | T143 |
| Alertas automáticos (queda, compartimento não monitorado, falha/intervenção, recuperação) | Icaro, Caio | T144 |
| Onboarding de clientes que compraram e não enviaram | Max | T145 |

## 4. Como o projeto se encaixa

O que este repositório já tem e serve de base: consumo Real e Potencial por cliente (KPI 1), M4 churn com `fatores_churn`, segmentos unificados (T135), Gold `ds_forecast`. O que falta: cadastro de compartimentos por equipamento (verificar no S360, [08](08_dicionario_de_dados_discovery.md)), a planilha da Bianca e o segmento saneado. Nada disso entra antes de 03/12.
