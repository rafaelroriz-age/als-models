# Visão Geral do Projeto

## Resumo em uma linha

Construir um modelo de previsão para a área comercial, de **consumo de amostras** e de **faturamento (vendas) derivado do consumo**. O código roda em notebooks do Microsoft Fabric criados pelo Caio, com o código colado. As saídas ficam em arquivos e são lidas no relatório do notebook e num modelo semântico do Power BI em modo Import. Plano vigente: [06](06_plano_execucao.md) (reformulado em 12/11/2026).

## Os dois KPIs (em ordem de dependência)

| KPI | Definição | Referência |
|-----|-----------|------------|
| 1. Consumo de amostras | Volume de amostras (análises de óleo) que cada cliente/equipamento vai gerar em um período | Duas visões: Real e Potencial |
| 2. Vendas | Faturamento previsto (predict revenue), derivado do consumo. **Faturamento e EBIT são targets separados** | Idealmente semanal |

## Contexto de negócio

- **Consumo puxa a venda**: o pedido de compra nasce do consumo do equipamento (horas trabalhadas → necessidade de coleta de óleo). A direção quer projetar **pelo consumo**, não pela compra.
- **Limitação-chave**: a integração S360 é só de envio, sem retorno — não há feedback automático se a máquina foi vendida, parou ou mudou de área. O modelo infere pelo histórico do equipamento.
- **Volume**: ~5 milhões de amostras/ano; base no Power BI desde 2022. Cálculos ao vivo são pesados → mover a inteligência para modelo/pipeline.

## Lógica de negócio (ponto de partida)

O projeto não começa do zero: três planilhas já carregam a regra de negócio e servem de referência.

1. **Calculadora de amostras** — amostras/ano por tipo de equipamento, a partir de horas trabalhadas (horímetro), meses/ano e intervalo de coleta por compartimento.
2. **Customer Status 2026** — base de clientes (2.388; 1.479 ativos; 233 recorrentes), cruzando venda × amostra × equipamento × potencial.
3. **Forecast (Keli/Diego)** — receita mensal estimada por componente (recorrente, não recorrente ativa, churn, variável de mercado). Novos e reativados estão fora do escopo por ora.

## Arquitetura real (Azure / Microsoft Fabric, desde 12/11/2026)

```
S360 (LIMS, espelhado) ───────┐
ERP / Protheus (faturamento) ─┼─► LakehouseOel: bronze_/silver_ ─► notebook als_* ─► Files/als_oilmodel/saida/ ─► relatório na tela
Zoho CRM (oportunidades) ─────┘   (existentes, só leitura)          (temp views,       (parquet)                   semântico Import (Power BI)
                                                                     código colado)                                 dashboard HTML local
```

- **Ingestão:** já existe. S360, Protheus e Zoho estão em `bronze_*` e `silver_*` no `LakehouseOel`. O projeto só lê.
- **Ambiente:** só o workspace de **produção**. Nada de tabela permanente nem lakehouse novo (D13). O Rafael não tem licença: o Caio cria notebooks e semântico, e o código é colado a partir de `scripts/fabric_colar.py` (D15–D17).
- **Modelagem:** desenvolvida e testada localmente (`src/`, pytest), embutida nos notebooks `als_*`. A versão do modelo é o commit do git e a dos dados é o `versao_dados` do snapshot. MLflow está fora do plano (D25).
- **Entrega (decidida em 28/10, D13):** (a) relatório na tela do notebook mais dashboard HTML local, e (b) modelo semântico em Import, publicado pelo Caio. A API/MCP fica para a fase do agente.
- **FinOps:** capacidade F8 compartilhada com o agente. Usar ML clássico e medir o tempo por rodada. O CU vem do Caio.

## Forma do entregável

- **Modelo consumível pelo ambiente:** saídas em `Files/als_oilmodel/saida/` no contrato G4, lidas pelo semântico e pelo relatório. O notebook é o meio de execução, não o produto.
- Pipeline própria com pré e pós-processamento; joins (faturamento × amostras) por SQL em temp views.
- Transparência sobre ferramentas e metodologia.
