# Preparação para a reunião de entrega (02/12/2026)

> Rascunho. Os números da rodada nova entram quando o backtest → mensal → diário rodarem no Fabric e a pasta de saída for conferida com `scripts/conferir_saida.py`. Até lá, os valores são os da rodada de 01/12 19:49 (`data/resultados/resultados_0112_1949`).

## 1. O que muda na entrega

| Tema | Como estava em 01/12 | O que a rodada nova faz |
|---|---|---|
| Novembro incompleto no modelo | entrava com ~102 mil, acima do teto de 81,6 mil | o teto também vale para a entrada dos modelos (T126) |
| Sazonalidade | previsão plana; dez–fev ficaria abaixo do p10 | modelos sazonais no teste (T127) |
| Números iguais no técnico e no executivo | comparações e janelas diferentes | uma janela de 12 meses maduros e a mesma comparação (T128) |
| Vendas em 12 meses | −6,9% vinha do escopo, não da tendência | card comparável e filtros sem salto (T129) |
| Ações sugeridas | 2.580 "com ação"; ~1.250 com ação de fato | contagem e classes coerentes com a queda (T130, feita) |
| Versão das tabelas | backtest de 01/11 dentro da rodada de 01/12 | manifesto da rodada e conferência de cortes (T131, feita) |
| Nomes de clientes fora do Brasil | aparecem só pelo código `s360:` | nome do S360 quando não há Zoho (T137, em andamento) |
| Linguagem dos relatórios | termos em inglês e siglas nos executivos | português claro, sem estrangeirismo (T136) |

## 2. Decisões para a reunião

Os pontos abertos estão na [pauta 15](15_pauta_decisoes_time.md), em especial a §9:

1. Os clientes do Chile, México, Tchéquia e Turquia têm cadastro em outro sistema? Se sim, qual tabela e qual código liga ao S360? (Caio)
2. Podemos mostrar o nome do S360 quando não houver Zoho? A T137 já assume que sim, sem mudar chave nem números. (Caio)
3. Meta de erro por KPI e horizonte (pauta §1). Sem meta, não há critério para escolher o modelo.
4. Destino da publicação: produção ou desenvolvimento (pauta §7).

## 3. O que pedimos antes da entrega

Lista completa na T134 (tarefa humana):
- `medidas_vendas` e `medidas_diario`: já recebidos.
- Log do mensal com a curva de lançamento e o fator por mês (sai com o print da T126).
- Relatórios do corte de 01/11 e diários, para comparar previsto × realizado de out/nov.
- Referência externa de vendas: faturamento do Protheus ou número do financeiro, para validar os R$ 83,33 mi em 12 meses.
- Planilha do Forecast 27, exportação das oportunidades do Zoho e um total mensal de amostras do S360, para validar os 2,78 mi.

## 4. Números da rodada de 01/12 (revisar com a rodada nova)

- Previsão de consumo em 3 meses: 234,9 mil (p10 185,0 mil); ano anterior × tendência dá ~175 mil. Sazonalidade é o achado 2.
- Realizado em 12 meses (consumo): 903,9 mil (nov/25–out/26), −5,9%. O executivo mostrava 889,5 mil com novembro incompleto.
- % do potencial atingido: 82% na rodada de 01/12; 83,6% com os 12 meses fechados.
- Cobertura da faixa p10–p90 no teste: 53–55% no cliente (alvo 80%), 79,6% no segmento, 77,8% no total. A calibração do cliente aperta demais (T132).
- Vendas: R$ 83,33 mi em 12 meses; R$ 77,57 mi de previsão em 12 meses (medida de vendas, 01/12).
- Clientes só com código (`s360:`): 1.036 (999 de fora do Brasil). Tchéquia 731 (18,0 mil amostras/12m), Chile 184 de 432 (13,6 mil), México 105 (7,6 mil).

## 5. Ordem para a rodada nova (Rafael, no Fabric)

1. Quando T127–T137 estiverem `done`: `python scripts/fabric_colar.py --producao` regera o pacote.
2. Colar os 3 notebooks (passo 3.2 do [31](31_notebooks_sem_semantico_e_pipelines.md)).
3. Rodar **`als_kpi_backtest` → `als_kpi_mensal` → `als_kpi_diario`**, com o mesmo corte.
4. Baixar `saida/`, os HTML e o `manifesto.json` para `data/resultados/<pasta nova>`.
5. Conferir: `python scripts/conferir_saida.py --fabric <pasta>` e `--html <pasta>`.

## 6. Riscos da entrega

- A calibração do cliente ainda não foi corrigida se a T132 não rodar até o fim.
- Sem o backtest novo no Fabric, a rodada mistura versões (sai reprovada pela T131, o que é o esperado).
- A recolagem é manual: nenhum agente publica no Fabric.

Índice: [LEIA-ME](LEIA-ME.md).
