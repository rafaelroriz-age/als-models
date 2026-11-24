# 21 · Guia para o time: como ler a previsão de amostras

> Para quem não é de dados. Uma página. Termos fixos do [20](20_plano_checklist_caio_labs_e_sem_segmento.md) §5. Números de exemplo da base local (12 meses até set/2026); os do relatório mudam a cada mês.

## 1. O que o projeto entrega

- Uma **previsão** de quantas amostras cada cliente vai mandar nos próximos meses.
- O **potencial**: quantas amostras a frota do cliente comportaria num ano.
- **Alertas** de clientes que estão mandando menos.
- Uma linha por cliente com uma **ação sugerida** e uma frase que explica o porquê.
- Tudo isso alimenta o agente de perguntas do Fabric (pergunte "como está o cliente X?").

**O que fazer com isso:** use a previsão para planejar o laboratório e o potencial e os alertas para planejar visitas comerciais.

## 2. Como ler cada número

| Termo | O que é | Como ler (com comparação) |
|---|---|---|
| **Consumo real** | Amostras analisadas no mês | 907 mil em 12 meses, contra cerca de 6% a mais nos 12 anteriores |
| **Previsão** e **faixa** | O número do meio (p50) é o mais provável; a faixa (p10 a p90) é onde o real deve cair | "198 mil nos próximos 3 meses" é o p50, contra o mesmo período do ano anterior; quanto mais larga a faixa, menor a certeza |
| **Potencial** | O que a frota ativa comportaria por ano | 1,08 milhão de amostras/ano, contra 907 mil feitas |
| **% Achieved** | Consumo real ÷ potencial | 84%: de cada 100 amostras possíveis, fazemos 84 |
| **Alerta** | Queda de mais de 20% contra o mesmo mês do ano anterior | 154 clientes no último corte, de cerca de 2 mil ativos |
| **Ação sugerida** | A primeira regra que vale para o cliente | sem envio → queda → parado → risco de parar → abaixo de 50% do potencial → previsão abaixo do ano anterior → manter acompanhamento |
| **Laboratório** | Onde a amostra foi analisada | Hoje aparece pelo código; nome e país entram na próxima etapa |

**O que fazer com isso:** leia sempre o número junto da comparação. Um número sozinho não diz se é bom ou ruim.

## 3. O que o projeto **não** mostra

- Prazo de laboratório (tempo de resposta): está fora do escopo.
- Cliente novo que ainda não mandou amostra: não tem histórico para prever.
- Motivo de uma queda: o alerta aponta quem caiu, a conversa com o cliente explica por quê.
- Faturamento em detalhe por cliente: o KPI de vendas mostra só totais e médias (R$ por amostra, por exemplo R$ 127).

**O que fazer com isso:** use o alerta como pauta de ligação, não como conclusão.

## 4. Perguntas frequentes

**Por que a previsão repete o ano passado?** A régua atual usa o mesmo mês do ano anterior. Os modelos novos só entram quando erram menos que essa régua no teste com o passado. Se o ano caiu 6%, a previsão tende a ficar acima do real.

**O que é "sem segmento"?** É o cliente sem segmento no cadastro comercial. Hoje são 908 de 1.996 clientes (45%), mas só 17% das amostras. Os 144 maiores concentram 93% desse volume. Usando a planilha Customer Status como segunda fonte, cai para 7% das amostras, contra a meta de 5%.

**Por que "N/A" no cadastro?** Na maioria dos casos que a planilha confirma, "N/A" quer dizer "Services and Consulting". Isso é correção de cadastro, não de modelo.

**Por que aparece um laboratório do Chile (ou México, Tchéquia, Turquia)?** A amostra de alguns clientes é analisada fora do Brasil. O laboratório só mostra onde a amostra foi processada. Cliente de fora pode não ter cadastro comercial e cair em "sem segmento".

**Por que o % Achieved passa de 100%?** A frota cadastrada é menor que a real. O cliente manda mais amostras do que a frota conhecida comportaria.

**O que fazer com isso:** se uma resposta não bater com o que você sabe do cliente, avise: quase sempre é cadastro, e o cadastro é corrigido na origem.

## 5. Onde ler no relatório

O relatório do notebook começa com uma caixa **Como ler** de 5 linhas: previsão e faixa, potencial e % Achieved, alerta, sem segmento e a tabela por cliente. Cada linha traz o número do mês ao lado de uma comparação. Depois vêm o resumo, o total mês a mês, segmentos, clientes e alertas.

**O que fazer com isso:** comece pela caixa. Se ela levantar uma dúvida, desça até a seção do mesmo tema.
