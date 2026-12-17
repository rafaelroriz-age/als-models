# 31 · Notebooks sem modelo semântico (camada de medidas) e pipelines diária e mensal

> **Plano vigente da operação desde 30/11/2026** ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D40). Substitui a parte de semânticos do [29](29_plano_vigente_entrega_03-12.md) (§C, §A.4 passos 5–7) e do [30](30_guia_centralizado_entrega.md) (§4.4, §4.5, §6). Continua valendo do 29: os 3 notebooks (§A), as tabelas da Gold (§B), o SharePoint (§D, como referência) e os riscos que não citam semântico.
>
> Para quem: Rafael (cola, roda e monta as pipelines) e Caio (dono do workspace). Papéis: @engenheiro-software e @gestor-projetos.
>
> Marcações: **[F]** verificado no repositório ou na documentação da Microsoft · **[S]** suposição, não testada no tenant · **[C]** depende do Caio.

---

## 1. O que mudou e por quê

**Motivo.** Nem o Rafael nem o Caio têm licença ou permissão para criar e editar os semânticos `als_consumo` e `als_vendas` (Power BI Pro/PPU e gravação no modelo; 29 §C.0). Sem isso, o caminho "4 HTML gerados por 2 semânticos" (D35) não fecha.

**Decisão (D40).** Os **notebooks passam a ser a camada semântica**:

| Parte do semântico | Onde ficou |
|---|---|
| 70 medidas DAX (45 de consumo, 25 de vendas) | `src/serving/medidas.py`: as mesmas medidas, com **os mesmos nomes, pastas e formatos**, em pandas. A regra de cada uma repete o DAX: última rodada, nível segmento/total, quantil só com uma linha, backtest ponderado por `n`, BLANK como vazio |
| Medidas consultáveis | 3 tabelas novas na Gold: `als_fc_medidas_consumo` (mensal), `als_fc_medidas_vendas` (mensal) e `als_fc_medidas_diario` (diário). Uma linha por medida × recorte (total, segmento, país, laboratório, classe) × mês. Leitura pelo endpoint SQL, sem Power BI |
| Relacionamentos (fato → `dim_*`) | os joins já são feitos no código dos relatórios e das medidas; as `als_fc_dim_*` continuam gravadas |
| Reframe (`refresh_dataset`) | **removido** do diário |
| Leitura por DAX no R3/R4 (`evaluate_dax`) | **removida**; `src/serving/leitor_gold.py` (ex-`leitor_semantico`) lê a Gold e, sem ela, o parquet |
| `verificar_gold.py` ("PRONTO") e `conferencia_dax.md` | `src/serving/verificar_gold.py`, dentro dos notebooks: confere tabelas e colunas e compara 12 medidas-chave com um SELECT independente na tabela de origem. **Falha a execução** se algo não bater |

**O que não muda:** os 4 HTML (mesmo conteúdo e estilo, D37), as 16 tabelas da Gold, os parâmetros, a política de gravação e a barreira `als_fc_*`. O código dos semânticos (`src/serving/semantico/`, `scripts/semantico_pacote.py`) fica **congelado**: mantido e testado, fora da operação. Se um dia houver licença, o TMDL ainda está lá, com os mesmos nomes de medida.

**Itens vazios no workspace.** Os itens `als_consumo` e `als_vendas` que o Caio criou vazios não são usados. Deixar ou apagar fica a critério dele; nenhum notebook depende deles.

---

## 2. O que o código faz agora (verificado em 30/11)

| Notebook | Células | Novo em relação ao 26/11 |
|---|---|---|
| `als_kpi_mensal` | 48 | Etapa 1b: grava `medidas_consumo` (parquet e Gold). Etapa V3b: grava `medidas_vendas`. **Etapa V6 (última):** confere a Gold do mês (consumo e vendas) e as medidas contra a origem; imprime `GOLD PRONTA` ou falha |
| `als_kpi_diario` | 36 | Etapa D3: grava `medidas_diario`. D5 sem reframe. **D6 (última):** além dos 4 HTML (T96), confere a Gold inteira (consumo, vendas e diário) e as 12 medidas; imprime `CHECAGEM OK ... Gold completa e medidas conferidas` ou falha |
| `als_kpi_backtest` | 28 | sem mudança; passa a rodar todo mês antes do mensal (§3.9, T131) |

Nenhum dos 3 notebooks contém `sempy`, `refresh_dataset` ou `evaluate_dax` (teste `test_d40_sem_semantico_com_medidas_e_verificacao_da_gold`). Testes novos: `tests/test_medidas.py` (o catálogo é idêntico ao do semântico; regras do DAX conferidas à mão; mesmos totais da T96) e `tests/test_verificar_gold.py` (Gold pronta, tabela faltando e medida divergente, com Spark simulado em SQLite).

As 19 tabelas `als_fc_*` em `ds_forecast` (16 do 29 §B + 3 de medidas; contagem corrigida em 30/11, antes constava 20):

| Tabela nova | Quem grava | Partição (`replaceWhere`) |
|---|---|---|
| `als_fc_medidas_consumo` | mensal (KPI 1) | `data_corte` |
| `als_fc_medidas_vendas` | mensal (KPI 2) | `data_corte` |
| `als_fc_medidas_diario` | diário | `data_leitura` |

Consulta típica no endpoint SQL:
```sql
SELECT medida, valor FROM ds_forecast.als_fc_medidas_consumo
WHERE recorte = 'total' AND periodo IS NULL
  AND data_corte = (SELECT MAX(data_corte) FROM ds_forecast.als_fc_medidas_consumo);
```

---

## 3. Hoje (ter 01/12, dia 1): passo a passo único

Tudo num dia: colar, rodar a rodada oficial, criar as pipelines e ligar os agendamentos. A confirmação de que o agendamento roda sozinho sai no mesmo dia com um horário de teste (passo 3.6) e, em definitivo, na execução das 07:00 de 02/12.

### 3.0 Nada rodou em 30/11: começar pela rodada de corte 01/11
Em 30/11 os notebooks não foram executados (informado em 01/12). O diário de 01/12 fecha novembro e exige previsão de novembro na Gold; sem rodada de corte 01/11 ele falha com `nenhuma previsão para 2026-11`. Ordem de hoje, depois de colar (3.2):
**Não edite o notebook que a pipeline usa:** ela executa a célula salva, e uma data fixa esquecida regravaria o corte 01/11 todo mês sem erro.
1. Salve uma cópia de `als_kpi_mensal` como `als_kpi_mensal_carga_nov` (mesmo lakehouse padrão). Só na cópia, célula 01: `data_corte = "2026-11-01"` → **Executar tudo** → `GOLD PRONTA`. A cópia não entra em pipeline; pode ser apagada depois.
2. Siga o 3.3 com o `als_kpi_mensal` original. A primeira saída tem de mostrar `corte=2026-12-01`.
3. Se não for possível criar a cópia: edite o original, execute, restaure `data_corte = os.environ.get("ALS_DATA_CORTE", "")`, salve e confira `corte=2026-12-01` na execução do 3.3 antes de criar a pipeline.

A rodada de corte 01/12 vem por último, para os arquivos em `saida/` ficarem com o corte oficial. A previsão de novembro assim gerada usa o histórico até 31/10, mas é retroativa: não apresentar como feita no início do mês. Os parâmetros vazios (`data_corte`, `data_leitura`) já resolvem para hoje: corte 01/12 e leitura 30/11.

### 3.1 Local (antes de abrir o Fabric)
```powershell
python -m pytest -q
python scripts/fabric_colar.py --producao      # dist/colar/: als_kpi_mensal (48), als_kpi_diario (36), als_kpi_backtest (28)
```
Não é mais preciso rodar `semantico_pacote.py`.

### 3.2 Colar os 3 notebooks
**Jeito rápido (validado em 01/12), um passo por notebook:** `python scripts/fabric_mesclar.py <nb> --clipboard <nb>`, abrir o `.ipynb` do `<nb>` pela extensão com *Open With… → Text Editor*, `Ctrl+A`, `Ctrl+V`, `Ctrl+S` ([18](18_passo_a_passo_rafael.md)). A célula de parâmetros já vai marcada. A colagem célula a célula abaixo fica como reserva.

Como no [30](30_guia_centralizado_entrega.md) §4: uma célula de código por arquivo, na ordem do `MANIFESTO.md`, com o `LakehouseOel` como lakehouse padrão.
- `als_kpi_completo` (ou `als_kpi_mensal`, se o Caio renomeou): apague as células antigas e cole `dist/colar/als_kpi_mensal/`.
- `als_kpi_diario`: apague e cole `dist/colar/als_kpi_diario/`.
- `als_kpi_backtest`: só se for revalidar.
- **Em cada notebook, marque a célula 01 como célula de parâmetros:** clique nos `...` da célula → **Alternar célula de parâmetro** [S: rótulo]. Assim a pipeline pode passar valores para ela.

### 3.3 Rodada oficial à mão (corte 01/12)
1. `als_kpi_mensal` → **Executar tudo**. Deu certo se aparecem `G4 aprovado (todas as saídas): True`, `gold: [...]` (consumo, medidas de consumo, vendas, medidas de vendas) e, na última célula, **`GOLD PRONTA`**. Tempo estimado: 30–60 min [S].
2. `als_kpi_diario` → **Executar tudo**. Deu certo se a última linha é **`CHECAGEM OK ... Gold completa e medidas conferidas`**.
3. Se falhar: copie o final do erro (a partir de `RuntimeError` ou `Caused by:`) e mande ao agente. Não corrija o código no Fabric.

### 3.4 Criar a pipeline mensal `als_pl_mensal`
O Rafael cria. Um Data pipeline é item do Fabric, não do Power BI: com licença Free, ele pode ser criado num workspace de capacidade F [F, [licenças](https://learn.microsoft.com/en-us/fabric/enterprise/licenses)], e o papel no workspace precisa ser Contributor ou acima [S]. Se o botão não aparecer, o Caio cria seguindo os mesmos passos.

1. Workspace → **Novo item** → **Pipeline de dados** → nome `als_pl_mensal`.
2. **Atividade Notebook** → nome `mensal` → **Configurações**: workspace atual, notebook `als_kpi_mensal` (ou `als_kpi_completo`). **Geral**: tempo limite `0.03:00:00` (3 h), repetições `0`.
3. **Atividade Notebook** → nome `diario` → notebook `als_kpi_diario`. **Geral**: tempo limite `0.01:00:00`, repetições `1`, intervalo `1800` s.
4. Ligue `mensal` → `diario` pela seta **Ao concluir** (a cinza/azul, *On completion*), não pela verde. Se o KPI 2 falhar, o diário ainda fecha o mês anterior e os HTML de consumo saem; a pipeline continua marcada como Falha.
5. **Aviso de falha** (escolha um):
   - **Atividade Office 365 Outlook** (*Enviar e-mail*) ligada pela seta vermelha (**Em caso de falha**) de `mensal` e de `diario`; destinatários: Rafael e Caio (endereços internos); entra com a conta organizacional de quem edita [F, [alertas de pipeline](https://learn.microsoft.com/en-us/fabric/data-factory/create-alerts-for-pipeline-runs)];
   - ou, se a atividade Outlook pedir consentimento que não temos, **Notificações de falha** na tela de agendamento (passo 6), que vale para execuções agendadas [F, [Job Scheduler](https://learn.microsoft.com/en-us/fabric/fundamentals/job-scheduler)].
6. **Salvar** → **Agendar**: ligado; repetir **Mensal**, **dia 1**, **05:00**, fuso **(UTC-03:00) Brasília**; início hoje; fim 31/12/2027 [S: rótulos da tela].
7. **Teste:** **Executar** uma vez agora. Isso regrava o corte 01/12, o que é seguro (`replaceWhere`). Confira no **Monitor**: `mensal` e `diario` concluídos.

### 3.5 Criar a pipeline diária `als_pl_diaria`
1. **Novo item** → **Pipeline de dados** → `als_pl_diaria`.
2. **Atividade Se a condição** (*If condition*) → nome `nao_e_dia_1` → expressão (fuso de Brasília):
   ```
   @not(equals(dayOfMonth(convertFromUtc(utcNow(), 'E. South America Standard Time')), 1))
   ```
   [S: sintaxe do construtor de expressões não testada no tenant. Se der erro, use `@not(equals(dayOfMonth(utcNow()), 1))`: às 07:00 de Brasília ainda é o mesmo dia em UTC (10:00).]
3. Dentro de **Verdadeiro**: atividade Notebook `diario` → `als_kpi_diario`, tempo limite 1 h, repetições `1`, intervalo `1800` s. **Falso**: vazio. No dia 1, quem roda o diário é a `als_pl_mensal`, logo depois do mensal.
4. Aviso de falha igual ao 3.4 passo 5.
5. **Agendar**: **Diário**, **07:00**, Brasília.
6. **Teste:** **Executar** agora. Como hoje (01/12) é dia 1, o Se vai para **Falso** e nada roda: isso já prova a condição. O diário em si foi testado no 3.4 passo 7.

### 3.5b Sem poder criar pipeline: usar UMA pipeline já existente (02/12, usuário)
O Rafael não consegue criar pipeline (o botão não aparece) e as duas não foram criadas. Quem libera pipelines no workspace é o **Luiz (engenheiro de dados)**, não o Caio. Alternativa que dispensa item novo: **abrir uma pipeline que já exista no workspace** (peça ao Luiz qual pode ser usada e que ele dê a você permissão de edição nela; de preferência uma sem agendamento ativo) e montar nela as duas rotinas num só desenho, com **um único agendamento diário às 07:00** (o Fabric aceita mais de um agendamento por pipeline, mas um só basta).

Desenho (substitui 3.4 e 3.5):
1. Atividade **Se a condição** `e_dia_1`, expressão `@equals(dayOfMonth(convertFromUtc(utcNow(), 'E. South America Standard Time')), 1)` (fallback em UTC, como no 3.5.2).
2. **Verdadeiro:** `backtest` (`als_kpi_backtest`, 3 h) → `mensal` (`als_kpi_mensal`, 3 h, repetições 0) → `diario` (`als_kpi_diario`, 1 h, repetições 1, intervalo 1800 s), ligadas por **Ao concluir**.
3. **Falso:** só `diario`.
4. Aviso de falha como no 3.4.5 (ou notificações do agendamento).
5. **Agendar:** Diário, 07:00, Brasília. No dia 1 o mensal corre às 07:00 em vez de 05:00 (o diário só termina depois dele); se a Silver fecha antes das 05:00, o Caio pode mover o horário.
6. **Não apague nem altere as atividades que já existem** na pipeline escolhida; acrescente as nossas ao lado, sem ligá-las às antigas, e confirme com o Luiz que o agendamento atual (se houver) pode ser mantido ou substituído.

Se nem editar pipeline existente for possível, o último recurso é agendar os notebooks direto (Notebook → Executar → Agendar): `als_kpi_diario` diário 07:00 e `als_kpi_mensal` mensal dia 1 05:00. Perde-se a ordem backtest → mensal → diário e o aviso de falha em um lugar só; a ordem teria de ser garantida pelos horários (backtest 03:00, mensal 05:00, diário 07:00 no dia 1).

**3.5c A pipeline existente é a da Silver (02/12; corrigido em 10/12: ela não roda de hora em hora, e sim em horários fixos, ver [40](40_prompt_claude_chrome_pipeline.md); o filtro das 07:00 abaixo não vale).** Tem os notebooks `Bronze_protheus` → `silver_protheus`, `Bronze_Zoho` → `silver_zoho` e mais um (cortado na captura). Acrescentar os nossos notebooks soltos os faria rodar a cada hora. Por isso o desenho do 3.5b entra **dentro de um Se a condição que só deixa passar a execução das 07:00**:
- Expressão do Se `so_as_7h`: `@equals(hour(convertFromUtc(utcNow(), 'E. South America Standard Time')), 7)` (fallback UTC: `@equals(hour(utcNow()), 10)`). Nas outras 23 execuções do dia o Se vai para Falso e nada roda.
- Dentro do Verdadeiro, o Se `e_dia_1` do 3.5b (dia 1: backtest → mensal → diário; senão: só diário).
- Ligar o Se `so_as_7h` **depois das atividades silver**, pela seta **Ao concluir**, para o forecast rodar com a Silver já atualizada (isso também responde a pergunta do §5 sobre o horário de fim da Silver). Não mexer nas atividades existentes.
- Não criar agendamento novo: vale o de hora em hora que já existe.
- Pontos para o Luiz: (1) o mensal pode levar até 3 h; se a pipeline não aceitar execução simultânea, as execuções horárias seguintes ficam enfileiradas ou puladas, e a Silver atrasa; (2) se isso for problema, ele agenda o mensal à parte (segundo agendamento ou outra pipeline); (3) se a execução da hora 7 atrasar e cair na hora 8, o dia é perdido: o Luiz confirma se o agendamento dispara no início da hora.

**3.5d Versão provisória, com menos impacto na pipeline compartilhada (10/12, proposta; não aplicada).** Substitui o desenho do 3.5c se for adotada:
- Na pipeline entra só o Se `so_as_7h` → `als_kpi_diario` → cópia dos 4 HTML de nome fixo (`*_executivo.html` e `*_tecnico.html`, formato Binário) para o SharePoint, com conta organizacional. Backtest e mensal ficam fora, em agendamento direto dos notebooks.
- Ligar o Se às atividades silver por **Em caso de êxito**, não **Ao concluir** [S]: com "Ao concluir", uma falha da Silver seguida do nosso passo bem-sucedido pode deixar a pipeline marcada como êxito.
- Antes de salvar, ter o aval do Luiz: salvar muda o último editor, e os notebooks da pipeline (inclusive os da Silver) passam a rodar com essa identidade (§3.7).

### 3.6 Confirmar que o agendamento roda sozinho (ainda hoje)
1. Na `als_pl_diaria`, mude o agendamento para daqui a ~15 minutos e, só para o teste, troque a expressão do Se por `@true`. Salve.
2. Espere a execução aparecer no **Monitor** como *Agendada*, concluída, e com `CHECAGEM OK` no diário.
3. Volte a expressão do passo 3.5.2 e o horário 07:00. Salve.
4. Em 02/12, às ~08:00, confira no Monitor a execução das 07:00 (aceite definitivo).

### 3.7 Quem é a identidade das execuções
Um notebook chamado por pipeline roda com a identidade de **quem modificou a pipeline por último**; um agendamento roda com a identidade de quem criou ou atualizou o agendamento [F, [How to use notebooks](https://learn.microsoft.com/en-us/fabric/data-engineering/how-to-use-notebook)]. Portanto:
- a última pessoa a salvar as pipelines precisa ter acesso ao `LakehouseOel` e ao schema `ds_forecast`;
- se o acesso do Rafael cair, o Caio **assume** as pipelines (*Take over*), faz uma edição pequena e salva, para virar o último editor [F, [Take ownership](https://learn.microsoft.com/en-us/fabric/fundamentals/item-ownership-take-over)].

### 3.8 Desligar o que não é mais usado
- Agendamentos diretos dos notebooks, se existirem (evita execução dobrada).
- `als_kpi_vendas`: sem agendamento (o mensal já contém o KPI 2).
- Backtest (`als_kpi_backtest`, que roda o `als_52`): **não** fica mais sem pipeline nem trimestral (T131). Ver §3.9.

### 3.9 Backtest (`als_52`): onde e quando roda (T131)
**Achado (rodada de 01/12, pasta `resultados_0112_1949`):** `forecast_consumo`, `forecast_vendas`, `alertas` e o resto são de corte 01/12/2026, mas `backtest_metricas` é de **01/11/2026**. O backtest só roda à mão e o mensal lê dele a escolha do modelo, a calibração e a `cobertura_calibrada` (G5); sem rodá-lo antes, a rodada mistura duas versões e nada acusava.

**Regra (T131): o backtest roda todo mês, na mesma pipeline, antes do mensal.**
- Pipeline `als_pl_mensal` (dia 1, 05:00): atividade `backtest` (notebook `als_kpi_backtest`, 28 células) → `mensal` (`als_kpi_mensal`) → `diario`. As duas primeiras ligadas por **Ao concluir** (como o passo 3.4.4): se o backtest falhar, o mensal ainda roda e o `conferir_saida.py` reprova a rodada por corte divergente, em vez de ela sair silenciosa.
- O corte do backtest é o do mensal: `ALS_DATA_CORTE` vazio nos dois = 1º dia do mês corrente (`als_52_backtest.py`). Tempo limite sugerido da atividade: 3 h como o mensal; **a duração real no Fabric ainda não foi medida** (medir na primeira execução e ajustar).
- Fora do dia 1 (rodada manual): rodar `als_kpi_backtest` antes do `als_kpi_mensal` com o mesmo `ALS_DATA_CORTE`.
- Passo humano: o Rafael acrescenta a atividade `backtest` na pipeline (o agente não tem acesso de escrita ao Fabric).

**Como a rodada se prova inteira (T131):** `als_51` grava `saida/manifesto.json` (`data_corte`, `data_leitura`, hora de geração, notebook e, por tabela, linhas, corte e hash). `python scripts/conferir_saida.py --fabric PASTA` compara o corte de todas as tabelas com `data_corte` (inclui `alertas`, `cobertura_calibrada` e `pendencias_cadastro`, que ganharam a coluna) com o do `forecast_consumo` e com o manifesto, e reprova quando divergem (código de saída 1; no `conferencia.json`, bloco `cortes`). O acompanhamento diário fica de fora (tem leitura própria). Com `--local` de outra rodada, a comparação mostra "outra rodada" em vez de REVISAR em tudo. Verificado em `resultados_0112_1949`: acusa `backtest_metricas` de 01/11/2026 contra a rodada de 01/12/2026.

---

## 4. Aceite (substitui o 30 §5 e o 29 §H.2 nos itens de semântico)

- [x] `als_kpi_mensal` termina com `GOLD PRONTA`. (01/12, corte 01/12; G4 327/328, falha só G5 calibração 6/13, já conhecida)
- [x] `als_kpi_diario` termina com `CHECAGEM OK ... Gold completa e medidas conferidas`. (01/12, leitura 30/11; 12/12 medidas ok)
- [x] As 19 tabelas `als_fc_*` existem em `ds_forecast` (`backtest_metricas` só se o backtest já rodou). (01/12: 19, com as rodadas 01/11 e 01/12)
- [x] Os 4 HTML estão em `Files/als_oilmodel/saida/relatorios/` com a data de leitura do dia anterior. (01/12, leitura 30/11)
- [ ] `als_pl_mensal` (dia 1, 05:00) e `als_pl_diaria` (todo dia, 07:00) estão salvas e agendadas, com aviso de falha.
- [ ] Teste do 3.6 concluído (execução agendada sozinha); em 02/12, a execução das 07:00 concluída.
- [ ] Depois de baixar `saida/`: `python scripts/conferir_saida.py` sai com 0.

**Conferência da rodada de 01/12** (exportações `data/als_kpi_mensal.html` e `data/als_kpi_diario.html`, não versionadas): os dois notebooks terminaram sem erro; achados no [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3 ("Rodada oficial de 01/12") e tarefas T104–T105. **T104 feita (D41):** recolar só o `als_kpi_diario` (`python scripts/fabric_mesclar.py als_kpi_diario --clipboard als_kpi_diario`) e rodar de novo; a etapa D2 passa a imprimir `fração do mês que já devia estar na base em 30/11: ~57%`. **T105 feita (D42):** recolar também o `als_kpi_mensal` (`python scripts/fabric_mesclar.py als_kpi_mensal --clipboard als_kpi_mensal`); não precisa rodar de novo hoje, vale a partir da próxima rodada (ou rode para regerar o técnico sem o "Como acertamos" de novembro).

**T118 (faixa do executivo de consumo):** a etapa D4 do `als_kpi_diario` passa `pasta=SAIDA` também quando lê a Gold, e `relatorio_executivo.ler_tabelas` lê `saida/backtest/calibracao.parquet` (ou `als_fc_calibracao`, se um dia existir). Sem filtro, o `consumo_executivo.html` mostra a mesma faixa do técnico (rodada de 01/12: 184,5–254,8 mil em 3 meses, não 67,7–363 mil). Com filtro, a faixa é a soma das faixas, escrita como "soma das faixas … (mais larga que a real)", e mês sem p10/p90 (ou com p10 = p50 = p90, como os segmentos de jun/27 em diante) fica sem faixa. Passo humano: recolar o `als_kpi_diario` (`python scripts/fabric_mesclar.py als_kpi_diario --clipboard als_kpi_diario`); vale na próxima execução, sem rodar o mensal.

---

**Conferência de 17/12 pelo Claude in Chrome e pela pasta do OneLake (só leitura no Fabric) [F]:**
- Agendamentos ativos direto nos notebooks, fuso de Brasília: diário todo dia 07:00 (execuções agendadas com êxito de 13 a 16/12, ~5 min), backtest dia 1 03:00 e mensal dia 1 05:00. Nenhuma pipeline nossa; a conta do Rafael não tem a opção de criar pipeline nem notebook ("New item").
- Aviso de falha por e-mail: só o diário tem destinatário; backtest e mensal estão sem.
- Saída de 16/12 07:04: 4 HTML de nome fixo e 4 cópias com data e hora (T157 rodando no Fabric).
- `conferir_saida.py --fabric`: G4 345/345, cortes (01/12), medidas e HTML x parquet OK; **código de saída 1** por 2 termos fora do glossário (T136): "backtest" no `consumo_tecnico.html` (`src/serving/relatorio_backtest.py`, parágrafo da régua) e "sem_segmento" no `consumo_executivo.html` (origem não localizada). `alertas` sai REVISAR só contra o `data/serving` local, que é de outra rodada.

## 5. Mensagem para o Caio (pronta)

> Caio, mudança de rota: como nenhum de nós tem licença para editar os modelos semânticos, eles saíram da entrega. As medidas agora são calculadas nos próprios notebooks e gravadas em 3 tabelas novas, todas com o prefixo autorizado e no `ds_forecast`: `als_fc_medidas_consumo`, `als_fc_medidas_vendas` e `als_fc_medidas_diario`. Os 4 relatórios continuam iguais.
> Os itens vazios `als_consumo` e `als_vendas` não serão usados; pode deixar ou apagar, como preferir.
> Hoje (01/12) eu crio duas pipelines no workspace: `als_pl_mensal` (dia 1, 05:00: mensal e depois diário) e `als_pl_diaria` (todo dia, 07:00: diário). Se eu não conseguir criar o item, peço para você criar seguindo o passo a passo. As execuções rodam com a identidade de quem salvou a pipeline por último; se meu acesso cair, você assume o item e salva uma vez.
> Pode me confirmar a que horas termina a carga da Silver? Usei 07:00 supondo que termina até 05:00.

---

## 6. Riscos

| Risco | Contingência |
|---|---|
| Medida em Python diverge do que o DAX daria | os nomes e as regras vêm do mesmo catálogo; o teste compara o catálogo; a conferência V6/D6 compara cada medida-chave com um SELECT independente |
| Rafael não consegue criar a pipeline | o Luiz (engenheiro de dados, quem libera pipelines) cria com os mesmos passos (3.4 e 3.5); ou usar uma pipeline já existente com as duas rotinas num só desenho (3.5b); último recurso: agendar os notebooks direto |
| Expressão do Se com fuso falha | usar a versão em UTC (3.5 passo 2) |
| Atividade Outlook exige consentimento | notificações de falha do agendamento (3.4 passo 5) e o Monitor |
| Mensal passa de 2 h | o diário do dia 1 roda depois do mensal, na mesma pipeline; a diária pula o dia 1 |
| Silver atrasada | o diário mostra a data de leitura; `repetições 1` depois de 30 min |
| Primeira execução das tabelas de medidas | `gold.gravar` cria a tabela na primeira gravação (`saveAsTable`), como as demais `als_fc_*` |

### Registro T103 (02/12, agente em worktree)
- T103 é humana: os passos 3.3–3.6 (rodada oficial, pipelines, agendamento, execução de 02/12 07:00) **não foram feitos** pelo agente; ele não tem acesso de escrita ao Fabric.
- Passo 3.1 local: `python -m pytest -q` = 5 falhas, 716 passaram, 5 ignorados (18 min). Falhas: `test_backlog::test_status_e_ambiente_validos`, `test_layout_als::test_pagina_padrao_als`, `test_serving::test_consultas_rodam_e_batem_com_o_parquet[real]`, `test_serving::test_dashboard_das_saidas_do_parquet[real]` e uma quinta cortada na saída (não investigadas). A saída do `fabric_colar.py --producao` não foi capturada; refazer na integração.
