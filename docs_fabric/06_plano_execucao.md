# Plano de Execução

> **Replanejado em 18/11/2026 ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D26–D29):** a entrega final passa a ser **modelos integrados ao Fabric Data Agent** da ALS, e o Caio liberou tabelas Delta `als_fc_*`. Entregáveis, modelos M1–M6 e rodadas estão no **[25](25_plano_integracao_agente.md)**, que substitui a §6–§8 abaixo como plano. As §1–§5 e a §9 continuam valendo para o modo de operação (colagem, rodadas, restrições), com L3 e L4 revistas.

> **Plano vigente, reformulado em 12/11/2026** ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D24 e D25) para o projeto como ele existe hoje. Não há licença própria no Fabric. O workspace é o de produção e só aceita tabelas temporárias. O código é colado em notebooks criados pelo Caio. As §1–§9 são o plano. O plano original de 27/10 (medallion novo, `lh_forecast`, MLflow, pipelines agendados, escolha entre três entregas) e o checklist das fases até 12/11 ficam no **Histórico**, no fim do documento. As tarefas estão no [BACKLOG](../BACKLOG.md) (Blocos G, H e I).

## 1. Por que o plano mudou

| Data | O que mudou | Decisão |
|---|---|---|
| 28/10 | Desenvolvimento por notebook, em lakehouses existentes, só com tabelas temporárias ou pré-consultas. Sem lakehouse novo e sem tabela permanente | D13, D14 |
| 05/11 | O Rafael fica sem licença e sem ambiente próprio. O Caio cria os itens e o Rafael cola o código. A API de criação já respondia 403 | D15–D18 |
| 10/11 | OneLake sem sincronizar e portal sem download. A conferência passa a ser feita no relatório na tela | D19 |
| 11/11 | 1ª execução completa no Fabric. O pipeline cabe e reproduz o local (G4 104/104). O gargalo é a **rodada manual**, não o CU | D20, [19](19_leitura_dos_resultados_e_melhorias.md) |
| 12/11 | Checklist do Caio: laboratórios do Brasil e de fora, `sem_segmento`, linguagem didática, tabelas no lakehouse a confirmar | D21–D23, [20](20_plano_checklist_caio_labs_e_sem_segmento.md) |
| 18/11 | Entrega final = modelos integrados ao Fabric Data Agent (lote e sob demanda), com modelos auxiliares (churn, frascos); tabelas Delta `als_fc_*` liberadas pelo Caio | D26–D29, [25](25_plano_integracao_agente.md) |

**Consequência.** O plano antigo supunha que o projeto criaria, agendaria e publicaria os próprios itens no Fabric. Hoje cada execução no Fabric é uma **rodada**: alguém cola o pacote, executa e lê o resultado na tela, e isso depende de duas pessoas. Por isso o plano passa a ser organizado **por rodada**. Cada rodada leva tudo o que estiver pronto e responde ao maior número possível de perguntas.

## 2. Restrições que mandam no plano

| # | Restrição | O que muda no plano |
|---|---|---|
| L1 | O Rafael não tem licença nem ambiente próprio | Nada é criado por nós no Fabric. Notebooks, semântico e permissões são do Caio (D17) |
| L2 | O único workspace é o de **produção** | Dados existentes só são lidos (SELECT). Escrita só em `Files/als_oilmodel/`. A barreira `fabric_guard.py` fica ativa nos notebooks |
| L3 | ~~Sem tabela permanente (D13)~~ **Revista em 18/11 (D27):** tabelas Delta só `als_fc_*`, no lakehouse autorizado | As saídas continuam em `saida/` e passam a ser gravadas também como Gold `als_fc_*` (T56). O semântico vai para **DirectLake** (T35, T73). Nada é gravado antes da confirmação por escrito na T71 |
| L4 | Sem API: criação de item dá 403 (D15) | `fabric_deploy.py` e `fabric_run.py` ficam sem uso. Execução, agendamento, criação do semântico e configuração do Data Agent são manuais e do Caio, a partir dos pacotes gerados aqui (T74) |
| L5 | Download do OneLake não é confiável (D19) | O relatório na tela (Etapa 3) é a forma oficial de conferir. Quando houver download, entram o `conferir_saida.py` e o dashboard local |
| L6 | Colagem manual (14–18 células por notebook, até 25 KB cada) | O pacote é gerado por `fabric_colar.py` e testado byte a byte. Qualquer mudança em `src/` exige colar o pacote inteiro de novo, por isso as mudanças são **agrupadas por rodada** |
| L7 | Máquina local de 16 GB com pouco disco livre | Local: base agregada e testes. O que é pesado (cross-check do KPI 2, nível equipamento, backtest completo) roda no Fabric |
| L8 | Repositório público | No git não entram nomes de clientes, listas, endpoints nem planilhas. Listas ficam em `data/` e na tela do notebook |
| L9 | O CU só aparece para o Caio (Capacity Metrics) | O custo é medido pelo tempo de parede por notebook (proxy da T22), mais o número do Caio quando ele enviar |

## 3. Como o trabalho acontece

```text
 Local (VS Code + Claude)                        Fabric (notebook do Caio)                    Local de novo
 ─────────────────────────                       ──────────────────────────                   ──────────────
 1. código + testes (pytest, data/)              3. colar o pacote (MANIFESTO)                5. registrar números
 2. python scripts/fabric_colar.py      ──►         "Executar tudo", anotar o tempo   ──►        (09 §0, 16, 19, 05)
    dist/colar/<notebook>/                       4. ler o relatório na tela,                  6. conferir_saida.py e
                                                    copiar o Markdown                            dashboard, se houver download
```

- **Uma rodada só acontece para mudança relevante.** Ajuste pequeno espera a próxima rodada.
- **Cada rodada leva todos os notebooks prontos**, na ordem: backtest → pipeline → diagnósticos.
- **O relatório na tela tem de responder às perguntas da rodada** sem precisar baixar nada. Se uma pergunta não aparece na tela, isso conta como falha do pacote, não do operador.
- Papéis em [17](17_plano_operacao_sem_licenca.md) §3. Roteiro clique a clique em [18](18_passo_a_passo_rafael.md).

## 4. Arquitetura real

```text
LakehouseOel: bronze_/silver_ de S360, Protheus e Zoho          (só leitura, SELECT)
        │   notebook als_* criado pelo Caio, código colado (src/ embutido)
        ▼
temp views v_als_*  ──►  modelos: baselines, Theta, LightGBM com quantis, potencial, alertas, gates G0–G5
        ▼
Files/als_oilmodel/saida/*.parquet   (+ saida/backtest/, saida/snapshots/)
        ├──► relatório na tela (Etapa 3, D19/D20)       ← conferência e leitura do time
        ├──► modelo semântico em Import (Caio, T35)     ← Power BI
        └──► dashboard HTML local (D18), quando houver download
```

**Arquitetura alvo desde 18/11:** a mesma cadeia passa a gravar a Gold Delta `als_fc_*`, que alimenta o semântico DirectLake e o Fabric Data Agent ([25](25_plano_integracao_agente.md) §2).

**Fora da arquitetura (D25, revista pela D26–D28 para Gold `als_fc_*`, MLflow só como registro e o agente):** lakehouse `lh_forecast` e tabelas `als_*`/`fct_*` na Gold; registro no MLflow (a versão do modelo é o commit do git e a dos dados é o `versao_dados` gravado no snapshot); Data Pipelines (o agendamento do notebook, se houver, é do Caio, T61); Great Expectations (os gates G0–G5 são pandas + pytest e rodam dentro do notebook); API/MCP (fica para a fase do agente, [07](07_integracao_mcp.md)).

## 5. Onde estamos (12/11/2026)

| Frente | Estado | Evidência |
|---|---|---|
| Dados, chaves, regras, classificação de clientes | ✅ pronto | [14](14_fase0_engenharia_reversa_e_base_de_codigo.md), [15](15_matriz_cobertura.md), [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3 |
| KPI 1 Real: pipeline no Fabric | ✅ roda inteiro e reproduz o local | [09](09_conexao_e_consumo_fabric.md) §0 |
| KPI 1 Real: modelo | ✅ 17/11: backtest real rodou (segmento e cliente). Segmento = Theta (WAPE 14,4% × 21,4% da régua); cliente = MM3 (46,7%), LightGBM barrado pelo viés (−17,5%). Falta o nível equipamento. Ajustes no Bloco J (T63–T68), [23](23_resultados_rodada_2.md) | [19](19_leitura_dos_resultados_e_melhorias.md), [16](16_decisao_modelos.md) §0 |
| KPI 1 Potencial e % Achieved | ✅ 17/11: % Achieved 89% (potencial 1,01 mi/ano); benchmark a revisar (T68), [23](23_resultados_rodada_2.md) | [19](19_leitura_dos_resultados_e_melhorias.md) §3 |
| Calibração da faixa, snapshot, alertas com base mínima, nível equipamento enxuto | ⚠️ código pronto (T42–T45), ainda não executado no Fabric | BACKLOG, Bloco G |
| Segmento e laboratórios | ❌ investigação aberta. `sem_segmento` = 17,1% das amostras; o laboratório não é lido | [20](20_plano_checklist_caio_labs_e_sem_segmento.md) |
| KPI 2 Vendas | ❌ funções de receita e cross-check prontas, **nenhum número real** (falta memória local) e nenhum notebook no Fabric | [13](13_revisao_alinhamento_reuniao_2026-10-21.md) H1, H2 |
| Entrega (a) | ✅ relatório na tela; dashboard local quando houver download | D18, D19 |
| Entrega (b) | ⚠️ TMDL pronto (T34); a publicação depende do Caio (T35) ; os 2 semânticos são consumo e vendas (D35, T84) | [07](07_integracao_mcp.md) |
| Tempo e CU | ❌ não medidos (T33) | [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §6 |

## 6. Plano daqui para frente

> **Desde 24/11 a entrega final está no [26](26_entrega_final_relatorios.md) (D35):** 2 semânticos (`als_consumo`, `als_vendas`) e 4 relatórios HTML (técnico e executivo × KPI), atualizados diariamente, prazo **qui 03/12/2026**. O Data Agent saiu do escopo; T54, T64, T77 e T80 congeladas. O bloco abaixo (plano de 18/11) fica como histórico.

- [x] **T84** dividir o semântico em consumo e vendas (25/11) · [x] **T85** Gold de vendas (25/11: contratos `vendas_mensal`, `vendas_parametros`, `vendas_classes`, gravação no `als_kpi_vendas`; a `forecast_vendas` é da T60) · [x] **T59** rodar o KPI 2 no Fabric (rodada de 01/12) · [x] **T60** forecast de vendas (25/11) · [x] **T86** leitor dos semânticos (25/11).
- [x] **T92** estilo final: técnico e executivo com filtros, gerados pelos notebooks de colar (24/11, D37) · [x] **T87** R1 consumo executivo · [x] **T88** R2 consumo técnico · [x] **T89** R3/R4 vendas · [x] **T90** diário completo (25/11; a checagem HTML × Gold ficou para a T96) · [ ] **T83** SharePoint · [ ] **T91** aceite (03/12; script dos 4 HTML pronto em 08/12, itens 1, 2, 4 e 5 conferidos; item 3, execução agendada sozinha, sem prova: [26](26_entrega_final_relatorios.md) §7; o BACKLOG já marca done).
- **26/11 (D38, plano vigente no [29](29_plano_vigente_entrega_03-12.md)):** 3 notebooks (mensal = consumo + vendas, diário, validação), Gold no schema `ds_forecast`. Itens novos, feitos em 26/11 (D39): [x] **T93** notebook mensal único · [x] **T94** pacote só com os 3 notebooks e os parâmetros de produção (`--producao`) · [x] **T95** roteiro do semântico corrigido · [x] **T96** checagem dos 4 HTML (diário D6 e `conferir_saida`) · [x] **T97** Plotly embutido. Próximo: rodar no Fabric (29 §0.1).
- **30/11 (D40, operação no [31](31_notebooks_sem_semantico_e_pipelines.md)):** semânticos fora (sem licença); camada de medidas nos notebooks. [x] **T98** medidas em Python · [x] **T99** Gold `als_fc_medidas_*` · [x] **T100** semântico fora do caminho · [x] **T101** verificação da Gold nos notebooks · [x] **T102** pacote regerado · [ ] **T103** pipelines `als_pl_mensal`/`als_pl_diaria` e rodada oficial (01/12, Rafael; rodada oficial feita e conferida). [x] **T104** diário desconta o atraso de lançamento (D41) · [x] **T105** `forecast_vendas` de outra rodada fora do KPI 1 e "Como acertamos" sem mês incompleto nem previsão retroativa (D42).
- **01/12 (revisão dos 5 HTML e auditoria complementar, qualidade final; D43–D46):** [x] **T106** alertas no último mês maduro · [x] **T107** consumo: comparações honestas e textos · [x] **T109** auditoria sem semântico · [x] **T111** vendas: viés no escopo e faixa (D44) · [x] **T112** vendas: H1, formatação e frases · [x] **T113** ações priorizadas · [x] **T115** segmentos padronizados · [x] **T114** pendências de cadastro · [x] **T116** conferência automática de qualidade · [x] **T118** faixa do executivo calibrada pela Gold · [x] **T119** rótulo único sem laboratório · [x] **T120** vendas: mês corrente, filtro sem salto, sazonalidade · [x] **T121** teto de sanidade no fechamento estimado (D45) · [x] **T122** cadastro além do top 10 · [x] **T117** fechamento · [x] **T123** auditoria SHAP/LIME do M4 ([33](33_auditoria_xai_churn.md)) · [x] **T124** texto dos fatores de churn (só fator que eleva o risco; prob < 0,2 sem fator) · [x] **T125** consumo com aviso de sazonalidade e "recorrente" com universo explícito · [ ] recolar mensal e diário e rodar de novo no Fabric (Rafael) · [ ] conferir a curva de completude na leitura de ~15/12.
- **02/12 (auditoria da rodada de 01/12 19:49; 13 §3):** [x] **T126** completude com teto na entrada dos modelos · [x] **T127** sazonalidade no forecast de consumo (candidatos no backtest; adoção depende da T132) · [x] **T128** janela única de 12 meses e mesma comparação técnico × executivo · [x] **T129** vendas: card 12m, gráfico, filtros, churn, H1 (entrega parcial, ver 13 §3) · [x] **T130** ações e risco coerentes com a queda · [x] **T131** manifesto da rodada e backtest no mesmo corte · [x] **T135** backtest com segmentos unificados · [x] **T137** nome do S360 sem ponte com o Zoho · [x] **T132** faixas que abrem com o horizonte (cobertura 80% de h1 a h12 no cliente e no segmento, [05](05_criterios_sucesso.md)) · [x] **T133** não capturado, potencial, alertas e borda de 20% (08/12) · [x] **T134** referências externas dispensadas nesta fase (D47) · [x] **T146** célula do manifesto no Fabric (pacote sem o módulo; recolar o `als_kpi_mensal`) · [x] **T136** relatórios em português claro, glossário único (`glossario.py`; [26](26_entrega_final_relatorios.md) §3) · [x] **T138** laboratório e país inferidos com `origem_laboratorio` (medição no Fabric pendente; [04](04_notas_dados.md)).
- [x] **30/11 (D41b):** executivo de vendas com filtros combináveis de segmento, país e laboratório (T89).

> **Desde 18/11 o plano está no [25](25_plano_integracao_agente.md) §5:** Rodada 0 (T71, alinhamento com o Caio) → Rodada 3 (KPI 1 pronto para o agente: Bloco J pendente, T56, T72–T75) → Rodada 4 (KPI 2 com T58–T60, churn T76, frascos T77, segmento e laboratórios) → Rodada 5 (cenários T78, função T79, rotina T61, tempo e CU T33). O texto abaixo é o plano de 12/11 e fica como referência: os itens abertos dele foram absorvidos pelas rodadas do 25.

- [x] **T71** Rodada 0 com o Caio (18/11, D30–D33): Foundry, schema Gold novo (nome a definir), Rafael constrói o semântico, habilitações ok, carga diária.
- [ ] **T80** Descobrir no S360 a tabela de "ordem de compra" (M6).
- [x] **T56** Gold Delta `als_fc_*` (local, 19/11; só grava com `schema_gold`) · [x] **T72** `als_fc_resumo_cliente` (24/11) · [x] **T73** semântico DirectLake para IA (24/11) · [x] **T74** pacote do Data Agent (24/11) · [x] **T75** perguntas-ouro e G6 (24/11).
- [x] **T76** churn (M4, 24/11: AUC 0,893 local) · [ ] **T77** frascos (M6, espera a T80 no Fabric) · [x] **T78** cenários (24/11) · [x] **T79** função `prever_cenario` (24/11).
- [x] **T81** notebook diário `als_kpi_diario` (24/11) · [x] **T82** relatório HTML a partir da Gold (24/11) · [x] **T83** publicação no SharePoint (17/12, D66: automática pela pipeline).
- [x] **T67** alerta de queda confirmado em 3 meses (24/11, falso positivo 35% → 18,8% local) · [x] **T68** benchmark do potencial (18/11, integrada 24/11) · [ ] **T64** (código integrado; resultado real pendente).

### Rodada 2: KPI 1 com modelo de verdade (executada em 16–17/11; resultado em [23](23_resultados_rodada_2.md))

- [x] Diagnóstico `als_49` 17/17 OK; backtest segmento+cliente (T41, done: rodadas de 01/12 conferidas; equipamento segue fora); `als_kpi_completo` com o modelo adotado (T47), G4 137/138.
- [ ] Cobertura do cliente (0,93) fora de 0,75–0,85 e G5 reprovado → T66 feita em 18/11 (local: cliente 80% nas previsões > 0, faixa do total ±11%; confirmar no Fabric). Previsão do total plana → T63, T65. Nova rodada depois do Bloco J (T64, T67, T68 pendentes).

- **Antes, local:** T48 (funil do `sem_segmento` na base local); código do diagnóstico de segmento e laboratório (T49 e T52, notebook `als_53`); pacote regerado. Se a T58 ficar pronta a tempo, o `als_kpi_vendas` entra nesta rodada.
- **No Fabric, nesta ordem:** `als_kpi_backtest` (T41) → `als_kpi_completo` (T47) → `als_53_diagnostico_segmento_lab` (T49, T52). Anotar o tempo de cada notebook (T33).
- **Pronta quando:** houver modelo adotado por nível, com G3 em dado real; a cobertura p10–p90 estiver entre 0,75 e 0,85; potencial e % Achieved estiverem preenchidos; o `forecast_consumo` tiver cerca de 4 mi de linhas; os números de segmento e de laboratório tiverem voltado na tela.

### Rodada 3: dimensões corretas (segmento, laboratório, família)

- **Antes, local:** T50 (`segmento_final` + `segmento_origem`), T53 (campos de laboratório e país), família no potencial (T46, preparação), caixa "Como ler" (T57).
- **No Fabric:** `als_kpi_completo` novo e `als_kpi_backtest` com o nível laboratório (T54).
- **Pronta quando:** `sem_segmento` ≤ 5% das amostras (meta proposta, a validar na T51) ou com a causa explicada; os 8 laboratórios aparecem no relatório e a soma deles fecha com o total; a família entra no potencial.

### Frente KPI 2: vendas no modelo de operação atual

- **T58 (local):** notebook `als_kpi_vendas`, só leitura. Calcula a receita por componente (recorrente, não recorrente ativo, churn), a correlação consumo → receita, kit × análise (H2) e o cross-check do Zoho (H1). Roda no Fabric porque a máquina local não tem memória para isso (L7).
- **T59 (Fabric):** colar, rodar e trazer os números. Fecha H1 e H2 com dado.
- **T60 (local + Fabric):** `forecast_vendas` mensal por componente, com backtest, contrato G4, relatório e TMDL de vendas (provável 2º semântico, a confirmar na T55). O EBIT continua como target separado (D2), mas só entra quando houver fonte.
- **Pronta quando:** H1 e H2 estiverem fechadas com número e houver forecast de faturamento com WAPE e viés medidos por mês e segmento.

### Frente entrega e operação (depende do Caio, corre em paralelo)

- **T55:** fechar o checklist com o Caio: quais são os 2 semânticos, o que é a "ordem de compra", tabelas no lakehouse, laboratórios, upload em `Files/` e agendamento.
- **T35:** semântico de consumo em Import. Publicar depois da rodada 2, com o nível equipamento já reduzido.
- **T56:** tabelas `als_dev_*`, só com autorização por escrito.
- **T61:** rotina mensal: roteiro de uma página, quem roda, quando colar de novo, o que conferir, e agendamento do notebook pelo Caio, se ele aceitar.
- [x] **T69:** validador e pacote de auditoria das tabelas para o medalhão (camada proposta, gates EXP/G4/G5/XT/DIAG/MED), para o Luis auditar ([24](24_validacao_medalhao.md)). [x] **T70 (24/11):** a mesma auditoria como célula final do `als_kpi_completo`, sobre os dados completos.
- **T62:** reduzir a colagem, subindo o código como arquivo em `Files/`. **01/12: fica para depois de 03/12**; desenho no [17](17_plano_operacao_sem_licenca.md) §8 e no BACKLOG (notebook de 3 células colado uma vez, código num zip em `Files/als_oilmodel/codigo/`).
- **Pronta quando:** semântico publicado com refresh medido, rotina mensal executada em uma virada de mês e CU informado pelo Caio.

### Fora deste plano (adiado, D25)

~~API/MCP e agente do CRM~~ (o agente voltou ao plano em 18/11 pela D26; MCP próprio continua fora, [07](07_integracao_mcp.md)); forecast **semanal** (padrão mensal até haver resposta, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §5); novos e reativados (D3); EBIT sem fonte; DirectLake sem autorização; lakehouse e tabelas próprias.

## 7. Dependências e caminho crítico

```text
T48 ─► T49 ─┐
T52 ────────┼─► Rodada 2: T41 → T47 (+T33) ─► T46, T50, T53 ─► Rodada 3: T54 ─► T61 (rotina mensal)
T58 ─ ─ ─ ─ ┘   (se pronta)                    T59 ─► T60 ─► semântico de vendas
T55 (Caio) ─► T35 (semântico de consumo, depois da rodada 2) ; T56 (se autorizado) ; T62
```

O caminho crítico passa pela **rodada 2**: sem o backtest real, nenhum número de modelo sai de "provisório" ([16](16_decisao_modelos.md) §0).

## 8. Estimativa revisada

A unidade agora é a rodada. Os números abaixo são estimativa e não medição. O prazo depende sobretudo do tempo de resposta do Caio.

| Bloco | Trabalho local | Fabric |
|---|---|---|
| Rodada 2 | 2–3 dias (T48, T49/T52, pacote) | 1 rodada (≈ 1–2 h de execução e leitura, [18](18_passo_a_passo_rafael.md) passos 5 e 5b) |
| Rodada 3 | 4–6 dias (T50, T53, T46, T57) | 1 rodada |
| KPI 2 | 4–6 dias (T58, T60) | 1–2 rodadas |
| Entrega e operação | 2–3 dias (T61, T62, apoio à T35) | agenda do Caio |
| **Total** | **≈ 12–18 dias a 4–6 h/dia (3–4 semanas)** | **4–5 rodadas** |

## 9. Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| A rodada manual é o gargalo | Iteração lenta, à espera de duas pessoas | Agrupar mudanças por rodada; relatório na tela; T62 (código como arquivo); T61 (rotina fixa) |
| Erro de colagem | Código diferente do testado | Teste byte a byte do pacote, MANIFESTO, importar o `.ipynb` quando possível |
| Previsão ingênua usada para planejar antes da rodada 2 | Previsão otimista, porque o ano caiu 6,2% | O relatório já avisa (D20); prioridade máxima na rodada 2 |
| `sem_segmento` (17%) e laboratório ausente | Leitura por segmento e benchmark distorcidos | Bloco H (T48–T54) |
| Import com milhões de linhas | Refresh do semântico pesado | Nível equipamento enxuto (T43) antes da T35 |
| KPI 2 sem número real | Metade do escopo sem entrega | Frente KPI 2 (T58–T60) a partir da rodada 2 |
| Tabelas persistidas contra D13 | Descumprir a regra de 28/10 | Só com resposta por escrito (T55, T56); padrão desligado |
| Biblioteca ausente no runtime (LightGBM, statsmodels) | Notebook falha no modelo | O `als_49_diagnostico` testa as bibliotecas; os baselines servem de fallback |
| O Rafael perde o acesso | Trabalho parado | Tudo fica no repositório e em `data/`; o Caio consegue rodar o pacote sozinho |

---

## Histórico: plano original (27/10/2026)

> Substituído pelas §1–§9 acima. Mantido para rastreabilidade. O que ficou fora está na D25.

### Abordagem proposta (resumo)

Dois modelos encadeados, atrás de uma camada de dados medallion no lakehouse:

1. **Consumo de amostras** — previsão de volume por cliente/equipamento/compartimento, a partir de horas trabalhadas (horímetro), meses/ano e intervalos de coleta, com sazonalidade por segmento. Entrega as visões **Real** e **Potencial**.
2. **Vendas** — previsão de **faturamento** e de **EBIT** (targets separados), **derivada do consumo**. Componentes da fase 1: recorrente, não recorrente ativa, churn e variável de mercado, com cross-check Zoho. Novos e reativados ficam fora do escopo por ora.
   - Hipóteses testadas por protótipo: (a) oportunidades >80% somam ou só descontam; (b) receita como venda de kit ou como análise processada (ver [13](13_revisao_alinhamento_reuniao_2026-10-21.md)).

Ambos com **intervalos de incerteza**, validados por **snapshot mensal + reconstrução retroativa**, e entregues por **protótipos comparáveis** (dashboard HTML + SQL, modelo semântico, API/MCP) para o cliente escolher.

### Arquitetura no Fabric (original)

```
S360 (espelhado) ─┐
ERP/Protheus ───────┼─► Lakehouse OneLake ─► Bronze ─► Silver ─► Gold ─► Modelo (MLflow) ─► Modelo Semântico / API
Zoho CRM ──────────┘    (Delta)              (bruto)   (limpo)   (fato/dim)                    (Power BI / agente)
```

### Ferramentas / bibliotecas (original; MLflow, Great Expectations, Data Pipelines e `lh_forecast` saíram, D25)

| Preocupação | Escolha | Por quê |
|-------------|---------|---------|
| Ingestão | Já existente (bronze/silver) | reuso; sem nova ingestão |
| Armazenamento | OneLake Lakehouse (tabelas Delta) | camada única, DirectLake |
| Arquitetura | Medallion já existente (bronze, silver) | novas camadas só se o escopo exigir |
| Transformação | Spark (PySpark) + SQL (analytics endpoint) | joins faturamento × amostras no pré-processamento |
| Séries temporais (consumo/vendas) | `statsforecast` / `prophet` / `scikit-learn` + `XGBoost`/`LightGBM` | ML clássico de menor custo (FinOps) |
| Sazonalidade/features | pandas, numpy, `holidays` (feriados BR) | sazonalidade por segmento |
| Rastreamento/registro | MLflow (nativo no Fabric) | experimentos e registro de modelos |
| Validação de dados | Great Expectations + pytest | parte da metodologia |
| Entrega | Protótipos: dashboard HTML + SQL, modelo semântico (DirectLake), API/MCP | o cliente escolhe após comparação |
| Orquestração | Data pipelines do Fabric (agendamento) | automação |

## Histórico: fases e tarefas até 12/11/2026

> Checklist mantido porque a regra de documentação marca aqui o `[x]` de cada item. Os itens abertos estão replanejados na §6. A Fase 1 (`lh_forecast`) e a orquestração por Data Pipelines não serão feitas (D25).

### Fase 0 — Descoberta e auditoria de dados (antes de comprometer)
- [x] Probe: S360, Protheus e Zoho acessíveis no `LakehouseOel` (ver discovery).
- [x] Mapear schemas/tabelas ([08 discovery](08_dicionario_de_dados_discovery.md)).
- [x] Validar chaves (CNPJ, ERP ID, ID equipamento, setor/segmento): medidas em 27/10 (T03) em [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2. Protheus ↔ S360 casa 50,5% com a regra de grupo (pendente de confirmação pelo time de dados, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §5); cadeia amostra → equipamento 97,7%.
- [x] Revisar as 3 planilhas + dicionário de dados; regras extraídas em [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §1.
- [x] Relatório de qualidade (missingness, outliers, sanidade de horímetro/timestamps): **T02 (27/10)** executado contra o SQL endpoint (`notebooks/00_validacao/01_perfil_qualidade.py`); resultado em [04](04_notas_dados.md) e [08 discovery](08_dicionario_de_dados_discovery.md). A **T25** deu o executor por API (`scripts/fabric_run.py`, [09](09_conexao_e_consumo_fabric.md) §4), sem depender da porta 1433.
- [x] Base de código inicial (`src/`, baselines, harness de backtest, gates, 24 testes).
- **Saída:** mapa de dados + perguntas resolvidas.

### Fase 1 — Pipeline de pré-processamento (sobre Bronze/Silver existentes)
- Medallion já existe: **não** recriar ingestão nem alterar a Gold do agente atual.
- Criar `lh_forecast` com shortcuts somente leitura para Bronze/Silver (ver [09](09_conexao_e_consumo_fabric.md)).
- Limpeza complementar, joins em SQL (faturamento × amostras) e tabelas de features; Great Expectations + pytest.

### Fase 1b — Classificação de clientes (proposta do Rafael, a validar)
- Classificar clientes (recorrente, não recorrente ativo, menor atividade etc.) antes da previsão, em série temporal, para dar manutenibilidade ao modelo. Critério a definir a partir dos dados (pirâmide faturamento × nº de máquinas × potencial).
- Modelo de vida útil/abandono de equipamento por período e segmento, para filtrar cadastrados inativos. **27/10 (T05):** regra proposta de equipamento ativo (flag = 1 + coleta nos últimos 12 meses), que deixa 85,9% do cadastro inativo; vida útil por família não melhora o corte ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3, R3). Modelo ainda não implementado.

### Fase 2 — KPI 1: consumo de amostras
- Features: horímetro, meses/ano, intervalo de coleta, tipo de equipamento, segmento, sazonalidade.
- Modelo de volume por cliente/equipamento/compartimento (Real).
- Modelo de **Potencial** via benchmark de clientes similares e % achieved. **27/10 (T05):** o potencial atual é valor colado sem fonte nos dados; a base proposta é frota ativa × taxa anual da família, a calibrar pelo benchmark (T16). Fórmula original segue com o Bahia.
- Sinais de ação: queda >20%, compartimento churn.

### Fase 3 — KPI 2: vendas (faturamento)
- Quantificar a correlação consumo→venda (projeção por amostra).
- Modelar componentes (recorrente, não recorrente ativa, churn; novos e reativados fora do escopo por ora).
- [x] Cross-check Zoho (evitar dupla contagem): **T18 (27/10)** — 4 variantes no Forecast 27 (só base, soma opportunities >80%, desconta escopo, desconta parcial); código + testes prontos; execução em dados reais interrompida por falta de memória ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §2, H1).
- Forecast semanal + mensal de faturamento e de EBIT (targets separados).

### Fase 4 — Validação (snapshot + reconstrução retroativa)
- Snapshot mensal do forecast × realizado.
- Reconstrução retroativa sobre o histórico do Fabric (linha de base).
- MAPE por mês/segmento/cliente; convergência ao longo do mês.
- Great Expectations / pytest nos pipelines.

### Fase 5 — Entrega e handoff
- [x] Protótipos de entrega: **T20 (27/10)** — dashboard HTML estático com dados sintéticos (Real/Potencial, p10–p90, % Achieved, filtros por segmento/mês/período, tabela por cliente/equipamento, alertas); `src/serving/dashboard.template.html` e exemplo em `exemplo/dashboard_sintetico.html`. SQL da saída não executado. Alternativas (b) semântico e (c) API/MCP em aberto ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §2, H3). Pipeline agendada pendente da escolha do cliente.
- [x] Comparativo das opções de entrega: **T21 (27/10)** — quadro (a) HTML + SQL × (b) semântico × (c) API/MCP em [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §2 (H3). Recomendação: (b) como entrega principal sobre `als_*` da Gold, (a) só como retrato provisório, (c) na fase do agente do CRM. Escolha final é do cliente (7 perguntas no 13).
- [ ] Medir CU e latência de consulta do semântico/SQL com as saídas reais da T15/T16 (a T22 mediu só o custo de treino/previsão dos modelos). Passa a ser feito na Fase 5b (T33 para as pré-consultas, T35 para o semântico).
- [x] FinOps: custo × acurácia dos modelos escolhidos (T22, proxy tempo × vCores; detalhe abaixo; refazer com a métrica de capacidade na F8).
- Documentação de premissas/limitações e handoff.

### Fase 5b — Desenvolvimento no Fabric via notebooks (aberta em 28/10/2026)

Entrega escolhida: **(a) dashboard HTML + SQL e (b) modelo semântico**. Método (resposta do Caio, 28/10): desenvolver em notebook, escolhendo o lakehouse; usar os lakehouses existentes; criar só tabelas temporárias ou pré-consultas ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D13). Não há lakehouse novo (a proposta `lh_forecast` do [09](09_conexao_e_consumo_fabric.md) não é pré-requisito). O que persiste são arquivos em `Files/als_oilmodel/saida/`; o semântico lê esses arquivos em modo Import, e DirectLake só com tabelas `als_dev_*` autorizadas (T26, D14). Cada publicação no workspace de produção exige confirmação explícita do usuário. Tarefas no [BACKLOG](../BACKLOG.md), Bloco F.

- [x] **T26** Pergunta residual ao Caio sobre `als_dev_*` para DirectLake: respondida em 18/11 (D27, tabelas Delta `als_fc_*` autorizadas; DirectLake possível); o semântico saiu depois (D40).
- [x] **T27** Guard liberando temp views e fechando `CREATE TABLE/VIEW` permanentes.
- [x] **T28** Contrato das saídas (`v_als_*` e arquivos em `saida/`; resolve `fct_*` × `als_*`).
- [x] **T29** Saídas reais de forecast Real/Potencial, %Achieved e alertas (hoje inexistentes em `data/`); corrigir o teste G3 pré-existente.
- [x] **T30** Notebooks de dev com lakehouse parametrizado; generalizar `fabric_deploy.py` e `fabric_run.py`.
- [ ] **T31** Publicar e rodar no Fabric, baixar `saida/` e conferir contra o local.
- [x] **T32** Dashboard (a) com dado real e SQL como pré-consultas.
- [x] **T33** Validar pré-consultas e medir tempo e CU. **Fechada no BACKLOG em 02/12/2026 só na parte local; a medição no Fabric segue aberta (item de CU/latência da Fase 5):** linha de base local medida (seção abaixo); a execução no Fabric depende da T31 (`blocked`, 403 FeatureNotAvailable) e não foi feita.
- [x] **T34** Definição do modelo semântico (b) em TMDL.
- [ ] **T35** Publicar o semântico e medir refresh e latência.
- [x] **T36** Fechamento da fase e plano de operacionalização na F8 (11/11/2026, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §6; tempo/CU e semântico entram quando T33/T35 trouxerem números).

#### Fase 5c — Operação por colagem (aberta em 05/11/2026)

O Rafael perde licença e ambiente próprio no Fabric; o Caio cria os itens e o Rafael cola o código (D15–D18, [17](17_plano_operacao_sem_licenca.md); passo a passo em [18](18_passo_a_passo_rafael.md)). A T31 por API deixa de ser o caminho e é substituída por T37–T40; T33 passa a depender da T40; T35 passa a ser feita pelo Caio.

- [x] **T37** Pacote de colagem (`scripts/fabric_colar.py`), notebook de diagnóstico (`als_49_diagnostico`) e conferência local (`scripts/conferir_saida.py`), com testes.
- [x] **T38** Acesso diagnosticado na prática pela T40: colagem e execução pelo portal, sem download (D19). A extensão VS Code não é necessária para o fluxo atual.
- [x] **T39** Pedido ao Caio enviado. Os 2 notebooks foram criados (checklist de 12/11). O que ficou sem resposta (semântico, CU, `als_dev_*`) passou para a T55.
- [x] **T40** Executar por colagem (`als_49` → `als_kpi_completo`), baixar a `saida/` e conferir.
  - [x] Relatório na tela (Etapa 3, D19): conferir e reportar sem baixar (10/11/2026).
  - [x] 1ª execução completa em 11/11/2026: G4 104/104, p50 igual ao local (< 0,1%); números em [09](09_conexao_e_consumo_fabric.md) §0. Abertos: potencial na versão dev, tempos (T33).
  - [x] Ligar o potencial da T16 ao `pct_achieved`/`potencial` da versão dev (11/11, `dev.potencial`; reproduz a T29 no local).
  - [x] Relatório da Etapa 3 com storytelling (cartões, resumo, gráfico, cuidados; D20) e pacote de 14 células.
  - [ ] Rodar de novo no Fabric com o pacote de 14 células e registrar potencial e tempos.
- Melhorias a partir da 1ª execução ([19](19_leitura_dos_resultados_e_melhorias.md) §2):
  - [ ] Backtest real (T15) e troca do ingênuo sazonal pelo modelo que passar o G3 (tendência −6,2%/ano ignorada).
  - [ ] Último mês fechado: medir defasagem de lançamento e marcar o mês como parcial.
  - [ ] Nível equipamento só com equipamento ativo e 13 meses de histórico (10,7 → ~4 mi linhas) antes da T35.
  - [ ] Reduzir `sem_segmento` (18% da previsão): lista para cadastro no Zoho ou herança de segmento.
  - [ ] Família de equipamento no potencial (tipo do S360) e validação do critério com o Bahia.
  - [ ] Alertas: separar "sem envio no mês" de queda e exigir base mínima.

#### Fase 5d — Checklist do Caio, laboratórios e `sem_segmento` (aberta em 12/11/2026)

Plano e linguagem simples em [20](20_plano_checklist_caio_labs_e_sem_segmento.md); tarefas T48–T57, Bloco H do [BACKLOG](../BACKLOG.md); decisões D21–D23 em [13](13_revisao_alinhamento_reuniao_2026-10-21.md).

- [x] **T55** Fechar o checklist com o Caio (notebooks, 2 semânticos, ordem de compra, tabelas no lakehouse, 8 laboratórios). Resolvida com o Caio (02/12, D47); semânticos saíram da entrega (D40).
- [x] **T48** (24/11) Funil de causas do `sem_segmento` na base local (17,1% das amostras; 50 maiores = 78% do grupo).
- [ ] **T49** Diagnóstico de segmento no Fabric (campos S360/Zoho, cruzamento com laboratório). Código do `als_53` e teste prontos (08/12); falta rodar no Fabric e ler o resultado (o BACKLOG já marca done).
- [ ] **T46** Potencial com família de equipamento e quantil para o Bahia. Tabela de sensibilidade ao quantil pronta; comparação com a rodada de 11/11 **bloqueada** até haver saída do Fabric com a família ([16](16_decisao_modelos.md) §6; o BACKLOG já marca done).
- [x] **T50** `segmento_final` + `segmento_origem`, com antes e depois (meta proposta ≤ 5%). Feita em 09/12: com Zoho + planilha, `sem_segmento` cai de 17,1% para **6,8%** das amostras de 12 meses (local); grupo e frota desligados até o aval do negócio; números em [16](16_decisao_modelos.md) §6 (T50). Meta de 5% não atingida sem a herança por grupo/frota.
- [x] **T51** Lista dos maiores sem segmento ao comercial e pauta com o negócio (02/12/2026: pauta em rascunho, sem nomes, no [15](15_pauta_decisoes_time.md); a resposta do negócio segue no §5 do 13).
- [x] **T52** Mapear laboratórios e países (Chile, México, Tchéquia, Turquia, 4 do Brasil). 25/11: H6, país por `operacao_id` ([27](27_investigacao_paises.md) §5).
- [x] **T53** Campos de laboratório e país no contrato, relatório, dashboard e semântico (25/11).
- [ ] **T54** Previsão e backtest por laboratório; Brasil × exterior (KPI 1).
- [x] **T56** Gold Delta `als_fc_*` gravada pelos notebooks (D27, autorizada em 18/11; schema `ds_forecast`, D38). Substitui a persistência `als_dev_*`.
- [x] **T57** (24/11) Guia didático para o time e caixa "Como ler" no relatório.

#### Bloco I: KPI 2 e operação no plano reformulado (aberto em 12/11/2026)

Tarefas que o plano das §1–§9 acrescentou (D24). Prompts no [BACKLOG](../BACKLOG.md), Bloco I.

- [x] **T58** (24/11) Notebook `als_kpi_vendas` (receita por componente, consumo → receita, kit × análise, cross-check do Zoho), só leitura.
- [x] **T59** Rodar o `als_kpi_vendas` no Fabric e fechar H1 e H2 com número (rodadas de 01/12, conferidas em 13 §3).
- [x] **T60** `forecast_vendas` mensal por componente, com backtest, contrato, relatório e TMDL de vendas (25/11; rodar no Fabric com o `als_kpi_vendas`).
- [x] **T61** Rotina mensal de operação: roteiro de uma página e agendamento com o Caio (02/12/2026: rotina mensal e registro da virada de 01/12 no [18](18_passo_a_passo_rafael.md); o agendamento é a T103).
- [x] **T62** Reduzir a colagem: código como arquivo em `Files/` (depois de 03/12; passo 0 = teste de upload em `Files/`). Lado local feito em 09/12: `fabric_colar.py --arquivo` ([18](18_passo_a_passo_rafael.md) Passo 3b); falta o passo 0 e a validação numa cópia do diário no Fabric.

#### Bloco J: churn progressivo e aderência (reunião 02/12, pós-entrega; [37](37_reuniao_churn_aderencia_2026-12-02.md))

- [x] **T139** Rascunho de previsão + aderência por cliente/família/compartimento (Icaro). Feito só o proxy de aderência por equipamento e cliente ([37](37_reuniao_churn_aderencia_2026-12-02.md) §5); família, compartimento e previsão ficam para o Fabric (T143).
- [x] **T140** Planilha de frequência de coleta da Bianca (Caio solicita). Recebida em 05/12: Calculadora v9 (maio/2026), perfil e diferenças contra a v8 no [38](38_calculadora_v9_bianca.md); confirmar com a Bianca na T150.
- [x] **T141** Regras de churn por compartimento/equipamento com frequência, segmento e sazonalidade (08/12; `src/features/churn_janela.py`, [37](37_reuniao_churn_aderencia_2026-12-02.md) §8; regra proposta, opção `sazonal` do M4 desligada até o Caio e o Icaro validarem, D54).
- [x] **T142** Alinhar setor/segmento Zoho × S360 (Diego). `als_58_alinhamento_segmento` + `segmento_alinhamento` (D53); cobertura depois do S360 sai da execução no Fabric.
- [x] **T143** Piloto de aderência hierárquica (compartimentos coletados ÷ cadastrados) (09/12; `src/features/aderencia.py`, contrato `als_fc_aderencia_hierarquica`, notebook `als_60_aderencia_hierarquica`; proxy local: geral 51,6%, piloto de 10 clientes 48,8%; [37](37_reuniao_churn_aderencia_2026-12-02.md) §9). Falta rodar no Fabric com o cadastro real e gravar a tabela na Gold (T152).
- [x] **T144** Alertas automáticos de queda e compartimento não monitorado para CRM/S360. Código e testes prontos em 09/12 (`src/features/alertas_crm.py`, teto de 70 por rodada, ROI rotulado como estimativa; [37](37_reuniao_churn_aderencia_2026-12-02.md) §10). Pendentes: tabela `als_fc_alertas` (T152) e envio ao CRM (decisão do Caio).
- [x] **T151** Consumo: churn por segmento nos relatórios técnico e executivo (09/12: clientes perdidos, em risco alto, amostras/ano perdidas e % do segmento; `src/serving/churn_segmento.py`; [26](26_entrega_final_relatorios.md) §3).
- [x] **T152** Consumo: churn por equipamento/família/compartimento nos relatórios (09/12; `src/models/churn.py` churn progressivo, tabelas `als_fc_churn_progressivo` e `als_fc_aderencia_hierarquica` via `als_60`, medidas "Perda progressiva", seção nos relatórios técnico e executivo; proxy local: 170 mil equipamentos parados × 14 mil com corte de compartimento; [37](37_reuniao_churn_aderencia_2026-12-02.md) §11). Falta rodar no Fabric e a família por nome (T154 depende da saída da T153).
- [x] **T145** Onboarding de clientes que compraram e não enviaram (Max). HTML com XLSX e PDF (`als_59_sem_primeiro_envio`; [37](37_reuniao_churn_aderencia_2026-12-02.md) §6).
- [x] **T147** Calculadora v9: ler, regenerar os specs e travar a diferença contra a v8 (08/12; [38](38_calculadora_v9_bianca.md) §0).
- [x] **T148** Frequência de coleta e meses de uso por família em tabela de apoio (insumo da T141) (08/12; `specs/frequencia_coleta_familias.csv`, [38](38_calculadora_v9_bianca.md) §3.1; de-para com `familia_equipamento_id` pendente).
- [x] **T149** Potencial: medir o efeito da v9 (−19,5% no total) sem mudar número publicado (08/12; `scripts/medir_potencial_v9.py`, [38](38_calculadora_v9_bianca.md) §2.1; recomendação: manter o Potencial atual).
- [x] **T150** Mensagem curta à Bianca e ao Caio sobre a v9 (refeita em 08/12 depois de perguntar aos documentos e aos dados: 5 das 8 perguntas já respondidas; rascunho pronto em 09/12 em [38](38_calculadora_v9_bianca.md) §4; não enviado, o envio é do usuário; depende da T155; **16/12:** a confirmação do Caio (Calculadora como referência de frequência) foi resolvida pelo usuário, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) D61; sobram as perguntas à Bianca, sem bloquear).
- [x] **T153** Frequência real de coleta no S360: horas de troca por tipo de compartimento e família (`als_60_frequencia_real`, somente leitura; **código e testes prontos em 09/12/2026**, pacote `als_kpi_frequencia_real`; BACKLOG done; falta o Rafael rodar no Fabric e trazer `saida/frequencia_real/`).
- [x] **T154** De-para da família da Calculadora com `familia_equipamento_id` por código do modelo e tipos de compartimento (09/12 código; **fechada em 16/12** com a 1ª rodada da T153: 21 de 22 famílias, 17 alta, 3 média, 1 baixa, 1 sem correspondência; 36 ids com janela no churn, levadas ao Fabric no parâmetro `janelas_familia` do `als_60_aderencia_hierarquica`; D63; [38](38_calculadora_v9_bianca.md) §3.1).
- [x] **T155** Calculadora v8 × v9 por compartimento: corrigir o 38 §1 e travar o efeito sem a Escavadeira (−27,0%) (08/12; `specs/calculadora_diff_v8_v9.csv`, `diff_versoes()`, `tests/test_calculadora.py`; [38](38_calculadora_v9_bianca.md) §1 e §4).
- [x] **T156** Sazonalidade por segmento no consumo real, cruzada com os meses de uso da Calculadora (insumo da T141) (09/12; só Cana é fortemente sazonal; não concordam em Grãos; `src/features/sazonalidade.py`, `specs/sazonalidade_*.csv`; [37](37_reuniao_churn_aderencia_2026-12-02.md) §12).
- [x] **T157** Relatórios com data e hora no nome e limpeza dos antigos (cópia manual para o SharePoint) (09/12; 4 nomes fixos + 4 cópias `_AAAA-MM-DD_HHMM`, `src/serving/arquivar_relatorios.py`; [29](29_plano_vigente_entrega_03-12.md) §D.4). Falta ver rodando no diário do Fabric. **17/12:** visto no Fabric (saída de 16/12 07:04 com os 4 nomes fixos e as 4 cópias com data; [31](31_notebooks_sem_semantico_e_pipelines.md) §4).
- [x] **T158** Realizado de out/26 × planilha do Bahia (17/12; a planilha conta amostras finalizadas no Brasil e bate com erro de 0,2–1,2%; o relatório conta pela data de coleta; [43](43_reuniao_validacao_2026-12-14.md) §2).
- [x] **T159** Unidade dentro do cliente (17/12; 296 clientes com mais de uma unidade somam 54,8% das amostras; Gold `als_fc_unidades`; [43](43_reuniao_validacao_2026-12-14.md) §3). Falta o filtro no relatório (recolagem).
- [x] **T160** Por que erramos (17/12; o gráfico era potencial atingido; índice sazonal só em Sugar cane e Power Plants baixa o erro de 22,2% para 18,2%; `src/serving/diagnostico_erro.py`; [43](43_reuniao_validacao_2026-12-14.md) §4).
- [x] **T161** Segmento pelo plano de análise (17/12; cobre só 7,6% de Lubricants e sem segmento; Gold `als_fc_plano_segmento`; [43](43_reuniao_validacao_2026-12-14.md) §5).
- [x] **T162** Máquinas a reativar (17/12; 95.709 máquinas em 2.382 clientes, ~191 mil amostras/ano; Gold `als_fc_maquinas_reativar`; [43](43_reuniao_validacao_2026-12-14.md) §6). Falta a página no relatório.
- [x] **T163** KPIs de resultado (17/12; linha de base de 01/12 na Gold `als_fc_kpis_resultado`; [43](43_reuniao_validacao_2026-12-14.md) §7).
- [ ] **T164** Envio pelo conector Microsoft 365 (17/12; lê mas não envia: falta consentimento do administrador para `ChatMessage.Send`; [43](43_reuniao_validacao_2026-12-14.md) §8).
- [x] **T165** Recolagem do `als_kpi_mensal` (84 células) e do `als_kpi_diario` (57) com unidade, máquinas a reativar e KPIs; sazonalidade só em Sugar cane e Power Plants a partir de 01/01; regra de reativar em produção antes da validação (17/12; [43](43_reuniao_validacao_2026-12-14.md) §10, D68)

#### T33: pré-consultas, linha de base local (02/12/2026) — execução no Fabric pendente

**Estado.** A T31 segue `blocked`: nenhum notebook `als_*` foi publicado (a API recusa a criação com 403 FeatureNotAvailable) e nada foi executado no Fabric. Como a T33 pede execução nos notebooks publicados, **o item de CU/latência da Fase 5 continua aberto** e a janela da F8 abaixo é só estimativa local. Nada foi publicado nem gravado no Fabric.

**Medido localmente** (DuckDB sobre `data/serving/*.parquet`, saídas reais da T29, as 4 pré-consultas de `src/serving/consultas.py` como temp views `v_als_*`; mediana de 5 execuções, 1 processo, CPU local de 12 lógicas; proxy tempo de parede, não CU):

| Consulta | Linhas | Mediana (s) | Máx. (s) |
|---|---|---|---|
| dashboard_forecast (`forecast_consumo`, 247.920 linhas de origem) | 247.920 | 3,67 | 4,71 |
| dashboard_alertas (203 linhas) | 203 | 0,02 | 0,37 |
| resumo_entidade (`pct_achieved` 5.662 × agregado do forecast) | 5.662 | 0,17 | 0,34 |
| consumo_segmento_mes | 1.556 | 0,39 | 0,70 |

Total das 4 consultas ≈ 4,3 s; quase tudo é a materialização das 247.920 linhas do `dashboard_forecast` no cliente, não o SQL em si. Os testes de equivalência pandas × DuckDB seguem em `tests/test_serving.py` (T32).

**Janela estimada para a F8 (provisória).** Com o proxy tempo × núcleos (CU-s ≈ s de parede num notebook Python de 2 vCores, como na T22), as pré-consultas custam ≈ 5–10 CU-s por execução; mesmo com fator 10 de folga para leitura de Files no OneLake e partida da sessão (a medir), ficam abaixo de 2 min e ≈ 100 CU-s, desprezíveis frente ao forecast mensal (≈ 150–1.000 CU-s, T22). A estimativa da T22 (15–20 min por execução mensal) não muda.

**Para fechar a T33 (depende da T31).** (1) Rafael cola/executa `als_50`/`als_51` e anota o tempo de cada célula; (2) Caio lê o CU da execução no Capacity Metrics (docs_fabric/18 passo 9); (3) comparar contagens e somas com a tabela acima; (4) então marcar `[x]` aqui e o item de CU/latência da Fase 5.

#### FinOps: custo × acurácia por modelo (T22, 27/10/2026)

**Método.** `scripts/finops_modelos.py` lê só `base/base_cliente_mes.parquet` (T14, local, sem tocar o Fabric) e roda o KPI 1 no nível cliente: 1.996 clientes com consumo nos últimos 12 meses, série mensal de 2015-01 a 2026-08, h = 3, 3 origens móveis. Cada modelo roda em 400 séries (recorte determinístico por hash do id) com 1 núcleo; o custo é extrapolado linearmente para as 1.996 séries. O `ml_global` foi medido também com 800 séries: 0,0485 vs 0,0468 s por série-origem, então a escala é linear. Resultado bruto em `<dados>/finops/custos.json`.

**Métrica usada: proxy, não a de capacidade do Fabric.** Não houve acesso ao Capacity Metrics App nesta execução. Proxy = tempo de parede × vCores; CU-s = vCore-s ÷ 2 (1 CU = 2 vCores no Spark do Fabric). Para um notebook Python de 2 vCores (mínimo), CU-s ≈ segundos de parede. Premissas a confirmar com a métrica real na F8: (a) a CPU local (12 lógicas, Python 3.14) é parecida com a do nó do Fabric; (b) o notebook Python de 2 vCores fatura 1 CU. O número vale como ordem de grandeza.

| Modelo | s/série-origem | CU-s por origem (1.996 séries) | CU-s backtest 12 origens | WAPE (recorte 400, h 1–3, 3 origens) | Viés | Cobertura p10–p90 |
|---|---|---|---|---|---|---|
| ingenuo_sazonal | 0,0034 | 7 | 82 | 0,516 | −9,6% | n/a |
| media_movel_3 | 0,0024 | 5 | 57 | 0,347 | −15,3% | n/a |
| media_movel_12 | 0,0020 | 4 | 49 | 0,410 | −15,9% | n/a |
| ETS | 0,312 | 622 | 7.470 | 0,350 | −5,1% | n/a |
| Theta | 0,026 | 52 | 623 | 0,334 | −6,6% | n/a |
| Croston | 0,0019 | 4 | 45 | 0,498 | −23,8% | n/a |
| SBA | 0,0019 | 4 | 46 | 0,515 | −27,6% | n/a |
| TSB | 0,0021 | 4 | 50 | 0,452 | −22,7% | n/a |
| ML global (LightGBM, 3 quantis) | 0,048 | 97 | 1.161 | 0,329 | −13,0% | 0,82 |

Leitura custo × acurácia (WAPE do recorte, só para ordenar; os números oficiais por nível e segmento são da T15/T19):
- A `media_movel_3` já fica em 0,347 por ~5 CU-s por origem. Theta (0,334) e ML global (0,329) ganham 4–5% relativos de WAPE e custam 10× e 20× mais, ainda baratos em termos absolutos (1–2 min).
- ETS (0,350) custa 6× o Theta e não bate a média móvel de 3 meses nem o Theta neste recorte: é o modelo mais caro e sem ganho; candidato a sair, ou a rodar só em níveis agregados.
- Croston/SBA/TSB são quase de graça mas perdem para a média móvel nos clientes (WAPE 0,45–0,52); só fazem sentido no nível de compartimento/equipamento esparso (fora desta medição).
- O ML global é o único com intervalo (cobertura 0,82 vs 0,80 nominal) e o melhor WAPE; entrega a incerteza que os outros não dão.

**Execução completa.** Carga + grade mensal 17,8 s; gate G1 0,14 s; backtest de todos os 9 modelos em 400 séries × 3 origens: 462,6 s (ETS = 81%); comparação + G3: 0,25 s. O script inteiro, com as medições individuais, levou 1.075 s (≈ 18 min). Extrapolando para as 1.996 séries:

| Cenário (nível cliente, 1 núcleo) | Tempo ≈ CU-s (2 vCores) |
|---|---|
| Forecast de produção: 1 origem, todos os modelos | ≈ 797 s (13 min) |
| Forecast de produção: 1 origem, sem ETS | ≈ 175 s (3 min) |
| Forecast de produção só com Theta + ML global + média móvel 3 | ≈ 154 s (2,6 min) |
| Backtest completo (12 origens), todos os modelos | ≈ 9.560 s (2 h 40 min; ETS ≈ 2 h 04) |
| Backtest completo (12 origens), sem ETS | ≈ 2.100 s (35 min) |

**Janela estimada para o agendamento na F8.** Mensal, após o fechamento do mês e a atualização da tabela-base (T14, ≈ 20 s sobre o parquet; a leitura do SQL endpoint não foi medida aqui): reservar 15–20 min de notebook Python de 2 vCores para o forecast dos 3 níveis agregados de cliente com Theta + ML global + baseline (≈ 3 min medidos + folga para equipamento/compartimento, hoje fora da medição), ou ≈ 30 min se o ETS ficar. Isso é ≈ 150–1.000 CU-s por execução mensal, trivial perto de uma capacidade F2 (2 CU = 7.200 CU-s por hora). O backtest de revalidação (12 origens) é trimestral ou sob demanda: ≈ 35 min sem ETS, fora do horário de pico, para não disputar CU com relatórios.

**Limites.** (1) Só nível cliente: equipamento e compartimento têm ordens de grandeza a mais de séries (T15 usa amostra mod 100) e vão multiplicar o custo, em especial o ETS, que deve ficar fora desses níveis (paralelizar por `id` ou usar Theta/ML global). (2) WAPE do recorte de 400 séries oscila com a amostra (ML global 0,329 com 400 séries e 0,383 com 800): serve para o custo × acurácia relativo, não como resultado de T15. (3) Proxy local, a refazer com o Capacity Metrics App (ou `notebookutils`/Monitoring hub) numa execução real no Fabric. (4) O custo do MLflow, da gravação de tabelas e do SQL endpoint não entrou.


### Estimativa original de esforço (27/10; substituída pela §8)

| Fase | Tempo integral (dias) | 4–6 h/dia (dias úteis) |
|------|----------------------|------------------------|
| Fase 0 — Descoberta/auditoria | 3–4 | 6–8 |
| Fase 1 — Engenharia de dados | 4–6 | 8–12 |
| Fase 2 — KPI 1 consumo | 4–6 | 8–12 |
| Fase 3 — KPI 2 vendas | 4–6 | 8–12 |
| Fase 4 — Validação | 3–4 | 6–8 |
| Fase 5 — Entrega/handoff | 3–4 | 6–8 |
| **Total** | **~21–30 dias** | **~42–60 dias úteis (~8–12 semanas)** |

**Nota:** a estimativa não inclui a Fase 1b, a prototipagem comparativa de entregáveis nem a Fase 5b (desenvolvimento no Fabric via notebooks, 11 tarefas T26–T36, ainda sem estimativa de dias); revisar o prazo.

**Premissas:**
- Acesso ao lakehouse (S360 espelhado, ERP, Zoho) liberado no início.
- Histórico de amostras desde 2022 e faturamento disponíveis; ≥ 12 meses para backtesting.
- Dicionário de dados entregue; chave de equipamento confirmada.
- Capacidade F8 disponível sem competir com o agente.
- Entrega por protótipos comparáveis; a escolha do cliente define o escopo final.

**Riscos que elevam o prazo:**
- Descoberta de dados difícil (sem dicionário, chaves ambíguas, horímetro sujo).
- Histórico fino ou sazonalidade mal documentada por segmento.
- Entrega exigir API real-time em vez de semântico.
- FinOps: necessidade de otimizar/reduzir modelo por custo.

### Hipóteses e descobertas

Em vez de perguntas ao cliente, o que estava em aberto virou **hipótese a testar por protótipo** (H1–H4) ou **descoberta por dados** (R1–R7). Ver [13](13_revisao_alinhamento_reuniao_2026-10-21.md).

Ainda sem resposta: meta de MAPE, cadência semanal obrigatória, hierarquia matriz/filial do Zoho e janela de CU na F8.

**Teste pré-existente falhando (não vem da T22):** `python -m pytest` → 177 passed, 1 failed (`tests/test_comparacao.py::test_g3_oraculo_bate_baselines_e_tem_cobertura`): `tabela_comparativa` devolve `cobertura` = 0 (não NaN) para modelos sem intervalo quando o oráculo tem `yhat_lo/yhat_hi`, o mesmo achado de `resumir` registrado em [12](12_plano_trabalho_esboco.md) (T11). Ao ler a cobertura, usar só o `ml_global`. Correção fica para o dono do `harness`/`comparacao` (T15/T19).
