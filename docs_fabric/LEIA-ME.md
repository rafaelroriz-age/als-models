# ALS / LS — Forecast de Amostras e Vendas (Azure / Microsoft Fabric)

Engajamento de ciência de dados. Índice da documentação (novo escopo, ecossistema Azure).

> **Hierarquia de fontes:** `documentacao-tecnica.md` e a transcrição da reunião de 21/10/2026 são a referência; em caso de divergência vale o mais novo. Decisões e hipóteses: [13](13_revisao_alinhamento_reuniao_2026-10-21.md).

## Comece por aqui (plano reformulado em 12/11/2026)

1. [06 · Plano de execução](06_plano_execucao.md) §1–§9: por que o plano mudou, restrições L1–L9, como uma rodada funciona, arquitetura real, onde estamos e o plano por rodada.
2. [13 · Decisões](13_revisao_alinhamento_reuniao_2026-10-21.md) §1 (D13–D25) e §5 (perguntas abertas).
3. **[22 · Próximos passos da Rodada 2](22_proximos_passos_rodada_2.md)** (roteiro atual com os 2 notebooks); [18 · Passo a passo](18_passo_a_passo_rafael.md) para o detalhe de cada clique; [20](20_plano_checklist_caio_labs_e_sem_segmento.md) para segmento e laboratórios.
4. [BACKLOG](../BACKLOG.md): `python scripts/backlog.py next`.

**Históricos (não são plano):** [12](12_plano_trabalho_esboco.md) (Etapas 1–4 originais), o fim do [06](06_plano_execucao.md) (plano de 27/10), as §1–§3 do [09](09_conexao_e_consumo_fabric.md) (`lh_forecast`) e as partes de MCP do [07](07_integracao_mcp.md).

## Documentos

| Arquivo | Conteúdo |
|---------|----------|
| [00_escopo_original.md](00_escopo_original.md) | Escopo original convertido do PDF (fiel) |
| [01_visao_geral.md](01_visao_geral.md) | Resumo do projeto e arquitetura Fabric |
| [02_glossario.md](02_glossario.md) | Termos e implicações de modelagem |
| [03_requisitos.md](03_requisitos.md) | Requisitos funcionais e não funcionais |
| [04_notas_dados.md](04_notas_dados.md) | Fontes (S360, ERP, Zoho), chaves, qualidade |
| [05_criterios_sucesso.md](05_criterios_sucesso.md) | Avaliação: snapshot, reconstrução retroativa, MAPE |
| [06_plano_execucao.md](06_plano_execucao.md) | **Plano vigente (12/11)**: restrições, modelo de operação por rodada, arquitetura real, plano e riscos; histórico das fases e do FinOps no fim |
| [07_integracao_mcp.md](07_integracao_mcp.md) | Modelo semântico (T34/T35) e integração do agente via MCP (MCP fora do plano atual, D25) |
| [08_dicionario_de_dados.md](08_dicionario_de_dados.md) | Dicionário de dados (campos, fontes, chaves) |
| [08_dicionario_de_dados_discovery.md](08_dicionario_de_dados_discovery.md) | Schemas e colunas reais descobertos no Fabric |
| [09_conexao_e_consumo_fabric.md](09_conexao_e_consumo_fabric.md) | Execuções reais no Fabric (§0: números de cada rodada); topologia original com `lh_forecast` (§1–§3, histórico) |
| [10_estrutura_do_projeto.md](10_estrutura_do_projeto.md) | Estrutura, regras de negócio (RN), gateways, testes |
| [11_conexoes_fabric.md](11_conexoes_fabric.md) | Endpoints dos lakehouses |
| [12_plano_trabalho_esboco.md](12_plano_trabalho_esboco.md) | Histórico (desde 12/11): Etapas 1–4 originais, detalhes dos modelos (T10/T11) e status por data |
| [13_revisao_alinhamento_reuniao_2026-10-21.md](13_revisao_alinhamento_reuniao_2026-10-21.md) | Decisões, hipóteses por protótipo e descobertas por dados |
| [14_fase0_engenharia_reversa_e_base_de_codigo.md](14_fase0_engenharia_reversa_e_base_de_codigo.md) | Regras extraídas das planilhas, chaves entre fontes, base de código e como rodar |
| [15_matriz_cobertura.md](15_matriz_cobertura.md) | Matriz insumo × fonte da Etapa 1 (✅/⚠️/❌) com tabela real, granularidade e plano para cada lacuna (T04) |
| [16_decisao_modelos.md](16_decisao_modelos.md) | Modelo × critério, candidatos provisórios por problema, protocolo de avaliação e experimentos priorizados (T19) |
| [15_pauta_decisoes_time.md](15_pauta_decisoes_time.md) | Pauta para o time: 7 decisões pendentes, com opções, recomendação e quem decide (T23) |
| [17_plano_operacao_sem_licenca.md](17_plano_operacao_sem_licenca.md) | Fase 5c: sem licença própria no Fabric, o Caio cria os itens e o Rafael cola; extensão VS Code, cenários A/B/C, tarefas T37–T40, pedido ao Caio (05/11) |
| [19_leitura_dos_resultados_e_melhorias.md](19_leitura_dos_resultados_e_melhorias.md) | Leitura da 1ª execução no Fabric (11/11), plano de melhoria priorizado e como o relatório do notebook conta a história |
| [22_proximos_passos_rodada_2.md](22_proximos_passos_rodada_2.md) | 16/11: leitura dos resultados de 11/11 (export de 1.000 linhas, potencial vazio), uso dos 2 notebooks (Notebook_1 = pipeline, 2º = backtest), passos A–F da Rodada 2 e relatório em duas partes (laboratório × técnico, T57) |
| [23_resultados_rodada_2.md](23_resultados_rodada_2.md) | 17/11: resultados da Rodada 2 (diagnóstico, backtest segmento/cliente, pipeline com Theta/MM3), metas, problemas dos arquivos e Bloco J (T63–T68). Relatórios HTML técnico e executivo por `scripts/relatorio_rodada.py` |
| [20_plano_checklist_caio_labs_e_sem_segmento.md](20_plano_checklist_caio_labs_e_sem_segmento.md) | Fase 5d (12/11): checklist do Caio item por item, laboratórios do Brasil e de fora (Chile, México, Tchéquia, Turquia, 4 do Brasil) como dimensão, investigação do `sem_segmento` (funil de causas, fontes, meta) e linguagem didática; tarefas T48–T57 |
| [18_passo_a_passo_rafael.md](18_passo_a_passo_rafael.md) | Roteiro executável: extensão, diagnóstico de acesso, colar, rodar, baixar, conferir, dashboard, semântico com o Caio |
| [../BACKLOG.md](../BACKLOG.md) | Backlog executável: 68 tarefas (T01–T68; J = ajustes após a Rodada 2; Bloco F = Fases 5b/5c por colagem; G = KPI 1 no Fabric; H = segmento e laboratórios; I = KPI 2 e operação) com prompt copiável, dependências e ordem automática; gerador de lotes paralelos (`scripts/backlog.py`) |
| [../PROGRESSO.md](../PROGRESSO.md) | Status do backlog por bloco e próximo lote; gerado por `scripts/run_backlog.py status` |
| [../CELULAR.md](../CELULAR.md) | Guia curto para rodar pelo celular: comandos prontos e prompt de fechamento de lote |
| [../AUTOMATIZACAO.md](../AUTOMATIZACAO.md) | Manual do backlog automatizado: como iniciar, acompanhar, parar e consertar; regras e barreira de escrita no Fabric |
| `documentacao-tecnica.md` | Documentação técnica de origem (Icaro Guerra) |
| `Revisando KPIs e métricas…md` | Transcrição da reunião de validação de 21/10/2026 |
| `Apresentacao_Executiva_…v2.md/.pptx`, `Plano_Executivo_…v2.pdf` | Versão anterior à reunião de 21/10 (escopo, EBIT, % Achieved e entrega desatualizados; ver 13) |

## Fatos rápidos

- **Objetivo:** previsibilidade comercial — consumo de amostras (KPI 1) e vendas/faturamento derivado (KPI 2).
- **Ecossistema:** Azure / Microsoft Fabric (lakehouse OneLake, capacidade F8).
- **Entregável:** (a) relatório na tela do notebook + dashboard HTML local e (b) modelo semântico em Import, publicado pelo Caio (D13/D14). API/MCP fica para a fase do agente (D25).
- **Como roda (desde 05/11):** só o workspace de produção, leitura por SELECT, escrita só em `Files/als_oilmodel/`, sem tabela permanente e sem API. O Caio cria os notebooks; o código é colado a partir de `scripts/fabric_colar.py`. O trabalho é planejado em **rodadas** ([06](06_plano_execucao.md) §3, D24).
- **Ponto de partida:** 3 planilhas (Calculadora, Customer Status, Forecast) + dicionário de dados; medallion bronze/silver já existente no `LakehouseOel`.
- **Sucesso:** WAPE/MAPE por mês/segmento/cliente via snapshot mensal + reconstrução retroativa; gates G0–G5 em pytest; uma virada de mês operada pelo roteiro (T61).
- **Esforço restante (estimativa, 12/11):** ≈ 12–18 dias a 4–6 h/dia e 4–5 rodadas no Fabric; o prazo depende da agenda do Caio ([06](06_plano_execucao.md) §8).
