"""Gold (T56, D27/D31): grava as saídas do contrato como tabelas Delta `als_fc_<nome>` no schema Gold do lakehouse.

Regras (docs_fabric/25 §3, 13 D27 e D31):
- só tabelas com prefixo `als_fc_` (o guard de scripts/fabric_guard.py aceita só esse prefixo);
- o schema Gold é parâmetro obrigatório do notebook (`schema_gold`, sem valor padrão): sem ele nada é gravado, e o
  schema precisa existir (quem o cria é o Caio; este código não cria schema);
- política: append por `data_corte` (no acompanhamento diário da T81, por `data_leitura`: `coluna_particao` do
  contrato); regravar o mesmo corte substitui só as linhas dele (`replaceWhere`). Saída sem
  `data_corte` (alertas) é o retrato atual e substitui a tabela inteira;
- só entra saída que passou no G4 (quem chama passa só as aprovadas);
- para o semântico DirectLake (T73), as fatos levam as chaves derivadas e as dimensões `als_fc_dim_*` são gravadas
  junto (`gold_semantico.preparar`), substituídas inteiras a cada rodada;
- descrição de coluna vai nos metadados do schema (`comment`), que o Delta grava como comentário da coluna e o
  Data Agent/semântico lê.

A montagem do plano (`especificar`) é pura, sem Spark: testável local. `gravar` é a única função que usa Spark e só
roda no Fabric (nenhum agente a executa; o Rafael cola o notebook, docs 17/18).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from src.serving import gold_semantico
from src.serving.contrato import Contrato, contrato

PREFIXO = "als_fc_"
TIPO_SQL = {"str": "STRING", "int": "BIGINT", "float": "DOUBLE", "date": "DATE", "bool": "BOOLEAN"}
_SCHEMA = re.compile(r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)?$")   # `schema` ou `lakehouse.schema`


class GoldNaoConfigurado(ValueError):
    """Gravação pedida sem o schema Gold (D31) ou com nome inválido."""


@dataclass(frozen=True)
class Plano:
    saida: str
    tabela: str                       # nome completo: <schema>.als_fc_<saida>
    modo: str                         # "overwrite" (com replaceWhere vira o append do corte)
    condicao: str | None              # replaceWhere; None = substitui a tabela inteira
    colunas: tuple[tuple[str, str, bool, str], ...]   # (nome, tipo SQL, anulável, descrição)
    linhas: int
    data_corte: str | None            # valor da coluna de partição (data_corte; data_leitura no diário)


def validar_schema(schema_gold: str | None) -> str:
    s = (schema_gold or "").strip().strip("`")
    if not s:
        raise GoldNaoConfigurado("schema_gold vazio: o nome do schema Gold ainda não foi informado (D31); nada gravado")
    if not _SCHEMA.match(s):
        raise GoldNaoConfigurado(f"schema_gold inválido: {schema_gold!r} (use `schema` ou `lakehouse.schema`)")
    return s


def nome_tabela(saida: str) -> str:
    return f"{PREFIXO}{saida}"


def _condicao(k: Contrato, df: pd.DataFrame) -> tuple[str | None, str | None]:
    """replaceWhere pela coluna de partição do contrato (`data_corte`; `data_leitura` no diário, T81)."""
    col = k.coluna_particao
    if col not in k.nomes():
        return None, None
    cortes = pd.to_datetime(df[col]).dt.strftime("%Y-%m-%d").unique()
    if len(cortes) != 1:
        raise GoldNaoConfigurado(f"{k.nome}: esperava uma {col} por saída, achei {len(cortes)}")
    return f"{col} = DATE'{cortes[0]}'", str(cortes[0])


def especificar(saida: str, df: pd.DataFrame, schema_gold: str) -> Plano:
    """Plano de gravação de uma saída do contrato (sem Spark)."""
    schema = validar_schema(schema_gold)
    k = contrato(saida)
    if df is None or not len(df):
        raise GoldNaoConfigurado(f"{saida}: saída vazia, nada a gravar")
    falta = [c for c in k.nomes() if c not in df.columns]
    if falta:
        raise GoldNaoConfigurado(f"{saida}: colunas ausentes {falta}")
    condicao, corte = _condicao(k, df)
    tabela = f"{schema}.{nome_tabela(saida)}"
    cols = tuple((c.nome, TIPO_SQL[c.tipo], c.anulavel, c.descricao) for c in k.colunas)
    # chaves derivadas do semântico DirectLake (T73), quando a saída já vem com elas (gold_semantico.preparar)
    cols += tuple((n, "STRING", True, d) for n, d in gold_semantico.DERIVADAS_GOLD.get(saida, ()) if n in df.columns)
    return Plano(saida, tabela, "overwrite", condicao, cols, len(df), corte)


def registros(plano: Plano, df: pd.DataFrame) -> list[tuple]:
    """Linhas em tipos Python nativos, na ordem do contrato (None no lugar de NaN/NaT)."""
    out = []
    tipos = [c[1] for c in plano.colunas]
    for linha in df[[c[0] for c in plano.colunas]].itertuples(index=False, name=None):
        reg = []
        for v, t in zip(linha, tipos):
            if v is None or (not isinstance(v, str) and pd.isna(v)):
                reg.append(None)
            elif t == "DATE":
                reg.append(pd.Timestamp(v).date())
            elif t == "BIGINT":
                reg.append(int(v))
            elif t == "DOUBLE":
                reg.append(float(v))
            elif t == "BOOLEAN":
                reg.append(bool(v))
            else:
                reg.append(str(v))
        out.append(tuple(reg))
    return out


def _schema_spark(plano: Plano):
    from pyspark.sql import types as T
    mapa = {"STRING": T.StringType(), "BIGINT": T.LongType(), "DOUBLE": T.DoubleType(),
            "DATE": T.DateType(), "BOOLEAN": T.BooleanType()}
    return T.StructType([T.StructField(n, mapa[t], a, {"comment": d} if d else {}) for n, t, a, d in plano.colunas])


def gravar(spark, saidas: dict[str, pd.DataFrame], schema_gold: str | None, aprovadas: list[str] | None = None) -> list[dict]:
    """Grava as saídas aprovadas no G4 como Delta `<schema_gold>.als_fc_<saida>`. Só roda no Fabric.
    Levanta GoldNaoConfigurado antes de tocar em qualquer tabela se o schema não foi informado ou não existe."""
    schema = validar_schema(schema_gold)
    if not spark.catalog.databaseExists(schema):
        raise GoldNaoConfigurado(f"schema {schema!r} não existe no lakehouse; o Caio precisa criá-lo (D31). Nada gravado")
    nomes = [n for n in saidas if aprovadas is None or n in aprovadas]
    # fatos com as chaves derivadas + dimensões do semântico DirectLake (T73); dimensões só com forecast_consumo
    saidas = gold_semantico.preparar({n: saidas[n] for n in nomes})
    nomes = list(saidas)
    planos = {n: especificar(n, saidas[n], schema) for n in nomes}   # valida tudo antes de gravar a primeira
    rel = []
    for n, plano in planos.items():
        sdf = spark.createDataFrame(registros(plano, saidas[n]), schema=_schema_spark(plano))
        als_fc_tabela = plano.tabela
        w = sdf.write.format("delta").mode(plano.modo)
        if plano.condicao:
            w = w.option("replaceWhere", plano.condicao).option("mergeSchema", "true")
        else:
            w = w.option("overwriteSchema", "true")
        w.saveAsTable(als_fc_tabela)
        rel.append({"saida": n, "tabela": als_fc_tabela, "linhas": plano.linhas, "data_corte": plano.data_corte,
                    "condicao": plano.condicao})
    return rel
