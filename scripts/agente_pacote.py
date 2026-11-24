"""T74 (E3 do doc 25): pacote de configuração do Fabric Data Agent, gerado do contrato, do semântico e das consultas.

    python scripts/agente_pacote.py                         # dist/agente/ com o schema como marcador <schema_gold>
    python scripts/agente_pacote.py --schema gold_als       # cópia com o nome real do schema (D31)
    python scripts/agente_pacote.py --validar data/serving  # roda cada consulta-exemplo no DuckDB sobre os parquet

Gera em dist/agente/ (fora do git):
  instrucoes_agente.md   papel, escopo, termos fixos e o que não responder (campo "Agent instructions")
  instrucoes_fontes.md   uma seção por fonte: semântico DirectLake e tabelas als_fc_* do lakehouse
  consultas_exemplo.json pergunta → SQL sobre <schema>.als_fc_* (campo "Example queries" da fonte lakehouse)
  glossario.md           termos do negócio usados nas respostas
  roteiro_caio.md        passo a passo para o Caio configurar o Data Agent
Não publica nada: o Caio cola no Data Agent (AGENTS.md, D15–D18 e D32).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from src.serving.consultas_agente import TABELAS, exemplos  # noqa: E402
from src.serving.contrato import CONTRATOS  # noqa: E402
from src.serving.gold import PREFIXO  # noqa: E402
from src.serving.gold_semantico import CONTRATOS_DIM, DERIVADAS_GOLD  # noqa: E402
from src.serving.semantico import linguagem  # noqa: E402

DESTINO = RAIZ / "dist" / "agente"
SCHEMA = "<schema_gold>"

PAPEL = """# Instruções do agente (Fabric Data Agent · ALS OilModel)

Você é o assistente de previsão da ALS. Responde, em português, perguntas do time comercial e da gestão sobre:
consumo de amostras de óleo (quanto cada cliente, segmento ou equipamento mandou e vai mandar), potencial e
% Achieved, alertas de queda, risco de churn, frascos, faturamento previsto (KPI 2) e a qualidade das previsões.

Fontes:
- Use o modelo semântico para totais, comparações e qualquer pergunta com "quanto", "por segmento" ou "por mês".
- Use a tabela {schema}.als_fc_resumo_cliente (fonte lakehouse) para perguntas sobre um cliente específico e para
  listas de clientes (maiores, em queda, em risco, abaixo do potencial).
- Nunca consulte tabelas fora de als_fc_*.

"""


def instrucoes_agente(schema: str) -> str:
    return PAPEL.format(schema=schema) + linguagem.INSTRUCOES_IA.replace(
        "Você responde sobre previsão de consumo de amostras (KPI 1) e de faturamento (KPI 2) da ALS.\n\n", "")


def instrucoes_fontes(schema: str) -> str:
    linhas = ["# Instruções por fonte", "",
              "## Fonte 1 · Modelo semântico `als_oilmodel` (DirectLake)", "",
              "- Medidas já filtram a rodada mais recente; não some colunas de quantil (p10, p90) entre linhas.",
              "- O nível (segmento, cliente, equipamento) vem do filtro em `dim_entidade[nivel]`; sem filtro, o total "
              "é por segmento.",
              "- Para um cliente, filtre `dim_cliente[cliente_nome]`; para um segmento, `dim_segmento[segmento]`; para "
              "um mês, `dim_periodo[ano_mes]`.", "",
              f"## Fonte 2 · Lakehouse, tabelas `{schema}.{PREFIXO}*`", "",
              "- Sempre filtre `data_corte = (SELECT MAX(data_corte) FROM <tabela>)`, salvo pedido de outra rodada.",
              "- `forecast_consumo`, `pct_achieved` e `alertas` empilham níveis: filtre `nivel` antes de somar.",
              "- Liga cliente entre tabelas por `cliente_id` (no nível cliente, `entidade_id` = `cliente_id`).",
              "- Colunas `*_chave` e `versao_modelo` são técnicas: não mostre ao usuário.", ""]
    for nome in TABELAS:
        k = CONTRATOS[nome]
        linhas += [f"### {schema}.{PREFIXO}{nome}", "", f"Grão: {k.granularidade}. Chave: {', '.join(k.chave)}.", "",
                   "| coluna | tipo | descrição |", "|---|---|---|"]
        linhas += [f"| `{c.nome}` | {c.tipo} | {c.descricao} |" for c in k.colunas]
        linhas += [f"| `{n}` | str | {d} (técnica) |" for n, d in DERIVADAS_GOLD.get(nome, ())]
        linhas.append("")
    for nome, k in CONTRATOS_DIM.items():
        linhas += [f"### {schema}.{PREFIXO}{nome}", "", f"{k.granularidade}. Chave: {', '.join(k.chave)}.", ""]
    return "\n".join(linhas)


def glossario() -> str:
    base = (RAIZ / "docs_fabric" / "02_glossario.md").read_text(encoding="utf-8").strip()
    extra = """
| Previsão (p50) | Cenário central da previsão: metade das vezes o realizado fica acima, metade abaixo. |
| Faixa p10–p90 | Faixa provável da previsão: 80% de chance de o realizado cair dentro dela. |
| Data de corte / rodada | Mês a partir do qual a previsão começa; a rodada mensal regrava a previsão com novo corte. |
| Queda | Mês com amostras mais de 20% abaixo da base (mesmo mês do ano anterior), em cliente com base de 50+. |
| Sem envio | Mês com até 1 amostra num cliente que costuma mandar 50+; checar atraso ou cadastro antes de tratar como perda. |
| Classe do cliente | Recorrência das amostras no corte: recorrente, não recorrente ativo, novo, reativado ou churn (parado há mais de 6 meses). |
| Risco de churn (M4) | Probabilidade de o cliente parar de mandar amostra nos próximos 3 meses (baixo < 20%, médio 20–50%, alto ≥ 50%). |
| Ação sugerida | Regra simples sobre o resumo do cliente: confirmar envio, contato comercial, reativar, retenção, oportunidade, acompanhar ou manter. |
| Laboratório principal | Laboratório que mais processou amostras do cliente nos últimos 12 meses. |
| Frascos (M6) | Estoque estimado de frascos no cliente e dias até acabar; aproximação até haver fonte de estoque. |
| WAPE | Erro da previsão: soma dos erros absolutos ÷ soma do realizado. Quanto menor, melhor. |
"""
    return base + "\n" + extra.strip() + "\n"


def roteiro(schema: str) -> str:
    return f"""# Roteiro do Caio: configurar o Data Agent da previsão (T74)

Pré-requisitos: schema Gold `{schema}` criado (D31), notebook `als_kpi_completo` rodado com `gravar_gold` ligado
(tabelas `{schema}.{PREFIXO}*`, inclusive as dimensões `{PREFIXO}dim_*`), e o modelo semântico DirectLake criado a
partir de `src/serving/semantico/als_consumo_directlake.SemanticModel/` e `als_vendas_directlake.SemanticModel/` (D32, D35).

1. No workspace, criar (ou abrir) o item **Data agent**.
2. **Fontes**: adicionar os modelos semânticos `als_consumo` e `als_vendas` e o lakehouse, marcando só as tabelas
   `{schema}.{PREFIXO}*`. Não adicionar Bronze, Silver nem a Gold do agente atual (doc 25 §2).
3. **Agent instructions**: colar `instrucoes_agente.md`.
4. Em cada fonte, **Data source instructions**: colar a seção correspondente de `instrucoes_fontes.md`.
5. Na fonte lakehouse, **Example queries**: cadastrar as perguntas e o SQL de `consultas_exemplo.json`
   (o schema já vem preenchido se o pacote foi gerado com `--schema`).
6. No modelo semântico, **Prep data for AI**: colar `src/serving/semantico/prep_ai/instrucoes_ia.md`, ajustar o
   esquema de IA conforme `esquema_ia.json` e criar as respostas verificadas de `respostas_verificadas.json`.
7. Testar 5 perguntas do `consultas_exemplo.json` no chat do agente e publicar o agente.
8. Avisar o Rafael para rodar o notebook de avaliação `als_54_avaliacao_agente` (G6, T75).

Permissões: o agente só lê `{PREFIXO}*` e o semântico; quem pode conversar com ele é decisão do Caio (doc 25 §8).
"""


def gerar(destino: Path, schema: str = SCHEMA) -> dict[str, Path]:
    destino.mkdir(parents=True, exist_ok=True)
    arquivos = {
        "instrucoes_agente.md": instrucoes_agente(schema),
        "instrucoes_fontes.md": instrucoes_fontes(schema),
        "consultas_exemplo.json": json.dumps(exemplos(schema), ensure_ascii=False, indent=2) + "\n",
        "glossario.md": glossario(),
        "roteiro_caio.md": roteiro(schema),
    }
    out = {}
    for nome, texto in arquivos.items():
        p = destino / nome
        p.write_text(texto, encoding="utf-8", newline="\n")
        out[nome] = p
    return out


def tabelas_locais(pasta: Path) -> dict:
    """Saídas do contrato em `pasta` (+ chaves e dimensões da Gold); tabela ausente vira vazia com as colunas."""
    import pandas as pd

    from src.serving.gold_semantico import preparar
    saidas = {}
    for nome in TABELAS:
        arq = pasta / CONTRATOS[nome].arquivo
        saidas[nome] = (pd.read_parquet(arq) if arq.exists()
                        else pd.DataFrame({c: pd.Series(dtype="object") for c in CONTRATOS[nome].nomes()}))
    return preparar(saidas)


def validar(pasta: Path) -> list[dict]:
    """Roda cada consulta-exemplo no DuckDB (em memória, local) sobre os parquet do contrato em `pasta`. O nome
    `<schema>.als_fc_<t>` vira o DataFrame registrado `gold__als_fc_<t>`: nenhum objeto é criado.
    Devolve [{pergunta, ok, linhas, erro}]."""
    import duckdb
    con = duckdb.connect()
    for nome, df in tabelas_locais(pasta).items():
        con.register(f"gold__{PREFIXO}{nome}", df)
    res = []
    for e in exemplos("gold"):
        sql = e["sql"].replace(f"gold.{PREFIXO}", f"gold__{PREFIXO}")
        try:
            n = len(con.execute(sql).fetchall())
            res.append({"pergunta": e["pergunta"], "ok": True, "linhas": n, "erro": ""})
        except Exception as erro:  # noqa: BLE001 - o relatório mostra qual consulta quebrou
            res.append({"pergunta": e["pergunta"], "ok": False, "linhas": 0, "erro": str(erro)[:200]})
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--schema", default=SCHEMA)
    ap.add_argument("--saida", type=Path, default=DESTINO)
    ap.add_argument("--validar", type=Path, help="pasta com os parquet do contrato (ex.: data/serving)")
    a = ap.parse_args(argv)
    for p in gerar(a.saida, a.schema).values():
        print(p)
    if a.validar:
        res = validar(a.validar)
        for r in res:
            print(f"{'ok ' if r['ok'] else 'ERRO'} {r['linhas']:>6}  {r['pergunta']}  {r['erro']}")
        return 0 if all(r["ok"] for r in res) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
