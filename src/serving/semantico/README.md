# Modelos semânticos `als_consumo` e `als_vendas` (entrega final, D35)

Definição TMDL dos **dois** modelos semânticos da entrega final de 03/12/2026 ([26](../../../docs_fabric/26_entrega_final_relatorios.md)): um por KPI. Gerados do contrato das saídas (`src/serving/contrato.py`). Não editar os `.tmdl` à mão: mude o contrato ou `gerar.py` e rode

```bash
python -m src.serving.semantico.gerar                # regrava as 4 definições versionadas (2 modelos × Import e DirectLake) e prep_ai/
python -m src.serving.semantico.gerar --listar       # tabelas da Gold que cada modelo exige (conferir antes de criar o item)
python -m pytest tests/test_semantico.py tests/test_semantico_ia.py   # estrutura × contrato e drift gerador × arquivos
```

| Modelo | KPI | Fatos (Gold `als_fc_*`) | Dimensões |
|---|---|---|---|
| `als_consumo` | 1: consumo Real e Potencial | `forecast_consumo`, `pct_achieved`, `alertas`, `resumo_cliente`, `cenarios`, `acompanhamento_diario`, `backtest_metricas` | `dim_entidade`, `dim_cliente`, `dim_segmento`, `dim_periodo` |
| `als_vendas` | 2: faturamento derivado do consumo | `forecast_vendas`, `vendas_mensal`, `vendas_parametros`, `vendas_classes`, `backtest_metricas` | `dim_cliente`, `dim_segmento`, `dim_periodo` |

`backtest_metricas` é uma tabela Gold só, com a coluna `kpi`, e entra nos dois: as medidas de cada modelo filtram o próprio KPI (`consumo_real`/`consumo_potencial` ou `faturamento`) e a rodada mais recente dele. As dimensões `als_fc_dim_*` são as mesmas tabelas da Gold nos dois modelos; quem as grava é a **rodada mensal de consumo** (`gold_semantico.preparar`), nunca a de vendas (que só grava as suas fatos).

## Estrutura de cada pasta

```
als_<modelo>.SemanticModel/            Import (contingência)         als_<modelo>_directlake.SemanticModel/   DirectLake (principal)
  definition.pbism
  definition/
    database.tmdl            compatibilityLevel 1604
    model.tmdl               pt-BR, discourageImplicitMeasures
    expressions.tmdl         Import: parâmetros, LerSaida e base_* · DirectLake: DatabaseQuery
    relationships.tmdl       fato → dimensão
    cultures/pt-BR.tmdl      sinônimos em português
    tables/*.tmdl            fatos do contrato, dimensões, Medidas
prep_ai/<modelo>/            instruções de IA, respostas verificadas e esquema de IA (Copilot / Prep data for AI)
```

Relacionamentos só de fato para dimensão (muitos-para-um, filtro num sentido), sem ligação entre dimensões, então não há caminho ambíguo. `backtest_metricas`, `cenarios`, `vendas_parametros` e `vendas_classes` ficam soltas (já agregadas).

## Medidas

Todas leem **só a rodada mais recente** do que está selecionado (`data_corte`; `data_leitura` no acompanhamento diário), então a Gold pode acumular rodadas.

**`als_consumo`**

| Pasta | Medidas | Regra |
|---|---|---|
| Consumo Real | Consumo realizado, Consumo previsto p50, Consumo Real | soma no **nível ativo** e na **granularidade ativa** (mês por padrão); Real = realizado (passado) + p50 (futuro) |
| Intervalo p10-p90 | Consumo previsto p10/p90, Amplitude do intervalo | só com **uma linha** no contexto (uma entidade × um período): quantis não somam |
| Potencial | Consumo potencial, Potencial p10/p90, Gap para o potencial | mesma regra; potencial p10/p90 também só por linha |
| % Achieved | Realizado 12m, Potencial 12m, % Achieved | D6: Σ realizado_12m ÷ Σ potencial_12m das entidades com potencial > 0 (razão das somas, não média dos %) |
| Alertas | Alertas abertos/de queda/de churn, Queda média, Clientes em queda, Equipamentos em churn | contagem sobre `alertas` (RN-05, RN-06) |
| Mês corrente | Última leitura diária, Realizado no mês, Previsto do mês (p50), % do previsto no mês, Esperado até a leitura, Ritmo no mês, Projeção do mês, Clientes em queda no mês, Clientes sem envio no mês | sobre `acompanhamento_diario` (T81), só a leitura mais recente; **nível diário ativo**: cliente, senão segmento, senão total |
| Resumo por cliente | Clientes no resumo, Previsão 3/12 meses (clientes), Realizado 12m (clientes), Clientes em risco alto, com alerta, abaixo de 50% do potencial | `resumo_cliente` |
| Backtest | WAPE, Viés, Cobertura p10-p90 (ponderados por `n`), Cobertura declarada (0,8) | só `consumo_real` e `consumo_potencial` |

**`als_vendas`**

| Pasta | Medidas | Regra |
|---|---|---|
| Vendas (KPI 2) | Faturamento p10/p50/p90, Faturamento previsto 3 e 12 meses, Receita recorrente (base), Receita não recorrente, Perda por churn, Rodada de vendas | nível cliente se houver filtro de cliente, senão segmento, senão total; quantis só por linha |
| Faturamento realizado | Faturamento realizado, de análises, de kits, Outros faturamentos, Amostras na base de vendas | `vendas_mensal` (total da ALS por mês; análise + kit + outros = total, checado no G4) |
| R$ por amostra | R$ por amostra (faturamento), (análise), Mediana de R$ por amostra (clientes) | `vendas_parametros`, janela de 12 meses antes do corte |
| Classes de cliente | Receita 12m por classe, Clientes por classe, % da receita 12m | `vendas_classes` (classes do Forecast 27) |
| Backtest | WAPE, Viés e Cobertura do faturamento | só `kpi = faturamento` |

**Nível ativo:** o nível filtrado em `dim_entidade[nivel]`; senão `cliente` se houver filtro em `dim_cliente`; senão `segmento`. Assim um total nunca soma segmento + cliente + equipamento (as fatos têm os três níveis empilhados, e as colunas estão com `summarizeBy: none`).

**EBIT fica fora:** sem fonte (D2). As colunas `ebit_*` seguem em `forecast_vendas`, vazias, mas nenhuma medida as expõe.

**Limitações conhecidas:** `pct_achieved` não tem `cliente_id` no nível equipamento, então o filtro de cliente só alcança as linhas de nível cliente; `forecast_vendas` não tem segmento no nível cliente, então filtrar segmento e cliente juntos zera as vendas por cliente; a semana pertence ao mês da sua segunda-feira em `dim_periodo`; `vendas_mensal`, `vendas_parametros` e `vendas_classes` são totais da ALS (sem segmento nem cliente); no Import, `als_vendas` não tem o nome do cliente (só `forecast_vendas` entra), então `dim_cliente` mostra o id — no DirectLake o nome vem da dimensão da Gold.

## DirectLake sobre a Gold `als_fc_*` (principal)

`als_<modelo>_directlake.SemanticModel/` (versionado) tem partições `entity` em modo `directLake` sobre `ds_forecast.als_fc_<tabela>`; o schema é `ds_forecast` (D38) e o endpoint SQL e o id do lakehouse ficam como marcadores `<...>` no git. **Antes de criar o item, todas as tabelas de `--listar` precisam existir no schema.** Na entrega de 03/12 o schema é `ds_forecast`, no `LakehouseOel` (D38). O pacote completo do Caio sai de `python scripts/semantico_pacote.py`, com o roteiro do [29](../../../docs_fabric/29_plano_vigente_entrega_03-12.md) §C: Tabular Editor/XMLA ou Desktop ao vivo, porque um PBIP DirectLake não se publica pelo Desktop. Para a cópia que o Caio cria (D32):

```bash
python -m src.serving.semantico.gerar --semantico consumo --modo directlake --schema <nome_do_schema> --saida <pasta fora do git>
python -m src.serving.semantico.gerar --semantico vendas  --modo directlake --schema <nome_do_schema> --saida <pasta fora do git>
```

DirectLake não aceita Power Query nem coluna calculada, então o que o Import deriva em M é gravado pronto na Gold por `src/serving/gold_semantico.py` (chamado por `gold.gravar`): as fatos levam `entidade_chave`, `cliente_chave` e `segmento_chave`, e as dimensões viram tabelas `als_fc_dim_entidade`, `als_fc_dim_cliente`, `als_fc_dim_segmento` e `als_fc_dim_periodo` (substituídas inteiras a cada rodada de consumo). Um teste garante que as chaves derivadas da Gold têm os mesmos nomes e regras das fórmulas M. As tabelas de vendas e o acompanhamento diário não precisam de chave derivada: ligam direto por `periodo`, `cliente_id` e `segmento`.

**Rodadas acumuladas.** A Gold guarda todas as rodadas (append por `data_corte`; por `data_leitura` no diário). Toda medida que lê uma fato com data de rodada filtra a mais recente do que está selecionado (`CALCULATE ( MAX ( t[data_corte] ), ALLSELECTED () )`).

## Fonte em modo Import (contingência, D14)

Para o caso de o schema Gold não sair a tempo. Parâmetros em `expressions.tmdl`: `OneLake` (host público), `Workspace`, `Lakehouse` e `PastaSaida` (`Files/als_oilmodel/saida`). Workspace e lakehouse ficam com valor `<...>` no git e são preenchidos no serviço (Configurações do modelo → Parâmetros) ou no Power BI Desktop; aceitam nome (`NomeDoLakehouse.Lakehouse`) ou GUID. `LerSaida(arquivo)` lista a pasta com `AzureStorage.DataLake` e lê o parquet (arquivo único do pandas ou pasta de partes do Spark). Credencial: conta organizacional (OAuth) definida no serviço ao configurar a atualização, nunca no repositório. As dimensões do Import leem só as fatos do próprio modelo (teste `test_import_nao_le_fato_de_outro_modelo`).

Para abrir: Power BI Desktop com o recurso PBIP/TMDL habilitado (criar um `.pbip` apontando para a pasta) ou Tabular Editor. Publicar no workspace exige confirmação explícita do usuário (AGENTS.md); este repositório não publica nada.

## Linguagem para IA

- **Cultura `pt-BR`** (`definition/cultures/pt-BR.tmdl`, nas quatro pastas): esquema linguístico com sinônimos em português para tabelas, colunas e medidas (`linguagem.SINONIMOS`), lido pelo Copilot. Só entram os objetos que existem no modelo. Conferir no Desktop ao criar o item (o formato do JSON é o do Q&A).
- **`prep_ai/<modelo>/`** (versionado): `instrucoes_ia.md` (cola no campo de instruções de IA do *Prep data for AI*), `respostas_verificadas.json` (pergunta → tabela, campos e filtro; o Caio cria cada resposta verificada a partir de um visual com esses campos) e `esquema_ia.json` (o que entra no esquema de IA; colunas técnicas como `versao_modelo` e as chaves derivadas ficam fora).
- Descrição em toda tabela, coluna e medida (teste `tests/test_semantico_ia.py::test_tudo_tem_descricao`).
- O Data Agent saiu do escopo (D35); o pacote dele (`scripts/agente_pacote.py`) fica como está, com as instruções e respostas do modelo único anterior.
