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

**Resultado da consulta 1 (25/11, `consulta_labs.json`, na raiz do repo):** a tabela `bronze_s360.laboratorio` tem 17 laboratórios em 6 operações: BRASIL (11, incluindo Guiné e Angola, que também usam fuso de São Paulo), CHILE (1, Santiago), MEXICO (1, Mexico City), EUA (1, Tampa), CZECH_REPUBLIC (1, Prague), TURKEY (1, Istanbul), SAUDI_ARABIA (1, Saudi Arabia - Commercial), UK (1, Hawarden). Ou seja, H2 (lab não cadastrado) fica descartada. H1 (permissão) fica muito improvável para essa tabela. Falta a consulta 2 (amostras por laboratório): se os labs de fora têm amostras, a falha está na cadeia (H4 a H6); se não têm, a origem não gera amostra para eles (H2, "cadastrado sem amostras").


Se o portal não abrir o lakehouse para você, registre isso: já é a resposta de acesso (H1).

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

Ainda não executado.
