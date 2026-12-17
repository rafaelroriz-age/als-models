# Estrutura do Projeto: do conhecimento aos entregáveis

> Ordem de trabalho: **entender → validar → construir → empacotar**. Notebooks são só laboratório; os 4 ativos finais saem de código promovido para `src/` (ver [06](06_plano_execucao.md) e [09](09_conexao_e_consumo_fabric.md)).

## 1. Mapa: o que precisamos saber → onde fica → vira qual entregável

| # | Insumo | Onde vive (repo) | Fonte atual | Vira entregável |
|---|--------|------------------|-------------|-----------------|
| 1 | Origens de dados (schemas Fabric) | `specs/01_origens_dados.md` + [08](08_dicionario_de_dados.md) | Fase 0 (probe SQL endpoint) | Contrato de schema (G0) |
| 2 | KPIs e objetivos | `specs/02_kpis_objetivos.md` | [03](03_requisitos.md), [05](05_criterios_sucesso.md) | Metas dos modelos e do backtest |
| 3 | Regras de negócio | `specs/03_regras_negocio.md` | Calculadora, Customer Status, Forecast 27 | Funções em `src/features/` |
| 4 | Plano de testes | `specs/04_plano_testes.md` | [05](05_criterios_sucesso.md) | Suíte `tests/` (pytest) |
| 5 | Notebooks de validação | `notebooks/00_validacao/` | Fase 0 | Expectations em `src/gates/` |
| 6 | Notebooks de pré-processamento | `notebooks/10_preprocessamento/` | Fase 1 | **Entregável 1** pipeline (`src/pipeline/`) |
| 7 | Modelos | `notebooks/20_kpi1_consumo/`, `30_kpi2_vendas/` | Fases 2-3 | **Entregável 2** modelos MLflow (`src/models/`) |
| 8 | Gateways de validação | `src/gates/` | Great Expectations | Travas entre etapas (seção 3) |
| 9 | Backtest e snapshots | `notebooks/40_backtest/` | Fase 4 | **Entregável 4** (`src/backtest/`) |
| 10 | Exposição | `src/serving/` | Fase 5 | **Entregável 3** protótipos de entrega (HTML + SQL, semântico, MCP) |

Layout de pastas:

```
specs/        contratos e regras (fonte da verdade; sem código)
notebooks/    laboratório (00_validacao, 10_preprocessamento, 20_kpi1_consumo, 30_kpi2_vendas, 40_backtest)
src/          código promovido: pipeline/ features/ models/ gates/ backtest/ serving/
tests/        pytest (unit das regras, contrato de schema, leakage)
scripts/      fabric_probe.py (descoberta local); fabric_colar.py (pacote de colagem); extrair_relatorio.py e relatorio_rodada.py (relatórios HTML técnico e executivo a partir de data/resultados/, saída fora do git); **todo relatório HTML usa o layout padrão ALS** de `src/serving/layout_als.py` (cabeçalho fixo com logo, navegação por seções, cartões, capa de PDF; padrão extraído de `relatorio_entrada_producao.html`; só tema claro). Gráficos em Plotly pelo `src/serving/viz_als.py` (paleta e base da referência); relatório técnico em `src/serving/relatorio_html.py` e executivo com filtros em `src/serving/relatorio_executivo.py` (D37, T92); logo lido de `data/assets/logo_als.png` (fora do git) e embutido no pacote de colagem. Relatório novo chama `layout_als.pagina(titulo, corpo)`; teste em `tests/test_layout_als.py`
```

## 2. Regras de negócio já conhecidas (para `specs/03_regras_negocio.md`)

| ID | Regra | Status |
|----|-------|--------|
| RN-01 | Intervalo de coleta: motor 250h; hidráulico e transmissão 500h; arrefecimento 1000h; preventiva vs. meia preventiva | A validar |
| RN-02 | Consumo real = horas (horímetro) × meses trabalhados/ano ÷ intervalo, por compartimento | A validar |
| RN-03 | Recorrente: compras em ≥6 meses distintos dos últimos 12 **e** última compra <90 dias (sem redutor de 70%). Comprador de alto volume e poucas compras = não recorrente ativo | Confirmada (Diego, Keli); E/OU da última compra conferido nos dados (H4) |
| RN-04 | Churn: >6 meses sem compra. Reativado: volta após >1 ano | Churn: a validar. Reativados: fora do escopo da fase 1 |
| RN-05 | Alerta de queda: amostras do cliente caem >20% | Implementada em `src/features/alertas.py` (`alertar_queda`, T08). **Base de comparação: decisão pendente com o negócio** (Negócio, doc 12). Padrão adotado: `ano_anterior` (mesmo mês do ano anterior), com `mm3` e `mm12` disponíveis. Queda exatamente 20,0% não alerta; mês sem coleta fica NaN e não alerta |
| RN-06 | Compartimento churn: compartimento deixa de ser coletado dentro do intervalo esperado | Implementada em `src/features/alertas.py` (`compartimento_churn`, T08). Padrão adotado: churn se horas desde a última coleta > `fator` × `intervalo_h` (fator = 1,0, ou seja, mais que um intervalo). Ainda a validar com o negócio e depende de RN-01 e de leitura atual do horímetro |
| RN-06b | Churn por segmento e sazonalidade (37 R3/R4, T141): janela do segmento, pausa que o cliente já fez nos anos anteriores não é churn, "sem primeiro envio" separado | `src/features/churn_janela.py` (`calibrar_janelas`, `pausa_esperada`, `classificar`); no M4, `ParametrosChurn(sazonal=True)` no rótulo (padrão desligado). Proposta a validar; números no [37](37_reuniao_churn_aderencia_2026-12-02.md) §8 |
| RN-06c | Aderência hierárquica (37 R2, T143): compartimentos coletados nos 12 meses ÷ cadastrados, por equipamento, cliente, família e tipo; faixas parou/parcial/pleno; piloto nos 10 clientes de maior volume | `src/features/aderencia.py`; contrato `aderencia_hierarquica` (tabela `als_fc_aderencia_hierarquica`); medidas da pasta "Aderência" em `medidas.py`; notebook `als_60`. Proxy local; cadastro real roda no Fabric. [37](37_reuniao_churn_aderencia_2026-12-02.md) §9 |
| RN-06d | Família da Calculadora × `familia_equipamento_id` (T154, D63): código comercial do `modelo` (5080E, CH570, 310P) antes da palavra; pureza por id (alta ≥ 0,9, média ≥ 0,6; irmãs que o S360 não separa somam) e conferência dos tipos de compartimento; só de-para alto ou médio dá janela de churn (`12 − meses de uso + 3`, o bloco mais sazonal manda) | `src/features/calculadora.py` (`CODIGOS_FAMILIA`, `classificar_modelo`, `propor_de_para`, `conferir_compartimentos`); `scripts/gerar_familia_de_para.py` → `specs/familia_de_para.csv` e `specs/frequencia_coleta_familias.csv`; `src/models/churn.py` (`janelas_familia`); no Fabric, padrão do parâmetro `janelas_familia` do `als_60_aderencia_hierarquica` (`scripts/fabric_bundle.py`). 21 de 22 famílias, 36 ids com janela ([38](38_calculadora_v9_bianca.md) §3.1) |
| RN-07 | Potencial = benchmark de similares do mesmo segmento; % Achieved = realizado ÷ potencial | Sem fonte rastreável: valor colado no Customer Status, sem coluna no S360/Zoho. Proposta T05: frota ativa × taxa anual da família, calibrada por similares (T16). Ver doc 13 §3 |
| RN-08 | Inatividade do equipamento inferida por engenharia reversa: coluna de ativo do S360, intervalos entre coletas e vida útil por família/segmento (ex.: colhedora de cana ~7 anos). O horímetro é uma leitura por coleta, não série contínua | Proposta T05: ativo = `equipamento.ativo = 1` e coleta nos últimos 12 meses (recall de 88,9% no backtest); família e vida útil não melhoram a regra. Ver doc 13 §3 |
| RN-09 | Sazonalidade: Cana (parada nov-mar), MT (soja/milho/algodão), Indústria (mensal/bimestral), Locomotiva (semanal) | Parcial (item 7) |
| RN-10 | Cross-check: descontar faturado no mês (Protheus), pedidos pendentes e oportunidades ativas (Zoho). Hipótese a testar: oportunidades >80% somam ao forecast vs só descontam | Em teste por protótipo (H1) |
| RN-11 | Ticket médio R$ 1.950 e conversão 5% (out/2022) | **Defasado** (item 4). 08/12: R$ 97,50 por amostra, consistente com o medido no Protheus (R$ 81,5 a R$ 127); o KPI 2 não usa esses parâmetros ([38](38_calculadora_v9_bianca.md) §4) |
| RN-12 | Recorrência de amostras distinta da recorrência de faturamento (cliente compra e distribui a unidades/concessionárias que processam) | A descobrir nos dados (R6) |
| RN-13 | Calculadora cobre ~20–30 famílias (estimativa do Bahia) de >400 no S360 | Cobertura exata a descobrir (R2) |
| RN-14 | Taxa de retorno kit→amostra (histórico informal ~70–80%) como elo venda→consumo | A derivar dos dados (R4) |
| RN-15 | Potencial é sobre a frota conhecida (cadastrada + benchmark); não inclui filiais não cadastradas | Nova (Keli, Diego, 21/10) |
| RN-16 | Amostra avulsa (sem equipamento): identificar e limpar no pré-processamento; tratamento adicional é descoberta futura | Definida (D9) |
| RN-17 | Faturamento e EBIT são targets separados. Receita como venda de kit vs análise processada: testar ambas | Em teste por protótipo (H2) |

## 3. Gateways de validação de dados

> **12/11/2026 (D25):** os gates estão implementados em pandas + pytest (`src/gates/`, `src/serving/contrato.py`) e rodam dentro dos notebooks `als_*`; o resultado aparece no relatório (apêndice técnico), não numa tabela `dq_resultados` (sem tabela permanente, D13). Great Expectations ficou fora.

Cada gate é um conjunto de expectations (Great Expectations) que **bloqueia** a etapa seguinte e grava o resultado em `dq_resultados`. Falha crítica interrompe o pipeline; falha de aviso só registra.

| Gate | Entre | Verifica (exemplos) | Falha =  |
|------|-------|---------------------|----------|
| G0 | Fabric → pipeline | Tabelas e colunas esperadas existem, tipos, frescor da última carga | Bloqueia |
| G1 | Bronze/Silver → limpo | Raiz CNPJ e ERP ID não nulos; ID de equipamento único; sem duplicatas de amostra; datas plausíveis; horímetro não decrescente e sem saltos absurdos | Bloqueia (chaves), aviso (outliers) |
| G2 | Limpo → features | Joins sem explosão de linhas; cobertura de cliente S360↔ERP; **sem vazamento** (toda feature usa só dados ≤ data_ref) | Bloqueia |
| G3 | Features → modelo | Treino/teste separados por tempo; modelo bate baseline (ingênuo sazonal e regra da planilha) no backtest | Bloqueia promoção |
| G4 | Modelo → saída | p10 ≤ p50 ≤ p90; sem negativos; sem NaN; cross-check não gera total negativo; contrato (entidade, data_ref, período) completo | Bloqueia publicação |
| G5 | Saída → consumo | Calibração do intervalo (cobertura ≈ declarada); CU medido na F8 dentro do orçamento | Aviso / bloqueia |

### 3.1 Contrato implementado em `src/gates/checks.py` (T06)

Pandas puro, sem acesso ao Fabric; cada função devolve `list[dict]` com `gate, checagem, alvo, ok, detalhe` (grava em `dq_resultados`). Testes: `tests/test_gates.py` (30 casos: um válido e um que falha por verificação).

| Função | Entrada | Regras (falha quando) |
|---|---|---|
| `avaliar_g0(perfis, hoje)` | lista de perfis `{tabela, n_linhas, nulos_pct{col}, datas{col:(min,max)}}` | tabela de `CHAVES_OBRIGATORIAS` sem perfil; `n_linhas == 0`; `% nulos` da chave > limite (ou coluna sem perfil); data mín < 2010-01-01 ou máx > hoje+1 dia (ou ilegível) |
| `avaliar_g1(base, chave, valor)` | tabela entidade × mês (`periodo` = `Timestamp` do 1º dia) | chave duplicada; `valor` negativo; `valor` nulo; mês faltando dentro do intervalo de uma entidade |
| `avaliar_g1_limpo(df, chaves_nao_nulas, unico, datas, hoje)` | tabela limpa | nulo em qualquer chave obrigatória; duplicatas em `unico`; datas < 2010-01-01 ou > hoje+1 dia; coluna ausente conta como falha |
| `cobertura_join(esq, dir, chave, minimo_pct=90)` | duas tabelas com a coluna-chave | % de `esq[chave]` não nulo presente em `dir[chave]` < `minimo_pct` (esquerda vazia = 0%) |

`minimo_pct` e os limites de nulos são provisórios até a T03 medir as taxas reais de casamento. Pendentes (não cobertos aqui): frescor da carga, tipos de coluna, horímetro não decrescente/saltos (G1 aviso), G2–G5.

### 3.2 Tabela-base entidade × mês (T14, 2026-10-27)

Notebook `notebooks/10_preprocessamento/10_base_amostras.py`, com a lógica testada em `src/features/base.py` (`tests/test_base.py`, 10 casos). Ele lê o LakehouseOel em modo somente leitura, com 8 consultas SELECT agregadas no endpoint, e o cache fica em `<dados>/base/bruto/`. Saídas em `data/base/`, fora do git:

| Arquivo | Conteúdo |
|---|---|
| `base_cliente_mes.parquet` | 482.744 linhas, 7.424 entidades, de 2010-01 a 2026-09 (último mês completo). Colunas: `amostras` (alvo do KPI 1, sem avulsas), `avulsas`, `faturamento`, `faturamento_servico` (CFOP x933), `oport_abertas_n/valor/valor_ponderado`, `oport_ganhas_n/valor`, `oport_perdidas_n`, `tem_*`, `segmento` (moda Zoho, 2.689 entidades) |
| `base_equipamento_mes.parquet` | 2.681.891 linhas esparsas, uma por equipamento × mês com coleta. 619.270 equipamentos, `amostras` e `compartimentos` por linha; a entidade é a do cliente que mais coletou (4 equipamentos têm mais de uma) |
| `mapa_s360.parquet`, `mapa_protheus.parquet` | ponte `cliente_id` → entidade e `cod_cliente` → entidade, com a regra usada em cada linha |
| `relatorio.json` | descartes, cobertura e as 24 checagens G1 |

**Entidade = raiz do CNPJ** (8 dígitos, via Zoho `accounts.cnpj`). A ponte foi descoberta nos dados e substitui a hipótese "`codigo_legado` = ERP ID" da §2 do [14](14_fase0_engenharia_reversa_e_base_de_codigo.md):
- S360 `cliente.id_cigam`/`codigo_legado` = Zoho `erp_id`, que guarda o código legado CIGAM (`192936`) ou o código Protheus (`A63989`);
- Protheus `notassaida.cod_cliente` = Zoho `erp_id` no formato `A99999`, **ou o sufixo do nome da conta** (`"RUMO - MALHA NORTE - SAO PAULO/SP - A19079"`, às vezes com a loja, `A5680901`). O `id_protheus` do Zoho está 100% nulo;
- o Protheus sem código no Zoho cai na razão social: `contasreceber.nome_cliente` = Zoho `razao_social`, normalizada (sem acento, pontuação e sufixo societário). O casamento só é aceito quando o nome aponta para uma única entidade;
- sem ponte, a entidade fica `s360:<id>`, `protheus:<cod>` (S360 e Protheus com o mesmo código `A99999` caem juntos) ou `zoho:<id>`, este para conta sem CNPJ válido.

**Cobertura de join:**

| Ponte | Chaves com ponte | Peso coberto | Por regra (% do peso) |
|---|---|---|---|
| S360 cliente → Zoho | 5.400/8.567 clientes com amostra (63,0%) | **93,0% das amostras** | `zoho_erp` 93,0; `protheus_direto` 0,01; sem ponte 7,0 |
| Protheus → entidade | 2.573/2.822 códigos (91,2%) | **87,7% do faturamento** | `zoho` 41,4; `nome_zoho` 46,3; `s360` 0,07; sem ponte 12,3 |

Na janela comum (2024-08 a 2026-09), 80,0% das amostras estão em entidades com faturamento e 82,9% do faturamento em entidades com amostras. São 1.315 entidades com as duas fontes. Só código ou só nome não bastam: o casamento direto `cod_cliente` ↔ `erp_id` cobre 12,5% do faturamento, e a razão social sozinha, 50,8%.

**Amostras descartadas** (8.665.715 linhas brutas):

| Motivo | Linhas | Regra |
|---|---|---|
| sem data de coleta **e** de entrada no laboratório | 1.905.116 | não consumida: 1,80 mi têm `status_amostra = 1`, sem coleta nem entrada (pré-registro/kit não usado, **hipótese a confirmar**) |
| data fora de 2010-01-01..hoje | 1.549 | anos 1, 19, 201, 2115... quando a entrada também é implausível |
| mês corrente (2026-10, incompleto) | 56.100 | fora da base até fechar o mês |
| `id` duplicado | 143 | mantida uma |
| `excluido = 1` | 60 | — |
| cliente inexistente no cadastro | 13 | — |
| **avulsas (D9)** | **235.995** | sem compartimento ou com compartimento/equipamento inexistente: ficam fora de `amostras` e só são contadas em `avulsas` |
| mantidas em `amostras` | **6.466.739** | 328.794 delas datadas pela entrada no laboratório (coleta nula/implausível) |

**Faturamento:** Protheus `silver_protheus.notassaida` desde 2024-08. Ficam de fora R$ 6,33 mi de CFOP x554 (remessa de ativo), x557 (uso e consumo) e x922 (simples faturamento de entrega futura, que reaparece em x116/x117). Sobram R$ 179,1 mi até 2026-09; na base entram R$ 176,7 mi, porque 2026-10 está incompleto. Antes do 1º mês de cada fonte (faturamento 2024-08, oportunidades 2024-01) as colunas são **NaN, não zero**. O CFOP x949 ("outra saída", R$ 54 mi) continua dentro e deve ser examinado na T17.

**Oportunidades:** `silver_zoho.deals` por `conta_id` → conta Zoho → entidade. Todas as contas casaram. Ganhas e perdidas vão pelo mês do fechamento real; abertas, pelo previsto. O valor ponderado usa `probabilidade/100`. Os deals vêm em `moeda = USD`, e `Closed Won` soma US$ 1,2 bi contra R$ 179 mi faturados: o campo `valor` não é comparável ao faturamento sem validação (T18).

**G1 (22/24):** passam as checagens de chave única, ausência de negativos, ausência de nulos e meses contínuos em `amostras`, `faturamento` e `oport_ganhas_valor`, cada uma na janela da sua fonte. Passam também as chaves sem nulos e sem duplicatas dos mapas e da tabela de equipamento, e as datas no intervalo. **Falham as duas `cobertura_join` com mínimo de 90%**, medidas em linhas agregadas: S360 → ponte 86,1% e Protheus → ponte 89,7%. A cobertura ponderada (93,0% das amostras e 87,7% do faturamento) é a medida a usar.

**Limites e próximos passos:** a base de compartimento × mês não foi gerada (5,5 mi linhas esparsas); a T15 pode derivá-la com a mesma consulta trocando o nível. Faltam a confirmação do significado de `status_amostra = 1` com o time do S360, a lista de intercompany (ex.: `A58483` ALS Tribology, R$ 0,92 mi) e o resíduo de 12,3% do faturamento sem ponte, cujo maior código é `ZOAG81`, com R$ 3,99 mi e sem nome no `contasreceber`.

> **T130 (02/12/2026):** `resumo_cliente` ganhou a classe `zerado`, as ações `queda_12m` e `zerado` e `contar_acoes` (com ação = sem inativos e sem parados > 6 meses). Regras no docstring de `src/serving/resumo_cliente.py`.

### 3.3 Contrato das saídas (T28, 2026-10-28)

Implementado em `src/serving/contrato.py` (`CONTRATOS`, `validar`, `validar_todas`, `aprovado`, `esquema_markdown`), testado em `tests/test_contrato.py` (21 casos). Regra da Fase 5b ([09](09_conexao_e_consumo_fabric.md) §0): **sem tabela permanente**. Cada saída existe como temp view Spark `v_als_*` (só na sessão do notebook) e como parquet em `Files/als_oilmodel/saida/`, que o dashboard (a) e o semântico (b, Import) leem. Uma `data_corte` por arquivo (a última rodada); o histórico de rodadas fica no snapshot (`src/backtest/snapshot.py`).

| Saída | Pré-consulta | Arquivo em `saida/` | Chave | Granularidade |
|---|---|---|---|---|
| Forecast de consumo (Real p10/p50/p90, realizado, Potencial) | `v_als_forecast_consumo` | `forecast_consumo.parquet` | nivel, entidade_id, granularidade, periodo, data_corte | segmento/cliente/equipamento × mês ou semana, histórico + horizonte |
| % Achieved (D6) | `v_als_pct_achieved` | `pct_achieved.parquet` | nivel, entidade_id, data_corte | entidade × corte (12 meses) |
| Alertas de queda >20% e churn de compartimento | `v_als_alertas` | `alertas.parquet` | tipo, entidade_id, periodo, detalhe | um alerta aberto |
| Forecast de vendas (6 componentes, faturamento e EBIT) | `v_als_forecast_vendas` | `forecast_vendas.parquet` | nivel, entidade_id, data_corte, periodo | total/segmento/cliente × mês projetado |
| Métricas de backtest | `v_als_backtest_metricas` | `backtest_metricas.parquet` | kpi, modelo, nivel, segmento, horizonte, data_corte | modelo × nível × segmento × horizonte |
| Resumo por cliente (T72, Gold `als_fc_resumo_cliente`) | `v_als_resumo_cliente` | `resumo_cliente.parquet` | cliente_id, data_corte | cliente × corte (tabela larga do Data Agent) |
| Laboratório e país por cliente (T53, Gold `als_fc_mix_laboratorio`) | `v_als_mix_laboratorio` | `mix_laboratorio.parquet` | cliente_id, laboratorio_id, data_corte | cliente × laboratório, 12 meses antes do corte |
| Acompanhamento diário (T81, Gold `als_fc_acompanhamento_diario`; fora de `CONTRATOS`, em `CONTRATOS_ACOMPANHAMENTO`) | `v_als_acompanhamento_diario` | `acompanhamento_diario.parquet` | nivel, entidade_id, periodo, data_leitura | total/segmento/cliente × mês corrente × dia de leitura |

**Validação (G4/G5):** `validar(nome, df)` devolve `list[dict]` no formato dos gates (`dq_resultados`). G4 bloqueia a publicação: colunas exatas, tipos (`str/int/float/date`), nulos só nas colunas anuláveis, domínios (nível, granularidade, tipo de alerta), chave única, não negativos, `p10 ≤ p50 ≤ p90` (e `potencial_p10 ≤ potencial ≤ potencial_p90`; EBIT idem) com os três preenchidos juntos, `realizado` só antes do corte e previsão só a partir dele, horizonte futuro sem buracos, uma `data_corte`. Regras por saída: `pct_achieved = realizado_12m ÷ potencial_12m` (nulo se potencial ≤ 0); queda com `variacao_pct > 0,20` e churn com horas > intervalo e sem variação; vendas com total (recorrente + não recorrente + novos + reativados − churn) ≥ 0, `periodo > data_corte`, 1º dia do mês. G5 avisa (não bloqueia) quando a `cobertura` do backtest foge mais de 10 pp dos 80% declarados do intervalo p10–p90; `aprovado(res, bloqueantes=("G4","G5"))` o torna bloqueante.

**Resumo por cliente (T72, 24/11/2026).** `src/serving/resumo_cliente.py` (`montar`) monta a tabela larga a partir do nível cliente de `forecast_consumo`, `pct_achieved` e `alertas`, mais o laboratório principal (`mix_laboratorio`) e as colunas reservadas para churn (M4, T76) e frascos (M6, T77), que ficam nulas até esses modelos existirem. Gerada em `dev.gerar` (entra no G4 e na Gold como `als_fc_resumo_cliente`, append por `data_corte`). Regras: faixas de 3 e 12 meses = soma dos p10/p90 mensais (conservadora); classe = recorrência das amostras (`regras.classificar_clientes` com valor = amostras, no dia anterior ao corte); ação sugerida = primeira regra que vale entre sem envio → queda > 20% → parado há mais de 6 meses (classe `churn`) → risco de churn alto (≥ 50%) → abaixo de 50% do potencial → previsão 3m mais de 20% abaixo do ano anterior → manter acompanhamento; frase de explicação com todo número comparado (ano anterior, potencial ou base do alerta), sem valor vazio. G4 específico: % = realizado ÷ potencial, probabilidade em [0,1], faixa preenchida quando há probabilidade, frase sem `nan`. Na referência local (`data/serving`, corte out/26, ingênuo sazonal, sem potencial): 5.629 clientes; 3.954 `churn` (parados há > 6 meses dentro da janela de 36 meses), 767 não recorrentes ativos, 722 recorrentes, 148 novos, 38 reativados; 203 com alerta de queda. Testes: `tests/test_resumo_cliente.py` (8).

**Forecast de vendas e relatórios finais (T60, T86–T90, 25/11/2026).**
- **Forecast de vendas:** `src/pipeline/forecast_vendas.py` (`gerar`, `prever`, `backtest`, `faixa`), chamado por `vendas.montar(h_forecast=12)`.
- **Leitor:** `src/serving/leitor_gold.py` (ex-`leitor_semantico`; `ler`: Gold → parquet; só a última rodada; desde 30/11, D40, sem `evaluate_dax`).
- **Relatórios de vendas:** `src/serving/relatorio_vendas.py` (R3 `vendas_executivo.html`, com seletor de segmento e país; R4 `vendas_tecnico.html`).
- **Faturado no mês:** `vendas.sql_faturado_mes`.
- **Onde ficam os 4 HTML:** em `saida/relatorios/`. Quem grava: o `als_kpi_completo` (`consumo_*`), o `als_kpi_vendas` (`vendas_*`) e o `als_kpi_diario`, que regrava todos (o reframe dos semânticos saiu em 30/11, D40). O R1 ganhou o filtro de país.

**Camada de medidas (T98–T101, D40, 30/11/2026).** Sem semânticos, as 70 medidas DAX viraram `src/serving/medidas.py`: `CATALOGO` com os mesmos nomes, pastas e formatos de `semantico/gerar.py` (`MEDIDAS`), e `consumo(t)`, `vendas(t)` e `diario(acomp)` devolvendo a tabela longa `kpi, pasta, medida, formato, recorte, recorte_valor, periodo, valor` + `data_corte` (ou `data_leitura`, `data_corte_previsao`). Recortes: total, segmento, país, laboratório, classe; `periodo` vazio = todos os meses. Regras do DAX: última rodada; consumo no nível segmento e granularidade mês; vendas no nível total (segmento no recorte por segmento); quantil só com uma linha; backtest ponderado por `n`; BLANK = vazio (`dividir`, `_mais`, `_menos`). Contratos `medidas_consumo`, `medidas_vendas` (`data_corte`) e `medidas_diario` (`data_leitura`) em `contrato.CONTRATOS_MEDIDAS`; Gold `als_fc_medidas_*`. `src/serving/verificar_gold.py`: `verificar(spark, schema, grupos)` (tabelas, colunas, linhas, rodada; `backtest_metricas` opcional) e `conferir(spark, schema)` (12 medidas-chave × SELECT independente; BLANK = 0). Testes: `tests/test_medidas.py` (4) e `tests/test_verificar_gold.py` (3, Spark simulado em SQLite).

**País e laboratório (T53, 25/11/2026).** O país vem do `operacao_id` do S360: o do laboratório; sem laboratório, o da amostra; sem amostra no período, o do cadastro do cliente. O `time_zone` não serve ([27](27_investigacao_paises.md) §5).
- **Leitura:** `src/pipeline/dev.py` lê `amostra.operacao_id`, `cliente.operacao_id`/`currency` e a nova `v_als_src_laboratorio` (`id, nome, operacao_id`). A `v_als_amostras_mes` ganha a coluna `operacao`.
- **Mapas:** `src/pipeline/laboratorio.py` tem `PAIS_OPERACAO`, `LABS_PRINCIPAIS` (8 da D21; os 4 do Brasil — 1, 11, 10 e 15 — a confirmar com o Caio), `tabela_laboratorios`, `mix_laboratorio(..., labs=)` (nome, país, grupo_lab, lab_principal) e `atributos_cliente` (país, moeda, laboratório principal).
- **Saídas:** o `resumo_cliente` ganha `laboratorio_principal_nome`, `grupo_lab`, `pais` e `moeda`. O mix virou saída do contrato (`mix_laboratorio`, com `data_corte`, gravado na Gold). A `dim_cliente` ganha `pais` e `moeda`, que filtram os dois semânticos (as medidas passam ao nível cliente com filtro em `dim_cliente`). O `als_consumo` ganha a fato `mix_laboratorio` com as medidas "Amostras 12m por laboratório" e "Clientes no laboratório". Teste com 2 países: `tests/test_dev.py::test_pais_e_laboratorio_de_dois_paises`.

**Acompanhamento diário (T81, 24/11/2026, D34).** `src/pipeline/acompanhamento.py` (`janela_diaria`, `sql_previsao_mes`, `previsao_do_mes`, `acompanhamento_diario`, `gravar_diario`) e o notebook `notebooks/50_dev/als_56_diario.py` (pacote `als_kpi_diario`, `scripts/fabric_bundle.py::construir_diario`). Sem modelo: lê só o mês da leitura (padrão: ontem; no dia 1 fecha o mês anterior inteiro), monta a série com `dev.series_mensais` e compara com a previsão do mês inteiro da última rodada mensal que previu o mês (Gold `als_fc_forecast_consumo` com `schema_gold`, senão o parquet). Colunas: realizado do mês, p10/p50/p90 do mês, `fracao_esperada` = (dias decorridos − `dias_defasagem`) ÷ dias do mês, `esperado_ate_hoje`, `pct_previsto` (realizado ÷ p50), `pct_ritmo` (realizado ÷ esperado), `projecao_mes` e `situacao` (projeção contra p10–p90). Total = soma dos segmentos (faixa somada, conservadora). Alertas só no cliente com p50 do mês ≥ 50: `sem_envio_no_mes` (até 1 amostra, depois da metade do mês) e `queda_no_mes` (ritmo > 20% abaixo, depois de 1/3 do mês). Churn fica no mensal (M4). G4 específico: % = realizado ÷ p50, fração em [0,1], período = mês da leitura, uma `data_leitura`, `sem_previsao` ⇔ p50 vazio. Gold: `Contrato.coluna_particao = "data_leitura"` faz o `gold.especificar` gerar `replaceWhere data_leitura = DATE'…'`. Testes: `tests/test_acompanhamento.py` (13) e `tests/test_fabric_colar.py`. **T104 (01/12, D41):** `sql_atraso_amostra` (atraso coleta → entrada no laboratório, 12 meses de coletas maduras), `curva_atraso` (G(x), x = 0..90, relativa a 90 dias) e `fracao_chegada_mes` (coleta uniforme; a amostra do dia c entrou se atraso ≤ leitura − c). `acompanhamento_diario(..., curva_atraso=)` usa essa fração no `fracao_esperada`, no esperado, no ritmo e na projeção; alertas liberados por tempo e com `esperado_ate_hoje ≥ ESPERADO_MIN_ALERTA` (50 × 1/3). O notebook (etapa D2) lê a curva e imprime a fração do dia. +5 testes (18 no arquivo). **T105 (01/12, D42):** `acompanhamento.gravar_snapshot(..., gerado_em=)` grava a data de geração; `erro_snapshots` devolve `gerado_em` e `retroativo` (gerado > corte + `RETROATIVO_DIAS` = 7; snapshot antigo usa a data do arquivo). `relatorio._extras` tira o "Como acertamos" do resumo se for retroativo (`erro_snap_retro`) ou se o mês avaliado tiver menos de `FRACAO_ACERTO` (1/1,05) lançado (`erro_snap_pendente`); `relatorio_texto.cuidados` explica. `relatorio.da_rodada` descarta o `forecast_vendas` de corte diferente do `forecast_consumo` em `als_51_views_saida` e `relatorio_saidas`. Testes: `tests/test_t105_rodada_e_acerto.py` (6).

**Funil do `sem_segmento` (T48, 24/11/2026).** `src/pipeline/segmento.py`: `segmento_atual` (mesmo rótulo do `dev.series_mensais`), `classificar_causas` (uma causa por cliente sem segmento: C1 sem conta Zoho → C4 conflito entre contas → C3 texto fora da lista, ex. "N/A" → C2 vazio/traço; C5 sobrepõe quando outra fonte traz segmento da lista, com a causa do Zoho em `causa_zoho`), `funil` (por causa, top 10/50/100/144, classe, causa × fonte) e `concordancia` (Zoho × Customer Status). Rodar local: `python -m src.pipeline.segmento` (grava `data/segmento/`, fora do git). Números no [20](20_plano_checklist_caio_labs_e_sem_segmento.md) §4. Testes: `tests/test_segmento.py` (7).

**Segmento final com origem (T50, 09/12/2026).** `src/pipeline/segmento.py::segmento_final` escolhe, por cliente, o primeiro segmento preenchido na ordem de confiança do [20](20_plano_checklist_caio_labs_e_sem_segmento.md) §4: `zoho` (moda das contas, traço tratado como vazio antes da moda) → `outro_campo_zoho` → `planilha` (Customer Status) → `s360` → `grupo` → `inferido` (frota) → `sem_segmento`; "N/A" nunca conta e, com `lista`, rótulo fora da lista do Customer Status é descartado. Herança pelo grupo e inferência pela frota ficam **desligadas** (`ParametrosSegmento.usar_grupo`, `usar_inferido`; pergunta no [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §5). Nenhuma fonte é alterada. `dev.series_mensais(..., segmentos=, grupos=, p_seg=, lista_segmentos=)` aplica a regra e grava `segmento_origem` nas séries (vazio no nível segmento); `forecast_consumo`, `pct_achieved` e `alertas` levam a coluna (contrato, domínio `ORIGENS_SEGMENTO`). No potencial, o cliente `inferido` usa o benchmark de `sem_segmento` (`dev.potencial(..., inferido_no_potencial=False)`), mas soma no segmento exibido. Nos notebooks (`als_50`, `als_52`, `als_56`) o parâmetro `segmento_extra` (padrão `0`) liga as fontes em arquivo (`dev.fontes_segmento`: `Files/als_oilmodel/entrada/segmento_fontes.parquet|csv` [entidade, origem, segmento] e o `saida/segmento_alinhamento/alinhamento.parquet` da T142 como `s360`). O relatório técnico ganha "De onde vem o segmento" (clientes e amostras de 12 meses por origem, `sem_segmento` sempre visível; `relatorio.origem_segmento`). Medida antes/depois: `scripts/medir_segmento_t50.py`; números no [16](16_decisao_modelos.md) §6. Testes: `tests/test_segmento.py` (+11), `tests/test_dev.py` (+7), `tests/test_contrato.py` (+1). Junto: o SQL `src/serving/sql/01_pre_consultas.sql` (`dashboard_forecast`, `dashboard_alertas`) e o gerador sintético do `dashboard.py` levam a coluna; os testes `[real]` de `tests/test_serving.py` pulam com aviso quando `data/serving` é de um contrato anterior (regerar com `python -m src.serving.dashboard --base ...`). `src/serving/saidas.py` (caminho local da T29) preenche `segmento_origem` com `zoho`/`sem_segmento` (a base local só tem a moda do Zoho), e as definições versionadas do semântico foram regeradas (`python -m src.serving.semantico.gerar`: `forecast_consumo`, `pct_achieved`, `alertas` e `prep_ai/consumo/esquema_ia.json` ganham a coluna).

**KPI 2 no Fabric (T58, 24/11/2026).** `src/pipeline/vendas.py`: `sql_fontes` (temp views `v_als_src_notassaida`, `v_als_src_contasreceber`, `v_als_src_zoho_deals` mais as do `dev.FONTES`), `sql_faturamento_mes`, `montar` (ponte T14 `mapear_s360`/`mapear_protheus`; `receita.receita_por_tipo` sem CFOP 554/557/922; `receita_por_amostra` 12m para faturamento e análise; `correlacao_defasada` centrada por cliente, lags 0–3; `decompor_receita` no último dia do mês anterior ao corte; `crosscheck.previsoes_corte` h = 3, limiar 80%), `relatorio_markdown` (só agregados) e `gravar` (`saida/vendas/`). Notebook `notebooks/50_dev/als_54_kpi_vendas.py` (etapas V1–V4), pacote `als_kpi_vendas`. Base local (corte out/26, 36 meses, ≈ 3 min): faturamento 12m R$ 84,2 mi para 907 mil amostras; 88% do faturamento casa com cliente da ponte; 83% do faturamento vem de quem também enviou amostras e 79% das amostras de quem faturou (872 clientes com os dois); R$ 127 por amostra (razão das somas; mediana por cliente R$ 280), só análise R$ 81,5; correlação amostras × faturamento dentro do cliente ≈ 0,2 em todos os lags 0–3; recorrentes 70% do faturamento e não recorrentes ativos 25%; previsão base out–dez/26 R$ 6,51 mi/mês, e somar as oportunidades > 80% sobe o trimestre em 13,0% (63% delas de clientes que a base já projeta). Testes: `tests/test_vendas.py` (5).

**Divergência de nomes (doc 09 §1 × SQL da T20), resolvida:**

| Doc 09 (alvo de produção, T36) | SQL T20 (`als_*`) | Fase 5b |
|---|---|---|
| `fct_forecast_consumo` | `als_forecast_saida` (formato longo: `quantil`, `valor`) + `als_amostras_realizado` + `als_potencial` | `forecast_consumo` (formato largo, `prev_p10/p50/p90`, igual ao `COLUNAS_FORECAST` do dashboard) |
| `fct_forecast_vendas` | (não existia) | `forecast_vendas` |
| `backtest_metrics` | (não existia) | `backtest_metricas` |
| `snapshot_mensal` | (não existia) | `src/backtest/snapshot.py` (`COLUNAS_SNAPSHOT`), fora do contrato de consumo |
| `dq_resultados` | (não existia) | resultado dos gates, mesmo formato de `validar` |

Decisão: `fct_*` e `backtest_metrics` são nomes de **tabela Delta do alvo de produção**, que não existe na Fase 5b; `als_*` do SQL da T20 são **entradas hipotéticas** das consultas, também inexistentes. O que vale agora é o par `v_als_*` + parquet acima, com as colunas do contrato. Se a produção (T36) criar Delta, o mapa é `forecast_consumo → fct_forecast_consumo`, `forecast_vendas → fct_forecast_vendas`, `backtest_metricas → backtest_metrics`; o SQL da T20 passa a ler `v_als_*` em vez de `als_forecast_saida`. Mudanças em relação ao dashboard da T20: `forecast_consumo` ganhou `potencial_p10/potencial_p90` (Potencial com intervalo) e `alertas` mantém as colunas de `COLUNAS_ALERTAS` sem alteração.

<details><summary>Esquema completo (gerado por <code>esquema_markdown()</code>)</summary>

**forecast_consumo** — `v_als_forecast_consumo` → `Files/als_oilmodel/saida/forecast_consumo.parquet` · chave `nivel, entidade_id, granularidade, periodo, data_corte`

| coluna | tipo | nulo | descrição |
|---|---|---|---|
| `nivel` | str | não | segmento | cliente | equipamento |
| `entidade_id` | str | não | id no nível (raiz do CNPJ no cliente; id do equipamento) |
| `entidade_nome` | str | não | rótulo exibido |
| `cliente_id` | str | sim | cliente dono (vazio no nível segmento) |
| `segmento` | str | não | segmento do cliente |
| `segmento_origem` | str | sim | T50: de onde vem o segmento: zoho, outro_campo_zoho, planilha, s360, grupo, inferido (estimado pela frota), sem_segmento; vazio no nível segmento |
| `granularidade` | str | não |  |
| `periodo` | date | não | 1º dia do mês ou segunda-feira da semana |
| `realizado` | float | sim | amostras coletadas (vazio em período futuro) |
| `prev_p10` | float | sim | forecast Real, percentil 10 (vazio em período passado) |
| `prev_p50` | float | sim | forecast Real, mediana |
| `prev_p90` | float | sim | forecast Real, percentil 90 |
| `potencial` | float | sim | potencial do período, valor central (benchmark T16) |
| `potencial_p10` | float | sim | potencial, percentil 10 (incerteza do benchmark) |
| `potencial_p90` | float | sim | potencial, percentil 90 |
| `data_corte` | date | não | data de corte do forecast |
| `versao_modelo` | str | não | modelo + hash dos dados (snapshot.versao_dados) |

**pct_achieved** — `v_als_pct_achieved` → `Files/als_oilmodel/saida/pct_achieved.parquet` · chave `nivel, entidade_id, data_corte`

| coluna | tipo | nulo | descrição |
|---|---|---|---|
| `nivel` | str | não |  |
| `entidade_id` | str | não |  |
| `entidade_nome` | str | não |  |
| `segmento` | str | não |  |
| `segmento_origem` | str | sim | T50: de onde vem o segmento: zoho, outro_campo_zoho, planilha, s360, grupo, inferido (estimado pela frota), sem_segmento; vazio no nível segmento |
| `porte` | str | sim | faixa de porte por nº de equipamentos (potencial.porte) |
| `n_equip` | int | sim |  |
| `data_corte` | date | não |  |
| `realizado_12m` | float | não | amostras dos 12 meses até o corte |
| `potencial_12m` | float | sim | potencial anual (benchmark); nulo/zero → % vazio |
| `pct_achieved` | float | sim | D6: realizado_12m ÷ potencial_12m (fração, pode passar de 1) |

**alertas** — `v_als_alertas` → `Files/als_oilmodel/saida/alertas.parquet` · chave `tipo, entidade_id, periodo, detalhe`

| coluna | tipo | nulo | descrição |
|---|---|---|---|
| `tipo` | str | não |  |
| `nivel` | str | não | cliente (queda) | equipamento (churn) |
| `entidade_id` | str | não |  |
| `entidade_nome` | str | não |  |
| `cliente_id` | str | sim |  |
| `segmento` | str | não |  |
| `segmento_origem` | str | sim | T50: de onde vem o segmento: zoho, outro_campo_zoho, planilha, s360, grupo, inferido (estimado pela frota), sem_segmento; vazio no nível segmento |
| `periodo` | date | não | mês do alerta (queda) ou mês de corte (churn) |
| `valor_atual` | float | não | queda: amostras do mês; churn: horas sem coleta |
| `valor_base` | float | não | queda: base de comparação; churn: intervalo esperado (h) |
| `variacao_pct` | float | sim | queda: 1 − atual ÷ base (fração, > 0,20); churn: vazio |
| `detalhe` | str | não | texto curto (base usada, compartimento) |

**forecast_vendas** — `v_als_forecast_vendas` → `Files/als_oilmodel/saida/forecast_vendas.parquet` · chave `nivel, entidade_id, data_corte, periodo`

| coluna | tipo | nulo | descrição |
|---|---|---|---|
| `nivel` | str | não |  |
| `entidade_id` | str | não | 'total' no nível total |
| `data_corte` | date | não |  |
| `periodo` | date | não | mês projetado (1º dia) |
| `h` | int | não | horizonte em meses a partir do corte (1..H) |
| `recorrente_base` | float | não | componente 1: base dos clientes recorrentes |
| `nao_recorrente` | float | não | componente 2: clientes não recorrentes ativos |
| `novos` | float | não | componente 3: fora do escopo (D3), 0 |
| `reativados` | float | não | componente 4: fora do escopo (D3), 0 |
| `churn` | float | não | componente 5: perda (valor positivo, subtraída no total) |
| `var_mercado` | float | não | componente 6: variação de mercado (fração, pode ser negativa) |
| `faturamento_p10` | float | sim | KPI 2: faturamento, percentil 10 (R$) |
| `faturamento_p50` | float | sim |  |
| `faturamento_p90` | float | sim |  |
| `ebit_p10` | float | sim | KPI 2: EBIT como target separado, percentil 10 (R$) |
| `ebit_p50` | float | sim |  |
| `ebit_p90` | float | sim |  |
| `versao_modelo` | str | não |  |

**backtest_metricas** — `v_als_backtest_metricas` → `Files/als_oilmodel/saida/backtest_metricas.parquet` · chave `kpi, modelo, nivel, segmento, horizonte, data_corte`

| coluna | tipo | nulo | descrição |
|---|---|---|---|
| `kpi` | str | não |  |
| `modelo` | str | não |  |
| `nivel` | str | não |  |
| `segmento` | str | não | 'todos' quando a métrica não é por segmento |
| `horizonte` | int | não | meses à frente (1..H) |
| `data_corte` | date | não | último corte avaliado no backtest |
| `versao_modelo` | str | não |  |
| `n` | int | não | pares previsto × realizado |
| `wape` | float | sim | src.backtest.harness.metricas |
| `mae` | float | sim |  |
| `bias_pct` | float | sim |  |
| `smape` | float | sim |  |
| `cobertura` | float | sim | fração do realizado dentro de [p10, p90]; declarada = 0,80 |

**resumo_cliente** — `v_als_resumo_cliente` → `Files/als_oilmodel/saida/resumo_cliente.parquet` · chave `cliente_id, data_corte`

| coluna | tipo | nulo | descrição |
|---|---|---|---|
| `cliente_id` | str | não | id do cliente (raiz do CNPJ quando há; s360:<id> sem ponte com o Zoho) |
| `cliente_nome` | str | não | nome do cliente (razão social do Zoho) |
| `segmento` | str | não | segmento do cliente; sem_segmento quando o cadastro não informa |
| `porte` | str | sim | faixa de porte por nº de equipamentos ativos |
| `n_equip` | int | sim | equipamentos com coleta nos 12 meses antes do corte |
| `classe` | str | não | recorrência das amostras no corte: recorrente, nao_recorrente_ativo, novo, reativado, churn |
| `laboratorio_principal` | str | sim | laboratório que mais processou amostras do cliente em 12 meses |
| `pct_laboratorio_principal` | float | sim | fração das amostras de 12 meses no laboratório principal |
| `ultimo_mes` | date | não | último mês fechado antes do corte |
| `realizado_ultimo_mes` | float | não | amostras no último mês fechado |
| `realizado_12m` | float | não | amostras nos 12 meses antes do corte |
| `realizado_12m_anterior` | float | sim | amostras nos 12 meses anteriores a esses (vazio sem 24 meses) |
| `variacao_12m` | float | sim | realizado_12m ÷ realizado_12m_anterior − 1 (fração) |
| `prev_3m_p10` | float | sim | previsão de amostras nos 3 meses a partir do corte, soma dos p10 mensais |
| `prev_3m_p50` | float | sim | previsão de amostras nos 3 meses a partir do corte, cenário central |
| `prev_3m_p90` | float | sim | previsão de amostras nos 3 meses, soma dos p90 mensais |
| `realizado_3m_ano_anterior` | float | sim | amostras nos mesmos 3 meses do ano anterior |
| `variacao_prev_3m` | float | sim | prev_3m_p50 ÷ realizado_3m_ano_anterior − 1 (fração) |
| `prev_12m_p10` | float | sim | previsão de amostras nos 12 meses a partir do corte, soma dos p10 |
| `prev_12m_p50` | float | sim | previsão de amostras nos 12 meses a partir do corte, cenário central |
| `prev_12m_p90` | float | sim | previsão de amostras nos 12 meses, soma dos p90 |
| `potencial_12m` | float | sim | potencial anual de amostras da frota ativa (benchmark de similares) |
| `pct_achieved` | float | sim | realizado_12m ÷ potencial_12m (fração, pode passar de 1) |
| `alerta_tipo` | str | sim | queda (> 20% sobre a base) | sem_envio (mês com até 1 amostra) | vazio |
| `alerta_variacao_pct` | float | sim | queda do último mês sobre a base (fração) |
| `prob_churn_3m` | float | sim | probabilidade calibrada de parar de mandar amostra em 3 meses (M4) |
| `faixa_risco_churn` | str | sim | baixo (< 20%) | medio (20–50%) | alto (≥ 50%) |
| `fatores_churn` | str | sim | 3 fatores que mais pesaram no risco de churn |
| `frascos_saldo_estimado` | float | sim | frascos estimados em estoque no cliente (M6, aproximação) |
| `frascos_dias_ate_acabar` | float | sim | dias até acabar os frascos pelo consumo previsto (M6) |
| `acao_sugerida` | str | não | ação recomendada pela regra do resumo (uma por cliente) |
| `explicacao` | str | não | frase curta com os números do cliente, sempre comparados |
| `data_corte` | date | não | data de corte da rodada |
| `versao_modelo` | str | não | modelo de consumo + hash dos dados |

</details>

### 3.4 Auditoria das tabelas para o medalhão (T69, 2026-11-17)

`src/serving/auditoria.py` (catálogo + checagens) e `src/serving/auditoria_html.py` (página), chamados por `scripts/auditar_resultados.py`; contratos dos artefatos do backtest (`previsoes`, `calibracao`, `g3_contrato`, `resumo_g3`, `vencedores`) em `src/serving/contrato_backtest.py`, reconhecidos por `contrato.validar(nome, df)` via `contrato.contrato(nome)` sem mudar `CONTRATOS`/`validar_todas`. Gates novos, todos de aviso: **EXP** (integridade da exportação), **XT** (consistência entre tabelas), **DIAG** (diagnósticos) e **MED** (prontidão para Delta); G4 continua o único bloqueante. Camadas propostas e resultado em [24](24_validacao_medalhao.md). Testes: `tests/test_auditoria.py` (6).

## 4. Plano de testes (resumo para `specs/04_plano_testes.md`)

- **Unitários (pytest):** cada regra RN-xx com casos de borda (ex.: exatamente 6 meses, exatamente 90 dias, queda de 20,0% vs. 20,1%).
- **Contrato:** schema das tabelas de saída e das entradas (G0, G4).
- **Leakage:** reconstruir uma data passada e provar que nenhuma feature enxerga o futuro.
- **Regressão numérica:** reproduzir a Calculadora e o Forecast 27 em amostra conhecida (dourada) com tolerância definida.
- **Backtest:** MAPE/MAE por mês, segmento e cliente desde 2022 vs. baselines; curva de convergência semanal.
- **FinOps:** CU por execução e por consulta MCP/DirectLake.

### 4.1 Features de série por entidade × mês (T07, `src/features/series.py`)

`gerar_features(mensal, ate=None, p=ParametrosSeries())` recebe `entidade, periodo, valor[, segmento]`, completa os meses sem registro com 0 (`completar_meses`) e devolve `valor` (alvo) mais: `lag_1/2/3/12`, `mm_3/mm_12`, `tendencia_6` (inclinação OLS dos 6 meses anteriores), `mes_sin/mes_cos`, `segmento` (último conhecido) e `status` (`classificar_clientes` de `regras.py` com corte no fim do mês anterior; `sem_historico` na 1ª observação).

- **Sem vazamento:** toda janela parte de `valor.shift(1)`; lags usam só `shift(k≥1)`.
- **Parâmetros (RN não aprovada):** `ParametrosSeries` expõe lags, janelas, janela da tendência, `janela_completa` (False aceita média móvel parcial), `incluir_status` (RN-03/RN-04, churn "a validar") e `recorrencia` (`ParametrosRecorrencia`: 6 meses/90 dias/6 meses de churn).
- **Testes** (`tests/test_series.py`, dados sintéticos, 7 casos): valores conhecidos de lags/MM/tendência, janela parcial vs. cheia, sazonalidade/segmento/zeros, status, e dois testes de vazamento: (1) somar 1e6 a um mês não altera nenhuma feature de meses ≤ ele; (2) truncar o histórico antes do mês alvo (`ate=alvo`) reproduz as mesmas features. `python -m pytest`: 31 passed.
- **Limite conhecido:** o status roda `classificar_clientes` uma vez por mês (custo ~ meses × clientes); medir no volume real (T14).

## 5. Ordem de execução

1. Fase 0: `scripts/fabric_probe.py` → preencher `specs/01_origens_dados.md` e [08](08_dicionario_de_dados.md); notebooks `00_validacao` definem os G0/G1 reais.
2. Fechar `specs/02` e `03` a partir das planilhas, artefatos e dados (descoberta); levar ao Bahia/Keli apenas o que os dados não resolverem.
3. Fases 1-3: notebook → função testada em `src/` → pipeline. Nada vai para `src/` sem teste e gate.
4. Fases 4-5: backtest, snapshots, semântico/MCP, medição de CU.

## Pendências

- Acesso de leitura e nomes das tabelas: resolvidos pelo probe (ver [discovery](08_dicionario_de_dados_discovery.md)).
- Campo do ID de equipamento, origem do Annual Sample Potential e parâmetros de ticket/conversão: serão descobertos por engenharia reversa na Fase 0.

**Reunião de validação (T159–T163, 17/12/2026).** `src/pipeline/unidades.py` (unidade S360 dentro do cliente: 12 meses, participação, previsão rateada, alerta), `src/pipeline/reativar.py` (máquinas a reativar; `ParametrosReativar`: até 2 amostras, 36 meses, janela da família ou 6 meses, revenda com ≥ 20 máquinas e ≥ 60% de vida curta, 2 amostras/ano por máquina), `src/pipeline/plano_segmento.py` (mapa plano de análise → segmento com pureza; `segmento_inferido` para Lubricants e sem segmento), `src/serving/kpis_resultado.py` (indicadores por corte) e `src/serving/diagnostico_erro.py` (causa do erro por segmento; índice sazonal × média plana). Contratos G4 em `contrato.CONTRATOS_REUNIAO`; notebook `notebooks/50_dev/als_61_reuniao_validacao.py`. Testes: `tests/test_unidades.py` (3), `tests/test_reativar_plano.py` (4), `tests/test_diagnostico_erro.py` (2). Resultados no [43](43_reuniao_validacao_2026-12-14.md).

**Recolagem T165 (17/12/2026, D68).** `src/serving/resultado_relatorio.py` (leitura das quatro tabelas da reunião, `payload` do executivo: `kr`, `uni`, `mr`; `tabelas_tecnico` para o técnico). `relatorio_executivo` ganha o filtro `uni` e as seções `sec-kr`, `sec-uni`, `sec-mr`; `relatorio_html` ganha `sec-resultado`. `dev.forecast_consumo(..., segmentos_sazonais=)` aplica `indice_sazonal` (fator `media12_indice(anos=2) ÷ media_movel_12`) só nos segmentos listados e só quando o modelo do segmento é plano; anota `indice_sazonal=...` na `versao_modelo`. `scripts/fabric_bundle.py::construir_mensal` inclui `als_61` como etapa 2b (variáveis com sufixo `_R` para não colidir) e injeta `janelas_familia`. Testes: `tests/test_resultado_relatorio.py`, `tests/test_dev.py::test_indice_sazonal_so_nos_segmentos_escolhidos`, `tests/test_fabric_colar.py`.
