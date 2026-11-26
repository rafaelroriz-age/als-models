"""Gera a definição TMDL dos dois modelos semânticos da entrega final (D35) a partir do contrato das saídas.

`als_consumo` (KPI 1: Real e Potencial) e `als_vendas` (KPI 2: faturamento derivado do consumo). Uma fonte só: as
tabelas fato vêm de `src.serving.contrato` (`contrato(nome)`), com as mesmas colunas e tipos.
Modo `import` (contingência, versionado em `als_<modelo>.SemanticModel/`): Power Query lê os parquet de
`Files/als_oilmodel/saida/` no OneLake, parametrizado por workspace e lakehouse (sem ids no repositório).
Modo `directlake` (principal, entrega E2): variante sobre as tabelas Gold Delta `als_fc_*` (D27), com as chaves
derivadas e as dimensões gravadas na Gold (`src/serving/gold_semantico.py`). Versionada em
`als_<modelo>_directlake.SemanticModel/` com o schema e o endpoint como marcadores `<...>` (preenchidos só na cópia
que o Caio cria, D31/D32). Os dois modelos compartilham as dimensões `als_fc_dim_*` da Gold. As duas variantes levam a
cultura `pt-BR` com sinônimos, e a pasta `prep_ai/<modelo>/` traz as instruções de IA, as respostas verificadas e o
esquema de IA do *Prep data for AI*, gerados de `linguagem.py`.

    python -m src.serving.semantico.gerar                     # regrava as definições versionadas (2 modelos × 2 modos)
    python -m src.serving.semantico.gerar --semantico vendas --modo directlake --schema gold_als --saida <pasta>
    python -m src.serving.semantico.gerar --listar            # tabelas da Gold que cada modelo exige
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from src.serving.contrato import PASTA_SAIDA, contrato
from src.serving.gold import PREFIXO as PREFIXO_GOLD
from src.serving.semantico import linguagem

AQUI = Path(__file__).resolve().parent
PASTA_PREP_AI = AQUI / "prep_ai"
RAIZ = AQUI.parents[2]
SCHEMA_GOLD = "ds_forecast"         # D38: schema da Gold (endpoint e id do lakehouse seguem como marcadores)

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
    "acompanhamento_diario": (),
    "vendas_mensal": (),
    "vendas_parametros": (),
    "vendas_classes": (),
    "mix_laboratorio": (),
}


@dataclass(frozen=True)
class Semantico:
    nome: str                       # consumo | vendas (valor de --semantico)
    modelo: str                     # nome do item no Fabric e da pasta .SemanticModel
    descricao: str
    fatos: tuple[str, ...]
    dimensoes: tuple[str, ...]

    @property
    def pasta_import(self) -> Path:
        return AQUI / f"{self.modelo}.SemanticModel"

    @property
    def pasta_directlake(self) -> Path:
        return AQUI / f"{self.modelo}_directlake.SemanticModel"

    @property
    def pasta_prep_ai(self) -> Path:
        return PASTA_PREP_AI / self.nome

    def pasta(self, modo: str) -> Path:
        return self.pasta_import if modo == "import" else self.pasta_directlake


# D35: um semântico por KPI. `backtest_metricas` entra nos dois (uma tabela Gold só, com a coluna `kpi`); as
# dimensões são as mesmas tabelas `als_fc_dim_*` da Gold, gravadas pela rodada mensal de consumo.
SEMANTICOS: dict[str, Semantico] = {s.nome: s for s in (
    Semantico("consumo", "als_consumo", "KPI 1: consumo de amostras Real e Potencial, % Achieved, alertas, resumo por "
              "cliente e acompanhamento diário do mês",
              ("forecast_consumo", "pct_achieved", "alertas", "backtest_metricas", "resumo_cliente", "cenarios",
               "acompanhamento_diario", "mix_laboratorio"),
              ("dim_entidade", "dim_cliente", "dim_segmento", "dim_periodo")),
    Semantico("vendas", "als_vendas", "KPI 2: faturamento derivado do consumo (previsão, realizado por componente, "
              "R$ por amostra e classes de cliente)",
              ("forecast_vendas", "vendas_mensal", "vendas_parametros", "vendas_classes", "backtest_metricas"),
              ("dim_cliente", "dim_segmento", "dim_periodo")),
)}


def semantico(nome: str) -> Semantico:
    if nome not in SEMANTICOS:
        raise ValueError(f"semântico desconhecido: {nome} (use {', '.join(SEMANTICOS)})")
    return SEMANTICOS[nome]


@dataclass(frozen=True)
class Dim:
    nome: str
    chave: str
    colunas: tuple[Col, ...]
    m: str
    descricao: str
    data: bool = False


# M do Import: cada dimensão só lê as fatos que o modelo tem (F = fatos do modelo)
def _m_entidade(F: set[str]) -> str:
    return """let
    campos = {"entidade_chave", "nivel", "entidade_id", "entidade_nome", "cliente_id", "segmento"},
    fc = Table.SelectColumns(base_forecast_consumo, campos),
    al = Table.SelectColumns(base_alertas, campos),
    pa = Table.SelectColumns(base_pct_achieved, List.RemoveItems(campos, {"cliente_id"})),
    todas = Table.Buffer(Table.Combine({fc, al, pa})),
    unicas = Table.Distinct(todas, {"entidade_chave"}),
    tipos = Table.TransformColumnTypes(unicas, {{"entidade_chave", type text}, {"nivel", type text}, {"entidade_id", type text}, {"entidade_nome", type text}, {"cliente_id", type text}, {"segmento", type text}})
in
    tipos"""


def _m_cliente(F: set[str]) -> str:
    nom = ['        Table.SelectColumns(Table.SelectRows(base_' + f + ', each [nivel] = "cliente"), '
           '{"entidade_id", "entidade_nome", "segmento"})'
           for f in ("forecast_consumo", "pct_achieved", "acompanhamento_diario") if f in F]
    donos = ['        Table.SelectColumns(base_' + f + ', {"cliente_chave", "segmento"})'
             for f in ("forecast_consumo", "alertas") if f in F]
    if "forecast_vendas" in F:
        donos.append('        Table.SelectColumns(base_forecast_vendas, {"cliente_chave"})')
    passos, uniao = [], []
    if nom:
        passos += ["    nomeados = Table.Combine({\n" + ",\n".join(nom) + "}),",
                   '    renomeados = Table.RenameColumns(nomeados, {{"entidade_id", "cliente_id"}, '
                   '{"entidade_nome", "cliente_nome"}}),']
        uniao.append("renomeados")
    passos += ["    donos = Table.Combine({\n" + ",\n".join(donos) + "}),",
               '    sem_nome = Table.AddColumn(Table.RenameColumns(donos, {{"cliente_chave", "cliente_id"}}), '
               '"cliente_nome", each [cliente_id], type text),']
    uniao.append("sem_nome")
    if "resumo_cliente" in F:
        passos.append('    resumo = Table.SelectColumns(base_resumo_cliente, {"cliente_id", "cliente_nome", "segmento", '
                      '"pais", "moeda"}),')
        uniao.insert(0, "resumo")      # primeiro: o Distinct fica com a versão que tem nome
    passos += ["    todas = Table.Buffer(Table.Combine({" + ", ".join(uniao) + "})),",
               '    validas = Table.SelectRows(todas, each [cliente_id] <> null and [cliente_id] <> ""),',
               '    unicas = Table.Distinct(validas, {"cliente_id"}),',
               '    garantida = if Table.HasColumns(unicas, "segmento") then unicas else '
               'Table.AddColumn(unicas, "segmento", each null, type text),',
               '    com_pais = if Table.HasColumns(garantida, "pais") then garantida else '
               'Table.AddColumn(garantida, "pais", each null, type text),',
               '    com_moeda = if Table.HasColumns(com_pais, "moeda") then com_pais else '
               'Table.AddColumn(com_pais, "moeda", each null, type text),',
               '    tipos = Table.TransformColumnTypes(com_moeda, {{"cliente_id", type text}, '
               '{"cliente_nome", type text}, {"segmento", type text}, {"pais", type text}, {"moeda", type text}})']
    return "let\n" + "\n".join(passos) + "\nin\n    tipos"


def _m_segmento(F: set[str]) -> str:
    listas = ["base_" + f + "[segmento]" for f in ("forecast_consumo", "pct_achieved", "alertas", "resumo_cliente")
              if f in F]
    if "forecast_vendas" in F:
        listas.append("base_forecast_vendas[segmento_chave]")
    return ("let\n    listas = List.Combine({" + ", ".join(listas) + "}),\n"
            '    unicos = List.Distinct(List.Select(listas, each _ <> null and _ <> "")),\n'
            "    tabela = Table.FromList(unicos, Splitter.SplitByNothing(), type table [segmento = text])\n"
            "in\n    tabela")


def _m_periodo(F: set[str]) -> str:
    datas = ", ".join("base_" + f + "[periodo]" for f in
                      ("forecast_consumo", "alertas", "acompanhamento_diario", "forecast_vendas", "vendas_mensal")
                      if f in F)
    return ("let\n    datas = List.Combine({" + datas + """}),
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
    inicio_semana""")


_DIMS = {
    "dim_entidade": ("entidade_chave", (
        Col("entidade_chave", "str", "nivel|entidade_id"),
        Col("nivel", "str", "segmento | cliente | equipamento"),
        Col("entidade_id", "str", "id no nível (raiz do CNPJ no cliente; id do equipamento)"),
        Col("entidade_nome", "str", "rótulo exibido"),
        Col("cliente_id", "str", "cliente dono (vazio no nível segmento)"), Col("segmento", "str", "segmento do cliente")),
        _m_entidade, "uma linha por nível × entidade presente em forecast_consumo, alertas ou pct_achieved", False),
    "dim_cliente": ("cliente_id", (
        Col("cliente_id", "str", "raiz do CNPJ"), Col("cliente_nome", "str", "nome do cliente"),
        Col("segmento", "str", "segmento do cliente"),
        Col("pais", "str", "país das amostras do cliente (operacao_id do S360, T53)"),
        Col("moeda", "str", "moeda do cadastro do cliente no S360")),
        _m_cliente, "clientes com nome (linhas de nível cliente) e donos citados nas demais linhas", False),
    "dim_segmento": ("segmento", (Col("segmento", "str", "segmento de mercado do cliente"),),
                     _m_segmento, "segmentos citados nas saídas", False),
    "dim_periodo": ("data", (
        Col("data", "date", "dia"), Col("ano", "int", "ano"), Col("trimestre", "int", "trimestre do ano (1 a 4)"),
        Col("mes_num", "int", "mês (1 a 12)"), Col("ano_mes", "str", "AAAA-MM"), Col("inicio_mes", "date", "1º dia do mês"),
        Col("inicio_semana", "date", "segunda-feira da semana (mesma convenção do contrato)")),
        _m_periodo, "calendário diário do 1º ao último mês das saídas; marcado como tabela de datas", True),
}


def dimensoes(sem: Semantico) -> tuple[Dim, ...]:
    F = set(sem.fatos)
    out = []
    for nome in sem.dimensoes:
        chave, cols, m, desc, data = _DIMS[nome]
        out.append(Dim(nome, chave, cols, m(F), desc, data))
    return tuple(out)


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
    ("acompanhamento_diario", "cliente_id", "dim_cliente", "cliente_id"),
    ("acompanhamento_diario", "segmento", "dim_segmento", "segmento"),
    ("acompanhamento_diario", "periodo", "dim_periodo", "data"),
    ("forecast_vendas", "cliente_chave", "dim_cliente", "cliente_id"),
    ("forecast_vendas", "segmento_chave", "dim_segmento", "segmento"),
    ("forecast_vendas", "periodo", "dim_periodo", "data"),
    ("vendas_mensal", "periodo", "dim_periodo", "data"),
    ("resumo_cliente", "cliente_id", "dim_cliente", "cliente_id"),
    ("resumo_cliente", "segmento", "dim_segmento", "segmento"),
    ("mix_laboratorio", "cliente_id", "dim_cliente", "cliente_id"),
)


def relacoes(sem: Semantico) -> tuple[tuple[str, str, str, str], ...]:
    return tuple(r for r in RELACOES if r[0] in sem.fatos and r[2] in sem.dimensoes)


# ---------------------------------------------------------------- medidas DAX
@dataclass(frozen=True)
class Medida:
    nome: str
    pasta: str
    formato: str
    descricao: str
    dax: str
    oculta: bool = False
    modelos: tuple[str, ...] = ("consumo",)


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


def _soma_vendas(col: str, extra: str = "") -> str:
    return _corte("forecast_vendas") + f"""VAR _nivel = [Nível vendas ativo]
RETURN
    CALCULATE (
        SUM ( forecast_vendas[{col}] ),
        KEEPFILTERS ( forecast_vendas[nivel] = _nivel ),
        KEEPFILTERS ( forecast_vendas[data_corte] = _corte ){extra}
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


_KPIS_CONSUMO = '{ "consumo_real", "consumo_potencial" }'
_KPIS_VENDAS = '{ "faturamento" }'


def _ponderada_backtest(col: str, kpis: str = _KPIS_CONSUMO) -> str:
    # o backtest_metricas tem uma linha por KPI: a rodada mais recente é a do KPI do modelo, não a da tabela toda
    return f"""VAR _corte =
    CALCULATE (
        MAX ( backtest_metricas[data_corte] ),
        ALLSELECTED (),
        backtest_metricas[kpi] IN {kpis}
    )
VAR _t =
    FILTER (
        backtest_metricas,
        NOT ISBLANK ( backtest_metricas[{col}] )
            && backtest_metricas[data_corte] = _corte
            && backtest_metricas[kpi] IN {kpis}
    )
RETURN
    DIVIDE ( SUMX ( _t, backtest_metricas[{col}] * backtest_metricas[n] ), SUMX ( _t, backtest_metricas[n] ) )"""


def _soma_tabela(t: str, col: str) -> str:
    """Soma da coluna na rodada mais recente de uma tabela de vendas (sem nível: total da ALS)."""
    return _corte(t) + f"""RETURN
    CALCULATE (
        SUM ( {t}[{col}] ),
        KEEPFILTERS ( {t}[data_corte] = _corte )
    )"""


def _parametro(col: str, alvo: str) -> str:
    return _corte("vendas_parametros") + f"""RETURN
    CALCULATE (
        MAX ( vendas_parametros[{col}] ),
        KEEPFILTERS ( vendas_parametros[alvo] = "{alvo}" ),
        KEEPFILTERS ( vendas_parametros[data_corte] = _corte )
    )"""


def _diario(expr: str) -> str:
    # o acompanhamento acumula uma leitura por dia: cada medida lê só a mais recente do que está selecionado
    return """VAR _leitura = CALCULATE ( MAX ( acompanhamento_diario[data_leitura] ), ALLSELECTED () )
VAR _nivel = [Nível diário ativo]
RETURN
    CALCULATE (
        """ + expr + """,
        KEEPFILTERS ( acompanhamento_diario[nivel] = _nivel ),
        KEEPFILTERS ( acompanhamento_diario[data_leitura] = _leitura )
    )"""


def _diario_alerta(tipo: str) -> str:
    return f"""VAR _leitura = CALCULATE ( MAX ( acompanhamento_diario[data_leitura] ), ALLSELECTED () )
RETURN
    CALCULATE (
        COUNTROWS ( acompanhamento_diario ),
        KEEPFILTERS ( acompanhamento_diario[nivel] = "cliente" ),
        KEEPFILTERS ( acompanhamento_diario[alerta_tipo] = "{tipo}" ),
        KEEPFILTERS ( acompanhamento_diario[data_leitura] = _leitura )
    )"""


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
)""", oculta=True, modelos=("vendas",)),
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
    # EBIT fica fora do semântico: sem fonte (D2); as colunas ebit_* seguem na tabela, vazias
    *(Medida(f"{rotulo} {q}", "Vendas (KPI 2)", _R, f"{rotulo}, {q}" + ("" if q == "p50" else f"; {_Q}"),
             (_soma_vendas if q == "p50" else _quantil_vendas)(f"{col}_{q}"), modelos=("vendas",))
      for rotulo, col in (("Faturamento", "faturamento"),) for q in ("p10", "p50", "p90")),
    Medida("WAPE (backtest)", "Backtest", _P, "WAPE ponderado pelo nº de pares", _ponderada_backtest("wape")),
    Medida("Viés (backtest)", "Backtest", _P, "bias_pct ponderado pelo nº de pares", _ponderada_backtest("bias_pct")),
    Medida("Cobertura p10-p90 (backtest)", "Backtest", _P, "fração do realizado dentro de [p10, p90]",
           _ponderada_backtest("cobertura")),
    Medida("Cobertura declarada", "Backtest", _P, "cobertura nominal do intervalo (contrato T28)", "0.8",
           modelos=("consumo", "vendas")),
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
    # ---- consumo por laboratório (T53): mix dos 12 meses antes do corte; a soma dos laboratórios fecha com o total
    Medida("Amostras 12m por laboratório", "Laboratório e país", _N, "amostras dos 12 meses antes do corte no "
           "laboratório (mix_laboratorio); 'sem_laboratorio' = amostra que ainda não entrou no laboratório",
           _corte("mix_laboratorio") + """RETURN
    CALCULATE ( SUM ( mix_laboratorio[amostras_12m] ), KEEPFILTERS ( mix_laboratorio[data_corte] = _corte ) )"""),
    Medida("Clientes no laboratório", "Laboratório e país", _N, "clientes distintos com amostra no laboratório "
           "nos 12 meses", _corte("mix_laboratorio") + """RETURN
    CALCULATE ( DISTINCTCOUNT ( mix_laboratorio[cliente_id] ), KEEPFILTERS ( mix_laboratorio[data_corte] = _corte ) )"""),
    # ---- consumo: rodada e acompanhamento diário do mês corrente (D35)
    Medida("Rodada de consumo (data de corte)", "Contexto", "dd/mm/yyyy",
           "data de corte da última rodada mensal de previsão de consumo", "MAX ( forecast_consumo[data_corte] )"),
    Medida("Nível diário ativo", "Contexto", "", "nível de acompanhamento_diario: cliente se houver filtro de cliente; "
           "senão segmento se houver filtro de segmento; senão total", """IF (
    ISFILTERED ( dim_cliente ),
    "cliente",
    IF ( ISFILTERED ( dim_segmento ), "segmento", "total" )
)""", oculta=True),
    Medida("Última leitura diária", "Mês corrente", "dd/mm/yyyy", "último dia com dado considerado no acompanhamento "
           "do mês (atualizado a cada carga da Silver)", "MAX ( acompanhamento_diario[data_leitura] )"),
    Medida("Realizado no mês", "Mês corrente", _N, "amostras coletadas no mês até a última leitura",
           _diario("SUM ( acompanhamento_diario[realizado_mes] )")),
    Medida("Previsto do mês (p50)", "Mês corrente", _N, "previsão do mês inteiro, cenário central, da última rodada "
           "mensal", _diario("SUM ( acompanhamento_diario[prev_p50] )")),
    Medida("% do previsto no mês", "Mês corrente", _P, "realizado no mês ÷ previsto do mês",
           "DIVIDE ( [Realizado no mês], [Previsto do mês (p50)] )"),
    Medida("Esperado até a leitura", "Mês corrente", _N, "previsto × fração do mês que já devia ter chegado "
           "(descontada a defasagem da carga)", _diario("SUM ( acompanhamento_diario[esperado_ate_hoje] )")),
    Medida("Ritmo no mês", "Mês corrente", _P, "realizado ÷ esperado até a leitura; 100% = no ritmo da previsão",
           "DIVIDE ( [Realizado no mês], [Esperado até a leitura] )"),
    Medida("Projeção do mês", "Mês corrente", _N, "fechamento do mês no ritmo atual (realizado ÷ fração esperada)",
           _diario("SUM ( acompanhamento_diario[projecao_mes] )")),
    Medida("Clientes em queda no mês", "Mês corrente", _N, "clientes com ritmo mais de 20% abaixo do previsto",
           _diario_alerta("queda_no_mes")),
    Medida("Clientes sem envio no mês", "Mês corrente", _N, "clientes com até 1 amostra depois da metade do mês",
           _diario_alerta("sem_envio_no_mes")),

    # ---- vendas (KPI 2): previsão, realizado, R$ por amostra e classes
    *(Medida(nome, "Vendas (KPI 2)", _R, desc, dax, modelos=("vendas",)) for nome, desc, dax in (
        ("Rodada de vendas (data de corte)", "data de corte da última rodada de previsão de faturamento",
         "MAX ( forecast_vendas[data_corte] )"),
        ("Faturamento previsto 3 meses", "faturamento previsto (p50) dos próximos 3 meses no nível ativo",
         _soma_vendas("faturamento_p50", ",\n        KEEPFILTERS ( forecast_vendas[h] <= 3 )")),
        ("Faturamento previsto 12 meses", "faturamento previsto (p50) dos próximos 12 meses no nível ativo",
         _soma_vendas("faturamento_p50", ",\n        KEEPFILTERS ( forecast_vendas[h] <= 12 )")),
        ("Receita recorrente (base)", "componente 1 da previsão: base dos clientes recorrentes",
         _soma_vendas("recorrente_base")),
        ("Receita não recorrente", "componente 2 da previsão: clientes não recorrentes ativos",
         _soma_vendas("nao_recorrente")),
        ("Perda por churn (receita)", "componente 5 da previsão: perda por clientes que saem (valor positivo)",
         _soma_vendas("churn")))),
    *(Medida(nome, "Faturamento realizado", fmt, desc, _soma_tabela("vendas_mensal", col), modelos=("vendas",))
      for nome, fmt, desc, col in (
          ("Faturamento realizado", _R, "faturamento do mês (notas de saída sem os CFOP excluídos)", "faturamento"),
          ("Faturamento de análises", _R, "parte do faturamento com CFOP de análise (H2)", "analise"),
          ("Faturamento de kits", _R, "parte do faturamento com CFOP de kit/frasco (H2)", "kit"),
          ("Outros faturamentos", _R, "parte do faturamento com os demais CFOP", "outros"),
          ("Amostras na base de vendas", _N, "amostras coletadas dos clientes ligados à ponte S360 ↔ Protheus",
           "amostras"))),
    Medida("R$ por amostra (faturamento)", "R$ por amostra", "R$ #,##0.00", "faturamento ÷ amostras nos 12 meses antes "
           "do corte (razão das somas)", _parametro("receita_por_amostra", "faturamento"), modelos=("vendas",)),
    Medida("R$ por amostra (análise)", "R$ por amostra", "R$ #,##0.00", "só o faturamento de análises ÷ amostras nos "
           "12 meses antes do corte", _parametro("receita_por_amostra", "analise"), modelos=("vendas",)),
    Medida("Mediana de R$ por amostra (clientes)", "R$ por amostra", "R$ #,##0.00", "mediana do R$ por amostra entre "
           "os clientes (menos sensível a cliente grande)", _parametro("mediana_por_entidade", "faturamento"),
           modelos=("vendas",)),
    Medida("Receita 12m por classe", "Classes de cliente", _R, "faturamento dos 12 meses por classe de recorrência",
           _soma_tabela("vendas_classes", "receita_12m"), modelos=("vendas",)),
    Medida("Clientes por classe", "Classes de cliente", _N, "clientes em cada classe de recorrência",
           _soma_tabela("vendas_classes", "clientes"), modelos=("vendas",)),
    Medida("% da receita 12m", "Classes de cliente", _P, "fatia da classe no faturamento de 12 meses",
           _soma_tabela("vendas_classes", "pct_receita"), modelos=("vendas",)),
    Medida("WAPE do faturamento (backtest)", "Backtest", _P, "WAPE ponderado pelo nº de pares do backtest de faturamento",
           _ponderada_backtest("wape", _KPIS_VENDAS), modelos=("vendas",)),
    Medida("Viés do faturamento (backtest)", "Backtest", _P, "bias_pct ponderado, backtest de faturamento",
           _ponderada_backtest("bias_pct", _KPIS_VENDAS), modelos=("vendas",)),
    Medida("Cobertura p10-p90 do faturamento (backtest)", "Backtest", _P, "fração do faturamento realizado dentro de "
           "[p10, p90]", _ponderada_backtest("cobertura", _KPIS_VENDAS), modelos=("vendas",)),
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


def medidas(sem: Semantico) -> tuple[Medida, ...]:
    return tuple(m for m in MEDIDAS if sem.nome in m.modelos)


def _colunas_fato(nome: str) -> tuple[Col, ...]:
    k = contrato(nome)
    return tuple(Col(c.nome, c.tipo, c.descricao) for c in k.colunas) + DERIVADAS.get(nome, ())


def _particao(nome: str, modo: str, m: str | None = None, entidade: str | None = None,
              schema: str = SCHEMA_GOLD) -> list[str]:
    if modo == "directlake":
        return [f"{T}partition {_nome(nome)} = entity", f"{T * 2}mode: directLake", f"{T * 2}source",
                f"{T * 3}entityName: {entidade}", f"{T * 3}schemaName: {schema}",
                f"{T * 3}expressionSource: DatabaseQuery", ""]
    return [f"{T}partition {_nome(nome)} = m", f"{T * 2}mode: import", f"{T * 2}source ="] + _bloco(m, 4) + [""]


def tabela_fato(nome: str, modo: str = "import", schema: str = SCHEMA_GOLD) -> str:
    k = contrato(nome)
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


def tabela_medidas(sem: Semantico, modo: str = "import") -> str:
    linhas = [f"/// medidas do modelo {sem.modelo}; colunas das fatos ficam com summarizeBy none para não somar níveis",
              "table Medidas", ""]
    for md in medidas(sem):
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
    k = contrato(nome)
    lista = ", ".join(f'"{c.nome}"' for c in k.colunas)
    tipos = ", ".join(f'{{"{c.nome}", {TIPO_M[c.tipo]}}}' for c in k.colunas)
    passos = [f'    origem = LerSaida("{k.arquivo}")', f"    colunas = Table.SelectColumns(origem, {{{lista}}})",
              f"    tipos = Table.TransformColumnTypes(colunas, {{{tipos}}})"]
    anterior = "tipos"
    for c in DERIVADAS.get(nome, ()):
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


def expressoes(sem: Semantico, modo: str = "import") -> str:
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
    for nome in sem.fatos:
        linhas += [f"/// {contrato(nome).caminho} tipado pelo contrato + chaves derivadas", f"expression base_{nome} ="]
        linhas += _bloco(_base_m(nome), 2) + ["", f"{T}annotation PBI_ResultType = Table", ""]
    return "\n".join(linhas)


def relacionamentos(sem: Semantico) -> str:
    linhas: list[str] = []
    for fato, col, dim, chave in relacoes(sem):
        linhas += [f"relationship {fato}_{col}__{dim}", f"{T}fromColumn: {fato}.{col}", f"{T}toColumn: {dim}.{chave}", ""]
    return "\n".join(linhas)


def modelo(sem: Semantico) -> str:
    tabelas = [*sem.fatos, *sem.dimensoes, "Medidas"]
    return "\n".join([
        "model Model", f"{T}culture: pt-BR", f"{T}defaultPowerBIDataSourceVersion: powerBI_V3",
        f"{T}discourageImplicitMeasures", f"{T}sourceQueryCulture: pt-BR", "",
        *(f"ref table {_nome(t)}" for t in tabelas), "", "ref cultureInfo pt-BR", ""])


def colunas_do_modelo(sem: Semantico) -> dict[str, list[str]]:
    """tabela → colunas visíveis e ocultas do modelo (fatos com derivadas e dimensões)."""
    out = {n: [c.nome for c in _colunas_fato(n)] for n in sem.fatos}
    out.update({d.nome: [c.nome for c in d.colunas] for d in dimensoes(sem)})
    return out


def tabelas_gold(sem: Semantico) -> list[str]:
    """Tabelas da Gold que o modelo DirectLake exige (todas precisam existir no schema antes de criar o item)."""
    return [PREFIXO_GOLD + n for n in (*sem.fatos, *sem.dimensoes)]


def prep_ai(sem: Semantico) -> dict[str, str]:
    """Arquivos do *Prep data for AI* (pasta `prep_ai/<modelo>/`): instruções, respostas verificadas e esquema de IA."""
    import json
    cols, meds = colunas_do_modelo(sem), [m.nome for m in medidas(sem) if not m.oculta]
    return {"instrucoes_ia.md": linguagem.instrucoes_ia(sem.nome),
            "respostas_verificadas.json": json.dumps(list(linguagem.respostas(sem.nome)), ensure_ascii=False,
                                                     indent=2) + "\n",
            "esquema_ia.json": json.dumps(linguagem.esquema_ia(cols, meds), ensure_ascii=False, indent=2) + "\n"}


def arquivos(sem: Semantico, modo: str = "import", schema: str = SCHEMA_GOLD) -> dict[str, str]:
    """Caminho relativo à pasta do modelo → conteúdo."""
    if modo not in ("import", "directlake"):
        raise ValueError(f"modo desconhecido: {modo}")
    out = {
        "definition.pbism": '{\n  "version": "4.0",\n  "settings": {}\n}\n',
        "definition/database.tmdl": f"database\n{T}compatibilityLevel: 1604\n",
        "definition/model.tmdl": modelo(sem),
        "definition/expressions.tmdl": expressoes(sem, modo),
        "definition/relationships.tmdl": relacionamentos(sem),
        "definition/tables/Medidas.tmdl": tabela_medidas(sem, modo),
        "definition/cultures/pt-BR.tmdl": linguagem.cultura(colunas_do_modelo(sem), [m.nome for m in medidas(sem)]),
    }
    for nome in sem.fatos:
        out[f"definition/tables/{nome}.tmdl"] = tabela_fato(nome, modo, schema)
    for d in dimensoes(sem):
        out[f"definition/tables/{d.nome}.tmdl"] = tabela_dim(d, modo, schema)
    return out


def gravar(sem: Semantico, destino: Path, modo: str = "import", schema: str = SCHEMA_GOLD) -> list[Path]:
    escritos = []
    for rel, texto in arquivos(sem, modo, schema).items():
        p = destino / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8", newline="\n")
        escritos.append(p)
    return escritos


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--semantico", choices=(*SEMANTICOS, "todos"), default="todos")
    ap.add_argument("--modo", choices=("import", "directlake", "todos"), default="todos")
    ap.add_argument("--schema", default=SCHEMA_GOLD, help="schema Gold (D31); só numa cópia fora do git")
    ap.add_argument("--saida", type=Path, help="pasta destino (padrão: as definições versionadas)")
    ap.add_argument("--listar", action="store_true", help="lista as tabelas da Gold que cada modelo exige e sai")
    a = ap.parse_args(argv)
    sems = tuple(SEMANTICOS.values()) if a.semantico == "todos" else (SEMANTICOS[a.semantico],)
    if a.listar:
        for s in sems:
            print(f"{s.modelo}: {', '.join(tabelas_gold(s))}")
        return
    if a.schema != SCHEMA_GOLD and not a.saida:
        ap.error("com --schema preenchido, informe --saida fora do git (o versionado fica com o marcador)")
    modos = ("import", "directlake") if a.modo == "todos" else (a.modo,)
    for s in sems:
        for modo in modos:
            destino = (a.saida / s.pasta(modo).name) if a.saida else s.pasta(modo)
            for p in gravar(s, destino, modo, a.schema):
                print(p)
        if not a.saida:
            s.pasta_prep_ai.mkdir(parents=True, exist_ok=True)
            for nome, texto in prep_ai(s).items():
                (s.pasta_prep_ai / nome).write_text(texto, encoding="utf-8", newline="\n")
                print(s.pasta_prep_ai / nome)


if __name__ == "__main__":
    main()
