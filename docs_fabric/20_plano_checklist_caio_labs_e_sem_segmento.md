# 20 · Plano: checklist do Caio, laboratórios fora do Brasil e investigação do `sem_segmento` (Bloco H)

Escrito em 12/11/2026 a partir do checklist que o Caio passou ao Rafael e do pedido de investigar os clientes sem segmento. Escrito de propósito em linguagem simples: cada item diz **o quê**, **por quê** e **como saberemos que acabou**. Tarefas T48–T57 no [BACKLOG](../BACKLOG.md), Bloco H. Contexto: [19](19_leitura_dos_resultados_e_melhorias.md) (1ª execução no Fabric) e [17](17_plano_operacao_sem_licenca.md) (pedido ao Caio).

## 1. O checklist do Caio, item por item

| # | O que o Caio listou | Estado | O que fazer | Tarefa |
|---|---|---|---|---|
| 1 | **2 notebooks** | ✅ feito (marcado com "x") | Conferir quais são. Os dois do pedido de 05/11 são `als_49_diagnostico` e `als_kpi_completo`. O `als_kpi_backtest` (T41) e o diagnóstico novo de segmento e laboratórios (§3 e §4) ainda precisam de itens: perguntar se ele cria ou se vira célula de um notebook existente | T55 |
| 2 | **2 modelos semânticos** | ⏳ pendente | Confirmar **quais dois**. Hipótese: um de consumo (KPI 1) e um de vendas (KPI 2); a outra leitura possível é um de desenvolvimento e um de produção. A pasta TMDL do consumo já existe (T34); a de vendas ainda não | T55, T35 |
| 3 | **Ordem de compra** | ❓ sem detalhe | Não sabemos do que se trata (licença Pro/PPU dos leitores? capacidade? outra coisa?). Perguntar ao Caio antes de planejar. Se for licença dos leitores, é o mesmo ponto do pedido de 05/11 (item 4) | T55 |
| 4 | **O modelo reconhecer os laboratórios, do Brasil e de fora, com os campos principais** | 🆕 novo requisito | Ver §3. Desde 24/11 o pipeline lê `laboratorio_id` (mix por cliente em `saida/mix_laboratorio.parquet`); nome e país na T52 | T52, T53, T54 |
| 5 | **Labs principais:** Chile, México, Tchéquia, Turquia e 4 do Brasil | 🆕 | São 8 laboratórios. Os nomes dos 4 do Brasil ainda faltam (T52 acha na tabela `laboratorio`) | T52 |
| 6 | **Colocar as tabelas criadas no lakehouse** | ⚠️ conflita com D13 | A regra vigente (D13, resposta do Caio em 28/10) é só tabela temporária e arquivos em `Files/`. Esta linha sugere que ele agora quer tabelas persistidas. Tratar como **pedido de confirmação**: pedir a resposta por escrito, e só então liberar. Enquanto isso, deixar a persistência pronta e **desligada** | T55, T56 |
| 7 | **Falar de forma mais didática para o pessoal** | 🆕 | Guia curto e relatório com "como ler", sem nome de função. Ver §5 | T57 |

Efeito sobre decisões já tomadas: o item 6, se confirmado, **responde a T26** (`als_dev_*` para DirectLake) e reabre D14 (Import × DirectLake). O item 4 não reintroduz TAT: o laboratório entra só como **dimensão** (onde a amostra foi processada), sem prazos de entrega (D1).

## 2. Ordem sugerida

```text
Hoje        T55 (mensagem ao Caio)  ─┬─ T48 (sem_segmento, local, sem Fabric)
                                      └─ T57 (guia didático)
Em seguida  T52 (labs no Fabric) ──► T49 (segmento no Fabric, cruza com lab) ──► T50 (segmento final)
Depois      T53 (campos de lab nas saídas) ──► T54 (previsão por lab) ; T51 (lista ao negócio) ; T56 (tabelas, se o Caio confirmar)
```

T48 e T57 não dependem de nada e podem andar hoje. T52 e T49 precisam de uma rodada no Fabric (por colagem, como o T40).

## 3. Laboratórios: o que sabemos e o que medir

**O que já está nos dados** (dicionário [08](08_dicionario_de_dados_discovery.md)):
- `amostra.laboratorio_id` diz onde a amostra foi processada.
- `laboratorio` tem `nome`, `endereco_id`, `operacao_id`, `time_zone` e prazos. O **fuso** e o endereço dão o país quando o nome não basta.
- `cliente` tem `operacao_id`, `estrangeiro_na_operacao`, `currency` e `idioma_interpretacao`.
- `amostra` tem `valor_servico_moeda`, então a moeda existe por amostra.

**O que falta:** o pipeline não lê `laboratorio_id` (as fontes de `src/pipeline/dev.py` pegam `id, cliente_id, compartimento_id, data_coleta, data_entrada_laboratorio, excluido`). Ou seja, hoje o modelo não sabe de que laboratório veio cada amostra e **não sabemos se os laboratórios de fora estão entrando na base**.

**Atualização 24/11/2026:** a lacuna era só de projeção (nenhuma decisão contra). `laboratorio_id` entrou na `v_als_src_amostra` e no agrupamento da `v_als_amostras_mes` (coluna `laboratorio`), sem mudar o total por cliente/equipamento × mês (teste `test_laboratorio_abre_a_contagem_sem_mudar_a_serie`). O `als_kpi_completo` grava `saida/mix_laboratorio.parquet` (cliente × laboratório, 12 meses: amostras, participação, principal; nulo vira `sem_laboratorio`), função `src/pipeline/laboratorio.py` (`dev.mix_laboratorio`). O laboratório principal vai para o `als_fc_resumo_cliente` (T72). Nome e país continuam na T52/T53; o contrato das outras tabelas Gold não muda até a T53. **Exige colar o pacote de novo** (`python scripts/fabric_colar.py`).

**Risco principal:** a ponte entre as fontes é o CNPJ e o código do ERP, que existem para clientes do Brasil. Cliente do Chile, México, Tchéquia ou Turquia pode não casar com o Zoho nem com o Protheus. Isso pode estar **dentro do `sem_segmento`** (ver §4, hipótese S1) e, no KPI 2, o faturamento pode estar em outra moeda ou em outro sistema.

**Campos principais que as saídas devem ter** (proposta, a validar no T52):

| Campo | De onde vem | Para quê |
|---|---|---|
| `laboratorio_id`, `laboratorio_nome` | `amostra` × `laboratorio` | Filtrar e somar por laboratório |
| `pais` | fuso/endereço do laboratório | Ler Brasil × exterior |
| `grupo_lab` | tabela de 8 principais + "outros" | Chile, México, Tchéquia, Turquia, 4 do Brasil |
| `moeda` | `cliente.currency` / `valor_servico_moeda` | KPI 2 não somar real com peso |
| `lab_principal` (sim/não) | tabela de 8 principais | Foco do relatório |

**Passos**
1. **T52 (descobrir):** listar os laboratórios, amostras por laboratório e mês (36 meses), % de amostras sem laboratório, país de cada um, e quantos clientes **só** aparecem em laboratório de fora. Saída: tabela dos 8 principais confirmada com o Caio (nomes dos 4 do Brasil).
2. **T53 (campos):** ler `laboratorio_id` nas fontes, acrescentar as colunas acima ao contrato (G4), ao relatório, ao dashboard e ao TMDL, e um filtro por laboratório. Testes com dados sintéticos de 2 países.
3. **T54 (previsão):** nível **laboratório** (soma dos clientes de cada lab) além de segmento, cliente e equipamento, com backtest por laboratório e capacidade de comparar Brasil × exterior. KPI 1 primeiro; moeda do KPI 2 só depois.

**Pronto quando:** as 8 labs aparecem no relatório com amostras 12m e previsão 3m; a soma dos laboratórios fecha com o total (sem amostra perdida); toda amostra sem laboratório está contada em "sem laboratório" e quantificada.

## 4. Investigação do `sem_segmento`

**O problema em uma frase:** quase metade dos clientes não tem segmento, e isso atrapalha a leitura por segmento, o benchmark do potencial e os alertas.

**O que já se mediu** (base local, 12 meses até set/2026, corte em 01/10; números agregados, sem nomes porque o repositório é público):

| Medida | Valor |
|---|---|
| Clientes (entidades) com consumo | 1.996 |
| Sem segmento | **908 (45,5%)** |
| Amostras desses clientes | **154,9 mil de 907,0 mil (17,1%)**, o 2º maior grupo depois de Sugar cane (198,9 mil) |
| Concentração | os **10 maiores** têm 48% do volume do grupo, os **50 maiores 78%** (≈ 13% de todas as amostras), os **100 maiores 89%** e os **144 com 100 amostras ou mais, 93%** |
| Contas Zoho sem segmento | 3.238 de 9.843 (**33%**) vazias, mais 227 só com traço |
| Contas Zoho sem ERP ID / sem CNPJ | 1.824 / 1.776 |
| Na 1ª execução no Fabric | 18% da previsão e 31% dos alertas (86 de 280) |
| Impacto no potencial | % Achieved de 117% (realizado maior que o potencial): frota cadastrada pequena para o volume |

**Leitura:** o problema é **concentrado**. Resolver à mão uma lista de 50 a 144 clientes tira de 78% a 93% do volume do `sem_segmento`. Não precisa de modelo para a maior parte.

**Por que está sem segmento (funil de causas, a medir no T48).** Cada cliente sem segmento cai em **uma** causa, na ordem:

| Causa | Como reconhecer | Hipótese |
|---|---|---|
| C1. Não casa com nenhuma conta do Zoho | sem linha no Zoho pela chave CNPJ/ERP ID | **S1:** cliente de fora do Brasil ou cadastro só no S360 |
| C2. Casa, mas o segmento está vazio ou é traço | Zoho com `segmento` nulo, `-` ou `--` | **S2:** campo não preenchido (1 em cada 3 contas) |
| C3. Casa e tem texto fora da lista | valor que não existe no Customer Status (ruído de digitação) | **S3:** padronização |
| C4. Várias contas do mesmo cliente com segmentos diferentes | grupo com conflito | regra de desempate hoje: o mais frequente |
| C5. Há outro campo preenchido | `segmentacao_cliente`, `setor`, `classificacao` (Zoho) ou `seguimento_cliente_id`, `setor_cliente_id`, `mercado_cliente_id`, `grupo_clientes_id` (S360) | **S4:** herdar de campo vizinho ou do grupo |

**Fontes para completar** (da mais segura para a menos segura; nenhuma altera dado de origem):

1. Outro campo do Zoho (`segmentacao_cliente`, `setor`, `classificacao`).
2. Planilha Customer Status (já tem segmento para parte dos clientes).
3. S360: `seguimento_cliente_id`, `setor_cliente_id`, `mercado_cliente_id` (precisa da tabela de nomes desses códigos).
4. Grupo: outro cliente do mesmo grupo (`grupo_clientes_id`, Protheus/Zoho) com segmento.
5. **Inferência pela frota** (última opção): o tipo de equipamento sugere o segmento (ex.: muito trator e colhedora, cana). Marcado como `inferido`, nunca tratado como cadastro.
6. Cadastro manual no Zoho pelo time comercial, a partir de uma lista dos maiores (T51).

**Como fica no dado:** nova coluna `segmento_origem` (`zoho`, `outro_campo_zoho`, `planilha`, `s360`, `grupo`, `inferido`, `sem_segmento`) ao lado do `segmento`. O relatório mostra quanto vem de cada origem, e o que é `inferido` aparece marcado. O Zoho **não é alterado**: a correção de cadastro é pedido ao negócio.

**Passos**
1. **T48 (local, sem Fabric):** montar o funil C1–C5 sobre `data/base` e `data/planilhas`, com a tabela por faixa de volume e a lista (só local, fora do git) dos maiores. Criar `src/pipeline/segmento.py` com testes.
2. **T49 (Fabric):** ler as colunas candidatas do S360 e do Zoho, cruzar com laboratório e país (testa S1) e trazer os números por colagem.
3. **T50 (código):** `segmento_final` + `segmento_origem` aplicados em `series_mensais`, potencial e alertas, medindo antes e depois (% sem segmento, WAPE por segmento, % Achieved).
4. **T51 (negócio):** lista dos maiores sem segmento para o Zoho e pauta com o time (qual regra de herança aceitam).

**Meta proposta (a validar com o time):** `sem_segmento` ≤ 5% das amostras de 12 meses (hoje 17,1%), com origem registrada para todo cliente. **Pronto quando:** funil medido e registrado, regra de herança decidida, números antes/depois no [16](16_decisao_modelos.md) §6 e lista entregue ao negócio.

## 5. Falar de forma didática

Combinado com o pedido do Caio de explicar para "o pessoal" (quem não é de dados). Regras de escrita para tudo que sair daqui:

- Uma ideia por frase; número sempre ao lado de uma comparação ("84% do que a frota comportaria").
- Sem nome de função, tabela ou sigla sem explicar. Termos fixos: **consumo real** (o que foi analisado), **potencial** (o que a frota comportaria), **% Achieved** (real ÷ potencial), **faixa** (de p10 a p90: "o mais provável fica aqui"), **alerta** (queda acima de 20% contra o mesmo mês do ano passado).
- Cada seção termina em "o que fazer com isso".

| Entrega | Conteúdo | Tarefa |
|---|---|---|
| `docs_fabric/21_guia_didatico_para_o_time.md` | 1 página: o que o projeto prevê, como ler cada número, o que **não** mostra, perguntas frequentes (por que a previsão repete o ano passado? o que é sem segmento? por que o laboratório do Chile aparece?) | T57 |
| Caixa "Como ler" no relatório do notebook | 5 linhas no topo, geradas junto com o relatório | T57 |
| Mensagem curta ao Caio e ao time | Estado do checklist, em 5 linhas | T55 |

## 6. Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| Cliente de fora não casa com Zoho/Protheus | some do KPI 2 e entra em `sem_segmento` | T52 mede; tratar com chave do S360 (`cliente_id`) para o KPI 1 |
| Laboratório sem país claro | filtro por país errado | país por fuso e endereço, confirmado com o Caio |
| Persistir tabelas contra D13 | descumprir a regra de 28/10 | só com confirmação por escrito; padrão **desligado** (T56) |
| Segmento `inferido` virar "verdade" | decisão comercial errada | marcado em toda saída; fora do potencial até validação |
| Dado de cliente no repositório público | vazamento | listas e nomes só em `data/` e no relatório do notebook; no git só agregados |
| "Ordem de compra" sem entendimento | atraso em algo bloqueante | perguntar já (T55) |
