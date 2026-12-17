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
| Alinhar setor/segmento Zoho × S360 (clientes antigos primeiro) | Diego | T142 (código pronto, §6) |
| Piloto de aderência num grupo de empresas/famílias com volume | Icaro, Diego | T143 |
| Alertas automáticos (queda, compartimento não monitorado, falha/intervenção, recuperação) | Icaro, Caio | T144 |
| Onboarding de clientes que compraram e não enviaram | Max | T145 |

**Nota T148 (08/12/2026):** a tabela [specs/frequencia_coleta_familias.csv](../specs/frequencia_coleta_familias.csv) ([38](38_calculadora_v9_bianca.md) §3.1) dá, por família e compartimento, o intervalo, as coletas/ano e os meses de uso. Para a R3, a janela de 4/6 meses classifica mal as famílias sazonais (Trator de pneu 3 a 7 meses de uso, Forwarder 3 a 9, Skidder e Colheitadeira 6, Colhedora de cana, Cotton picker, Pulverizador e Harvester 9); Construção/Mineração é contínua (12), exceto Caminhões e Plataformas (9). Para a R2, o denominador é `n_compartimentos` (1 a 11). O de-para com `familia_equipamento_id` ainda não existe: `data/` não tem a tabela de família.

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

## 6. T145: clientes sem primeiro envio (R4, para o Max)

Rótulo próprio **"sem primeiro envio"**, separado do churn: cliente com nota de saída no Protheus e **nenhuma amostra no S360**, em qualquer data e em qualquer dos seus cadastros (a ponte é a mesma do KPI 2, `mapear_s360`/`mapear_protheus`). Compras com CFOP fora do faturamento (x554, x557, x922) não contam.

| Peça | Caminho |
|---|---|
| Regras, planilha e HTML | `src/serving/sem_primeiro_envio.py` (`montar`, `gerar_xlsx`, `gerar_html`, `gravar`) |
| Notebook do Fabric (só leitura, temp views `v_als_spe_*`) | `notebooks/50_dev/als_59_sem_primeiro_envio.py`; pacote de colagem `als_kpi_sem_primeiro_envio` (`python scripts/fabric_colar.py --todos`) |
| Saída | `Files/als_oilmodel/saida/relatorios/sem_primeiro_envio.html` (local: `data/saida/relatorios/`, fora do git: tem nome de cliente) |
| Testes (dados sintéticos) | `tests/test_sem_primeiro_envio.py` (10): regra de inclusão, CFOP excluído, janela, base local agregada, lista vazia, os dois botões, o XLSX embutido abre no openpyxl, escape de texto, SQL só de leitura, notebook passa na barreira |

O HTML é autocontido (layout ALS, sem internet): filtros por situação, segmento, país, laboratório e vendedor, busca por nome/código/CNPJ, ordenação clicando no título da coluna (começa pelo maior valor comprado), **Baixar XLSX** (planilha gerada na rodada com openpyxl, embutida em base64, abas "Clientes" e "Como ler") e **Baixar PDF** (impressão da tabela já filtrada, A4 paisagem, com os filtros escritos no topo).

**Descoberta na base local (extração de 27/10/2026, notas 08/2024–10/2026):** 348 clientes compraram sem amostra ligada (R$ 24,93 mi), mas a maioria não é onboarding. Faturar análise (CFOP x933, análise processada) prova que o laboratório recebeu amostra. Por isso a lista tem a coluna **Situação**, e o filtro começa em Onboarding:

| Situação | Clientes | Valor comprado | Leitura |
|---|---|---|---|
| Onboarding: comprou kit e não enviou | 38 | R$ 2,30 mi (R$ 1,07 mi em kits) | A lista de trabalho do Max. Todos compraram há 30 dias ou mais; 1ª compra: 19 em 2024, 14 em 2025, 5 em 2026; mediana de R$ 23,1 mil; 31 sem cadastro no S360 |
| Conferir cadastro: faturou análise sem amostra ligada | 132 | R$ 20,32 mi | O cliente envia, mas o código Protheus não está ligado ao S360 (falha de ponte, entra nas pendências de cadastro da T114) |
| Só outras saídas: conferir se é venda | 178 | R$ 2,31 mi | Só remessa, bonificação ou outra saída sem kit nem análise |

Na base local, 278 dos 348 estão sem segmento e 248 não têm conta no Zoho nem cadastro no S360. A base local não traz produto, filial, vendedor nem país, então essas colunas saem "não informado". O notebook do Fabric preenche: produto e quantidade de `notassaida`, filial que faturou como laboratório, dono da conta no Zoho (`proprietario`) ou `nome_vendedor` do contas a receber, e país pelo `operacao_id` do S360. Se a coluna de vendedor não existir na origem, a view é recriada sem ela. **Ainda não rodado no Fabric.**

Testes (02/12, worktree, com `ALS_PASTA_DADOS`): `python -m pytest` deu 791 passed, 8 failed, 5 skipped. As 8 falhas não vêm desta tarefa: `test_t135_backtest_segmentos` (5: `relatorio_backtest.explicacao_niveis` ausente e rótulo "Mid Stream" × "Mid-stream"), `test_serving[real]` (2: `alertas` real sem `data_corte`) e `test_layout_als` (o logo `data/assets/logo_als.png` não existe no worktree). Depois de incluir a coluna Situação, os testes afetados foram rodados de novo: `test_sem_primeiro_envio`, `test_fabric_colar`, `test_fabric_run` e `test_fabric_guard`, com 124 passed. O JavaScript embutido passou no `node --check`. A página não foi aberta num navegador automatizado, porque não há Playwright na máquina.

### 6.1 Rodada no Fabric (17/12/2026, célula temporária no `als_kpi_backtest`, D64)

87 s, só leitura. **378 clientes compraram sem nenhuma amostra ligada, R$ 26,19 mi** (compras desde o início das notas). Pela coluna **Situação** do HTML: **39 onboarding (comprou kit e não enviou), R$ 2,39 mi**, que são a lista do Max (7 com cadastro completo, 4 sem cadastro no S360, 28 sem conta no Zoho e sem cadastro no S360); 135 faturaram análise (R$ 21,40 mi: falha de ponte Protheus × S360, não é onboarding); 204 só têm outras saídas (R$ 2,40 mi: conferir se é venda). O HTML ficou em `saida/sem_primeiro_envio/relatorios/sem_primeiro_envio.html` (local: `data/saida/sem_primeiro_envio/`, fora do git), **fora de `saida/relatorios/`** por precaução (D66): tem nome de cliente e não é um dos 4 relatórios.

## 7. T142: alinhamento de setor/segmento Zoho × S360 (02/12/2026)

Decisão do usuário (02/12): o alinhamento é feito por queries nos notebooks, sem esperar o saneamento do Diego. O código está pronto e testado offline. O usuário roda o notebook no Fabric (colagem).

**O que foi feito**

- Módulo `src/pipeline/segmento_alinhamento.py` (pandas puro):
  - liga o cliente S360 à entidade pela ponte da T14 (`mapear_s360`: `id_cigam`/`codigo_legado` → `erp_id` do Zoho; sem ponte → `s360:<id>`);
  - decide, por entidade, o segmento e a coluna `origem`;
  - calcula a cobertura antes e depois, os conflitos e o vocabulário do S360;
  - funções: `alinhar`, `alinhar_resumo` (a partir do `resumo_cliente` de uma rodada), `rodar_local` e `gravar`;
  - consultas só de leitura: `sql_segmento_s360` e `sql_relacao_zoho_s360`.
- Notebook `notebooks/50_dev/als_58_alinhamento_segmento.py` (etapas S1–S5). Entra no pacote de colagem com `python scripts/fabric_colar.py --todos` (`fabric_bundle.construir_alinhamento_segmento`). Grava só arquivos em `Files/als_oilmodel/saida/segmento_alinhamento/`: `alinhamento.parquet`, `cobertura.csv`, `conflitos.csv`, `vocabulario_s360.csv` e `resumo.json`. Não cria tabela (nem `als_fc_*`) e não altera nada no S360 nem no Zoho.
- Testes: `tests/test_segmento_alinhamento.py`, 15 testes. Usam dados sintéticos, `resultados_0112_1949` e a base bruta local.

**Regra de cada entidade** (chave de comparação sem acento, caixa, espaço nem pontuação, a mesma ideia da T115)

| `origem` | Quando | Segmento usado |
|---|---|---|
| `s360` | S360 preenchido e igual ao Zoho, ou Zoho vazio | o do S360 (com a grafia do Zoho quando a chave bate) |
| `zoho` | S360 vazio e Zoho preenchido | o do Zoho |
| `conflito` | os dois preenchidos e diferentes | o do **Zoho** (fonte atualizada, §2) |
| `sem_segmento` | nenhum dos dois | vazio |

- **Ordem de prioridade:** primeiro os clientes antigos (1ª amostra antes da janela de 12 meses), e dentro de cada grupo o maior volume de 12 meses.
- **Ação sugerida:** `confirmar`, `preencher_s360_com_zoho`, `revisar_conflito` ou `sem_fonte`.
- **Entidade com vários clientes S360:** vale o segmento do cliente com mais amostras, e `n_segmentos_s360` conta os valores diferentes.
- **De onde vem o segmento do S360.** A `bronze_s360.cliente` só tem ids (`seguimento_cliente_id`, `setor_cliente_id`), sem tabela de nomes no dicionário ([08](08_dicionario_de_dados_discovery.md), [15 matriz](15_matriz_cobertura.md) linha 11). O notebook procura no `bronze_s360`/`silver_s360` uma tabela com `segu`, `segm` ou `setor` no nome (`escolher_dominio`). Se achar, usa o nome do segmento. Se não achar, usa o `equipamento.setor` mais frequente nas amostras de 12 meses do cliente.
- Como o `setor` do equipamento pode ser a área da planta e não o segmento, o filtro `filtrar_lista` vem ligado por padrão. Com ele, um valor do S360 fora do vocabulário do Zoho não conta como segmento e não vira conflito. Esse valor aparece em `vocabulario_s360.csv` para o `de_para` (parâmetro JSON `{"valor do S360": "segmento do Zoho"}`).

**Medido localmente.** Corte 01/10/2026, 12 meses, base bruta local sem o segmento do S360, por isso só o lado do Zoho:

| Medida | Resultado |
|---|---|
| Clientes com amostra em 12 meses | 1.996 (907,0 mil amostras) |
| Com segmento do Zoho (antes = depois, sem S360) | 1.088 clientes (54,5%), 752,1 mil amostras (82,9%) |
| Sem segmento | 908 clientes, 154,9 mil amostras (os mesmos números do [15 pauta](15_pauta_decisoes_time.md) §10) |
| Sem segmento e sem ponte com o Zoho (`s360:`) | 568 dos 908. Para eles, o S360 é a única fonte possível |
| Clientes antigos | 1.506. Concentram 150,1 mil das 154,9 mil amostras sem segmento (627 clientes) |
| 144 primeiros da ordem de prioridade | 24 sem segmento, com 98,6 mil amostras |
| `resumo_cliente` de `resultados_0112_1949` (3.016 clientes, 889,5 mil amostras) | 1.498 com segmento (49,7%), 91,3% das amostras |

**Falta, no Fabric (usuário):**

1. Colar e rodar o `als_58_alinhamento_segmento`.
2. Trazer o `resumo.json`, a `cobertura.csv` e o vocabulário fora da lista.
3. Com isso, medir a cobertura depois do S360 e o número de conflitos.
4. Se o `equipamento.setor` não for segmento, informar `tabela_dominio`, ou preencher o `de_para` e rodar de novo.

O `segmento_alinhado` ainda não alimenta o pipeline (`dev.series_mensais` continua com o segmento do Zoho). Ligar isso é decisão posterior, depois dos números do Fabric. A T141 usa essa saída.

Testes (02/12, worktree, com `ALS_PASTA_DADOS` no `data/` do checkout principal): `tests/test_segmento_alinhamento.py` + `tests/test_fabric_colar.py`: 31 passed. A suíte completa (`python -m pytest`) **não terminou**: o Claude Code a interrompeu por falta de memória na máquina (16 GB, jobs paralelos). Não foi repetida e precisa ser rodada na integração. As duas consultas SQL também foram executadas em DuckDB sobre tabelas sintéticas (sintaxe e resultado conferidos). No Spark, só rodam no Fabric.

### 7.1 Rodada no Fabric (17/12/2026, `als_58`, 114 s, D64)

1.996 clientes com amostra em 12 meses (906.586 amostras), 1.422 antigos. **O Zoho dá segmento a 1.118 clientes (56,0%) e 91,1% das amostras; o S360 não acrescenta nenhum**: não há tabela de nomes do segmento (`dominio_s360` vazio) e o `equipamento.setor` é texto livre de área da planta (OFICINA CAMPO, MANUTENÇÃO, COLHEITA, MINERAÇÃO, nomes de cliente; 483 valores em `vocabulario_s360.csv`), que o filtro de vocabulário descarta. Por isso não há conflito. Sobram **878 clientes sem segmento (544 antigos), com 80.363 amostras (8,9%)**: é essa a lista que o Diego precisa sanear no Zoho (`alinhamento.parquet`, coluna `acao`, ordem por prioridade). Um de-para do texto do S360 para o segmento (`ALS_SEG_DE_PARA`) só valeria para ~143 deles e com palavras ambíguas; não recomendado.

## 8. T141: regra de churn por segmento e sazonalidade (08/12/2026, R3/R4)

**Regra (proposta, a validar com o Caio e o Icaro).** Intervalo sem amostra só é churn quando (a) passa da **janela do segmento** e (b) **não é pausa esperada** pelo histórico do próprio cliente. Sem amostra nenhuma, o cliente não entra na régua: é "sem primeiro envio" (§6).

| Peça | Definição | Onde |
|---|---|---|
| Janela por segmento | percentil 75 do maior intervalo sem amostra que cada cliente do segmento teve **e retomou**, limitado a 4–12 meses; segmento com menos de 30 clientes (e "sem segmento") usa 6 (régua do Forecast 27) | `calibrar_janelas` |
| Janela por família | `12 − meses de uso + 3`, limitada a 4–12 (da tabela da T148); família contínua (12 meses) usa 6. Ainda sem de-para com o `familia_equipamento_id` (pergunta aberta da T148) | `janela_familia` |
| Pausa sazonal | todos os meses do silêncio atual (até 12) já foram silêncio, no mesmo mês do calendário, em **todos** os anos anteriores (até 3) em que o cliente estava ativo (amostra em ±6 meses); precisa de ao menos 1 ano comparável; só usa meses antes do corte | `pausa_atual_esperada`, `pausa_esperada` |
| Classes | `ativo`, `pausa_sazonal` (não é churn), `churn`, `sem_primeiro_envio` (compra sem nenhuma amostra, nunca churn) | `classificar` |
| M4 | `ParametrosChurn(sazonal=True)`: o rótulo "sem amostra nos 3 meses seguintes" vira 0 quando os 3 meses são pausa esperada. Padrão **desligado** (não muda a rodada oficial até o negócio validar) | `src/models/churn.py` (`rotulo`) |

Código em `src/features/churn_janela.py`; testes em `tests/test_churn_janela.py` (6: sazonal na entressafra não vira churn, sazonal que não volta na safra vira churn, sem ano comparável não assume pausa, "sem primeiro envio" separado e nunca churn, janelas por segmento/família, rótulo do M4 sem olhar o futuro).

**Medido na base local (7.424 clientes, até set/2026; corte 07/2026, leitura com `python` do Anaconda):**

- Rótulo do M4 (clientes ativos no corte, churn = 0 amostra em 3 meses): com `sazonal=True` o churn cai de 562 para 439 (−123) em 07/2026; 552→407 em 04/2026; 611→457 em 01/2026; 524→397 em 10/2025. Ou seja, 22% a 26% dos "churns" do rótulo atual são pausa que o cliente já fez nos anos anteriores.
- Classificação no corte 07/2026: 3.756 churn, 1.720 ativos, 26 pausa sazonal (a pausa de silêncio longo é rara: quase todos os casos de 3 meses são do rótulo, não do silêncio de 6+ meses). Pela régua fixa de 6 meses seriam 3.932 churn: a janela por segmento tira 176 do churn.
- Janela por segmento: 12 meses em 14 segmentos (grains, sugarcane, construction, mobile, road, consumerproducts, powerplants, chemicals, lubricants, generators, fixedplant, preparation, personal, maritime) e 6 nos demais (mining, forestry, midstream e os de menos de 30 clientes). A janela de 12 em tantos segmentos vem de pausas longas que os clientes tiveram e retomaram (o percentil 75 do maior intervalo em 5 anos fica alto); **é um achado a validar, não uma régua para adotar sozinha**: sugestão de usar a janela por família da T148 onde houver de-para.

**Limites.** O M4 só ganhou o rótulo (o modelo não recebe a pausa esperada como atributo, para não mudar `NUMERICOS` e a auditoria XAI do [33](33_auditoria_xai_churn.md)); o backtest com `sazonal=True` (AUC/Brier) não foi rodado nesta tarefa. A região (R3) não entra: não há coluna de região na base. A tabela da T148 não casa com os equipamentos até o de-para de família existir.

**Para o Organizador (13 §1), linha pronta:** *D54 · Churn por segmento e sazonalidade (T141): sem amostra só é churn acima da janela do segmento e se não for pausa que o cliente já fez nos anos anteriores; "sem primeiro envio" fica à parte. Proposta a validar com o Caio/Icaro; no M4 é opção (`sazonal`), desligada por padrão.* ([37](37_reuniao_churn_aderencia_2026-12-02.md) §8).

**Testes (08/12, worktree, `ALS_PASTA_DADOS`):** `python -m pytest` = 850 passed, 2 failed, 10 skipped, 1 deselected. As falhas não vêm da T141: `test_serving[real]` (2, `alertas` real sem `data_corte`, já listadas no §6) e `test_layout_als` (logo `data/assets/logo_als.png` ausente no worktree, deselecionado). `tests/test_churn_janela.py` e `tests/test_churn.py` passam.

## 9. T143: piloto de aderência hierárquica (09/12/2026, R2)

**Medida.** Aderência = compartimentos coletados nos 12 meses antes do corte ÷ compartimentos cadastrados. Colheitadeira com 6 compartimentos e 1 coletado = 17%. Cada equipamento cai numa faixa: `parou` (0 coletado, churn de equipamento), `parcial` (0 < coletado < cadastrado, o corte de compartimento do churn progressivo, R1) ou `pleno`. A razão do recorte sai da soma dos compartimentos, nunca da média das linhas.

| Peça | Caminho |
|---|---|
| Regra (pandas puro) | `src/features/aderencia.py`: `equipamentos_do_cadastro` (cadastro real), `equipamentos_proxy` (sem cadastro, a conta do §5), `atribuir_entidade`, `escolher_piloto`, `tabela`, `resumo_piloto`, `sql_cadastro`, `sql_coleta` |
| Contrato e tabela | `ADERENCIA_HIERARQUICA` em `src/serving/contrato.py` (fora de `CONTRATOS`, como o diário): `aderencia_hierarquica` → tabela **`als_fc_aderencia_hierarquica`** (D27). Níveis `geral`, `cliente` (só o piloto), `familia` e `compartimento` (tipo). Passa no G4 (`validar`). **A tabela ainda não é gravada na Gold:** isso é a T152; hoje a saída é o parquet em `saida/aderencia/` |
| Medidas | `src/serving/medidas.py`, pasta "Aderência" (só no Python, `SO_PYTHON`; o semântico está congelado, D40): Aderência hierárquica, Compartimentos cadastrados, Compartimentos coletados, Equipamentos com corte parcial, Equipamentos parados (aderência). Recortes: total, cliente, família (`cliente \| família` no piloto), compartimento. Entram em `als_fc_medidas_consumo` quando a tabela existir na rodada (`consumo(t)` lê `aderencia_hierarquica`; sem ela nada muda) |
| Notebook do Fabric | `notebooks/50_dev/als_60_aderencia_hierarquica.py`; pacote `als_60_aderencia_hierarquica` (`python scripts/fabric_colar.py --todos`). Só leitura (`bronze_s360.compartimento` ativos, `equipamento.familia_equipamento_id`, nome do tipo em `tipo_compartimento_traducao`, amostras de 36 meses agregadas no Spark); grava só `saida/aderencia/` e imprime clientes como C01..C10 |
| Testes | `tests/test_aderencia.py` (11, sintéticos): 6 cadastrados e 1 coletado = 17%, coleta fora da janela não conta, equipamento parado segue no cliente, níveis somam o geral, escolha do piloto estável, proxy, contrato G4, medidas, SQL só de leitura, pacote e barreira |

**Grupo-piloto (escolha).** Os 10 clientes com mais compartimentos cadastrados em equipamentos de 2+ compartimentos (onde existe corte parcial), com ao menos 5 desses equipamentos; desempate pelo id, para a escolha não mudar entre rodadas. Por volume, não por segmento: a base local não tem família nem segmento por equipamento. A escolha é uma **proposta** para o Icaro e o Diego confirmarem (a ata diz "grupo de empresas/famílias com volume").

**Medido na base local (proxy, corte 01/10/2026, histórico 36 meses; `data/base/base_equipamento_mes.parquet`).** O "cadastrado" é o máximo coletado num mês, então **subestima** o denominador (compartimento nunca coletado não aparece) e a aderência real tende a ser menor.

| Recorte | Equipamentos | Compartimentos coletados ÷ cadastrados | Parados | Corte parcial | Plenos |
|---|---|---|---|---|---|
| Geral | 313.173 (110.699 com 2+) | 361.136 ÷ 700.512 = **51,6%** | 146.573 | 13.681 | 152.919 |
| Piloto (10 clientes) | 27.850 | 56.170 ÷ 115.216 = **48,8%** | | | |

| Cliente do piloto | Equipamentos | Aderência | Parados | Corte parcial | Plenos |
|---|---|---|---|---|---|
| C01 | 3.846 | 43,7% | 2.170 | 174 | 1.502 |
| C02 | 2.897 | 53,7% | 1.272 | 149 | 1.476 |
| C03 | 4.902 | 43,9% | 1.144 | **1.379** | 2.379 |
| C04 | 2.610 | 29,1% | 1.749 | 23 | 838 |
| C05 | 2.447 | 61,0% | 740 | 338 | 1.369 |
| C06 | 2.334 | 32,4% | 1.488 | 133 | 713 |
| C07 | 3.408 | 42,5% | 1.720 | 163 | 1.525 |
| C08 | 1.769 | 74,3% | 468 | 137 | 1.164 |
| C09 | 2.396 | 47,6% | 1.221 | 152 | 1.023 |
| C10 | 1.241 | 80,4% | 245 | 78 | 918 |

Leitura (fatos, sem opinião): a aderência do piloto (48,8%) fica perto da geral (51,6%), e a maior parte do que falta é equipamento que parou por inteiro (R1: churn de equipamento), não corte de compartimento. O C03 é a exceção: 1.379 equipamentos com corte parcial (28% dos seus equipamentos, contra 1% a 14% nos outros nove). Os códigos C01..C10 são ordem por volume nesta rodada, não identificam o cliente; a lista com as entidades fica em `data/` (fora do git, tem identificador de cliente).

**Falta no Fabric (usuário/Icaro):**

1. Colar e rodar o `als_60_aderencia_hierarquica` (pacote regerado com `python scripts/fabric_colar.py --todos`). Baixar `resumo.json`, `piloto_clientes.csv` e o parquet.
2. Com o cadastro real: por família e por tipo de compartimento. **A família do equipamento é o id (`familia_equipamento_id`, 515 valores)**, sem nome; o de-para com as 22 famílias da Calculadora é a T154. Até lá a família sai como id.
3. Confirmar o grupo-piloto (Icaro e Diego) e se o "cadastrado" é todo compartimento `ativo = 1` (aqui assumido) ou só os de equipamento ativo.
4. T152: gravar `als_fc_aderencia_hierarquica` na Gold, ligar as medidas ao `als_fc_medidas_consumo` e levar ao relatório com o filtro de segmento.

**Limites.** Não rodado no Fabric: o resultado com cadastro real (denominador completo) ainda não existe, só o proxy local. O ano de dados termina em set/2026. Sem segmento por equipamento, o piloto não abre por segmento. A janela de 12 meses não separa a sazonalidade (R3): equipamento de soja parado na entressafra aparece como `parou`; a regra da T141 (`pausa_sazonal`) ainda não está ligada aqui.

**Para o Organizador (13 §1), linha pronta:** *D55 · Aderência hierárquica (T143): compartimentos coletados nos 12 meses ÷ cadastrados, por equipamento, cliente, família e tipo de compartimento; piloto nos 10 clientes de maior volume com corte parcial possível (proposta a confirmar). Proxy local: geral 51,6%, piloto 48,8%, a maior parte do que falta é equipamento parado. Tabela `als_fc_aderencia_hierarquica` (contrato pronto, gravação na T152).* ([37](37_reuniao_churn_aderencia_2026-12-02.md) §9).

**Testes (09/12, worktree, `ALS_PASTA_DADOS`, `python -m pytest`, sem `test_layout_als`):** 872 passed, 3 failed, 10 skipped. As falhas não vêm da T143: `test_serving[real]` (2, já listadas no §6) e `test_backlog::test_toca_sem_espaco_dentro_do_caminho` (campo `Toca` de alguma tarefa do BACKLOG.md, que esta tarefa não editou). `tests/test_aderencia.py`, `test_medidas.py`, `test_contrato.py` e `test_fabric_colar.py` passam.

## 10. T144: alertas por exceção para CRM/S360 (09/12/2026, R5/R6)

**Desenho.** Alerta só quando passa do limite, por entidade (cliente), no máximo **70 por rodada** (~5% dos ~1.400 CNPJs ativos; R5). Código em `src/features/alertas_crm.py` (pandas puro, sem Fabric; `alertas.py` já existia, é o alerta de queda do dev), testes em `tests/test_alertas_crm.py` (6, sintéticos).

| Tipo | Dispara quando | Não dispara | Origem |
|---|---|---|---|
| `queda` | amostras dos últimos 3 meses caem ≥ 30% contra os **mesmos meses do ano anterior** (volume mínimo de 12 no ano anterior) | cliente sem ano anterior, volume baixo, `pausa_sazonal` (T141, entra como série `pausa`) | consumo mensal por entidade |
| `compartimento` | ≥ 3 equipamentos com corte parcial (0 < coletado < cadastrado), lista quantos compartimentos faltam | equipamento parado por inteiro (é churn de equipamento, R1) e pleno | T143 (`equipamentos_do_cadastro`) |
| `recuperacao` | cliente que estava em `queda` no corte anterior e voltou a ≥ 90% do patamar | — | corte anterior × atual |

Falha/intervenção (4º tipo da ata) **fica de fora**: depende de retorno de manutenção sem digitação (R7), que não existe ([37](37_reuniao_churn_aderencia_2026-12-02.md) §1).

**Prioridade e teto.** Prioridade = tamanho do desvio × volume do ano anterior (`queda`) ou compartimentos faltantes (`compartimento`); vira percentil dentro do tipo e os dois tipos concorrem pelos 70 lugares. Recuperação não conta no teto (é boa notícia, não fila de trabalho).

**Destino.** CRM (Zoho), na abertura da conta: o vendedor vê uma frase (`mensagem`) e o tipo, sem virar operador de cobrança (R5). Saída prevista `als_fc_alertas` (D27: prefixo `als_fc_*`), colunas `entidade, tipo, prioridade, valor, referencia, mensagem, rotulo`. **Não gravada nem enviada ao CRM**: a tabela depende da T152 (Gold) e a integração com o Zoho precisa de decisão do Caio (quem escreve no CRM e com que credencial). Nada foi feito no Fabric.

**ROI (R6), estimativa.** `roi_estimado(n)` = n × prob_evitar × R$ 30.000 (reparo de colhedora) contra n × R$ 50 (análise). Com a hipótese de 2% de reparo evitado por alerta de compartimento: 100 alertas = ganho R$ 60.000, custo R$ 5.000, ROI 11x. **A probabilidade de 2% é suposição minha para exercitar a conta, não dado**; o resultado sai sempre com o rótulo "ESTIMATIVA (benchmark, sem dado de falha/intervenção)" e as premissas ao lado. Público: gerente/diretoria, bloco no relatório executivo (fase futura).

**Falta (Icaro/Caio):** confirmar limites (30%, 3 meses, 12 amostras, 3 equipamentos, teto 70) com uma rodada real; calibrar a probabilidade do ROI; decidir o canal do CRM; ligar a `pausa` da T141 (`classificar`) e o cadastro real da T143 (hoje só proxy local); não rodado em base real nesta tarefa.

**Para o Organizador (13 §1), linha pronta:** *D56 · Alertas por exceção (T144): queda (3m × mesmo período do ano anterior, ≥30%), compartimento não monitorado (≥3 equipamentos com corte parcial) e recuperação, até 70 por rodada, destino CRM na abertura da conta; ROI sempre rotulado como estimativa. Código e testes prontos; tabela `als_fc_alertas` e envio ao CRM pendentes (T152, decisão do Caio).* ([37](37_reuniao_churn_aderencia_2026-12-02.md) §10).

**Testes (09/12, worktree, `ALS_PASTA_DADOS`, `python -m pytest`, sem `test_layout_als`):** 898 passed, 3 failed, 10 skipped. As falhas não vêm da T144: `test_serving[real]` (2, já listadas no §6) e `test_backlog::test_toca_sem_espaco_dentro_do_caminho` (já listada no §9). `tests/test_alertas_crm.py` (6) passa; `tests/test_alertas.py` (alerta do dev) segue intacto.

## 11. T152: churn progressivo e aderência na Gold e nos relatórios de consumo (09/12/2026, R1–R3)

**Regra (R1, R3).** Cada compartimento cadastrado e cada equipamento recebem a etapa da escada do churn progressivo no corte. A janela de silêncio vem da **família** (sazonalidade da Calculadora v9: 12 − meses de uso por ano + 3, entre 4 e 12; o bloco mais sazonal da família manda), senão do **segmento** (se informada), senão **6 meses** (régua do Forecast 27). Cliente em `pausa_sazonal` (T141) e compartimento nunca coletado ficam fora.

| Compartimento | Quando | Equipamento | Quando |
|---|---|---|---|
| `ativo` | amostra dentro da janela | `ativo` | tem compartimento ativo e nenhum cortado |
| `cortado` | fora da janela, com o equipamento ainda ativo (corte de compartimento) | `corte_compartimento` | ativo, com compartimento cortado |
| `parado` | o equipamento todo parou | `equipamento_parado` | nenhum compartimento ativo; o cliente ainda envia de outro |
| `pausa` | cliente em pausa sazonal | `cliente_parado` | o cliente não tem nenhum equipamento ativo |
| `nunca_coletado` | sem amostra no histórico (só no denominador da aderência) | `pausa_sazonal` / `nunca_coletado` | cliente em pausa sazonal / sem amostra |

A **aderência** (R2) vai junto: compartimentos com amostra nos 12 meses antes do corte ÷ cadastrados, pela soma (a mesma conta da T143).

| Peça | Caminho |
|---|---|
| Regra (pandas puro) | `src/models/churn.py`, seção "churn progressivo": `classificar_progressivo`, `tabela_progressivo`, `janelas_familia` (lê `specs/frequencia_coleta_familias.csv`), `compartimentos_proxy` (sem cadastro: o k-ésimo compartimento conta como coletado no último mês com k ou mais), `meses_desde` |
| Contrato e Gold | `CHURN_PROGRESSIVO` em `src/serving/contrato.py` (em `CONTRATOS_ADERENCIA`, fora do G4 mensal): arquivo `saida/aderencia/churn_progressivo.parquet`, tabela **`als_fc_churn_progressivo`** (D27). Níveis `total`, `segmento`, `familia` e `compartimento`; família e compartimento vêm por segmento (somáveis) e com `segmento = todos`. 22 colunas de contagem: clientes (reduzindo a coleta, com corte, com equipamento parado, parados), equipamentos por etapa, compartimentos por situação, cadastrados, coletados, `aderencia` e `compartimentos_janela_familia` (quanto usou a janela da família) |
| Gravação na Gold | `als_60_aderencia_hierarquica`, etapas A6–A7: com `gravar_gold` ligado e `schema_gold` (padrão `ds_forecast`), grava `als_fc_aderencia_hierarquica` e `als_fc_churn_progressivo` pelo `src/serving/gold.py` (replaceWhere por `data_corte`, só as aprovadas no G4). Segmento e pausa sazonal vêm do `resumo_cliente` da última rodada (`saida/` ou Gold); a janela da família vem do parâmetro `janelas_familia` (JSON `{familia_equipamento_id: meses}`) ou de `specs/` |
| Medidas | `src/serving/medidas.py`, pasta "Perda progressiva" (só no Python, `SO_PYTHON`): Equipamentos parados (perda progressiva), Equipamentos com compartimento cortado, Compartimentos cortados, Clientes reduzindo a coleta, Clientes parados (perda progressiva), nos recortes total, segmento, família e compartimento; e "Aderência hierárquica" por segmento. O `als_kpi_mensal` (als_50) lê `saida/aderencia/*.parquet` quando existem e as leva ao `als_fc_medidas_consumo`. O domínio `recorte` do contrato de medidas ganhou `cliente`, `familia` e `compartimento` (as medidas da T143 já usavam e o G4 as reprovaria) |
| Relatórios | `src/serving/perda_progressiva.py` (mesmos números nos dois). **Técnico:** seção "Perda progressiva: família, equipamento e compartimento" com a nota (números da rodada), a tabela por segmento e as 10 maiores famílias e tipos de compartimento. **Executivo:** seção própria com botões Família / Compartimento / Segmento; soma as linhas por segmento que passam no **filtro de segmento** (os outros filtros não se aplicam, a tabela não tem cliente, e a nota diz isso); o total vem da linha do segmento. Sem a tabela, os relatórios não mudam (teste antes/depois). Rótulos no glossário: perda progressiva, aderência, equipamentos parados, equipamentos com compartimento cortado, compartimentos cortados, clientes reduzindo a coleta |
| Testes | `tests/test_churn_progressivo.py` (18, sintéticos): escada compartimento → equipamento → cliente, janela da família salva o sazonal, janela do segmento, amostra no corte não conta, janelas da Calculadora, somas por segmento/família/compartimento, proxy, contrato e plano da Gold, medidas, glossário, técnico e executivo com e sem a tabela, `renderPerdaProg` no node (filtro de segmento), leitura da pasta e da Gold, notebook e pacote |

**Medido na base local (proxy, corte 01/10/2026, 36 meses; segmento do `resumo_cliente` de `resultados_0112_1949`, casado em 99,9% dos compartimentos; 62 s).** Sem cadastro, sem família e sem tipo de compartimento; janela de 6 meses em tudo (nenhuma família com de-para).

| Recorte | Resultado |
|---|---|
| Geral | 313.173 equipamentos, aderência 51,6% (361.136 ÷ 700.512, a mesma da T143) |
| Equipamentos | 102.367 ativos; 13.922 com compartimento cortado; **170.419 parados com o cliente ainda enviando**; 26.465 de clientes parados |
| Compartimentos | 248.969 ativos, 35.504 cortados, 416.039 parados |
| Clientes (2.994 com equipamento) | 1.275 reduzindo a coleta; 1.388 parados |
| Segmentos com mais corte de compartimento | Sugar cane 4.708 equipamentos (12.951 compartimentos), Construction 2.436, Grains 1.698, Mobile 1.145 |

Leitura (fatos): a perda maior é de equipamento inteiro (R1), não de compartimento: 170 mil equipamentos parados contra 14 mil com corte. Com a janela de 6 meses (em vez dos 12 da aderência), o corte parcial (13.922) fica perto dos 13.681 da T143. Sugar cane lidera o corte de compartimento, mas é o segmento sazonal da T156 (dez–mar em 43–60% da média): sem a janela da família, parte desse corte é entressafra. Nenhum cliente saiu em pausa sazonal porque o `resumo_cliente` local não tem a classe `pausa_sazonal` (a opção da T141 está desligada).

**Falta no Fabric (Rafael/Caio):**

1. Regerar o pacote (`python scripts/fabric_colar.py --todos`), colar e rodar o `als_60_aderencia_hierarquica` com `gravar_gold = 1`, depois de uma rodada mensal (precisa do `resumo_cliente`).
2. Conferir as duas tabelas novas na Gold e rodar o `als_kpi_mensal` e o relatório: as medidas e as seções aparecem sozinhas quando `saida/aderencia/` existe.
3. Quando a T154 preencher o de-para (`familia_equipamento_id` em `specs/frequencia_coleta_familias.csv`), passar `janelas_familia` (ou deixar o arquivo em `specs/`) e ver `compartimentos_janela_familia` subir.

**Limites.** Não rodado no Fabric. A família sai como id (sem nome) até a T154. A região (R3) não entra. A janela do segmento existe no código (`janelas_segmento`) mas o notebook não a calcula (a da T141 é um achado a validar). As medidas ficam no corte do `als_60`, que pode ser anterior ao da rodada mensal (o notebook imprime o corte).

**Testes (09/12, worktree, `ALS_PASTA_DADOS`).** Suítes afetadas (`test_churn_progressivo`, `test_aderencia`, `test_fabric_colar`, `test_fabric_guard`, `test_relatorio_executivo`, `test_churn_segmento`, `test_churn`, `test_gold`, `test_t136_linguagem`, `test_qualidade_relatorios`): 192 passed, 2 failed, 2 skipped; as 2 falhas eram desta tarefa e foram corrigidas (o teste da T143 proibia `saveAsTable` no pacote do `als_60`, que agora grava a Gold pelo `gold.py`, conferido pela barreira; e o pacote mensal passou de 44 para 45 células com o `perda_progressiva.py`, teto do teste em 46); depois disso, os 2 testes e os 18 novos passam. `test_medidas` e `test_contrato` passaram (52). A suíte completa (`python -m pytest`) **não terminou**: o Claude Code a parou por falta de memória na máquina (ia em ~55%, com 2 falhas ainda sem nome, provavelmente as já conhecidas `test_serving[real]`); precisa ser rodada na integração. Pacote regerado com `python scripts/fabric_colar.py --todos` (`als_60_aderencia_hierarquica`: 38 células). JavaScript conferido com `node --check` e o `renderPerdaProg` executado no node.

**Para o Organizador (13 §1), linha pronta:** *D58 · Churn progressivo (T152): cada compartimento e equipamento ganha a etapa da escada (ativo, compartimento cortado, equipamento parado, cliente parado; pausa sazonal e nunca coletado fora), com a janela da família (Calculadora v9) ou 6 meses; tabela `als_fc_churn_progressivo` e `als_fc_aderencia_hierarquica` gravadas pelo `als_60`, medidas "Perda progressiva" e seção nos relatórios técnico e executivo de consumo (executivo: filtro de segmento). Proxy local: 170 mil equipamentos parados × 14 mil com corte de compartimento.* ([37](37_reuniao_churn_aderencia_2026-12-02.md) §11).

## 12. T156: sazonalidade por segmento no consumo real × meses de uso da Calculadora (09/12/2026, R3)

**O que é.** `indice_sazonal()` (`src/features/sazonalidade.py`) lê `base/base_cliente_mes.parquet`, soma as amostras do segmento em cada um dos **36 meses finais (out/2023 a set/2026)** e dá, por mês de calendário, o índice = média do mês ÷ média geral (1,0 = mês típico). `indice_ajustado` repete a conta sem a tendência linear. `sazonal_real` = algum mês < 0,70. `confiavel` = pelo menos 20 clientes e 5.000 amostras nos 36 meses (31 segmentos normalizados, 18 confiáveis). Saída só com agregados: [specs/sazonalidade_segmento.csv](../specs/sazonalidade_segmento.csv) (372 linhas: segmento, mês, índice, índice ajustado, nº de clientes com amostra, amostras, `sazonal_real`, `confiavel`) e [specs/sazonalidade_cruzamento.csv](../specs/sazonalidade_cruzamento.csv). Regerar: `python -m src.features.sazonalidade` (`ALS_PASTA_DADOS` no worktree). Segmento vazio, `-` e `--` viram `sem_segmento`; 4 grafias duplicadas foram unidas.

**Resultado (segmentos confiáveis).**
- **Cana (Sugar cane) é o único fortemente sazonal:** jan 0,43, fev 0,44, mar 0,56, dez 0,60; abr 0,86; mai a nov 1,15 a 1,47 (pico em out). Quatro meses fracos, cerca de **31% das amostras dos 36 meses** (864 mil de 2,8 mi no total do arquivo). Sem tendência o desenho é o mesmo (jan 0,41, dez 0,56).
- **Todos os outros ficam acima de 0,70, menos dois pequenos:** Grãos (Grains) 0,70 em dez (0,7044; 0,75 sem tendência) e 0,85 em jan e nov; Construção 0,77 (dez) a 1,20 (jul a set); Ferrovia, Mobile, Estradas, Geradores, Lubrificantes entre 0,77 e 1,27. Fora do limite: Consumer products (0,58 em fev; 5,8 mil amostras) e Fixed Plant (0,69 em dez; 49,6 mil), ambos sem família na Calculadora e com queda de um mês só (fim de ano), não tratados como sazonais para a janela.
- **Sem segmento (480 mil amostras):** 0,87 a 1,10, contínuo.

**Cruzamento com a Calculadora** (v9; setor do segmento pela convenção do [38](38_calculadora_v9_bianca.md) §3; no Agro, só as famílias da cultura: cana = "CANA", grãos = trator de pneu, colheitadeira e pulverizador; "sazonal" na Calculadora = metade ou mais das famílias com meses de uso < 12):

| Segmento | Real | Calculadora (meses de uso) | Resultado |
|---|---|---|---|
| Cana | sazonal (4 meses < 0,70) | Colhedora de cana 9 (Caminhões cana 12) | **Concordam.** 9 meses de uso = 3 de pausa; o real tem 4 fracos (dez a mar) e abril em 0,86 |
| Grãos | quase contínuo (mín. 0,70 em dez) | trator de pneu 3 a 7, colheitadeira 6, pulverizador 9 | **Não concordam.** A Calculadora tem 3 a 9 meses de uso por máquina; o agregado cai só 14 a 30% em dez/jan. Explicação provável (hipótese): os clientes de grãos têm frotas mistas, culturas e safras defasadas, e o cliente soma a atividade de várias máquinas |
| Construção, Preparação, Cimento e Agregados | contínuo (mín. 0,73 a 0,89) | 41% das famílias sazonais (só Caminhões e Plataformas, 9 meses); Pá, Retro, Motoniveladora 12 | **Concordam** (contínuo) |
| Florestal (Pulp and Paper) | contínuo; 0,70 em jun | Harvester 9, Forwarder 3 a 9, Skidder 6, Feller 7 | Segmento não confiável no mapa (Celulose é indústria, não colheita): sem comparação |
| Algodão (Cotton) | sem amostras suficientes (2,1 mil) | Cotton picker sem uso informado | Sem comparação |
| Demais (Mobile, Ferrovia, Lubrificantes etc.) | contínuo | não há na Calculadora | Sem Calculadora: janela pelo real |

**Regra padrão (`aplicar_regra_padrao`).** (1) Meses de uso vazio ou 0 na planilha = **12 (contínuo)**: `meses_uso_efetivo`; só é sazonal quem tem 0 < meses < 12 informado. (2) Linha **`sem_uso_informado`** (70 linhas) nunca vira "não coleta": `coletas_ano_efetivo` fica vazio (desconhecido), não 0, e a janela cai para a do segmento (real) ou para 6 meses. (3) **Janela de churn por segmento, o que já dá para usar:** segmento com `sazonal_real` e confiável (hoje só **cana**): usar a pausa esperada dos meses < 0,70 (dez a mar) além da janela de 6 meses; segmento sem sazonalidade medida: 6 meses (régua do Forecast 27) ou a janela calibrada da T141; família com meses informados: `12 − meses + 3` (T152). Grãos fica contínuo no agregado (a sazonalidade por cliente/máquina continua com a `pausa_esperada` da T141, que olha o histórico do próprio cliente).

**Limites.** O índice é do agregado do segmento, não do cliente: cliente de grãos pode ter pausa longa mesmo com o segmento estável. 36 meses = 3 observações por mês (ruído em segmento pequeno, por isso o filtro `confiavel`). A região (R3) não entra. Não altera relatório nem Gold. Testes: `tests/test_sazonalidade.py` (9, série sintética).
