# 28 · Passo a passo até a entrega (qui 03/12/2026): o que rodar no Fabric, tabelas, schema, semântico e automação

> **Substituído em 26/11/2026 pelo [29](29_plano_vigente_entrega_03-12.md) (D38):** 3 notebooks (mensal único), schema `ds_forecast`, SharePoint verificado na documentação da Microsoft. Correções de fato feitas no 29 §1: o `refresh_dataset` já existe no diário; a checagem HTML × Gold não existe. Este doc fica como histórico.

> Escrito em 25/11/2026 (quarta). Operacionaliza o [26](26_entrega_final_relatorios.md) §6 em forma de checklist: quem faz cada coisa, em qual notebook, com quais parâmetros e como saber que deu certo. Não muda escopo nem prazo; o plano vigente continua sendo o 26 (D35, D36).
>
> Written for: Rafael (dono do código e da conferência) e Caio (dono dos itens do Fabric).

---

## 0. Resumo em 8 linhas

1. **Você não cria tabelas à mão.** Os notebooks gravam as tabelas `als_fc_*` no schema Gold, quando recebem `gravar_gold = True` e `schema_gold = <nome>`.
2. **O que bloqueia tudo é o nome do schema Gold (D31).** Sem ele nada é gravado, e o DirectLake não tem o que ler. Vai para o Encontro 1 (qui 26/11), com a resposta **por escrito** (regra do AGENTS: lakehouse, schema e política de gravação confirmados antes de gravar).
3. **Ordem de gravação fixa:** backtest → `als_kpi_completo` → `als_kpi_vendas` → `als_kpi_diario`. Só depois, criar os semânticos.
4. **Semânticos:** eu gero o pacote (`semantico_pacote.py --schema <nome>`); o Caio roda `verificar_gold.py` e só cria o item que der **PRONTO**.
5. **`als_vendas` depende da T60** (previsão de vendas, `als_fc_forecast_vendas`). Sem ela, o `als_vendas` não sai completo.
6. **Automação diária depende do Caio agendar o `als_kpi_diario` depois da carga da Silver.** Eu deixo o diário pronto para rodar sozinho (4 HTML e checagem interna), mas o agendamento, o refresh dos semânticos e a cópia para o SharePoint são dele.
7. **Lacunas de código que eu fecho antes de quinta:** `refresh_dataset` não existe no repositório (T90); o diário gera só o executivo de consumo; falta o técnico de consumo, os de vendas (T89) e a checagem que compara os HTML com a Gold.
8. **Se o SharePoint ou o agendamento não saírem até quinta:** os 4 HTML ficam em `Files/als_oilmodel/saida/relatorios/` com o link do OneLake, e a publicação segue depois (contingência do 26 §8).

---

## 1. Quem faz o quê

| Atividade | Rafael (eu com você) | Caio | Observação |
|---|---|---|---|
| Responder o nome do schema Gold, o lakehouse e a política de gravação, por escrito | pede | **responde** | Gate de tudo (D31; T71 precisa de confirmação escrita) |
| Criar o schema `<schema_gold>` em `LakehouseOel` | — | **faz** | Só Tables/ do schema; nenhuma tabela manual |
| Criar/colar notebooks `als_kpi_backtest`, `als_kpi_completo`, `als_kpi_vendas`, `als_kpi_diario` | regera o pacote (`fabric_colar.py`) | **cria** e cola/importa | Pacote em `dist/colar/` |
| Rodar os notebooks com `gravar_gold = True` | confere a saída (`conferir_saida.py`) | **roda** | Parâmetros na §3 |
| Rodar `verificar_gold.py` e criar `als_consumo` e `als_vendas` | gera o pacote (`semantico_pacote.py`) | **cria os itens** e faz o reframe | Roteiro em `dist/semantico/roteiro_caio.md` |
| Agendar `als_kpi_diario` (diário), `als_kpi_completo` e `als_kpi_vendas` (dia 1) | deixa o horário e a ordem no roteiro | **agenda** | Depois da carga da Silver (D33) |
| Refresh dos dois semânticos depois da gravação | implementa o passo (T90) se o notebook puder | **agenda** ou faz no serviço | Fallback descrito na §6 |
| Cópia dos 4 HTML para o SharePoint (T83) | define o caminho e a conferência | **configura** e faz teste | Decisão de fluxo pendente |
| Código, testes, relatórios, checagem interna | **faz** | revisa | — |
| Aceite (T91) | **confere** com `conferir_saida.py` e a §7 | aceita | Qui 03/12 |

---

## 2. Gate: antes de gravar qualquer tabela

Não rode nenhum notebook com `gravar_gold = True` até estas três coisas estarem por escrito (mensagem do Caio, ata ou e-mail):

- [ ] **Schema Gold**: o nome. Ex.: `als_gold`. Sugestão do Rafael: `als_gold`, para deixar claro que é de KPI e não de bronze/silver.
- [ ] **Lakehouse**: `LakehouseOel`, confirmado.
- [ ] **Política de gravação**: `replaceWhere` por `data_corte` (append por corte, D27), ou sobrescrita completa. Hoje o código faz append por `data_corte`; confirmar.

Enquanto isso não estiver confirmado, os notebooks rodam **sem** `gravar_gold` (só gravam `Files/als_oilmodel/saida/`, que já é permitido). Isso mantém a previsão e os HTML andando.

**Mensagem pronta para o Caio (Encontro 1):**

> Caio, para gravar a Gold `als_fc_*` preciso de três confirmações por escrito:
> 1. **Nome do schema Gold** no `LakehouseOel` (sugiro `als_gold`). Você cria o schema, sem tabelas.
> 2. **Política de gravação**: append por data de corte com replaceWhere (como está no código) ou sobrescrita?
> 3. **Quem agenda** o `als_kpi_diario` depois da carga da Silver, e o horário.
>
> Com isso, você roda o `als_kpi_completo` e o `als_kpi_vendas` com `gravar_gold` ligado. Antes, preciso também saber: **a "ordem de compra"** (M6, opcional agora) e **se o SharePoint aceita um usuário de serviço ou se você copia**.

---

## 3. Tabelas e schema

### 3.1 Tabelas que o semântico exige (`python -m src.serving.semantico.gerar --listar`)

| Semântico | Tabela Gold (`<schema_gold>.als_fc_*`) | Notebook que grava | Estado hoje |
|---|---|---|---|
| `als_consumo` | `forecast_consumo` | `als_kpi_completo` | código pronto; roda com gravar_gold |
| `als_consumo` | `pct_achieved` | `als_kpi_completo` | código pronto |
| `als_consumo` | `alertas` | `als_kpi_completo` | código pronto |
| `als_consumo` | `resumo_cliente` | `als_kpi_completo` | código pronto (T72) |
| `als_consumo` | `cenarios` | `als_kpi_completo` / registro de cenário | **confirmar** (T78 congelada); se não existir, o semântico sai sem essa tabela |
| `als_consumo` | `backtest_metricas` | `als_kpi_backtest` / `als_kpi_completo` | rodar o backtest antes |
| `als_consumo` | `acompanhamento_diario` | `als_kpi_diario` | pronto (T81) |
| ambos | `dim_entidade`, `dim_cliente`, `dim_segmento`, `dim_periodo` | `als_kpi_completo` (1ª gravação) | gravam uma vez; o `als_kpi_vendas` depende delas |
| `als_vendas` | `vendas_mensal` | `als_kpi_vendas` | pronto (T85) |
| `als_vendas` | `vendas_parametros` | `als_kpi_vendas` | pronto (T85) |
| `als_vendas` | `vendas_classes` | `als_kpi_vendas` | pronto (T85) |
| `als_vendas` | `forecast_vendas` | `als_kpi_vendas` com o código da **T60** | **bloqueia `als_vendas` completo** (T60 é de quarta a sexta) |
| `als_vendas` | `vendas_diario` | `als_kpi_diario` | **T90**, ainda não existe |
| ambos | `backtest_metricas` | a mesma tabela (coluna `kpi`) | uma só |

> Atenção: a lista 3.1 é a de `gerar --listar` (inclui `cenarios` e `forecast_vendas`). Se `cenarios` não for gravada, eu corto do semântico com o Caio, e não deixo o item com tabela sem fonte (D36).

### 3.2 Schema

- O schema **não é criado pelo notebook**. O Caio cria `<schema_gold>` em `LakehouseOel` (Tables/).
- Nomes de tabela: todos com prefixo `als_fc_*` (D27). O `fabric_guard.py` bloqueia qualquer outro.
- Ninguém cria tabela manual. Se uma tabela faltar, a causa é uma célula não rodada com `gravar_gold`.

### 3.3 Como conferir que a Gold existe

Caio cola `dist/semantico/verificar_gold.py` numa célula (lakehouse anexado) e roda. Ele imprime, por modelo, **PRONTO** ou **NÃO PRONTO** com a tabela e a coluna que faltam. É só leitura.

---

## 4. O que rodar no Fabric, em ordem

Parâmetros comuns: `lakehouse = LakehouseOel`, `schema_gold = <nome>`, `gravar_gold = True` (só depois do gate da §2).

| Ordem | Quando | Notebook | Parâmetros | Sucesso = |
|---|---|---|---|---|
| 0 | quando puder | `als_49_diagnostico` (se ainda não rodou na versão atual) | — | `RESUMO: n OK, 0 FALHA` |
| 1 | quando puder | `als_kpi_backtest` (`niveis` já rodados com T41) | — | `backtest` atualizado em `saida/backtest/` |
| 2 | **já (25/11)** | `als_kpi_completo` (34 células; país e laboratório, T53) | `gravar_gold = True`, `schema_gold` | G4 aprovado; log `amostras 12m por país` bate com a consulta 8 do 27; `als_fc_*` gravadas, inclusive `als_fc_mix_laboratorio`; `saida/relatorios/consumo_tecnico.html` e `consumo_executivo.html` (filtro de país) |
| 3 | **já, depois do 2** | `als_kpi_vendas` (28 células; T59 + forecast da T60 + R3/R4) | `gravar_gold = True`, `schema_gold`; `horizonte_forecast = 12` | H1 e H2 impressos; `als_fc_vendas_mensal`, `_parametros`, `_classes` e `als_fc_forecast_vendas` gravadas; `saida/relatorios/vendas_executivo.html` e `vendas_tecnico.html` |
| 4 | **já, depois do 3**; depois agendado diário | `als_kpi_diario` (32 células; T81 + T90) | `gravar_gold = True`, `schema_gold` | `als_fc_acompanhamento_diario` gravada; os **4 HTML** em `saida/relatorios/` (executivos com o mês corrente, inclusive o faturado no mês); pedido de *reframe* de `als_consumo` e `als_vendas` (aviso, sem erro, se os itens ainda não existirem) |

Os 4 relatórios finais ficam em `Files/als_oilmodel/saida/relatorios/`: `consumo_executivo.html`, `consumo_tecnico.html`, `vendas_executivo.html` e `vendas_tecnico.html`. Sem `gravar_gold` (schema ainda não informado), os três notebooks rodam do mesmo jeito e leem/gravam só os parquets de `saida/`.

Depois de cada execução, baixe ou copie a saída e rode `python scripts/conferir_saida.py`. Não avance para o próximo passo com `REVISAR` ou `G4 reprovado`.

> Se o `als_kpi_vendas` falhar ou atrasar na quinta (risco do 26 §8): rode sem `gravar_gold` e siga com a previsão de vendas por consumo × R$/amostra. Mesmo assim, o `als_vendas` fica para depois da T60.

---

## 5. Modelo semântico: como fazer

### 5.1 Você (Rafael), local

1. `python -m src.serving.semantico.gerar --listar`: confira as tabelas.
2. `python scripts/semantico_pacote.py --schema <nome>`: gera `dist/semantico/` (fora do git) com:
   - `als_consumo_directlake.SemanticModel/` e `als_vendas_directlake.SemanticModel/` (DirectLake, schema já preenchido);
   - `als_consumo.SemanticModel/` e `als_vendas.SemanticModel/` (Import, contingência);
   - `prep_ai/`, `verificar_gold.py`, `conferencia_dax.md`, `roteiro_caio.md`.
3. Envie ao Caio a pasta `dist/semantico/` (Teams ou OneDrive; sem segredo, sem endpoint no git).

Regerar sempre que a Gold mudar de forma (ex.: depois da T60 e do schema final).

### 5.2 Caio, no Fabric (ordem do `roteiro_caio.md`)

1. Gold pronta (§3): `verificar_gold.py` imprime **PRONTO** para `als_consumo` e para `als_vendas`. Se `als_vendas` der `NÃO PRONTO` por `forecast_vendas`, **não crie o item**; espere a T60.
2. Abrir o TMDL `*_directlake` no Power BI Desktop ou no Tabular Editor. Preencher **endpoint SQL** e **id do lakehouse** em `definition/expressions.tmdl` (`DatabaseQuery`), se ainda estiverem como marcador.
3. Publicar como **`als_consumo`** e **`als_vendas`** (os relatórios e o diário procuram esses nomes).
4. **Reframe** (atualizar) de cada item.
5. Rodar `conferencia_dax.md`: cada número do DAX tem de bater com o SELECT da Gold. Me mandar a tabela de conferência.
6. Se o DirectLake não funcionar: usar a pasta Import, preencher `Workspace` e `Lakehouse`, configurar credencial OAuth e refresh agendado. Os relatórios leem a Gold por Spark (fallback da T86), então isso não bloqueia os HTML.

### 5.3 Permissão de leitura

O Caio dá leitura aos semânticos para quem vai consumir (ele define quem). Não é preciso dar permissão para os HTML, que ficam no SharePoint ou em `Files/`.

---

## 6. Automação diária

### 6.1 A cadeia

```text
Silver (carga diária do time de dados)                      ← fora do nosso controle
   ▼  [Caio agenda, depois da carga]
als_kpi_diario
   ├─ grava als_fc_acompanhamento_diario e als_fc_vendas_diario   (gravar_gold)
   ├─ grava os 4 HTML em Files/als_oilmodel/saida/relatorios/ (nomes do 26 §4: {consumo,vendas}_{executivo,tecnico}.html)
   ├─ checagem interna: total do HTML = total da Gold (T90, a fazer)
   └─ refresh_dataset nos semânticos als_consumo e als_vendas      (T90, a fazer; ver 6.3)
   ▼  [Caio agenda a cópia]
SharePoint (T83)

Dia 1 de cada mês (Caio agenda):
   als_kpi_completo (KPI 1) e als_kpi_vendas (KPI 2) regravam as previsões
```

### 6.2 O que o diário já faz e o que falta (código)

| Saída | Hoje | Falta | Tarefa |
|---|---|---|---|
| Executivo de consumo (`relatorios/consumo_executivo.html`) | sim: etapa D4 do `als_kpi_diario` gera o relatório com o mês corrente (`relatorio_executivo.html`; **confirmar o nome final** ao mover para `relatorios/`) | padronizar o nome e a pasta | T90 |
| Técnico de consumo (`relatorios/consumo_tecnico.html`) | só no `als_kpi_completo` (etapa 3, `relatorio_tecnico.html`) | incluir no diário | T90 |
| Executivo de vendas (`relatorios/vendas_executivo.html`) | não | depende de T89 | T89 + T90 |
| Técnico de vendas (`relatorios/vendas_tecnico.html`) | não | depende de T89 + T60 | T89 + T90 |
| `vendas_diario` (faturamento do mês) | não | gravar no diário | T90 |
| `refresh_dataset` nos 2 semânticos | não existe no repositório | implementar e testar | T90 |
| Checagem interna (HTML × Gold) | não | célula que falha a execução se o total divergir | T90 |

### 6.3 Refresh dos semânticos: duas opções

- **Opção A (preferida, se der):** o diário chama a API de refresh do modelo com o token do próprio notebook. Testar no Encontro 2 (ter 01/12). Se funcionar, a atualização é automática.
- **Opção B (fallback, sem código):** o Caio agenda o refresh de `als_consumo` e `als_vendas` no serviço, com horário depois do diário. Funciona, mas a dependência do horário vira responsabilidade dele.

Decisão sua: prefere a A (mais automática, depende de testar) ou aceita a B como entrega de quinta? Eu sigo com a A e deixo a B pronta.

### 6.4 Precisão: o que garante que os números batem

1. **Dentro do diário (T90):** célula final que compara o total de cada HTML com a Gold gravada no mesmo run; se divergir, a execução falha (não publica HTML errado).
2. **Depois do download:** `python scripts/conferir_saida.py` (G4 e totais por tabela).
3. **No semântico:** `conferencia_dax.md` (DAX × SELECT da Gold).
4. **Aceite (§7):** o total previsto de cada KPI é igual no executivo e no técnico.

---

## 7. Calendário até quinta 03/12

Os encontros são os do 26 (26/11, 01/12, 02/12). Os dias úteis de trabalho são meus e os de Fabric são do Caio.

| Data | Você (Rafael, local) | Caio (Fabric) | Feito quando |
|---|---|---|---|
| **qua 25/11** (hoje) | este doc; mensagem da §2 ao Caio | — | mensagem enviada |
| **qui 26/11** (Encontro 1) | T85 e T86 (leitor) concluídas; `fabric_colar.py` regerado | gate da §2 por escrito; roda §4 passos 0–4; consultas 9–11 do 27 (segmento por país) | Gold de consumo e vendas (sem forecast) gravada; `conferir_saida.py` ok |
| **sex 27/11** | T60 (`forecast_vendas`) com os números reais da T59; T87 (R1) e T88 (R2); T53 (país e laboratório) | — | código da T60 e R1/R2 gerados sobre a saída baixada |
| **seg 30/11** | T89 (R3 e R4); T90 (diário com 4 HTML, checagem e refresh); regerar `semantico_pacote.py`; `pytest` verde | — | pacote regerado e testes verdes |
| **ter 01/12** (Encontro 2) | ajustes do que falhar | roda `als_kpi_vendas` com T60 (passo 5b) e `als_kpi_diario` completo (passo 6); **cria** `als_consumo` e `als_vendas` (§5.2) | os 2 semânticos abrem com as tabelas; reframe ok |
| **qua 02/12** (Encontro 3) | correções | agenda `als_kpi_diario` depois da Silver; `als_kpi_completo` e `als_kpi_vendas` no dia 1; configura a cópia (T83) e faz um teste | um run agendado rodou sozinho (ou o horário está marcado) |
| **qui 03/12** (entrega) | confere que o run da madrugada gerou os 4 HTML com a data de hoje; aceite (T91) | confirma o SharePoint | §8 cumprida |

**Folga:** se o Encontro 2 escorregar para quarta, o Encontro 3 passa para quinta de manhã. O que não pode escorregar é a Gold gravada antes da criação dos semânticos.

---

## 8. Aceite (quinta 03/12)

1. `als_consumo` e `als_vendas` existem no workspace e abrem com dados (DirectLake sobre as `als_fc_*`), ou Import na contingência.
2. Os 4 HTML estão no SharePoint (ou em `Files/`, se o SharePoint não sair) e têm a data da última leitura diária.
3. Ao menos **uma execução agendada** do `als_kpi_diario` rodou sozinha, sem colagem.
4. Os totais batem entre executivo, técnico e Gold (checagem interna e `conferir_saida.py`).
5. `python -m pytest` verde; `fabric_guard.py` aceita só `als_fc_*`.

---

## 9. Riscos e fallbacks

| Risco | Efeito | Fallback |
|---|---|---|
| Schema Gold não confirmado no Encontro 1 | nada gravado; semânticos só em Import | Import sobre `Files/`; relatórios por parquet (T86) |
| `als_kpi_vendas` falha na quinta (T59) | KPI 2 sem número real | rodar sem gravar; previsão por consumo × R$/amostra, marcada como aproximação no R4 |
| `als_vendas` sem `forecast_vendas` (T60 atrasada) | `als_vendas` incompleto | não criar o item; entregar só o `als_consumo` e os relatórios de consumo na quinta, e o vendas na semana seguinte |
| `refresh_dataset` não funciona no notebook | semântico não atualiza sozinho | agendamento de refresh pelo Caio (6.3, opção B) |
| Caio não agenda o diário | não há atualização diária | run manual pelo Caio e um pedido por dia até o agendamento; o aceite item 3 fica pendente |
| SharePoint não sai a tempo | HTML só em `Files/` | link do OneLake ao Gestor e publicação depois (26 §8) |
| Silver não diária | "diário" atualiza menos vezes | registrar a frequência medida no 13 (D33) |
| Pacote de colagem desatualizado | código no Fabric diferente do testado | regerar `fabric_colar.py` antes de cada Encontro e conferir o `MANIFESTO.md` |

---

## 10. O que eu preciso de você (decisões)

1. **Schema Gold:** aceita `als_gold` como sugestão, ou tem outro nome em mente?
2. **Refresh dos semânticos:** opção A (automático, testamos no ter 01/12) ou B (o Caio agenda)?
3. **Quinta:** se o `als_vendas` não estiver completo, entregamos só o consumo e o vendas vem na semana seguinte, ou esperamos?
4. **SharePoint:** o Caio configura a cópia com um usuário de serviço ou com a conta dele?

---

## 11. Documentos

- Plano vigente e tarefas T84–T91: [26](26_entrega_final_relatorios.md).
- Operação por colagem (Rafael, passo a passo de notebooks): [18](18_passo_a_passo_rafael.md); plano sem licença: [17](17_plano_operacao_sem_licenca.md).
- Gold e modelos M1–M6: [25](25_plano_integracao_agente.md).
- Semântico: [src/serving/semantico/README.md](../src/serving/semantico/README.md).
- Decisões: [13](13_revisao_alinhamento_reuniao_2026-10-21.md) (D27, D31, D33, D35, D36, D37).
