# 27 · Por que só aparecem dados do Brasil?

Aberto em 24/11/2026. Necessidade: dados de **Brasil, Turquia, Chile, México e República Tcheca**, para **as duas KPI** (consumo de amostras e vendas, este último derivado do consumo). Tarefa T52.

## 1. O que já se sabe (sem rodar nada)

- O pipeline **não filtra** país, operação nem laboratório (`FONTES` e `sql_amostras_mes` em `src/pipeline/dev.py`). Cliente sem casamento no CRM vira `s360:<id>` e continua.
- Nunca foi medido se os outros países estão na base ([20](20_plano_checklist_caio_labs_e_sem_segmento.md) §3). As saídas ainda não trazem país nem nome de laboratório.
- O pipeline descarta amostra sem compartimento ou equipamento (24,7% do total não tem compartimento). Um país que registre assim some.
- Não há tabela `endereco` no lakehouse: o país sai do `time_zone` e do nome do laboratório.

## 2. Hipóteses e decisão

| # | Hipótese | Sinal no resultado | Próxima ação | Quem |
|---|---|---|---|---|
| H1 | Permissão: outro workspace, lakehouse ou segurança por linha | o Caio vê países que você não vê | pedir acesso de leitura | Caio / admin do Fabric |
| H2 | A ingestão do S360 só traz o Brasil | país `NÃO ESTÁ` na `laboratorio`, ou cadastrado sem amostras | pedir a ingestão dos outros países; perguntar o filtro da origem | dono da ingestão |
| H3 | Outro LIMS ou outra instância | H2 e o time confirma outro sistema | mapear a fonte; novo escopo e prazo | negócio / TI global |
| H4 | Está na bronze e se perde na silver | `labs_so_na_bronze` com lab de fora | corrigir a silver (não afeta o pipeline, que lê o S360 na bronze) | engenharia de dados |
| H5 | O pipeline descarta | veredito `SOME na etapa …` | ajustar a regra da etapa, com teste | projeto |
| H6 | Entra, mas não é identificado | veredito `chega até o fim` | T53: país e laboratório nas saídas e no semântico | projeto |
| H7 | S360 tem os países, CRM/ERP não | moedas, países e filiais só do Brasil no Zoho/Protheus | KPI 2 desses países sem fonte: decisão do negócio | negócio |

H4 só vale para o que lê a silver (relatórios ou o acesso direto de alguém): `fato_amostra_concluida` tem só amostra concluída.

## 3. Como investigar

### 3.1 Agora, com o que você enxerga (5 minutos)

No portal do Fabric: abrir o `LakehouseOel` → SQL analytics endpoint → nova consulta. Anote também quais workspaces e lakehouses aparecem para você.

Rode **uma consulta por vez** (uma por aba/célula). Se as duas forem coladas no mesmo bloco de um notebook (Spark SQL), o parser devolve `PARSE_SYNTAX_ERROR ... extra input 'SELECT'`.

Consulta 1 (laboratórios):

```sql
SELECT id, nome, time_zone, operacao_id FROM bronze_s360.laboratorio ORDER BY id;
```

Consulta 2 (amostras por laboratório):

```sql
SELECT a.laboratorio_id, l.nome, COUNT(*) AS amostras,
       MAX(a.data_entrada_laboratorio) AS ultima
FROM bronze_s360.amostra a
LEFT JOIN bronze_s360.laboratorio l ON l.id = a.laboratorio_id
GROUP BY a.laboratorio_id, l.nome
ORDER BY amostras DESC;
```

**Resultado da consulta 1 (25/11, `data/consulta_labs.json`, fora do git):** a tabela `bronze_s360.laboratorio` tem 17 laboratórios em 6 operações: BRASIL (11, incluindo Guiné e Angola, que também usam fuso de São Paulo), CHILE (1, Santiago), MEXICO (1, Mexico City), EUA (1, Tampa), CZECH_REPUBLIC (1, Prague), TURKEY (1, Istanbul), SAUDI_ARABIA (1, Saudi Arabia - Commercial), UK (1, Hawarden). Ou seja, H2 (lab não cadastrado) fica descartada. H1 (permissão) fica muito improvável para essa tabela. 

**Resultado da consulta 2 (25/11, `data/amostras_paises.json`, sem filtros do pipeline):**

| Laboratório (operação) | Amostras | Última entrada |
|---|---:|---|
| Contagem – Commercial (BRASIL) | 4.480.167 | 25/11/2026 |
| *sem laboratório (NULL)* | 1.945.905 | — |
| Ribeirão Preto - Commercial (BRASIL) | 1.180.159 | 25/11/2026 |
| Santiago – Commercial (CHILE) | 464.775 | 24/11/2026 |
| Cuiabá - AdvancedLab (BRASIL) | 220.578 | 25/11/2026 |
| Contagem – Industrial (BRASIL) | 210.210 | 30/12/2022 |
| Prague - Commercial (CZECH_REPUBLIC) | 159.864 | 25/11/2026 |
| Mexico City – Commercial (MEXICO) | 71.028 | 24/11/2026 |
| Diadema - Commercial (BRASIL) | 21.992 | 11/09/2023 |
| Carajás - Advanced Lab (BRASIL) | 11.624 | 25/11/2026 |
| Contagem – Transformer Oil (BRASIL) | 3.389 | 23/11/2026 |
| Angola (BRASIL) | 2.982 | 20/01/2016 |
| Guiné (BRASIL) | 2.128 | 07/01/2016 |
| Tampa (EUA) | 439 | 14/10/2024 |
| Istanbul - Commercial (TURKEY) | 278 | 25/11/2026 |
| Saudi Arabia - Commercial (SAUDI_ARABIA) | 0 | — |
| Hawarden - Commercial (UK) | 0 | — |

Leitura:
- **Chile, México e República Tcheca têm amostras recentes na bronze.** Logo a falta não está na origem: H2 e H1 para esses três ficam descartadas. A perda está no caminho até as saídas (H4 a H6).
- **Turquia tem só 278 amostras** (última em 25/11), contra 4,5 milhões do maior laboratório. Pode ser volume real pequeno ou perda; a consulta 3 separa as duas coisas.
- **Arábia Saudita e Reino Unido não têm nenhuma amostra.** Para esses dois, a hipótese é H2 ("cadastrado sem amostras"): sem amostra na origem, nenhum pipeline gera previsão. Precisa confirmar com o dono da ingestão do S360 ou com o time de cada país.
- **1,9 milhão de amostras sem laboratório.** Não dá para atribuir país por esse caminho. Em `src/pipeline/laboratorio.py` viram `sem_laboratorio`.
- **Um ponto para o pipeline:** `sql_amostras_mes` (`src/pipeline/dev.py`) faz `JOIN` com compartimento e equipamento; amostra sem um deles some. É o caso do H5 e da perda de 24,7% sem compartimento já registrada na §1.

**Consulta 3 (só leitura):** mesmos filtros do pipeline, para separar a perda por etapa.

```sql
SELECT a.laboratorio_id,
       COUNT(*) AS total,
       SUM(CASE WHEN c.id IS NULL THEN 1 ELSE 0 END) AS sem_compartimento,
       SUM(CASE WHEN c.id IS NOT NULL AND e.id IS NULL THEN 1 ELSE 0 END) AS sem_equipamento,
       SUM(CASE WHEN e.id IS NOT NULL THEN 1 ELSE 0 END) AS com_equipamento
FROM bronze_s360.amostra a
LEFT JOIN bronze_s360.compartimento c ON c.id = a.compartimento_id
LEFT JOIN bronze_s360.equipamento e ON e.id = c.equipamento_id
WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0
GROUP BY a.laboratorio_id
ORDER BY total DESC;
```

Se a consulta 3 mostrar que Chile, México e Tcheca perdem a maior parte das amostras em `sem_compartimento` ou `sem_equipamento`, a causa é a regra de junção do pipeline (H5), e a correção é tratar amostra sem compartimento ou equipamento com teste.

**Resultado da consulta 3 (25/11, `data/resultados/resultado_consulta_3_invest_paises.json`, fora do git; sem excluídas, sem filtro de data):**

| Laboratório | Amostras | Sem compartimento (descartadas) | Passam a junção |
|---|---:|---:|---:|
| Santiago (CHILE) | 464.903 | 10.048 (2,2%) | 454.855 |
| Prague (CZECH_REPUBLIC) | 159.864 | 1.395 (0,9%) | 158.469 |
| Mexico City (MEXICO) | 71.028 | 592 (0,8%) | 70.436 |
| Istanbul (TURKEY) | 278 | 192 (69,1%) | 86 |
| Contagem – Commercial (BRASIL) | 4.480.976 | 209.158 (4,7%) | 4.271.818 |
| Ribeirão Preto (BRASIL) | 1.181.189 | 68.587 (5,8%) | 1.112.602 |
| *sem laboratório (NULL)* | 1.945.799 | 1.849.998 (95,1%) | 95.801 |

Leitura:
- **H5 (junção) não explica a falta de Chile, México e Tchéquia:** entre 97,8% e 99,2% das amostras deles passam. Falta conferir o filtro de data e o cliente (consulta 8).
- **Turquia perde 69% na junção** e sobram 86 amostras, antes do filtro de data. É pouco para prever consumo.
- **Nenhuma amostra tem compartimento sem equipamento**; a perda é toda em `sem_compartimento`.
- **85% das amostras sem compartimento são também as sem laboratório** (1,85 de 2,18 milhões). Isso explica quase toda a perda de 24,7% da §1.

**Consulta 8 (data e cliente, só leitura):** completa o funil do pipeline depois da junção.

```sql
WITH base AS (
    SELECT a.laboratorio_id, cl.id AS cliente,
           CASE WHEN a.data_coleta >= '2010-01-01' AND a.data_coleta < current_date() THEN a.data_coleta
                WHEN a.data_entrada_laboratorio >= '2010-01-01' AND a.data_entrada_laboratorio < current_date()
                THEN a.data_entrada_laboratorio END AS data_ref
    FROM bronze_s360.amostra a
    JOIN bronze_s360.compartimento c ON c.id = a.compartimento_id
    JOIN bronze_s360.equipamento e ON e.id = c.equipamento_id
    LEFT JOIN bronze_s360.cliente cl ON cl.id = a.cliente_id
    WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0
)
SELECT laboratorio_id,
       COUNT(*) AS passam_juncao,
       SUM(CASE WHEN data_ref IS NULL THEN 1 ELSE 0 END) AS sem_data_valida,
       SUM(CASE WHEN cliente IS NULL THEN 1 ELSE 0 END) AS sem_cliente,
       SUM(CASE WHEN data_ref >= add_months(current_date(), -12) THEN 1 ELSE 0 END) AS ultimos_12_meses
FROM base
GROUP BY laboratorio_id
ORDER BY passam_juncao DESC;
```

**Erro `READ_ANCIENT_DATETIME` (25/11):** há datas anteriores a 1900 em `amostra` (digitação errada, como o ano 0001), e o Spark se recusa a lê-las sem configuração. Rode antes, em célula separada (vale só para a sessão, não altera dados; os notebooks do pipeline já fazem o mesmo):

```sql
SET spark.sql.parquet.datetimeRebaseModeInRead = CORRECTED;
```

```sql
SET spark.sql.parquet.int96RebaseModeInRead = CORRECTED;
```

Se Chile, México e Tchéquia mantiverem amostras com data válida e cliente, eles chegam ao fim do pipeline (H6): o que falta é identificar país e laboratório nas saídas (T53).

**Consulta 4 (silver, só leitura):** o pipeline lê a bronze, mas os relatórios e o acesso direto podem ler a silver (`silver_s360.fato_amostra_aberta` e `fato_amostra_concluida`, [08](08_dicionario_de_dados_discovery.md)). Esta consulta compara, por laboratório, quantas amostras da bronze chegam à silver. Se um país tem muitas amostras na bronze e poucas na silver, a perda é na silver (H4).

```sql
SELECT b.laboratorio_id,
       COUNT(*) AS bronze,
       SUM(CASE WHEN s.amostra_id IS NOT NULL THEN 1 ELSE 0 END) AS na_silver
FROM bronze_s360.amostra b
LEFT JOIN (
    SELECT amostra_id FROM silver_s360.fato_amostra_aberta
    UNION
    SELECT amostra_id FROM silver_s360.fato_amostra_concluida
) s ON s.amostra_id = b.id
GROUP BY b.laboratorio_id
ORDER BY bronze DESC;
```

Nota: a consulta conta amostras presentes em aberta **ou** concluída. A bronze tem também amostras excluídas (`excluido`), que a silver pode deixar de fora por desenho. Antes de chamar de perda, veja a diferença só entre amostras não excluídas (`COALESCE(CAST(b.excluido AS INT), 0) = 0` no `WHERE`).


Se o portal não abrir o lakehouse para você, registre isso: já é a resposta de acesso (H1).

**Consulta 5 (amostras sem laboratório, só leitura):** a pergunta é se segmento e laboratório existem para as amostras sem `laboratorio_id` (~1,9 milhão, 25/11). Segmento não é campo da amostra: vem do cliente (`cliente_id`, pela planilha Customer Status e pelo Zoho, [20](20_plano_checklist_caio_labs_e_sem_segmento.md) §4). A pista para o laboratório e o país está em outros campos da amostra: `numero_laboratorio` e `operacao_id` ([08](08_dicionario_de_dados_discovery.md), tabela `amostra`).

```sql
SELECT a.operacao_id,
       a.numero_laboratorio IS NOT NULL AS tem_numero_laboratorio,
       a.cliente_id IS NULL AS sem_cliente,
       a.data_entrada_laboratorio IS NULL AS sem_entrada_laboratorio,
       COUNT(*) AS amostras
FROM bronze_s360.amostra a
WHERE a.laboratorio_id IS NULL
  AND COALESCE(CAST(a.excluido AS INT), 0) = 0
GROUP BY 1, 2, 3, 4
ORDER BY amostras DESC;
```

Hipótese (a confirmar com a consulta 5): `data_entrada_laboratorio` nula é ~23% das amostras, quase o mesmo tamanho do `laboratorio_id` nulo (~22%). Se coincidirem, o laboratório só é preenchido quando a amostra entra no laboratório, e a amostra sem lab ainda não chegou lá. Nesse caso, o país dessas amostras vem de `operacao_id`, não do laboratório.

**Consulta 6 (laboratório por outra via, bronze, só leitura):** há outro caminho até o laboratório, pelo recebimento da amostra: `recebimento_amostra` (tem `laboratorio_id`) ligado à amostra por `recebimento_amostra_amostra` ([08](08_dicionario_de_dados_discovery.md), bronze). A consulta mede quantas amostras sem `laboratorio_id` têm recebimento com laboratório.

```sql
SELECT r.laboratorio_id AS lab_pelo_recebimento,
       COUNT(DISTINCT a.id) AS amostras
FROM bronze_s360.amostra a
LEFT JOIN bronze_s360.recebimento_amostra_amostra ra ON ra.amostra_id = a.id
LEFT JOIN bronze_s360.recebimento_amostra r ON r.id = ra.recebimento_amostra_id
WHERE a.laboratorio_id IS NULL
  AND COALESCE(CAST(a.excluido AS INT), 0) = 0
GROUP BY r.laboratorio_id
ORDER BY amostras DESC;
```

Se o `lab_pelo_recebimento` vier nulo para quase todas, o recebimento também não ajuda. Se vier preenchido, dá para recuperar o laboratório de parte das amostras sem `laboratorio_id`. Nesse caso, também conferir se os dois caminhos concordam nas amostras que têm os dois.

**Consulta 7 (silver, só leitura):** a silver tem `laboratorio_id` e `numero_laboratorio` em `fato_amostra_aberta` e `fato_amostra_concluida`, além de `laboratorio_id` em `fato_bancada` e `fato_grupo_trabalho`. Esta consulta conta, na silver, quantas amostras chegam sem laboratório e quantas delas o recebimento ou a silver conseguem identificar.

```sql
SELECT 'aberta' AS origem,
       COUNT(*) AS amostras,
       SUM(CASE WHEN laboratorio_id IS NULL THEN 1 ELSE 0 END) AS sem_laboratorio,
       SUM(CASE WHEN laboratorio_id IS NULL AND numero_laboratorio IS NOT NULL THEN 1 ELSE 0 END) AS sem_lab_com_numero
FROM silver_s360.fato_amostra_aberta
UNION ALL
SELECT 'concluida',
       COUNT(*),
       SUM(CASE WHEN laboratorio_id IS NULL THEN 1 ELSE 0 END),
       SUM(CASE WHEN laboratorio_id IS NULL AND numero_laboratorio IS NOT NULL THEN 1 ELSE 0 END)
FROM silver_s360.fato_amostra_concluida;
```


**Resultados das consultas 5 a 8 (25/11, `data/resultados/consulta_{5..8}_paises.json`, fora do git):**

- **Consulta 5:** todas as amostras sem `laboratorio_id` têm `data_entrada_laboratorio` nula e `numero_laboratorio` nulo. Ou seja, **ainda não entraram no laboratório** (a hipótese da consulta 5 se confirma). O `operacao_id` da amostra está preenchido nelas: BRASIL 1.786.065, CHILE 126.197, CZECH_REPUBLIC 14.179, MEXICO 13.492, TURKEY 5.847, EUA 5. Na Turquia, 5.845 dessas amostras não têm cliente.
- **Consulta 6:** o recebimento não recupera o laboratório (só 229 de 1,95 milhão: 200 Ribeirão Preto, 29 Santiago).
- **Consulta 7:** a silver não tem nenhuma amostra sem laboratório (aberta 6.843, concluída 6.730.772). A silver já deixa de fora as amostras que não entraram no laboratório.
- **Consulta 8:** depois da junção, quase nada se perde por data (1.548 no Chile, 15 na Tchéquia) e nada por cliente. Últimos 12 meses:

| Laboratório | Passam a junção | Sem data válida | Sem cliente | Últimos 12 meses |
|---|---:|---:|---:|---:|
| Santiago (CHILE) | 454.855 | 1.548 | 0 | 74.924 |
| Prague (CZECH_REPUBLIC) | 158.469 | 15 | 0 | 17.514 |
| Mexico City (MEXICO) | 70.436 | 1 | 0 | 7.200 |
| Istanbul (TURKEY) | 86 | 1 | 0 | 85 |
| Contagem – Commercial (BRASIL) | 4.271.854 | 286 | 0 | 432.417 |
| Ribeirão Preto (BRASIL) | 1.112.606 | 121 | 0 | 236.483 |
| Cuiabá (BRASIL) | 214.758 | 5 | 0 | 77.033 |
| Carajás (BRASIL) | 11.269 | 4 | 0 | 11.264 |
| *sem laboratório* | 95.875 | 3.550 | 0 | 30.804 |

**Conclusão (H6):**
- Chile, México e Tchéquia **chegam ao fim do pipeline**. Eles já entram no forecast (somados ao total, ao segmento e ao cliente), mas as saídas não dizem de que país ou laboratório é cada amostra. A correção é a T53.
- A Turquia tem volume real muito pequeno: 85 amostras em 12 meses.
- **O país sai do `operacao_id`** (amostra → laboratório → cliente), não do `time_zone`: Santiago está cadastrado com o fuso de São Paulo.
- Amostra sem laboratório é amostra que ainda não chegou ao laboratório. Ela ainda pode ganhar país pelo `operacao_id`.

### 3.1b Segmento dos clientes `sem_segmento` (consultas 9 a 11, só leitura)

A pergunta é se o segmento que falta existe em outro lugar. A `silver_s360.dim_cliente` não tem segmento. Os candidatos são:
- outras colunas de `silver_zoho.accounts`: `segmentacao_cliente`, `setor`, `unidade_negocio`;
- os ids do S360 em `bronze_s360.cliente`: `seguimento_cliente_id`, `setor_cliente_id`, `mercado_cliente_id`.

A hipótese é que os clientes de fora do Brasil não casam com o Zoho. A ponte usa `id_cigam`/`codigo_legado`, que são do Brasil: é a causa C1 do T48 e a H7 para a KPI 2.

Antes, rode os dois `SET ... RebaseModeInRead = CORRECTED` da consulta 8. Rode uma consulta por vez.

**Consulta 9 (segmento por país).** Considera os clientes com amostras nos últimos 12 meses que passam a junção. A ligação com o Zoho é por `erp_id` = `id_cigam` ou `codigo_legado`, uma aproximação da ponte T14 (`mapear_s360` em `src/features/base.py`). A consulta não traz nome de cliente.

```sql
WITH amostras AS (
    SELECT a.cliente_id, COUNT(*) AS amostras_12m
    FROM bronze_s360.amostra a
    JOIN bronze_s360.compartimento c ON c.id = a.compartimento_id
    JOIN bronze_s360.equipamento e ON e.id = c.equipamento_id
    WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0
      AND COALESCE(a.data_coleta, a.data_entrada_laboratorio) >= add_months(current_date(), -12)
      AND COALESCE(a.data_coleta, a.data_entrada_laboratorio) < current_date()
    GROUP BY a.cliente_id
),
zoho AS (
    SELECT UPPER(TRIM(erp_id)) AS chave,
           MAX(CASE WHEN TRIM(segmento) NOT IN ('', 'N/A', '-') THEN TRIM(segmento) END) AS segmento,
           MAX(NULLIF(TRIM(segmentacao_cliente), '')) AS segmentacao_cliente,
           MAX(NULLIF(TRIM(setor), '')) AS setor,
           MAX(NULLIF(TRIM(unidade_negocio), '')) AS unidade_negocio
    FROM silver_zoho.accounts
    WHERE erp_id IS NOT NULL AND TRIM(erp_id) <> ''
    GROUP BY UPPER(TRIM(erp_id))
),
cli AS (
    SELECT cl.operacao_id, am.amostras_12m,
           (z1.chave IS NOT NULL OR z2.chave IS NOT NULL) AS casa_zoho,
           COALESCE(z1.segmento, z2.segmento) AS segmento,
           COALESCE(z1.segmentacao_cliente, z2.segmentacao_cliente) AS segmentacao_cliente,
           COALESCE(z1.setor, z2.setor) AS setor,
           COALESCE(z1.unidade_negocio, z2.unidade_negocio) AS unidade_negocio,
           cl.seguimento_cliente_id, cl.setor_cliente_id, cl.mercado_cliente_id
    FROM amostras am
    JOIN bronze_s360.cliente cl ON cl.id = am.cliente_id
    LEFT JOIN zoho z1 ON z1.chave = UPPER(TRIM(cl.id_cigam))
    LEFT JOIN zoho z2 ON z2.chave = UPPER(TRIM(cl.codigo_legado)) AND z1.chave IS NULL
)
SELECT operacao_id,
       COUNT(*) AS clientes,
       SUM(amostras_12m) AS amostras_12m,
       SUM(CASE WHEN casa_zoho THEN 1 ELSE 0 END) AS casa_zoho,
       SUM(CASE WHEN segmento IS NOT NULL THEN 1 ELSE 0 END) AS com_segmento,
       SUM(CASE WHEN segmento IS NULL THEN 1 ELSE 0 END) AS sem_segmento,
       SUM(CASE WHEN segmento IS NULL THEN amostras_12m ELSE 0 END) AS amostras_sem_segmento,
       SUM(CASE WHEN segmento IS NULL AND segmentacao_cliente IS NOT NULL THEN 1 ELSE 0 END) AS sem_seg_com_segmentacao_zoho,
       SUM(CASE WHEN segmento IS NULL AND setor IS NOT NULL THEN 1 ELSE 0 END) AS sem_seg_com_setor_zoho,
       SUM(CASE WHEN segmento IS NULL AND unidade_negocio IS NOT NULL THEN 1 ELSE 0 END) AS sem_seg_com_unidade_zoho,
       SUM(CASE WHEN segmento IS NULL AND seguimento_cliente_id IS NOT NULL THEN 1 ELSE 0 END) AS sem_seg_com_seguimento_s360,
       SUM(CASE WHEN segmento IS NULL AND setor_cliente_id IS NOT NULL THEN 1 ELSE 0 END) AS sem_seg_com_setor_s360,
       SUM(CASE WHEN segmento IS NULL AND mercado_cliente_id IS NOT NULL THEN 1 ELSE 0 END) AS sem_seg_com_mercado_s360,
       SUM(CASE WHEN segmento IS NULL AND segmentacao_cliente IS NULL AND setor IS NULL AND unidade_negocio IS NULL
                 AND seguimento_cliente_id IS NULL AND setor_cliente_id IS NULL AND mercado_cliente_id IS NULL
                THEN 1 ELSE 0 END) AS sem_seg_sem_nada
FROM cli
GROUP BY operacao_id
ORDER BY amostras_12m DESC;
```

**Consulta 10 (que valores aparecem nas colunas alternativas, só categorias).** Mostra se os valores cabem na lista de segmentos do Customer Status (`lista_valida` em `src/pipeline/segmento.py`).

```sql
SELECT 'segmentacao_cliente' AS coluna, TRIM(segmentacao_cliente) AS valor, COUNT(*) AS contas
FROM silver_zoho.accounts
WHERE (segmento IS NULL OR TRIM(segmento) IN ('', 'N/A', '-')) AND segmentacao_cliente IS NOT NULL
GROUP BY TRIM(segmentacao_cliente)
UNION ALL
SELECT 'setor', TRIM(setor), COUNT(*)
FROM silver_zoho.accounts
WHERE (segmento IS NULL OR TRIM(segmento) IN ('', 'N/A', '-')) AND setor IS NOT NULL
GROUP BY TRIM(setor)
UNION ALL
SELECT 'unidade_negocio', TRIM(unidade_negocio), COUNT(*)
FROM silver_zoho.accounts
WHERE (segmento IS NULL OR TRIM(segmento) IN ('', 'N/A', '-')) AND unidade_negocio IS NOT NULL
GROUP BY TRIM(unidade_negocio)
ORDER BY coluna, contas DESC;
```

**Consulta 11 (o S360 tem a descrição dos ids de segmento?).** Rode cada linha separadamente:

```sql
SHOW TABLES IN bronze_s360 LIKE '*segu*|*segm*|*setor*|*mercado*|*grupo_cli*';
```

```sql
SHOW TABLES IN silver_s360 LIKE '*segu*|*segm*|*setor*|*mercado*|*grupo_cli*';
```

Leitura:
- Se o exterior tiver `casa_zoho` perto de zero, a H7 está confirmada: sem segmento e sem vendas no Zoho para esses países. Isso vira decisão do negócio.
- Se `sem_seg_com_*` for alto e a consulta 10 mostrar valores da lista, a coluna vira fonte extra no C5 (`segmento.py`) e no `segmento_final` (T50).
- Se `seguimento_cliente_id` estiver preenchido mas a consulta 11 não achar a tabela de descrição, pedir ao Caio a ingestão dessa tabela.

### 3.2 Diagnóstico completo (notebook, só leitura)

1. O Caio cria um notebook vazio `als_53_diagnostico_segmento_lab` com o `LakehouseOel` como padrão.
2. `python scripts/fabric_colar.py` e cole as células de `dist/colar/als_53_diagnostico_segmento_lab/` na ordem do MANIFESTO (ou importe o `.ipynb`).
3. Executar tudo. Ler o bloco **VEREDITO por país** no fim e conferir a lista de laboratórios: o país é uma sugestão pelo fuso ou pelo nome.
4. Copiar a saída (ou baixar `Files/als_oilmodel/saida/_diagnostico_paises.json`) e trazer para a conversa. Anotar quem executou: o resultado reflete o acesso dessa pessoa. Para testar H1, comparar a execução do Caio com o que você vê.

O notebook usa só SHOW, SELECT e leitura de schema, imprime agregados (sem nomes de clientes) e não cria tabela. `chave_no_zoho` no funil é informativo, não descarta nada.

## 4. Mensagem ao Caio (rascunho, não enviada)

> Caio, preciso de dados do Brasil, Turquia, Chile, México e República Tcheca, e hoje só identifico Brasil. Você consegue me ajudar com isto?
>
> 1. Existe outro workspace ou lakehouse com os dados dos outros países? Há segurança por linha no `LakehouseOel`?
> 2. Turquia, Chile, México e Tchéquia usam o S360? Se não, qual é o LIMS, o ERP e o CRM de cada um?
> 3. Quem cuida da ingestão do S360 e ela filtra algum país ou operação na origem?
> 4. Pode me dar acesso de leitura aos dados dos cinco países, ou indicar quem aprova?
> 5. Pode criar o notebook `als_53_diagnostico_segmento_lab` (só leitura) para eu rodar o diagnóstico?

## 5. Resultado

**25/11, consultas 1 a 8: H6.** Chile, México e Tchéquia estão na bronze e chegam ao fim do pipeline. Eles só não são identificados nas saídas. A Turquia tem 85 amostras em 12 meses. Arábia Saudita e Reino Unido não têm amostras (H2, a confirmar com o Caio). País por `operacao_id`.

**Próximos passos (decisão do usuário, 25/11):**
- A T53 completa entra na entrega de 03/12: país, laboratório, grupo_lab, lab_principal e moeda nas saídas, nos dois semânticos e nos 4 HTML.
- O `als_kpi_completo` roda em 26/11 sem país e de novo em 01/12 com país.
- O `als_53` sai do caminho crítico. A parte de país passa a usar o `operacao_id` e vira conferência da T53. A parte de segmento recebe as consultas 9 a 11 (§3.1b).
- O segmento dos `sem_segmento` fica em aberto até as consultas 9 a 11.

**Atualização (25/11, noite):** o código da T53 já está no pacote. O `als_kpi_completo` roda agora com país (em vez de esperar 01/12). Depois de rodar, conferir no log a linha `amostras 12m por país` contra a consulta 8: Chile ≈ 75 mil, Tchéquia ≈ 17,5 mil, México ≈ 7,2 mil, Turquia ≈ 85.
