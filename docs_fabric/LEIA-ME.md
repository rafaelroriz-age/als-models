# ALS / LS — Forecast de Amostras e Vendas (Azure / Microsoft Fabric)

Engajamento de ciência de dados. Índice da documentação (novo escopo, ecossistema Azure).

> **Hierarquia de fontes:** `documentacao-tecnica.md` e a transcrição da reunião de 21/10/2026 são a referência; em caso de divergência vale o mais novo. Decisões e hipóteses: [13](13_revisao_alinhamento_reuniao_2026-10-21.md).

## Comece por aqui (entrega final definida em 24/11/2026)

0. **[39 · Comandos do terminal e mapa da documentação](39_comandos_e_mapa_da_documentacao.md)** (08/12): fluxo de `fabric_colar` → `fabric_mesclar` → colar no Fabric, todos os comandos por finalidade e onde achar cada assunto.
1. **[31 · Notebooks sem semântico e pipelines](31_notebooks_sem_semantico_e_pipelines.md)** (30/11, D40): os semânticos saíram (sem licença); as 70 medidas viram `src/serving/medidas.py` e as tabelas `als_fc_medidas_*`; verificação da Gold dentro dos notebooks; passo a passo de 01/12 (colar, rodada oficial, pipelines `als_pl_mensal` e `als_pl_diaria`, agendamento e aceite). Substitui a §C do 29 e as §4.4–§6 do 30.
1. **[29 · Plano vigente da entrega de 03/12](29_plano_vigente_entrega_03-12.md)** (26/11, D38): 3 notebooks (mensal = consumo + vendas, diário, validação), Gold no schema `ds_forecast`, semânticos clique a clique, SharePoint (HTML baixa em vez de abrir, alternativas), agendamento, cronograma até 03/12, mensagem ao Caio, riscos e aceite. Substitui o passo a passo do 28 e o §6 do 26.
1. **[26 · Entrega final: 4 relatórios de 2 semânticos](26_entrega_final_relatorios.md)**: semânticos `als_consumo` (KPI 1) e `als_vendas` (KPI 2); relatório técnico e executivo para cada KPI, em HTML, atualizados diariamente e publicados no SharePoint; passo a passo até **qui 03/12/2026** (T84–T91). O Data Agent saiu do escopo (D35).
1. [25 · Plano de integração com o Fabric Data Agent](25_plano_integracao_agente.md): referência técnica da Gold `als_fc_*`, dos modelos M1–M6, do diário (T81) e do HTML (T82); a definição de entrega dele foi substituída pelo 26.
2. [06 · Plano de execução](06_plano_execucao.md) §1–§5: restrições L1–L9, como uma rodada funciona e onde estamos. A §6 aponta para o 25.
3. [13 · Decisões](13_revisao_alinhamento_reuniao_2026-10-21.md) §1 (D13–D35) e §5 (perguntas abertas).
4. [22 · Próximos passos da Rodada 2](22_proximos_passos_rodada_2.md) e [23](23_resultados_rodada_2.md) (último resultado no Fabric); [18 · Passo a passo](18_passo_a_passo_rafael.md) para o detalhe de cada clique; [20](20_plano_checklist_caio_labs_e_sem_segmento.md) para segmento e laboratórios.
5. [BACKLOG](../BACKLOG.md): `python scripts/backlog.py next` (Bloco M = entrega final, T84–T91).

**Históricos (não são plano):** [12](12_plano_trabalho_esboco.md) (Etapas 1–4 originais), o fim do [06](06_plano_execucao.md) (plano de 27/10), as §1–§3 do [09](09_conexao_e_consumo_fabric.md) (`lh_forecast`) e as partes de MCP do [07](07_integracao_mcp.md).

## Documentos

| Arquivo | Conteúdo |
|---------|----------|
| [00_escopo_original.md](00_escopo_original.md) | Escopo original convertido do PDF (fiel) |
| [01_visao_geral.md](01_visao_geral.md) | Resumo do projeto e arquitetura Fabric |
| [02_glossario.md](02_glossario.md) | Termos e implicações de modelagem |
| [03_requisitos.md](03_requisitos.md) | Requisitos funcionais e não funcionais |
| [04_notas_dados.md](04_notas_dados.md) | Fontes (S360, ERP, Zoho), chaves, qualidade |
| [05_criterios_sucesso.md](05_criterios_sucesso.md) | Avaliação: snapshot, reconstrução retroativa, MAPE |
| [06_plano_execucao.md](06_plano_execucao.md) | **Plano vigente (12/11)**: restrições, modelo de operação por rodada, arquitetura real, plano e riscos; histórico das fases e do FinOps no fim |
| [07_integracao_mcp.md](07_integracao_mcp.md) | Modelo semântico (T34/T35) e integração com o agente: desde 18/11 o alvo é o Fabric Data Agent ([25](25_plano_integracao_agente.md)); MCP próprio fora |
| [08_dicionario_de_dados.md](08_dicionario_de_dados.md) | Dicionário de dados (campos, fontes, chaves) |
| [08_dicionario_de_dados_discovery.md](08_dicionario_de_dados_discovery.md) | Schemas e colunas reais descobertos no Fabric |
| [09_conexao_e_consumo_fabric.md](09_conexao_e_consumo_fabric.md) | Execuções reais no Fabric (§0: números de cada rodada); topologia original com `lh_forecast` (§1–§3, histórico) |
| [10_estrutura_do_projeto.md](10_estrutura_do_projeto.md) | Estrutura, regras de negócio (RN), gateways, testes |
| [11_conexoes_fabric.md](11_conexoes_fabric.md) | Endpoints dos lakehouses |
| [12_plano_trabalho_esboco.md](12_plano_trabalho_esboco.md) | Histórico (desde 12/11): Etapas 1–4 originais, detalhes dos modelos (T10/T11) e status por data |
| [13_revisao_alinhamento_reuniao_2026-10-21.md](13_revisao_alinhamento_reuniao_2026-10-21.md) | Decisões, hipóteses por protótipo e descobertas por dados |
| [14_fase0_engenharia_reversa_e_base_de_codigo.md](14_fase0_engenharia_reversa_e_base_de_codigo.md) | Regras extraídas das planilhas, chaves entre fontes, base de código e como rodar |
| [15_matriz_cobertura.md](15_matriz_cobertura.md) | Matriz insumo × fonte da Etapa 1 (✅/⚠️/❌) com tabela real, granularidade e plano para cada lacuna (T04) |
| [16_decisao_modelos.md](16_decisao_modelos.md) | Modelo × critério, candidatos provisórios por problema, protocolo de avaliação e experimentos priorizados (T19) |
| [15_pauta_decisoes_time.md](15_pauta_decisoes_time.md) | Pauta para o time: 7 decisões pendentes, com opções, recomendação e quem decide (T23) |
| [35_preparacao_reuniao_entrega.md](35_preparacao_reuniao_entrega.md) | Preparação para a reunião de entrega (02/12): o que muda, decisões, pedidos e ordem da rodada nova (rascunho) |
| [36_roteiro_reuniao_caio.md](36_roteiro_reuniao_caio.md) | Roteiro curto da reunião com o Caio (02/12): 11 problemas da rodada de 01/12 por impacto, o que foi corrigido, o que falta e 5 decisões |
| [37_reuniao_churn_aderencia_2026-12-02.md](37_reuniao_churn_aderencia_2026-12-02.md) | **Reunião de 02/12 (próxima fase)**: churn progressivo por compartimento/equipamento, aderência hierárquica, janela de churn por segmento e sazonalidade, onboarding, alertas no CRM, ROI estimado; tarefas T139–T145; §11 churn progressivo na Gold e nos relatórios (T152); §12 sazonalidade por segmento no consumo real (T156) |
| [40_prompt_claude_chrome_pipeline.md](40_prompt_claude_chrome_pipeline.md) | **Pedido pronto para o Claude in Chrome (10/12, não aplicado)**: só a cópia dos 4 HTML para o SharePoint dentro da pipeline existente (o diário já é agendado no notebook), com a lista do que não fazer |
| [41_instalar_em_outro_pc.md](41_instalar_em_outro_pc.md) | **Levar o projeto para outro PC (10/12)**: pacote de transferência (git bundle + arquivos fora do git + memória do Claude), instalação com versões fixas e o que é recriado lá |
| [42_passo_a_passo_fabric_proxima_fase.md](42_passo_a_passo_fabric_proxima_fase.md) | **Passo a passo no Fabric da próxima fase (16/12 a 04/01)**: sessão única (frequência real corrigida → aderência com o de-para da T154 → recolar o backtest), conferência pela pasta do OneLake, virada de 01/01, mensagem final à Bianca, decisões e sugestões |
| [43_reuniao_validacao_2026-12-14.md](43_reuniao_validacao_2026-12-14.md) | **Reunião de validação (14/12) e follow-up (17/12)**: realizado de out/26 × planilha do Bahia, por que erramos (potencial × previsão, sazonalidade), unidades dentro do cliente, segmento pelo plano de análise, máquinas a reativar, KPIs de resultado (linha de base 01/12), conector do Teams; decisões pendentes |
| [39_comandos_e_mapa_da_documentacao.md](39_comandos_e_mapa_da_documentacao.md) | **Consulta rápida (08/12)**: fluxo para gerar e levar `dist/colar`/`dist/fabric` ao Fabric, todos os comandos de terminal por finalidade e mapa "preciso de… → vá para" |
| [38_calculadora_v9_bianca.md](38_calculadora_v9_bianca.md) | **Calculadora de amostras v9 (Bianca, mai/2026)**: o que mudou contra a v8 (intervalos 250 → 500 h; amostras/ano −19,5%), frequência e meses de uso por família (tabela `specs/frequencia_coleta_familias.csv`, T148, §3.1), medição da frequência real no S360 (T153, §4.1), de-para de família por palavra no modelo (T154, `specs/familia_de_para.csv`, §3.1), problemas de qualidade e 8 perguntas (T147–T150) |
| [17_plano_operacao_sem_licenca.md](17_plano_operacao_sem_licenca.md) | Fase 5c: sem licença própria no Fabric, o Caio cria os itens e o Rafael cola; extensão VS Code, cenários A/B/C, tarefas T37–T40, pedido ao Caio (05/11) |
| [19_leitura_dos_resultados_e_melhorias.md](19_leitura_dos_resultados_e_melhorias.md) | Leitura da 1ª execução no Fabric (11/11), plano de melhoria priorizado e como o relatório do notebook conta a história |
| [22_proximos_passos_rodada_2.md](22_proximos_passos_rodada_2.md) | 16/11: leitura dos resultados de 11/11 (export de 1.000 linhas, potencial vazio), uso dos 2 notebooks (Notebook_1 = pipeline, 2º = backtest), passos A–F da Rodada 2 e relatório em duas partes (laboratório × técnico, T57) |
| [23_resultados_rodada_2.md](23_resultados_rodada_2.md) | 17/11: resultados da Rodada 2 (diagnóstico, backtest segmento/cliente, pipeline com Theta/MM3), metas, problemas dos arquivos e Bloco J (T63–T68). Relatórios HTML técnico e executivo por `scripts/relatorio_rodada.py` |
| [24_validacao_medalhao.md](24_validacao_medalhao.md) | 17/11: como cada tabela de `data/resultados/` é validada (gates EXP, G4/G5, XT, DIAG, MED), camada do medalhão **proposta** para auditoria do Luis, resultado da Rodada 2 e perguntas; pacote `scripts/auditar_resultados.py` → `auditoria.html` (T69) |
| [31_notebooks_sem_semantico_e_pipelines.md](31_notebooks_sem_semantico_e_pipelines.md) | **Operação vigente (30/11, D40)**: sem semânticos; camada de medidas (`medidas.py`, `als_fc_medidas_consumo/_vendas/_diario`); verificação da Gold nos notebooks (V6 e D6); passo a passo de 01/12; pipelines `als_pl_mensal` (dia 1, 05:00) e `als_pl_diaria` (07:00), identidade das execuções, aceite, mensagem ao Caio |
| [32_finalizacao_das_entregas.md](32_finalizacao_das_entregas.md) | **Documento de finalização (preliminar, 30/11)** para quem recebe a entrega: relatórios, notebooks, pipelines, 19 tabelas, situação, qualidade e limitações, operação e termo de aceite de 03/12 |
| [33_auditoria_xai_churn.md](33_auditoria_xai_churn.md) | **Auditoria de explicabilidade do M4 churn (T123, 01/12)**: SHAP (fidelidade dos `fatores_churn`, importância, direção, estabilidade, segmento) e LIME (concordância local); achados no texto dos fatores e na calibração por segmento |
| [30_guia_centralizado_entrega.md](30_guia_centralizado_entrega.md) | **Guia único da entrega (26/11)**: o que está pronto, histórico da sessão, passo local, passo a passo no Fabric (backtest, mensal, diário, semânticos no navegador, aceite) e a pipeline diária automatizada com o que o Caio cria |
| [29_plano_vigente_entrega_03-12.md](29_plano_vigente_entrega_03-12.md) | **Plano vigente (26/11, D38)**: o que o código faz de fato, 3 notebooks (mensal único, diário, validação) com parâmetros e ordem, 17 tabelas `als_fc_*` em `ds_forecast`, criação dos semânticos DirectLake clique a clique e contingência Import, SharePoint (HTML baixa; alternativas e recomendação), agendamento e aviso de falha, cronograma 26/11–03/12, mensagem ao Caio, riscos e checklist de aceite; tarefas T93–T97 (feitas em 26/11; como rodar no §0.1) |
| [28_passo_a_passo_ate_03-12.md](28_passo_a_passo_ate_03-12.md) | (Substituído pelo 29 em 26/11) Checklist operacional até qui 03/12 (25/11): o que rodar no Fabric e em que ordem, tabelas e schema Gold, criação dos semânticos (Rafael × Caio), automação diária, calendário, riscos e decisões pendentes |
| [26_entrega_final_relatorios.md](26_entrega_final_relatorios.md) | **Plano vigente (24/11, D35)**: entrega final = 2 semânticos (`als_consumo`, `als_vendas`) e 4 relatórios HTML (técnico e executivo × KPI) atualizados diariamente e publicados no SharePoint; Data Agent fora; tarefas T84–T91; passo a passo e encontros com o Caio até qui 03/12/2026; aceite e riscos |
| [27_investigacao_paises.md](27_investigacao_paises.md) | Por que só aparece o Brasil (24/11): hipóteses, consultas, notebook `als_53` só de leitura e rascunho de mensagem ao Caio; T52 |
| [25_plano_integracao_agente.md](25_plano_integracao_agente.md) | Plano de 18/11 a 24/11 (substituído pelo 26; vale como referência técnica): entrega = modelos integrados ao Fabric Data Agent (D26–D29); Gold Delta `als_fc_*`, semântico DirectLake preparado para IA, pacote do agente, perguntas-ouro (G6), cenários sob demanda; catálogo M1–M6 (inclui churn e frascos); Rodadas 0, 3, 4 e 5; tarefas T71–T79 |
| [20_plano_checklist_caio_labs_e_sem_segmento.md](20_plano_checklist_caio_labs_e_sem_segmento.md) | Fase 5d (12/11): checklist do Caio item por item, laboratórios do Brasil e de fora (Chile, México, Tchéquia, Turquia, 4 do Brasil) como dimensão, investigação do `sem_segmento` (funil de causas, fontes, meta) e linguagem didática; tarefas T48–T57 |
| [21_guia_didatico_para_o_time.md](21_guia_didatico_para_o_time.md) | T57 (24/11): guia de uma página para quem não é de dados (o que o projeto entrega, como ler cada número com comparação, o que não mostra, perguntas frequentes sobre repetir o ano anterior, `sem_segmento`, "N/A" e laboratórios de fora) e a caixa "Como ler" de 5 linhas no topo do relatório |
| [18_passo_a_passo_rafael.md](18_passo_a_passo_rafael.md) | Roteiro executável: extensão, diagnóstico de acesso, colar, rodar, baixar, conferir, dashboard, semântico com o Caio |
| [../BACKLOG.md](../BACKLOG.md) | Backlog executável: 68 tarefas (T01–T68; J = ajustes após a Rodada 2; Bloco F = Fases 5b/5c por colagem; G = KPI 1 no Fabric; H = segmento e laboratórios; I = KPI 2 e operação) com prompt copiável, dependências e ordem automática; gerador de lotes paralelos (`scripts/backlog.py`) |
| [../PROGRESSO.md](../PROGRESSO.md) | Status do backlog por bloco e próximo lote; gerado por `scripts/run_backlog.py status` |
| [../CELULAR.md](../CELULAR.md) | Guia curto para rodar pelo celular: comandos prontos e prompt de fechamento de lote |
| [../AUTOMATIZACAO.md](../AUTOMATIZACAO.md) | Manual do backlog automatizado: como iniciar, acompanhar, parar e consertar; regras e barreira de escrita no Fabric |
| `documentacao-tecnica.md` | Documentação técnica de origem (Icaro Guerra) |
| `Revisando KPIs e métricas…md` | Transcrição da reunião de validação de 21/10/2026 |
| `Apresentacao_Executiva_…v2.md/.pptx`, `Plano_Executivo_…v2.pdf` | Versão anterior à reunião de 21/10 (escopo, EBIT, % Achieved e entrega desatualizados; ver 13) |

## Fatos rápidos

- **Objetivo:** previsibilidade comercial — consumo de amostras (KPI 1) e vendas/faturamento derivado (KPI 2).
- **Ecossistema:** Azure / Microsoft Fabric (lakehouse OneLake, capacidade F8).
- **Entregável (desde 24/11, D35):** 2 modelos semânticos (`als_consumo` para KPI 1, `als_vendas` para KPI 2) sobre a Gold `als_fc_*` e 4 relatórios HTML gerados a partir deles (técnico e executivo para cada KPI), atualizados diariamente e publicados no SharePoint; previsão regravada mensalmente. Data Agent fora do escopo. Prazo: qui 03/12/2026 ([26](26_entrega_final_relatorios.md)).
- **Como roda (desde 05/11; tabelas desde 18/11):** só o workspace de produção, leitura por SELECT, escrita em `Files/als_oilmodel/` e em tabelas `als_fc_*` no lakehouse autorizado (D27, detalhes na T71), sem API. O Caio cria os notebooks; o código é colado a partir de `scripts/fabric_colar.py`. O trabalho é planejado em **rodadas** ([06](06_plano_execucao.md) §3, D24).
- **Ponto de partida:** 3 planilhas (Calculadora, Customer Status, Forecast) + dicionário de dados; medallion bronze/silver já existente no `LakehouseOel`.
- **Sucesso:** WAPE/MAPE por mês/segmento/cliente via snapshot mensal + reconstrução retroativa; gates G0–G5 em pytest; uma virada de mês operada pelo roteiro (T61).
- **Esforço restante (26/11):** 6 dias úteis até 03/12, com 3 encontros com o Caio (26/11, 01/12, 02/12); cronograma no [29](29_plano_vigente_entrega_03-12.md) §F. Operação com 3 notebooks (mensal, diário, validação) e Gold no schema `ds_forecast` (D38).
