# 18 · Passo a passo do Rafael (interface do Fabric + extensão VS Code)

> Roteiro executável do plano [17](17_plano_operacao_sem_licenca.md). Marque cada passo. Os rótulos de botões do portal mudam entre versões; onde está entre aspas é o texto da documentação da Microsoft, o resto é descrição. **Resultados de cada passo vão para a tabela do passo 11.**

Comandos abaixo rodam na raiz do repositório (terminal do VS Code).

---

## Rotina mensal (virada do mês, T61)

Roteiro curto para a operação recorrente. Os passos detalhados de criação estão no [31](31_notebooks_sem_semantico_e_pipelines.md) §3; os passos 0–11 abaixo são históricos da primeira montagem.

**Quem executa:** o Rafael roda e confere. O Caio é dono dos itens do workspace e recebe os avisos de falha. A pipeline é criada pelo Rafael ou pelo Luiz (31 §3.4 e §3.5b).

**Quando:** dia 1 de cada mês, depois do fechamento do mês anterior. A leitura do diário é o último dia do mês anterior. Ordem fixa: `als_kpi_backtest` → `als_kpi_mensal` → `als_kpi_diario` (31 §3.9). O horário ainda não está confirmado: 05:00 no desenho do 31 §3.4; 07:00 se a pipeline existente for usada (31 §3.5b e §3.5c).

**Parâmetros:** `data_corte = ""` no mensal e no backtest (vazio = 1º dia do mês corrente, por exemplo 01/12/2026). `data_leitura = ""` no diário (vazio = ontem). Não mude valores fixos no notebook que a pipeline usa; a exceção é a carga de correção, que roda numa cópia.

**O que conferir ao fim do mensal:**

1. `G4 aprovado (todas as saídas): True` e, na última célula, `GOLD PRONTA`. Se não aparecer, pare: não divulgue nada e envie o final do erro ao Claude. Referência de 01/12: G4 327/328.
2. Cobertura (G5, calibração): a falha de 6 de 13 recortes é conhecida (igual a 24/11, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3). Se o número de recortes reprovados subir, ou o total cair abaixo de 78%, investigue antes de divulgar.
3. Alertas: conte `alertas` por tipo (`SELECT tipo, COUNT(*)`) e compare com a rodada anterior. Mês incompleto gera alerta falso, por isso só mês maduro (≥ 90% lançado, D43) entra nos alertas do mensal.
4. Erro das previsões anteriores ("Como acertamos"): só aparece se a previsão foi gerada até 7 dias depois do corte e o mês avaliado tem ≥ 95% lançado (D42). Se aparecer um erro com mês incompleto, é bug: não divulgue.
5. Diário: a última linha deve ser `CHECAGEM OK ... Gold completa e medidas conferidas` (12 de 12 medidas).
6. Quando baixar `Files/als_oilmodel/saida/`: `python scripts/conferir_saida.py --fabric PASTA`. O corte tem de ser o mesmo em todas as tabelas e no `manifesto.json` (31 §3.9).

**Quando colar de novo:** só se o código mudou desde a última colagem. Gere o pacote com `python scripts/fabric_colar.py --producao` e use o `MANIFESTO.md` de cada pasta em `dist/colar/<notebook>/` (ordem, tamanho e função de cada célula; `dist/` fica fora do git). Se nada mudou, não cole. Nunca edite o código direto no Fabric: a correção volta pelo repositório.

**Quem avisar:** falha ou G4 reprovado, avisar o **Caio** (dono dos itens) e o **Luiz** se a falha for na pipeline. Quando a rodada sair bem, o Rafael informa o Caio com o corte e a data de leitura.

**Pergunta ao Caio (rascunho, não enviado):**

> Caio, para a rodada mensal: dá para agendar o notebook pela interface do Fabric (Notebook ou pipeline → Agendar)? Pedido: `als_kpi_backtest` → `als_kpi_mensal` → `als_kpi_diario`, todo dia 1 depois da carga da Silver, com aviso de falha por e-mail para nós dois. Sem API: só pela tela. Três perguntas: (1) você cria a pipeline ou prefere que o Luiz crie? (2) a Silver termina até que horas? (3) se meu acesso cair, você assume o item (*Take over*) e salva uma vez, para as execuções seguirem com a sua identidade?

**Histórico (primeira virada executada):**

- **01/12/2026, rodada oficial (corte 01/12, leitura 30/11).** Antes, a carga de correção de 01/11 foi feita numa cópia (`als_kpi_mensal_carga_nov`), como manda o 31 §3.0. `als_kpi_mensal` terminou com `GOLD PRONTA` (G4 327/328; G5 em 6/13 recortes, igual a 24/11). `als_kpi_diario` terminou com `CHECAGEM OK` (12/12 medidas). Resultado: 19 tabelas `als_fc_*` em `ds_forecast`. Fonte: [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3 e [31](31_notebooks_sem_semantico_e_pipelines.md) §4.
- **Ressalvas da primeira rodada:** novembro estava só ~57% lançado em 30/11 (fator de completude 1,76), então o fechamento de novembro e as comparações com ele não são para divulgar. O backtest não rodou em 01/12: `backtest_metricas` ficou com corte 01/11 (T131 coloca o backtest na pipeline).
- **Ainda em aberto:** agendamento das pipelines e teste de execução agendada (31 §4). Próxima virada: 01/01/2027.
- **Testes da T61 (branch `worktree-backlog-T61`, 02/12/2026):** `python -m pytest` = 716 passaram, 5 falharam, 5 ignorados. Falhas: `tests/test_backlog.py` (2), `tests/test_layout_als.py::test_pagina_padrao_als`, `tests/test_serving.py` (2, `[real]`, que leem `data/`). Não vêm desta mudança, que é só de texto no doc 18; não investigadas nesta rodada.

---

## Passo 0 · Preparar a máquina (15 min, uma vez)

- [ ] **0.1 Extensões.** `Ctrl+Shift+X` → instalar **Jupyter** (Microsoft) e **Fabric Data Engineering VS Code** (publicador `SynapseVSCode`, id `SynapseVSCode.synapse`). Reiniciar o VS Code se pedir.
- [ ] **0.2 Entrar.** `Ctrl+Shift+P` → `Fabric Data Engineering: Sign In` → escolher a **conta de trabalho** no navegador. O nome da conta aparece na barra de status (clique nele para ver/trocar o tenant).
- [ ] **0.3 Workspace.** Ícone da extensão na barra lateral → **Select Workspace** (ícone de setas = *Switch Workspace*). Anote **quais workspaces aparecem**.
- [ ] **0.4 Pasta local dos notebooks.** `Ctrl+Shift+P` → `Fabric Data Engineering: Set Local Work Folder` → escolha uma pasta **fora do repositório e fora do OneDrive** (ex.: `C:\fabric_local`). O repositório é público: notebook baixado do Fabric não pode cair dentro dele.

- [ ] **0.5 Fabric e Claude na mesma janela (18/11/2026).** Na máquina do Rafael, a pasta local da extensão é o próprio repositório. Os notebooks caem em `<repo>/<guid>/SynapseNotebook/...` e ficam fora do git por `.git/info/exclude` (`<guid>/`, `.vfscache/`, `.vfsmeta/`, `.vscode/`, `.stubs/`, `.work-folder-info`). Esse arquivo é local: refaça as entradas em todo clone novo **antes** de baixar qualquer notebook. Regras para o Claude ter memória, AGENTS.md, hooks e git:
  1. Abra o **repositório** como pasta e use a extensão pela barra lateral dessa janela. Não trabalhe na janela `fdefs:/Workspaces/...`, que é uma pasta virtual sem diretório para o Claude.
  2. Se a extensão abrir uma janela multi-root (`%APPDATA%\Code\Workspaces\<n>\workspace.json`), o repositório tem de ser a **primeira** pasta, porque o Claude usa a primeira como diretório de trabalho.
  3. Reserva para quando a janela abrir com o notebook como raiz: a memória dessa pasta é uma junção para a memória do repositório (`~/.claude/projects/<slug-do-notebook>/memory`). Além disso, `<notebook>/.claude/settings.json` adiciona o repositório em `additionalDirectories` e aplica o `fabric_guard_hook`. Para um notebook novo, repita a junção com `New-Item -ItemType Junction`.

**Se travar:** nenhum workspace na lista = a conta ainda não tem acesso; vá direto ao passo 2 e peça ao Caio (o diagnóstico do passo 1 ficará todo "não").

---

## Passo 1 · Diagnosticar o acesso e definir o cenário (10 min)

Faça as 6 checagens na ordem e anote **sim/não**. Se o Caio ainda não criou os itens, faça só as 1 a 3 e repita o resto depois.

| # | Como checar | Sim significa |
|---|---|---|
| 1 | O workspace do Caio aparece em *Select Workspace*? | tem acesso ao workspace |
| 2 | Na barra lateral, os nós **Notebooks** e **Lakehouses** listam itens (aparece `LakehouseOel`)? | enxerga os itens |
| 3 | `LakehouseOel` → **Files** → existe a pasta `als_oilmodel`? Passe o mouse sobre um arquivo: aparece **Download**? | pode baixar a saída (necessário em todos os cenários) |
| 4 | O notebook `als_49_diagnostico` mostra **Download**; baixe, abra e, depois de editar uma vírgula, **Publish** funciona? (desfaça a edição) | pode editar |
| 5 | Abrir o notebook (VFS: *Open Notebook Folder*), escolher o kernel **Microsoft Fabric Runtime** e rodar uma célula `print(1)`. Conectou? | pode executar |
| 6 | No portal do Fabric: abrir o mesmo notebook; o botão de executar está ativo? | confirma o 5 pela interface |

**Cenário:** 1–5 sim → **A**. 4 sim e 5 não → **B**. Só 1–3 sim, ou menos → **C**. Anote o cenário; ele decide quem executa nos passos 5 e 6 ([17](17_plano_operacao_sem_licenca.md) §4).

---

## Passo 2 · Enviar o pedido ao Caio (5 min)

- [ ] Copie a mensagem de [17](17_plano_operacao_sem_licenca.md) §7 e envie. Ela pede: dois notebooks vazios com `LakehouseOel` anexado, seu acesso, leitura de `Files/`, o modelo semântico, CU e a pergunta do `als_dev_*`.
- [ ] Anote **nome do workspace**, **pasta** e **data** em que ele respondeu (passo 11).

Enquanto espera, siga para o passo 3, que é todo local.

---

## Passo 3 · Gerar o pacote para colar (2 min, local)

```powershell
python scripts/fabric_colar.py
```

Gera `dist/colar/` (fora do git):

```text
dist/colar/als_49_diagnostico/        8 células + MANIFESTO.md     ← rodar primeiro (6 KB)
dist/colar/als_49_diagnostico.ipynb
dist/colar/als_kpi_completo/          21 células + MANIFESTO.md    ← o pipeline (227 KB, maior célula 24 KB)
dist/colar/als_kpi_backtest/          20 células + MANIFESTO.md    ← o backtest (214 KB, maior célula 24 KB)
dist/colar/als_kpi_vendas/            19 células + MANIFESTO.md    ← KPI 2 vendas, só leitura (249 KB, maior célula 22 KB)
dist/colar/als_kpi_completo.ipynb
dist/colar/als_kpi_backtest.ipynb
```

Regerar sempre que o código mudar; o `MANIFESTO.md` mostra a ordem e o tamanho de cada célula.

### Passo 3b · Modo `--arquivo`: código como zip em `Files/` (T62, alternativa ao de células)

O modo de células continua sendo o padrão. O `--arquivo` troca as dezenas de células que só gravam `src/` por **uma célula carregadora** e um zip:

```powershell
python scripts/fabric_colar.py --arquivo --producao
```

Gera, além de `dist/colar/<notebook>/` e `.ipynb` (agora só: parâmetros, carregador e etapas):

```text
dist/colar/als_oilmodel_src.zip   fecho de src/ dos 3 notebooks + VERSAO.json (commit, hash SHA-256, nº de arquivos)
```

**Passo de upload (1 minuto, a cada mudança de código):**

1. *(Passo 0, só na 1ª vez)* teste: no portal, `LakehouseOel` > `Files` > `als_oilmodel` > crie a pasta `codigo` e suba qualquer arquivo pequeno. Se o portal não deixar, peça os uploads ao Caio.
2. Suba `dist/colar/als_oilmodel_src.zip` em `Files/als_oilmodel/codigo/` (substitui o anterior).
3. No notebook, a célula carregadora (a 2ª) extrai o zip em `/tmp/als_bundle`, confere o hash contra o `VERSAO.json` (falha se o zip estiver adulterado ou corrompido), coloca no `sys.path` e imprime `código carregado: <commit> <hash>`. Sem o zip, ela falha com a mensagem do caminho.
4. Cole as 3 partes (parâmetros, carregador, etapas) **uma única vez** nos itens que as pipelines `als_pl_mensal`/`als_pl_diaria` já usam; depois, atualizar o código é só o passo 2. Colar de novo só se as **etapas** (`MANIFESTO.md`) mudarem.

O zip tem o mesmo conteúdo de `src/` (só o logo do layout ALS entra no lugar do marcador, como no modo de células); `tests/test_fabric_colar.py` compara arquivo a arquivo e confere a barreira de escrita. Não há publicação por API. Antes de trocar nos itens das pipelines, validar numa cópia do diário (`conferir_saida.py` igual ao notebook atual).

---

## Passo 4 · Rodar o diagnóstico no Fabric (10 min)

Objetivo: descobrir, em segundos e sem custo, se o ambiente lê as tabelas, tem as bibliotecas e deixa gravar em `Files/`. **Não rode o pipeline completo antes disso.**

**Como colocar o código no notebook `als_49_diagnostico` do Caio (escolha uma):**

| Opção | Quando | Como |
|---|---|---|
| **Importar o `.ipynb`** | você pode criar item no workspace | Workspace → importar notebook (do computador) → `dist/colar/als_49_diagnostico.ipynb`; abrir; **anexar `LakehouseOel`** como padrão (painel *Explorer/Lakehouses* → *Add*) |
| **Colar célula a célula (portal)** | o notebook vazio é do Caio | abrir o notebook; para cada arquivo `NN_*.py` do `MANIFESTO.md`, na ordem: **+ Code**, colar o conteúdo inteiro (`Ctrl+A`, `Ctrl+C` no arquivo; `Ctrl+V` na célula). Não há célula de texto para colar |
| **VS Code (cenário A)** | você tem edição + execução | extensão → *Notebooks* → *Open Notebook Folder* (VFS); colar as células no editor do VS Code; **salvar grava no Fabric** |
| **Substituir o notebook inteiro (validado em 01/12 no `als_kpi_diario`: 37/37 células iguais ao pacote, lakehouse mantido)** | o notebook já existe e está nas pipelines | `python scripts/fabric_colar.py --producao` e `python scripts/fabric_mesclar.py <nb> --clipboard <nb>` (gera `dist/fabric/<nb>.ipynb` com as células novas e os metadados do notebook do Fabric: lakehouse e warehouses). No VS Code, abrir `/Workspaces/O&L Global - Prod - DA/Notebooks/<nb>/<nb>.ipynb` pela extensão → botão direito no arquivo no explorador → *Open With… → Text Editor* → `Ctrl+A`, `Ctrl+V`, `Ctrl+S`. O mesmo item, o mesmo id: as pipelines não mudam. Com a pasta local (*Download Notebook*), `--local` grava por cima e basta *Publish Notebook* |

**Executar:** cenário A: kernel *Microsoft Fabric Runtime* → *Run All*. Cenário B/C: peça ao Caio "Executar tudo" no `als_49_diagnostico`.

**Ler o resultado:** a última célula imprime `RESUMO: n OK, m FALHA` e cada falha. Tudo foi gravado também em `Files/als_oilmodel/saida/_diagnostico.json` (baixável, passo 6). A célula 7 (T80) só lê o catálogo: procura tabelas e colunas com pedido, ordem, compra, order, purchase, kit, frasco ou bottle (base do modelo de frascos, M6) e grava `_catalogo_pedidos.json` (tabela, colunas casadas, linhas, primeira e última data). Copie as linhas impressas por ela junto com o `RESUMO`.

| Falha | Causa provável | O que fazer |
|---|---|---|
| `lakehouse padrão anexado` | notebook sem lakehouse padrão | anexar `LakehouseOel` e marcar como **padrão** |
| `leitura bronze_s360.*` / `silver_zoho.accounts` | nome do lakehouse/schema, permissão de leitura | conferir o parâmetro `lakehouse` (célula 2); se é permissão, vai ao Caio com a mensagem de erro; **me envie o texto do erro** |
| `lib:lightgbm` / `lib:statsmodels` | biblioteca ausente no ambiente | o `als_kpi_completo` (baseline sazonal) **não usa** lightgbm; só importa se a falha for `pandas`, `numpy` ou `pyarrow` |
| `escrita em Files/...` | sem permissão de escrita | pedir ao Caio escrita só em `Files/als_oilmodel/` |

Se algo falhar, cole o texto do `RESUMO` na conversa com o Claude: a correção entra no repositório e o pacote é regerado.

---

## Passo 5 · Rodar o pipeline (`als_kpi_completo`) (30–60 min no 1º dia)

**Ordem a partir de 11/11 (Bloco G do BACKLOG):** primeiro o **Passo 5b** (backtest, que escolhe o modelo), depois este passo. Sem o backtest, o pipeline roda com o ingênuo sazonal, como em 11/11.

**Recolar do zero (versão de 18/11, com a T66, 21 células, todas de código):** o mais simples é **importar** `dist/colar/als_kpi_completo.ipynb` (Fabric > Importar notebook) e anexar o `LakehouseOel`. Para colar: apague as células antigas, regere o pacote (`python scripts/fabric_colar.py`) e crie uma célula por arquivo de `dist/colar/als_kpi_completo/`, na ordem `01` a `21` (o `MANIFESTO.md` diz o que cada uma faz).

| # | Arquivo | O que faz | Saída esperada |
|---|---|---|---|
| 1 | `01_parametros.py` | `lakehouse`, `data_corte`, `horizonte`, `pasta`... | nada |
| 2–16 | `02` a `16_codigo.py` | preparam `/tmp/als_bundle` e gravam o código de `src/` (inclui os modelos do backtest) | nomes dos arquivos gravados |
| 17 | `17_codigo.py` | cria `spark`, `LH`, `DESDE`, `CORTE`; **já define o rebase de datas antigas** | `lakehouse=LakehouseOel corte=... h=12` |
| 18 | `18_codigo.py` | lê as tabelas, a defasagem de lançamento e faz os `toPandas()` (a parte pesada) | `amostras_mes: N linhas, M amostras` |
| 19 | `19_codigo.py` | lê o modelo escolhido em `saida/backtest/`, gera forecast, potencial (com família), % Achieved e alertas, **grava os parquet**, o snapshot e o erro das previsões anteriores | `modelos: {...}` e `{... 'gravadas': [...], 'reprovadas': []}` |
| 20 | `20_codigo.py` | recarrega a saída e revalida G4/G5 (o G5 lê a cobertura calibrada do modelo adotado) | `G4 aprovado ...` |
| 21 | `21_codigo.py` | **relatório na tela** (Passo 6b) | cartões, gráfico, tabelas e o texto para copiar |

- [ ] **5.1 Rodar as células 1 a 17 em ordem** (ou "Executar tudo" até a 17). Confira a saída da 17.
- [ ] **5.2 Rodar a 18.** Anote o tempo da célula. É a parte mais demorada.
- [ ] **5.3 Rodar a 19, a 20 e a 21.** Anote o tempo de cada uma. A 19 imprime `modelos:` com o modelo de cada nível (ou "ingênuo sazonal" se o backtest não rodou). A 20 pode dizer `falhas: 1` ou `2` (`forecast_vendas` e, sem backtest, `backtest_metricas`, ausentes nesta versão); a 21 desconta essas ausências.
- [ ] **5.4 Se uma célula falhar:** copie o final do traceback (a partir de `Caused by:` quando houver) e envie ao Claude. Não edite o código no Fabric sem registrar a mudança, senão o notebook diverge do repositório.

**Se a sessão reiniciar**, rode de novo as células 2 a 17 (as fontes em `/tmp` somem). **Cenário B/C:** peça ao Caio para "Executar tudo" e passar o tempo total e o status.

---

## Passo 5b · Backtest e escolha do modelo (`als_kpi_backtest`) (T41, 1–2 h no 1º dia)

Mede quanto cada modelo teria errado no passado e escolhe o de cada nível (doc 16: só entra quem erra menos que a régua sem aumentar o viés). Precisa de um notebook novo, `als_kpi_backtest`, criado pelo Caio como os outros. **Combine com o Caio uma janela de CU**: é a rodada mais pesada do projeto.

1. Importe `dist/colar/als_kpi_backtest.ipynb` (ou cole as 20 células de `dist/colar/als_kpi_backtest/`, na ordem) e anexe o `LakehouseOel`.
2. **1ª rodada:** na célula 1, `niveis = "segmento,cliente"`. Rode tudo e anote o tempo de cada célula. A célula 18 (B3) é a pesada e imprime uma linha por nível × modelo, com o tempo.
3. **2ª rodada:** troque para `niveis = "equipamento"` e rode de novo (a amostra é de 20 mil equipamentos, `amostra_equip`). A B4 junta com os níveis da 1ª rodada.
4. Copie o texto depois de `COPIE DAQUI` (célula 20, B5) e mande ao Claude: decisão por nível, erro por horizonte, cobertura da faixa (cliente por faixa de volume e total no próprio total, T66), segmentos onde erra mais, falso positivo dos alertas e defasagem de lançamento.

Grava só em `Files/als_oilmodel/saida/backtest/`. Depois rode o **Passo 5** (o pipeline lê `vencedores.json` e `calibracao.parquet` sozinho).

## Passo 5c · KPI 2 vendas (`als_kpi_vendas`) (T58, 10 min)

Só leitura: lê Protheus, S360 e Zoho por temp view e grava só agregados em `Files/als_oilmodel/saida/vendas/`. Precisa de um notebook `als_kpi_vendas` criado pelo Caio. Importe `dist/colar/als_kpi_vendas.ipynb` (ou cole as 19 células na ordem), anexe o `LakehouseOel` e rode tudo. Copie o texto depois de `COPIE DAQUI` (última célula) e mande ao Claude. Na base local levou cerca de 3 minutos.

---

## Passo 6 · Trazer a saída para o seu computador (5 min)

Esperado em `Files/als_oilmodel/saida/`: `forecast_consumo.parquet`, `pct_achieved.parquet`, `alertas.parquet`, `relatorio_dev.json`, `relatorio_views.json` (e `_diagnostico.json` do passo 4).

**Pela extensão (cenários A, B e quando o download funcionar):** barra lateral → **Lakehouses** → `LakehouseOel` → **Files** → `als_oilmodel` → `saida` → botão **Download** ao lado de cada arquivo → salvar em `data\saida\` do repositório (crie a pasta; `data/` é ignorado pelo git).

**Pelo portal:** abrir o lakehouse → *Files* → `als_oilmodel/saida` → menu ⋯ do arquivo → baixar.

**Cenário C:** o Caio baixa e envia a pasta (Teams/OneDrive); coloque em `data\saida\`.

Nota: o Spark pode gravar o parquet como **pasta de partes** em vez de arquivo único; o notebook escreve com pandas (`dev.gravar`), então deve ser arquivo único. Se vier pasta, baixe todos os arquivos dela para uma pasta de mesmo nome.

---

## Passo 6b · Sem download: relatório na própria tela (célula 18)

Se o OneLake não sincroniza ("O arquivo não está em sincronia com a nuvem") e o portal não deixa baixar, **não precisa baixar**. A última célula do `als_kpi_completo` (Etapa 3, `18_codigo.py`) lê a `saida/` no próprio Fabric e conta o resultado em 8 partes ([19](19_leitura_dos_resultados_e_melhorias.md) §4):

- **cartões** com os 4 números do mês (previsão 3 meses, realizado 12 meses, % Achieved, alertas) e **1. Em resumo** em frases;
- **2. Como chegamos aqui** (dados, modelo, potencial, alerta em linguagem de negócio);
- **3. Total mensal** com gráfico (24 meses de realizado + previsão com faixa) e tabela contra o mesmo mês do ano anterior;
- **4. Segmentos**, **5. Clientes** (% Achieved e não capturado), **6. Alertas**, **7. Cuidados de leitura** (gerados dos dados) e **8. Apêndice técnico** (G4, linhas, níveis);
- imprime abaixo da linha `COPIE DAQUI PARA O TEAMS/E-MAIL` o mesmo conteúdo em Markdown, para copiar e colar para o Caio e o time;
- grava em `Files/als_oilmodel/saida/` o `relatorio.md`, o **`relatorio_tecnico.html`** (este mesmo relatório, no layout ALS) e o **`relatorio_executivo.html`** (visual, com filtros por laboratório, segmento, classe, porte, alerta, ação e cliente; abrir no navegador com internet, D37).

Se só der para baixar o notebook inteiro (Exportar > HTML), rode `python scripts/extrair_relatorio.py data/relatorio.html`: ele isola o bloco do relatório e grava `data/relatorio_limpo.html`, página autônoma (17 KB em vez de 700 KB) para abrir no navegador ou anexar no e-mail.

A célula roda sozinha numa sessão nova (relê os parquet), sem precisar rodar a Etapa 1 de novo. Com o texto copiado, mande ao Claude no lugar do `conferir_saida.py` (Passo 7). O código fica em `src/serving/relatorio.py` (+ `relatorio_texto.py` e `relatorio_html.py`).

---

## Passo 7 · Conferir contra o local (2 min, sem login)

```powershell
python scripts/conferir_saida.py
```

Faz duas coisas: valida o contrato G4 (colunas, tipos, chaves únicas, p10 ≤ p50 ≤ p90) e compara com `data/serving/` (a mesma lógica rodada localmente sobre a tabela-base da T14): linhas por tabela e por nível, Σ realizado e Σ prev_p50.

- **Sai 0 e "G4 APROVADO"**: a saída é válida.
- **Diferença até 5%** marcada `ok`; acima, `REVISAR`. Diferença pequena é esperada: o Fabric lê o dado de hoje, a referência é de uma extração anterior (data de corte do Fabric = 1º dia do mês corrente). Diferença grande em `linhas[cliente]` ou `soma realizado` é o sinal a investigar (chave S360 → Zoho, regras de data); envie a tabela ao Claude.
- Relatório em `data/saida/conferencia.json`.
- Desde a T116 também confere as tabelas `medidas_*` e a qualidade do texto dos 4 HTML de `relatorios/` e da `auditoria.html` (lista de problemas no fim, `REVISAR` se houver). Para conferir só HTML baixados (sem parquets): `python scripts/conferir_saida.py --html PASTA` (sai 0 se aprovado, 1 com problemas; grava `PASTA/conferencia.json`).

---

## Passo 8 · Dashboard (a) com o dado real (5 min, sem Fabric)

```powershell
python -m src.serving.dashboard --pasta data/saida
```

Gera `data/saida/dashboard.html` (um arquivo, sem backend). Abra no navegador. **Fica em `data/`, fora do git:** tem dado de cliente e o repositório é público. A partir daqui o dashboard não depende mais do Fabric ou de licença ([17](17_plano_operacao_sem_licenca.md) D18).

---

## Passo 9 · Medir tempo e CU (T33)

- **Tempo (você):** anote o tempo de parede de cada etapa do passo 5 (células 18, 19 e 20) e a duração total. No cenário A, `View Recent Runs` (menu de contexto do `.ipynb` no VS Code) mostra a duração do job e permite baixar os logs.
- **CU (o Caio):** peça o consumo da execução no Capacity Metrics (a janela e o horário que você rodou). Se ele não puder, registre o **proxy** declarado: tempo de parede × vCores do pool (método da T22, [06](06_plano_execucao.md) Fase 5), dizendo que não é a métrica da capacidade.
- Com isso atualize a janela estimada da F8 ([06](06_plano_execucao.md)); o Claude escreve o texto se você enviar os números.

---

## Passo 10 · Modelo semântico (b) com o Caio (T35)

O modelo (TMDL em modo Import, sem dados nem credencial) está em `src/serving/semantico/als_oilmodel.SemanticModel/` (descrição em [src/serving/semantico/README.md](../src/serving/semantico/README.md)).

1. **Você:** compacte a pasta `als_oilmodel.SemanticModel` e envie ao Caio (pode ir por Teams; não tem segredo nem endpoint).
2. **Caio:** abrir no Power BI Desktop (projeto PBIP com TMDL habilitado) ou Tabular Editor; preencher os parâmetros **Workspace** e **Lakehouse** (valores `<...>` no git, o do `LakehouseOel` e o workspace dele); publicar no workspace.
3. **Caio, no serviço:** *Configurações do modelo → Credenciais da fonte de dados*: conta organizacional (OAuth) para o Data Lake; **atualizar agora**.
4. **Você (ou o Caio):** conferir no relatório as medidas **Consumo realizado**, **Consumo previsto p50**, **% Achieved** e **Alertas abertos** contra `data/saida` (o `conferir_saida.py` imprime os mesmos totais); anotar tempo do refresh e da primeira consulta.
5. **Pergunta T26** (no pedido do passo 2): se o Caio autorizar `als_dev_*`, a troca para DirectLake está descrita no README do semântico; sem isso, fica em Import.

Quem lê o relatório precisa de licença Power BI conforme a capacidade (F8, abaixo de F64: a confirmar com o Caio); é decisão dele, não bloqueia o dashboard (a).

---

## Passo 10b · Data Agent com o Caio (T74)

1. Local: `python scripts/agente_pacote.py --schema <nome_do_schema>` gera `dist/agente/` (instruções do agente, instruções por fonte, 27 consultas-exemplo SQL sobre `als_fc_*`, glossário e `roteiro_caio.md`). Com saídas baixadas, `--validar data/saida` roda cada consulta no DuckDB.
2. Mande a pasta `dist/agente/` e `src/serving/semantico/prep_ai/` ao Caio; ele segue o `roteiro_caio.md` (fontes só `als_fc_*` e o semântico DirectLake, instruções, consultas-exemplo, Prep data for AI).
3. Depois que ele publicar o agente, rode o notebook de avaliação (G6, T75).

## Passo 10c · Operação da entrega de 03/12 (D38/D39, desde 26/11)

Os passos 3 a 5c acima são históricos. A operação usa **3 notebooks**, com o pacote `python scripts/fabric_colar.py --producao`: `als_kpi_mensal` (colado no item `als_kpi_completo`), `als_kpi_diario` e `als_kpi_backtest`. Ordem, parâmetros, critérios de sucesso e o que fazer se falhar: [29](29_plano_vigente_entrega_03-12.md) §0.1 e §A.

## Passo 11 · Registrar (obrigatório, regra de pronto do AGENTS.md)

Preencha e me envie (ou cole em [09](09_conexao_e_consumo_fabric.md) §0). O Claude passa para 09, 13 e BACKLOG.

| Item | Valor |
|---|---|
| Data do diagnóstico de acesso / cenário (A, B ou C) | |
| Workspace e pasta dos notebooks | |
| `RESUMO` do `als_49` (n OK, m FALHA, falhas) | |
| Tempo de cada etapa do `als_kpi_completo` / total / status | |
| Linhas por tabela (`conferir_saida.py`), G4 | |
| Diferenças `REVISAR` | |
| CU informado pelo Caio (ou proxy) | |
| Semântico: publicado? tempo de refresh / consulta | |
| Resposta do Caio sobre `als_dev_*` | |

Depois: `python scripts/backlog.py set T38 done` (e T39, T40 conforme avançar).

---

## Problemas comuns

| Sintoma | Provável causa | Ação |
|---|---|---|
| Extensão não lista workspace | conta sem acesso, ou tenant errado | barra de status → trocar tenant; senão passo 2 |
| *Publish* dá conflito (`C` vermelho) | alguém editou o notebook no portal | *Update Notebook*, resolver no diff, *Merge* |
| Kernel *Fabric Runtime* não conecta | sem execução/capacidade, ou sessão Spark ainda subindo | aguardar 1–2 min; se persistir, cenário B |
| `FeatureNotAvailable` / 403 ao criar notebook | recurso do tenant para criação por API | irrelevante agora: não criamos por API; criar pela interface ou pedir ao Caio |
| `ModuleNotFoundError: src` nas células de etapa | célula 2 (que cria `/tmp/als_bundle`) não rodou, ou o kernel reiniciou | rodar de novo, na ordem, todas as células de código-fonte (2 até a última "grava N arquivos") |
| `quantidade de colunas` / `G4 reprovado` | contrato mudou ou dado novo quebrou uma regra | enviar o `relatorio_dev.json` ao Claude |
| `READ_ANCIENT_DATETIME` / `SparkUpgradeException` no `toPandas()` (célula 8) | datas antigas (ex.: 0001-01-01) em `data_coleta` no Parquet; Spark 3 recusa ler sem definir o calendário | **corrigido em 05/11**: a célula 7 agora define `spark.sql.parquet.datetimeRebaseModeInRead` e `int96RebaseModeInRead` = `CORRECTED`. Regerar o pacote (`python scripts/fabric_colar.py`), recolar o pacote inteiro (passo 5) e rodar de novo; as linhas com data implausível são descartadas pela regra da T14 |
| Download vem como pasta | escrita em partes pelo Spark | baixar todos os arquivos da pasta para uma pasta com o mesmo nome |
| Notebook baixado apareceu no repositório | pasta local da extensão dentro do repo | mover para fora e `git status`; nunca `git add` (repo público) |

## Resumo em 10 linhas

```text
0  extensões + Sign In + pasta local FORA do repo
1  checklist de acesso -> cenário A/B/C
2  mandar o pedido ao Caio (17 §7)
3  python scripts/fabric_colar.py
4  colar/importar als_49_diagnostico -> rodar -> ler RESUMO
5  colar/importar als_kpi_completo -> rodar (21 células, na ordem; a 18 é a pesada)
6  baixar Files/als_oilmodel/saida/ -> data\saida\ (extensão)
7  python scripts/conferir_saida.py
8  python -m src.serving.dashboard --pasta data/saida
9  tempo (você) + CU (Caio)
10 TMDL para o Caio publicar; 11 registrar resultados
```
