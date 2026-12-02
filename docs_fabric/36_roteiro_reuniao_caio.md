# Roteiro da reunião com o Caio (02/12/2026)

Folha para usar ao vivo. Números da rodada de 01/12 (`data/resultados/resultados_0112_1949`). **A confirmar** = depende da rodada nova. Detalhe: [35](35_preparacao_reuniao_entrega.md).

## 1. Abertura (o que falar em 30 segundos)

> "A rodada de 01/12 rodou, mas a auditoria achou previsões infladas, números diferentes entre técnico e executivo e clientes sem nome ou sem laboratório. Já corrigimos parte; o resto está em andamento. Nada disso aparece no Fabric até uma rodada nova. Preciso de cinco decisões e de uma data para essa rodada."

## 2. Problemas: o que dizer de cada um

| # | O que dizer | Situação |
|---|---|---|
| 1 | **Previsão de dez–fev alta demais:** 234,9 mil amostras, contra 169–186 mil nos últimos 3 anos. Falta o efeito das estações. | T127 em andamento |
| 2 | **Novembro incompleto inflava a previsão** (~102 mil entravam no modelo; teto é 81,6 mil). | Corrigido (T126) |
| 3 | **Técnico e executivo com números diferentes** (+3,9% × +26,1%; 903,9 × 889,5 mil). Vamos usar uma só janela de 12 meses nos dois. | T128 em andamento |
| 4 | **Clientes sem nome** (ver §3). | Nome do S360 já entra (T137) |
| 5 | **Vendas sem laboratório e sem país: 14–15% da previsão** (R$ 906 mil/mês) some ao filtrar (ver §3). | Proposta T138 |
| 6 | **Vendas −6,9% em 12 meses** vem da regra que deixa clientes novos fora, não de queda real. | T129 em andamento |
| 7 | **Ações sugeridas erradas** (Raízen como "Manter"; Cosan zerada como ativa). | Corrigido (T130) |
| 8 | **Faixa de previsão estreita:** o real caiu dentro em 53–55% das vezes, contra 80% esperados. | T132 na fila |
| 9 | **Tabelas de datas diferentes misturadas.** | Corrigido (T131) |
| 10 | **Linguagem difícil** nos executivos. | T136 na fila |

## 3. Faltas de nome, laboratório e relações: como explicar

**A frase-chave:** *"O dado existe; o que falta é a ligação entre os sistemas."* São três sistemas: **S360** (laboratório: amostras), **Zoho** (CRM: nome e segmento) e **Protheus** (ERP: faturamento). O cliente só fica completo quando as três pontas se ligam.

**Como as tabelas se ligam hoje**

```
Amostra (S360) ──laboratorio_id──> Laboratório ──operacao_id──> País
     │
  cliente_id
     │
Cliente S360 ──id_cigam / codigo_legado──> Conta Zoho (nome, segmento) ──> Protheus (faturamento)
```

A ponte S360 → Zoho usa códigos do ERP do **Brasil**. Cliente de fora do Brasil quase nunca tem esses códigos, então não liga.

### Por que falta nome

- **Causa:** o nome vinha só do Zoho. Sem ponte, o cliente aparecia como `s360:<código>`.
- **Tamanho:** 1.036 clientes (37,6 mil amostras em 12 meses); 999 de fora do Brasil (Tchéquia 731, Chile 152, México 105, Turquia 10).
- **Já resolvido (T137):** o nome agora vem do próprio S360 (`nome` preenchido em 100%, medido hoje). Os números não mudam.
- **O que continua faltando para eles:** segmento e vendas, porque esses dois só existem no Zoho/Protheus.

### Por que falta laboratório (principalmente em vendas)

- **Causa:** o laboratório do cliente é tirado **só das amostras** (`amostra.laboratorio_id`). Duas situações deixam o cliente sem laboratório:
  1. **Cliente de vendas sem ponte com o S360** (só no Zoho/Protheus): não há amostra ligada, logo não há laboratório nem país.
  2. **Amostra que ainda não entrou no laboratório:** ~22% das amostras da origem têm `laboratorio_id` vazio (todas sem data de entrada).
- **Tamanho:** em vendas, 14% da previsão sem país e 15% sem laboratório (R$ 906 mil/mês). No consumo, 20 clientes "sem laboratório".
- **Dá para puxar de outras tabelas** (T138, ordem de confiança; **código pronto, ainda não medido no Fabric**, ver [04](04_notas_dados.md)):

| Ordem | De onde | Ligação | Traz |
|---|---|---|---|
| 1 | `bronze_s360.recebimento_amostra` | `recebimento_amostra_amostra.amostra_id` → `laboratorio_id` do recebimento | laboratório da amostra sem laboratório |
| 2 | Amostras do próprio cliente | laboratório mais usado do cliente em qualquer período | laboratório do cliente |
| 3 | `bronze_s360.cliente.operacao_id` | cliente → operação | país (não laboratório) |
| 4 | `bronze_zoho.accounts` | `billing_country` / `cod_pais_totvs` | país de cliente só do Zoho |
| 5 | `bronze_protheus` (notas de saída) | `filial` da nota → laboratório | laboratório de cliente só do Protheus; **precisa da tabela filial → laboratório** |
| 6 | `bronze_s360.usuario` | `laboratorio_padrao_id` | só se houver ligação usuário → cliente (a verificar) |

O que vier por essas tabelas fica marcado como **inferido** no relatório, separado do laboratório medido pela amostra.

### Se perguntarem…

- *"Por que não corrige no código?"* O nome já corrigimos. Segmento e vendas de fora do Brasil não existem em nenhuma tabela ligada; só o cadastro resolve.
- *"Por que o filtro some com dinheiro?"* Porque 14–15% do faturamento previsto não tem país/laboratório. Com a T138 a maior parte ganha um valor inferido; o resto aparece como "sem laboratório".
- *"Os totais estão errados?"* Não. Sem filtro, o total está completo; a falta só aparece ao filtrar por país ou laboratório.

## 4. Decisões que preciso do Caio

1. **Laboratório inferido:** podemos usar as tabelas do §3 (recebimento, operação do cliente, país do Zoho, filial do Protheus) marcando como "inferido"?
2. **Filial → laboratório:** existe uma tabela ou lista que diga qual filial do Protheus corresponde a qual laboratório?
3. **Cadastro de fora do Brasil:** existe outro Zoho/ERP para Chile, México, Tchéquia e Turquia? Qual chave liga ao S360? Se não, quem cadastra?
4. **Meta de erro** por KPI e prazo ([15](15_pauta_decisoes_time.md) §1) e **destino da publicação**: produção ou desenvolvimento ([15](15_pauta_decisoes_time.md) §7).
5. **Rodada nova:** quem roda (teste com o passado → mensal → diário, mesmo corte) e em que data.

## 5. Fica para depois

T133 (definições do consumo), T134 (referências externas), cadência semanal, matriz/filial, upload em `Files/` (T62).

Índice: [LEIA-ME](LEIA-ME.md).
