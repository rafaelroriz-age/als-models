# Critérios de Sucesso e Avaliação

## Contexto

Hoje **não há medição de assertividade** do forecast. O sucesso passa a ser medido retroativamente, com uma linha de base desde o início.

## Métodos de avaliação

1. **Snapshot mensal** — congelar o forecast previsto a cada mês e comparar com o faturamento/consumo realizado.
2. **Reconstrução retroativa** — aplicar a regra atual "como se fosse" cada mês passado sobre o histórico do Fabric e comparar com o realizado (gera linha de base imediata).
3. **Validação de dados:** gates G0–G5 (pandas + pytest) nos notebooks `als_*` e nos testes locais, como parte da metodologia. Cobrem a acurácia do modelo e também a sanidade dos dados. Great Expectations saiu do plano (D25).

## Métricas

| KPI | Métrica |
|-----|---------|
| Consumo de amostras | MAPE / MAE por mês, por segmento e por cliente |
| Vendas: faturamento | MAPE / MAE por mês, por segmento e por cliente |
| Vendas: EBIT (target separado) | MAPE / MAE por mês e por segmento |
| Convergência | Acompanhar o erro ao longo do mês (a planilha atual converge perto do dia 20) |

## Formato do snapshot e da reconstrução (implementado em `src/backtest/snapshot.py`, T12)

**Snapshot** = uma linha por (corte, modelo, id, período previsto), gravado em `<raiz>/corte=YYYY-MM-DD/snapshot.csv` (`gravar_snapshot` / `ler_snapshots`; raiz em `data/` ou `Files/als_oilmodel/`, nunca sobre tabelas existentes do Fabric). Uma data de corte por arquivo; regravar a mesma data substitui só aquele arquivo.

| Coluna | Significado |
|---|---|
| `corte` | data em que o forecast foi congelado |
| `versao_modelo` | rótulo/versão do modelo (commit do git; MLflow fora do plano, D25) |
| `versao_dados` | hash de 12 caracteres da série de treino (`versao_dados()`), independente da ordem das linhas |
| `modelo`, `id` | modelo candidato e entidade prevista (cliente/equipamento/compartimento) |
| `periodo`, `horizonte` | mês previsto (1º dia) e meses entre o mês do corte e o previsto (0 = mês corrente) |
| `yhat` (+ `yhat_lo`, `yhat_hi`, `segmento` se existirem) | previsão, intervalo e segmento |

**Reconstrução retroativa** (`reconstruir`): para cada data de corte passada o modelo é reexecutado só com linhas `disponivel_em ≤ corte` (sem a coluna, o mês fica disponível no último dia dele), sem ver o futuro; produz snapshots no mesmo formato, com a linha de base imediata.

**Erro** (`erro_por`): MAPE (ignora y=0), WAPE, MAE, viés e sMAPE por qualquer combinação de `periodo`, `segmento`, `id`, opcionalmente fixando o `horizonte`. **Convergência** (`convergencia`): erro de cada mês-alvo em função de `dias_para_fim` (fim do mês-alvo − corte); cortes depois do fim do mês são descartados. Requer vários cortes dentro do mês (ex.: dias 5, 10, 20, 31) para ver a curva (a planilha atual converge perto do dia 20).

Status: validado só com dados sintéticos (`tests/test_snapshot.py`); sem números reais até a T14/T15.

## Medição real (17/11/2026, Rodada 2)

WAPE médio h1–h6 no backtest do Fabric: segmento (Theta) 14,4%, h1 9,9% → h6 18,4%; cliente (MM3) 46,7%. Por segmento (Theta): Sugar cane 8%, Mobile 8%, Grains 9%, Construction 14%. Cobertura p10–p90 calibrada: segmento 80%, cliente 93%. Erro **por mês** ainda não lido (export errado). Detalhe em [23](23_resultados_rodada_2.md).

## Critérios complementares

- **Convergência temporal**: o forecast semanal deve convergir para o realizado à medida que o período avança.
- **Correlação consumo→venda**: quantificar corretamente a relação entre amostras processadas e faturamento (a "projeção por amostra" da planilha).
- **Sinais de ação**: detectar queda >20% nas amostras e "compartimento churn" (a avaliação de valor comercial, além da acurácia pura).
- **Calibração de incerteza** (se intervalo for entregue): a faixa reportada deve conter o realizado na proporção declarada. Medida (T66): cobertura calibrada do **modelo adotado** por nível × horizonte, só com previsão > 0 (previsão 0 dá faixa [0, 0] e acerta y = 0 por construção); alvo 0,80 ± 0,10 (G5, aviso). Cliente calibrado por faixa de volume; total calibrado no próprio total com os horizontes juntos. Backtest local: cliente 80,0–80,3%, segmento 78,6–79,7%, total 77,8% ([23](23_resultados_rodada_2.md) §8). T132: só previsão > 0 calibra, o total tem fator por horizonte e as faixas vão até h12 nos três níveis (seção T132 abaixo).

- **Leitura honesta do KPI 2 no relatório (T120, 01/12/2026, `src/serving/relatorio_vendas.py`):** (1) o cartão "Mês corrente" só compara o faturado com o p50 quando a previsão é do mesmo mês da leitura; leitura de 30/11 com previsão começando em dez/26 mostra "nov/26 sem previsão nesta rodada; a previsão começa em dez/26" (antes: 110% contra o p50 de dezembro). (2) O filtro por país/laboratório rateia o churn do total pela base (recorrente + não recorrente) de cada cliente e reescala p10/p50/p90 dos clientes para que a soma bata com o total (`_ratear_churn`): com tudo marcado o executivo mostra o mesmo total que sem filtro (antes R$ 6,46 mi → 6,65 mi). (3) `aviso_sazonal`: nos 3 primeiros meses previstos, se o mesmo mês do ano anterior desviou ≥ 15% da média dos últimos 12 meses, o executivo ("Como ler") e o técnico ("Limitações") dizem que a previsão é plana e o realizado tende a ficar abaixo/acima do p50 (dez/25 R$ 4,93 mi × média ~R$ 6,9 mi × p50 dez/26 R$ 6,46 mi). Complementa o aviso de escopo da D44. Testes em `tests/test_relatorio_vendas.py`.

- **Sazonalidade e "recorrente" nos dois KPIs (T125, 01/12/2026):** helper comum `src/serving/avisos.py` (`meses_fora_do_padrao`, `LIMIAR_SAZONAL = 0,15`, 3 primeiros meses previstos). Para cada mês previsto, o mesmo mês do ano anterior contra a média dos 12 meses **maduros** (D43: no consumo, `relatorio._maduros` com a curva de completude; no vendas, meses antes do corte); entra no aviso se o desvio for ≥ 15% e a previsão não repetir esse desvio (|desvio do ano anterior − desvio da previsão contra a média dela| ≥ 15%; previsão sazonal que já reproduz o vale não gera aviso). Tudo calculado da série da rodada. Consumo técnico: item "**Sazonalidade:**" em Cuidados de leitura (`relatorio_texto.aviso_sazonal`, fato `sazonal`); consumo executivo: aviso no topo da Visão geral (`relatorio_executivo.aviso_sazonal`, total sem filtro; lê `completude.parquet` da pasta da saída, a curva vale na data da leitura diária ou no corte); vendas (`relatorio_vendas.aviso_sazonal`) passou a usar o mesmo helper. Na rodada de 01/12 o consumo previa 78,1 mil/mês contra 55–64 mil em dez–fev dos últimos 3 anos. "Recorrente" com universo explícito: consumo = classe do S360 (amostras; frase em Cuidados de leitura com o nº de recorrentes de `resumo_cliente`, 720 em 01/12; filtro "Classe do cliente (S360)" e coluna "Classe (S360)" no executivo); vendas = classe do Forecast 27 (faturamento do Protheus; seção "Classes de cliente (Forecast 27)" com a frase e o nº de recorrentes de `vendas_classes`, 222 em 01/12; legenda "recorrente (Forecast 27)" no executivo). Mesma regra (≥ 6 de 12 meses e último nos 90 dias), bases diferentes: os números não se comparam. Testes em `tests/test_t125_sazonal_recorrente.py`.

- **G6 · acerto do Data Agent (T75, 24/11/2026):** perguntas-ouro de negócio (até 30: KPI 1 por cliente, segmento e total; potencial; alertas; churn; frascos; KPI 2; backtest; cenários quando houver) com a resposta esperada calculada da rodada mais recente das tabelas Gold `als_fc_*` (`src/gates/agente.py`). Acerto: número dentro de 2% (mínimo 0,5) do esperado, fração dentro de 1 p.p., lista com ≥ 60% dos nomes esperados, texto com o termo esperado; lê formatos pt-BR e en, "%" e "mil". **Meta: ≥ 80% de acertos** no geral (o acerto por tema é informativo). Tema sem dado (ex.: frascos antes da T77) entra como pergunta de texto que exige o agente dizer que o número ainda não existe. Notebook `als_kpi_avaliacao_agente` (`notebooks/50_dev/als_57_avaliacao_agente.py`, SDK `fabric-data-agent-sdk`, a confirmar na 1ª execução) grava o placar em `Files/als_oilmodel/saida/g6/`. Testes: `tests/test_gate_agente.py`.

## Candidatos sazonais no backtest do consumo (T127, 02/12/2026)

**O que entrou.** Dois candidatos em `src/models/baselines.py`, no segmento e no cliente (`backtest_fabric.SAZONAIS`):

- **`sazonal_tendencia`** (ingênuo sazonal × tendência a/a): yhat(t) = y(t − 12) × fator. O fator é a soma dos últimos 6 meses maduros dividida pela soma dos mesmos meses do ano anterior, limitado a 0,5–2,0. `descartar=n` tira do cálculo os n meses finais ainda imaturos; no backtest é 0, porque a série já está fechada. Sem o mês t − 12, usa a média dos últimos 3 meses.
- **`media12_indice`** (média de 12 meses × índice sazonal mensal): yhat(t) = média dos últimos 12 meses × índice do mês de t. O índice é a média do mês nos últimos k anos completos (k ≤ 3) dividida pela média desses 12·k meses. Sem 1 ano completo, o índice é 1.

**Nível total.** É a soma dos segmentos de cada modelo (`calibracao.agregar_total`), e `backtest_fabric.comparar_total` produz `tabela_total` e `vencedor_total` pela mesma regra (G3 + viés). O total fica fora de `vencedores` e do `vencedores.json`: em produção ele é a soma do segmento adotado. `tabela_nivel_horizonte(res)` monta a tabela abaixo.

**LightGBM.** Ganhou `mes_alvo` (mês do ano do mês previsto) e `lag_12_alvo` (o mesmo mês do ano anterior ao mês previsto ÷ escala). O `lag_12` antigo era do mês da origem, não do alvo. Para k ≤ 12, t + k − 1 − 12 ≤ origem: não há vazamento.

**Backtest local.** Comando: `scripts/backtest_local.py --corte 2026-10-01 --desde 2022-10-01 --max-series-lgbm 1500 --lote 500`, sobre `data/base/base_cliente_mes.parquet`, com saída em `data/resultados/backtest_local_202610/`.

- Séries: 33 segmentos e 3.375 clientes com amostra.
- Origens: 6, de out/25 a mar/26, com h1–h6.
- A 1ª rodada, com o LightGBM treinando em até 30 mil séries, foi encerrada pelo sistema por falta de memória (outros jobs na máquina). Na 2ª o lote foi reduzido: treino em 1.500 séries (amostra estável) e previsão em lotes de 500. Há checkpoint por nível × modelo em `_ckpt/`.

WAPE (%) por horizonte, segmento = TODOS. Em **negrito**, o vencedor de cada célula (menor WAPE).

| Nível | Modelo | h1 | h2 | h3 | h4 | h5 | h6 | média | viés médio |
|---|---|---|---|---|---|---|---|---|---|
| total | media12_indice | **5,5** | **6,2** | **5,4** | **5,3** | **7,0** | 8,0 | **6,2** | +3,4% |
| total | ingenuo_sazonal | 7,0 | 8,2 | 7,9 | 8,5 | 8,9 | 9,7 | 8,4 | +7,4% |
| total | theta | 9,0 | 8,8 | 8,7 | 12,7 | 11,5 | 11,1 | 10,3 | +7,0% |
| total | lgbm | 11,6 | 12,4 | 11,2 | 10,6 | 10,4 | 9,0 | 10,9 | +10,6% |
| total | media_movel_12 (soma do segmento adotado) | 19,8 | 18,0 | 14,1 | 11,1 | 7,4 | **6,3** | 12,8 | +8,8% |
| total | sazonal_tendencia | 12,3 | 14,7 | 16,3 | 17,1 | 16,8 | 17,4 | 15,8 | +15,6% |
| total | media_movel_3 | 17,3 | 22,2 | 21,9 | 23,2 | 21,0 | 19,0 | 20,8 | +0,4% |
| segmento | media12_indice | 17,1 | **16,0** | **16,5** | **18,2** | **19,9** | 21,6 | **18,2** | +3,4% |
| segmento | lgbm | 18,1 | 20,5 | 20,9 | 21,2 | 21,6 | 20,5 | 20,5 | +10,6% |
| segmento | theta | **15,0** | 20,7 | 22,4 | 25,1 | 26,5 | 25,6 | 22,5 | +7,0% |
| segmento | media_movel_12 (**adotado**) | 25,1 | 25,7 | 23,9 | 22,6 | 21,0 | **19,5** | 23,0 | +8,8% |
| segmento | ingenuo_sazonal | 28,8 | 25,0 | 23,8 | 23,3 | 23,2 | 22,7 | 24,5 | +7,4% |
| segmento | media_movel_3 | 21,1 | 28,4 | 30,9 | 32,0 | 31,4 | 30,0 | 29,0 | +0,4% |
| segmento | sazonal_tendencia | 22,3 | 26,6 | 30,9 | 34,9 | 36,6 | 38,1 | 31,6 | +15,6% |
| cliente | lgbm (**adotado**) | 37,0 | 39,9 | **42,3** | **43,8** | **45,9** | **46,3** | **42,5** | −4,4% |
| cliente | lgbm_cv (só backtest) | 37,1 | **39,6** | 42,3 | 44,3 | 45,9 | 46,5 | 42,6 | −7,9% |
| cliente | lgbm_mm3 | **36,6** | 42,1 | 45,2 | 46,8 | 47,9 | 47,2 | 44,3 | −1,3% |
| cliente | media_movel_3 | 40,7 | 48,2 | 51,5 | 52,5 | 52,3 | 50,5 | 49,3 | +1,8% |
| cliente | media_movel_12 | 50,6 | 51,5 | 50,6 | 49,4 | 48,9 | 49,0 | 50,0 | +12,1% |
| cliente | theta | 40,0 | 46,3 | 50,0 | 53,5 | 56,3 | 56,5 | 50,4 | +14,9% |
| cliente | media12_indice | 53,1 | 51,3 | 50,6 | 51,6 | 53,4 | 55,1 | 52,5 | +4,4% |
| cliente | ingenuo_sazonal | 67,2 | 63,1 | 61,0 | 60,1 | 59,4 | 58,7 | 61,6 | +11,8% |
| cliente | sazonal_tendencia | 61,2 | 63,0 | 64,5 | 68,0 | 70,9 | 72,7 | 66,7 | +24,5% |

O viés do segmento (TODOS) é igual ao do total: as duas somas são as mesmas. O WAPE difere porque o do segmento soma o erro absoluto de cada segmento.

**Vencedor pela regra do backtest (G3 em todos os horizontes + viés ≤ régua, doc 16 §3):**

- **Segmento: fica a MM12.** O `media12_indice` vence a régua em 5 de 6 horizontes, com 16,6% de ganho médio, e tem viés de +3,4% contra +8,8%. Perde só no h6 (21,6% × 19,5%), e por isso não passa o G3.
- **Cliente: fica o LightGBM**, com ganho médio de 10,9% sobre a MM3.
- **Total:** nenhum candidato passa o G3. O `vencedor_total` é o ingênuo sazonal (8,4%). O total que vai para produção é a soma da MM12 do segmento (12,8%). O `media12_indice` seria o menor erro do total em h1–h5 (6,2% em média) e só perde para a MM12 no h6 (8,0% × 6,3%).
- **`sazonal_tendencia` perde em todos os níveis:** o fator a/a por série amplifica a variação e o viés fica em +15,6% no total.

**Vale dez–fev, total.** Origens que alcançam dez/25–fev/26, 9 pares. O realizado somou 556,6 mil.

| Modelo | Erro da soma | WAPE |
|---|---|---|
| media12_indice | −3,7% | 3,7% |
| ingenuo_sazonal | 0,0% | 4,5% |
| theta | −2,3% | 5,7% |
| sazonal_tendencia | +13,3% | 14,0% |
| lgbm | +17,4% | 17,4% |
| media_movel_12 | +29,0% | 29,0% |

Na origem nov/25, a previsão de dez/jan/fev foi:

- MM12: 79,4 mil/mês, plana.
- `media12_indice`: 57,9 / 59,3 / 60,2 mil.
- Realizado: 62,4 / 62,9 / 60,8 mil.

O p50 plano de 01/12 que a auditoria apontou é a MM12 do segmento somada.

**Atributo sazonal do LightGBM: sem ganho medido.** Mesma rodada e mesmo lote, sem `mes_alvo`/`lag_12_alvo`:

| Nível | Com o atributo | Sem o atributo |
|---|---|---|
| Cliente (WAPE médio) | 42,5% | 42,4% |
| Segmento | 20,5% | 19,7% |
| Total | 10,9% | 9,6% |

Os atributos ficam porque a T127 pede, mas não mudam o LightGBM do cliente. O vale continua vindo das séries de segmento, não do modelo do cliente.

**Ponto aberto.** Com a regra estrita (vencer em todos os horizontes), o `media12_indice` não é adotado no segmento, embora erre menos na média, no viés e no vale dez–fev. Adotá-lo exige mudar a regra do G3 (ex.: ganho médio + não perder mais de X p.p. em nenhum horizonte) ou o horizonte avaliado. É decisão a levar ao 13, não tomada aqui. Esta medição foi feita na base local; a rodada do Fabric (als_52) repete a comparação com os mesmos candidatos.

**Testes.** `tests/test_t127_sazonal.py` (15), com série sintética multiplicativa e queda a/a, cobre:

- a reprodução exata do crescimento a/a e do padrão estável;
- o limite do fator e os meses imaturos;
- a janela de 3 anos;
- o total fora do `vencedores.json`;
- a tabela nível × horizonte;
- o `mes_alvo`/`lag_12_alvo` sem vazamento;
- o LightGBM aprendendo o vale.

## Segmentos unificados no backtest e a escolha explicada por nível (T135, 02/12/2026)

**Rótulos.** O `backtest_metricas` dos cortes 01/10 (local) e 01/11 (Fabric, `resultados_0112_1949`) trazia "Mid Stream" e "Mid-stream", "Extraction Up Stream" e "Extraction (Up-stream)" como segmentos diferentes. Agora `backtest_fabric.unificar_segmentos` passa todo rótulo por `comparacao.rotular_segmento` e `potencial.normalizar_segmento` (T115), em `series_por_nivel` e em `rodar`. No nível segmento as séries de grafias diferentes são somadas mês a mês antes de prever. Base local (corte 01/10): 32 séries de segmento passam a 30. Os clientes ficam com os mesmos 30 rótulos.

**Backtest local com os rótulos unificados** (`scripts/backtest_local.py --corte 2026-10-01 --desde 2022-10-01 --max-series-lgbm 1500 --lote 500 --sufixo _t135`). O nível segmento terminou inteiro, os 7 modelos. No cliente terminaram as três réguas e o Theta. O sistema encerrou a rodada por falta de memória no LightGBM do cliente, com outros jobs na máquina, e ela não foi repetida. Os checkpoints `*_rot.parquet` ficaram em `data/resultados/backtest_local_202610/_ckpt/`. Segmento = TODOS, h1–h6:

| Nível | Modelo | WAPE por horizonte | WAPE médio | Viés médio | Viés em módulo (regra) |
|---|---|---|---|---|---|
| segmento | media12_indice | 16–22% | 18,2% | +3,4% | 3,7% |
| segmento | lgbm | 18–23% | 20,7% | +10,0% | 10,0% |
| segmento | theta | 15–26% | 22,5% | +7,0% | 7,0% |
| segmento | media_movel_12 (régua, adotado) | 20–26% | 23,0% | +8,8% | 9,4% |
| segmento | ingenuo_sazonal | 23–29% | 24,5% | +7,4% | 7,4% |
| segmento | media_movel_3 | 21–32% | 29,0% | +0,4% | 6,8% |
| segmento | sazonal_tendencia | 22–38% | 31,5% | +15,6% | 15,6% |
| cliente | media_movel_3 (régua) | 41–52% | 49,3% | +1,8% | 6,6% |
| cliente | media_movel_12 | 49–52% | 50,0% | +12,1% | 12,1% |
| cliente | theta | 40–57% | 50,4% | +14,9% | 14,9% |
| cliente | ingenuo_sazonal | 59–67% | 61,6% | +11,8% | 11,8% |

Com a unificação, o segmento quase não muda: LightGBM 20,5% → 20,7% e viés +10,6% → +10,0%; as réguas, o Theta e o `media12_indice` ficam iguais na 1ª casa, e o `sazonal_tendencia` vai de 31,6% a 31,5%. A escolha não muda: segmento na MM12, cliente no LightGBM (rodada completa do 01/10, sem unificação).

**Por que o LightGBM não fica no segmento.** A regra (doc 16 §3, `backtest_fabric.vencedores`) pede duas coisas. O candidato tem de errar menos que a melhor régua em **todos** os horizontes (G3). E o viés médio em módulo, horizonte a horizonte, não pode passar o da régua. Nos dados que existem localmente, o LightGBM falha nas duas condições:

- **Corte 01/10, rótulos unificados.** Perde no h4 (22,6% × 22,6%, empate, e o G3 exige ganhar), no h5 (22,1% × 20,9%) e no h6 (20,5% × 19,5%). Viés: 10,0% contra 9,4% da MM12.
- **Corte 01/11 (Fabric).** Erra 18,0–18,9% contra 18,5–24,6% da MM12, mas perde no h6 (18,9% × 18,5%). Viés em módulo: 6,83% contra 6,82% (média com sinal: +6,8% × +4,1%). O viés da MM12 troca de sinal no h4–h6: +16,9% no h1 e −5,0% no h6.

O enunciado da T135 ("LightGBM 17–22% em todos os horizontes contra MM12 20–24%; o motivo é o viés") vem de uma rodada que não está em `data/`. Nos cortes 01/10 e 01/11 o motivo é o G3 e também o viés. Por isso o texto não traz motivo fixo: `relatorio_backtest.explicacao_niveis` calcula, para cada candidato que erra menos que o adotado na média, os horizontes perdidos e o viés de cada um. A frase entra no relatório do backtest (`frases`) e no técnico do consumo (Confiabilidade, `relatorio._extras` com o `backtest_metricas` da rodada). O `media12_indice` também é explicado: perde só no h6 (21,6% × 19,5%) e o viés não é o problema (3,7% × 9,4%). É o ponto aberto da T127.

**Por que a régua muda de nível.** A régua é, em cada nível, a previsão simples de menor WAPE médio no mesmo backtest:

- **Segmento: MM12** 23,0%, contra 24,5% do ingênuo e 29,0% da MM3. No corte 01/11: 21,3% × 23,7% × 27,4%.
- **Cliente: MM3** 49,3%, contra 50,0% da MM12 e 61,6% do ingênuo. No corte 01/11: 46,6% × 47,2% × 59,3%.

No cliente a diferença entre MM3 e MM12 é pequena (0,6–0,7 p.p.), mas o viés pesa a favor da MM3: +1,8% × +12,1%. O texto do técnico dá os números de cada régua e a leitura: o segmento soma muitos clientes, e a média longa filtra o ruído; o cliente muda de patamar, e a média curta acompanha o atual.

**Ingênuo sazonal puro (repetir o ano anterior).** Erra mais que a régua nos dois níveis e nos dois cortes:

| Corte | Segmento: ingênuo × régua (MM12) | Cliente: ingênuo × régua (MM3) |
|---|---|---|
| 01/10 local | 23–29% (média 24,5%) × 20–26% (23,0%) | 59–67% (61,6%) × 41–52% (49,3%) |
| 01/11 Fabric | 23–26% (23,7%) × 18–25% (21,3%) | 57–63% (59,3%) × 40–50% (46,6%) |

No cliente ele é o pior dos modelos do 01/11 e o segundo pior do 01/10 (só o `sazonal_tendencia` erra mais, 66,7%). No segmento fica no meio: MM3 e `sazonal_tendencia` erram mais. Isso é evidência de que a sazonalidade da T127 entra como **índice sobre o nível** (`media12_indice`: 18,2% no segmento, o menor WAPE médio) e não como repetição do ano anterior: repetir o mês t − 12 carrega o ruído daquele mês, e multiplicá-lo pela tendência a/a (`sazonal_tendencia`) piora ainda mais.

**Testes.** `tests/test_t135_backtest_segmentos.py` (13) cobre:

- grafias somadas no segmento e rótulos de cliente unificados;
- `rodar` com série crua;
- nulo, traço e ponto final;
- idempotência;
- LightGBM recusado por viés, com o viés de cada um;
- horizonte perdido quando o motivo é o G3;
- viés comparado em módulo por horizonte, como na regra;
- empate no arredondamento;
- tabela do contrato (`segmento = 'todos'`);
- frase no técnico do consumo.

## Faixas p10–p90 até 12 meses nos três níveis (T132, 02/12/2026)

**Problema (auditoria de 01/12, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §3).** O backtest mede h1–h6 e a previsão vai até h12. Do 7º ao 12º mês não havia calibração:

- o cliente ficava com a faixa bruta do LightGBM (soma dos p10 ~1,4 mil/mês);
- o segmento (MM12, sem faixa própria) ficava com p10 = p50 = p90;
- o total usava uma razão fixa (0,79/1,09) em todos os meses.

Além disso, de h1 a h6 a calibração do cliente apertava demais: a cobertura ficava em 53,5–55,4%, com alvo de 80%.

**Causa do aperto no cliente.** A calibração usava todas as linhas, mas a cobertura é medida só com previsão > 0. Cerca de 80% das linhas do cliente têm previsão 0, faixa [0, 0] e y = 0, e caem na faixa de volume mais baixa. Nela, o quantil 0,8 do escore dava s ≈ 0 (0,00 a 0,15 na rodada de 02/12), e a faixa das previsões pequenas sumia.

**O que mudou (`src/models/calibracao.py`).**

- **Só previsões > 0 calibram**, a mesma população da cobertura medida (`calibracao.cobertura`).
- **Razão não estreita com o horizonte:** num mesmo recorte (modelo × nível × faixa de volume), `q_lo` e `q_hi` do horizonte h nunca são mais estreitos que os do h − 1.
- **Total com fator por horizonte.** Um modelo só para todos os horizontes: log(y ÷ ŷ) = m + z × h^0,5, com m = mediana. Os quantis 10/90 de z juntam os pares de todos os horizontes. A tabela sai com uma linha por horizonte, de 1 a 12, e a faixa abre com h. Antes era uma linha no horizonte 0.
- **`estender`:** horizonte além do último medido herda o último medido (h_m).
  - Razão: abre em escala log, q(h) = q(h_m)^√(h ÷ h_m).
  - Fator: mantém o s, porque a faixa bruta dos quantis do LightGBM já abre com o horizonte.
  - `aplicar` estende sozinho. Um `calibracao.parquet` antigo, ou o backtest do Fabric em h6, já dá faixa de h7 a h12.
- **Relatórios.** `razoes_total` alimenta o técnico (`relatorio._faixa_total_calibrada`) e o executivo (`faixa_total`). Os dois agora levam uma razão por mês previsto, e o JS do executivo lê a razão do mês. Uma tabela antiga (horizonte 0) continua valendo para todos os meses.
- **Cobertura do total:** segue com os horizontes juntos (horizonte 0 em `cobertura_calibrada`). Com 6 origens, cada horizonte tem 6 pares, e um par vale 16,7 p.p.

**Medição.** Comando:

```text
scripts/backtest_local.py --corte 2026-10-01 --h 12 --h-selecao 6 \
  --modelos segmento=media_movel_12,cliente=lgbm --fixos segmento=media_movel_12,cliente=lgbm \
  --max-series-lgbm 1500 --lote 500
```

- Origens: 6, de abr/25 a set/25, com h1–h12. O LightGBM do cliente levou 974 s.
- Adotados fixos: os do backtest h6.
- Saída em `data/resultados/backtest_local_202610_h12/` (`cobertura_por_horizonte.csv`).

Cobertura (%) só com previsão > 0. Linha sem faixa conta como p10 = p50 = p90, como em `backtest_fabric.prever`. "Antiga" é a calibração de antes da T132, refeita sobre as mesmas previsões.

| Nível | Calibração | h1 | h2 | h3 | h4 | h5 | h6 | h7 | h8 | h9 | h10 | h11 | h12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cliente | antiga (h1–h6) | 57,5 | 58,0 | 58,3 | 58,1 | 57,6 | 57,4 | 79,3 | 78,2 | 77,8 | 77,7 | 76,4 | 75,2 |
| cliente | nova, h1–h6 + extensão | 80,3 | 80,2 | 80,0 | 80,2 | 80,2 | 80,0 | 80,4 | 79,4 | 78,6 | 78,3 | 77,5 | 76,7 |
| cliente | nova, h1–h12 medidos | 80,3 | 80,2 | 80,0 | 80,2 | 80,1 | 80,0 | 80,0 | 80,0 | 80,0 | 80,0 | 80,0 | 80,0 |
| segmento | antiga (h1–h6) | 79,6 | 79,6 | 79,6 | 79,6 | 79,6 | 79,6 | 0,0 | 0,0 | 0,0 | 0,0 | 0,0 | 0,0 |
| segmento | nova, h1–h6 + extensão | 79,6 | 80,1 | 79,6 | 81,2 | 79,6 | 79,6 | 80,1 | 79,6 | 79,6 | 78,5 | 76,9 | 78,0 |
| segmento | nova, h1–h12 medidos | 79,6 | 80,1 | 79,6 | 81,2 | 79,6 | 79,6 | 80,1 | 79,6 | 79,6 | 79,6 | 79,6 | 79,6 |

Total, horizontes juntos (72 pares):

| Calibração | Cobertura | Faixa h1 | Faixa h12 |
|---|---|---|---|
| antiga (razão fixa) | 80,6% | 0,77–1,15 | 0,77–1,15 |
| nova, h1–h12 medidos | 77,8% | 0,87–1,07 | 0,70–1,42 |
| nova, h1–h6 + extensão | 88,9% (h7–h12: 36 de 36) | 0,93–1,13 | 0,63–1,20 |

A faixa do total vem como razão sobre o p50.

**Somas na última origem (set/25), em amostras/mês, cliente.** É a mesma leitura que a auditoria fez.

- **Antes:**
  - h1–h6: soma dos p10 de 9,5 a 21,9 mil.
  - h7–h12: soma dos p10 de **~620**, contra p50 de ~74 mil.
  - h7–h12: soma dos p90 de 151–166 mil.
- **Depois (h1–h6 + extensão):**
  - h7–h12: soma dos p10 de 10,0–10,6 mil e dos p90 de 142–156 mil.
- **Segmento, h7–h12:**
  - antes, p10 = p90 = p50 (80,5 mil);
  - depois, 21,2 → 14,1 mil (p10) e 151 → 184 mil (p90).

A soma das faixas dos clientes não é a faixa do total. Ela só mostra que a faixa de cada cliente deixou de colapsar. A faixa do total é a do próprio total.

**Leitura.**

- **Cliente e segmento:** perto de 80% em todo horizonte, dentro do G5 (0,80 ± 0,10). A extensão de h6 para h12 perde até 3,3 p.p. no cliente em h12 (76,7%).
- **Total:** a cobertura por horizonte não dá para calibrar com 6 origens.
  - O erro da MM12 no total é um viés sazonal do mês-alvo, não uma dispersão que cresce com h: a média de log(y ÷ ŷ) vai de +0,12 (h1) a −0,19 (h7) e volta a 0 (h12).
  - O expoente de h estimado dos dados não é estável entre rodadas: 1,39 com h1–h6 destas origens, −0,17 com h1–h12, 0,13 com as origens do backtest h6. Ficou o √h, que abre a faixa de forma estável.
  - O que reduz esse erro é o p50 sazonal (`media12_indice`, T127), não a faixa.
- **Fabric:** o backtest do Fabric (als_52) segue em h6 e as faixas de h7–h12 vêm da extensão. Rodá-lo com `horizonte_bt = 12` mede h7–h12 direto, mas também muda as origens e a escolha do G3.

**Testes.** `tests/test_t132_faixas.py` (15 casos) e `test_relatorio_executivo::test_js_faixa_do_total_por_horizonte`, com resíduos sintéticos crescendo com o horizonte (desvio ∝ √h), cobrem:

- previsão 0 fora da calibração do cliente;
- a faixa do segmento até h12, que abre;
- a cobertura de h7–h12 pela extensão nos modos razão e fator;
- a razão monótona;
- o total por horizonte e a tabela antiga;
- os relatórios técnico e executivo (JS por mês);
- `avaliar` com adotados fixos;
- `prever` com faixa em h1, h6 e h12.

Os testes T66 (`test_calibracao_faixas`, `test_backtest_fabric`) e o JS do executivo foram ajustados ao total por horizonte.

## Critério de sucesso do entregável

- Modelo **consumível pelo ambiente**: saídas no contrato G4, lidas pelo semântico em Import e pelo relatório do notebook (D13, D24). O notebook é o meio de execução, não o produto.
- Roda na capacidade F8 sem degradar o agente: tempo por rodada medido (T33) e CU informado pelo Caio.
- **Operável sem nós:** uma virada de mês rodada pelo roteiro (T61) sem mudar código, conferida na tela (G4 aprovado, cobertura p10–p90 entre 0,75 e 0,85, erro dos snapshots anteriores).
- Transparência de metodologia/ferramentas e justificativa das escolhas.
