# Decisões e Hipóteses: alinhamento com a reunião de 21/10/2026

> **Hierarquia de fontes:** o material mais novo é a verdade de referência: [documentacao-tecnica.md](documentacao-tecnica.md) e a transcrição da reunião de 21/10/2026 ([Revisando KPIs e métricas…](Revisando%20KPIs%20e%20métricas%20para%20Projeção%20de%20consumo%20de%20amostras.md)). Onde outro documento divergir deles, vale o mais novo. Este arquivo registra o que foi decidido, o que será testado por protótipo e o que será descoberto nos dados.

## 1. Decisões fechadas

| # | Decisão | Origem |
|---|---------|--------|
| D1 | O projeto prevê **consumo de amostras** e **vendas derivadas do consumo**. TAT do laboratório não faz parte do projeto | documentacao-tecnica |
| D2 | **Faturamento e EBIT são targets separados** do KPI 2 | Decisão do time (26/10) |
| D3 | **Novos clientes e reativados ficam fora do escopo por ora.** Fase 1 do KPI 2: recorrentes e não recorrentes ativos (+ churn e variável de mercado) | Reunião (Diego) + decisão do time |
| D4 | **Taxa de conversão de 70% fora** do forecast de receita | Reunião (Diego, Keli) |
| D5 | **Recorrente** = compras em ≥6 meses distintos dos últimos 12 e última compra <90 dias. Comprador de alto volume e poucas compras = não recorrente ativo | Reunião (Keli, Diego) |
| D6 | **% Achieved = amostras realizadas ÷ potencial anual** (não é cadastrados ÷ monitorados) | Reunião (Caio, Keli) + dicionário 08 |
| D7 | **O medallion já existe** (`bronze_*` e `silver_*` de protheus, s360 e zoho no `LakehouseOel`). O probe foi refeito com sucesso. Novas camadas só se o escopo exigir no futuro | Decisão do time (26/10) |
| D8 | **Horímetro é uma leitura por coleta** (`horas_oleo`, `horimetro_equipado` em `amostra`), não uma série contínua | Confirmado (26/10) |
| D9 | **Amostras avulsas (sem equipamento):** apenas identificar e limpar no pré-processamento. Tratamento adicional é descoberta futura | Decisão do time (26/10) |
| D10 | Potencial = sobre a frota conhecida (cadastrada + benchmark); não inclui filiais não cadastradas | Reunião (Keli, Diego) |
| D11 | **Etapa de classificação de clientes** entra no plano (Fase 1b), por proposta do Rafael | Reunião |
| D12 | Acesso ao lakehouse resolvido (Rafael já acessa) | Reunião (Caio) |
| D13 | **Entrega = (a) dashboard HTML + SQL e (b) modelo semântico.** O desenvolvimento no Fabric é **por notebook**, escolhendo o lakehouse; usam-se os **lakehouses já existentes** e criam-se **apenas tabelas temporárias ou pré-consultas** (sem lakehouse novo, sem tabela permanente). Persistem só arquivos em `Files/als_oilmodel/saida/`. Cada publicação no workspace de produção continua exigindo confirmação explícita do usuário. Fecha a decisão 7 da pauta [15](15_pauta_decisoes_time.md) e a pergunta 7 de H3. **Revista em 18/11:** entrega redefinida pela D26 e tabela permanente liberada pela D27 | Usuário (28/10) + Caio (28/10, resposta por mensagem) |
| D14 | **Semântico (b) em modo Import** sobre os parquet de `Files/als_oilmodel/saida/` até haver autorização para tabelas Delta: o DirectLake só lê tabelas persistidas, que a regra D13 não permite. Pergunta residual ao Caio: aceita tabelas `als_dev_*` descartáveis num lakehouse existente? (T26, `blocked`). **Substituída em 18/11 pela D27:** semântico em DirectLake sobre `als_fc_*` | Consequência técnica de D13 (28/10); hipótese a confirmar |
| D15 | **Operação por colagem** (05/11): o Rafael não terá licença nem ambiente próprio no Fabric; o Caio cria os itens (notebooks, modelo semântico) e o Rafael cola o código na interface. O código é desenvolvido e testado local e empacotado por `scripts/fabric_colar.py`. A publicação por API fica opcional (criação por API já dava `403 FeatureNotAvailable`). Detalhes em [17](17_plano_operacao_sem_licenca.md) | Usuário (05/11) |
| D16 | **A extensão Fabric Data Engineering** é a ponte: garantido navegar e baixar `Files/als_oilmodel/saida/`; com permissão de edição e execução, abre o notebook em modo VFS e roda no kernel *Fabric Runtime*. Cenários A/B/C por nível de acesso ([17](17_plano_operacao_sem_licenca.md) §4) | Usuário (05/11) + documentação da Microsoft |
| D17 | **O Caio é dono dos itens do Fabric** (notebooks, semântico, permissões) e do CU (Capacity Metrics); o Rafael, do código e da conferência | Usuário (05/11); a confirmar com o Caio |
| D18 | **Dashboard (a) independe do Fabric** depois da primeira execução: gerado local sobre a `saida/` baixada. Só o semântico (b) e o CU dependem do Caio | Consequência de D15 (05/11) |
| D19 | **Relatório das saídas lido no próprio notebook** (célula Etapa 3, `src/serving/relatorio.py`): tabelas na tela + Markdown para copiar ao Teams/e-mail; download do OneLake deixa de ser obrigatório para conferir e reportar | 10/11/2026: OneLake sem sincronizar e portal sem download para o Rafael |
| D20 | **O relatório do notebook conta a história antes da técnica** (11/11): cartões, resumo em frases, como chegamos, mês a mês com gráfico, segmentos, clientes, alertas, cuidados de leitura gerados dos dados e apêndice técnico ([19](19_leitura_dos_resultados_e_melhorias.md) §4). Com o modelo ingênuo, o texto diz que a previsão repete o ano anterior e para que lado tende a errar | Pedido do usuário (11/11/2026) |
| D21 | **O modelo reconhece os laboratórios, do Brasil e de fora.** Laboratórios principais: Chile, México, Tchéquia, Turquia e 4 do Brasil (8). Laboratório entra como **dimensão** (campos `laboratorio_id`, `laboratorio_nome`, `pais`, `grupo_lab`, `lab_principal`, `moeda`), sem prazos: TAT segue fora (D1). Plano em [20](20_plano_checklist_caio_labs_e_sem_segmento.md) §3, tarefas T52–T54 | Checklist do Caio (12/11/2026); nomes dos 4 do Brasil e país por laboratório a confirmar (T52, T55) |
| D22 | **`sem_segmento` vira frente própria de investigação** (17,1% das amostras de 12 meses, 45,5% dos clientes na base local). Plano em [20](20_plano_checklist_caio_labs_e_sem_segmento.md) §4 (funil de causas, fontes para completar, `segmento_origem`, meta ≤ 5% **proposta**), tarefas T48–T51. O Zoho não é alterado; correção de cadastro é pedido ao negócio | Pedido do usuário (12/11/2026); meta e regra de herança a validar com o time |
| D23 | **Linguagem didática para o time**: guia de uma página e caixa "Como ler" no relatório, termos fixos e número sempre comparado ([20](20_plano_checklist_caio_labs_e_sem_segmento.md) §5, T57) | Checklist do Caio (12/11/2026) |
| D24 | **Plano reformulado para o modelo de operação real** (12/11). O plano vigente é o [06](06_plano_execucao.md) §1–§9. O trabalho passa a ser organizado em **rodadas** no Fabric: cada colagem e execução manual leva todos os notebooks prontos, e o relatório na tela tem de responder às perguntas da rodada. Ordem: rodada 2 (backtest real e pipeline com potencial, T41/T47, mais o diagnóstico de segmento e laboratório), rodada 3 (segmento, laboratório e família), frente KPI 2 no Fabric (T58–T60, Bloco I) e, em paralelo, entrega e operação com o Caio (T55, T35, T61, T62). **Cadência mensal** como padrão até haver resposta sobre a semanal (§5). O [12](12_plano_trabalho_esboco.md) vira histórico | Pedido do usuário (12/11/2026), consequência de D13–D23 |
| D25 | **Saem do plano** por causa das restrições L1–L9 ([06](06_plano_execucao.md) §2): lakehouse `lh_forecast` e tabelas `als_*`/`fct_*` na Gold; registro no MLflow (a versão é o commit do git mais o `versao_dados` do snapshot); Data Pipelines (agendamento, se houver, é do Caio pela interface, T61); Great Expectations (os gates G0–G5 continuam em pandas + pytest dentro do notebook); API/MCP e agente do CRM (fase seguinte, [07](07_integracao_mcp.md)); forecast semanal (até haver resposta); EBIT enquanto não houver fonte (D2 continua valendo). Voltam só com mudança de acesso ou nova autorização. **Revista em 18/11 (D26–D28):** tabelas na Gold (como `als_fc_*`), MLflow (só registro) e o agente voltam ao plano | Consequência técnica de D13–D19 (12/11/2026); cadência e EBIT a confirmar com o time |
| D26 | **A entrega final são modelos de ciência de dados integrados ao Fabric Data Agent** que a ALS já usa: tabelas Gold Delta + semântico DirectLake preparado para IA + pacote de configuração do agente + avaliação por perguntas-ouro (gate G6). Relatório na tela vira conferência da rodada; dashboard HTML local fica sem investimento novo. Plano em [25](25_plano_integracao_agente.md), que substitui o [06](06_plano_execucao.md) §6 de 12/11 | Usuário (18/11/2026), retomando o Caio na reunião de 21/10 ("o objetivo final é que a gente tenha um agente com o conhecimento desses dados") |
| D27 | **Tabelas Delta permanentes autorizadas** pelo Caio, com prefixo `als_fc_*` num lakehouse existente. Revoga a parte da D13 que proibia tabela permanente e a D14 (o semântico passa a DirectLake). Responde à T26. Lakehouse, schema e política de gravação (append por `data_corte` com `replaceWhere`) a confirmar por escrito na T71; até lá, nada é gravado | Usuário (18/11/2026), informando a liberação do Caio |
| D28 | **Sob demanda em dois degraus.** O Data Agent só consulta tabelas e semânticos e não executa modelo. Degrau 1: tabela `als_fc_cenarios` pré-calculada (T78). Degrau 2: função `prever_cenario` (User Data Function ou endpoint de modelo MLflow) chamada por um orquestrador (Copilot Studio/Foundry), só se a T71 confirmar orquestrador e habilitação (T79). O MLflow volta só para registro do modelo | Usuário (18/11/2026: o agente usa "os dois", lote e sob demanda) + limitação técnica do Data Agent |
| D29 | **Escopo de modelos amplia para o agente comercial:** além de KPI 1 (M1, M2) e KPI 2 (M3), entram risco de churn por cliente (M4, T76), queda de consumo (M5, já existe) e frascos/recompra (M6, T77; caso do Diego em 21/10). TAT continua fora (D1); novos e reativados continuam fora (D3) | Usuário (18/11/2026) |
| D30 | **Orquestrador = Azure AI Foundry.** O degrau 2 do sob demanda (D28) é viável: a função `prever_cenario` será chamada por um agente no Foundry. MLflow, User Data Functions e endpoint de modelo estão habilitados ou são liberados a pedido (T79 deixa de depender de habilitação) | Rafael, resposta do Caio na Rodada 0 (T71, 18/11/2026) |
| D31 | **Gold num schema novo, nome ainda não definido.** As tabelas `als_fc_*` vão para um schema Gold novo no lakehouse; a T56 recebe `schema_gold` como parâmetro do notebook (sem valor padrão que grave) e nada é gravado até o nome ser informado | Rafael, resposta do Caio (T71, 18/11/2026) |
| D32 | **Semântico: o Rafael constrói, o Caio cria o item.** O Rafael entrega o TMDL DirectLake com descrições, sinônimos e *Prep data for AI* (T73); o Caio cria o item no workspace e liga as fontes ao Data Agent | Rafael, resposta do Caio (T71, 18/11/2026) |
| D33 | **Frescor diário.** A carga bronze/silver já roda em pipeline automatizado, provavelmente diária. Alvo de "near real time": realizado do mês e alertas atualizados a cada carga; previsão regravada mensalmente; resposta do agente na hora (DirectLake). Frequência exata a confirmar na primeira rodada agendada (T61) | Rafael (18/11/2026); hipótese de frequência diária |
| D34 | **Entrega final = relatório HTML no SharePoint, automatizado.** Fluxo: modelos M1–M6 → Gold `als_fc_*` → semântico DirectLake → Fabric Data Agent → relatório HTML publicado no SharePoint. "Near real time" = realizado do mês, % do previsto e alertas **diários** (notebook leve, T81); previsão **mensal** (regravada no fechamento); o agente responde na hora. Novas tarefas: T81 (diário), T82 (HTML a partir da Gold), T83 (publicação no SharePoint, a confirmar com o Caio) | Usuário (23/11/2026), resposta à pergunta de formato e frequência |
| D35 | **Entrega final = 4 relatórios HTML gerados por 2 modelos semânticos, atualizados diariamente.** *(30/11, D40: a parte dos semânticos foi substituída; os 4 HTML saem dos notebooks e as medidas ficam em `als_fc_medidas_*`.)* Semântico `als_consumo` (KPI 1, Real e Potencial) e semântico `als_vendas` (KPI 2); para cada KPI, um relatório **técnico** (time de dados) e um **executivo** (gestão e comercial), gerados a partir do semântico por notebook e copiados para o SharePoint. O `als_kpi_diario` recalcula o realizado do mês dos dois KPIs e regrava os 4 HTML a cada carga da Silver; a previsão continua mensal. O **Fabric Data Agent sai do escopo** (T74, T75, T78 e T79 congeladas; código mantido), assim como frascos (T77, T80), T64 e T54. Substitui D26 e D34 na definição de entrega e responde "quais são os 2 semânticos" (consumo e vendas). Prazo: qui 03/12/2026. Plano e passo a passo no [26](26_entrega_final_relatorios.md); tarefas T84–T91 | Usuário (24/11/2026) |
| D36 | *(Superada em 30/11 pela D40: sem semânticos.)* **O semântico DirectLake exige a Gold gravada como Delta no OneLake (`Tables/`, schema Gold) antes de o item ser criado.** Ele não lê `Files/` nem copia dados; só enxerga gravação nova após o *reframe* (`refresh_dataset`). Ordem fixa na entrega: gravar a Gold (consumo, vendas, dimensões, diários), conferir `Tables/`, criar `als_consumo` e `als_vendas`, fazer o reframe. Sem as tabelas, a contingência é Import sobre os parquets de `Files/`. Corrige o [26](26_entrega_final_relatorios.md) §2, §6 (terça 01/12) e §8, que criavam o item antes da Gold de vendas | Usuário (24/11/2026); conhecimento da plataforma Fabric |
| D37 | **Estilo dos relatórios finais = referência `relatorio_entrada_producao.html`** (layout ALS + gráficos Plotly + painel de filtros). Dois relatórios de consumo: **técnico** (o relatório da rodada como está: G4, resumo, total mensal, segmentos, % Achieved, alertas, cuidados, apêndice; `relatorio_tecnico.html`) e **executivo** (visual, com filtros por laboratório principal, segmento, classe, porte, alerta, ação sugerida e cliente; `relatorio_executivo.html`). O executivo **tem JavaScript** (Plotly pela CDN + filtros), o que substitui o "sem script" do T87; precisa de internet para abrir e, no SharePoint, pode ser baixado em vez de exibido (conferir na T83). Os notebooks de colar já geram os dois (`als_kpi_completo` etapa 3; `als_kpi_diario` regrava o executivo com o mês corrente). `relatorio_forecast.py` (T82) foi substituído por `relatorio_executivo.py` | Usuário (24/11/2026) |
| D38 | **Operação com exatamente 3 notebooks e Gold no schema `ds_forecast`.** (1) **Mensal** (dia 1): `als_kpi_completo` + `als_kpi_vendas` num notebook só, KPI 1 e depois KPI 2, reaproveitando o item `als_kpi_completo` (T93); (2) **diário** `als_kpi_diario`, sem mudança de lógica; (3) **validação** `als_kpi_backtest`, sem mudança de lógica. Nenhum notebook novo é pedido ao Caio. O código fica dentro dos notebooks (células de fontes), não em `.py` no `Files/`. Tabelas só `als_fc_*` no schema **`ds_forecast`** da Gold (responde ao nome pedido na D31). **O schema fica no `LakehouseOel`** (usuário, 26/11) e **já existe**; o nome usado no código é só `ds_forecast`, padrão nos notebooks, no TMDL e nos pacotes. A política de gravação é a do código: append por `data_corte` com `replaceWhere`, alertas e dimensões substituídos inteiros. O Caio cria o schema vazio. Sem API (D15). Plano vigente: [29](29_plano_vigente_entrega_03-12.md), que substitui o passo a passo do [28](28_passo_a_passo_ate_03-12.md) e o §6 do [26](26_entrega_final_relatorios.md) | Usuário (26/11/2026) |
| D39 | **Relatórios na forma final; hospedagem decidida depois.** A leitura "baixar e abrir" do SharePoint **não** foi aceita como solução. Os 4 HTML são gerados já como ficarão no fim (executivos com filtros) e com o **Plotly embutido** (T97), para abrir com gráficos sem internet. O Rafael decide depois como hospedar no SharePoint ([29](29_plano_vigente_entrega_03-12.md) §D fica como referência das opções). **Quem roda os notebooks é o Rafael.** O código T93–T97 foi aprovado e implementado em 26/11 | Usuário (26/11/2026) |
| D40 | **Sem modelos semânticos: os notebooks são a camada semântica.** Nem o Rafael nem o Caio têm licença ou permissão para editar os semânticos (Pro/PPU e gravação no modelo). As 70 medidas DAX passam para `src/serving/medidas.py` (mesmos nomes, pastas e formatos; mesmas regras de última rodada, nível, quantil e BLANK) e são gravadas em 3 tabelas novas `als_fc_medidas_consumo`, `als_fc_medidas_vendas` (mensal) e `als_fc_medidas_diario` (diário), no `ds_forecast`. Sai o reframe (`refresh_dataset`) do diário e a leitura por DAX do R3/R4 (`leitor_gold`). A verificação "PRONTO" e a conferência DAX × SQL viram células finais do mensal (V6) e do diário (D6) que **falham a execução** se faltar tabela ou se uma medida divergir da origem. Agendamento por **2 pipelines** do Fabric: `als_pl_mensal` (dia 1, 05:00: mensal → diário ao concluir) e `als_pl_diaria` (todo dia, 07:00, pula o dia 1). Substitui a parte "gerados por 2 modelos semânticos" da D35 e a D36; o código dos semânticos fica congelado. Passo a passo no [31](31_notebooks_sem_semantico_e_pipelines.md); T98–T102 | Usuário (30/11/2026) |
| D41 | **O diário desconta o atraso de lançamento pela curva de atraso por amostra.** O esperado até a leitura é p50 × a fração do mês que já devia estar na base: coleta uniforme no mês e atraso coleta → entrada no laboratório medido nos 12 meses anteriores (coletas com 90 dias de maturação, mesma janela da completude mensal). Sem a curva, volta aos dias corridos. Os alertas do mês parcial continuam liberados por tempo (1/3 do mês para queda, metade para sem envio), mas só quando o esperado até a leitura é ≥ 50 × 1/3 ≈ 17 amostras, o mínimo que a regra sem atraso já exigia. `dias_defasagem` passa a ser só atraso de carga da Silver. Motivo: na leitura de 30/11 só ~57% de novembro estava lançado e o diário marcava ritmo 75% e 156 quedas. T104 | Conferência da rodada de 01/12 (usuário aprovou a T104 em 01/12/2026) |
| D42 | **"Como acertamos" só com previsão feita no prazo e mês avaliado lançado.** O resumo do mensal omite o erro da previsão quando (a) o snapshot foi gerado mais de 7 dias depois do corte (`gerado_em`, ou a data do arquivo nos snapshots antigos), caso da carga atrasada de novembro, ou (b) o mês avaliado tem fator de completude > 1,05 (menos de ~95% lançado). No lugar entra um cuidado de leitura dizendo por quê. E o KPI 1 (views, G4 e apêndice do técnico) deixa de ler o `forecast_vendas` de outra rodada: o KPI 2 regrava e valida o seu, com G4 próprio. Mudar a ordem (KPI 2 antes) foi descartado porque uma falha do KPI 2 passaria a impedir os relatórios de consumo. T105 | Conferência da rodada de 01/12 (usuário aprovou a T105 em 01/12/2026) |
| D41b | **Os dois relatórios executivos filtram por país e laboratório.** O de consumo já filtrava; o de vendas troca o seletor único (segmento ou país) por três filtros combináveis (segmento, país, laboratório principal) que recalculam cartões de previsão, gráficos e tabelas. Sem país/laboratório vale o nível total ou segmento; com eles, a soma dos clientes (sem churn). Realizado, mês corrente e R$ por amostra só aparecem sem filtro. A página leva só o agregado segmento × país × laboratório; o contrato da Gold não mudou. Os relatórios técnicos seguem sem filtro. Testado com dados sintéticos no Edge sem interface (`src/serving/relatorio_vendas.py`) | Usuário (30/11/2026) |
| D43 | **Mês maduro = ≥ 90% lançado, pela curva de completude.** Comparações de 12 meses, último mês, média de 6 meses, ritmo recente, "Como acertamos" e os alertas do mensal usam só meses maduros; os meses do fim, ainda chegando, viram aviso. Na rodada de 01/12 o último mês maduro é outubro (94,4%), e os alertas de queda deixam de vir do novembro incompleto (MRS −96%, WEG −99%). Previsão sem sazonalidade (média móvel, ingênuo) é comparada com o ritmo dos 12 meses maduros, não com o mesmo trimestre do ano anterior (fim do "+25,8%"). `FRACAO_ALERTA`/`FRACAO_MADURO` = 0,90. T106, T107 | Revisão dos 5 HTML de 01/12 (usuário, 01/12/2026) |
| D44 | **Vendas: medir certo e avisar.** O backtest da regra do Forecast 27 compara a previsão com o faturamento de quem estava no escopo na origem (recorrentes + não recorrentes ativos); WAPE, viés e faixa p10–p90 saem desse erro. A parte de novos e reativados (fora da regra, D3) e o viés contra o faturamento total aparecem por horizonte no técnico, e os dois relatórios de vendas dizem em uma frase que a previsão cobre só a base, é plana e que o realizado tende a ficar acima do p50. A regra não foi recalibrada. T111, T112 | Usuário (01/12/2026: "apresentar o viés como achado, não como erro") |
| D45 | **Teto de sanidade no fechamento estimado do mês incompleto.** Referência = mesmo mês do ano anterior × variação anual dos 3 últimos meses maduros; teto = referência + 20% (sem ano anterior, média dos 6 últimos meses maduros). Acima do teto não se publica número: o técnico dá a faixa entre o já lançado e o teto e manda aguardar a leitura em que a curva espera 85% lançado; o diário deixa `projecao_mes` vazio e o cartão do executivo mostra "aguardar". Automático, sem parâmetro por rodada. Motivo: em 01/12 a curva levou novembro a ~101 mil (nov/25: 72,5 mil); setembro e outubro lidos em datas diferentes mostram que a curva espera ~2× o que de fato chega. T121 | Auditoria complementar de 01/12 |
| D46 | **Filtros dos executivos sem salto e faixa honesta.** Vendas: o churn total é rateado entre os clientes pela base de cada um (só no relatório; na Gold o nível cliente segue com churn 0), e com todos os países/laboratórios marcados o total é o mesmo de sem filtro. Consumo: sem filtro, a faixa é a calibrada (a mesma do técnico), também quando o diário lê pela Gold; com filtro, a faixa é soma rotulada e mês com > 1% do p50 sem quantis (ou p10 = p50 = p90) fica sem faixa. Vendas avisa sazonalidade quando o mesmo mês do ano anterior se afasta ≥ 15% da média de 12 meses (dez/25: R$ 4,93 mi × média R$ 6,9 mi). Um só rótulo "sem laboratório". T118, T119, T120 | Auditoria complementar de 01/12 |
| D47 | **Prazo prorrogado: vale a primeira implantação.** As validações externas (faturamento do Protheus, Forecast 27 oficial, oportunidades do Zoho, total do S360) ficam para depois; T134 dispensada nesta fase e T55 resolvida com o Caio | Usuário (02/12/2026) |
| D48 | **Publicação (T83): os 4 HTML saem em produção; depois o trabalho volta ao desenvolvimento** e o usuário avisa a cada nova ida à produção. A publicação no SharePoint é tarefa final e **não trava o aceite** (T91 sem a dependência de T83) | Usuário (02/12/2026) |
| D49 | **Agendamento dentro da pipeline que já existe.** O Rafael não cria pipeline (quem libera é o Luiz, engenheiro de dados). Os notebooks entram na pipeline da Silver (hora em hora) dentro do Se `so_as_7h`, depois das atividades silver; dia 1: backtest → mensal → diário; nos outros dias, só o diário. Sem agendamento novo e sem alterar as atividades existentes. Último recurso: agendar os notebooks direto. Detalhe no [31](31_notebooks_sem_semantico_e_pipelines.md) §3.5b–§3.5c; reafirmado em 05/12. Substitui as pipelines `als_pl_mensal` e `als_pl_diaria` da D40 | Usuário (02/12/2026; 05/12/2026) |
| D50 | **Laboratório e país: achar em outra tabela o que falta numa (T138), sem os bancos próprios dos laboratórios.** Só lakehouse, S360, Zoho e Protheus; `origem_laboratorio` marca medido/inferido. Não espera a decisão do Caio (36 §4, itens 1–2) | Usuário (02/12/2026) |
| D51 | **Próxima fase (reunião de 02/12, [37](37_reuniao_churn_aderencia_2026-12-02.md)): alinhamento Zoho × S360 e "sem primeiro envio" feitos pelo repositório.** O setor/segmento é alinhado por queries nos notebooks, sem esperar o saneamento do Diego (T142); os clientes que compraram e não enviaram viram um HTML autocontido com download em XLSX e PDF para o Max (T145). Os relatórios saem em português claro, sem estrangeirismo nem jargão (T136) | Usuário (02/12/2026) |
| D52 | **A planilha de frequência de coleta da Bianca é a Calculadora v9 (maio/2026): T140 recebida.** Os intervalos de coleta por compartimento e os meses de uso por ano alimentam a regra de churn por família/compartimento (T141, T148). A Calculadora **não** vira fonte do Potencial até decisão explícita; a T149 só mede o efeito (−19,5% nas amostras/ano). A identificação com a planilha pedida pelo Caio é inferência, a confirmar na T150. Perfil no [38](38_calculadora_v9_bianca.md) | Usuário (05/12/2026) |
| D53 | **Segmento Zoho × S360 alinhado por query, com o Zoho valendo no conflito.** O notebook `als_58_alinhamento_segmento` liga o cliente S360 ao Zoho pela ponte da T14. Por entidade, `origem` = `s360` (S360 igual ao Zoho ou Zoho vazio), `zoho` (S360 vazio: usa o Zoho), `conflito` (os dois diferentes: usa o Zoho, que é a fonte atualizada, [37](37_reuniao_churn_aderencia_2026-12-02.md) §2) ou `sem_segmento`. A ordem de prioridade põe antes os clientes antigos (1ª amostra antes da janela de 12 meses) e, dentro de cada grupo, o maior volume de 12 meses. Saída só em `Files/als_oilmodel/saida/segmento_alinhamento/`, sem tabela. O pipeline continua com o segmento do Zoho até sair o número do Fabric. T142 | Usuário (02/12/2026: "queries nos notebooks, sem esperar o saneamento") |

## 2. Hipóteses a testar por protótipo

Todas as hipóteses abaixo serão prototipadas e comparadas por acurácia (backtest) e custo (CU na F8). O cliente escolhe a melhor.

| # | Hipótese | Alternativas a comparar |
|---|----------|-------------------------|
| H1 | Papel das oportunidades >80% do Zoho no forecast | (a) somam ao forecast, como no Power BI atual; (b) só descontam, no cross-check. **27/10 (T17, parcial):** `src/features/receita.py` separa o realizado total do realizado em escopo (recorrente + não recorrente ativo no corte), que é a base para medir a dupla contagem na T18. **27/10 (T18, código pronto, resultado pendente):** `src/features/crosscheck.py` + `notebooks/30_kpi2_vendas/32_crosscheck_zoho.py` comparam, por corte mensal (ago/25–ago/26) e horizonte 1–3, quatro variantes sobre o Forecast 27 calculado dos dados: só base, base + oportunidades >80% (soma), base + só as de entidades fora do escopo (desconta_escopo) e base − o que a base já projeta por entidade (desconta_parcial); mede WAPE/viés e a parte das oportunidades em entidades já projetadas. Testes em `tests/test_crosscheck.py` (5 passam). **A execução em dados reais foi interrompida por falta de memória da máquina e não deu número**; reexecutar o notebook (cerca de 20 min; consulta de `silver_zoho.deals` só SELECT) antes de fechar a hipótese. Ressalvas: o Zoho guarda só o estado atual do negócio (probabilidade final, não a do corte); `valor` do negócio parece ser valor do contrato (Closed Won soma R$ 921 mi contra R$ 179 mi faturados), por isso há o cenário rateado pelo prazo; `valor_ponderado` da T14 usa a probabilidade final, e 2.118 negócios ganhos ficaram com 50% |
| H2 | O que a receita representa | (a) venda de kit/pacote; (b) análise processada. **27/10 (T17, parcial, dados da T14 em `data/base`):** no Protheus (ago/24–out/26), CFOP x933 (serviço/análise) = R$ 83,1 mi, x949 (outras saídas) = R$ 55,1 mi e x102 (venda de mercadoria/kit) = R$ 31,4 mi. Só 1.315 de 7.424 entidades têm amostras e faturamento. Funções prontas: kit × análise por CFOP, R$/amostra, correlação defasada consumo × receita. **Falta rodar a correlação e o backtest do Forecast 27 (notebook 30_kpi2_vendas)**. EBIT sem fonte na tabela-base (D2) |
| H3 | Formato de entrega | (a) dashboard HTML + acesso SQL às tabelas de saída; (b) modelo semântico (DirectLake); (c) API/MCP **27/10 (T20, protótipo (a) com dados SINTÉTICOS, a saída da T15 não existia):** `src/serving/exemplo/dashboard_sintetico.html` (1 arquivo, ~0,5 MB, sem backend nem recurso externo) mostra Real (realizado + p50 previsto) × Potencial, faixa p10–p90, % Achieved, filtros de segmento, mês/semana e período, tabela por cliente/equipamento e alertas de queda >20% e churn de compartimento. Para o cliente decidir: (a) entrega o resultado já, mas é um retrato estático (dados embutidos, atualização = regerar o arquivo), sem pergunta aberta; as mesmas tabelas ficam acessíveis por SQL (`src/serving/sql/01_forecast_consumo.sql`, proposta não executada); (b) e (c) permitiriam filtro/consulta ao vivo e o agente do CRM, que o HTML não faz. Limitações: números fictícios; p10/p90 do nível segmento exigem reconciliação (T13), somar quantis não vale; o protótipo não mede custo em CU nem latência (T21). **27/10 (T21):** comparativo com (b) e (c) — ver "H3 · Comparativo de entrega" abaixo. **28/10: decidido, entrega (a) + (b)** (D13/D14); (c) API/MCP fica para a fase do agente. A Fase 5b ([06](06_plano_execucao.md), T26–T36) liga (a) e (b) às saídas reais e mede CU e latência |
| H4 | Regra de recorrência: última compra <90 dias é E ou OU | **Resolvida: E** (texto do Forecast 27; Customer Status dá 233 só com ≥6 meses vs 231 com E). Ver [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) |
| H5 | De onde vem o segmento do S360 (T142) | (a) nome da tabela de domínio de `seguimento_cliente_id`/`setor_cliente_id`, se existir no lakehouse; (b) `equipamento.setor` mais frequente nas amostras de 12 meses do cliente (preenchido em 67,6% dos equipamentos, [08](08_dicionario_de_dados_discovery.md)). O `als_58` procura (a) e, se não achar, usa (b). Com `filtrar_lista` ligado, um valor fora do vocabulário do Zoho não conta como segmento (o `setor` pode ser a área da planta). **Aberta:** confirmar no Fabric pelo `vocabulario_s360.csv` |

### H3 · Comparativo de entrega (T21, 27/10)

Base: protótipo (a) da T20 (`src/serving/dashboard.py`, dados sintéticos, sem medição de CU). Avaliação por leitura e estimativa; o que depende de medição está marcado como **a medir (T22)**.

| Critério | (a) Dashboard HTML + SQL | (b) Modelo semântico (DirectLake) | (c) API / MCP |
|---|---|---|---|
| **O que entrega** | Um arquivo HTML com dados embutidos; mesmas tabelas por SQL (`src/serving/sql/01_forecast_consumo.sql`) | Relatório Power BI e medidas DAX sobre `als_*` na Gold, com Direct Lake | Endpoint ou MCP (`07`) que devolve previsão + intervalo sob pergunta |
| **Esforço para entregar** | Baixo: já existe. Falta ligar à saída real da T15/T16 e criar as tabelas `als_*` | Médio: modelo, medidas (WAPE, % Achieved, faixa p10–p90), RLS por segmento, publicação | Alto: serviço, service principal com escopo mínimo, testes de contrato, configuração do cliente MCP no agente |
| **Custo em CU (F8)** | Baixo e pontual: a consulta roda só ao gerar o arquivo (no pipeline). **A medir (T22)** | Consumo por carga do modelo e por consulta DAX; com agregados na Gold fica leve. **A medir (T22)** | Mesmo custo do semântico/SQL por consulta, somado ao do agente (LLM fica fora da F8). Custo por pergunta cresce com o uso. **A medir (T22)** |
| **Manutenção** | Alta: regerar o arquivo a cada corte; mudança de contrato quebra o gerador; sem histórico de versão | Média: atualização pelo pipeline; medidas e RLS versionadas no modelo | Média-alta: contrato de API, segredos, auditoria de consultas, evolução do agente |
| **Latência** | Abrir o arquivo: imediata. Sem consulta ao vivo | Segundos (cache do Direct Lake e de visual); bom para filtros | Segundos por pergunta (consulta + composição da resposta do agente) |
| **Aderência ao agente do CRM (longo prazo)** | Baixa: não é consultável por agente; o SQL serve mas sem camada de negócio | Alta: Fabric data agent ou `Fabric-Analytics-MCP` consultam o semântico direto (`07`, critérios) | Alta e direta: é a própria interface do agente |
| **Risco principal** | Parecer entrega final e ficar desatualizada; número fictício virar referência | Dependência de licença/capacidade para os leitores; medidas DAX pesadas | Custo e superfície de dados crescem sem controle se o contrato não for estreito |

**Leitura.** (a) entrega algo hoje, mas não é caminho de longo prazo. (b) é o ponto de encontro: resolve o relatório e serve de base para o agente via data agent ou MCP fino, sem duplicar regra de negócio. (c) só se justifica quando o agente existir; antes disso é custo sem usuário.

**Recomendação (T21):** (b) como entrega principal, construído sobre as tabelas `als_*` da Gold (agregados pré-calculados, como pede `07`). Manter (a) apenas como retrato provisório para a revisão com o cliente, sem uso operacional. Deixar (c) para a fase do agente do CRM, por cima do semântico. Confirmar a escolha só depois da medição de CU na T22.

**Perguntas objetivas para o cliente decidir:**
1. Os leitores do relatório têm licença Power BI (Pro ou PPU) ou o acesso será pela capacidade F8? Quantos usuários?
2. O agente do CRM entra no escopo desta entrega ou é fase seguinte?
3. A cadência semanal é requisito ou desejável (hoje é pendência da §5)?
4. Basta um relatório com filtros de segmento e período, ou é preciso consulta ao vivo por cliente?
5. Aceita o HTML estático como entrega provisória para a revisão, sabendo que os números do protótipo são fictícios?
6. Há janela de CU livre na F8 para o pipeline de forecast e o consumo de consultas (pendência da §5)?
7. A publicação vai para produção ou primeiro para um workspace de desenvolvimento (T23)? **Respondida em 28/10 (D13):** desenvolvimento por notebook em lakehouses existentes, só tabelas temporárias ou pré-consultas.

**Nota do fechamento (27/10):** a T22 já concluiu, mas mediu o custo de treino e previsão dos modelos (forecast mensal ≈ 150–1.000 CU-s, ver [06](06_plano_execucao.md) Fase 5), não o custo de consulta do semântico/SQL nem a latência. Os "a medir (T22)" acima seguem em aberto como item novo da Fase 5.

**Pendente:** medir CU e latência reais de consulta com as saídas da T15/T16 (T33 e T35, Fase 5b). O contrato `als_*` da T21 muda com D13: nada de tabela permanente, então a T28 redefine o contrato como pré-consultas `v_als_*` e arquivos em `saida/`. O quadro acima assumiu `als_*` na Gold e DirectLake; com D14 a opção (b) começa em Import.

**Hipóteses (reunião de 02/12/2026, [37](37_reuniao_churn_aderencia_2026-12-02.md), pós-entrega):** (a) churn é progressivo (compartimento → equipamento → cliente) e aparece antes na aderência hierárquica (coletados ÷ cadastrados); (b) a janela de churn depende de segmento, equipamento, região e sazonalidade, e a regra fixa de 4/6 meses classifica mal sazonais e novos; (c) cliente que comprou e não enviou é onboarding, não churn; (d) ROI usa benchmarks rotulados como estimativa até haver dados de falha. Testar com a planilha da Bianca (T140) e o piloto (T143).

**Hipótese (02/12/2026, T138):** o laboratório/país que falta em 14–15% da previsão de vendas pode ser inferido por outras tabelas (recebimento da amostra, operação do cliente, país do Zoho, filial do Protheus), marcado como inferido. Não medido; depende do Caio para a tabela filial → laboratório. Roteiro: [36](36_roteiro_reuniao_caio.md) §3.

## 3. Descobertas por dados (engenharia reversa)

Não dependem de resposta do negócio; saem das planilhas, artefatos e tabelas.

| # | O que descobrir | Onde olhar |
|---|-----------------|------------|
| R1 | Fórmulas do Annual Sample Potential (segundo o Bahia: segmento, perfil, família de equipamento, pontos de coleta e similares, sem regressão) | Customer Status, "planilhão", Calculadora. **27/10:** no Customer Status é valor colado (1.314 clientes); fórmula de origem segue com o Bahia. **T05:** sem coluna no S360/Zoho e não reproduzível pelos dados; proposta frota ativa × taxa da família (abaixo) |
| R2 | Quais famílias a Calculadora cobre (Bahia estima 20–30 de mais de 400) | Calculadora × `equipamento.familia_equipamento_id`. **27/10:** 22 famílias em 3 setores, regra reproduzida em Python (48/50 blocos); falta o de-para com `familia_equipamento_id` |
| R3 | Confiabilidade da coluna de equipamento ativo e vida útil por família/segmento | `equipamento`, intervalos entre coletas. **T05:** flag sozinha não serve (96% "ativo"); regra flag = 1 + coleta em 12 meses → 85,9% do cadastro inativo (abaixo) |
| R4 | Taxa de retorno kit→amostra (histórico informal de 70–80%) | Protheus (vendas) × S360 (amostras) |
| R5 | Campo-chave do equipamento no S360 | Candidato: `equipamento_id` |
| R6 | Definição operacional de recorrência de **amostras** (distinta da de faturamento) | `amostra` × `cliente` × Protheus |
| R7 | Ticket médio e conversão atuais da Calculadora | Faturamento Protheus |
| R8 | Classificação de clientes antes da previsão (Fase 1b): recorrente, não recorrente ativo, menor atividade, churn | **Hipótese validada por dados parciais (27/10).** Protótipo em [classificacao.py](../src/features/classificacao.py) e [notebook 12](../notebooks/10_preprocessamento/12_classificacao_clientes.py), sobre os 2.388 clientes do Customer Status (ref. 10/08/2026). Regra: churn se sem venda/amostra há >180 dias; recorrente se compra em ≥6 dos 12 meses; senão "não recorrente ativo" se atinge ≥1 de 3 pontos da pirâmide (faturamento 12m ≥ R$ 10 mil, ≥10 máquinas testadas, potencial ≥500 amostras/ano), senão "menor atividade". Distribuição: recorrente 233 (9,8% dos clientes, 59,2% do faturamento 12m), não recorrente ativo 824 (34,5%; 35,5%), menor atividade 690 (28,9%; 3,1%), churn 641 (26,8%; 2,2%). Concordância com o `Real Status` manual (churn × não churn): 93,2%; os 162 divergentes (6,8%) são todos manual Churn com atividade ≤180 dias (34 na classe não recorrente ativo, 128 na menor atividade); a regra nunca marca churn onde o manual diz ativo. Árvore (profundidade 3, CV 5) prevendo o status manual: acurácia 93,8%, só usa recência (corte ~62 dias, 175 dias e meses de compra), sem ganho sobre a regra; não adotada. Limiares da pirâmide são palpite inicial (percentis), a calibrar com o Bahia/Diego; falta validar se as classes têm comportamento temporal distinto (série mensal) |
| R9 | Casamento das chaves entre S360, Protheus e Zoho (ponte para KPI 2 e cross-check) | **T03 (27/10):** Protheus ↔ S360 casa 40,1% por `id_cigam` e 50,5% com a regra de grupo (código `A`+5 dígitos ↔ 6 dígitos do S360, inferida, não confirmada); `codigo_legado` não é o ERP ID (0,3%). Cadeia amostra → compartimento → equipamento fecha em 97,7%. Só 44,8% do faturamento Protheus tem cliente no S360; 49,5% dos grupos Protheus não têm par no S360 (55,2% do faturamento). Detalhes em [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2 |

### T05 (27/10/2026): origem do Annual Sample Potential e equipamento ativo

Leitura somente leitura do LakehouseOel pela 1433 (`bronze_s360.amostra/compartimento/equipamento/cliente`, `bronze_zoho.accounts`, `silver_zoho.accounts`) cruzada com `data/planilhas/customer_status.parquet`. Data de corte das coletas: 27/10/2026. Coletas com data fora de 2000–27/10/2026 descartadas (há datas de 0001 e 2115).

**Origem do potencial (R1, RN-07): não há fonte rastreável nos dados.**

- Não existe coluna de potencial no S360 nem no Zoho. Os campos mais próximos do Zoho estão vazios ou quase: `average_samples_per_month_last_6_months_trend` e `evolution_of_monitoring_coverage` têm 0 de 9.843 contas preenchidas, e `equipment_monitored_in_the_last_24_months_active` tem 3. `initial_quantity_of_active_equipment` tem 5.630 contas preenchidas, mas não explica o potencial: Spearman 0,39 e razão potencial/equipamentos com mediana 2,9 (p10 0,15, p90 35). O potencial vem de outro lugar.
- No Customer Status o potencial é um inteiro colado (1.314 clientes, 100% inteiros). Nenhum candidato derivado dos dados o reproduz. A tabela mostra Spearman e quanto dos 1.314 fica a até 10% do valor:

  | Candidato (por ERP, S360) | Spearman | Até 10% | Potencial ÷ candidato (mediana) |
  |---|---|---|---|
  | Amostras FY25 (abr/24–mar/25) | **0,75** | 16% | 1,39 |
  | Média FY24–FY26 | 0,72 | 11% | 1,31 |
  | Máximo anual FY22–FY26 | 0,70 | 10% | 0,91 |
  | Frota ativa 12m × taxa anual mediana da família | 0,58 | 11% (20% de tolerância) | 0,81 |
  | Equipamentos com coleta nos últimos 24 meses | 0,67 | 5% | 3,55 |

  O melhor preditor é o realizado do FY25 multiplicado por cerca de 1,4, o que sugere uma meta posta sobre o histórico. Ainda assim, 343 dos 1.314 clientes (26%) têm potencial **abaixo** do que já coletaram no FY25, ou seja, valores defasados. Exemplos de ERP (segmento, potencial, amostras FY25, equipamentos ativos 12m, frota × taxa): 194063 (Generators, 38, 43, 35, 116); 193023 (Preparation, 164, 240, 250, 3.000); 102017 (Mobile, 661, 714, 29, 309).
- O `% Achieved` da planilha é `Current Samples (abr–jul FY26/27) ÷ Annual Sample Potential` em 86,7% das 1.139 linhas, isto é, 4 meses de realizado contra um potencial anual. Isso confirma a decisão D6 de unificar a definição.
- **Proposta para RN-07:** não depender do valor colado. A base derivável é **frota ativa (regra abaixo) × taxa anual da família** (12 ÷ intervalo mediano entre coletas da família, no máximo 12 por ano). Essa base é calibrada pelo benchmark de similares na T16. O valor do Customer Status fica só como referência de comparação. Falta o Bahia confirmar a fórmula original (§5).
- **Chave S360 → ERP:** é `cliente.id_cigam`, não `codigo_legado`. `id_cigam` cobre 2.339 dos 2.388 ERP IDs do Customer Status; `codigo_legado` cobre 1.328. Os totais de abr–jul FY25/26 batem (279.416 na planilha contra 285.276 no S360), mas por cliente só 37% batem exatamente. Uma hipótese é a planilha agrupar contas de outro jeito (filiais, Raiz CNPJ); falta testar.

**Equipamento ativo (R3, RN-08): regra proposta.**

> Um equipamento está **ativo** na data D se `equipamento.ativo = 1` **e** tem coleta válida (amostra não excluída, via compartimento) nos 12 meses até D. Equipamento sem nenhuma coleta é inativo. Só entra na frota do **potencial** como "novo" se `ativo = 1` e foi cadastrado há no máximo 12 meses.

Evidências:

- **Flag `ativo` sozinha não serve.** Marca 1.022.906 dos 1.063.706 equipamentos (96,2%) como ativos, e 463.941 deles nunca tiveram coleta. Os cadastros sem coleta se concentram em 2023 (269.399), o que indica carga em massa. Por outro lado, `ativo = 0` é confiável: de 22.348 equipamentos com flag 0 e histórico, só 392 (1,8%) voltaram a coletar em 12 meses.
- **Tempo desde a última coleta.** No backtest em 31/07/2025, a chance de coletar nos 12 meses seguintes cai com o tempo parado:

  | Meses parado | Chance de voltar a coletar |
  |---|---|
  | ≤3 | 72% |
  | 3–6 | 46% |
  | 6–9 | 27% |
  | 9–12 | 20% |
  | 12–15 | 12% |
  | 15–18 | 8% |
  | 18–24 | 6% |
  | 24–36 | 3% |
  | >60 | 0,4% |

  O corte de 12 meses mantém 88,9% dos equipamentos que voltaram, com precisão de 51,9%. O de 18 meses mantém 93,3%, com precisão de 43,6%.
- **Família não ajuda; vida útil não serve como critério.** Um corte por família (2× o p75 do intervalo da família, entre 12 e 36 meses) chega a precisão 0,480 e recall 0,908, praticamente igual ao corte global de 15 meses (0,475 e 0,916). Há 515 famílias, e o intervalo mediano entre coletas varia de 0,4 a 8,4 meses nas 12 maiores. A "vida" observada (da 1ª à última coleta, equipamentos com 3 ou mais coletas e parados há mais de 24 meses) tem mediana de 0,9 ano e p90 de 3,9 anos. Isso mede a duração do monitoramento, não a vida mecânica, então os ~7 anos da colhedora de cana não são verificáveis com estes dados.

**Inativos sobre o cadastro (1.063.706 equipamentos):**

| Corte | Data | Inativos |
|---|---|---|
| 12 meses | 27/10/2026 | **913.280 (85,9%)** |
| 12 meses | 31/07/2026 | 892.595 (83,9%) |
| 18 meses | 27/10/2026 | 82,2% |

Composição dos inativos em 27/10/2026: 40.800 com flag 0, 463.941 com flag 1 e nunca coletados, e 408.539 com flag 1 e coleta há mais de 12 meses. Restam 150.426 ativos. Somando os 20.706 novos sem coleta ao potencial, os inativos caem para 83,9%.

**Exemplos numéricos** (D = 27/10/2026, `equipamento_id`):

1. **1026195** (família 4552, flag 1): 19 coletas, a última em 11/09/2026 (1,5 mês), intervalo médio de 1,0 mês. **Ativo.**
2. **1005786** (família 4751, flag 1): 6 coletas com intervalo médio de 4,7 meses, a última em 07/02/2025 (20,6 meses). Passou de 12 meses, e equipamentos parados entre 18 e 24 meses voltam só em 6% dos casos. **Inativo.**
3. **1247857** (família 1938, flag 0): 1 coleta em 20/08/2026 (2,2 meses). A flag 0 prevalece, porque só 1,8% dos equipamentos com flag 0 voltam a coletar. **Inativo.** Há 431 casos assim no cadastro, a revisar com o negócio.

### T28–T34 (28/10 a 03/11/2026): saídas reais do KPI 1 e entrega (Fase 5b)

Detalhes em [16](16_decisao_modelos.md) §6, [09](09_conexao_e_consumo_fabric.md) e [07](07_integracao_mcp.md).

- **Contrato (T28):** saídas como pré-consultas `v_als_*` e parquet em `Files/als_oilmodel/saida/`; a divergência `fct_*` × `als_*` sumiu (ver §4).
- **Potencial (T29, dados locais da T14):** 1.996 clientes com frota ativa e 166.600 equipamentos. Realizado 12m = 907.016 amostras; potencial anual 1.080.580 (p10 839.215, p90 1.316.082). % Achieved por cliente: mediana 0,578, p25 0,486, p75 1,000; 22,6% acima de 100%.
- **Limitação:** a tabela-base não tem família nem flag `ativo`, então "similar" vira segmento × porte. O grupo `sem_segmento` tem 908 clientes (45%) e mediana exatamente 0,500. Churn (RN-06) saiu por proxy de calendário, não por horímetro; precisa de leitura no Fabric.
- **Dado sujo:** `Consumer products.` (1.661 linhas) e `--` (1.076) eram segmentos espúrios; normalizados em `rotular_segmento`.
- **Teste G3:** o teste pré-existente falhava porque `metricas` contava cobertura 0 para modelo sem intervalo; corrigido. Suíte: 265 passed, 2 skipped.
- **Entrega:** dashboard (a) com dados reais e pré-consultas SQL (T32); modelo semântico (b) em TMDL, Import sobre `saida/` (T34, D14); notebooks de dev parametrizados por lakehouse (T30); guard contra tabela permanente (T27).
- **Aberto:** T31 `blocked` (publicar em produção exige confirmação); T33 e T35 dependem dela; T26 aguarda o Caio.

- **1ª execução completa no Fabric (T40, 11/11/2026):** o pipeline dev roda inteiro por colagem e reproduz o local (p50 por mês < 0,1% de diferença; realizado até +2,2% em set/26 por lançamentos tardios); G4 104/104. Achados: (a) o Spark do Fabric não lê Parquet com `TIMESTAMP(NANOS)` gravado pelo pandas, por isso as saídas gravam datas em µs; (b) a versão dev sai **sem potencial** (`potencial` e `pct_achieved` vazios, no Fabric e no `data/serving` local), ao contrário da T29 (potencial 1.080.580/ano a partir da T14): falta ligar o potencial à versão dev; (c) `sem_segmento` é o maior bloco do forecast e dos alertas (86 de 280). Números em [09](09_conexao_e_consumo_fabric.md) §0.
- **Potencial ligado à versão dev (11/11/2026):** `dev.potencial` reproduz a T29 na base local (1.080.580 amostras/ano, mediana do % Achieved 0,578, 21 s). Leitura: % Achieved total 84%, 358 mil amostras/ano não capturadas, 42% em Sugar cane e 25% em Mobile; `sem_segmento` (117%) e Lubricants (178%) passam do potencial (frota cadastrada pequena para o volume). Realizado dos últimos 12 meses −6,2% contra os 12 anteriores, tendência que o ingênuo sazonal não captura ([19](19_leitura_dos_resultados_e_melhorias.md)).

### Investigação do `sem_segmento` (12/11/2026, base local; T48 vai detalhar)

- **Tamanho:** 908 de 1.996 clientes com consumo (45,5%) e 154,9 mil de 907,0 mil amostras (17,1%) em 12 meses até set/2026. É o 2º maior grupo depois de Sugar cane (198,9 mil).
- **É concentrado:** os 10 maiores têm 48% do volume do grupo, os 50 maiores 78% (≈ 13% de todas as amostras), os 100 maiores 89% e os 144 com 100 amostras ou mais, 93%. Uma lista curta resolve quase tudo.
- **Origem no Zoho:** 3.238 de 9.843 contas (33%) com `segmento` vazio e 227 só com traço; 1.824 sem ERP ID e 1.776 sem CNPJ.
- **Hipóteses em teste** ([20](20_plano_checklist_caio_labs_e_sem_segmento.md) §4): S1 cliente de fora do Brasil não casa com o Zoho (depende dos laboratórios, T52/T49); S2 campo não preenchido; S3 texto fora da lista; S4 herdar de campo vizinho ou do grupo; S5 inferir pela frota (marcado `inferido`).
- **Não medido ainda:** a causa de cada cliente (T48) e os campos do S360 que poderiam completar (T49).

### MLflow no Fabric (16/11/2026, 1ª execução do backtest)

- **ML experiments não está disponível** na capacidade: cada tentativa de criar experimento devolve `403 FeatureNotAvailable`. O autolog do MLflow, que o Fabric liga por padrão, tentava isso a cada `.fit()` do LightGBM na célula 15 do backtest, enchendo a saída de `ERROR` e gastando ≈ 3 s por ajuste.
- **Correção:** `mlflow.autolog(disable=True)` na célula de sessão do `als_52_backtest` e do `als_50_pre_consultas` (pacote regerado em 16/11). Métricas do backtest ficam em `saida/backtest/` (parquet/json), não no MLflow. Ligar ML experiments é pergunta para o Caio (T55).

### Rodada 2 no Fabric (17/11/2026, backtest real e pipeline com modelo adotado)

Detalhe em [23](23_resultados_rodada_2.md). Só agregados:
- **Segmento:** Theta adotado, WAPE médio 14,4% contra 21,4% da MM12; Sugar cane, Mobile e Grains abaixo de 10%.
- **Cliente:** fica a MM3 (46,7%). O LightGBM bate a régua nos 6 horizontes mas subprevê (viés mediano −17,5%) e a regra do viés o barra (hipótese J2/T64: correção de viés por horizonte).
- **Previsão do total sem sazonalidade:** p50 ≈ 80 mil/mês de nov a abr, enquanto dez–fev do ano anterior ficou ≈ 62 mil/mês. Causa (T65): o total é a soma dos segmentos e o Theta rodava com o teste automático de sazonalidade do statsmodels, que não aprova séries de segmento de 36 meses. Com sazonalidade forçada, backtest local: segmento 30% → 24% de WAPE, total 19% → 11%.
- **Último mês incompleto:** 54–56% lançado no dia do fechamento; entra na MM3 e nos alertas (T63, T67). 33% das quedas voltam sozinhas em 2 meses.
- **Faixa larga demais:** cliente com cobertura 93% (alvo 80%), `q_hi` no teto 3,0; total com ±66% por somar faixas de segmento calibradas em conjunto (T66). G5 reprovado por ler a cobertura bruta. **Resolvido na T66 (18/11, backtest local):** o "teto 3,0" era empate em y = 0, não limite no código; 79% das linhas de cliente têm previsão 0 e inflavam a cobertura, que passa a contar só previsão > 0; cliente por faixa de volume cobre 80%; faixa do total calibrada no total (±11%, 6 origens); G5 lê a cobertura calibrada do adotado. Falta reconferir no Fabric ([23](23_resultados_rodada_2.md) §8).
- **Benchmark do potencial:** 7 segmentos com % Achieved > 100% (Lubricants 200%); grafias duplicadas de segmento (Mid Stream × Mid-stream; Extraction Up Stream × Extraction (Up-stream)) (T68).
- **Exportação:** CSVs param em 1.000 linhas; `erro_por_mes.csv` saiu igual ao `erro_por_cliente.csv`.
- **T63 (17/11):** completar o último mês pela defasagem leva out/26 de 78,7 para 91,4 mil e a MM3 do total de 82,6 para 87,7 mil/mês. O falso positivo de 33% das quedas foi medido em meses maduros, então não é efeito da defasagem.

### Auditoria das tabelas para o medalhão (17/11/2026, T69)

Detalhe em [24](24_validacao_medalhao.md). `scripts/auditar_resultados.py` sobre `data/resultados/`:
- **G4 aprovado:** 373/373 checagens locais; no Fabric, sobre as tabelas completas, 137/138 (só o G5 falha, 233/396).
- **Contratos novos para o backtest** (`previsoes`, `calibracao`, `g3_contrato`, `resumo_g3`, `vencedores`): todos passam; `resumo_g3` recalculado do `g3_contrato` bate; `versao_modelo` do forecast v2 aponta para os vencedores; `tabela.csv` = `backtest_metricas` nas chaves em comum (`TODOS` × `todos`).
- **Linhagem ausente:** `alertas` e os 5 artefatos do backtest não têm `data_corte` nem `versao_modelo` (`pct_achieved` não tem `versao_modelo`): sem isso não se empilham rodadas numa tabela Delta.
- **v1 × v2:** `realizado` muda em 6/1.000 linhas cliente×mês e `realizado_12m` em 131/1.000: dado vivo pela defasagem de lançamento, não erro.
- **Hipótese (para o Luis decidir):** camadas propostas no [24](24_validacao_medalhao.md) §2 (Silver do projeto: base agregada e `previsoes`; Gold: fatos de consumo e qualidade do modelo; diagnósticos fora). Não muda D13/D25: nada é persistido.

### Lote local de 24/11/2026 (T48, T67, T72–T82)

- **Laboratório lido:** `laboratorio_id` entrou na projeção da amostra (lacuna de projeção, não restrição); mix por cliente em `saida/mix_laboratorio.parquet` e laboratório principal no `resumo_cliente`. Nome e país seguem na T52.
- **`sem_segmento` (T48, base local, 12m até set/26):** 908 de 1.996 clientes e 154,9 mil de 907,0 mil amostras (17,1%). Com a planilha Customer Status como 2ª fonte: C1 sem conta no Zoho 571 clientes (4,3% do total de amostras), C2 vazio/traço 96, C3 texto fora da lista (quase tudo "N/A") 66, C4 0, C5 segmento na planilha 175 (60,2% das amostras do grupo). "N/A" no Zoho é, na prática, "Services and Consulting" (137 de 161 casos cobertos). Usar a planilha leva o `sem_segmento` de 17,1% para 6,8%; a meta de 5% depende dos 76 maiores C1/C2 (T51) ou da T49/T50. Concordância Zoho × planilha: 90,8%.
- **Falso positivo do alerta de queda (T67):** 35,2% com 1 mês (jul/25–jul/26), 26,2% exigindo 2 meses seguidos, **18,8% com 3 meses** (padrão adotado, `CONFIRMAR_MESES = 3`); custo: o alerta sai 2 meses depois e cai de ~90 para ~36 por mês. **Decisão do negócio pendente:** 3 meses (cumpre a meta < 20%) ou 2 meses (avisa antes, ~23–26%).
- **Churn em 3 meses (T76):** taxa-base ≈ 35% dos clientes ativos por corte (507–617 positivos em ~1.630). LightGBM calibrado: AUC 0,893, Brier 0,128, precisão top-50 0,925, F1 0,73 no limiar 0,5 fixado antes do backtest; ganho sobre a regra de recência é modesto (AUC +0,02).
- **Gold acumula rodadas:** as medidas do semântico passaram a filtrar a `data_corte` mais recente; DirectLake exige as chaves derivadas e as dimensões gravadas na Gold (`als_fc_dim_*`, T73).
- **Diário (T81):** grava em tabela própria `als_fc_acompanhamento_diario` (replaceWhere por `data_leitura`), nunca sobre a previsão mensal.
- **KPI 2 local (T58):** faturamento 12m R$ 84,2 mi; R$ 127 por amostra (mediana por cliente R$ 280); correlação amostras × faturamento ≈ 0,2; recorrentes 70% do faturamento; somar oportunidades > 80% sobe o trimestre 13%, com 63% delas já projetadas (risco de dupla contagem). H1/H2 só fecham no Fabric (T59).

### Só o Brasil aparece (24/11, [27](27_investigacao_paises.md))

- **Pedido do usuário (25/11):** dados de Brasil, Turquia, Chile, México e Tchéquia, para **as duas KPI** (consumo de amostras e vendas, que deriva do consumo). Hoje só o Brasil é visto. **Causa ainda não apurada.**
- **Consulta 1 (25/11):** a `bronze_s360.laboratorio` tem 17 laboratórios em 6 operações (BRASIL 11, CHILE, MEXICO, EUA, CZECH_REPUBLIC, TURKEY, SAUDI_ARABIA, UK). Os labs de fora existem na origem; H2 (não cadastrado) descartada para eles.
- **Consulta 2 (25/11, `data/amostras_paises.json`):** Chile (464.775 amostras, última 24/11), Tchéquia (159.864, 25/11), México (71.028, 24/11) e Turquia (278, 25/11) têm amostras recentes na bronze. Logo a falta não está na origem para esses países: H1 e H2 descartadas para eles; a perda está depois da bronze (H4 a H6). Arábia Saudita e Reino Unido têm **0 amostras** (H2, "cadastrado sem amostras"; confirmar com o dono da ingestão). Há 1,9 milhão de amostras sem laboratório, que não dá para atribuir a país.
- **Candidata a causa (H5, a confirmar com a consulta 3):** `sql_amostras_mes` (`src/pipeline/dev.py`) faz `JOIN` com compartimento e equipamento; amostra sem um dos dois some. Combina com 24,7% das amostras sem compartimento (§1 do 27).
- **Consulta 3 (25/11):** a junção com compartimento/equipamento perde só 0,8% a 2,2% em México, Tchéquia e Chile, então H5 por junção **não explica** a falta deles. Turquia perde 69,1% (sobram 86 amostras). 85% das amostras sem compartimento são também sem laboratório. Próxima: consulta 8 (data válida e cliente), no 27 §3.1.
- **Consultas 5–8 (25/11): H6 confirmada.** Chile, México e Tchéquia chegam ao fim do pipeline; falta identificar país e laboratório nas saídas (T53). Amostra sem laboratório = ainda não entrou no laboratório; a silver não tem essas amostras. País pelo `operacao_id`, não pelo `time_zone` (Santiago está com o fuso de São Paulo). Turquia: 85 amostras em 12 meses.
- **Decisão (25/11, usuário):** a T53 completa (país, laboratório, grupo_lab, lab_principal, moeda) entra na entrega de 03/12. O `als_kpi_completo` roda de novo em 01/12 com país. O `als_53` sai do caminho crítico.
- **T53 (código, 25/11):** país e laboratório no pipeline, no contrato, na Gold e nos dois semânticos (`dim_cliente.pais` e `moeda`; fato `mix_laboratorio` no `als_consumo`). A pedido do usuário, o `als_kpi_completo` roda já com país, sem esperar 01/12. Faltam os filtros de país nos 4 HTML (T87–T89) e confirmar com o Caio os 4 laboratórios principais do Brasil (provisório: 1, 11, 10 e 15).
- **Notebooks finais prontos (25/11, noite):** `als_kpi_completo`, `als_kpi_vendas` e `als_kpi_diario` geram os 4 HTML em `saida/relatorios/`.
  - **T60:** regra do Forecast 27 nos níveis total, segmento e cliente, com faixa p10–p90 pelo backtest rolling origin da própria regra (`src/pipeline/forecast_vendas.py`). O backtest de vendas fica só em `saida/vendas/`, para não sobrescrever o de consumo na Gold.
  - **Relatórios e leitor:** R3 e R4 em `src/serving/relatorio_vendas.py`; leitor T86 (semântico → Gold → parquet) em `src/serving/leitor_semantico.py`.
  - **Diário (T90):** grava o faturado do mês até a leitura (sem tabela nova; `vendas_diario` fica fora) e pede o *reframe* dos 2 semânticos.
  - **Regra mudada:** o G4 do `forecast_vendas` passou a aceitar `periodo >= data_corte`, porque o mês do corte já é previsto, como no consumo.
- **Hipótese nova (segmento):** os clientes de fora do Brasil não casam com o Zoho (ponte por `id_cigam`/`codigo_legado`), então ficam `sem_segmento` (C1) e sem vendas (H7). Teste: consultas 9–11 do 27 §3.1b (colunas alternativas da `silver_zoho.accounts` e ids de segmento do S360).
- **Silver (H4):** o pipeline não lê a silver; relatórios e acesso direto podem ler (`silver_s360.fato_amostra_aberta`, `fato_amostra_concluida`). A consulta 4 compara bronze × silver por laboratório. O usuário confirmou (25/11) que as duas camadas podem ser usadas para o diagnóstico.
- Pendentes: consultas 9–11 (segmento) e 4 (bronze × silver, opcional depois da consulta 7), mensagem ao Caio e o `als_53` no Fabric. Hipóteses H1–H6 no 27 §2, numeração própria do 27. No código não há filtro de país, operação nem laboratório.

### Conferência do código e da plataforma para a entrega (26/11/2026, [29](29_plano_vigente_entrega_03-12.md) §1 e §C–§E)

- **Nada da cadeia final rodou no Fabric:** a última execução registrada é a Rodada 2 (16–17/11). Gold, KPI 2 (T59), diário, semânticos e SharePoint estão pendentes. Local: 548 testes verdes.
- **O código diverge dos docs em três pontos:**
  - o `refresh_dataset` já existe no diário (o 28 dizia que não);
  - a checagem HTML × Gold não existe (a T90 foi marcada `done` sem ela; vira a T96);
  - o `conferir_saida.py` não confere os 4 HTML (T91).
- **Origem dos 4 HTML no diário:**
  - R1 lê a Gold por Spark;
  - R2 é a cópia do HTML mensal;
  - só R3/R4 tentam o semântico `als_vendas`, com fallback para a Gold e depois para o parquet.
- **Backtest de vendas:** a Gold não tem backtest de vendas, então as medidas de backtest do `als_vendas` saem vazias. O R4 lê o backtest do parquet.
- **Mensal único:** a união do código embutido do completo e do vendas dá 50 arquivos (507 KB) em 31 células de fontes, contra 51 células hoje. O parâmetro `meses_historico` existe nos dois com variáveis de ambiente diferentes e precisa ser renomeado no KPI 2.
- **SharePoint Online (documentação da Microsoft):** HTML numa biblioteca é **baixado, não exibido** (modo *strict*), e o tenant não pode passar a *permissive*. O contorno `.aspx` exige script personalizado, que fica bloqueado por padrão e volta a bloquear em 24 h. Logo, os HTML com filtros JavaScript não abrem no navegador a partir do SharePoint. Recomendação para 03/12: biblioteca com link permanente e "baixar e abrir" ([29](29_plano_vigente_entrega_03-12.md) §D).
- **DirectLake (documentação da Microsoft):**
  - a atualização automática ("Keep your Direct Lake data up to date") vem ligada por padrão;
  - o Desktop cria e edita modelos DirectLake ao vivo, mas **não publica PBIP DirectLake**, então o roteiro do `semantico_pacote.py` precisa de correção (T95);
  - criar pelo Desktop exige XMLA de leitura/gravação na capacidade;
  - na F8, quem vê conteúdo Power BI precisa de Pro;
  - limites na F8: 1.000 arquivos, 1.000 *row groups* e 300 milhões de linhas por tabela.
- **Agendamento (documentação da Microsoft):**
  - existe recorrência mensal por dia do mês, com fuso;
  - o e-mail de falha só vale para execuções agendadas e só para endereços internos;
  - o conector "SharePoint Online File" (preview) aceita destino binário numa atividade de cópia de pipeline.

- **Semânticos (26/11, usuário):** o Caio criou `als_consumo` e `als_vendas` vazios e o Rafael os preenche pelo navegador, com os scripts de `dist/semantico/web/` ([29](29_plano_vigente_entrega_03-12.md) §C.3b). Revê a D32 na parte de quem monta o conteúdo. **Superado em 30/11 (D40):** nem o Rafael nem o Caio conseguem editar os modelos; os semânticos saem da entrega.

### Conferência para o documento de finalização (30/11, [32](32_finalizacao_das_entregas.md))

- **São 19 tabelas `als_fc_*`** (16 + 3 de medidas), conforme `verificar_gold.GRUPOS`. Os docs 29 §B ("17") e 31 ("20") contavam uma a mais; o 31 foi corrigido.
- **Execução no Fabric de 24/11** (`data/resultados/resultados_2411_1034/`, corte 01/11), até aqui sem registro: cliente LightGBM, WAPE 40,9% × 46,6% da MM3; segmento fica na MM12 (21,3%), então o p50 total sai plano; cobertura calibrada do cliente 54–55% (alvo 80%; segmento 80%, total 78%), G5 reprovado em 6/13 recortes e G4 137/138. Diverge do backtest local da T66 (cliente 80%): causa não apurada. O `falso_positivo_alertas` dessa execução não tem a coluna `confirmar`, então os 3 meses da T67 seguem sem medição no Fabric.
- **`consumo_tecnico.html` só muda no mensal:** o diário copia o da última rodada (`als_56_diario`, etapa D5).

### Rodada oficial de 01/12 (corte 01/12, leitura 30/11; conferida pelas exportações dos notebooks)

- **Ambos terminaram:** `als_kpi_mensal` com `GOLD PRONTA` (G4 327/328; a única falha é a G5 de calibração, 6/13 recortes, igual à de 24/11) e `als_kpi_diario` com `CHECAGEM OK` (12/12 medidas iguais ao SELECT na origem; 4 HTML regravados). 19 tabelas em `ds_forecast`; as de fato têm 2 rodadas (01/11 da cópia `als_kpi_mensal_carga_nov` e 01/12), como previsto no 31 §3.0.
- **Novembro ainda está incompleto na base:** fator de completude de nov/26 = **1,76** (só ~57% lançado em 30/11; out = 1,06, set = 1,01). Realizado observado 56,9 mil contra 82–87 mil nos meses anteriores; o próprio relatório estima o fechamento perto de 101 mil.
- **O diário ignora esse atraso:** `dias_defasagem = 0` e, na leitura do último dia, esperado = p50 do mês inteiro (75,8 mil). Sai ritmo 75%, projeção = realizado (56,9 mil) e **156 clientes em `queda_no_mes`** + 11 `sem_envio_no_mes`, em boa parte efeito de lançamento, não de queda (T104). **Corrigido na T104 (D41):** o diário agora desconta o atraso pela curva por amostra; com ~57% esperado, o mesmo realizado vira ritmo ≈ 130% e projeção ≈ 100 mil (estimativa; confirmar na próxima execução).
- **"Como acertamos" do mensal usa o novembro incompleto e a previsão retroativa:** "previsão feita em nov/26 ... errou 60,1% no cliente (viés +33,8%)" e "34,3% no segmento (viés +33,5%)". A previsão de novembro foi gerada em 01/12 com histórico até 31/10 (31 §3.0) e comparada com 57% do mês: não divulgar esses números. "Últimos 12 meses −6,8%" também carrega o atraso de novembro. **Corrigido na T105 (D42):** o "Como acertamos" sai do resumo nesses casos.
- **Ordem no mensal:** as views do KPI 1 (G4 e apêndice do técnico) leem `forecast_vendas.parquet` antes de o KPI 2 regravá-lo; nesta rodada mostram o de corte 01/11 (11.496 linhas, contra 11.592 no de 01/12). Os relatórios de vendas usam o certo (T105). **Corrigido na T105 (D42):** o KPI 1 descarta o `forecast_vendas` de outro corte.
- **Diferenças pequenas e esperadas:** amostras 1.143.012 (consumo) × 1.143.014 (vendas) e 12m 888.040 × 888.044, base viva entre as duas leituras; `backtest_metricas` segue com corte 01/11 (backtest à mão, 31 §3.8).

### Auditoria complementar de 01/12 (dados embutidos nos 5 HTML de `resultados_0112_1520`)

A auditoria leu os payloads dos executivos, além do texto. Os 5 HTML são das 15:20, antes dos merges T105–T113; os itens da revisão (Como acertamos, alertas de novembro, "+25,8%", textos, viés de vendas, H1 0%/0%, `pct_receita`, ações) se confirmam e já estão no lote T105–T117. Achados novos:

- **A faixa do executivo de consumo diverge da do técnico (T118).** O executivo é regravado pelo diário a partir da Gold, e `relatorio_executivo.ler_tabelas` com `spark` não lê `calibracao`. Sem `faixa_total`, o JS soma os quantis dos segmentos: em dez/26 dá 28,2–113,3 mil, contra 61,5–84,9 mil no técnico, e em 3 meses dá 67,7–363 mil, contra 184,5–254,8 mil. De jun/27 em diante os segmentos não têm p10/p90 e a faixa fica com largura zero (p10 = p50 = p90 = 78.092). Somar os quantis dos clientes alarga ainda mais: 1,4–226 mil em nov/27.
- **O laboratório aparece duas vezes (T119):** "Sem laboratório" (20 clientes, `laboratorio.py`) e "sem laboratório" (1.037, `SEM_LAB` do executivo), nos dois executivos.
- **Vendas (T120).** O cartão "Mês corrente" compara novembro realizado (R$ 7,12 mi) com o p50 de dezembro (R$ 6,46 mi), daí os "110%". Ao filtrar por país ou laboratório, o executivo soma os clientes sem o churn, e com tudo marcado o total sobe de R$ 6,46 mi para R$ 6,65 mi. Do faturamento previsto, 14% fica sem país e 15% sem laboratório. Dezembro é sazonal: dez/25 faturou R$ 4,93 mi, contra uma média de R$ 6,9 mi.
- **Sazonalidade nos dois KPIs.** As duas previsões são planas: consumo em 78,1 mil por mês, contra 55–64 mil em dez–fev dos últimos 3 anos, e vendas em R$ 6,46 mi, contra R$ 4,93 mi em dez/25. O primeiro mês que o Caio vai acompanhar tende a sair 20–30% abaixo do p50, e a faixa do total ainda cobre isso, mas no limite. Isso é limitação do modelo e entra nos cuidados de leitura.
- **O fechamento estimado de novembro não é plausível (T121).** Pela curva, só 54% do mês estava lançado no dia 0, o que projeta ~101 mil. Seria o maior mês da série e +39% sobre nov/25 (72,5 mil), com set/26 −4% e out/26 −9% sobre o ano anterior. A projeção do diário pós-T104 (~100 mil) herda a mesma curva. Até conferir, o número não deve ser divulgado. A checagem é a leitura de ~15/12, quando a curva espera ~85% lançado.
- **Cadastro além do top 10 (T122).** 1.036 clientes (34%) aparecem só pelo ID (`s360:`/`zoho:`), com 37,6 mil amostras em 12 meses. Há nomes repetidos com IDs diferentes, como VALE 33592510 (Mobile) × 33931478 (sem_segmento) e TECHNICO NORTE com raiz 11111111. 33 clientes passam de 300% de % Achieved (COSAN LUBRIFICANTES: 19.967 amostras para um potencial de 85; RUMO MALHA PAULISTA: 673%), o que indica frota de terceiros ou equipamento sem cadastro.
- **"Recorrente" com dois sentidos:** no consumo são 720 clientes (classe do S360) e no faturamento são 222 (classe do Forecast 27). Os rótulos são iguais e os universos são diferentes; deixar isso claro nos dois técnicos.
- **Coerências que passaram:** a soma dos clientes bate com o total de segmentos (p50 3m 234.256 × 234.275), os segmentos de vendas somam o total em todos os componentes, o realizado de 12 meses de vendas bate com a série mensal (R$ 83,32 mi) e não há valor negativo. Nenhum cliente parado (1.335) tem previsão maior que zero.

### Fechamento do lote T106–T122 (01/12/2026, T117)

Todos os itens da revisão dos 5 HTML e da auditoria complementar viraram código com teste, foram mesclados no `main` e entram no próximo pacote de colagem (mensal e diário). Decisões D43–D46 no §1.

- **Curva de completude pessimista (T121, [04](04_notas_dados.md)):** mediana dos meses maduros = 54,1% lançado no dia 0, 71,8% em 7 dias, 84,7% em 15, 93,3% em 30. Setembro subiu +3,3% entre 28/10 e 01/12 (a curva previa +6,3%); outubro +1,9% entre 24/11 e 01/12 (previa +4,0%). Novembro estava provavelmente ~75–80% lançado em 01/12 e deve fechar perto de 70–75 mil; com o teto (D45) o técnico diz "entre 56,8 e 81,5 mil, aguardar ~15/12". Hipótese (não confirmada): `data_entrada_laboratorio` não marca quando a amostra entra na série (reentrada/reanálise). Conferir pela leitura de ~15/12; se confirmado, refazer a curva a partir de leituras sucessivas do realizado.
- **Quantis degenerados no forecast (T118):** de jun/27 em diante os segmentos saem com p10 = p50 = p90 (78.092 no total); o problema é do forecast, não do relatório. Os filtros do executivo ficam sem faixa a partir do 7º mês. Acompanhamento para o @cientista-dados (não bloqueia a entrega).
- **Cadastro (T114, T122, [04](04_notas_dados.md)):** `pendencias_cadastro.csv` lista 1.129 clientes só com ID (1.036 `s360:`, 90 `zoho:`, 3 `protheus:`; 55,1 mil amostras, 6,2%), 10 IDs em 4 nomes repetidos ou com raiz fictícia (VALE, TECHNICO NORTE/11111111, PAULO DE ARAUJO RODRIGUES E OUTROS, MARIA DE FATIMA CASTRO PEREIRA) e 33 clientes com % Achieved > 300% (75 mil amostras; COSAN LUBRIFICANTES 19.967 para potencial 85). São os pedidos que o Caio leva ao comercial, junto com sem_segmento (8,7%, meta ≤ 5%).
- **Rótulos (T115, T119):** segmentos do Zoho quase iguais ("Mid Stream" × "Mid-stream", "Extraction (Up-stream)" × "Extraction Up Stream") viram um rótulo na entrada; "Sem laboratório" × "sem laboratório" vira um só.
- **Conferência automática (T116):** `scripts/conferir_saida.py` confere as medidas contra o catálogo, as tabelas de origem e os relatórios, e o texto dos HTML contra os 11 achados da revisão; `--html PASTA` confere só os HTML baixados. Reprova os 5 HTML de 01/12 (16 problemas) e aprova os gerados pelo código atual. Falso positivo em dado real só será visto na próxima rodada.
- **Limitações que ficam como aviso, sem correção:** potencial acima de 100% em Lubricants, Railway, Generators e Road (o quantil 75 não serve de benchmark nesses segmentos; "potencial é referência, não meta"); G5 (faixa p10–p90 cobre 54–80% no cliente, alvo 80%); previsões planas nos dois KPIs (sem sazonalidade: desde a T125 os quatro relatórios avisam quando o mesmo mês do ano anterior se afasta ≥ 15% da média dos 12 meses maduros, regra única em `src/serving/avisos.py`); "recorrente" tem universos diferentes no consumo (720, S360) e no faturamento (222, Forecast 27), e desde a T125 cada técnico diz isso e o rótulo leva a origem.
- **Fatores de churn (T124):** só entra no texto atributo com contribuição SHAP positiva; sem nenhum, ou com prob < 0,2 (início da faixa média), o texto é "sem fator de risco relevante". Resolve os 115 clientes com fator que reduzia o risco e os 748 de risco baixo com "fatores" ([33](33_auditoria_xai_churn.md) §9).

### Auditoria de explicabilidade do M4 churn (T123, 01/12; [33](33_auditoria_xai_churn.md))

- **Os `fatores_churn` são TreeSHAP exato** (diferença 0 entre `pred_contrib` e `shap.TreeExplainer`). A calibração Platt (a = 0,95) não inverte a ordem dos fatores.
- **O modelo aprendeu frequência e recência:** meses com amostra em 3m e em 12m, recência, volume em 3m e maior intervalo somam ~64% da importância; 10 de 11 atributos têm a direção esperada (`variacao_ano` não tem direção e pesa 1,6%). A importância é estável em 5 cortes (correlação de postos ≥ 0,87). Recência + meses com amostra em 12m dão AUC 0,888 contra 0,898 do modelo completo.
- **O LIME concorda com o SHAP:** mesmo fator nº 1 em 85% de 60 clientes (100% no risco alto) e sinal igual em 99%; R² local de 0,45.
- **Achados:** 115 clientes (7%) sem nenhum fator que eleve o risco recebem como "fator" um atributo que o reduz (texto a corrigir); 748 com prob < 0,2 recebem "fatores de risco"; Power plants é subestimado em 18 p.p. no corte 2026-07 (n = 53); "sem segmento" é 42% dos ativos. Nada disso bloqueia 03/12.

### Auditoria da rodada de 01/12 19:49 (4 HTML e 14 saídas de `data/resultados/resultados_0112_1949`, 02/12/2026)

Auditoria externa dos 4 HTML e dos dados embutidos, mais a conferência das saídas baixadas. Os cortes batem (01/12, leitura 30/11) em todas as tabelas, menos no `backtest_metricas`, que ainda é do corte de 01/11. `conferir_saida.py --fabric`: G4 aprovado em 313/314; a falha é a G5, com 233/396 linhas a mais de 10 pontos da cobertura declarada de 80%. `--html`: "% do volume" sai como fração crua em 4 tabelas do técnico de consumo, uma regressão da T112. Tarefas T126–T134 (Bloco N do BACKLOG).

**Críticos**

1. **Previsão inflada por novembro completado sem teto (T126).** `acompanhamento.completar` divide nov/26 por ~0,57 e ele entra nos modelos com ~102 mil, acima do teto de 81,6 mil, que vale só para o texto (D45). Por isso a média de 12 meses do total dá 78,3 mil/mês, contra 75,3 mil nos 12 meses fechados (+3,9%). O LightGBM por cliente usa o mesmo mês.
2. **Sem sazonalidade (T127).** Dez–fev somou 169,2 / 183,7 / 186,2 mil nos últimos 3 anos. A previsão para dez/26–fev/27 é de 234,9 mil (p10 185,0 mil), e "ano anterior × −6%" dá ~175 mil, abaixo do p10. No cliente a previsão é plana (variação mediana em 12 meses de 2%): a Raízen tem 3.080/mês previstos, contra 764–1.340 no último dez–fev.
3. **Técnico e executivo divergem (T128).** Previsão 3m: +3,9% contra o ritmo recente no técnico, +26,1% contra o mesmo período do ano anterior no executivo (a T125 só entrou no técnico). Realizado 12m: 903,9 mil (nov/25–out/26, −5,9%) contra 889,5 mil (dez/25–nov/26 com nov ~57% lançado, −6,7%). A faixa "8 em cada 10" não bate com a cobertura de 54–80% medida no backtest. O % Achieved (82%) e o relatório de vendas (889,6 mil) também usam a janela com novembro; com os meses fechados, o % Achieved seria 83,6%.
4. **Card de vendas em 12 meses (T129).** O −6,9% contra os últimos 12 meses vem só da regra D3: novos e reativados, ~9% do faturamento, ficam fora. O viés é −9,3% contra o total, e o realizado (R$ 83,33 mi) fica quase no p90 (R$ 84,47 mi).

**Importantes e menores**

- **"Não capturado" com duas definições (T133).** 348,9 mil é a soma das diferenças positivas por cliente. O texto, porém, liga esse número aos 82%, e 1,08 mi − 889,5 mil dá ~192 mil. As fatias (Sugar cane 40%, sem_segmento 31%) são sobre ~252 mil por segmento.
- **Faixas degeneradas depois de 6 meses (T132).** Do mês 7 ao 12, a soma dos p10 dos clientes fica em ~1,4 mil/mês e a dos p90 em ~234 mil/mês. O segmento fica sem p10/p90. O total usa 0,79/1,09 fixos, que não abrem com o horizonte.
- **Ações sugeridas (T130).** Os 2.580 "com ação" incluem 1.036 inativos fora da lista de contato e 294 parados; ação de fato são ~1.250. Há 681 com risco alto. A Raízen (−44% em 12 meses) aparece como "Manter, risco 1%". A Cosan (58 mil/ano, zerada desde jul/26) aparece como "Não recorrente ativo".
  - **Corrigido (T130, 02/12):** `resumo_cliente.contar_acoes` separa quem pede ação de inativos (1.036) e parados (294): sobre o `resumo_cliente` de 01/12, 1.274 com ação (era 2.580), e o texto do relatório mostra os três grupos. Nova ação `queda_12m` (12 meses > 30% abaixo dos anteriores, base ≥ 200 amostras no ano anterior): a Raízen passa de "Manter" para contato comercial (79 clientes; 24 vinham de "Manter"). Nova classe `zerado` (nenhuma amostra nos últimos 3 meses depois de ≥ 12 amostras nos 12 meses anteriores, só para recorrente e não recorrente ativo) com ação própria; vale a partir da próxima rodada (a Cosan sai de "Não recorrente ativo"). Os 681 de risco alto são os de probabilidade ≥ 0,5 (mínimo 0,5007) que não caem numa ação anterior; 696 têm faixa "alto". Testes: `tests/test_t130_acoes.py`.
- **Vendas (T129).** O realizado aparece como R$ 0 de dez/23 a jul/24 (o Protheus começa em ago/24). R$ 906 mil/mês (14%) estão sem país e sem laboratório e somem ao filtrar. O churn por componente é R$ 183 mil/mês e o das classes é R$ 222 mil/mês, sem explicação. A frase H1 sai com "—".
- **Consumo, menores (T133).** A tabela de alertas por segmento corta em 10 sem dizer. VALE DO VERDÃO caiu −20,6% em out/26 e ficou fora dos alertas (borda e arredondamento). A linha de potencial muda com o filtro: ~90 mil constante por segmento, 69→90 mil por cliente.
- **Versão das tabelas (T131).** A data do arquivo baixado é a do download. A versão está em `data_corte`, que falta em `alertas`, `cobertura_calibrada` e `pendencias_cadastro`. O `backtest_metricas` não acompanha o corte mensal.
- **Bate:** as somas ×3 e ×12 da previsão e das faixas; as tabelas de segmento e de faixas de % Achieved (348.934); os 60 alertas (35 de queda + 25 sem envio); os componentes de vendas (R$ 6,46 mi/mês) e as classes (R$ 83,33 mi); R$ 127 por amostra; 8,7% do sem segmento; +2,2% em 12m e +10,3% em 3m de vendas.
- **Falta para fechar (T134):** `medidas_vendas`/`medidas_diario`, o log do `als_kpi_completo`, o backtest no corte de 01/12, os relatórios do corte de 01/11 e uma referência externa (Protheus/financeiro, Forecast 27, Zoho, S360).

- **Clientes de fora do Brasil sem nome (02/12/2026; `nome` do S360 medido e preenchido em 100%, T137 feita).** O nome vem só da razão social do Zoho; sem ponte por `id_cigam`/`codigo_legado`, o cliente vira `s360:<id>` e mostra o código. Dos 1.036 `s360:` de 01/12, 999 são de laboratórios de fora: Tchéquia 731 (18,0 mil amostras), Chile 152, México 105, Turquia 10, EUA 1. Todos os clientes da Tchéquia, do México e da Turquia aparecem só pelo código. O Chile tem nome na maior parte (277 contas Zoho). Confirma a S1/C1 do [20](20_plano_checklist_caio_labs_e_sem_segmento.md) para nome e segmento. A `bronze_s360.cliente` tem `nome`/`razao_social`, mas o pipeline não lê esses campos. Pauta com o Caio: [15](15_pauta_decisoes_time.md) §9; correção: T137.

### Fechamento do lote T126–T137 (02/12/2026, Bloco N; T132 e T139 em lote posterior)

- **T126 (feita):** `acompanhamento.completar` limita o fator da curva pelo teto de sanidade (D45) também na série que entra nos modelos. No caso de 01/12, nov/26 entra com 81,5 mil em vez de 99,4 mil; a média de 12 meses cai de 78,0 para 76,6 mil. O `als_50` imprime o log de completude. Testes: `tests/test_t126_completude_modelo.py`.
- **T127 (feita, adoção pendente):** candidatos sazonais `sazonal_tendencia` e `media12_indice` no total, segmento e cliente, e `mes_alvo`/`lag_12_alvo` no LightGBM. No backtest local (6 origens, out/25–mar/26), `media12_indice` tem o menor WAPE no total (6,2%) e no segmento (18,2%) em h1–h5, mas perde no h6 para a média móvel de 12 meses e **não passa o G3**: o segmento adotado continua na MM12. O cliente fica no LightGBM (42,5%). Tabelas em [05](05_criterios_sucesso.md). Hipótese nova: combinar os dois conforme o horizonte (entra na T132).
- **T128 (feita):** `medidas.janela_12m` é a janela única de 12 meses maduros, usada no técnico, no executivo, no % Achieved e nas vendas, com a mesma comparação de 3 meses; a faixa usa a cobertura medida; "% do volume" volta a sair em %.
- **T129 (parcial):** card de 12 meses com duas leituras, realizado vazio antes do Protheus (ago/24), nota sobre o que está sem país/laboratório, frase do churn e H1 sem traço. A suíte completa não rodou no commit; a explicação do churn por componente (R$ 183 mil/mês) × classes (R$ 222 mil/mês) segue sem fechamento.
- **T130 (feita):** ver a linha "Corrigido (T130)" no §3 acima.
- **T131 (feita):** `saida/manifesto.json` (corte, leitura, hora, notebook; linhas, corte e hash por tabela); `data_corte` em `alertas` e `cobertura_calibrada`; `conferir_saida` reprova cortes divergentes. O backtest mensal roda antes do mensal ([31](31_notebooks_sem_semantico_e_pipelines.md) §3.9).
- **T135 (feita):** teste do backtest com os segmentos unificados (`tests/test_t135_backtest_segmentos.py`).
- **T137 (feita):** `nome_s360` na leitura do cliente; quem não tem ponte com o Zoho sai de `so_id_cru` e entra em `s360_sem_ponte` com o nome do S360.
- **T33 (parcial):** linha de base local das 4 pré-consultas: ≈ 4,3 s no total (quase tudo é materializar as 247.920 linhas do `dashboard_forecast`); estimativa de ≈ 100 CU-s. Falta medir no Fabric ([06](06_plano_execucao.md) §5).
- **T51 (feita):** pauta dos maiores clientes sem segmento em [15](15_pauta_decisoes_time.md) §9, sem nomes. A resposta do negócio continua no §5.
- **T61 (feita):** rotina mensal e virada de 01/12 no [18](18_passo_a_passo_rafael.md).
- **T103 (registrada, humana):** o agente só registrou no [31](31_notebooks_sem_semantico_e_pipelines.md) a pipeline existente (Silver, de hora em hora), o desenho com o Se `so_as_7h` e os pontos para o Luiz; criar as pipelines e agendar continua com o Luiz/Caio. Pytest local: 716 passaram, 5 falharam (layout, backlog, 2 `[real]` e 1 não identificada).
- **T132 (feita):** só previsões > 0 calibram (a mesma população da cobertura), a razão não estreita com o horizonte, o total tem fator por horizonte (log(y ÷ ŷ) = m + z × h^0,5) e `estender` leva a calibração de h6 até h12. Backtest local (6 origens, h1–h12): cliente 80,0–80,3% em h1–h6 (antes 57–58%) e 76,7–80,4% em h7–h12 com extensão (antes 75–79%); segmento 79,6–81,2% (antes 0% de h7 a h12); total 77,8% com h1–h12 medidos. Na última origem, soma dos p10 do cliente em h7–h12 vai de ~620 para 10,0–10,6 mil. Detalhes em [05](05_criterios_sucesso.md). Ressalva: com 6 origens cada horizonte tem 6 pares (um par vale 16,7 p.p.). **Descoberta:** a calibração antiga apertava o cliente em h1–h6 porque ~80% das linhas têm previsão 0. A adoção da sazonalidade (T127) continua pendente: a hipótese de combinar candidatos por horizonte não foi testada nesta tarefa. O backtest do Fabric (h6) já dá faixa até h12 pela extensão, mas precisa de nova colagem e rodada.
- **T139 (feita, parcial):** rascunho de aderência por proxy em [37](37_reuniao_churn_aderencia_2026-12-02.md) §5 (`scripts/rascunho_aderencia_t139.py`). Aderência geral 51,6%; entre os 110.699 equipamentos com 2+ compartimentos, 41,5% pararam por completo e só 12,4% têm corte parcial. **Hipótese nova (a testar na T143):** a aderência baixa é sobretudo churn de equipamento (R1), não churn progressivo de compartimento. Família e compartimento não saem localmente (falta o cadastro do S360) e a previsão de 3 e 12 meses sai só no Fabric. A suíte local ficou com 20 falhas e 8 erros em testes que leem `data/`; não foi reexecutada com os dados reais.

### Pacote de colagem sem o `manifesto` (02/12/2026 17:44, T146)
- No Fabric, a célula da T131 (`from src.serving import manifesto`) falhou no `als_kpi_mensal`: o `fabric_bundle.fecho` embutia só o fecho de raízes fixas (`FONTES_KPI1/2`) e o `manifesto` só é importado pela célula do als_51. Agora o fecho inclui os imports `src.*` das células de cada notebook, e `tests/test_fabric_colar.py::test_todo_import_src_das_celulas_esta_embutido` reprova o pacote se algum import das células não estiver embutido. Exige recolar o `als_kpi_mensal` ([18](18_passo_a_passo_rafael.md), substituir o notebook inteiro).
- Na mesma revisão: o relatório de vendas quebrava com TypeError (`_kpi` com 5 argumentos, vindo da T129 parcial) e foi corrigido; a T135 estava `done` só com os testes (o código não entrou) e voltou para `todo`; o `run_backlog.py` cria o worktree a partir da `main` local (o `claude -w` usava `origin/HEAD`, defasado em 3ac19f7f, e a T136 rodou sobre código antigo). Falhas restantes na suíte: `test_conferir_saida::test_referencia_local…` e `test_serving[real]`, pela referência local de outubro (`data/serving`) sem as colunas novas do contrato; não são do código.

### Respostas do usuário às pendências (02/12/2026)
- **Prazo:** o projeto foi prorrogado; vale só a primeira implantação. T134 (validações externas) dispensada nesta fase; T55 resolvida (combinado com o Caio).
- **Publicação (T83):** os 4 relatórios saem em **produção**; depois o trabalho volta ao **desenvolvimento** e o usuário avisa a cada nova ida à produção. A publicação no SharePoint é tarefa final e não trava o aceite (T91 sem a dependência de T83).
- **Laboratório e país (T138):** o que falta numa tabela deve ser achado em outra; alguns laboratórios têm bancos próprios, então as vendas são previstas com o lakehouse e os outros bancos a que o usuário tem acesso. Não espera o Caio (36 §4, itens 1–2 saem do §5). Sem acesso aos bancos próprios dos laboratórios (usuário, 02/12): vale só o que já está disponível (lakehouse, S360, Zoho, Protheus).
- **Bianca (T140):** seguir sem a planilha; o usuário precisa obter o acesso. A ata de 01/12 está em `Raio X.docx` (fora do git). T141 depende só da T142.
- **Diego (T142):** o alinhamento de setor/segmento Zoho × S360 é feito por queries nos notebooks do projeto (relacionando as tabelas), sem esperar o saneamento. **Max (T145):** a exploração dos clientes "sem primeiro envio" vira um HTML com download em XLSX e PDF.

### Calculadora v9 da Bianca (05/12/2026)
- Lida e comparada com a v8 em [38](38_calculadora_v9_bianca.md): mesma regra por compartimento; só mudaram os intervalos (250 → 500 h; 1.250 → 1.500 h na Florestal) e os meses do primeiro Forwarder (12 → 9). Amostras/ano sem diesel: 14.487 → 11.655 (−19,5%; Construção/Mineração −18,2%, Agro −28,2%, Florestal −4,4%); faturamento do dealer R$ 1,41 mi → R$ 1,14 mi. O parser lê a v9 sem mudança: 48 de 50 blocos reproduzidos (as 2 divergências de Agro CAMINHÕES "com diesel" são as mesmas da v8).
- **Descoberta:** a Escavadeira (556 máquinas, 2.000 h) responde por 99,6% do total de Construção/Mineração (10.008 de 10.048); sem confirmar se é frota real, o total do setor não é confiável. Com o piso ⌊ ⌋ e 500 h, máquina de 300 h/ano vira zero (Colheitadeira: 3 → 0).
- **Hipótese (a confirmar com a Bianca, T150):** é a planilha de frequência pedida na reunião de 02/12 (as famílias da ata são as da aba AGRO). Tarefas T147–T150.
### Fechamento do lote T41, T55, T59, T133, T134, T136, T138, T142, T145, T146, T147 (08/12/2026)
- **T41 e T59 (humanas, feitas):** o backtest e o `als_kpi_vendas` rodaram no Fabric na rodada de 01/12 (conferida na §3 acima: mensal `GOLD PRONTA`, diário `CHECAGEM OK`, 19 tabelas em `ds_forecast`). A G5 de calibração e o `backtest_metricas` de corte 01/11 foram tratados nas T131/T132.
- **T55 e T134:** respondidas pelo usuário em 02/12 (D47); sem validação externa nesta fase.
- **T133 (feita):** "não capturado" com uma só definição, potencial por filtro, alertas sem corte silencioso em 10 e borda de 20% (VALE DO VERDÃO, −20,6%, volta aos alertas). Testes em `tests/test_t133_consumo_menores.py`.
- **T136 (feita):** glossário único `src/serving/glossario.py` e checagens `estrangeirismo` e `jargao` no `conferir_saida --html`; os 4 HTML de 01/12 reprovavam e, regerados, passam com os mesmos números ([26](26_entrega_final_relatorios.md) §3).
- **T138 (feita no código):** laboratório e país inferidos por recebimento, histórico do cliente, filial do Protheus e usuário, com `origem_laboratorio` (`medido`/`inferido`); totais não mudam. **Pendente:** medir a cobertura no Fabric (R$ 906 mil/mês sem laboratório), ligar no `als_50` e pôr `origem_laboratorio` no contrato ([04](04_notas_dados.md)). A **hipótese de 02/12 (§2, T138) segue não medida**.
- **T142 (feita no código, D53):** ver a seção abaixo; cobertura depois do S360 e número de conflitos só saem do `als_58` no Fabric.
- **T145 (feita):** `als_59_sem_primeiro_envio` e `src/serving/sem_primeiro_envio.py`: clientes com nota de saída no Protheus e nenhuma amostra no S360, com situação pelo CFOP (onboarding = kit; conferir cadastro = análise faturada). HTML com XLSX e PDF ([37](37_reuniao_churn_aderencia_2026-12-02.md) §6).
- **T146 (feita):** o pacote de colagem embute os imports `src.*` das células (ver a seção de 02/12 17:44).
- **T147 (feita):** a Calculadora é lida pela versão mais nova (`versao` nos specs v8/v9); v9 reproduz 48 de 50 blocos. **Descoberta:** as 2 divergências são erros da própria planilha (0 digitado no lugar da fórmula `ROUNDDOWN` em CAMINHÕES com diesel; total `AJ29 = AJ10` em CAMINHÕES CANA); com as fórmulas, o total com diesel vai de 12.656 para 12.881, o sem diesel (11.655) não muda e nenhum número publicado depende disso. Confirmar com a Bianca na T150. Suíte: 793 passaram, 4 puladas, 8 falharam (já falhavam no commit base; layout, `test_serving`, T135).

### Alinhamento de segmento Zoho × S360 (T142, 02/12/2026; [37](37_reuniao_churn_aderencia_2026-12-02.md) §7)
- Base local (corte 01/10/2026, 12 meses), só o lado do Zoho, porque a base bruta não tem o segmento do S360. 1.996 clientes; 1.088 têm segmento do Zoho (54,5% dos clientes, 82,9% das amostras). Os 908 sem segmento somam 154,9 mil amostras, o mesmo número do 15 §10.
- **568 dos 908 sem segmento não têm ponte com o Zoho** (`s360:`). Para eles, o segmento do S360 é a única fonte possível.
- 627 clientes antigos concentram 150,1 mil das 154,9 mil amostras sem segmento. Entre os 144 primeiros da ordem de prioridade, 24 estão sem segmento, com 98,6 mil amostras.
- A cobertura depois do S360 e o número de conflitos saem da execução do `als_58` no Fabric (pendente).

## 4. Correções feitas na documentação

| Problema | Correção |
|----------|----------|
| `AGENTS.md`, `MEMORY.md`, `README_AGENTES.md`, `SETUP_AGENTES_SUMMARY.md`, `AGENTS_QUICK_START.md`, `AGENT_ARCHITECTURE.md`, `.claude/agents_config.json` e memórias dos agentes descreviam o projeto como forecast de TAT | Reescritos para consumo de amostras + vendas |
| Cinco arquivos de agentes repetiam o mesmo conteúdo (~52 KB) e a documentação não era atualizada ao concluir tarefas | Consolidados em um `AGENTS.md` enxuto com regra de documentação (27/10); hook em `.claude/settings.json` lembra a regra após editar código ou rodar scripts |
| Backlog espalhado em listas de fases (06) e etapas (12), sem prompts nem ordem de execução | `BACKLOG.md` na raiz com 40 tarefas (T01–T40; T26–T40 são o Bloco F, aberto em 28/10; T37–T40 da Fase 5c, 05/11), dependências, arquivos tocados e prompt copiável; `scripts/backlog.py` lista, mostra o próximo lote paralelo seguro e atualiza status; `scripts/run_backlog.py run` dispara sessões `claude --bg` em worktree isolado; `PROGRESSO.md` é gerado a partir do backlog; operação PC/celular em `AUTOMATIZACAO.md` (27/10) |
| Agentes podiam alterar dados já existentes no Fabric de produção; regra de confirmação genérica | Decisão do usuário (27/10): agentes executam o Fabric por API e publicam objetos novos (`Files/als_oilmodel/`, notebooks `als_*`); só alterar dado existente exige pessoa. Barreira em `scripts/fabric_guard.py` (hook + `fabric_deploy.py`), liberação só com `ALS_FABRIC_ESCRITA=1`. Limite: inspeciona texto, não pega escrita montada dinamicamente |
| Sessões do backlog paravam em prompts de permissão, terminavam sem integrar na main e usavam um modelo só | `run_backlog.py` (27/10): campo `Dificuldade` roteia modelo/esforço/teto de gasto; `colher` commita, faz merge e marca `done`; `auto` repete colher + disparo; sessões em `bypassPermissions` com o hook `fabric_guard` mantido |
| Doc 12 dizia que o probe falhou e que Protheus e Zoho não apareciam | Estado atual atualizado: probe refeito, tudo no `LakehouseOel` |
| Doc 04 mandava desenhar o medallion; doc 06 dizia que já existe | Alinhados: medallion existente |
| % Achieved com duas definições (02/01/apresentação × 08) | Unificado (D6) |
| Novos/reativados e EBIT tratados como parte única do KPI 2 | Ajustados (D2, D3) |
| Entrega tratada como modelo semântico + MCP já decididos | Marcada como hipótese a prototipar (H3) |
| Perguntas "ao cliente" já respondidas ou viradas em descoberta | Removidas dos docs 03, 06, 10 e 12 |
| Grafia "Proteus" | Unificada para "Protheus" (exceto doc 00, fiel ao PDF) |
| `LEIA-ME` desatualizado | Índice completo |
| Docs falavam em `lh_forecast` novo e em tabelas `als_*`/`fct_*` na Gold como destino das saídas; divergência de nomes entre doc 09 (`fct_*`) e o SQL da T20 (`als_*`) | 28/10 (D13): sem lakehouse novo nem tabela permanente; saídas como pré-consultas `v_als_*` e arquivos em `Files/als_oilmodel/saida/`. A T28 fixa o contrato e resolve a divergência de nomes |
| Integração da T21 com conflito em 07 e 13 (T20 e T21 editaram a mesma seção de H3) | Resolvido à mão (27/10): mantidos o protótipo H3a da T20 e o comparativo da T21 em 07; em 13, a linha H3 da T20 ganhou a referência ao quadro da T21 |

| Docs 01, 03, 05, 06, 09 e 12 descreviam a arquitetura original (`lh_forecast`, Gold, MLflow, Data Pipelines, Great Expectations, escolha entre 3 entregas), que as restrições de acesso e de produção tornaram inviável | 12/11 (D24, D25): o 06 foi reescrito como plano vigente, organizado em rodadas, e o plano antigo passou para o histórico dentro dele. O 12 virou histórico. Os docs 01, 03, 05 e 09 ganharam nota ou ajuste para a arquitetura real. T38 e T39 foram marcadas como concluídas na prática (a T40 rodou; os 2 notebooks existem); o que ficou sem resposta passou para a T55 |

**Mantidos como estão:** `documentacao-tecnica.md` e `00_escopo_original.md` (fiéis à fonte), planilhas convertidas e a transcrição.
**27/10 (T24):** o `.md` da apresentação foi reescrito com o escopo atual (KPI 1 Real/Potencial; KPI 2 com faturamento e EBIT separados; novos e reativados fora; % Achieved de D6; entrega por protótipos H3; decisões D1–D12).
**Pendente (binários):** `Apresentacao_Executiva…v2.pptx` e `Plano_Executivo…v2.pdf` continuam na versão anterior (6 componentes, EBIT único, % Achieved antigo, entrega via semântico + MCP) até serem regerados a partir do `.md`.

## 5. Pontos ainda sem resposta (não bloqueiam a Fase 0)

- **Calculadora v9 (T150, [38](38_calculadora_v9_bianca.md) §4):** por que os intervalos subiram de 250 h para 500 h (e 1.250 h para 1.500 h)? A Escavadeira de 556 máquinas é frota real? Ticket e conversão seguem valendo? A Calculadora passa a ser fonte do Potencial ou só referência de frequência? Esta é a planilha de frequência pedida pelo Caio (T140)?
- Meta numérica de acurácia (MAPE) por KPI e horizontes de previsão.
- Cadência exigida: semanal é requisito ou desejável?
- Hierarquia matriz/filial do Zoho utilizável para agrupar clientes (ex.: 8 usinas de um grupo)?
- Janela de CU livre na F8 para agendar pipelines. A T22 estimou a necessidade (forecast mensal 15–20 min de notebook de 2 vCores; backtest trimestral ≈ 35 min sem ETS); falta o time informar a janela livre.
- **Pedido ao Caio (05/11, [17](17_plano_operacao_sem_licenca.md) §7):** os notebooks foram criados e rodaram (T40, 11/11). Ainda sem resposta, e agora dentro da T55: modelo semântico (quem publica; licença dos leitores na F8) e CU da primeira execução. O download de `Files/` não funciona (D19).
- **Entrega de 03/12 (26/11, [29](29_plano_vigente_entrega_03-12.md) §0 e §G, mensagem pronta):**
  - ~~em qual lakehouse fica o schema~~ (respondido: `LakehouseOel`, D38); se o schema já existe (o Caio cria vazio);
  - confirmação escrita da política de gravação;
  - horário e frequência da carga da Silver;
  - ~~se o Caio aceita um pipeline~~ (D40: o Rafael cria `als_pl_mensal` e `als_pl_diaria`; o Caio só se o Rafael não puder criar o item);
  - ~~se ele tem Pro, XMLA e Tabular Editor para criar o DirectLake~~ (sem semânticos, D40);
  - ~~quem executa os notebooks~~ (respondido: o Rafael, D39);
  - site e biblioteca do SharePoint e quem acessa (a forma de hospedagem fica com o Rafael, depois; D39).
- **Rodada 0 com o Caio (T71), o que ficou aberto depois das respostas de 18/11 (D30–D33):** nome do schema Gold (**respondido em 26/11: `ds_forecast`, D38**; falta o lakehouse por escrito); fontes, usuários e perguntas do Data Agent atual; qual tabela do S360 é a "ordem de compra" (M6; descobrir por consulta no Fabric, T80).
- Fórmula original do Annual Sample Potential (R1): os dados não a reproduzem; o potencial de Customer Status é valor colado, com 26% dos clientes abaixo do realizado de FY25. Confirmar com o Bahia.
- Regra de grupo do ERP ID (R9): o código de 6 dígitos do S360/Zoho seria o código Protheus + 1 dígito de filial (`A19129` + `5`). Confirmar com o time de dados.
- Por que 49,5% dos grupos Protheus (55,2% do faturamento) não têm cliente no S360 (R9): venda de peças, intercompany, cliente sem coleta ou código guardado de outro jeito. Não apurado.
- Por que `id_protheus` do Zoho está 100% nulo e o CNPJ falta em S360 e Protheus (R9). Pedir ao time de dados.
- Equipamentos com `ativo = 1` e sem coleta (463.941) e com flag 0 mas coleta recente (431 casos, classificados como inativos pela flag): a revisar com o negócio (R3).

- ~~**Checklist do Caio (12/11, [20](20_plano_checklist_caio_labs_e_sem_segmento.md) §1, T55):** 2 notebooks ✅; **o que é a "ordem de compra"**; **tabelas criadas no lakehouse** (liberadas em 18/11, D27; o detalhe passa para a T71); nomes dos 4 laboratórios do Brasil e país de cada laboratório principal. **Respondido: T55 resolvida com o Caio em 02/12 (D47, fechamento de 08/12).**~~
- **Países (24/11, [27](27_investigacao_paises.md) §4):** respondido em parte (25/11, consultas 1 e 2): Turquia, Chile, México e Tchéquia usam o S360 e têm amostras. Ainda em aberto: a ingestão filtra país na origem? Existe outro workspace/lakehouse ou segurança por linha? Por que Arábia Saudita e Reino Unido não têm amostras? Quem aprova o acesso?
- Regra de herança do `segmento` (grupo, campo vizinho, inferência pela frota) e meta de `sem_segmento`: o negócio aceita? (T51).
- **Operação (D24, 12/11):** o Rafael ou o Caio consegue subir arquivo em `Files/als_oilmodel/` pelo portal? Isso reduziria a colagem a 3 células, coladas uma única vez (T62; em 01/12 o Rafael decidiu deixar para depois de 03/12; o passo 0 da T62 é o teste de upload). O Caio aceita agendar o notebook mensal pela interface (T61)? Quem cria os notebooks `als_kpi_vendas` e `als_53_diagnostico_segmento_lab`? (tudo vai na T55).
- **Escopo (D25):** a cadência **mensal** basta, já que a semanal exigiria uma rodada manual por semana? Existe fonte de EBIT por cliente ou segmento, ou o EBIT fica fora desta fase?

## 6. Fechamento da Fase 5b (T36, 11/11/2026)

Escrito depois da primeira execução completa no Fabric (T40) e **antes** da T33 (tempo e CU) e da T35 (semântico pelo Caio). O que depende dessas duas está marcado como pendente e será atualizado quando os números chegarem. Leitura detalhada e melhorias em [19](19_leitura_dos_resultados_e_melhorias.md).

**O que foi medido**

| Item | Resultado | Fonte |
|---|---|---|
| Pipeline dev no Fabric por colagem | Rodou de ponta a ponta (11/11) no `LakehouseOel`, só com SELECT, temp views e arquivos em `Files/als_oilmodel/saida/` (D13 respeitada) | [09](09_conexao_e_consumo_fabric.md) §0 |
| Fidelidade ao local | p50 por mês < 0,1% de diferença; realizado até +2,2% (lançamentos tardios). Contrato G4 104/104 | [09](09_conexao_e_consumo_fabric.md) §0 |
| Volume de saída | `forecast_consumo` 10,7 mi linhas (99% equipamento), `pct_achieved` 318 mil, `alertas` 280 | idem |
| Tempo de execução e CU | **Pendente (T33)**: o export não traz o tempo por célula; CU só pelo Capacity Metrics (Caio). Estimativa anterior da T22: 15–20 min de notebook 2 vCores por rodada mensal | T22, [06](06_plano_execucao.md) |
| Refresh e latência do semântico | **Pendente (T35)**: TMDL pronto (T34), publicação pelo Caio | [07](07_integracao_mcp.md) |

**O que divergiu do plano**
- A execução por API (T31) foi substituída pela colagem (D15). Foram 3 correções até rodar: rebase de datas antigas, views com esquema explícito e datas em µs.
- O potencial ficou fora da 1ª execução. Já está ligado no código (11/11, [19](19_leitura_dos_resultados_e_melhorias.md) §3) e precisa de nova rodada.
- O forecast da dev ainda é o ingênuo sazonal. O backtest real da T15 não foi registrado ([16](16_decisao_modelos.md) §0), então não há modelo "escolhido" em dado real.
- O nível equipamento domina o volume: metade das linhas é de equipamento sem coleta em 12 meses.

**Riscos restantes**
1. A previsão repete o ano anterior e ignora a tendência de −6,2% ao ano: risco de previsão otimista se for usada para planejar antes da T15.
2. 18% da previsão está em `sem_segmento`: a leitura por segmento e o benchmark de potencial ficam distorcidos.
3. Volume de 10,7 mi linhas no modo Import (D14): o refresh do semântico pode ficar pesado. Reduzir o nível equipamento antes da T35 ([19](19_leitura_dos_resultados_e_melhorias.md) §2, item 4).
4. O operador depende de colagem manual a cada mudança de código: 14 células, sendo 9 de código-fonte. Erro de colagem é o modo de falha mais provável.
5. O último mês fechado sai subestimado por lançamentos tardios e vira alerta falso.

**Passos para operacionalizar (F8)**
1. Rodar de novo com o pacote de 14 células (potencial + relatório novo) e registrar os tempos por célula (T33).
2. O Caio publica o semântico Import sobre `saida/` e mede refresh, latência e CU (T35). De preferência depois de reduzir o nível equipamento.
3. Backtest real da T15 e troca do modelo da dev pelo que passar o G3.
4. Agendamento mensal: o notebook roda com `data_corte` vazio (1º dia do mês corrente). A janela de CU na F8 é do Caio (§5).
5. Tabelas persistentes: só com nova autorização (D13). Sem elas, o DirectLake segue fora (D14, T26).

**Decisões revisitadas**
- **(a) dashboard + (b) semântico:** mantida. (a) já funciona com a saída real, e o relatório da Etapa 3 cobre a leitura rápida sem download (D19).
- **Import × DirectLake:** mantém Import (D14) até haver números de refresh (T35). Se o refresh com o nível equipamento reduzido ficar ruim, reabrir a pergunta das `als_dev_*` (T26).

