"""T86: leitura única das tabelas dos relatórios, com três caminhos em ordem (docs_fabric/26 §3).

1. Semântico (`sempy.fabric.evaluate_dax`): `EVALUATE '<tabela>'` no modelo `als_consumo` ou `als_vendas`.
2. Gold por Spark: `<schema_gold>.als_fc_<tabela>`.
3. Parquet do contrato numa pasta (local, ou `Files/als_oilmodel/saida/` sem Gold).

Cada tabela usa o primeiro caminho que funcionar; o caminho usado fica em `origem` (vai para o rodapé do relatório).
Tabelas com `data_corte` (ou `data_leitura`) ficam só com a rodada mais recente. Tabela ausente nos três caminhos
fica de fora (o relatório decide se é obrigatória). Pandas puro, sem dependência do Fabric fora das chamadas.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from src.serving.contrato import contrato

_COL_DAX = re.compile(r"^.*\[(?P<c>[^\]]+)\]$")


def ultima_rodada(df: pd.DataFrame) -> pd.DataFrame:
    """Só a data de corte (ou de leitura) mais recente; sem essas colunas, a tabela inteira."""
    for col in ("data_leitura", "data_corte"):
        if col in df and len(df):
            d = pd.to_datetime(df[col])
            return df[d == d.max()].reset_index(drop=True)
    return df.reset_index(drop=True)


def _dax(semantico: str, nome: str) -> pd.DataFrame:
    import sempy.fabric as fabric  # noqa: PLC0415 - só existe no Fabric
    df = fabric.evaluate_dax(semantico, f"EVALUATE '{nome}'")
    df = pd.DataFrame(df)
    df.columns = [(_COL_DAX.match(str(c)).group("c") if _COL_DAX.match(str(c)) else str(c)) for c in df.columns]
    return df


def _gold(spark, schema_gold: str, nome: str) -> pd.DataFrame | None:
    from src.serving import gold
    tabela = f"{gold.validar_schema(schema_gold)}.{gold.nome_tabela(nome)}"
    if not spark.catalog.tableExists(tabela):
        return None
    return spark.sql(f"SELECT * FROM {tabela}").toPandas()


def _parquet(pasta: Path, nome: str) -> pd.DataFrame | None:
    try:
        arq = Path(pasta) / contrato(nome).arquivo
    except KeyError:
        arq = Path(pasta) / f"{nome}.parquet"
    return pd.read_parquet(arq) if arq.exists() else None


def ler(nomes, semantico: str | None = None, spark=None, schema_gold: str | None = None,
        pasta: str | Path | None = None, rodada: bool = True) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """({tabela: df}, {tabela: caminho usado}). `semantico` só é tentado no Fabric (sempy instalado)."""
    out: dict[str, pd.DataFrame] = {}
    origem: dict[str, str] = {}
    for nome in nomes:
        df, via = None, None
        if semantico:
            try:
                df, via = _dax(semantico, nome), f"semântico {semantico}"
            except Exception:  # noqa: BLE001 - sem sempy, sem permissão ou tabela fora do modelo: próximo caminho
                df = None
        if df is None and spark is not None and schema_gold:
            try:
                df, via = _gold(spark, schema_gold, nome), "Gold"
            except Exception:  # noqa: BLE001
                df = None
        if df is None and pasta is not None:
            df, via = _parquet(Path(pasta), nome), "parquet"
        if df is not None:
            out[nome] = ultima_rodada(df) if rodada else df
            origem[nome] = via
    return out, origem
