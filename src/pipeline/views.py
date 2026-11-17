"""Temp views Spark a partir de DataFrames pandas, com esquema explícito (só vivem na sessão; nenhuma tabela)."""
from __future__ import annotations

import pandas as pd


def tipos_spark(df: pd.DataFrame) -> dict[str, str]:
    """Tipo Spark por coluna (nomes de pyspark.sql.types). Coluna toda nula (ex.: `porte`) tem tipo indeterminado
    na inferência do Spark (CANNOT_DETERMINE_TYPE); aqui object vira string e float/int/data/bool têm tipo fixo."""
    out = {}
    for c, t in df.dtypes.items():
        k = str(t)
        out[c] = ("TimestampType" if k.startswith("datetime64") else "DoubleType" if k.startswith("float")
                  else "LongType" if k.lower().startswith(("int", "uint")) else "BooleanType" if k in ("bool", "boolean")
                  else "StringType")
    return out


def criar_view(spark, df: pd.DataFrame, nome: str) -> None:
    """Temp view a partir de um DataFrame pandas com esquema explícito (só vive na sessão; nenhuma tabela)."""
    from pyspark.sql import types as T

    tipos = tipos_spark(df)
    d = df.copy()
    for c, t in tipos.items():
        if t == "StringType":
            d[c] = d[c].astype(object).where(d[c].notna(), None)
            d[c] = d[c].map(lambda v: v if v is None else str(v))
    esquema = T.StructType([T.StructField(c, getattr(T, t)(), True) for c, t in tipos.items()])
    spark.createDataFrame(d, schema=esquema).createOrReplaceTempView(nome)
