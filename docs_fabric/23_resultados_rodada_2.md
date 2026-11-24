# 23 · Resultados da Rodada 2 no Fabric e Bloco J (17/11/2026)

> Leitura dos arquivos baixados em `data/resultados/` (fora do git) depois do diagnóstico (`als_49`), do backtest (`als_kpi_backtest`, níveis segmento e cliente) e do pipeline (`als_kpi_completo`, corte 01/11/2026). Relatórios HTML gerados por `python scripts/relatorio_rodada.py` em `data/resultados/relatorios/` (técnico e executivo; ficam fora do git porque têm nomes de clientes). Aqui só agregados.

## 1. O que rodou

| Notebook | Resultado |
|---|---|
| `als_49_diagnostico` | 17/17 checagens OK: Python 3.11.8, Spark 3.5, pandas 2.1.4, statsmodels 0.14.0, lightgbm 4.3.0, leitura S360/Zoho, escrita em `Files/als_oilmodel/saida` |
| `als_kpi_backtest` (`niveis="segmento,cliente"`) | Rodou. A 2ª parte (`equipamento`) **não rodou** |
| `als_kpi_completo` | G4 aprovado 137/138; a falha é o G5 (cobertura). `forecast_consumo` 3.731.400 linhas (era 10,7 mi), `pct_achieved` 168.972, `alertas` 154, `backtest_metricas` 1.980. `forecast_vendas` ausente (esperado) |

Base: 2,80 mi amostras de nov/23 a out/26, 3.007 clientes, 165.932 equipamentos, 33 segmentos.

## 2. Backtest (WAPE médio h1–h6; origens nov/25–abr/26)

| Nível | Adotado | Erro | Régua | Erro da régua | Viés | Motivo |
|---|---|---|---|---|---|---|
| segmento | Theta | 14,4% | MM12 | 21,4% | −2,1% | passa G3 nos 6 horizontes (ganho médio 29,3%) e viés ≤ régua |
| cliente | MM3 | 46,7% | MM3 | 46,7% | −7,3% | nenhum candidato passou G3 + viés |

WAPE por horizonte (h1 → h6): cliente LightGBM 34,7 → 45,2; Theta 32,8 → 53,4; MM3 39,8 → 49,2; MM12 48,6 → 47,3; ingênuo 63,0 → 56,8. Segmento Theta 9,9 → 18,4; LightGBM 15,5 → 18,3; MM12 24,6 → 18,6.

- **LightGBM no cliente** ganha da régua nos 6 horizontes (G3 ok, ganho médio 9,6% nos recortes; 12% na média por horizonte), mas o viés mediano é **−17,5%** contra −7,3% da régua: foi barrado pela regra do viés. Subprevê de forma sistemática.
- Segmentos grandes bem previstos pelo Theta: Sugar cane 8%, Mobile 8%, Grains 9%, `sem_segmento` 10%, Construction 14%. Erro alto só em segmentos pequenos (Intermodal 246%, Mid-stream 196%, Forestry 135%).
- **Segmentos duplicados por grafia:** `Extraction (Up-stream)` × `Extraction Up Stream`; `Mid Stream` × `Mid-stream`.

## 3. Calibração da faixa p10–p90

- Segmento: cobertura validada 80,2% em todos os horizontes (no alvo). `q_lo` 0,37–0,40, `q_hi` 1,45–1,92.
- Cliente: cobertura validada 92,8–94,0% (alvo 80%). `q_lo = 0` e `q_hi` no teto de 3,0 em h2–h6: contagens pequenas e muitos zeros empatam os quantis da razão.
- G5 reprovado: 233/396 linhas de `backtest_metricas.cobertura` a mais de 10 p.p. de 80%. O gate lê a cobertura bruta de todos os modelos, não a calibrada do adotado.
- A faixa do total é a soma das faixas dos **segmentos** (o relatório soma o nível segmento), cada uma com a razão p10/p90 calibrada em conjunto para todos os segmentos (0,37–1,92), como se os erros andassem juntos: ±66% do p50. *(Corrigido em 17/11: a primeira leitura atribuía a faixa à soma dos clientes.)* Do 7º mês em diante p10 = p90 = p50 (só 6 horizontes calibrados).

## 4. Previsão do total

- Próximos 3 meses: 239,6 mil (+21,1% sobre o mesmo período do ano anterior); 12 meses realizados: 899,5 mil (−6,4%).
- **p50 plano:** 79,8 a 80,3 mil/mês de nov/26 a abr/27 (0,6% de variação). Nov–abr do ano anterior ficou 16,8% abaixo da média anual (dez–fev ≈ 62 mil/mês). Causa (achada na T65): o total do relatório é a soma dos segmentos, e o Theta rodava com `use_test=True`; o teste de autocorrelação do statsmodels não aprova a sazonalidade nas séries de segmento de 36 meses, então o Theta saía só com tendência. *(A primeira leitura atribuía à soma das MM3 dos clientes.)*
- Referência sazonal simples (mesmo mês do ano anterior × tendência dos últimos 6 meses fechados, −8,2%): ≈ 181,7 mil em nov–jan.
- O último mês (out/26) entrou com ~54–56% lançado no dia do fechamento (78,8 mil; deve fechar perto de 91,7 mil) e puxa a MM3 para baixo.

## 5. Potencial, alertas e defasagem

- % Achieved 89%: potencial 1,01 mi/ano, 267,2 mil não capturadas; 64% do espaço em Sugar cane. Em 11/11 o potencial estava 100% vazio.
- Clientes por faixa de % Achieved: < 50%: 393 (19,6%); 50–80%: 688; 80–100%: 271; > 100%: 649 (32,4%).
- Segmentos com % Achieved > 100%: `sem_segmento` (109%), Lubricants (200%), Railway, Road, Preparation, Generators, Maritime and Waterway. Indica benchmark de grupos pequenos ou misturados.
- Alertas: 280 (11/11, todos queda) → **154** (124 queda + 30 sem envio, base ≥ 50). Falso positivo histórico (mai–ago/26): queda 33% (122/365 voltaram em 2 meses), sem envio 9%.
- Defasagem: fração do mês lançada após 0/7/15/30/60/90 dias = 54/72/85/93/98/99%.

## 6. Problemas nos arquivos baixados

- CSVs com exatamente 1.000 linhas estão cortados no limite da exportação: `back_metricas`, `consumo_als`, `forecast_consumo_v2`, `potencial_alcancado(_v2)`, `previsoes`, `tabela`. Totais só pelos relatórios da célula final.
- `erro_por_mes.csv` é idêntico a `erro_por_cliente.csv`: o erro por mês (doc 05) não foi lido. Exportar de novo.

## 7. Metas da Rodada 2 (doc 22 Passo D)

| Meta | Resultado |
|---|---|
| Modelo por nível ≠ ingênuo | ✅ Theta (segmento), MM3 (cliente) |
| Cobertura p10–p90 entre 0,75 e 0,85 | ✅ segmento 0,80 · ❌ cliente 0,93 |
| Clientes com potencial | ✅ preenchido |
| % Achieved | ✅ 89% no total |
| `forecast_consumo` ≈ 4 mi linhas | ✅ 3,73 mi |
| Alertas queda × sem envio, base mínima | ✅ 124 + 30 |
| Backtest do nível equipamento | ❌ não rodado |

## 8. Bloco J · ajustes do modelo (BACKLOG T63–T68)

| Item | O quê | Ataca |
|---|---|---|
| J1 (T63) | Completar o último mês pela curva de defasagem antes da MM3, do Theta e dos alertas | subprevisão, falsos alertas |
| J2 (T64) | LightGBM do cliente com correção de viés por horizonte (ou média LGBM+MM3); reavaliar G3 + viés | erro do cliente (~12% menos) |
| J3 (T65) | Theta com sazonalidade forçada; clientes reconciliados ao segmento | p50 plano |
| J4 (T66) | Calibração do cliente por faixa de volume, sem teto; faixa do total calibrada no total; G5 lê a cobertura calibrada do adotado | cobertura 93%, faixa ±66%, G5 |
| J5 (T67) | Queda medida sobre mês completado ou confirmada em 2 meses; medir novo falso positivo (meta < 20%) | 33% de falso positivo |
| J6 (T68) | Benchmark do potencial com grupo mínimo, `sem_segmento` fora, grafias de segmento normalizadas | % Achieved > 100% em grupos inteiros |

### J1 / T63 · feito (17/11/2026)

- `acompanhamento.fatores_completude` e `completar`: fator = 1 ÷ fração já lançada na data da leitura (hoje, quando o notebook lê a base), **relativa ao fim da curva (90 dias)**; mês com fração < 0,5 ou ≥ 0,995 fica igual. `acompanhamento.alertas_observados` devolve o `valor_atual` observado e registra no `detalhe` o valor completado.
- `dev.gerar(..., completude=curva)`: a série completada alimenta os modelos (`forecast_consumo(serie_modelo=...)`) e os alertas; realizado, potencial e % Achieved continuam no observado. O `als_kpi_completo` calcula a curva antes do `gerar` e imprime o fator dos últimos 3 meses.
- Efeito estimado com a curva e a série da Rodada 2 (leitura 16/11): out/26 78,7 → **91,4 mil** (o relatório do Fabric estimava 91,7 mil); fatores ago 1,005, set 1,027, out 1,161. A MM3 do total sobe de 82,6 para **87,7 mil/mês (+6%)**.
- **Cuidado:** sozinho, o T63 deixa a previsão de dez–fev ainda mais alta. Não rodar no Fabric antes do T65 (sazonalidade pela reconciliação com o segmento).
- O falso positivo de 33% foi medido em meses maduros (mai–ago/26), então não vem da defasagem: o T67 precisa da confirmação em 2 meses, não só do mês completado.
- Testes: `tests/test_dev.py::test_completar_ultimo_mes_pela_defasagem` e `::test_gerar_com_completude_muda_modelo_e_alertas_nao_o_realizado`. Pacote regerado (células de fonte do `src/` e a célula do `gerar` do `als_kpi_completo`; o `als_kpi_backtest` também embute o `acompanhamento.py`).

### J2 / T64 · código e testes prontos; backtest em dados reais pendente (18/11/2026)

- `backtest_fabric.fatores_vies`: fator = Σy ÷ Σyhat por (nível, origem, horizonte), usando só pares cujo alvo já estava realizado na origem (`periodo ≤ origem`); sem par no horizonte usa todos os horizontes; sem nenhum par, 1,0; limitado a [0,5; 2,0]. Com 6 origens mensais, h5–h6 quase nunca têm par do mesmo horizonte nas primeiras origens, por isso o fallback agregado, e a 1ª origem não é corrigida.
- `adicionar_candidatos_vies` acrescenta, no nível cliente e sem retreinar, `lgbm_cv` (lgbm × fator, faixa escalada junto) e `lgbm_mm3` (média do p50 do lgbm e da MM3). `rodar` já os inclui; passam pelo G3 + viés (`vencedores`). `lgbm_mm3` também existe em `modelo()` (adotável em produção); `lgbm_cv` depende do histórico do backtest e fica em `DERIVADOS_SO_BACKTEST` (nunca adotado em produção até o fator ser persistido).
- Testes: `tests/test_backtest_fabric.py` (5 novos, incluindo ausência de vazamento); o arquivo inteiro passa (16).
- **Resultado em dados reais: não obtido.** O backtest local (clientes, lgbm + Theta + régua, 6 origens, h6) foi encerrado pelo sistema por falta de memória (máquina de 16 GB com outros jobs). Não foi repetido. Para rodar: `ALS_PASTA_DADOS=<data>` e `rodar` com `modelos_por_nivel={"cliente": BASELINES + ("lgbm",)}` sobre `base_cliente_mes.parquet` (desde nov/23), com menos memória livre ou lote menor (`TREINO_MAX_SERIES_LGBM`).

### J3 / T65 · feito (17/11/2026)

- `estatisticos._theta`: `use_test=False, method="additive"` (sazonalidade sempre que há 24+ meses).
- `hierarquia.reconciliar_clientes` + `dev.forecast_consumo(reconciliar=True)`: com modelo no segmento, os clientes de cada segmento × mês são escalados para somar o p50 do segmento (p10/p90 pelo mesmo fator). Equipamento não é reconciliado.
- Backtest local (`data/base/base_cliente_mes.parquet`, histórico desde nov/23, origens nov/25–abr/26, h1–h6, WAPE agregado):

| Modelo (segmento) | WAPE segmento | viés | WAPE total (soma) |
|---|---|---|---|
| Theta como estava (com teste) | 30,3% | −3,7% | 19,1% |
| **Theta sazonal aditivo (adotado)** | **24,4%** | +8,5% | **11,2%** |
| Theta sazonal multiplicativo | 23,8% | +10,4% | 11,6% |
| ETS amortecido sazonal | 26,3% | +7,9% | 11,7% |
| MM12 (régua) | 25,7% | +10,0% | 13,5% |

  Viés positivo em todos (exceto MM3): as origens caem no ano de queda de ~8%. Aditivo escolhido por errar igual ao multiplicativo com viés abaixo da régua (a regra G3 + viés do Fabric decide de novo).
- Cliente (MM3) reconciliado ao Theta sazonal: WAPE 49,7% → 48,4% (melhor em h1–h4, pior em h5–h6); viés 0,4% → +8,5%, herdado do segmento.
- Previsão do total com corte out/26 na base local (dados até set/26): Theta antigo 72 mil/mês plano; sazonal out–mar 75,5 / 60,6 / 46,5 / 48,1 / 49,1 / 57,4 mil. O vale de dez–fev aparece; o nível baixo vem da base local sem o último mês completo (o T63 corrige no Fabric).
- A faixa do total continua larga: tratada na T66 (abaixo).
- `src/pipeline/dev.py` está com ~25 mil caracteres, no limite de uma célula do pacote (`test_fabric_colar`); código novo do pipeline deve ir para outros módulos.

### J4 / T66 · feito (18/11/2026)

- **Faixa do cliente por volume** (`calibracao.fatores`, `FAIXAS_VOLUME = {"cliente": 3}`): tercis do yhat (> 0) do modelo adotado; a tabela `calibracao` ganhou `faixa` (0 = sem faixa), `vol_min` e `vol_max`, e a chave virou modelo × nível × horizonte × faixa. `aplicar` acha a faixa de cada previsão pelo próprio yhat; célula com poucas amostras (`min_n`) não desloca as bordas das outras. Tabela antiga (sem `faixa`) continua aplicando como antes.
- **O "teto 3,0" era empate, não limite no código:** em contagens pequenas, > 10% dos meses têm y = 0, o quantil inferior da razão empata em 0 e o superior ia a 3,0. `_quantis_razao`: o nível do limite superior sobe só o quanto a cauda de baixo excluiu (sem empate = (1+alvo)/2 como antes; com a cauda em 0 = alvo). Nenhum valor fixo foi removido do código porque não havia.
- **Cobertura só conta previsão > 0.** Com yhat = 0 a faixa é [0, 0] e o y = 0 conta como acerto: na base local 79% das linhas de cliente são assim (y = 0 em 98% delas) e inflavam a cobertura para ~94%, mesmo com a razão calibrada. `cobertura_calibrada` passou a medir as linhas com yhat > 0; `cobertura_depois` da calibração já era assim.
- **Faixa do total no próprio total:** `calibracao.agregar_total` soma os segmentos do modelo adotado por origem × mês (descarta par com segmento faltando) e `fatores` calibra a razão y ÷ yhat do total juntando os horizontes (`nivel = total`, `horizonte = 0`, 36 pares com as 6 origens; piso `MIN_N_TOTAL = 12`). `relatorio.resumo(extras={"calibracao": ...})` troca p10/p90 do total por p50 × `q_lo`/`q_hi`; sem a linha do total, mantém a soma dos segmentos.
- **G5 lê a cobertura calibrada do adotado:** `contrato.validar(..., cobertura_calibrada=)` e `validar_todas(..., cobertura_calibrada=)` avaliam nível × horizonte (inclui `total`, horizonte 0) em vez das linhas brutas de todos os candidatos; sem o argumento, cai na cobertura bruta como antes. Ligado em `dev.gravar`, `als_50`, `als_51`, `relatorio_saidas`, `conferir_saida` e `auditoria` (que lê `backtest/cobertura_calibrada.parquet`). `backtest_fabric.ler_cobertura_calibrada` lê o arquivo.
- Backtest local (`data/base/base_cliente_mes.parquet`, origens nov/25–abr/26, h1–h6, Theta no segmento e MM3 no cliente, calibração e cobertura no mesmo backtest como no Fabric):

| Recorte | Antes (T65) | Depois (T66) |
|---|---|---|
| Cliente, cobertura (todas as linhas) | 93,8–94,5% | 93,8–94,5% (inflada pelos zeros; não é a medida certa) |
| Cliente, cobertura com yhat > 0 | — | **80,0–80,3%** (h1–h6) |
| Segmento, cobertura | 78,6–79,7% | 78,6–79,7% (sem mudança) |
| Total, cobertura (6 origens × 6 h juntos) | — | 77,8% |
| Total, meia-faixa relativa | ±87,7% (soma dos segmentos) | **±11,1%** |
| Cliente, `q_hi` por faixa (h1 → h6) | 3,0 em quase todos | faixa 1: 2,0–2,4 · faixa 2: 1,6–1,9 · faixa 3: 1,6–2,2 |

  A faixa do total de ±11% (era ±66% no Fabric, ±88% aqui com os mesmos segmentos) vem de os erros dos segmentos não andarem juntos; mede-se em só 6 origens, então vale reconferir na rodada do Fabric.
- Rodada 2 do Fabric a refazer para confirmar: cobertura do cliente (meta 0,75–0,85) e G5.
- Testes: `tests/test_calibracao_faixas.py` (faixas, tabela antiga, bordas com célula ausente, total, empate em zero, G5), `tests/test_backtest_fabric.py::test_avaliar_calibra_cliente_por_faixa_e_total_no_proprio_total` e `::test_relatorio_usa_a_faixa_calibrada_do_total`. O contrato `calibracao` (G4) ganhou `faixa`, `vol_min`, `vol_max` e o nível `total`. Pacote regerado: `python scripts/fabric_colar.py`.

Depois: regerar o pacote (`python scripts/fabric_colar.py`) e uma nova rodada no Fabric (backtest segmento+cliente, depois equipamento, e o completo), reexportando `erro_por_mes`.

### J5 / T67 · feito (24/11/2026)

- **Mês completado:** já vale desde o T63. `dev.gerar` passa a série completada (`acompanhamento.completar`) aos alertas e `alertas_observados` devolve o observado. Como o falso positivo foi medido em meses maduros, o completado não muda o número abaixo; ele evita o alerta falso do último mês ainda chegando.
- **Confirmação em meses seguidos** (`features.alertas.confirmar_queda`, `CONFIRMAR_MESES = 3`): a queda só alerta se o mês avaliado e os n − 1 meses anteriores estiveram > 20% abaixo do próprio mês do ano anterior. Mês sem linha quebra a sequência; mês zerado conta como queda. O `sem_envio` não muda (já tinha 5–12% de falso positivo).
  - `dev.alertas(..., confirmar=1)` e `dev.gerar(..., confirmar_alerta=CONFIRMAR_MESES)`. No notebook `als_kpi_completo` é o parâmetro `ALS_CONFIRMAR_ALERTA` (vazio = 3). O `detalhe` do alerta registra "confirmada em n meses".
  - `backtest_fabric.falso_positivo_alertas(..., confirmar=n)` ganhou a coluna `confirmar`. O `als_kpi_backtest` grava as linhas com 1 e com 3 meses, e o relatório do backtest mostra as duas.
- **Backtest local** (`data/base/base_cliente_mes.parquet` desde jan/24, 2.910 clientes com amostra, base ≥ 50, falso positivo = voltou a ≥ 80% da base em até 2 meses):

| Período avaliado | 1 mês (antes) | 2 meses | **3 meses (adotado)** |
|---|---|---|---|
| mai–ago/26 (mesmo recorte da Rodada 2; ago só tem set depois) | 30,6% (112/366) | 22,4% (49/219) | **18,6% (29/156)** |
| mai–jul/26 (janela de 2 meses completa) | 32,0% (85/266) | 23,1% (39/169) | **17,1% (21/123)** |
| jul/25–jul/26 (13 meses) | 35,2% (409/1.163) | 26,2% (177/675) | **18,8% (88/467)** |

  O recorte de 1 mês reproduz o Fabric (33%, 122/365). Mês a mês, 3 meses ficam entre 10% e 31% (set/25 é o pior). Em média, cerca de 36 quedas por mês em vez de 90.
- **Por que 3 meses:** só 3 meses ficam abaixo da meta de 20% nos três recortes. Com 2 meses fica entre 22% e 26%. Variantes testadas e não adotadas (mai–jul/26 · 13 meses): 2 meses com limiar 25% (20,0% · 24,1%); 2 meses com limiar 30% (16,7% · 20,4%, mas muda a RN-05, que é regra do negócio); 2 meses somando a queda contra a MM3 (20,7% · 26,1%).
- **Custo:** o alerta de queda sai 2 meses depois do início da queda. O `sem_envio` continua no 1º mês. Se o negócio preferir o aviso mais cedo, usar `ALS_CONFIRMAR_ALERTA=2`: cerca de 23–26% de falso positivo.
- Testes: `tests/test_alertas.py` (5 de `confirmar_queda`), `tests/test_dev.py::test_alerta_de_queda_confirmado_em_2_meses` e `::test_sem_envio_nao_depende_da_confirmacao`, `tests/test_backtest_fabric.py::test_falso_positivo_com_confirmacao_em_2_meses` e `::test_frases_do_relatorio_separam_a_confirmacao`. Os testes antigos de `gerar` com série sintética fixam `confirmar_alerta=1`.
- Na próxima rodada do Fabric, confirmar o número com `falso_positivo_alertas.parquet` (linhas `confirmar = 3`) e conferir se `alertas` continua com linhas (o G4 exige `alertas` não vazia).

### J6 / T68 · feito (18/11/2026)

- `potencial.normalizar_segmento`: unifica grafias pela chave sem pontuação/espaço (`Mid Stream` → `Mid-stream`; `Extraction Up Stream` → `Extraction (Up-stream)`); nulo ou vazio vira `sem_segmento`. `taxas_cliente` passa a usá-la.
- `potencial.benchmark`: `sem_segmento` sai da população de similares (seus clientes caem no nível global, sem formar grupo próprio nem puxar o dos outros). Tamanho mínimo do grupo `min_clientes`: **5 → 10** clientes; abaixo disso sobe segmento×família×porte → segmento×família → segmento (sem família/porte) → global.
- Testes novos em `tests/test_potencial.py` (grafias, sem_segmento fora, fallback para segmento, padrão 10).
- **Não medido:** o novo % Achieved por segmento (Lubricants 200%, `sem_segmento` 109%) só sai ao rodar `23_potencial.py` com os dados reais na integração. O mínimo de 10 é escolha a validar nesse número; ajuste via `ParametrosPotencial.min_clientes`.
