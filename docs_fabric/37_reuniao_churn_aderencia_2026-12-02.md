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

## 5. Rascunho T139: aderência hierárquica (proxy, base local até set/2026)

Script: `scripts/rascunho_aderencia_t139.py` (lê `data/base/base_equipamento_mes.parquet`). **Proxy**, não é a medida final: sem o cadastro de compartimentos por equipamento (S360 `compartimento`, só no Fabric), "cadastrado" = máximo de compartimentos coletados num mês em 36 meses; "coletado" = o mesmo máximo nos últimos 12 meses (out/2025–set/2026).

| Nível (R2) | Resultado do rascunho |
|---|---|
| Geral | 313.173 equipamentos na janela de 36 meses, 166.600 com coleta nos últimos 12; aderência 51,6% (compartimentos coletados ÷ cadastrados). |
| Equipamentos com 2+ compartimentos (110.699) | Aderência 52,1%. 45.972 (41,5%) pararam por completo; 54.171 (48,9%) seguem com 68–100%; só 13.681 (12,4%) têm corte parcial (0 < coletado < cadastrado), o caso do churn progressivo. |
| Cliente (1.906 com 5+ equipamentos) | Mediana de aderência 50%; 950 clientes abaixo de 50%. |
| Família e compartimento | **Não calculado**: a base local não tem família por equipamento (`familia = todas` em `equipamentos_ativos`) nem o tipo de compartimento. Precisa do join `equipamento → tipo` e `compartimento → tipo_compartimento` no Fabric (08). |

Leitura: a maior parte da "aderência baixa" é equipamento que parou de enviar (churn de equipamento, R1), não corte parcial de compartimento. A previsão de 3 e 12 meses não foi gerada aqui: não há forecast local (`data/forecast/` vazio) e o dado local termina em set/2026; ela sai do Gold `ds_forecast`/M1–M6 no Fabric. Próximo passo para o Icaro: rodar a mesma conta no Fabric com o cadastro real de compartimentos e abrir por família e tipo de compartimento (T143).

Testes (02/12, worktree, sem `ALS_PASTA_DADOS`): `python -m pytest` deu 732 passed, 20 failed, 8 errors, 10 skipped. As falhas ficam em testes que leem `data/` (ex.: `test_totais_relatorio.py`); esta tarefa só adiciona um script e este texto, sem tocar em `src/`. Não reexecutado com os dados reais.
