# 19 · Leitura dos resultados do Fabric e plano de melhoria

Este doc explica o que a primeira execução completa no Fabric (11/11/2026, T40) mostrou, o que melhorar e como o relatório do notebook conta essa história. Os números brutos e a conferência contra o local estão em [09](09_conexao_e_consumo_fabric.md) §0; o fechamento da Fase 5b está em [13](13_revisao_alinhamento_reuniao_2026-10-21.md) §6.

> **17/11/2026:** a Rodada 2 (modelo escolhido por backtest) está em [23](23_resultados_rodada_2.md); os ajustes seguintes viraram o Bloco J (T63–T68).

## 1. O que a execução mostrou

O que entrou no notebook: `als_kpi_completo` sobre o `LakehouseOel`, corte em 01/11/2026, histórico de nov/23 a out/26, com 2,80 milhões de amostras de 3.005 clientes, 314.578 equipamentos e 33 segmentos.

| Tema | Número (Fabric, 11/11) | Leitura |
|---|---|---|
| Previsão nov/26–jan/27 (p50) | 197,9 mil amostras (72,5 + 62,4 + 62,9 mil), faixa p10–p90 de 132,7 a 259,8 mil | É **exatamente o mesmo período do ano anterior**: o modelo da versão dev (ingênuo sazonal) repete o mesmo mês de 12 meses antes. Serve de régua, não de previsão final |
| Realizado recente | mai–set/26 entre 81,0 e 86,9 mil/mês; **out/26 = 75,2 mil** | Out/26 ficou 10,7% abaixo da média de mai–set (84,2 mil). Uma parte é lançamento tardio: set/26 subiu 2,2% entre a base local e a do Fabric. A outra parte é queda real, porque os 280 alertas são todos de out/26 |
| Tendência anual | Local (corte em 01/10): últimos 12 meses = 907,0 mil, **−6,2%** contra os 12 anteriores | O ingênuo sazonal não vê essa queda, então **a previsão tende a estar otimista** em uns 5% |
| `sem_segmento` | 73,1 mil dos 399,5 mil previstos em 6 meses (**18%**) e 86 dos 280 alertas | É o maior "segmento". Distorce a leitura por segmento e o benchmark de potencial |
| Alertas | 280 clientes com queda acima de 20% em out/26 contra out/25. Entre as 10 maiores bases (de 796 a 2.645 amostras/mês), as quedas vão de 23% a 92% | O caso de −92% (1.315 → 106) parece mais envio atrasado ou troca de cadastro do que perda. O alerta precisa de filtro para mês atual ≈ 0. Nomes de clientes ficam só no relatório do notebook (repositório público) |
| Potencial / % Achieved | **Vazio na execução de 11/11** (0 de 3.005 clientes) | A versão dev não recebia o potencial da T16. Corrigido em 11/11 (§3); falta rodar de novo no Fabric |
| Tamanho | `forecast_consumo` com 10,7 milhões de linhas, 99% delas no nível equipamento | 314.578 equipamentos têm coleta nos 36 meses, mas só cerca de 166.600 coletaram nos últimos 12 (base local). Metade das linhas é de equipamento parado |

**Potencial esperado depois da correção.** Estimativa sobre a base local com corte em 01/10, que reproduz a T29:
- Frota ativa: 1,08 milhão de amostras por ano (faixa p10–p90 de 0,84 a 1,32 milhão).
- **% Achieved total: 84%.** Por cliente, a mediana é 58%; 26% dos clientes estão abaixo de 50% e 27% acima de 100%.
- Não capturado: 358 mil amostras por ano, somando os clientes abaixo do benchmark.
- Onde está o não capturado: **Sugar cane 42%, Mobile 25%, Construction 10%**.
- Em `sem_segmento` (117%) e Lubricants (178%), o realizado passa o potencial. A frota cadastrada desses clientes é pequena para o volume que mandam.

## 2. Como melhorar (prioridade)

| # | Melhoria | Por quê (evidência) | Como | Onde |
|---|---|---|---|---|
| 1 | **Trocar o ingênuo sazonal pelo modelo do backtest** | Previsão = ano anterior; tendência de −6,2% ignorada; faixa de ±32% em média | Rodar a T15 em dado real (WAPE, viés e cobertura por nível) e levar à dev o candidato que passar o G3 (LightGBM global com quantis ou Theta, [16](16_decisao_modelos.md) §2) | `src/pipeline/dev.py` `forecast_consumo` |
| 2 | **Rodar de novo com o potencial** | Potencial e % Achieved vazios em 11/11 | Colar o pacote novo (14 células, §3) e executar. Conferir o total contra a estimativa local (~1,08 milhão por ano, 84%) | [18](18_passo_a_passo_rafael.md) passos 5 e 6b |
| 3 | **Tratar o último mês fechado** | Out/26 −10,7% contra a média; set/26 +2,2% entre bases | Medir a defasagem de lançamento (data de coleta × data de entrada no laboratório) e marcar o último mês como parcial ou cortar um mês a mais | `dev.janela`, relatório |
| 4 | **Reduzir o nível equipamento** | 10,6 milhões de linhas; metade de equipamento sem coleta em 12 meses | Prever só equipamento ativo (coleta nos últimos 12 meses) e guardar 13 meses de histórico nesse nível. Estimativa: de 10,7 para cerca de 4 milhões de linhas (cerca de 166 mil equipamentos × 25 meses), o que deixa o Import do semântico (T35) e o dashboard mais leves | `series_mensais`, `forecast_consumo` |
| 5 | **Diminuir o `sem_segmento`** | 18% da previsão e 31% dos alertas | Lista dos maiores clientes sem segmento para o cadastro no Zoho. Alternativa: herdar o segmento do Protheus ou do S360 | `series_mensais`, pauta com o negócio |
| 6 | **Família de equipamento no potencial** | Hoje "parecido" = segmento × porte, sem o tipo de equipamento | Ler o tipo do equipamento no S360 (`v_als_src_equipamento`) e passar `familia` para `taxas_cliente`. Validar o critério com o Bahia (R1) | `dev.potencial`, `FONTES` |
| 7 | **Filtrar o ruído dos alertas** | 30 dos 203 alertas locais têm mês atual de 0 ou 1 amostra (provável atraso ou cadastro) | Separar em "queda" e "sem envio no mês"; exigir base mínima (ex.: ≥ 50 amostras no mesmo mês do ano anterior) | `dev.alertas` |
| 8 | **Tempo e CU** | O export não traz o tempo por célula | Anotar o tempo de cada etapa e pedir o CU ao Caio (Capacity Metrics) | T33 |

## 3. O que mudou no código (11/11)

- **Potencial na versão dev:** `src/pipeline/dev.py` → `potencial(serie, corte)`.
  - Usa o benchmark da T16 (`src/models/potencial.py`) sobre a frota ativa (equipamentos com coleta nos 12 meses antes do corte), com família única `todas`.
  - Saída por nível:
    - cliente: frota × taxa de benchmark, com p10/p90 por bootstrap (200 reamostras);
    - equipamento: a taxa de benchmark do seu cliente;
    - segmento: soma dos clientes.
  - O potencial vai para `forecast_consumo` (anual ÷ 12 em todas as linhas da entidade) e para `pct_achieved` (`potencial_12m`, `porte`).
  - Na base local, o total reproduz a T29 exatamente: 1.080.580 por ano e mediana de 0,578. Leva cerca de 21 s.
  - Teste: `tests/test_dev.py::test_potencial_por_nivel_soma_e_vai_para_as_saidas`.
- **Relatório com storytelling:** o código saiu de um arquivo só e foi para três (o arquivo único passava do limite de 25 KB por célula do pacote de colagem):
  - `src/serving/relatorio.py`: cálculo e Markdown;
  - `src/serving/relatorio_texto.py`: narrativa e formatação pt-BR;
  - `src/serving/relatorio_html.py`: cartões, gráfico SVG e tabelas.
- **Pacote de colagem:** `python scripts/fabric_colar.py` gera agora **14 células** (eram 12), porque há mais código de `src/` embutido. A ordem das etapas não mudou: 10–12 = Etapa 1, 13 = Etapa 2, 14 = Etapa 3 (relatório). As células de 2 a 9 mudaram todas: é preciso colar o pacote inteiro de novo.

## 4. Como o relatório conta a história (Etapa 3)

Quem abre o notebook quer saber três coisas: **quanto vem pela frente, quanto estamos deixando na mesa e quem está caindo**. O relatório segue essa ordem e só depois mostra o "como".

| Seção | Pergunta que responde | Regra de escrita |
|---|---|---|
| Como ler (T57) | Como ler cada número | 5 linhas no topo (Markdown em citação, HTML em caixa): previsão e faixa, potencial e % Achieved, alerta, sem segmento (contra a meta de 5%) e tabela por cliente (ação sugerida, laboratório pelo código); cada número com uma comparação, sem nome de função. Guia completo no [21](21_guia_didatico_para_o_time.md) |
| Cartões | Os 4 números do mês | Previsão de 3 meses, realizado de 12 meses, % Achieved e alertas, cada um com a comparação ao lado |
| 1. Em resumo | O que mudou e o que fazer | Uma frase por tema. Número em "mil" ou "mi" e sempre comparado a algo (ano anterior, média recente, potencial). Quando o modelo é o ingênuo sazonal, o texto **diz** que a previsão repete o ano anterior e se ela tende a estar otimista ou conservadora |
| 2. Como chegamos aqui | De onde vem o número | Dados, regra de cliente, modelo, potencial e alerta em linguagem de negócio, sem nome de função |
| 3. Total mensal | O que esperar mês a mês | Gráfico de 24 meses de realizado + previsão com faixa, e tabela com o mesmo mês do ano anterior. A coluna "variação" some quando é sempre 0% (modelo ingênuo) |
| 4. Segmentos | Onde está o volume e o espaço | Realizado 12m, potencial, % Achieved, não capturado e previsão 6m por segmento |
| 5. Clientes | Quem tem mais espaço | Faixas de % Achieved (abaixo de 50%, 50–80%, 80–100%, acima de 100%) com o não capturado de cada faixa, e top 10 clientes |
| 6. Alertas | Quem está caindo | Por segmento e top 10 por tamanho da base, com a perda em amostras |
| 7. Cuidados de leitura | O que pode enganar | Gerados a partir dos dados: peso do `sem_segmento`, tendência ignorada, largura da faixa, último mês abaixo da média, alertas com mês ≈ 0, o que está fora da versão |
| 8. Apêndice técnico | Está íntegro? | G4, linhas por tabela, níveis (recolhido no HTML) |

**Linguagem (T136, 02/12/2026).** A tabela acima usa os nomes antigos das seções; nos HTML eles agora vêm do glossário único (`src/serving/glossario.py`, detalhe no [26](26_entrega_final_relatorios.md) §3): "% Achieved" virou "% do potencial atingido", "backtest" virou "teste no passado", "benchmark" virou "referência", "top 10" virou "10 maiores", "sem_segmento" virou "Sem segmento" e o cenário central virou "cenário provável". Regra de escrita que vale para todas as seções: número primeiro, depois o que significa e o que fazer; sem estrangeirismo nos 4 relatórios; nos executivos, sem siglas (p10/p50/p90, WAPE, G4/G5, D3, H1) nem identificador de código; no técnico, sigla explicada na primeira vez e detalhe no apêndice. A frase repetida dos "dois churns" no técnico de vendas saiu (fica só na seção de classes). `conferir_saida.py --html` reprova quem fugir da regra (checagens `estrangeirismo` e `jargao`).

**Para apresentar (3 mensagens):**
1. "Pelo histórico, os próximos 3 meses ficam perto de 198 mil amostras. A régua atual repete o ano anterior e o ano caiu cerca de 6%, então o número real tende a ser menor."
2. "A frota ativa comportaria cerca de 1,08 milhão de amostras por ano. Fazemos 84% disso, e o espaço está concentrado em Sugar cane e Mobile."
3. "280 clientes caíram mais de 20% em outubro. A perda é espalhada (na base local, os 10 maiores explicam só 26% dela), e alguns casos parecem atraso de envio, não perda: a ação é comercial, cliente a cliente."
