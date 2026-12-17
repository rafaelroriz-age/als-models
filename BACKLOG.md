# Backlog executável — ALS OilModel

Cada tarefa é independente o bastante para virar **uma sessão (ou um agente em background)**. O bloco `Prompt` é copiável como está.
Visão geral e ordem automática: `python scripts/backlog.py list` e `python scripts/backlog.py next`.

## Como usar

| Quero | Comando / ação |
|---|---|
| Ver tudo e o que está liberado | `python scripts/backlog.py list` |
| Ver o próximo lote que pode rodar em paralelo | `python scripts/backlog.py next` (filtre com `--ambiente offline`) |
| Copiar o prompt de uma tarefa | `python scripts/backlog.py show T07` |
| Atualizar status | `python scripts/backlog.py set T07 done` (`todo`, `doing`, `done`, `blocked`) |
| Rodar o lote em background aqui no Code | Peça: "execute em background o lote offline do `backlog.py next`, um agente por tarefa, cada um em worktree isolado" |

**Campos:** `Depende` = tarefas que precisam estar `done`. `Ambiente` = `offline` (roda sem Fabric, seguro em background), `fabric` (precisa de acesso ao Fabric: API na 443 ou SQL endpoint na 1433; exige o login Azure em cache nesta máquina) ou `humano` (depende de decisão de pessoas; o Claude prepara o material e deixa rascunho, não envia). `Toca` = arquivos/pastas que a tarefa escreve; duas tarefas com `Toca` sobreposto não entram no mesmo lote.

## Regra de pronto (vale para toda tarefa)

1. Com código: `python -m pytest` verde, com testes novos para o que foi criado.
2. Registrar o resultado no doc indicado em `Doc` (fatos, números, caminhos). Sem opinião sem dado.
3. Em lote paralelo, **não editar `BACKLOG.md` nem os docs 06/12/13**: o status é atualizado com `backlog.py set` e o **Fechamento de lote** (abaixo) consolida.
4. Dados reais ficam em `data/` (fora do git). No Fabric: ler à vontade e gravar só em `Files/als_oilmodel/` e em notebooks `als_*`; tabelas permanentes **só `als_fc_*`** no lakehouse autorizado pelo Caio (D27, 18/11; antes valia só temp view, Bloco F). **Nunca alterar dados que já existem** (tabelas, schemas, views): a barreira `scripts/fabric_guard.py` bloqueia isso nos hooks e no `fabric_deploy.py`; só uma pessoa libera, com `ALS_FABRIC_ESCRITA=1`.
5. Não reintroduzir TAT nem perguntas já resolvidas ([13](docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md)).

## Fechamento de lote (Organizador)

Automático: `python scripts/run_backlog.py fechar` (ou o `auto`, que o roda sozinho). Manual, depois que um lote terminar, antes do próximo:

```text
Atue como @organizador (AGENTS.md). Rode `git status` e `git log` para ver o que o último lote mudou. Para cada tarefa concluída: marque o item correspondente em docs_fabric/06_plano_execucao.md, atualize o status em docs_fabric/12_plano_trabalho_esboco.md, mova decisões, hipóteses e descobertas novas para docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md (§1 a §3, e tire do §5 o que foi respondido), e inclua docs novos no docs_fabric/LEIA-ME.md. Confira se BACKLOG.md reflete os status reais (`python scripts/backlog.py list`). Não altere código.
```

---

## Bloco A — Acesso e Fase 0 (dados reais)

### T01 · Diagnosticar a conectividade com o SQL endpoint
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md
- **Doc:** docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md §4
- **Pronto:** 1433 e 443 testadas na rede atual, com caminho recomendado para rodar o perfil (outra rede/VPN, pedido ao TI ou execução dentro do Fabric).
- **Prompt:**
```text
Tarefa T01 do BACKLOG.md. Leia AGENTS.md, scripts/fabric_probe.py, src/pipeline/fabric.py e docs_fabric/14 §4. Teste a conectividade com o endpoint SQL do LakehouseOel nas portas 1433 e 443 (Test-NetConnection) e registre o resultado com data. Se a 1433 continuar bloqueada, liste as alternativas concretas (VPN/outra rede, pedido de liberação ao TI com o texto pronto, execução dos notebooks dentro do Fabric via scripts/fabric_deploy.py sem --aplicar) e recomende uma. Siga a "Regra de pronto" do BACKLOG.md.
```

### T02 · Rodar o perfil de qualidade das tabelas-chave
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** T01
- **Ambiente:** fabric
- **Dificuldade:** media
- **Toca:** data/perfil, docs_fabric/08_dicionario_de_dados_discovery.md
- **Doc:** docs_fabric/08_dicionario_de_dados_discovery.md, docs_fabric/04_notas_dados.md
- **Pronto:** `data/perfil/` preenchido e achados resumidos (nulos, duplicatas, datas fora do intervalo, volume e período por tabela).
- **Prompt:**
```text
Tarefa T02 do BACKLOG.md. Leia AGENTS.md e docs_fabric/14 §3. Execute notebooks/00_validacao/01_perfil_qualidade.py com acesso ao Fabric (somente leitura): direto pelo SQL endpoint se a 1433 estiver liberada (T01) ou, se não, pelo executor de notebooks via API da T25 (conclua a T25 antes). Resuma em docs_fabric/08_dicionario_de_dados_discovery.md e docs_fabric/04_notas_dados.md: volume, período, nulos, duplicatas e outliers de horímetro por tabela-chave, e liste os achados que afetam KPI 1 e KPI 2. Rascunhe quais verificações viram gates G0/G1. Siga a "Regra de pronto" do BACKLOG.md.
```

### T03 · Validar as chaves entre fontes
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** T02
- **Ambiente:** fabric
- **Dificuldade:** media
- **Toca:** docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md
- **Doc:** docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md §2
- **Pronto:** taxa de casamento medida para cada chave, com os casos que não casam quantificados.
- **Prompt:**
```text
Tarefa T03 do BACKLOG.md. Leia AGENTS.md e docs_fabric/14 §2. Com os dados reais (somente leitura), meça a taxa de casamento de: raiz CNPJ ↔ ERP ID (S360 ↔ Protheus), cliente ↔ equipamento ↔ compartimento ↔ amostra no S360, e cliente Zoho ↔ cliente S360. Informe os percentuais, os principais motivos de não casamento e o impacto em KPI 1 e 2. Atualize a tabela de chaves de docs_fabric/14 §2 trocando "a confirmar" pelo medido. Siga a "Regra de pronto" do BACKLOG.md.
```

### T04 · Preencher a matriz de cobertura dos insumos
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** T02, T03
- **Ambiente:** fabric
- **Dificuldade:** media
- **Toca:** docs_fabric/15_matriz_cobertura.md
- **Doc:** docs_fabric/15_matriz_cobertura.md (novo)
- **Pronto:** nenhuma linha da matriz com ❓; lacunas com plano (derivar, pedir ao time de dados ou aceitar).
- **Prompt:**
```text
Tarefa T04 do BACKLOG.md. Leia AGENTS.md e a Etapa 1 de docs_fabric/12_plano_trabalho_esboco.md. Crie docs_fabric/15_matriz_cobertura.md com a matriz insumo × fonte da Etapa 1, cada linha com status (✅ existe, ⚠️ parcial, ❌ falta, ❓ não verificado), tabela/coluna real, granularidade, histórico e evidência numérica vinda do perfil (T02) e das chaves (T03). Para cada ⚠️ e ❌, proponha o plano: derivar, pedir ao time de dados ou aceitar a limitação. Siga a "Regra de pronto" do BACKLOG.md.
```

### T05 · Descobrir a origem do Annual Sample Potential e o status ativo do equipamento
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T02
- **Ambiente:** fabric
- **Dificuldade:** alta
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §3
- **Pronto:** origem do potencial (RN-07) e critério de equipamento ativo definidos por dados, com exemplos numéricos.
- **Prompt:**
```text
Tarefa T05 do BACKLOG.md. Leia AGENTS.md, docs_fabric/13 §3, docs_fabric/10 (RN-07) e data/planilhas/engenharia_reversa.json. Com os dados reais, procure a origem do Annual Sample Potential (coluna no S360/Zoho, planilha Customer Status ou derivável de frota × intervalos) e defina por dados quando um equipamento é ativo (coluna de ativo, tempo desde a última coleta, vida útil por família). Entregue a regra proposta com 3 exemplos numéricos e a % de equipamentos cadastrados que ficam inativos. Registre em docs_fabric/13 §3. Siga a "Regra de pronto" do BACKLOG.md.
```

### T25 · Executor de notebooks no Fabric via API (sem depender da porta 1433)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** fabric
- **Dificuldade:** alta
- **Toca:** scripts/fabric_run.py, tests/test_fabric_run.py, docs_fabric/09_conexao_e_consumo_fabric.md
- **Doc:** docs_fabric/09_conexao_e_consumo_fabric.md
- **Pronto:** `python scripts/fabric_run.py <notebook als_*>` publica (via fabric_deploy), executa o notebook no Fabric pela API (443), espera terminar e baixa as saídas de `Files/als_oilmodel/` para `data/`; reautenticação possível pelo celular (device code).
- **Prompt:**
```text
Tarefa T25 do BACKLOG.md. Leia AGENTS.md, scripts/fabric_deploy.py, scripts/fabric_guard.py e docs_fabric/09. Crie scripts/fabric_run.py: (1) executa um notebook `als_*` já publicado pela API de jobs do Fabric (POST /workspaces/{id}/items/{itemId}/jobs/instances?jobType=RunNotebook), acompanha o status pelo header Location até concluir e imprime o resultado; (2) baixa de Files/als_oilmodel/ no OneLake os arquivos de saída para data/; (3) recusa qualquer notebook que não comece com `als_` ou que a barreira fabric_guard bloqueie; (4) aceita ALS_AUTH=device para autenticar por device code (login pelo navegador do celular) além do login interativo em cache. Só leitura de dados existentes; escreva apenas em Files/als_oilmodel/. Teste com mocks de requests em tests/test_fabric_run.py. Valide a execução real somente com o notebook de perfil já publicado e documente o resultado e o tempo em docs_fabric/09. Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco B — Código que não depende de dados reais

### T06 · Testes e contrato de dados dos gates G0/G1
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/gates, tests/test_gates.py
- **Doc:** docs_fabric/10_estrutura_do_projeto.md
- **Pronto:** G0 (fontes) e G1 (tabela-base) com fixtures sintéticas cobrindo passa/falha de cada verificação.
- **Prompt:**
```text
Tarefa T06 do BACKLOG.md. Leia AGENTS.md, src/gates/checks.py e a seção de gateways em docs_fabric/10. Crie tests/test_gates.py com fixtures sintéticas pequenas: um DataFrame válido e, para cada verificação de G0 e G1, um caso que deve falhar. Acrescente em src/gates/checks.py o que faltar para as verificações listadas em docs_fabric/10 (nulos em chaves, duplicatas, datas fora do intervalo, cobertura de join), sem acessar o Fabric. Documente o contrato (colunas e regras) em docs_fabric/10. Siga a "Regra de pronto" do BACKLOG.md.
```

### T07 · Features de série temporal por entidade e mês
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/features/series.py, tests/test_series.py
- **Doc:** docs_fabric/10_estrutura_do_projeto.md
- **Pronto:** função que recebe a tabela mensal e devolve lags 1/2/3/12, médias móveis, sazonalidade, segmento e status, com teste que prova ausência de vazamento.
- **Prompt:**
```text
Tarefa T07 do BACKLOG.md. Leia AGENTS.md, src/features/regras.py, src/models/baselines.py e a Etapa 4 de docs_fabric/12. Crie src/features/series.py: dada uma tabela mensal (entidade, mês, valor, segmento), gere lags 1/2/3/12, médias móveis 3 e 12, mês do ano (seno/cosseno), tendência curta e status do cliente reaproveitando src/features/regras.py. Todas as janelas devem usar só dados anteriores ao mês alvo. Crie tests/test_series.py com um teste de vazamento (alterar um valor futuro não pode mudar a feature do mês) e use dados sintéticos. Parametrize o que depende de RN ainda não aprovada. Siga a "Regra de pronto" do BACKLOG.md.
```

### T08 · Alertas de queda >20% e compartimento churn
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/features/alertas.py, tests/test_alertas.py
- **Doc:** docs_fabric/10_estrutura_do_projeto.md
- **Pronto:** alertas calculados com base de comparação parametrizável, testados em casos de borda.
- **Prompt:**
```text
Tarefa T08 do BACKLOG.md. Leia AGENTS.md, docs_fabric/10 (RN-05 e RN-06), docs_fabric/02_glossario.md e src/features/regras.py. Crie src/features/alertas.py com: (1) alerta de queda maior que 20% do consumo contra uma base de comparação configurável (mesmo mês do ano anterior, média móvel 3 ou 12 meses), e (2) compartimento churn pela regra do projeto. Crie tests/test_alertas.py com bordas (exatamente 20%, série curta, mês sem coleta). Registre em docs_fabric/10 que a base de comparação é decisão pendente com o negócio e qual o padrão adotado. Siga a "Regra de pronto" do BACKLOG.md.
```

### T09 · Classificação de clientes (Fase 1b) sobre o Customer Status
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/features/classificacao.py, tests/test_classificacao.py, notebooks/10_preprocessamento/12_classificacao_clientes.py
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §3
- **Pronto:** protótipo classificando os 2.388 clientes em recorrente, não recorrente ativo e menor atividade, com a distribuição e a concordância com o status manual.
- **Prompt:**
```text
Tarefa T09 do BACKLOG.md. Leia AGENTS.md, a Fase 1b de docs_fabric/06, data/planilhas/customer_status.parquet e docs_fabric/14 §1. Prototipe a classificação de clientes antes da previsão: regra baseada em recorrência, faturamento, nº de máquinas e potencial (pirâmide) e, se agregar valor, uma árvore de decisão interpretável comparada com a regra. Crie src/features/classificacao.py, tests/test_classificacao.py e o notebook notebooks/10_preprocessamento/12_classificacao_clientes.py. Reporte a distribuição por classe e a concordância com o status manual (os ~9% fora da regra). Registre em docs_fabric/13 §3 como hipótese validada por dados parciais. Siga a "Regra de pronto" do BACKLOG.md.
```

### T10 · Modelos estatísticos plugáveis no harness
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/models/estatisticos.py, tests/test_estatisticos.py, pyproject.toml
- **Doc:** docs_fabric/12_plano_trabalho_esboco.md (Etapa 3)
- **Pronto:** ETS, Theta e Croston/SBA/TSB funcionando com a mesma interface dos baselines, rodando no harness em série sintética.
- **Prompt:**
```text
Tarefa T10 do BACKLOG.md. Leia AGENTS.md, src/models/baselines.py, src/backtest/harness.py e a Etapa 3 de docs_fabric/12. Crie src/models/estatisticos.py com ETS, Theta e Croston/SBA/TSB (statsforecast ou statsmodels; adicione um extra opcional `stats` no pyproject.toml) com a mesma interface dos baselines para entrar no harness. Crie tests/test_estatisticos.py com séries sintéticas (sazonal, intermitente, curta) provando que rodam no rolling origin e que a série curta degrada para um fallback sem erro. Registre dependências e custo observado em docs_fabric/12 (Etapa 3). Siga a "Regra de pronto" do BACKLOG.md.
```

### T11 · Modelo ML global com quantis
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T07
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/models/ml_global.py, tests/test_ml_global.py, pyproject.toml
- **Doc:** docs_fabric/12_plano_trabalho_esboco.md (Etapa 3)
- **Pronto:** LightGBM global gerando p10/p50/p90 com as features de T07, plugado no harness, sem vazamento.
- **Prompt:**
```text
Tarefa T11 do BACKLOG.md. Leia AGENTS.md, src/features/series.py (T07), src/backtest/harness.py e a Etapa 3 de docs_fabric/12. Crie src/models/ml_global.py: LightGBM global com regressão quantílica (p10, p50, p90) treinado em todas as séries, com a mesma interface dos baselines e treino estritamente anterior à origem do backtest. Adicione o extra opcional `ml` no pyproject.toml. Crie tests/test_ml_global.py em dados sintéticos verificando a ordem dos quantis, a cobertura do intervalo e a ausência de vazamento. Registre os hiperparâmetros iniciais e o custo em docs_fabric/12 (Etapa 3). Siga a "Regra de pronto" do BACKLOG.md.
```

### T12 · Snapshot mensal e reconstrução retroativa
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/backtest/snapshot.py, tests/test_snapshot.py
- **Doc:** docs_fabric/05_criterios_sucesso.md
- **Pronto:** snapshot do forecast por data de corte e reconstrução retroativa sobre histórico, com MAPE por mês/segmento/cliente.
- **Prompt:**
```text
Tarefa T12 do BACKLOG.md. Leia AGENTS.md, docs_fabric/05_criterios_sucesso.md e src/backtest/harness.py. Crie src/backtest/snapshot.py com: (1) gravação de snapshot mensal do forecast (data de corte, versão do modelo e dos dados), (2) reconstrução retroativa que reexecuta o modelo com os dados disponíveis em cada data de corte passada, e (3) MAPE/WAPE por mês, segmento e cliente, incluindo a convergência ao longo do mês. Crie tests/test_snapshot.py com dados sintéticos. Atualize docs_fabric/05 com o formato do snapshot. Siga a "Regra de pronto" do BACKLOG.md.
```

### T13 · Reconciliação hierárquica Cliente → Equipamento → Compartimento
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/models/hierarquia.py, tests/test_hierarquia.py
- **Doc:** docs_fabric/12_plano_trabalho_esboco.md (Etapa 3)
- **Pronto:** bottom-up e top-down por proporções históricas, com teste de coerência (os níveis somam).
- **Prompt:**
```text
Tarefa T13 do BACKLOG.md. Leia AGENTS.md e a Etapa 3 de docs_fabric/12 (item hierárquicos). Crie src/models/hierarquia.py com reconciliação bottom-up e top-down por proporções históricas na hierarquia Cliente → Equipamento → Compartimento, agregável por tipo de equipamento, setor e segmento. Crie tests/test_hierarquia.py provando que os níveis somam exatamente e que a agregação por segmento bate com a soma dos clientes. Deixe MinT como extensão documentada, sem implementar. Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco C — Modelagem com dados reais

### T14 · Tabela-base por entidade e mês
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T03, T07
- **Ambiente:** fabric
- **Dificuldade:** alta
- **Toca:** notebooks/10_preprocessamento/10_base_amostras.py, docs_fabric/10_estrutura_do_projeto.md
- **Doc:** docs_fabric/10_estrutura_do_projeto.md
- **Pronto:** tabela mensal por entidade com amostras, faturamento e oportunidades, passando em G1; amostras avulsas identificadas e limpas.
- **Prompt:**
```text
Tarefa T14 do BACKLOG.md. Leia AGENTS.md, docs_fabric/14 §2–3, src/pipeline/fabric.py, src/features/series.py e src/gates/checks.py. Crie notebooks/10_preprocessamento/10_base_amostras.py: limpeza, join S360 × Protheus × Zoho (somente leitura), identificação e limpeza de amostras avulsas, e a tabela-base por entidade e mês, validada pelo gate G1. Salve a saída em data/ (fora do git) e registre cobertura de join e linhas descartadas em docs_fabric/10. Siga a "Regra de pronto" do BACKLOG.md.
```

### T15 · Backtest do KPI 1 com os candidatos em dados reais
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T10, T11, T14
- **Ambiente:** fabric
- **Dificuldade:** alta
- **Toca:** notebooks/20_kpi1_consumo, docs_fabric/12_plano_trabalho_esboco.md
- **Doc:** docs_fabric/12_plano_trabalho_esboco.md (Etapa 3)
- **Pronto:** tabela modelo × nível × segmento (WAPE, viés, cobertura) comparando baselines, estatísticos e ML global.
- **Prompt:**
```text
Tarefa T15 do BACKLOG.md. Leia AGENTS.md, src/backtest/harness.py, notebooks/40_backtest/01_backtest_baselines.py e a tabela da T14. Crie notebooks em notebooks/20_kpi1_consumo que rodem no mesmo harness os baselines, os modelos de src/models/estatisticos.py e src/models/ml_global.py em rolling origin (horizontes 1, 3 e 6 meses), com resultados no MLflow. Entregue a tabela modelo × nível (cliente/equipamento/compartimento) × segmento com WAPE, viés e cobertura do intervalo, e diga quais candidatos batem os baselines (gate G3). Siga a "Regra de pronto" do BACKLOG.md.
```

### T16 · KPI 1 Potencial: benchmark por similares e % Achieved
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T05, T14
- **Ambiente:** fabric
- **Dificuldade:** alta
- **Toca:** notebooks/20_kpi1_consumo/23_potencial.py, src/models/potencial.py, tests/test_potencial.py, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §3
- **Pronto:** potencial por cliente via similares, com a definição de "similar" explícita e % Achieved calculado pela definição unificada (D6).
- **Prompt:**
```text
Tarefa T16 do BACKLOG.md. Leia AGENTS.md, docs_fabric/13 (D6 e §3), docs_fabric/02_glossario.md e o resultado da T05. Implemente src/models/potencial.py e o notebook notebooks/20_kpi1_consumo/23_potencial.py: potencial de amostras por cliente com benchmark de clientes similares (segmento, tipo e nº de equipamentos), e % Achieved pela definição unificada. Teste em tests/test_potencial.py. Reporte a distribuição do % Achieved por segmento e a sensibilidade à definição de "similar". Siga a "Regra de pronto" do BACKLOG.md.
```

### T17 · KPI 2: correlação consumo → venda e composição da receita
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T14
- **Ambiente:** fabric
- **Dificuldade:** alta
- **Toca:** notebooks/30_kpi2_vendas, src/features/receita.py, tests/test_receita.py, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §2–3
- **Pronto:** receita por amostra (kit vs análise) medida, e a receita decomposta em recorrente, não recorrente ativa e churn, reproduzindo o Forecast 27 como baseline.
- **Prompt:**
```text
Tarefa T17 do BACKLOG.md. Leia AGENTS.md, docs_fabric/14 §1 (Forecast 27), docs_fabric/13 (D2, D3, H1 e H2) e a tabela da T14. Meça a correlação entre consumo de amostras e faturamento (receita por amostra; kit vs análise) e decomponha a receita em recorrente, não recorrente ativa e churn (novos e reativados fora do escopo). Reproduza o Forecast 27 como baseline em notebooks/30_kpi2_vendas, com funções reutilizáveis em src/features/receita.py e testes em tests/test_receita.py. Trate faturamento e EBIT como targets separados. Registre o resultado nas hipóteses H1/H2 de docs_fabric/13. Siga a "Regra de pronto" do BACKLOG.md.
```

### T18 · KPI 2: cross-check com Zoho sem dupla contagem
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T17
- **Ambiente:** fabric
- **Dificuldade:** media
- **Toca:** notebooks/30_kpi2_vendas/32_crosscheck_zoho.py, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §2
- **Pronto:** comparação das oportunidades acima de 80% somadas versus descontadas do forecast, com o efeito em erro de previsão.
- **Prompt:**
```text
Tarefa T18 do BACKLOG.md. Leia AGENTS.md, docs_fabric/13 §2 (hipótese sobre oportunidades >80%) e a saída da T17. Crie notebooks/30_kpi2_vendas/32_crosscheck_zoho.py comparando, no histórico, as duas variantes: somar as oportunidades com probabilidade acima de 80% ao forecast, ou descontá-las para evitar dupla contagem. Meça o erro de cada variante e o risco de dupla contagem com o faturamento recorrente. Atualize a hipótese em docs_fabric/13 §2 com o resultado. Siga a "Regra de pronto" do BACKLOG.md.
```

### T19 · Documento de decisão de modelos
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T15, T17
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** docs_fabric/16_decisao_modelos.md
- **Doc:** docs_fabric/16_decisao_modelos.md (novo)
- **Pronto:** tabela modelo × critério e uma recomendação por problema (KPI 1 real, potencial, KPI 2, alertas), com experimentos seguintes priorizados.
- **Prompt:**
```text
Tarefa T19 do BACKLOG.md. Leia AGENTS.md, a Etapa 3 de docs_fabric/12 e os resultados das tarefas T15 e T17 (MLflow e docs). Crie docs_fabric/16_decisao_modelos.md com a tabela modelo × critério (acurácia por nível e segmento, calibração do intervalo, série curta/esparsa, explicabilidade, custo em CU, operação no Fabric), 2–3 candidatos escolhidos por problema além dos baselines, o protocolo de avaliação fechado e a lista priorizada de próximos experimentos. Só afirme o que os resultados sustentam. Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco D — Entrega

### T20 · Protótipo H1: dashboard HTML + SQL
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** T15
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving, docs_fabric/07_integracao_mcp.md, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §2 (H3)
- **Pronto:** HTML estático com forecast de consumo (Real e Potencial), alertas e filtros por segmento, mais as consultas SQL que o alimentam.
- **Prompt:**
```text
Tarefa T20 do BACKLOG.md. Leia AGENTS.md, docs_fabric/13 §2 (H3), docs_fabric/07 e o design do skill dataviz se for usar gráficos. Em src/serving, gere um dashboard HTML estático (um arquivo, sem backend) a partir de um CSV/parquet de forecast com colunas definidas por você e documentadas: consumo Real e Potencial por cliente/equipamento/segmento, intervalo p10/p90, alertas de queda e churn, filtro por segmento e período (semana/mês). Escreva também as consultas SQL (T-SQL) que produziriam essas tabelas no Fabric. Use dados da saída do T15 ou, se indisponível, dados sintéticos claramente marcados. Registre em docs_fabric/13 o que o protótipo mostra para a escolha do cliente. Siga a "Regra de pronto" do BACKLOG.md.
```

### T21 · Comparativo das opções de entrega
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** T20
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §2 (H3)
- **Pronto:** quadro HTML+SQL × modelo semântico × MCP/API com esforço, custo em CU, manutenção e aderência ao agente do CRM, para o cliente escolher.
- **Prompt:**
```text
Tarefa T21 do BACKLOG.md. Leia AGENTS.md, docs_fabric/07, docs_fabric/13 §2 (H3) e o protótipo da T20. Monte o quadro comparativo das três opções de entrega (dashboard HTML + SQL, modelo semântico, MCP/API) com esforço, custo em CU na F8, manutenção, latência e aderência ao objetivo de longo prazo (agente do CRM). Termine com uma recomendação e as perguntas objetivas para o cliente decidir. Registre em docs_fabric/13 §2 (H3). Siga a "Regra de pronto" do BACKLOG.md.
```

### T22 · FinOps: custo em CU por experimento
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T15
- **Ambiente:** fabric
- **Dificuldade:** media
- **Toca:** docs_fabric/06_plano_execucao.md
- **Doc:** docs_fabric/06_plano_execucao.md (Fase 5)
- **Pronto:** custo em CU e tempo por modelo e por execução completa, com a janela estimada para agendar na F8.
- **Prompt:**
```text
Tarefa T22 do BACKLOG.md. Leia AGENTS.md e a Fase 5 de docs_fabric/06. Meça tempo e consumo de CU de cada modelo candidato do T15 e de uma execução completa do pipeline (use a métrica de capacidade do Fabric quando houver acesso, ou tempo × núcleos como proxy, dizendo qual). Entregue custo × acurácia por modelo e uma estimativa da janela de CU para agendamento na F8. Registre em docs_fabric/06 (Fase 5). Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco E — Decisões e comunicação

### T23 · Pauta de decisões para o time
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §5
- **Pronto:** pauta de uma página com cada decisão, opções, recomendação e quem decide.
- **Prompt:**
```text
Tarefa T23 do BACKLOG.md. Leia AGENTS.md, docs_fabric/13 §5 e docs_fabric/14 §4. Redija para o time (Caio, Diego, Keli e demais) uma pauta de uma página com as decisões pendentes: meta numérica de MAPE por KPI e horizontes, cadência semanal obrigatória ou desejável, hierarquia matriz/filial do Zoho, janela de CU na F8, fórmula de março no Forecast 27 e preservação do status manual (~9%), e destino da publicação (produção ou workspace de desenvolvimento). Para cada uma: contexto em duas linhas, opções, recomendação e quem decide. Não invente respostas. Salve a pauta em docs_fabric/ e, se o conector do Outlook estiver disponível, crie um rascunho de e-mail para o time (nunca envie). Siga a "Regra de pronto" do BACKLOG.md.
```

### T24 · Regerar a apresentação executiva com o escopo atual
- **Status:** done
- **Papel:** @organizador
- **Depende:** T23
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** docs_fabric/Apresentacao_Executiva_Forecast_Amostras_Vendas_Fabric-v2.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §4
- **Pronto:** apresentação em markdown sem os pontos desatualizados (6 componentes, EBIT único, % Achieved antigo, entrega via semântico + MCP).
- **Prompt:**
```text
Tarefa T24 do BACKLOG.md. Leia AGENTS.md, docs_fabric/13 (§1 a §4) e a apresentação docs_fabric/Apresentacao_Executiva_Forecast_Amostras_Vendas_Fabric-v2.md. Reescreva o markdown da apresentação com o escopo atual: KPI 1 (Real e Potencial) e KPI 2 derivado do consumo, faturamento e EBIT como targets separados, novos e reativados fora do escopo, % Achieved unificado, entrega por protótipos (H3) e as decisões já tomadas. Não mexa no .pptx nem no .pdf (anote em docs_fabric/13 §4 que continuam na versão anterior até regerar). Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco F — Desenvolvimento no Fabric via notebooks (Fase 5b)

Fase aberta em 28/10/2026, depois do backlog T01–T25. Decisões que valem para todo o bloco ([13](docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md) D13/D14):

- **Entrega** = (a) dashboard HTML + SQL **e** (b) modelo semântico.
- **Método (resposta do Caio, 28/10):** desenvolver em **notebook**, escolhendo no notebook o lakehouse; pode-se usar os **lakehouses já existentes**; criar **só tabelas temporárias ou pré-consultas**. Não há lakehouse novo nem tabela permanente.
- **Fase 5c (05/11/2026, D15–D18):** o Rafael não terá licença nem ambiente próprio no Fabric; o Caio cria os itens e o Rafael cola o código. T31 (API) foi substituída por T37–T40; T33 e T35 passam a `humano` e dependem da T40. Plano em `docs_fabric/17`, roteiro em `docs_fabric/18`.
- **O que persiste** são arquivos em `Files/als_oilmodel/saida/` (parquet/CSV). O semântico (b) usa modo **Import** sobre esses arquivos; DirectLake só se o Caio autorizar tabelas `als_dev_*` (T26).
- **Publicar** notebooks `als_*` no workspace `O&L Global - Prod - DA` exige confirmação explícita do usuário na hora, a cada publicação.

### T26 · Pergunta residual ao Caio: tabelas `als_dev_*` para DirectLake
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/15_pauta_decisoes_time.md
- **Doc:** docs_fabric/15_pauta_decisoes_time.md (item 7), docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md D14
- **Pronto:** resposta do Caio registrada: pode ou não criar tabelas Delta `als_dev_*` descartáveis (necessárias ao DirectLake). Sem resposta, o semântico segue em Import e a tarefa fica `blocked`. **Respondida em 18/11 (D27):** o Caio liberou tabelas Delta; o prefixo passa a `als_fc_*` e o detalhe (lakehouse, schema, política) vai na T71.
- **Prompt:**
```text
Tarefa T26 do BACKLOG.md. Leia AGENTS.md, docs_fabric/15_pauta_decisoes_time.md (item 7) e docs_fabric/13 (D13, D14). O Caio respondeu em 28/10 que o desenvolvimento é por notebook, em lakehouses existentes, só com tabelas temporárias ou pré-consultas. Falta uma pergunta: o modelo semântico DirectLake só lê tabelas Delta persistidas, então ele pode autorizar tabelas `als_dev_*` descartáveis num lakehouse existente, ou o semântico fica em modo Import sobre os arquivos de Files/? Redija a pergunta em duas linhas com as duas opções e a recomendação, registre a resposta quando existir em docs_fabric/15 e docs_fabric/13 D14. Não envie mensagem; só rascunho. Siga a "Regra de pronto" do BACKLOG.md.
```

### T27 · Guard para o fluxo de tabelas temporárias e pré-consultas
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** scripts/fabric_guard.py, .claude/hooks/fabric_guard_hook.py, tests/test_fabric_guard.py
- **Doc:** docs_fabric/09_conexao_e_consumo_fabric.md
- **Pronto:** `CREATE TEMP VIEW` e `createOrReplaceTempView` passam no guard; `CREATE TABLE/VIEW` permanentes e qualquer escrita fora de `Files/als_oilmodel/` continuam bloqueados; `als_dev_*` só com `ALS_FABRIC_DEV=1`.
- **Prompt:**
```text
Tarefa T27 do BACKLOG.md. Leia AGENTS.md, scripts/fabric_guard.py, .claude/hooks/fabric_guard_hook.py e tests/test_fabric_guard.py. O padrão `CREATE OR REPLACE` bloqueia hoje `CREATE OR REPLACE TEMP VIEW`, e `CREATE TABLE/VIEW` permanentes passam por qualquer nome. Ajuste o guard para: (1) liberar `CREATE [OR REPLACE] TEMP[ORARY] VIEW` e `createOrReplaceTempView`/`createTempView`; (2) bloquear `CREATE TABLE` e `CREATE VIEW` não temporários; (3) manter o bloqueio de escrita em `/Tables/`, `saveAsTable`, `insertInto` e DML/DDL; (4) aceitar tabelas com prefixo `als_dev_` somente quando `ALS_FABRIC_DEV=1`, separado de `ALS_FABRIC_ESCRITA`. Cubra tudo em tests/test_fabric_guard.py e mantenha `test_codigo_atual_do_projeto_passa` verde. Documente o novo comportamento e o limite (o guard só lê texto) em docs_fabric/09. Siga a "Regra de pronto" do BACKLOG.md.
```

### T28 · Contrato das saídas (pré-consultas e arquivos em `saida/`)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/contrato.py, tests/test_contrato.py, docs_fabric/10_estrutura_do_projeto.md
- **Doc:** docs_fabric/10_estrutura_do_projeto.md
- **Pronto:** nomes, colunas, tipos e chaves de cada saída definidos em código e doc, com a divergência `fct_*` (doc 09) × `als_*` (SQL da T20) resolvida, e validação de contrato testada.
- **Prompt:**
```text
Tarefa T28 do BACKLOG.md. Leia AGENTS.md, docs_fabric/09 (§1, tabelas fct_*), src/serving/sql/01_forecast_consumo.sql (tabelas als_*), src/serving/dashboard.py (COLUNAS_FORECAST e COLUNAS_ALERTAS) e docs_fabric/10 §3.2. Defina o contrato das saídas do projeto sob a regra "só tabelas temporárias ou pré-consultas": nome de cada pré-consulta (`v_als_*`), o arquivo correspondente em Files/als_oilmodel/saida/ (parquet), colunas, tipos, chaves, granularidade e data de corte, cobrindo forecast de consumo (Real e Potencial, p10/p50/p90), %Achieved, alertas de queda e churn, forecast de vendas (6 componentes) e métricas de backtest. Implemente src/serving/contrato.py com o esquema e uma função de validação (colunas, tipos, chaves únicas, p10<=p50<=p90) ligada aos gates G4/G5, com tests/test_contrato.py. Resolva e registre em docs_fabric/10 a divergência de nomes entre doc 09 e o SQL da T20. Siga a "Regra de pronto" do BACKLOG.md.
```

### T29 · Gerar as saídas reais de forecast, potencial e alertas
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T28
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** notebooks/20_kpi1_consumo, data/forecast, tests/test_comparacao.py
- **Doc:** docs_fabric/16_decisao_modelos.md, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §3
- **Pronto:** `data/forecast/` com forecast Real e Potencial (p10/p50/p90), %Achieved e alertas no contrato da T28, validados; notebook `23_potencial.py` criado; teste G3 pré-existente corrigido.
- **Prompt:**
```text
Tarefa T29 do BACKLOG.md. Leia AGENTS.md, docs_fabric/16, o contrato da T28 (src/serving/contrato.py), src/models/potencial.py, src/models/ml_global.py, src/features/alertas.py e data/base/. O backlog marca T15 e T16 como concluídas, mas data/ não tem as saídas de forecast nem de potencial e notebooks/20_kpi1_consumo/23_potencial.py não existe. Gere em data/forecast/ (fora do git) o forecast de consumo Real e Potencial por cliente/equipamento/segmento com p10/p50/p90, o %Achieved pela definição unificada (D6) e os alertas de queda >20% e churn, no formato do contrato, usando os modelos escolhidos em docs_fabric/16. Crie o notebook 23_potencial.py e um notebook de geração em notebooks/20_kpi1_consumo. Investigue e corrija o teste pré-existente `test_g3_oraculo_bate_baselines_e_tem_cobertura` (diga a causa). Valide a saída com a função do contrato. Registre contagens, cobertura e tempo em docs_fabric/16. Siga a "Regra de pronto" do BACKLOG.md.
```

### T30 · Notebooks de desenvolvimento com lakehouse parametrizado
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T27, T28
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** notebooks/50_dev, scripts/fabric_deploy.py, scripts/fabric_run.py, tests/test_fabric_run.py
- **Doc:** docs_fabric/09_conexao_e_consumo_fabric.md
- **Pronto:** notebooks `als_*` que leem Silver do lakehouse escolhido por parâmetro (padrão `LakehouseOel`, só leitura), montam pré-consultas em temp views, gravam em `Files/als_oilmodel/saida/` e passam no guard; `fabric_deploy.py` e `fabric_run.py` publicam, executam e baixam qualquer notebook `als_*` registrado.
- **Prompt:**
```text
Tarefa T30 do BACKLOG.md. Leia AGENTS.md, scripts/fabric_deploy.py (NOTEBOOKS fixo em 3 itens), scripts/fabric_run.py (SAIDAS), src/pipeline/fabric.py, o contrato da T28 e o guard ajustado na T27. Crie notebooks/50_dev com notebooks que: recebem o lakehouse por parâmetro (padrão LakehouseOel), leem Silver somente leitura, preparam as pré-consultas `v_als_*` como temp views e gravam o resultado em Files/als_oilmodel/saida/ no formato do contrato. Generalize fabric_deploy.py e fabric_run.py para registrar notebooks novos por convenção de nome (als_*) em vez de mapa fixo, aceitando workspace e lakehouse por argumento ou variável de ambiente, sem mudar o padrão atual. Atualize tests/test_fabric_run.py com mocks. Nenhum notebook pode usar saveAsTable, tabela permanente ou escrever em /Tables/. Documente o fluxo em docs_fabric/09. Não publique nada: use apenas o modo de simulação. Siga a "Regra de pronto" do BACKLOG.md.
```

### T31 · Publicar e rodar os notebooks de dev no Fabric
- **Status:** blocked
- **Papel:** @engenheiro-software
- **Depende:** T29, T30
- **Ambiente:** fabric
- **Dificuldade:** media
- **Toca:** docs_fabric/09_conexao_e_consumo_fabric.md
- **Doc:** docs_fabric/09_conexao_e_consumo_fabric.md
- **Pronto:** notebooks publicados com confirmação explícita, executados pela API, `saida/` baixada para `data/` e conferida contra a saída local da T29 (contagens e gates G4/G5), com tempo de execução registrado.
- **Prompt:**
```text
SUBSTITUÍDA em 05/11/2026 por T37–T40 (D15: o Rafael não terá licença/ambiente; o Caio cria os itens e o Rafael cola o código; criação por API dá 403 FeatureNotAvailable). Não retomar por API. Texto original: Tarefa T31 do BACKLOG.md. Leia AGENTS.md, docs_fabric/09 e scripts/fabric_run.py. ATENÇÃO: o único workspace acessível é o de produção (O&L Global - Prod - DA). Antes de publicar qualquer coisa, peça confirmação explícita ao usuário, listando os notebooks als_* que serão criados e a pasta Files/als_oilmodel/saida/ que será escrita. Só depois de confirmado: publique com scripts/fabric_run.py --publicar, execute os notebooks de notebooks/50_dev, baixe a saída para data/ e compare com a saída local da T29 (contagem de linhas por tabela, soma do realizado, p10<=p50<=p90, gates G4/G5). Registre tempos, falhas e correções em docs_fabric/09. Sem confirmação, pare e deixe a tarefa como blocked. Siga a "Regra de pronto" do BACKLOG.md.
```

### T32 · Dashboard com dados reais e SQL como pré-consultas
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** T28, T29
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving, tests/test_serving.py
- **Doc:** docs_fabric/07_integracao_mcp.md
- **Pronto:** dashboard HTML gerado das saídas reais da T29 (sem dados sintéticos) e as consultas SQL reescritas como pré-consultas sobre `v_als_*`, com nomes configuráveis e testadas em DuckDB/pandas.
- **Prompt:**
```text
Tarefa T32 do BACKLOG.md. Leia AGENTS.md, src/serving/dashboard.py, src/serving/sql/01_forecast_consumo.sql, o contrato da T28 e a saída de data/forecast (T29). Gere o dashboard HTML estático a partir das saídas reais, validando-as com o contrato antes, e reescreva as consultas SQL para as pré-consultas `v_als_*` (temp views criadas nos notebooks de notebooks/50_dev), com nome e prefixo configuráveis, em dialeto comum a Spark SQL e T-SQL. Teste as consultas contra os parquet reais com uma engine local (DuckDB ou pandas) em tests/test_serving.py. O HTML gerado com dados reais fica em data/ (fora do git; o repositório é público). Atualize o exemplo sintético só se o contrato mudou. Siga a "Regra de pronto" do BACKLOG.md.
```

### T33 · Validar as pré-consultas e medir tempo e CU
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T32, T40
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** docs_fabric/06_plano_execucao.md
- **Doc:** docs_fabric/06_plano_execucao.md (Fase 5 e 5b)
- **Pronto:** pré-consultas executadas no Fabric com resultado igual ao local, tempo por consulta e CU (métrica de capacidade ou proxy declarado), com a janela estimada para a F8.
- **Prompt:**
```text
Tarefa T33 do BACKLOG.md (D15: execução por colagem; os tempos vêm do Rafael e o CU do Caio, docs_fabric/18 passo 9). Leia AGENTS.md, a Fase 5 de docs_fabric/06 (item aberto de CU e latência de consulta) e as pré-consultas da T32. Execute as pré-consultas nos notebooks já publicados (T31, sem nova publicação em produção sem confirmação explícita), compare os resultados com a execução local e meça tempo por consulta e CU usando o Capacity Metrics se houver acesso, ou tempo × núcleos como proxy dizendo qual. Atualize a estimativa da janela de CU na F8 e marque o item de CU/latência da Fase 5 em docs_fabric/06. Siga a "Regra de pronto" do BACKLOG.md.
```

### T34 · Definição do modelo semântico
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** T28
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/serving/semantico, tests/test_semantico.py, docs_fabric/07_integracao_mcp.md
- **Doc:** docs_fabric/07_integracao_mcp.md
- **Pronto:** definição do modelo (TMDL) versionável, em modo Import sobre os parquet de `Files/als_oilmodel/saida/` com opção DirectLake documentada, relacionamentos e medidas DAX (consumo real e potencial, %Achieved, alertas), validada por teste de estrutura.
- **Prompt:**
```text
Tarefa T34 do BACKLOG.md. Leia AGENTS.md, docs_fabric/07, docs_fabric/13 (D13, D14), docs_fabric/13 §2 (H3) e o contrato da T28. Crie em src/serving/semantico a definição do modelo semântico em TMDL: tabelas do contrato, relacionamentos (entidade, cliente, segmento, período), medidas DAX para consumo real, potencial, %Achieved pela definição unificada, intervalo p10/p90 e alertas, e a fonte em modo Import lendo os parquet de Files/als_oilmodel/saida/ (parametrizada por workspace e lakehouse). Documente como trocar para DirectLake se o Caio autorizar tabelas als_dev_* (T26). tests/test_semantico.py deve validar a estrutura (tabelas e colunas do TMDL batem com o contrato, medidas referenciam colunas existentes). Sem credenciais nem endpoint no repositório (é público). Siga a "Regra de pronto" do BACKLOG.md.
```

### T35 · Publicar o modelo semântico e medir
- **Status:** blocked
- **Papel:** @engenheiro-ia
- **Depende:** T34, T40, T56, T73
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** docs_fabric/07_integracao_mcp.md
- **Doc:** docs_fabric/07_integracao_mcp.md
- **Pronto:** modelo semântico publicado com confirmação explícita, medidas validadas contra as pré-consultas e tempo de refresh e de consulta medidos. **Desde 18/11 (D27, [25](docs_fabric/25_plano_integracao_agente.md)):** modo **DirectLake** sobre as tabelas `als_fc_*` (depende da T56 e da T73), adicionado como fonte do Fabric Data Agent.
- **Prompt:**
```text
Tarefa T35 do BACKLOG.md (D15: quem publica o semântico é o Caio, a partir da pasta TMDL; roteiro em docs_fabric/18 passo 10; o Claude não publica por API). Leia AGENTS.md, docs_fabric/07, a definição da T34 e os resultados da T31. ATENÇÃO: publicar no workspace de produção exige confirmação explícita do usuário antes; liste o que será criado e espere. Depois de confirmado, publique o modelo semântico por API, faça o refresh sobre Files/als_oilmodel/saida/, compare as medidas (consumo, potencial, %Achieved, alertas) com as pré-consultas da T32 e meça tempo de refresh e de consulta e o CU. Registre números e falhas em docs_fabric/07. Sem confirmação, pare e deixe a tarefa como blocked. Siga a "Regra de pronto" do BACKLOG.md.
```

### T36 · Fechamento da fase de desenvolvimento
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** T33, T35
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §2 (H3)
- **Pronto:** relatório da Fase 5b com CU, latência e tempos medidos, divergências com o plano, riscos e o plano para operacionalizar (agendamento na F8) com a decisão (a)+(b) confirmada.
- **Prompt:**
```text
Tarefa T36 do BACKLOG.md. Leia AGENTS.md, os resultados das tarefas T29 a T35 em docs_fabric/06, 07, 09 e 13. Escreva o fechamento da Fase 5b em docs_fabric/13: o que foi medido (tempo de execução, CU, latência de consulta, refresh do semântico), o que divergiu do plano, riscos restantes e os passos para operacionalizar (agendamento na F8, o que depende do Caio, o que precisa de tabelas persistentes). Confirme ou ajuste a decisão (a)+(b) e a recomendação Import × DirectLake com base nos números. Só afirme o que os resultados sustentam. Siga a "Regra de pronto" do BACKLOG.md.
```


### T37 · Pacote de colagem, diagnóstico e conferência local
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T30
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** scripts/fabric_colar.py, scripts/fabric_bundle.py, scripts/conferir_saida.py, notebooks/50_dev/als_49_diagnostico.py, tests/test_fabric_colar.py, tests/test_conferir_saida.py
- **Doc:** docs_fabric/17_plano_operacao_sem_licenca.md, docs_fabric/18_passo_a_passo_rafael.md, docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md §3
- **Pronto:** `python scripts/fabric_colar.py` gera `dist/colar/` (uma célula por arquivo, MANIFESTO e .ipynb) para `als_49_diagnostico` e `als_kpi_completo`; `scripts/conferir_saida.py` valida a saída baixada (G4) e compara com `data/serving`; testes verdes (318).
- **Prompt:**
```text
Concluída em 05/11/2026 (D15). Para regerar o pacote: `python scripts/fabric_colar.py`; para conferir a saída baixada: `python scripts/conferir_saida.py`. Se o código de src/ ou de notebooks/50_dev mudar, rode `python -m pytest tests/test_fabric_colar.py tests/test_conferir_saida.py` e regere o pacote.
```

### T38 · Extensão VS Code, diagnóstico de acesso e cenário A/B/C
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/09_conexao_e_consumo_fabric.md
- **Doc:** docs_fabric/18_passo_a_passo_rafael.md (passos 0 e 1), docs_fabric/17_plano_operacao_sem_licenca.md §4
- **Pronto:** extensão instalada e logada, pasta local fora do repositório, as 6 checagens respondidas e o cenário (A, B ou C) registrado em docs_fabric/09 §0.
- **Prompt:**
```text
Tarefa T38 do BACKLOG.md. É do Rafael; o Claude só ajuda a interpretar. Siga docs_fabric/18 (passos 0 e 1) e traga as respostas sim/não das 6 checagens e o que apareceu na lista de workspaces. Com isso, defina o cenário (A edita e executa, B edita e não executa, C só baixa) conforme docs_fabric/17 §4, registre em docs_fabric/09 §0 e ajuste o pedido ao Caio (T39) se o cenário não for o A. Siga a "Regra de pronto" do BACKLOG.md.
```

### T39 · Pedido ao Caio: notebooks, permissões, semântico, CU e `als_dev_*`
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md, docs_fabric/15_pauta_decisoes_time.md
- **Doc:** docs_fabric/17_plano_operacao_sem_licenca.md §7
- **Pronto:** mensagem enviada ao Caio e respostas registradas: nome do workspace e da pasta, papel do Rafael, quem publica o semântico, licença dos leitores na F8, janela de CU e resposta sobre `als_dev_*` (fecha ou mantém a T26).
- **Prompt:**
```text
Tarefa T39 do BACKLOG.md. É do Rafael enviar; o Claude registra. A mensagem pronta está em docs_fabric/17 §7. Ajuste-a ao cenário da T38 (se for B ou C, peça também que o Caio execute os notebooks). Quando o Caio responder, registre as respostas em docs_fabric/13 (§1 se virar decisão, §5 tirando o que foi respondido) e, se ele responder sobre `als_dev_*`, atualize a T26 e D14. Não envie mensagem; só rascunho e registro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T40 · Executar por colagem: diagnóstico, pipeline, download e conferência
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T37, T38, T39
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** docs_fabric/09_conexao_e_consumo_fabric.md
- **Doc:** docs_fabric/09_conexao_e_consumo_fabric.md §0, docs_fabric/18_passo_a_passo_rafael.md (passos 3 a 8 e 11)
- **Pronto:** `als_49_diagnostico` sem falhas; `als_kpi_completo` executado no Fabric com tempo por etapa; `saida/` baixada para `data/saida/`; `conferir_saida.py` com G4 aprovado e diferenças explicadas; dashboard (a) gerado com a saída do Fabric; resultados na tabela do passo 11 registrados em docs_fabric/09.
- **Prompt:**
```text
Tarefa T40 do BACKLOG.md (substitui a execução da T31). O Rafael executa os passos 3 a 8 de docs_fabric/18 e traz: o RESUMO do als_49, o traceback de qualquer falha, os tempos por célula e a saída de `python scripts/conferir_saida.py`. Para cada falha, corrija no repositório (src/ ou notebooks/50_dev), rode os testes, regere o pacote (`python scripts/fabric_colar.py`) e diga exatamente quais células mudaram no MANIFESTO. Quando a saída conferir, registre em docs_fabric/09 §0 os números (linhas por tabela, Σ realizado, G4, tempos, diferenças REVISAR e a causa de cada uma) e marque o item de execução real na T31 de docs_fabric/06. Não publique nada por API. Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco G — Resultados mais próximos dos objetivos (KPI 1 primeiro, tudo no Fabric)

Aberto em 11/11/2026 a partir da 1ª execução real (T40) e do plano em [19](docs_fabric/19_leitura_dos_resultados_e_melhorias.md) §5. Metas: acurácia medida por mês/segmento/cliente (doc 05), modelo que passa o G3 sem piorar o viés (doc 16), faixa p10–p90 com cobertura 0,75–0,85, snapshot mensal, potencial com família, alertas com menos ruído e `forecast_consumo` em ~4 mi linhas. O código das tarefas `offline` está pronto e testado; as `humano` são execuções por colagem no Fabric.

### T41 · Rodar o backtest do KPI 1 no Fabric (`als_kpi_backtest`)
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T40
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** docs_fabric/16_decisao_modelos.md, docs_fabric/05_criterios_sucesso.md, docs_fabric/09_conexao_e_consumo_fabric.md
- **Doc:** docs_fabric/18_passo_a_passo_rafael.md passo 5b, docs_fabric/19_leitura_dos_resultados_e_melhorias.md §5
- **Pronto:** `als_kpi_backtest` rodado no Fabric com `niveis = "segmento,cliente"` e depois `"equipamento"`; `saida/backtest/` com vencedores.json, calibracao, backtest_metricas; relatório B5 copiado; tabela G3 real em docs_fabric/16 §1; tempos por célula em 09 §0. Fechada (02/12): o backtest rodou no Fabric com corte 01/11 (`backtest_metricas`, 1.980 linhas, à mão, 31 §3.8); recalcular no corte 01/12 fica para a próxima rodada.
- **Prompt:**
```text
Tarefa T41 do BACKLOG.md. O Rafael cola dist/colar/als_kpi_backtest (ou importa o .ipynb), roda com niveis="segmento,cliente" e depois "equipamento" e traz o texto do relatório B5 e os tempos por célula. Registre a tabela G3 e o modelo adotado por nível em docs_fabric/16 §1 (dados reais) e §5, os números de erro por mês/segmento/cliente em docs_fabric/05 e os tempos em docs_fabric/09 §0. Se alguma célula falhar, corrija em src/ (testes primeiro) e regere o pacote. Siga a "Regra de pronto" do BACKLOG.md.
```

### T42 · Defasagem de lançamento e calibração da faixa p10–p90
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/models/calibracao.py, src/pipeline/acompanhamento.py
- **Doc:** docs_fabric/19_leitura_dos_resultados_e_melhorias.md §5
- **Pronto:** `calibracao.fatores/aplicar` (conformal por nível × horizonte, alvo 80%) e `acompanhamento.sql_defasagem/completude/fracao_chegada`, com testes.
- **Prompt:**
```text
Tarefa T42 do BACKLOG.md (concluída em 11/11/2026). Ver src/models/calibracao.py e src/pipeline/acompanhamento.py.
```

### T43 · Pipeline mensal com o modelo vencedor e nível equipamento enxuto
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T42
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/dev.py, src/pipeline/backtest_fabric.py, notebooks/50_dev/als_50_pre_consultas.py
- **Doc:** docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md §3
- **Pronto:** `dev.gerar(modelos=, calibracao=, backtest_metricas=)` lê a escolha de `saida/backtest/`; só equipamento ativo e 13 meses de histórico no nível equipamento; testes.
- **Prompt:**
```text
Tarefa T43 do BACKLOG.md (concluída em 11/11/2026). Ver src/pipeline/dev.py (forecast_consumo, so_equipamento_ativo, gerar).
```

### T44 · Snapshot mensal e erro das previsões anteriores
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/pipeline/acompanhamento.py, src/serving/relatorio.py
- **Doc:** docs_fabric/05_criterios_sucesso.md
- **Pronto:** cada rodada grava `saida/snapshots/corte=…/snapshot.parquet` e `erro_snapshots.parquet`; o relatório mostra "como acertamos".
- **Prompt:**
```text
Tarefa T44 do BACKLOG.md (concluída em 11/11/2026). Ver src/pipeline/acompanhamento.py.
```

### T45 · Alertas: queda × sem envio, base mínima e taxa de falso positivo
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/pipeline/dev.py, src/pipeline/backtest_fabric.py, src/serving/contrato.py
- **Doc:** docs_fabric/19_leitura_dos_resultados_e_melhorias.md §5
- **Pronto:** tipo `sem_envio` no contrato, base mínima de 50 amostras, `falso_positivo_alertas` no backtest; testes.
- **Prompt:**
```text
Tarefa T45 do BACKLOG.md (concluída em 11/11/2026). Ver dev.alertas e backtest_fabric.falso_positivo_alertas.
```

### T46 · Potencial com família de equipamento e critério validado com o negócio
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T47
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md, docs_fabric/16_decisao_modelos.md
- **Doc:** docs_fabric/16_decisao_modelos.md §6 (sensibilidade)
- **Pronto:** a família (`familia_equipamento_id`, já lida no pipeline) aparece no potencial da rodada no Fabric; tabela de nomes das famílias pedida ao time de dados; quantil do benchmark (q50/q75/q90) decidido com o Bahia e registrado no 13 §1.
- **Prompt:**
```text
Tarefa T46 do BACKLOG.md. Com a saída do Fabric depois da T47, compare o potencial com família contra o da execução de 11/11 (sem família), registre a diferença em docs_fabric/16 §6 e prepare para o Bahia a tabela de sensibilidade ao quantil. Registre a decisão no 13 §1 quando vier. Siga a "Regra de pronto" do BACKLOG.md.
```

### T47 · Rodar o pipeline mensal com o modelo escolhido e conferir as metas
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T41
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/09_conexao_e_consumo_fabric.md, docs_fabric/19_leitura_dos_resultados_e_melhorias.md
- **Doc:** docs_fabric/18_passo_a_passo_rafael.md passo 5
- **Pronto:** `als_kpi_completo` (18 células) rodado depois do backtest; relatório mostra o modelo adotado, confiabilidade e cobertura; metas conferidas (G4 ok, cobertura 0,75–0,85, viés ≤ régua, `forecast_consumo` ~4 mi linhas, potencial com família, alertas separados); números em 09 §0 e 19.
- **Prompt:**
```text
Tarefa T47 do BACKLOG.md. O Rafael cola o als_kpi_completo novo, roda e traz o relatório da Etapa 3. Confira as metas do Bloco G e registre em docs_fabric/09 §0 e 19 (o que melhorou contra 11/11). Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco H — Checklist do Caio, laboratórios fora do Brasil e `sem_segmento`

Aberto em 12/11/2026. Plano em [20](docs_fabric/20_plano_checklist_caio_labs_e_sem_segmento.md). Três frentes: (1) checklist do Caio (notebooks, 2 modelos semânticos, ordem de compra, tabelas no lakehouse, linguagem didática); (2) o modelo reconhecer os laboratórios do Brasil e de fora (Chile, México, Tchéquia, Turquia e 4 do Brasil); (3) investigar os clientes `sem_segmento` (17,1% das amostras de 12 meses, 45,5% dos clientes). Laboratório entra só como dimensão; TAT segue fora (D1). Nomes de clientes e listas ficam em `data/` e nas telas do notebook, nunca no git (repositório público).

### T48 · Investigar o `sem_segmento` na base local (funil de causas)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/segmento.py, tests/test_segmento.py, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/20_plano_checklist_caio_labs_e_sem_segmento.md §4, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §3
- **Pronto:** cada cliente sem segmento classificado em uma causa (C1 sem conta no Zoho, C2 segmento vazio ou traço, C3 texto fora da lista, C4 conflito entre contas, C5 outro campo preenchido), com contagem de clientes e de amostras por causa e por faixa de volume; lista dos maiores só em `data/` (fora do git); funil e conclusões em 13 §3 só com números agregados.
- **Prompt:**
```text
Tarefa T48 do BACKLOG.md. Leia AGENTS.md, docs_fabric/20 §4, src/backtest/comparacao.py (rotular_segmento), src/pipeline/dev.py (como o segmento é escolhido), data/base/bruto/zoho.parquet, data/base/mapa_s360.parquet e data/planilhas/customer_status.parquet. Referência já medida: 908 de 1.996 clientes (45,5%) e 154,9 mil de 907,0 mil amostras (17,1%) em 12 meses até set/2026; 33% das contas Zoho com segmento vazio. Crie src/pipeline/segmento.py com a função que classifica cada cliente sem segmento na causa C1–C5, mais testes sintéticos em tests/test_segmento.py (um caso por causa e um cliente com segmento que não deve entrar). Rode na base local: clientes e amostras por causa, por faixa de volume (top 10, 50, 100, 144) e por classe de cliente, e a concordância do segmento do Zoho com o do Customer Status onde os dois existem. Salve a lista dos maiores em data/segmento/ (fora do git). No 13 §3 registre só agregados, sem nomes de clientes. Siga a "Regra de pronto" do BACKLOG.md.
```

### T49 · Diagnóstico de segmento no Fabric (campos candidatos e cruzamento com laboratório)
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** T48
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** notebooks/50_dev/als_53_diagnostico_segmento_lab.py, scripts/fabric_colar.py, docs_fabric/09_conexao_e_consumo_fabric.md
- **Doc:** docs_fabric/20_plano_checklist_caio_labs_e_sem_segmento.md §4, docs_fabric/09_conexao_e_consumo_fabric.md §0
- **Pronto:** notebook `als_*` só de leitura (SELECT e temp views) que traz, para os clientes sem segmento: preenchimento de `segmentacao_cliente`, `setor`, `classificacao` (Zoho) e de `seguimento_cliente_id`, `setor_cliente_id`, `mercado_cliente_id`, `grupo_clientes_id` (S360); cruzamento com laboratório e país (hipótese S1); resultado agregado impresso na tela e conferido.
- **Prompt:**
```text
Tarefa T49 do BACKLOG.md. Leia AGENTS.md, docs_fabric/20 §4, os resultados da T48, src/pipeline/dev.py (FONTES) e notebooks/50_dev/als_49_diagnostico.py. Crie o notebook notebooks/50_dev/als_53_diagnostico_segmento_lab.py, só leitura (SELECT, temp views; escrita só em Files/als_oilmodel/), com as fontes S360 `cliente` e Zoho `accounts` ampliadas e a tabela de nomes dos códigos do S360 se existir (seguimento, setor, mercado). Imprima na tela, em agregados: preenchimento de cada campo candidato entre os clientes sem segmento (clientes e amostras), concordância entre campos quando mais de um existe e o cruzamento com laboratório e país. Inclua no pacote de colagem (`python scripts/fabric_colar.py`), com teste, e diga quais células mudaram no MANIFESTO. O Rafael cola, roda e traz a saída; registre em docs_fabric/09 §0. Não publique por API. Siga a "Regra de pronto" do BACKLOG.md.
```

### T50 · Segmento final com origem (`segmento_origem`) e efeito medido
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T48, T49
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/pipeline/segmento.py, src/pipeline/dev.py, src/serving/contrato.py, src/serving/relatorio.py, tests/test_segmento.py, docs_fabric/16_decisao_modelos.md
- **Doc:** docs_fabric/16_decisao_modelos.md §6, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §1
- **Pronto:** `segmento_final` e `segmento_origem` (`zoho`, `outro_campo_zoho`, `planilha`, `s360`, `grupo`, `inferido`, `sem_segmento`) nas séries, no potencial e nos alertas, na ordem de confiança do doc 20 §4; o que é `inferido` aparece marcado e fica fora do potencial até validação; antes e depois medidos (% `sem_segmento` das amostras, WAPE por segmento, % Achieved); contrato (G4) e relatório atualizados; meta proposta ≤ 5% das amostras de 12 meses.
- **Prompt:**
```text
Tarefa T50 do BACKLOG.md. Leia AGENTS.md, docs_fabric/20 §4, os resultados de T48 e T49, src/pipeline/dev.py (series_mensais, potencial, alertas), src/serving/contrato.py e src/serving/relatorio.py. Implemente em src/pipeline/segmento.py a regra de segmento final com a ordem de confiança (campo do Zoho, outro campo do Zoho, planilha Customer Status, S360, grupo, inferência pela frota) e a coluna `segmento_origem`; nunca altere dados de origem. Aplique em dev.py e no contrato, acrescente ao relatório "de onde vem o segmento" e mantenha `sem_segmento` visível. Meça antes e depois: % de amostras em `sem_segmento`, WAPE por segmento no backtest local e % Achieved por segmento, e registre em docs_fabric/16 §6. Se a regra de herança precisar de aval do negócio, deixe como parâmetro desligado e registre a pergunta em 13 §5. Testes primeiro; regere o pacote (`python scripts/fabric_colar.py`). Siga a "Regra de pronto" do BACKLOG.md.
```

### T51 · Lista dos maiores clientes sem segmento e pauta com o negócio
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** T48
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md, docs_fabric/15_pauta_decisoes_time.md
- **Doc:** docs_fabric/15_pauta_decisoes_time.md, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §5
- **Pronto:** lista dos 50 a 144 maiores clientes sem segmento (arquivo local, fora do git) pronta para o comercial preencher no Zoho; pauta de uma página com as perguntas (aceitam herança por grupo? aceitam segmento inferido pela frota? quem corrige o Zoho?) e a meta; rascunho, sem envio.
- **Prompt:**
```text
Tarefa T51 do BACKLOG.md. Leia AGENTS.md, docs_fabric/20 §4 e a saída da T48 (data/segmento/, fora do git). Prepare, em linguagem simples, a lista dos maiores clientes sem segmento para o time comercial (colunas: código, nome, amostras em 12 meses, causa provável, sugestão de segmento quando houver campo vizinho) em data/segmento/lista_para_zoho.xlsx, e uma pauta de uma página em docs_fabric/15 com as perguntas ao negócio e a meta de 5%. Nenhum nome de cliente vai para arquivos versionados. Não envie nada; só rascunho. Siga a "Regra de pronto" do BACKLOG.md.
```

### T52 · Mapear os laboratórios e os países
- **Status:** done
- **Nota:** 24/11: notebook `als_53` pronto e no pacote de colagem. 25/11: consulta 1 (17 labs em 6 operações) e consulta 2 (amostras: Chile, México, Tchéquia e Turquia têm amostras; Arábia Saudita e Reino Unido têm 0) feitas; consulta 3 feita (junção não explica Chile, México e Tchéquia; Turquia perde 69%); faltam consultas 8 e 4 e rodar o als_53 no Fabric (docs_fabric/27)
- **Papel:** @analista-dados
- **Depende:** T40
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** notebooks/50_dev/als_53_diagnostico_segmento_lab.py, docs_fabric/08_dicionario_de_dados_discovery.md, docs_fabric/04_notas_dados.md
- **Doc:** docs_fabric/20_plano_checklist_caio_labs_e_sem_segmento.md §3, docs_fabric/04_notas_dados.md
- **Pronto:** tabela dos laboratórios (id, nome, país por fuso e endereço), amostras por laboratório e mês em 36 meses, % de amostras sem laboratório, clientes que só aparecem em laboratório de fora, e os 8 principais confirmados (Chile, México, Tchéquia, Turquia, 4 do Brasil, com os nomes dos 4 do Brasil); moeda por laboratório.
- **Prompt:**
```text
Tarefa T52 do BACKLOG.md. Leia AGENTS.md, docs_fabric/20 §3 e o dicionário de dados (tabelas `laboratorio`, `amostra.laboratorio_id`, `cliente.operacao_id`, `currency`, `estrangeiro_na_operacao`). Complete o notebook notebooks/50_dev/als_53_diagnostico_segmento_lab.py (T49) com a parte de laboratórios, só leitura: lista de laboratórios com nome, fuso, endereço e país; amostras por laboratório e mês nos últimos 36 meses; % de amostras sem laboratório; quantos clientes aparecem só em laboratório de fora do Brasil e se casam com o Zoho e o Protheus; moeda por laboratório. Não use prazos de laboratório (TAT está fora do escopo, D1). Imprima agregados na tela; o Rafael cola, roda e traz o resultado. Registre em docs_fabric/08 discovery e 04, e no 13 §3 só agregados. Peça ao Caio (T55) a confirmação dos 8 laboratórios principais. Siga a "Regra de pronto" do BACKLOG.md.
```

### T53 · Campos de laboratório e país nas saídas, no relatório e no semântico
- **Status:** done
- **Nota:** 25/11: entra na entrega de 03/12 (decisão do usuário). T52 fechou em H6: país pelo `operacao_id` (amostra → laboratório → cliente), não pelo `time_zone`; docs_fabric/27 §5. Plano B: só `pais` como filtro se não fechar até 30/11. 25/11 (noite): feito pipeline, contrato (`resumo_cliente` + `mix_laboratorio`), Gold, `dim_cliente.pais`/`moeda` e semântico (fato `mix_laboratorio`); falta filtro de país nos 4 HTML (T87–T89) e confirmar os 4 labs do Brasil.
- **Papel:** @engenheiro-software
- **Depende:** T52
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/pipeline/dev.py, src/serving/contrato.py, src/serving/relatorio.py, src/serving/dashboard.py, src/serving/semantico, notebooks/50_dev/als_50_pre_consultas.py, tests/test_dev.py, tests/test_serving.py, tests/test_semantico.py
- **Doc:** docs_fabric/10_estrutura_do_projeto.md §3.2, docs_fabric/20_plano_checklist_caio_labs_e_sem_segmento.md §3
- **Pronto:** `laboratorio_id` lido nas fontes (**feito em 24/11**: `v_als_src_amostra`, coluna `laboratorio` na `v_als_amostras_mes` e `dev.mix_laboratorio` → `saida/mix_laboratorio.parquet`; falta o nome/país da T52); colunas `laboratorio_id`, `laboratorio_nome`, `pais`, `grupo_lab` (8 principais + outros), `lab_principal` e `moeda` no contrato (G4), no relatório (amostras 12m e previsão 3m por laboratório, com "sem laboratório" contado), no dashboard e no TMDL; a soma dos laboratórios fecha com o total; testes com 2 países sintéticos.
- **Prompt:**
```text
Tarefa T53 do BACKLOG.md. Leia AGENTS.md, docs_fabric/20 §3, os resultados da T52, src/pipeline/dev.py (FONTES e series_mensais), src/serving/contrato.py, src/serving/relatorio.py e src/serving/semantico. Inclua `laboratorio_id` nas fontes da amostra e a tabela de laboratórios (nome, país, grupo_lab, moeda) como fonte somente leitura. Acrescente ao contrato as colunas laboratorio_id, laboratorio_nome, pais, grupo_lab, lab_principal e moeda, com a regra de que a soma por laboratório fecha com o total (amostra sem laboratório vai para "sem laboratório"). Atualize relatório, dashboard e TMDL (tabela de laboratório e filtro). Laboratório é só dimensão: nada de prazos nem TAT (D1). Testes com dados sintéticos de 2 países; regere o pacote com `python scripts/fabric_colar.py` e informe as células alteradas no MANIFESTO. Siga a "Regra de pronto" do BACKLOG.md.
```

### T54 · Previsão por laboratório e comparação Brasil × exterior
- **Status:** blocked
- **Nota:** congelada em 24/11 (D35): fora da entrega final de 03/12; retomar depois
- **Papel:** @cientista-dados
- **Depende:** T53, T41
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** src/pipeline/backtest_fabric.py, src/pipeline/dev.py, docs_fabric/16_decisao_modelos.md, docs_fabric/05_criterios_sucesso.md
- **Doc:** docs_fabric/16_decisao_modelos.md, docs_fabric/05_criterios_sucesso.md
- **Pronto:** nível `laboratorio` (soma dos clientes de cada laboratório) no backtest e na previsão, com WAPE, viés e cobertura por laboratório principal; tabela Brasil × exterior; laboratórios com série curta ou irregular identificados; moeda do KPI 2 só depois, em tarefa própria.
- **Prompt:**
```text
Tarefa T54 do BACKLOG.md. Leia AGENTS.md, docs_fabric/16, src/pipeline/backtest_fabric.py, src/pipeline/dev.py e os resultados da T41 (backtest real) e da T53. Acrescente o nível `laboratorio` ao backtest e à previsão (soma dos clientes de cada laboratório, coerente com o total), meça WAPE, viés e cobertura por laboratório principal e para Brasil × exterior, e aponte onde o histórico é curto ou irregular. KPI 1 apenas; não trate faturamento em outras moedas (abrir tarefa própria para KPI 2). O Rafael roda no Fabric (pacote regerado). Registre em docs_fabric/16 e 05. Siga a "Regra de pronto" do BACKLOG.md.
```

### T55 · Fechar o checklist com o Caio (notebooks, 2 semânticos, ordem de compra, tabelas, labs)
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md, docs_fabric/15_pauta_decisoes_time.md, docs_fabric/17_plano_operacao_sem_licenca.md
- **Doc:** docs_fabric/20_plano_checklist_caio_labs_e_sem_segmento.md §1, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §5
- **Pronto:** mensagem curta ao Caio redigida (rascunho, sem envio) e respostas registradas: (1) quais são os 2 notebooks marcados e se ele cria o `als_kpi_backtest` e o diagnóstico novo; (2) quais são os 2 modelos semânticos; (3) o que é a "ordem de compra"; (4) confirmação por escrito de tabelas persistidas no lakehouse (e quais nomes/lakehouse), o que fecha ou mantém T26 e D14; (5) os 8 laboratórios principais e os nomes dos 4 do Brasil; (6) se dá para subir arquivo em `Files/als_oilmodel/` pelo portal (T62) e agendar o notebook pela interface (T61); (7) se ele cria o notebook `als_kpi_vendas` (T58) e o `als_53_diagnostico_segmento_lab` (T49). Resolvida (usuário, 02/12): tudo já combinado com o Caio.
- **Prompt:**
```text
Tarefa T55 do BACKLOG.md. É do Rafael enviar; o Claude redige e registra. Leia AGENTS.md, docs_fabric/20 §1 e docs_fabric/17 §7. Escreva em linguagem simples uma mensagem de até 10 linhas ao Caio com as 5 perguntas do Pronto (notebooks marcados e novos; quais 2 semânticos; o que é a "ordem de compra"; confirmação por escrito das tabelas no lakehouse, que hoje contrariam a D13; os 8 laboratórios e os nomes dos 4 do Brasil). Salve o rascunho em docs_fabric/15_pauta_decisoes_time.md. Quando houver resposta, registre em 13 (§1 se virar decisão, §5 tirando o respondido) e atualize T26/D14 se ele autorizar tabelas. Não envie mensagem. Siga a "Regra de pronto" do BACKLOG.md.
```

### T56 · Gravar as saídas como tabelas Gold Delta `als_fc_*` (D27)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T71
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/gold.py, notebooks/50_dev/als_50_pre_consultas.py, scripts/fabric_guard.py, tests/test_fabric_guard.py, tests/test_gold.py, docs_fabric/09_conexao_e_consumo_fabric.md
- **Doc:** docs_fabric/25_plano_integracao_agente.md §3 (E1), docs_fabric/09_conexao_e_consumo_fabric.md
- **Pronto:** `src/serving/gold.py` grava cada saída do contrato como tabela Delta `als_fc_<nome>` num schema Gold novo (D31: nome a definir, entra como parâmetro `schema_gold` sem valor padrão; sem ele, não grava), com append por `data_corte` e `replaceWhere` (regravar o mesmo corte substitui) e descrição de coluna vinda do contrato; parâmetro `gravar_gold` no notebook; o guard aceita só `als_fc_*` e continua bloqueando o resto; os arquivos em `Files/als_oilmodel/saida/` continuam; testes; pacote regerado.
- **Prompt:**
```text
Tarefa T56 do BACKLOG.md (reescrita em 18/11, D27). A T71 respondeu (D31): schema Gold novo com nome a definir; implemente com schema_gold como parâmetro obrigatório para gravar. Leia AGENTS.md, docs_fabric/25 §2–§3, docs_fabric/13 D27, scripts/fabric_guard.py, src/serving/contrato.py e notebooks/50_dev/als_50_pre_consultas.py. Crie src/serving/gold.py, que grava cada saída do contrato como tabela Delta als_fc_<nome> (append particionado por data_corte com replaceWhere; comentários de coluna a partir das descrições do contrato) e acrescente ao notebook o parâmetro gravar_gold. Ajuste o guard para aceitar só als_fc_* e cubra com testes (função pura que monta os comandos, sem Spark real). Regere o pacote (python scripts/fabric_colar.py). Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T57 · Guia didático para o time e caixa "Como ler" no relatório
- **Status:** done
- **Papel:** @organizador
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** docs_fabric/21_guia_didatico_para_o_time.md, src/serving/relatorio_texto.py, tests/test_serving.py, docs_fabric/LEIA-ME.md
- **Doc:** docs_fabric/21_guia_didatico_para_o_time.md (novo), docs_fabric/20_plano_checklist_caio_labs_e_sem_segmento.md §5
- **Pronto:** guia de uma página (o que o projeto prevê; como ler consumo real, potencial, % Achieved, faixa e alerta; o que não mostra; perguntas frequentes incluindo `sem_segmento` e laboratórios) e caixa "Como ler" de 5 linhas no topo do relatório do notebook, ambos sem nome de função e com comparação junto de cada número.
- **Prompt:**
```text
Tarefa T57 do BACKLOG.md. Leia AGENTS.md, docs_fabric/02_glossario.md, docs_fabric/19 §4 e docs_fabric/20 §5. Escreva docs_fabric/21_guia_didatico_para_o_time.md para quem não é de dados (uma ideia por frase, número sempre comparado, termos fixos de docs/20 §5, cada seção termina em "o que fazer com isso") e inclua uma caixa "Como ler" de 5 linhas no topo do relatório do notebook (src/serving/relatorio_texto.py), com teste em tests/test_serving.py. Atualize o LEIA-ME. Regere o pacote (`python scripts/fabric_colar.py`) e diga quais células mudaram. Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco I — KPI 2 e operação no plano reformulado

Aberto em 12/11/2026 com a reformulação do plano ([06](docs_fabric/06_plano_execucao.md) §1–§9, [13](docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md) D24/D25). Valem todas as regras do Bloco F: sem API, sem tabela permanente, o Caio cria os itens, o Rafael cola o pacote gerado por `scripts/fabric_colar.py` e lê o relatório na tela. O KPI 2 vai para o Fabric porque a máquina local não tem memória para o cross-check (H1). A execução é agrupada por **rodada** (06 §6): cada tarefa `humano` entra na primeira rodada disponível.

### T58 · Notebook `als_kpi_vendas`: receita por componente, consumo → receita e cross-check do Zoho
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/pipeline/vendas.py, notebooks/50_dev/als_54_kpi_vendas.py, scripts/fabric_colar.py, scripts/fabric_bundle.py, tests/test_vendas.py, tests/test_fabric_colar.py
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §2 (H1, H2), docs_fabric/16_decisao_modelos.md (KPI 2)
- **Pronto:** pacote `dist/colar/als_kpi_vendas` gerado e testado byte a byte. O notebook só lê (SELECT, temp views), grava em `Files/als_oilmodel/saida/vendas/` e mostra na tela, em agregados: receita mensal por componente (recorrente, não recorrente ativo, churn) desde 2024; kit × análise por CFOP (H2); correlação defasada consumo → receita e R$/amostra por segmento; e as 4 variantes do cross-check do Zoho com WAPE e viés (H1). Testado na base local reduzida.
- **Prompt:**
```text
Tarefa T58 do BACKLOG.md. Leia AGENTS.md, docs_fabric/06 §2–§6, docs_fabric/13 §2 (H1, H2), src/features/receita.py, src/features/crosscheck.py, notebooks/30_kpi2_vendas/32_crosscheck_zoho.py, src/pipeline/dev.py (FONTES, padrão de leitura por temp view) e scripts/fabric_colar.py. Crie src/pipeline/vendas.py, que monta as tabelas do KPI 2 a partir do Protheus (faturamento), do S360 (amostras por cliente e mês) e do Zoho (deals), reaproveitando receita.py e crosscheck.py, e gera um relatório em Markdown só com agregados (sem nomes de clientes). Crie o notebook notebooks/50_dev/als_54_kpi_vendas.py, só de leitura, registre-o no pacote de colagem como `als_kpi_vendas` (células de até 25 KB) e teste em tests/test_vendas.py e tests/test_fabric_colar.py com dados sintéticos. Nada de tabela permanente; escrita só em Files/als_oilmodel/saida/vendas/. Não publique por API. Siga a "Regra de pronto" do BACKLOG.md.
```

### T59 · Rodar o `als_kpi_vendas` no Fabric e fechar H1 e H2
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T58
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md, docs_fabric/16_decisao_modelos.md, docs_fabric/09_conexao_e_consumo_fabric.md
- **Doc:** docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §2, docs_fabric/16_decisao_modelos.md
- **Pronto:** relatório da tela trazido; H1 (oportunidades >80% somam ou só descontam) e H2 (kit × análise) fechadas com número e recomendação; correlação consumo → receita e R$/amostra por segmento registrados; tempo do notebook em 09 §0. Fechada (02/12): o KPI 2 rodou no Fabric dentro do `als_kpi_mensal` de 01/12 (forecast_vendas 11.568 linhas, corte 01/12). H1/H2 seguem parciais (T129, 13 §3).
- **Prompt:**
```text
Tarefa T59 do BACKLOG.md. Na próxima rodada (docs_fabric/06 §6), o Rafael cola dist/colar/als_kpi_vendas, executa e traz o Markdown do relatório e o tempo de execução. Registre o resultado de H1 e H2 em docs_fabric/13 §2 (e em §1 se virar decisão), a correlação e o R$/amostra em docs_fabric/16 e o tempo em docs_fabric/09 §0. Se falhar, corrija em src/ (testes primeiro) e regere o pacote. Siga a "Regra de pronto" do BACKLOG.md.
```

### T60 · Forecast de faturamento mensal por componente (`forecast_vendas`)
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T59
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/pipeline/vendas.py, src/serving/contrato.py, src/serving/relatorio.py, src/serving/semantico, tests/test_vendas.py, tests/test_semantico.py
- **Doc:** docs_fabric/16_decisao_modelos.md, docs_fabric/05_criterios_sucesso.md, docs_fabric/07_integracao_mcp.md
- **Pronto:** `forecast_vendas` no contrato (G4), com p10/p50/p90 por componente e segmento, mês a mês; backtest com WAPE e viés contra o Forecast 27 reconstruído; seção de vendas no relatório; TMDL de vendas (2º semântico, se a T55 confirmar); EBIT fora até haver fonte (D2, D25); pacote regerado.
- **Prompt:**
```text
Tarefa T60 do BACKLOG.md. Leia AGENTS.md, docs_fabric/16 (KPI 2), os resultados da T59, src/features/receita.py (componentes_forecast27, decompor_receita), src/serving/contrato.py (forecast_vendas) e src/serving/semantico. Implemente o forecast mensal de faturamento por componente (recorrente, não recorrente ativo e churn; novos e reativados ficam fora, D3), usando o modelo que a T59 indicar e o Forecast 27 como baseline. Faça o backtest por rolling origin, grave a saída no contrato e acrescente uma seção ao relatório. Acrescente a definição TMDL de vendas. EBIT só entra se houver fonte; se não houver, registre a lacuna. Testes primeiro; regere o pacote; a execução no Fabric entra na rodada seguinte. Siga a "Regra de pronto" do BACKLOG.md.
```

### T61 · Rotina mensal de operação e agendamento com o Caio
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** T47
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/18_passo_a_passo_rafael.md, docs_fabric/17_plano_operacao_sem_licenca.md
- **Doc:** docs_fabric/18_passo_a_passo_rafael.md (rotina mensal), docs_fabric/06_plano_execucao.md §3
- **Pronto:** roteiro de uma página para a virada do mês (quem roda, com que `data_corte`, o que conferir na tela, quando é preciso colar de novo); pergunta ao Caio sobre agendar o notebook pela interface; uma virada de mês executada e registrada.
- **Prompt:**
```text
Tarefa T61 do BACKLOG.md. Leia AGENTS.md, docs_fabric/06 §3, docs_fabric/17, docs_fabric/18 e docs_fabric/13 §6 (passos para operacionalizar). Escreva em docs_fabric/18 uma seção "Rotina mensal" de uma página com: quem executa; quando (depois do fechamento do mês); os parâmetros (`data_corte` vazio); o que conferir no relatório (G4, cobertura, alertas, erro dos snapshots anteriores); quando é preciso colar de novo (só se o código mudou; o MANIFESTO diz quais células); e quem avisar. Redija para o Caio a pergunta sobre agendar o notebook pela interface do Fabric (sem API). Registre a primeira virada de mês executada. Não envie nada. Siga a "Regra de pronto" do BACKLOG.md.
```

### T62 · Reduzir a colagem: código como arquivo em `Files/` (depois de 03/12)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T91
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** scripts/fabric_colar.py, scripts/fabric_bundle.py, tests/test_fabric_colar.py, docs_fabric/18_passo_a_passo_rafael.md
- **Doc:** docs_fabric/17_plano_operacao_sem_licenca.md, docs_fabric/18_passo_a_passo_rafael.md
- **Pronto:** feita depois da entrega de 03/12 (decisão do Rafael em 01/12: nada muda antes). Passo 0 (1 minuto): o Rafael tenta subir um arquivo qualquer em `LakehouseOel > Files > als_oilmodel/codigo/` pelo portal; se não conseguir, o Caio faz os uploads. Motivo: em 01/12 o pacote tem 48 + 36 + 28 células e, no diário, 30 das 36 só gravam `src/` em `/tmp/als_bundle`. Importar o `.ipynb` não resolve, porque cria um item novo e as pipelines `als_pl_mensal`/`als_pl_diaria` continuam apontando para o antigo. O `fabric_colar.py` ganha o modo `--arquivo`, que gera `dist/codigo/als_codigo.zip` (fecho de `src/`, `.py` das etapas, logo de `data/assets/` e `VERSAO.json` com commit e hash) e notebooks de 3 células (parâmetros; carregador, que extrai o zip do `Files/` e confere a versão; execução das etapas, com erro propagando para a pipeline). Essas 3 células são coladas uma única vez nos itens que as pipelines já usam; depois, cada atualização é só o upload de 1 arquivo. Um teste garante que o zip contém o fecho de `src/` e passa pela barreira. Validar numa cópia do diário (`conferir_saida.py` igual ao notebook atual) antes de trocar nos itens das pipelines. O modo de células continua disponível.
- **Prompt:**
```text
Tarefa T62 do BACKLOG.md. Só começar depois de 03/12 e com o passo 0 (teste de upload em Files/) feito. Leia AGENTS.md, scripts/fabric_colar.py, scripts/fabric_bundle.py e docs_fabric/17 §5. Acrescente um modo `--arquivo`, que gera dist/colar/als_oilmodel_src.zip (ou wheel) para subir em Files/als_oilmodel/codigo/ e notebooks curtos (parâmetros, carregar o código do Files via sys.path, executar), mantendo o modo de células como padrão. Teste que o conteúdo do pacote é idêntico a src/. Atualize docs_fabric/18 com o passo de upload. Não publique por API. Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco J — Ajustes do modelo depois da Rodada 2

Aberto em 17/11/2026 a partir dos resultados da Rodada 2 ([23](docs_fabric/23_resultados_rodada_2.md)). Tudo local (`offline`); no fim, pacote regerado e nova rodada no Fabric (backtest segmento+cliente, depois equipamento, e completo).

### T63 · Completar o último mês pela defasagem (nowcast)
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/acompanhamento.py, src/pipeline/dev.py, tests/test_dev.py
- **Doc:** docs_fabric/23_resultados_rodada_2.md §8
- **Pronto:** fator de completude aplicado ao mês recém-fechado antes da MM3, do Theta e dos alertas, com teste; efeito medido no backtest local registrado no 23 §8.
- **Prompt:**
```text
Tarefa T63 do BACKLOG.md. Leia AGENTS.md e docs_fabric/23 §4–§5. Use a curva de completude (src/pipeline/acompanhamento.py) para completar o último mês fechado (realizado / fração lançada até a data de corte) antes de alimentar a média móvel, o Theta e os alertas em src/pipeline/dev.py; parâmetro para desligar. Testes primeiro (sintético). Meça o efeito no backtest local e registre no docs_fabric/23 §8. Siga a "Regra de pronto" do BACKLOG.md.
```

### T64 · LightGBM do cliente com correção de viés
- **Status:** blocked
- **Nota:** congelada em 24/11 (D35): fora da entrega final de 03/12; retomar depois
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/models/ml_global.py, src/pipeline/backtest_fabric.py, tests/test_backtest_fabric.py
- **Doc:** docs_fabric/23_resultados_rodada_2.md §8
- **Pronto:** candidato `lgbm_cv` (fator de viés por horizonte estimado fora da amostra) ou combinação LGBM+MM3 no backtest; regra G3 + viés reavaliada; resultado local no 23 §8 e no 16.
- **Prompt:**
```text
Tarefa T64 do BACKLOG.md. Leia AGENTS.md, docs_fabric/23 §2 e docs_fabric/16 §3. No nível cliente o LightGBM bate a régua nos 6 horizontes mas tem viés mediano −17,5%. Crie um candidato corrigido (fator multiplicativo por horizonte estimado só com origens anteriores, sem vazamento) e/ou a média LGBM+MM3, inclua no backtest (src/pipeline/backtest_fabric.py) e teste a regra G3 + viés. Testes primeiro. Registre no docs_fabric/16 e 23. Siga a "Regra de pronto" do BACKLOG.md.
```

### T65 · Reconciliar cliente → segmento → total
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/models/hierarquia.py, src/pipeline/dev.py, tests/test_hierarquia.py
- **Doc:** docs_fabric/23_resultados_rodada_2.md §8
- **Pronto:** previsão do cliente escalada para o total do segmento (modelo adotado do segmento); total = soma dos segmentos; faixa do total vinda do segmento; p50 com sazonalidade no relatório.
- **Prompt:**
```text
Tarefa T65 do BACKLOG.md. Leia AGENTS.md, docs_fabric/23 §3–§4 e src/models/hierarquia.py. Reconcilie o forecast_consumo: os clientes de cada segmento somam o p50 do Theta do segmento (top-down proporcional à previsão do cliente), o total soma os segmentos e a faixa do total vem dos quantis do segmento (não da soma dos p10/p90 dos clientes). Mantenha o contrato G4. Testes primeiro. Registre no 23 §8. Siga a "Regra de pronto" do BACKLOG.md.
```

### T66 · Calibração do cliente por faixa de volume, faixa do total e G5 na cobertura calibrada
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/models/calibracao.py, src/serving/contrato.py, tests/test_contrato.py
- **Doc:** docs_fabric/23_resultados_rodada_2.md §8
- **Pronto:** quantis da razão por faixa de volume do cliente, sem teto fixo; cobertura validada do cliente entre 0,75 e 0,85 no backtest local; G5 passa a ler a cobertura calibrada do modelo adotado.
- **Prompt:**
```text
Tarefa T66 do BACKLOG.md. Leia AGENTS.md, docs_fabric/23 §3, src/models/calibracao.py e o G5 em src/serving/contrato.py. Calibre a faixa do cliente por faixa de volume (ex.: tercis do volume médio) e remova o teto 3,0; calibre a faixa do total no próprio total (hoje o relatório soma as faixas dos segmentos: ±66%); ajuste o G5 para avaliar a cobertura calibrada do modelo adotado por nível × horizonte. Testes primeiro. Registre no 23 §8 e no 05. Siga a "Regra de pronto" do BACKLOG.md.
```

### T67 · Alertas de queda com mês completado ou confirmação em 2 meses
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/dev.py, src/pipeline/backtest_fabric.py, tests/test_alertas.py
- **Doc:** docs_fabric/23_resultados_rodada_2.md §8
- **Pronto:** queda avaliada sobre o mês completado pela defasagem (T63) ou confirmada em 2 meses (parâmetro); taxa de falso positivo recalculada no backtest local, meta < 20%.
- **Prompt:**
```text
Tarefa T67 do BACKLOG.md. Leia AGENTS.md, docs_fabric/23 §5, dev.alertas e backtest_fabric.falso_positivo_alertas. Hoje 33% das quedas voltam sozinhas em 2 meses. Use o mês completado (T63) e/ou exija confirmação em 2 meses (parâmetro) e recalcule o falso positivo. Testes primeiro. Registre no 23 §8. Siga a "Regra de pronto" do BACKLOG.md.
```

### T68 · Benchmark do potencial: grupo mínimo, sem_segmento fora e grafias normalizadas
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/models/potencial.py, src/pipeline/dev.py, tests/test_potencial.py
- **Doc:** docs_fabric/23_resultados_rodada_2.md §8
- **Pronto:** grupo de benchmark com tamanho mínimo (fallback para o nível acima), `sem_segmento` fora do benchmark, nomes de segmento normalizados; % Achieved por segmento sem grupos inteiros > 100% sem explicação.
- **Prompt:**
```text
Tarefa T68 do BACKLOG.md. Leia AGENTS.md, docs_fabric/23 §2 e §5 e o potencial em src/. Lubricants está em 200% e sem_segmento em 109%: aplique tamanho mínimo do grupo (com fallback para segmento sem família/porte), tire sem_segmento do cálculo do benchmark e normalize grafias (Mid Stream × Mid-stream; Extraction Up Stream × Extraction (Up-stream)). Testes primeiro. Registre no 23 §8 e no 16 §6. Siga a "Regra de pronto" do BACKLOG.md.
```

## Bloco K — Auditoria das tabelas para o medalhão

Aberto em 17/11/2026: validar as tabelas exportadas e propor a camada de cada uma para auditoria do engenheiro de dados (Luis), sem persistir nada (D13/D25). Detalhe em [24](docs_fabric/24_validacao_medalhao.md).

### T69 · Validador e pacote de auditoria do medalhão (local)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/auditoria.py, src/serving/auditoria_html.py, src/serving/contrato_backtest.py, src/serving/contrato.py, scripts/auditar_resultados.py, tests/test_auditoria.py
- **Doc:** docs_fabric/24_validacao_medalhao.md, docs_fabric/10_estrutura_do_projeto.md §3.4
- **Pronto:** `python scripts/auditar_resultados.py` valida cada arquivo de `data/resultados/` (EXP, G4/G5, XT, DIAG, MED), propõe a camada e gera `auditoria.html`/`auditoria.json`/`checagens.csv` em `data/resultados/auditoria/`; contratos dos artefatos do backtest; testes.
- **Prompt:**
```text
Tarefa T69 do BACKLOG.md (concluída em 17/11/2026). Para refazer: python scripts/auditar_resultados.py [--anonimizar] e registrar o resumo no docs_fabric/24 §4.
```

### T70 · Auditoria do medalhão como célula final do `als_kpi_completo` (dados completos)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T69
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** notebooks/50_dev/als_50_pre_consultas.py, scripts/fabric_bundle.py, src/serving/auditoria.py, tests/test_fabric_colar.py
- **Doc:** docs_fabric/24_validacao_medalhao.md §6, docs_fabric/18_passo_a_passo_rafael.md
- **Pronto:** célula que lê os parquet de `Files/als_oilmodel/saida/` e `saida/backtest/` (sem o limite de 1.000 linhas), roda `auditoria` e mostra o HTML na tela (`displayHTML`) e grava `saida/auditoria.html`; checagens XT deixam de ser inconclusivas; pacote regerado e testado byte a byte.
- **Prompt:**
```text
Tarefa T70 do BACKLOG.md. Leia AGENTS.md, docs_fabric/24 e src/serving/auditoria.py. Generalize `ler_pasta` para ler parquet (saida/ e saida/backtest/, com o mapeamento de nomes do catálogo) além de CSV, e acrescente ao als_kpi_completo uma célula final que roda a auditoria sobre os dados completos e mostra o HTML na tela, gravando só em Files/als_oilmodel/saida/. Testes primeiro; regerar o pacote (python scripts/fabric_colar.py) e manter o teste byte a byte. Não executar no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

## Bloco L — Modelos integrados ao Fabric Data Agent (plano de 18/11)

Aberto em 18/11/2026 ([25](docs_fabric/25_plano_integracao_agente.md), D26–D29): a entrega final são modelos que alimentam o Fabric Data Agent, em lote (tabelas Gold + semântico DirectLake) e sob demanda (cenários e função). A T56 (Bloco H) virou a escrita da Gold.

### T71 · Rodada 0: alinhar com o Caio o Data Agent, as tabelas e o sob demanda
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/15_pauta_decisoes_time.md, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md, docs_fabric/25_plano_integracao_agente.md
- **Doc:** docs_fabric/25_plano_integracao_agente.md §5 (Rodada 0), docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §5
- **Pronto:** mensagem ao Caio redigida (rascunho, sem envio) e respostas registradas: (1) Data Agent atual: fontes, instruções, usuários, perguntas recebidas e se há orquestrador (Copilot Studio/Foundry); (2) tabelas Delta por escrito: lakehouse, prefixo `als_fc_*`, schema e política de gravação; (3) quem cria o semântico DirectLake e adiciona as fontes ao agente; (4) MLflow, User Data Functions e endpoint de modelo habilitados?; (5) o que é a "ordem de compra"; mais o que falta da T55 (2 semânticos, laboratórios).
- **Prompt:**
```text
Tarefa T71 do BACKLOG.md. É do Rafael enviar; o Claude redige e registra. Leia AGENTS.md, docs_fabric/25 §5 (Rodada 0) e a T55. Escreva uma mensagem de até 12 linhas ao Caio com as 5 perguntas do Pronto, mais as pendências da T55, em linguagem simples. Salve o rascunho em docs_fabric/15_pauta_decisoes_time.md. Quando houver resposta, registre em 13 (§1 se virar decisão, detalhando D27/D28; §5 tirando o respondido) e no 25. Não envie mensagem. Siga a "Regra de pronto" do BACKLOG.md.
```

### T72 · Tabela larga `als_fc_resumo_cliente` com explicação em texto
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T56
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/resumo_cliente.py, src/serving/contrato.py, tests/test_resumo_cliente.py
- **Doc:** docs_fabric/25_plano_integracao_agente.md §3 (E1), docs_fabric/10_estrutura_do_projeto.md
- **Pronto:** uma linha por cliente e `data_corte` com previsão de 3 e 12 meses (p10/p50/p90), realizado de 12 meses, potencial, % Achieved, classe (recorrente etc.), alerta de queda, colunas reservadas para churn e frascos (nulas até T76/T77), ação sugerida e frase de explicação gerada dos dados; entra no contrato G4 e na Gold; testes.
- **Prompt:**
```text
Tarefa T72 do BACKLOG.md. Leia AGENTS.md, docs_fabric/25 §3–§4, src/serving/contrato.py, src/serving/relatorio_texto.py (frases) e src/models/potencial.py. Crie src/serving/resumo_cliente.py, que monta a tabela larga por cliente a partir das saídas do contrato, com uma frase curta de explicação por cliente (sem nome de função, número sempre comparado) e uma ação sugerida por regra simples documentada. Acrescente a tabela ao contrato (G4) e à gravação Gold. Testes primeiro; regere o pacote. Siga a "Regra de pronto" do BACKLOG.md.
```

### T73 · Semântico DirectLake preparado para IA (descrições, sinônimos, Prep data for AI)
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** T72
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/semantico/, src/serving/contrato.py, tests/test_semantico.py
- **Doc:** docs_fabric/07_integracao_mcp.md, docs_fabric/25_plano_integracao_agente.md §3 (E2)
- **Pronto:** `python -m src.serving.semantico.gerar --modo directlake` gera o modelo sobre `als_fc_*` (incluindo `als_fc_resumo_cliente`), com descrição em todas as tabelas, colunas e medidas, sinônimos em português e um arquivo de instruções de IA e respostas verificadas para o *Prep data for AI*; nenhum id real versionado; testes de drift.
- **Prompt:**
```text
Tarefa T73 do BACKLOG.md. Leia AGENTS.md, docs_fabric/07 (T34), docs_fabric/25 §3, src/serving/semantico/ e src/serving/contrato.py. Troque o alvo DirectLake de als_dev_* para als_fc_*, inclua a tabela larga, gere descrições e sinônimos a partir do contrato e um arquivo de instruções de IA e respostas verificadas (perguntas frequentes → medida). Mantenha o Import como alternativa. Testes primeiro. Não publique. Siga a "Regra de pronto" do BACKLOG.md.
```

### T74 · Pacote de configuração do Data Agent (`scripts/agente_pacote.py`)
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** T73
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** scripts/agente_pacote.py, src/serving/consultas.py, tests/test_agente_pacote.py
- **Doc:** docs_fabric/25_plano_integracao_agente.md §3 (E3), docs_fabric/18_passo_a_passo_rafael.md
- **Pronto:** `python scripts/agente_pacote.py` gera em `dist/agente/` as instruções do agente, as instruções por fonte (semântico e lakehouse), 20–30 consultas-exemplo SQL sobre `als_fc_*` (geradas de `src/serving/consultas.py` e testadas em DuckDB) e um glossário; roteiro para o Caio colar no Data Agent; testes.
- **Prompt:**
```text
Tarefa T74 do BACKLOG.md. Leia AGENTS.md, docs_fabric/25 §3, docs_fabric/02_glossario.md e src/serving/consultas.py. Crie scripts/agente_pacote.py, que gera dist/agente/ com: instrucoes_agente.md (papel, escopo, termos fixos, o que não responder), instrucoes_fontes.md, consultas_exemplo.json (pergunta → SQL sobre als_fc_*, testadas em DuckDB sobre parquet do contrato) e glossario.md. Acrescente ao docs_fabric/18 o passo de configuração do Data Agent pelo Caio. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T75 · Perguntas-ouro e gate G6 (avaliação do Data Agent)
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T74
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/gates/agente.py, notebooks/50_dev/als_54_avaliacao_agente.py, tests/test_gate_agente.py
- **Doc:** docs_fabric/05_criterios_sucesso.md, docs_fabric/25_plano_integracao_agente.md §3 (E4)
- **Pronto:** 30 perguntas de negócio (KPI 1, KPI 2, churn, frascos, cenários) com a resposta esperada calculada das tabelas `als_fc_*`; notebook que envia as perguntas ao Data Agent (SDK do Data Agent no Fabric) e compara com tolerância; G6 = proporção de acertos (meta ≥ 80%); critério registrado no 05; testes da comparação; pacote regerado.
- **Prompt:**
```text
Tarefa T75 do BACKLOG.md. Leia AGENTS.md, docs_fabric/05, docs_fabric/25 §3 e src/gates/checks.py. Crie src/gates/agente.py (perguntas-ouro com resposta esperada calculada das saídas do contrato e comparação com tolerância numérica) e o notebook als_54_avaliacao_agente, que chama o Data Agent pelo SDK do Fabric e mostra o placar na tela. Registre o G6 (meta ≥ 80%) em docs_fabric/05. Testes primeiro; regere o pacote. Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T76 · Modelo M4: risco de churn por cliente
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T72
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/models/churn.py, tests/test_churn.py, src/serving/resumo_cliente.py
- **Doc:** docs_fabric/16_decisao_modelos.md, docs_fabric/25_plano_integracao_agente.md §4
- **Pronto:** classificador (regressão logística como régua, LightGBM como candidato) da probabilidade de o cliente parar de mandar amostra nos próximos 3 meses, com rótulo de `receita.churn_mensal` e atributos da classificação; backtest por corte mensal (AUC, Brier, calibração, precisão e recall no top-50; precisão, recall e F1 no limiar de probabilidade fixado antes do backtest, sem escolher o limiar olhando o corte testado); probabilidade calibrada e principais fatores gravados no `als_fc_resumo_cliente`; testes.
- **Prompt:**
```text
Tarefa T76 do BACKLOG.md. Leia AGENTS.md, docs_fabric/16, docs_fabric/25 §4, src/features/receita.py (churn_mensal), src/features/classificacao.py e src/features/alertas.py. Crie src/models/churn.py com rótulo por corte (sem vazamento: atributos só até o corte), régua logística e LightGBM, backtest por corte mensal com AUC, Brier, curva de calibração, precisão e recall no top-50, e precisão, recall e F1 no limiar fixado antes do backtest (o limiar não pode ser escolhido no corte avaliado); grave a probabilidade calibrada e os 3 fatores principais no resumo por cliente. Testes primeiro. Registre os números no 16. Siga a "Regra de pronto" do BACKLOG.md.
```

### T77 · Modelo M6: frascos e recompra
- **Status:** blocked
- **Nota:** congelada em 24/11 (D35): fora da entrega final de 03/12; retomar depois
- **Papel:** @especialista-dados
- **Depende:** T72, T80
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/models/frascos.py, tests/test_frascos.py, src/serving/resumo_cliente.py
- **Doc:** docs_fabric/25_plano_integracao_agente.md §4, docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md
- **Pronto:** estoque estimado de frascos por cliente (kits comprados, CFOP x102 ou a "ordem de compra" da T71, menos amostras consumidas) e dias até acabar, usando a previsão do M1; marcado como aproximação enquanto não houver fonte de estoque; gravado no `als_fc_resumo_cliente`; testes.
- **Prompt:**
```text
Tarefa T77 do BACKLOG.md. Leia AGENTS.md, a tabela de "ordem de compra" achada na T80, docs_fabric/25 §4 e src/features/receita.py (tipo_cfop). Crie src/models/frascos.py: saldo estimado = kits comprados − amostras consumidas desde a compra, consumo previsto pelo M1 e dias até acabar; documente as hipóteses (frascos por kit, validade) e marque como aproximação. Grave no resumo por cliente. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T78 · Cenários pré-calculados `als_fc_cenarios` (sob demanda, degrau 1)
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T75
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/models/cenarios.py, tests/test_cenarios.py, src/serving/contrato.py
- **Doc:** docs_fabric/25_plano_integracao_agente.md §3 (E5)
- **Pronto:** grade de cenários (horizonte × variação de frota ou de coletas × segmento, e efeito no faturamento pelo M3) gravada como `als_fc_cenarios`, com consultas-exemplo no pacote do agente e perguntas no G6; testes.
- **Prompt:**
```text
Tarefa T78 do BACKLOG.md. Leia AGENTS.md, docs_fabric/25 §3 e os modelos M1 e M3. Crie src/models/cenarios.py, que pré-calcula uma grade pequena de cenários "e se" (frota ±10/20%, coletas por equipamento ±10/20%, por segmento e horizonte) e o efeito no consumo e no faturamento; acrescente a tabela ao contrato, à Gold, ao pacote do agente (T74) e às perguntas-ouro (T75). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T79 · Função `prever_cenario` com MLflow (sob demanda, degrau 2, se habilitado)
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** T71, T78
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/serving/funcao_cenario.py, notebooks/50_dev/als_55_registro_modelo.py, tests/test_funcao_cenario.py
- **Doc:** docs_fabric/25_plano_integracao_agente.md §3 (E5), docs_fabric/07_integracao_mcp.md
- **Pronto:** (T71 confirmou em 18/11, D30: orquestrador Azure AI Foundry; MLflow/UDF/endpoint habilitados ou liberados a pedido) modelos registrados como `mlflow.pyfunc` (versão = commit + `versao_dados`), função `prever_cenario(cliente|segmento, horizonte, variacao)` empacotada como User Data Function ou endpoint de modelo, com contrato de entrada e saída, testes locais e roteiro para o Caio publicar; sem habilitação, a tarefa fica `blocked` e o degrau 1 cobre.
- **Prompt:**
```text
Tarefa T79 do BACKLOG.md. Orquestrador é o Azure AI Foundry (D30); MLflow/UDF/endpoint habilitados ou liberados a pedido. Leia AGENTS.md, docs_fabric/25 §1 e §3 e docs_fabric/13 D28. Empacote os modelos como mlflow.pyfunc e escreva a função prever_cenario com validação de entrada e saída, testável localmente, e o notebook de registro. Escreva o roteiro para o Caio publicar e ligar ao orquestrador. Não publique. Siga a "Regra de pronto" do BACKLOG.md.
```

### T80 · Descobrir a tabela de "ordem de compra" no S360 (M6)
- **Status:** blocked
- **Nota:** congelada em 24/11 (D35): fora da entrega final de 03/12; retomar depois
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** fabric
- **Dificuldade:** baixa
- **Toca:** notebooks/50_dev/, docs_fabric/04_notas_dados.md, docs_fabric/08_dicionario_de_dados_discovery.md
- **Doc:** docs_fabric/25_plano_integracao_agente.md §4 (M6), docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md §5
- **Pronto:** célula de descoberta no notebook de diagnóstico que lista tabelas bronze/silver do S360 com nome ou coluna parecida com pedido/ordem/compra/order/purchase/kit/frasco/bottle, com contagem, período e amostra de colunas; saída baixada e conferida; tabela escolhida registrada em 04, 08 e 13 §3.
- **Prompt:**
```text
Tarefa T80 do BACKLOG.md. Leia AGENTS.md, docs_fabric/25 §4 (M6) e o notebook de diagnóstico em notebooks/50_dev/. Acrescente uma célula só de leitura que varre o catálogo do lakehouse (spark.catalog / SHOW TABLES) e as colunas das tabelas do S360, filtrando por pedido|ordem|compra|order|purchase|kit|frasco|bottle, e grava um resumo (tabela, colunas casadas, linhas, min/max de data) em Files/als_oilmodel/saida/. Regere o pacote (python scripts/fabric_colar.py). Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T81 · Notebook diário leve: realizado do mês, % do previsto e alertas
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T56, T72
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/acompanhamento.py, src/serving/gold.py, notebooks/50_dev/, tests/test_acompanhamento.py
- **Doc:** docs_fabric/25_plano_integracao_agente.md §5 (near real time), docs_fabric/13 D34
- **Pronto:** notebook que roda sem retreinar: recalcula o realizado do mês corrente, o % do previsto e os alertas de queda e de churn a partir da Silver diária, e regrava só essas colunas da Gold `als_fc_*` (append por `data_corte` com `replaceWhere`); testes sobre o cálculo do mês parcial; pacote regerado.
- **Prompt:**
```text
Tarefa T81 do BACKLOG.md. Leia AGENTS.md, docs_fabric/25 §5 e src/pipeline/acompanhamento.py. Crie o caminho leve que recalcula só realizado do mês, % do previsto e alertas, sem retreinar, e grava pela Gold com replaceWhere. Testes primeiro; regere o pacote. Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T82 · Relatório HTML automatizado a partir da Gold
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** T72, T81
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/relatorio_html.py, src/serving/resumo_cliente.py, scripts/relatorio_rodada.py, tests/test_relatorio_html.py
- **Doc:** docs_fabric/25 §3 (relatório de conferência), docs_fabric/13 D34
- **Pronto:** HTML de forecast gerado a partir das tabelas `als_fc_*` (não das saídas de colagem), com previsão 3/12 meses, realizado do mês, alertas e top clientes, em uma única página que cabe em tela de celular; gerado por função chamável sem colagem; testes de contrato de entrada.
- **Prompt:**
```text
Tarefa T82 do BACKLOG.md. Leia AGENTS.md, docs_fabric/25 §3 e src/serving/relatorio_html.py. Faça o gerador ler as tabelas als_fc_* via função única e produzir um HTML estável, sem depender da colagem. Testes primeiro; regere o pacote. Siga a "Regra de pronto" do BACKLOG.md.
```

### T83 · Entrega do HTML no SharePoint (a confirmar com o Caio)
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** T82
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** docs_fabric/18_passo_a_passo_rafael.md, docs_fabric/17_plano_operacao_sem_licenca.md, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md
- **Doc:** docs_fabric/25 §5, docs_fabric/13 D34
- **Pronto:** caminho de publicação escolhido com o Caio registrado no 13. Desde 26/11 ([29](docs_fabric/29_plano_vigente_entrega_03-12.md) §D), as opções são pipeline do Fabric com cópia para o conector SharePoint Online File (preview), ou cópia manual; o Power Automate não tem ação documentada para ler o OneLake. Biblioteca com os 4 nomes fixos e link permanente; permissões só para grupos internos; uma publicação de teste feita pelo Caio. O SharePoint Online baixa HTML em vez de abrir (strict), então a forma de leitura é "baixar e abrir", salvo outra decisão. Não trava o aceite (usuário, 02/12): é tarefa final. Destino: produção; depois volta-se a desenvolver em dev e o usuário avisa a cada nova ida à produção.
- **Desfecho (17/12, D66):** a pipeline já copia para o SharePoint (link oficial às 10:40), com permissão concedida pelo Luiz.
- **Prompt:**
```text
Tarefa T83 do BACKLOG.md. Pergunta ao Caio sobre o caminho de publicação do HTML no SharePoint (Power Automate ou Data Factory) e registre a resposta no 13 §5. Não publique por API. Siga a "Regra de pronto" do BACKLOG.md.
```

---

## Bloco M — Entrega final: 4 relatórios de 2 semânticos, diário (D35, prazo 03/12/2026)

Plano e passo a passo no [26](docs_fabric/26_entrega_final_relatorios.md); desde 26/11 o plano vigente é o [29](docs_fabric/29_plano_vigente_entrega_03-12.md) (D38, T93–T97). O Data Agent saiu do escopo: T74, T75, T78 e T79 ficam como estão (código mantido); T54, T64, T77 e T80 ficam `blocked` (congeladas) até depois da entrega.

### T84 · Dividir o semântico em `als_consumo` (KPI 1) e `als_vendas` (KPI 2)
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/semantico/, tests/test_semantico.py, tests/test_semantico_ia.py
- **Doc:** docs_fabric/26 §2, docs_fabric/07
- **Pronto:** `python -m src.serving.semantico.gerar --semantico consumo|vendas` gera duas pastas TMDL (Import e DirectLake), `als_consumo` com as fatos de consumo e `als_vendas` com as de vendas, dimensões compartilhadas, medidas separadas por pasta, descrição em tudo; testes de estrutura × contrato e de drift verdes para os dois.
- **Prompt:**
```text
Tarefa T84 do BACKLOG.md. Leia AGENTS.md, docs_fabric/26 §2 e src/serving/semantico/README.md. Acrescente a gerar.py o parâmetro --semantico consumo|vendas (fatos, dimensões e pastas de medidas conforme o 26 §2), gere als_consumo.SemanticModel e als_vendas.SemanticModel nas duas variantes e ajuste os testes. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T85 · Gold de vendas (`als_fc_vendas_mensal`, `als_fc_vendas_parametros`, `als_fc_vendas_classes`)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/contrato.py, src/pipeline/vendas.py, notebooks/50_dev/als_54_kpi_vendas.py, tests/
- **Doc:** docs_fabric/26 §2 e §5
- **Pronto:** contratos G4 das tabelas de vendas (`CONTRATOS_VENDAS`); o `als_kpi_vendas` grava os parquets na raiz de `saida/` e, com `gravar_gold` e `schema_gold` (sem valor padrão que grave), as Delta `als_fc_vendas_*`; `fabric_guard.py` aceita; pacote regerado. A `als_fc_forecast_vendas` é da T60.
- **Prompt:**
```text
Tarefa T85 do BACKLOG.md. Leia AGENTS.md, docs_fabric/26 §2, src/pipeline/vendas.py e src/serving/gold.py. Defina os contratos das saídas de vendas e faça o als_kpi_vendas gravá-las na Gold als_fc_* pelo mesmo caminho do als_kpi_completo. Testes primeiro; regere o pacote. Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T86 · Leitor dos semânticos para os relatórios (`leitor_semantico.py`)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T84
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/leitor_semantico.py, tests/test_leitor_semantico.py
- **Doc:** docs_fabric/26 §3
- **Pronto:** função única que devolve os dataframes de cada relatório: no Fabric por `sempy.fabric.evaluate_dax` nas medidas do semântico, com fallback para a Gold por Spark e, localmente, para os parquets do contrato; testes com sempy simulado.
- **Prompt:**
```text
Tarefa T86 do BACKLOG.md. Leia AGENTS.md, docs_fabric/26 §3 e src/serving/relatorio_executivo.py (ler_tabelas; o relatorio_forecast.py foi removido em 25/11). Crie src/serving/leitor_semantico.py com os três caminhos (DAX via sempy, Gold via Spark, parquet local). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T87 · Relatório R1 · Consumo executivo
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T86
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/serving/relatorio_forecast.py, src/serving/relatorios/, tests/
- **Doc:** docs_fabric/26 §3
- **Pronto:** `consumo_executivo.html` com o conteúdo do 26 §3, estável, sem script, legível no celular; testes.
- **Prompt:**
```text
Tarefa T87 do BACKLOG.md. Leia AGENTS.md, docs_fabric/26 §3, docs_fabric/21 e src/serving/relatorio_forecast.py. Transforme o relatório da T82 no R1 (consumo executivo) lendo pelo leitor da T86. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T88 · Relatório R2 · Consumo técnico
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T86
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/relatorios/, tests/
- **Doc:** docs_fabric/26 §3
- **Pronto:** `consumo_tecnico.html` com backtest por nível, gates, auditoria, potencial e churn, a partir do semântico `als_consumo`; estável; testes.
- **Prompt:**
```text
Tarefa T88 do BACKLOG.md. Leia AGENTS.md, docs_fabric/26 §3, scripts/relatorio_rodada.py (parte técnica), src/serving/relatorio_backtest.py e src/serving/auditoria_html.py. Gere o R2 (consumo técnico) lendo pelo leitor da T86, reaproveitando src/serving/layout_als.py. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T89 · Relatórios R3 e R4 · Vendas executivo e técnico
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T85, T86, T60
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/relatorios/, tests/
- **Doc:** docs_fabric/26 §3
- **Pronto:** `vendas_executivo.html` e `vendas_tecnico.html` com o conteúdo do 26 §3 (H1/H2, R$ por amostra, defasagem, componentes, backtest), a partir do semântico `als_vendas`; aproximações marcadas; testes.
- **Nota:** 30/11 (D41): R3 com filtros combináveis de segmento, país e laboratório.
- **Prompt:**
```text
Tarefa T89 do BACKLOG.md. Leia AGENTS.md, docs_fabric/26 §3, src/pipeline/vendas.py e src/features/receita.py. Gere R3 e R4 lendo pelo leitor da T86, com o mesmo layout de R1/R2. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T90 · Diário completo: faturamento do mês, semânticos e 4 HTML
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T85, T87, T88, T89
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** notebooks/50_dev/als_56_diario.py, src/pipeline/acompanhamento.py, src/serving/contrato.py, tests/
- **Doc:** docs_fabric/26 §4, docs_fabric/18
- **Pronto:** o `als_kpi_diario` também calcula o faturamento realizado do mês (`als_fc_vendas_diario`), aciona a atualização dos 2 semânticos e grava os 4 HTML em `Files/als_oilmodel/saida/relatorios/`; roteiro de agendamento do Caio no 18; pacote regerado.
- **Prompt:**
```text
Tarefa T90 do BACKLOG.md. Leia AGENTS.md, docs_fabric/26 §4, notebooks/50_dev/als_56_diario.py e src/pipeline/acompanhamento.py. Acrescente o faturamento do mês, a atualização dos semânticos (sempy refresh_dataset, tolerante a falha) e a geração dos 4 HTML. Testes primeiro; regere o pacote. Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T92 · Estilo final dos relatórios: técnico e executivo com filtros (D37)
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/layout_als.py, src/serving/viz_als.py, src/serving/relatorio_html.py, src/serving/relatorio_executivo.py, src/serving/relatorio_executivo_js.py, notebooks/relatorio/relatorio_saidas.py, notebooks/50_dev/als_56_diario.py, scripts/fabric_bundle.py, tests/test_relatorio_executivo.py, tests/test_layout_als.py
- **Doc:** docs_fabric/13 D37, docs_fabric/26 §3
- **Pronto:** feito em 24/11/2026. `als_kpi_completo` (etapa 3) grava `saida/relatorio_tecnico.html` (mostrado no notebook) e `saida/relatorio_executivo.html`; `als_kpi_diario` regrava o executivo com o mês corrente. Layout e gráficos da referência (Plotly, filtros com busca e disponibilidade cruzada, KPIs, mapa de calor, impressão A4); `relatorio_forecast.py` removido. Conferido no Edge headless com os resultados de 24/11 (21 gráficos, filtros e ordenação sem erro de JS). Falta: ler pelo leitor da T86 (T87/T88).
- **Prompt:**
```text
Tarefa T92 do BACKLOG.md (concluída). Para evoluir, leia docs_fabric/13 D37 e src/serving/relatorio_executivo.py.
```

### T93 · Notebook mensal único (KPI 1 + KPI 2) no pacote de colagem
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** scripts/fabric_bundle.py, scripts/fabric_colar.py, notebooks/50_dev/als_54_kpi_vendas.py, tests/test_fabric_colar.py
- **Doc:** docs_fabric/29 §A.2, docs_fabric/13 D38
- **Pronto:** `construir_mensal()` gera `dist/colar/als_kpi_mensal/` com uma célula de parâmetros (nomes desambiguados: `meses_historico_vendas`), as fontes da união (≈ 31 células), as etapas do KPI 1 e depois as do KPI 2 (V1–V5, com `res_vendas`), e um título que marca onde recomeçar o KPI 2; teste de montagem (ordem, parâmetros únicos, código idêntico a `src/`); pacote regerado; só depois da aprovação do plano 29.
- **Prompt:**
```text
Tarefa T93 do BACKLOG.md. Leia AGENTS.md, docs_fabric/29 §A.2, scripts/fabric_bundle.py (construir, construir_vendas, celulas_fontes) e scripts/fabric_colar.py. Crie construir_mensal() juntando KPI 1 e KPI 2 num notebook, com parâmetros únicos e fontes sem repetição. Testes primeiro; regere o pacote. Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T94 · Pacote só com os 3 notebooks e os parâmetros de produção
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T93
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** scripts/fabric_colar.py, tests/test_fabric_colar.py, docs_fabric/18_passo_a_passo_rafael.md
- **Doc:** docs_fabric/29 §A.1 e §A.3
- **Pronto:** `fabric_colar.py` gera por padrão só `als_kpi_mensal`, `als_kpi_diario` e `als_kpi_backtest` (os demais com `--todos`); opção `--schema-gold ds_forecast --gravar-gold` grava os valores literais na célula de parâmetros (a execução agendada usa a célula salva); sem a opção, nada grava; testes.
- **Prompt:**
```text
Tarefa T94 do BACKLOG.md. Leia AGENTS.md, docs_fabric/29 §A e scripts/fabric_colar.py. Restrinja o pacote padrão aos 3 notebooks e acrescente a opção que preenche schema_gold e gravar_gold na célula de parâmetros. Testes primeiro. Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T95 · Roteiro do semântico corrigido (DirectLake sem "publicar pelo Desktop")
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** scripts/semantico_pacote.py, tests/test_semantico_pacote.py, src/serving/semantico/README.md
- **Doc:** docs_fabric/29 §C
- **Pronto:** `roteiro_caio.md` gerado segue o 29 §C (Tabular Editor/XMLA ou Desktop ao vivo, sem publicar PBIP DirectLake; atualização automática ligada; credenciais; conferência); `verificar_gold.py` aceita `lakehouse.schema`; testes.
- **Prompt:**
```text
Tarefa T95 do BACKLOG.md. Leia AGENTS.md, docs_fabric/29 §C e scripts/semantico_pacote.py. Reescreva o roteiro do Caio conforme o 29 §C. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T96 · Diário falha quando os HTML faltam ou divergem da Gold; conferência dos 4 HTML
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T93
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** notebooks/50_dev/als_56_diario.py, src/serving/, scripts/conferir_saida.py, tests/
- **Doc:** docs_fabric/29 §E.4 e §H.2
- **Pronto:** célula final do diário que levanta erro (dispara o e-mail de falha) se faltar um dos 4 HTML, se a data de leitura não for a do run ou se o total do mês no R1 divergir da `als_fc_acompanhamento_diario`; `conferir_saida.py` confere os 4 HTML; testes; pacote regerado.
- **Prompt:**
```text
Tarefa T96 do BACKLOG.md. Leia AGENTS.md, docs_fabric/29 §E.4 e §H.2, notebooks/50_dev/als_56_diario.py e scripts/conferir_saida.py. Acrescente a checagem final que falha o diário e estenda o conferir_saida para os 4 HTML. Testes primeiro; regere o pacote. Siga a "Regra de pronto" do BACKLOG.md.
```

### T97 · (Opcional) Plotly embutido nos relatórios executivos
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/serving/viz_als.py, tests/
- **Doc:** docs_fabric/29 §D.3
- **Pronto:** só com decisão do Rafael; o HTML abre com gráficos sem internet (Plotly embutido, sem CDN); tamanho medido; testes.
- **Prompt:**
```text
Tarefa T97 do BACKLOG.md (só com decisão do Rafael). Leia docs_fabric/29 §D.3 e src/serving/viz_als.py. Embuta o Plotly no HTML em vez da CDN e meça o tamanho. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T98 · Camada de medidas em Python (as 70 medidas dos semânticos)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/medidas.py, src/serving/contrato.py, tests/test_medidas.py
- **Doc:** docs_fabric/31 §1–§2, 13 D40
- **Pronto:** `medidas.consumo/vendas/diario` devolvem a tabela longa (medida × recorte × mês) com os nomes, pastas e formatos de `gerar.MEDIDAS`; contratos `medidas_*` com G4; testes (catálogo idêntico, regras à mão, mesmos totais da T96).
- **Prompt:**
```text
Tarefa T98 do BACKLOG.md (concluída). Para evoluir, leia docs_fabric/31 e src/serving/medidas.py.
```

### T99 · Gold: als_fc_medidas_consumo, _vendas e _diario
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T98
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** notebooks/50_dev/als_50_pre_consultas.py, als_54_kpi_vendas.py, als_56_diario.py
- **Doc:** docs_fabric/31 §2
- **Pronto:** mensal grava `medidas_consumo` (etapa 1b) e `medidas_vendas` (V3b); diário grava `medidas_diario` (D3); parquet em `saida/` e Delta com `gold.gravar`.
- **Prompt:**
```text
Tarefa T99 do BACKLOG.md (concluída). Para evoluir, leia docs_fabric/31 §2.
```

### T100 · Semântico fora do caminho de execução
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** notebooks/50_dev/als_56_diario.py, src/serving/leitor_gold.py, src/serving/relatorio_vendas.py, scripts/fabric_bundle.py
- **Doc:** docs_fabric/31 §1
- **Pronto:** sem `refresh_dataset` no diário; `leitor_semantico` → `leitor_gold` (Gold, senão parquet); nenhum notebook do pacote contém `sempy` (teste).
- **Prompt:**
```text
Tarefa T100 do BACKLOG.md (concluída).
```

### T101 · Verificação da Gold e das medidas dentro dos notebooks
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T98, T99
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/verificar_gold.py, tests/test_verificar_gold.py, notebooks/50_dev/als_54_kpi_vendas.py, notebooks/50_dev/als_56_diario.py
- **Doc:** docs_fabric/31 §2
- **Pronto:** `verificar` (tabelas, colunas, linhas, rodada) e `conferir` (12 medidas × SELECT independente) falham a execução no fim do mensal e do diário; testes com Spark simulado.
- **Prompt:**
```text
Tarefa T101 do BACKLOG.md (concluída).
```

### T102 · Pacote regerado e semânticos congelados
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T98, T99, T100, T101
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** scripts/fabric_bundle.py, tests/test_fabric_colar.py, docs_fabric/31_notebooks_sem_semantico_e_pipelines.md
- **Doc:** docs_fabric/31 §2
- **Pronto:** `fabric_colar.py --producao`: mensal 48 células, diário 36, backtest 28; `semantico_pacote.py` e `src/serving/semantico/` mantidos, fora da operação.
- **Prompt:**
```text
Tarefa T102 do BACKLOG.md (concluída).
```

### T103 · Pipelines als_pl_mensal e als_pl_diaria no Fabric, agendadas
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** T102
- **Ambiente:** humano
- **Dificuldade:** media
- **Toca:** Fabric:als_pl_mensal, Fabric:als_pl_diaria
- **Doc:** docs_fabric/31 §3
- **Pronto:** rodada oficial de 01/12 com `GOLD PRONTA` e `CHECAGEM OK`; as duas pipelines salvas, agendadas (dia 1 05:00; todo dia 07:00) e com aviso de falha; teste de execução agendada (31 §3.6) e execução de 02/12 07:00 concluída.
- **Prompt:**
```text
Tarefa T103 do BACKLOG.md (humana). Siga docs_fabric/31 §3 passo a passo e mande ao agente o texto de qualquer erro.
```

### T104 · Diário desconta o atraso de lançamento (curva de completude)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T101
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/acompanhamento.py, notebooks/50_dev/als_56_diario.py, tests/test_acompanhamento.py
- **Doc:** docs_fabric/13 §3 (Rodada oficial de 01/12), docs_fabric/10
- **Pronto:** `esperado_ate_hoje` e `projecao_mes` usam `fracao_chegada` da curva de completude (não só dias corridos), para que a leitura de 30/11 (57% lançado) não gere ritmo 75% e 156 alertas de queda; testes com a curva.
- **Prompt:**
```text
Tarefa T104 do BACKLOG.md. Leia AGENTS.md, docs_fabric/13 §3 "Rodada oficial de 01/12" e src/pipeline/acompanhamento.py (completude, fracao_chegada, acompanhamento_diario). Faça o esperado e a projeção do diário descontarem o atraso de lançamento pela curva. Testes primeiro; regere o pacote. Siga a "Regra de pronto" do BACKLOG.md.
```

### T105 · Mensal: KPI 1 sem o forecast_vendas de outra rodada; "Como acertamos" sem mês incompleto
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T101
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** scripts/fabric_bundle.py, src/serving/relatorio_texto.py, tests/test_fabric_colar.py
- **Doc:** docs_fabric/13 §3 (Rodada oficial de 01/12)
- **Pronto:** o G4/apêndice do KPI 1 não usa `forecast_vendas` de outra rodada (reordenar foi descartado, D42); o "Como acertamos" não compara com mês de fator de completude > 1,05 (ou avisa) nem apresenta previsão retroativa como feita no início do mês.
- **Prompt:**
```text
Tarefa T105 do BACKLOG.md. Leia AGENTS.md e docs_fabric/13 §3 "Rodada oficial de 01/12". Ajuste a ordem das células do mensal e a regra do "Como acertamos". Testes primeiro; regere o pacote. Siga a "Regra de pronto" do BACKLOG.md.
```

### T106 · Alertas mensais no último mês maduro
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T105
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/dev.py, src/pipeline/acompanhamento.py, tests/test_dev.py
- **Doc:** docs_fabric/10 (acompanhamento/alertas), docs_fabric/14 §1–2
- **Pronto:** o mês dos alertas de queda/sem_envio (`dev.alertas`, hoje corte − 1) passa a ser o último mês fechado com fração lançada ≥ 0,95 pela curva `completude` (mesma regra do `FRACAO_ACERTO` da T105); `alertas_observados` usa o mesmo mês; `leitura` padrão = corte (não `now()`), para a rodada ser reprodutível; testes: nov a 57% → alertas em out; mês completo → corte − 1.
- **Prompt:**
```text
Tarefa T106 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. O mensal marcou 28 quedas em nov/26 (MRS −96%, WEG −99%) com novembro só ~57% lançado. Mude o mês do alerta em src/pipeline/dev.py (alertas, ~l.328-336) e src/pipeline/acompanhamento.py (alertas_observados, ~l.96) para o último mês fechado com fração lançada ≥ 0,95 (curva completude; veja fatores_completude e relatorio.FRACAO_ACERTO); leitura padrão = corte. Não mexa em relatorio*.py nem em resumo_cliente.py (outras tarefas). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T107 · Relatório de consumo: comparações honestas e textos atualizados
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T105
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/relatorio.py, src/serving/relatorio_texto.py, src/serving/relatorio_html.py
- **Doc:** docs_fabric/10 (relatórios), docs_fabric/05
- **Pronto:** com modelo de segmento/total sem sazonalidade (media_movel_*, ingênuo) a previsão de 3 meses é comparada com o ritmo recente (média dos últimos 12 meses maduros × 3), e a comparação com o ano anterior fica só na tabela §3 com a nota "previsão sem sazonalidade"; 12m e "último mês" usam só meses maduros (fração ≥ 0,95) e avisam o mês incompleto; "Fora desta versão" só lista o que não existe (sem KPI 2 quando há forecast_vendas); texto dos alertas cita o mês do alerta (periodo da saída alertas) e a confirmação de 3 meses (features/alertas.confirmar_queda); nota do potencial cita os segmentos acima de 100%.
- **Prompt:**
```text
Tarefa T107 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. O técnico de consumo mostrou "+25,8% vs ano anterior" com previsão plana (78.092/mês, segmento media_movel_12) contra dez–fev fracos, ao lado de "−6,8% em 12m" puxado pelo novembro incompleto; e ainda diz "Fora desta versão: previsão de vendas (KPI 2)". Corrija em src/serving/relatorio.py (~l.111-139, _extras), relatorio_texto.py (como_ler, frases_resumo, como_chegamos, cuidados ~l.263) e relatorio_html.py (tiles ~l.67-73, §3 ~l.179-185). Não mexa em dev.py nem auditoria. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T109 · Auditoria sem texto de semântico
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/serving/auditoria.py, src/serving/auditoria_html.py
- **Doc:** docs_fabric/24
- **Pronto:** textos alinhados a D27/D40 (Gold `als_fc_*` no ds_forecast, medidas em `als_fc_medidas_*`, sem semântico): auditoria.py docstring e CAMADAS (~l.15, 46, 48, 107) e auditoria_html.py (~l.75-77); teste de regressão: o HTML não contém "semântico" nem "Import (T35)".
- **Prompt:**
```text
Tarefa T109 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. A auditoria ainda diz "Consumo: semântico em Import (T35)" e "Hoje nada disso é tabela". Atualize os textos de src/serving/auditoria.py e auditoria_html.py para D27/D40. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T111 · Vendas: viés medido no escopo e faixa p10–p90
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/forecast_vendas.py, tests/test_forecast_vendas.py
- **Doc:** docs_fabric/10 (KPI 2), docs_fabric/05
- **Pronto:** `backtest` compara a regra com o faturamento de quem está no escopo (`receita.realizado_por_corte`, coluna `realizado_escopo`) e as métricas trazem à parte a participação de novos e reativados no realizado total (`pct_fora_escopo`); a `faixa` sai do erro no escopo (fica mais simétrica); a D3 não muda (novos/reativados continuam fora da previsão).
- **Prompt:**
```text
Tarefa T111 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. Decisão do usuário (01/12): medir certo + avisar. Hoje o backtest de vendas (src/pipeline/forecast_vendas.py ~l.38-70) compara a regra com o faturamento total, inclusive novos e reativados que a regra zera (D3): viés −7% a −11% e faixa assimétrica (p10 −2%, p90 +21%). Faça o backtest usar realizado_escopo (src/features/receita.py realizado_por_corte ~l.163) e reportar pct_fora_escopo; a faixa vem do erro no escopo. Não mexa em vendas.py, crosscheck.py nem relatorio_vendas.py (outra tarefa). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T112 · Vendas: diagnóstico do H1 do Zoho, formatação e frases
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/features/crosscheck.py, src/pipeline/vendas.py, src/serving/relatorio_vendas.py
- **Doc:** docs_fabric/10 (KPI 2), docs_fabric/04
- **Pronto:** `cobertura.json` ganha o diagnóstico do H1 (oportunidades lidas, acima do limiar, casadas com entidade, em escopo, por mês da janela); o relatório mostra "—" com o motivo quando nada casa, nunca "0%" sem contexto; colunas fração (`pct_receita`, `var_mercado`, `pct_fora_escopo` se existir) em %; tile/frase "a regra não inclui novos e reativados (~X% do faturamento) e é plana: o realizado tende a ficar acima do p50" quando o viés do backtest for negativo.
- **Prompt:**
```text
Tarefa T112 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. O técnico de vendas de 01/12 mostrou H1 "0% / 0%" (num run local de corte 01/10 era 63%/13%: investigar no código por que zera — janela, limiar estrito >80, casamento conta_id↔zoho_id, escopo) e pct_receita como 0,2/0,7. Corrija em src/features/crosscheck.py, src/pipeline/vendas.py e src/serving/relatorio_vendas.py (_tab_html das classes ~l.269). Não mexa em forecast_vendas.py (T111). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T113 · Ações sugeridas priorizadas no executivo
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/resumo_cliente.py, src/serving/relatorio_executivo.py, src/serving/relatorio_executivo_js.py, src/serving/contrato.py
- **Doc:** docs_fabric/10 (resumo_cliente), docs_fabric/14 §1–2
- **Pronto:** cliente sem nenhum mês com amostra vira classe `inativo` (fora da lista de ações), não "parado"; `resumo_cliente` ganha `prioridade` (posição no ranking por score = não capturado + amostras perdidas na queda/sem envio) com contrato G4 atualizado; o executivo mostra por padrão o top 50 por prioridade ("Todos" continua); texto "2.586 de 3.016" vira "N prioritários".
- **Prompt:**
```text
Tarefa T113 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. 2.586 de 3.016 clientes (86%) têm ação diferente de manter: a lista não prioriza. Ajuste src/serving/resumo_cliente.py (acao ~l.79-92; fillna('churn') ~l.170 trata quem nunca teve amostra como parado), relatorio_executivo.py e relatorio_executivo_js.py (lista ~l.226-238). Atualize o contrato em src/serving/contrato.py. Se o contrato mudar, rode python -m src.serving.semantico.gerar. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T115 · Segmentos padronizados na entrada
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/features/base.py, tests/test_base.py
- **Doc:** docs_fabric/04, docs_fabric/08
- **Pronto:** `mapa_zoho` normaliza o segmento pela mesma chave de `auditoria._norm_rotulo` (minúsculas, só [a-z0-9]) e fica com a grafia mais frequente: "Mid Stream"/"Mid-stream" e "Extraction (Up-stream)"/"Extraction Up Stream" viram um rótulo cada; teste com os dois pares.
- **Prompt:**
```text
Tarefa T115 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. A auditoria acusa rótulos de segmento quase duplicados vindos do Zoho. Padronize em src/features/base.py (mapa_zoho) sem importar de src/serving (copie a regra de normalização). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T114 · Pendências de cadastro para o Caio
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** T107, T115
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/pendencias_cadastro.py, notebooks/50_dev/als_51_views_saida.py, tests/test_pendencias_cadastro.py
- **Doc:** docs_fabric/04
- **Pronto:** `saida/pendencias_cadastro.csv` gravado em toda rodada mensal com três listas (clientes `s360:` sem ponte por volume 12m, clientes `sem_segmento` por volume, rótulos de segmento quase duplicados); no técnico, ID cru aparece como "s360:8698 (sem cadastro no Zoho)" e há uma seção curta "Pendências de cadastro" com o top 10 de cada lista.
- **Prompt:**
```text
Tarefa T114 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. sem_segmento pesa 8,7% (meta ≤ 5%) e o top 10 do técnico mostra IDs crus (s360:8698). Crie src/serving/pendencias_cadastro.py, chame no als_51 e mostre no técnico (relatorio.py/relatorio_html.py, já ajustados pela T107). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T116 · Conferência automática da qualidade dos relatórios
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T106, T107, T112
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** scripts/conferir_saida.py, tests/test_qualidade_relatorios.py
- **Doc:** docs_fabric/31 §4
- **Pronto:** `conferir_saida.py` também confere as tabelas de medidas (parquets `medidas_*`) e uma lista de frases proibidas nos 4 HTML ("Como acertamos" com mês < 95% lançado, alertas no mês incompleto, "Fora desta versão" citando KPI 2 com vendas presente, "0%" do H1 sem diagnóstico, "semântico" na auditoria); sai com 1 se achar; teste com rodada sintética de novembro incompleto.
- **Prompt:**
```text
Tarefa T116 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. Transforme os achados da revisão de 01/12 em checagem automática em scripts/conferir_saida.py, para a versão final não regredir. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T117 · Fechamento do lote T106–T116
- **Status:** done
- **Papel:** @organizador
- **Depende:** T106, T107, T109, T111, T112, T113, T114, T115, T116
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** docs_fabric/06_plano_execucao.md, docs_fabric/12_plano_trabalho_esboco.md, docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md, docs_fabric/LEIA-ME.md, docs_fabric/31_notebooks_sem_semantico_e_pipelines.md
- **Doc:** docs_fabric/13, docs_fabric/31
- **Pronto:** pytest verde na main; `fabric_colar.py --producao` regerado; decisões D43 (mês do alerta), D44 (viés de vendas no escopo), D45 (prioridade das ações) no 13 §1; 06/12/LEIA-ME consolidados; 31 com o passo humano (recolar mensal e diário, rodar o mensal de novo).
- **Prompt:**
```text
Tarefa T117 do BACKLOG.md. Contexto: revisão dos 5 HTML da rodada de 01/12 (data/resultados/resultados_0112_1520/) e docs_fabric/13 §3 "Rodada oficial de 01/12". Leia AGENTS.md antes. Feche o lote T106–T116 conforme o "Fechamento de lote" do BACKLOG.md. Siga a "Regra de pronto" do BACKLOG.md.
```

### T118 · Executivo de consumo: faixa do total calibrada também na leitura pela Gold
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/relatorio_executivo.py, src/serving/relatorio_executivo_js.py, notebooks/50_dev/als_56_diario.py, tests/test_relatorio_executivo.py
- **Doc:** docs_fabric/13 §3, docs_fabric/31
- **Pronto:** com `spark` + `schema_gold`, `ler_tabelas` também carrega `calibracao` (de `pasta`/`saida/backtest/` ou de uma Gold, se existir) e o payload traz `faixa_total`; o diário passa a pasta. Sem filtro, o executivo mostra a mesma faixa do técnico (rodada de 01/12: 184,5–254,8 mil em 3 meses, não 67,7–363 mil). Com filtro, mês sem p10/p90 não vira faixa de largura zero (de jun/27 em diante p10 = p50 = p90 = 78.092) e a soma de quantis dos clientes não passa como faixa sem aviso. Teste com tabelas sintéticas pelos dois caminhos.
- **Prompt:**
```text
Tarefa T118 do BACKLOG.md. Contexto: auditoria de qualidade dos 5 HTML de 01/12 (docs_fabric/13 §3, "Auditoria complementar de 01/12"). Leia AGENTS.md antes. O consumo_executivo.html é gerado pelo diário via Gold (relatorio_executivo.ler_tabelas com spark) e esse caminho não lê calibracao: o payload sai sem faixa_total e o JS soma os quantis dos segmentos (dez/26: 28,2–113,3 mil contra 61,5–84,9 mil no técnico) e, de jun/27 em diante, usa p50 no lugar de p10/p90 (faixa de largura zero). Corrija em src/serving/relatorio_executivo.py, relatorio_executivo_js.py e notebooks/50_dev/als_56_diario.py. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T119 · Rótulo único para cliente sem laboratório
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/pipeline/laboratorio.py, src/serving/relatorio_executivo.py, src/serving/relatorio_vendas.py, tests/test_relatorio_executivo.py
- **Doc:** docs_fabric/13 §3
- **Pronto:** um só rótulo ("sem laboratório") nos filtros dos dois executivos; na rodada de 01/12 havia "Sem laboratório" (20 clientes, de `laboratorio.py`) e "sem laboratório" (1.037, de `relatorio_executivo.SEM_LAB`), também no executivo de vendas. Teste que a dimensão `lab` não tem rótulos iguais sem diferenciar maiúsculas.
- **Prompt:**
```text
Tarefa T119 do BACKLOG.md. Contexto: auditoria de qualidade dos 5 HTML de 01/12 (docs_fabric/13 §3, "Auditoria complementar de 01/12"). Leia AGENTS.md antes. O filtro de laboratório dos executivos mostra "Sem laboratório" e "sem laboratório" como duas opções. Unifique o rótulo (src/pipeline/laboratorio.py SEM_LAB/laboratorio_nome e src/serving/relatorio_executivo.py SEM_LAB). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T120 · Vendas: mês corrente contra a previsão do próprio mês, filtro sem salto e dezembro
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T111, T112
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/serving/relatorio_vendas.py, tests/test_relatorio_vendas.py
- **Doc:** docs_fabric/13 §3
- **Pronto:** (1) o cartão "Mês corrente" só compara com a previsão quando ela é do mesmo mês da leitura; na rodada de 01/12 comparou novembro realizado (R$ 7,12 mi) com o p50 de dezembro (R$ 6,46 mi), daí os "110%". (2) Filtrar por país ou laboratório troca a soma com churn pela soma dos clientes sem churn: com todos marcados o total pula de R$ 6,46 mi para R$ 6,65 mi; avisar no filtro ou ratear o churn. (3) Frase de sazonalidade: dez/25 faturou R$ 4,93 mi, contra R$ 6,46 mi previstos para dez/26 (previsão plana). Testes.
- **Prompt:**
```text
Tarefa T120 do BACKLOG.md. Contexto: auditoria de qualidade dos 5 HTML de 01/12 (docs_fabric/13 §3, "Auditoria complementar de 01/12"). Leia AGENTS.md antes. Em src/serving/relatorio_vendas.py: o cartão "Mês corrente" usa tot.iloc[0] (primeiro mês previsto) mesmo quando a leitura é do mês anterior; o filtro por país/laboratório soma o cubo sem churn e o total salta; falta avisar que dezembro historicamente fica bem abaixo da média (dez/25 R$ 4,93 mi). Corrija e teste. Siga a "Regra de pronto" do BACKLOG.md.
```

### T121 · Sanidade do fechamento estimado do mês incompleto
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/pipeline/acompanhamento.py, src/serving/relatorio_texto.py, tests/test_acompanhamento.py
- **Doc:** docs_fabric/04, docs_fabric/13 §3
- **Pronto:** a estimativa "o número final deve ficar perto de X" (e a projeção do diário da T104) passa por um teto de sanidade contra o mesmo mês do ano anterior e a média dos meses maduros; na rodada de 01/12 a curva (54% lançado no dia 0) levou novembro a ~101 mil, contra 72,5 mil em nov/25, 80,6 mil em nov/24 e outubro/26 −9% sobre o ano anterior. Quando a estimativa passar do teto, o texto diz "faixa" ou "aguardar" em vez de um número. Conferir a curva pela leitura do diário de ~15/12 (a curva espera ~85% lançado). Teste.
- **Prompt:**
```text
Tarefa T121 do BACKLOG.md. Contexto: auditoria de qualidade dos 5 HTML de 01/12 (docs_fabric/13 §3, "Auditoria complementar de 01/12"). Leia AGENTS.md antes. O técnico diz que novembro/26 deve fechar perto de 101 mil (56,8 mil ÷ ~56%), o que seria o maior mês da série e +39% sobre nov/25, com set/out em queda. Verifique a curva de completude (src/pipeline/acompanhamento.py completude/fatores_completude) e ponha um teto de sanidade na frase de relatorio_texto.py (cuidados) e na projeção do diário. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T122 · Pendências de cadastro e potencial: itens além do top 10
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** T114
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/serving/pendencias_cadastro.py, tests/test_pendencias_cadastro.py
- **Doc:** docs_fabric/04, docs_fabric/13 §3
- **Pronto:** a lista da T114 inclui também: (a) 1.036 clientes (34%) que aparecem só pelo ID (`s360:`/`zoho:`), com 37,6 mil amostras em 12 meses; (b) nomes repetidos com IDs diferentes (VALE 33592510 Mobile × 33931478 sem_segmento; TECHNICO NORTE com raiz 11111111; PAULO DE ARAUJO RODRIGUES E OUTROS ×4); (c) clientes com % Achieved > 300% (33; COSAN LUBRIFICANTES 19.967 amostras para potencial 85; RUMO MALHA PAULISTA 673%), em que a frota cadastrada não explica o volume (frota de terceiros ou equipamento sem cadastro). Teste.
- **Prompt:**
```text
Tarefa T122 do BACKLOG.md. Contexto: auditoria de qualidade dos 5 HTML de 01/12 (docs_fabric/13 §3, "Auditoria complementar de 01/12"). Leia AGENTS.md antes. Estenda src/serving/pendencias_cadastro.py (T114) com: clientes só com ID cru, nomes repetidos com IDs diferentes ou raiz fictícia (11111111) e clientes com % Achieved > 300%. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T91 · Aceite da entrega final (03/12)
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** T90, T96, T103
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** scripts/conferir_saida.py, docs_fabric/26_entrega_final_relatorios.md
- **Doc:** docs_fabric/26 §7
- **Pronto:** `conferir_saida.py` confere os 4 HTML (existem, data da leitura, totais iguais entre executivo, técnico e Gold); checklist do 26 §7 marcado depois de uma execução agendada sozinha. T83 saiu das dependências (usuário, 02/12: a publicação no SharePoint não trava o aceite).
- **Prompt:**
```text
Tarefa T91 do BACKLOG.md. Leia AGENTS.md e docs_fabric/26 §7. Estenda scripts/conferir_saida.py para os 4 relatórios e marque o aceite com o resultado da execução agendada. Siga a "Regra de pronto" do BACKLOG.md.
```

### T123 · Auditoria de explicabilidade do M4 (SHAP e LIME)
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T76
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** scripts/auditoria_xai_churn.py, tests/test_auditoria_xai_churn.py, docs_fabric/33_auditoria_xai_churn.md
- **Doc:** docs_fabric/33, docs_fabric/16 §7, docs_fabric/13 §3
- **Pronto:** script reproduzível grava `data/churn/auditoria_xai/` (resumo.json, 4 PNG, casos_lime.csv fora do git); 33 com fidelidade dos fatores × SHAP, importância, direção, estabilidade, segmento, AUC por subconjunto e concordância LIME × SHAP; testes com dado sintético.
- **Prompt:**
```text
Tarefa T123 do BACKLOG.md. Leia AGENTS.md. Rode python scripts/auditoria_xai_churn.py --casos 60 --amostras-lime 3000 (precisa de shap, lime e lightgbm) e atualize docs_fabric/33 com os números novos. Siga a "Regra de pronto" do BACKLOG.md.
```

### T124 · Texto dos fatores de churn sem "fator" que reduz o risco
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T123
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/models/churn.py, tests/test_churn.py
- **Doc:** docs_fabric/33 §9, docs_fabric/16 §7
- **Pronto:** `churn.fatores` escreve "sem fator de risco relevante" quando nenhuma contribuição SHAP é positiva (hoje 115 clientes recebem o atributo que menos reduz como fator) e só lista fatores na faixa média/alta (prob ≥ 0,2); teste com cliente de risco baixo.
- **Prompt:**
```text
Tarefa T124 do BACKLOG.md. Leia AGENTS.md e docs_fabric/33 §9. Ajuste churn.fatores (src/models/churn.py) para não escrever como fator de risco um atributo que reduz o risco, e para clientes com prob < 0,2 escrever "sem fator de risco relevante". Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T125 · Consumo: aviso de sazonalidade e "recorrente" com o universo explícito
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T107, T120
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/serving/relatorio.py, src/serving/relatorio_texto.py, src/serving/relatorio_executivo.py, src/serving/relatorio_vendas.py, tests/test_t125_sazonal_recorrente.py
- **Doc:** docs_fabric/13 §3 ("Auditoria complementar de 01/12": sazonalidade e "recorrente"), docs_fabric/05
- **Pronto:** (1) os dois relatórios de consumo avisam, como o de vendas (T120, `aviso_sazonal`, limiar 15%), quando os primeiros meses previstos caem em meses que no ano anterior ficaram ≥ 15% abaixo (ou acima) da média dos 12 meses maduros: a previsão é plana e o realizado tende a ficar abaixo do p50 (rodada de 01/12: 78,1 mil previstos contra 55–64 mil em dez–fev dos últimos 3 anos). Sem número fixo no código: calculado do histórico de cada rodada. (2) "Recorrente" deixa claro o universo: no consumo, classe do S360 (720 clientes); no faturamento, classe do Forecast 27 (222 clientes); uma frase em cada técnico e o rótulo da classe com a origem. Testes.
- **Prompt:**
```text
Tarefa T125 do BACKLOG.md. Leia AGENTS.md e docs_fabric/13 §3 "Auditoria complementar de 01/12". Reaproveite a regra de src/serving/relatorio_vendas.py aviso_sazonal (T120) para o consumo (técnico e executivo) e deixe explícito o universo de "recorrente" nos dois técnicos. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

## Bloco N — Auditoria da rodada de 01/12 19:49 (`data/resultados/resultados_0112_1949`)

Origem: auditoria externa dos 4 HTML e conferência das 14 saídas baixadas (02/12/2026; 13 §3 "Auditoria da rodada de 01/12 19:49"). Ordem: T126, T128, T129, T130 e T131 em paralelo; T127 e T133 depois; T132 por último; T134 é humano.

### T126 · Completude com teto também na entrada dos modelos
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T121
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/pipeline/acompanhamento.py, src/pipeline/dev.py, tests/test_t126_completude_modelo.py
- **Doc:** docs_fabric/14 §3, docs_fabric/04
- **Pronto:** o mês incompleto que entra nos modelos (total, segmento e LightGBM por cliente) passa pelo mesmo teto de sanidade do texto (`teto_fechamento`, D45), em vez de `y ÷ fração` sem limite. Em 01/12, nov/26 entrava com ~102 mil (teto 81,6 mil) e a média de 12 meses do total saía 78,3 mil, contra 75,3 mil nos 12 meses fechados (+3,9%). Teste com série sintética em que a curva dobra o mês: a entrada fica ≤ teto. O log do notebook imprime, por mês, a fração lançada, o fator aplicado e se o teto cortou.
- **Prompt:**
```text
Tarefa T126 do BACKLOG.md. Leia AGENTS.md, src/pipeline/acompanhamento.py (completar, fatores_completude, teto_fechamento) e o uso em src/pipeline/dev.py:371. Hoje o teto (D45, T121) vale só para o texto; aplique-o também à série que entra nos modelos (total, segmento, cliente — no cliente, limite o fator pelo do total), e faça o notebook imprimir mês a mês fração, fator e se o teto cortou. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T127 · Sazonalidade no forecast de consumo
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T126
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/models/baselines.py, src/models/estatisticos.py, src/models/ml_global.py, src/pipeline/backtest_fabric.py, src/backtest/comparacao.py, tests/test_t127_sazonal.py
- **Doc:** docs_fabric/05, docs_fabric/14 §3
- **Pronto:** o backtest compara, nos níveis total, segmento e cliente, o vencedor atual com (a) ingênuo sazonal × tendência a/a dos últimos meses maduros e (b) média de 12 meses × índice sazonal mensal (média de 3 anos), e adota o que vence pelo critério do 05; o LightGBM por cliente recebe o mês do ano/índice sazonal como atributo. Referência da auditoria: dez–fev foi 169,2 / 183,7 / 186,2 mil nos últimos 3 anos; a previsão de 01/12 dá 234,9 mil (p10 185,0 mil) e "ano anterior × −6%" dá ~175 mil; Raízen prevista em 3.080/mês contra 764–1.340 no último dez–fev. Testes com série sintética sazonal.
- **Prompt:**
```text
Tarefa T127 do BACKLOG.md. Leia AGENTS.md, docs_fabric/05, src/pipeline/backtest_fabric.py e src/models/baselines.py. Inclua dois candidatos sazonais (ingênuo sazonal × tendência a/a; média 12m × índice sazonal mensal) no backtest dos três níveis e o mês do ano como atributo do LightGBM por cliente; rode o backtest local sozinho (16 GB) e registre no 05 a tabela nível × horizonte × modelo com o vencedor. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T128 · Consumo: uma janela de 12 meses e a mesma comparação no técnico e no executivo
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T125
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/serving/relatorio.py, src/serving/relatorio_texto.py, src/serving/relatorio_executivo.py, src/serving/relatorio_executivo_js.py, src/serving/relatorio_html.py, src/serving/medidas.py, src/serving/totais_relatorio.py, src/models/potencial.py, tests/test_t128_janela_unica.py
- **Doc:** docs_fabric/14 §3, docs_fabric/26 §1
- **Pronto:** (1) "realizado 12 meses", "% Achieved" e o realizado que o relatório de vendas lê usam os mesmos 12 meses **maduros** (em 01/12: nov/25–out/26, 903,9 mil, % Achieved 83,6%; não dez/25–nov/26 com nov ~57% lançado, 889,5 mil e 82%), numa função única em `medidas.py`; (2) o executivo usa a mesma comparação da previsão 3m que o técnico (T125: contra o ritmo recente, não "+26,1% vs mesmo período do ano anterior"); (3) a frase da faixa vem da cobertura medida (`cobertura_calibrada`, G5), não de "8 em cada 10" fixo; (4) a coluna "% do volume" do técnico sai em % (o `conferir_saida.py --html` acusou 0,3/0,6 em 4 tabelas, regressão da T112). Teste que gera técnico e executivo do mesmo dado e compara os números.
- **Prompt:**
```text
Tarefa T128 do BACKLOG.md. Leia AGENTS.md e o achado 3 em docs_fabric/13 §3 "Auditoria da rodada de 01/12 19:49". Centralize em src/serving/medidas.py a janela de 12 meses maduros e use-a no técnico, no executivo, no % Achieved e na medida que o relatório de vendas lê; alinhe a comparação da previsão 3m do executivo com a do técnico; tire o "8 em cada 10" fixo; corrija "% do volume" (rode python scripts/conferir_saida.py --html data/resultados/resultados_0112_1949 antes e depois). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T129 · Vendas: card de 12 meses comparável, gráfico, filtros, churn e H1
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T120
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/relatorio_vendas.py, src/pipeline/forecast_vendas.py, src/pipeline/vendas.py, tests/test_t129_vendas_auditoria.py
- **Doc:** docs_fabric/14 §3, docs_fabric/26 §2
- **Pronto:** (1) o card de 12 meses compara a previsão com o realizado do mesmo escopo (sem novos/reativados, regra D3) ou mostra as duas leituras, sem sugerir queda de −6,9% que vem só do escopo (viés −9,3% contra o total; realizado R$ 83,33 mi perto do p90 R$ 84,47 mi); (2) o gráfico deixa vazio (não R$ 0) o realizado antes do início do Protheus (dez/23–jul/24); (3) "sem país"/"sem laboratório" (R$ 906 mil/mês, 14%) aparecem como opção do filtro e a soma de todas as opções = total; (4) uma frase explica a diferença entre o churn por componente (R$ 183 mil/mês) e o da tabela de classes (R$ 222 mil/mês), ou os dois passam a usar a mesma base; (5) a frase das oportunidades H1 não sai com "—": sem número, a frase diz por quê. Não mexer em `medidas.py` (T128). Testes.
- **Prompt:**
```text
Tarefa T129 do BACKLOG.md. Leia AGENTS.md e o achado 4 e os itens de vendas em docs_fabric/13 §3 "Auditoria da rodada de 01/12 19:49". Corrija em src/serving/relatorio_vendas.py o card de 12 meses (escopo D3), o realizado vazio antes de ago/24, as opções "sem país"/"sem laboratório" no filtro, a explicação do churn 183×222 e a frase H1 com "—". Confira contra os parquets de data/resultados/resultados_0112_1949. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T130 · Ações sugeridas e risco coerentes com a queda real
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T124
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/resumo_cliente.py, src/models/churn.py, src/features/, tests/test_t130_acoes.py
- **Doc:** docs_fabric/10, docs_fabric/14 §2
- **Pronto:** (1) o número "com ação" conta só quem pede ação (em 01/12: 2.580 incluíam 1.036 inativos fora da lista de contato e 294 parados; ~1.250 de fato) e o texto separa os grupos; (2) cliente grande com queda forte em 12 meses não sai como "Manter, risco 1%" (Raízen: maior cliente, −44%); (3) cliente zerado há ≥ 3 meses depois de volume relevante não é "Não recorrente ativo" (Cosan: 58 mil amostras/ano, zerada desde jul/26, "em out/26 mandou até 1 amostra"); (4) os 681 de "risco alto de parar" são conferidos contra a regra e o número aparece com o critério. Regras sem número fixo de cliente; testes com casos sintéticos iguais aos três exemplos.
- **Prompt:**
```text
Tarefa T130 do BACKLOG.md. Leia AGENTS.md, docs_fabric/33 §9 e os itens de "Ações sugeridas" em docs_fabric/13 §3 "Auditoria da rodada de 01/12 19:49". Ajuste src/serving/resumo_cliente.py (e a classificação/risco onde necessário) para que a contagem "com ação", a ação da Raízen e a classe da Cosan reflitam a queda real; use data/resultados/resultados_0112_1949/resumo_cliente.parquet para conferir. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T131 · Versão da rodada: manifesto, cortes iguais e backtest do mesmo corte
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T116
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/manifesto.py, src/serving/gold.py, src/serving/contrato.py, scripts/conferir_saida.py, tests/test_t131_manifesto.py, docs_fabric/31_notebooks_sem_semantico_e_pipelines.md
- **Doc:** docs_fabric/31, docs_fabric/14 §3
- **Pronto:** (1) cada rodada grava `saida/manifesto.json` (data_corte, data_leitura, hora de geração, notebook e, por tabela, linhas, corte e hash); (2) `alertas`, `cobertura_calibrada` e `pendencias_cadastro` ganham `data_corte`; (3) `conferir_saida.py --fabric PASTA` reprova quando os cortes divergem ou o `backtest_metricas` é de corte anterior (em 01/12 estava em 01/11), e avisa que a comparação com `--local` é de outra rodada em vez de marcar REVISAR em tudo; (4) o doc 31 diz em que pipeline e com que frequência o backtest (`als_52`) roda, para o corte dele acompanhar o mensal. Testes.
- **Prompt:**
```text
Tarefa T131 do BACKLOG.md. Leia AGENTS.md, src/serving/gold.py, scripts/conferir_saida.py e docs_fabric/31. Crie o manifesto da rodada, ponha data_corte nas três saídas que não têm e faça o conferir_saida reprovar cortes divergentes (teste com data/resultados/resultados_0112_1949: deve acusar backtest_metricas de 01/11). Atualize o 31 com a frequência do backtest. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T132 · Faixas p10–p90 que abrem com o horizonte em todos os níveis
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T127, T128
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/models/calibracao.py, src/models/hierarquia.py, src/pipeline/backtest_fabric.py, src/serving/relatorio.py, src/serving/relatorio_executivo.py, tests/test_t132_faixas.py
- **Doc:** docs_fabric/05, docs_fabric/14 §3
- **Pronto:** do 7º ao 12º mês o cliente não fica com p10 ≈ 0 e p90 inflado (em 01/12: soma dos p10 ~1,4 mil/mês e dos p90 ~234 mil/mês), o segmento tem p10/p90 (hoje p10 = p50 = p90 de jun/27 em diante) e o total usa fatores por horizonte em vez de 0,79/1,09 fixos; a cobertura no backtest fica perto de 80% (G5 falhava em 233/396 linhas). Testes com resíduos sintéticos crescendo com o horizonte. Achado do backtest rodado em 02/12: a calibração do cliente passa do ponto, de 89,9–91,9% de cobertura antes para 53,5–55,4% depois, com alvo de 80% (`calibracao.fatores` aperta demais). O segmento fica em 79,6% em todo horizonte e o total em 77,8% (horizonte 0). O backtest só mede h1–h6, então sem medir h7–h12 não há como calibrar a segunda metade do ano.
- **Prompt:**
```text
Tarefa T132 do BACKLOG.md. Leia AGENTS.md, docs_fabric/05, src/models/calibracao.py e o item "Faixas por cliente degeneradas" em docs_fabric/13 §3 "Auditoria da rodada de 01/12 19:49". Faça as faixas dos três níveis abrirem com o horizonte até 12 meses e meça a cobertura no backtest (rode sozinho, 16 GB). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T133 · Consumo: "não capturado", potencial por filtro, alertas e borda de 20%
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T128
- **Ambiente:** offline
- **Dificuldade:** media
- **Toca:** src/serving/relatorio.py, src/serving/relatorio_texto.py, src/serving/relatorio_executivo.py, src/serving/relatorio_executivo_js.py, src/models/potencial.py, src/pipeline/views.py, tests/test_t133_consumo_menores.py
- **Doc:** docs_fabric/10, docs_fabric/14 §2
- **Pronto:** (1) "não capturado" tem uma definição só no texto e nas fatias (em 01/12: 348,9 mil = soma das diferenças positivas por cliente; o texto dizia "82% → 348,9 mil", mas 1,08 mi − 889,5 mil ≈ 192 mil; as fatias Sugar cane 40% / sem_segmento 31% eram sobre ~252 mil por segmento); (2) a linha de potencial do executivo é a mesma com filtro por segmento (~90 mil constante) e por cliente (69→90 mil), ou o rótulo explica a diferença; (3) a tabela de alertas por segmento diz "10 maiores" quando corta; (4) a regra de queda > 20% é conferida na borda (VALE DO VERDÃO −20,6% em out/26 ficou fora) e o arredondamento é documentado. Testes.
- **Prompt:**
```text
Tarefa T133 do BACKLOG.md. Leia AGENTS.md e os itens "Não capturado", "linha de potencial", "alertas por segmento" e "VALE DO VERDÃO" em docs_fabric/13 §3 "Auditoria da rodada de 01/12 19:49". Corrija definição, rótulos e a borda da regra de alertas; confira com data/resultados/resultados_0112_1949 (pct_achieved, alertas). Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T134 · Referências externas e artefatos para fechar a auditoria
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/18_passo_a_passo_rafael.md
- **Doc:** docs_fabric/13 §5
- **Pronto:** pedidos enviados e recebidos: `medidas_vendas.parquet` e `medidas_diario.parquet` da rodada; log do `als_kpi_completo` (curva e fator por mês); `backtest_metricas` recalculado no corte 01/12 (com o ingênuo sazonal); relatórios do corte 01/11 e diários para comparar previsto × realizado de out/nov; faturamento mensal do Protheus ou número do financeiro (validar R$ 83,33 mi em 12 meses); planilha oficial do Forecast 27; exportação das oportunidades do Zoho; total mensal de amostras de um relatório do S360 (validar 2,78 mi). Depois de T126–T133: regerar o pacote (`python scripts/fabric_colar.py`), o Rafael recola mensal e diário, roda e confere com `python scripts/conferir_saida.py --fabric PASTA` e `--html PASTA`. Dispensada nesta fase (usuário, 02/12): o projeto foi prorrogado e só a primeira implantação importa; validações externas ficam para depois.
- **Prompt:**
```text
Tarefa T134 do BACKLOG.md. Leia AGENTS.md e docs_fabric/18. Prepare (sem enviar) o texto do pedido ao Caio e ao financeiro com a lista do campo Pronto e o passo a passo da recolagem depois de T126–T133.
```

### T135 · Backtest com os segmentos unificados e régua de segmento revista
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T127
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/pipeline/backtest_fabric.py, src/backtest/, tests/test_t135_backtest_segmentos.py
- **Doc:** docs_fabric/05, docs_fabric/14 §3
- **Pronto:** (1) o `backtest_metricas` usa os rótulos unificados da T115 (`potencial.normalizar_segmento`); hoje ainda traz "Mid Stream" × "Mid-stream" e "Extraction (Up-stream)" × "Extraction Up Stream", nos cortes de 01/11 e de 02/12; (2) o técnico explica por que o segmento ficou na média de 12 meses (WAPE 20–24%) se o LightGBM erra menos em todos os horizontes (17–22%): o motivo é o viés, e o texto passa a dar o viés de cada um; e explica por que a régua do cliente (média de 3 meses) é diferente da do segmento (média de 12); (3) o ingênuo sazonal puro é o pior nos dois níveis (cliente 56–61%, segmento 25–26%), e o 05 registra isso como evidência de que a sazonalidade da T127 entra como índice sobre o nível, não como repetição do ano anterior. Testes.
- **Prompt:**
```text
Tarefa T135 do BACKLOG.md. Leia AGENTS.md, docs_fabric/05 e src/pipeline/backtest_fabric.py. Aplique normalizar_segmento no backtest, explique no técnico a rejeição do LightGBM no segmento (G3 + viés) e as réguas diferentes por nível, e registre no 05 o resultado do ingênuo sazonal. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T136 · Relatórios em português claro, sem estrangeirismo nem jargão
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T128, T129, T132, T133
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/serving/relatorio.py, src/serving/relatorio_texto.py, src/serving/relatorio_html.py, src/serving/relatorio_executivo.py, src/serving/relatorio_executivo_js.py, src/serving/relatorio_vendas.py, src/serving/relatorio_backtest.py, src/serving/avisos.py, src/serving/viz_als.py, scripts/conferir_saida.py, tests/test_t136_linguagem.py
- **Doc:** docs_fabric/26 §1–§3, docs_fabric/19 §4
- **Pronto:** pedido do usuário (02/12): os 4 HTML ficam mais objetivos e entendíveis por quem não é da área de dados. (1) Sem estrangeirismo no texto, nos rótulos, nos cartões e nos cabeçalhos de tabela. Contagem nos HTML de 01/12: "Achieved" 28×, "churn" 6×, "Forecast" 8×, "backtest" 8×, "benchmark" 4×, "top 10" 6×, "lgbm/LightGBM" 4×, "gap". Troque por termos em português: "% do potencial atingido", "clientes perdidos", "previsão", "teste no passado", "referência", "10 maiores", "modelo de aprendizado de máquina", "diferença". Nome de produto ou de planilha oficial só uma vez, entre parênteses, por exemplo "planilha do Forecast 27". (2) Sem jargão técnico nos executivos: "p10/p50/p90" vira "cenário baixo / provável / alto" ou "faixa provável"; WAPE, G3/G4/G5, D3, H1, "quantil", "horizonte", "gate", "nivel" e "sem_segmento" saem ou viram frase ("erro médio de X%", "previsão para os próximos N meses", "clientes sem segmento"). No técnico, cada sigla é explicada na primeira vez e o detalhe técnico fica no apêndice. (3) Frases curtas: número primeiro, depois o que significa e o que fazer. Corte frase repetida e ressalva que não muda a decisão. (4) Rótulos iguais nos 4 relatórios: um glossário único em código, usado por todos, com teste. (5) `conferir_saida.py --html` ganha a checagem `estrangeirismo`, com a lista de termos proibidos fora do glossário, e reprova os HTML de 01/12. Os números não mudam: teste que gera os relatórios antes e depois e compara os valores.
- **Prompt:**
```text
Tarefa T136 do BACKLOG.md. Leia AGENTS.md, docs_fabric/19 §4 e docs_fabric/26 §1–§3. Reescreva os textos, rótulos, cartões e cabeçalhos dos 4 relatórios (consumo e vendas, técnico e executivo) em português claro e objetivo, sem estrangeirismo (Achieved, churn, Forecast, backtest, benchmark, top 10, gap, lgbm) e, nos executivos, sem jargão (p10/p50/p90, WAPE, G4/G5, D3, H1, quantil, horizonte, sem_segmento), com um glossário único em código. Acrescente ao conferir_saida.py --html a checagem de estrangeirismo e teste com data/resultados/resultados_0112_1949. Os números não podem mudar. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T137 · Nome do S360 para cliente sem ponte com o Zoho (clientes de fora do Brasil)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/pipeline/dev.py, src/serving/pendencias_cadastro.py, tests/test_dev.py, tests/test_pendencias_cadastro.py
- **Doc:** docs_fabric/15 §9, docs_fabric/04, docs_fabric/13 §3
- **Pronto:** pedido do usuário (02/12): 999 dos 1.036 clientes `s360:` são de laboratórios de fora do Brasil e aparecem só pelo código, porque o nome vem só do Zoho. (1) `v_als_src_cliente` passa a ler `COALESCE(NULLIF(TRIM(razao_social), ''), NULLIF(TRIM(nome), ''))` da `bronze_s360.cliente`. (2) Em `series_mensais`, uma entidade `s360:` sem nome do Zoho usa esse nome. O ID continua sendo a chave. (3) As pendências de cadastro continuam listando esses clientes como "sem ponte com o Zoho", agora com o nome do S360. (4) Os números não mudam: teste com antes e depois. Conferir antes, com a consulta do 15 §9, quanto do nome está preenchido por país.
- **Prompt:**
```text
Tarefa T137 do BACKLOG.md. Leia AGENTS.md e docs_fabric/15 §9. Faça o cliente `s360:<id>` (sem ponte com o Zoho) mostrar o nome do S360 (razao_social, senão nome, da bronze_s360.cliente) em vez do código, sem mudar chave nem números. A pendência "só pelo ID" vira "sem ponte com o Zoho" com nome. Testes primeiro. Siga a "Regra de pronto" do BACKLOG.md.
```

### T138 · Laboratório e país inferidos por outras tabelas (vendas sem laboratório)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** média
- **Toca:** src/pipeline/laboratorio.py, src/pipeline/dev.py, tests/test_laboratorio.py
- **Doc:** docs_fabric/36 §3, docs_fabric/04, docs_fabric/13 §2
- **Pronto:** pedido do usuário (02/12): 14% da previsão de vendas sem país e 15% sem laboratório (R$ 906 mil/mês), porque o laboratório vem só de `amostra.laboratorio_id`. (1) Medir no Fabric quanto cada fonte cobre: `recebimento_amostra(_amostra).laboratorio_id`, laboratório mais usado do cliente em qualquer período, `cliente.operacao_id`, `zoho.accounts.billing_country`/`cod_pais_totvs`, `filial` do Protheus (com tabela filial → laboratório do Caio), `usuario.laboratorio_padrao_id`. (2) Preencher nessa ordem, com coluna `origem_laboratorio` (medido/inferido). (3) Totais sem filtro não mudam; teste antes e depois. Nota: espera a decisão do Caio, 36 §4, itens 1–2; o executor não a dispara. Decisão do usuário (02/12): quando falta informação numa tabela, achar em outra; alguns laboratórios têm bancos próprios, então as vendas são previstas com o lakehouse e os outros bancos a que o usuário tem acesso. Sem esperar o Caio; marcar `origem_laboratorio` (medido/inferido). Os bancos extras exigem o usuário informar acesso e rodar a medição. Atualização (usuário, 02/12): não haverá acesso aos bancos próprios dos laboratórios; usar só o que já está disponível (lakehouse, S360, Zoho, Protheus). Sem pendência de acesso.
- **Prompt:**
```text
Tarefa T138 do BACKLOG.md. Leia AGENTS.md e docs_fabric/36 §3, docs_fabric/04, docs_fabric/13 §2. Laboratório e país inferidos por outras tabelas (vendas sem laboratório). Critério de pronto: pedido do usuário (02/12): 14% da previsão de vendas sem país e 15% sem laboratório (R$ 906 mil/mês), porque o laboratório vem só de `amostra.laboratorio_id`. (1) Medir no Fabric quanto cada fonte cobre: `recebimento_amostra(_amostra).laboratorio_id`, laboratório mais usado do cliente em qualquer período, `cliente.operacao_id`, `zoho.accounts.billing_country`/`cod_pais_totvs`, `filial` do Protheus (com tabela filial → laboratório do Caio), `usuario.laboratorio_padrao_id`. (2) Preencher nessa ordem, com coluna `origem_laboratorio` (medido/inferido). (3) Totais sem filtro não mudam; teste antes e depois. Siga a "Regra de pronto" do BACKLOG.md.
```

### T139 · Rascunho de previsão + aderência por cliente/família/compartimento (Icaro)
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** média
- **Toca:** docs_fabric/37
- **Doc:** docs_fabric/37 §1–§3, docs_fabric/13 §1–§2
- **Pronto:** reunião de 02/12 (pós-entrega). Rascunho apresentado ao grupo com previsão 3/12 meses e aderência nos 3 níveis (37 §3). Nota: Icaro conduz; repositório apoia com consumo Real/Potencial e M4.
- **Prompt:**
```text
Tarefa T139 do BACKLOG.md. Leia AGENTS.md e docs_fabric/37 §1–§3, docs_fabric/13 §1–§2. Rascunho de previsão + aderência por cliente/família/compartimento (Icaro). Critério de pronto: reunião de 02/12 (pós-entrega). Rascunho apresentado ao grupo com previsão 3/12 meses e aderência nos 3 níveis (37 §3). Siga a "Regra de pronto" do BACKLOG.md.
```

### T140 · Planilha de frequência de coleta da Bianca (Caio solicita)
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** média
- **Toca:** docs_fabric/37
- **Doc:** docs_fabric/37 §1–§3, docs_fabric/13 §1–§2
- **Pronto:** reunião de 02/12 (pós-entrega). Planilha recebida, perfilada no doc 04 e frequência por família disponível para T141. Seguir sem a planilha (usuário, 02/12): ela é lida em `Raio X.docx` (ata de 01/12, fora do git) e o usuário ainda precisa de acesso à planilha. **Recebida em 05/12/2026:** `Calculadora de amostras v9 - horimetros preventiva - maio.2026 (1).xlsx` (Bianca; mesmas 4 abas da v8, com os intervalos de coleta atualizados). As famílias citadas na reunião (colhedora de cana, caminhão, trator, colhedora de algodão) são as da aba AGRO; perfil e diferenças contra a v8 em docs_fabric/38. A identificação com a planilha pedida pelo Caio é inferência a confirmar na T150.
- **Prompt:**
```text
Tarefa T140 do BACKLOG.md. Leia AGENTS.md e docs_fabric/37 §1–§3, docs_fabric/13 §1–§2. Planilha de frequência de coleta da Bianca (Caio solicita). Critério de pronto: reunião de 02/12 (pós-entrega). Planilha recebida, perfilada no doc 04 e frequência por família disponível para T141. Siga a "Regra de pronto" do BACKLOG.md.
```

### T141 · Regras de churn por compartimento/equipamento com frequência, segmento e sazonalidade
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T142
- **Ambiente:** humano
- **Dificuldade:** média
- **Toca:** docs_fabric/37
- **Doc:** docs_fabric/37 §1–§3, docs_fabric/13 §1–§2
- **Pronto:** reunião de 02/12 (pós-entrega). Regra documentada no 13 §1 e aplicada ao M4; cliente sazonal não vira churn; 'sem primeiro envio' separado (37 R3/R4). Nota: depende de T140 e T142. T140 saiu das dependências (seguir sem a planilha da Bianca). Desde 05/12 a frequência por família/compartimento (intervalo em horas) e os meses de uso por ano (sazonalidade) estão na Calculadora v9 ([38](docs_fabric/38_calculadora_v9_bianca.md)); a T148 os transforma em tabela de apoio para esta regra. Insumos novos (08/12, [38](docs_fabric/38_calculadora_v9_bianca.md) §4): a T156 traz o índice de sazonalidade por segmento medido no consumo real (cana-de-açúcar é o único fortemente sazonal: dez–mar em 43–60% da média) e a T154 o de-para família da Calculadora × `familia_equipamento_id`; sem a T154 a regra vale por segmento, não por família.
- **Prompt:**
```text
Tarefa T141 do BACKLOG.md. Leia AGENTS.md e docs_fabric/37 §1–§3, docs_fabric/13 §1–§2. Regras de churn por compartimento/equipamento com frequência, segmento e sazonalidade. Critério de pronto: reunião de 02/12 (pós-entrega). Regra documentada no 13 §1 e aplicada ao M4; cliente sazonal não vira churn; 'sem primeiro envio' separado (37 R3/R4). Siga a "Regra de pronto" do BACKLOG.md.
```

### T142 · Alinhar setor/segmento Zoho × S360 (Diego)
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/pipeline/segmento_alinhamento.py, notebooks/50_dev/als_58_alinhamento_segmento.py, tests/test_segmento_alinhamento.py, docs_fabric/37
- **Doc:** docs_fabric/37 §1–§3, docs_fabric/13 §1–§2
- **Pronto:** Decisão do usuário (02/12): o alinhamento de setor/segmento Zoho × S360 é feito por queries nos notebooks, relacionando as tabelas (sem esperar o saneamento do Diego). Notebook novo com as queries que ligam Zoho (accounts) e S360 (cliente) pela ponte existente, mostram a cobertura de segmento antes/depois, os conflitos (Zoho × S360 diferentes) e usam o Zoho como fonte quando o S360 está vazio ou antigo, priorizando clientes antigos; resultado em saida/ e no 37. Código testado offline; o usuário roda no Fabric (colagem).
- **Prompt:**
```text
Tarefa T142 do BACKLOG.md. Leia AGENTS.md, docs_fabric/37 §1–§3, docs_fabric/15 §9, docs_fabric/08 e src/pipeline/laboratorio.py. Crie o notebook als_58_alinhamento_segmento (padrão dos als_5x, saída em Files/als_oilmodel/saida/) e o módulo src/pipeline/segmento_alinhamento.py: relacione por query as tabelas do Zoho e do S360 (ponte já existente), meça a cobertura de segmento antes e depois, liste os conflitos e use o segmento do Zoho onde o do S360 falta, com coluna de origem (zoho/s360/conflito). Priorize clientes antigos (maior volume 12m). Não grave tabela permanente fora do prefixo als_fc_*. Testes primeiro, com dados sintéticos e data/resultados/resultados_0112_1949. Registre no 37 e no 13. Siga a "Regra de pronto" do BACKLOG.md.
```

### T143 · Piloto de aderência hierárquica (compartimentos coletados ÷ cadastrados)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T141
- **Ambiente:** fabric
- **Dificuldade:** média
- **Toca:** docs_fabric/37
- **Doc:** docs_fabric/37 §1–§3, docs_fabric/13 §1–§2
- **Pronto:** reunião de 02/12 (pós-entrega). Grupo-piloto escolhido; medida em medidas.py e tabela als_fc_*; resultado apresentado (37 R2).
- **Prompt:**
```text
Tarefa T143 do BACKLOG.md. Leia AGENTS.md e docs_fabric/37 §1–§3, docs_fabric/13 §1–§2. Piloto de aderência hierárquica (compartimentos coletados ÷ cadastrados). Critério de pronto: reunião de 02/12 (pós-entrega). Grupo-piloto escolhido; medida em medidas.py e tabela als_fc_*; resultado apresentado (37 R2). Siga a "Regra de pronto" do BACKLOG.md.
```

### T144 · Alertas automáticos de queda e compartimento não monitorado para CRM/S360
- **Status:** done
- **Papel:** @engenheiro-ia
- **Depende:** T141, T143
- **Ambiente:** humano
- **Dificuldade:** média
- **Toca:** docs_fabric/37
- **Doc:** docs_fabric/37 §1–§3, docs_fabric/13 §1–§2
- **Pronto:** reunião de 02/12 (pós-entrega). Desenho dos alertas por exceção, destino (CRM ao abrir a conta) e ROI rotulado como estimativa (37 R5/R6). Nota: depende de T141 e T143.
- **Prompt:**
```text
Tarefa T144 do BACKLOG.md. Leia AGENTS.md e docs_fabric/37 §1–§3, docs_fabric/13 §1–§2. Alertas automáticos de queda e compartimento não monitorado para CRM/S360. Critério de pronto: reunião de 02/12 (pós-entrega). Desenho dos alertas por exceção, destino (CRM ao abrir a conta) e ROI rotulado como estimativa (37 R5/R6). Siga a "Regra de pronto" do BACKLOG.md.
```

### T145 · Onboarding de clientes que compraram e não enviaram (Max)
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** alta
- **Toca:** src/serving/sem_primeiro_envio.py, notebooks/50_dev/als_59_sem_primeiro_envio.py, tests/test_sem_primeiro_envio.py
- **Doc:** docs_fabric/37 §1–§3, docs_fabric/13 §1–§2
- **Pronto:** Decisão do usuário (02/12): criar a exploração dos clientes que compraram e não enviaram ('sem primeiro envio', 37 R4) como HTML autocontido para o Max, com botões para baixar em XLSX e em PDF. Filtros por segmento, país e laboratório; ordenação por valor comprado. Rótulo próprio, separado de churn.
- **Prompt:**
```text
Tarefa T145 do BACKLOG.md. Leia AGENTS.md, docs_fabric/37 R4, docs_fabric/26 e src/serving/layout_als.py. Crie src/serving/sem_primeiro_envio.py e o notebook als_59_sem_primeiro_envio: lista de clientes com compra (vendas/Protheus) e zero amostras enviadas (cadastro, data da 1ª compra, valor e itens comprados, segmento, país, laboratório, vendedor se existir), em português claro. Saída: um HTML autocontido no layout ALS (sem internet) com tabela filtrável e ordenável e dois botões: Baixar XLSX (arquivo gerado na rodada e embutido em base64; use openpyxl) e Baixar PDF (impressão da tabela filtrada com CSS de impressão, ou PDF embutido). Grave em saida/relatorios/sem_primeiro_envio.html. Não versionar dados reais. Testes primeiro, com dados sintéticos; teste que o HTML contém os dois botões e que o XLSX embutido abre. Siga a "Regra de pronto" do BACKLOG.md.
```

### T146 · Célula do manifesto (T131) falhando no `als_kpi_mensal` do Fabric
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** scripts/fabric_bundle.py, src/serving/manifesto.py, notebooks/50_dev/als_51_views_saida.py, tests/test_fabric_colar.py, tests/test_t131_manifesto.py
- **Doc:** docs_fabric/14 §3, docs_fabric/13 §3
- **Pronto:** 02/12 17:44: a célula `from src.serving import manifesto` falhou no Fabric (ModuleNotFoundError: o `fecho` do pacote só seguia raízes fixas, não os imports das células). O fecho passa a incluir os imports `src.*` dos notebooks; teste garante que todo import das células está embutido; manifesto tolera célula não hashável e data inválida. Recolar o `als_kpi_mensal` (fabric_mesclar). Na mesma revisão: `_kpi` aceita várias linhas de apoio (a T129 chamava com 5 argumentos e o relatório de vendas quebrava: TypeError) e a tabela de componentes não exige `var_mercado`; a T135 voltou para `todo` (o integrador só tinha commitado os testes).
- **Prompt:**
```text
Tarefa T146 do BACKLOG.md. Leia AGENTS.md e docs_fabric/14 §3. Corrigir a célula do manifesto (T131) no als_kpi_mensal do Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

## Bloco O — Calculadora v9 da Bianca (05/12/2026)

> Planilha nova: intervalos de coleta maiores, logo menos amostras por máquina (250 → 500 h e 1.250 → 1.500 h), potencial das 3 abas −19,5% (14.487 → 11.655 amostras/ano sem diesel). Perfil e diferenças em [docs_fabric/38](docs_fabric/38_calculadora_v9_bianca.md). A planilha e a conversão em texto ficam fora do git (`.gitignore`; repositório público).

### T147 · Calculadora v9: ler, regenerar os specs e travar a diferença contra a v8
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/features/calculadora.py, specs/calculadora_familias.csv, specs/calculadora_compartimentos.csv, tests/test_calculadora.py, tests/conftest.py, scripts/fabric_deploy.py, notebooks/00_validacao/02_engenharia_reversa_planilhas.py, docs_fabric/38
- **Doc:** docs_fabric/38 §1–§3, docs_fabric/14 §1–§2, docs_fabric/04
- **Pronto:** `ler_calculadora` lê a v9 (já lê: 4 abas, 50 blocos, 48 reproduzidos pela regra ⌊horas ÷ intervalo⌋; as 2 divergências são as mesmas da v8: Agro CAMINHÕES e CAMINHÕES CANA "com diesel", planilha 315 e 450 contra 495 da regra) e os specs são regenerados com a coluna `versao` (v8 e v9 lado a lado, sem apagar a v8). O nome do arquivo (v8 em `conftest.py`, `fabric_deploy.py` e no notebook 02) passa a ser parâmetro/descoberta por padrão `Calculadora de amostras v*`, pegando a mais nova. Teste trava os totais da v9 (sem diesel 11.655; com diesel 12.656; 3 por compartimento = os da v8) e o diff contra a v8 (14.487 sem diesel; −19,5%). Planilha e conversão em texto seguem fora do git.
- **Prompt:**
```text
Tarefa T147 do BACKLOG.md. Leia AGENTS.md, docs_fabric/38, src/features/calculadora.py, tests/test_calculadora.py e notebooks/00_validacao/02_engenharia_reversa_planilhas.py. A planilha v9 está na raiz do checkout principal (fora do git; em worktree use o caminho absoluto). Torne o arquivo da Calculadora configurável (padrão: a versão mais nova `Calculadora de amostras v*.xlsx`), regenere specs/calculadora_*.csv com a coluna `versao` mantendo a v8, e escreva testes primeiro: totais da v9 e diff v8→v9 em docs_fabric/38 §1. Investigue as 2 divergências herdadas (Agro CAMINHÕES e CAMINHÕES CANA com diesel) e registre a causa ou deixe como pendência na T150. Não versione a planilha. Siga a "Regra de pronto" do BACKLOG.md.
```

### T148 · Frequência de coleta e meses de uso por família, em tabela de apoio para o churn (insumo da T141)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T147
- **Ambiente:** offline
- **Dificuldade:** média
- **Toca:** specs/frequencia_coleta_familias.csv, src/features/calculadora.py, tests/test_calculadora.py, docs_fabric/38, docs_fabric/37
- **Doc:** docs_fabric/38 §3, docs_fabric/37 R2–R3, docs_fabric/13 §2
- **Pronto:** tabela `specs/frequencia_coleta_familias.csv` (sem dado de cliente) com, por família, compartimento e variante: intervalo de coleta (h), coletas/ano esperadas, horas e meses de uso por ano (sazonalidade: Agro 3 a 12 meses; Florestal 3 a 9) e nº de compartimentos cadastrados (denominador da aderência hierárquica, 37 R2). Casa as famílias da Calculadora (22 em 3 setores, 14 §2) com `equipamento.familia_equipamento_id` do S360 onde `data/` permitir; o que não casar fica listado com motivo. Resumo em 38 §3 e nota no 37 §3: quais famílias têm uso sazonal (a janela de churn de 4/6 meses classifica mal essas, 37 R3) e qual intervalo vale por compartimento. Não altera nenhum relatório.
- **Prompt:**
```text
Tarefa T148 do BACKLOG.md. Leia AGENTS.md, docs_fabric/38 §3, docs_fabric/37 R2–R3 e docs_fabric/14 §2. Com a saída da T147 (specs da v9), gere specs/frequencia_coleta_familias.csv: por família e compartimento, intervalo (h), coletas/ano esperadas, horas/ano, meses de uso/ano e nº de compartimentos cadastrados. Tente o de-para com `familia_equipamento_id` usando data/ (ALS_PASTA_DADOS no worktree); liste o que não casar. Testes primeiro. Registre no 38 §3 e no 37. Siga a "Regra de pronto" do BACKLOG.md.
```

### T149 · Potencial: medir o efeito da v9 (−19,5% no total) antes de mudar qualquer número
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T147
- **Ambiente:** offline
- **Dificuldade:** média
- **Toca:** scripts/medir_potencial_v9.py, tests/test_medir_potencial_v9.py, docs_fabric/38, docs_fabric/13
- **Doc:** docs_fabric/38 §2, docs_fabric/13 §2–§3, docs_fabric/14 §1
- **Pronto:** só medição, sem mudar relatório nem Gold. (1) Comparar a taxa de amostras/ano por família da v9 com a da v8 e com o consumo Real observado por equipamento ativo da mesma família (12 meses, `data/`); dizer em quais famílias o Real passa do que a v9 espera (a v8 já deixava 26% dos clientes com potencial abaixo do realizado). (2) Efeito, em amostras/ano e em R$ (ticket R$ 1.950 × conversão 5%), da queda de 19,6% sobre o Potencial por segmento, na hipótese de o Potencial adotar a Calculadora. (3) Hoje o Potencial vem do Customer Status (valor colado, 1.314 clientes, 1,19 mi amostras/ano) e do benchmark da T16 (`dev.py potencial`): registrar que a v9 **não muda** esses números e que só passa a valer se houver decisão (T150, pergunta 7). Resultado e recomendação em 38 §2 e em 13 §2. **Acréscimo de 08/12 ([38](docs_fabric/38_calculadora_v9_bianca.md) §4):** (4) reportar o efeito também **sem a Escavadeira** (556 máquinas × 2.000 h, 78,5% de toda a queda; sem ela a queda é −27,0%, de 2.255 para 1.647, e não −19,5%); (5) comparar a taxa da planilha (5 a 18 amostras/máquina/ano) com o real medido por equipamento ativo (média 5,44, mediana 2 em 12 meses até set/26); a comparação por família só vale depois da T154, até lá por setor.
- **Prompt:**
```text
Tarefa T149 do BACKLOG.md. Leia AGENTS.md, docs_fabric/38 §2, docs_fabric/14 §1 (R1, Potencial), src/pipeline/dev.py (potencial) e specs/calculadora_familias.csv. Escreva scripts/medir_potencial_v9.py (com teste sintético primeiro) que compara v8 × v9 × Real por família e estima o efeito da queda no Potencial por segmento. Dados reais só em data/ (ALS_PASTA_DADOS no worktree). Não altere relatórios, Gold nem medidas. Registre no 38 §2 e no 13 §2. Siga a "Regra de pronto" do BACKLOG.md.
```

### T150 · Mensagem curta à Bianca e ao Caio sobre a Calculadora v9 (rascunho; não enviar)
- **Status:** done
- **Papel:** @gestor-projetos
- **Depende:** T155
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/38, docs_fabric/13
- **Doc:** docs_fabric/38 §4, docs_fabric/13 §3 e §5
- **Pronto:** refeita em 08/12: as 8 perguntas originais foram feitas antes aos documentos e aos dados ([38](docs_fabric/38_calculadora_v9_bianca.md) §4, tabela "pergunta → resposta achada"). Respondidas pelo repositório e fechadas: ticket R$ 1.950 e conversão 5% (R$ 97,50 por amostra, contra R$ 81,5 a R$ 127 medidos no Protheus; o KPI 2 não usa esses parâmetros), Florestal 12→9 meses (não muda nenhum total; só sazonalidade), "é a planilha da Bianca?" (sim: autoria do arquivo e ata de 01/12) e a causa de 315 × 495 (4 células da planilha). Sobram só: **(1)** por que o MOTOR passou de 250 para 500 h (Agro, Construção/Mineração, Florestal) e a Florestal de 1.250 para 1.500 h, e se vale para todos os clientes ou só para um perfil (óleo, equipamento novo); **(2)** a Escavadeira de 556 máquinas × 2.000 h é frota real ou exemplo? Ela é 99,6% de Construção/Mineração e **78,5% de toda a queda** (sem ela a queda é −27,0%, não −19,5%); **(3)** pedido, não pergunta: corrigir na aba AGRO as células AF34, AF38 e AF39 (0 digitado no lugar da fórmula) e AJ29 (`=AJ10`, que copia o total sem diesel) e preencher meses, horas ou km das famílias com volume (Escavadeira, caminhões; 70 linhas sem uso informado); **(4)** ao Caio: confirmar a recomendação (a Calculadora vira referência de frequência para churn e aderência; o Potencial segue Customer Status + T16 até existir o de-para de família, T154) e dizer se existe tabela com o nome da família além do que o S360 já tem. Opcional, uma linha: há outro estudo de frequência além desta planilha? Texto curto, em português claro, com os números da T155 (rascunho para o usuário enviar; o agente não envia). Registrar no 13 §3 as respostas já achadas e tirar do §5 as perguntas respondidas; as respostas da Bianca e do Caio entram no 13 §5 quando o usuário trouxer. Só depois a T149 vira recomendação.
- **Prompt:**
```text
Tarefa T150 do BACKLOG.md. Leia AGENTS.md e docs_fabric/38 §4 (tabela "pergunta → resposta achada") e o resultado da T155. Redija (sem enviar) a mensagem curta à Bianca e ao Caio com as 4 questões do campo Pronto (duas perguntas à Bianca, um pedido de correção de 4 células e uma confirmação ao Caio), em português claro, com os números corrigidos da T155. Registre no 13 §3 as respostas que o repositório já deu (ticket × R$ por amostra, autoria da planilha, sem Escavadeira −27,0%, cana única sazonal) e tire do §5 as perguntas respondidas. Registre as respostas do usuário no 13 §5 quando ele trouxer. Siga a "Regra de pronto" do BACKLOG.md.
```

### T151 · Consumo: churn por segmento nos relatórios técnico e executivo
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** média
- **Toca:** src/serving/relatorio.py, src/serving/relatorio_texto.py, src/serving/relatorio_executivo.py, src/serving/relatorio_executivo_js.py, src/serving/glossario.py, tests/
- **Doc:** docs_fabric/26 §1–§3, docs_fabric/33, docs_fabric/13 §3
- **Pronto:** hoje o consumo só mostra o churn como uma contagem de clientes com risco alto (frase em `relatorio_texto.py`) e como classe/ação por cliente no executivo; a tabela de segmentos não tem churn. (1) Técnico e executivo ganham, por segmento, nº de clientes perdidos (classe churn) e em risco alto (M4, prob ≥ 0,5), amostras/ano perdidas (realizado 12m anterior dos clientes perdidos) e % do segmento, com os mesmos números nos dois relatórios e respondendo aos filtros do executivo (país, laboratório, classe, porte). (2) Cliente 'sem primeiro envio' (37 R4) e cliente sazonal (37 R3) ficam fora do churn, com rótulo próprio. (3) Texto em português claro (T136), termos no glossário único; `conferir_saida.py --html` continua verde. (4) Os números dos demais cartões não mudam (teste antes/depois).
- **Prompt:**
```text
Tarefa T151 do BACKLOG.md. Leia AGENTS.md, docs_fabric/26 §1–§3, docs_fabric/33 e docs_fabric/37 R1–R4. Acrescente churn por segmento (clientes perdidos, em risco alto, amostras/ano perdidas e % do segmento) à tabela de segmentos do relatório técnico (src/serving/relatorio.py) e ao executivo (relatorio_executivo.py/_js.py), a partir de resumo_cliente (classe, prob_churn_3m, realizado_12m). Respeite os filtros do executivo, exclua 'sem primeiro envio' e sazonais, use o glossário (T136). Testes primeiro, com teste de que os demais números não mudam. Siga a "Regra de pronto" do BACKLOG.md.
```

### T152 · Consumo: churn por equipamento/família/compartimento nos relatórios
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T141, T143, T154
- **Ambiente:** fabric
- **Dificuldade:** alta
- **Toca:** src/models/churn.py, src/serving/medidas.py, src/serving/contrato.py, src/serving/relatorio.py, src/serving/relatorio_executivo.py, src/serving/relatorio_executivo_js.py, tests/
- **Doc:** docs_fabric/37 R1–R3, docs_fabric/38 §3, docs_fabric/13 §1–§3, docs_fabric/25
- **Pronto:** nenhum relatório de consumo tem nível de equipamento (só cliente e segmento). Com o cadastro de compartimentos e o de-para de família da T154 (pendência R2 do 14; o dicionário do S360 não tem tabela com o nome da família, então o de-para sai de `modelo`, fabricante e nome do compartimento, validado pela Bianca) e a tabela `specs/frequencia_coleta_familias.csv` (T148): (1) churn progressivo por família, equipamento e compartimento (equipamento que parou, compartimento cortado com o equipamento ainda ativo), com janela por sazonalidade (37 R3); (2) tabela `als_fc_*` nova (D27) e medida em `medidas.py` (aderência hierárquica, 37 R2); (3) seção nos dois relatórios com churn por família e compartimento, ligada ao filtro de segmento; (4) contrato, testes e pacote regerado; execução no Fabric pelo Rafael (doc 17/18).
- **Prompt:**
```text
Tarefa T152 do BACKLOG.md. Leia AGENTS.md, docs_fabric/37, docs_fabric/38 §3, docs_fabric/13 e src/models/churn.py. Com as saídas da T141 e T143, leve o churn progressivo (família → equipamento → compartimento) e a aderência hierárquica para a Gold (tabela als_fc_* nova, medida em medidas.py, contrato) e para uma seção dos relatórios técnico e executivo de consumo, com o filtro de segmento. Testes primeiro. Regere o pacote (scripts/fabric_colar.py); não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T153 · Frequência real de coleta no S360: horas de troca por tipo de compartimento e família (notebook `als_60`)
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** fabric
- **Dificuldade:** média
- **Toca:** notebooks/50_dev/als_60_frequencia_real.py, src/pipeline/frequencia_real.py, scripts/fabric_colar.py, src/pipeline/fabric_bundle.py, tests/test_frequencia_real.py, docs_fabric/38, docs_fabric/04
- **Doc:** docs_fabric/38 §3 e §4, docs_fabric/04, docs_fabric/08 discovery (`amostra`, `compartimento`, `equipamento`, `tipo_compartimento_traducao`)
- **Pronto:** responde com dado o que a Calculadora só afirma (perguntas 1, 2 e 3 do 38 §4). Notebook de **somente leitura** (sem tabela; saída em `Files/als_oilmodel/saida/frequencia_real/`, sem dado de cliente nos arquivos agregados) que mede no S360: **(a)** por tipo de compartimento (nome em português de `tipo_compartimento_traducao`, que a Calculadora chama de MOTOR, TRANSMISSÃO, DIFERENCIAL etc.) e por `familia_equipamento_id`: mediana, quartis e P90 de `amostra.horas_oleo` e do salto de `horimetro_equipado` entre coletas consecutivas do mesmo compartimento, e a parcela das coletas perto de 250 h e de 500 h (diz se a prática real é a v8 ou a v9); **(b)** horas por ano por equipamento (Δ horímetro ÷ Δ dias entre a primeira e a última leitura de 12 meses), mediana e quartis por família (testa as 2.000 h da Escavadeira e preenche as 70 linhas "sem uso informado"); **(c)** nº de equipamentos ativos por família (testa as 556 máquinas); **(d)** lista de `modelo` e `fabricante_equipamento_id` mais frequentes por `familia_equipamento_id` (entrada da T154). Qualidade do horímetro: descartar negativos e ignorar valores acima do percentil 99 (hoje 85 negativos e P99 de 618 mil h, doc 04); só leituras de 12 meses e dos 36 anteriores, com cobertura de `horimetro_equipado` (58% preenchido) e `horas_oleo` (41%) por família. Teste com dados sintéticos (DuckDB) antes. Pacote de colagem `als_kpi_frequencia_real` (`python scripts/fabric_colar.py --todos`); o Rafael cola e roda no Fabric (docs 17/18) e traz os arquivos. Resultado em 38 §3 e §4 e nota no 04.
- **Prompt:**
```text
Tarefa T153 do BACKLOG.md. Leia AGENTS.md, docs_fabric/38 §3 e §4, docs_fabric/04 (horímetro) e o dicionário docs_fabric/08_dicionario_de_dados_discovery.md (tabelas amostra, compartimento, equipamento, tipo_compartimento_traducao). Escreva src/pipeline/frequencia_real.py (pandas puro, com testes sintéticos primeiro) e o notebook notebooks/50_dev/als_60_frequencia_real.py, somente leitura, que calcula por tipo de compartimento e por família: horas_oleo e salto do horímetro entre coletas, parcela perto de 250 h e 500 h, horas por ano por equipamento, equipamentos ativos e os modelos mais frequentes. Descarte negativos e valores acima do P99. Saída só em Files/als_oilmodel/saida/frequencia_real/. Use o padrão dos notebooks als_58 e als_59 e o pacote de colagem (scripts/fabric_colar.py). Não execute no Fabric. Siga a "Regra de pronto" do BACKLOG.md.
```

### T154 · De-para da família da Calculadora com `familia_equipamento_id` do S360
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T153
- **Ambiente:** offline
- **Dificuldade:** média
- **Toca:** src/features/calculadora.py, src/models/churn.py, scripts/gerar_familia_de_para.py, scripts/fabric_bundle.py, specs/familia_de_para.csv, specs/frequencia_coleta_familias.csv, tests/test_calculadora.py, tests/test_churn_progressivo.py, docs_fabric/38, docs_fabric/14
- **Doc:** docs_fabric/38 §3.1, docs_fabric/14 §2 (pendência R2), docs_fabric/37 R2
- **Pronto:** `data/` e o dicionário do S360 não têm tabela com o nome da família (só `familia_equipamento_id`, 515 valores), por isso a T148 deixou as 345 linhas `sem_de_para`. Com a saída da T153 (modelos e fabricantes mais frequentes por família e nomes de compartimento), propor o de-para das 22 famílias da Calculadora: regra por palavra no `modelo` (ex.: "ESCAVADEIRA", "HARVESTER", "COLHEDORA"), conferida pelos compartimentos que a família realmente tem; cada linha com `familia_equipamento_id` (um ou vários), regra usada, equipamentos cobertos, e `confianca` (alta, média, baixa). **Lista de validação para a Bianca** (uma página, só o que não ficou alto). Preenche `familia_equipamento_id` e `de_para` em `specs/frequencia_coleta_familias.csv`; o que não casar fica com motivo. Sem dado de cliente nos arquivos versionados. Libera a T141 por família, a T143 e a T152. Se o `modelo` não bastar, aí sim a pergunta ao Caio (tabela de família do S360). **Fechada em 16/12/2026** com a 1ª rodada da T153 (D63): 21 de 22 famílias pelo código comercial do modelo (17 alta, 3 média, 1 baixa), 36 ids com janela no churn, levadas ao Fabric no parâmetro `janelas_familia` do `als_60_aderencia_hierarquica`; a pergunta ao Caio não foi necessária.
- **Prompt:**
```text
Tarefa T154 do BACKLOG.md. Leia AGENTS.md, docs_fabric/38 §3.1, docs_fabric/14 §2 (pendência R2) e a saída da T153 (arquivos de Files/als_oilmodel/saida/frequencia_real/ trazidos pelo usuário para data/). Com testes primeiro, proponha o de-para das 22 famílias da Calculadora com familia_equipamento_id por palavra no modelo e pelos compartimentos observados; grave specs/familia_de_para.csv (família, ids, regra, equipamentos cobertos, confiança), preencha familia_equipamento_id e de_para em specs/frequencia_coleta_familias.csv (função frequencia_coleta em src/features/calculadora.py) e escreva a lista curta de validação para a Bianca no 38 §3.1. Sem dado de cliente no git. Siga a "Regra de pronto" do BACKLOG.md.
```

### T155 · Calculadora v8 × v9 por compartimento: corrigir o 38 §1 e travar o efeito sem a Escavadeira
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** baixa
- **Toca:** src/features/calculadora.py, specs/calculadora_diff_v8_v9.csv, tests/test_calculadora.py, docs_fabric/38
- **Doc:** docs_fabric/38 §1 e §4, docs_fabric/13 §3
- **Pronto:** o 38 §1 diz que 250→500 h valeu para "motor, hidráulico, transmissão, eixos, reduções" em Construção/Mineração e Agro. O diff por compartimento (blocos alinhados pela ordem dentro da família repetida: Forwarder, Harvester, Trator de pneu; chave aba + família + variante + compartimento + ordem) mostra, sem diesel: Construção/Mineração só **MOTOR** (7 linhas; hidráulico, transmissão e eixos já eram 500 h na v8); Agro MOTOR (10) e 6 linhas (diferenciais, reduções finais, transmissão); Florestal MOTOR (2) e 15 linhas de 1.250→1.500 h (bogies, diferenciais, radiador, caixa divisora); mais 4 linhas com célula vazia numa das versões, a verificar. Gerar `specs/calculadora_diff_v8_v9.csv` (uma linha por compartimento que mudou: setor, família, variante, compartimento, intervalo v8, intervalo v9, coletas v8 e v9) e uma função `diff_versoes()`; corrigir a tabela do 38 §1; acrescentar o efeito **sem a Escavadeira** (v8 2.255 → v9 1.647 amostras/ano, −27,0%; a Escavadeira, 556 máquinas × 2.000 h, responde por −2.224 de −2.832, 78,5%, e por 99,6% de Construção/Mineração) e o efeito por família; registrar que o arquivo v8 ("out/2022") foi salvo pela última vez em 28/08/2026 por Bahia e a v9 em 03/12/2026 (metadados do `.xlsx`; só primeiro nome no doc). Teste trava esses números com a planilha real e com dados sintéticos. Nenhum relatório muda.
- **Prompt:**
```text
Tarefa T155 do BACKLOG.md. Leia AGENTS.md, docs_fabric/38 §1 e §4, src/features/calculadora.py, specs/calculadora_compartimentos.csv e tests/test_calculadora.py. Com testes primeiro, escreva diff_versoes() que alinha v8 e v9 por aba + família + variante + compartimento + ordem (famílias repetidas) e gere specs/calculadora_diff_v8_v9.csv com os compartimentos cujo intervalo mudou (e os 4 com célula vazia numa das versões, explicando). Corrija a tabela do 38 §1 (em Construção/Mineração só o motor mudou), acrescente o efeito sem a Escavadeira (2.255 → 1.647, −27,0%; Escavadeira = 78,5% da queda) e a nota sobre as datas de gravação dos arquivos. Só primeiro nome de pessoas nos docs. Siga a "Regra de pronto" do BACKLOG.md.
```

### T156 · Sazonalidade por segmento no consumo real, cruzada com os meses de uso da Calculadora (insumo da T141)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** T148
- **Ambiente:** offline
- **Dificuldade:** média
- **Toca:** src/features/sazonalidade.py, specs/sazonalidade_segmento.csv, specs/frequencia_coleta_familias.csv, tests/test_sazonalidade.py, docs_fabric/37, docs_fabric/38, docs_fabric/13
- **Doc:** docs_fabric/37 R3, docs_fabric/38 §3.1, docs_fabric/13 §1–§3
- **Pronto:** o 37 R3 pede janela de churn por segmento e sazonalidade; a Calculadora dá meses de uso por família, mas só 22 famílias e com 70 linhas sem informação. O consumo real (base cliente × mês, 36 meses até set/26, `data/`) mostra por segmento o índice mensal (média do mês ÷ média geral), medido em 05/12: **Sugar cane** é o único fortemente sazonal (dez–mar em 43–60% da média; mai–nov em 115–147%, abr em 86%; cerca de um terço das amostras dos 36 meses), coerente com os 9 meses da colhedora de cana; Grains, Construction, Railway etc. ficam entre 70% e 120%. Gerar `specs/sazonalidade_segmento.csv` (segmento, mês, índice, nº de clientes e de amostras; só agregado, sem dado de cliente) e a função `indice_sazonal()`; marcar `sazonal_real` (algum mês abaixo de 70% da média) e cruzar com `sazonal` da Calculadora por setor/segmento (Agro, Florestal, Construção/Mineração), dizendo onde concordam e onde não (grãos: a Calculadora diz 3 a 7 meses de uso para trator, o consumo agregado cai só 14–30% em dez/jan). Regra padrão para o que a planilha não informa: meses vazios = 12 (contínuo) e `sem_uso_informado` nunca vira "não coleta". Resultado no 37 R3 (janela por segmento: o que dá para usar já) e no 13 §3. Não altera relatório nem Gold.
- **Prompt:**
```text
Tarefa T156 do BACKLOG.md. Leia AGENTS.md, docs_fabric/37 R3, docs_fabric/38 §3.1 e specs/frequencia_coleta_familias.csv. Com testes primeiro (série sintética), escreva src/features/sazonalidade.py com indice_sazonal() (índice por segmento e mês a partir de data/base/base_cliente_mes.parquet, 36 meses; ALS_PASTA_DADOS no worktree) e grave specs/sazonalidade_segmento.csv só com agregados. Cruze com os meses de uso da Calculadora, registre onde concordam e onde não, e escreva a regra padrão para meses vazios e linhas sem uso informado. Registre no 37 R3 e no 13 §3. Siga a "Regra de pronto" do BACKLOG.md.
```

### T157 · Relatórios com data e hora no nome e limpeza dos antigos (cópia manual para o SharePoint)
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** média
- **Toca:** notebooks/50_dev/als_56_diario.py, notebooks/50_dev/, src/serving/totais_relatorio.py, scripts/conferir_saida.py, tests/test_arquivar_relatorios.py, docs_fabric/29, docs_fabric/26, docs_fabric/39
- **Doc:** docs_fabric/29 §D.4, docs_fabric/13 §2
- **Pronto:** a cópia diária ao SharePoint é manual (29 §D.4), então cada arquivo precisa mostrar de quando é. (1) Função `arquivar_relatorios(pasta, agora)` em `src/serving/` que grava os 4 HTML de `saida/relatorios/` com carimbo no nome (`consumo_executivo_2026-12-09_0705.html`, hora de São Paulo) e, **só depois de gravar e conferir que os 4 novos existem e não estão vazios**, apaga os carimbados antigos da mesma família (mantém os de hoje). Se a geração falhar no meio, os antigos ficam. (2) Decidir e registrar no 29 §D.4 o que fazer com o link do SharePoint: o carimbo no nome quebra a regra de "mesmo nome para o link não mudar"; proposta: manter também os 4 nomes fixos (sem carimbo) como cópia estável para o link e usar os carimbados só para conferência, ou então carimbar só dentro do cabeçalho e do `<title>`. Escolher uma opção e justificar. (3) Colocar a data e a hora da geração no cabeçalho e no `<title>` de cada relatório, se já não estiver (a data de leitura já aparece no cabeçalho; conferir). (4) `conferir_saida.py` e `totais_relatorio.py` aceitam os nomes com carimbo (hoje esperam os 4 nomes fixos). (5) Atualizar o passo a passo manual do 29 §D.4 (passos 2 a 6) e o 39. Não publica nem executa no Fabric; o pacote vai por colagem (Fase 5c).
- **Prompt:**
```text
Tarefa T157 do BACKLOG.md. Leia AGENTS.md, docs_fabric/29 §D.4, notebooks/50_dev/als_56_diario.py (etapa D5, PASTA_4) e src/serving/totais_relatorio.py (ARQUIVOS). Com testes primeiro (pasta temporária), escreva a função que grava os 4 relatórios com carimbo de data e hora no nome e apaga os carimbados antigos só depois de confirmar que os 4 novos foram gravados. Resolva a tensão com o "mesmo nome para o link do SharePoint não mudar" (manter nome fixo também, ou carimbar só no conteúdo) e registre a escolha no 29 §D.4. Ajuste conferir_saida.py e totais_relatorio.py aos nomes com carimbo e o passo a passo manual. Siga a "Regra de pronto" do BACKLOG.md.
```

## Bloco P — Reunião de validação (14/12) e follow-up (17/12)

### T158 · Realizado out/26: 72.859 × 80.128 da planilha do Bahia (pergunta do Diego)
- **Status:** done
- **Papel:** @analista-dados
- **Depende:** —
- **Ambiente:** fabric
- **Dificuldade:** baixa
- **Toca:** scripts/celula_temporaria.py, data/saida/t158_realizado/, docs_fabric/43, docs_fabric/13
- **Doc:** docs_fabric/43 §2, docs_fabric/13 §3
- **Pronto:** consulta avulsa no `als_kpi_backtest` (D64): out/26 e abr–nov/25 e /26 por data de coleta, entrada, processamento e finalização × laboratório × país. Resultado: a planilha do Bahia é amostra **finalizada em laboratório do Brasil** (erro mensal 0,2% em 2025, 1,2% em 2026; out/26 80.128 × 80.447); o relatório conta pela **data de coleta**, todos os países (83.274) ou Brasil (73.717), só amostras ligadas a equipamento. Os 72.859 do print não foram reproduzidos (leitura anterior). Registrado no 43 §2 e no 13 §3.
- **Prompt:**
```text
Tarefa T158 do BACKLOG.md. Leia AGENTS.md e docs_fabric/43_reuniao_validacao_2026-12-14.md. Para refazer no Fabric: python scripts/celula_temporaria.py notebooks/50_dev/als_61_reuniao_validacao.py --clipboard, colar no fim do als_kpi_backtest, rodar só a célula e apagá-la (D64). Siga a "Regra de pronto" do BACKLOG.md.
```

### T159 · Unidade dentro do cliente (desaglutinar)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** fabric
- **Dificuldade:** média
- **Toca:** src/pipeline/unidades.py, notebooks/50_dev/als_61_reuniao_validacao.py, src/serving/contrato.py, tests/test_unidades.py, docs_fabric/43
- **Doc:** docs_fabric/43 §3
- **Pronto:** uma linha por unidade S360 (cliente_id) dentro da entidade (raiz do CNPJ): amostras 12m, variação, participação, previsão rateada pela participação, meses sem coleta e alerta (unidade parada, queda > 20%). Gold `als_fc_unidades`. Seção do relatório (filtro Unidade) fica para a recolagem, com aprovação.
- **Prompt:**
```text
Tarefa T159 do BACKLOG.md. Leia AGENTS.md e docs_fabric/43_reuniao_validacao_2026-12-14.md. Para refazer no Fabric: python scripts/celula_temporaria.py notebooks/50_dev/als_61_reuniao_validacao.py --clipboard, colar no fim do als_kpi_backtest, rodar só a célula e apagá-la (D64). Siga a "Regra de pronto" do BACKLOG.md.
```

### T160 · Por que erramos: causa do erro por segmento
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** —
- **Ambiente:** offline
- **Dificuldade:** média
- **Toca:** src/serving/diagnostico_erro.py, tests/test_diagnostico_erro.py, docs_fabric/43
- **Doc:** docs_fabric/43 §4, docs_fabric/13 §3
- **Pronto:** o gráfico citado na reunião é potencial atingido (realizado ÷ potencial), não erro da previsão. `diagnostico_erro.causas()` separa potencial mal calibrado, previsão plana em segmento sazonal e dado (segmento misto, poucos clientes). Teste 1 mês à frente dez/25–nov/26: índice sazonal só ganha em Sugar cane (42% → 25%) e Power Plants (25% → 14%); WAPE ponderado 22,2% → 18,2% ligando só nesses dois.
- **Prompt:**
```text
Tarefa T160 do BACKLOG.md. Leia AGENTS.md e docs_fabric/43_reuniao_validacao_2026-12-14.md. Para refazer no Fabric: python scripts/celula_temporaria.py notebooks/50_dev/als_61_reuniao_validacao.py --clipboard, colar no fim do als_kpi_backtest, rodar só a célula e apagá-la (D64). Siga a "Regra de pronto" do BACKLOG.md.
```

### T161 · Segmento pelo plano de análise (terceirização)
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** fabric
- **Dificuldade:** média
- **Toca:** src/pipeline/plano_segmento.py, notebooks/50_dev/als_61_reuniao_validacao.py, tests/test_reativar_plano.py, docs_fabric/43
- **Doc:** docs_fabric/43 §5
- **Pronto:** mapa plano de análise → segmento (pureza ≥ 0,9 alta, ≥ 0,6 média, ≥ 30 amostras) medido nos clientes com segmento confiável; aplicado a Lubricants e sem segmento como `segmento_inferido` (não muda o oficial). Gold `als_fc_plano_segmento`.
- **Prompt:**
```text
Tarefa T161 do BACKLOG.md. Leia AGENTS.md e docs_fabric/43_reuniao_validacao_2026-12-14.md. Para refazer no Fabric: python scripts/celula_temporaria.py notebooks/50_dev/als_61_reuniao_validacao.py --clipboard, colar no fim do als_kpi_backtest, rodar só a célula e apagá-la (D64). Siga a "Regra de pronto" do BACKLOG.md.
```

### T162 · Máquinas a reativar
- **Status:** done
- **Papel:** @especialista-dados
- **Depende:** —
- **Ambiente:** fabric
- **Dificuldade:** média
- **Toca:** src/pipeline/reativar.py, notebooks/50_dev/als_61_reuniao_validacao.py, tests/test_reativar_plano.py, docs_fabric/43
- **Doc:** docs_fabric/43 §6
- **Pronto:** equipamento ativo com até 2 amostras na vida, primeira nos últimos 36 meses e sem coleta há mais que a janela da família (T154; 6 meses sem ela). Marca cliente revenda (≥ 20 máquinas e ≥ 60% de vida curta, ou nome de revenda). Oportunidade = 2 amostras/ano por máquina (conservador). Gold `als_fc_maquinas_reativar` + por cliente.
- **Prompt:**
```text
Tarefa T162 do BACKLOG.md. Leia AGENTS.md e docs_fabric/43_reuniao_validacao_2026-12-14.md. Para refazer no Fabric: python scripts/celula_temporaria.py notebooks/50_dev/als_61_reuniao_validacao.py --clipboard, colar no fim do als_kpi_backtest, rodar só a célula e apagá-la (D64). Siga a "Regra de pronto" do BACKLOG.md.
```

### T163 · KPIs de resultado (antes × depois)
- **Status:** done
- **Papel:** @cientista-dados
- **Depende:** T159, T162
- **Ambiente:** fabric
- **Dificuldade:** média
- **Toca:** src/serving/kpis_resultado.py, src/serving/contrato.py, docs_fabric/43
- **Doc:** docs_fabric/43 §7
- **Pronto:** uma linha por indicador e corte: acerto da previsão, % de segmentos com erro ≤ 20%, potencial atingido, aderência de ativos (meta 85%), equipamentos em perda, clientes parados, máquinas a reativar e reativadas, unidades paradas. Linha de base = corte 01/12/2026. Gold `als_fc_kpis_resultado`.
- **Prompt:**
```text
Tarefa T163 do BACKLOG.md. Leia AGENTS.md e docs_fabric/43_reuniao_validacao_2026-12-14.md. Para refazer no Fabric: python scripts/celula_temporaria.py notebooks/50_dev/als_61_reuniao_validacao.py --clipboard, colar no fim do als_kpi_backtest, rodar só a célula e apagá-la (D64). Siga a "Regra de pronto" do BACKLOG.md.
```

### T164 · Envio pelo conector Microsoft 365
- **Status:** blocked
- **Papel:** @engenheiro-ia
- **Depende:** —
- **Ambiente:** humano
- **Dificuldade:** baixa
- **Toca:** docs_fabric/39, memória
- **Doc:** docs_fabric/39, docs_fabric/43 §8
- **Pronto:** conector lê Teams, e-mail e transcrições, mas não envia: falta a permissão ChatMessage.Send (consentimento do administrador do Microsoft 365 da ALS). Teste de envio ao próprio chat do usuário recusado (FORBIDDEN). Pendente: pedir o consentimento ao TI; até lá o agente deixa o texto pronto e o usuário envia.
- **Prompt:**
```text
Tarefa T164 do BACKLOG.md. Leia AGENTS.md e docs_fabric/43_reuniao_validacao_2026-12-14.md. Para refazer no Fabric: python scripts/celula_temporaria.py notebooks/50_dev/als_61_reuniao_validacao.py --clipboard, colar no fim do als_kpi_backtest, rodar só a célula e apagá-la (D64). Siga a "Regra de pronto" do BACKLOG.md.
```

### T165 · Recolar relatórios com unidade, máquinas a reativar e KPIs; sazonalidade seletiva; reativar no mensal
- **Status:** done
- **Papel:** @engenheiro-software
- **Depende:** T159, T161, T162, T163
- **Ambiente:** fabric
- **Dificuldade:** média
- **Toca:** src/pipeline/dev.py, src/serving/resultado_relatorio.py, src/serving/relatorio_executivo*.py, src/serving/relatorio*.py, notebooks/50_dev/als_50_pre_consultas.py, notebooks/50_dev/als_61_reuniao_validacao.py, scripts/fabric_bundle.py
- **Doc:** docs_fabric/43 §9–§10, docs_fabric/13 D68
- **Pronto:** `als_kpi_mensal` recolado em 17/12 (73 → 84 células: etapa 2b com unidades, máquinas a reativar, plano × segmento e KPIs de resultado gravando a Gold todo mês; índice sazonal só em Sugar cane e Power Plants; seção "Resultado, máquinas a reativar e unidades" no técnico). `als_kpi_diario` recolado (56 → 57 células): o executivo regerado da Gold ganha o filtro Unidade, o bloco de KPIs, a seção de unidades e a de máquinas a reativar. A regra de máquinas a reativar entra em produção antes da validação com Icaro e Diego (pedido do Rafael, 17/12).
- **Prompt:**
```text
Tarefa T165 do BACKLOG.md. Leia AGENTS.md e docs_fabric/43_reuniao_validacao_2026-12-14.md §10. Para recolar: python scripts/fabric_colar.py --producao e aplicar só as células alteradas no als_kpi_mensal e no als_kpi_diario. Siga a "Regra de pronto" do BACKLOG.md.
```
