# Modelo semântico `als_oilmodel` (entrega b, T34)

Definição TMDL do modelo semântico do Power BI/Fabric (D13/D14 em [13](../../../docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md)), gerada a partir do contrato das saídas da T28 (`src/serving/contrato.py`). Não editar os `.tmdl` à mão: mude o contrato ou `gerar.py` e rode

```bash
python -m src.serving.semantico.gerar            # regrava als_oilmodel.SemanticModel/ (modo Import)
python -m pytest tests/test_semantico.py         # estrutura × contrato e drift gerador × arquivos
```

## Estrutura

```
als_oilmodel.SemanticModel/
  definition.pbism
  definition/
    database.tmdl            compatibilityLevel 1604
    model.tmdl               pt-BR, discourageImplicitMeasures
    expressions.tmdl         parâmetros, LerSaida e uma consulta base_* por saída
    relationships.tmdl       16 relacionamentos fato → dimensão
    cultures/pt-BR.tmdl      sinônimos em português (T73)
    tables/*.tmdl            6 fatos do contrato, 4 dimensões, Medidas
```

| Tabela | Origem | Chave |
|---|---|---|
| `forecast_consumo`, `pct_achieved`, `alertas`, `forecast_vendas`, `backtest_metricas` | parquet de `Files/als_oilmodel/saida/` (mesmos nomes de colunas e tipos do contrato) | a do contrato + colunas derivadas ocultas `entidade_chave`, `cliente_chave`, `segmento_chave` |
| `dim_entidade` | união de forecast_consumo, alertas e pct_achieved | `entidade_chave` = `nivel\|entidade_id` |
| `dim_cliente` | linhas de nível cliente + donos citados nas demais | `cliente_id` |
| `dim_segmento` | segmentos citados nas saídas | `segmento` |
| `dim_periodo` | calendário diário do 1º ao último mês das saídas (tabela de datas) | `data` |

Relacionamentos só de fato para dimensão (muitos-para-um, filtro num sentido), sem ligação entre dimensões, então não há caminho ambíguo. `backtest_metricas` fica solta (métricas já agregadas).

## Medidas (tabela `Medidas`)

| Pasta | Medidas | Regra |
|---|---|---|
| Consumo Real | Consumo realizado, Consumo previsto p50, Consumo Real | soma no **nível ativo** e na **granularidade ativa** (mês por padrão); Real = realizado (passado) + p50 (futuro) |
| Intervalo p10-p90 | Consumo previsto p10/p90, Amplitude do intervalo | só com **uma linha** no contexto (uma entidade × um período): quantis não somam |
| Potencial | Consumo potencial, Potencial p10/p90, Gap para o potencial | mesma regra; potencial p10/p90 também só por linha |
| % Achieved | Realizado 12m, Potencial 12m, % Achieved | D6: Σ realizado_12m ÷ Σ potencial_12m das entidades com potencial > 0 (razão das somas, não média dos %) |
| Alertas | Alertas abertos/de queda/de churn, Queda média, Clientes em queda, Equipamentos em churn | contagem sobre `alertas` (RN-05, RN-06) |
| Vendas (KPI 2) | Faturamento p10/p50/p90, EBIT p10/p50/p90 | nível cliente se houver filtro de cliente, senão segmento, senão total |
| Backtest | WAPE, Viés, Cobertura p10-p90 (ponderados por `n`), Cobertura declarada (0,8) | |

**Nível ativo:** o nível filtrado em `dim_entidade[nivel]`; senão `cliente` se houver filtro em `dim_cliente`; senão `segmento`. Assim um total nunca soma segmento + cliente + equipamento (as fatos têm os três níveis empilhados, e as colunas estão com `summarizeBy: none`).

**Limitações conhecidas:** `pct_achieved` não tem `cliente_id` no nível equipamento, então o filtro de cliente só alcança as linhas de nível cliente; `forecast_vendas` não tem segmento no nível cliente, então filtrar segmento e cliente juntos zera as vendas por cliente; a semana pertence ao mês da sua segunda-feira em `dim_periodo`.

## Fonte em modo Import (padrão, D14)

Parâmetros em `expressions.tmdl`: `OneLake` (host público), `Workspace`, `Lakehouse` e `PastaSaida` (`Files/als_oilmodel/saida`). Workspace e lakehouse ficam com valor `<...>` no git e são preenchidos no serviço (Configurações do modelo → Parâmetros) ou no Power BI Desktop; aceitam nome (`NomeDoLakehouse.Lakehouse`) ou GUID. `LerSaida(arquivo)` lista a pasta com `AzureStorage.DataLake` e lê o parquet (arquivo único do pandas ou pasta de partes do Spark). Credencial: conta organizacional (OAuth) definida no serviço ao configurar a atualização, nunca no repositório.

Para abrir: Power BI Desktop com o recurso PBIP/TMDL habilitado (criar um `.pbip` apontando para esta pasta) ou Tabular Editor. Publicar no workspace exige confirmação explícita do usuário (AGENTS.md); este repositório não publica nada.

## DirectLake sobre a Gold `als_fc_*` (T73, entrega E2 do doc 25)

`als_oilmodel_directlake.SemanticModel/` (versionado) é a variante que o Data Agent usa. Partições `entity` em modo `directLake` sobre `<schema_gold>.als_fc_<tabela>`; o schema (D31) e o endpoint SQL ficam como marcadores `<...>` no git. Para a cópia que o Caio cria (D32):

```bash
python -m src.serving.semantico.gerar --modo directlake --schema <nome_do_schema> --saida <pasta fora do git>
```

DirectLake não aceita Power Query nem coluna calculada, então o que o Import deriva em M é gravado pronto na Gold por `src/serving/gold_semantico.py` (chamado por `gold.gravar`): as fatos levam `entidade_chave`, `cliente_chave` e `segmento_chave`, e as dimensões viram tabelas `als_fc_dim_entidade`, `als_fc_dim_cliente`, `als_fc_dim_segmento` e `als_fc_dim_periodo` (substituídas inteiras a cada rodada). Um teste garante que as chaves derivadas da Gold têm os mesmos nomes e regras das fórmulas M.

**Rodadas acumuladas.** A Gold guarda todas as rodadas (append por `data_corte`). Toda medida que lê uma fato com `data_corte` filtra a rodada mais recente do que está selecionado (`CALCULATE ( MAX ( t[data_corte] ), ALLSELECTED () )`); no Import, com uma rodada só, o filtro não muda nada.

## Linguagem para IA (T73)

- **Cultura `pt-BR`** (`definition/cultures/pt-BR.tmdl`, nas duas variantes): esquema linguístico com sinônimos em português para tabelas, colunas e medidas (`linguagem.SINONIMOS`), lido pelo Copilot e pelo Data Agent. Conferir no Desktop ao criar o item (o formato do JSON é o do Q&A).
- **`prep_ai/`** (versionado): `instrucoes_ia.md` (cola no campo de instruções de IA do *Prep data for AI* e serve de base às instruções do Data Agent, T74), `respostas_verificadas.json` (pergunta → tabela, campos e filtro; o Caio cria cada resposta verificada a partir de um visual com esses campos) e `esquema_ia.json` (o que entra no esquema de IA; colunas técnicas como `versao_modelo` e as chaves derivadas ficam fora).
- Descrição em toda tabela, coluna e medida (teste `tests/test_semantico_ia.py::test_tudo_tem_descricao`).
