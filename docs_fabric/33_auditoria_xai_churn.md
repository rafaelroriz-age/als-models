# 33 · Auditoria de explicabilidade do M4 (churn) com SHAP e LIME (T123, 01/12/2026)

**Para que serve:** abrir a "caixa preta" do único modelo de aprendizado de máquina que está em produção. O consumo (KPI 1) usa média móvel ou Theta por série e vendas (KPI 2) usa a regra do Forecast 27: as duas são fórmulas legíveis e não precisam de SHAP. Quem decide algo a partir de um modelo é o **M4, risco de churn** (LightGBM calibrado, [16 §7](16_decisao_modelos.md)). A `prob_churn_3m` dispara a ação "Prioridade de retenção" no `als_fc_resumo_cliente` e `fatores_churn` explica o porquê.

**Como reproduzir:** `python scripts/auditoria_xai_churn.py --casos 60 --amostras-lime 3000` (~6 min). Precisa de `shap`, `lime` e `lightgbm`, só na máquina local. Lê `data/base/base_cliente_mes.parquet` (base local da T14, último mês com dado 2026-09) e grava em `data/churn/auditoria_xai/` (fora do git): `resumo.json`, 4 PNG e `casos_lime.csv` (este tem cliente e não pode ser versionado). Os testes ficam em `tests/test_auditoria_xai_churn.py`.

**Cortes:** produção = 2026-10 (1.675 clientes ativos, mediana da probabilidade 0,28, 637 com prob ≥ 0,5). O último corte com rótulo fechado é 2026-07 (1.6 mil ativos); é ele que mede acerto por segmento.

## 1. Veredito

O modelo é **explicável e coerente com o negócio**. Ele aprendeu "frequência recente de envio" e nada estranho. Os fatores que a produção escreve são exatamente o SHAP. O LIME, por um caminho independente, aponta o mesmo fator principal em 85% dos casos e não discorda do sinal. A auditoria levantou três pontos de ajuste, nenhum deles bloqueante (§9).

## 2. Fidelidade dos fatores da produção

| Verificação | Resultado |
|---|---|
| `pred_contrib` do LightGBM (o que `churn.fatores` usa) × `shap.TreeExplainer` | diferença máxima **0,0** (idênticos) |
| Soma dos SHAP + valor base = log-odds do modelo | erro 1e-14 |
| Calibração Platt `a·logit + b` | a = 0,95 > 0: a calibração **não inverte** a ordem nem o sinal dos fatores |

Isso quer dizer que `fatores_churn` é TreeSHAP exato. Atenção: o SHAP está em log-odds **antes** da calibração, então o fator explica o "risco relativo ao cliente médio" e não a probabilidade final ponto a ponto.

## 3. Importância global (participação na média |SHAP|)

| Atributo | Corte 2026-10 | Corte 2026-07 |
|---|---|---|
| meses_com_amostra_3m | **25,5%** | 25,5% |
| meses_com_amostra_12m | 17,7% | 10,7% |
| meses_sem_amostra (recência) | 11,4% | 12,1% |
| log_amostras_3m | 9,4% | 10,4% |
| maior_intervalo_12m | 9,0% | 11,9% |
| log_amostras_12m | 7,6% | 7,2% |
| irregularidade_12m | 5,3% | 6,3% |
| segmento | 5,2% | 5,0% |
| idade_meses | 3,7% | 4,0% |
| ritmo_3m_12m | 2,4% | 3,8% |
| variacao_ano | 1,6% | 2,0% |
| sem_ano_anterior | 1,2% | 1,1% |

Os quatro primeiros, todos de frequência e recência, somam ~64%. Figura: `shap_beeswarm.png`.

## 4. Direção: o modelo pensa como o negócio?

Correlação de Spearman entre o valor do atributo e o SHAP dele, comparada com o sinal esperado:

- **Coerentes (10 de 11):** mais meses sem amostra (+0,89), maior intervalo parado (+0,92), envio irregular (+0,66) e não ter ano anterior (+0,76) **sobem** o risco. Mais meses com amostra em 3m (−0,94) e em 12m (−0,95), mais volume (−0,77 e −0,85), ritmo 3m/12m (−0,62) e cliente mais antigo (−0,60) **baixam** o risco.
- **Sem direção:** `variacao_ano` (+0,07, esperado −). Pesa só 1,6% e o modelo praticamente não o usa; é candidato a sair.
- **Curvas** (`shap_dependencia.png`): 3 de 3 meses com amostra dá SHAP ≈ −1,0, 2 de 3 fica perto de 0 e 0–1 de 3 fica entre +0,6 e +1,0. Um mês sem amostra já leva a recência para o lado positivo; daí em diante ela sobe devagar até 6 meses. O volume em 3 meses tem um "joelho" em ~50 amostras (log ≈ 4): abaixo disso o volume não protege. `meses_com_amostra_12m` tem um platô de 5 a 9 meses, sem inversão relevante.

## 5. Estabilidade entre cortes

Importância calculada em 5 cortes (2025-10, 2026-01, 2026-04, 2026-07, 2026-10): a menor correlação de postos entre dois cortes é **0,87**. `meses_com_amostra_3m` fica em 1º em todos os cortes. O 2º e o 3º alternam entre `meses_com_amostra_12m`, `maior_intervalo_12m` e `meses_sem_amostra`, todos medidas de regularidade. O modelo não muda de lógica de um mês para outro (`shap_estabilidade.png`).

## 6. Quanto é só recência e frequência

AUC no corte 2026-07, com o mesmo treino e o mesmo LightGBM:

| Atributos | AUC |
|---|---|
| todos (produção) | **0,898** |
| só `meses_sem_amostra` | 0,814 |
| recência + `meses_com_amostra_12m` | 0,888 |
| todos menos recência | 0,895 |
| todos menos segmento | 0,896 |

Dois atributos entregam 99% do AUC. O modelo acrescenta ~0,01 de AUC, a calibração e o texto por cliente. A recência sozinha é redundante com `meses_com_amostra_3m`, e o segmento acrescenta 0,002 de AUC. Isso confirma o [16 §7](16_decisao_modelos.md): o sinal está em "com que frequência ainda manda".

## 7. Segmento: acerto por grupo (corte 2026-07)

A calibração geral é boa (desvio ≤ 5 p.p.), mas alguns segmentos ficam desviados:

| Segmento | n | Taxa observada | Prob. média | Desvio |
|---|---|---|---|---|
| **Power plants** | 53 | 49% | 31% | **−18 p.p.** (subestima) |
| Chemicals | 30 | 30% | 18% | −12 p.p. |
| Consumer products | 39 | 46% | 39% | −7 p.p. |
| Generators | 33 | 33% | 26% | −7 p.p. |
| Preparation | 35 | 23% | 30% | +8 p.p. |
| Road | 57 | 30% | 36% | +6 p.p. |
| sem segmento | 706 | 47% | 43% | −4 p.p. |
| Construction, Grains, Mobile, Sugarcane, outros | 30–152 cada | — | — | ≤ 2,3 p.p. |

O AUC por segmento vai de 0,71 (Chemicals, n = 30) a 0,98, ou seja, a ordenação funciona em todos. O viés de Power plants vem de um único corte e de 53 clientes; vale acompanhar antes de corrigir. "Sem segmento" é **42% dos ativos** (706), então o atributo segmento tem pouco a dizer sobre quase metade da base, o que reforça a T114/T115.

## 8. LIME: segunda opinião independente

O LIME ajusta, ao redor de cada cliente, uma regressão linear sobre perturbações dos atributos (discretizados em quartis). Foram 60 clientes, 20 por faixa de risco e 3.000 amostras cada:

| Faixa | Fator nº 1 igual ao SHAP | Atributos em comum no top 3 | Sinal igual no top 3 | R² local mediano |
|---|---|---|---|---|
| alto (> 0,8) | **100%** | 2,65 | 100% | 0,51 |
| meio (0,35–0,65) | 75% | 2,35 | 98% | 0,34 |
| baixo (< 0,2) | 80% | 1,9 | 100% | 0,47 |
| **total** | **85%** | **2,3** | **99%** | **0,45** |

Leitura: nos clientes de risco alto, que são os que viram ação, LIME e SHAP contam a mesma história. Na faixa do meio o modelo está "em cima do muro" e a ordem dos fatores troca entre atributos correlacionados (recência × meses com amostra em 3m), sem trocar o sinal. O R² local de ~0,45 é o esperado para árvores, que respondem em degraus, e é por isso que o SHAP (exato para árvores) continua sendo a fonte dos fatores. O LIME fica como conferência.

## 9. Achados e recomendações

1. **Fator "de risco" que na verdade reduz o risco (corrigir no texto):** 115 clientes (7%) não têm nenhum atributo que eleve o risco. Para eles, `churn.fatores` cai no `or [nomes[ordem[i][0]]]` e escreve como fator o atributo que menos reduz, por exemplo "amostra em 3 dos últimos 3 meses". Outros 286 têm 1 ou 2 fatores. **Proposta:** nesses casos, escrever "sem fator de risco relevante". **Corrigido (T124, 01/12):** `churn.fatores` só escreve atributos com contribuição > 0; sem nenhuma, o texto é `churn.SEM_FATOR` ("sem fator de risco relevante"). Os 286 com 1 ou 2 fatores passam a mostrar só esses.
2. **Cliente de risco baixo com "fatores de risco":** 748 clientes (45%) têm prob < 0,2 e mesmo assim recebem até 3 fatores, que elevam o risco só em relação à média. **Proposta:** escrever os fatores só para a faixa média e a alta, ou rotular o campo como "o que mais pesa". **Corrigido (T124, 01/12):** com prob < 0,2 (`churn.PROB_MIN_FATORES`, início da faixa "medio" do resumo) o texto é "sem fator de risco relevante". Os 115 e os 748 deixam de receber fator; testes em `tests/test_churn.py` (`test_fatores_*`, `test_prever_fatores_coerentes_com_contribuicoes`).
3. **Atributos que não ajudam:** `variacao_ano` (1,6%, sem direção) e `sem_ano_anterior` (1,2%) podem sair. O segmento (+0,002 de AUC) só vale pela calibração por grupo, que hoje desvia em Power plants e Chemicals. Não mexer antes de 03/12; revisar com o backtest de 12 cortes depois da entrega.
4. **Acompanhar** a calibração por segmento a cada rodada (Power plants −18 p.p.). Sem ação por enquanto.

Nenhum achado põe em dúvida a escolha da T76 (LightGBM calibrado como padrão). Os números são da base local da T14 e devem ser conferidos no Fabric se o script for portado (não está no escopo de 03/12).
