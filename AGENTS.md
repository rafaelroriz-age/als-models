# Agentes — ALS OilModel

Forecast de **consumo de amostras** (KPI 1, Real e Potencial) e de **vendas/faturamento** derivado do consumo (KPI 2), no Microsoft Fabric. TAT do laboratório está fora do escopo. **A entrega final são 4 relatórios HTML (técnico e executivo para cada KPI), gerados pelos notebooks a partir da Gold `ds_forecast` e atualizados diariamente** (D35, 24/11/2026; prazo qui 03/12/2026). **Desde 30/11 (D40) não há modelo semântico**: as medidas ficam em `src/serving/medidas.py` e nas tabelas `als_fc_medidas_*`, e as pipelines `als_pl_mensal`/`als_pl_diaria` agendam os notebooks ([31](docs_fabric/31_notebooks_sem_semantico_e_pipelines.md)). O Fabric Data Agent saiu do escopo. Fonte da verdade e índice: [docs_fabric/LEIA-ME.md](docs_fabric/LEIA-ME.md); comandos e mapa de onde achar cada coisa em [39](docs_fabric/39_comandos_e_mapa_da_documentacao.md); decisões em [13](docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md); **plano vigente** em [29](docs_fabric/29_plano_vigente_entrega_03-12.md) (D38: 3 notebooks, Gold `ds_forecast`, semânticos, SharePoint, agendamento, cronograma até 03/12, tarefas T93–T97); entregáveis no [26](docs_fabric/26_entrega_final_relatorios.md) §1–§3; referência técnica da Gold e dos modelos M1–M6 no [25](docs_fabric/25_plano_integracao_agente.md), com as restrições e a operação por rodada do [06](docs_fabric/06_plano_execucao.md) §1–§5 (o 12 é histórico).

## Papéis

Um papel é um chapéu, não um processo separado: quem executa a tarefa assume o papel e segue a regra de documentação abaixo.

| Papel | Invocação | Cuida de | Registra em |
|---|---|---|---|
| 🏗️ Engenheiro de Software | `@engenheiro-software` | `src/`, `scripts/`, testes, integração e deploy Fabric | [14](docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md) §3, [10](docs_fabric/10_estrutura_do_projeto.md) |
| 📊 Analista de Dados | `@analista-dados` | Exploração, qualidade, perfil das tabelas | [04](docs_fabric/04_notas_dados.md), [08 discovery](docs_fabric/08_dicionario_de_dados_discovery.md) |
| 🔬 Especialista em Dados | `@especialista-dados` | Features, regras de negócio (RN), % Achieved, recorrência | [10](docs_fabric/10_estrutura_do_projeto.md), [14](docs_fabric/14_fase0_engenharia_reversa_e_base_de_codigo.md) §1–2 |
| 🤖 Cientista de Dados | `@cientista-dados` | Modelos, backtest, métricas, MLflow | [05](docs_fabric/05_criterios_sucesso.md), [12](docs_fabric/12_plano_trabalho_esboco.md) etapa 3 |
| 🧠 Engenheiro de IA | `@engenheiro-ia` | Fabric Data Agent (semântico preparado para IA, pacote de configuração, G6), agente do CRM, relatórios em linguagem natural | [07](docs_fabric/07_integracao_mcp.md), [25](docs_fabric/25_plano_integracao_agente.md) |
| 📋 Organizador | `@organizador` | **Dono da documentação**: aplica a regra abaixo, mantém o LEIA-ME e a memória | todos |
| 👔 Gestor de Projetos | `@gestor-projetos` | Backlog, fases, riscos, status | [06](docs_fabric/06_plano_execucao.md), [12](docs_fabric/12_plano_trabalho_esboco.md) |

Fluxo típico: Analista → Especialista + Eng. Software → Cientista → Eng. IA. O Organizador fecha cada etapa.

## Regra de documentação (definição de pronto)

Toda descoberta ou implementação só está concluída depois de:

1. **Docs do papel** — atualizar o doc da coluna "Registra em" com o que mudou (fato, número, caminho de arquivo).
2. **Backlog** — status da tarefa no [BACKLOG.md](BACKLOG.md) (`python scripts/backlog.py set Txx done`), `[x]` no item de [06](docs_fabric/06_plano_execucao.md) (fases) e status em [12](docs_fabric/12_plano_trabalho_esboco.md); itens novos entram como `[ ]`. Em lote paralelo do BACKLOG, vale o "Fechamento de lote" descrito lá (o Organizador consolida 06/12/13).
3. **Decisões** — decisão fechada, hipótese nova ou descoberta por dados vai para [13](docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md) (§1, §2 ou §3); pergunta respondida sai do §5.
4. **Índice** — doc novo entra no [LEIA-ME](docs_fabric/LEIA-ME.md).
5. **Memória** — só fatos não óbvios pelo repositório (ambiente, restrições, preferências do usuário) vão para a memória do Claude.

Não reintroduzir TAT nem perguntas já resolvidas. Não publicar no workspace de produção do Fabric sem confirmação explícita.

Desenvolvimento no Fabric (Fase 5b, [13](docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md) D13): por notebook, em lakehouses existentes; o que persiste fica em `Files/als_oilmodel/saida/` e, desde 18/11 (D27), em tabelas Delta **só com prefixo `als_fc_*`** no lakehouse autorizado pelo Caio. Até a T71 confirmar por escrito lakehouse, schema e política, nada é gravado como tabela. Qualquer outra tabela permanente exige nova autorização.

Operação por colagem (Fase 5c, [13](docs_fabric/13_revisao_alinhamento_reuniao_2026-10-21.md) D15–D18, desde 05/11/2026): o Rafael não tem licença nem ambiente próprio no Fabric; o Caio cria notebooks e modelo semântico e o Rafael cola o código. Agentes **não publicam nem executam no Fabric por API**; geram o pacote com `python scripts/fabric_colar.py`, conferem a saída baixada com `python scripts/conferir_saida.py` e seguem [17](docs_fabric/17_plano_operacao_sem_licenca.md) e [18](docs_fabric/18_passo_a_passo_rafael.md).
