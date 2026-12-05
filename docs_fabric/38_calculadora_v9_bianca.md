# 38 · Calculadora de amostras v9 (Bianca, maio/2026)

Recebida em 05/12/2026 (`Calculadora de amostras v9 - horimetros preventiva - maio.2026 (1).xlsx`), na raiz do checkout. A planilha e a conversão em texto ficam **fora do git** (`.gitignore`; o repositório é público). Lida com `src/features/calculadora.py` (`ler_calculadora`) e comparada célula a célula com a v8 (out/2022, [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §2). Tarefas: T147–T150 no [BACKLOG](../BACKLOG.md), Bloco O.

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

## 3. Frequência e sazonalidade que a v9 traz (insumo da T141/T148)

- **Intervalos de coleta por compartimento (h):** Construção/Mineração 500 e 1.000 (caminhões em km: 15.000, 30.000 e 60.000); Agro 500 e 1.000; Florestal 300 a 1.500 (varia por marca e família).
- **Meses trabalhados por ano** (a sazonalidade que o 37 R3 pede): Agro vai de 3 (trator de pneu "5000") a 12 (caminhão cana, manipulador); colhedora de cana 9; Florestal 3 a 9; Construção/Mineração 12, e 9 em plataformas e caminhões. Bate com a ata de 02/12: soja/cana têm janela curta; mineração é contínua.
- As famílias que o Caio citou na reunião (colhedora de cana, caminhão, trator, colhedora de algodão) são as da aba **AGRO** (colhedora de cana, caminhões e caminhões cana, trator de pneu, cotton picker). Por isso a T140 foi dada como recebida; a confirmação com a Bianca é a pergunta 8.
- A planilha não tem cliente nem equipamento real: são exemplos por família. Falta o de-para com `equipamento.familia_equipamento_id` do S360 (pendência R2 do [14](14_fase0_engenharia_reversa_e_base_de_codigo.md)); entra na T148.

## 4. Problemas de qualidade e perguntas para a Bianca e o Caio (T150)

1. **Intervalos de 250 h para 500 h** (e 1.250 h para 1.500 h na Florestal): nova regra de preventiva ou ajuste de cadastro? Vale para todas as famílias? (Efeito: Colheitadeira de 300 h/ano vai a zero.)
2. **Escavadeira com 556 máquinas e 2.000 h** é frota real ou exemplo? Responde por **99,6%** do total de Construção/Mineração (10.008 de 10.048 amostras/ano). As demais famílias do setor têm 0 ou 1 máquina.
3. **Células vazias e `#DIV/0!`:** Escavadeira sem meses trabalhados; Tratores de esteira, Motoniveladora com 6WD, Cotton Picker e Utilitário com 0 máquinas; várias médias por mês dão erro.
4. **Caminhões em km:** sem km rodados o resultado é zero em Construção/Mineração. No Agro, "CAMINHÕES" e "CAMINHÕES CANA" com diesel dão **315 e 450 na planilha contra 495 pela regra** (a mesma divergência da v8: 48 de 50 blocos reproduzidos).
5. **Florestal:** o primeiro Forwarder passou de 12 para 9 meses; os demais blocos mantêm 3 a 9. Confirmar.
6. **Ticket R$ 1.950 e conversão 5%** (dealer) ainda valem?
7. **A Calculadora passa a ser a fonte do Potencial** ou só referência de frequência para o churn?
8. **Esta é a planilha de frequência de coleta que o Caio ia pedir à Bianca** (T140), ou ainda existe outra?

Aba **MSC:** tabela simples de parque de máquinas (100 a 1.000) × amostras (12 coletas a cada 1.000 h, 500 h/ano, 5% de críticas); inalterada. Não entra em nenhum modelo.

## 5. Próximos passos

T147 (ler e regenerar os specs, com `versao`), T148 (tabela de frequência por família), T149 (medir o efeito no Potencial, sem mudar relatório), T150 (perguntas ao Caio e à Bianca; rascunho, não enviar).
