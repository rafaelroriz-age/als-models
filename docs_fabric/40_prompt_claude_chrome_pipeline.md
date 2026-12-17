# 40 · Pedido para o Claude in Chrome: copiar os relatórios para o SharePoint pela pipeline existente

> **Superado em 17/12 (D66):** a pipeline já automatiza a cópia para o SharePoint e o Luiz concede a permissão. O pedido abaixo fica só como referência.
>
> Escrito em 10/12/2026. **Ainda não aplicado nem testado no Fabric.**
> Fato informado pelo Rafael em 10/12: o `als_kpi_diario` **já tem agendamento diário** no próprio notebook. Por isso a pipeline só copia os HTML; não roda notebook nenhum (substitui o [31](31_notebooks_sem_semantico_e_pipelines.md) §3.5d).
> D59: os 4 arquivos mantêm **sempre o mesmo nome** (o link de cada um não se perde) e são sobrescritos; a data e a hora ficam no título do relatório e na coluna "Modificado". Nada é apagado. Que o conector sobrescreve o mesmo item, sem duplicar, ainda não foi testado [S].
> Visto em 10/12 pelo Claude in Chrome (só leitura): a `Pipeline_O&L` tem agendamento em horários fixos (08:40, 10:40, 12:40, 14:40, 16:40, 17:40 e outros não listados), não de hora em hora; nenhuma atividade usa conexão; `Bronze_protheus` e `Bronze_Zoho` não usam Key Vault nem outro workspace; último a salvar: Luis Guilherme (26/11). O `silver_s360` lê `bronze_s360` (atalhos) do `LakehouseOel`, sem Key Vault nos trechos lidos; `silver_protheus` e `silver_zoho` não foram vistos. Diário agendado às 07:00 (última execução com êxito em 10/12); por isso a cópia fica na execução das 10:40.
> Antes de colar no Claude in Chrome: avisar o Luiz (engenheiro de dados) e preencher o link da pasta, entre colchetes (não versionar o link: o repositório é público).

```text
Você vai me ajudar no Microsoft Fabric (workspace "O&L Global - Prod - DA", que é PRODUÇÃO).
Objetivo: os 4 relatórios HTML que já estão no SharePoint passarem a ser atualizados todo dia, sozinhos.
O notebook als_kpi_diario JÁ TEM agendamento diário e é ele que gera os arquivos. Falta só levar para o SharePoint.
Os 4 relatórios novos do dia devem SOBRESCREVER os 4 que estão lá, com EXATAMENTE os mesmos nomes, para os links não se perderem:
consumo_executivo.html, consumo_tecnico.html, vendas_executivo.html, vendas_tecnico.html
Pipeline autorizada para receber a cópia: Pipeline_O&L
Pasta do SharePoint onde os 4 relatórios estão hoje: [LINK DA PASTA]

A pipeline já existe, roda várias vezes por dia em horários fixos e carrega os dados Bronze e Silver da empresa. Nada dela pode mudar.
Não expanda células nem digite nos notebooks (o AutoSave está ligado).

NÃO FAÇA, EM NENHUMA HIPÓTESE:
1. Não apague, renomeie, mova, copie, desative nem abra para editar nenhuma atividade que já existe.
2. Não mude nenhuma configuração das atividades existentes (notebook, parâmetros, tempo limite, repetições).
3. Não mude parâmetros, variáveis, concorrência nem conexões que já existem.
4. Não crie, edite, pause nem apague nenhum agendamento da pipeline.
5. Não clique em "Executar" na pipeline (isso rodaria as cargas de produção).
6. Não ligue nenhuma seta entre a atividade nova e as antigas.
7. Não coloque nenhum notebook dentro da pipeline.
8. Não altere, desligue nem duplique o agendamento do als_kpi_diario.
9. Não edite nem cole código em nenhum notebook, não crie tabelas, não apague arquivos, não mexa em permissões.
10. Não apague, renomeie nem mova nada no SharePoint, nem crie atividade de exclusão.
11. Não digite senha nem aceite consentimento: pare e me chame.
Se uma tela for diferente do descrito, aparecer um erro, ou você não tiver certeza: PARE, não salve e me pergunte.

PASSO 0 - Só olhar (não altere nada)
a) No als_kpi_diario, leia o agendamento: hora e fuso. Veja no Monitor se a última execução agendada terminou com êxito e quanto durou.
   No LakehouseOel, Files/als_oilmodel/saida/relatorios, confira que os 4 arquivos de nome fixo existem e foram modificados hoje.
   Abra a pasta do SharePoint e confira que os 4 arquivos de lá têm exatamente os nomes acima. Se algum nome for diferente, PARE e me mostre os nomes.
   Copie o link de um deles e guarde: vamos testar se continua abrindo depois.
b) Abra a pipeline. Liste as atividades, o agendamento (só leia) e a concorrência.
c) Em "Exibir > Exibir código JSON", peça para eu copiar o JSON e guardar no computador. É a cópia de segurança.
d) Confira que o als_kpi_diario continua agendado para 07:00 e que entre os horários do agendamento ativo da pipeline há um, e só um, na hora das 10 (hoje 10:40, horário de Brasília). As outras execuções do dia continuam como estão e nelas a cópia não roda. Se o diário mudou de horário ou não houver execução às 10:40, PARE.
e) Me mostre tudo isso e PARE até eu responder "pode seguir". Se o diário agendado não estiver terminando com êxito, avise.

PASSO 1 - Acrescentar na pipeline
a) Adicione UMA atividade "Se a condição" (If condition), solta, sem nenhuma seta, nome so_na_hora_da_copia, com a expressão:
   @equals(hour(convertFromUtc(pipeline().TriggerTime, 'E. South America Standard Time')), 10)
b) Dentro de "Verdadeiro", adicione UMA atividade "Copiar dados", nome als_sharepoint, repetições 0, tempo limite 0.00:15:00.
   Origem: Lakehouse LakehouseOel, Files, pasta als_oilmodel/saida/relatorios, caminho com curinga, nome *o.html, formato Binário.
   (Esse curinga pega os 4 arquivos de nome fixo e deixa de fora as cópias com data no nome.)
   "Excluir arquivos após a conclusão": DESMARCADO.
   Destino: conexão NOVA "SharePoint Online File", conta organizacional (eu faço o login), pasta do link acima, nome do arquivo vazio, formato Binário.
c) "Falso" fica vazio.
d) Clique em "Validar". NÃO salve ainda.

PASSO 2 - Conferir antes de salvar
Compare com o resumo do passo 0 e me mostre: as atividades antigas continuam iguais; o agendamento continua igual; só entraram so_na_hora_da_copia e als_sharepoint. PARE e espere eu escrever "salve". Se algo antigo mudou, feche sem salvar.

PASSO 3 - Depois de salvar
a) Não execute a pipeline.
b) Na próxima execução agendada, confira no Monitor que as atividades Bronze e Silver terminaram com êxito. Se alguma falhar, me avise imediatamente.

PASSO 4 - Mensal (só conferir)
Veja se als_kpi_backtest e als_kpi_mensal já têm agendamento. Se não tiverem, me pergunte antes de criar: backtest mensal dia 1 às 03:00 e mensal dia 1 às 05:00, horário de Brasília.

CONFERÊNCIA NO DIA SEGUINTE (depois da hora da cópia)
No Monitor, als_sharepoint deve ter rodado uma única vez, com êxito. No SharePoint, os 4 arquivos devem ter os mesmos nomes de antes, "Modificado" de hoje, nenhum duplicado (ex.: "consumo_executivo 1.html"), e o link guardado deve abrir o relatório novo ("gerado em" de hoje no título da aba, depois de baixar). Se algo for diferente, me avise; não apague à mão.
```

## O que combinar com o Luiz antes


1. **Identidade.** Ao salvar, quem salvou vira o último editor, e os notebooks da pipeline (os da Silver) passam a rodar com o acesso dessa pessoa ([31](31_notebooks_sem_semantico_e_pipelines.md) §3.7). Se o Rafael não tiver acesso às fontes, a Silver falha. O mais seguro é o Luiz acompanhar e, se falhar, salvar ele mesmo a pipeline.
2. **Falha.** Se a cópia falhar, aquela execução aparece como Falha no Monitor, mesmo com a Silver correta.
