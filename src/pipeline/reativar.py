"""T162: máquinas a reativar (reunião de validação de 14/12/2026, Icaro; docs_fabric/43 §5).

Equipamento que "pingou e sumiu": mandou poucas amostras na vida (padrão: 1 ou 2), começou a coletar há pouco (padrão:
1ª amostra nos últimos 36 meses) e está sem coleta há mais que a janela da família (de-para da T154; sem família,
6 meses), com o cadastro ainda ativo. É o caso dos revendedores de máquinas (o equipamento faz as primeiras coletas na
garantia e some) e de clientes que cadastram e não seguem o plano. Cada máquina vale as amostras por ano da família
(`AMOSTRAS_ANO_PADRAO` = 2: um compartimento semestral, conservador; a frequência da família na Calculadora soma todos
os compartimentos e superestima: em 17/12 daria 667 mil amostras/ano para 95,7 mil máquinas) como oportunidade.

Marca o cliente como **revenda** quando a maior parte das máquinas dele tem vida curta (`share_vida_curta` ≥
`limiar_revenda` com pelo menos `min_equip_revenda` máquinas) ou quando o nome tem termo de revenda/concessionária.

Funções puras em pandas; o notebook `als_61_reuniao_validacao` faz a consulta no Fabric (`sql_equipamentos`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

AMOSTRAS_ANO_PADRAO = 2.0   # 1 compartimento, coleta semestral: estimativa conservadora para máquina que pingou e sumiu
COLUNAS_GOLD = ["data_corte", "equipamento_id", "entidade_id", "cliente_nome", "unidade_id", "unidade_nome",
                "segmento", "familia", "modelo", "tag_frota", "laboratorio", "amostras_vida", "primeira_coleta",
                "ultima_coleta", "meses_sem_coleta", "janela_meses", "amostras_ano_estimadas", "cliente_revenda"]
_RX_REVENDA = re.compile(r"\b(?:TRATORES|MAQUINAS|MÁQUINAS|CONCESSIONARIA|CONCESSIONÁRIA|DEALER|DISTRIBUIDORA|"
                         r"VEICULOS|VEÍCULOS|EQUIPAMENTOS)\b", re.I)


@dataclass(frozen=True)
class ParametrosReativar:
    max_amostras: int = 2           # "mandou 1 ou 2 amostras e parou" (Icaro, 14/12)
    meses_inicio: int = 36          # 1ª amostra nos últimos N meses (máquina "nova" na base)
    janela_padrao: float = 6.0      # meses sem coleta para considerar parada, sem janela da família
    limiar_revenda: float = 0.6     # parcela das máquinas com vida curta que marca o cliente como revenda
    min_equip_revenda: int = 20


def sql_equipamentos(lakehouse: str, corte: pd.Timestamp, schema: str = "bronze_s360") -> str:
    """Uma linha por equipamento com amostra: amostras na vida (não excluídas), 1ª e última coleta, cliente, unidade e
    laboratório da última amostra, família, modelo, tag de frota e se o cadastro está ativo. Só SELECT."""
    t = lambda n: f"`{lakehouse}`.{schema}.{n}"  # noqa: E731
    lim = pd.Timestamp(corte).strftime("%Y-%m-%d")
    data = (f"CASE WHEN a.data_coleta >= '2000-01-01' AND a.data_coleta < '{lim}' THEN a.data_coleta "
            f"WHEN a.data_entrada_laboratorio >= '2000-01-01' AND a.data_entrada_laboratorio < '{lim}' "
            f"THEN a.data_entrada_laboratorio END")
    return f"""
        WITH x AS (
          SELECT c.equipamento_id, a.id, a.cliente_id, a.laboratorio_id, {data} AS d
          FROM {t('amostra')} a JOIN {t('compartimento')} c ON c.id = a.compartimento_id
          WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0)
        SELECT e.id AS equipamento_id, e.familia_equipamento_id AS familia, e.modelo, e.tag_frota,
               COALESCE(CAST(e.ativo AS INT), 1) AS ativo, s.amostras_vida, s.primeira_coleta, s.ultima_coleta,
               s.cliente_id, s.laboratorio_id
        FROM (SELECT equipamento_id, COUNT(DISTINCT id) AS amostras_vida, MIN(d) AS primeira_coleta,
                     MAX(d) AS ultima_coleta, max_by(cliente_id, d) AS cliente_id,
                     max_by(laboratorio_id, d) AS laboratorio_id
              FROM x WHERE d IS NOT NULL GROUP BY equipamento_id) s
        JOIN {t('equipamento')} e ON e.id = s.equipamento_id"""


def amostras_ano_familia(freq: pd.DataFrame | None) -> pd.Series:
    """Amostras por ano de uma máquina de cada `familia_equipamento_id` (texto), pela Calculadora (T148/T154): soma das
    `coletas_ano` dos compartimentos da família (variante sem diesel quando houver), mediana entre as famílias que
    caem no mesmo id. De-para baixo fica de fora (como a janela); sem tabela, série vazia."""
    if freq is None or not len(freq) or "familia_equipamento_id" not in freq:
        return pd.Series(dtype=float, name="amostras_ano")
    f = freq.copy()
    if "de_para" in f:
        f = f[f["de_para"].astype(str).str.startswith("casado") & (f["de_para"].astype(str) != "casado_baixa")]
    if "variante" in f and (f["variante"] == "sem_diesel").any():
        f = f[f["variante"].isin(["sem_diesel"]) | ~f["familia"].isin(f.loc[f["variante"] == "sem_diesel", "familia"])]
    f["coletas_ano"] = pd.to_numeric(f["coletas_ano"], errors="coerce")
    por_fam = f.groupby(["familia", "familia_equipamento_id"], dropna=True)["coletas_ano"].sum().reset_index()
    por_fam["_id"] = por_fam["familia_equipamento_id"].astype(str).str.split(";")
    por_fam = por_fam.explode("_id")
    por_fam["_id"] = por_fam["_id"].str.strip()
    por_fam = por_fam[por_fam["_id"].ne("") & por_fam["coletas_ano"].gt(0)]
    return por_fam.groupby("_id")["coletas_ano"].median().rename("amostras_ano")


def _meses(de: pd.Series, ate: pd.Timestamp) -> pd.Series:
    de = pd.to_datetime(de)
    return (ate.year - de.dt.year) * 12 + (ate.month - de.dt.month)


def maquinas(eq: pd.DataFrame, corte: pd.Timestamp, janelas: pd.Series | None = None,
             amostras_ano: pd.Series | None = None, p: ParametrosReativar = ParametrosReativar()) -> pd.DataFrame:
    """Marca as máquinas a reativar. `eq`: saída de `sql_equipamentos` (+ entidade_id, cliente_nome, unidade_nome,
    segmento, laboratorio se já resolvidos). `janelas`/`amostras_ano`: séries indexadas por família (texto)."""
    corte = pd.Timestamp(corte)
    e = eq.copy()
    e["familia"] = e["familia"].astype("string").str.replace(r"\.0$", "", regex=True)
    e["janela_meses"] = e["familia"].map(janelas if janelas is not None else pd.Series(dtype=float))
    e["janela_meses"] = pd.to_numeric(e["janela_meses"], errors="coerce").fillna(p.janela_padrao)
    ult = corte - pd.DateOffset(months=1)
    e["meses_sem_coleta"] = _meses(e["ultima_coleta"], ult)
    ini = corte - pd.DateOffset(months=p.meses_inicio)
    vida_curta = (e["amostras_vida"] <= p.max_amostras) & (pd.to_datetime(e["primeira_coleta"]) >= ini)
    e["vida_curta"] = vida_curta
    e["a_reativar"] = vida_curta & (e["meses_sem_coleta"] >= e["janela_meses"]) & (e["ativo"].fillna(1) == 1)
    fam = amostras_ano if amostras_ano is not None else pd.Series(dtype=float)
    e["amostras_ano_estimadas"] = pd.to_numeric(e["familia"].map(fam), errors="coerce").fillna(AMOSTRAS_ANO_PADRAO)
    for c in ("entidade_id", "cliente_nome", "unidade_nome", "segmento", "laboratorio"):
        if c not in e:
            e[c] = pd.NA
    e["unidade_id"] = e["cliente_id"].astype("string")
    e["entidade_id"] = e["entidade_id"].fillna("s360:" + e["unidade_id"])
    # revenda: pelo perfil (maioria das máquinas com vida curta) ou pelo nome
    perfil = e.groupby("entidade_id").agg(n=("equipamento_id", "size"), curta=("vida_curta", "mean"))
    rev = (perfil["n"] >= p.min_equip_revenda) & (perfil["curta"] >= p.limiar_revenda)
    e["cliente_revenda"] = e["entidade_id"].map(rev).fillna(False).astype(bool)
    nome = e["cliente_nome"].fillna(e["unidade_nome"]).astype("string").fillna("")
    e["cliente_revenda"] |= nome.str.contains(_RX_REVENDA, na=False)
    e["data_corte"] = corte
    return e


def tabela(e: pd.DataFrame) -> pd.DataFrame:
    """Só as máquinas a reativar, nas colunas da Gold, da maior oportunidade para a menor."""
    out = e[e["a_reativar"]].copy()
    for c in ("modelo", "tag_frota"):
        if c not in out:
            out[c] = pd.NA
    out["equipamento_id"] = out["equipamento_id"].astype("int64").astype(str)
    return out[COLUNAS_GOLD].sort_values(["cliente_revenda", "entidade_id", "ultima_coleta"],
                                         ascending=[False, True, False], ignore_index=True)


def por_cliente(t: pd.DataFrame, e: pd.DataFrame) -> pd.DataFrame:
    """Painel por cliente: máquinas a reativar, parque com amostra, % a reativar e amostras/ano em jogo."""
    base = e.groupby("entidade_id").agg(maquinas_com_amostra=("equipamento_id", "size"))
    g = (t.groupby(["entidade_id", "cliente_nome", "segmento", "cliente_revenda"], dropna=False)
         .agg(maquinas_a_reativar=("equipamento_id", "size"), amostras_ano_em_jogo=("amostras_ano_estimadas", "sum"),
              ultima_coleta_mais_recente=("ultima_coleta", "max")).reset_index())
    g = g.merge(base, on="entidade_id", how="left")
    g["pct_parque"] = g["maquinas_a_reativar"] / g["maquinas_com_amostra"]
    return g.sort_values("amostras_ano_em_jogo", ascending=False, ignore_index=True)


def resumo(t: pd.DataFrame, e: pd.DataFrame, p: ParametrosReativar = ParametrosReativar()) -> dict:
    rev = t[t["cliente_revenda"]]
    return {
        "data_corte": str(pd.Timestamp(e["data_corte"].iloc[0]).date()) if len(e) else None,
        "regra": {"max_amostras": p.max_amostras, "meses_inicio": p.meses_inicio, "janela_padrao": p.janela_padrao,
                  "limiar_revenda": p.limiar_revenda, "min_equip_revenda": p.min_equip_revenda},
        "equipamentos_com_amostra": int(len(e)),
        "vida_curta": int(e["vida_curta"].sum()),
        "maquinas_a_reativar": int(len(t)),
        "clientes": int(t["entidade_id"].nunique()),
        "amostras_ano_em_jogo": float(t["amostras_ano_estimadas"].sum()),
        "em_clientes_revenda": int(len(rev)),
        "clientes_revenda": int(rev["entidade_id"].nunique()),
        "por_segmento": {str(k): int(v) for k, v in t["segmento"].fillna("sem segmento").value_counts().head(15).items()},
    }
