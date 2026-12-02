# Pauta de decisões pendentes: forecast de amostras e vendas

> Para: Caio, Diego, Keli e demais do time. Origem: T23 do [BACKLOG](../BACKLOG.md) e §5 do [13](13_revisao_alinhamento_reuniao_2026-10-21.md) (pontos sem resposta) e §4 do [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) (pendências).
> Regra: nada aqui é resposta. "Recomendação" é a proposta da equipe técnica para discussão; a decisão é de quem está indicado em "Quem decide".

## 1. Meta de MAPE por KPI e horizontes

- **Contexto:** a reunião de 21/10 não fixou meta numérica de acurácia. As hipóteses serão comparadas por backtest, mas não há critério de aprovação.
- **Opções:**
  - (a) Meta única para os dois KPIs.
  - (b) Meta por KPI (KPI 1 consumo de amostras; KPI 2 vendas/faturamento) e por horizonte (ex.: 1, 3 e 6 meses).
  - (c) Definir a meta depois do primeiro backtest de referência (réplica do Forecast 27 e baselines).
- **Recomendação:** (b) com valor provisório pelo backtest de referência, ratificado pelo time. Sem meta, não há critério para escolher o modelo.
- **Quem decide:** Caio (cliente). Insumo: @cientista-dados.

## 2. Cadência semanal: obrigatória ou desejável?

- **Contexto:** a pergunta "semanal é requisito ou desejável?" segue aberta. A cadência define o custo de execução na F8.
- **Opções:**
  - (a) Semanal obrigatória.
  - (b) Semanal desejável, com fechamento mensal obrigatório.
  - (c) Mensal apenas, sem semanal.
- **Recomendação:** (b) no MVP. Reavaliar (a) quando o custo de CU por execução estiver medido.
- **Quem decide:** Caio.

## 3. Hierarquia matriz/filial do Zoho

- **Contexto:** o caso de referência são grupos com várias usinas (ex.: 8 usinas de um grupo). A tabela Zoho `accounts` traz `cnpj`, `id_protheus` e `erp_id` (ponte Zoho ↔ Protheus), mas não há confirmação de que a matriz/filial esteja modelada.
- **Opções:**
  - (a) Agrupar pelo CNPJ raiz (8 primeiros dígitos), se o dado confirmar.
  - (b) Agrupar por cadastro manual de grupos.
  - (c) Não agrupar: cada conta é uma unidade de previsão.
- **Recomendação:** (a) se o perfil de dados (T03) confirmar que o CNPJ raiz casa com os grupos. Caso contrário, (c) no MVP.
- **Quem decide:** Diego e Keli confirmam se o dado existe; Caio decide a regra de agrupamento.

## 4. Janela de CU na capacidade F8

- **Contexto:** a meta de custo é medida em CU na F8, e a janela define quando os pipelines rodam. A janela livre ainda não foi informada.
- **Opções:**
  - (a) Janela noturna fixa.
  - (b) Janela fixa em horário de baixo uso da capacidade, definida pela administração da F8.
  - (c) Execução sob demanda, sem janela.
- **Recomendação:** (a), depois de medir o CU real de uma execução de referência. Hoje não há medição.
- **Quem decide:** Caio, com quem administra a capacidade F8 (a confirmar).

## 5. Fórmula de março no Forecast 27

- **Contexto:** a réplica em Python reproduz a planilha de setembro a fevereiro ao centavo. Em março, a célula `C8 = B8 + E5/2 + F5/2 + E2/2` soma ½ dos novos de setembro: +R$ 100 mil no recorrente e +R$ 92 mil no total. Parece erro de fórmula, mas não foi confirmado.
- **Opções:**
  - (a) Replicar a planilha como está, para comparar com o histórico.
  - (b) Corrigir a fórmula, excluindo o termo de setembro.
  - (c) Replicar como referência, documentando a divergência, até a confirmação.
- **Recomendação:** (c). Não corrigir a regra por suposição; a comparação com o baseline fica registrada.
- **Quem decide:** Diego e Keli (regra de negócio). Caio, para o baseline.

## 6. Preservação do status manual (~9%)

- **Contexto:** cerca de 9% dos clientes ficam fora da regra do Forecast 27 por ajuste manual de status. Não está decidido se esse ajuste entra no modelo.
- **Opções:**
  - (a) Preservar como camada separada, com flag, para comparar com a regra pura.
  - (b) Preservar como override fixo na previsão.
  - (c) Descartar e usar só a regra.
- **Recomendação:** (a). Permite medir o efeito do ajuste manual no backtest sem contaminar a regra.
- **Quem decide:** Diego e Keli.

## 7. Destino da publicação: produção ou desenvolvimento

- **Contexto:** o único workspace com acesso é `O&L Global - Prod - DA` (produção). Publicar cria 3 notebooks `als_*` e grava em `Files/als_oilmodel/` do `LakehouseOel`. Também há bloqueio da porta 1433 na rede atual (ver [14](14_fase0_engenharia_reversa_e_base_de_codigo.md) §4).
- **Opções:**
  - (a) Publicar direto em produção.
  - (b) Desenvolver e validar em workspace/lakehouse de desenvolvimento (`lh_forecast`) e só depois promover.
  - (c) Rodar os notebooks dentro do Fabric sem publicar (`scripts/fabric_deploy.py` sem `--aplicar`).
- **Recomendação:** (b), com (c) para os testes enquanto a 1433 estiver bloqueada. Nenhuma publicação em produção sem confirmação explícita.
- **Quem decide:** Caio.
- **Resposta (Caio, 28/10/2026, por mensagem): decisão fechada.** Desenvolver em notebook, escolhendo o lakehouse; pode usar os lakehouses já existentes e criar apenas tabelas temporárias ou pré-consultas. Equivale à opção (c) ampliada: não há lakehouse novo (`lh_forecast`) nem tabela permanente. Registrada como D13 em [13](13_revisao_alinhamento_reuniao_2026-10-21.md). Cada publicação em produção continua exigindo confirmação explícita do usuário.
- **Pergunta residual (T26):** o modelo semântico DirectLake só lê tabelas Delta persistidas. O Caio autoriza tabelas `als_dev_*` descartáveis num lakehouse existente? Sem resposta, o semântico fica em modo Import sobre os arquivos de `Files/als_oilmodel/saida/`. Recomendação: seguir em Import e só pedir as tabelas se a medição de CU (T33/T35) mostrar ganho com DirectLake.

## 10. Clientes sem segmento: pauta com o comercial (T51, rascunho 02/12/2026)

- **Problema, em uma frase:** quase metade dos clientes não tem segmento no cadastro, e isso impede ler o consumo por segmento e o benchmark do potencial. Número, base local, 12 meses até set/2026 ([20](20_plano_checklist_caio_labs_e_sem_segmento.md) §4): 908 de 1.996 clientes (45,5%) e 17,1% das amostras (154,9 mil de 907,0 mil).
- **Concentração:** os 144 maiores sem segmento (100 amostras ou mais em 12 meses) somam 92,7% dessas amostras. Resolver essa lista é a forma mais rápida de chegar à meta.
- **Já resolvido pela planilha Customer Status (T48):** 63 dos 144 maiores têm sugestão de segmento. Com a planilha, o `sem_segmento` cai para 6,8% das amostras (61,7 mil).
- **Meta:** `sem_segmento` abaixo de **5% das amostras** em 12 meses. Hoje 6,8%, faltam cerca de 16 mil amostras a sair desse grupo.
- **Lista para o comercial:** `data/segmento/lista_para_zoho.xlsx` (arquivo local, fora do git, com nomes; não compartilhar fora do time). Uma linha por cliente, com causa provável e sugestão quando houver, e uma coluna para o segmento correto.
- **Perguntas ao negócio:**
  1. Aceitam herdar o segmento de outro cliente do mesmo grupo econômico quando o cliente não tem segmento? Recomendação: sim, marcado como `grupo`, só depois de conferido.
  2. Aceitam um segmento inferido pela frota de equipamentos (ex.: muito trator e colhedora sugere cana)? Recomendação: aceitar só como `inferido`, sem gravar no Zoho sem confirmação do comercial.
  3. Quem corrige o Zoho, e em quanto tempo? Recomendação: o time comercial da conta, com prazo de duas semanas para a lista dos 144.
  4. Os 63 com sugestão da planilha podem ser confirmados em lote? Recomendação: sim, após conferência amostral de 10 casos.
  5. Clientes que só existem no S360 (sem conta no Zoho): cadastrar no Zoho ou manter como "fora do Zoho" e tratar à parte? Recomendação: cadastrar os 59 maiores e deixar o restante fora do escopo da meta.
- **Quem decide:** Diego e Keli (comercial), com Caio para a regra de herança e de inferência.
- **Fora de escopo nesta pauta:** nenhum nome de cliente entra em documento versionado; a lista fica só no arquivo local acima.
- **Verificação (02/12/2026):** `python -m pytest` com `ALS_PASTA_DADOS` apontando para `data/` do checkout principal: 312 passed, 2 skipped. Nenhum código foi alterado nesta tarefa. Rascunho, nada enviado ao comercial.

## Resumo para decisão

| # | Tema | Quem decide | Bloqueia |
|---|---|---|---|
| 1 | Meta MAPE e horizontes | Caio | Backtest e escolha de modelo |
| 2 | Cadência semanal | Caio | Custo de CU (F8) |
| 3 | Hierarquia Zoho | Diego/Keli + Caio | Agrupamento de clientes |
| 4 | Janela de CU na F8 | Caio + admin da F8 | Agendamento de pipelines |
| 5 | Fórmula de março | Diego/Keli | Baseline do Forecast 27 |
| 6 | Status manual (~9%) | Diego/Keli | Regra final de receita |
| 7 | Destino da publicação | Caio | **Respondida em 28/10** (notebook em lakehouse existente, só temporárias). Resta a pergunta sobre `als_dev_*` (T26), que só afeta o DirectLake |

## 8. Rodada 0 (T71): mensagem ao Caio sobre o Data Agent e a automação

Rascunho de 18/11/2026, **não enviado** (o Rafael envia). Junta a T71 e o que falta da T55.

```text
Caio, para ligar os modelos ao Data Agent e deixar tudo rodando sozinho, preciso de 7 respostas:
1. Data Agent atual: quais fontes ele lê, quem usa, que perguntas recebe? Existe Copilot Studio ou Foundry na frente dele?
2. Tabelas als_fc_*: em qual lakehouse e schema? Guardo o histórico por data de corte ou só a última rodada?
3. Quem cria o semântico DirectLake sobre essas tabelas e adiciona as fontes ao Data Agent: você ou eu (com seu acesso)?
4. MLflow, User Data Functions e endpoint de modelo estão habilitados no tenant?
5. Atualização: com que frequência as tabelas bronze/silver de S360, Protheus e Zoho são carregadas (diária, horária)? Você consegue agendar os notebooks als_* (pipeline ou agenda do notebook)?
6. "Ordem de compra" (caso dos frascos do Diego): de qual tabela vem?
7. Pendências antigas: quais são os 2 semânticos e os 8 laboratórios principais (4 do Brasil)?
```

A pergunta 5 define o que dá para chamar de "near real time" (ver [25](25_plano_integracao_agente.md) §5): o realizado do mês só fica tão fresco quanto a carga da Silver.

## 9. Por que os clientes de fora do Brasil aparecem só pelo código (02/12/2026)

**Para explicar ao Caio na reunião.** Medido no `consumo_executivo.html` de 01/12 (`resultados_0112_1520`, 3.016 clientes, 888 mil amostras em 12 meses).

**Causa.** O nome do cliente nos relatórios vem só da razão social do **Zoho**. O cliente do S360 chega ao Zoho por `id_cigam` ou `codigo_legado` (`mapear_s360` em `src/features/base.py`), códigos do ERP do Brasil. O cliente do Chile, do México, da Tchéquia e da Turquia não tem esses códigos, ou tem códigos que não existem no Zoho. Ele fica sem ponte, vira `s360:<cliente_id>`, e o nome cai no próprio ID (`src/pipeline/dev.py`, `series_mensais`). O mesmo motivo deixa o cliente sem segmento (causa C1/S1 do [20](20_plano_checklist_caio_labs_e_sem_segmento.md)) e sem vendas (H7).

**O nome existe no S360 (medido em 02/12, por país, com a consulta de contagem):** `nome` está preenchido em 100% dos clientes de todos os países (Brasil 7.705; Tchéquia 1.274; Chile 1.134; México 219; Turquia 22; EUA 4). `razao_social` está vazia em Tchéquia, México, Turquia e EUA. A T137 usa `razao_social` e cai para `nome`. Antes o pipeline não lia nenhum dos dois. A `bronze_s360.cliente` tem `nome` e `razao_social` ([08 discovery](08_dicionario_de_dados_discovery.md); `razao_social` nula em 25% da tabela inteira). A leitura do cliente (`FONTES` em `dev.py`) traz só `id`, `id_cigam`, `codigo_legado`, `ativo`, `operacao_id` e `currency`. Não sabemos quanto desses campos está preenchido para os clientes de fora.

| País (laboratório) | Clientes só com código | Amostras 12m | Total do país |
|---|---:|---:|---:|
| Tchéquia | 731 | 17.952 | 731 clientes, todos sem nome |
| Chile | 152 `s360:` + 31 `zoho:` + 1 CNPJ | 13.631 | 432 clientes, 76,8 mil amostras |
| México | 105 | 7.584 | 105, todos sem nome |
| Turquia | 10 | 85 | 10, todos sem nome |
| EUA | 1 | 2 | 1 |
| Brasil (comparação) | 37 `s360:` + 59 `zoho:` + 3 `protheus:` | 15.966 | 1.737 clientes; com CNPJ, 100% com nome |

Do Brasil com CNPJ, nenhum fica sem nome. Dos 1.036 `s360:` da auditoria, 999 são de laboratórios de fora. O Chile é o único país com conta no Zoho para a maior parte dos clientes (277 contas `zoho:`, sem CNPJ). Por isso ele tem nome e os outros países não.

**Perguntas ao Caio.**
1. Os clientes de fora do Brasil têm cadastro em algum CRM/ERP (Zoho de outro país, outro sistema)? Se sim, qual tabela e qual chave liga ao S360?
2. Podemos usar o `nome`/`razao_social` do S360 como nome de exibição quando não houver Zoho (T137)? O segmento e as vendas continuam vazios para esses clientes.
   **Resposta (T137, 02/12/2026, implementado):** o cliente `s360:<id>` sem ponte mostra `razao_social`, senão `nome`, da `bronze_s360.cliente` (`COALESCE(NULLIF(TRIM(razao_social),''), NULLIF(TRIM(nome),''))`, coluna `nome_s360` em `v_als_src_cliente`). Só entra quando não há nome do Zoho; a chave continua o ID e os números não mudam (`tests/test_dev.py::test_t137_*`). Em `pendencias_cadastro.csv` ele sai de `so_id_cru` e entra em `s360_sem_ponte` como "NOME (sem cadastro no Zoho)", com o detalhe "sem ponte com o Zoho: ...". Sem nome no S360, continua o ID. Preenchimento medido em 02/12 (consulta do item 3, no Fabric): `nome` em 100% dos clientes de fora do Brasil. Falta só confirmar que o `nome` não é o próprio código (consulta de `nome_igual_ao_id`).
3. Consulta para medir o preenchimento (só leitura, sem nome de cliente na saída):

```sql
SELECT cl.operacao_id, COUNT(*) AS clientes,
       SUM(CASE WHEN NULLIF(TRIM(cl.razao_social), '') IS NOT NULL THEN 1 ELSE 0 END) AS com_razao_social,
       SUM(CASE WHEN NULLIF(TRIM(cl.nome), '') IS NOT NULL THEN 1 ELSE 0 END) AS com_nome
FROM bronze_s360.cliente cl
WHERE cl.id IN (SELECT DISTINCT cliente_id FROM bronze_s360.amostra
                WHERE COALESCE(data_coleta, data_entrada_laboratorio) >= add_months(current_date(), -12))
GROUP BY cl.operacao_id ORDER BY clientes DESC;
```
