# 25 · Plano de integração com o Fabric Data Agent (18/11/2026)

> **Substituído em 24/11/2026 pelo [26](26_entrega_final_relatorios.md) (D35):** a entrega final passa a ser 4 relatórios HTML (técnico e executivo × KPI) gerados por 2 semânticos (`als_consumo`, `als_vendas`), atualizados diariamente; o Data Agent sai do escopo. Este doc fica como referência técnica da Gold `als_fc_*`, dos modelos M1–M6, do diário (T81) e do HTML (T82).
>
> Plano vigente de 18/11 a 24/11/2026 ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D26–D29). Substitui a definição de entrega do [06](06_plano_execucao.md) §6 de 12/11 (relatório + dashboard + semântico em Import). As restrições de operação por colagem (D15–D19) continuam valendo, exceto a proibição de tabela permanente, que caiu (D27).

## 1. Por que o plano mudou

A entrega final é um conjunto de **modelos de ciência de dados que alimentam o agente que a ALS já tem no Fabric**: o **Fabric Data Agent** nativo. Isso retoma o que o Caio disse na reunião de 21/10 (1:04): "o objetivo final é que a gente tenha um agente com o conhecimento desses dados".

| Antes (12/11) | Agora (18/11) |
|---|---|
| Entrega = relatório na tela + dashboard HTML + semântico em Import | Entrega = tabelas Gold + semântico DirectLake + configuração e avaliação do Data Agent |
| Sem tabela permanente (D13) | Tabelas Delta `als_fc_*` autorizadas pelo Caio (D27) |
| Agente e API/MCP na fase seguinte (D25) | O agente é o consumidor principal; sob demanda em dois degraus (D28) |
| KPI 1 e KPI 2 | KPI 1, KPI 2 e modelos auxiliares para o comercial (D29) |

**Fato técnico que organiza o plano.** O Data Agent só lê **tabelas** (lakehouse, warehouse), **modelos semânticos** e bancos KQL. Ele não lê parquet em `Files/` e não executa modelo: transforma a pergunta em SQL, DAX ou KQL sobre o que está gravado. Daí duas consequências:

1. O resultado em lote vira **tabelas Delta Gold** e um **semântico DirectLake preparado para IA**.
2. O cálculo "sob demanda" tem dois degraus: primeiro uma **tabela de cenários pré-calculados** que o Data Agent consulta; depois uma **função** (User Data Function ou endpoint de modelo MLflow) chamada por um agente orquestrador (Copilot Studio ou Foundry). Sozinho, o Data Agent não chama função.

## 2. Arquitetura alvo

```text
LakehouseOel: bronze_/silver_ de S360, Protheus e Zoho              (só leitura)
        │   notebooks als_* (criados pelo Caio, código colado)
        ▼
temp views v_als_*  ──►  modelos M1–M6 + gates G0–G5
        ▼
Gold Delta als_fc_* (lakehouse autorizado, append por data_corte com replaceWhere)
        ├──► semântico DirectLake (descrições, sinônimos, Prep data for AI)
        │          └──► Fabric Data Agent (DAX) ──► Teams / Copilot Studio / agente do CRM
        ├──► Fabric Data Agent (SQL direto em als_fc_resumo_cliente e als_fc_cenarios)
        ├──► Power BI e SQL do time comercial
        └──► relatório na tela (conferência da rodada)
Sob demanda (degrau 2): modelo MLflow ──► prever_cenario (UDF ou endpoint) ◄── orquestrador
```

O Data Agent recebe como fonte **só** o semântico e as tabelas `als_fc_*`, nunca Bronze, Silver nem a Gold do agente atual. Isso limita o que ele pode expor de dado de cliente.

## 3. Entregáveis

| # | Entregável | Consumidor | Tarefa |
|---|---|---|---|
| E1 | **Tabelas Gold Delta** (resumo por cliente feito na T72, 24/11) `als_fc_*` com o contrato G4, descrições de coluna em português e a tabela larga `als_fc_resumo_cliente` (1 linha por cliente: previsão de 3 e 12 meses, potencial, % Achieved, risco de churn, alerta, frascos, ação sugerida, explicação em texto) | Data Agent (SQL), Power BI, SQL da Keli | T56, T72 |
| E2 | **Semântico DirectLake** sobre E1 (o TMDL da T34 já gera `--modo directlake`), com sinônimos, descrições e *Prep data for AI* (instruções de IA, respostas verificadas) | Data Agent (DAX), Power BI | T35, T73 |
| E3 | **Pacote de configuração do Data Agent**: instruções do agente, instruções por fonte, 20–30 consultas-exemplo SQL/DAX e glossário, gerados do contrato por script e colados pelo Caio | Caio | T74 |
| E4 | **Perguntas-ouro e avaliação (gate G6)**: perguntas de negócio com resposta esperada calculada das tabelas, rodadas contra o agente num notebook | aceite do agente | T75 |
| E5 | **Cenários**: `als_fc_cenarios` pré-calculada (degrau 1) e função `prever_cenario` (degrau 2, se o Caio habilitar) | Data Agent, orquestrador | T78, T79 |
| E6 | **Rotina mensal**: o notebook regrava a Gold, o semântico atualiza e o G6 roda de novo | Caio | T61 |

O relatório na tela continua como ferramenta de conferência da rodada. O dashboard HTML local fica como está, sem investimento novo.

**Relatório HTML de forecast a partir da Gold (T82, 24/11/2026, D34).** `src/serving/relatorio_forecast.py`: `ler_tabelas(spark=, schema_gold=)` lê `<schema_gold>.als_fc_forecast_consumo` (só nível segmento e último corte), `als_fc_resumo_cliente` (último corte), `als_fc_alertas` e `als_fc_acompanhamento_diario` (última leitura) por Spark SQL; `ler_tabelas(pasta=)` lê os mesmos parquets do contrato (local ou `Files/.../saida/`). `validar_entrada` é o contrato de entrada (forecast e resumo obrigatórios; diário e alertas opcionais; colunas exigidas ⊂ contrato G4). `html(tabelas)` gera uma página só, sem script nem recurso externo, `max-width` 720 px e cartões em 2 colunas (cabe no celular): previsão de 3 e 12 meses com faixa p10–p90 e comparação com o ano anterior, gráfico SVG do total mensal, mês corrente da leitura diária (realizado, % do previsto, projeção e situação por segmento), previsão por segmento, alertas do mês parcial e do último mês fechado, e os 10 maiores clientes com ação sugerida (ação e explicação do `resumo_cliente`). Estável: sem hora de geração, ordenação com desempate, mesma entrada → mesmo arquivo. Gerado na Etapa D4 do `als_kpi_diario` em `Files/als_oilmodel/saida/relatorio_forecast.html` (Gold com `gravar_gold` ligado; senão os parquets), de onde o fluxo da T83 publica no SharePoint. Local: `python -m src.serving.relatorio_forecast --pasta data/serving --saida relatorio_forecast.html` (referência out/26: ~15 KB, 0,5 s). Testes: `tests/test_relatorio_forecast.py`.

## 4. Catálogo de modelos

Cada modelo grava na Gold: previsão ou score, faixa p10–p90 ou probabilidade calibrada, `versao_modelo` (commit), `data_corte` e uma explicação curta em texto.

| Modelo | Pergunta típica do agente | Estado em 18/11 | Reuso |
|---|---|---|---|
| **M1** Consumo (KPI 1 Real), segmento/cliente/equipamento | "Quanto o cliente X vai mandar de amostras no próximo trimestre?" | backtest real feito: Theta no segmento, MM3 no cliente ([23](23_resultados_rodada_2.md)); T64 e T67 abertas | `src/models/`, `src/pipeline/dev.py`, `src/pipeline/backtest_fabric.py` |
| **M2** Potencial e % Achieved | "Quais clientes estão mais abaixo do potencial?" | pronto; benchmark a revisar (T68) | `src/models/potencial.py` |
| **M3** Vendas e faturamento (KPI 2) | "Quanto vamos faturar em mar/27 no segmento Y?" | funções prontas, sem número real (T58–T60) | `src/features/receita.py`, `src/features/crosscheck.py` |
| **M4** Risco de churn por cliente (novo) | "Quem tem risco de parar de mandar amostra?" | **feito (T76, 24/11)**: LightGBM calibrado (logística como régua e reserva), backtest real em 12 cortes: AUC 0,89, Brier 0,128, precisão top-50 0,93, F1 0,73 no limiar 0,5 ([16 §7](16_decisao_modelos.md)); probabilidade e 3 fatores no `als_fc_resumo_cliente` | `src/models/churn.py`, `src/pipeline/dev.py` (`gerar`), `scripts/backtest_churn.py` |
| **M5** Queda de consumo | "Quem caiu mais de 20%?" | pronto (RN-05); melhoria na T67 | `alertas.alertar_queda` |
| **M6** Frascos e recompra (novo; caso citado pelo Diego em 21/10) | "Quem vai precisar de frascos?" | a construir: estoque estimado = kits comprados (CFOP x102) − amostras consumidas, e dias até acabar; depende do que é a "ordem de compra" (T71) | `receita.tipo_cfop`, base cliente-mês |

## 5. Rodadas

### Rodada 0: alinhamento com o Caio (T71)

Uma reunião ou mensagem. Absorve o que falta da T55.

1. Qual Data Agent existe: fontes atuais, instruções, quem usa e que perguntas recebe. Existe orquestrador (Copilot Studio ou Foundry) que poderia chamar uma função?
2. Tabelas Delta por escrito: em que lakehouse, prefixo `als_fc_*`, schema e política de gravação (append por `data_corte` com `replaceWhere`, ou só a última rodada; pergunta do [24](24_validacao_medalhao.md) §5).
3. Quem cria o semântico DirectLake e adiciona as fontes ao Data Agent.
4. MLflow, User Data Functions e endpoint de modelo estão habilitados no tenant?
5. O que é a "ordem de compra" (M6).

**Respostas de 18/11 ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D30–D33):**

| # | Resposta | Efeito |
|---|---|---|
| 1 | Orquestrador é o **Azure AI Foundry**; fontes e usuários do Data Agent atual não informados | Degrau 2 viável (T79) |
| 2 | **Schema Gold novo**, nome a definir | T56 com parâmetro `schema_gold`; gravação espera o nome |
| 3 | O Caio cria o item do semântico; o **Rafael constrói** o TMDL | T73 entrega TMDL pronto para criar |
| 4 | MLflow, UDF e endpoint **habilitados ou liberados a pedido** | T79 sem bloqueio de habilitação |
| 5 | Pipeline da bronze/silver **já automatizado, provavelmente diário** | Near real time = realizado e alertas diários (tabela acima) |
| 6 | "Ordem de compra" vem de **alguma tabela do S360**, a descobrir | T80 (consulta de descoberta) antes da T77 |

### Rodada 3: KPI 1 pronto para o agente (lote)

- **Local:** fechar T64, T67 e T68; T56 (escrita Delta `als_fc_*`); T72 (`als_fc_resumo_cliente` e explicação em texto); T73 (descrições, sinônimos, TMDL DirectLake e *Prep data for AI*); T74 (pacote do agente); T75 (perguntas-ouro e notebook G6).
- **No Fabric:** `als_kpi_backtest` → `als_kpi_completo` (agora grava a Gold) → o Caio cria o semântico e adiciona as fontes ao Data Agent → notebook G6.
- **Pronta quando:** G4 e G5 aprovados, Gold e semântico lidos pelo agente, G6 com pelo menos 80% de respostas certas nas perguntas de KPI 1.

### Rodada 4: KPI 2 e modelos auxiliares

- T58–T60 (vendas; o conteúdo não muda, a saída vai para a Gold); T76 (M4 churn, com backtest: AUC, Brier, calibração, precisão e recall no top-N, e precisão, recall e F1 no limiar fixado antes do backtest); T77 (M6 frascos, depende da T71); segmento e laboratórios (T48–T54), porque o agente responde por segmento.
- **Pronta quando:** H1 e H2 fechadas com número, M4 medido em dado real, `als_fc_resumo_cliente` completo e G6 cobrindo KPI 2, churn e frascos.

### Rodada 5: sob demanda e operação

- T78: `als_fc_cenarios` (grade de horizonte × variação de frota ou coletas × segmento), consultável pelo agente.
- T79: MLflow volta só para registro do modelo (`mlflow.pyfunc`) e para a função `prever_cenario` como UDF ou endpoint, se a T71 confirmar orquestrador e habilitação.
- T61: rotina mensal com o G6. T33: tempo e CU, incluindo as consultas do agente na F8.

**O que "automatizado e near real time" quer dizer aqui (hipótese de 18/11, a confirmar na T71 pergunta 5).** Há três velocidades diferentes:

| Camada | Frequência | Como |
|---|---|---|
| Previsão (M1–M6) | mensal, ou semanal se a Silver permitir | notebook agendado pelo Caio regrava `als_fc_*` (T61) |
| Realizado do mês e alertas (acompanhamento previsto × realizado) | a cada carga da Silver (diária, se a carga for diária) | notebook leve agendado que só recalcula o realizado e o % do mês |
| Resposta ao usuário | na hora | Data Agent consulta a Gold/semântico DirectLake, que lê as Delta gravadas no OneLake e enxerga a última gravação após o reframe (`refresh_dataset`); as tabelas precisam existir antes de o item ser criado |

Retreinar o modelo em tempo real não faz sentido com dado mensal; o que fica "near real time" é o realizado, os alertas e a resposta do agente.

**Acompanhamento diário implementado (T81, 24/11/2026, D34).** Notebook `als_kpi_diario` (fonte `notebooks/50_dev/als_56_diario.py`; cálculo em `src/pipeline/acompanhamento.py`), agendado pelo Caio depois da carga diária da Silver, sem modelo e sem retreino:

1. lê só o mês da leitura (padrão: ontem; no dia 1 fecha o mês anterior inteiro) com as mesmas pré-consultas do mensal;
2. pega a previsão do mês inteiro da **última rodada mensal que previu o mês** (`als_fc_forecast_consumo` filtrada por SQL no mês e nos níveis segmento/cliente; sem `schema_gold`, o parquet da saída);
3. calcula por total, segmento e cliente: realizado do mês, % do previsto (realizado ÷ p50), ritmo (realizado ÷ p50 × fração do mês decorrida, com `dias_defasagem` para descontar o que ainda não entrou), projeção do mês e situação contra p10–p90;
4. alertas do mês parcial, só no cliente com p50 ≥ 50: `sem_envio_no_mes` (até 1 amostra depois da metade do mês) e `queda_no_mes` (ritmo > 20% abaixo, depois de 1/3 do mês). Churn continua mensal (M4 no `als_fc_resumo_cliente`);
5. valida no G4 e grava `Files/als_oilmodel/saida/acompanhamento_diario.parquet` e, com `gravar_gold` ligado, a Delta **`als_fc_acompanhamento_diario`**.

**Por que tabela nova, e não regravar colunas das tabelas mensais.** É o caminho mais seguro: (a) a previsão mensal (`als_fc_forecast_consumo`, `als_fc_resumo_cliente`, `als_fc_alertas`) só é escrita pelo `als_kpi_completo`, então uma falha ou um dado parcial do diário nunca altera o que o agente responde sobre previsão; (b) o Delta não tem "regravar só algumas colunas" sem MERGE/UPDATE, que a barreira (`scripts/fabric_guard.py`) bloqueia; (c) a chave é nivel × entidade × mês × `data_leitura` e o `replaceWhere` é por `data_leitura` (`Contrato.coluna_particao`), então rodar duas vezes no mesmo dia substitui só aquele dia e o histórico diário fica para responder "como estava o mês no dia 10"; (d) prefixo `als_fc_` mantido (D27), o guard aceita sem exceção nova. O contrato fica em `CONTRATOS_ACOMPANHAMENTO`, fora de `CONTRATOS`, para não mudar o G4 do mensal, a conferência nem o TMDL atual; entrar no semântico e no pacote do agente fica para a T73/T74. Pendências do Caio: agendar o notebook depois da carga da Silver e confirmar o `schema_gold` (o mesmo da T56). O relatório HTML lê esta tabela (T82).

**Fica fora:** forecast semanal, novos e reativados (D3), EBIT sem fonte, API própria ou FastMCP (o Data Agent já é a porta de acesso).

## 6. Dependências

```text
T71 (Caio) ─► T56 (Gold) ─► T72 ─► T73 ─► T74 ─► T75 (G6) ─► Rodada 3 no Fabric
T64, T67, T68 ────────────┘
T58 ─► T59 ─► T60 ─┐
T76 (churn) ───────┼─► Rodada 4 ─► T78 (cenários) ─► T79 (função, se habilitada) ─► T61 (rotina)
T71 ─► T77 (frascos)┘
```

## 7. Estimativa

Estimativa, não medição. O prazo depende sobretudo da agenda do Caio.

| Bloco | Trabalho local | Fabric |
|---|---|---|
| Rodada 0 | 0,5 dia (rascunho da mensagem) | 1 reunião |
| Rodada 3 | 6–8 dias (J pendente, T56, T72–T75) | 1 rodada + configuração do agente pelo Caio |
| Rodada 4 | 7–10 dias (T58–T60, T76, T77, segmento) | 1 rodada |
| Rodada 5 | 4–6 dias (T78, T79, T61) | 1 rodada |
| **Total** | **≈ 18–25 dias a 4–6 h/dia** | **3 rodadas + Rodada 0** |

## 8. Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| O Data Agent gera SQL ou DAX errado | Resposta errada com aparência de certa | Tabela larga `als_fc_resumo_cliente`, consultas-exemplo, instruções de IA e G6 a cada rodada |
| Consultas do agente pesam na F8 | Degrada o agente atual | Agregados pré-calculados na Gold, DirectLake, medição na T33 |
| Dado de cliente exposto ao agente | Vazamento entre áreas | Só `als_fc_*` e o semântico como fontes; permissão de leitura definida pelo Caio |
| Autorização das tabelas só verbal | Descumprir a regra de produção | Confirmar por escrito na T71 antes da primeira gravação; barreira `fabric_guard.py` com lista branca `als_fc_*` |
| Sem orquestrador ou sem UDF habilitada | Degrau 2 do sob demanda não sai | Degrau 1 (cenários pré-calculados) cobre as perguntas mais comuns |
| Rodada manual continua lenta | Iteração lenta | Agrupar por rodada; T62 (código como arquivo) |
| M6 sem fonte de "ordem de compra" | Frascos estimados só por CFOP | Começar pelo estoque estimado por kit e marcar como aproximação |

## 9. Pacote do Data Agent (T74, 24/11/2026)

`python scripts/agente_pacote.py [--schema <nome>] [--validar <pasta de parquet>]` gera `dist/agente/` (fora do git): `instrucoes_agente.md` (papel, fontes, termos fixos, o que não responder; reaproveita `src/serving/semantico/linguagem.py`), `instrucoes_fontes.md` (semântico e uma tabela por `als_fc_*`, com colunas e descrições do contrato), `consultas_exemplo.json` (27 pares pergunta → SQL de `src/serving/consultas_agente.py`, dialeto comum T-SQL/DuckDB, sempre na `data_corte` mais recente; "top N" por `ROW_NUMBER`), `glossario.md` e `roteiro_caio.md`. As 27 consultas rodam no DuckDB sobre saídas sintéticas (teste) e sobre a referência local `data/serving` (27/27 ok em 24/11). Testes: `tests/test_agente_pacote.py`.

## 10. Cenários pré-calculados (T78, 24/11/2026, degrau 1)

`src/models/cenarios.py` gera em `dev.gerar` a saída `cenarios` (contrato G4, Gold `als_fc_cenarios`): total e cada segmento × horizonte (3, 6, 12 meses) × tipo (frota ativa ou coletas por equipamento) × variação (±10%, ±20%); consumo do cenário = p50 do horizonte × (1 + variação), Δ amostras e, com o R$ por amostra do segmento (saída do `als_kpi_vendas`, T58), Δ faturamento (vazio sem a taxa; hoje o `als_kpi_completo` ainda não lê a saída de vendas). Frase pronta por linha (`descricao`). Hipótese de 1ª ordem (sem elasticidade nem mix). Na referência local: 816 linhas. Entrou no semântico (tabela solta, sinônimos "e se"/"simulação"), no pacote do agente (2 consultas-exemplo, 29 no total, 29/29 ok no DuckDB) e no G6 (2 perguntas). Testes: `tests/test_cenarios.py`.


## 11. Churn progressivo e aderência na Gold (T152, 09/12/2026)

Duas tabelas novas no schema Gold, gravadas pelo `als_60_aderencia_hierarquica` com `gravar_gold` ligado (não pelo mensal): `als_fc_aderencia_hierarquica` (T143) e `als_fc_churn_progressivo` (contrato `CHURN_PROGRESSIVO`: total, segmento, família e tipo de compartimento, com equipamentos e compartimentos por etapa da escada do churn progressivo e a aderência). O M4 continua por cliente; esta tabela é o nível família/equipamento/compartimento que a R1 do [37](37_reuniao_churn_aderencia_2026-12-02.md) pede. Medidas na pasta "Perda progressiva" de `als_fc_medidas_consumo`; seção nos relatórios técnico e executivo de consumo. Detalhes e números do proxy local no [37](37_reuniao_churn_aderencia_2026-12-02.md) §11.
