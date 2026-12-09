# Notas de Dados (Azure / Fabric)

## Fontes e acesso

Acesso via lakehouse `LakehouseOel` no Microsoft Fabric. S360, Protheus e Zoho já estão ingeridos (`bronze_*` e `silver_*`); ver [discovery](08_dicionario_de_dados_discovery.md).

| Fonte | Conteúdo | KPI | Ingestão no Fabric |
|-------|----------|-----|--------------------|
| LIMS / S360 | amostras processadas, equipamentos cadastrados/monitorados, compartimentos, setor, segmento | Consumo | Já ingerido (bronze/silver) |
| ERP / Protheus | faturamento e vendas | Vendas | Já ingerido (bronze/silver) |
| Zoho CRM | segmentação, oportunidades, pedidos em aberto | Vendas (cross-check) | Já ingerido (bronze/silver) |

## Chaves de ligação

| Chave | Liga | Observação |
|-------|------|------------|
| Raiz CNPJ | todas as fontes | identificador do cliente |
| ERP ID | ERP ↔ base de clientes | código do cliente no ERP |
| ID de equipamento (S360) | S360 ↔ calculadora | campo exato a confirmar |
| Setor / Segmento | dimensões comuns | agregação |

> Dicionário de campos completo (campo a campo, tipo, origem, status) — ver [08_dicionario_de_dados.md](08_dicionario_de_dados.md).

## Dados brutos x agregados

- As planilhas (Calculadora, Customer Status, Forecast) têm **agregados** — carregam a regra de negócio, mas não servem para treinar.
- O modelo precisa do **histórico cru**:
  - amostras processadas (LIMS/S360);
  - detalhe de equipamento/horímetro (S360);
  - faturamento/vendas (ERP/Protheus).
- As planilhas servem como **referência de lógica** e baseline, não como fonte de treino.

## Estrutura de referência (planilhas existentes)

| Arquivo | O que faz | Campos principais |
|---------|-----------|-------------------|
| Calculadora de amostras (Bahia, out/2022) | amostras/ano por tipo de equipamento | segmento, tipo de equipamento, horas trabalhadas, meses/ano, ponto de coleta, período de coleta, total de coletas, amostras/ano e /mês, ticket médio, conversão |
| Calculadora de amostras v9 (Bianca, mai/2026) | mesma estrutura da v8, intervalos de coleta atualizados | 4 abas, 50 blocos de família; sem cliente nem equipamento real; amostras/ano sem diesel 11.655 (v8: 14.487); perfil em [38](38_calculadora_v9_bianca.md) |
| Customer Status 2026 | base de clientes (2.388; 1.479 ativos; 233 recorrentes), um por linha | Raiz CNPJ, ERP ID, Sales Reps, Sector, Segment, Last Date Sales/Sample, vendas e amostras por período, Annual Sample Potential, % Achieved, equipamentos testados, Faturamento 12 meses |
| Forecast (Keli/Diego) | receita mensal estimada por componente | Receita Recorrente, Não Recorrente Ativa, Novos, Reativados, Churn, Receita Total, Variáveis de Mercado, Novo Total, Projeção por Amostra |

## Qualidade esperada e tratamento

- Registros reais: valores ausentes, outliers, erros de digitação.
- O campo **Annual Sample Potential** aparece colado no Customer Status; a origem será descoberta por engenharia reversa das planilhas, artefatos e dados.
- Parâmetros (ticket médio, conversão) são de out/2022 — **defasados**.
- Validação de dados como parte da metodologia: gates G0–G5 (pandas + **pytest**) nos notebooks `als_*` e nos testes locais. Great Expectations saiu do plano (D25).
- Sem feedback automático do S360 (máquina vendida/parada/trocou de área) — inferir pelo histórico do equipamento.
- **Horímetro (confirmado):** uma leitura por coleta (`horas_oleo`, `horimetro_equipado` em `amostra`), não uma série contínua. `silver_s360` é orientada a TAT e não traz `equipamento` nem `compartimento` (só a bronze).
- Qualidade do S360 (reunião de 21/10): amostras avulsas sem equipamento (identificar e limpar no pré-processamento); equipamentos cadastrados já inativos (engenharia reversa); clientes que superdeclaram frota; frota de alguns grandes clientes em sistema externo.

## Plano de descoberta de dados

1. Schemas e tabelas já listados no [discovery](08_dicionario_de_dados_discovery.md); validar conteúdo, frescor e cobertura.
2. Mapear as tabelas de faturamento (Protheus) e de oportunidades (Zoho) já ingeridas.
3. Validar as chaves de ligação (CNPJ, ERP ID, ID de equipamento, setor/segmento) campo a campo. **Feito em 2026-10-27 (T03)**, resultados em [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2: Protheus ↔ S360 casa 40,1% (50,5% com a regra de grupo `A`+5 dígitos), a cadeia amostra → equipamento fecha em 97,7%, e só 44,8% do faturamento tem cliente S360.
4. Traçar o ciclo de vida do equipamento → compartimento → amostra → faturamento.
5. Mapear as camadas medallion **já existentes** (`bronze_*` e `silver_*` de protheus, s360 e zoho no `LakehouseOel`) e desenhar apenas as tabelas fato/dimensão de saída do Forecast.
6. Gerar relatório de qualidade (missingness, outliers, sanidade de timestamps e horímetro).

## Resultado do perfil de qualidade (T02, 2026-10-27)

Perfil executado contra o SQL endpoint do LakehouseOel (somente leitura); tabelas completas e gates propostos em [08](08_dicionario_de_dados_discovery.md#perfil-de-qualidade-das-tabelas-chave-t02-2026-10-27). Resumo:

- **Volume:** `amostra` 8,66 mi linhas (6,2 mi com `data_coleta` válida 2015–2026-10), `cliente` 10,2 mil, `equipamento` 1,06 mi, `compartimento` 3,48 mi, `notassaida` 58,7 mil (2024-08 → 2026-10), `contasreceber` 58,5 mil (desde 2018-11), Zoho `accounts` 9,8 mil e `deals` 22,2 mil (desde 2026-01).
- **Qualidade:** `data_coleta` 25,81% nula e com valores impossíveis (ano 0001, 1969, 2115); 150 `amostra.id` duplicados; 1.652 itens duplicados em `notassaida`; horímetro com 85 negativos, P99 de 618 mil h e 21 mil valores > 1 mi h; `accounts.id_protheus` 100% nulo.
- **Impacto:** KPI 1 depende de definir a data de referência da amostra e a regra de deduplicação; KPI 2 tem só 27 meses de faturamento e out/2026 parcial.
- **G0:** 22/27 checagens passam; as 5 falhas são achados reais (listados em 08). Pendente decidir limiares e validar casamento de chaves (T03).

## Laboratórios e países (25/11, T52)

- `bronze_s360.laboratorio`: 17 laboratórios em 6 operações (Brasil 11; Chile, México, EUA, Tchéquia, Turquia, Arábia Saudita e Reino Unido, 1 cada). Detalhe em [27](27_investigacao_paises.md) §3.1 e [08](08_dicionario_de_dados_discovery.md).
- Amostras na bronze (ordem de grandeza, ~8,8 milhões no total): Brasil ≈ 92%; Chile, México, Tchéquia e Turquia juntos ≈ 8%; ~22% sem laboratório (`laboratorio_id` nulo). Arábia Saudita e Reino Unido: 0 amostras.
- Junção com compartimento/equipamento (consulta 3, 25/11): perda de 2,2% no Chile, 0,9% na Tchéquia, 0,8% no México, 69,1% na Turquia (sobram 86 amostras) e 95,1% nas sem laboratório, que são 85% de todas as sem compartimento.
- Consultas 5–8 (25/11): amostra sem laboratório = ainda não entrou no laboratório (`data_entrada_laboratorio` nula em 100%); o `operacao_id` da amostra está preenchido nelas. A silver não tem essas amostras. Depois da junção, quase nada se perde por data ou cliente. Últimos 12 meses: Chile 74.924, Tchéquia 17.514, México 7.200, Turquia 85.
- **País = `operacao_id`** (amostra → laboratório → cliente). O `time_zone` do laboratório não serve: Santiago está com o fuso de São Paulo.
- Atenção: o `laboratorio_id` nulo (~1,9 milhão) não dá para atribuir a país pelo caminho atual.
- **Outras fontes de laboratório/país (02/12, não medidas):** `recebimento_amostra` (+ `recebimento_amostra_amostra`) tem `laboratorio_id`; `cliente.operacao_id` dá país; `zoho.accounts` tem `billing_country` e `cod_pais_totvs`; o Protheus tem `filial` nas notas; `usuario.laboratorio_padrao_id`. Explica e ataca os 14–15% da previsão de vendas sem país/laboratório (cliente de vendas sem ponte com o S360). Roteiro: [36](36_roteiro_reuniao_caio.md) §3; tarefa T138.
- **Segmento do Zoho com grafias quase iguais (T115, 01/12/2026):** a auditoria de 01/12 achou "Mid Stream" × "Mid-stream" e "Extraction (Up-stream)" × "Extraction Up Stream". `base.padronizar_segmento`, chamada no `mapa_zoho`, junta rótulos com a mesma chave (minúsculas, só [a-z0-9]; mesma regra de `auditoria._norm_rotulo`) e fica com a grafia mais frequente (no empate, a primeira em ordem alfabética). Vale para consumo e vendas, que usam o mesmo `mapa_zoho`. Os segmentos da Gold diminuem em até 2 (33 → 31). A Silver continua com as duas grafias: a correção definitiva é no cadastro do Zoho. Teste: `tests/test_base.py::test_t115_segmentos_quase_duplicados_viram_um_rotulo`.

## Laboratório e país inferidos (T138, 02/12/2026)

- **Código:** `laboratorio.fontes_laboratorio()` normaliza as fontes e `laboratorio.completar_laboratorio()` preenche o que a amostra não deu. Exportadas em `dev` para o notebook.
- **Ordem do laboratório:** (1) `recebimento_amostra(_amostra).laboratorio_id`; (2) laboratório mais usado do cliente em qualquer período; (3) `filial` do Protheus mapeada pela tabela filial → laboratório (sem a tabela do Caio, a fonte fica vazia); (4) `usuario.laboratorio_padrao_id`. **País:** o da amostra → o do laboratório inferido → `cliente.operacao_id` → `zoho.accounts.billing_country`/`cod_pais_totvs`.
- **Marcação:** colunas `origem_laboratorio` (`medido` = laboratório principal da amostra, nunca trocado; `inferido`), `fonte_laboratorio` e `fonte_pais`. Cliente só de vendas entra por `entidades=`. País nunca vira laboratório.
- **Totais:** só atributos mudam; teste `tests/test_laboratorio.py` prova que a soma sem filtro e as linhas do medido ficam iguais antes e depois.
- **Cobertura:** `completar_laboratorio` devolve a tabela `cobertura` (fonte × clientes × % do peso, ex.: previsão de vendas), pronta para medir no Fabric.
- **Pendente (não medido):** a medição real no Fabric (R$ 906 mil/mês sem laboratório) não rodou: esta tarefa é offline e sem acesso ao Fabric. Falta ligar `fontes_laboratorio` em `als_50_pre_consultas.py` com as leituras das 4 tabelas, rodar e registrar a `cobertura` aqui. Também depende do Caio (36 §4, itens 1–2: aceitar "inferido" e a tabela filial → laboratório). `origem_laboratorio` ainda não está no contrato de `resumo_cliente` nem de `mix_laboratorio` (fora do `Toca`): vai numa tarefa de contrato.
- **Testes:** 395 passam; falha só `test_layout_als::test_pagina_padrao_als` (logotipo ausente no worktree, sem relação).

## Pendências de cadastro além do top 10 (T122, 01/12/2026)

`src/serving/pendencias_cadastro.py` (T114) ganhou três listas no mesmo `saida/pendencias_cadastro.csv` (mesmas colunas; gravado a cada mensal pelo `als_51`) e na seção 8 do relatório técnico (top 10 de cada, com a coluna "o que falta"):

- **`so_id_cru`:** cliente que aparece só pelo ID (`s360:`, `zoho:` ou `protheus:`; nome vazio ou igual ao ID). O detalhe muda com o prefixo: `s360:` = sem ponte com o Zoho (cadastrar id_cigam/codigo_legado que case); `zoho:` = conta Zoho sem CNPJ e sem razão social nas saídas; `protheus:` = código Protheus sem conta no Zoho. **T137 (02/12):** o `s360:` sem ponte com o Zoho mostra o nome do S360 (`bronze_s360.cliente`: razao_social, senão nome; coluna `nome_s360` de `v_als_src_cliente` em `src/pipeline/dev.py`), sai de `so_id_cru` e fica em `s360_sem_ponte`; sem nome no S360, segue o ID. A chave e os números não mudam.
- **`nome_repetido`:** o mesmo nome (chave `chave_rotulo`) em IDs diferentes, e raiz de CNPJ fictícia (8 dígitos iguais ou 12345678). `n_contas` = quantos IDs têm o nome; os grupos saem pelo volume somado.
- **`achieved_acima_300`:** % Achieved (realizado 12m / potencial 12m, D6) acima de 300%, só com potencial > 0. A frota cadastrada não explica o volume (frota de terceiros ou equipamento sem cadastro).

Conferência com a rodada de 01/12 (`resultados_0112_1520`, payload do `consumo_executivo.html`, 3.016 clientes, 888.040 amostras em 12 meses):

| Lista | Clientes | Amostras 12m | % do volume |
|---|---:|---:|---:|
| `so_id_cru` | 1.129 (1.036 `s360:` + 90 `zoho:` + 3 `protheus:`) | 55.095 (s360: 37.615; zoho: 16.981; protheus: 499) | 6,2% |
| `nome_repetido` | 10 IDs em 4 nomes: VALE (33592510 Mobile × 33931478 sem_segmento), TECHNICO NORTE (05016300 × 11111111, raiz fictícia), PAULO DE ARAUJO RODRIGUES E OUTROS (×4), MARIA DE FATIMA CASTRO PEREIRA (×2) | 19.620 | 2,2% |
| `achieved_acima_300` | 33 (24 com raiz CNPJ, 7 `zoho:`, 2 `s360:`); RUMO MALHA PAULISTA 673%, COSAN LUBRIFICANTES 19.967 amostras para potencial 85 (23.435%), MRS LOGISTICA 308%, AGGREKO 386% | 74.995 | 8,4% |

Os 1.036 `s360:` e as 37,6 mil amostras batem com a auditoria (13 §3). A auditoria contou só os `s360:`; os 90 `zoho:` sem nome (17,0 mil amostras) são achado novo: contas Zoho sem CNPJ que chegam às saídas sem nome (conferir a razão social no Zoho). MARIA DE FATIMA CASTRO PEREIRA também é achado novo. Testes: `tests/test_pendencias_cadastro.py::test_t122_*`.

**Por país (02/12/2026).** No mesmo payload, dos 1.036 `s360:`, 999 são de laboratórios de fora do Brasil: Tchéquia 731, Chile 152, México 105, Turquia 10 e EUA 1. Tchéquia, México e Turquia não têm nenhum cliente com nome **no Zoho**; no S360, `nome` está preenchido em 100% (medido em 02/12; `razao_social` vazia nesses países). O Chile tem nome na maior parte (277 contas `zoho:`; 31 delas sem razão social). Dos 90 `zoho:` sem nome, 59 são do Brasil. A causa é a ponte S360 → Zoho por códigos do ERP do Brasil; o `nome`/`razao_social` da `bronze_s360.cliente` não é lido (`FONTES` em `src/pipeline/dev.py`). Pauta: [15](15_pauta_decisoes_time.md) §9; correção: T137.

## Curva de completude contra o realizado (T121, 01/12/2026)

- **Curva usada nas rodadas de 17/11 e 24/11** (`completude.parquet`, mediana dos meses maduros): 54,1% lançado no fim do mês, 71,8% em 7 dias, 84,7% em 15, 93,3% em 30, 96,3% em 45, 97,9% em 60 e 99,0% em 90. Na leitura de 01/12, novembro aparece com ~56% e a conta direta dá 56,8 mil ÷ 0,56 ≈ **101 mil** (técnico de 01/12).
- **Não é plausível:** seria o maior mês da série (o pico é mai/25, 94,4 mil) e +39% sobre nov/25 (72,5 mil). Os meses maduros mais recentes caem contra o ano anterior: ago/26 −6,7%, set/26 −3,6%, out/26 −8,7% (ago–out −6,4%). Nov/25 ajustado por essa tendência dá **~67,9 mil**.
- **Duas leituras do mesmo mês mostram que a curva superestima o que ainda chega, cerca de 2×.** Setembro: 82.703 em 28/10, 85.097 em 24/11 e 85.398 em 01/12 (+3,3% entre 28/10 e 01/12; a curva previa +6,3%). Outubro: 80.460 em 24/11 e 81.970 em 01/12 (+1,9%; a curva previa +4,0%). Os meses antigos quase não mudam entre rodadas (fev–jul/26: até +0,3%), então a diferença não é de reprocessamento.
- **Leitura:** se só metade do que a curva espera ainda chega, novembro estava ~75–80% lançado em 01/12 e deve fechar perto de 70–75 mil, não 101 mil. A curva mede a entrada no laboratório (`data_entrada_laboratorio − fim do mês de coleta`). A curva do diário (T104, por amostra e só nos 12 meses anteriores) dá o mesmo ~57% no fim do mês. Então a diferença não vem de períodos antigos na mediana; mais provável é que a data de entrada não seja o momento em que a amostra aparece na série. **Hipótese, não confirmada:** a data é regravada em reentrada ou reanálise, ou a amostra já está na Silver antes dela.
- **Como conferir:** pela leitura de ~15/12, quando a curva espera 85% de novembro lançado (dia em que a curva relativa passa de 0,85). Se novembro estiver perto de 66–70 mil e mudar pouco até janeiro, a curva está pessimista. Consulta para fechar a causa: por mês de coleta de 2026, quantas amostras já existiam na Silver no fim do mês (`data_cadastro` ou equivalente, se houver) e quantas tinham `data_entrada_laboratorio` até o fim do mês. Alternativa sem SQL novo: medir a curva pelas próprias leituras sucessivas do realizado (snapshots do mensal e Gold `als_fc_acompanhamento_diario`).
- **Teto de sanidade (T121):** a estimativa do mês incompleto (cuidados do técnico) e a projeção do diário passam por um teto: o mesmo mês do ano anterior × a variação a/a dos 3 últimos meses maduros (≥ 90% lançados), mais 20% (`acompanhamento.teto_fechamento`; sem o ano anterior, média dos 6 últimos maduros). Novembro/26: referência 67,9 mil e teto **81,5 mil**. Acima do teto, o técnico não dá número: diz que o mês fecha na faixa de 56,8 mil (já lançado) a 81,5 mil e manda aguardar a leitura de ~15/12. O diário deixa `projecao_mes` vazia, e o executivo mostra "aguardar" no cartão. Teste: `tests/test_t121_teto_fechamento.py`.
- **Teto também na entrada dos modelos (T126, 02/12/2026):** até a T121 o teto valia só para o texto; os modelos recebiam y ÷ fração sem limite. Agora `acompanhamento.completar` limita o fator pelo mesmo teto (total e segmento pelo teto de cada um, segmento ≤ total; cliente e equipamento pelo fator do total; nunca abaixo do observado). Na reconstrução de 01/12 (total do técnico, curva de 24/11): nov/26 entra com 81,5 mil em vez de 99,4 mil; a média de 12 meses do total que entra nos modelos cai de 78,0 mil para 76,6 mil (fechados: 75,3 mil). O `als_50` imprime por mês a fração lançada, o fator da curva, o aplicado e se o teto cortou. Detalhe em [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §3.

## Horímetro: medida de frequência real (T153, 09/12/2026)

`src/pipeline/frequencia_real.py` aplica a regra de qualidade do horímetro (negativos fora; acima do P99 das leituras positivas fora; salto ≤ 0 não é intervalo) e mede `horas_oleo`, salto entre coletas e horas por ano por tipo de compartimento e família; detalhe e arquivos em [38](38_calculadora_v9_bianca.md) §4.1. Os números reais (cobertura por família, P99 do dia da rodada) entram aqui depois que o Rafael rodar o `als_60_frequencia_real` no Fabric.
