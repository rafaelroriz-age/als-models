"""Gera a definição TMDL do modelo semântico (entrega b, D13/D14) a partir do contrato das saídas (T28).

Uma fonte só: as tabelas fato são as de `src.serving.contrato.CONTRATOS`, com as mesmas colunas e tipos.
Modo `import` (padrão, versionado em `als_oilmodel.SemanticModel/`): Power Query lê os parquet de
`Files/als_oilmodel/saida/` no OneLake, parametrizado por workspace e lakehouse (sem ids no repositório).
Modo `directlake` (T73, entrega E2 do doc 25): variante sobre as tabelas Gold Delta `als_fc_*` (D27), com as chaves
derivadas e as dimensões gravadas na Gold (`src/serving/gold_semantico.py`). Versionada em
`als_oilmodel_directlake.SemanticModel/` com o schema e o endpoint como marcadores `<...>` (preenchidos só na cópia
que o Caio cria, D31/D32). As duas variantes levam a cultura `pt-BR` com sinônimos, e a pasta `prep_ai/` traz as
instruções de IA, as respostas verificadas e o esquema de IA do *Prep data for AI*, gerados de `linguagem.py`.

    python -m src.serving.semantico.gerar                     # regrava as definições versionadas (Import e DirectLake)
    python -m src.serving.semantico.gerar --modo directlake --schema gold_als --saida <pasta>   # cópia preenchida
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from src.serving.contrato import CONTRATOS, PASTA_SAIDA
from src.serving.gold import PREFIXO as PREFIXO_GOLD
from src.serving.semantico import linguagem

AQUI = Path(__file__).resolve().parent
PASTA_MODELO = AQUI / "als_oilmodel.SemanticModel"
PASTA_DIRECTLAKE = AQUI / "als_oilmodel_directlake.SemanticModel"
PASTA_PREP_AI = AQUI / "prep_ai"
RAIZ = AQUI.parents[2]
SCHEMA_GOLD = "<schema_gold>"       # D31: nome ainda não informado; preencher só na cópia do Caio

TIPO_TMDL = {"str": "string", "int": "int64", "float": "double", "date": "dateTime", "bool": "boolean"}
TIPO_M = {"str": "type text", "int": "Int64.Type", "float": "type number", "date": "type date",
          "bool": "type logical"}
FORMATO = {"date": "yyyy-mm-dd", "int": "0", "float": "#,##0.00"}

T = "\t"


@dataclass(frozen=True)
class Col:
    nome: str
    tipo: str
    descricao: str = ""
    formula_m: str | None = None       # coluna derivada no Power Query (não existe no parquet)


# Colunas derivadas: chaves de uma coluna só para os relacionamentos (o Power BI não relaciona chave composta).
_ENT = Col("entidade_chave", "str", "derivada: nivel|entidade_id, liga a dim_entidade",
           '[nivel] & "|" & [entidade_id]')
_CLI_DONO = Col("cliente_chave", "str", "derivada: o próprio id no nível cliente, senão cliente_id",
                'if [nivel] = "cliente" then [entidade_id] else [cliente_id]')
_CLI_SO = Col("cliente_chave", "str", "derivada: entidade_id no nível cliente, senão vazio",
              'if [nivel] = "cliente" then [entidade_id] else null')
DERIVADAS: dict[str, tuple[Col, ...]] = {
    "forecast_consumo": (_ENT, _CLI_DONO),
    "pct_achieved": (_ENT, _CLI_SO),
    "alertas": (_ENT, _CLI_DONO),
    "forecast_vendas": (_CLI_SO, Col("segmento_chave", "str", "derivada: entidade_id no nível segmento, senão vazio",
                                     'if [nivel] = "segmento" then [entidade_id] else null')),
    "backtest_metricas": (),
    "resumo_cliente": (),
    "cenarios": (),
}


@dataclass(frozen=True)
class Dim:
    nome: str
    chave: str
    colunas: tuple[Col, ...]
    m: str
    descricao: str
    data: bool = False


DIMENSOES = (
    Dim("dim_entidade", "entidade_chave", (
        Col("entidade_chave", "str", "nivel|entidade_id"),
        Col("nivel", "str", "segmento | cliente | equipamento"),
        Col("entidade_id", "str", "id no nível (raiz do CNPJ no cliente; id do equipamento)"),
        Col("entidade_nome", "str", "rótulo exibido"),
        Col("cliente_id", "str", "cliente dono (vazio no nível segmento)"), Col("segmento", "str", "segmento do cliente")),
     """let
    campos = {"entidade_chave", "nivel", "entidade_id", "entidade_nome", "cliente_id", "segmento"},
    fc = Table.SelectColumns(base_forecast_consumo, campos),
    al = Table.SelectColumns(base_alertas, campos),
    pa = Table.SelectColumns(base_pct_achieved, List.RemoveItems(campos, {"cliente_id"})),
    todas = Table.Buffer(Table.Combine({fc, al, pa})),
    unicas = Table.Distinct(todas, {"entidade_chave"}),
    tipos = Table.TransformColumnTypes(unicas, {{"entidade_chave", type text}, {"nivel", type text}, {"entidade_id", type text}, {"entidade_nome", type text}, {"cliente_id", type text}, {"segmento", type text}})
in
    tipos""", "uma linha por nível × entidade presente em forecast_consumo, alertas ou pct_achieved"),
    Dim("dim_cliente", "cliente_id", (
        Col("cliente_id", "str", "raiz do CNPJ"), Col("cliente_nome", "str", "nome do cliente"),
        Col("segmento", "str", "segmento do cliente")),
     """let
    nomeados = Table.Combine({
        Table.SelectColumns(Table.SelectRows(base_forecast_consumo, each [nivel] = "cliente"), {"entidade_id", "entidade_nome", "segmento"}),
        Table.SelectColumns(Table.SelectRows(base_pct_achieved, each [nivel] = "cliente"), {"entidade_id", "entidade_nome", "segmento"})}),
    renomeados = Table.RenameColumns(nomeados, {{"entidade_id", "cliente_id"}, {"entidade_nome", "cliente_nome"}}),
    donos = Table.Combine({
        Table.SelectColumns(base_forecast_consumo, {"cliente_chave", "segmento"}),
        Table.SelectColumns(base_alertas, {"cliente_chave", "segmento"}),
        Table.SelectColumns(base_forecast_vendas, {"cliente_chave"})}),
    sem_nome = Table.AddColumn(Table.RenameColumns(donos, {{"cliente_chave", "cliente_id"}}), "cliente_nome", each [cliente_id], type text),
    resumo = Table.SelectColumns(base_resumo_cliente, {"cliente_id", "cliente_nome", "segmento"}),
    todas = Table.Buffer(Table.Combine({resumo, renomeados, sem_nome})),
    validas = Table.SelectRows(todas, each [cliente_id] <> null and [cliente_id] <> ""),
    unicas = Table.Distinct(validas, {"cliente_id"}),
    tipos = Table.TransformColumnTypes(unicas, {{"cliente_id", type text}, {"cliente_nome", type text}, {"segmento", type text}})
in
    tipos""", "clientes com nome (linhas de nível cliente) e donos citados nas demais linhas"),
    Dim("dim_segmento", "segmento", (Col("segmento", "str", "segmento de mercado do cliente"),),
     """let
    listas = List.Combine({base_forecast_consumo[segmento], base_pct_achieved[segmento], base_alertas[segmento], base_forecast_vendas[segmento_chave], base_resumo_cliente[segmento]}),
    unicos = List.Distinct(List.Select(listas, each _ <> null and _ <> "")),
    tabela = Table.FromList(unicos, Splitter.SplitByNothing(), type table [segmento = text])
in
    tabela""", "segmentos citados nas saídas"),
    Dim("dim_periodo", "data", (
        Col("data", "date", "dia"), Col("ano", "int", "ano"), Col("trimestre", "int", "trimestre do ano (1 a 4)"),
        Col("mes_num", "int", "mês (1 a 12)"), Col("ano_mes", "str", "AAAA-MM"), Col("inicio_mes", "date", "1º dia do mês"),
        Col("inicio_semana", "date", "segunda-feira da semana (mesma convenção do contrato)")),
     """let
    datas = List.Combine({base_forecast_consumo[periodo], base_alertas[periodo], base_forecast_vendas[periodo]}),
    ini = Date.StartOfMonth(List.Min(datas)),
    fim = Date.EndOfMonth(List.Max(datas)),
    dias = List.Dates(ini, Duration.Days(fim - ini) + 1, #duration(1, 0, 0, 0)),
    base = Table.FromList(dias, Splitter.SplitByNothing(), type table [data = date]),
    ano = Table.AddColumn(base, "ano", each Date.Year([data]), Int64.Type),
    tri = Table.AddColumn(ano, "trimestre", each Date.QuarterOfYear([data]), Int64.Type),
    mes = Table.AddColumn(tri, "mes_num", each Date.Month([data]), Int64.Type),
    rotulo = Table.AddColumn(mes, "ano_mes", each Date.ToText([data], "yyyy-MM"), type text),
    inicio_mes = Table.AddColumn(rotulo, "inicio_mes", each Date.StartOfMonth([data]), type date),
    inicio_semana = Table.AddColumn(inicio_mes, "inicio_semana", each Date.StartOfWeek([data], Day.Monday), type date)
in
    inicio_semana""", "calendário diário do 1º ao último mês das saídas; marcado como tabela de datas", data=True),
)

# (tabela, coluna) → (dimensão, coluna). Só fato → dimensão, sem ligação entre dimensões: nenhum caminho ambíguo.
RELACOES = (
    ("forecast_consumo", "entidade_chave", "dim_entidade", "entidade_chave"),
    ("forecast_consumo", "cliente_chave", "dim_cliente", "cliente_id"),
    ("forecast_consumo", "segmento", "dim_segmento", "segmento"),
    ("forecast_consumo", "periodo", "dim_periodo", "data"),
    ("pct_achieved", "entidade_chave", "dim_entidade", "entidade_chave"),
    ("pct_achieved", "cliente_chave", "dim_cliente", "cliente_id"),
    ("pct_achieved", "segmento", "dim_segmento", "segmento"),
    ("alertas", "entidade_chave", "dim_entidade", "entidade_chave"),
    ("alertas", "cliente_chave", "dim_cliente", "cliente_id"),
    ("alertas", "segmento", "dim_segmento", "segmento"),
    ("alertas", "periodo", "dim_periodo", "data"),
    ("forecast_vendas", "cliente_chave", "dim_cliente", "cliente_id"),
    ("forecast_vendas", "segmento_chave", "dim_segmento", "segmento"),
    ("forecast_vendas", "periodo", "dim_periodo", "data"),
    ("resumo_cliente", "cliente_id", "dim_cliente", "cliente_id"),
    ("resumo_cliente", "segmento", "dim_segmento", "segmento"),
)


# ---------------------------------------------------------------- medidas DAX
@dataclass(frozen=True)
class Medida:
    nome: str
    pasta: str
    formato: str
    descricao: str
    dax: str
    oculta: bool = False


def _corte(t: str) -> str:
    # a Gold acumula rodadas (append por data_corte): cada medida lê só a rodada mais recente do que está selecionado
    return f"VAR _corte = CALCULATE ( MAX ( {t}[data_corte] ), ALLSELECTED () )\n"


def _soma_consumo(col: str) -> str:
    return _corte("forecast_consumo") + f"""VAR _nivel = [Nível ativo]
VAR _gran = [Granularidade ativa]
RETURN
    CALCULATE (
        SUM ( forecast_consumo[{col}] ),
        KEEPFILTERS ( forecast_consumo[nivel] = _nivel ),
        KEEPFILTERS ( forecast_consumo[granularidade] = _gran ),
        KEEPFILTERS ( forecast_consumo[data_corte] = _corte )
    )"""


def _quantil_consumo(col: str) -> str:
    # quantis não somam: só existe valor quando o contexto cai em exatamente uma linha (entidade × período)
    return _corte("forecast_consumo") + f"""VAR _nivel = [Nível ativo]
VAR _gran = [Granularidade ativa]
VAR _linhas =
    CALCULATETABLE (
        forecast_consumo,
        KEEPFILTERS ( forecast_consumo[nivel] = _nivel ),
        KEEPFILTERS ( forecast_consumo[granularidade] = _gran ),
        KEEPFILTERS ( forecast_consumo[data_corte] = _corte ),
        NOT ISBLANK ( forecast_consumo[{col}] )
    )
RETURN
    IF ( COUNTROWS ( _linhas ) = 1, MAXX ( _linhas, forecast_consumo[{col}] ) )"""


def _soma_vendas(col: str) -> str:
    return _corte("forecast_vendas") + f"""VAR _nivel = [Nível vendas ativo]
RETURN
    CALCULATE (
        SUM ( forecast_vendas[{col}] ),
        KEEPFILTERS ( forecast_vendas[nivel] = _nivel ),
        KEEPFILTERS ( forecast_vendas[data_corte] = _corte )
    )"""


def _quantil_vendas(col: str) -> str:
    return _corte("forecast_vendas") + f"""VAR _nivel = [Nível vendas ativo]
VAR _linhas =
    CALCULATETABLE (
        forecast_vendas,
        KEEPFILTERS ( forecast_vendas[nivel] = _nivel ),
        KEEPFILTERS ( forecast_vendas[data_corte] = _corte ),
        NOT ISBLANK ( forecast_vendas[{col}] )
    )
RETURN
    IF ( COUNTROWS ( _linhas ) = 1, MAXX ( _linhas, forecast_vendas[{col}] ) )"""


def _ponderada_backtest(col: str) -> str:
    return _corte("backtest_metricas") + f"""VAR _t =
    FILTER (
        backtest_metricas,
        NOT ISBLANK ( backtest_metricas[{col}] ) && backtest_metricas[data_corte] = _corte
    )
RETURN
    DIVIDE ( SUMX ( _t, backtest_metricas[{col}] * backtest_metricas[n] ), SUMX ( _t, backtest_metricas[n] ) )"""


def _conta_alerta(expr: str, tipo: str) -> str:
    return f'CALCULATE ( {expr}, KEEPFILTERS ( alertas[tipo] = "{tipo}" ) )'


_N, _P, _R = "#,##0", "0.0%", "R$ #,##0"
_Q = "fora do total: só tem valor com uma entidade e um período no contexto (quantis não somam)"
MEDIDAS = (
    Medida("Nível ativo", "Contexto", "", "nível de forecast_consumo/pct_achieved usado pelas medidas: o nível "
           "filtrado em dim_entidade; senão cliente se houver filtro de cliente; senão segmento", """VAR _n = SELECTEDVALUE ( dim_entidade[nivel] )
RETURN
    IF ( NOT ISBLANK ( _n ), _n, IF ( ISFILTERED ( dim_cliente ), "cliente", "segmento" ) )""", oculta=True),
    Medida("Granularidade ativa", "Contexto", "", "mes por padrão; semana se filtrada em forecast_consumo[granularidade]",
           'SELECTEDVALUE ( forecast_consumo[granularidade], "mes" )', oculta=True),
    Medida("Nível vendas ativo", "Contexto", "", "cliente se houver filtro de cliente; senão segmento se houver "
           "filtro de segmento; senão total", """IF (
    ISFILTERED ( dim_cliente ),
    "cliente",
    IF ( ISFILTERED ( dim_segmento ), "segmento", "total" )
)""", oculta=True),
    Medida("Consumo realizado", "Consumo Real", _N, "amostras coletadas (períodos antes do corte)",
           _soma_consumo("realizado")),
    Medida("Consumo previsto p50", "Consumo Real", _N, "forecast Real, mediana (períodos a partir do corte)",
           _soma_consumo("prev_p50")),
    Medida("Consumo Real", "Consumo Real", _N, "realizado no passado + p50 no futuro (as colunas não se sobrepõem, "
           "contrato T28)", "[Consumo realizado] + [Consumo previsto p50]"),
    Medida("Consumo previsto p10", "Intervalo p10-p90", _N, f"forecast Real, percentil 10; {_Q}",
           _quantil_consumo("prev_p10")),
    Medida("Consumo previsto p90", "Intervalo p10-p90", _N, f"forecast Real, percentil 90; {_Q}",
           _quantil_consumo("prev_p90")),
    Medida("Amplitude do intervalo", "Intervalo p10-p90", _N, "p90 − p10 do forecast Real",
           "[Consumo previsto p90] - [Consumo previsto p10]"),
    Medida("Consumo potencial", "Potencial", _N, "potencial do período, valor central (benchmark T16)",
           _soma_consumo("potencial")),
    Medida("Potencial p10", "Potencial", _N, f"potencial, percentil 10; {_Q}", _quantil_consumo("potencial_p10")),
    Medida("Potencial p90", "Potencial", _N, f"potencial, percentil 90; {_Q}", _quantil_consumo("potencial_p90")),
    Medida("Gap para o potencial", "Potencial", _N, "potencial − consumo Real no período",
           "[Consumo potencial] - [Consumo Real]"),
    Medida("Realizado 12m", "% Achieved", _N, "amostras dos 12 meses até o corte (pct_achieved)",
           _corte("pct_achieved") + """VAR _nivel = [Nível ativo]
RETURN
    CALCULATE (
        SUM ( pct_achieved[realizado_12m] ),
        KEEPFILTERS ( pct_achieved[nivel] = _nivel ),
        KEEPFILTERS ( pct_achieved[data_corte] = _corte )
    )"""),
    Medida("Potencial 12m", "% Achieved", _N, "potencial anual (benchmark)", _corte("pct_achieved") + """VAR _nivel = [Nível ativo]
RETURN
    CALCULATE (
        SUM ( pct_achieved[potencial_12m] ),
        KEEPFILTERS ( pct_achieved[nivel] = _nivel ),
        KEEPFILTERS ( pct_achieved[data_corte] = _corte )
    )"""),
    Medida("% Achieved", "% Achieved", _P, "D6: realizado 12m ÷ potencial anual, só entidades com potencial > 0; "
           "acima de uma entidade é a razão das somas (não a média dos %)", _corte("pct_achieved") + """VAR _nivel = [Nível ativo]
VAR _base =
    CALCULATETABLE (
        pct_achieved,
        KEEPFILTERS ( pct_achieved[nivel] = _nivel ),
        KEEPFILTERS ( pct_achieved[data_corte] = _corte ),
        KEEPFILTERS ( pct_achieved[potencial_12m] > 0 )
    )
RETURN
    DIVIDE ( SUMX ( _base, pct_achieved[realizado_12m] ), SUMX ( _base, pct_achieved[potencial_12m] ) )"""),
    Medida("Alertas abertos", "Alertas", _N, "queda (RN-05) + churn de compartimento (RN-06)", "COUNTROWS ( alertas )"),
    Medida("Alertas de queda", "Alertas", _N, "queda > 20% contra a base (RN-05)",
           _conta_alerta("COUNTROWS ( alertas )", "queda")),
    Medida("Alertas de churn", "Alertas", _N, "compartimento sem coleta acima do intervalo esperado (RN-06)",
           _conta_alerta("COUNTROWS ( alertas )", "churn")),
    Medida("Queda média", "Alertas", _P, "média de variacao_pct dos alertas de queda",
           _conta_alerta("AVERAGE ( alertas[variacao_pct] )", "queda")),
    Medida("Clientes em queda", "Alertas", _N, "clientes distintos com alerta de queda",
           _conta_alerta("DISTINCTCOUNT ( alertas[entidade_id] )", "queda")),
    Medida("Equipamentos em churn", "Alertas", _N, "equipamentos distintos com alerta de churn",
           _conta_alerta("DISTINCTCOUNT ( alertas[entidade_id] )", "churn")),
    *(Medida(f"{rotulo} {q}", "Vendas (KPI 2)", _R, f"{rotulo}, {q}" + ("" if q == "p50" else f"; {_Q}"),
             (_soma_vendas if q == "p50" else _quantil_vendas)(f"{col}_{q}"))
      for rotulo, col in (("Faturamento", "faturamento"), ("EBIT", "ebit")) for q in ("p10", "p50", "p90")),
    Medida("WAPE (backtest)", "Backtest", _P, "WAPE ponderado pelo nº de pares", _ponderada_backtest("wape")),
    Medida("Viés (backtest)", "Backtest", _P, "bias_pct ponderado pelo nº de pares", _ponderada_backtest("bias_pct")),
    Medida("Cobertura p10-p90 (backtest)", "Backtest", _P, "fração do realizado dentro de [p10, p90]",
           _ponderada_backtest("cobertura")),
    Medida("Cobertura declarada", "Backtest", _P, "cobertura nominal do intervalo (contrato T28)", "0.8"),
    *(Medida(nome, "Resumo por cliente", fmt, desc, _corte("resumo_cliente") + f"""RETURN
    CALCULATE ( {expr}, KEEPFILTERS ( resumo_cliente[data_corte] = _corte ){filtro} )""")
      for nome, fmt, desc, expr, filtro in (
          ("Clientes no resumo", _N, "clientes com linha no resumo da rodada mais recente",
           "COUNTROWS ( resumo_cliente )", ""),
          ("Previsão 3 meses (clientes)", _N, "soma do cenário central dos próximos 3 meses dos clientes",
           "SUM ( resumo_cliente[prev_3m_p50] )", ""),
          ("Previsão 12 meses (clientes)", _N, "soma do cenário central dos próximos 12 meses dos clientes",
           "SUM ( resumo_cliente[prev_12m_p50] )", ""),
          ("Realizado 12m (clientes)", _N, "amostras dos 12 meses antes do corte, soma dos clientes",
           "SUM ( resumo_cliente[realizado_12m] )", ""),
          ("Clientes em risco alto", _N, "clientes com probabilidade de churn em 3 meses de 50% ou mais (M4)",
           "COUNTROWS ( resumo_cliente )", ', KEEPFILTERS ( resumo_cliente[faixa_risco_churn] = "alto" )'),
          ("Clientes com alerta", _N, "clientes com queda acima de 20% ou sem envio no último mês",
           "COUNTROWS ( resumo_cliente )", ", KEEPFILTERS ( NOT ISBLANK ( resumo_cliente[alerta_tipo] ) )"),
          ("Clientes abaixo de 50% do potencial", _N, "clientes com % Achieved abaixo de 50%",
           "COUNTROWS ( resumo_cliente )", ", KEEPFILTERS ( resumo_cliente[pct_achieved] < 0.5 )"),
      )),
)


# ---------------------------------------------------------------- TMDL
def _nome(n: str) -> str:
    return n if n.replace("_", "").isalnum() and n.isascii() and not n[0].isdigit() else "'" + n.replace("'", "''") + "'"


def _bloco(texto: str, nivel: int) -> list[str]:
    return [T * nivel + linha if linha else "" for linha in texto.splitlines()]


def _desc(texto: str, nivel: int) -> list[str]:
    return [T * nivel + "/// " + texto] if texto else []


def _coluna(c: Col, chave: bool = False) -> list[str]:
    out = _desc(c.descricao, 1) + [f"{T}column {_nome(c.nome)}", f"{T * 2}dataType: {TIPO_TMDL[c.tipo]}"]
    if c.tipo in FORMATO:
        out.append(f"{T * 2}formatString: {FORMATO[c.tipo]}")
    if chave:
        out.append(f"{T * 2}isKey")
    if c.formula_m or c.nome.endswith("_chave"):
        out.append(f"{T * 2}isHidden")
    out += [f"{T * 2}summarizeBy: none", f"{T * 2}sourceColumn: {c.nome}", "",
            f"{T * 2}annotation SummarizationSetBy = User", ""]
    return out


def _colunas_fato(nome: str) -> tuple[Col, ...]:
    k = CONTRATOS[nome]
    return tuple(Col(c.nome, c.tipo, c.descricao) for c in k.colunas) + DERIVADAS[nome]


def _particao(nome: str, modo: str, m: str | None = None, entidade: str | None = None,
              schema: str = SCHEMA_GOLD) -> list[str]:
    if modo == "directlake":
        return [f"{T}partition {_nome(nome)} = entity", f"{T * 2}mode: directLake", f"{T * 2}source",
                f"{T * 3}entityName: {entidade}", f"{T * 3}schemaName: {schema}",
                f"{T * 3}expressionSource: DatabaseQuery", ""]
    return [f"{T}partition {_nome(nome)} = m", f"{T * 2}mode: import", f"{T * 2}source ="] + _bloco(m, 4) + [""]


def tabela_fato(nome: str, modo: str = "import", schema: str = SCHEMA_GOLD) -> str:
    k = CONTRATOS[nome]
    origem = f"Gold {PREFIXO_GOLD}{nome}" if modo == "directlake" else f"{k.pre_consulta} → {k.caminho}"
    linhas = [f"/// {k.granularidade} · contrato T28 ({origem})", f"table {_nome(nome)}", ""]
    for c in _colunas_fato(nome):
        linhas += _coluna(c)
    linhas += _particao(nome, modo, f"base_{nome}", PREFIXO_GOLD + nome, schema)
    return "\n".join(linhas)


def tabela_dim(d: Dim, modo: str = "import", schema: str = SCHEMA_GOLD) -> str:
    linhas = [f"/// {d.descricao}", f"table {_nome(d.nome)}"]
    if d.data:
        linhas.append(f"{T}dataCategory: Time")
    linhas.append("")
    for c in d.colunas:
        linhas += _coluna(c, chave=c.nome == d.chave)
    linhas += _particao(d.nome, modo, d.m, PREFIXO_GOLD + d.nome, schema)
    return "\n".join(linhas)


def tabela_medidas(modo: str = "import") -> str:
    linhas = ["/// medidas do modelo; colunas das fatos ficam com summarizeBy none para não somar níveis",
              "table Medidas", ""]
    for md in MEDIDAS:
        linhas += _desc(md.descricao, 1)
        if "\n" in md.dax:
            linhas += [f"{T}measure {_nome(md.nome)} ="] + _bloco(md.dax, 3)
        else:
            linhas.append(f"{T}measure {_nome(md.nome)} = {md.dax}")
        if md.formato:
            linhas.append(f"{T * 2}formatString: {md.formato}")
        linhas.append(f"{T * 2}displayFolder: {md.pasta}")
        if md.oculta:
            linhas.append(f"{T * 2}isHidden")
        linhas.append("")
    if modo == "directlake":
        # DirectLake não mistura partição M; tabela calculada que não lê tabelas DirectLake é aceita
        return "\n".join(linhas + [
            f"{T}column vazio", f"{T * 2}dataType: string", f"{T * 2}isHidden", f"{T * 2}isNameInferred",
            f"{T * 2}summarizeBy: none", f"{T * 2}sourceColumn: [vazio]", "",
            f"{T}partition Medidas = calculated", f"{T * 2}mode: import", f'{T * 2}source = ROW ( "vazio", "" )', ""])
    linhas += [f"{T}column vazio", f"{T * 2}dataType: string", f"{T * 2}isHidden", f"{T * 2}summarizeBy: none",
               f"{T * 2}sourceColumn: vazio", ""]
    linhas += [f"{T}partition Medidas = m", f"{T * 2}mode: import", f"{T * 2}source ="]
    linhas += _bloco('let\n    vazia = #table(type table [vazio = text], {})\nin\n    vazia', 4) + [""]
    return "\n".join(linhas)


def _base_m(nome: str) -> str:
    k = CONTRATOS[nome]
    lista = ", ".join(f'"{c.nome}"' for c in k.colunas)
    tipos = ", ".join(f'{{"{c.nome}", {TIPO_M[c.tipo]}}}' for c in k.colunas)
    passos = [f'    origem = LerSaida("{k.arquivo}")', f"    colunas = Table.SelectColumns(origem, {{{lista}}})",
              f"    tipos = Table.TransformColumnTypes(colunas, {{{tipos}}})"]
    anterior = "tipos"
    for c in DERIVADAS[nome]:
        passos.append(f'    {c.nome} = Table.AddColumn({anterior}, "{c.nome}", each {c.formula_m}, {TIPO_M[c.tipo]})')
        anterior = c.nome
    return "let\n" + ",\n".join(passos) + f"\nin\n    {anterior}"


_LER_SAIDA = """(arquivo as text) as table =>
let
    pasta = OneLake & "/" & Workspace & "/" & Lakehouse & "/" & PastaSaida,
    itens = AzureStorage.DataLake(pasta, [HierarchicalNavigation = false]),
    // arquivo único (pandas) ou pasta de partes (Spark): aceita os dois
    partes = Table.SelectRows(itens, each [Extension] = ".parquet" and
        ([Name] = arquivo or Text.Contains([Folder Path], "/" & arquivo & "/"))),
    tabela = Table.Combine(List.Transform(partes[Content], Parquet.Document))
in
    tabela"""

PARAMETROS = (
    ("OneLake", "https://onelake.dfs.fabric.microsoft.com", "host público do OneLake (DFS)"),
    ("Workspace", "<nome-ou-id-do-workspace>", "workspace do lakehouse; preencher no serviço, nunca no git"),
    ("Lakehouse", "<NomeDoLakehouse.Lakehouse-ou-id>", "lakehouse existente onde fica Files/als_oilmodel/ (D13)"),
    ("PastaSaida", PASTA_SAIDA, "pasta das saídas do contrato T28"),
)


def expressoes(modo: str = "import") -> str:
    if modo == "directlake":
        return "\n".join([
            "/// DirectLake sobre o endpoint SQL do lakehouse; preencher só na cópia local, fora do git",
            "expression DatabaseQuery =",
            *_bloco('let\n    database = Sql.Database("<endpoint-sql-do-lakehouse>", "<id-do-lakehouse>")\n'
                    "in\n    database", 2),
            "", f"{T}annotation PBI_IncludeFutureArtifacts = False", ""])
    linhas: list[str] = []
    for nome, valor, desc in PARAMETROS:
        linhas += [f"/// {desc}",
                   f'expression {nome} = "{valor}" meta [IsParameterQuery=true, Type="Text", '
                   f'IsParameterQueryRequired=true]', "", f"{T}annotation PBI_ResultType = Text", ""]
    linhas += ["/// lê um parquet de PastaSaida (arquivo único ou pasta de partes)", "expression LerSaida ="]
    linhas += _bloco(_LER_SAIDA, 2) + ["", f"{T}annotation PBI_ResultType = Function", ""]
    for nome in CONTRATOS:
        linhas += [f"/// {CONTRATOS[nome].caminho} tipado pelo contrato + chaves derivadas", f"expression base_{nome} ="]
        linhas += _bloco(_base_m(nome), 2) + ["", f"{T}annotation PBI_ResultType = Table", ""]
    return "\n".join(linhas)


def relacionamentos() -> str:
    linhas: list[str] = []
    for fato, col, dim, chave in RELACOES:
        linhas += [f"relationship {fato}_{col}__{dim}", f"{T}fromColumn: {fato}.{col}", f"{T}toColumn: {dim}.{chave}", ""]
    return "\n".join(linhas)


def modelo() -> str:
    tabelas = [*CONTRATOS, *(d.nome for d in DIMENSOES), "Medidas"]
    return "\n".join([
        "model Model", f"{T}culture: pt-BR", f"{T}defaultPowerBIDataSourceVersion: powerBI_V3",
        f"{T}discourageImplicitMeasures", f"{T}sourceQueryCulture: pt-BR", "",
        *(f"ref table {_nome(t)}" for t in tabelas), "", "ref cultureInfo pt-BR", ""])


def colunas_do_modelo() -> dict[str, list[str]]:
    """tabela → colunas visíveis e ocultas do modelo (fatos com derivadas e dimensões)."""
    out = {n: [c.nome for c in _colunas_fato(n)] for n in CONTRATOS}
    out.update({d.nome: [c.nome for c in d.colunas] for d in DIMENSOES})
    return out


def prep_ai() -> dict[str, str]:
    """Arquivos do *Prep data for AI* (pasta `prep_ai/`): o Caio cola as instruções e cria as respostas verificadas."""
    import json
    cols, meds = colunas_do_modelo(), [m.nome for m in MEDIDAS if not m.oculta]
    return {"instrucoes_ia.md": linguagem.INSTRUCOES_IA,
            "respostas_verificadas.json": json.dumps(list(linguagem.RESPOSTAS_VERIFICADAS), ensure_ascii=False,
                                                     indent=2) + "\n",
            "esquema_ia.json": json.dumps(linguagem.esquema_ia(cols, meds), ensure_ascii=False, indent=2) + "\n"}


def arquivos(modo: str = "import", schema: str = SCHEMA_GOLD) -> dict[str, str]:
    """Caminho relativo à pasta do modelo → conteúdo."""
    if modo not in ("import", "directlake"):
        raise ValueError(f"modo desconhecido: {modo}")
    out = {
        "definition.pbism": '{\n  "version": "4.0",\n  "settings": {}\n}\n',
        "definition/database.tmdl": f"database\n{T}compatibilityLevel: 1604\n",
        "definition/model.tmdl": modelo(),
        "definition/expressions.tmdl": expressoes(modo),
        "definition/relationships.tmdl": relacionamentos(),
        "definition/tables/Medidas.tmdl": tabela_medidas(modo),
        "definition/cultures/pt-BR.tmdl": linguagem.cultura(colunas_do_modelo(), [m.nome for m in MEDIDAS]),
    }
    for nome in CONTRATOS:
        out[f"definition/tables/{nome}.tmdl"] = tabela_fato(nome, modo, schema)
    for d in DIMENSOES:
        out[f"definition/tables/{d.nome}.tmdl"] = tabela_dim(d, modo, schema)
    return out


def gravar(destino: Path, modo: str = "import", schema: str = SCHEMA_GOLD) -> list[Path]:
    escritos = []
    for rel, texto in arquivos(modo, schema).items():
        p = destino / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8", newline="\n")
        escritos.append(p)
    return escritos


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--modo", choices=("import", "directlake", "todos"), default="todos")
    ap.add_argument("--schema", default=SCHEMA_GOLD, help="schema Gold (D31); só numa cópia fora do git")
    ap.add_argument("--saida", type=Path, help="pasta destino (padrão: as definições versionadas)")
    a = ap.parse_args(argv)
    if a.schema != SCHEMA_GOLD and not a.saida:
        ap.error("com --schema preenchido, informe --saida fora do git (o versionado fica com o marcador)")
    modos = ("import", "directlake") if a.modo == "todos" else (a.modo,)
    for modo in modos:
        destino = a.saida or (PASTA_MODELO if modo == "import" else PASTA_DIRECTLAKE)
        for p in gravar(destino, modo, a.schema):
            print(p)
    if not a.saida:
        PASTA_PREP_AI.mkdir(exist_ok=True)
        for nome, texto in prep_ai().items():
            (PASTA_PREP_AI / nome).write_text(texto, encoding="utf-8", newline="\n")
            print(PASTA_PREP_AI / nome)


if __name__ == "__main__":
    main()
