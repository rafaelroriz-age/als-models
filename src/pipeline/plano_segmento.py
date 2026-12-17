"""T161: segmento pelo plano de análise, para enxergar a terceirização (reunião de 14/12/2026; docs_fabric/43 §4).

Distribuidores de lubrificante (Mobil, Shell, Vibra, Iconic) e revendas mandam amostras dos clientes deles, mas ficam
no segmento do distribuidor ("Lubricants") ou sem segmento. O plano de análise de cada amostra diz para que aplicação
ela foi feita (ex.: plano de diesel marítimo → Marine). Aqui:

1. **Mapa plano → segmento** nos clientes com segmento confiável (fora de `ALVO`): para cada plano, o segmento com
   mais amostras e a **pureza** (parcela desse segmento). Confiança alta ≥ 0,9, média ≥ 0,6 (mesma régua da D63),
   com pelo menos `min_amostras` amostras na base.
2. **Segmento inferido** das amostras dos clientes-alvo (`Lubricants` e `sem_segmento`): o segmento do plano, só com
   confiança alta ou média. Amostra com vários planos conta 1/n em cada (peso).

Não muda o segmento oficial: é uma coluna para o Diego e o Icaro decidirem. Funções puras em pandas; a consulta do
Fabric é `sql_plano_cliente`.
"""
from __future__ import annotations

import pandas as pd

ALVO = ("Lubricants", "sem_segmento")
PUREZA_ALTA, PUREZA_MEDIA = 0.9, 0.6
MIN_AMOSTRAS = 30
COLUNAS_GOLD = ["data_corte", "plano_id", "plano_nome", "aplicacao", "amostras_base", "segmento_top", "pureza",
                "segundo_segmento", "confianca", "amostras_alvo"]


def sql_plano_cliente(lakehouse: str, desde: pd.Timestamp, corte: pd.Timestamp, schema: str = "bronze_s360") -> str:
    """cliente S360 × plano de análise nos meses [desde, corte): amostras com peso 1/(nº de planos da amostra) e o
    nome/aplicação do plano (tradução pt quando houver). Só SELECT."""
    t = lambda n: f"`{lakehouse}`.{schema}.{n}"  # noqa: E731
    d0, d1 = pd.Timestamp(desde).strftime("%Y-%m-%d"), pd.Timestamp(corte).strftime("%Y-%m-%d")
    data = "COALESCE(a.data_coleta, a.data_entrada_laboratorio)"
    return f"""
        WITH ap AS (
          SELECT a.id AS amostra_id, a.cliente_id, p.plano_analise_id AS plano_id
          FROM {t('amostra')} a JOIN {t('amostra_plano_analise')} p ON p.amostra_id = a.id
          WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND {data} >= '{d0}' AND {data} < '{d1}'),
        n AS (SELECT amostra_id, COUNT(DISTINCT plano_id) AS np FROM ap GROUP BY amostra_id),
        tr AS (SELECT plano_analise_id,
                      COALESCE(max_by(nome, CASE WHEN lower(locale) LIKE 'pt%' THEN 1 ELSE 0 END), MAX(nome)) AS nome,
                      COALESCE(max_by(aplicacao, CASE WHEN lower(locale) LIKE 'pt%' THEN 1 ELSE 0 END),
                               MAX(aplicacao)) AS aplicacao
               FROM {t('plano_analise_traducao')} GROUP BY plano_analise_id)
        SELECT ap.cliente_id, ap.plano_id, tr.nome AS plano_nome, tr.aplicacao,
               SUM(CAST(1 AS DOUBLE) / n.np) AS amostras, COUNT(DISTINCT ap.amostra_id) AS amostras_brutas
        FROM ap JOIN n ON n.amostra_id = ap.amostra_id LEFT JOIN tr ON tr.plano_analise_id = ap.plano_id
        GROUP BY ap.cliente_id, ap.plano_id, tr.nome, tr.aplicacao"""


def _confianca(pureza: float, n: float, min_amostras: int) -> str:
    if n < min_amostras:
        return "pouca_base"
    return "alta" if pureza >= PUREZA_ALTA else "media" if pureza >= PUREZA_MEDIA else "baixa"


def com_segmento(pc: pd.DataFrame, segmento_cliente: pd.DataFrame) -> pd.DataFrame:
    """`pc` (saída do SQL) + segmento oficial do cliente S360 (`segmento_cliente`: cliente_id, entidade_id,
    cliente_nome, segmento). Cliente sem segmento vira `sem_segmento`."""
    s = segmento_cliente.assign(cliente_id=pd.to_numeric(segmento_cliente["cliente_id"]).astype("int64"))
    out = pc.assign(cliente_id=pd.to_numeric(pc["cliente_id"]).astype("int64")).merge(s, on="cliente_id", how="left")
    out["segmento"] = out["segmento"].fillna("sem_segmento").replace("", "sem_segmento")
    return out


def mapa(df: pd.DataFrame, alvo: tuple[str, ...] = ALVO, min_amostras: int = MIN_AMOSTRAS) -> pd.DataFrame:
    """Plano → segmento nos clientes fora do alvo; `amostras_alvo` = peso das amostras do alvo nesse plano."""
    base = df[~df["segmento"].isin(alvo)]
    g = base.groupby(["plano_id", "segmento"])["amostras"].sum().reset_index()
    tot = g.groupby("plano_id")["amostras"].sum().rename("amostras_base")
    g = g.sort_values(["plano_id", "amostras", "segmento"], ascending=[True, False, True])
    top = g.drop_duplicates("plano_id").set_index("plano_id")
    seg2 = g.groupby("plano_id").nth(1).set_index("plano_id")["segmento"] if len(g) else pd.Series(dtype=str)
    m = pd.DataFrame({"segmento_top": top["segmento"], "amostras_base": tot})
    m["pureza"] = top["amostras"] / m["amostras_base"]
    m["segundo_segmento"] = seg2.reindex(m.index)
    m["confianca"] = [_confianca(p, n, min_amostras) for p, n in zip(m["pureza"], m["amostras_base"])]
    nomes = df.drop_duplicates("plano_id").set_index("plano_id")[["plano_nome", "aplicacao"]]
    m = m.join(nomes, how="left")
    m["amostras_alvo"] = df[df["segmento"].isin(alvo)].groupby("plano_id")["amostras"].sum().reindex(m.index).fillna(0)
    m = m.reset_index()
    # planos usados só pelo alvo: sem base para inferir
    so_alvo = df[df["segmento"].isin(alvo) & ~df["plano_id"].isin(m["plano_id"])]
    if len(so_alvo):
        x = so_alvo.groupby("plano_id").agg(amostras_alvo=("amostras", "sum"), plano_nome=("plano_nome", "first"),
                                            aplicacao=("aplicacao", "first")).reset_index()
        x = x.assign(segmento_top=pd.NA, amostras_base=0.0, pureza=pd.NA, segundo_segmento=pd.NA, confianca="sem_base")
        m = pd.concat([m, x[m.columns]], ignore_index=True)
    return m.sort_values("amostras_alvo", ascending=False, ignore_index=True)


def inferir(df: pd.DataFrame, m: pd.DataFrame, alvo: tuple[str, ...] = ALVO) -> pd.DataFrame:
    """Amostras do alvo com o segmento inferido pelo plano (só confiança alta ou média; senão `nao_inferido`)."""
    ok = m[m["confianca"].isin(["alta", "media"])].set_index("plano_id")["segmento_top"]
    a = df[df["segmento"].isin(alvo)].copy()
    a["segmento_inferido"] = a["plano_id"].map(ok).fillna("nao_inferido")
    return a


def por_cliente(a: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por cliente-alvo: amostras (peso), parcela inferida e os 3 segmentos inferidos principais."""
    if a.empty:
        return pd.DataFrame(columns=["entidade_id", "cliente_nome", "segmento", "amostras", "pct_inferida",
                                     "segmento_inferido_principal", "distribuicao"])
    chave = ["entidade_id", "cliente_nome", "segmento"]
    a = a.assign(entidade_id=a["entidade_id"].fillna("s360:" + a["cliente_id"].astype(str)),
                 cliente_nome=a["cliente_nome"].fillna(""))
    g = a.groupby(chave + ["segmento_inferido"])["amostras"].sum().reset_index()
    tot = g.groupby(chave)["amostras"].sum().rename("amostras")
    inf = g[g["segmento_inferido"] != "nao_inferido"]
    pct = (inf.groupby(chave)["amostras"].sum() / tot).rename("pct_inferida")
    inf = inf.sort_values(chave + ["amostras"], ascending=[True, True, True, False])
    princ = inf.drop_duplicates(chave).set_index(chave)["segmento_inferido"].rename("segmento_inferido_principal")
    partes = {}
    for k, x in inf.groupby(chave, sort=False):
        soma = x["amostras"].sum()
        partes[k] = "; ".join(f"{s} {v / soma:.0%}" for s, v in zip(x["segmento_inferido"].head(3), x["amostras"].head(3)))
    dist = pd.Series(partes, name="distribuicao", dtype=object)
    if len(dist):
        dist.index = pd.MultiIndex.from_tuples(dist.index, names=chave)
    out = pd.concat([tot, pct, princ, dist], axis=1).reset_index()
    out["pct_inferida"] = out["pct_inferida"].fillna(0.0)
    return out.sort_values("amostras", ascending=False, ignore_index=True)


def resumo(df: pd.DataFrame, m: pd.DataFrame, a: pd.DataFrame, alvo: tuple[str, ...] = ALVO) -> dict:
    tot_alvo = float(a["amostras"].sum())
    inferidas = a[a["segmento_inferido"] != "nao_inferido"]
    por_seg = inferidas.groupby("segmento_inferido")["amostras"].sum().sort_values(ascending=False)
    por_origem = {s: {"amostras": round(float(a.loc[a["segmento"] == s, "amostras"].sum())),
                      "pct_inferida": round(float(inferidas.loc[inferidas["segmento"] == s, "amostras"].sum())
                                            / max(float(a.loc[a["segmento"] == s, "amostras"].sum()), 1e-9), 4)}
                  for s in alvo}
    return {
        "planos": int(m["plano_id"].nunique()),
        "planos_confianca": {k: int(v) for k, v in m["confianca"].value_counts().items()},
        "amostras_total": round(float(df["amostras"].sum())),
        "amostras_alvo": round(tot_alvo),
        "pct_alvo_inferida": round(float(inferidas["amostras"].sum()) / tot_alvo, 4) if tot_alvo else None,
        "por_origem": por_origem,
        "segmentos_inferidos": {str(k): round(float(v)) for k, v in por_seg.head(15).items()},
    }
