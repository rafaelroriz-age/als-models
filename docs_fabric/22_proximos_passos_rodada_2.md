# 22 · Próximos passos: Rodada 2 com os 2 notebooks (16/11/2026)

> Roteiro exato para fechar a Rodada 2 do [06](06_plano_execucao.md) §6 usando **só os 2 notebooks que o Caio já criou**, e para atender o pedido do Caio de um relatório **menos técnico** para o pessoal do laboratório. Detalhe de cada clique continua em [18](18_passo_a_passo_rafael.md). Marque cada caixa.

## 1. O que os resultados entregues mostram

| Arquivo | O que é | Leitura |
|---|---|---|
| `Notebook_1.html` | Export da execução de **11/11** do `als_kpi_completo` (12 células) | Mesmos números já registrados em [09](09_conexao_e_consumo_fabric.md) §0: G4 104/104, `forecast_consumo` 10.734.834 linhas, `pct_achieved` 317.616, `alertas` 280. Nada novo |
| `data/consumo_als.csv` | Recorte de **1.000 linhas** do `forecast_consumo` | Só nível cliente, só 35 clientes, só histórico (2023-11 a 2026-10). `prev_p50` e `potencial` vazios nas 1.000 linhas. Modelo `ingenuo_sazonal_dev+7375cd8359fc` (o de 11/11) |
| `data/potencial_alcancado.csv` | Recorte de **1.000 linhas** do `pct_achieved` | `potencial_12m` e `pct_achieved` vazios em 1.000 de 1.000 |
| `data/alertas_als.csv` | `alertas` **completo** (280 linhas) | Todos `queda`, nível cliente, out/2026, base = ano anterior |

**Conclusão.** Os arquivos confirmam as três pendências de 11/11 e não trazem informação nova:

1. **O modelo ainda é o ingênuo sazonal.** A previsão repete o ano passado. Falta rodar o backtest (T41).
2. **O potencial e o % Achieved estão vazios.** Nenhum cliente tem potencial na versão que rodou. O código novo já liga o potencial (T43).
3. **`sem_segmento` é o maior segmento previsto** e gera 86 dos 280 alertas (Bloco H).

**Cuidado com exportação.** Os dois CSVs grandes pararam em 1.000 linhas, que é o limite da exportação usada. Não servem para conferir totais. Para conferir, use o relatório na tela (célula final de cada notebook), que já soma tudo dentro do Fabric.

## 2. Estado do código hoje (local)

- O código das tarefas T42 a T45 (backtest no Fabric, calibração da faixa, modelo vencedor no pipeline, snapshot, alertas com base mínima) está pronto, **ainda não commitado**.
- `pytest`: **339 testes passando** (16/11).
- Pacote regerado em 16/11 com `python scripts/fabric_colar.py`:

| Pacote | Células | Para quê |
|---|---|---|
| `dist/colar/als_kpi_backtest/` (+ `.ipynb`) | 17 | Mede o erro de cada modelo no passado e escolhe o de cada nível |
| `dist/colar/als_kpi_completo/` (+ `.ipynb`) | 18 | Pipeline mensal: previsão, potencial, % Achieved, alertas e relatório |
| `dist/colar/als_49_diagnostico/` | 7 | **Rodar primeiro (Passo 0).** Nunca foi executado. Em 11/11 rodou só o pipeline |

## 3. Como usar os 2 notebooks

Não é preciso pedir notebook novo ao Caio.

| Notebook | Uso a partir de agora | Por quê |
|---|---|---|
| **Notebook_1** (já tem o `als_kpi_completo` de 11/11) | Continua sendo o **pipeline mensal** (`als_kpi_completo`, 18 células) | É o que gera as saídas que o semântico e o relatório leem |
| **2º notebook** (o que recebeu o `als_49_diagnostico`) | Primeiro roda o **diagnóstico** (Passo 0), depois vira o **backtest** (`als_kpi_backtest`, 17 células) | O diagnóstico ainda não rodou. Ele confirma o acesso antes do backtest. O backtest roda poucas vezes (agora e quando o modelo for revisto) |

Os diagnósticos de segmento e de laboratório (T49, T52), quando o código estiver pronto, entram como **células extras no fim do 2º notebook**. Não viram um 3º notebook.

**Ordem obrigatória:** primeiro o backtest (2º notebook), depois o pipeline (Notebook_1). O pipeline lê o resultado do backtest (`saida/backtest/vencedores.json` e `calibracao.parquet`). Se rodar na ordem inversa, ele volta a usar o ingênuo sazonal.

---

## Passo A · Antes do Fabric (local, Claude faz, ≈ 1 dia)

- [ ] **A1. Commitar o código pronto** (T42–T45 e o pacote do backtest). Peça: *"commita o trabalho pendente do Bloco G"*.
- [ ] **A2. Relatório para o laboratório (T57).** Peça: *"faça a T57 com a versão do relatório para o laboratório"*. O que vai mudar na célula final dos dois notebooks:
  - **Parte 1, "Resumo para o laboratório"** (o que o Caio repassa ao pessoal): 4 números, cada um com uma comparação (no formato "72,5 mil amostras previstas para novembro, X% abaixo de novembro do ano passado"); 3 frases em linguagem simples; tabela por segmento com seta de subida ou queda; lista dos clientes em queda com "o que fazer com isso".
  - **Parte 2, "Detalhe técnico"** (para o Caio e para nós): G4, linhas, modelo por nível, WAPE, cobertura. Fica no fim, separada por uma linha.
  - Palavras trocadas na Parte 1 ([20](20_plano_checklist_caio_labs_e_sem_segmento.md) §5): `p50` vira **previsão**; `p10–p90` vira **faixa provável** ("o número deve ficar entre X e Y"); `% Achieved` vira **quanto do potencial já usamos**; `sem_segmento` vira **clientes sem segmento cadastrado**; nenhum nome de tabela, função ou sigla.
  - Dois textos para copiar: um abaixo de `COPIE PARA O LABORATÓRIO` (só a Parte 1) e outro abaixo de `COPIE PARA O CAIO` (tudo).
  - Guia de 1 página em `docs_fabric/21_guia_didatico_para_o_time.md` para mandar junto na primeira vez.
- [ ] **A3. Regerar o pacote** depois da A2: `python scripts/fabric_colar.py`. Conferir que o `MANIFESTO.md` de cada pasta mostra 17 (backtest) e 18 (completo) células, ou o número novo que o Claude informar.
- [ ] **A4. Combinar com o Caio** (mensagem curta, Teams):

  > Caio, vou usar o 2º notebook (o do diagnóstico) para o backtest, que escolhe o modelo. É a execução mais pesada do projeto (1–2 h no total, em duas partes). Qual horário é melhor para não pesar na capacidade? Depois rodo de novo o Notebook_1 com o modelo escolhido. O relatório agora tem uma parte em linguagem simples para o laboratório.

## Passo 0 · Diagnóstico de acesso no 2º notebook (Fabric, 10 min)

Nunca foi rodado. Roda antes do backtest, no mesmo 2º notebook. Detalhe das causas de falha em [18](18_passo_a_passo_rafael.md) passo 4.

- [ ] **0.1 Colar.** Abrir o 2º notebook. Colar as 7 células de `dist/colar/als_49_diagnostico/`, na ordem `01` a `07` (ou importar `dist/colar/als_49_diagnostico.ipynb`).
- [ ] **0.2 Lakehouse.** `LakehouseOel` anexado e marcado como padrão.
- [ ] **0.3 Executar tudo.** Ler a última célula: `RESUMO: n OK, m FALHA`.
- [ ] **0.4 Se houver FALHA.** Conferir a causa na tabela do passo 4 do doc 18 e mandar o texto da falha ao Claude. Não seguir para o backtest enquanto a leitura das tabelas ou a escrita em `Files/` falharem.
- [ ] **0.5 Se tudo OK.** O resultado fica em `Files/als_oilmodel/saida/_diagnostico.json`. Seguir para o Passo B.

## Passo B · 2º notebook: backtest (Fabric, 1–2 h)

- [ ] **B1. Limpar.** Com o Passo 0 OK, apagar as células do diagnóstico.
- [ ] **B2. Colocar o código.** Opção 1, mais rápida: se o Caio puder, importar `dist/colar/als_kpi_backtest.ipynb` por cima. Opção 2: colar as 17 células de `dist/colar/als_kpi_backtest/`, na ordem `01` a `17`, uma célula de código por arquivo (`Ctrl+A`, `Ctrl+C` no arquivo, **+ Code**, `Ctrl+V`).
- [ ] **B3. Lakehouse.** Painel *Lakehouses*: `LakehouseOel` anexado e marcado como **padrão**.
- [ ] **B4. Parâmetros, 1ª parte.** Na célula 1, deixar `niveis = "segmento,cliente"`. Não mexer no resto.
- [ ] **B5. Executar tudo.** Anotar o tempo das células 13, 14, 15 e 16. A 15 é a pesada e imprime uma linha por nível e modelo.
- [ ] **B6. 2ª parte.** Na célula 1, trocar para `niveis = "equipamento"`. Executar tudo de novo e anotar os mesmos tempos. A célula 16 junta os resultados das duas partes.
- [ ] **B7. Copiar o resultado.** Na célula 17, copiar o texto abaixo de `COPIE DAQUI` e mandar ao Claude.

**Está certo quando** a célula 16 termina sem erro e o texto da 17 traz, para cada nível (segmento, cliente, equipamento): o modelo escolhido, o erro por horizonte e a cobertura da faixa.

**Se aparecer `Create MLExperiment failed, status_code: 403 ... FeatureNotAvailable`** (16/11): é o autolog do MLflow, que o Fabric liga por padrão, sem permissão de experimentos. Corrigido no pacote de 16/11 à noite: recolar o pacote novo (a célula 13 tem `mlflow.autolog(disable=True)`) e rodar **todas as células a partir da 1**. Rodar só da 13 em diante dá `No module named 'src'` quando a sessão reiniciou, porque o código embutido em `/tmp` some (a célula 13 agora avisa isso com uma mensagem clara).

**Se a célula 16 der `NameError: name 'SAIDA_BT' is not defined`** (17/11): a sessão do Spark expirou entre a 15 e a 16 (a 15 terminou às 19:55 de 16/11 e a 16 rodou às 08:22 de 17/11, em sessão nova; o Fabric encerra a sessão após ~20 min parada). Todas as variáveis somem. Rodar **Executar tudo** de novo, sem pausa entre as células. Desde o pacote de 17/11 a célula 15 grava um checkpoint `saida/backtest/_prev_<niveis>_<AAAAMM>_o6_h6_a20000.parquet`: na nova execução ela reaproveita as previsões em segundos (imprime `checkpoint reaproveitado`), e só as células 13–14 (leitura, ~11 min) rodam de novo. Medido em 16/11 (segmento+cliente): células 13–15 = 1042 s, sendo a 15 = 5 min 30 s (cliente: theta 112 s, lgbm 207 s; 464.910 previsões). Os avisos *Data skew* (12–32 MB por tarefa) são só informativos.

**Se falhar:** copiar o final da mensagem de erro (a partir de `Caused by:` quando houver) e mandar ao Claude. Se a sessão cair no meio, rodar de novo da célula 2 em diante. As fontes em `/tmp` somem quando a sessão reinicia.

## Passo C · Notebook_1: pipeline com o modelo escolhido (Fabric, 30–60 min)

Só depois do Passo B ter terminado sem erro.

- [ ] **C1. Limpar.** Abrir o Notebook_1. Apagar as 12 células de 11/11. A versão nova tem 18.
- [ ] **C2. Colocar o código.** Importar `dist/colar/als_kpi_completo.ipynb` ou colar as 18 células de `dist/colar/als_kpi_completo/`, na ordem.
- [ ] **C3. Lakehouse.** `LakehouseOel` anexado e padrão.
- [ ] **C4. Executar tudo.** Anotar o tempo das células 14, 15 (a pesada), 16, 17 e 18.
- [ ] **C5. Conferir as linhas-chave:**

| Célula | Deve mostrar | Se mostrar outra coisa |
|---|---|---|
| 16 | `modelos: {...}` com um modelo por nível **diferente de** `ingenuo_sazonal` | O backtest não gravou `vencedores.json`. Voltar ao Passo B |
| 16 | `'reprovadas': []` | Mandar o texto ao Claude |
| 17 | `falhas: 0; ainda não geradas (esperado na dev): forecast_vendas` | `ainda não geradas: ... backtest_metricas`: o backtest não foi lido (ver 16). Até o pacote de 17/11 a célula contava essas ausências como falha (`falhas: 1` ou `2`) e o relatório da 18 não; desde 17/11 as duas usam a mesma regra |
| 18 | Relatório com a Parte 1 e a Parte 2 | — |

- [ ] **C6. Copiar os dois textos** da célula 18: o de `COPIE PARA O CAIO` vai para o Claude; o de `COPIE PARA O LABORATÓRIO` fica guardado para o Passo E.

## Passo D · Conferir as metas da Rodada 2 (Claude faz, com o texto do Passo C)

Mande os textos de B7 e C6 e os tempos anotados. O Claude confere estas metas ([06](06_plano_execucao.md) §6) e registra em 09 §0, 16, 19 e no BACKLOG (T41 e T47 `done`, T33 com os tempos):

| Meta | Valor de 11/11 | Esperado agora |
|---|---|---|
| Modelo por nível | ingênuo sazonal em todos | Vencedor do backtest (o ingênuo só fica onde nenhum modelo o bater) |
| Cobertura da faixa p10–p90 | não medida | entre 0,75 e 0,85 |
| Clientes com potencial | 0 de 3.005 | a maioria dos clientes ativos com potencial > 0 |
| % Achieved | vazio | mediana preenchida |
| Linhas de `forecast_consumo` | 10,7 milhões | cerca de 4 milhões (nível equipamento enxuto) |
| Alertas | 280, todos `queda` | separados em `queda` e `sem envio`, com base mínima |

Se alguma meta falhar, o Claude corrige no código, regera o pacote e só o notebook afetado é recolado.

## Passo E · Mandar o resultado (≈ 15 min)

- [ ] **E1. Para o Caio:** o texto completo (`COPIE PARA O CAIO`) + a frase "Esta é a primeira previsão com modelo escolhido por teste no histórico".
- [ ] **E2. Para o laboratório (via Caio):** só o texto `COPIE PARA O LABORATÓRIO` + o guia de 1 página (doc 21). Pergunte ao Caio se a linguagem ficou boa; o retorno dele ajusta a próxima versão.
- [ ] **E3. Não exportar CSV** para conferir números (limite de 1.000 linhas). Se alguém pedir os dados, o caminho é o modelo semântico (T35), depois desta rodada.

## Passo F · Pendências com o Caio (mesma conversa do Passo A4 ou do E1)

Fechar a T55 com estas respostas:

1. O 2º notebook pode ficar como backtest e receber depois as células de diagnóstico de segmento e laboratório?
2. Os nomes dos 4 laboratórios do Brasil (os de fora são Chile, México, Tchéquia e Turquia).
3. Quais são os "2 modelos semânticos" e se o de consumo pode ser publicado agora, em Import (T35).
4. O consumo de CU das execuções dos Passos B e C (Capacity Metrics), com o horário que você rodou.
5. Se pode gravar tabelas `als_dev_*` no lakehouse (T56). Sem resposta por escrito, continua desligado.

## Depois da Rodada 2

A Rodada 3 (segmento, laboratório e família) começa pelo local: T48 (causas do `sem_segmento`), código de T49 e T52 (células extras no 2º notebook), T50 e T53. Planejamento em [06](06_plano_execucao.md) §6 e [20](20_plano_checklist_caio_labs_e_sem_segmento.md).

## Resumo em 8 linhas

```text
A  local: commitar Bloco G, T57 (relatório para o laboratório), regerar pacote, avisar o Caio
0  2º notebook: colar als_49_diagnostico (7), executar, ler RESUMO; falha → Claude
B  apagar o diagnóstico, colar als_kpi_backtest (17), niveis=segmento,cliente, executar
B  mesma coisa com niveis=equipamento; copiar texto da célula 17
C  Notebook_1: apagar as 12 células, colar als_kpi_completo (18), executar
C  conferir célula 16 (modelo ≠ ingênuo) e 17 (falhas: 1); copiar os 2 textos da 18
D  mandar textos + tempos ao Claude; ele confere as metas e registra
E  Caio recebe o texto completo; laboratório recebe só a Parte 1 + guia
F  fechar T55 com o Caio (2º notebook, labs do Brasil, semânticos, CU, tabelas)
```
