# 17 · Plano de operação sem licença própria no Fabric (Fase 5c)

> **12/11/2026:** este modelo de operação virou a base do plano vigente ([06](06_plano_execucao.md) §1–§9, organizado em rodadas; D24). O que segue continua valendo para papéis (§3), cenários de acesso (§4) e fluxo (§5).
>
> Aberto em 05/11/2026. Muda **como** a Fase 5b ([06](06_plano_execucao.md)) é executada, não o que se entrega. Passo a passo para o Rafael: [18](18_passo_a_passo_rafael.md). Decisões D15–D18: [13](13_revisao_alinhamento_reuniao_2026-10-21.md).

## 1. O que mudou

Até 04/11 o plano assumia que o Rafael publicaria e executaria notebooks por API (`fabric_deploy.py`, `fabric_run.py`, `fabric_bundle.py --publicar`). Isso não fecha mais:

- O Rafael **não terá licença nem ambiente próprio no Fabric**.
- Quem cria os itens no Fabric (notebooks, modelos semânticos) é o **Caio**; o Rafael **cola o código na interface**.
- A criação de notebook por API já devolvia `403 FeatureNotAvailable` mesmo antes da mudança ([09](09_conexao_e_consumo_fabric.md) §0, T31).
- O que o Rafael passa a ter é a extensão **Fabric Data Engineering** no VS Code.

**Leitura adotada ("modelos").** "Modelos" = **modelos semânticos** do Power BI (entrega (b), [13](13_revisao_alinhamento_reuniao_2026-10-21.md) D13). Se o Caio também escrever lógica de modelagem, o fluxo é o mesmo: o código entra no repositório, passa pelos testes locais e sai como pacote para colar (§5).

**O que não muda:** escopo (consumo + vendas, sem TAT), entrega (a) dashboard HTML + SQL e (b) modelo semântico, nenhuma tabela permanente sem o Caio autorizar (D13), saídas só em `Files/als_oilmodel/saida/`, barreira `fabric_guard.py` nos notebooks. A regra "não publicar em produção sem confirmação" fica **mais forte**: ninguém publica por API; uma pessoa cola e executa.

## 2. Decisões (espelhadas no 13)

| # | Decisão |
|---|---|
| D15 | **Operação por colagem.** O código é desenvolvido e testado localmente (VS Code + dados em `data/`), empacotado por `scripts/fabric_colar.py` e colado em notebooks criados pelo Caio. A publicação por API (`fabric_deploy.py --aplicar`, `fabric_run.py --publicar`, `fabric_bundle.py --publicar`) fica no repositório como opcional, sem uso previsto |
| D16 | **A extensão Fabric Data Engineering é a ponte de dados e, se o acesso permitir, de execução.** Uso mínimo garantido: navegar no workspace e **baixar** `Files/als_oilmodel/saida/`. Uso pleno (cenário A, §4): abrir o notebook em modo VFS, rodar no kernel *Microsoft Fabric Runtime* e ver execuções recentes |
| D17 | **O Caio é dono dos itens do Fabric**: cria os notebooks `als_*` (com o lakehouse anexado), o modelo semântico e a pasta/permissões; é quem lê o Capacity Metrics. O Rafael é dono do código e da conferência |
| D18 | **Dashboard (a) não depende de Fabric depois da primeira execução**: gerado localmente a partir da `saida/` baixada. Só o semântico (b) e a medição de CU precisam do Caio |

## 3. Quem faz o quê

| Atividade | Rafael | Caio | Claude (neste repo) |
|---|---|---|---|
| Código, testes, pacote para colar (`fabric_colar.py`) | revisa | — | escreve e testa |
| Criar notebook/modelo no Fabric, anexar lakehouse, dar permissão | pede | **faz** | prepara o pedido (§7) |
| Colar células e executar | **faz** (cenários A/B) ou pede ao Caio (C) | executa se o Rafael não puder | confere o resultado |
| Baixar `saida/` | **faz** (extensão ou portal) | envia os arquivos no cenário C | roda `conferir_saida.py` |
| Dashboard (a) | gera e valida | — | mantém o gerador |
| Semântico (b): abrir TMDL, publicar, configurar credencial, refresh | acompanha | **faz** | mantém o TMDL e o roteiro |
| CU (Capacity Metrics) | pede | **lê e informa** | registra e estima a F8 |
| Autorizar `als_dev_*` (DirectLake) | pergunta | **decide** | — |

## 4. O que a extensão faz e o que depende de acesso

Fatos da documentação da Microsoft (consultada em 05/11/2026; ver §9):

| Recurso | O que faz | Depende de |
|---|---|---|
| Sign In / Select Workspace | Lista os workspaces a que a conta tem acesso | conta com acesso a pelo menos um workspace |
| Lakehouse (Tables/Files) | Árvore de Tables e Files, **Preview Table** (100 linhas), **Download** de arquivo, copiar caminho ABFS/relativo/URL | permissão de leitura no lakehouse |
| Notebooks, modo *local* | Baixa o notebook, edita, **Publish** de volta, *Update Notebook* (puxa e resolve conflito) | permissão de edição no workspace/item |
| Notebooks, modo *VFS* | Abre o notebook direto no workspace; **salvar no VS Code salva no Fabric**; adiciona/remove lakehouse e define o padrão; *View Recent Runs* com logs | idem |
| Kernel *Microsoft Fabric Runtime* | Roda as células no Spark remoto (PySpark, Spark SQL, Scala, Python) | permissão de execução **e** workspace em capacidade com Spark |
| Environments, Spark job definitions | Inspecionar/gerenciar | fora do escopo deste plano |

Sem acesso ao workspace a extensão não tem o que listar. O papel do workspace pesa: pela documentação, **Viewer** vê o conteúdo mas não o modifica nem inicia execuções; **Contributor** ou acima modifica e executa. A licença **Free** pode criar e executar notebooks em workspace de capacidade **F** (e, sem Power BI Pro/PPU, não cria itens do Power BI, como o modelo semântico). Isso está de acordo com o plano: o semântico fica com o Caio.

### Três cenários, definidos pelo diagnóstico do passo 1 do [18](18_passo_a_passo_rafael.md)

| Cenário | O Rafael consegue | Fluxo |
|---|---|---|
| **A. Edita e executa** (Contributor ou item compartilhado com edição/execução) | abrir o notebook do Caio no VS Code (VFS), colar, **rodar no Fabric Runtime**, baixar a saída | tudo pelo VS Code; o Caio só cria o notebook e dá o acesso |
| **B. Edita, não executa** | colar as células (portal ou VS Code) e baixar a saída | o **Caio aperta "Executar tudo"** e avisa; o Rafael baixa |
| **C. Só enxerga/baixa, ou nada** | no máximo navegar e baixar | o Caio cola o pacote (ou importa o `.ipynb`), executa e **envia a pasta `saida/`**; o Rafael segue local |

O plano funciona nos três; o que muda é quantos pedidos ao Caio por rodada (A: 0, B: 1, C: 2). O pedido ao Caio (§7) já pede o cenário A.

## 5. Fluxo

```text
 VS Code + Claude (local, dados em data/)          Fabric (Caio cria, Rafael cola)             Local de novo
 ───────────────────────────────────────           ──────────────────────────────           ─────────────────────────
 desenvolve e testa (pytest, dados reais)   ──►    notebook als_49_diagnostico  (1ª vez)
 python scripts/fabric_colar.py                    notebook als_kpi_completo
   └─ dist/colar/<nb>/NN_*.py (1 célula/arquivo)     (lê Silver por SELECT, temp views v_als_*,
   └─ dist/colar/<nb>.ipynb (importar de uma vez)     grava Files/als_oilmodel/saida/*.parquet)  ──►  baixar saida/ (extensão)
                                                                                                       python scripts/conferir_saida.py
                                                                                                       python -m src.serving.dashboard --pasta data/saida
```

Por que células pequenas: o `fabric_bundle.py` original embutia os 16 arquivos de `src/` num dicionário de 100 KB numa célula só, ruim de colar. Agora cada arquivo é uma célula legível (maior: 17 KB). O código é idêntico (testado: `tests/test_fabric_colar.py` regrava as células e compara byte a byte com `src/`).

**T62 (09/12/2026):** o `fabric_colar.py --arquivo` gera `dist/colar/als_oilmodel_src.zip` (fecho de `src/` + `VERSAO.json`) e notebooks curtos (parâmetros, carregador que extrai o zip de `Files/als_oilmodel/codigo/` e confere o hash, etapas). O modo de células segue como padrão; passo de upload em [18](18_passo_a_passo_rafael.md) Passo 3b. Validação no Fabric (passo 0 e cópia do diário) pendente.

## 6. Tarefas (Bloco F do [BACKLOG](../BACKLOG.md))

| Tarefa | Muda como | Quem | Status |
|---|---|---|---|
| **T37** Pacote de colagem, diagnóstico e conferência local | nova | Claude | **concluída em 05/11** |
| **T38** Instalar a extensão, entrar, diagnosticar o acesso e definir o cenário A/B/C | nova | Rafael | **concluída na prática (12/11)**: colagem e execução pelo portal, sem download (D19). A extensão não é necessária |
| **T39** Pedido ao Caio: notebooks, permissões, lakehouse, modelo semântico, `als_dev_*` (absorve a T26) | nova | Rafael envia | **concluída (12/11)**: os notebooks existem; o que ficou sem resposta foi para a T55 |
| **T40** Executar por colagem: `als_49` → `als_kpi_completo` → baixar → conferir (substitui a execução da T31) | nova | Rafael (+ Caio no B/C) | **concluída em 11/11** |
| **T31** Publicar e rodar por API | **substituída por T37–T40** | — | continua `blocked`; não será retomada por API |
| **T33** Medir tempo e CU | depende de T40 (não mais de T31); CU vem do Caio | Rafael + Caio | a fazer |
| **T35** Publicar o semântico | passa a ser feita **pelo Caio**; depende de T34 e T40 | Caio | a fazer |
| **T36** Fechamento da Fase 5b/5c | sem mudança de conteúdo | Claude | a fazer |
| **T26** `als_dev_*` | segue `blocked`; a pergunta vai dentro do T39 | Caio | `blocked` |

Ordem: **T38 → T39 → T40 → T33 → T35 → T36** (T38 e o rascunho do T39 podem andar no mesmo dia).

## 7. Pedido ao Caio (mensagem pronta; copiar e enviar)

> Caio, mudou o meu acesso ao Fabric: não terei licença/ambiente próprio, e o que preciso rodar eu cole nos itens que você criar. Pedidos, do mais importante ao menos:
>
> 1. **Um notebook vazio `als_kpi_completo`** e outro **`als_49_diagnostico`**, numa pasta do workspace (pode ser `Rafael Roriz`), com o **`LakehouseOel` anexado como padrão**. Os dois só leem as tabelas por SELECT e gravam em `Files/als_oilmodel/saida/`. Nenhuma tabela é criada.
> 2. **Meu acesso**: idealmente papel **Contributor** nesse workspace (ou edição + execução nesses dois notebooks), para eu editar e rodar pelo VS Code. Se não der para rodar, eu colo e você executa.
> 3. **Leitura/download** de `Files/als_oilmodel/` do `LakehouseOel` para eu baixar a saída (parquet).
> 4. Um **modelo semântico** vazio ou o seu OK para você publicar o que eu enviar (pasta TMDL, em modo Import sobre os parquet). Preciso saber se a licença dos leitores é Pro/PPU (a capacidade é F8).
> 5. Depois da primeira execução, **o consumo de CU** dela (Capacity Metrics) e a **janela livre da F8** para agendar.
> 6. Pergunta aberta desde 28/10 (T26): posso ter **tabelas Delta `als_dev_*` descartáveis** num lakehouse existente? Sem isso o semântico fica em Import.
>
> Quando os notebooks existirem, me avise o nome do workspace e da pasta.

## 8. Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| O `als_kpi_completo` **nunca rodou no Fabric** (a T31 não passou da criação) | pode falhar na 1ª execução: tag `parameters`, `` `LakehouseOel`.bronze_s360.amostra `` resolvendo no Spark com schemas, bibliotecas | o `als_49_diagnostico` testa leitura das 5 tabelas, bibliotecas e escrita **antes**; falha aqui custa segundos. Qualquer erro volta ao repositório como correção + novo pacote |
| Cada ajuste vira uma nova colagem | iteração lenta | pacote regenerável em segundos; cenário A elimina a colagem manual (VFS salva direto). **Depois de 03/12 (T62, decisão de 01/12):** notebook de 3 células (parâmetros, carregador, execução) colado uma única vez nos itens das pipelines; o código vai num zip em `Files/als_oilmodel/codigo/`, e cada atualização passa a ser o upload de 1 arquivo. Importar o `.ipynb` não serve para isso, porque cria item novo e as pipelines continuam apontando para o antigo. Buscar o código no GitHub ou usar a integração Git do workspace ficou de fora: dependência externa, aprovação do Caio e admin em produção |
| Colagem manual de 10 células com erro | código diferente do testado | `MANIFESTO.md` com ordem e tamanho; a célula de fontes imprime cada arquivo gravado; preferir **importar o `.ipynb`** quando houver permissão de criar item |
| Sem licença, o Rafael perde o acesso no meio | trabalho parado | tudo que importa fica local: saída baixada em `data/saida/`, dashboard (a) gerado local, TMDL no repositório |
| Repositório é público | vazamento | notebooks baixados pela extensão vão para uma pasta **fora do repositório** (passo 0.4 do [18](18_passo_a_passo_rafael.md)); `data/`, `dist/` e `.xlsx` já estão no `.gitignore`; o pacote de colagem só tem código |
| CU só com o Caio | T33 sem métrica de capacidade | proxy: tempo de parede por célula × 2 vCores (mesmo método da T22, [06](06_plano_execucao.md) Fase 5) |
| Semântico exige Pro/PPU para criar/ler em capacidade pequena (a confirmar) | (b) fica com o Caio | (a) cobre a revisão com o cliente enquanto isso |

## 9. Fontes

- [Get started with the Fabric Data Engineering VS Code extension](https://learn.microsoft.com/en-us/fabric/data-engineering/setup-vs-code-extension) (modos local e VFS, pré-requisitos).
- [Create and manage Fabric notebooks in VS Code](https://learn.microsoft.com/en-us/fabric/data-engineering/author-notebook-with-vs-code) (criar, baixar, Publish, Update, kernel Fabric Runtime).
- [Develop Fabric notebooks in VS Code with VFS mode](https://learn.microsoft.com/en-us/fabric/data-engineering/author-notebook-with-vs-code-vfs-mode) (salva direto no workspace, lakehouse padrão, *Recent Runs*).
- [Explore lakehouses in VS Code](https://learn.microsoft.com/en-us/fabric/data-engineering/explore-lakehouse-with-vs-code) (preview e download de arquivos).
- [Roles in workspaces](https://learn.microsoft.com/fabric/fundamentals/roles-workspaces) (Viewer × Contributor). A documentação não diz explicitamente se um Viewer abre e roda um notebook de forma interativa; o diagnóstico do passo 1 do [18](18_passo_a_passo_rafael.md) resolve isso na prática.
