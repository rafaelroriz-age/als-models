# 42 · Passo a passo no Fabric da próxima fase (16/12/2026 a 04/01/2027)

> Escrito em qua 16/12/2026 para o Rafael. Junta num roteiro só: a 2ª rodada da frequência real (T153 corrigida), a aderência com o de-para de família (T154), a volta do `als_kpi_backtest` ao original antes da virada do mês, a virada de 01/01/2027, a mensagem à Bianca (T150), as decisões que só você toma e as sugestões para a fase.
>
> Fontes: [31](31_notebooks_sem_semantico_e_pipelines.md) §3, [39](39_comandos_e_mapa_da_documentacao.md) §1–§2, [38](38_calculadora_v9_bianca.md) §3.1, §4, §4.1 e §5, [37](37_reuniao_churn_aderencia_2026-12-02.md) §9–§12, [40](40_prompt_claude_chrome_pipeline.md), [13](13_revisao_alinhamento_reuniao_2026-10-21.md) D55–D62 e §5, [18](18_passo_a_passo_rafael.md) (rotina mensal), [29](29_plano_vigente_entrega_03-12.md) §D.4, [BACKLOG](../BACKLOG.md).
>
> Marcações: **[F]** conferido no repositório ou na pasta do OneLake em 16/12 · **[S]** suposição, não testada · **[C]** depende de outra pessoa (Caio, Luiz, Bianca, Icaro).

---

## Executado em 17/12/2026 (vale sobre o texto abaixo) [F]

- **§3 feito:** frequência (2ª rodada, 99 s) e aderência com de-para (272 s, 36 ids com janela, G4 aprovado, Gold gravada) rodaram numa **célula temporária**, já apagada (D64). O backtest não foi sobrescrito: **§3.4 e §5.2 não são necessários**.
- **§4 feito:** arquivos em `data/saida/`; resultados em [38](38_calculadora_v9_bianca.md) §4.1 e [13](13_revisao_alinhamento_reuniao_2026-10-21.md) D64. `nunca_coletado` subiu de 757.815 para 758.070 porque os dados mudaram.
- **§5.1 feito:** não existe `als_pl_mensal`. Agendamentos por notebook (D65): backtest dia 1 às 03:00, mensal dia 1 às 05:00, diário 07:00. **A virada roda sozinha**; onde o texto diz `als_pl_mensal`, leia "os agendamentos dos notebooks". Decisão 9 do §8 encerrada.
- **Relatórios (conferido em 17/12, 07:05):** o executivo de consumo já traz a perda progressiva nova (equipamento parado 166.026, corte 19.495). O **técnico de consumo não tem essa seção**: o diário só copia o `relatorio_tecnico.html` da rodada mensal de 09/12. Conferir na virada (§6) se ela aparece.
- **SharePoint resolvido (D66):** a pipeline já copia os relatórios e atualiza o link oficial às 10:40; o Luiz já concede a permissão. Sem cópia à mão.
- **Ainda falta:** mensagem à Bianca (§7) e conferência da virada (§6).

## Reunião de validação: rodado em 17/12/2026 à tarde [F]

- O `als_61_reuniao_validacao` rodou numa célula temporária no fim do `als_kpi_backtest`, depois apagada (o notebook voltou a 45 células). Os arquivos estão em `saida/reuniao_validacao/`, e a Gold `als_fc_unidades`, `als_fc_maquinas_reativar`, `als_fc_plano_segmento` e `als_fc_kpis_resultado` tem o corte 01/12. Resultados e decisões no [43](43_reuniao_validacao_2026-12-14.md).
- **Na virada (§6):** os KPIs de resultado do corte 01/01 só aparecem se a célula rodar de novo com `data_corte=2027-01-01`, porque nenhum notebook agendado grava essas tabelas. A comparação "antes × depois" depende disso ou da recolagem ([43](43_reuniao_validacao_2026-12-14.md) §9).
- **Atualização 17/12 à noite (T165, D68):** o `als_kpi_mensal` foi recolado e grava essas tabelas todo mês (etapa 2b); na virada de 01/01 os KPIs, as unidades e as máquinas a reativar saem sozinhos, junto com o índice sazonal só em Sugar cane e Power Plants. Na conferência da virada, ver no log do mensal as linhas "unidades:", "máquinas a reativar", "KPIs" e "versão do modelo: …indice_sazonal=Power Plants;Sugar cane".

## Balanço das tarefas do Raio X (reunião de 02/12, ata `Raio X.docx`) em 17/12/2026 [F]

Todas viraram tarefa no BACKLOG e estão `done`, mas "done" quer dizer código testado; nem tudo rodou no Fabric ou foi validado.

| Tarefa da ata | Dono | Tarefas | Situação em 17/12 |
|---|---|---|---|
| Rascunho de previsão e aderência | Icaro | T139, T143 | Rodado no Fabric; Gold `als_fc_aderencia_hierarquica` e `als_fc_churn_progressivo` (D64) |
| Planilha da Bianca nas regras | Caio | T140, T147, T148, T154 | Feito: tabela por família, de-para com o S360 (21 de 22 famílias, D63) |
| Regras de churn (frequência, segmento, sazonalidade) | Icaro, Caio | T141, T156 | Janela por família em uso na perda progressiva; janela por segmento e pausa da cana desligadas até validação (D54) |
| Segmento Zoho × S360 | Diego | T142 | Rodado em 17/12 (114 s): o Zoho cobre 91,1% das amostras (56% dos clientes); o S360 não acrescenta nada ([37](37_reuniao_churn_aderencia_2026-12-02.md) §7.1) |
| Piloto de aderência | Icaro, Diego | T143 | Rodado (C01–C10); falta apresentar ao grupo |
| Alertas automáticos | Icaro, Caio | T144 | Só desenho e código; não rodado em base real, não gravado, sem envio ao CRM (limites e canal: Caio/Icaro) |
| Onboarding sem primeiro envio | Max | T145 | Rodado em 17/12 (87 s): 378 clientes, R$ 26,19 mi; 39 são onboarding (R$ 2,39 mi) ([37](37_reuniao_churn_aderencia_2026-12-02.md) §6.1) |

Fora de qualquer tarefa: região na regra de churn (sem coluna na base), falha/intervenção/máquina parada (R7, depende de retorno sem digitação), ROI no relatório executivo (conta pronta em `alertas_crm.roi_estimado`, não exibida) e conteúdo para marketing/CS.

**A Calculadora v9 responde?** Em parte: dá frequência e sazonalidade para 22 famílias (40% dos equipamentos ativos; o resto usa 6 meses), com 70 linhas sem uso informado e 4 células erradas. Não responde região, consumo real nem Potencial. As duas perguntas à Bianca (§7) não bloqueiam (D61).

## 0. Onde estamos hoje (16/12, conferido pela pasta do OneLake) [F]

| O quê | Situação |
|---|---|
| Diário (`als_kpi_diario`) | rodou hoje às 07:03; `medidas_diario.parquet` e os 4 relatórios de 16/12 07:04 em `saida/relatorios/` (nome fixo + cópia com carimbo) |
| Mensal e backtest | última saída de 09/12 (19:12; `manifesto.json` 19:17), corte 01/12/2026 |
| `frequencia_real/` | 1ª rodada de 15/12 (10 CSV + `resumo.json`), **antes** da correção do commit `42190785` (teto de 8.760 h por ano e tipo ESPECIAL fora das horas de óleo). Precisa rodar de novo |
| `aderencia/` | 1ª rodada de 15/12, **sem** janela por família (`familias_com_janela: 0`), aderência geral 10,4% com base "cadastro" |
| T154 (de-para família) | **fechada em 16/12** (commit `0abd12d6`, D63): 21 das 22 famílias casadas pelo código do modelo (17 alta, 3 média, 1 baixa, 1 sem correspondência). Pacote do `als_60_aderencia_hierarquica` regerado com `janelas_familia` preenchido (36 ids, 66.912 dos 167.036 equipamentos ativos = 40%) |
| Item `als_kpi_backtest` no Fabric | pela D60, é ele que recebe a frequência e a aderência por um momento. Hoje deve estar com o código do backtest; **tem de terminar a fase com o código do backtest** |
| Consulta de classe (`resumo_cliente`, último corte) | **feita** (print do Rafael, 16/12): churn 1.330, recorrente 725, não recorrente 643, zerado 156, novo 132, reativado 37; total 3.023 |

---

## 1. Checklist com datas (o resumo de tudo)

| Quando | Onde | O que | Quem | Pronto quando |
|---|---|---|---|---|
| **qua 16/12** (hoje) | Teams ou e-mail | Enviar a mensagem à Bianca (§7) | Rafael | mensagem enviada |
| **qua 16/12 ou qui 17/12** | terminal | Conferir se o pacote da aderência com de-para está pronto (§2.1) | Rafael (ou o agente) | sabe se a sessão terá 1 ou 2 notebooks |
| **qui 17/12** (sessão de ~45 min) | VS Code + Fabric no navegador | Sessão única: frequência → aderência (se pronta) → **recolar o backtest** (§3) | Rafael | backtest original de volta no item |
| **qui 17/12**, logo depois | terminal | Trazer os arquivos e conferir (§4) | Rafael; o agente analisa | `resumo.json` com os campos novos |
| **sex 18/12**, de manhã | navegador | Ver o relatório de consumo do diário das 07:00 com a perda progressiva nova (§4.4) | Rafael | seção de perda progressiva com janela por família |
| **sex 18/12** | Fabric (só olhar) | Conferir o agendamento do dia 1 (§5.1) | Rafael | sabe se 01/01 roda sozinho |
| ~~até qua 23/12~~ | — | SharePoint automático pela pipeline, permissão concedida pelo Luiz (D66) | — | feito |
| 24/12, 25/12 | — | Feriado. Nada a fazer; o diário roda sozinho às 07:00 | — | — |
| **qua 30/12** | Fabric (só olhar) | Confirmação de segurança: o item `als_kpi_backtest` é o backtest (§5.2) | Rafael | 1ª célula de texto diz `# als_kpi_backtest` |
| **sex 01/01, 05:00** | Fabric (sozinho) | A `als_pl_mensal` roda backtest → mensal → diário (corte 01/01/2027) | ninguém | — |
| **sáb 02/01 ou seg 04/01** | terminal + navegador | Conferir a virada (§6) | Rafael | `conferir_saida.py` sai com 0 e os 4 relatórios com corte 01/01 |
| **seg 04/01**, depois das 10:40 | SharePoint (só olhar) | Conferir que o link oficial mostra os relatórios com corte 01/01 (§6.4) | Rafael | "Modificado" de 04/01 nos arquivos |

---

## 2. Antes de abrir o Fabric (no seu computador)

### 2.1 O pacote da aderência com o de-para está pronto? (terminal, 2 min)

A aderência só vale a pena rodar de novo **com** o de-para da T154: sem ele, ela repete a 1ª rodada (nenhuma família com janela, cana e grãos com perda inflada).

```powershell
git log --oneline -5
python -c "import json;nb=json.load(open('dist/fabric/als_60_aderencia_hierarquica.ipynb',encoding='utf-8'));print([l.strip()[:120] for c in nb['cells'] for l in ''.join(c['source']).splitlines() if l.strip().startswith('janelas_familia')])"
Get-Item dist\fabric\als_60_aderencia_hierarquica.ipynb | Select-Object LastWriteTime
```

Está pronto quando as três coisas são verdade:
1. Há um commit da T154 que **não** diz "parcial" (o de 09/12, `ff637d05`, é o parcial).
2. A data do `dist/fabric/als_60_aderencia_hierarquica.ipynb` é **posterior** a esse commit (o de 16/12 17:43 é anterior e não serve).
3. A linha `janelas_familia = ...` da célula de parâmetros **não** está vazia (`""`): tem de trazer as famílias com a janela em meses.

> **Por que o item 3 importa [F]:** o pacote do Fabric leva o código de `src/`, mas **não** leva a pasta `specs/`. Dentro do Fabric, o notebook só enxerga a janela da família se ela vier no parâmetro `janelas_familia`. Se o parâmetro estiver vazio, a rodada sai com `familias_com_janela: 0` de novo, mesmo com a T154 fechada. Nesse caso, peça ao agente para regerar o pacote com o parâmetro preenchido.

> **Situação em 16/12, fim do dia [F]:** pronto. Commit `0abd12d6` (T154 fechada), `dist/fabric/als_60_aderencia_hierarquica.ipynb` regerado depois dele, `janelas_familia` com 36 ids (399 caracteres). Os comandos acima servem só para confirmar que ninguém regerou o pacote antigo por cima.
>
> **O que muda com a janela (38 §3.1):** 23 ids ficam com 6 meses (igual à base, sem efeito), 9 com 8 meses (caminhões, moto-bomba, feller), 2 com 9 meses (colheitadeira, skidder) e 2 com 12 meses (trator de pneu e forwarder). **A cana não muda:** a colhedora de cana tem 9 meses de uso, o que dá janela de 6 meses, igual à base. Quem muda é grãos (trator e colheitadeira) e caminhões. A expectativa de que "cana deixa de ficar inflada" não se confirma por este caminho; para a cana, o que pesa é a pausa sazonal por segmento (decisão 3).

**Se não estiver pronto:** faça a sessão só com a frequência (§3, passos 3.1, 3.2 e 3.4). A aderência fica para uma 2ª sessão, com o mesmo cuidado de recolar o backtest ao final.

### 2.2 Abrir o VS Code certo (1 min)
- Abra a pasta do **repositório** (não a janela `fdefs:/Workspaces/...`), com a extensão do Fabric conectada à conta da empresa ([18](18_passo_a_passo_rafael.md) passo 0.5).
- Na barra lateral da extensão, abra o workspace **O&L Global - Prod - DA** → **Notebooks** → `als_kpi_backtest` uma vez. Isso baixa a cópia que o `fabric_mesclar.py` usa para manter o lakehouse do item.

---

## 3. A sessão no Fabric (qui 17/12, ~45 min no total)

Regra da sessão: **começa e termina com o backtest original no item `als_kpi_backtest`**. No meio, o item recebe por um momento a frequência e, se pronta, a aderência (D60). Se algo der errado no meio, pule direto para o passo 3.4 antes de fechar.

### 3.1 Colar a frequência real dentro do item do backtest (VS Code, 3 min)

1. Terminal:
   ```powershell
   python scripts/fabric_mesclar.py als_kpi_frequencia_real --em als_kpi_backtest --clipboard als_kpi_frequencia_real
   ```
   Deu certo se aparece `als_kpi_frequencia_real: N células de código, lakehouse LakehouseOel -> dist\fabric\als_kpi_frequencia_real.ipynb`, o aviso `ATENÇÃO: cole dentro do item als_kpi_backtest...` e `JSON de als_kpi_frequencia_real copiado para a área de transferência`.
   - Se aparecer `lakehouse NÃO ENCONTRADO`: abra o `als_kpi_backtest` pela extensão (passo 2.2) e rode o comando de novo.
2. Na extensão: `als_kpi_backtest` → arquivo `als_kpi_backtest.ipynb` → botão direito → **Open With...** → **Text Editor** → `Ctrl+A`, `Ctrl+V`, `Ctrl+S`. O salvar grava no Fabric.
3. Se perdeu a área de transferência: rode o comando do item 1 de novo (ele não fala com o Fabric).

### 3.2 Rodar a frequência (Fabric no navegador, ~2 min de execução)

1. No navegador: workspace **O&L Global - Prod - DA** → `als_kpi_backtest` (agora com o conteúdo da frequência; a 1ª célula de texto diz `# als_kpi_frequencia_real`). Se ainda mostrar o backtest, atualize a página (F5).
2. **Executar tudo**. Não digite nas células (o salvamento automático está ligado).
3. Tempo: cerca de **75 s** de execução, mais o início da sessão Spark (1 a 3 min) [S: início].
4. **Deu certo** se a última célula imprime `gravados 10 CSV + resumo.json em .../saida/frequencia_real | tempo total N s`. Só leitura; grava só CSV em `Files/als_oilmodel/saida/frequencia_real/`; nenhuma tabela.
5. **Se der erro:** copie o final da mensagem (a partir de `Traceback`, `RuntimeError` ou `Caused by:`) e mande ao agente. **Não corrija o código no Fabric.** Siga para o 3.3 (se a aderência estiver pronta) ou para o 3.4.

### 3.3 Colar e rodar a aderência com o de-para (só se o §2.1 deu "pronto"; ~15 min)

1. Terminal:
   ```powershell
   python scripts/fabric_mesclar.py als_60_aderencia_hierarquica --em als_kpi_backtest --clipboard als_60_aderencia_hierarquica
   ```
   Mesmos sinais do 3.1, com `als_60_aderencia_hierarquica` no nome.
2. Colar no mesmo item `als_kpi_backtest`, do mesmo jeito (Open With → Text Editor → `Ctrl+A`, `Ctrl+V`, `Ctrl+S`).
3. No navegador, atualize a página; a 1ª célula de texto diz `# als_60_aderencia_hierarquica`. **Executar tudo**.
4. Tempo: alguns minutos [S: a 1ª rodada não registrou o tempo; o notebook imprime `tempo total N s` no fim].
5. **Deu certo** se aparecem:
   - `contrato churn_progressivo (G4): aprovado`;
   - `janela da família em N famílias` com **N maior que zero** (na 1ª rodada foi 0);
   - `gold: [...]` com `als_fc_aderencia_hierarquica` e `als_fc_churn_progressivo` (o pacote de produção grava na Gold, `ds_forecast`, só tabelas com prefixo `als_fc_*`, D27; regrava o corte 01/12, sem duplicar);
   - `tempo total N s`.
6. **Atenção ao efeito:** os relatórios de consumo leem a perda progressiva desta saída. O diário de amanhã (18/12, 07:00) já mostra os números novos, e o mensal de 01/01 leva as medidas de "Perda progressiva" e "Aderência" ao `als_fc_medidas_consumo`.
7. **Se der erro:** mande o final da mensagem ao agente e siga para o 3.4. A saída anterior (de 15/12) continua no lugar se o erro vier antes da gravação.

### 3.4 Recolar o backtest original (OBRIGATÓRIO, 3 min)

Sem este passo, no dia 01/01 às 05:00 a `als_pl_mensal` roda a aderência (ou a frequência) no lugar do backtest, e a rodada mensal sai com o backtest de 01/12 misturado (o `conferir_saida.py` reprova, 31 §3.9).

1. Terminal:
   ```powershell
   python scripts/fabric_mesclar.py als_kpi_backtest --clipboard als_kpi_backtest
   ```
   Deu certo se aparece `als_kpi_backtest: N células de código, lakehouse LakehouseOel` e `JSON de als_kpi_backtest copiado`. **Sem** o aviso "ATENÇÃO: cole dentro do item".
2. Colar no item `als_kpi_backtest` (Open With → Text Editor → `Ctrl+A`, `Ctrl+V`, `Ctrl+S`).
3. No navegador, atualize: a 1ª célula de texto diz `# als_kpi_backtest`. **Não precisa executar**: quem roda o backtest é a pipeline no dia 1.
4. Os outros dois notebooks da operação (`als_kpi_mensal` e `als_kpi_diario`) **não mudaram**: não cole nada neles.

---

## 4. Trazer os arquivos e conferir (terminal, ~10 min, logo depois da sessão)

### 4.1 Copiar da pasta do OneLake (D62)

```powershell
python scripts/onelake_copiar.py frequencia_real aderencia
```
- Deu certo se lista os arquivos com a hora da cópia: 10 CSV + `resumo.json` de `frequencia_real/`, e `aderencia_hierarquica.parquet`, `churn_progressivo.parquet`, `piloto_clientes.csv` e `resumo.json` de `aderencia/`, **com a data de hoje** (se a aderência rodou).
- Se a data ainda é 15/12 ou aparece `não existe no OneLake`: no Explorador de Arquivos, `OneLake - Microsoft\O&L Global - Prod - DA\LakehouseOeL.Lakehouse\Files\als_oilmodel\saida`, botão direito na pasta → **Sync from OneLake**, espere 1 a 2 min e rode de novo.
- **Nunca grave, renomeie nem apague nada dentro de `OneLake - Microsoft`**: a pasta sincroniza com a produção.

### 4.2 O que olhar no `resumo.json` da frequência

```powershell
Get-Content data\saida\frequencia_real\resumo.json
```
| Campo | O que esperar | Se não for assim |
|---|---|---|
| `corte` | `2026-12-01` | avise o agente |
| `equipamentos_horas_ano_acima_teto` (novo) | maior que zero e bem menor que os 26.589 da 1ª rodada (são os horímetros com unidade trocada ou zerados) | se faltar o campo, rodou o código antigo: o pacote colado não era o corrigido; refaça 3.1–3.2 e 3.4 |
| `teto_horas_ano` | `8760.0` | idem |
| `qualidade.horas_oleo.descartadas_por_tipo` (novo) | maior que zero (as "horas" do tipo ESPECIAL) | idem |
| `equipamentos_com_horas_ano` | menor que 26.589 (os acima do teto saem) | avise o agente |

Depois disso, peça ao agente: "frequência real da 2ª rodada em `data/saida/frequencia_real/`, conferir `horas_ano_familia.csv` (Q3 e P90 até 8.760) e registrar no 38 §4.1".

### 4.3 O que olhar no `resumo.json` da aderência (se rodou)

```powershell
Get-Content data\saida\aderencia\resumo.json
```
| Campo | 1ª rodada (15/12) | O que esperar agora |
|---|---|---|
| `churn_progressivo.familias_com_janela` | 0 | **maior que 0**, perto de 36 (é o sinal de que o de-para entrou) |
| `churn_progressivo.etapas.corte_compartimento` | 19.535 | menor ou igual (famílias sazonais deixam de contar entressafra como corte) |
| `churn_progressivo.etapas.equipamento_parado` | 172.370 | menor ou igual, pelo mesmo motivo |
| `churn_progressivo.etapas.nunca_coletado` | 757.815 | igual (não depende da janela) |
| `geral.aderencia` | 0,104 | igual (a aderência usa 12 meses fixos, não a janela) |
| `churn_progressivo.clientes_pausa` | 0 | continua 0: o `resumo_cliente` não tem a classe `pausa_sazonal` (a consulta de classe confirmou) |
| `g4_aprovado` e `churn_progressivo.g4_aprovado` | `true` | `true` |

**Sobre o `conferir_saida.py`:** ele confere a rodada mensal e diária (contrato, cortes, medidas, relatórios). **Não** confere `frequencia_real/` nem `aderencia/` [F]. Para essas duas pastas, a conferência é a das tabelas acima. Rodar o `conferir_saida.py` agora não é necessário; ele entra na virada (§6).

### 4.4 No dia seguinte (sex 18/12, 2 min)

```powershell
python scripts/onelake_copiar.py relatorios
```
Abra `data\saida\relatorios\consumo_tecnico.html` no navegador, seção "Perda progressiva": a nota deve citar janela por família e os números de cana e grãos devem estar menores que no relatório de 16/12. Só vale se a aderência rodou no 3.3.

---

## 5. Antes da virada (18/12 a 31/12)

### 5.1 Conferir o agendamento do dia 1 (Fabric no navegador, só olhar, 5 min)

Os documentos não estão de acordo sobre o que está ligado (ver §10). Pela D60 e pelo combinado nesta fase: a `als_pl_mensal` roda no **dia 1 às 05:00** (Brasília), na ordem `als_kpi_backtest` → `als_kpi_mensal` → `als_kpi_diario`. O diário dos outros dias roda às 07:00 (agendamento visto rodando hoje, 07:03).

1. Workspace → abra a `als_pl_mensal` → **Agendar** (só leia): mensal, dia 1, 05:00, fuso de Brasília, ligado.
2. Confira as atividades: a primeira chama o item `als_kpi_backtest`.
3. **Não altere nem salve nada** (salvar muda a identidade com que a pipeline roda, 31 §3.7).
4. **Se não houver agendamento do dia 1:** a virada não roda sozinha. Opções (decisão 9 do §8): pedir ao Luiz ou ao Caio para agendar, ou rodar à mão na seg 04/01, na ordem backtest → mensal → diário (§6.5). Sem o mensal de corte 01/01, o diário de 02/01 em diante falha com `nenhuma previsão para 2027-01` [F: mesma situação do 31 §3.0].

### 5.2 Confirmação de segurança (qua 30/12, 1 min)
Abra o `als_kpi_backtest` no navegador: a 1ª célula de texto diz `# als_kpi_backtest`. Se disser `als_kpi_frequencia_real` ou `als_60_aderencia_hierarquica`, refaça o 3.4 na hora.

---

## 6. A virada de 01/01/2027 (sex, feriado) e a conferência (sáb 02/01 ou seg 04/01)

### 6.1 O que acontece sozinho
- 05:00: `als_pl_mensal` → backtest (corte 01/01/2027) → mensal (corte 01/01/2027, `GOLD PRONTA`) → diário (leitura 31/12, fecha dezembro).
- 07:00 de 01/01: o diário agendado também roda [S: os dois podem coincidir se o mensal passar de 2 h; a duração do backtest no Fabric nunca foi medida, 31 §3.9].
- 07:00 de 02/01: o diário lê 01/01 e precisa da previsão de janeiro, que só existe se o mensal rodou.

### 6.2 Conferir no Fabric (navegador, 10 min)
1. **Monitor** → execução da `als_pl_mensal` de 01/01: `backtest`, `mensal` e `diario` concluídos. Anote a duração de cada um (o tempo do backtest é o dado que falta para ajustar o tempo limite).
2. No `als_kpi_mensal`, última célula: `GOLD PRONTA`; e `G4 aprovado (todas as saídas): True`. Referência de 01/12: G4 327/328; a reprovação de 6 dos 13 recortes de cobertura (G5) é conhecida ([18](18_passo_a_passo_rafael.md), rotina mensal, item 2). Se o número de recortes reprovados subir, investigue antes de divulgar.
3. No diário: última linha `CHECAGEM OK ... Gold completa e medidas conferidas`.

### 6.3 Conferir no seu computador (terminal, 10 min)
```powershell
python scripts/onelake_copiar.py
python scripts/conferir_saida.py --fabric data/saida
```
- Deu certo se o `conferir_saida.py` termina com **código de saída 0**. No `conferencia.json`, o bloco `cortes` deve ter **todas** as tabelas com corte 2027-01-01, inclusive `backtest_metricas`, igual ao `manifesto.json`.
- Se `backtest_metricas` vier com corte 2026-12-01: o backtest não rodou (ou rodou o código errado no item). Avise o agente e não divulgue.
- Os 4 relatórios: nomes fixos e cópias com carimbo `_2027-01-0X_HHMM`; o executivo traz a data de leitura.
- Dezembro fecha com lançamento incompleto em 31/12 (em 30/11 novembro estava ~57% lançado). Comparações com dezembro não são para divulgar até o mês amadurecer (D42, D43).

### 6.4 SharePoint (seg 04/01, depois das 10:40, só conferir)
- A pipeline copia os relatórios e atualiza o link oficial às 10:40 (D66). Não há nada para subir à mão.
- Confira a coluna **Modificado** e abra um dos arquivos: "gerado em" no título da aba.
- Precisando da versão nova antes das 10:40: `python scripts/onelake_copiar.py relatorios` (saem em `data/saida/relatorios/`).

### 6.5 Se a virada não rodou sozinha
Na seg 04/01, à mão, nesta ordem e sem mudar parâmetros (vazio = corte 01/01/2027): `als_kpi_backtest` → **Executar tudo** → `als_kpi_mensal` → **Executar tudo** (`GOLD PRONTA`) → `als_kpi_diario` → **Executar tudo** (`CHECAGEM OK`). Depois, §6.3. Nunca fixe data na célula de parâmetros do item que a pipeline usa (31 §3.0).

---

## 7. Mensagem à Bianca (T150) — pronta para colar

O agente não envia. O parágrafo do Caio saiu (resolvido pela D61 em 16/12). Ficam as duas perguntas e o pedido das 4 células. Correção em relação ao rascunho do 38 §4: o "495" não é em horas (é 33 coletas × 15, a mesma conta dos 315 da planilha); a frase ficou sem unidade.

> Oi, Bianca. Obrigado pela planilha da Calculadora v9. Estamos usando ela como referência de frequência de coleta. Tenho duas perguntas e um pedido.
>
> **Pergunta 1:** o intervalo do motor passou de 250 h para 500 h (Agro, Construção/Mineração e Florestal), e na Florestal alguns compartimentos foram de 1.250 h para 1.500 h. Isso vale para todos os clientes ou só para algum perfil (tipo de óleo, equipamento novo)?
>
> **Pergunta 2:** a Escavadeira (556 máquinas com 2.000 h por ano) é frota real ou um exemplo? Ela responde por 78,5% da queda da v9: sem ela, a queda é de −27,0% (de 2.255 para 1.647 amostras por ano), e não de −19,5%.
>
> **Pedido:** na aba AGRO, quatro células precisam de correção. AF34, AF38 e AF39 (CAMINHÕES com diesel) têm zero digitado no lugar da fórmula de arredondar para baixo; com a fórmula, o bloco dá 33 coletas e um total de 495, e não 315. AJ29 (CAMINHÕES CANA com diesel) copia o total do bloco sem diesel; a fórmula certa é a soma do bloco com diesel, como em CAMINHÕES (AF29). Com a correção, o total com diesel vai de 12.656 para 12.881; o sem diesel (11.655) não muda. Se puder, preencha também os meses, horas ou km das famílias com mais volume (Escavadeira e caminhões).
>
> Uma última, opcional: existe outro estudo de frequência além desta planilha?

Depois de enviar: avise o agente para registrar "enviada em dd/mm" na T150 e no 13 §5.

---

## 8. Decisões que só você toma (com recomendação)

| # | Decisão | Opções | Recomendação |
|---|---|---|---|
| 1 | Rodar a aderência já nesta sessão? | (a) sim, com o pacote da T154; (b) só a frequência agora | **(a) se o §2.1 der "pronto"**; senão (b). O de-para da T154 usa o `modelos_familia.csv` da 1ª rodada, que a correção da frequência não muda; então as duas cabem na mesma sessão |
| 2 | Usar o de-para com confiança média ou baixa, ou esperar a Bianca? | (a) só "alta"; (b) "alta" e "média"; (c) tudo | **(b), e é o que o pacote já faz**: alta e média entram na janela da família; a baixa (Plataformas) e a sem correspondência (Motoniveladora 6WD) ficam com a janela padrão de 6 meses. A lista de validação para a Bianca (38 §3.1: tratores no id único 4576, tratores de esteira, harvester e escavadeiras florestais, plataformas, motoniveladora 6WD, caminhões Agro × Construção) não bloqueia (D61). Errar a janela de uma família só muda a etapa da perda, não a previsão |
| 2b | Trator de pneu com janela de 12 meses e caminhões com 8 (regra do "bloco mais sazonal da família define a janela") | (a) aceitar; (b) usar o bloco principal (motor) ou a média | **(a) para esta rodada.** O trator tem 3 meses de uso no bloco mais sazonal, o que leva a 12 meses e tira quase todos os 19.292 tratores do id 4576 do "equipamento parado" por um ano. É conservador (marca menos perda). Rever com a resposta da Bianca e com a frequência real por família da 2ª rodada |
| 3 | Régua da perda (churn) e janela | (a) família da Calculadora, senão 6 meses (hoje); (b) somar a janela por segmento da T141 (cana: pausa dez–mar) | **(a) agora**; (b) só depois de o Caio e o Icaro aceitarem a janela por segmento e a pausa sazonal (13 §5, D54) e de um teste no histórico. Não ligar `pausa_sazonal` no M4 antes disso |
| 4 | Limites dos alertas por exceção (D57) | 30% de queda, 3 meses, mínimo de 12 amostras, 3 equipamentos, teto de 70 | **Levar ao Icaro e ao Caio com números de uma rodada real** (a aderência desta sessão dá o "compartimento não monitorado"). Não gravar `als_fc_alertas` nem enviar ao CRM antes. A probabilidade de 2% do retorno sobre o investimento é suposição: sempre com o rótulo de estimativa |
| 5 | ~~Cópia para o SharePoint (T83, D59)~~ | — | **Encerrada (D66):** automática pela pipeline, link oficial atualizado às 10:40 |
| 6 | A aderência geral de 10,4% (base "cadastro") vai para relatório? | (a) publicar 10,4%; (b) manter interna e publicar só a perda progressiva; (c) trocar o denominador | **(b) agora e (c) para decidir com o Icaro e o Diego.** O 10,4% conta 3,6 mi compartimentos cadastrados, incluindo 757.815 equipamentos **nunca coletados** (70% dos 1,07 mi). Sem eles sobram cerca de 316 mil equipamentos, perto dos 313 mil do proxy de 51,6% (D55) [S: a aderência sem os nunca coletados não foi calculada; pedir ao agente]. A pergunta em aberto do 37 §9 item 3 é exatamente esta: "cadastrado" é todo compartimento ativo ou só de equipamento ativo? Até decidir, não citar 10,4% nem 51,6% como número oficial |
| 7 | Itens bloqueados do BACKLOG | ver ao lado | **T31 e T35:** encerrar como substituídas (a T31 virou T37–T40; a T35 é do semântico, fora desde a D40). **T54** (laboratório): fase futura, depende da T53. **T64** (viés do modelo por cliente): pode ser feita offline sem o Fabric; prioridade baixa. **T80** (tabela de "ordem de compra"): barata; uma célula só de leitura, rodada dentro do item do backtest como a frequência (D60), destrava a **T77** (frascos). **T83:** decisão 5 |
| 8 | Gravar a aderência na Gold (`gravar_gold = 1` no pacote) | (a) sim; (b) só arquivo | **(a)**: são tabelas `als_fc_*` autorizadas (D27), regravadas por corte. Os relatórios já leem a perda progressiva do arquivo; a Gold deixa consultável pelo endpoint SQL |
| 9 | Se não houver agendamento do dia 1 (§5.1) | (a) pedir ao Luiz/Caio; (b) rodar à mão em 04/01 | **(a) até 23/12**; se não sair, (b). Não criar pipeline nem agendamento por conta própria |
| 10 | Item próprio para análises (fim do "colar dentro do backtest") | (a) seguir com a D60; (b) pedir ao Caio um notebook fixo `als_kpi_analise` | **(b) em janeiro**: cada análise nova (aderência, frequência, T80) hoje exige recolar o backtest, e esquecer quebra a virada do mês. Até lá, a D60 vale |

---

## 9. Sugestões para a próxima fase (por prioridade)

1. **Garantir a virada de 01/01** (§5 e §6). Medir a duração do backtest e do mensal no Monitor e ajustar o tempo limite das atividades (31 §3.9: nunca medido).
2. **Fechar o ciclo da frequência e da família:** 2ª rodada da frequência registrada no 38 §4.1; de-para da T154 com a lista de baixa confiança para a Bianca; aderência com janela por família. Ler a frequência real contra a v9 por família (`salto_horimetro_tipo_familia.csv`): o motor tem salto mediano de 422 h e não separa 250 h de 500 h no agregado (38 §4.1).
3. **Conciliar as duas medidas de perda.** A classe do modelo diz **1.330 de 3.023 clientes (44%) em "churn"**; a perda progressiva conta etapas de equipamento (24.574 equipamentos em "cliente parado"). São unidades diferentes. Sugestão: o agente compara os **clientes parados** da linha total do `churn_progressivo.parquet` com os 1.330 e explica a diferença (janela de 6 meses × janela da família; clientes que pararam há anos). Se 44% for, na maior parte, cliente parado há mais de 12 meses, vale separar nos relatórios "perda recente" de "perda antiga" (hipótese, a testar).
4. **Decidir o denominador da aderência** (decisão 6) com o Icaro e o Diego, e confirmar o grupo-piloto C01..C10 (37 §9). Fica pendente a exceção da família 4706 e do cliente C01, que depende do `aderencia_hierarquica.parquet` da nova rodada.
5. **SharePoint:** já automático (D66). Falta só conferir que a sobrescrita mantém o link (D59).
6. **Alertas por exceção numa rodada real** e reunião de validação dos limites (decisão 4).
7. **T80 e T77** (ordem de compra e frascos): baratas e destravam o M6.
8. **Item próprio para análises** (decisão 10), para tirar o risco de esquecer de recolar o backtest.
9. **Limpeza:** encerrar T31 e T35; resolver as falhas conhecidas dos testes (`test_layout_als::test_pagina_padrao_als` e os 2 `test_serving [real]`), que aparecem em todas as rodadas desde novembro.

---

## 10. O que NÃO fazer

- **Não** criar item, notebook, pipeline nem agendamento no Fabric. Quem cria item é o Caio; quem libera pipeline é o Luiz.
- **Não** esquecer o passo 3.4: o item `als_kpi_backtest` tem de terminar a sessão com o código do backtest, e sempre antes de 01/01 às 05:00.
- **Não** gravar, renomear nem apagar nada dentro da pasta `OneLake - Microsoft` (sincroniza com a produção). Só ler e copiar para fora.
- **Não** editar código nem fixar data na célula de parâmetros direto no Fabric. A correção volta pelo repositório.
- **Não** salvar a `Pipeline_O&L` nem a `als_pl_mensal` sem o Luiz (muda a identidade das execuções).
- **Não** publicar nada novo no workspace de produção sem confirmação explícita sua (AGENTS.md). Agentes não publicam nem executam no Fabric.
- **Não** divulgar comparação com dezembro antes de o mês amadurecer, nem 10,4% ou 51,6% de aderência como número oficial.
- **Não** compartilhar os relatórios com "qualquer pessoa com o link": eles têm nome de cliente.

---

## 11. Divergências achadas nos documentos (para o Organizador)

1. **Agendamento do dia 1.** D60, 39 §1 e este roteiro dizem que a `als_pl_mensal` chama o `als_kpi_backtest` às 05:00 do dia 1. A D49 (13) diz que as pipelines `als_pl_mensal`/`als_pl_diaria` foram **substituídas** pelo desenho dentro da pipeline existente; o 40 diz que o diário tem agendamento **no próprio notebook** às 07:00 e, no passo 4, manda **conferir** se backtest e mensal já têm agendamento (proposta: 03:00 e 05:00); o 18 diz que o horário "ainda não está confirmado". Por isso o §5.1 manda olhar antes de 01/01.
2. **(Resolvida em 16/12 pela T154: `scripts/fabric_bundle.py` grava `janelas_familia` no pacote.) A janela da família não chega ao Fabric pelo `specs/`.** O pacote `als_60_aderencia_hierarquica` não leva a pasta `specs/`; dentro do Fabric só vale o parâmetro `janelas_familia`. O 37 §11 ("passar `janelas_familia` ou deixar o arquivo em `specs/`") e o texto da T152 sugerem que o arquivo bastaria. Ver §2.1.
3. **`fabric_mesclar.py` reaproveita `dist/colar/<nb>.ipynb` se já existir** e só monta o pacote quando ele falta. Depois de mudar código ou `specs/`, é preciso regerar (`python scripts/fabric_colar.py --producao --todos`) antes do `fabric_mesclar.py`, senão sai o pacote antigo.
4. **Rascunho da mensagem à Bianca (38 §4):** "33 coletas e 495 horas" estava errado (495 = 33 coletas × 15, 38 §4 item 4, não horas). Corrigido no §7 e no 38 §4 (16/12).
5. **`conferir_saida.py` não confere `frequencia_real/` nem `aderencia/`** (só a rodada mensal e diária). O pedido de "conferir com o `conferir_saida.py`" para essas pastas não se aplica; a conferência é a do §4.2–§4.3.
6. O LEIA-ME e o 31 ainda descrevem `als_pl_mensal`/`als_pl_diaria` como o desenho vigente, sem citar a D49 nem o 40.
