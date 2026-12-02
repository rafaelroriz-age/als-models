"""T142: alinhamento de setor/segmento Zoho × S360 (docs_fabric/37 §1–§3, R da reunião de 02/12/2026).

O Zoho já tem o segmento atualizado; o histórico do S360 está desalinhado (Diego saneia). Em vez de esperar, o
notebook `als_58_alinhamento_segmento` relaciona por query as tabelas das duas fontes e este módulo, em pandas puro
(igual local e no Fabric):

- liga o cliente S360 à entidade (cliente do pipeline) pela ponte da T14 (`mapear_s360`, id_cigam/codigo_legado →
  erp_id do Zoho; sem ponte → `s360:<id>`);
- segmento do Zoho = o que o pipeline já usa (moda das contas da entidade, `mapa_zoho`);
- segmento do S360 = o da consulta `sql_segmento_s360`: nome do domínio de `seguimento_cliente_id`, se a tabela de
  nomes existir no lakehouse, senão o `equipamento.setor` mais frequente nas amostras de 12 meses. Na entidade com
  vários clientes S360, vale o de mais amostras;
- compara pela chave sem acento, caixa nem pontuação (a mesma ideia da T115) e decide a origem de cada entidade:

  | origem | quando | segmento_alinhado |
  |---|---|---|
  | `s360` | S360 preenchido e igual ao Zoho, ou Zoho vazio | o do S360 (grafia do Zoho quando a chave bate) |
  | `zoho` | S360 vazio (ou fora da lista, se houver lista) e Zoho preenchido | o do Zoho |
  | `conflito` | os dois preenchidos e diferentes | o do **Zoho** (fonte atualizada, 37 §2) |
  | `sem_segmento` | nenhum dos dois | vazio |

- prioriza clientes antigos (1ª amostra antes da janela de 12 meses) e, dentro de cada grupo, o maior volume 12m.

Saídas só em arquivos (Files/als_oilmodel/saida/segmento_alinhamento/); nenhuma tabela, nenhuma escrita na origem.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from src.features.base import mapa_zoho, mapear_s360

ORIGENS = ("s360", "zoho", "conflito", "sem_segmento")
ACAO = {"s360": "confirmar", "zoho": "preencher_s360_com_zoho", "conflito": "revisar_conflito",
        "sem_segmento": "sem_fonte"}
COLS = ["ordem_prioridade", "entidade", "regra_ponte", "n_clientes_s360", "cliente_antigo", "primeira_amostra",
        "amostras_12m", "segmento_zoho", "segmento_s360", "n_segmentos_s360", "segmento_alinhado", "origem",
        "concorda", "acao"]
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_NOMES_DOMINIO = ("descricao", "nome", "description", "name", "valor", "segmento", "seguimento")
# temp views extras (só projeção; as de amostra/compartimento/cliente/zoho vêm de dev.FONTES)
FONTES_EXTRA = {
    "v_als_seg_equipamento": ("s360", "equipamento", "id, NULLIF(TRIM(setor), '') AS setor"),
    "v_als_seg_cliente": ("s360", "cliente", "id AS cliente_id, seguimento_cliente_id, setor_cliente_id, "
                                             "mercado_cliente_id"),
}


# ---------------------------------------------------------------- rótulos
def _chave(v) -> str | None:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    s = "".join(c for c in unicodedata.normalize("NFKD", str(v)) if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]", "", s.casefold())
    return s or None


def chave_segmento(s: pd.Series) -> pd.Series:
    """Rótulo comparável: sem acento, caixa, espaço e pontuação. Vazio, só traços e "N/A" → NA."""
    k = s.astype(object).map(_chave)
    return k.where(k.notna() & ~k.isin(["na", "nan", "none"])).astype(object)


def _limpo(s: pd.Series) -> pd.Series:
    t = s.astype("string").str.strip()
    return t.where(chave_segmento(t).notna()).astype(object)


def _bool(s: pd.Series) -> pd.Series:
    """Vazio → False (sem o downcast silencioso do fillna em object)."""
    return s.map(lambda v: bool(v) if v is not None and not (isinstance(v, float) and np.isnan(v))
                 and v is not pd.NA else False).astype(bool)


# ---------------------------------------------------------------- volume e ponte
def _periodo(am: pd.DataFrame) -> pd.Series:
    if "periodo" in am:
        return pd.to_datetime(am["periodo"])
    return pd.to_datetime(dict(year=am["ano"].astype(int), month=am["mes"].astype(int), day=1))


def _moda_ponderada(df: pd.DataFrame, grupo: str, valor: str, peso: str) -> pd.DataFrame:
    """grupo → valor de maior peso (empate: menor valor) e nº de valores distintos (pela chave)."""
    d = df.dropna(subset=[valor]).assign(_k=lambda x: chave_segmento(x[valor]))
    if d.empty:
        return pd.DataFrame(columns=[grupo, valor, "n"])
    p = d.groupby([grupo, "_k"], as_index=False).agg(**{valor: (valor, "first"), "_p": (peso, "sum")})
    p = p.sort_values([grupo, "_p", "_k"], ascending=[True, False, True])
    n = p.groupby(grupo)["_k"].nunique().rename("n")
    return p.drop_duplicates(grupo)[[grupo, valor]].merge(n, left_on=grupo, right_index=True)


def base_entidades(clientes: pd.DataFrame, accounts: pd.DataFrame, amostras: pd.DataFrame,
                   s360: pd.DataFrame | None, corte, meses: int = 12) -> pd.DataFrame:
    """Uma linha por entidade com amostras nos `meses` antes do corte: volume, 1ª amostra, regra da ponte,
    segmento do Zoho (como o pipeline usa) e do S360 (cliente de mais amostras)."""
    corte = pd.Timestamp(corte)
    ini = corte - pd.DateOffset(months=meses)
    z = mapa_zoho(accounts)
    cli = clientes.dropna(subset=["cliente_id"]).copy()
    cli["cliente_id"] = pd.to_numeric(cli["cliente_id"]).astype("int64")
    for k in ("id_cigam", "codigo_legado"):
        if k not in cli:
            cli[k] = pd.NA
    ponte = mapear_s360(cli, z)[["cliente_id", "entidade", "regra"]]

    am = amostras.dropna(subset=["cliente_id"]).copy()
    am["periodo"] = _periodo(am)
    am["cliente_id"] = pd.to_numeric(am["cliente_id"]).astype("int64")
    am = am[am["periodo"] < corte]
    primeira = am[am["amostras"] > 0].groupby("cliente_id")["periodo"].min().rename("primeira_amostra")
    vol = am[am["periodo"] >= ini].groupby("cliente_id")["amostras"].sum().rename("amostras_12m")
    c = (ponte.merge(vol, left_on="cliente_id", right_index=True, how="inner")
         .merge(primeira, left_on="cliente_id", right_index=True, how="left"))
    c = c[c["amostras_12m"] > 0]
    if s360 is not None and len(s360):
        s = s360.dropna(subset=["cliente_id"]).assign(cliente_id=lambda x: pd.to_numeric(x["cliente_id"])
                                                      .astype("int64"))
        c = c.merge(s[["cliente_id", "segmento_s360"]].drop_duplicates("cliente_id"), on="cliente_id", how="left")
    else:
        c["segmento_s360"] = pd.NA
    c["segmento_s360"] = _limpo(c["segmento_s360"])

    c = c.sort_values(["entidade", "amostras_12m", "cliente_id"], ascending=[True, False, True])
    e = c.groupby("entidade").agg(regra_ponte=("regra", "first"), n_clientes_s360=("cliente_id", "nunique"),
                                  amostras_12m=("amostras_12m", "sum"), primeira_amostra=("primeira_amostra", "min"))
    seg_s = _moda_ponderada(c, "entidade", "segmento_s360", "amostras_12m").set_index("entidade")
    e["segmento_s360"] = seg_s["segmento_s360"].reindex(e.index)
    e["n_segmentos_s360"] = pd.to_numeric(seg_s["n"].reindex(e.index)).fillna(0).astype(int)
    seg_z = z.dropna(subset=["segmento"]).groupby("entidade")["segmento"].agg(lambda x: x.value_counts().idxmax())
    e["segmento_zoho"] = _limpo(seg_z.reindex(e.index).astype(object))
    e["cliente_antigo"] = (e["primeira_amostra"] < ini).astype(object).where(e["primeira_amostra"].notna(), False)
    return e.reset_index()


# ---------------------------------------------------------------- decisão
def decidir(base: pd.DataFrame, lista=None, de_para: dict | None = None) -> pd.DataFrame:
    """Origem e segmento alinhado por entidade (tabela do docstring do módulo). `lista`: rótulos válidos (ex.:
    Customer Status ou o vocabulário do Zoho); com ela, valor do S360 fora da lista não é comparável (vira vazio
    e aparece no vocabulário). `de_para`: chave do S360 (sem acento/caixa) → rótulo do Zoho, aplicado antes."""
    b = base.copy()
    dp = {(_chave(k) or k): v for k, v in (de_para or {}).items()}
    zoho = _limpo(b["segmento_zoho"])
    s360 = _limpo(b["segmento_s360"])
    ks = chave_segmento(s360)
    s360_comp = pd.Series(np.where(ks.isin(list(dp)), ks.map(dp), s360), index=b.index, dtype=object)
    canon = {_chave(v): v for v in pd.Series(zoho.dropna().unique(), dtype=object)}
    if lista is not None:
        canon.update({_chave(v): v for v in lista if _chave(v)})
        aceitos = {_chave(v) for v in lista if _chave(v)}
        s360_comp = s360_comp.where(chave_segmento(s360_comp).isin(aceitos))
    kz, kc = chave_segmento(zoho), chave_segmento(s360_comp)
    tem_z, tem_s = kz.notna(), kc.notna()
    origem = np.select([tem_s & (~tem_z | (kz == kc)), ~tem_s & tem_z, tem_s & tem_z],
                       ["s360", "zoho", "conflito"], "sem_segmento")
    rot_s = pd.Series([canon.get(k, v) for k, v in zip(kc, s360_comp)], index=b.index, dtype=object)
    b["origem"] = origem
    b["segmento_alinhado"] = np.where(origem == "s360", rot_s, np.where(np.isin(origem, ["zoho", "conflito"]),
                                                                        zoho, None))
    b["segmento_alinhado"] = b["segmento_alinhado"].astype(object).where(b["origem"] != "sem_segmento", None)
    b["concorda"] = tem_s & tem_z & (kz == kc)
    b["acao"] = b["origem"].map(ACAO)
    b["segmento_zoho"], b["segmento_s360"] = zoho, s360
    b["_s360_comparavel"] = tem_s
    ant = _bool(b["cliente_antigo"])
    b = b.assign(_ant=ant).sort_values(["_ant", "amostras_12m", "entidade"], ascending=[False, False, True])
    b["ordem_prioridade"] = np.arange(1, len(b) + 1)
    return b.drop(columns="_ant").reset_index(drop=True)


def cobertura(al: pd.DataFrame) -> pd.DataFrame:
    """Antes (S360 só, Zoho só = pipeline atual) e depois (alinhado): clientes e amostras 12m com segmento."""
    tot_c, tot_a = len(al), float(al["amostras_12m"].sum())
    linhas = []
    for fonte, tem in (("s360", al["_s360_comparavel"] if "_s360_comparavel" in al
                        else chave_segmento(al["segmento_s360"]).notna()),
                       ("zoho", chave_segmento(al["segmento_zoho"]).notna()),
                       ("alinhado", chave_segmento(al["segmento_alinhado"]).notna())):
        tem = tem.astype(bool)
        a = float(al.loc[tem, "amostras_12m"].sum())
        linhas.append({"fonte": fonte, "clientes": tot_c, "clientes_com_segmento": int(tem.sum()),
                       "pct_clientes": 100 * tem.sum() / tot_c if tot_c else np.nan,
                       "amostras_12m": tot_a, "amostras_com_segmento": a,
                       "pct_amostras": 100 * a / tot_a if tot_a else np.nan})
    return pd.DataFrame(linhas)


def vocabulario_s360(al: pd.DataFrame, lista=None) -> pd.DataFrame:
    """Valores do S360 (como vieram) com clientes, amostras e se cabem na lista/vocabulário do Zoho: o que fica
    fora é candidato ao `de_para` (só categorias, nenhum nome de cliente)."""
    v = al.dropna(subset=["segmento_s360"])
    if v.empty:
        return pd.DataFrame(columns=["segmento_s360", "clientes", "amostras_12m", "na_lista"])
    ref = list(lista) if lista is not None else list(al["segmento_zoho"].dropna())
    ok = {_chave(x) for x in ref if _chave(x)}
    out = v.groupby("segmento_s360", as_index=False).agg(clientes=("entidade", "nunique"),
                                                          amostras_12m=("amostras_12m", "sum"))
    out["na_lista"] = chave_segmento(out["segmento_s360"]).isin(ok)
    return out.sort_values("amostras_12m", ascending=False).reset_index(drop=True)


def _resumo(al: pd.DataFrame, cob: pd.DataFrame, corte) -> dict:
    c = cob.set_index("fonte")
    return {"data_corte": str(pd.Timestamp(corte).date()) if corte is not None else None,
            "clientes": int(len(al)), "amostras_12m": float(al["amostras_12m"].sum()),
            "por_origem": {o: int((al["origem"] == o).sum()) for o in ORIGENS},
            "amostras_por_origem": {o: float(al.loc[al["origem"] == o, "amostras_12m"].sum()) for o in ORIGENS},
            "conflitos": int((al["origem"] == "conflito").sum()),
            "clientes_antigos": int(_bool(al["cliente_antigo"]).sum()),
            "cobertura_pct_amostras": {f: round(float(c.loc[f, "pct_amostras"]), 2) for f in c.index},
            "cobertura_pct_clientes": {f: round(float(c.loc[f, "pct_clientes"]), 2) for f in c.index}}


def _pacote(base: pd.DataFrame, lista, de_para, corte) -> dict:
    al = decidir(base, lista, de_para)
    cob = cobertura(al)
    voc = vocabulario_s360(al, lista)
    al = al.drop(columns="_s360_comparavel")
    for c in COLS:
        if c not in al:
            al[c] = None
    al = al[COLS]
    conf = al[al["origem"] == "conflito"].reset_index(drop=True)
    return {"alinhamento": al, "cobertura": cob, "conflitos": conf, "vocabulario_s360": voc,
            "resumo": _resumo(al, cob, corte)}


def alinhar(clientes: pd.DataFrame, accounts: pd.DataFrame, amostras: pd.DataFrame, s360: pd.DataFrame | None,
            corte, meses: int = 12, lista=None, de_para: dict | None = None) -> dict:
    """Ponte S360 → Zoho, decisão por entidade, cobertura antes/depois, conflitos e vocabulário do S360.
    `amostras`: cliente_id, (ano, mes) ou periodo, amostras. `s360`: cliente_id, segmento_s360 (ou None)."""
    base = base_entidades(clientes, accounts, amostras, s360, corte, meses)
    return _pacote(base, lista, de_para, corte)


def alinhar_resumo(resumo: pd.DataFrame, s360_entidade: pd.DataFrame | None = None, lista=None,
                   de_para: dict | None = None) -> dict:
    """Mesma decisão a partir do `resumo_cliente` de uma rodada (segmento = Zoho do pipeline, realizado_12m =
    volume). `s360_entidade`: [entidade, segmento_s360] opcional. Sem a 1ª amostra, `cliente_antigo` fica vazio."""
    r = resumo.drop_duplicates("cliente_id")
    seg = r["segmento"].astype(object).where(~r["segmento"].isin(["sem_segmento"]))
    base = pd.DataFrame({"entidade": r["cliente_id"].astype(str).to_numpy(), "regra_ponte": None,
                         "n_clientes_s360": None, "amostras_12m": r["realizado_12m"].fillna(0).to_numpy(),
                         "primeira_amostra": pd.NaT, "segmento_zoho": seg.to_numpy(), "cliente_antigo": None})
    if s360_entidade is not None:
        base = base.merge(s360_entidade[["entidade", "segmento_s360"]], on="entidade", how="left")
    else:
        base["segmento_s360"] = None
    base["n_segmentos_s360"] = chave_segmento(base["segmento_s360"]).notna().astype(int)
    corte = resumo["data_corte"].max() if "data_corte" in resumo else None
    return _pacote(base, lista, de_para, corte)


# ---------------------------------------------------------------- consultas (só SELECT)
def _ident(*partes: str) -> None:
    for p in partes:
        if not _IDENT.match(str(p)):
            raise ValueError(f"identificador inválido: {p!r}")


def sql_fontes_extra(lakehouse: str, schemas: dict[str, str] | None = None) -> dict[str, str]:
    from src.pipeline.dev import SCHEMAS_PADRAO, qualificar
    sch = {**SCHEMAS_PADRAO, **(schemas or {})}
    return {v: f"SELECT {cols} FROM {qualificar(lakehouse, sch[f], t)}" for v, (f, t, cols) in FONTES_EXTRA.items()}


def escolher_dominio(tabelas) -> tuple[str, str, str] | None:
    """Entre (schema, tabela, colunas) do SHOW TABLES, a tabela de nomes do segmento do cliente S360: nome com
    `segu`/`segm` antes de `setor`, com `id` e uma coluna de nome. Sem candidata, None."""
    cands = []
    for schema, tab, cols in tabelas:
        t = tab.lower()
        if t == "cliente" or not re.search(r"segu|segm|setor", t):
            continue
        cl = [c.lower() for c in cols]
        nome = next((n for n in _NOMES_DOMINIO if n in cl), None)
        if "id" not in cl or nome is None:
            continue
        rank = 0 if "segu" in t else 1 if "segm" in t else 2
        cands.append((rank, schema.lower().startswith("silver"), schema, tab, nome))
    if not cands:
        return None
    _, _, schema, tab, nome = sorted(cands)[0]
    return schema, tab, nome


def _janela(corte, meses: int) -> tuple[str, str]:
    c = pd.Timestamp(corte)
    return (c - pd.DateOffset(months=meses)).strftime("%Y-%m-%d"), c.strftime("%Y-%m-%d")


def sql_segmento_s360(corte, meses: int = 12, dominio: tuple[str, str, str] | None = None,
                      lakehouse: str | None = None) -> str:
    """Segmento do S360 por cliente com amostra na janela: nome do domínio (se houver) senão o `equipamento.setor`
    de mais amostras. Usa as temp views v_als_src_amostra/compartimento e v_als_seg_equipamento/cliente."""
    desde, ate = _janela(corte, meses)
    data = "COALESCE(a.data_coleta, a.data_entrada_laboratorio)"
    dom_join, dom_col, dom_fonte = "", "CAST(NULL AS STRING)", ""
    if dominio is not None:
        schema, tab, col = dominio
        _ident(schema, tab, col)
        alvo = f"`{lakehouse}`.{schema}.{tab}" if lakehouse else f"{schema}.{tab}"
        if lakehouse:
            _ident(lakehouse)
        chave = "setor_cliente_id" if "setor" in tab.lower() else "seguimento_cliente_id"
        dom_join = (f"\n        LEFT JOIN (SELECT id, NULLIF(TRIM(CAST({col} AS STRING)), '') AS nome_dom "
                    f"FROM {alvo}) d ON d.id = cl.{chave}")
        dom_col, dom_fonte = "d.nome_dom", f"'{tab}'"
    fonte = (f"CASE WHEN {dom_col} IS NOT NULL THEN {dom_fonte or 'NULL'} "
             "WHEN m.setor IS NOT NULL THEN 'equipamento_setor' END")
    return f"""WITH base AS (
            SELECT a.cliente_id, e.setor, COUNT(DISTINCT a.id) AS amostras
            FROM v_als_src_amostra a
            JOIN v_als_src_compartimento c ON c.id = a.compartimento_id
            JOIN v_als_seg_equipamento e ON e.id = c.equipamento_id
            WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND {data} >= '{desde}' AND {data} < '{ate}'
            GROUP BY a.cliente_id, e.setor
        ), moda AS (
            SELECT cliente_id, setor,
                   ROW_NUMBER() OVER (PARTITION BY cliente_id ORDER BY amostras DESC, setor) AS rk
            FROM base WHERE setor IS NOT NULL
        )
        SELECT cl.cliente_id, COALESCE({dom_col}, m.setor) AS segmento_s360, {fonte} AS fonte_s360,
               cl.seguimento_cliente_id, cl.setor_cliente_id, cl.mercado_cliente_id
        FROM v_als_seg_cliente cl
        LEFT JOIN (SELECT cliente_id, setor FROM moda WHERE rk = 1) m ON m.cliente_id = cl.cliente_id{dom_join}
        WHERE cl.cliente_id IN (SELECT cliente_id FROM base)"""


def sql_relacao_zoho_s360(corte, meses: int = 12) -> str:
    """Conferência em SQL (estilo consulta 9 do 27): cliente S360 × conta Zoho por erp_id = id_cigam/codigo_legado,
    agregada por (casa_zoho, tem segmento Zoho, tem segmento S360). Precisa da temp view v_als_seg_s360."""
    desde, ate = _janela(corte, meses)
    data = "COALESCE(a.data_coleta, a.data_entrada_laboratorio)"
    return f"""WITH am AS (
            SELECT a.cliente_id, COUNT(DISTINCT a.id) AS amostras_12m
            FROM v_als_src_amostra a
            WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND {data} >= '{desde}' AND {data} < '{ate}'
            GROUP BY a.cliente_id
        ), zoho AS (
            SELECT UPPER(TRIM(erp_id)) AS chave,
                   MAX(CASE WHEN TRIM(segmento) NOT IN ('', 'N/A', '-') THEN TRIM(segmento) END) AS segmento
            FROM v_als_src_zoho_accounts
            WHERE erp_id IS NOT NULL AND TRIM(erp_id) <> ''
            GROUP BY UPPER(TRIM(erp_id))
        ), cli AS (
            SELECT am.cliente_id, am.amostras_12m,
                   (z1.chave IS NOT NULL OR z2.chave IS NOT NULL) AS casa_zoho,
                   COALESCE(z1.segmento, z2.segmento) AS segmento_zoho, s.segmento_s360
            FROM am
            JOIN v_als_src_cliente cl ON cl.cliente_id = am.cliente_id
            LEFT JOIN zoho z1 ON z1.chave = UPPER(TRIM(cl.id_cigam))
            LEFT JOIN zoho z2 ON z2.chave = UPPER(TRIM(cl.codigo_legado)) AND z1.chave IS NULL
            LEFT JOIN v_als_seg_s360 s ON s.cliente_id = am.cliente_id
        )
        SELECT casa_zoho, segmento_zoho IS NOT NULL AS tem_segmento_zoho,
               segmento_s360 IS NOT NULL AS tem_segmento_s360,
               COUNT(*) AS clientes_s360, SUM(amostras_12m) AS amostras_12m
        FROM cli
        GROUP BY 1, 2, 3
        ORDER BY amostras_12m DESC"""


# ---------------------------------------------------------------- saída e execução local
def gravar(res: dict, pasta: str | Path) -> list[str]:
    """alinhamento.parquet, cobertura/conflitos/vocabulario_s360.csv e resumo.json em `pasta` (só arquivos)."""
    p = Path(pasta)
    p.mkdir(parents=True, exist_ok=True)
    feitos = []
    al = res["alinhamento"].copy()
    for c in ("cliente_antigo", "concorda"):
        al[c] = al[c].astype("boolean")
    al.to_parquet(p / "alinhamento.parquet", index=False)
    feitos.append(str(p / "alinhamento.parquet"))
    for nome in ("cobertura", "conflitos", "vocabulario_s360"):
        res[nome].to_csv(p / f"{nome}.csv", index=False, encoding="utf-8-sig")
        feitos.append(str(p / f"{nome}.csv"))
    (p / "resumo.json").write_text(json.dumps(res["resumo"], indent=2, ensure_ascii=False, default=str),
                                   encoding="utf-8")
    feitos.append(str(p / "resumo.json"))
    return feitos


def rodar_local(pasta: str | Path, corte="2026-10-01", meses: int = 12, s360: pd.DataFrame | None = None,
                lista=None, de_para: dict | None = None) -> dict:
    """Base bruta local (data/base/bruto: zoho, clientes, amostras). Ela não traz o segmento do S360: sem `s360`,
    a medida é a cobertura do lado Zoho e a lista de prioridade."""
    from src.features.base import limpar_amostras
    b = Path(pasta) / "base" / "bruto"
    accounts = pd.read_parquet(b / "zoho.parquet")
    clientes = pd.read_parquet(b / "clientes.parquet")
    corte = pd.Timestamp(corte)
    am, _ = limpar_amostras(pd.read_parquet(b / "amostras.parquet"), corte - pd.DateOffset(months=1),
                            set(pd.to_numeric(clientes["cliente_id"]).astype("int64")))
    return alinhar(clientes, accounts, am[["cliente_id", "periodo", "amostras"]], s360, corte, meses, lista, de_para)
