# Plano de Trabalho (esboço): dados → requisitos → modelos → notebooks

> **Histórico desde 12/11/2026 (D24); desde 18/11 o plano vigente é o [25](25_plano_integracao_agente.md) (D26).** O plano de 12/11 era o [06](06_plano_execucao.md) §1–§9, organizado em rodadas no Fabric. Este documento continua valendo como registro das Etapas 1–4 (cobertura, requisitos, revisão de modelos com detalhes da T10/T11 e notebooks de teste) e do status por data. As partes de MLflow, Great Expectations e notebooks `00_`–`40_` como caminho de produção foram substituídas (D25): os notebooks que rodam no Fabric são os `als_*` de `notebooks/50_dev`.
>
> Esboço original: Sequência: **1 Cobertura de dados → 2 Requisitos → 3 Revisão técnica de modelos → 4 Notebooks de teste**. As etapas 1 e 2 rodam em paralelo; a 3 usa o que elas descobrirem; a 4 só começa com a 1 liberada. Complementa [10](10_estrutura_do_projeto.md) e [06](06_plano_execucao.md).

## Estado atual

- O probe foi refeito com sucesso: o `LakehouseOel` expõe `bronze_`/`silver_` de protheus, s360 e zoho, mais `s360._public` ([08 discovery](08_dicionario_de_dados_discovery.md), `fabric_probe_results.json`).
- O medallion já existe. Novas camadas só se o escopo exigir no futuro.
- Lakehouses conhecidos ([11](11_conexoes_fabric.md)): `LakehouseOel`, `Ontology_OeL_lh_…`, `s360`. Protheus e Zoho estão no `LakehouseOel`.
- Ponto de partida adicional: [Dicionario_de_Dados_Projeto_Ciencia_de_Dados.xlsx](Dicionario_de_Dados_Projeto_Ciencia_de_Dados.xlsx).
- Decisões, hipóteses e descobertas: ver [13](13_revisao_alinhamento_reuniao_2026-10-21.md).
- Status em 27/10/2026: Fase 0 com base de código pronta ([14](14_fase0_engenharia_reversa_e_base_de_codigo.md)). Chaves entre fontes medidas (T03, [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2); origem do potencial e regra de equipamento ativo propostas (T05, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3). Na etapa 4, já existem `00_validacao/01_perfil_qualidade` (cobertura e perfil; aguarda porta 1433), `00_validacao/02_engenharia_reversa_planilhas` e `40_backtest/01_backtest_baselines`; os baselines de KPI 1 e 2 estão em `src/models/baselines.py`. Backlog por fase em [06](06_plano_execucao.md).
- Status em 27/10/2026 (lote paralelo 5): **T18 done** (cross-check Zoho com 4 variantes + código de reconciliação, execução em dados reais pendente); **T19 done** (documento de decisão de modelos: [16](16_decisao_modelos.md), tabela modelo × critério por problema, protocolo de avaliação); **T20 done** (protótipo HTML estático com dados sintéticos, alertas e filtros por segmento/mês; SQL da saída não executado); **T22 done** (FinOps: custo × acurácia por modelo, proxy local, tabela de cenários de agendamento). **T21 done** (comparativo das três opções de entrega em [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §2, H3: recomendação (b) modelo semântico; integrado com conflito em 07 e 13, resolvido mantendo T20 e T21). Backlog T01–T25 concluído; pendências em aberto: reexecutar o cross-check da T18 em dados reais, medir CU de consulta da entrega e a escolha do cliente em H3.
- Status em 28/10/2026: **Fase 5b aberta** (Bloco F do [BACKLOG](../BACKLOG.md), T26–T36, [06](06_plano_execucao.md)). Entrega escolhida: (a) dashboard HTML + SQL e (b) modelo semântico. O Caio respondeu que o desenvolvimento é por notebook, em lakehouses existentes, com tabelas só temporárias ou pré-consultas ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D13). Pendências reais que a fase endereça: dashboard com dados sintéticos, sem saídas de forecast/potencial em `data/` (T15/T16 sem tabela de resultados), nada publicado no Fabric (o workspace tem 10 notebooks e nenhum `als_*`), CU e latência de consulta não medidos, teste `test_g3_oraculo_bate_baselines_e_tem_cobertura` falhando (pré-existente).
- Status em 05/11/2026: **Fase 5c aberta** — o Rafael não terá licença nem ambiente no Fabric; o Caio cria notebooks e modelo semântico e o Rafael cola o código ([17](17_plano_operacao_sem_licenca.md), [18](18_passo_a_passo_rafael.md); D15–D18 em [13](13_revisao_alinhamento_reuniao_2026-10-21.md)). **T37 done** (pacote de colagem, diagnóstico, conferência local; 318 testes passam). Próximas, em ordem: T38 (acesso/extensão), T39 (pedido ao Caio), T40 (executar por colagem), T33, T35 (pelo Caio), T36. T31 por API substituída. 10/11: sem download do OneLake, a Etapa 3 do notebook mostra o relatório na tela para copiar (D19). **11/11: T40 done** — `als_kpi_completo` rodou inteiro no Fabric (G4 104/104; p50 confere com o local); próximas: T33 (tempo/CU), T35 (semântico com o Caio), T36; potencial ainda vazio na versão dev. **11/11 (tarde): T36 done** (fechamento em [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §6, pendentes T33/T35); potencial da T16 ligado à dev e relatório com storytelling (D20); pacote agora com 14 células; leitura e melhorias em [19](19_leitura_dos_resultados_e_melhorias.md).
- Status em 03/11/2026: **Lote Bloco F concluído** — T27 (guard liberando temp views), T28 (contrato `v_als_*` e arquivos `saida/`), T29 (forecast Real/Potencial, %Achieved, alertas com validação de contrato), T30 (notebooks parametrizados com lakehouse, `fabric_deploy.py` e `fabric_run.py` generalizados), T32 (dashboard com dados reais, SQL pré-consultas) e T34 (modelo semântico TMDL em Import) concluídas. T31 (publicação e execução no Fabric) está `blocked` no [BACKLOG](../BACKLOG.md): o único workspace acessível é o de produção e publicar exige confirmação explícita do usuário. T26 (pergunta ao Caio sobre `als_dev_*`) também `blocked`. Próximas: T33 (validar pré-consultas e medir CU/latência), T35 (publicar semântico e medir), T36 (fechamento Fase 5b).

- Status em 12/11/2026: **Fase 5d aberta** (Bloco H, T48–T57, [20](20_plano_checklist_caio_labs_e_sem_segmento.md)): checklist do Caio (2 notebooks ✅; 2 modelos semânticos, ordem de compra e tabelas no lakehouse a confirmar), laboratórios do Brasil e de fora no modelo (D21) e investigação do `sem_segmento` (17,1% das amostras; D22). Nenhuma tarefa executada ainda; T48, T55 e T57 podem começar sem Fabric.
- Status em 12/11/2026 (tarde): **plano reformulado** ([06](06_plano_execucao.md) §1–§9, D24/D25). O trabalho passa a ser organizado em rodadas no Fabric. Próxima: rodada 2 (T41 backtest → T47 pipeline → diagnóstico de segmento e laboratório). Bloco I aberto (T58–T62: KPI 2 no Fabric, rotina mensal, colagem reduzida). T38 e T39 marcadas como concluídas (a T40 rodou; os 2 notebooks existem). Este documento passa a ser histórico.
- Status em 24/11/2026: lote local concluído (doc histórico; plano vigente no [25](25_plano_integracao_agente.md)). Feitas: laboratório na leitura, T48, T57, T58, T67, T68, T70, T72, T73, T74, T75, T76, T78, T79, T81, T82. Abertas e dependentes de Fabric/Caio: T41, T49, T52–T54, T59–T61, T64 (resultado real), T77/T80, T83, T33, T35.
- Status em 24/11/2026 (noite): **entrega final definida (D35)**: 2 semânticos (`als_consumo`, `als_vendas`) e 4 relatórios HTML (técnico e executivo × KPI), atualizados diariamente, até qui 03/12/2026. Plano vigente no [26](26_entrega_final_relatorios.md); Bloco M (T84–T91) aberto; Data Agent fora; T54, T64, T77 e T80 congeladas.
- Status em 25/11/2026: **T84 done** (dois semânticos, `als_consumo` e `als_vendas`, Import e DirectLake, testes por modelo) e **T85 done** (contratos e gravação das tabelas de vendas). Próximas: T86 (leitor), T87–T89 (relatórios), T60 (previsão de vendas), T90 (diário), T83, T91; plano no [26](26_entrega_final_relatorios.md).
- Status em 25/11/2026 (tarde): **T52 done** (H6: os países chegam ao fim do pipeline, só não são identificados; país pelo `operacao_id`, [27](27_investigacao_paises.md) §5). **T53 completa entra na entrega de 03/12.** Segmento por país em investigação (consultas 9–11 do 27 §3.1b).
- Status em 30/11/2026: **semânticos fora da entrega (D40, [31](31_notebooks_sem_semantico_e_pipelines.md))**: nem o Rafael nem o Caio podem editar os modelos; as medidas passam para os notebooks (`medidas.py`, tabelas `als_fc_medidas_*`) com verificação da Gold no fim do mensal e do diário. T98–T102 done; T103 (pipelines e rodada oficial) em 01/12 com o Rafael. 01/12: rodada oficial conferida (13 §3); T104 done (D41: diário com atraso de lançamento); T105 done (D42: "Como acertamos" e `forecast_vendas` da rodada). Revisão dos 5 HTML de 01/12: lote T106–T117 aberto (qualidade final dos relatórios; vendas com viés medido no escopo, decisão do usuário).
- Status em 02/12/2026: auditoria da rodada de 01/12 19:49 (13 §3) virou o Bloco N do BACKLOG (T126–T134); lote 1 em execução: T126, T128, T129, T130, T131; depois T127 e T133, por último T132; T134 é humano (referências externas e recolagem).
- Status em 02/12/2026 (fechamento do lote): **T33, T51, T61, T103, T126, T127, T128, T129, T130, T131, T135, T137 done no BACKLOG**. Ressalvas: T33 só na linha de base local (medição no Fabric aberta); T103 registrada, mas os passos 3.3–3.6 do [31](31_notebooks_sem_semantico_e_pipelines.md) são humanos e não foram feitos; T129 parcial. Faltam T132, T133, T134, T136 e o Bloco da reunião de 02/12 ([37](37_reuniao_churn_aderencia_2026-12-02.md), T139–T145).
- Status em 02/12/2026 (17:44): **T146 done**: a célula do manifesto (T131) falhou no Fabric porque o pacote de colagem não embutia `src/serving/manifesto.py`; corrigido no `fabric_bundle` (fecho inclui os imports das células) e recolar o `als_kpi_mensal`.
- Status em 02/12/2026 (fechamento do lote T132, T139): **T132 e T139 done no BACKLOG**. T132: faixas p10–p90 até h12 nos três níveis; cobertura medida 80,0–80,4% no cliente e 79,6–81,2% no segmento (h1–h12), total 77,8% com fator por horizonte ([05](05_criterios_sucesso.md)). T139: só o proxy de aderência (51,6% geral; [37](37_reuniao_churn_aderencia_2026-12-02.md) §5); família, compartimento e previsão dependem do Fabric (T143). Faltam T133, T134 (humano), T136 e T140–T145.
- Status em 08/12/2026 (fechamento do lote): **T41, T55, T59, T133, T134, T136, T138, T142, T145, T146, T147 done no BACKLOG** (T140 já fechada em 05/12). T41 e T59: rodadas de 01/12 conferidas ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3). T55 resolvida com o Caio e T134 dispensada (D47). T136: 4 relatórios em português claro. T138 e T142: código pronto, **medição no Fabric pendente** (cobertura de laboratório; conflitos Zoho × S360 no `als_58`). T145: HTML sem primeiro envio. T147: Calculadora v9 lida por versão. Faltam T141, T143, T144, T148–T150.
- Status em 08/12/2026 (fechamento do lote T148): **T148 done no BACKLOG**. Tabela `specs/frequencia_coleta_familias.csv` (345 compartimentos, 22 famílias; [38](38_calculadora_v9_bianca.md) §3.1). Ressalva: o de-para com `familia_equipamento_id` não casou (S360 em `data/` não tem a tabela de família). Falta T141 (regras de churn), T149 e T150.
- Status em 08/12/2026 (fechamento do lote T46, T49, T91, T141, T149): **T141 e T149 concluídas** (churn por segmento e sazonalidade; efeito da v9 no Potencial medido, Potencial mantido). **T46, T49 e T91 estão done no BACKLOG, mas o trabalho entregue é parcial**: T46 só tem a tabela de quantil (comparação com família bloqueada sem saída do Fabric); T49 tem o código do `als_53`, sem execução no Fabric; T91 tem o script dos 4 HTML, sem prova da execução agendada sozinha (§7 do [26](26_entrega_final_relatorios.md) sem marca). Ver [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3 (fechamento do lote).
- Status em 08/12/2026 (T150 refeita): as 8 perguntas da Calculadora v9 foram feitas antes aos documentos e aos dados ([38](38_calculadora_v9_bianca.md) §4; [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3). Respondidas: ticket e conversão (R$ 97,50 contra R$ 81,5 a R$ 127 medidos), Florestal 12 → 9 meses, autoria da planilha e causa de 315 × 495. Corrigido: só o motor mudou de 250 h para 500 h em Construção/Mineração; a Escavadeira é 78,5% da queda (sem ela, −27,0%). T150 passa a ser uma mensagem curta (depende da T155); novas T153 (frequência real no S360), T154 (de-para de família), T155 (diff por compartimento) e T156 (sazonalidade por segmento).
- Status em 05/12/2026: **T140 done** (planilha da Bianca recebida: Calculadora v9, maio/2026; [38](38_calculadora_v9_bianca.md)). Novas tarefas T147–T150 (Bloco O do BACKLOG): leitura e specs da v9, tabela de frequência por família, medição do efeito no Potencial (−19,5% nas amostras/ano) e perguntas à Bianca. Decisões D47–D52 no [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §1.
- Status em 01/12/2026 (noite): lote T106–T122 done e mesclado (T117; D43 mês maduro ≥ 90%, D44 vendas medido no escopo + aviso, D45 teto no fechamento estimado, D46 filtros sem salto e faixa honesta; 13 §3 "Fechamento do lote T106–T122"). T123 done (auditoria SHAP/LIME do M4, [33](33_auditoria_xai_churn.md)); T124 e T125 done (fatores de churn honestos; sazonalidade e "recorrente" nos dois KPIs). Próximo: pacote de colagem regerado, Rafael recola mensal e diário e roda de novo; conferir com `conferir_saida.py` (inclusive `--html`).
- Status em 01/12/2026: substituição do notebook inteiro pela extensão validada (`scripts/fabric_mesclar.py`, [18](18_passo_a_passo_rafael.md)); uma colagem por notebook.
- Status em 09/12/2026 (fechamento do lote T62, T143, T155, T157): **done no BACKLOG**. T143: piloto de aderência hierárquica pronto no proxy local (geral 51,6%, piloto 48,8%; contrato `als_fc_aderencia_hierarquica`, notebook `als_60_aderencia_hierarquica`, [37](37_reuniao_churn_aderencia_2026-12-02.md) §9); falta rodar com o cadastro real no Fabric. T155: diff v8 × v9 por compartimento e efeito sem a Escavadeira (−27,0%) travado em teste ([38](38_calculadora_v9_bianca.md) §1). T157: relatórios com 4 nomes fixos e 4 cópias carimbadas ([29](29_plano_vigente_entrega_03-12.md) §D.4). T62: só o lado local; falta o passo 0 e a validação no Fabric. T150 (09/12): rascunho da mensagem à Bianca e ao Caio pronto em [38](38_calculadora_v9_bianca.md) §4 (2 perguntas, 1 pedido de 4 células, 1 confirmação); o envio é do usuário.
- Status em 09/12/2026 (fechamento do lote T50, T144, T150): **done no BACKLOG**. T50: `segmento_final` + `segmento_origem` no código; `sem_segmento` 17,1% → 6,8% (local), grupo e frota desligados até o aval ([16](16_decisao_modelos.md) §6). T144: alertas por exceção (queda, compartimento, recuperação; teto 70) prontos em código, sem gravar tabela nem enviar ao CRM ([37](37_reuniao_churn_aderencia_2026-12-02.md) §10). T150: rascunho da mensagem à Bianca e ao Caio em [38](38_calculadora_v9_bianca.md) §4, não enviado.
- Status em 09/12/2026 (fechamento do lote T153): **T153 done no BACKLOG**. `als_60_frequencia_real` (módulo `src/pipeline/frequencia_real.py`, 11 testes, pacote `als_kpi_frequencia_real`) mede horas de troca por tipo de compartimento e família no S360, só leitura, sem tabela ([38](38_calculadora_v9_bianca.md) §4.1). Falta o Rafael rodar no Fabric e trazer `saida/frequencia_real/`; os números reais entram no [04](04_notas_dados.md). Libera a T154.
- Status em 09/12/2026 (fechamento do lote T154): **T154 done no BACKLOG, entrega parcial**. `REGRAS_FAMILIA`, `casar_modelo()` e `propor_de_para()` em `src/features/calculadora.py`, `scripts/gerar_familia_de_para.py` e `specs/familia_de_para.csv` (22 famílias, confiança `aguarda_saida_t153`); nenhum id foi inventado e as 345 linhas seguem `sem_de_para`. Falta a saída da T153 (`modelos_familia.csv`) em `data/` ([38](38_calculadora_v9_bianca.md) §3.1). Libera a T152 só depois dessa rodada.
- Status em 09/12/2026 (fechamento do lote T152, T156): **done no BACKLOG**. T152: churn progressivo (compartimento → equipamento → cliente) com janela da família ou 6 meses; tabelas `als_fc_churn_progressivo` e `als_fc_aderencia_hierarquica` gravadas pelo `als_60`, medidas "Perda progressiva" e seção nos dois relatórios de consumo (proxy local: 170 mil equipamentos parados × 14 mil com corte de compartimento; [37](37_reuniao_churn_aderencia_2026-12-02.md) §11); falta rodar no Fabric. T156: só Cana é fortemente sazonal; Calculadora e consumo real discordam em Grãos ([37](37_reuniao_churn_aderencia_2026-12-02.md) §12); insumo da T141, sem mudar relatório nem Gold.
- Status em 09/12/2026 (fechamento do lote T151): **T151 done no BACKLOG**. Os dois relatórios de consumo mostram, por segmento, clientes perdidos, em risco alto, amostras por ano perdidas e % do segmento (mesma conta nos dois, `src/serving/churn_segmento.py`; [26](26_entrega_final_relatorios.md) §3). Sem primeiro envio e pausa sazonal ficam fora; essas classes só aparecem quando a rodada as gravar. Falta T152 (por equipamento/família/compartimento).
- Status em 09/12/2026: T62 implementada localmente (`fabric_colar.py --arquivo`, zip de `src/` em `Files/als_oilmodel/codigo/`, [18](18_passo_a_passo_rafael.md) Passo 3b); falta validar no Fabric.
- Status em 01/12/2026: T62 (código como zip em `Files/` e notebook de 3 células colado uma vez) redesenhada e adiada para depois de 03/12 (BACKLOG, [17](17_plano_operacao_sem_licenca.md) §8).
- Status em 30/11/2026 (D41b): os dois executivos filtram por país e laboratório; pacote de colagem regerado (mensal e diário precisam ser recolados se a colagem já foi feita).
- Status em 26/11/2026: **plano vigente passa ao [29](29_plano_vigente_entrega_03-12.md) (D38)**: 3 notebooks (mensal único = consumo + vendas, diário, validação), Gold no schema `ds_forecast`; tarefas novas T93–T97 **done no mesmo dia** (D39: schema no `LakehouseOel`, Plotly embutido, o Rafael roda; 557 testes); a cadeia final (Gold, KPI 2, diário, semânticos, SharePoint) ainda não rodou no Fabric.
- Status em 25/11/2026 (noite): **T53, T60, T86–T90 done** (local, 548 testes verdes). Os notebooks finais (`als_kpi_completo`, `als_kpi_vendas`, `als_kpi_diario`) estão no pacote e geram os 4 HTML; falta rodar no Fabric (T59, T61, T83, T91).
- Status em 24/11/2026 (T92, D37): relatórios de consumo no estilo da referência `relatorio_entrada_producao.html`: técnico (`relatorio_tecnico.html`) e executivo com filtros (`relatorio_executivo.html`), gerados pelo `als_kpi_completo` e pelo `als_kpi_diario`; `relatorio_forecast.py` substituído.
- Status em 17/11/2026: Rodada 2 executada (T47 done, T41 parcial sem equipamento); resultados e Bloco J (T63–T68) em [23](23_resultados_rodada_2.md).
- Status em 16/12/2026: **D61** ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §1): a Calculadora v9 é a referência de frequência de coleta para churn e aderência (confirmação do Caio na T150 resolvida pelo usuário); o Potencial não muda. Em 15/12 rodaram no Fabric `als_kpi_frequencia_real` (T153, 10 CSV) e `als_60_aderencia_hierarquica` (T152, grava `als_fc_aderencia_hierarquica` e `als_fc_churn_progressivo`, corte 01/12; aderência real 10,4%); falta o de-para T154 com a saída da T153, recolar o `als_kpi_backtest` antes de 01/01 e rodar mensal → diário.
- Status em 16/12/2026 (T154 fechada, D63): com a 1ª rodada da T153, o de-para casou **21 das 22 famílias** da Calculadora (17 alta, 3 média, 1 baixa; Motoniveladora com 6WD sem correspondência) pelo código comercial do modelo, conferido pelos tipos de compartimento. 36 `familia_equipamento_id` passam a ter janela no churn progressivo (66.912 equipamentos ativos; trator 4576 e forwarder 1867 com 12 meses, caminhões com 8, colheitadeira e skidder com 9; colhedora de cana fica em 6 = base). Pacote `als_60_aderencia_hierarquica` regerado com as janelas no parâmetro; falta rodar no Fabric (D60) e mandar a lista de validação à Bianca ([38](38_calculadora_v9_bianca.md) §3.1).
- Status em 17/12/2026 (reunião de validação de 14/12 e follow-up de 17/12, bloco P: T158–T164): T158–T163 **done** e rodadas no Fabric por célula temporária, já apagada; Gold `als_fc_unidades`, `als_fc_maquinas_reativar`, `als_fc_plano_segmento` e `als_fc_kpis_resultado` com o corte 01/12 (linha de base dos KPIs). T164 **blocked**: o conector do Teams não envia sem consentimento do administrador. Relatórios não alterados; recolagem, índice sazonal seletivo e regra de máquinas a reativar dependem de decisão ([43](43_reuniao_validacao_2026-12-14.md) §9). T165 **done** (17/12): recolagem do mensal e do diário com unidade, máquinas a reativar e KPIs; sazonalidade seletiva a partir de 01/01; regra de reativar em produção (D68).

---

## Etapa 1 — As tabelas disponíveis cobrem os dados que os KPIs precisam?

**Pergunta:** para cada KPI, cada insumo existe, com granularidade, histórico e qualidade suficientes?

**Método:** matriz *insumo × fonte* (checklist de cobertura), preenchida com o resultado do probe.

| Insumo necessário | KPI | Fonte esperada | Verificar |
|---|---|---|---|
| Amostras (data, cliente, equipamento, compartimento, status) | 1 e 2 | S360 | Chaves, histórico desde 2022, duplicatas |
| ID do equipamento | 1 | S360 | Campo exato a descobrir pelos dados (candidato `equipamento_id`) |
| Horímetro (uma leitura por coleta: `horas_oleo`, `horimetro_equipado`) | 1 | S360 (`amostra`) | Monotonicidade por equipamento, lacunas, outliers |
| Compartimento e intervalo de coleta (250/500/1000h) | 1 | S360 + regra | Está na base ou só na planilha? |
| Cliente / raiz CNPJ ↔ ERP ID | 1 e 2 | S360 ↔ Protheus | Taxa de casamento do join |
| Faturamento (valor, data, item) | 2 | Protheus | Granularidade, vínculo com amostra |
| Pedidos pendentes | 2 | Protheus | Existe? Frescor |
| Oportunidades abertas | 2 | Zoho CRM | Estágio, valor, cliente |
| Segmento do cliente (Cana, MT, Indústria, Locomotiva) | 1 e 2 | S360/Zoho | Preenchimento |
| Annual Sample Potential | 1 (visão Potencial) | **Sem fonte nos dados** (RN-07, T05): valor colado no Customer Status; proposta frota ativa × taxa da família | Planilhas, artefatos e dados; fórmula original com o Bahia |
| Ticket médio e conversão atuais | 2 | **Defasado** (RN-11) | Recalcular a partir do faturamento |
| Calendário / sazonalidade | 1 e 2 | Derivado | Meses parados por segmento |

**Saídas:**
- `specs/01_origens_dados.md`: tabela, colunas, chave, volume, período, frescor.
- Matriz de cobertura com status por linha: ✅ existe / ⚠️ parcial / ❌ falta / ❓ não verificado.
- Lista de lacunas com dono e plano (pedir ao time de dados, derivar, ou aceitar a limitação).
- Perfil de qualidade por tabela-chave: nulos, duplicatas, datas fora do intervalo, cobertura de join. Isso vira o rascunho de G0/G1.

**Critério de saída:** todo insumo da matriz está ✅ ou ⚠️ com decisão registrada. Nenhum ❓.

**A enriquecer:** volume mínimo de histórico por segmento; tratamento de clientes novos sem histórico; fontes externas (clima, safra) como candidatas.

---

## Etapa 2 — Levantar e validar requisitos

**Levantar** (partir de [03](03_requisitos.md), [05](05_criterios_sucesso.md), Calculadora, Customer Status, Forecast 27):

- Funcionais: granularidade (Cliente → Equipamento → Compartimento), períodos (semana/mês), visões Real e Potencial, alertas (queda >20%, compartimento churn), composição da receita (Recorrente, Não Recorrente Ativa, Churn, Mercado; Novos e Reativados fora do escopo por ora), cross-check mensal.
- Não funcionais: frequência de refresh (semanal/mensal), orçamento de CU na F8, latência de consulta, auditabilidade (snapshots), explicabilidade.
- Métricas de sucesso: meta de acurácia por KPI (MAPE/MAE), baseline a superar, cobertura do intervalo de confiança.

**Validar** (regras RN-01…RN-17 de [10](10_estrutura_do_projeto.md); primeiro por descoberta nas planilhas, artefatos e dados, depois com o negócio apenas o que os dados não resolverem):

| Item a validar | Com quem | Como |
|---|---|---|
| RN-03/04 (recorrente, churn) | Bahia / Keli | Aplicar a regra a clientes conhecidos e pedir confirmação do enquadramento |
| RN-05/06 (alertas) | Negócio | Definir a base de comparação da queda de 20% |
| RN-07 (potencial) | Negócio + dados | Confirmar com o Bahia a fórmula do Annual Sample Potential; dados não a reproduzem (T05, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3 R1) |
| RN-11 (ticket, conversão) | Financeiro | Recalcular com faturamento atual |
| RN-01/02 (intervalos e consumo) | Operação | Reproduzir a Calculadora v8 em amostra conhecida |

**Saídas:** `specs/02_kpis_objetivos.md`, `specs/03_regras_negocio.md` (cada regra com dono, status e exemplo numérico), `specs/04_plano_testes.md`, registro de decisões e pendências.

**Critério de saída:** regras críticas (RN-02, 03, 04, 07) aprovadas por escrito pelo negócio. As demais podem ficar como hipótese documentada.

**A enriquecer:** tratamento de equipamentos sem horímetro; quem aprova mudanças de regra.

---

## Etapa 3 — Revisão técnica para escolha de modelos preditivos

**Natureza dos problemas:**

| Problema | Alvo | Característica | Risco principal |
|---|---|---|---|
| KPI 1 real | Amostras por equipamento/compartimento/mês | Determinístico em boa parte (horas ÷ intervalo), com ruído de operação | Horímetro ausente ou com lacunas |
| KPI 1 potencial | Amostras de clientes similares | Benchmark por segmento | Definição de "similar" |
| KPI 2 | Receita por tipo de cliente | Série esparsa, com churn e reativação | Poucos eventos por cliente |
| Alertas | Queda >20%, compartimento churn | Regra/classificação | Falso positivo |

**Candidatos por família (a comparar, não decididos):**

1. **Baselines (obrigatórios):** ingênuo sazonal; regra da Calculadora/Forecast 27; média móvel por segmento. Todo modelo precisa bater esses (gate G3).
2. **Estatísticos de série temporal:** ETS/Theta e SARIMA (statsmodels, statsforecast). Bons em séries longas e sazonais; baratos em CU.
3. **Séries esparsas/intermitentes:** Croston, SBA, TSB. Prováveis para compartimento e equipamento com poucas coletas.
4. **Hierárquicos:** reconciliação Cliente → Equipamento → Compartimento (MinT/bottom-up), para que os níveis somem de forma coerente.
   - *T13 (offline, implementado):* `src/models/hierarquia.py` com bottom-up, top-down por proporções históricas (janela opcional; cliente sem volume divide igualmente) e agregação por tipo de equipamento, setor e segmento; `tests/test_hierarquia.py` prova que os níveis somam e que segmento = soma dos clientes (`python -m pytest`: 35 passed). MinT fica como extensão documentada na docstring do módulo, não implementada (exige previsões em todos os níveis, de T10/T11, e covariância dos erros).
5. **ML tabular global:** LightGBM/XGBoost com features de lag, sazonalidade e segmento; regressão quantílica para p10/p50/p90. Costuma ser o melhor custo-benefício para muitas séries curtas.
   - *T11 (offline, implementado):* `src/models/ml_global.py` → `ml_global(treino, h, p=ParametrosML())`, mesma interface dos baselines; devolve `yhat` = p50, `yhat_lo` = p10, `yhat_hi` = p90. Um `LGBMRegressor(objective="quantile")` por quantil, treinado em todas as séries juntas, estratégia direta empilhada (linha = mês t × horizonte k, features de T07 do mês t, alvo y(t+k−1), só alvos ≤ origem; previsão com as features de origem+1). Features: `lag_1/2/3/12`, `mm_3/12`, `tendencia_6`, seno/cosseno do mês alvo, `horizonte` e `segmento` (categórica); `status` (RN-03/RN-04) desligado por padrão (`ParametrosML.series`). Lags, médias e alvo divididos por uma escala da linha (mm_12 → mm_3 → lag_1) para o modelo ser global entre clientes de tamanhos diferentes. Quantis ordenados por linha (sem cruzamento) e cortados em 0. Extra opcional `ml` no `pyproject.toml` (`lightgbm>=4.0`; testado com 4.7.0).
   - *Hiperparâmetros iniciais (sem tuning):* `n_estimators=300`, `learning_rate=0.05`, `num_leaves=15`, `min_child_samples=20`, `subsample=0.8` (`subsample_freq=1`), `colsample_bytree=0.8`, `reg_lambda=1.0`, `random_state=42`, `n_jobs=1`. Tuning só em origens de validação, nunca nas de teste (protocolo abaixo).
   - *Resultado em dados sintéticos* (séries sazonais de 48 meses, metade Poisson e metade com ruído de 15%; origens 2024-12, 2025-03 e 2025-06; h=3): 30 séries → WAPE 0,117 (ingênuo sazonal 0,134; média móvel 3 0,263), cobertura p10–p90 0,72; 300 séries → WAPE 0,114 (0,138; 0,275), cobertura 0,77 (nominal 0,80: leve subcobertura, a recalibrar com dados reais, ex.: conformal).
   - *Custo (proxy tempo × 1 núcleo, notebook local, `n_jobs=1`):* um ajuste (3 quantis) com 30 séries / 3,6 mil linhas ≈ 2,8 s; com 300 séries / 36 mil linhas ≈ 14 s, dos quais ≈ 6 s são as features de T07 (`tendencia` via `rolling.apply`). Backtest de 3 origens × 300 séries ≈ 46 s. Custo em CU na F8 fica para T22.
   - *Testes:* `tests/test_ml_global.py` (ordem dos quantis, cobertura entre 0,6 e 0,95 e WAPE abaixo da média móvel, treino só até a origem, e alterar valores após a origem não muda a previsão); `python -m pytest`: 104 passed.
   - *Achado para T15:* `resumir` do harness calcula `cobertura` = 0 para modelos sem intervalo quando são resumidos junto com um modelo que tem `yhat_lo/yhat_hi` (NaN vira "fora"); ler a cobertura só dos modelos com intervalo.
6. **Probabilístico/híbrido:** modelo de vida útil (horas até a próxima coleta) combinado com previsão de uso do horímetro; e modelo de sobrevivência para churn/reativação.
7. **Classificação e detecção de mudança de regime (proposta do Rafael, 21/10):** classificar clientes antes de prever (árvores/floresta) e detectar mudança de ponto em séries de receita (changepoint, ex.: PELT). Modelo de sobrevivência/vida útil para frota inativa por segmento.
8. **Deep learning (N-BEATS, TFT, foundation models como Chronos/TimesFM):** só como experimento, se os candidatos acima não baterem as metas. Maior custo e menor explicabilidade.

**Critérios de comparação:** acurácia no backtest (MAPE/MAE/WAPE por nível e segmento), calibração do intervalo, desempenho em série curta e esparsa, explicabilidade para o negócio, custo em CU (F8), facilidade de operar em MLflow/Fabric, robustez a dado faltante.

**Saídas:** documento de decisão com tabela *modelo × critério*, uma recomendação por problema (KPI 1 real, potencial, KPI 2, alertas) e lista de experimentos priorizados.

**Critério de saída:** 2–3 candidatos por problema escolhidos, mais os baselines, com protocolo de avaliação fechado (ver abaixo).

**A enriquecer:** biblioteca por candidato; custo estimado por execução; quantidade mínima de histórico para cada família.

**Implementação dos estatísticos (T10):** `src/models/estatisticos.py` (`ets`, `theta`, `croston`, `sba`, `tsb`, dict `MODELOS`), mesma assinatura dos baselines (`f(treino, h) -> [id, periodo, yhat]`) e usados direto em `rolling_origin`. Testes: `tests/test_estatisticos.py` (séries sintéticas sazonal, intermitente e curta; `python -m pytest`: 35 passed).

| Modelo | Biblioteca | Histórico mínimo (`min_obs`) | Observações |
|---|---|---|---|
| ETS | statsmodels `ExponentialSmoothing` (aditivo, tendência amortecida; sazonal m=12 só com ≥ 24 meses) | 8 | |
| Theta | statsmodels `ThetaModel` (dessazonaliza com ≥ 24 meses) | 8 | |
| Croston, SBA, TSB | numpy puro (α=0,1; β=0,1 no TSB) | 3 | sem dependência extra |

- **Dependências:** extra opcional `stats` no `pyproject.toml` (`statsmodels>=0.14`, `scipy`); `pip install -e .[stats]`. Testado com statsmodels 0.14.6. `statsforecast` não foi adotado (puxa numba; statsmodels basta e já roda no Fabric).
- **Fallback:** série com menos de `min_obs` meses, ajuste que levanta exceção ou previsão não finita → média dos últimos 3 meses (mesma regra da `media_movel`), sem erro. Previsões são truncadas em 0.
- **Custo observado** (máquina local, 200 séries sintéticas de 36 meses, h=3, 1 núcleo): ETS 78,7 s (~0,4 s/série), Theta 7,5 s (~0,04 s/série), Croston 0,8 s, SBA 0,6 s, TSB 0,7 s. Extrapolação linear: ETS em ~10 mil séries ≈ 1 h por origem do backtest; para esse volume paralelizar por `id` ou restringir ETS aos níveis agregados. Medição sintética, a repetir com dados reais (G3).

**Protocolo de avaliação (a fixar aqui, usado na etapa 4):**
- Backtest com origem móvel (*rolling origin*), sem embaralhar o tempo.
- Horizontes: 1, 3 e 6 meses (a confirmar).
- Métricas: WAPE/MAE por nível, viés, cobertura do intervalo.
- Dados de teste nunca entram em ajuste de hiperparâmetro.

---

## Etapa 4 — Começo dos notebooks de teste dos modelos

Pré-requisito: etapa 1 liberada para os dados que o notebook usa. Notebooks são laboratório; só o que passa em teste vai para `src/`.

| Notebook | Conteúdo | Depende de |
|---|---|---|
| `00_validacao/00_cobertura_tabelas` | Roda a matriz da etapa 1 sobre os dados reais e gera o perfil de qualidade | Acesso ao Fabric |
| `00_validacao/01_gates_g0_g1` | Rascunho das expectations (Great Expectations) | Etapa 1 |
| `10_preprocessamento/10_base_amostras` | Limpeza, joins S360 × Protheus × Zoho, tabela-base por entidade e mês | Etapas 1 e 2 |
| `10_preprocessamento/11_features` | Lags, sazonalidade, segmento, status de cliente; teste de vazamento | Regras RN aprovadas |
| `20_kpi1_consumo/20_baselines` | Ingênuo sazonal e regra da Calculadora, reproduzindo a planilha | Etapa 2 |
| `20_kpi1_consumo/21_modelos_estatisticos` | ETS/Theta/Croston por nível | Etapa 3 |
| `20_kpi1_consumo/22_modelo_ml_global` | LightGBM com quantis | Etapa 3 |
| `30_kpi2_vendas/30_baselines` | Reprodução do Forecast 27 | Etapa 2 |
| `30_kpi2_vendas/31_modelos` | Modelos por composição de receita (recorrente, novos, churn…) | Etapa 3 |
| `40_backtest/40_avaliacao_comum` | Harness único de backtest: mesma função para todos os modelos | Protocolo da etapa 3 |

**Convenções:** um notebook por pergunta; parâmetros no topo; funções reutilizáveis já nascem como módulos (`src/`) com teste; resultados de cada experimento registrados em MLflow com versão dos dados.

**Ordem sugerida do primeiro ciclo:** `00_cobertura_tabelas` → `20_baselines` e `30_baselines` (provam que entendemos as regras) → `40_avaliacao_comum` → primeiros modelos.

**Critério de saída:** harness de backtest funcionando e baselines reproduzindo as planilhas dentro da tolerância definida. A partir daí, os modelos candidatos entram em ciclos de comparação.

---

## Dependências e riscos

```
Acesso Fabric ──► Etapa 1 ─────────────┐
                                     ├──► Etapa 4
Reuniões Bahia/Keli ──► Etapa 2 ─────┤
                                     │
Etapa 1 + 2 ──► Etapa 3 ─────────────┘
```

| Risco | Impacto | Mitigação |
|---|---|---|
| Horímetro ausente ou irregular | KPI 1 real perde a base determinística | Estimar uso por intervalo entre coletas; marcar confiança |
| Annual Sample Potential sem origem reproduzível | Visão Potencial depende de base alternativa | Base proposta: frota ativa × taxa da família (T05), calibrada pelo benchmark de similares; confirmar com o negócio |
| Regras não aprovadas a tempo | Retrabalho de features | Implementar por parâmetro; congelar só após aprovação |
| Histórico curto por cliente/equipamento | Modelos individuais instáveis | Modelo global + hierárquico |
| Custo de CU acima do orçamento F8 | Inviabiliza a produção | Medir CU desde os primeiros experimentos |
| Amostras avulsas sem equipamento; frota em sistema externo; frota superdeclarada | KPI 1 subestima ou superestima o potencial desses clientes | Identificar e limpar avulsas no pré-processamento; medir cobertura por cliente |
| Equipamentos cadastrados já inativos | Potencial superestimado | Medido (T05): flag `ativo` marca 96% como ativos; regra flag + coleta em 12 meses deixa 85,9% do cadastro inativo (27/10/2026). Vida útil por família não melhora o corte |

## Pontos em aberto para a próxima rodada

> A lista atualizada fica no [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §5.

- Metas numéricas de acurácia por KPI.
- Horizontes de previsão e frequência de atualização por KPI (o plano adota a cadência mensal como padrão, D24).
- Hierarquia matriz/filial do Zoho utilizável para agrupar clientes.
- Janela de CU livre na F8.
- ~~Pode-se criar tabelas Delta `als_dev_*` descartáveis num lakehouse existente?~~ Respondido em 18/11 (T26/T71): tabelas `als_fc_*` autorizadas (D27); semântico fora desde D40. Texto original:
- (histórico) tabelas Delta `als_dev_*` para o DirectLake? Sem isso, o semântico fica em Import (T26, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) D14).
