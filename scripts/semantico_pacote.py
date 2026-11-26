"""D35: pacote para o Caio criar os dois semânticos (`als_consumo` e `als_vendas`) sem tentativa e erro.

    python scripts/semantico_pacote.py                                  # dist/semantico/ com o schema ds_forecast (D38)
    python scripts/semantico_pacote.py --schema gold_als                # cópia com o nome real do schema (D31)
    python scripts/semantico_pacote.py --schema gold_als --endpoint <endpoint SQL> --lakehouse-id <id>

Gera em dist/semantico/ (fora do git: leva schema, endpoint e id do lakehouse):
  als_consumo_directlake.SemanticModel/, als_vendas_directlake.SemanticModel/   TMDL principal, schema preenchido
  als_consumo.SemanticModel/, als_vendas.SemanticModel/                         TMDL Import (contingência, parquet de Files/)
  prep_ai/<modelo>/            instruções de IA, respostas verificadas e esquema de IA
  verificar_gold.py            célula só de leitura: confere que TODAS as tabelas Gold de cada modelo existem, com as colunas certas
  conferencia_dax.md           uma consulta DAX por medida-chave e o SELECT da Gold que deve dar o mesmo número
  roteiro_caio.md              passo a passo (ordem fixa: Gold, verificação, item, reframe, conferência)
Não publica nada: o Caio cria os itens e cola a célula (AGENTS.md, D15–D18 e D32).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from src.serving.contrato import contrato  # noqa: E402
from src.serving.gold import PREFIXO  # noqa: E402
from src.serving.semantico import gerar as gs  # noqa: E402

DESTINO = RAIZ / "dist" / "semantico"
SCHEMA = "ds_forecast"   # D38: schema da Gold no LakehouseOel

# coluna que diz qual é a rodada mais recente de cada tabela (None = retrato da última gravação)
RODADA = {"forecast_consumo": "data_corte", "pct_achieved": "data_corte", "resumo_cliente": "data_corte",
          "cenarios": "data_corte", "backtest_metricas": "data_corte", "forecast_vendas": "data_corte",
          "vendas_mensal": "data_corte", "vendas_parametros": "data_corte", "vendas_classes": "data_corte",
          "acompanhamento_diario": "data_leitura"}

# medida-chave → (DAX da medida, SELECT de conferência na Gold, com {s} = schema); o número tem de ser igual
CONFERENCIAS = {
    "consumo": (
        ("Clientes no resumo", "[Clientes no resumo]",
         "SELECT COUNT(*) FROM {s}.als_fc_resumo_cliente WHERE data_corte = (SELECT MAX(data_corte) FROM {s}.als_fc_resumo_cliente)"),
        ("Previsão 3 meses (clientes)", "[Previsão 3 meses (clientes)]",
         "SELECT SUM(prev_3m_p50) FROM {s}.als_fc_resumo_cliente WHERE data_corte = (SELECT MAX(data_corte) FROM {s}.als_fc_resumo_cliente)"),
        ("Realizado 12m (clientes)", "[Realizado 12m (clientes)]",
         "SELECT SUM(realizado_12m) FROM {s}.als_fc_resumo_cliente WHERE data_corte = (SELECT MAX(data_corte) FROM {s}.als_fc_resumo_cliente)"),
        ("Alertas de queda", "[Alertas de queda]",
         "SELECT COUNT(*) FROM {s}.als_fc_alertas WHERE tipo = 'queda'"),
        ("Realizado no mês (total)", "[Realizado no mês]",
         "SELECT realizado_mes FROM {s}.als_fc_acompanhamento_diario WHERE nivel = 'total' AND data_leitura = (SELECT MAX(data_leitura) FROM {s}.als_fc_acompanhamento_diario)"),
        ("Previsto do mês p50 (total)", "[Previsto do mês (p50)]",
         "SELECT prev_p50 FROM {s}.als_fc_acompanhamento_diario WHERE nivel = 'total' AND data_leitura = (SELECT MAX(data_leitura) FROM {s}.als_fc_acompanhamento_diario)"),
    ),
    "vendas": (
        ("Faturamento realizado (todos os meses)", "[Faturamento realizado]",
         "SELECT SUM(faturamento) FROM {s}.als_fc_vendas_mensal WHERE data_corte = (SELECT MAX(data_corte) FROM {s}.als_fc_vendas_mensal)"),
        ("Faturamento de kits", "[Faturamento de kits]",
         "SELECT SUM(kit) FROM {s}.als_fc_vendas_mensal WHERE data_corte = (SELECT MAX(data_corte) FROM {s}.als_fc_vendas_mensal)"),
        ("R$ por amostra (faturamento)", "[R$ por amostra (faturamento)]",
         "SELECT receita_por_amostra FROM {s}.als_fc_vendas_parametros WHERE alvo = 'faturamento' AND data_corte = (SELECT MAX(data_corte) FROM {s}.als_fc_vendas_parametros)"),
        ("Faturamento previsto 3 meses (total)", "[Faturamento previsto 3 meses]",
         "SELECT SUM(faturamento_p50) FROM {s}.als_fc_forecast_vendas WHERE nivel = 'total' AND h <= 3 AND data_corte = (SELECT MAX(data_corte) FROM {s}.als_fc_forecast_vendas)"),
        ("Receita 12m por classe (todas)", "[Receita 12m por classe]",
         "SELECT SUM(receita_12m) FROM {s}.als_fc_vendas_classes WHERE data_corte = (SELECT MAX(data_corte) FROM {s}.als_fc_vendas_classes)"),
    ),
}


def esperado(sem: gs.Semantico) -> dict[str, dict]:
    """Tabela Gold → colunas que o modelo lê e coluna da rodada (para a célula de verificação)."""
    cols = gs.colunas_do_modelo(sem)
    return {PREFIXO + t: {"colunas": cols[t], "rodada": RODADA.get(t)} for t in (*sem.fatos, *sem.dimensoes)}


def codigo_verificacao(schema: str) -> str:
    """Célula de notebook só de leitura (SHOW TABLES, SELECT, schema): confere as tabelas e colunas de cada modelo."""
    alvo = {s.modelo: esperado(s) for s in gs.SEMANTICOS.values()}
    corpo = ",\n".join(
        f"    {m!r}: {{\n" + ",\n".join(f"        {t!r}: {v!r}" for t, v in tab.items()) + "\n    }" for m, tab in alvo.items())
    return f'''"""Verificação da Gold antes de criar os semânticos (D35). Só leitura: SHOW TABLES e SELECT.
Cole numa célula de notebook com o lakehouse anexado. Só crie o item do modelo que imprimir PRONTO."""
schema_gold = "{schema}"      # schema Gold (D31)

ESPERADO = {{
{corpo}
}}

existentes = {{r[0] if len(r) == 1 else r["tableName"] for r in spark.sql(f"SHOW TABLES IN {{schema_gold}}").collect()}}
resumo = {{}}
for modelo, tabelas in ESPERADO.items():
    problemas = []
    for tabela, regra in tabelas.items():
        if tabela not in existentes:
            problemas.append(f"FALTA a tabela {{tabela}}")
            continue
        df = spark.table(f"{{schema_gold}}.{{tabela}}")
        faltam = [c for c in regra["colunas"] if c not in df.columns]
        if faltam:
            problemas.append(f"{{tabela}}: faltam colunas {{faltam}}")
        n = df.count()
        rodada = None
        if regra["rodada"] and not faltam:
            rodada = df.selectExpr(f"max({{regra['rodada']}})").first()[0]
        if n == 0:
            problemas.append(f"{{tabela}}: vazia")
        print(f"{{modelo:12}} {{tabela:36}} linhas={{n:>8}} rodada={{rodada}}")
    resumo[modelo] = problemas
for modelo, problemas in resumo.items():
    print("PRONTO" if not problemas else "NÃO PRONTO", modelo)
    for p in problemas:
        print("   -", p)
'''


def conferencia_dax(schema: str) -> str:
    linhas = ["# Conferência dos números: semântico × Gold", "",
              "Depois do *reframe*, rode cada consulta DAX no semântico (Power BI Desktop, DAX query view, ou Tabular "
              "Editor) e o SELECT no lakehouse (célula de notebook, só leitura). **Os dois números têm de ser iguais** "
              "(tolerância de arredondamento). Sem filtro nenhum no contexto, as medidas leem a rodada mais recente.", ""]
    for nome, itens in CONFERENCIAS.items():
        sem = gs.semantico(nome)
        linhas += [f"## {sem.modelo}", ""]
        for rotulo, medida, sql in itens:
            linhas += [f"**{rotulo}**", "", "```dax", f'EVALUATE ROW ( "valor", {medida} )', "```", "", "```sql",
                       sql.format(s=schema), "```", ""]
    return "\n".join(linhas)


def roteiro(schema: str) -> str:
    return f"""# Roteiro do Caio: criar os semânticos `als_consumo` e `als_vendas` (D32, D35, D38; docs_fabric/29 §C)

Ordem fixa. **O DirectLake só lê tabelas Delta já gravadas** em `Tables/` do schema `{schema}` do `LakehouseOel`;
criar o item antes da Gold deixa as tabelas sem fonte (item vazio ou com erro). Rótulos de menu mudam entre versões.

## 0. Pré-requisitos

1. Schema `{schema}` criado no `LakehouseOel` (vazio; os notebooks só gravam tabelas `als_fc_*`).
2. Notebook **mensal** (`als_kpi_mensal`, ex-`als_kpi_completo`) rodado com `gravar_gold = "1"` e
   `schema_gold = "{schema}"`: grava as fatos de consumo, `als_fc_backtest_metricas`, as dimensões `als_fc_dim_*` e,
   no bloco KPI 2, `als_fc_vendas_mensal`, `als_fc_vendas_parametros`, `als_fc_vendas_classes` e
   `als_fc_forecast_vendas` (T60).
3. Notebook **diário** (`als_kpi_diario`) rodado ao menos uma vez com Gold: grava `als_fc_acompanhamento_diario`.
4. Licença **Power BI Pro** (ou PPU) para criar item Power BI; papel Contributor (ou acima) no workspace.
5. Para criar DirectLake pelo Power BI Desktop ou implantar pelo Tabular Editor: endpoint **XMLA** habilitado no
   tenant e **XMLA leitura/gravação** na capacidade (Microsoft, "Direct Lake in Power BI Desktop").

## 1. Verificar a Gold

Cole `verificar_gold.py` numa célula nova no fim do notebook diário (lakehouse anexado), rode e **apague a célula
depois** (só leitura). Só crie o item do modelo que imprimir **PRONTO**. Qualquer `FALTA` ou `NÃO PRONTO` é problema
da Gold, não do semântico: avise o Rafael com a saída.

## 2. Criar os itens (nomes exatos: `als_consumo` e `als_vendas`)

Antes: no lakehouse, troque para **SQL analytics endpoint** e copie a cadeia de conexão SQL; o id do lakehouse é o
GUID depois de `/lakehouses/` na barra de endereço. Em `*_directlake.SemanticModel/definition/expressions.tmdl`,
troque `<endpoint-sql-do-lakehouse>` e `<id-do-lakehouse>` (só na sua cópia; não volta para o git).

**Caminho 1 (recomendado): Tabular Editor** (versão que abre pasta TMDL)
1. *File → Open → From Folder* → `als_consumo_directlake.SemanticModel/definition`.
2. *Model → Deploy* → servidor `powerbi://api.powerbi.com/v1.0/myorg/<workspace>` → banco **`als_consumo`** →
   implantar a estrutura (sem dados).
3. Repetir com `als_vendas_directlake.SemanticModel/definition` → **`als_vendas`**.

**Caminho 2: Power BI Desktop, DirectLake ao vivo** (o Desktop edita o modelo direto no workspace; um projeto PBIP
DirectLake **não** se publica pelo Desktop)
1. *Catálogo do OneLake* → `LakehouseOel` → conectar → criar modelo semântico Direct Lake `als_consumo` no
   workspace → marcar as tabelas `{schema}.als_fc_*` do modelo (lista em `verificar_gold.py`).
2. *Exibição TMDL* → colar `definition/relationships.tmdl` e `definition/tables/Medidas.tmdl` → aplicar.
3. Repetir para `als_vendas`.

**Caminho 3 (último recurso): web.** Lakehouse → *Novo modelo semântico* → tabelas → criar à mão os relacionamentos
de `relationships.tmdl` e as medidas de `Medidas.tmdl`. Antes dele, prefira o Import (§5).

## 3. Conexão, atualização e conferência

1. Item → *Configurações* → conexão da fonte (endpoint SQL): credencial OAuth2/SSO da conta organizacional.
2. Item → *Configurações → Atualizar*: **"Keep your Direct Lake data up to date" ligado** (padrão: reenquadra
   sozinho quando a Delta muda) e *Atualizar agora* uma vez. O diário também pede `refresh_dataset` nos dois itens.
3. Rodar as consultas de `conferencia_dax.md`: cada número do DAX tem de bater com o SELECT da Gold.

## 4. Permissões e o que enviar de volta

- Quem agenda o diário (dono do agendamento) precisa de leitura e atualização nos dois modelos (o diário lê o
  `als_vendas` e pede o reframe).
- Quem for abrir os semânticos direto: papel no workspace ou permissão Build, **mais Pro** (capacidade abaixo de F64).
- Enviar ao Rafael: a saída da verificação, a tabela da conferência (DAX × SQL) e o nome final dos dois itens.

## 5. Contingência: Import

Se o DirectLake não abrir: pastas `als_consumo.SemanticModel/` e `als_vendas.SemanticModel/` (Import sobre os
parquets de `Files/als_oilmodel/saida/`) no Power BI Desktop; preencher `Workspace` e `Lakehouse`; publicar;
credencial OAuth do Data Lake e atualização agendada depois do diário.

## Observações

- `als_vendas` só fica completo com a `als_fc_forecast_vendas` (T60), gravada pelo bloco KPI 2 do mensal.
- As medidas de backtest do `als_vendas` ficam vazias: o backtest de vendas está em `Files/.../saida/vendas/`, não na
  Gold (o relatório técnico de vendas lê de lá).
- Dimensões `als_fc_dim_*` são as mesmas nos dois modelos e vêm do KPI 1.
- EBIT não existe nesta fase (sem fonte, D2).
"""


def _no_create(texto: str) -> str:
    """Um nível a mais de recuo (conteúdo de um `createOrReplace`), sem espaços em linhas vazias."""
    return "\n".join(("\t" + ln) if ln.strip() else "" for ln in texto.rstrip("\n").split("\n"))


def scripts_web(sem: gs.Semantico, schema: str = SCHEMA, workspace_id: str | None = None,
                lakehouse_id: str | None = None) -> dict[str, str]:
    """Scripts para a exibição TMDL do navegador, num modelo semântico vazio: 1) conexão, tabelas e medidas;
    2) relacionamentos. Direct Lake sobre o OneLake: só precisa dos dois ids da URL do lakehouse."""
    defs = gs.arquivos(sem, "directlake", schema)
    url = (f"https://onelake.dfs.fabric.microsoft.com/{workspace_id or '<id-do-workspace>'}/"
           f"{lakehouse_id or '<id-do-lakehouse>'}")
    conexao = "\n".join([
        "/// Direct Lake sobre o OneLake (LakehouseOel)", "expression DatabaseQuery =", "\t\tlet",
        f'\t\t    Fonte = AzureStorage.DataLake("{url}", [HierarchicalNavigation = true])',
        "\t\tin", "\t\t    Fonte"])
    tabelas = [defs[f"definition/tables/{n}.tmdl"] for n in (*sem.fatos, *sem.dimensoes, "Medidas")]
    um = "createOrReplace\n\n" + "\n\n".join(_no_create(x) for x in (conexao, *tabelas)) + "\n"
    dois = "createOrReplace\n\n" + _no_create(defs["definition/relationships.tmdl"]) + "\n"
    return {"1_tabelas_e_medidas.tmdl": um, "2_relacionamentos.tmdl": dois}


def gerar(destino: Path, schema: str = SCHEMA, endpoint: str | None = None, lakehouse_id: str | None = None,
          workspace_id: str | None = None) -> list[Path]:
    destino = Path(destino)
    escritos: list[Path] = []
    for s in gs.SEMANTICOS.values():
        for modo in ("directlake", "import"):
            pasta = destino / s.pasta(modo).name
            escritos += gs.gravar(s, pasta, modo, schema)
        for nome, texto in gs.prep_ai(s).items():
            p = destino / "prep_ai" / s.nome / nome
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(texto, encoding="utf-8", newline="\n")
            escritos.append(p)
        for nome, texto in scripts_web(s, schema, workspace_id, lakehouse_id).items():
            p = destino / "web" / s.modelo / nome
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(texto, encoding="utf-8", newline="\n")
            escritos.append(p)
        if endpoint or lakehouse_id:
            expr = destino / s.pasta_directlake.name / "definition" / "expressions.tmdl"
            t = expr.read_text(encoding="utf-8")
            t = t.replace("<endpoint-sql-do-lakehouse>", endpoint or "<endpoint-sql-do-lakehouse>")
            t = t.replace("<id-do-lakehouse>", lakehouse_id or "<id-do-lakehouse>")
            expr.write_text(t, encoding="utf-8", newline="\n")
    for nome, texto in (("verificar_gold.py", codigo_verificacao(schema)), ("conferencia_dax.md", conferencia_dax(schema)),
                        ("roteiro_caio.md", roteiro(schema))):
        p = destino / nome
        p.write_text(texto, encoding="utf-8", newline="\n")
        escritos.append(p)
    return escritos


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--schema", default=SCHEMA, help="schema Gold (D31); o pacote fica em dist/, fora do git")
    ap.add_argument("--saida", type=Path, default=DESTINO)
    ap.add_argument("--endpoint", help="endpoint SQL do lakehouse (só na cópia local)")
    ap.add_argument("--lakehouse-id", dest="lakehouse_id", help="id do lakehouse (só na cópia local)")
    a = ap.parse_args(argv)
    for p in gerar(a.saida, a.schema, a.endpoint, a.lakehouse_id):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
