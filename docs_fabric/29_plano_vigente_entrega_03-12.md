# 29 · Plano vigente da entrega de qui 03/12/2026: 3 notebooks, Gold `ds_forecast`, 2 semânticos, 4 HTML no SharePoint

> **30/11/2026 (D40): os semânticos saíram da entrega** (sem licença para editá-los). A §C, os passos 5–7 da §A.4 e as linhas de semântico da §H.2 estão **substituídos pelo [31](31_notebooks_sem_semantico_e_pipelines.md)**, que também traz as pipelines diária e mensal. O resto deste plano continua valendo.
>
> **Plano vigente desde 26/11/2026** ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D38). Substitui o passo a passo do [28](28_passo_a_passo_ate_03-12.md) e o §6 do [26](26_entrega_final_relatorios.md). O 26 continua valendo para **o que** se entrega (§1–§3: semânticos, conteúdo dos 4 relatórios). O 25 continua como referência técnica da Gold.
>
> Para quem: Rafael (dono do código e da conferência) e Caio (dono dos itens do Fabric). Papéis: @gestor-projetos com apoio de @engenheiro-software.
>
> **Status (26/11, tarde): aprovado e implementado.**
> - **Decisões do Rafael** ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D38/D39):
>   - o schema `ds_forecast` fica no **`LakehouseOel`**;
>   - "baixar e abrir" **não** é aceito: os relatórios saem na forma final e a hospedagem no SharePoint fica para depois, com o Rafael (a §D vira referência);
>   - os gráficos vão **embutidos** (T97);
>   - **o Rafael roda** os notebooks.
> - **Código:** T93–T97 prontos; 557 testes verdes. Como rodar agora: §0.1.

### 0.1 Rodar agora (pacote de 26/11)

```powershell
python scripts/fabric_colar.py --producao                 # dist/colar/: só os 3 notebooks, com schema_gold = "ds_forecast" e gravar_gold = "1"
python scripts/semantico_pacote.py                        # dist/semantico/: TMDL com ds_forecast + verificar_gold + conferência + roteiro do Caio
```

O schema `ds_forecast` já existe no lakehouse (visto em 26/11) e é o padrão em todo o código; o nome vai sem o lakehouse na frente. Antes da primeira gravação, conferir numa célula temporária: `print(spark.catalog.databaseExists("ds_forecast"))` → `True`.

| Ordem | Notebook (item no Fabric) | Colar | Sucesso = |
|---|---|---|---|
| 0 | — | o Caio cria o schema `ds_forecast` (vazio) no `LakehouseOel`. **Sem o schema, o mensal para no KPI 1** com `GoldNaoConfigurado`. Para rodar antes disso, mude a célula 01 para `gravar_gold = "0"` | schema existe |
| 1 | `als_kpi_backtest` (Validação) | 28 células (`dist/colar/als_kpi_backtest/`) ou importar o `.ipynb` | `gravados: [...]` e vencedores por nível |
| 2 | `als_kpi_completo` → conteúdo do **`als_kpi_mensal`** (apague as células antigas; o Caio pode renomear o item) | 44 células; o KPI 2 começa na **célula 40** | `G4 aprovado`, `gold: [...]` (consumo), `relatório: .../vendas_executivo.html`, `gold: [...]` (vendas) |
| 3 | `als_kpi_diario` | 35 células; a última é a checagem D6 | `CHECAGEM OK: 4 relatórios regravados...` |
| 4 | — | `verificar_gold.py` numa célula temporária no fim do diário; apague depois | `PRONTO als_consumo` e `PRONTO als_vendas` |

Os 4 relatórios finais ficam em `Files/als_oilmodel/saida/relatorios/` (`consumo_executivo.html`, `consumo_tecnico.html`, `vendas_executivo.html` e `vendas_tecnico.html`), com ≈ 5 MB cada (Plotly embutido). No notebook, o técnico é mostrado com o Plotly da CDN, para não pesar a saída. Depois de baixar a pasta `saida/`, `python scripts/conferir_saida.py` confere também os 4 HTML.

**Legenda:** **[F]** fato verificado (arquivo do repositório ou documentação oficial, com a fonte) · **[S]** suposição ou estimativa · **[C]** depende do Caio ou da TI.

---

## 0. Resumo de uma página

**Fluxo:** 3 notebooks (Python) → tabelas `als_fc_*` no schema `ds_forecast` da Gold → semânticos `als_consumo` e `als_vendas` (DirectLake) → 4 HTML gerados pelo notebook diário → SharePoint com link permanente.

**Onde estamos (verificado no código em 26/11):**
- O código local está pronto e testado: `python -m pytest` → **548 passed** em 26/11 [F]. O pacote de colagem gera hoje **4 notebooks separados** (`als_kpi_completo` 35 células/465 KB, `als_kpi_vendas` 29/404 KB, `als_kpi_diario` 33/458 KB, `als_kpi_backtest` 26/343 KB) [F, `python scripts/fabric_colar.py`]. Juntar o completo com o vendas num notebook só ainda **não existe** (T93).
- **Nada da cadeia final rodou no Fabric.** A última execução registrada é a Rodada 2, de 16–17/11 ([09](09_conexao_e_consumo_fabric.md) §0) [F]. Ainda não rodaram: gravação na Gold, KPI 2 no Fabric (T59 `todo`), diário, semânticos e cópia para o SharePoint. **É o maior risco da semana.**
- **O SharePoint Online não abre HTML no navegador: baixa o arquivo.** Isso vale para qualquer HTML, com ou sem JavaScript, e a opção "permissiva" não pode ser ligada [F, Microsoft, §D.1]. A recomendação é na §D.3.

**O que fazer hoje (qui 26/11):**
1. **Rafael:** aprovar (ou corrigir) este plano. A aprovação libera o agente para fazer T93–T95.
2. **Rafael:** enviar ao Caio a mensagem da §G **antes** do Encontro 1.
3. **No Encontro 1:**
   - o Caio responde por escrito: lakehouse da Gold, schema `ds_forecast` criado e política de gravação;
   - o Caio sobe 1 HTML de teste no SharePoint e confirma se baixa ou abre;
   - você roda no Fabric o `als_kpi_completo` atual (KPI 1). Com a confirmação escrita, roda com `gravar_gold = "1"` e `schema_gold = "ds_forecast"`; sem ela, roda sem gravar. Se o item `als_kpi_vendas` existir, roda também o KPI 2 (primeira vez no Fabric, T59).
4. **Agente (depois da sua aprovação):** T93 (notebook mensal único), T94 (pacote só com os 3 notebooks e os parâmetros de produção) e T95 (roteiro do semântico corrigido).

**Bloqueado, e por quê:**

| Bloqueio | Destrava quando | Dono |
|---|---|---|
| Gravar na Gold | confirmação **escrita** do lakehouse onde está `ds_forecast`, do schema criado e da política de gravação | Caio [C] |
| Criar os semânticos DirectLake | Gold gravada (todas as tabelas da §B), mais uma licença Pro e uma ferramenta de criação (§C.0) | Caio [C] |
| Abrir os relatórios no navegador a partir do SharePoint | não destrava no SharePoint; exige outra hospedagem (§D.2) | decisão sua + TI |
| Agendamento | horário da carga da Silver e o Caio configurar o agendamento | Caio [C] |
| Notebook mensal único | sua aprovação deste plano (T93) | Rafael |

### Perguntas em aberto (o plano segue com a suposição entre parênteses)

1. **Em que lakehouse fica o schema `ds_forecast`?** É o `LakehouseOel` ou um lakehouse "Gold" separado? Está no mesmo workspace? (Suposição: mesmo workspace. Se for outro workspace, o código precisa de ajuste, §A.3.)
2. O schema `ds_forecast` já existe? Quem o cria? (Suposição: o Caio cria, vazio. O código não cria schema [F `gold.py:124`].)
3. A política de gravação confirmada é append por `data_corte` com `replaceWhere`? (É o que o código faz [F `gold.py`].)
4. Que horas termina a carga diária da Silver, e ela roda todo dia, inclusive no fim de semana? (Suposição: termina até 05:00.)
5. O Caio aceita **um pipeline do Fabric** (não é notebook) para encadear diário → cópia para o SharePoint → e-mail de falha? (Sem ele: dois agendamentos e cópia manual, §D.4.)
6. O Caio tem **Power BI Pro**, o **XMLA leitura/gravação** está ligado na capacidade e ele usa o **Tabular Editor** ou o **Power BI Desktop**? (§C.0)
7. Quem vai ler os relatórios (grupos), e quem vai abrir os semânticos direto? Na F8, cada leitor de conteúdo Power BI precisa de Pro [F, §C.8].
8. Site e biblioteca do SharePoint: qual site, quem cria a pasta, quem tem acesso?
9. Você (Rafael) executa os notebooks no portal ou só cola e o Caio executa? (Suposição: você executa, como na Rodada 2.)
10. Aceita "baixar e abrir" como forma de leitura na entrega de 03/12 (§D.3)?

---

## 1. O que o código faz hoje (conferido em 26/11, não pelos status dos docs)

| Item | Estado real | Evidência |
|---|---|---|
| Gravação Gold | `gold.gravar` grava `<schema>.als_fc_<saída>`. Só grava saída aprovada no G4. Exige que o schema exista (não cria). Aceita `schema` ou `lakehouse.schema`, **não aceita** `workspace.lakehouse.schema` | [F] `src/serving/gold.py:31,124` |
| Política | `overwrite` com `replaceWhere` pela coluna de partição (`data_corte`; `data_leitura` no diário). `alertas` não tem `data_corte` e **substitui a tabela inteira**. As `dim_*` são substituídas inteiras a cada rodada de consumo | [F] `gold.py:62-70,136-140`, contrato |
| Parâmetros | `gravar_gold` tem padrão `"0"` e `schema_gold` padrão `""`. Na execução agendada valem os valores **salvos na célula**, então é preciso editá-los (ou a T94 já os preenche) | [F] `dist/colar/*/01_parametros.py` |
| Barreira | `fabric_guard.py` só aceita escrita em tabela `als_fc_*`. Bloqueia DDL de schema e `OPTIMIZE`/`VACUUM` | [F] `scripts/fabric_guard.py` |
| Backtest | grava **só** em `Files/als_oilmodel/saida/backtest/`. Quem leva `backtest_metricas` para a Gold é o mensal | [F] `als_kpi_backtest` célula 25; completo célula 32 |
| Vendas | grava `vendas_mensal`, `vendas_parametros`, `vendas_classes` e `forecast_vendas`. O backtest de vendas fica só em `saida/vendas/`, então **as medidas de backtest do `als_vendas` saem vazias** (R4 lê o backtest do parquet) | [F] `als_kpi_vendas` célula 27, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3 |
| Diário | grava `acompanhamento_diario`, gera os 4 HTML em `saida/relatorios/` e pede o *reframe* dos 2 semânticos (`sempy.fabric.refresh_dataset`). **O [28](28_passo_a_passo_ate_03-12.md) §0 diz que o refresh não existe; existe.** Faturamento do mês, R3/R4 e reframe são **tolerantes a falha**: imprimem aviso e o notebook termina "com sucesso" | [F] `als_kpi_diario` células 31–33 |
| Origem dos 4 HTML | R1 (consumo executivo): lê a Gold por Spark. R2 (consumo técnico): cópia do HTML da rodada mensal. R3/R4 (vendas): tentam o semântico `als_vendas` (`evaluate_dax`), depois a Gold, depois o parquet. Só R3/R4 leem o semântico; os números são os mesmos porque o DirectLake lê as mesmas Delta | [F] células 32–33; `leitor_semantico.py`; `relatorio_vendas.ler` |
| Checagem HTML × Gold | **não existe** (o [28](28_passo_a_passo_ate_03-12.md) §6.4 a previa na T90; a T90 foi marcada `done` sem ela) | [F] busca em `als_56_diario.py` e `acompanhamento.py` |
| `conferir_saida.py` × 4 HTML | **não confere** os HTML (T91 `todo`) | [F] `scripts/conferir_saida.py` |
| Gráficos | Plotly carregado da CDN: o executivo **precisa de internet** para mostrar gráficos | [F] `src/serving/viz_als.py:17` |
| Semânticos | `als_consumo`: 13 tabelas, 17 relacionamentos, 45 medidas. `als_vendas`: 9 tabelas, 4 relacionamentos, 25 medidas. DirectLake pelo **endpoint SQL** (`Sql.Database(endpoint, id)`) | [F] `src/serving/semantico/*_directlake.SemanticModel/` |
| Roteiro do Caio | `semantico_pacote.py` manda "publicar" o TMDL DirectLake pelo Power BI Desktop. A Microsoft diz que um projeto PBIP DirectLake **não pode ser publicado pelo Desktop** (§C) → corrigir (T95) | [F] `scripts/semantico_pacote.py:150-158`; [Direct Lake no Desktop](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-power-bi-desktop) |

---

## 2. Decisões desta versão (registradas no 13 como D38)

1. **Exatamente 3 notebooks:**
   - **Mensal** (dia 1): `als_kpi_completo` + `als_kpi_vendas` num notebook só, KPI 1 e depois KPI 2;
   - **Diário** (todo dia): `als_kpi_diario`, sem mudança de lógica;
   - **Validação** (quando revalidar): `als_kpi_backtest`, sem mudança de lógica.

   Nenhum notebook novo é pedido ao Caio. O mensal reaproveita o item `als_kpi_completo` (o Caio pode renomeá-lo para `als_kpi_mensal`; renomear não cria item).
2. **Schema `ds_forecast` na Gold**, só tabelas `als_fc_*`. O lakehouse e a política de gravação ainda dependem da confirmação escrita (pendência da T71/D31).
3. **O código fica dentro dos notebooks** (células de fontes que gravam em `/tmp/als_bundle`), não em `.py` no `Files/`. Já é assim [F `fabric_bundle.celulas_fontes`].
4. **Sem API:** o Caio cria os itens; o Rafael cola. Nada é publicado ou executado por API.

---

## A. Notebooks

### A.1 Os três notebooks

| # | Notebook (item no Fabric) | Conteúdo | Quando roda | Pacote |
|---|---|---|---|---|
| 1 | **Mensal**: item `als_kpi_completo` (renomear para `als_kpi_mensal` é opcional) | KPI 1 (previsão, potencial, % Achieved, alertas, resumo, cenários, mix de laboratório, dimensões, R1/R2, auditoria) e depois KPI 2 (vendas mensal, parâmetros, classes, previsão de vendas, R3/R4) | dia 1 de cada mês, antes do diário | `dist/colar/als_kpi_mensal/` (T93) |
| 2 | **Diário**: `als_kpi_diario` | realizado do mês, % do previsto, alertas do mês, faturado do mês, os 4 HTML, reframe | todo dia, depois da carga da Silver | `dist/colar/als_kpi_diario/` (sem mudança de lógica) |
| 3 | **Validação**: `als_kpi_backtest` | backtest por nível, escolha do modelo, calibração da faixa | quando revalidar (trimestral ou quando o modelo mudar) | `dist/colar/als_kpi_backtest/` (sem mudança de lógica) |

O item `als_kpi_vendas`, se o Caio já o criou, é aposentado depois que o mensal único rodar (fica sem agendamento). `als_49_diagnostico` e `als_53_diagnostico_segmento_lab` não fazem parte da operação.

### A.2 O que muda para juntar o mensal (T93, código, depois da aprovação)

**Construção.** É uma função nova `construir_mensal()` em `scripts/fabric_bundle.py`, que reaproveita `construir()` e `construir_simples()`, mais a entrada `als_kpi_mensal` em `scripts/fabric_colar.py`. Os `.py` de `notebooks/` não mudam: o KPI 1 e o KPI 2 continuam sendo o mesmo código testado.

**Tamanho e número de células** (medido em 26/11 com `fabric_bundle.fecho`) [F]:

| | Hoje (2 notebooks) | Mensal único |
|---|---|---|
| Arquivos de `src/` embutidos | 44 + 45 (muitos repetidos) | **50** (união; o KPI 2 acrescenta 6: `crosscheck`, `receita`, `forecast_vendas`, `vendas`, `leitor_semantico`, `relatorio_vendas`) |
| Código embutido | 444 KB + 391 KB | **507 KB** |
| Células de fontes | 28 + 23 = 51 | **31** |
| Células no total | 35 + 29 = 64 | **≈ 44**: 1 de parâmetros, 31 de fontes, 6 do KPI 1 (etapas 1, 2, 3 e auditoria) e 5 do KPI 2 (V1–V5), mais títulos em markdown [S: contagem final na T93] |
| Maior célula | 21,3 KB | ≤ 22 KB (limite do gerador, `LIMITE_CELULA`) |

**Parâmetros: uma célula só, com os nomes desambiguados**

| Parâmetro | Valor de produção | Origem | Observação |
|---|---|---|---|
| `lakehouse` | `"LakehouseOel"` | os dois | lakehouse de **leitura** (bronze/silver) |
| `data_corte` | `""` (vazio = 1º dia do mês corrente) | os dois | mesmo corte para KPI 1 e KPI 2 |
| `horizonte` | `12` | KPI 1 | |
| `meses_historico` | `36` | KPI 1 | |
| `meses_historico_vendas` | `36` | KPI 2 | **renomeado**: no vendas chamava-se `meses_historico`, com outra variável de ambiente (`ALS_MESES_VENDAS`) |
| `base_alerta` | `"ano_anterior"` | KPI 1 | |
| `confirmar_alerta` | `""` (padrão 3 meses, T67) | KPI 1 | |
| `horizonte_vendas` | `3` | KPI 2 | comparação com o Zoho (H1) |
| `horizonte_forecast` | `12` | KPI 2 | `forecast_vendas` (T60) |
| `limiar_oportunidade` | `80` | KPI 2 | |
| `gravar_gold` | `"1"` | os dois | só depois da confirmação escrita |
| `schema_gold` | `"ds_forecast"` (ou `"<lakehouse_gold>.ds_forecast"`, se a Gold não for o lakehouse anexado; §A.3) | os dois | |
| `pasta` | `""` | KPI 1 | vazio = `Files/als_oilmodel/saida` do lakehouse anexado |

**Conflitos de nome no corpo** [F, leitura das células]. O KPI 2 reatribui estas variáveis antes de usá-las:
- `spark`, `RAIZ`, `LH`, `DESDE`, `CORTE`;
- `amostras`, `clientes`, `accounts`;
- `res`: no KPI 1 é a lista de checagens G4; no KPI 2 é o resultado de `vendas.montar`;
- as temp views `v_als_src_*`.

A célula V1 do KPI 2 limpa os módulos `src.*` de `sys.modules` e reimporta. Por isso o bloco KPI 2 **não depende de nenhuma variável do KPI 1**. Do KPI 1 ele só usa um arquivo em disco: `saida/resumo_cliente.parquet` (país do cliente no R3/R4).

Na T93:
- renomear `res` do KPI 2 para `res_vendas`, para tirar a ambiguidade de leitura;
- criar um teste que monta o notebook e confere a ordem e a unicidade dos parâmetros.

**Imports:** um único `/tmp/als_bundle` com a união das fontes. Fontes iguais são gravadas uma vez só.

**Se o KPI 2 falhar depois de o KPI 1 gravar:**
- A Gold do KPI 1 fica com o corte novo. As tabelas de vendas continuam no corte anterior: o `replaceWhere` é por `data_corte`, então nada de vendas é tocado [F `gold.py`].
- Cada semântico fica coerente consigo mesmo. O `als_vendas` mostra a rodada anterior, e os relatórios R3/R4 do diário também.
- A execução agendada termina como **Falha** e dispara o e-mail de falha (§E.4).
- **Como recuperar:**
  - rodar de novo **só o bloco KPI 2**: na mesma sessão, a partir da célula "KPI 2 · V1"; em sessão nova, as 31 células de fontes e depois V1–V5;
  - ou rodar o notebook inteiro, porque a regravação do mesmo corte é idempotente (`replaceWhere`).
- **Recomendação:** o KPI 1 reprovado no G4 interrompe o notebook antes do KPI 2. É o comportamento atual (`raise` na célula 32), porque o KPI 2 usa o país vindo do KPI 1.

### A.3 Ficha de cada notebook

**Lakehouse a anexar (os três): `LakehouseOel` como padrão** [F `fabric_colar.py` e `pasta_dados`: o `Files/` usado é o do lakehouse padrão]. Assim:
- `Files/als_oilmodel/saida/` continua onde já está, inclusive o `saida/backtest/` da Rodada 2;
- a leitura de bronze/silver usa nomes qualificados `` `LakehouseOel`.bronze_s360... `` [F `dev.qualificar`].

Se `ds_forecast` estiver em **outro lakehouse do mesmo workspace**, mantenha o `LakehouseOel` como padrão e use `schema_gold = "<lakehouse_gold>.ds_forecast"`. Isso ainda **não foi testado no Fabric** [S]: o `spark.catalog.databaseExists("lh.schema")` precisa ser conferido numa célula temporária antes de gravar. Em **outro workspace**, o código não aceita o nome de 4 partes, e é preciso uma mudança (≈ 1 h).

| | Mensal | Diário | Validação |
|---|---|---|---|
| **Parâmetros** | tabela da §A.2 | `lakehouse = "LakehouseOel"`, `data_leitura = ""` (vazio = ontem), `dias_defasagem = 0`, `gravar_gold = "1"`, `schema_gold = "ds_forecast"` | `lakehouse = "LakehouseOel"`, `data_corte = ""`, `niveis = "segmento,cliente"` (2ª rodada: `"equipamento"`), `n_origens = 6`, `horizonte_bt = 6`, `amostra_equip = 20000` |
| **Pré-requisitos** | schema existe; confirmação escrita; de preferência `saida/backtest/` atualizado (sem ele: ingênuo sazonal) | o mensal gravou na Gold uma previsão que cobre o mês da leitura; com `schema_gold` preenchido, o diário **lê a previsão da Gold** mesmo se `gravar_gold` estiver desligado [F célula 30] | nenhum (só leitura e `Files/`) |
| **Grava** | 12 tabelas `als_fc_*` de consumo + 4 de vendas (§B); `saida/*.parquet`; `saida/relatorios/consumo_*.html` e `vendas_*.html` | `als_fc_acompanhamento_diario`; os 4 HTML em `saida/relatorios/` | `saida/backtest/` (nenhuma tabela) |
| **Tempo esperado** | 30–60 min [S: [18](18_passo_a_passo_rafael.md) passo 5 e T22 estimam 15–60 min para o KPI 1; o KPI 2 levou ≈ 3 min local e nunca rodou no Fabric; **nunca medido**, T33] | 5–15 min [S: lê só o mês corrente; nunca rodou no Fabric] | 1–2 h por rodada de níveis [S: [18](18_passo_a_passo_rafael.md) passo 5b] |
| **Deu certo se** | `G4 aprovado (todas as saídas): True`; `gold: [...]` lista as tabelas; `amostras 12m por país` mostra Brasil, Chile, México, Tchéquia e Turquia; `APROVADO (G4)` da auditoria; o KPI 2 imprime `gold: [...]` com as 4 tabelas de vendas e `relatório: .../vendas_executivo.html` | `gold=True` na D1; `{'aprovado': True, 'gold': [...]}` na D3; `relatórios em ... : [4 arquivos]`; `semântico als_consumo: atualização pedida` (depois que os itens existirem); **nenhuma linha `aviso:`** | `gravados: [...]` e a tabela de vencedores por nível |
| **Se falhar** | copie o final do traceback (a partir de `Caused by:`) e mande ao agente; a correção entra no repositório e o pacote é regerado; **não edite o código no Fabric**. `GoldNaoConfigurado` = schema ausente ou nome errado (Caio) | se for `nenhuma previsão para AAAA-MM`: rode o mensal. Toda linha `aviso:` também é falha a investigar, mesmo com o status "sucesso" | como o mensal; se a sessão estourar, rode só `"segmento,cliente"` |

### A.4 Ordem da primeira execução

1. **Gate:** confirmação escrita + schema `ds_forecast` criado (Caio).
2. **Validação** `als_kpi_backtest` com `"segmento,cliente"` (1–2 h). Recomendado, porque o código do backtest mudou depois da Rodada 2 (T66, 18/11; "falta reconferir no Fabric", [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3). Pode rodar em paralelo à espera do gate, porque não grava tabela.
3. **Mensal** com `gravar_gold = "1"` (corte 01/11 se rodar em novembro; corte 01/12 a partir de 01/12).
4. **Diário** com `gravar_gold = "1"`.
5. `verificar_gold.py` (célula temporária colada no fim do diário e apagada depois; só leitura) → **PRONTO** para os dois modelos.
6. Criar os semânticos (§C).
7. Diário de novo: agora o reframe e o R3/R4 leem o semântico.

A ordem 2 → 3 é desejável, mas não obrigatória: regravar o mensal no mesmo corte é idempotente. **01/12 é dia 1:** a rodada oficial do mês (corte 01/12) é feita nesse dia, à mão, antes do Encontro 2.

---

## B. Tabelas do schema `ds_forecast`

Lista conferida com `python -m src.serving.semantico.gerar --listar` e com os contratos [F]. Partição = coluna do `replaceWhere`.

| Tabela | Notebook que grava | Frequência | Partição / política | Semântico | Como conferir |
|---|---|---|---|---|---|
| `als_fc_forecast_consumo` | mensal (KPI 1) | dia 1 | `data_corte` | `als_consumo` | `verificar_gold.py`; `SELECT data_corte, nivel, COUNT(*) ... GROUP BY 1,2` |
| `als_fc_pct_achieved` | mensal | dia 1 | `data_corte` | `als_consumo` | idem |
| `als_fc_alertas` | mensal | dia 1 | **sem partição: substitui a tabela inteira** (retrato atual) | `als_consumo` | `SELECT tipo, COUNT(*)` = `Alertas de queda` (`conferencia_dax.md`) |
| `als_fc_resumo_cliente` | mensal | dia 1 | `data_corte` | `als_consumo` | DAX `[Clientes no resumo]` = `COUNT(*)` da última rodada |
| `als_fc_cenarios` | mensal | dia 1 | `data_corte` | `als_consumo` | linhas > 0 na última rodada [F `dev.py:378`] |
| `als_fc_mix_laboratorio` | mensal | dia 1 | `data_corte` | `als_consumo` | soma por país bate com o log `amostras 12m por país` |
| `als_fc_backtest_metricas` | mensal (copia o `saida/backtest/` da Validação) | dia 1 | `data_corte` | os dois (coluna `kpi`) | só `kpi` de consumo; o `als_vendas` fica sem backtest na Gold (§1) |
| `als_fc_dim_entidade`, `_dim_cliente`, `_dim_segmento`, `_dim_periodo` | mensal (KPI 1) | dia 1 | substituídas inteiras | os dois | `verificar_gold.py` |
| `als_fc_vendas_mensal` | mensal (KPI 2) | dia 1 | `data_corte` | `als_vendas` | `[Faturamento realizado]` = `SUM(faturamento)` |
| `als_fc_vendas_parametros` | mensal (KPI 2) | dia 1 | `data_corte` | `als_vendas` | `[R$ por amostra (faturamento)]` |
| `als_fc_vendas_classes` | mensal (KPI 2) | dia 1 | `data_corte` | `als_vendas` | `[Receita 12m por classe]` |
| `als_fc_forecast_vendas` | mensal (KPI 2) | dia 1 | `data_corte` | `als_vendas` | `[Faturamento previsto 3 meses]` |
| `als_fc_acompanhamento_diario` | diário | todo dia | `data_leitura` | `als_consumo` | `[Realizado no mês]` e `[Previsto do mês (p50)]` da última leitura |

São **17 tabelas**. Não existe `als_fc_vendas_diario`: o faturado do mês vai só para o R3, sem tabela ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3) [F]. A conferência completa é feita pelo `verificar_gold.py` (tabelas, colunas, linhas e última rodada) e pelo `conferencia_dax.md` (DAX × SELECT), os dois gerados pelo `semantico_pacote.py` [F].

**Manutenção (depois da entrega).** Os limites do DirectLake na F8 são 1.000 arquivos Parquet por tabela, 1.000 *row groups* e 300 milhões de linhas [F, [Direct Lake overview](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview)]. Cada gravação diária acrescenta arquivos ao `acompanhamento_diario`, e cada rodada mensal acrescenta ≈ 10 milhões de linhas ao `forecast_consumo` (Rodada 1, [09](09_conexao_e_consumo_fabric.md) §0). A barreira do repositório bloqueia `OPTIMIZE`, então a manutenção da tabela fica com o Caio, pela interface do lakehouse, a cada trimestre [C].

---

## C. Modelos semânticos, clique a clique

Os rótulos de menu mudam entre versões do Fabric. Onde a ação não foi confirmada na documentação, está marcada [S].

### C.0 Antes de começar (Caio)

- [ ] `verificar_gold.py` imprime **PRONTO** para `als_consumo` e `als_vendas` (§A.4 passo 5). Sem isso, **não crie o item**: o DirectLake só lê Delta já gravada (D36).
- [ ] Licença **Power BI Pro** (ou PPU) para criar itens Power BI. A licença Free cria notebooks numa capacidade F, mas não itens Power BI [F, [Fabric licenses](https://learn.microsoft.com/en-us/fabric/enterprise/licenses)].
- [ ] Para criar ou editar DirectLake pelo Desktop, a Microsoft exige [F, [Direct Lake no Desktop](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-power-bi-desktop)]:
  - endpoint XMLA habilitado no tenant;
  - **XMLA leitura/gravação** na capacidade;
  - permissão de gravação no modelo;
  - permissão Viewer no lakehouse.

  O mesmo XMLA de leitura/gravação vale para o caminho do Tabular Editor [S].
- [ ] Papel Contributor (ou acima) no workspace.

### C.1 Rafael, local: gerar o pacote

```powershell
python -m src.serving.semantico.gerar --listar            # confere as 17 tabelas
python scripts/semantico_pacote.py --schema ds_forecast    # gera dist/semantico/ (fora do git)
```

O schema vai no TMDL (`schemaName: ds_forecast`). O lakehouse é escolhido pelo **endpoint SQL e pelo id** em `expressions.tmdl`: quem preenche é o Caio, na cópia dele, para que endpoint e id não passem pelo repositório público.

**O que entregar ao Caio** (zip pelo Teams ou OneDrive): a pasta `dist/semantico/` inteira, com:
- `als_consumo_directlake.SemanticModel/` e `als_vendas_directlake.SemanticModel/` (principal);
- `als_consumo.SemanticModel/` e `als_vendas.SemanticModel/` (Import, contingência);
- `verificar_gold.py`, `conferencia_dax.md` e `roteiro_caio.md` (corrigido na T95).

### C.2 Caio: endpoint SQL e id do lakehouse

1. No workspace, abra o lakehouse que tem `ds_forecast`.
2. No seletor do canto superior direito, troque de **Lakehouse** para **SQL analytics endpoint** → **Configurações** (ou o ícone de copiar) → copie a **cadeia de conexão SQL** [S: rótulo].
3. O id do lakehouse é o GUID na barra de endereço, depois de `/lakehouses/`.
4. Nas duas pastas `*_directlake.SemanticModel/definition/expressions.tmdl`, troque `<endpoint-sql-do-lakehouse>` e `<id-do-lakehouse>` pelos valores copiados. Não mande essa cópia de volta para o git.

### C.3 Caio: criar os dois itens DirectLake (escolha um caminho)

**Caminho 1, recomendado: Tabular Editor sobre o TMDL pronto** (cria o modelo inteiro de uma vez: tabelas, 17+4 relacionamentos, 45+25 medidas, descrições e sinônimos) [S: exige uma versão do Tabular Editor que abra pasta TMDL; conferir no Encontro 1]
1. Tabular Editor → **File → Open → From Folder** → `als_consumo_directlake.SemanticModel/definition`.
2. **Model → Deploy** → servidor `powerbi://api.powerbi.com/v1.0/myorg/<nome do workspace>` → entrar com a conta do Caio → nome do banco **`als_consumo`** → implantar a estrutura do modelo (sem dados).
3. Repita para `als_vendas_directlake` → **`als_vendas`**. Os nomes têm de ser exatamente esses: o diário e o leitor procuram por eles [F `als_kpi_diario` célula 33].

**Caminho 2: Power BI Desktop, modelo DirectLake ao vivo** [F: "Power BI Desktop can create and edit Power BI semantic models with Direct Lake tables"; a edição é ao vivo no workspace, sem publicar; um PBIP DirectLake **não pode** ser publicado pelo Desktop]
1. Desktop → **Catálogo do OneLake** → escolha o lakehouse → **Conectar** → criar modelo semântico Direct Lake → nome `als_consumo` → workspace → marque as 13 tabelas `ds_forecast.als_fc_*` da §B que são do `als_consumo` [S: rótulos].
2. **Exibição TMDL** → cole o conteúdo de `definition/relationships.tmdl` e de `definition/tables/Medidas.tmdl` (com o comando de aplicar) → **Aplicar** [S: confirmar se a exibição TMDL está disponível na edição ao vivo do DirectLake].
3. Repita para `als_vendas` (9 tabelas).

**Caminho 3, só se os dois falharem: interface web**
1. Lakehouse → **Novo modelo semântico** → nome → selecionar as tabelas.
2. Abrir o modelo → **Abrir modelo de dados** → criar à mão os relacionamentos listados em `relationships.tmdl` e as medidas de `Medidas.tmdl` (70 ao todo, horas de trabalho).

É a contingência dentro da contingência; antes dele, prefira o Import (§C.9).

### C.3b Modelo vazio criado pelo Caio: o Rafael monta no navegador (26/11)

O Caio criou os itens **vazios** e o Rafael preenche pela **exibição TMDL (preview)** do navegador [F, [TMDL view](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-tmdl-view): exige permissão de gravação no modelo]. `python scripts/semantico_pacote.py` gera `dist/semantico/web/<modelo>/`: `1_tabelas_e_medidas.tmdl` e `2_relacionamentos.tmdl`, em Direct Lake sobre o OneLake (só pede o id do workspace e o do lakehouse, os dois da URL do lakehouse). Ainda **não testado** no tenant [S].

### C.4 Conexão e credenciais

Item → **Configurações** → **Conexões de gateway e nuvem** (ou **Credenciais da fonte de dados**): a conexão ao endpoint SQL usa **OAuth2/SSO com conta organizacional** [S: rótulo e opção]. Se o modelo abrir com o erro "credenciais", é aqui que se resolve.

### C.5 Reframe (atualização)

- Item → **Configurações → Atualizar**:
  - **"Keep your Direct Lake data up to date" ligado.** É o padrão: faz o *framing* sozinho quando a Delta muda, só nas tabelas alteradas, e pausa depois de um erro irrecuperável até uma atualização manual dar certo [F, [How Direct Lake works](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works)];
  - clique em **Atualizar agora** uma vez, depois de criar.
- O diário também pede `refresh_dataset` nos dois itens [F]: é redundante com a atualização automática, mas recupera o modelo se a automática tiver pausado.

### C.6 Relacionamentos e medidas

Abra o modelo na web (**Abrir modelo de dados**) e confira:
- `als_consumo`: 17 relacionamentos, todos de fato → dimensão, muitos-para-um, filtro num sentido; pastas de medidas: Consumo Real, Intervalo p10–p90, Potencial, % Achieved, Alertas, Mês corrente, Resumo por cliente e Backtest;
- `als_vendas`: 4 relacionamentos; 25 medidas.

Detalhes no [README do semântico](../src/serving/semantico/README.md).

### C.7 Conferir os números contra a Gold

Siga o `conferencia_dax.md`: 6 conferências de consumo e 5 de vendas.
1. Rode cada DAX (`EVALUATE ROW("valor", [Medida])`) no modo de consulta DAX do Desktop ou da web [S: rótulo].
2. Rode o SELECT correspondente numa célula Spark SQL (mesmo notebook do `verificar_gold.py`) ou no endpoint SQL.
3. Os números têm de ser iguais, com tolerância de arredondamento.
4. O Caio manda a tabela preenchida, e ela vai para o aceite (§H.2).

### C.8 Permissões

| Quem | Precisa de | Observação |
|---|---|---|
| Identidade que roda o diário agendado (o dono do agendamento) | leitura no modelo (`evaluate_dax`) e gravação ou atualização no modelo (`refresh_dataset`) | [S: a doc lida não diz a permissão exata das duas funções; o Caio sendo dono do agendamento e Contributor cobre] |
| Time de dados que quiser abrir os semânticos | papel no workspace ou permissão Build no modelo, **mais Pro** | [F: em SKU F menor que F64, quem vê conteúdo Power BI precisa de Pro/PPU] |
| Leitores dos HTML | só a pasta do SharePoint | os HTML não acessam o semântico |

### C.9 Contingência: modo Import

Use quando o DirectLake não abrir (por exemplo, schema com lakehouse em modo schema, que a documentação lida não garante [S]) ou quando a Gold não puder ser gravada.
1. Abra `als_consumo.SemanticModel/` (Import) no Desktop (PBIP) e preencha os parâmetros `Workspace` e `Lakehouse`.
2. **Publicar** (o Import publica normalmente).
3. No serviço: credencial OAuth do Data Lake e **atualização agendada** depois do diário.

O Import lê os **parquets de `Files/als_oilmodel/saida/`**, não a Gold. Atenção: o `forecast_consumo` tem milhões de linhas no nível equipamento, então a atualização pode ser pesada ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §6, risco 3).

---

## D. SharePoint e link permanente

### D.1 O que a Microsoft diz (verificado em 26/11)

- **SharePoint Online usa o modo "strict" de tratamento de arquivos:** um HTML numa biblioteca **é baixado, não exibido** ("In strict this file would be downloaded"). **Não dá para mudar o tenant para "permissive"** ("you already cannot switch your tenant to the permissive model") [F, [Microsoft: permissive → strict](https://learn.microsoft.com/en-us/sharepoint/dev/solution-guidance/security-permissivesetting), página de 2022].
- **A alternativa oficial é renomear para `.aspx`.** Isso exige a permissão "Adicionar e personalizar páginas" e script personalizado liberado no site. Por padrão o script personalizado é **bloqueado** na maioria dos sites. Uma liberação dura **no máximo 24 horas** e depois volta a "bloqueado", e com o bloqueio um `.aspx` não pode ser carregado nem aberto na biblioteca [F, [Allow or prevent custom script](https://learn.microsoft.com/en-us/sharepoint/allow-or-prevent-custom-script), atualizada em 01/07/2026]. **Não é viável para um arquivo regravado todo dia.**
- **Conclusão:** no SharePoint Online os 4 HTML **baixam**; não abrem no navegador, com ou sem JavaScript. Depois de baixados, abrem no navegador do computador com os filtros funcionando. Os gráficos precisam de internet (Plotly pela CDN, §1).
- **A confirmar no nosso tenant** [C]: o Caio sobe 1 HTML no Encontro 1 e clica.

### D.2 Alternativas

| Opção | Abre no navegador com filtros? | O que exige de TI | Licença | Esforço até 03/12 |
|---|---|---|---|---|
| **1. SharePoint como repositório + "baixar e abrir"** | sim, depois de baixar (2 cliques); no celular, abrir HTML baixado depende do aparelho [S] | biblioteca e permissões (Caio) | nenhuma extra | baixo |
| 2. Relatório Power BI sobre os 2 semânticos | sim, no Power BI (filtros nativos) | nenhuma além do workspace | **Pro para cada leitor** na F8 [F] | alto (refazer os visuais) e contraria o D35 ("sem relatório Power BI") |
| 3. Site estático no Azure (Static Web Apps ou Storage com login Entra ID) | sim, abre direto | assinatura Azure, recurso, login Entra e uma identidade para o envio diário | custo Azure [S: não verificado] | alto; depende da TI; não cabe até 03/12 |
| 4. `.aspx` num site com script personalizado | sim | liberar script personalizado, que **volta a bloquear em 24 h** [F] | — | inviável |
| 5. Versão em PDF (sem filtros) ao lado do HTML | o PDF tem visualizador no SharePoint [S] | nenhuma | — | médio: gerar PDF no Fabric exige navegador headless, provavelmente ausente [S] |
| 6. Link do OneLake (`Files/.../relatorios/`) | não: o Fabric também baixa [S] | papel no workspace para cada leitor | — | já existe (é a contingência do 26 §8) |

### D.3 Recomendação

**Para 03/12: opção 1.** Biblioteca do SharePoint com os 4 arquivos de nome fixo e uma página ou nota "Como abrir: Baixar → abrir o arquivo". Não exige TI nem licença nova, e o link é permanente.

Duas melhorias opcionais:
- **T97, decisão sua:** embutir o Plotly no HTML, para não depender de internet nem da CDN liberada no proxy. Custa ≈ +3,5 MB por executivo [S].
- **Depois da entrega**, se os leitores exigirem abrir com um clique: opção 2, se já tiverem Pro; senão, opção 3, com a TI.

### D.4 Onde guardar, como copiar, mesmo link, quem acessa

- **Onde:** site do time, escolhido pelo Caio [C] → biblioteca **Relatórios ALS OilModel** → pasta `forecast/` com 4 nomes fixos: `consumo_executivo.html`, `consumo_tecnico.html`, `vendas_executivo.html`, `vendas_tecnico.html` (os mesmos de `Files/als_oilmodel/saida/relatorios/` [F]).
- **Mesmo link:**
  - sobrescrever o arquivo com **o mesmo nome na mesma pasta** cria uma nova versão do mesmo item, então o link não muda [S: comportamento padrão de versão da biblioteca; testar no Encontro 3];
  - **nunca** apagar e recriar, nem renomear;
  - compartilhar o link da **pasta** (mais robusto) ou de cada arquivo.
- **Como copiar todo dia (em ordem de preferência):**
  1. **Pipeline do Fabric do Caio** (é um item, não um notebook), com três atividades:
     - **Notebook**: o diário;
     - **Copiar dados**: origem Lakehouse `Files/als_oilmodel/saida/relatorios/*.html` em formato **Binário** → destino conector **SharePoint Online File (preview)**, que aceita destino Binário e autenticação por conta organizacional ou identidade do workspace [F, [SharePoint Online File connector](https://learn.microsoft.com/en-us/fabric/data-factory/connector-sharepoint-online-file-copy-activity)];
     - **Outlook "em caso de falha"** [F, [alertas de pipeline](https://learn.microsoft.com/en-us/fabric/data-factory/create-alerts-for-pipeline-runs)].

     Risco: o conector está em *preview*.
     **Conferido em 08/12:** a página da Microsoft lista o SharePoint Online File (preview) como **origem e destino** da atividade Copiar dados (formatos de destino: Avro, Binário, Texto delimitado, JSON, ORC; campo "Diretório" = pasta da biblioteca onde os arquivos são gravados) [F, [conector](https://learn.microsoft.com/en-us/fabric/data-factory/connector-sharepoint-online-file-copy-activity), atualizada em 04/08/2026]. A afirmação de que ele "só lê" está errada. Não está documentado como ele trata sobrescrita; testar [C].
  2. **Manual** (contingência): o Caio (quem tem licença) baixa os 4 arquivos de `Files/` e sobe na pasta. Leva uns 2 minutos por dia. Passo a passo abaixo.
  3. **Power Automate:** não achei ação documentada que leia arquivo do OneLake [F: busca sem resultado], então não está recomendado. O caminho possível seria o conector ADLS Gen2 apontando para o endereço do OneLake, com autenticação; não foi testado e é o mais frágil [S].
  4. Notebook enviando pelo Microsoft Graph: exige registro de aplicativo e segredo (TI) e é chamada de API. **Fora.**
- **Carimbo de data e hora (T157, decisão 09/12):** a cópia é manual, então cada arquivo precisa mostrar de quando é. Escolha: **manter os 4 nomes fixos e gravar ao lado 4 cópias carimbadas** (`consumo_executivo_2026-12-09_0705.html`, hora de São Paulo). O link do SharePoint só é estável com nome fixo, então só os fixos sobem à biblioteca `forecast/`; as carimbadas ficam no Lakehouse para conferência. Nos dois jogos, `<title>` e `<meta name="als-gerado-em">` levam "gerado em dd/mm/aaaa hh:mm" (o cabeçalho já traz a data de leitura). Função `arquivar_relatorios.arquivar_relatorios(pasta, agora)` (`src/serving/arquivar_relatorios.py`, etapa D5 do diário): só grava depois de confirmar que os 4 fixos existem e não estão vazios, e apaga as carimbadas de dias anteriores só depois de gravar as 4 novas (as de hoje ficam; falha no meio = antigas preservadas). `conferir_saida.py` e `totais_relatorio.conferir` aceitam o nome fixo ou, na falta dele, o carimbado mais recente (`totais_relatorio.resolver`). Rejeitada a alternativa "carimbar só no conteúdo": não deixa ver a data na lista de arquivos nem no download.
- **Passo a passo manual (sem pipeline, sem TI):**
  1. Conferir que o diário rodou: no Fabric, abrir o notebook ou o histórico de execuções e ver a execução das 07:00 concluída.
  2. No Lakehouse, abrir **Files → als_oilmodel → saida → relatorios**. Devem aparecer 8 arquivos `.html`: os 4 de nome fixo e os 4 com o carimbo de hoje no nome (data e hora da geração). Se o carimbo não for de hoje, o diário não rodou: parar aqui.
  3. Baixar só os **4 de nome fixo**, em cada um **⋯ (mais opções) → Baixar**. Vão para a pasta Downloads [S: o download é arquivo por arquivo]. Os carimbados não sobem ao SharePoint.
  4. No SharePoint, abrir a biblioteca **Relatórios ALS OilModel → forecast/** e arrastar os 4 arquivos para dentro, ou **Carregar → Arquivos**.
  5. Quando o SharePoint avisar que os arquivos já existem, escolher **Substituir** (não "Manter os dois"). Assim o link não muda [S: testar].
  6. Conferir a coluna **Modificado** dos 4 arquivos e abrir um deles para ver "gerado em" no título da aba e a data de leitura no cabeçalho; a data e a hora devem ser iguais ao carimbo do passo 2.
  - **Meio-termo sem TI:** com o aplicativo *OneLake file explorer* (Windows) a pasta `relatorios/` aparece no computador, e a biblioteca do SharePoint pode ser sincronizada pelo OneDrive. Um agendamento do Windows (Agendador de Tarefas + `robocopy`) copia uma pasta na outra. Exige um computador ligado e com sessão aberta [S: não testado].
  - **Quem faz:** o Rafael não tem licença do Fabric, então os passos 1–3 são do Caio. O passo 4 em diante é do Rafael se tiver permissão de edição na biblioteca.
- **Quem terá acesso** [C]: R1 e R3 para gestão, comercial e laboratório; R2 e R4 para o time de dados. Os relatórios **têm nome de cliente**: compartilhar só com grupos internos, **nunca** "qualquer pessoa com o link".

---

## E. Agendamento

### E.1 Horários propostos [S: dependem da resposta 4]

| Item | Quando | Por quê |
|---|---|---|
| Carga da Silver | termina até ~05:00 [S] | fora do nosso controle |
| **Mensal** | **dia 1, 05:00** (fuso de Brasília) | 30–60 min [S]; termina antes do diário |
| **Diário** | **todo dia, 07:00** | 1–2 h de folga depois da Silver; leitura = ontem [F `acompanhamento.janela_diaria`] |
| Cópia para o SharePoint | logo depois do diário (no pipeline) ou 08:00 (manual) | |
| Validação | sob demanda (trimestral, ou quando o modelo mudar) | 1–2 h; fora do horário comercial |

### E.2 Dependência da Silver

Os agendamentos de notebook são por horário, sem gatilho "depois da Silver". Há duas formas:
- **(a) Margem de horário** (acima): o caminho simples.
- **(b) Pipeline do Caio** encadeado depois do pipeline da Silver, se ela também for um pipeline do Fabric [C].

Se a Silver atrasar, o diário roda com o dado de anteontem para o último dia. O relatório mostra a data de leitura, então o atraso fica visível.

### E.3 Dia 1: mensal e diário sem colisão

- **Dados:** não há conflito. No dia 1 o diário fecha o mês **anterior** (leitura = último dia dele) e usa a última rodada que previu aquele mês [F `previsao_do_mes`]. A gravação é por `data_leitura`, separada da previsão mensal.
- **Ordem desejada:** mensal antes do diário. Assim, os 4 HTML do dia 1 já trazem a previsão nova (o diário copia o R2 que o mensal acabou de gerar [F célula 33]).
- **Capacidade (F8):** dois Spark ao mesmo tempo disputam a F8 [S]. Com 05:00 e 07:00, só colidem se o mensal passar de 2 h. Com o pipeline (E.2 b), uma atividade "Se" roda o mensal só quando o dia do mês é 1, e só depois roda o diário [S: expressão de data do pipeline].
- **Agendamento mensal:** o agendador do Fabric tem recorrência **mensal por dia do mês**, com fuso horário [F, REST [Job Scheduler](https://learn.microsoft.com/en-us/rest/api/fabric/core/job-scheduler/create-item-schedule), `MonthlyScheduleConfig`]. Conferir na tela do notebook (**Executar → Agendar**) [S].

### E.4 Aviso de falha

- Na tela de agendamento do notebook: **Notificações de falha** → adicionar usuários ou grupos. Envia e-mail **só para falhas de execução agendada** (não para execução manual), só para endereços internos (endereço externo não é aceito), com o nome do item, o erro e o link para o Monitor. Editar exige Contributor ou gravação no item [F, [Job Scheduler](https://learn.microsoft.com/en-us/fabric/fundamentals/job-scheduler)].
- Destinatários: o Caio e a conta do Rafael **no tenant da empresa** [C].
- **Falha silenciosa** [F, §1]: o diário termina "com sucesso" mesmo quando o faturamento do mês, o R3/R4 ou o reframe falham (só imprime `aviso:`). A T96 faz o diário falhar quando um HTML faltar ou divergir da Gold. Até lá, a conferência diária é abrir o HTML e ver a data.
- **Identidade:** a execução agendada roda com a identidade do dono do agendamento [S]. Por isso o agendamento fica com o Caio, e não com o Rafael (sem licença; o acesso pode cair).

---

## F. Cronograma dia a dia (26/11 a 03/12, dias úteis)

| Dia | Rafael | Caio | Agente | Feito quando |
|---|---|---|---|---|
| **qui 26/11 · Encontro 1** | aprova o plano; envia a mensagem da §G; no encontro, cola e roda o `als_kpi_completo` atual (com Gold se houver a confirmação escrita) e o `als_kpi_vendas`, se o item existir; manda ao agente os textos "COPIE DAQUI" | responde por escrito (lakehouse, `ds_forecast`, política); cria o schema; testa 1 HTML no SharePoint; diz se tem Pro, XMLA e Tabular Editor; informa o horário da Silver; diz se aceita o pipeline | T93 (mensal único), T94 (pacote só com os 3 notebooks e os parâmetros de produção) e T95 (roteiro do semântico), depois da aprovação; registra as respostas no 13 | confirmação escrita recebida; KPI 1 rodou no Fabric; T93–T95 prontas e com testes |
| **sex 27/11** | revisa o pacote novo; se o Caio liberar, roda a Validação (`segmento,cliente`) | — (assíncrono, se puder: biblioteca do SharePoint) | T96 (checagem HTML × Gold no diário e `conferir_saida` dos 4 HTML); corrige o que falhou no 26/11; T97 se você aprovar; `pytest` verde | pacote final gerado; testes verdes |
| **seg 30/11** | cola o **mensal** no item `als_kpi_completo` e o diário novo; roda o mensal (corte 01/11) e o diário com Gold; cola o `verificar_gold.py` → PRONTO; roda `semantico_pacote.py --schema ds_forecast` e manda o zip ao Caio | — (se puder, adiantar o §C.2) | lê as saídas, corrige, regera | Gold completa (17 tabelas); PRONTO para os 2 modelos |
| **ter 01/12 · Encontro 2 (dia 1 do mês)** | **de manhã:** roda o mensal (corte 01/12, rodada oficial) e o diário | cria `als_consumo` e `als_vendas` (§C.3–C.6); deixa a atualização automática ligada; roda a conferência DAX × SQL (§C.7) | apoio na criação; corrige o pacote do semântico se o deploy falhar | os 2 semânticos abrem com dados e a conferência bate |
| **qua 02/12 · Encontro 3** | roda o diário de novo (R3/R4 agora pelo semântico); confere os 4 HTML | agenda o diário (07:00) e o mensal (dia 1, 05:00), com aviso de falha; cria a pasta do SharePoint, as permissões e a cópia (pipeline ou manual); faz uma cópia de teste; dá as permissões dos semânticos | corrige o que falhar; prepara o aceite | agendamento salvo; 4 HTML no SharePoint com o link permanente |
| **qui 03/12 · entrega** | confere que o diário agendado das 07:00 rodou sozinho e que os 4 HTML têm leitura de 02/12; aceite (§H.2) | confirma a cópia do dia no SharePoint | fecha a documentação (06, 12, 13, BACKLOG) | checklist da §H.2 completo |

**Folga.** Se o Encontro 2 escorregar, juntam-se os Encontros 2 e 3 na quarta. O que não pode escorregar é a Gold gravada antes da criação dos semânticos. O mensal agendado só roda sozinho pela primeira vez em 01/01/2027: no aceite ele é conferido pela configuração, não pela execução.

---

## G. Mensagem para o Caio (pronta para enviar)

> Caio, bom dia. Para fechar a entrega de quinta 03/12, preciso de você nestes pontos. Peço as respostas 1 a 3 **por escrito** (aqui mesmo), porque são a condição para gravar tabelas.
>
> **Gravação (T71)**
> 1. **Lakehouse:** em qual lakehouse fica o schema `ds_forecast` da Gold? É o `LakehouseOel` ou outro? Está no mesmo workspace dos notebooks?
> 2. **Schema:** você pode criar o schema `ds_forecast` vazio nesse lakehouse? Os notebooks não criam schema, e só gravam tabelas com prefixo `als_fc_*` (17 tabelas, lista no anexo).
> 3. **Política:** confirma a gravação por "data de corte"? Cada rodada mensal acrescenta o seu corte, e regravar o mesmo corte substitui só as linhas dele (`replaceWhere`). A tabela de alertas é substituída inteira, e a diária é gravada por data de leitura.
>
> **Notebooks (só os 3, nenhum novo)**
>
> 4. Vou usar o item `als_kpi_completo` como **notebook mensal** (consumo e vendas juntos; você pode renomeá-lo para `als_kpi_mensal`), o `als_kpi_diario` e o `als_kpi_backtest`. O `als_kpi_vendas`, se existir, deixa de ser usado. Os três com o `LakehouseOel` anexado como padrão. Quem executa: eu, pelo portal, ou você?
>
> **Semânticos (ter 01/12)**
>
> 5. Você tem **Power BI Pro**? O **XMLA de leitura/gravação** está ligado na capacidade? Prefere criar pelo **Tabular Editor** (abre o TMDL pronto e implanta) ou pelo **Power BI Desktop**? Eu mando o pacote com os dois modelos, a célula de verificação e a conferência dos números.
> 6. Quem do time vai abrir os semânticos direto? Na F8 cada um precisa de Pro.
>
> **Agendamento (qua 02/12)**
>
> 7. A que horas termina a carga diária da Silver, e ela roda todo dia, inclusive no fim de semana? Proposta: diário às 07:00 todos os dias e mensal no dia 1 às 05:00, com e-mail de falha para nós dois. Os agendamentos ficam no seu nome.
> 8. Você aceita **um pipeline** (não é notebook) para encadear o diário, a cópia para o SharePoint e o e-mail de falha? Se não, ficam dois agendamentos e a cópia manual.
>
> **SharePoint**
>
> 9. Pela documentação da Microsoft, o SharePoint Online **baixa** arquivos HTML em vez de abri-los no navegador. Pode subir um HTML de teste e confirmar? Proposta: a biblioteca guarda os 4 arquivos com nome fixo e link permanente, e quem lê baixa e abre.
> 10. Qual site e biblioteca usar, quem cria a pasta e quem terá acesso? Os relatórios têm nome de cliente, então só grupos internos.
>
> Obrigado!

---

## H. Riscos e aceite

### H.1 Riscos com contingência

| # | Risco | Efeito | Contingência |
|---|---|---|---|
| 1 | A confirmação escrita não vem até 30/11 | sem Gold, sem DirectLake | rodar sem gravar; semânticos em Import sobre `Files/` (§C.9); relatórios pelos parquets |
| 2 | `ds_forecast` em outro lakehouse ou workspace | `schema_gold` qualificado não testado; nome de 4 partes não aceito pelo código | testar `databaseExists` numa célula temporária; mudança no `gold.py` (≈ 1 h) |
| 3 | O KPI 2 roda pela primeira vez no Fabric e falha (T59 nunca rodou) | KPI 2 sem número real | corrigir na sexta; repetir no mensal de 30/11; último recurso: previsão por consumo × R$/amostra, marcada como aproximação no R4 (26 §8) |
| 4 | O mensal único (T93) quebra no Fabric | rodada mensal parada | manter os pacotes antigos `als_kpi_completo` e `als_kpi_vendas` até 03/12 (mesmo código, dois notebooks) |
| 5 | Não há como criar o DirectLake (sem Pro, sem XMLA, sem ferramenta) | sem semânticos | caminho 2 ou 3 da §C.3; em último caso, Import; os HTML não dependem do semântico (leem a Gold) |
| 6 | DirectLake com lakehouse em modo schema não funciona [S] | item com erro | Import (§C.9) |
| 7 | O SharePoint baixa o HTML (esperado) | leitor não "abre no navegador" | opção 1 com instrução; depois, opções 2 ou 3 (§D.3) |
| 8 | Conector SharePoint em preview falha | cópia não automática | cópia manual diária (§D.4) |
| 9 | Falha silenciosa no diário (`aviso:`) | HTML velho ou incompleto com status "sucesso" | T96; até lá, conferência diária da data no HTML |
| 10 | Mensal e diário disputam a F8 | atraso ou fila | horários separados por 2 h, ou pipeline |
| 11 | Limites do DirectLake na F8 (arquivos e *row groups* acumulando) | fallback para DirectQuery ou falha | manutenção trimestral da tabela pelo Caio (§B) |
| 12 | CDN do Plotly bloqueada | executivo sem gráficos | T97 (Plotly embutido) |
| 13 | Relatórios com nome de cliente compartilhados demais | exposição de dados | só grupos internos; nunca "qualquer pessoa com o link" |
| 14 | 01/12 é dia 1 e dia de encontro | sobrecarga | rodar o mensal cedo, antes do encontro |
| 15 | Silver não diária ou atrasada | "diário" desatualizado | a data de leitura aparece no HTML; registrar a frequência real no 13 (D33) |

### H.2 Checklist de aceite (qui 03/12)

- [ ] Confirmação escrita de lakehouse, schema `ds_forecast` e política, arquivada (print ou e-mail).
- [ ] As 17 tabelas `als_fc_*` existem em `ds_forecast`; `verificar_gold.py` imprime **PRONTO** para os 2 modelos.
- [ ] `als_consumo` e `als_vendas` existem no workspace, em DirectLake (ou Import, como contingência registrada), com a atualização automática ligada.
- [ ] Conferência DAX × SQL (`conferencia_dax.md`): os 11 números batem.
- [ ] 4 HTML em `saida/relatorios/` e na pasta do SharePoint, com a **data de leitura de 02/12** (execução de 03/12).
- [ ] Ao menos **1 execução agendada do diário** rodou sozinha, sem colagem (status no Monitor).
- [ ] Agendamento mensal (dia 1) configurado, com aviso de falha para o Caio e o Rafael.
- [ ] Totais iguais entre executivo, técnico e Gold (checagem da T96 e `conferir_saida.py`).
- [ ] Link permanente compartilhado só com os grupos definidos; teste de "baixar e abrir" feito por um leitor.
- [ ] `python -m pytest` verde; `fabric_guard.py` só aceita `als_fc_*`.
- [ ] Documentação fechada pelo Organizador: 06, 12, 13 e BACKLOG (T91 `done`).

---

## I. Tarefas novas (BACKLOG, Bloco M)

| Tarefa | O quê | Quem | Depende |
|---|---|---|---|
| T93 | Notebook mensal único (`construir_mensal`, parâmetros desambiguados, `res_vendas`, teste de montagem) | agente | aprovação deste plano |
| T94 | `fabric_colar.py`: pacote padrão só com os 3 notebooks; opção para gravar `schema_gold = "ds_forecast"` e `gravar_gold = "1"` na célula de parâmetros | agente | T93; confirmação escrita para ligar a gravação |
| T95 | `semantico_pacote.py`: roteiro do Caio corrigido (Tabular Editor/XMLA ou Desktop ao vivo; atualização automática; credenciais; conferência) | agente | — |
| T96 | Diário: célula final que **falha** se faltar HTML ou se o total do HTML divergir da Gold; `conferir_saida.py` confere os 4 HTML | agente | T93 |
| T97 | Opcional: Plotly embutido nos executivos (sem CDN) | agente | sua decisão |
| T83 | SharePoint: biblioteca, permissões e caminho de cópia (pipeline ou manual), conforme §D | Caio | — |
| T91 | Aceite pela §H.2 | Rafael | T83, T96 |

## Fontes externas consultadas em 26/11/2026

- [Migrating from permissive to strict browser file handling](https://learn.microsoft.com/en-us/sharepoint/dev/solution-guidance/security-permissivesetting)
- [Allow or prevent custom script](https://learn.microsoft.com/en-us/sharepoint/allow-or-prevent-custom-script)
- [Direct Lake overview](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview) e [How Direct Lake works](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works)
- [Direct Lake in Power BI Desktop](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-power-bi-desktop)
- [Fabric licenses](https://learn.microsoft.com/en-us/fabric/enterprise/licenses)
- [Job Scheduler in Microsoft Fabric](https://learn.microsoft.com/en-us/fabric/fundamentals/job-scheduler) e [REST Create Item Schedule](https://learn.microsoft.com/en-us/rest/api/fabric/core/job-scheduler/create-item-schedule)
- [SharePoint Online File connector (copy activity)](https://learn.microsoft.com/en-us/fabric/data-factory/connector-sharepoint-online-file-copy-activity) e [Create alerts for pipeline runs](https://learn.microsoft.com/en-us/fabric/data-factory/create-alerts-for-pipeline-runs)
