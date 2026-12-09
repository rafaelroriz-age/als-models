# 16 · Decisão de modelos (T19)

Fecha a Etapa 3 de [12](12_plano_trabalho_esboco.md): critérios, candidatos por problema, protocolo de avaliação e experimentos seguintes. Escopo: KPI 1 (real e potencial), KPI 2 (faturamento e EBIT separados, D2) e alertas. TAT fora do escopo.

## 0. Status da evidência (leia primeiro)

Esta decisão foi escrita em 27/10/2026 com o que o repositório sustenta. O que existe e o que não existe:

| Insumo | Estado | Consequência |
|---|---|---|
| T15, backtest do KPI 1 em dados reais | Código pronto (`notebooks/20_kpi1_consumo/20_series_kpi1.py`, `src/backtest/comparacao.py` com `tabela_comparativa`, `avaliar_g3`, `resumo_g3`). **Nenhuma tabela modelo × nível × segmento com WAPE, viés e cobertura está registrada** nos docs, e `data/` e `mlruns/` não existem neste checkout | Não há ranking em dados reais. Nenhum candidato "bate os baselines" por dado real |
| T17, KPI 2 | `src/features/receita.py` e testes prontos; doc 13 H2 diz "falta rodar a correlação e o backtest do Forecast 27"; EBIT sem fonte na tabela-base | Não há erro do Forecast 27 reproduzido nem modelo de KPI 2 avaliado |
| T16, potencial | Código pronto (`src/models/potencial.py`); distribuição de % Achieved e sensibilidade não estão nos docs consultados | Escolha de "similar" continua por critério, não por medição |
| T10/T11, T13 | Resultados **sintéticos** e de custo local em [12](12_plano_trabalho_esboco.md) | São a única evidência numérica de acurácia/custo; valem como indício, não como decisão |

**Regra deste documento:** as escolhas abaixo são **provisórias** e se baseiam em propriedades do problema e em testes sintéticos. Cada uma traz o critério numérico que a confirma ou derruba (§3). Quando a tabela do G3 em dados reais existir, a coluna "Evidência real" da §1 é preenchida e as escolhas são revistas; nada aqui deve ser citado como "o modelo X vence".

> **17/11/2026, backtest real (T41, segmento e cliente):** segmento = **Theta** (WAPE 14,4% × 21,4% MM12, viés −2,1%, ganha nos 6 horizontes); cliente = **MM3** (46,7%): LightGBM 34,7–45,2% por horizonte, mas viés mediano −17,5% (barrado). Cobertura calibrada: segmento 0,80, cliente 0,93. Tabela completa em [23](23_resultados_rodada_2.md); melhorias em T63–T68.

## 1. Modelo × critério

Legenda: ✅ sustentado por teste/medição citado; 🔶 só sintético ou só por desenho do método; ❓ sem evidência ainda.

| Modelo | Acurácia por nível e segmento | Calibração do intervalo | Série curta/esparsa | Explicabilidade | Custo em CU | Operação no Fabric |
|---|---|---|---|---|---|---|
| **Baselines** (ingênuo sazonal, média móvel 3/12, regra Calculadora/Forecast 27) | ❓ real. 🔶 sintético: ingênuo sazonal WAPE 0,134–0,138; média móvel 3 de 0,263–0,275 | Sem intervalo | Média móvel é estável; ingênuo sazonal exige ≥12 meses | ✅ total | ✅ desprezível (pandas) | ✅ já no harness |
| **ETS** (statsmodels) | ❓ real | Sem intervalo no wrapper atual (só `yhat`) | Fallback p/ média 3m abaixo de 8 obs; sazonal só com ≥24 meses | ✅ alta (nível, tendência, sazonalidade) | 🔶 ~0,4 s/série (sintético, 1 núcleo); ~1 h por origem em ~10 mil séries | ✅ roda no Fabric (statsmodels); paralelizar por `id` |
| **Theta** | ❓ real | Sem intervalo | Fallback abaixo de 8 obs | ✅ alta | 🔶 ~0,04 s/série (10× mais barato que ETS) | ✅ |
| **Croston / SBA / TSB** | ❓ real | Sem intervalo | 🔶 desenhados p/ demanda intermitente; mín. 3 obs | ✅ alta | ✅ ~0,004 s/série (numpy) | ✅ sem dependência extra |
| **Hierárquico** (bottom-up / top-down, `hierarquia.py`) | ❓ real | n/a | Top-down ajuda série curta por herdar proporção | ✅ alta | ✅ desprezível | ✅ |
| **LightGBM global com quantis** (`ml_global.py`) | ❓ real. 🔶 sintético: WAPE 0,114–0,117 contra 0,134–0,138 do ingênuo sazonal | 🔶 cobertura p10–p90 0,72–0,77 (nominal 0,80): leve subcobertura | 🔶 modelo global compartilha dados entre séries; sem teste em série esparsa real | 🔶 média (importância de features; sem decomposição simples) | 🔶 ~14 s por ajuste com 300 séries/36 mil linhas; backtest de 3 origens ≈ 46 s (local, 1 núcleo) | ✅ extra `ml`; MLflow via `registrar_mlflow_tabela` |
| **Probabilístico/sobrevivência, changepoint** | ❓ | ❓ | Desenhado p/ eventos raros | 🔶 média | ❓ | ❓ não implementado |
| **Deep learning / foundation models** | ❓ | ❓ | ❓ | ✅ baixa (por desenho) | ❓ maior (por desenho) | ❓ não implementado |

Pontos não medidos que a tabela não pode preencher: acurácia por nível (cliente/equipamento/compartimento) e por segmento em dados reais, calibração em dados reais, custo em CU real (T22 mede; o proxy atual é tempo × 1 núcleo local) e robustez a dado faltante.

O teste `tests/test_comparacao.py::test_g3_oraculo_bate_baselines_e_tem_cobertura` foi **corrigido na T29 (28/10/2026)**.
- **Causa:** `rolling_origin` empilha as previsões de todos os modelos num só DataFrame. Como o oráculo tem `yhat_lo/yhat_hi`, as colunas também existem nas linhas dos baselines, com NaN. `resumir` então passa o intervalo para `metricas`, e `(y >= NaN) & (y <= NaN)` dá `False`: a cobertura de um modelo sem intervalo saía 0 em vez de NaN.
- **Correção:** em `src/backtest/harness.py::metricas`, a cobertura só conta as linhas com `yhat_lo` e `yhat_hi` preenchidos e fica NaN quando não há nenhuma.

Achado de método (de [12](12_plano_trabalho_esboco.md)): `resumir` calculava cobertura = 0 para modelo sem intervalo quando resumido junto com modelo que tem `yhat_lo/yhat_hi`. Resolvido na T29 (ver acima).

## 2. Candidatos por problema (além dos baselines)

Escolha provisória, com o motivo e o que ainda falta provar.

### KPI 1 real (amostras por cliente / equipamento / compartimento)
1. **LightGBM global com quantis (p10/p50/p90).** Motivo: único candidato com intervalo nativo e com ganho sobre o ingênuo sazonal nos testes sintéticos; modelo global é a mitigação prevista para histórico curto (risco em [12](12_plano_trabalho_esboco.md)). Falta: ganho em dados reais e recalibrar a subcobertura (ex.: conformal).
2. **Theta** (níveis cliente e equipamento). Motivo: custo ~10× menor que ETS e estatístico simples; serve de segundo nível de comparação barato. Falta: WAPE real.
3. **TSB** (nível compartimento e equipamentos esparsos). Motivo: família desenhada para demanda intermitente, e o compartimento é o nível mais esparso (5,5 mi linhas esparsas na T14). Falta: confirmar a esparsidade por nível e que bate a média móvel.
- **ETS** fica como reserva: só entra se o Theta mostrar espaço, pelo custo (~1 h por origem em ~10 mil séries).
- **Reconciliação bottom-up/top-down** é camada sobre qualquer escolha acima para os níveis somarem; MinT não está implementado.

### KPI 1 potencial
O problema é benchmark, não série temporal. Candidatos:
1. **Benchmark por similares** (`src/models/potencial.py`, segmento × porte × tipo). É a definição adotada (D6, D10, RN-07).
2. **Frota ativa × taxa anual da família**, proposta da T05 (doc 13 §3). Ela mede que a regra "flag + coleta em 12 meses" deixa 85,9% do cadastro inativo; a taxa por família só vale sobre a frota ativa assim definida.
3. **Modelo supervisionado de taxa por cliente** (LightGBM sobre atributos de frota/segmento), só como experimento se (1) e (2) divergirem muito.
Falta: distribuição do % Achieved por segmento e sensibilidade a "similar" (pedidas na T16, não registradas). A decisão final do critério é do negócio (Bahia).

### KPI 2 (faturamento e EBIT, targets separados)
1. **Forecast 27 reproduzido** (`componentes_forecast27`): é o baseline obrigatório; ainda sem erro medido.
2. **Decomposição recorrente + não recorrente ativo + churn** com previsão por componente (D3, D5): recorrente por média/ETS/Theta, não recorrente por TSB/Croston (compras esparsas), churn por taxa histórica (`churn_mensal`).
3. **Receita = amostras previstas (KPI 1) × R$/amostra** por tipo (kit vs análise, `receita_por_amostra`), só se a correlação defasada consumo × receita for significativa. Hoje só se sabe que apenas 1.315 de 7.424 entidades têm amostras e faturamento (doc 13 H2) e que x933, x949 e x102 somam R$ 83,1, 55,1 e 31,4 mi; a correlação **não foi rodada**.
EBIT não tem fonte na tabela-base: sem avaliação possível até haver fonte.

### Alertas (queda >20%, compartimento churn)
1. **Regra** (RN-05 e RN-06, `src/features/alertas.py`): é o ponto de partida e já existe.
2. **Regra com limiar calibrado pela previsão** (alerta quando o realizado cai abaixo do p10 do LightGBM): só depois de o intervalo estar calibrado.
3. **Classificador/sobrevivência** (vida útil por segmento, proposta de 21/10) só se a taxa de falso positivo da regra for alta; a taxa da RN-05 foi medida (T45/T67): 33–35% com 1 mês e **18,8% com a queda confirmada em 3 meses seguidos** (adotado, `CONFIRMAR_MESES = 3`, meta < 20%; detalhes em [23](23_resultados_rodada_2.md) §8 J5). Com a confirmação a regra fica dentro da meta e o classificador não se justifica por ora. A base de comparação da RN-05 segue decisão pendente com o negócio.

## 3. Protocolo de avaliação fechado

Consolida o rascunho de [12](12_plano_trabalho_esboco.md) com o que o harness já implementa (`rolling_origin`, `metricas`, `tabela_comparativa`, `avaliar_g3`).

1. **Origem móvel** sem embaralhar o tempo. O treino de cada origem só usa linhas até a origem (teste de vazamento em `tests/test_ml_global.py`).
2. **Horizontes 1, 3 e 6 meses** (os da T15; confirmação com o negócio e atualização/frequência por KPI seguem em aberto, doc 12).
3. **Níveis:** cliente (todas as entidades), equipamento e compartimento (amostra determinística `equipamento_id % ALS_AMOSTRA_MOD == 0`, mesma nos dois níveis). A conclusão do nível equipamento/compartimento vale para a amostra, e isso deve constar em todo resultado.
4. **Segmentos:** os do Customer Status, mais `sem_segmento` e a linha `TODOS`.
5. **Métricas:** WAPE (primária), viés (`bias_pct`), MAE, sMAPE e cobertura p10–p90 (só modelos com intervalo). MAPE secundário (ignora y=0, enganoso em série esparsa).
6. **Gate G3:** candidato passa em um recorte se WAPE < melhor baseline (ingênuo sazonal, média móvel 3, média móvel 12) no mesmo recorte; passa no nível se vencer em todos os horizontes no recorte `TODOS` (`resumo_g3.passa_g3`). Um candidato só é recomendado para um nível se passar G3 e **também** não piorar o viés absoluto em mais que o do baseline.
7. **Calibração:** cobertura aceitável = 0,80 ± 0,05 por nível; fora disso, recalibrar (conformal) antes de usar o intervalo. O ± 0,05 é critério proposto aqui, ainda a validar com o negócio (metas de acurácia seguem em aberto no doc 12).
8. **Hiperparâmetros:** tuning só em origens de validação anteriores às de teste, nunca nas de teste.
9. **Ativos:** conjunto de ids avaliados fixado por `ids_ativos` na primeira origem (consumo > 0 nos 12 meses anteriores), para não vazar o futuro.
10. **Registro:** um run MLflow por nível × modelo × horizonte (`registrar_mlflow_tabela`), com `versao_dados` (hash de `versao_dados()`) e snapshots em `Files/als_oilmodel/` ou `data/` (T12), nunca sobre tabelas existentes.
11. **KPI 2:** mesmo esqueleto (rolling origin por corte), erro de faturamento e de EBIT reportados separados (D2), novos e reativados fora do realizado em escopo (D3).
12. **Custo:** reportar tempo e, quando houver acesso, CU por modelo (T22); sem acesso, tempo × núcleos dizendo que é proxy.

**T64 (18/11/2026):** candidatos `lgbm_cv` (fator de viés por horizonte, estimado só com alvos já realizados) e `lgbm_mm3` (média LGBM+MM3) entram no backtest do cliente e seguem a mesma regra G3 + viés; `lgbm_cv` não é adotável em produção sem fator persistido. Números reais pendentes (ver [23](23_resultados_rodada_2.md) §8, J2).

## 4. Próximos experimentos (prioridade)

| # | Experimento | Por que nessa ordem | Critério de sucesso |
|---|---|---|---|
| 1 | **Rodar T15 em dados reais e registrar a tabela do G3** (baselines + Theta + TSB + LightGBM, 3 níveis, 3 horizontes) | Sem isso nada acima sai de "provisório"; destrava T20, T22 e a revisão deste doc | Tabela publicada em [12](12_plano_trabalho_esboco.md) e nos runs MLflow |
| 2 | **Calibrar o intervalo do LightGBM** (conformal sobre origens de validação) | Cobertura sintética já abaixo do nominal (0,72–0,77 vs 0,80) | Cobertura real em 0,80 ± 0,05 |
| 3 | **KPI 2: rodar correlação defasada consumo × receita e o erro do Forecast 27** (notebook 30_kpi2_vendas) | Define se a receita é derivada do consumo (H2) ou modelada direto | Correlação por lag e erro do baseline registrados; escolha entre candidatos 2 e 3 do KPI 2 |
| 4 | **Medir CU por candidato** (T22) e fixar a janela da F8 | Custo é critério do doc 12 sem medida real; ETS é o mais caro | Custo × acurácia por modelo |
| 5 | **Potencial: registrar % Achieved por segmento e sensibilidade a "similar"** (T16) e levar ao negócio | Critério de "similar" é decisão do negócio | Decisão registrada em [13](13_revisao_alinhamento_reuniao_2026-10-21.md) |
| 6 | ~~**Medir falso positivo das regras RN-05/RN-06** no histórico~~ (RN-05 feito: T45/T67, 35% → 18,8% com 3 meses; RN-06 sem horímetro) | Só se justifica classificador de alertas com falso positivo alto | Taxa de falso positivo por regra |
| 7 | **Cross-check Zoho >80% (T18)** somando vs descontando no erro do KPI 2 | Decide H1 | Erro das duas variantes |
| 8 | Reconciliação MinT e changepoint de receita (PELT) | Só após 1 e 3, se os níveis não somarem bem ou houver mudança de regime | Ganho de WAPE sobre bottom-up |
| 9 | Deep learning / foundation models | Só se os candidatos acima não baterem as metas (metas numéricas ainda em aberto) | Ganho que justifique custo e perda de explicabilidade |

## 5. Pendências que bloqueiam o fechamento

- Tabela do G3 em dados reais (experimento 1); este doc deve ser revisado quando existir.
- Metas numéricas de acurácia por KPI (doc 12, pontos em aberto): sem elas "bate o baseline" é o único critério.
- Fonte do EBIT (D2) e confirmação da origem de `receita_valor`.
- Janela de CU da F8.

## 6. Saídas reais do KPI 1 (T29, 28/10/2026)

Esta seção implementa os modelos escolhidos na §2 para gerar `data/forecast/` no contrato da T28 (`src/serving/contrato.py`).

### Código

**Notebooks em `notebooks/20_kpi1_consumo/`**
- `23_potencial.py`: calcula o potencial por benchmark de similares e o % Achieved (D6). Grava em `data/potencial/` os arquivos `potencial_cliente`, `potencial_linhas`, `equipamentos_ativos`, `distribuicao_segmento` e `sensibilidade` (parquet) e um `relatorio.json`.
- `24_saidas_forecast.py`: gera as quatro saídas do contrato.
  - Forecast Real com o LightGBM global com quantis (§2), nos níveis cliente e equipamento.
  - Nível segmento: p50 = soma dos p50 dos clientes (bottom-up). A largura relativa do intervalo vem de um LightGBM direto nas séries de segmento.
  - Potencial lido da 23, mais % Achieved, alertas e um holdout contra os baselines.
  - Valida cada saída com `contrato.validar` e grava `data/forecast/{forecast_consumo,pct_achieved,alertas,backtest_metricas}.parquet` e um `relatorio.json` com contagens, cobertura e tempos.
  - Variáveis de ambiente (padrão entre parênteses): `ALS_PASTA_DADOS`, `ALS_MOD_TREINO` (50), `ALS_AMOSTRA_MOD` (100), `ALS_N_JOBS` (4), `ALS_LOTE` (20000).

**Módulos**
- `src/serving/saidas.py` (novo): monta cada saída no contrato (`forecast_consumo`, `segmento_bottom_up`, `pct_achieved`, `alertas_queda`, `alertas_churn`, `backtest_metricas`) e tem `grade_mensal`, que completa os meses de forma vetorizada. Testes em `tests/test_saidas.py` (7).
- `src/models/ml_global.py`: `treinar` e `prever` agora são funções separadas, para treinar numa amostra e prever toda a frota em lotes. `ml_global` dá o mesmo resultado de antes. Teste novo em `tests/test_ml_global.py`.
- `src/models/potencial.py`: novos `benchmark(..., ref=)`, `benchmark_bootstrap` e `potencial_intervalo`.
  - `potencial_p10/p90` = percentis 10 e 90 do potencial recalculado em 200 reamostras dos clientes do benchmark. Medem a incerteza de ter poucos similares no grupo.
  - O valor central fica sempre dentro da faixa.
- `src/backtest/comparacao.py::rotular_segmento`: agora tira o ponto final e trata `--` como `sem_segmento`. Antes, `Consumer products.` (1.661 linhas) contava como um segmento à parte de `Consumer products`, e `--` (1.076 linhas) virava um segmento próprio.

**Testes:** `python -m pytest` deu **265 passed, 2 skipped** (28/10/2026).

### Escolhas e limitações (dados locais da T14)

- **Corte e horizonte.** O último mês fechado é 2026-09, então `data_corte` = 2026-10-01. O horizonte é de 6 meses (2026-10 a 2027-03).
- **Séries previstas.** Só as ativas, isto é, com consumo nos 12 meses até o corte (`ids_ativos`).
- **Frota e família.** A tabela-base não tem a família do equipamento nem a flag `ativo`.
  - A frota é a dos equipamentos com coleta nos últimos 12 meses (regra da T05, sem a flag).
  - Todos ficam na família `todas`, então "similar" vira, na prática, segmento × porte.
  - Se existir `data/potencial/bruto/equipamento_familia.parquet` [equipamento_id, familia], a 23 usa a família.
- **Churn (RN-06) com proxy de calendário.** A tabela-base não tem horímetro nem compartimento.
  - Alerta por equipamento ativo com pelo menos 3 meses coletados.
  - Intervalo esperado = mediana dos meses entre coletas × 730 h.
  - Horas sem coleta = do 1º dia do último mês coletado até o corte, com fator 1,0 (padrão da RN-06).
  - Não substitui a RN-06 por horímetro, que exige leitura no Fabric.
- **Queda (RN-05).** Base `ano_anterior`, mês 2026-09, limiar acima de 20%. Mês com zero amostras é tratado como mês sem coleta e não gera alerta.
- **Potencial mensal.** No `forecast_consumo` é o potencial anual vigente no corte ÷ 12, repetido também nas linhas de histórico. Não é reconstruído para o passado.

### Resultados do potencial (`23_potencial.py`, executado em 39,6 s)

| Medida | Valor |
|---|---|
| Clientes com frota ativa / equipamentos ativos | 1.996 / 166.600 |
| Realizado 12m (out/25–set/26) | 907.016 amostras |
| Potencial anual (p10 – central – p90) | 839.215 – 1.080.580 – 1.316.082 |
| % Achieved (D6) por cliente: p25 / mediana / p75 / >100% | 0,486 / 0,578 / 1,000 / 22,6% |
| Nível de similaridade usado | segmento×família×porte 1.909; segmento×família 74; global 13 |
| Mediana do % Achieved por porte | 1–5: 0,500 (756 clientes); 6–20: 0,601 (454); 21–100: 0,666 (439); >100: 0,671 (347) |
| Largura relativa (p90 − p10) ÷ potencial por cliente | mediana 0,34; p25 0,20; p75 0,65 |

Os valores concentrados em 0,5 e 1,0 vêm de clientes pequenos com taxa inteira: 1 ou 2 amostras por equipamento por ano contra um benchmark de 2. O grupo `sem_segmento` tem 908 clientes (45% dos clientes com frota) e mediana exatamente 0,500.

**Sensibilidade à definição de "similar"** (Spearman do potencial por cliente contra a variante padrão):

| Variante | Potencial total | Mediana % Achieved | Spearman |
|---|---|---|---|
| segmento×família×porte q75 (padrão) | 1.080.580 | 0,578 | 1,000 |
| segmento×família q75 (sem porte) | 772.382 | 0,592 | 0,988 |
| família×porte q75 (sem segmento) | 1.033.550 | 0,500 | 0,984 |
| segmento×família×porte q50 | 653.612 | 1,000 | 0,997 |
| segmento×família×porte q90 | 1.577.120 | 0,323 | 0,995 |
| segmento×família×porte, mín. 10 clientes | 1.062.608 | 0,574 | 0,999 |

- A ordem dos clientes quase não muda entre as variantes (Spearman ≥ 0,98).
- O nível absoluto do potencial e do % Achieved depende sobretudo do quantil (de 0,65 mi em q50 para 1,58 mi em q90) e do uso do porte (−29% sem ele).
- A escolha cabe ao negócio (Bahia). Vai para o doc 13 §3 no fechamento de lote.

### Geração das saídas de forecast (`24_saidas_forecast.py`): interrompida, `data/forecast/` vazio

A primeira execução, em 28/10/2026, foi encerrada pelo Claude Code porque a máquina ficou sem memória (cerca de 0,9 GB livres de 16 GB, com outros jobs rodando em paralelo). Não houve erro do notebook. Etapas concluídas antes da parada:

| Etapa | Tempo |
|---|---|
| Cliente: treino do LightGBM (clientes com consumo em 36 meses, desde 2019) e previsão dos ativos | 146,4 s |
| Segmento: LightGBM direto (largura do intervalo) | 3,5 s |
| Equipamento: montagem das séries (treino na amostra `% 50`, previsão dos 166.600 ativos) | 15,2 s |
| Equipamento: treino e previsão em lotes | interrompido |

**Ainda não há** contagens finais, cobertura do holdout nem resultado de `contrato.validar` em dados reais. Nos testes sintéticos (`tests/test_saidas.py`), as quatro saídas passam no G4.

Para reexecutar, com a máquina livre (pelo menos 4 GB disponíveis; se faltar memória, use `ALS_LOTE=5000`):

```text
ALS_PASTA_DADOS=<repo>/data python notebooks/20_kpi1_consumo/24_saidas_forecast.py
```

O `relatorio.json` gerado traz:
- `series`: quantas séries foram treinadas e previstas por nível;
- `holdout.lgbm_todos`: WAPE, viés e cobertura por nível e horizonte;
- `contagens`: linhas e entidades por saída;
- `validacao`: resultado de G4/G5 por saída;
- `tempos_s`: tempo de cada etapa.

Esses números entram nesta seção quando a execução terminar.

### Ajuste T68 no potencial (18/11/2026)

`src/models/potencial.py`: `min_clientes` padrão 5 → 10, `sem_segmento` fora da população de similares e grafias de segmento normalizadas (`normalizar_segmento`). Detalhes e pendência de medir o efeito nos dados reais: [23 §8 J6](23_resultados_rodada_2.md).

### T46 · Potencial com família × execução de 11/11 e quantil para o Bahia (08/12/2026)

**Status: comparação bloqueada; tabela do quantil pronta.** Conferido no checkout local em 08/12:

- Não existe saída do Fabric pós-T47 com a família no potencial. `data/resultados/resultados_*/pct_achieved.parquet` (24/11 e 01/12) tem só `segmento`, `porte`, `n_equip`; não traz coluna de família nem o nível de similaridade usado.
- A execução de 11/11 não está completa localmente: `potencial_alcancado_v2.csv` é uma amostra de 1.000 linhas (potencial 603.743 contra realizado 514.364), sem base para comparar com o total da rodada atual.
- `data/potencial/bruto/equipamento_familia.parquet` não existe, então a família não pôde ser testada fora do Fabric.
- Totais de `potencial_12m` por rodada, só como referência (sem relação causal com a família): 24/11 = 3.045.505; 01/12 = 3.245.508 (inclui todos os níveis do arquivo, não só cliente).

**Para fechar (humano):** o Rafael traz do Fabric o `pct_achieved`/`dev.potencial` da rodada com `familia_equipamento_id` e a tabela de nomes das famílias (pedir ao time de dados). Aí comparar: potencial total, mediana do % Achieved, clientes que mudam de nível de similaridade e Spearman contra a rodada de 11/11, e registrar aqui.

**Tabela de sensibilidade ao quantil para o Bahia** (dados locais de 28/10, T14; refazer com a rodada do Fabric quando houver):

| Quantil do benchmark | Potencial anual | Mediana do % Achieved | Spearman contra q75 |
|---|---|---|---|
| q50 | 653.612 | 1,000 | 0,997 |
| q75 (padrão) | 1.080.580 | 0,578 | 1,000 |
| q90 | 1.577.120 | 0,323 | 0,995 |

Pergunta ao Bahia: o potencial é o que um cliente similar *típico* (q50), *bom* (q75) ou *excelente* (q90) coleta por equipamento? A ordem dos clientes não muda; muda o nível absoluto (de 0,65 mi a 1,58 mi). Registrar a resposta no [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §1.

### T50 · Segmento final com origem (`segmento_origem`): antes e depois (09/12/2026)

**O que mudou.** `src/pipeline/segmento.py::segmento_final` escolhe o segmento de cada cliente na ordem de confiança do [20](20_plano_checklist_caio_labs_e_sem_segmento.md) §4 (Zoho → outro campo do Zoho → planilha Customer Status → S360 → grupo → frota) e grava de onde ele veio em `segmento_origem` nas séries, no `forecast_consumo`, no `pct_achieved` e nos `alertas`. Grupo e frota ficam **desligados** até o aval do negócio ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) §5); o cliente `inferido` não muda o benchmark do potencial. Nenhuma fonte é alterada. Código e parâmetros no [10](10_estrutura_do_projeto.md) (T50).

**Como foi medido.** Base local (`data/`, fora do git), corte 01/10/2026, 12 meses (o mesmo da T48); `python scripts/medir_segmento_t50.py` (agregados em `data/segmento/t50_*`). Localmente só existem o Zoho e a planilha Customer Status (ligada pela ponte ERP ID → cliente S360 ou raiz do CNPJ): **S360, grupo e frota não estão em `data/`** e ficam para a rodada no Fabric. No backtest e no % Achieved, "depois" só troca o rótulo de quem era `sem_segmento` (efeito isolado da regra); backtest = 6 origens, h1–h6, desde 2022-10, os modelos adotados no backtest local (segmento: média dos últimos 12 meses; cliente: LightGBM).

**1. Amostras em `sem_segmento` (12 meses, 1.996 clientes, 907,0 mil amostras)**

| Origem do segmento | Antes (pipeline) | Só Zoho, traço = vazio | Zoho + planilha (T50) |
|---|---|---|---|
| `zoho` | 82,9% | 84,0% (1.090 clientes) | 84,0% (1.090) |
| `planilha` | — | — | 9,2% (173 clientes, 83,8 mil) |
| `sem_segmento` | **17,1%** (908 clientes) | 16,0% (906) | **6,8%** (733 clientes, 61,7 mil) |

O traço tratado como vazio antes da moda (conflito C4 da T48) devolve 2 clientes e 9,4 mil amostras ao Zoho; a planilha leva o `sem_segmento` a 6,8%. **A meta proposta de 5% ainda não é atingida com as fontes locais**: faltam 1,8 ponto (≈ 16 mil amostras), a buscar no S360/outro campo do Zoho (T49, Fabric), no cadastro dos maiores C1/C2 (T51) ou nas heranças, se aprovadas.

**2. WAPE por segmento no backtest local (h1–h6, 6 origens; 216 dos 3.375 clientes do backtest saem de `sem_segmento`)**

| Segmento | Nível segmento antes | depois | Nível cliente antes | depois (mesmas previsões, rótulo novo) | depois (LightGBM retreinado) |
|---|---|---|---|---|---|
| `sem_segmento` | 6,8% (459,8 mil) | 9,9% (182,5 mil) | 35,0% (1.497 clientes) | 43,0% (1.315) | 43,2% |
| Services and Consulting | 106,5% (0,4 mil) | **8,8%** (122,7 mil) | 100,7% (4) | **44,3%** (151) | 44,0% |
| Forestry | 90,4% (0,3 mil) | **17,5%** (120,1 mil) | 96,6% (1) | **18,1%** (19) | 19,1% |
| Construction | 10,0% | 10,0% | 33,0% | 31,7% | 31,7% |
| Steel | 35,2% | 30,7% | 42,3% | 45,5% | 45,6% |
| Pulp and Paper | 19,0% | 17,4% | 56,1% | 56,4% | 57,6% |
| demais segmentos | iguais (±0,5 ponto) | | iguais | | ±1 ponto (Sugar cane 52,6% → 54,2%) |
| **Soma dos segmentos (WAPE ponderado)** | **22,8%** | **23,6%** | **42,8%** (cliente, todos) | 42,8% | 43,2% |

Leitura: Services and Consulting e Forestry deixam de ser segmentos de poucas amostras com erro acima de 90% e passam a ter erro de 9% a 18%. O `sem_segmento` que sobra é menor e mais irregular (o erro sobe de 6,8% para 9,9% no nível segmento e de 35% para 43% no cliente), porque os clientes grandes e estáveis saíram dele. A soma do erro dos segmentos piora 0,9 ponto (22,8% → 23,6%) só por partir uma série grande e lisa em três; o total da empresa não muda (a média de 12 meses é linear: soma das previsões = previsão da soma). Com o LightGBM do cliente **retreinado** com o rótulo novo (o segmento é variável do modelo), o erro geral do nível cliente vai de 42,8% para 43,2% (+0,4 ponto) e o dos segmentos que ganharam clientes fica igual ao das mesmas previsões reagrupadas: o ganho da T50 é de leitura (segmentos com volume e erro compreensíveis), não de acurácia. Nenhum adotado muda.

**3. % Achieved por segmento (realizado 12m ÷ potencial anual, `dev.potencial` sobre a frota ativa)**

| Segmento | Antes | Depois |
|---|---|---|
| `sem_segmento` | 70,4% (154,9 mil ÷ 219,9 mil) | 56,0% (61,7 mil ÷ 110,1 mil) |
| Services and Consulting | 25,3% (0,1 mil) | **92,0%** (40,8 mil ÷ 44,4 mil) |
| Forestry | 87,1% (0,1 mil) | 85,5% (40,8 mil ÷ 47,7 mil) |
| Sugar cane | 67,6% | 68,8% |
| Construction | 84,7% | 84,2% |
| demais | iguais (±4 pontos nos segmentos pequenos) | |
| **Total** | **78,8%** | **79,3%** |

O potencial total quase não muda (o benchmark é por segmento × porte; os clientes movidos levam a frota junto). O `sem_segmento` que sobra tem % Achieved menor (56%): são clientes menores, com frota cadastrada maior que o volume.

**Fabric.** O pacote passa a gravar `segmento_origem` (só `zoho`/`sem_segmento` com o padrão). Para ligar a planilha e o S360 no Fabric: parâmetro `segmento_extra = 1` nos notebooks e o arquivo `Files/als_oilmodel/entrada/segmento_fontes.parquet` (ou `.csv`) com `entidade, origem, segmento` (a planilha não vai para o git) e/ou a saída do `als_58` (T142). A seção "De onde vem o segmento" do relatório técnico mostra a divisão por origem a cada rodada.

## 7. M4 · Risco de churn por cliente (T76, 24/11/2026)

Código: `src/models/churn.py` (rótulo, atributos, régua logística, LightGBM, calibração, métricas, `prever`, `backtest`), testes em `tests/test_churn.py`, backtest real em `scripts/backtest_churn.py` (grava em `data/churn/`, fora do git). Ligado em `dev.gerar` (`churn_modelo`, padrão `lightgbm`): `prob_churn_3m`, `faixa_risco_churn` e `fatores_churn` do `als_fc_resumo_cliente` passam a vir preenchidas.

### Definição

- **Grão:** série cliente × mês de amostras (base local `data/base/base_cliente_mes.parquet`; no Fabric, o nível cliente da série do `dev`, já com a completude da T63). Corte = 1º dia do mês, histórico < corte.
- **População:** cliente **ativo** no corte = não é `churn` em `regras.classificar_clientes` (valor = amostras) no dia anterior ao corte. Pela comparação com o fim do mês, é ter amostra em algum dos 7 meses antes do corte (teste `test_ativo_bate_com_classificar_clientes`). Quem já está parado há mais de 6 meses fica fora: no resumo ele já cai na ação "parado".
- **Rótulo:** 1 se o cliente ativo não manda nenhuma amostra nos 3 meses a partir do corte. É o começo do caminho para o `churn` do Forecast 27 (6 meses sem compra, base de `receita.churn_mensal`), medido 3 meses antes para dar tempo de agir.
- **Atributos (só meses < corte):** meses sem amostra, meses com amostra em 3 e 12 meses, log das amostras em 3 e 12 meses, ritmo 3m sobre a média de 12m, variação 12m sobre os 12 anteriores (e indicador de sem ano anterior), irregularidade (desvio/média em 12m), maior intervalo parado em 12m, idade do cliente e segmento (grafias normalizadas; até 12 segmentos com ≥ 30 linhas de treino, o resto em "outros").
- **Treino por corte avaliado T:** os 12 cortes de T−14 a T−3 (rótulo fecha antes de T). Ajuste em T−14…T−4; o corte T−3 fica de fora e calibra a probabilidade (Platt) e dá o limiar de F1 do treino. Nada do corte T entra no ajuste, na calibração ou no limiar (teste `test_limiar_nao_olha_o_corte_avaliado`).
- **Limiar operacional, fixado antes do backtest: 0,5** na probabilidade calibrada. Motivo: coincide com a faixa "alto" do resumo (≥ 0,5), que dispara a ação "Prioridade de retenção"; com probabilidade calibrada, 0,5 é "mais provável parar do que continuar". O `limiar_treino` (máximo F1 no corte de calibração T−3) é reportado só como referência.
- **Fatores:** as 3 maiores contribuições que elevam o risco (SHAP do LightGBM; coeficiente × atributo padronizado na logística), em texto com o número (ex.: "6 meses sem amostra; amostra em 1 dos últimos 12 meses"). Desde a T124 (01/12): só contribuições > 0 viram fator; sem nenhuma, ou com prob < 0,2, o texto é "sem fator de risco relevante" (antes 115 clientes recebiam como fator um atributo que reduz o risco e 748 de risco baixo recebiam fatores, base da T14).
- **Reserva:** sem `lightgbm` instalado, `prever` cai na logística (numpy puro); histórico curto (menos de 2 cortes de treino com as duas classes) devolve vazio e o resumo segue sem churn.

### Backtest real (12 cortes mensais, 2025-08 a 2026-07; último mês com dado 2026-09)

Por corte: 1.592 a 1.651 clientes ativos (média 1.630), **507 a 617 positivos (média 563), taxa-base 0,318 a 0,374 (média 0,345)**. A taxa é alta porque um terço dos ativos manda amostra de forma esporádica; para separar o que a recência já entrega, o recorte "recentes" (amostra no mês anterior ao corte) tem em média 917 clientes, 116 positivos (taxa 0,126).

| Média por corte | Regra (recência) | Logística (régua) | **LightGBM** |
|---|---|---|---|
| AUC | 0,871 | 0,887 | **0,893** |
| AUC nos recentes | 0,877 | 0,886 | **0,892** |
| Brier (ref.: taxa do treino = 0,227) | — | 0,131 | **0,128** |
| Precisão top-50 | 0,847 | 0,893 | **0,925** |
| Recall top-50 | 0,075 | 0,080 | **0,082** |
| Precisão no limiar 0,5 | — | 0,722 | **0,736** |
| Recall no limiar 0,5 | — | 0,723 | **0,729** |
| F1 no limiar 0,5 | — | 0,720 | **0,730** |
| Previstos no limiar 0,5 (por corte) | — | 564 | 559 |
| Limiar do treino (máx. F1 em T−3) | — | 0,351 | 0,385 |
| F1 no limiar do treino | — | 0,741 | 0,746 |

Agregado dos 12 cortes no limiar 0,5: LightGBM 6.708 previstos, precisão 0,733, recall 0,728; logística 6.767 previstos, precisão 0,720, recall 0,721. LightGBM tem AUC ≥ logística nos 12 cortes (empate em 2026-04) e Brier menor em todos. Recall top-50 é baixo por construção (50 de ~563 positivos).

Calibração (todos os cortes juntos, LightGBM, faixa de 0,1): prob. média × taxa observada = 0,02/0,03 · 0,15/0,17 · 0,25/0,27 · 0,35/0,37 · 0,45/0,48 · 0,55/0,58 · 0,65/0,67 · 0,75/0,75 · 0,85/0,80 · 0,93/0,91. Desvio máximo de 5 p.p. (subestima um pouco entre 0,1 e 0,6, superestima em 0,8–0,9). Logística: desvio máximo 5 p.p., com só 186 casos acima de 0,9.

**Escolha:** LightGBM calibrado como padrão (`churn.PADRAO`), logística como reserva. Ganho sobre a regra de recência é modesto (AUC +0,02, precisão top-50 +8 p.p.): a maior parte do sinal está em "há quanto tempo não manda"; o modelo acrescenta calibração (probabilidade utilizável na faixa do resumo) e fatores por cliente. Rodar na base de 36 meses do `dev` leva ~12 s (corte 2026-10: 1.675 clientes ativos, mediana da probabilidade 0,29).

**Limitações:** rótulo de 3 meses não é o churn de 6 meses do Forecast 27 (parte dos positivos volta depois; não medido aqui); sem atributo de faturamento, CRM ou frota (só amostras e segmento); cortes de 2025-08 a 2026-07 só (12), sem 2024; números da base local da T14, a conferir no Fabric na próxima rodada.

**Explicabilidade (T123, 01/12):** auditoria com SHAP e LIME no [33](33_auditoria_xai_churn.md). Os fatores são TreeSHAP exato; a lógica é frequência e recência, estável entre cortes e com o LIME de acordo (fator nº 1 igual em 85%). O texto dos fatores foi ajustado na T124 para clientes sem fator de risco (7%) e de risco baixo (prob < 0,2).
