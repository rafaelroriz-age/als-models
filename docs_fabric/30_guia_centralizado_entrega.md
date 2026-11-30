# 30 · Guia centralizado da entrega (03/12/2026): o que foi feito, o que colar, o que montar no Fabric e a pipeline diária

> **30/11/2026 (D40): §4.4, §4.5, §5 (itens de semântico) e §6 substituídos pelo [31](31_notebooks_sem_semantico_e_pipelines.md)** (sem semânticos; camada de medidas nos notebooks; pipelines `als_pl_mensal` e `als_pl_diaria`). Não rode mais `semantico_pacote.py`.
>
> Documento único de operação. Consolida o [29](29_plano_vigente_entrega_03-12.md) (plano e decisões D38/D39) com o passo a passo de hoje. Quando este guia e o 29 divergirem, vale o 29 (plano) e a decisão mais nova do [13](13_revisao_alinhamento_reuniao_2026-10-21.md).
>
> Marcações: **[F]** verificado no repositório ou na documentação da Microsoft · **[S]** suposição, não testada no tenant · **[C]** depende do Caio.
>
> Escrito em 26/11/2026. Tudo que é código está em commits locais (`26830b4e`, `7c62dea3`, `1fe198fc`, `f384439c`), sem push.

---

## 1. O que está pronto (no repositório)

| Parte | Onde | Estado |
|---|---|---|
| Mensal único (KPI 1 + KPI 2) | `scripts/fabric_bundle.py` → `construir_mensal()` | pronto, 44 células |
| Diário com checagem dos 4 relatórios | `notebooks/50_dev/als_56_diario.py` (etapa D6) | pronto |
| Backtest (sem mudança) | `notebooks/50_dev/als_52_backtest.py` | pronto |
| Pacote de colagem dos 3 notebooks | `python scripts/fabric_colar.py --producao` | pronto, gera `dist/colar/` |
| Schema `ds_forecast` como padrão | notebooks, TMDL, `agente_pacote.py`, testes | pronto |
| Totais de conferência nos 4 HTML | `src/serving/totais_relatorio.py` | pronto |
| Conferência dos 4 HTML na pasta baixada | `python scripts/conferir_saida.py` | pronto |
| Gráficos com Plotly embutido (abrem sem internet) | `src/serving/viz_als.py` | pronto; testado no Edge com rede bloqueada: 24 gráficos no executivo, 9 no técnico [F] |
| Scripts para montar o modelo vazio no navegador | `python scripts/semantico_pacote.py` → `dist/semantico/web/` | pronto; **não testado no tenant** [S] |
| Pacote dos semânticos (TMDL, verificação, conferência, roteiro) | `dist/semantico/` | pronto |

**Testes:** suíte completa com 556 passando antes do último ajuste; após a correção, os testes afetados passaram (84 + 8). Rodar `python -m pytest` antes de colar qualquer código novo [F].

---

## 2. Histórico do que foi feito nesta sessão (26/11/2026)

1. **Plano vigente** escrito e aprovado: [29](29_plano_vigente_entrega_03-12.md) (D38: 3 notebooks, schema `ds_forecast`).
2. **Decisões do Rafael** (D39): schema no `LakehouseOel`; relatórios na forma final; hospedagem no SharePoint decidida depois; gráficos embutidos; o Rafael roda os notebooks.
3. **Tarefas T93–T97** implementadas: mensal único (T93), pacote dos 3 notebooks com `--producao` (T94), roteiro do semântico corrigido (T95), checagem dos 4 HTML (T96), Plotly embutido (T97).
4. **Schema corrigido** para `ds_forecast` em todo o código (o nome no Fabric é só `ds_forecast`, sem prefixo).
5. **Modelo vazio:** o Caio criou `als_consumo` e `als_vendas` vazios; o Rafael monta pelo navegador com os scripts de `dist/semantico/web/` (ver §4.4).
6. **Correção de fato no doc 29:** o `refresh_dataset` já existia no diário; a checagem HTML × Gold não existia e foi criada (T96).

---

## 3. Passo a passo local (antes de colar)

```powershell
cd "...\als-oilmodel"
python -m pytest -q                                   # deve passar
python scripts/fabric_colar.py --producao              # dist/colar/: só os 3 notebooks, schema ds_forecast, gravar_gold = "1"
python scripts/semantico_pacote.py                     # dist/semantico/: TMDL, verificar_gold.py, conferencia_dax.md, roteiro_caio.md, web/
```

Conferir antes de colar:
- `dist/colar/als_kpi_mensal/01_parametros.py` tem `ALS_SCHEMA_GOLD` = `ds_forecast` e `ALS_GRAVAR_GOLD` = `1`.
- `dist/colar/` contém **somente** `als_kpi_mensal`, `als_kpi_diario` e `als_kpi_backtest` (com `--producao` os antigos são removidos).

---

## 4. Passo a passo no Fabric (ordem de execução)

Pré-requisito geral: o notebook tem o **`LakehouseOel` anexado como lakehouse padrão**. Para colar: crie uma célula de código por arquivo, na ordem do nome. Não há célula de texto para colar. O `MANIFESTO.md` de cada pasta lista a ordem.

### 4.0 Conferir o schema
Célula temporária:
```python
print(spark.catalog.databaseExists("ds_forecast"))   # tem de sair True
```
Apague a célula depois. Se sair `False`, o Caio cria o schema vazio em `LakehouseOel` [C].

### 4.1 Backtest (`als_kpi_backtest`), opcional nesta rodada
- Cole as 28 células de `dist/colar/als_kpi_backtest/`. Execute tudo.
- Sucesso: `gravados: [...]` e a tabela de vencedores por nível.
- Não grava tabela. Duração estimada: 1–2 h [S].

### 4.2 Mensal (`als_kpi_mensal`, item `als_kpi_completo`)
- Apague as células antigas do item. Cole as 44 células de `dist/colar/als_kpi_mensal/`. Execute tudo.
- A célula 40 inicia o KPI 2. Se o KPI 2 falhar, rode da célula 40 até o fim, na mesma sessão. Regravar o mesmo corte é seguro.
- Sucesso:
  - `G4 aprovado (todas as saídas): True`;
  - `gold: [...]` com as tabelas de consumo;
  - `gold: [...]` com as tabelas de vendas e `relatório: .../vendas_executivo.html`.
- Duração estimada: 30–60 min [S].

### 4.3 Diário (`als_kpi_diario`)
- Cole as 35 células de `dist/colar/als_kpi_diario/`. Execute tudo.
- Sucesso: última linha `CHECAGEM OK: 4 relatórios regravados...`.
- Esperado antes dos modelos existirem: `semântico ... não atualizado` (aviso, não erro).
- Qualquer outro `aviso:` ou o erro `relatórios não conferem (T96)` é falha: mande o texto.
- Duração estimada: 5–15 min [S].

### 4.4 Modelos semânticos (Caio cria vazios; Rafael monta)

**Pré-requisito:** `verificar_gold.py` (de `dist/semantico/`) imprime **PRONTO** para `als_consumo` e `als_vendas`. Rode numa célula temporária e apague depois.

**Pegar os IDs:** abra o `LakehouseOel`. A URL tem o formato `.../groups/<id-do-workspace>/lakehouses/<id-do-lakehouse>`.

**Montar `als_consumo`:**
1. Abra o modelo vazio → **Abrir modelo de dados** → troque para **Edição**.
2. Abra a **Exibição TMDL (Preview)**.
3. Cole o conteúdo de `dist/semantico/web/als_consumo/1_tabelas_e_medidas.tmdl` numa aba vazia. Com `Ctrl+H`, troque `<id-do-workspace>` e `<id-do-lakehouse>`.
4. **Aplicar.**
5. Numa aba nova, cole `2_relacionamentos.tmdl` → **Aplicar**.
6. **Atualizar** o modelo. Credencial: conta organizacional.

Esperado: 13 tabelas (contando `Medidas`), 17 relacionamentos, 45 medidas.

**Montar `als_vendas`:** o mesmo, com a pasta `web/als_vendas/`. Esperado: 9 tabelas, 4 relacionamentos, 25 medidas.

**Conferir:** rode `dist/semantico/conferencia_dax.md`: cada número do DAX tem de bater com o SELECT da Gold.

**Se falhar:**
| Sintoma | Causa provável | Ação |
|---|---|---|
| Sem modo Edição ou sem Exibição TMDL | licença, permissão de gravação ou preview desligado | pedir ao Caio verificar |
| Erro no **Aplicar** | TMDL com erro de sintaxe ou tabela sem fonte | não corrigir na mão; mandar o texto |
| Erro no **Atualizar** | IDs trocados, ou Gold incompleta | conferir IDs e o `PRONTO` |

Por cautela, aplique primeiro o `als_vendas` (menor). Se ele passar, o do `als_consumo` tende a passar.

### 4.5 Rodar o diário de novo
Com os modelos criados, rode `als_kpi_diario` mais uma vez. Agora deve aparecer `semântico als_consumo: atualização pedida` e o mesmo para `als_vendas`.

### 4.6 Relatórios
- Os 4 arquivos ficam em `Files/als_oilmodel/saida/relatorios/`: `consumo_executivo.html`, `consumo_tecnico.html`, `vendas_executivo.html`, `vendas_tecnico.html`.
- Cada um tem ≈ 5 MB (Plotly embutido).
- Para conferir localmente, baixe a pasta `saida/` (incluindo `relatorios/`) e rode `python scripts/conferir_saida.py`. Ele confere os 4 HTML contra os parquets.
- Hospedagem (SharePoint) **não faz parte deste passo**: depende da decisão de hospedagem ainda aberta (D39).

---

## 5. Aceite (03/12)

- [ ] Schema `ds_forecast` existe e `databaseExists` = `True`.
- [ ] Mensal: `G4 aprovado: True`, `gold: [...]` nas duas partes.
- [ ] Diário: `CHECAGEM OK`.
- [ ] `verificar_gold.py`: `PRONTO` para os dois modelos.
- [ ] `als_consumo` e `als_vendas` abrem com dados; `conferencia_dax.md` bate.
- [ ] Os 4 HTML existem em `saida/relatorios/` com a data de leitura correta.
- [ ] `conferir_saida.py` sai com código 0 na pasta baixada.
- [ ] Ao menos **uma execução agendada** do diário rodou sozinha (§6).

---

## 6. Pipeline diária automatizada no Fabric (para a entrega)

Objetivo: todo dia, depois da carga da Silver, o diário roda sozinho; no dia 1, o mensal roda antes dele. Quem cria o item é o **Caio** (o Rafael não tem licença de criação); o Rafael define o que vai dentro.

### 6.1 Arquitetura

```
Pipeline "als_entrega_diaria" (Data Pipeline, agendado todo dia, horário após a Silver)
  ├─ Se (dia do mês = 01) ──► Notebook: als_kpi_mensal     [só no dia 1]
  ├─ Notebook: als_kpi_diario                               [todo dia; roda depois do mensal, se houver]
  ├─ (quando a hospedagem for decidida) Copiar: Files/.../relatorios/*.html → destino    [pendente, D39]
  └─ Falha em qualquer atividade ──► Outlook: "Mail on failure" para Caio e Rafael
```

Ordem obrigatória: **mensal antes do diário no dia 1**, para o diário copiar o R2 que o mensal acabou de gerar [F, `als_kpi_diario` célula 33].

### 6.2 Passo a passo para o Caio (criar)

1. **Workspace:** o mesmo que contém o `LakehouseOel`.
2. **Novo item → Data pipeline** → nome `als_entrega_diaria`.
3. **Atividade Notebook 1: `als_kpi_diario`**
   - Notebook: `als_kpi_diario` (já com as 35 células, lakehouse padrão `LakehouseOel`).
   - Parâmetros: nenhum. Os valores de produção já estão na célula 01 (gerada com `--producao`).
4. **Atividade Notebook 2: `als_kpi_mensal`** (ligada à atividade 3 por *On success* ou *On completion*, conforme a ordem definida em 6.3).
   - Notebook: `als_kpi_mensal` (renomeado de `als_kpi_completo`, ou o mesmo item).
   - **Condição:** só no dia 1. Atividade **If condition** antes dele, com expressão de data [S: verificar a sintaxe no tenant; a documentação de expressões do pipeline não foi testada aqui]:
     `@equals(formatDateTime(utcNow(),'dd'),'01')` — ajustar ao fuso (utcNow é UTC; Brasília é UTC−3, então o dia 1 às 05:00 de Brasília é 08:00 UTC do dia 1, dentro do mesmo dia).
   - Ordem: **If (dia 1) → mensal → diário**. Fora do dia 1, o If é falso e vai direto ao diário.
   - Simplificação recomendada: duas agendas separadas, em vez de If: `als_kpi_mensal` agendado dia 1 às 05:00 e `als_kpi_diario` diário às 07:00 (ver §6.4). É o caminho mais simples e não depende de expressão.
5. **Atividade de falha:** arraste o "X" (On fail) de cada notebook para uma atividade **Office 365 Outlook → Send an email** (Mail on failure), com destinatários Caio e Rafael. Requer autenticação da conta organizacional do Caio [F, [alertas de pipeline](https://learn.microsoft.com/en-us/fabric/data-factory/create-alerts-for-pipeline-runs)].
6. **Agendamento do pipeline:** Schedule → diário, horário após o fim da carga da Silver (ver §6.5). Fuso: horário de Brasília [S: confirmar o seletor de fuso na tela].
7. **Teste:** **Run** manual uma vez. Acompanhe no Monitor. Só depois ative o agendamento.

### 6.3 Dependência da Silver (decisão do Caio)
- O agendamento é por horário. A pipeline não espera a Silver por evento, a menos que a própria carga da Silver seja um pipeline do Fabric que possa ser encadeado [C].
- Regra prática: agendar com folga de 1–2 h depois do fim da carga.
- Se a Silver atrasar, o diário lê o dia anterior disponível e o relatório mostra a data de leitura.

### 6.4 Alternativa sem pipeline (fallback)
Se não for possível criar a pipeline, o Caio agenda os notebooks direto:
- `als_kpi_diario` → todo dia, após a carga da Silver.
- `als_kpi_mensal` → dia 1, às 05:00 (antes do diário).

Limitação: sem o aviso de falha da pipeline, use as notificações de falha do próprio agendamento do notebook (adicionar destinatários em *Failure notifications*; só para execuções agendadas, só endereços internos) [F, [Job Scheduler](https://learn.microsoft.com/en-us/fabric/fundamentals/job-scheduler)].

### 6.5 Horários propostos (ajustar à carga real)
| Item | Horário | Motivo |
|---|---|---|
| Carga da Silver | fim até ~05:00 | [C] não confirmado |
| Mensal (dia 1) | 05:00 | antes do diário |
| Diário | 07:00 | folga de 1–2 h após a Silver |
| Cópia para hospedagem | logo após o diário | só quando decidida |

### 6.6 Checagem diária (o que o Rafael confere)
- Monitor: a execução do dia está **Concluída**.
- Último log do diário: `CHECAGEM OK`.
- Data de leitura nos 4 HTML = ontem.
- Se o e-mail de falha chegar: a execução falhou. O erro aparece no Monitor; a causa costuma ser a Silver atrasada, uma tabela ausente ou o schema.

### 6.7 Limites conhecidos
- A checagem D6 falha a execução se faltar um HTML ou se os totais divergirem da Gold. Ela **não** impede que o HTML antigo continue no lugar se a execução falhar antes de regravar; por isso a checagem de data (6.6) é obrigatória.
- Durante a execução agendada, o lakehouse é o mesmo da execução manual. Não rode o mensal e o diário ao mesmo tempo (a F8 tem capacidade limitada [S]).
- A identidade da execução agendada é a do dono do item (o Caio). Se o Caio sair do projeto, o agendamento precisa ser recriado por outra pessoa.

---

## 7. Decisões em aberto (não bloqueiam a entrega de hoje)

| Tema | Quem decide | Efeito se não decidir |
|---|---|---|
| Hospedagem dos 4 HTML (SharePoint ou outra) | Rafael (D39) | os HTML ficam só em `Files/` |
| Horário real da carga da Silver | Caio | agenda pode rodar cedo demais |
| Pipeline ou agendamento direto | Caio | usar o fallback §6.4 |
| Lista de destinatários do aviso de falha | Rafael e Caio | sem aviso, só o Monitor |
| Renomear `als_kpi_completo` para `als_kpi_mensal` | Caio | nenhum; o nome antigo funciona |

---

## 8. Riscos (resumo)

| Risco | Contingência |
|---|---|
| Gold incompleta | rodar o mensal com `gravar_gold` ligado e refazer `verificar_gold.py` |
| Scripts web não aplicam no navegador | pasta Import (`dist/semantico/als_*.SemanticModel/`) como contingência, com atualização agendada [29 §C.9] |
| HTML antigo fica em `Files/` após falha | checagem de data (§6.6) e aviso de falha |
| Pipeline não disponível para o Caio | fallback §6.4 |
| Silver atrasada | diário mostra a data de leitura real |

---

## 9. Arquivos de referência

- Plano e decisões: [29](29_plano_vigente_entrega_03-12.md), [13](13_revisao_alinhamento_reuniao_2026-10-21.md) D38 e D39.
- Entregáveis e conteúdo dos relatórios: [26](26_entrega_final_relatorios.md) §1–§3.
- Operação por colagem (histórica, mas os cliques de colagem valem): [18](18_passo_a_passo_rafael.md).
- Semântico: [src/serving/semantico/README.md](../src/serving/semantico/README.md).
- Pacotes gerados: `dist/colar/`, `dist/semantico/` (fora do git).
