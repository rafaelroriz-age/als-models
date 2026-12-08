# 38 · Calculadora de amostras v9 (Bianca, maio/2026)

Recebida em 05/12/2026 (`Calculadora de amostras v9 - horimetros preventiva - maio.2026 (1).xlsx`), na raiz do checkout. A planilha e a conversão em texto ficam **fora do git** (`.gitignore`; o repositório é público). Lida com `src/features/calculadora.py` (`ler_calculadora`) e comparada célula a célula com a v8 (out/2022, [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2). Tarefas: T147–T150 no [BACKLOG](../BACKLOG.md), Bloco O.

## 0. Como a planilha entra no código (T147, 08/12/2026)

- **Arquivo:** `achar_calculadora()` em `src/features/calculadora.py` escolhe a **versão mais nova** `Calculadora de amostras v*.xlsx` da pasta (`ALS_PASTA_PLANILHAS`; padrão: raiz do repositório). A comparação é pelo **número** da versão (v10 > v9). `ALS_CALCULADORA` (caminho completo) tem prioridade. Duas planilhas da mesma versão na pasta dão erro.
- **Coluna `versao`:** `ler_calculadora()` põe `v8`/`v9` como primeira coluna de blocos e compartimentos. `specs/calculadora_familias.csv` (50 + 50 blocos) e `specs/calculadora_compartimentos.csv` trazem as duas versões. Regerar: `python notebooks/00_validacao/02_engenharia_reversa_planilhas.py --so-calculadora`.
- **Resultado dos testes (08/12/2026, Python da base Anaconda):** `python -m pytest`: **793 passed, 4 skipped, 8 failed** em 16 min. Os 8 que falham (`test_layout_als::test_pagina_padrao_als`, 2 em `test_serving`, 5 em `test_t135_backtest_segmentos`) **já falham no commit base** (`9658c7fc`), sem nenhuma mudança da T147; são de relatório/Gold e ficam para o dono de cada um. Todos os testes da Calculadora passam, com as planilhas reais lidas. A planilha v9 fica fora do git (`*.xlsx` no `.gitignore`); em worktree, `ALS_PASTA_PLANILHAS` aponta para o checkout principal.
- **Reprodução:** v9 reproduz 48 de 50 blocos (as mesmas 2 divergências da v8, causa no §4 item 4).

## 1. O que mudou da v8 para a v9

Mesma estrutura: 4 abas (Construção/Mineração, Agro, Florestal e MSC), 50 blocos de família, mesma regra por compartimento: coletas/ano = ⌊horas de uso no ano ÷ intervalo de coleta⌋ × máquinas. **Mudaram só os intervalos e dois parâmetros da Florestal** (194 células de valor diferentes, quase todas efeito dos intervalos):

| O que | v8 | v9 |
|---|---|---|
| Intervalo de coleta, Construção/Mineração e Agro (motor, hidráulico, transmissão, eixos, reduções etc.) | 250 h | **500 h** |
| Intervalo de coleta, Florestal (motor Skidder e Feller) | 250 h | **500 h** |
| Intervalo de coleta, Florestal (diferenciais, boogies, radiador, divisora do Forwarder e Harvester Ponsse) | 1.250 h | **1.500 h** |
| Meses trabalhados/ano, Florestal (primeiro Forwarder Ponsse) | 12 | **9** |
| Ticket médio (dealer) e conversão em serviço | R$ 1.950 e 5% | iguais |
| Regra "3 amostras por compartimento/ano" | 3 | igual (os totais não mudam) |

Efeito nos totais (amostras/ano **sem** contar o diesel da máquina, e faturamento do dealer = amostras × 5% × R$ 1.950):

| Aba | v8 | v9 | Variação |
|---|---:|---:|---:|
| Construção/Mineração | 12.279 | 10.048 | −18,2% |
| Agro | 2.117 | 1.520 | −28,2% |
| Florestal | 91 | 87 | −4,4% |
| **Total** | **14.487** | **11.655** | **−19,5%** (R$ 1,41 mi → R$ 1,14 mi) |

Com o diesel: 12.656 (v9). Pela regra de 3 por compartimento: 10.095 + 1.062 + 168 = 11.325, igual à v8 (não depende do intervalo).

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
- As famílias que o Caio citou na reunião (colhedora de cana, caminhão, trator, colhedora de algodão) são as da aba **AGRO** (colhedora de cana, caminhões e caminhões cana, trator de pneu, cotton picker). Por isso a T140 foi dada como recebida; a confirmação com a Bianca é a pergunta 8.
- A planilha não tem cliente nem equipamento real: são exemplos por família. Falta o de-para com `equipamento.familia_equipamento_id` do S360 (pendência R2 do [14](14_fase0_engenharia_reversa_e_base_de_codigo.md)); entra na T148.

### 3.1 Tabela de apoio `specs/frequencia_coleta_familias.csv` (T148, 08/12/2026)

Gerada por `frequencia_coleta()` (`src/features/calculadora.py`) a partir dos specs da v9: **345 linhas** = 1 por compartimento de cada um dos 50 blocos (22 famílias × detalhe × variante sem/com diesel). Colunas: setor, aba, família, detalhe, variante, compartimento, intervalo e `unidade` (h; km nos caminhões de Construção/Mineração, 15.000 a 60.000 km), `uso_ano`, `horas_ano`, `km_ano`, `meses_ano`, `sazonal` (0 < meses < 12), `coletas_ano` (por máquina, ⌊uso ÷ intervalo⌋), `n_compartimentos` (denominador da aderência, 37 R2), `sem_uso_informado`, `familia_equipamento_id` e `de_para`. Sem dado de cliente. Os compartimentos entram nos blocos pela ordem (o spec não traz o detalhe e há família repetida na aba: Trator de pneu, Forwarder, Harvester), com `n_compartimentos` como tamanho da fatia; se a soma não fecha, a função para.

- **Sazonais (meses de uso < 12):** Agro: Trator de pneu 3 a 7, Colheitadeira 6, Colhedora de cana 9, Cotton picker 9, Pulverizador 9, Moto-bomba 7; Florestal: Forwarder 3 a 9, Harvester 9, Skidder 6, Feller 7; Construção/Mineração: só Caminhões e Plataformas (9). Contínuas (12): Retroescavadeira, Pá carregadeira, Motoniveladora, Caminhões cana, Manipulador.
- **Intervalo por compartimento:** 500 ou 1.000 h em quase tudo; Florestal tem 300 a 1.500 h (Ponsse 350 a 1.500). Compartimentos por família: de 1 (Moto-bomba) a 11 (Harvester Ponsse).
- **De-para com `familia_equipamento_id`: não casou nenhuma das 22 famílias.** Em `data/` o S360 só tem `equipamento_id` e `cliente_id` (`base/bruto/equipamentos.parquet`) e a base mensal por equipamento; nenhuma tabela traz o código ou o nome da família (confirma a pendência R2 do [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2). Por isso `familia_equipamento_id` fica vazio e `de_para = sem_de_para` nas 345 linhas. Para casar: pedir ao Caio a tabela de família do S360 (código → nome) ou o mapa feito à mão pela Bianca; o resto é juntar pela coluna `familia`.
- **Sem uso informado (70 linhas, `sem_uso_informado`):** Colheitadeira, Cotton picker, Utilitário, Trator de esteira, Motoniveladora 6WD e os Caminhões de Construção/Mineração não têm horas nem km na planilha; `coletas_ano` fica 0 e **não** deve ser lido como "não coleta". Escavadeira e Trator de esteira também têm 0 ou vazio nos meses de uso; ali `sazonal` é falso por falta de dado. Entra na lista de perguntas do §4. Cinco compartimentos (Caminhões e Plataformas de Construção/Mineração) vêm sem intervalo (vazio ou 0): `coletas_ano` 0 ou vazio.

## 4. Problemas de qualidade e perguntas para a Bianca e o Caio (T150)

1. **Intervalos de 250 h para 500 h** (e 1.250 h para 1.500 h na Florestal): nova regra de preventiva ou ajuste de cadastro? Vale para todas as famílias? (Efeito: Colheitadeira de 300 h/ano vai a zero.)
2. **Escavadeira com 556 máquinas e 2.000 h** é frota real ou exemplo? Responde por **99,6%** do total de Construção/Mineração (10.008 de 10.048 amostras/ano). As demais famílias do setor têm 0 ou 1 máquina.
3. **Células vazias e `#DIV/0!`:** Escavadeira sem meses trabalhados; Tratores de esteira, Motoniveladora com 6WD, Cotton Picker e Utilitário com 0 máquinas; várias médias por mês dão erro.
4. **Caminhões em km:** sem km rodados o resultado é zero em Construção/Mineração. No Agro, "CAMINHÕES" e "CAMINHÕES CANA" com diesel dão **315 e 450 na planilha contra 495 pela regra** (a mesma divergência da v8: 48 de 50 blocos reproduzidos).
   - **Causa (T147, verificada nas fórmulas da aba AGRO, não no leitor):** são **erros da própria planilha**, não da regra. (a) CAMINHÕES com diesel: as células de coletas de TRANSMISSÃO (`AF34`), COMANDOS (`AF38`) e DIESEL (`AF39`) têm **0 digitado** no lugar da fórmula `ROUNDDOWN` (as demais linhas têm a fórmula). Com as fórmulas: 6+6+6+6+3+3+3 = 33 coletas × 15 = **495**; a planilha soma 21 × 15 = 315. (b) CAMINHÕES CANA com diesel: o total `AJ29` é `=AJ10`, que copia o total do bloco **sem** diesel (450), e deixa de fora o DIESEL (3 coletas × 15 = 45). A fórmula correta seria `=SUM(AJ33:AJ39)*AJ26`, como no bloco de CAMINHÕES (`AF29`). Os dois casos estão travados em `tests/test_calculadora.py::test_causa_das_divergencias_agro_v9`.
   - **Efeito:** só o com-diesel muda. Com as fórmulas corrigidas, o total com diesel vai de 12.656 para **12.881** (+180 + 45). O sem diesel (11.655) não muda. Nenhum número publicado depende disso.
   - **Pendência (T150, pergunta 4):** pedir à Bianca que confirme se corrige a planilha; até lá o leitor reproduz a fórmula da regra, não a célula digitada.
5. **Florestal:** o primeiro Forwarder passou de 12 para 9 meses; os demais blocos mantêm 3 a 9. Confirmar.
6. **Ticket R$ 1.950 e conversão 5%** (dealer) ainda valem?
7. **A Calculadora passa a ser a fonte do Potencial** ou só referência de frequência para o churn?
8. **Esta é a planilha de frequência de coleta que o Caio ia pedir à Bianca** (T140), ou ainda existe outra?

Aba **MSC:** tabela simples de parque de máquinas (100 a 1.000) × amostras (12 coletas a cada 1.000 h, 500 h/ano, 5% de críticas); inalterada. Não entra em nenhum modelo.

## 5. Próximos passos

T147 (ler e regenerar os specs, com `versao`), T148 (tabela de frequência por família), T149 (medir o efeito no Potencial, sem mudar relatório), T150 (perguntas ao Caio e à Bianca; rascunho, não enviar).
