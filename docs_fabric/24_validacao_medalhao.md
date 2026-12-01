# 24 · Validação das tabelas para o medalhão (auditoria do Luis, 17/11/2026)

> Como cada tabela que o projeto produz é validada e em que camada do medalhão ela entraria. A camada é **proposta**: quem decide é o engenheiro de dados (Luis), que audita. Hoje nada vira tabela (D13/D25): as saídas continuam parquet em `Files/als_oilmodel/saida/` e temp views `v_als_*`. Aqui só agregados; o pacote com exemplos fica em `data/` (fora do git, L8).

## 1. Como gerar o pacote de auditoria

```text
python scripts/auditar_resultados.py                       # lê data/resultados/
python scripts/auditar_resultados.py --anonimizar          # troca entidade_nome por hash, para enviar fora da empresa
```

Grava em `data/resultados/auditoria/`:

| Arquivo | Para quê |
|---|---|
| `auditoria.html` | Página autônoma para o Luis: arquitetura proposta, como cada tabela é validada, gates do Fabric sobre os dados completos, achados, catálogo e uma ficha por tabela (camada, grão, chave, origem no código, esquema Delta proposto, checagens, 5 linhas de exemplo e um quadro "decisão do engenheiro de dados") |
| `auditoria.json` | Tudo o que está na página, em JSON |
| `checagens.csv` | Uma linha por checagem: arquivo, gate, checagem, alvo, status, detalhe |

Código: `src/serving/auditoria.py` (catálogo e checagens, pandas puro), `src/serving/auditoria_html.py` (página), `src/serving/contrato_backtest.py` (contratos dos artefatos do backtest). Testes: `tests/test_auditoria.py`. Código de saída 0 se nenhuma checagem G4 falhar.

## 2. Camadas propostas

| Camada proposta | Tabelas | Por quê |
|---|---|---|
| Bronze/Silver existentes (só leitura) | `bronze_s360.*`, `silver_zoho.*`, `silver_protheus.*` | Fonte. O projeto só lê (D7) |
| Silver do projeto | base agregada `v_als_*` (temp view, não exportada); `previsoes` do backtest | Grão fino, reprocessável, insumo das métricas; não vai ao semântico |
| Gold · fatos de consumo | `forecast_consumo`, `pct_achieved`, `alertas` (`forecast_vendas` quando existir) | Contrato G4; alimentam o semântico (T35) e o relatório |
| Gold · qualidade do modelo | `backtest_metricas`, `calibracao`, `g3_contrato`, `resumo_g3`, `vencedores` | Decidem qual modelo é publicado e com qual faixa |
| Fora do medalhão · diagnóstico | `tabela` (= `backtest_metricas` sem kpi/corte/versão), `cobertura_calibrada`, `erro_por_cliente/mes/segmento`, `completude`, `falso_positivo_alertas` | Leitura pontual da rodada, derivável das acima |
| Fora do medalhão · relatório | `diag.json`, `relatorio_dev.json`, `relatorio_views.json`, `vencedores.json`, HTMLs | Execução do notebook, não é tabela |
| Obsoleta (v1) | `consumo_als`, `potencial_alcancado`, `alertas_als` | Substituídas pelas v2 da Rodada 2 |

## 3. Como cada tabela é validada

| Gate | O que confere | Bloqueia? |
|---|---|---|
| **EXP** | Integridade da exportação: tabela truncada (1.000 linhas ou menos que a contagem real do `relatorio_dev.json`), arquivo idêntico a outro, colunas esperadas, booleano exportado como 1/vazio | Não (falha aqui = reexportar) |
| **G4** | Contrato: colunas, tipos, nulos, domínio, chave única, não negativos, p10 ≤ p50 ≤ p90, regras de negócio. Saídas do pipeline em `contrato.py`; artefatos do backtest em `contrato_backtest.py` (ganho = 1 − wape ÷ baseline, `bate`, `passa_g3`, faixa contém `yhat`, `q_lo ≤ q_hi`) | **Sim** |
| **G5** | Cobertura da faixa p10–p90 ≈ 80% ± 10 pp, bruta (`backtest_metricas`) e calibrada (`cobertura_calibrada`) | Aviso |
| **XT** | Entre tabelas: entidades de `pct_achieved` e clientes de `alertas` contidos no `forecast_consumo`; `versao_modelo` aponta para os `vencedores`; `resumo_g3` recalculado do `g3_contrato`; vencedor é o baseline ou passa o G3; `tabela` = `backtest_metricas`; Σ segmentos = Σ clientes; v1 × v2 | Não (inconclusivo em amostra truncada) |
| **DIAG** | Regras internas dos diagnósticos: completude crescente em [0,1]; taxa de falso positivo = recuperaram ÷ alertas | Não |
| **MED** | Prontidão para Delta: nomes snake_case, esquema declarado em contrato, chave primária, colunas de linhagem (`data_corte`, `versao_modelo`), partição candidata, colunas todas nulas, rótulos quase duplicados | Não (é a pauta do Luis) |

Status: **ok**, **falha**, **aviso** (decisão, não bloqueia) e **inconclusivo** (a amostra não permite concluir; refazer no Fabric com a tabela completa).

## 4. Resultado sobre `data/resultados/` (Rodada 2, 17/11)

**Contrato aprovado.** 373 checagens G4 passam nos arquivos locais. No Fabric, sobre as tabelas completas (`forecast_consumo` 3.731.400 linhas, `pct_achieved` 168.972, `alertas` 154, `backtest_metricas` 1.980), passaram 137 de 138 checagens. A única falha foi o G5.

| Gate | ok | aviso | falha | inconclusivo |
|---|---|---|---|---|
| EXP | 18 | 9 | 3 | 0 |
| G4 | 373 | 0 | 0 | 0 |
| G5 | 0 | 2 | 0 | 0 |
| XT | 6 | 3 | 0 | 3 |
| DIAG | 2 | 0 | 0 | 0 |
| MED | 40 | 14 | 0 | 0 |

O que precisa de ação:

1. **Exportação (EXP).** Sete CSVs têm 1.000 linhas e são amostra: no Fabric, `forecast_consumo` tem 3,7 mi de linhas e `backtest_metricas` tem 1.980. O `erro_por_mes.csv` é idêntico ao `erro_por_cliente.csv` e vem sem `nivel` e `periodo`, então foi exportada a célula errada. `bate` e `passa_g3` chegaram como 1/vazio. As checagens entre tabelas que dependem da tabela completa ficam **inconclusivas**: contenção de chaves e Σ segmentos = Σ clientes.
2. **Calibração (G5).** A cobertura bruta fica a mais de 10 pp de 80% em 87 de 202 linhas da amostra (233 de 396 no Fabric). Já a calibrada fica fora em 6 de 12 recortes, todos no nível cliente (≈ 93%; ver T66).
3. **Linhagem (MED).** `alertas`, `previsoes`, `calibracao`, `g3_contrato`, `resumo_g3` e `vencedores` não têm `data_corte` nem `versao_modelo`. `pct_achieved` não tem `versao_modelo`. Sem essas colunas, rodadas diferentes não cabem numa mesma tabela Delta.
4. **Rótulos (MED).** Há segmentos com grafia duplicada: `Mid Stream` × `Mid-stream` e `Extraction Up Stream` × `Extraction (Up-stream)`. O lugar de padronizar é a Silver, antes da Gold (T68).
5. **Consistência (XT), ok.** A `versao_modelo` do forecast v2 aponta para os vencedores (cliente MM3, segmento Theta). O `resumo_g3` recalculado bate com o exportado. A `tabela` bate com o `backtest_metricas` nas 1.000 chaves em comum (`TODOS` = `todos`). Entre v1 e v2 o `realizado` mudou em 6 de 1.000 linhas cliente×mês e o `realizado_12m` mudou em 131. Isso é dado vivo: o lançamento do mês chega com atraso (ver `completude`).

## 5. Perguntas para o Luis

1. As camadas do §2 estão certas? Em particular: `previsoes` do backtest fica na Silver ou na Gold? A qualidade do modelo vira Gold ou um schema de monitoramento à parte?
2. Gold por rodada: `append` particionado por `data_corte` com `replaceWhere` (regravar o mesmo corte substitui) ou `overwrite` só da última rodada?
3. Linhagem mínima exigida: `data_corte` + `versao_modelo` (git + hash dos dados) bastam, ou é preciso `run_id` e data de carga?
4. Onde padronizar segmento (grafias e `sem_segmento`): na Silver do projeto ou pedir a correção na fonte (Zoho)?
5. Os gates (G4 bloqueante; EXP, XT e MED como aviso) atendem ao padrão de qualidade do lakehouse, ou alguma checagem precisa bloquear a carga?

## 6. Próximos passos

- ~~**T70**~~ feito (24/11): ver §7. Roda na próxima rodada, junto com o resto (L6).
- Reexportar `erro_por_mes` (já previsto no [23](23_resultados_rodada_2.md) §8).
- Depois da resposta do Luis: incluir `data_corte` e `versao_modelo` nas tabelas que não têm, e ligar a persistência à T56, se o Caio autorizar.

## 7. Auditoria no próprio notebook (T70, 24/11/2026)

A última etapa do `als_kpi_completo` (Etapa 4, `notebooks/relatorio/auditoria_saidas.py`) chama `auditoria.auditar_saida(Files/als_oilmodel/saida/)`:

- `ler_pasta` lê, além de CSV, todos os **parquet** de `saida/` e de `saida/backtest/`, inteiros e sem limite de linhas. `PARQUET_NO_CATALOGO` traduz os nomes para o catálogo: `forecast_consumo.parquet` → `forecast_consumo_v2.csv`, `pct_achieved` → `potencial_alcancado_v2`, `alertas` → `alertas_v2`, `backtest_metricas` → `back_metricas`, `backtest/g3` → `g3_contrato`. Os outros mantêm o nome, com `.csv` no lugar de `.parquet`. A ficha mostra de onde cada tabela foi lida (`lido de`).
- Ficam fora: checkpoints (nome começando com `_`, por exemplo `_prev_*.parquet`) e a própria `auditoria.html`. Quando o mesmo nome existe nas duas pastas, vale o de `saida/` (caso de `backtest_metricas` e `completude`).
- Parquet lido inteiro conta como tabela completa. O `relatorio_dev.json` gravado pelo `dev.gravar` (formato `{gravadas, reprovadas, gates}`) dá as linhas reais e os gates. Com isso as checagens **XT deixam de ser inconclusivas**: contenção de chaves e Σ segmentos = Σ clientes. A impressão digital para achar arquivo duplicado passou a usar `hash_pandas_object`, porque serializar 3,7 mi de linhas em CSV não cabe no Fabric.
- O catálogo ganhou **`resumo_cliente`** (Gold · fato, contrato T72, com a checagem XT de clientes contidos no `forecast_consumo`) e `forecast_vendas`. Também entraram `erro_snapshots` e `mix_laboratorio` (diagnóstico), `relatorio.md` e `relatorio_backtest.md`.
- A célula mostra a página com `displayHTML`, imprime o resumo por gate e grava só `saida/auditoria.html`. Nenhuma tabela.
- Teste local com os parquet de `data/serving/` (forecast 247.920 linhas, `resumo_cliente` 5.629): G4 180 ok; XT 5 ok e nenhum inconclusivo; EXP 4 ok; MED 19 ok e 8 avisos de linhagem e rótulo.
- Testes: `tests/test_auditoria.py` (3 novos: leitura de parquet e backtest, nada inconclusivo, grava só o HTML) e `tests/test_fabric_colar.py::test_auditoria_e_a_celula_final_do_kpi_completo`.

**T109 (01/12/2026, D40):** os textos da auditoria deixaram de citar o modelo semântico e o "nada disso é tabela". A auditoria agora diz que as saídas de contrato são as tabelas `als_fc_*` do `ds_forecast` (D27, D38) e que as medidas ficam em `als_fc_medidas_*` (D40). Os textos estão em `src/serving/auditoria.py` (docstring, `CAMADAS`, papel do `backtest_metricas`) e `auditoria_html.py` (rodapé das camadas). Teste de regressão: `tests/test_auditoria.py::test_t109_textos_sem_semantico_e_com_a_gold`.
