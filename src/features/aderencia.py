"""T143 (docs_fabric/37 R1/R2): aderência hierárquica = compartimentos coletados ÷ compartimentos cadastrados.

O churn é progressivo (R1): o cliente corta compartimentos, depois equipamentos, depois para de enviar. A aderência
mede em que ponto dessa escada cada grupo está. Um equipamento com 6 compartimentos cadastrados e 1 coletado nos
últimos 12 meses tem 17% de aderência.

Duas fontes, o mesmo resultado (`tabela`):

- **cadastro** (`equipamentos_do_cadastro`): compartimentos ativos de `bronze_s360.compartimento` (denominador) e os que
  tiveram amostra na janela (numerador). É a medida final; só roda no Fabric (notebook `als_60_aderencia_hierarquica`).
- **proxy** (`equipamentos_proxy`): sem o cadastro, "cadastrado" = máximo de compartimentos coletados num mês em 36
  meses e "coletado" = o mesmo máximo nos últimos 12 (a conta do rascunho T139). Serve para o piloto na base local e
  subestima o denominador (compartimento nunca coletado não aparece).

Pandas puro, igual local e no Fabric. Não grava nada; o contrato da saída é `ADERENCIA_HIERARQUICA` em
`src/serving/contrato.py` (tabela `als_fc_aderencia_hierarquica`).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

NIVEIS = ("geral", "cliente", "familia", "compartimento")
TODOS = "todos"
SEM = "sem_informacao"
FAIXAS = ("parou", "parcial", "pleno")   # coletado = 0 | 0 < coletado < cadastrado | coletado = cadastrado
COLUNAS_EQ = ["equipamento_id", "entidade", "familia", "cadastrados", "coletados"]
COLUNAS = ["nivel", "entidade_id", "familia", "tipo_compartimento", "equipamentos", "equipamentos_multi",
           "compartimentos_cadastrados", "compartimentos_coletados", "aderencia", "equipamentos_parados",
           "equipamentos_parciais", "equipamentos_plenos", "piloto", "base", "data_corte"]


@dataclass(frozen=True)
class ParametrosAderencia:
    janela_meses: int = 12        # janela de coleta ("coletado" = amostra nos 12 meses antes do corte)
    historico_meses: int = 36     # janela do proxy para estimar o "cadastrado"
    min_compartimentos: int = 2   # equipamento com 1 compartimento não tem corte parcial: fica fora do piloto
    n_piloto: int = 10            # clientes do grupo-piloto
    min_equipamentos: int = 5     # cliente só entra no piloto com ao menos N equipamentos multi-compartimento


def _texto(s: pd.Series, vazio: str) -> pd.Series:
    t = s.astype("string").str.strip()
    return t.where(t.notna() & (t != "") & (t.str.lower() != "<na>"), vazio).astype(object)


def equipamentos_do_cadastro(cadastro: pd.DataFrame, coleta: pd.DataFrame, corte, p: ParametrosAderencia =
                             ParametrosAderencia()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(equipamentos, compartimentos) a partir do cadastro real.

    `cadastro`: uma linha por compartimento ativo [compartimento_id, equipamento_id, tipo_compartimento] e, se houver,
    [familia, entidade]. `coleta`: [compartimento_id, data] (uma linha por amostra não excluída, qualquer data).
    Coletado = ao menos uma amostra em [corte − janela, corte). Compartimento duplicado no cadastro conta uma vez.
    A `entidade` vem de `atribuir_entidade`.
    """
    corte = pd.Timestamp(corte)
    ini = corte - pd.DateOffset(months=p.janela_meses)
    c = cadastro.drop_duplicates("compartimento_id").copy()
    for col in ("familia", "entidade"):
        if col not in c:
            c[col] = pd.NA
    k = coleta.assign(data=pd.to_datetime(coleta["data"]))
    k = k[(k["data"] >= ini) & (k["data"] < corte)]
    c["coletado"] = c["compartimento_id"].isin(k["compartimento_id"]).astype(int)
    c["familia"], c["entidade"] = _texto(c["familia"], SEM), _texto(c["entidade"], SEM)
    c["tipo_compartimento"] = _texto(c["tipo_compartimento"], SEM)
    eq = (c.groupby("equipamento_id").agg(entidade=("entidade", "first"), familia=("familia", "first"),
                                          cadastrados=("compartimento_id", "size"), coletados=("coletado", "sum"))
          .reset_index())
    return eq[COLUNAS_EQ], c[["equipamento_id", "entidade", "familia", "tipo_compartimento", "coletado"]]


def atribuir_entidade(cadastro: pd.DataFrame, coleta: pd.DataFrame, mapa: pd.DataFrame) -> pd.DataFrame:
    """Põe `entidade` no cadastro: o cliente do equipamento é o de mais amostras na `coleta` (empate: o da amostra mais
    recente), levado à entidade pela ponte `mapa` [cliente_id, entidade] (`features.base.mapear_s360`). Passe a coleta
    de 36 meses, não a de 12: o equipamento que parou há um ano ainda é do cliente, e sem ele a aderência do cliente
    sairia maior do que é. Equipamento sem nenhuma amostra fica sem entidade."""
    k = coleta.merge(cadastro[["compartimento_id", "equipamento_id"]].drop_duplicates("compartimento_id"),
                     on="compartimento_id").merge(mapa[["cliente_id", "entidade"]], on="cliente_id")
    k = k.assign(data=pd.to_datetime(k["data"]), n=k["n"] if "n" in k else 1)   # `n`: amostras já agregadas (SQL)
    n = k.groupby(["equipamento_id", "entidade"]).agg(n=("n", "sum"), ultima=("data", "max")).reset_index()
    n = n.sort_values(["equipamento_id", "n", "ultima"], ascending=[True, False, False]).drop_duplicates("equipamento_id")
    return cadastro.drop(columns=["entidade"], errors="ignore").merge(n[["equipamento_id", "entidade"]],
                                                                    on="equipamento_id", how="left")


def equipamentos_proxy(base: pd.DataFrame, corte, p: ParametrosAderencia = ParametrosAderencia()) -> pd.DataFrame:
    """Proxy da base equipamento × mês [equipamento_id, periodo, compartimentos, entidade] (rascunho T139).
    Não tem família nem tipo de compartimento: `familia` sai "sem_informacao"."""
    corte = pd.Timestamp(corte)
    b = base.assign(periodo=pd.to_datetime(base["periodo"]))
    b = b[(b["periodo"] < corte) & (b["periodo"] >= corte - pd.DateOffset(months=p.historico_meses))]
    cad = b.groupby("equipamento_id").agg(entidade=("entidade", "last"), cadastrados=("compartimentos", "max"))
    b12 = b[b["periodo"] >= corte - pd.DateOffset(months=p.janela_meses)]
    col = b12.groupby("equipamento_id")["compartimentos"].max().rename("coletados")
    e = cad.join(col).fillna({"coletados": 0}).reset_index()
    e["coletados"] = np.minimum(e["coletados"], e["cadastrados"]).astype(int)
    e["cadastrados"] = e["cadastrados"].astype(int)
    e["familia"] = SEM
    e["entidade"] = _texto(e["entidade"], SEM)
    return e[COLUNAS_EQ]


def faixa(cadastrados: pd.Series, coletados: pd.Series) -> pd.Series:
    """parou (0 coletado) | parcial (corte de compartimento, o caso do churn progressivo) | pleno (todos)."""
    return pd.Series(np.where(coletados <= 0, "parou", np.where(coletados < cadastrados, "parcial", "pleno")),
                     index=cadastrados.index)


def _linha(g: pd.DataFrame, nivel: str, entidade: str, familia: str, tipo: str) -> dict:
    multi = g[g["cadastrados"] >= 2]
    f = faixa(g["cadastrados"], g["coletados"])
    cad, col = int(g["cadastrados"].sum()), int(g["coletados"].sum())
    return {"nivel": nivel, "entidade_id": entidade, "familia": familia, "tipo_compartimento": tipo,
            "equipamentos": int(len(g)), "equipamentos_multi": int(len(multi)),
            "compartimentos_cadastrados": cad, "compartimentos_coletados": col,
            "aderencia": col / cad if cad else np.nan,
            "equipamentos_parados": int((f == "parou").sum()), "equipamentos_parciais": int((f == "parcial").sum()),
            "equipamentos_plenos": int((f == "pleno").sum())}


def escolher_piloto(eq: pd.DataFrame, p: ParametrosAderencia = ParametrosAderencia()) -> list[str]:
    """Grupo-piloto: os `n_piloto` clientes com mais compartimentos cadastrados em equipamentos com 2+ compartimentos
    (onde há corte parcial para medir), exigindo `min_equipamentos` desses equipamentos. Cliente sem identificação
    fica de fora. Desempate pelo id, para a escolha ser estável entre rodadas."""
    m = eq[(eq["cadastrados"] >= p.min_compartimentos) & (eq["entidade"] != SEM)]
    if not len(m):
        return []
    g = m.groupby("entidade").agg(n=("equipamento_id", "size"), cad=("cadastrados", "sum")).reset_index()
    g = g[g["n"] >= p.min_equipamentos].sort_values(["cad", "entidade"], ascending=[False, True])
    return g["entidade"].head(p.n_piloto).tolist()


def tabela(eq: pd.DataFrame, corte, comp: pd.DataFrame | None = None, base: str = "cadastro",
           p: ParametrosAderencia = ParametrosAderencia(), piloto: list[str] | None = None) -> pd.DataFrame:
    """Saída no contrato `aderencia_hierarquica`: o geral, cada cliente com 2+ compartimentos em algum equipamento,
    cada família e, quando há `comp`, cada tipo de compartimento (nome do tipo; família × tipo também).

    `piloto` (lista de entidades; padrão `escolher_piloto`) marca os clientes do grupo-piloto. Os níveis cliente
    só trazem os do piloto, para a tabela não crescer com os ~7 mil clientes; o geral e a família cobrem todos."""
    piloto = escolher_piloto(eq, p) if piloto is None else piloto
    linhas = [{**_linha(eq, "geral", TODOS, TODOS, TODOS), "piloto": False}]
    for ent in piloto:
        g = eq[eq["entidade"] == ent]
        if len(g):
            linhas.append({**_linha(g, "cliente", ent, TODOS, TODOS), "piloto": True})
            if (g["familia"] != SEM).any():
                linhas += [{**_linha(gg, "familia", ent, fam, TODOS), "piloto": True}
                           for fam, gg in g.groupby("familia", sort=True)]
    if (eq["familia"] != SEM).any():
        linhas += [{**_linha(g, "familia", TODOS, fam, TODOS), "piloto": False} for fam, g in
                   eq.groupby("familia", sort=True) if fam != SEM]
    if comp is not None and len(comp):
        for tipo, g in comp.groupby("tipo_compartimento", sort=True):
            cad, col = len(g), int(g["coletado"].sum())
            linhas.append({"nivel": "compartimento", "entidade_id": TODOS, "familia": TODOS, "tipo_compartimento": tipo,
                           "equipamentos": int(g["equipamento_id"].nunique()), "equipamentos_multi": 0,
                           "compartimentos_cadastrados": cad, "compartimentos_coletados": col,
                           "aderencia": col / cad if cad else np.nan, "equipamentos_parados": 0,
                           "equipamentos_parciais": 0, "equipamentos_plenos": 0, "piloto": False})
    out = pd.DataFrame(linhas)
    out["base"] = base
    out["data_corte"] = pd.Timestamp(corte)
    return out[COLUNAS]


def resumo_piloto(eq: pd.DataFrame, piloto: list[str]) -> pd.DataFrame:
    """Uma linha por cliente do piloto: equipamentos, aderência, e quantos pararam, cortaram parte ou seguem plenos."""
    linhas = []
    for ent in piloto:
        g = eq[eq["entidade"] == ent]
        if len(g):
            linhas.append({k: v for k, v in _linha(g, "cliente", ent, TODOS, TODOS).items()
                           if k not in ("nivel", "familia", "tipo_compartimento")})
    return pd.DataFrame(linhas)


# ---------------------------------------------------------------- consultas do Fabric (só leitura)
def sql_cadastro(lakehouse: str, schema: str = "bronze_s360") -> str:
    """Compartimentos ativos e a família do equipamento, com o nome do tipo (tradução pt, senão qualquer)."""
    def t(nome: str) -> str:
        return f"`{lakehouse}`.{schema}.{nome}"
    return f"""
        SELECT c.id AS compartimento_id, c.equipamento_id, e.familia_equipamento_id AS familia,
               COALESCE(n.nome, CONCAT('tipo ', CAST(c.tipo_compartimento_id AS STRING))) AS tipo_compartimento
        FROM {t('compartimento')} c
        LEFT JOIN {t('equipamento')} e ON e.id = c.equipamento_id
        LEFT JOIN (SELECT tipo_compartimento_id,
                          COALESCE(MAX(CASE WHEN LOWER(locale) LIKE 'pt%' THEN nome END), MIN(nome)) AS nome
                   FROM {t('tipo_compartimento_traducao')} GROUP BY tipo_compartimento_id) n
               ON n.tipo_compartimento_id = c.tipo_compartimento_id
        WHERE COALESCE(CAST(c.ativo AS INT), 1) = 1"""


def sql_coleta(corte: pd.Timestamp, meses: int = 12) -> str:
    """Por compartimento e cliente, a última data de coleta e o número de amostras não excluídas nos `meses` antes do
    corte (view v_als_src_amostra, mesma regra de data da T14). Agregado no Spark: com 36 meses o toPandas sai do
    tamanho do cadastro, não das 8 milhões de amostras."""
    lim = pd.Timestamp(corte).strftime("%Y-%m-%d")
    ini = (pd.Timestamp(corte) - pd.DateOffset(months=meses)).strftime("%Y-%m-%d")
    data = (f"CASE WHEN a.data_coleta >= '{ini}' AND a.data_coleta < '{lim}' THEN a.data_coleta "
            f"WHEN a.data_coleta IS NULL AND a.data_entrada_laboratorio >= '{ini}' "
            f"AND a.data_entrada_laboratorio < '{lim}' THEN a.data_entrada_laboratorio END")
    return f"""
        SELECT a.compartimento_id, a.cliente_id, MAX({data}) AS data, COUNT(DISTINCT a.id) AS n
        FROM v_als_src_amostra a
        WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND a.compartimento_id IS NOT NULL
          AND ({data}) IS NOT NULL
        GROUP BY a.compartimento_id, a.cliente_id"""
