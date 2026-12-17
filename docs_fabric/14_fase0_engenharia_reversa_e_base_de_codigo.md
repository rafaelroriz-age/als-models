# Fase 0: engenharia reversa das planilhas e base de código

> Estado em 27/10/2026. Complementa as hipóteses e descobertas de [13](13_revisao_alinhamento_reuniao_2026-10-21.md).

## 1. Descobertas nas planilhas

### Forecast 27 (regra atual de receita)
- **H4 resolvida: é E.** Texto da própria planilha: "faturado em pelo menos 6 meses diferentes nos últimos 12 meses completos. A última compra precisa ter ocorrido nos últimos 90 dias em relação à data de corte (31/08)".
- Novos e reativados viram recorrentes após 3 meses, com 50% do valor (Diego): `Recorrente(t) = base(t) + ½ × (novos + reativados)(t−3)`.
- Churn = mais de 6 meses sem comprar; receita perdida = média dos 6 meses anteriores à última compra.
- Total = (recorrente + não recorrente + novos + reativados) − churn; depois × (1 + variável de mercado), um % manual por mês com justificativa sazonal (hibernação da cana, recesso, carnaval).
- **Réplica em Python reproduz a planilha de set a fev ao centavo.** Em março a planilha soma de novo ½ dos novos de setembro (`C8 = B8 + E5/2 + F5/2 + E2/2`): +R$ 100 mil no recorrente e +R$ 92 mil no total. Parece erro de fórmula; confirmar com Diego/Keli.

### Customer Status 2026 (aba `data CLIENTES`, 2.388 clientes)
- `Recorrencia Fat = COUNTIF(12 meses, ">1")` e recorrente = `>= 6`. **A planilha não aplica os 90 dias**, mas na prática quase não muda: 233 recorrentes só com ≥6 meses e 231 com a regra E (com a regra OU seriam 813).
- `ERP ID` é a chave do Protheus (`cod_cliente`): a aba `data CLIENTES (2)` monta o faturamento mensal por `SUMIFS` num extrato externo pelo ERP ID. Formatos: 6 dígitos (1.689) e `A` + 5 dígitos (697).
- **`Real Status` e `Annual Sample Potential` são valores colados, sem fórmula (R1).** Uma regra explica 90,8% do status: última atividade = máx(última venda, última amostra), com ≤90 dias Active, 91–180 Inactive e >180 Churn (referência 10/08/2026). Os casos restantes são majoritariamente Churn com amostra recente e venda antiga, ou seja, ajuste manual.
- Potencial preenchido para 1.314 clientes (soma 1,19 milhão de amostras/ano). Mediana por segmento: cana 788, florestal 568, mobile 314, construção 208. A fórmula de origem não está na planilha e continua como descoberta com o Bahia (R1).
- `% Achieved = amostras do período ÷ potencial anual`. Atenção: o numerador cobre só abr–jul (4 meses), enquanto o denominador é anual.

### Calculadora v8 (R2)
- Regra por família: `amostras/ano = máquinas × Σ ⌊uso/ano ÷ intervalo do compartimento⌋`. O uso é em horas, ou em km quando horas ≤ 1 (caminhões). Há três variantes: sem diesel, com diesel e "3 amostras/compartimento/ano".
- Faturamento (dealer) = amostras × 5% de conversão × R$ 1.950 de ticket (out/2022, defasado). A aba MSC usa `horas/ano ÷ 1000 × 12 × frota`.
- **22 famílias** em 3 setores: Construção/Mineração, Agro e Florestal. Confirma a estimativa do Bahia de 20–30 famílias. Configuração extraída em [specs/calculadora_familias.csv](../specs/calculadora_familias.csv) e [specs/calculadora_compartimentos.csv](../specs/calculadora_compartimentos.csv).
- **48 de 50 blocos reproduzidos.** Os 2 divergentes (caminhões agro "com diesel") têm zeros digitados no lugar da fórmula.

## 2. Chaves entre fontes (medido em 2026-10-27, T03)
Medição somente leitura por `notebooks/00_validacao/02_validar_chaves.py` (saída em `data/chaves/chaves.json`, fora do git; normalização em `src/pipeline/chaves.py`). % = chaves distintas que casam; "% fat." = ponderado pelo faturamento Protheus (`notassaida.total`).

| Fonte | Campo | Medido |
|---|---|---|
| Protheus `notassaida` | `cod_cliente` (+ `loja`; 99,3% das combinações são loja `01`) | 2.850 códigos; 2.823 no formato `A`+5 dígitos |
| Zoho `accounts` | `erp_id`, `cnpj`; `id_protheus` | 9.843 contas; `id_protheus` 100% nulo; `erp_id` nulo em 1.824 (18,5%); `cnpj` nulo em 1.776 e inválido/zerado em 1.018 |
| S360 `cliente` | `codigo_legado`, `id_cigam`, `sam_id` | **sem CNPJ**; 1.675 de 10.232 clientes (16,4%) sem `codigo_legado` nem `id_cigam`; ERP ID = `id_cigam` (casa 2.339 de 2.388 ERPs do Customer Status; `codigo_legado` só 1.328; T05, doc 13 §3) |
| S360 `equipamento` | `familia_equipamento_id` | **sem `cliente_id`**; o cliente vem de `amostra.cliente_id` (amostra → compartimento → equipamento); não há tabela de nome da família. **Pendência R2 resolvida (T154, 16/12/2026):** o de-para família da Calculadora → `familia_equipamento_id` sai do código comercial do `modelo` (21 de 22 famílias, `specs/familia_de_para.csv`, D63; [38](38_calculadora_v9_bianca.md) §3.1) |

**Casamento medido**

| Ligação | Resultado |
|---|---|
| Protheus `cod_cliente` ↔ S360 `id_cigam` | 1.144 de 2.850 (**40,1%**; 11,1% do fat.) |
| Protheus `cod_cliente` ↔ S360 `codigo_legado` | 9 de 2.850 (**0,3%**): `codigo_legado` **não** é o ERP ID; `id_cigam` é o candidato |
| Protheus ↔ S360, regra de grupo (abaixo) | 1.440 de 2.849 (**50,5%**; 44,8% do fat.); últimos 12 meses 51,8% (43,0% do fat.) |
| Zoho `erp_id` ↔ Protheus `cod_cliente` | exato 16,2% (1.280 de 7.881); por grupo 34,4% (1.566 de 4.550). Sentido Protheus → Zoho: 44,9% exato, 55,0% por grupo (44,9% do fat.) |
| Zoho `erp_id` ↔ S360 (`codigo_legado` ou `id_cigam`) | 78,2% exato (6.159 de 7.881); 66,4% por grupo. Sentido S360 → Zoho: 72,7% exato, 83,1% por grupo |
| Raiz CNPJ ↔ ERP ID (só no Zoho) | 6.141 contas têm os dois; 4.103 raízes; **771 raízes têm mais de um `erp_id`** (739 por grupo); 163 contas com `erp_id` repetido; 3 `erp_id` com mais de uma raiz; 1.052 contas com CNPJ completo repetido |
| Zoho conta ↔ S360 por razão social exata (normalizada) | 59,7% (3.153 de 5.286); das 1.926 contas que não casam por ERP, 569 casam por nome |
| Cadeia S360, amostras não excluídas de 2022+ (4.036.512) | `cliente_id`: 13 nulos, 0 órfãos · `compartimento_id`: 92.527 nulos (2,3%), 0 órfãos · compartimento → equipamento: 0 nulos, 0 órfãos · cadeia completa amostra → compartimento → equipamento: 3.943.985 (**97,7%**) · nenhum equipamento aparece com mais de um cliente |
| Compartimentos (3.478.601) | 100% com equipamento válido |
| Equipamentos | 371.300 de 1.063.706 (34,9%) têm amostra desde 2022 |

**Regra de grupo.** O código numérico de 6 dígitos do S360/Zoho (ex.: `191295`) parece ser o código Protheus + 1 dígito de filial: `A19129` + `5`. Vários clientes S360 (filiais) mapeiam para um código Protheus (ex.: `A19129`, Soluções Integradas Verdes Vales no Zoho, tem 6 filiais no S360). Implementada em `chave_grupo()`. É inferência por padrão de código e por nomes conferidos em amostra; falta confirmação do time de dados.

**Principais motivos de não casamento**
1. **Dois formatos de ERP ID no S360** (`A#####` e `######`): sem a regra de grupo o casamento Protheus ↔ S360 cai de 50,5% para 40,1%.
2. **Cobertura**: 16,4% dos clientes S360 não têm código ERP, 18,5% das contas Zoho não têm `erp_id`, e o CNPJ do Zoho é nulo ou inválido em 28%. Sem CNPJ no S360 e no Protheus, a raiz CNPJ só liga contas dentro do Zoho.
3. **Protheus fatura clientes ausentes do S360**: 1.409 dos 2.849 grupos (49,5%) ficam sem par, com 55,2% do faturamento. Os cinco maiores (A12456, ZOAG81, A57577, A19524, A17331) somam R$ 18,5 mi. A causa (cliente sem coleta, venda de peças, intercompany, código guardado de outro jeito) **não foi apurada**.
4. **Duplicidade**: `codigo_legado` repetido em 433 clientes e `id_cigam` em 48; em 286 clientes `codigo_legado` ≠ `id_cigam`.

**Impacto nos KPIs**
- **KPI 1 (amostras)** não depende do Protheus: o cliente vem de `amostra.cliente_id` (sem órfãos) e a cadeia até o equipamento fecha em 97,7%. As perdas são 2,3% de amostras sem compartimento (avulsas, tratadas na RN de recorrência) e 161.455 amostras (4,0%) de clientes sem código ERP, que ficam sem ponte para Zoho/Protheus. Pelo Zoho, 98,7% das amostras de 2022+ são de clientes cujo grupo ERP existe lá.
- **KPI 2 (vendas)**: só 27,6% das amostras de 2022+ (44,1% dos clientes) pertencem a clientes que também aparecem no Protheus por grupo, e apenas 44,8% do faturamento Protheus tem cliente S360. A tabela-base (T14) não pode juntar faturamento e consumo por `cod_cliente` sem a regra de grupo; mesmo com ela, o faturamento restante só entra no nível agregado. A ponte Zoho cobre 98,7% das amostras, mas só 44,9% do faturamento Protheus.
- Pendências para o time de dados: confirmar a regra de grupo; explicar por que `id_protheus` do Zoho está 100% nulo; fornecer CNPJ para S360 e Protheus; explicar os grandes clientes Protheus sem par no S360.

## 3. Base de código (pronta para rodar local e no Fabric)
| Caminho | Conteúdo |
|---|---|
| `src/pipeline/fabric.py` | Leitura somente leitura: local via SQL endpoint (pyodbc, login em cache) ou Spark no Fabric |
| `src/serving/manifesto.py` | T131: `saida/manifesto.json` da rodada (corte, leitura, hora, notebook; por tabela linhas, corte e hash) e leitura dos cortes da pasta; `conferir_saida.py` reprova cortes divergentes. `alertas` e `backtest/cobertura_calibrada` ganharam `data_corte` (alertas continua substituindo a tabela inteira na Gold). T146 (02/12): tolera célula não hashável (lista/dict) e data inválida; tabela problemática vira `erro` no manifesto |
| `src/features/regras.py` | Recorrência (E), churn, novo/reativado, status, receita de churn, % Achieved, avulsas, meses contínuos |
| `src/features/calculadora.py` | Calculadora v8 em Python + leitor/validador da planilha |
| `src/models/baselines.py` | Ingênuo sazonal, médias móveis 3 e 12 e réplica do Forecast 27 |
| `src/backtest/harness.py` | Rolling origin, WAPE/MAE/viés/sMAPE/cobertura, agregação, MLflow |
| `src/gates/checks.py` | Gates G0 (fontes) e G1 (tabela-base) |
| `notebooks/00_validacao/01_perfil_qualidade.py` | Perfil das 8 tabelas-chave + 10 extrações agregadas (séries mensais, chaves, famílias, equipamentos, produtos, deals) |
| `notebooks/00_validacao/02_validar_chaves.py` + `src/pipeline/chaves.py` | Taxa de casamento das chaves S360 ↔ Protheus ↔ Zoho (T03, §2); `chave_erp`, `chave_grupo`, `raiz_cnpj`, `taxa_casamento` |
| `notebooks/00_validacao/02_engenharia_reversa_planilhas.py` | Gera os números desta página |
| `notebooks/40_backtest/01_backtest_baselines.py` | Backtest dos baselines nos KPIs 1 e 2 (total e por cliente) |
| `scripts/fabric_deploy.py` | Wheel + notebooks `.ipynb`; com `--aplicar`, publica no workspace (caminho opcional desde a D15) |
| `scripts/fabric_colar.py` + `notebooks/50_dev/als_49_diagnostico.py` | **Pacote para colar na interface do Fabric** (D15, T37): uma célula por arquivo em `dist/colar/<nb>/`, `MANIFESTO.md` e `.ipynb`; `als_49_diagnostico` testa leitura, bibliotecas e escrita antes do pipeline e, desde a T80 (24/11), varre o catálogo (SHOW SCHEMAS/TABLES, colunas do `bronze_s360` e das tabelas com nome casado) atrás de pedido/ordem/compra/order/purchase/kit/frasco/bottle, gravando `saida/_catalogo_pedidos.json` (só leitura; fonte da "ordem de compra" do M6). `tests/test_fabric_colar.py` |
| `src/serving/relatorio.py` + `notebooks/relatorio/relatorio_saidas.py` | **Relatório na tela do notebook** (D19): última célula do `als_kpi_completo` (Etapa 3) relê a `saida/`, mostra resumo (G4, total mensal, segmentos, % Achieved, alertas) com `displayHTML` e imprime Markdown para copiar; grava `relatorio.md/.html` na `saida/`. Fora de `50_dev` para não entrar no deploy por API. `tests/test_fabric_colar.py` |
| `scripts/conferir_saida.py` | Valida a `saida/` baixada do Fabric (contrato G4) e compara com `data/serving` (linhas, Σ realizado, Σ p50; tolerância 5%). Desde a T116 (01/12) também confere as medidas (`medidas_*.parquet`: catálogo de `medidas.py`, essenciais, totais refeitos das origens da pasta e dos relatórios, desconto do atraso no diário) e a **qualidade do texto dos HTML** (achados da revisão de 01/12, 13 §3): "Como acertamos" de mês imaturo, último mês fechado incompleto, alertas de mês imaturo sem aviso, "Fora desta versão: KPI 2", `forecast_vendas` de outra rodada no apêndice, H1 0%/0% sem diagnóstico, percentual como fração, valor cru (nan/None/True/False) em tabela, diário sem atraso, rótulos quase duplicados nos filtros e texto de semântico na auditoria. `--html PASTA` roda só a qualidade sobre HTML baixados (sai 1 se houver problema). `tests/test_conferir_saida.py`, `tests/test_qualidade_relatorios.py` (aprova o código atual, reprova os 5 HTML de 01/12) |
| `scripts/auditar_resultados.py` + `src/serving/auditoria.py`, `auditoria_html.py`, `contrato_backtest.py` | **Auditoria do medalhão** (T69, 17/11): valida cada arquivo de `data/resultados/` (EXP, G4/G5, XT, DIAG, MED), propõe a camada e gera `data/resultados/auditoria/auditoria.html` para o engenheiro de dados ([24](24_validacao_medalhao.md)). Desde a T70 (24/11) também roda como Etapa 4 do `als_kpi_completo` (`notebooks/relatorio/auditoria_saidas.py`, `auditoria.auditar_saida`): lê os parquet completos de `saida/` e `saida/backtest/` e grava `saida/auditoria.html`. `tests/test_auditoria.py` |
| `src/pipeline/dev.py` `potencial` | KPI 1 Potencial na versão dev (11/11/2026): benchmark da T16 sobre a frota ativa (coleta nos 12 meses), família `todas`; cliente = frota × taxa (p10/p90 por bootstrap 200), equipamento = taxa do cliente, segmento = Σ clientes; alimenta `forecast_consumo.potencial` (÷ 12) e `pct_achieved`. Reproduz a T29 (1.080.580/ano). `tests/test_dev.py` |
| `src/serving/relatorio_texto.py` + `relatorio_html.py` | Narrativa (resumo, como chegamos, cuidados gerados dos dados) e HTML (cartões, gráfico SVG, tabelas) do relatório da Etapa 3 (D20); separados de `relatorio.py` para cada célula do pacote ficar < 25 KB. Pacote de colagem: 14 células. [19](19_leitura_dos_resultados_e_melhorias.md) §4 |
| `src/pipeline/dev.py` `gravar` | Parquet das saídas com datas em **microssegundos** (`coerce_timestamps="us"`): o padrão do pandas (TIMESTAMP NANOS) faz o Spark do Fabric falhar com `Illegal Parquet type: INT64 (TIMESTAMP(NANOS,false))` ao reler `saida/*.parquet` (descoberto em 11/11/2026). `tests/test_dev.py` |
| `notebooks/50_dev/als_56_diario.py` + `src/pipeline/acompanhamento.py` (`acompanhamento_diario`) | **Acompanhamento diário** (T81, 24/11/2026, D34): pacote `als_kpi_diario` (`fabric_bundle.construir_diario`), sem modelo; realizado do mês corrente até ontem × p50 da última rodada mensal, % do previsto, ritmo, projeção e alertas do mês parcial; grava `acompanhamento_diario.parquet` e, com `gravar_gold`, `als_fc_acompanhamento_diario` (replaceWhere por `data_leitura`). Ver [25](25_plano_integracao_agente.md) §5 e [10](10_estrutura_do_projeto.md) §3.3 |
| `src/serving/relatorio_executivo.py` (+ `relatorio_executivo_js.py`, `viz_als.py`) | **Relatório executivo com filtros** (T92, 24/11/2026, D37; substitui o `relatorio_forecast.py` da T82): `ler_tabelas` (Gold `als_fc_*` por Spark, níveis segmento e cliente, ou parquets do contrato), `de_saidas`, `validar_entrada`, `payload` (dados em gzip+base64 na página), `html` estável e `gerar`. Filtros por laboratório principal, segmento, classe, porte, alerta, ação e cliente; sem filtro de cliente, totais do nível segmento (faixa do total calibrada pela `calibracao` do backtest); com filtro, soma dos clientes. T118 (01/12): com `spark`, `ler_tabelas` também lê a `calibracao` (de `pasta/backtest/` ou da Gold `als_fc_calibracao`), e o diário passa `pasta=SAIDA`; quantis degenerados (p10 = p50 = p90, p50 > 0) vão como null no payload; no JS, recorte com mais de 1% do p50 sem p10/p90 fica sem faixa naquele mês e a soma das faixas é rotulada "mais larga que a real" (`faixaTxt`; teste com node em `tests/test_relatorio_executivo.py`). Técnico em `relatorio_html.py` (`relatorio_tecnico.html`). Testes: `tests/test_relatorio_executivo.py` |
| `src/pipeline/vendas.py` + `notebooks/50_dev/als_54_kpi_vendas.py` | **KPI 2 no Fabric, só leitura** (T58, 24/11): temp views de Protheus (`notassaida`, `contasreceber`), S360 e Zoho (`accounts`, `deals`); ponte da T14, receita por tipo de CFOP, R$/amostra, correlação amostras → faturamento, classes do Forecast 27 e previsão com oportunidades (quatro variantes da T18). Grava só agregados em `Files/als_oilmodel/saida/vendas/` (`mensal`, `receita_por_amostra`, `correlacao`, `classes`, `previsao`, `cobertura.json`, `relatorio_vendas.md`). Pacote `dist/colar/als_kpi_vendas/` (19 células, 249 KB). `tests/test_vendas.py`, `tests/test_fabric_colar.py` |
| `tests/` | 24 testes, incluindo os casos de borda de 6 meses e 90 dias e as réplicas das planilhas |

Execução local: `python -m pytest`, depois `python notebooks/00_validacao/02_engenharia_reversa_planilhas.py`. O perfil exige a porta 1433 liberada. Extrações de dados vão para `data/`, que fica fora do git.

- **Calibração da faixa (T66, 18/11/2026):** `src/models/calibracao.py` calibra o cliente por faixa de volume (`faixa`, `vol_min`, `vol_max` na tabela), trata empates em zero (`_quantis_razao`), agrega o nível `total` (`agregar_total`, horizonte 0) e o G5 (`contrato.validar(..., cobertura_calibrada=)`) lê a cobertura calibrada do modelo adotado. Detalhe e números em [23](23_resultados_rodada_2.md) §8.

**26/11 (T93–T97, D38):** operação com 3 notebooks, gerados por `python scripts/fabric_colar.py --producao`:
- `als_kpi_mensal` (`fabric_bundle.construir_mensal`): KPI 1 e depois KPI 2, uma célula de parâmetros (`_parametros_unicos`, `meses_historico_vendas`), 44 células, 544 KB; o KPI 2 começa na célula 40.
- `als_kpi_diario`: ganhou a etapa D6, que falha a execução se faltar um HTML, se algum não foi regravado ou se os totais divergirem.
- `als_kpi_backtest`: sem mudança de lógica.

Mudanças de código:
- `--producao` grava `schema_gold = "ds_forecast"` e `gravar_gold = "1"` na célula 01. Sem `--todos`, os pacotes antigos saem de `dist/colar/`.
- `src/serving/totais_relatorio.py`: bloco `als-totais` em cada um dos 4 HTML; `esperado_gold`/`esperado_pasta` e `conferir`. O `conferir_saida.py` passou a conferir `relatorios/`.
- `viz_als.head()`: Plotly embutido do pacote `plotly` (≈ 4,7 MB por HTML, abre sem internet; conferido no Edge headless com rede bloqueada: 24 gráficos no executivo, 9 no técnico). `para_notebook` usa a CDN só no `displayHTML`.
- `semantico_pacote.py`: schema padrão `ds_forecast` e roteiro do Caio do 29 §C.

Testes: `tests/test_totais_relatorio.py` e `tests/test_fabric_colar.py`. Suíte: 557 passed.

**10/12:** `scripts/fabric_mesclar.py` ganha `--em ALVO` (metadados e lakehouse do item ALVO, para colar o conteúdo num item que já existe, D60) e aceita qualquer notebook de `fabric_colar.construtores()` (ex.: `als_kpi_frequencia_real`); se o pacote não está em `dist/colar/`, é montado na hora com os parâmetros de produção (`ds_forecast`, `gravar_gold = 1`). `tests/test_fabric_mesclar.py`.

**30/11 (D40, T98–T102, [31](31_notebooks_sem_semantico_e_pipelines.md)):** sem semânticos. Código novo: `src/serving/medidas.py` (as 70 medidas em pandas), `src/serving/verificar_gold.py` (Gold pronta e medidas × origem), contratos `medidas_*`; `leitor_semantico.py` → `leitor_gold.py` (sem `evaluate_dax`); diário sem `refresh_dataset`, com `medidas_diario` e D6 ampliada; mensal com etapa 1b (`medidas_consumo`), V3b (`medidas_vendas`) e V6 (verificação final que falha a execução). Pacote: mensal 48 células, diário 36, backtest 28; nenhum contém `sempy`. Testes novos: `test_medidas.py`, `test_verificar_gold.py` e um teste D40 em `test_fabric_colar.py`.

**25/11 (T53):** `src/pipeline/laboratorio.py` passou a dar país (pelo `operacao_id`), nome, grupo_lab e moeda. O `mix_laboratorio` é saída do contrato e vai para a Gold. Detalhe em [10](10_estrutura_do_projeto.md) §3.2.

**01/12 (T119):** rótulo único de "sem laboratório": `ROTULO_SEM_LAB = "sem laboratório"` em `src/pipeline/laboratorio.py` (nome da linha `sem_laboratorio` da `tabela_laboratorios`); `relatorio_executivo.SEM_LAB` o importa e `relatorio_vendas` usa o do executivo. `rotulos_lab` (dimensão `lab` dos dois executivos) passa por `laboratorio.unificar_rotulos_lab`, que junta variantes de caixa/acento/`_` (a forma mais frequente vence; qualquer "sem laboratório" vira o rótulo único). Testes: `test_dimensao_lab_sem_rotulos_iguais_ignorando_caixa` (consumo), `test_executivo_lab_sem_rotulos_iguais_ignorando_caixa` (vendas), `test_tabela_laboratorios_usa_o_rotulo_unico_de_sem_laboratorio` (`test_dev.py`).

**02/12 (T126):** o teto de sanidade do fechamento (D45, T121) também vale na série que entra nos modelos. `acompanhamento.completar(..., teto=True)` (padrão; `teto=False` é o T63 puro) usa `acompanhamento.fatores_modelo`: por mês fechado, fator da curva (`fatores_completude`); o total (nível `total`, ou Σ clientes, ou Σ segmentos) é limitado por `teto_fechamento` (maduros = meses ≥ `FRACAO_ALERTA` 90% lançados na leitura); cada segmento pelo próprio teto e pelo fator do total; cliente e equipamento ficam com o fator do total (o do segmento cortava clientes quando a série do cliente não soma a do segmento: quebrava `test_t106_mes_alerta`); o teto nunca leva o fator abaixo de 1. `log_completude` + `texto_log_completude` dão, mês a mês, fração lançada, fator da curva, fator aplicado, teto e se cortou; o `als_50` imprime esse log no lugar do antigo "fator de completude (últimos 3 meses)". Caso de 01/12 reconstruído (total do técnico, curva de 24/11, leitura 01/12): nov/26 entrava com 99,4 mil (fator 1,750) e agora entra com **81,5 mil** (fator 1,435, teto cortou); set e out passam só pela curva (1,011 e 1,060). Média de 12 meses (dez/25–nov/26) do total que entra nos modelos: 78,0 mil → **76,6 mil**, contra 75,3 mil nos 12 meses fechados (+3,6% → +1,6%). Testes: `tests/test_t126_completude_modelo.py` (9; curva sintética que dobra o mês fica ≤ teto). `python -m pytest` em 02/12 no worktree: suíte inteira com 2 falhas, `test_t106_mes_alerta::test_gerar_nao_alerta_o_mes_cru` (corrigida: era o fator do segmento no cliente) e `test_layout_als::test_pagina_padrao_als` (só ambiente: o logo é lido de `data/assets` relativo ao repositório, ausente no worktree); depois da correção, `test_t126` + `test_t106` + `test_dev` + `test_t121` = 54 passed (a segunda rodada inteira foi interrompida por falta de memória da máquina).

**02/12 (T135):** segmentos unificados no backtest e escolha explicada por nível. Os números estão em [05](05_criterios_sucesso.md), seção T135.

- **`src/pipeline/backtest_fabric.py`.**
  - `rotulos_unificados(seg)`: `comparacao.rotular_segmento` e depois `potencial.normalizar_segmento`, calculados só nos valores distintos (`pd.factorize`).
  - `unificar_segmentos(s, nivel)`: no nível segmento, o id vira o rótulo e as grafias são somadas mês a mês; nos outros níveis, só a coluna `segmento` muda. É idempotente.
  - Chamado em `series_por_nivel`, antes do estrato da amostra de equipamentos, e em `rodar`, para séries montadas fora dela, como no `backtest_local.py`. O `segmento` das previsões também passa por `rotulos_unificados`.
- **`src/serving/relatorio_backtest.py`.**
  - `explicacao_niveis(res)` aceita a tabela do backtest (TODOS) ou o contrato `backtest_metricas` ('todos', corte mais recente, `consumo_real`). Para cada nível escreve até 3 frases sobre os candidatos que erram menos que o adotado na média e ficaram de fora. Cada frase dá os horizontes perdidos para a melhor régua (G3) e o viés de cada um, com média e módulo por horizonte, como em `vencedores`. Mostra duas casas quando uma não mostra a diferença.
  - A mesma função escreve a frase "por que a régua muda de um nível para outro", com o WAPE médio das réguas de cada nível, e a do ingênuo sazonal contra a régua.
  - Entra em `frases` e, por ela, no markdown e no HTML do `als_52`.
- **Técnico do consumo.** `relatorio.resumo` passa o `backtest_metricas` das saídas para `_extras`, que grava `fatos["explica_niveis"]` quando há `vencedores`. `relatorio_texto.confiabilidade` acrescenta as frases depois do "Confiabilidade (nível)".
- **`scripts/backtest_local.py`.**
  - `--sufixo` muda a pasta de saída (ex.: `_t135`).
  - Checkpoints com `_rot` no nome: os antigos têm as grafias cruas e não são reaproveitados.
  - Rodada de 02/12: segmento completo; no cliente, réguas e Theta. O sistema encerrou a rodada por falta de memória no LightGBM do cliente (outros jobs na máquina), e ela não foi repetida.
- **Testes.** `tests/test_t135_backtest_segmentos.py`: 13 passed.
  - `python -m pytest` inteiro em 02/12 no worktree, com `ALS_PASTA_DADOS`: 794 passed, 5 skipped, 3 failed, em 19 min. Nenhuma das falhas vem da T135:
    - `test_layout_als::test_pagina_padrao_als`: é o ambiente; o logo vem de `data/assets`, ausente no worktree.
    - `test_serving::test_consultas_rodam_e_batem_com_o_parquet[real]` e `test_dashboard_das_saidas_do_parquet[real]`: o `alertas.parquet` local é anterior à T131 e não tem `data_corte`, que o contrato agora exige. Passam quando a saída for regerada.

**02/12 (T132):** faixas p10–p90 até 12 meses nos três níveis. A medição está em [05](05_criterios_sucesso.md), seção T132.

- **`src/models/calibracao.py`.**
  - `fatores` calibra só com previsão > 0 e não deixa a razão estreitar de um horizonte para o seguinte.
  - O total sai com uma linha por horizonte, de 1 a 12 (`_por_horizonte`, √h), não mais no horizonte 0.
  - Funções novas:
    - `estender`: horizontes além do medido, até `H_MAX` = 12. `aplicar` a chama sozinha.
    - `cobertura`: nível × horizonte, só previsão > 0; o total com os horizontes juntos.
    - `razoes_total`: [q_lo, q_hi] do total por mês previsto.
  - Tabela antiga (total no horizonte 0) continua aceita.
- **`src/pipeline/backtest_fabric.py`.**
  - `calibrar(prev, venc, h_cal)` saiu de `avaliar`. Com `h_cal`, calibra até ali e mede todos os horizontes.
  - `fixar_vencedores` e `avaliar(..., fixos=)` impõem o adotado.
  - A escolha do G3 continua em h1..`h`; a calibração usa todos os horizontes de `prev`.
- **Relatórios.**
  - `relatorio._faixa_total_calibrada` aplica a razão do horizonte de cada mês.
  - `relatorio_executivo.faixa_total` virou uma lista [[q_lo, q_hi], ...], e o JS lê a do mês: `D.faixa_total[min(m − ic, n − 1)]`.
  - `contrato_backtest.CALIBRACAO`: mudou a descrição do `horizonte`.
- **`scripts/backtest_local.py`.**
  - Opções novas:
    - `--modelos nivel=modelo,...`: roda só esses.
    - `--fixos`: adotados fixos.
    - `--h-selecao`: horizontes do G3.
  - Com `--h` ≠ 6, grava em `backtest_local_<corte>_h<h>/`. O checkpoint continua na pasta do h6, com o h no nome.
  - Grava `cobertura_por_horizonte.csv`, com as colunas medida e "estendida de h1–h6".
- **Rodada local h12** (adotados MM12/LightGBM; 1.500 séries de treino, lotes de 500): o LightGBM do cliente levou 974 s, sem falta de memória.
- **Testes:** `tests/test_t132_faixas.py`. Foram ajustados `test_calibracao_faixas`, `test_backtest_fabric` e `test_relatorio_executivo` (total por horizonte; `faixa_total` em lista).
  - `python -m pytest` inteiro em 02/12 no worktree: interrompido pelo Claude Code por falta de memória na máquina (0,6 GB livres com outros processos), **sem resultado**. Precisa rodar na integração.
  - Rodadas parciais:
    - `test_t132_faixas` + `test_calibracao_faixas`: 22 passed.
    - `test_backtest_fabric` + `test_relatorio_executivo` (antes da última mudança, a cobertura do total com os horizontes juntos): 56 passed e 1 falha, a do JS com o formato antigo, já corrigida. Os testes de JS do executivo (`-k js_faixa`) passaram depois.
    - Os 3 testes de calibração do `test_backtest_fabric` passaram depois da última mudança.

**02/12 (T127):** candidatos sazonais no backtest do consumo (resultado e tabela em [05](05_criterios_sucesso.md), seção T127).

- **Código.**
  - `baselines.sazonal_tendencia` e `baselines.media12_indice` (vetorizados, matriz id × mês) entram em `backtest_fabric.SAZONAIS`, no segmento e no cliente, e em `modelo()`. Por isso também são adotáveis em `prever`.
  - `backtest_fabric.comparar_total` gera `tabela_total` e `vencedor_total` em `avaliar` e na gravação. O total fica fora do `vencedores.json`.
  - `backtest_fabric.tabela_nivel_horizonte` monta a tabela nível × horizonte × modelo.
  - `ml_global.montar_base` ganhou `mes_alvo` e `lag_12_alvo`.
  - Os nomes legíveis dos novos modelos foram para `relatorio_backtest._NOMES`.
- **Script `scripts/backtest_local.py`.** Monta segmento e cliente a partir de `base_cliente_mes.parquet` e guarda checkpoint por nível × modelo em `data/resultados/backtest_local_<corte>/_ckpt/`. Aceita `--max-series-lgbm`/`--lote` para caber na memória.
- **Rodadas.** A 1ª rodada local, com o LightGBM em até 30 mil séries, foi encerrada pelo sistema por falta de memória. Rodou com 1.500 séries de treino e lotes de 500: Theta do cliente 554 s, LightGBM do cliente 603 s.
- **Testes.**
  - `tests/test_t127_sazonal.py`: 15 testes.
  - `python -m pytest` em 02/12 no worktree:
    - 1ª rodada (`-x`): 388 passed e 1 falha, `test_layout_als::test_pagina_padrao_als`. É só ambiente: o logo vem de `data/assets`, que não existe no worktree. Igual na T126.
    - 2ª rodada inteira (sem `-x`): encerrada pelo sistema por falta de memória.
    - Arquivos afetados que ficaram depois da falha (`test_ml_global`, `test_serving`, `test_t111_backtest_escopo`, `test_t127_sazonal`, `test_backtest_fabric`): 61 passed, 3 skipped.


**Célula temporária (17/12/2026).** `scripts/celula_temporaria.py NB.py [--param nome=valor] [--clipboard]` gera `dist/colar/<nb>_celula.py`: uma célula única com o fecho de imports de `src/` (zlib + base64, extraído em `/tmp/als_bundle`), checagem do guard e o corpo do notebook com os parâmetros trocados. Cola-se no fim do `als_kpi_backtest`, roda-se só ela (Ctrl+Enter) e apaga-se em seguida (D64). Usada no `als_61_reuniao_validacao` ([43](43_reuniao_validacao_2026-12-14.md)). Cuidados: soma `1.0/n` no Spark SQL vira DECIMAL e quebra o parquet (usar `CAST(1 AS DOUBLE)`); `groupby().apply(include_groups=...)` não existe no pandas do Fabric.

**Recolagem célula a célula (T165, 17/12/2026).** Para mudar poucos módulos sem colar o notebook inteiro: gerar `dist/fabric/<nb>.ipynb` com `fabric_mesclar.py`, comparar com a cópia publicada e aplicar só as células diferentes, de baixo para cima (os índices de cima não mudam). No navegador: Esc, ↑×100, ↓×índice, Enter, espera 2 s, Ctrl+A, Ctrl+V, Ctrl+End, Esc; para inserir, "b" antes do Enter. Conferir sempre o número de linhas da célula: sem a espera depois do Enter a colagem falha calada, e a área de transferência pode ser trocada pelo usuário no meio.
## 4. Bloqueios e pendências
- **Conectividade (T01, 2026-10-27, 13:23, rede atual):** `Test-NetConnection` ao endpoint `j2qfysdun5iebf3ezw2l7ke4eu-vpyatc664ptezeejap7oap22qu.datawarehouse.fabric.microsoft.com` (IP 191.235.225.198) retornou `TcpTestSucceeded: True` nas portas **1433** e **443**. A 1433 não está bloqueada nesta rede; o perfil de T02 pode rodar daqui com `scripts/fabric_probe.py` ou `src/pipeline/fabric.py`. A ressalva anterior ("1433 bloqueada, timeout") não se confirmou hoje: se voltar a ocorrer em outra rede, as alternativas são VPN/outra rede, pedido de liberação ao TI ou execução dentro do Fabric via `scripts/fabric_deploy.py` sem `--aplicar`.
- **Testes:** `python -m pytest` com 24 testes passando (2026-10-27). A tarefa não tem código novo.
- **Publicação no Fabric:** o único workspace com acesso é `O&L Global - Prod - DA` (produção). Publicar cria 3 notebooks `als_*` e grava em `Files/als_oilmodel/` do `LakehouseOeL`. Decidir com o Caio se vai para lá ou para um workspace/lakehouse de desenvolvimento (`lh_forecast`).
- Confirmar com Diego/Keli a fórmula de março no Forecast 27 e se o status manual (os ~9% fora da regra) deve ser preservado.
