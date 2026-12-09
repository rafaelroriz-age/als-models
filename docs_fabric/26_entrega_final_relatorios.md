# 26 · Entrega final: 4 relatórios de 2 semânticos, atualização diária (24/11/2026)

> **Plano vigente desde 24/11/2026** ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D35). Este plano substitui a definição de entrega do [25](25_plano_integracao_agente.md), que tinha o Data Agent (D26) e um HTML único (D34). O 25 continua como referência técnica da Gold `als_fc_*`, dos modelos M1–M6 e da rotina diária. As restrições de operação por colagem continuam valendo: D15–D19, sem API e só `als_fc_*`.
>
> **30/11/2026 (D40): sem modelos semânticos.** Os 4 relatórios continuam sendo a entrega, mas são gerados pelos notebooks a partir da Gold `ds_forecast`; as medidas dos semânticos `als_consumo`/`als_vendas` passam para `src/serving/medidas.py` e para as tabelas `als_fc_medidas_consumo`, `als_fc_medidas_vendas` e `als_fc_medidas_diario`. Onde este doc diz "semântico", leia "Gold + camada de medidas". Operação e pipelines: [31](31_notebooks_sem_semantico_e_pipelines.md).
>
> **Prazo: quinta-feira, 03/12/2026.** São 7 dias úteis, de 25/11 a 03/12.
>
> **Plano vigente desde 26/11/2026: [29](29_plano_vigente_entrega_03-12.md) (D38).** Este doc continua valendo para os entregáveis (§1–§3); o passo a passo (§6), o fluxo (§4) e os riscos (§8) passam para o 29. Mudanças: 3 notebooks (mensal = `als_kpi_completo` + `als_kpi_vendas`), schema `ds_forecast`; o SharePoint Online baixa o HTML em vez de abrir (29 §D).
>
> **Checklist operacional (25/11, substituído pelo 29):** [28](28_passo_a_passo_ate_03-12.md) detalha o §6 deste doc: o que rodar no Fabric, tabelas e schema, criação dos semânticos, automação diária e as decisões pendentes.

## 1. O que será entregue

| # | Entregável | Fonte | Leitor |
|---|---|---|---|
| S1 | Semântico **`als_consumo`** (KPI 1: Real e Potencial) | Gold `als_fc_*` de consumo | relatórios R1 e R2 e Power BI do time |
| S2 | Semântico **`als_vendas`** (KPI 2: faturamento derivado do consumo) | Gold `als_fc_*` de vendas | relatórios R3 e R4 |
| R1 | **Consumo · executivo** | S1 | gestão, comercial e laboratório |
| R2 | **Consumo · técnico** | S1 | Rafael, Caio e time de dados |
| R3 | **Vendas · executivo** | S2 | gestão e comercial |
| R4 | **Vendas · técnico** | S2 | Rafael, Caio e time de dados |

Formato dos relatórios:
- São **HTML**: uma página por relatório, sem script nem recurso externo, legível no celular. O padrão é o da T82.
- São gerados **a partir dos semânticos** por um notebook e publicados no **SharePoint**.
- Não há relatório Power BI. O semântico fica disponível para quem quiser montar um.

**Atualização diária.** Todo dia, depois da carga da Silver:
1. o notebook diário recalcula o realizado do mês dos dois KPIs;
2. os semânticos DirectLake passam a refletir a Gold;
3. os 4 HTML são regravados e copiados para o SharePoint.

A **previsão** continua **mensal** e é regravada no fechamento do mês pelo `als_kpi_completo` e pelo `als_kpi_vendas`. Retreinar o modelo todo dia não faz sentido com dado mensal ([25](25_plano_integracao_agente.md) §5).

**Escopo de países (25/11, T52 e T53):** os dois KPI (consumo de amostras e vendas) precisam de **Brasil, Chile, México, Tchéquia e Turquia**. Pelo diagnóstico de 25/11 ([27](27_investigacao_paises.md) §3.1), esses países têm amostras recentes na bronze, então a falta está depois da origem. Arábia Saudita e Reino Unido estão cadastrados mas sem amostras; sem confirmação, aparecem como "sem dados" nos relatórios. **Causa fechada em 25/11 (consultas 1–8, 27 §5): H6.** Os países já entram no forecast, mas as saídas não os identificam. Decisão: a **T53 completa** (país pelo `operacao_id`, laboratório, grupo_lab, lab_principal e moeda) entra nesta entrega, como filtro nos 2 semânticos e nos 4 HTML. Vendas de fora do Brasil dependem da H7 (consultas 9–11 do 27 §3.1b).

**Fora desta entrega (D35):**
- Fabric Data Agent: pacote T74, G6 da T75, cenários T78 e função T79. O código fica no repositório, congelado.
- Frascos (M6: T77 e T80).
- LightGBM corrigido (T64).
- Previsão por laboratório (T54).

## 2. Os dois semânticos

**Pronto em 25/11 (T84):** `python -m src.serving.semantico.gerar` gera os dois modelos, cada um nas variantes Import e DirectLake (`src/serving/semantico/als_consumo*.SemanticModel/` e `als_vendas*.SemanticModel/`), a partir do mesmo contrato e das mesmas regras de medida ([README do semântico](../src/serving/semantico/README.md)). `--listar` mostra as tabelas Gold que cada um exige. O modelo único anterior (`als_oilmodel`) foi removido.

| Semântico | Fatos (Gold `als_fc_*`) | Dimensões | Pastas de medidas |
|---|---|---|---|
| `als_consumo` | `forecast_consumo`, `pct_achieved`, `alertas`, `resumo_cliente`, `cenarios`, `backtest_metricas`, `acompanhamento_diario` | `dim_entidade`, `dim_cliente`, `dim_segmento`, `dim_periodo` | Consumo Real, Intervalo p10–p90, Potencial, % Achieved, Alertas, Mês corrente, Resumo por cliente, Backtest |
| `als_vendas` | `forecast_vendas` (T60), `vendas_mensal`, `vendas_parametros`, `vendas_classes` (T85, pronto), `backtest_metricas` | `dim_cliente`, `dim_segmento`, `dim_periodo` | Vendas (KPI 2), Faturamento realizado, R$ por amostra, Classes de cliente, Backtest |

**Pacote do Caio (25/11):** `python scripts/semantico_pacote.py --schema <nome>` gera `dist/semantico/` (fora do git) com os dois TMDL DirectLake já com o schema, os dois Import de contingência, `prep_ai/`, `verificar_gold.py` (célula só de leitura que diz PRONTO ou NÃO PRONTO por modelo, com tabela e coluna que faltam), `conferencia_dax.md` (cada medida-chave × o SELECT da Gold que deve dar o mesmo número) e `roteiro_caio.md` (ordem: Gold, verificação, item, reframe, conferência).

`backtest_metricas` é uma tabela Gold só, com a coluna `kpi`, e está nos dois; cada modelo mede só o seu KPI. EBIT fica fora (sem fonte, D2). O faturamento do mês corrente (`vendas_diario`, T90) entra no `als_vendas` quando o diário o gravar.

**Tabelas Gold que precisam existir antes de o Caio criar os itens** (`gerar --listar`): consumo = `als_fc_forecast_consumo`, `pct_achieved`, `alertas`, `resumo_cliente`, `cenarios`, `backtest_metricas`, `acompanhamento_diario` e as 4 `dim_*`; vendas = `als_fc_forecast_vendas`, `vendas_mensal`, `vendas_parametros`, `vendas_classes`, `backtest_metricas` e as `dim_*`. A `forecast_vendas` só existe depois da T60: sem ela o `als_vendas` não pode ser criado (ou sai sem essa tabela).

Como os semânticos são montados:
- **Modo DirectLake** sobre o schema Gold (D31). O Rafael gera o TMDL e o Caio cria os dois itens (D32).
- **Pré-requisito: o DirectLake só lê tabelas Delta já gravadas no OneLake** (seção `Tables/` do lakehouse, no schema Gold). Ele não lê os parquets de `Files/` e não carrega nada para o item. Logo, **todas as tabelas da coluna "Fatos" e "Dimensões" acima precisam existir fisicamente antes de o Caio criar o item**; senão a tabela do TMDL fica sem fonte e o item falha ou abre vazio. Isso inclui as `als_fc_dim_*`, `als_fc_acompanhamento_diario` e as tabelas de vendas.
- **Atualização:** o DirectLake não copia dados, mas o item só enxerga uma gravação nova depois do *reframe*. Por isso o diário chama `refresh_dataset` nos dois semânticos ao fim da gravação. Não é "reflete sozinho".
- **Sem o nome do schema, ou sem as tabelas gravadas, há uma contingência:** modo Import sobre os parquets de `Files/als_oilmodel/saida/`. O Import lê os arquivos, não exige tabela Delta, mas carrega os dados no item e depende de refresh agendado. O gerador já tem esse modo.
- **Dimensões:** as tabelas `als_fc_dim_*` são as mesmas para os dois semânticos e são gravadas uma vez só (pela gravação do KPI 1, que precisa rodar antes do `als_vendas`).

## 3. Os quatro relatórios

| Relatório | Conteúdo | Base de código |
|---|---|---|
| **R1 · Consumo executivo** | Caixa "Como ler"; previsão de 3 e 12 meses com faixa p10–p90 e comparação com o ano anterior; total mensal; mês corrente (realizado, % do previsto, projeção por segmento); % Achieved por segmento; alertas; 10 maiores clientes com a ação sugerida | `src/serving/relatorio_executivo.py` (T92, D37: Plotly + filtros) |
| **R2 · Consumo técnico** | Versão e data de corte do modelo; backtest por nível (WAPE, viés, cobertura p10–p90 contra a régua); gates G4 e G5; auditoria das saídas; potencial e benchmark; churn (AUC, Brier, precisão top-50); limitações conhecidas | `src/serving/relatorio_html.py` (T92: relatório técnico da rodada no layout ALS), `scripts/relatorio_rodada.py` (parte técnica), `src/serving/relatorio_backtest.py`, `src/serving/auditoria_html.py` |
| **R3 · Vendas executivo** | Faturamento previsto para 3 e 12 meses com faixa; realizado do mês contra o previsto; quebra por segmento e por componente (recorrente, não recorrente, churn); comparação com o ano anterior; filtros combináveis de segmento, país e laboratório (D41) | molde do R1 e `src/serving/layout_als.py` |
| **R4 · Vendas técnico** | H1 (cross-check do Zoho) e H2 (kit × análise) com número; R$ por amostra e defasagem amostras → faturamento; backtest do forecast de vendas (WAPE); componentes; hipóteses e aproximações | `src/features/receita.py`, `src/features/crosscheck.py`, `src/pipeline/vendas.py` |

**Leitura dos semânticos (T86).** O `src/serving/leitor_semantico.py` tenta três caminhos, nesta ordem:
1. No Fabric, consulta as medidas com `sempy.fabric.evaluate_dax(semantico, consulta)`.
2. Se a consulta falhar, por exemplo por falta de permissão, lê as mesmas tabelas Gold por Spark (`relatorio_executivo.ler_tabelas`).
3. Localmente, lê os parquets do contrato.

**Estilo (D37, T92).** Os quatro seguem a referência `relatorio_entrada_producao.html`: `src/serving/layout_als.py` (cabeçalho, navegação, cartões, painel de filtros, capa de PDF) e `src/serving/viz_als.py` (Plotly, paleta e base comum). Os executivos têm filtros (laboratório, segmento, classe, porte, alerta, ação, cliente) e, por isso, JavaScript.

**Linguagem (T136, 02/12/2026).** Os quatro falam português claro, para quem não é da área de dados. Os rótulos vêm de um glossário único em código, `src/serving/glossario.py`, usado pelo Python dos 4 e pelo JavaScript dos executivos (`window.ALS.G`, em `viz_als.JS_BASE`):

| Antes | Agora |
|---|---|
| % Achieved | % do potencial atingido (curto: "% do potencial") |
| churn (classe / componente) | Parado (cliente perdido) / perda com clientes perdidos |
| Forecast, Forecast 27 | previsão; a planilha aparece uma vez só, entre parênteses: "planilha comercial (Forecast 27)" |
| backtest | teste no passado |
| benchmark, gap | referência, potencial não capturado / diferença |
| top 10 | 10 maiores |
| lgbm / LightGBM | modelo de aprendizado de máquina |
| p10 / p50 / p90 (executivos) | cenário baixo / provável / alto; faixa provável |
| sem_segmento | Sem segmento |
| recorrente_base, nao_recorrente, var_mercado, faturamento_p10… | base recorrente, não recorrente, variação de mercado, cenário baixo… |

Nos executivos também saíram WAPE, G4/G5, D2/D3, T53, quantil, horizonte e identificadores de código. No técnico as siglas ficam, explicadas na primeira vez (p50 = cenário provável; WAPE = soma dos erros ÷ soma do realizado; G4 = formato das saídas; G5 = faixa provável), e nomes de tabela e de checagem do apêndice vão em `<code>`.

Checagem: `python scripts/conferir_saida.py --html PASTA` ganhou `estrangeirismo` (nos 4) e `jargao` (nos executivos). Ela lê o texto que o leitor vê: a página, os textos do JavaScript do relatório (sem a biblioteca Plotly), os rótulos dos dados embutidos e dos gráficos; texto em `<code>` não conta. Nos HTML de 01/12 (`data/resultados/resultados_0112_1949`), os 4 reprovam: consumo técnico com 46 termos (Achieved 23×, backtest 7×, top 10 7×, benchmark 3×…), consumo executivo com 18 estrangeirismos e 46 termos de jargão (sem_segmento 25×, p10/p50/p90 16×, quantis 2×…), vendas executivo com 7 e 14 (churn 4×, backtest 2×, p10/p50/p90 9×, D3 2×…) e vendas técnico com 14 (Forecast 6×, backtest 4×, churn 4×). Regerados com o código atual a partir dos parquets da mesma pasta, os 4 passam, com **os mesmos números**: totais de conferência, dados embutidos dos executivos, gráficos e células numéricas das tabelas idênticos (teste `tests/test_t136_linguagem.py`, com a impressão numérica gravada antes da mudança em `tests/t136_numeros_antes.json`). Pytest em 02/12 (por partes, a máquina não aguenta a suíte inteira de uma vez com outros jobs): todos passam, menos 8 que já falhavam no commit base 624ea9c8 (5 da T135 reaberta, `test_layout_als::test_pagina_padrao_als` e os 2 `test_serving[real]`, que pedem `data_corte` nos alertas reais).

Os relatórios recebem dataframes e não sabem de onde os dados vieram. Valem para os quatro:
- são estáveis: a mesma entrada gera o mesmo arquivo;
- têm testes em `tests/`;
- ficam fora do git quando trazem nome de cliente.

**T151 (09/12/2026): churn por segmento no consumo.** Os dois relatórios de consumo mostram, por segmento, **clientes perdidos** (classe parado), **em risco alto** (M4 ≥ 0,5), **amostras por ano perdidas** (realizado dos 12 meses anteriores aos últimos 12, dos perdidos; sem ano anterior, 0) e **% do segmento** (perdidas ÷ realizado desses mesmos 12 meses no segmento). Mesma conta nos dois: `src/serving/churn_segmento.py` (`marcar`, `por_segmento`), lida do `resumo_cliente`. Técnico: quatro colunas novas na tabela de segmentos da seção 4 (`relatorio.py`) e nota de leitura (`relatorio_texto.nota_churn`). Executivo: bloco "Clientes perdidos e em risco alto por segmento" na seção de segmentos, recalculado no navegador só com os clientes que passam nos filtros (país, laboratório, classe, porte, alerta, ação, cliente); o payload ganhou `cli.ch`, `cli.ch_perd`, `cli.ch_ant` e `churn`. Cliente de classe `sem_primeiro_envio` (37 R4) ou `pausa_sazonal` (37 R3, T141) fica fora de perdidos e de risco alto, com coluna própria; entidade só do Protheus (sem amostra no S360) não está no `resumo_cliente`, logo nunca entra. Rótulos no glossário (`EM_RISCO_ALTO`, `PERDIDAS_ANO`, `PCT_SEGMENTO`, `SEM_PRIMEIRO_ENVIO`, `PAUSA_SAZONAL`; `ROTULOS_JS` para o executivo). Testes: `tests/test_churn_segmento.py` (11, incluindo antes/depois: com a função desligada, os demais números do técnico e do payload do executivo saem iguais). Limites: a classe `sem_primeiro_envio`/`pausa_sazonal` só aparece no `resumo_cliente` quando a rodada gravar essa classe (hoje a classe vem de `regras.classificar_clientes`, que não as produz; sem elas, os dois casos entram como perdido se a classe for `churn`); o % usa só quem tem 24 meses de histórico.

## 4. Fluxo diário

```text
carga diária da Silver (pipeline do time de dados)
        ▼
als_kpi_diario (agendado pelo Caio, T90)
   ├─ KPI 1: realizado do mês, % do previsto, alertas ─► als_fc_acompanhamento_diario   (T81, pronto)
   ├─ KPI 2: faturamento realizado do mês ─────────────► als_fc_vendas_diario           (T90, novo)
   ├─ semânticos als_consumo e als_vendas (leem as Delta já gravadas em Tables/; refresh_dataset faz o reframe)
   └─ 4 HTML ─► Files/als_oilmodel/saida/relatorios/{consumo,vendas}_{executivo,tecnico}.html
        ▼
cópia diária para o SharePoint (fluxo do Caio, T83)

No dia 1 de cada mês: als_kpi_completo (KPI 1) e als_kpi_vendas (KPI 2) regravam as previsões
```

## 5. Tarefas

| Tarefa | O quê | Quem |
|---|---|---|
| T84 | Dividir o semântico em `als_consumo` e `als_vendas` (`gerar.py --semantico`) | Rafael, local |
| T85 | Gold de vendas: o `als_kpi_vendas` grava `als_fc_vendas_mensal`, `als_fc_vendas_parametros` e `als_fc_forecast_vendas` com contrato G4 | Rafael, local |
| T59 | Rodar o `als_kpi_vendas` no Fabric e fechar H1 e H2 | Caio cola e roda |
| T60 | `forecast_vendas`: consumo p50 × R$ por amostra do segmento, com defasagem e componentes, e backtest | Rafael, local |
| T86 | Leitor dos semânticos (`leitor_semantico.py`) com os fallbacks | Rafael, local |
| T87 | R1 · Consumo executivo | Rafael, local |
| T88 | R2 · Consumo técnico | Rafael, local |
| T89 | R3 e R4 · Vendas executivo e técnico | Rafael, local |
| T90 | Diário completo: faturamento do mês, atualização dos semânticos e geração dos 4 HTML | Rafael, local; Caio agenda |
| T83 | Cópia diária para o SharePoint | Caio |
| T91 | Aceite: `conferir_saida.py` confere os 4 HTML e os 2 semânticos; checklist da §7 | Rafael |

## 6. Passo a passo até quinta 03/12

### Qua 25/11 (local)
- [x] Documentar a entrega (D35, este doc, LEIA-ME, AGENTS, backlog).
- [ ] **Mensagem ao Caio:**
  - marcar os 3 encontros (qui 26/11, ter 01/12 e qua 02/12);
  - pedir **o nome do schema Gold**;
  - perguntar quem cria a pasta no SharePoint e o fluxo de cópia.
- [x] Fazer a T84: dividir o semântico, com testes verdes (feita em 25/11).
- [x] Fazer a parte local da T85: contratos G4 de `vendas_mensal`, `vendas_parametros` e `vendas_classes`, gravação no `als_kpi_vendas` (parquet na raiz de `saida/` e Gold com `gravar_gold`) e testes.

### Qui 26/11 (local e **Encontro 1** com o Caio)
- [ ] Local: fazer a T85 (Gold de vendas) e a T86 (leitor); regerar o pacote com `python scripts/fabric_colar.py`.
- [ ] Encontro 1:
  - o Caio informa o schema Gold;
  - o Caio roda o `als_kpi_completo` com `gravar_gold` ligado, para gerar a Gold do KPI 1;
  - o Caio roda o `als_kpi_vendas` (**T59**);
  - rodar com o Caio as consultas 9–11 do [27](27_investigacao_paises.md) §3.1b (segmento por país) e levar as perguntas da H7 e de Arábia Saudita/Reino Unido.
- [ ] Baixar as saídas e conferir com `python scripts/conferir_saida.py`.

### Sex 27/11 (local)
- [ ] Fazer a T60 (forecast de vendas) com os números reais da T59.
- [ ] Fazer a T87 (R1) e a T88 (R2) e gerar os dois relatórios de consumo sobre os dados baixados.
- [x] **Antecipado para 25/11 (pedido do usuário):** T53 (país e laboratório), T60 (forecast de vendas), T86 (leitor), T87–T89 (R1–R4) e T90 (diário com os 4 HTML e o reframe). Os 3 notebooks finais estão no pacote de colagem; ordem de execução no [28](28_passo_a_passo_ate_03-12.md) §4.

### Seg 30/11 (local)
- [ ] Fazer a T89 (R3 e R4).
- [ ] Fazer a T90 (diário completo).
- [ ] Regerar o pacote e os dois TMDL com `python -m src.serving.semantico.gerar --semantico consumo|vendas --modo directlake --schema <nome> --saida <fora do git>`.
- [ ] Passar o `python -m pytest` inteiro, verde.

### Ter 01/12 (**Encontro 2**)
- [ ] **Primeiro a Gold, depois o semântico:** o Caio cola e roda o `als_kpi_vendas` gravando a Gold e o `als_kpi_diario` completo. Conferir no lakehouse (`Tables/`, schema Gold) que existem todas as `als_fc_*` dos dois semânticos (consumo, vendas, dimensões, acompanhamento e vendas diário).
- [ ] Só então o Caio cria os itens `als_consumo` e `als_vendas` a partir do TMDL e roda o *reframe*.
- [ ] Abrir os 4 HTML em `Files/als_oilmodel/saida/relatorios/` e conferir os números contra a Gold.

### Qua 02/12 (correções e **Encontro 3**)
- [ ] Corrigir o que falhou na terça.
- [ ] O Caio agenda o `als_kpi_diario` depois da carga da Silver, e o `als_kpi_completo` e o `als_kpi_vendas` no dia 1 de cada mês.
- [ ] O Caio configura a cópia dos 4 HTML para o SharePoint (T83) e faz uma publicação de teste.

### Qui 03/12 (**entrega**)
- [ ] Conferir se a execução agendada da madrugada gerou os 4 HTML com a data de hoje, já no SharePoint.
- [ ] Fechamento pelo Organizador: 06, 12, 13 e BACKLOG.
- [ ] Apresentar os 4 relatórios.

## 7. Aceite

1. Os 2 semânticos estão criados no workspace e leem as tabelas Delta `als_fc_*` gravadas no OneLake (DirectLake), ou os parquets na contingência (Import).
2. Os 4 HTML estão no SharePoint e têm a data da última leitura diária.
3. Ao menos **1 execução diária agendada** rodou sozinha, sem colagem.
4. Os números batem entre o executivo, o técnico e a Gold. O total previsto de cada KPI é igual nos dois relatórios, conferido com `conferir_saida.py`.
5. O `python -m pytest` está verde e a barreira `fabric_guard.py` só aceita a gravação de `als_fc_*`.

**Registro do aceite (T91, 08/12/2026, worktree `backlog-T91`).** Situação por item:

| Item | Situação | Como foi conferido |
|---|---|---|
| 1 · semânticos | não se aplica desde 30/11 (D40, doc 31): sem semântico, o diário grava as medidas em `als_fc_medidas_*` | — |
| 2 · 4 HTML com data da leitura | o script confere: os 4 existem em `relatorios/`, o executivo de cada KPI traz `data_leitura`, e executivo e técnico têm a mesma data | `scripts/conferir_saida.py` (bloco "relatórios"), `totais_relatorio.conferir(exige_leitura=True)`. A cópia no SharePoint é T83, bloqueada e fora do aceite (usuário, 02/12) |
| 3 · execução agendada sozinha | **não comprovada** | Não há registro de execução das 07:00 no Monitor: o doc 31 §3.6 e §4 seguem sem marca e o doc 32 mantém "Primeira execução agendada sozinha ☐ 02/12". O agente não lê o Monitor do Fabric. Para fechar: anexar aqui o nome da execução, o horário e o `CHECAGEM OK` do diário |
| 4 · totais iguais entre executivo, técnico e Gold | o script confere os totais de consumo (previsão de 3 meses, `data_corte`) e de vendas (faturamento de 3 meses) entre os 4 HTML e os parquets da pasta | `totais_relatorio.conferir` com `esperado_pasta` (T96). A checagem de `relatorios/` ausente agora reprova (código 1) |
| 5 · pytest e `fabric_guard.py` | `python -m pytest` deu **845 passed, 10 skipped, 3 failed** (19 min, 08/12). As 3 falhas são as já conhecidas do T136 (sem relação com esta mudança): `test_layout_als::test_pagina_padrao_als`, `test_serving::test_consultas_rodam_e_batem_com_o_parquet[real]` e `test_serving::test_dashboard_das_saidas_do_parquet[real]`. `fabric_guard.py` não mudou nesta tarefa | `python -m pytest` |

Mudança de código (T91): a pasta `relatorios/` deixou de ser opcional (sem ela, a conferência reprova com "pasta relatorios/ não baixada"); o executivo precisa trazer `data_leitura` (`exige_leitura`); e, quando o técnico também traz a data, ela tem de bater com a do executivo. Testes: `tests/test_totais_relatorio.py::test_exige_data_leitura_no_executivo` e `tests/test_conferir_saida.py::test_referencia_local_confere_com_ela_mesma` (espera código 1, porque `data/serving` não tem `relatorios/`).

**Checklist (§7) fica sem marca até o item 3.** Sem uma execução agendada comprovada, o aceite não fecha.

## 8. Riscos

| Risco | Efeito | Contingência |
|---|---|---|
| O `als_kpi_vendas` falha ou demora na quinta 26/11 (T59) | KPI 2 sem número real | Segunda tentativa no encontro 2. Se falhar de novo: previsão de vendas = consumo p50 × R$ por amostra histórico (fórmula do `cenarios.py`), marcada como aproximação no R4 |
| Nome do schema Gold não informado, ou tabelas `als_fc_*` ainda não gravadas em `Tables/` | Sem DirectLake (ele só lê Delta no OneLake) | Semânticos em Import sobre os parquets; relatórios leem os parquets pela T86 |
| Semântico criado antes de a Gold existir | Item vazio ou com erro de fonte | Ordem fixa: gravar a Gold, conferir `Tables/`, criar o item, fazer o reframe |
| `evaluate_dax` sem permissão no notebook | O relatório não lê o semântico | Fallback para a Gold por Spark (mesmas tabelas, mesmo resultado) |
| Agenda do Caio | Os encontros escorregam | Os encontros 2 e 3 podem ser juntados na terça; a quarta fica de folga |
| Fluxo do SharePoint não sai a tempo | Os HTML ficam só em `Files/` | Entregar com o link do OneLake e publicar no SharePoint depois |
| Carga da Silver não é diária | O "diário" atualiza menos vezes | O agendamento segue a carga real; registrar a frequência medida no 13 (D33) |
