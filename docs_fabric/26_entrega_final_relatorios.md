# 26 · Entrega final: 4 relatórios de 2 semânticos, atualização diária (24/11/2026)

> **Plano vigente desde 24/11/2026** ([13](13_revisao_alinhamento_reuniao_2026-10-21.md) D35). Este plano substitui a definição de entrega do [25](25_plano_integracao_agente.md), que tinha o Data Agent (D26) e um HTML único (D34). O 25 continua como referência técnica da Gold `als_fc_*`, dos modelos M1–M6 e da rotina diária. As restrições de operação por colagem continuam valendo: D15–D19, sem API e só `als_fc_*`.
>
> **Prazo: quinta-feira, 03/12/2026.** São 7 dias úteis, de 25/11 a 03/12.

## 1. O que será entregue

| # | Entregável | Fonte | Leitor |
|---|---|---|---|
| S1 | Semântico **`als_consumo`** (KPI 1: Real e Potencial) | Gold `als_fc_*` de consumo | relatórios R1 e R2 e Power BI do time |
| S2 | Semântico **`als_vendas`** (KPI 2: faturamento derivado do consumo) | Gold `als_fc_*` de vendas | relatórios R3 e R4 |
| R1 | **Consumo · executivo** | S1 | gestão, comercial e laboratório |
| R2 | **Consumo · técnico** | S1 | Rafael, Caio e time de dados |
| R3 | **Vendas · executivo** | S2 | gestão e comercial |
| R4 | **Vendas · técnico** | S2 | Rafael, Caio e time de dados |

Formato dos relatórios:
- São **HTML**: uma página por relatório, sem script nem recurso externo, legível no celular. O padrão é o da T82.
- São gerados **a partir dos semânticos** por um notebook e publicados no **SharePoint**.
- Não há relatório Power BI. O semântico fica disponível para quem quiser montar um.

**Atualização diária.** Todo dia, depois da carga da Silver:
1. o notebook diário recalcula o realizado do mês dos dois KPIs;
2. os semânticos DirectLake passam a refletir a Gold;
3. os 4 HTML são regravados e copiados para o SharePoint.

A **previsão** continua **mensal** e é regravada no fechamento do mês pelo `als_kpi_completo` e pelo `als_kpi_vendas`. Retreinar o modelo todo dia não faz sentido com dado mensal ([25](25_plano_integracao_agente.md) §5).

**Fora desta entrega (D35):**
- Fabric Data Agent: pacote T74, G6 da T75, cenários T78 e função T79. O código fica no repositório, congelado.
- Frascos (M6: T77 e T80).
- LightGBM corrigido (T64).
- Previsão por laboratório (T54).

## 2. Os dois semânticos

O gerador atual, `src/serving/semantico/gerar.py`, produz um semântico só com todas as fatos. A T84 divide esse semântico em dois, usando o mesmo contrato e as mesmas regras de medida ([README do semântico](../src/serving/semantico/README.md)).

| Semântico | Fatos (Gold `als_fc_*`) | Dimensões | Pastas de medidas |
|---|---|---|---|
| `als_consumo` | `forecast_consumo`, `pct_achieved`, `alertas`, `resumo_cliente`, `backtest_metricas`, `acompanhamento_diario` | `dim_entidade`, `dim_cliente`, `dim_segmento`, `dim_periodo` | Consumo Real, Intervalo p10–p90, Potencial, % Achieved, Alertas, Backtest, Mês corrente |
| `als_vendas` | `forecast_vendas`, `vendas_mensal`, `vendas_parametros`, `vendas_diario` (T85, T90) | `dim_cliente`, `dim_segmento`, `dim_periodo` | Faturamento p10/p50/p90, Realizado, R$ por amostra, Defasagem, Mês corrente |

Como os semânticos são montados:
- **Modo DirectLake** sobre o schema Gold (D31). O Rafael gera o TMDL e o Caio cria os dois itens (D32).
- **Sem o nome do schema, há uma contingência:** modo Import sobre os parquets de `Files/als_oilmodel/saida/`. O gerador já tem esse modo.
- **Dimensões:** as tabelas `als_fc_dim_*` são as mesmas para os dois semânticos e são gravadas uma vez só.

## 3. Os quatro relatórios

| Relatório | Conteúdo | Base de código |
|---|---|---|
| **R1 · Consumo executivo** | Caixa "Como ler"; previsão de 3 e 12 meses com faixa p10–p90 e comparação com o ano anterior; total mensal; mês corrente (realizado, % do previsto, projeção por segmento); % Achieved por segmento; alertas; 10 maiores clientes com a ação sugerida | `src/serving/relatorio_forecast.py` (T82) |
| **R2 · Consumo técnico** | Versão e data de corte do modelo; backtest por nível (WAPE, viés, cobertura p10–p90 contra a régua); gates G4 e G5; auditoria das saídas; potencial e benchmark; churn (AUC, Brier, precisão top-50); limitações conhecidas | `scripts/relatorio_rodada.py` (parte técnica), `src/serving/relatorio_backtest.py`, `src/serving/auditoria_html.py` |
| **R3 · Vendas executivo** | Faturamento previsto para 3 e 12 meses com faixa; realizado do mês contra o previsto; quebra por segmento e por componente (recorrente, não recorrente, churn); comparação com o ano anterior | molde do R1 e `src/serving/layout_als.py` |
| **R4 · Vendas técnico** | H1 (cross-check do Zoho) e H2 (kit × análise) com número; R$ por amostra e defasagem amostras → faturamento; backtest do forecast de vendas (WAPE); componentes; hipóteses e aproximações | `src/features/receita.py`, `src/features/crosscheck.py`, `src/pipeline/vendas.py` |

**Leitura dos semânticos (T86).** O `src/serving/leitor_semantico.py` tenta três caminhos, nesta ordem:
1. No Fabric, consulta as medidas com `sempy.fabric.evaluate_dax(semantico, consulta)`.
2. Se a consulta falhar, por exemplo por falta de permissão, lê as mesmas tabelas Gold por Spark (`relatorio_forecast.ler_tabelas`).
3. Localmente, lê os parquets do contrato.

Os relatórios recebem dataframes e não sabem de onde os dados vieram. Valem para os quatro:
- são estáveis: a mesma entrada gera o mesmo arquivo;
- têm testes em `tests/`;
- ficam fora do git quando trazem nome de cliente.

## 4. Fluxo diário

```text
carga diária da Silver (pipeline do time de dados)
        ▼
als_kpi_diario (agendado pelo Caio, T90)
   ├─ KPI 1: realizado do mês, % do previsto, alertas ─► als_fc_acompanhamento_diario   (T81, pronto)
   ├─ KPI 2: faturamento realizado do mês ─────────────► als_fc_vendas_diario           (T90, novo)
   ├─ semânticos als_consumo e als_vendas (DirectLake reflete; refresh_dataset como garantia)
   └─ 4 HTML ─► Files/als_oilmodel/saida/relatorios/{consumo,vendas}_{executivo,tecnico}.html
        ▼
cópia diária para o SharePoint (fluxo do Caio, T83)

No dia 1 de cada mês: als_kpi_completo (KPI 1) e als_kpi_vendas (KPI 2) regravam as previsões
```

## 5. Tarefas

| Tarefa | O quê | Quem |
|---|---|---|
| T84 | Dividir o semântico em `als_consumo` e `als_vendas` (`gerar.py --semantico`) | Rafael, local |
| T85 | Gold de vendas: o `als_kpi_vendas` grava `als_fc_vendas_mensal`, `als_fc_vendas_parametros` e `als_fc_forecast_vendas` com contrato G4 | Rafael, local |
| T59 | Rodar o `als_kpi_vendas` no Fabric e fechar H1 e H2 | Caio cola e roda |
| T60 | `forecast_vendas`: consumo p50 × R$ por amostra do segmento, com defasagem e componentes, e backtest | Rafael, local |
| T86 | Leitor dos semânticos (`leitor_semantico.py`) com os fallbacks | Rafael, local |
| T87 | R1 · Consumo executivo | Rafael, local |
| T88 | R2 · Consumo técnico | Rafael, local |
| T89 | R3 e R4 · Vendas executivo e técnico | Rafael, local |
| T90 | Diário completo: faturamento do mês, atualização dos semânticos e geração dos 4 HTML | Rafael, local; Caio agenda |
| T83 | Cópia diária para o SharePoint | Caio |
| T91 | Aceite: `conferir_saida.py` confere os 4 HTML e os 2 semânticos; checklist da §7 | Rafael |

## 6. Passo a passo até quinta 03/12

### Qua 25/11 (local)
- [x] Documentar a entrega (D35, este doc, LEIA-ME, AGENTS, backlog).
- [ ] **Mensagem ao Caio:**
  - marcar os 3 encontros (qui 26/11, ter 01/12 e qua 02/12);
  - pedir **o nome do schema Gold**;
  - perguntar quem cria a pasta no SharePoint e o fluxo de cópia.
- [ ] Fazer a T84: dividir o semântico, com testes verdes.

### Qui 26/11 (local e **Encontro 1** com o Caio)
- [ ] Local: fazer a T85 (Gold de vendas) e a T86 (leitor); regerar o pacote com `python scripts/fabric_colar.py`.
- [ ] Encontro 1:
  - o Caio informa o schema Gold;
  - o Caio roda o `als_kpi_completo` com `gravar_gold` ligado, para gerar a Gold do KPI 1;
  - o Caio roda o `als_kpi_vendas` (**T59**).
- [ ] Baixar as saídas e conferir com `python scripts/conferir_saida.py`.

### Sex 27/11 (local)
- [ ] Fazer a T60 (forecast de vendas) com os números reais da T59.
- [ ] Fazer a T87 (R1) e a T88 (R2) e gerar os dois relatórios de consumo sobre os dados baixados.

### Seg 30/11 (local)
- [ ] Fazer a T89 (R3 e R4).
- [ ] Fazer a T90 (diário completo).
- [ ] Regerar o pacote e os dois TMDL com `python -m src.serving.semantico.gerar --semantico consumo|vendas --modo directlake --schema <nome> --saida <fora do git>`.
- [ ] Passar o `python -m pytest` inteiro, verde.

### Ter 01/12 (**Encontro 2**)
- [ ] O Caio cria os itens `als_consumo` e `als_vendas` a partir do TMDL.
- [ ] O Caio cola e roda o `als_kpi_vendas` (agora gravando a Gold) e o `als_kpi_diario` completo.
- [ ] Abrir os 4 HTML em `Files/als_oilmodel/saida/relatorios/` e conferir os números contra a Gold.

### Qua 02/12 (correções e **Encontro 3**)
- [ ] Corrigir o que falhou na terça.
- [ ] O Caio agenda o `als_kpi_diario` depois da carga da Silver, e o `als_kpi_completo` e o `als_kpi_vendas` no dia 1 de cada mês.
- [ ] O Caio configura a cópia dos 4 HTML para o SharePoint (T83) e faz uma publicação de teste.

### Qui 03/12 (**entrega**)
- [ ] Conferir se a execução agendada da madrugada gerou os 4 HTML com a data de hoje, já no SharePoint.
- [ ] Fechamento pelo Organizador: 06, 12, 13 e BACKLOG.
- [ ] Apresentar os 4 relatórios.

## 7. Aceite

1. Os 2 semânticos estão criados no workspace e leem a Gold, ou os parquets na contingência.
2. Os 4 HTML estão no SharePoint e têm a data da última leitura diária.
3. Ao menos **1 execução diária agendada** rodou sozinha, sem colagem.
4. Os números batem entre o executivo, o técnico e a Gold. O total previsto de cada KPI é igual nos dois relatórios, conferido com `conferir_saida.py`.
5. O `python -m pytest` está verde e a barreira `fabric_guard.py` só aceita a gravação de `als_fc_*`.

## 8. Riscos

| Risco | Efeito | Contingência |
|---|---|---|
| O `als_kpi_vendas` falha ou demora na quinta 26/11 (T59) | KPI 2 sem número real | Segunda tentativa no encontro 2. Se falhar de novo: previsão de vendas = consumo p50 × R$ por amostra histórico (fórmula do `cenarios.py`), marcada como aproximação no R4 |
| Nome do schema Gold não informado | Sem DirectLake | Semânticos em Import sobre os parquets; relatórios leem os parquets pela T86 |
| `evaluate_dax` sem permissão no notebook | O relatório não lê o semântico | Fallback para a Gold por Spark (mesmas tabelas, mesmo resultado) |
| Agenda do Caio | Os encontros escorregam | Os encontros 2 e 3 podem ser juntados na terça; a quarta fica de folga |
| Fluxo do SharePoint não sai a tempo | Os HTML ficam só em `Files/` | Entregar com o link do OneLake e publicar no SharePoint depois |
| Carga da Silver não é diária | O "diário" atualiza menos vezes | O agendamento segue a carga real; registrar a frequência medida no 13 (D33) |
