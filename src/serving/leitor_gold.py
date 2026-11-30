"""T86/D40: leitura única das tabelas dos relatórios, com dois caminhos em ordem (ex-`leitor_semantico`).

1. Gold por Spark: `<schema_gold>.als_fc_<tabela>`.
2. Parquet do contrato numa pasta (local, ou `Files/als_oilmodel/saida/` sem Gold).

D40 (docs_fabric/31): sem semânticos, a leitura por DAX no semântico saiu; os números dos relatórios e da
camada de medidas (`src/serving/medidas.py`) vêm da mesma Gold. Cada tabela usa o primeiro caminho que funcionar; o
caminho usado fica em `origem` (vai para o rodapé do relatório). Tabelas com `data_corte` (ou `data_leitura`) ficam só
com a rodada mais recente. Tabela ausente nos dois caminhos fica de fora (o relatório decide se é obrigatória).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.serving.contrato import contrato


def ultima_rodada(df: pd.DataFrame) -> pd.DataFrame:
    """Só a data de corte (ou de leitura) mais recente; sem essas colunas, a tabela inteira."""
    for col in ("data_leitura", "data_corte"):
        if col in df and len(df):
            d = pd.to_datetime(df[col])
            return df[d == d.max()].reset_index(drop=True)
    return df.reset_index(drop=True)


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


def ler(nomes, spark=None, schema_gold: str | None = None, pasta: str | Path | None = None,
        rodada: bool = True) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """({tabela: df}, {tabela: caminho usado})."""
    out: dict[str, pd.DataFrame] = {}
    origem: dict[str, str] = {}
    for nome in nomes:
        df, via = None, None
        if spark is not None and schema_gold:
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
