# 38 · Calculadora de amostras v9 (Bianca, maio/2026)

Recebida em 05/12/2026 (`Calculadora de amostras v9 - horimetros preventiva - maio.2026 (1).xlsx`), na raiz do checkout. A planilha e a conversão em texto ficam **fora do git** (`.gitignore`; o repositório é público). Lida com `src/features/calculadora.py` (`ler_calculadora`) e comparada célula a célula com a v8 (out/2022, [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2). Tarefas: T147–T150 no [BACKLOG](../BACKLOG.md), Bloco O.

## 0. Como a planilha entra no código (T147, 08/12/2026)

- **Arquivo:** `achar_calculadora()` em `src/features/calculadora.py` escolhe a **versão mais nova** `Calculadora de amostras v*.xlsx` da pasta (`ALS_PASTA_PLANILHAS`; padrão: raiz do repositório). A comparação é pelo **número** da versão (v10 > v9). `ALS_CALCULADORA` (caminho completo) tem prioridade. Duas planilhas da mesma versão na pasta dão erro.
- **Coluna `versao`:** `ler_calculadora()` põe `v8`/`v9` como primeira coluna de blocos e compartimentos. `specs/calculadora_familias.csv` (50 + 50 blocos) e `specs/calculadora_compartimentos.csv` trazem as duas versões. Regerar: `python notebooks/00_validacao/02_engenharia_reversa_planilhas.py --so-calculadora`.
- **Testes T155 (08/12/2026, Python da base Anaconda, `ALS_PASTA_DADOS` e `ALS_PASTA_PLANILHAS` no checkout principal):** `python -m pytest`: **875 passed, 4 skipped, 4 failed** em 22 min. Falhas: `test_backlog::test_toca_sem_espaco_dentro_do_caminho` (campo Toca do BACKLOG, fora do escopo da T155), `test_layout_als::test_pagina_padrao_als` e 2 em `test_serving` `[real]`, as mesmas de relatório/Gold já registradas acima. Os testes da Calculadora (28) passam.
- **Diff v8 × v9 por compartimento (T155, 08/12/2026):** `diff_versoes(comps)` alinha as duas versões por aba + família + variante + compartimento + `ordem` (a ocorrência do compartimento dentro da chave, para famílias repetidas como Trator de pneu, Forwarder e Harvester). Gera `specs/calculadora_diff_v8_v9.csv` (86 linhas: 82 com intervalo diferente e 4 `vazio_nas_duas`). Regerar (raiz do repositório): `python -c "import pandas as pd; from src.features.calculadora import diff_versoes; diff_versoes(pd.read_csv('specs/calculadora_compartimentos.csv')).to_csv('specs/calculadora_diff_v8_v9.csv', index=False, encoding='utf-8')"`. `tests/test_calculadora.py::test_spec_diff_v8_v9_bate_com_a_funcao` confere o arquivo com a função.
- **Resultado dos testes (08/12/2026, Python da base Anaconda):** `python -m pytest`: **793 passed, 4 skipped, 8 failed** em 16 min. Os 8 que falham (`test_layout_als::test_pagina_padrao_als`, 2 em `test_serving`, 5 em `test_t135_backtest_segmentos`) **já falham no commit base** (`9658c7fc`), sem nenhuma mudança da T147; são de relatório/Gold e ficam para o dono de cada um. Todos os testes da Calculadora passam, com as planilhas reais lidas. A planilha v9 fica fora do git (`*.xlsx` no `.gitignore`); em worktree, `ALS_PASTA_PLANILHAS` aponta para o checkout principal.
- **Reprodução:** v9 reproduz 48 de 50 blocos (as mesmas 2 divergências da v8, causa no §4 item 4).

## 1. O que mudou da v8 para a v9

Mesma estrutura: 4 abas (Construção/Mineração, Agro, Florestal e MSC), 50 blocos de família, mesma regra por compartimento: coletas/ano = ⌊horas de uso no ano ÷ intervalo de coleta⌋ × máquinas. **Mudaram só os intervalos de coleta e um parâmetro**: os meses de uso do primeiro Forwarder Ponsse (12 → 9, 2 linhas, sem e com diesel). Máquinas, horas e km não mudam em nenhum bloco. A comparação compartimento a compartimento (T155) está em `specs/calculadora_diff_v8_v9.csv`, gerada por `diff_versoes()` (`src/features/calculadora.py`).

**Intervalos que mudaram (sem diesel; 40 compartimentos: 25 de 250 → 500 h e 15 de 1.250 → 1.500 h):**

| Setor | Compartimentos (famílias) | v8 | v9 | Linhas |
|---|---|---:|---:|---:|
| Construção/Mineração | **MOTOR** (Escavadeira, Motoniveladora, Motoniveladora 6WD, Plataformas, Pá carregadeira, Retroescavadeira, Tratores de esteira) | 250 h | **500 h** | 7 |
| Agro | **MOTOR** (10 famílias: Caminhões cana, Colhedora de cana, Colheitadeira, Cotton picker, Moto-bomba, Manipulador, Pulverizador, Trator de pneu e Trator de pneu 5000, Utilitário) | 250 h | **500 h** | 10 |
| Agro | Diferenciais, reduções finais e transmissão (Caminhões cana: diferenciais dianteiro e traseiro e transmissão; Colhedora de cana: reduções finais direita e esquerda; Cotton picker: transmissão/hidráulico) | 250 h | **500 h** | 6 |
| Florestal | **MOTOR** (Feller e Skidder) | 250 h | **500 h** | 2 |
| Florestal | Boogies, diferenciais, radiador e caixa divisora das bombas (Forwarder: 7 linhas; Harvester Ponsse: 8 linhas) | 1.250 h | **1.500 h** | 15 |

Em Construção/Mineração só o **motor** mudou: hidráulico, transmissão e eixos já eram 500 h na v8 e não aparecem no diff. Com diesel, somam-se 2 linhas de DIESEL (Forwarder e Harvester, 1.250 → 1.500 h): 42 compartimentos com intervalo diferente.

Quatro células de intervalo estão **vazias nas duas versões**, então não mudaram e não são erro de leitura: CAMINHÕES (transmissão, comandos e diesel) e PLATAFORMAS (diesel). Elas aparecem no diff com o motivo `vazio_nas_duas`, para conferência. Os três compartimentos de caminhão já têm 0 coletas digitadas.

Efeito nos totais (amostras/ano **sem** contar o diesel da máquina, e faturamento do dealer = amostras × 5% × R$ 1.950):

| Aba | v8 | v9 | Variação |
|---|---:|---:|---:|
| Construção/Mineração | 12.279 | 10.048 | −18,2% |
| Agro | 2.117 | 1.520 | −28,2% |
| Florestal | 91 | 87 | −4,4% |
| **Total** | **14.487** | **11.655** | **−19,5%** (R$ 1,41 mi → R$ 1,14 mi) |

Com o diesel: 12.656 (v9). Pela regra de 3 por compartimento: 10.095 + 1.062 + 168 = 11.325, igual à v8 (não depende do intervalo).

**Efeito sem a Escavadeira (T155, travado em `tests/test_calculadora.py::test_efeito_sem_escavadeira_v8_v9`):** a Escavadeira (556 máquinas × 2.000 h/ano) vai de 12.232 para 10.008 amostras/ano sem diesel. Sem ela, o total vai de **2.255 para 1.647 (−27,0%)**. Ela responde por **78,5% da queda** (−2.224 de −2.832). Por isso a queda de −19,5% depende de uma única linha de planilha (§4, pergunta 2).

**Datas dos arquivos (metadados, não o nome):** o nome da v8 diz "out.2022", mas a última gravação dela é de 28/08/2026 (pelo Bahia). A v9 ("maio.2026") foi gravada em 03/12/2026 (Excel Online). Logo, os valores da v8 não estão garantidos como de 2022: a comparação é entre as duas planilhas como estão hoje.

**Efeito colateral do piso (⌊ ⌋):** com intervalo de 500 h, máquina que roda menos que isso por ano deixa de gerar coleta. Agro COLHEITADEIRA (3 máquinas, 300 h/ano) foi de 3 para **0** amostras; Pá carregadeira (500 h) foi de 6 para 5. O resultado "zero" é da regra, não de erro de leitura.

## 2. O que a v9 significa para o Potencial

- O Potencial dos relatórios **não vem da Calculadora**: vem do Customer Status (valor colado, 1.314 clientes, 1,19 mi amostras/ano) e do benchmark da T16 sobre a frota ativa ([14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §1, `dev.py potencial`). A v9 não muda nenhum número publicado.
- A Calculadora é o único lugar que diz **quantas coletas por compartimento por ano** cada família deveria ter. Isso serve de referência para a aderência hierárquica (coletados ÷ cadastrados, [37](37_reuniao_churn_aderencia_2026-12-02.md) R2) e para a janela de churn por família (R3).
- A decisão de a Calculadora virar fonte do Potencial não foi tomada (pergunta 7 do §4). Até lá a T149 só mede o efeito.

### 2.1 Medição do efeito (T149, 08/12/2026; `scripts/medir_potencial_v9.py`, testes em `tests/test_medir_potencial_v9.py`)

Só medição; nenhum relatório, Gold ou medida mudou. Entradas: `specs/calculadora_familias.csv` (sem diesel, regra ⌊horas ÷ intervalo⌋), `data/potencial/` (T16: 1.996 clientes, 166.600 equipamentos ativos nos 12 meses antes do corte 01/10/2026) e o Customer Status (1.314 clientes com potencial, 1.188.298 amostras/ano). Saída em `data/potencial/medicao_v9/` (fora do git). Rodar: `ALS_PASTA_DADOS=<checkout>/data python scripts/medir_potencial_v9.py`.

**Limite dos dados:** o equipamento em `data/` não traz a família (o de-para segue pendente, §3.1), então o **Real não sai por família, só por setor**. O setor vem do segmento do cliente (convenção da medição: Cana, Grãos e Algodão → Agro; Florestal e Celulose → Florestal; Construção, Mineração, Cimento/Agregados e Preparação → Construção/Mineração; o resto, inclusive Mobile e Road, fica "fora da Calculadora" e não muda). Cada família é comparada com o equipamento ativo do seu setor.

**(1) Taxa por máquina e Real.** A queda se concentra em poucas famílias (amostras/ano por máquina, v8 → v9): Caminhões cana 54 → 30, Colhedora de cana 60 → 42, Moto-bomba 12 → 6, Trator de pneu 21 → 15 (5000) e 19 → 16 (4×4), Pulverizador 8 → 6, Escavadeira 22 → 18, Pá carregadeira 6 → 5, Feller 11 → 9, Skidder 15 → 13; Colheitadeira 1 → 0 (300 h/ano abaixo do intervalo de 500 h). Forwarder e Harvester não mudam (17, 15, 17, 16). O Real por equipamento ativo é **bem menor** que o esperado pela Calculadora: mediana 4 (Agro), 5 (Construção/Mineração) e 2 (Florestal); p75 de 7, 8 e 3. A fatia dos equipamentos ativos do setor com Real **acima** do esperado, v8 → v9: Colheitadeira 77% → 100%, Manipulador 53% → 63%, Pá carregadeira 34% → 42%, Moto-bomba 12% → 30%, Pulverizador 20% → 30%, Retroescavadeira e Plataformas 12% → 15%, Motoniveladora 9% → 12%; as demais ficam abaixo de 10% (Escavadeira 4% → 6%, Trator de pneu 5–6% → 8–9%). Leitura: nas famílias de taxa alta a Calculadora é um teto distante do Real (por isso a medição por setor não indica erro); a v9 só "fica abaixo do Real" onde a taxa já era baixa (Colheitadeira, Manipulador, Pá carregadeira). Sem a família no equipamento, isso é indício, não prova.

**(2) Efeito da v9 sobre o Potencial, se ele adotasse a Calculadora.** Fatores v9 ÷ v8 por setor: Agro 0,718, Construção/Mineração 0,818, Florestal 0,956; total 0,8045 (−19,55%; R$ 97,50 por amostra = R$ 1.950 × 5%).

| Base do Potencial | Total atual | Queda com o fator do setor | Queda uniforme de 19,55% |
|---|---:|---:|---:|
| T16 (benchmark, 1.996 clientes) | 1.080.580 | **−138.539 amostras/ano** (−12,8%; −R$ 13,5 mi) | −211.238 (−R$ 20,6 mi) |
| Customer Status (1.314 clientes) | 1.188.298 | **−173.729** (−14,6%; −R$ 16,9 mi) | — |

Por setor (T16, fator do setor): Agro −108.718 (de 385.523; −R$ 10,6 mi), Construção/Mineração −29.704 (de 163.487; −R$ 2,9 mi), Florestal −116 (de 2.642); **fora da Calculadora 528.929 amostras (49% do T16) não mudam**. Por segmento, os maiores efeitos: Cana −83.006 (de 294.345), Grãos −24.975, Construção −26.301, Preparação −2.736, Cimento −658. Customer Status: Agro −149.601, Construção/Mineração −21.134, Florestal −2.995. A tabela completa por segmento (efeitos em amostras e R$, e fatia de clientes) está em `efeito.csv`. O R$ é faturamento do dealer pela regra da planilha, não o KPI 2 dos relatórios.

**Efeito no % Achieved:** hoje 22,6% dos clientes do T16 têm Real acima do Potencial (o Customer Status colado deixa cerca de 26%, §0 do 14). Com o Potencial reduzido pelo fator do setor, a fatia sobe em Cana (25% → 36%), Grãos (24% → 48%), Construção (26% → 39%), Preparação (21% → 48%) e Algodão (25% → 38%): onde a queda é maior, mais clientes passam de 100% do potencial.

**(3) O que não muda.** O Potencial publicado continua vindo do Customer Status (valor colado) e do benchmark da T16 (`dev.py potencial`); a v9 **não altera** nenhum desses números, nem os relatórios. Os valores do item (2) só valem se houver decisão de adotar a Calculadora (T150, pergunta 7).

**Recomendação.** Não adotar a Calculadora como fonte do Potencial agora: (a) o benchmark observado (T16) tem taxa por equipamento de 2 a 7 amostras/ano, bem abaixo das taxas da Calculadora (6 a 60), então os dois medem coisas diferentes (frequência de preventiva ideal × consumo real); (b) a Calculadora cobre só 3 setores e 22 famílias (51% do Potencial T16 está nesses setores); (c) o total de Construção/Mineração depende de uma Escavadeira de 556 máquinas que pode ser exemplo (pergunta 2), e 70 linhas não têm horas/km. Usá-la como referência de frequência por família/compartimento (churn e aderência, T141) é o uso seguro. Se a decisão for adotar, usar os fatores por setor, nunca o −19,5% uniforme. Depende também do de-para de família (pendência do §3.1) para comparar o Real por família.

**Testes (08/12/2026):** `python -m pytest` (Python da base Anaconda, `ALS_PASTA_DADOS` e `ALS_PASTA_PLANILHAS` no checkout principal): **858 passed, 4 skipped, 3 failed** em 19 min 45 s. Os 3 que falham (`test_layout_als::test_pagina_padrao_als` e 2 em `test_serving`, `[real]`) são os mesmos de relatório/Gold já registrados no §0 como falhas do commit base, sem relação com a T149; os 8 testes novos (`tests/test_medir_potencial_v9.py`) passam.

## 3. Frequência e sazonalidade que a v9 traz (insumo da T141/T148)

- **Intervalos de coleta por compartimento (h):** Construção/Mineração 500 e 1.000 (caminhões em km: 15.000, 30.000 e 60.000); Agro 500 e 1.000; Florestal 300 a 1.500 (varia por marca e família).
- **Meses trabalhados por ano** (a sazonalidade que o 37 R3 pede): Agro vai de 3 (trator de pneu "5000") a 12 (caminhão cana, manipulador); colhedora de cana 9; Florestal 3 a 9; Construção/Mineração 12, e 9 em plataformas e caminhões. Bate com a ata de 02/12: soja/cana têm janela curta; mineração é contínua.
- As famílias que o Caio citou na reunião (colhedora de cana, caminhão, trator, colhedora de algodão) são as da aba **AGRO** (colhedora de cana, caminhões e caminhões cana, trator de pneu, cotton picker). Por isso a T140 foi dada como recebida; a autoria do arquivo (Bianca) e a ata de 01/12 confirmam (§4 pergunta 8).
- A planilha não tem cliente nem equipamento real: são exemplos por família. Falta o de-para com `equipamento.familia_equipamento_id` do S360 (pendência R2 do [14](14_fase0_engenharia_reversa_e_base_de_codigo.md)); entra na T148.

**Uso no churn progressivo (T152, 09/12/2026):** `src/models/churn.py` (`janelas_familia`) lê esta tabela e dá a cada `familia_equipamento_id` a janela de silêncio `12 − meses_ano + 3` (4 a 12; o bloco mais sazonal da família manda; contínua ou sem dado de uso = 6). Enquanto o de-para estiver vazio, nenhuma família tem janela e vale 6 meses ([37](37_reuniao_churn_aderencia_2026-12-02.md) §11).

### 3.1 Tabela de apoio `specs/frequencia_coleta_familias.csv` (T148, 08/12/2026)

Gerada por `frequencia_coleta()` (`src/features/calculadora.py`) a partir dos specs da v9: **345 linhas** = 1 por compartimento de cada um dos 50 blocos (22 famílias × detalhe × variante sem/com diesel). Colunas: setor, aba, família, detalhe, variante, compartimento, intervalo e `unidade` (h; km nos caminhões de Construção/Mineração, 15.000 a 60.000 km), `uso_ano`, `horas_ano`, `km_ano`, `meses_ano`, `sazonal` (0 < meses < 12), `coletas_ano` (por máquina, ⌊uso ÷ intervalo⌋), `n_compartimentos` (denominador da aderência, 37 R2), `sem_uso_informado`, `familia_equipamento_id` e `de_para`. Sem dado de cliente. Os compartimentos entram nos blocos pela ordem (o spec não traz o detalhe e há família repetida na aba: Trator de pneu, Forwarder, Harvester), com `n_compartimentos` como tamanho da fatia; se a soma não fecha, a função para.

- **Sazonais (meses de uso < 12):** Agro: Trator de pneu 3 a 7, Colheitadeira 6, Colhedora de cana 9, Cotton picker 9, Pulverizador 9, Moto-bomba 7; Florestal: Forwarder 3 a 9, Harvester 9, Skidder 6, Feller 7; Construção/Mineração: só Caminhões e Plataformas (9). Contínuas (12): Retroescavadeira, Pá carregadeira, Motoniveladora, Caminhões cana, Manipulador.
- **Intervalo por compartimento:** 500 ou 1.000 h em quase tudo; Florestal tem 300 a 1.500 h (Ponsse 350 a 1.500). Compartimentos por família: de 1 (Moto-bomba) a 11 (Harvester Ponsse).
- **De-para com `familia_equipamento_id`: não casou nenhuma das 22 famílias.** Em `data/` o S360 só tem `equipamento_id` e `cliente_id` (`base/bruto/equipamentos.parquet`) e a base mensal por equipamento; nenhuma tabela traz o código ou o nome da família (confirma a pendência R2 do [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2). Por isso `familia_equipamento_id` fica vazio e `de_para = sem_de_para` nas 345 linhas. Para casar: pedir ao Caio a tabela de família do S360 (código → nome) ou o mapa feito à mão pela Bianca; o resto é juntar pela coluna `familia`.
- **Sem uso informado (70 linhas, `sem_uso_informado`):** Colheitadeira, Cotton picker, Utilitário, Trator de esteira, Motoniveladora 6WD e os Caminhões de Construção/Mineração não têm horas nem km na planilha; `coletas_ano` fica 0 e **não** deve ser lido como "não coleta". Escavadeira e Trator de esteira também têm 0 ou vazio nos meses de uso; ali `sazonal` é falso por falta de dado. Entra na lista de perguntas do §4. Cinco compartimentos (Caminhões e Plataformas de Construção/Mineração) vêm sem intervalo (vazio ou 0): `coletas_ano` 0 ou vazio.

#### T156 (09/12/2026): sazonalidade real × meses de uso

O cruzamento dos meses de uso desta tabela com o índice mensal do consumo real por segmento está no [37](37_reuniao_churn_aderencia_2026-12-02.md) §12 (concordam em Cana e em Construção; não concordam em Grãos). A regra padrão (meses vazios = 12; `sem_uso_informado` nunca vira "não coleta") é `aplicar_regra_padrao()` em `src/features/sazonalidade.py`; a tabela em si não mudou.

#### T154 (09/12/2026): de-para por palavra no modelo, **parcial: falta a saída da T153**

- **Bloqueio:** a saída da T153 (`Files/als_oilmodel/saida/frequencia_real/`, em especial `modelos_familia.csv`) **não está em `data/`**, e `base/bruto/equipamentos.parquet` não tem coluna de modelo nem de família. Sem ela não há como ligar os 515 `familia_equipamento_id` às 22 famílias; nenhum id foi inventado. `familia_equipamento_id` segue vazio e `de_para = sem_de_para` nas 345 linhas.
- **Feito (offline, testado):** `REGRAS_FAMILIA`, `casar_modelo()` e `propor_de_para()` em `src/features/calculadora.py` (palavra inteira, sem acento; "ESCAVADEIRA" não casa dentro de "RETROESCAVADEIRA"; "6WD" separa a Motoniveladora; "TRATOR" sem "ESTEIRA" vai para Trator de pneu). Confiança por pureza do id (equipamentos casados ÷ equipamentos do id): alta ≥ 0,9, média ≥ 0,6, baixa abaixo disso ou id que casa duas famílias; família sem modelo casado = `sem_correspondencia`. `frequencia_coleta(..., de_para=)` preenche `familia_equipamento_id` (ids separados por `;`) e `de_para = casado_<confiança>`. `specs/familia_de_para.csv` traz hoje as 22 famílias com a regra e confiança `aguarda_saida_t153`.
- **Para fechar:** trazer `modelos_familia.csv` (e `compartimentos` por família, se existir) para `data/` e rodar `python scripts/gerar_familia_de_para.py <caminho>/modelos_familia.csv`; isso grava o `familia_de_para.csv` e preenche a `frequencia_coleta_familias.csv`. Depois, conferir com os nomes de compartimento de cada id (a Calculadora usa MOTOR, ARREFECIMENTO, REDUÇÃO FINAL...) antes de subir a confiança.
- **Lista de validação para a Bianca (preencher após a rodada):** só entram as famílias que não saírem `alta`. Já se sabe que serão baixas ou duvidosas por construção: **Trator de pneu × (5000)** (a "5000" é série de modelo, não tipo), **Caminhões × Caminhões cana × Plataformas** (palavra "caminhão" não diz o uso na cana), **Harvester × Forwarder** (mesmo fabricante e provável id misto), **Utilitário** e **Moto-bomba** (palavras genéricas), **Motoniveladora × 6WD**. A pergunta ao Caio (tabela de família do S360) só vale se, mesmo com o `modelos_familia.csv`, o modelo não bastar.

## 4. As 8 perguntas, feitas primeiro aos documentos e aos dados (T150 refeita, 08/12/2026)

A T150 nasceu com 8 perguntas para a Bianca e o Caio. Antes de enviar qualquer coisa, cada uma foi feita ao repositório (docs, specs, `data/`) e aos metadados e fórmulas das próprias planilhas. Cinco ficaram respondidas, duas viraram pedidos objetivos e uma é decisão. A mensagem curta que sobra está na T150 do [BACKLOG](../BACKLOG.md).

| # | Pergunta | Resposta achada | Fonte | O que sobra |
|---|---|---|---|---|
| 1 | 250 h → 500 h: nova regra ou cadastro? | Corrigido no §1 (T155, 08/12): o primeiro texto exagerava. Blocos alinhados, v8 × v9, sem diesel: em Construção/Mineração só o **MOTOR** mudou (7 linhas; hidráulico, transmissão e eixos já eram 500 h na v8); no Agro, MOTOR (10) e 6 linhas (diferenciais, reduções, transmissão); na Florestal, MOTOR (2) e 15 linhas de 1.250 → 1.500 h (bogies, diferenciais, radiador, caixa divisora). As 4 células de intervalo vazias estão vazias nas **duas** versões (sem mudança; motivo `vazio_nas_duas` no diff, T155) | `specs/calculadora_compartimentos.csv` | O **porquê** é só da Bianca. Evidência para a conversa: `amostra.horas_oleo` (41% preenchido) e `horimetro_equipado` (58%) dão as horas reais entre coletas por compartimento (T153) |
| 2 | Escavadeira de 556 máquinas × 2.000 h é frota real? | Os dados não identificam: 20 clientes têm de 540 a 620 equipamentos com coleta em 12 meses. O que pesa: essa **única célula** é 99,6% de Construção/Mineração e **78,5% de toda a queda** (−2.224 de −2.832). **Sem a Escavadeira a queda é −27,0%** (2.255 → 1.647), não −19,5%. A planilha dá 18 amostras por máquina por ano; o real é 5,44 por equipamento ativo (mediana 2; 166.600 equipamentos, 907 mil amostras em 12 meses até set/26) | `calculadora_familias.csv`; `base_equipamento_mes.parquet` | Pergunta à Bianca, agora com o número que pesa. A T153 mede as horas por ano reais |
| 3 | Células vazias e `#DIV/0!` | Os `#DIV/0!` são só "amostras por mês trabalhado" (Escavadeira sem meses); nenhum total os usa (`C2` soma as colunas de amostras por ano). O que importa é a falta de meses, horas ou km em 70 linhas (§3.1) | fórmulas da aba CONST-MIN | **Regra padrão no código** (meses vazios = 12, contínuo; `sem_uso_informado` nunca vira "não coleta", T156). Pedir à Bianca só as famílias com volume (Escavadeira, caminhões) |
| 4 | Caminhões em km e 315 × 495 | Causa provada em quatro células da própria planilha (item 4 abaixo) | `test_causa_das_divergencias_agro_v9` | Vira **pedido** de correção, não pergunta |
| 5 | Florestal, primeiro Forwarder de 12 para 9 meses | Só esse bloco mudou e **não altera nenhum total** (as horas por ano são digitadas); só afeta a sazonalidade. No consumo real, **cana-de-açúcar é o único segmento fortemente sazonal**: dez–mar em 43–60% da média e mai–nov em 115–147% (abr, 86%), coerente com os 9 meses da colhedora de cana. Grãos, construção, ferrovia e os demais ficam entre 70% e 120% | `data/base/base_cliente_mes.parquet`, 36 meses até set/26, por segmento (agregado) | **Fechada.** Florestal não tem segmento próprio nos dados; fica como a planilha diz (T156 registra o índice) |
| 6 | Ticket R$ 1.950 e conversão 5% | R$ 1.950 × 5% = **R$ 97,50 por amostra**. Medido no Protheus em 12 meses até set/26: **R$ 81,5 por amostra (análise) e R$ 127 (faturamento total)**. A ordem de grandeza bate e o KPI 2 **não usa** esses parâmetros (usa o R$ por amostra medido, por segmento). A taxa de 70% já tinha saído em 21/10 (D4) | `data/kpi2/vendas_t58/receita_por_amostra.parquet`; 13 R7 e D4 | **Fechada.** RN-11 e R7: "não usado no KPI 2; valor consistente com o medido" |
| 7 | A Calculadora vira fonte do Potencial? | Bahia (reunião de 21/10): a planilha aplica **por cliente**, com a família e os pontos de coleta de cada equipamento; "não evoluiu porque reflete a identidade do equipamento"; cobre 20 a 30 famílias (~80% do negócio). Ela é uma tabela de **taxa por máquina**, não de população: soma 11.655 amostras por ano contra 907 mil amostras reais em 12 meses (1,3%). Sem o de-para de família (T154) não dá para aplicá-la à frota do S360 | transcrição da reunião de 21/10 (fora do git); 13 R1 e T05 | **Decisão** do Rafael e do Caio. Recomendação: referência de frequência (churn e aderência) agora; o Potencial segue Customer Status + T16 até existir o de-para |
| 8 | É a planilha de frequência da Bianca (T140)? | **Sim.** A Bianca é a autora dos dois arquivos (criação em 2019, nos metadados); a ata de 01/12 cita colhedora de cana, caminhão, trator e colhedora de algodão, que são as famílias da aba AGRO. A v9 foi gravada em 03/12/2026 (Excel Online); a v8 "out/2022" foi gravada pela última vez em 28/08/2026 pelo Bahia, então os valores dela podem não ser de 2022 | metadados do `.xlsx`; ata de 01/12; [37](37_reuniao_churn_aderencia_2026-12-02.md) §2 | **Fechada.** Opcional, uma linha: há outro estudo de frequência além desta planilha? |

Problemas de qualidade da planilha (para o pedido de correção):

1. **Escavadeira** (556 máquinas, 2.000 h, sem meses): ver pergunta 2.
2. **Sem uso informado:** Tratores de esteira, Motoniveladora 6WD, Cotton picker e Utilitário com 0 máquinas; Colheitadeira, Cotton picker, Utilitário, Trator de esteira, Motoniveladora 6WD e os Caminhões de Construção/Mineração sem horas nem km (70 linhas; §3.1).
3. **Caminhões em km:** sem km rodados o resultado é zero em Construção/Mineração.
4. **Duas divergências herdadas da v8 (48 de 50 blocos reproduzidos).** Causa (T147, verificada nas fórmulas da aba AGRO, não no leitor): **erros da própria planilha**, não da regra. (a) CAMINHÕES com diesel: as células de coletas de TRANSMISSÃO (`AF34`), COMANDOS (`AF38`) e DIESEL (`AF39`) têm **0 digitado** no lugar da fórmula `ROUNDDOWN`. Com as fórmulas: 6+6+6+6+3+3+3 = 33 coletas × 15 = **495**; a planilha soma 21 × 15 = 315. (b) CAMINHÕES CANA com diesel: o total `AJ29` é `=AJ10`, que copia o total do bloco **sem** diesel (450) e deixa de fora o DIESEL (3 coletas × 15 = 45). A fórmula correta seria `=SUM(AJ33:AJ39)*AJ26`, como no bloco de CAMINHÕES (`AF29`). Os dois casos estão travados em `tests/test_calculadora.py::test_causa_das_divergencias_agro_v9`.
   - **Efeito:** só o com-diesel muda. Com as fórmulas corrigidas, o total com diesel vai de 12.656 para **12.881** (+180 + 45). O sem diesel (11.655) não muda. Nenhum número publicado depende disso.
   - Até a Bianca corrigir, o leitor reproduz a fórmula da regra, não a célula digitada.

Aba **MSC:** tabela simples de parque de máquinas (100 a 1.000) × amostras (12 coletas a cada 1.000 h, 500 h/ano, 5% de críticas); inalterada. Não entra em nenhum modelo.

### Mensagem pronta (rascunho de 09/12; o usuário envia, o agente não envia)

> Oi, Bianca e Caio. Obrigado pela planilha da Calculadora v9. Estamos usando ela para medir a frequência de coleta. Tenho duas perguntas e um pedido.
>
> **Bianca, pergunta 1:** o intervalo do motor passou de 250 h para 500 h (Agro, Construção/Mineração e Florestal), e a Florestal de 1.250 h para 1.500 h. Isso vale para todos os clientes ou só para algum perfil (tipo de óleo, equipamento novo)?
>
> **Bianca, pergunta 2:** a Escavadeira (556 máquinas com 2.000 h por ano) é frota real ou um exemplo? Ela responde por 78,5% da queda da v9: sem ela, a queda é de −27,0% (de 2.255 para 1.647 amostras por ano), e não de −19,5%.
>
> **Bianca, pedido:** na aba AGRO, quatro células precisam de correção. AF34, AF38 e AF39 têm zero digitado no lugar da fórmula de arredondar para baixo (com a fórmula, as coletas de transmissão, comandos e diesel dão 33 coletas e 495 horas, e não 315). AJ29 copia o total do bloco sem diesel; a fórmula certa é a soma dos blocos com diesel, como em CAMINHÕES (AF29). Com a correção, o total com diesel vai de 12.656 para 12.881; o sem diesel (11.655) não muda. Também pedimos o preenchimento de meses, horas ou km das famílias com volume (Escavadeira e caminhões).
>
> ~~**Caio, confirmação:** podemos usar a Calculadora como referência de frequência (churn e aderência)? O Potencial continuaria como está (Customer Status e benchmark da T16) até existir a tabela que liga a família da Calculadora ao cadastro do S360 (T154).~~
>
> **Resolvida em 16/12/2026 (usuário, [13](13_revisao_alinhamento_reuniao_2026-10-21.md) D61):** a planilha é a referência (ground truth) de frequência para churn e aderência; o Potencial não muda. Retirar este parágrafo da mensagem antes de enviar; as perguntas à Bianca seguem, mas não bloqueiam.
>
> Opcional, uma linha: existe outro estudo de frequência além desta planilha?

### 4.1 Medição da frequência real no S360 (T153, 09/12/2026): código pronto, falta rodar no Fabric

Notebook `notebooks/50_dev/als_60_frequencia_real.py` (módulo `src/pipeline/frequencia_real.py`, testes sintéticos em `tests/test_frequencia_real.py`, 11 passam). Só leitura: um SELECT em `bronze_s360` (`amostra` × `compartimento` × `equipamento` × `tipo_compartimento_traducao`), janela de 12 meses antes do corte (`12m`) mais os 36 anteriores (`36m_ant`). Pacote: `python scripts/fabric_colar.py --todos` gera `als_kpi_frequencia_real`; o Rafael cola e roda (docs 17/18) e traz `Files/als_oilmodel/saida/frequencia_real/`. Sem tabela e sem cliente nem equipamento individual nos arquivos.

| Pergunta | Arquivo que responde |
|---|---|
| 1 (a prática real é 250 h ou 500 h?) | `horas_oleo_{tipo,familia,tipo_familia}.csv` e `salto_horimetro_*.csv`: `n`, mediana, `q1`, `q3`, `p90`, `perto_250h`, `perto_500h` (perto = ±10%: 225–275 h e 450–550 h) |
| 2 (Escavadeira de 2.000 h/ano e 70 linhas sem uso) | `horas_ano_familia.csv`: Δ horímetro ÷ Δ dias × 365 por equipamento (≥ 2 leituras, ≥ 90 dias, Δ > 0), mediana e quartis por família |
| 3 (556 máquinas) | `equipamentos_ativos_familia.csv` (equipamentos e amostras por equipamento) e `modelos_familia.csv` (10 pares modelo × fabricante mais frequentes por família, entrada da T154); `cobertura_familia.csv` traz o % com `horimetro_equipado` e `horas_oleo` |

Regras de qualidade: negativo é descartado; leitura acima do P99 (das positivas) é ignorada; `horas_oleo` 0 não conta como frequência; salto ≤ 0 (regressão, zeragem, coleta repetida) não vale como intervalo e o P99 dos saltos corta o resto; `amostra.id` duplicado entra uma vez. O limite P99 usado vai em `resumo.json`. A família sai como `familia_equipamento_id` (não há tabela com o nome, 13 §4); o tipo de compartimento sai em português de `tipo_compartimento_traducao`. **Resultado (números) entra aqui quando o Rafael trouxer a saída.**

**1ª rodada (15/12/2026, só o que o HTML imprime):** 3.643.390 amostras e 373.461 equipamentos na janela; 167.036 equipamentos ativos em 12 meses (418 famílias; o `als_60_aderencia_hierarquica` achou 167.017, e a T16 166.600). Engrenagens, hidráulico, transmissão, radiador e gasóleo têm salto mediano do horímetro de 514 a 556 h (20 a 24% perto de 500 h): a prática é 500 h. O motor tem salto mediano de 422 h, 13,1% perto de 250 h e 11,8% perto de 500 h: não separa v8 de v9; falta o recorte por família (`salto_horimetro_tipo_familia.csv`). **Problemas achados:** (a) `horas_ano_familia` só cobre 26.589 equipamentos e traz Q3 e P90 acima de 8.760 h por ano (família 4552: Q3 43.869; P90 99.631), então o horímetro tem unidade misturada ou zeragem; (b) `horas_oleo` do tipo ESPECIAL tem mediana de 148.963 h (não são horas). **Correção (16/12/2026):** teto de 8.760 h por ano em `horas_por_ano_equipamento` (contagem dos cortados em `resumo.json`: `equipamentos_horas_ano_acima_teto`) e `ESPECIAL` fora das horas de óleo (`descartadas_por_tipo`); 12 testes passam. Falta rodar de novo no Fabric e trazer os arquivos (`modelos_familia.csv` destrava a T154).

## 5. Próximos passos

| Tarefa | O que faz | Ambiente |
|---|---|---|
| T155 (feita 08/12) | Corrigiu o §1 (só o motor e poucos compartimentos mudaram), gerou `specs/calculadora_diff_v8_v9.csv` e travou o efeito sem a Escavadeira (−27,0%) | offline |
| T156 | Índice de sazonalidade por segmento no consumo real, cruzado com os meses de uso da Calculadora; regra para meses vazios (insumo da T141) | offline |
| T150 | Mensagem curta à Bianca e ao Caio: motor 250 → 500 h, Escavadeira, pedido de correção de 4 células, confirmação da recomendação sobre o Potencial (rascunho pronto em 09/12, acima; o agente não envia) | humano |
| T153 | Notebook `als_60`, somente leitura: horas reais entre coletas e horas por ano por tipo de compartimento e família no S360 | fabric (o Rafael cola e roda) |
| T154 | De-para família da Calculadora × `familia_equipamento_id` por `modelo` e nome do compartimento, com lista de validação para a Bianca | offline, depois da T153 |
| T149 | Mede o efeito no Potencial (agora também sem a Escavadeira e contra o real por equipamento) | offline, em andamento |

Ordem: T155 e T156 em paralelo, depois a T150; T153 → T154 → T141, T143 e T152.
