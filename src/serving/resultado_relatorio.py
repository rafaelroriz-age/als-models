"""T165: unidades do cliente, máquinas a reativar e KPIs de resultado nos relatórios de consumo (docs_fabric/43).

Entradas: as saídas da Etapa 2b do mensal (`als_61_reuniao_validacao`): `unidades`, `maquinas_reativar` e
`kpis_resultado` (Gold `als_fc_*` ou `saida/reuniao_validacao/*.parquet`). Todas opcionais: sem elas, os relatórios
ficam como antes.

- `payload(t, pos_cli, pos_seg)`: dados do relatório executivo (filtro "Unidade", seções "Unidades do cliente",
  "Máquinas a reativar" e o bloco "Resultado"). As máquinas vão somadas por cliente × unidade (a lista por
  equipamento fica na Gold `als_fc_maquinas_reativar`).
- `tabelas_tecnico(t)`: as mesmas informações em tabelas fixas para o relatório técnico.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.serving import glossario

TABELAS = ("unidades", "maquinas_reativar", "kpis_resultado")
COLUNAS_ENTRADA: dict[str, tuple[str, ...]] = {
    "unidades": ("entidade_id", "entidade_nome", "unidade_id", "unidade_nome", "n_unidades", "laboratorio_principal", "amostras_12m",
                 "amostras_12m_anterior", "participacao", "prev_12m_p50_rateada", "meses_sem_coleta", "alerta",
                 "data_corte"),
    "maquinas_reativar": ("entidade_id", "unidade_id", "unidade_nome", "segmento", "ultima_coleta",
                          "amostras_ano_estimadas", "cliente_revenda", "data_corte"),
    "kpis_resultado": ("data_corte", "kpi", "rotulo", "valor", "unidade", "meta", "sentido"),
}
ALERTAS_UNIDADE = ("", "unidade parada", "queda > 20%")
ROTULOS_ALERTA = {"": "", "unidade parada": "Parada", "queda > 20%": "Queda acima de 20%"}
REGRA_REATIVAR = ("Máquina a reativar: mandou 1 ou 2 amostras na vida, a primeira nos últimos 36 meses, e está sem "
                  "coleta há mais tempo que a janela da família (sem família: 6 meses), com o cadastro ativo. Cada "
                  "uma vale 2 amostras por ano (estimativa conservadora). Revenda: cliente em que a maior parte das "
                  "máquinas mandou poucas amostras, ou com nome de revenda ou concessionária.")
NOTA_UNIDADE = ("Unidade é o cliente do S360 dentro do grupo (mesma raiz de CNPJ). A previsão da unidade é a do "
                "cliente repartida pela participação da unidade nas amostras de 12 meses. Parada: sem coleta há 3 "
                "meses ou mais com o cliente ainda coletando. O filtro Unidade escolhe o cliente inteiro nos "
                "gráficos de cima; aqui e em Máquinas a reativar mostra só as unidades escolhidas.")


def ultimo_corte(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or not len(df) or "data_corte" not in df:
        return df
    d = pd.to_datetime(df["data_corte"])
    return df[d == d.max()].reset_index(drop=True)


def sql_entrada(nome: str, tabela: str) -> str:
    """Leitura na Gold: último corte de unidades e máquinas; todos os cortes dos KPIs (linha de base × agora)."""
    if nome == "kpis_resultado":
        return f"SELECT * FROM {tabela}"
    cols = ", ".join(COLUNAS_ENTRADA[nome] + (("cliente_nome",) if nome == "maquinas_reativar" else ()))
    return f"SELECT {cols} FROM {tabela} WHERE data_corte = (SELECT MAX(data_corte) FROM {tabela})"


def filtrar(nome: str, df: pd.DataFrame) -> pd.DataFrame:
    return df.reset_index(drop=True) if nome == "kpis_resultado" else ultimo_corte(df)


def _f(v, nd: int = 1):
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    x = float(v)
    if not np.isfinite(x):
        return None
    return int(round(x)) if nd == 0 else round(x, nd)


def _txt(v) -> str:
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)


def kpis(k: pd.DataFrame | None) -> list[dict] | None:
    """Último corte de cada KPI e o primeiro corte como linha de base (vazio se só houver um corte)."""
    if k is None or not len(k):
        return None
    k = k.assign(data_corte=pd.to_datetime(k["data_corte"]))
    ult, pri = k["data_corte"].max(), k["data_corte"].min()
    base = k[k["data_corte"] == pri].set_index("kpi")["valor"] if pri < ult else pd.Series(dtype=float)
    out = []
    for r in k[k["data_corte"] == ult].itertuples(index=False):
        out.append({"kpi": r.kpi, "rot": _txt(r.rotulo), "v": _f(r.valor, 4), "un": _txt(r.unidade),
                    "meta": _f(r.meta, 4), "sent": _txt(r.sentido), "base": _f(base.get(r.kpi), 4)})
    return out


def payload(t: dict[str, pd.DataFrame], pos_cli: dict[str, int], pos_seg: dict[str, int]) -> dict:
    """{"kr": KPIs, "uni": unidades (inclui as que só aparecem nas máquinas), "mr": máquinas por cliente × unidade}."""
    out: dict = {}
    kr = kpis(t.get("kpis_resultado"))
    if kr:
        out["kr"] = kr
        out["kr_corte"] = f"{pd.to_datetime(t['kpis_resultado']['data_corte']).max():%Y-%m-%d}"
    u = ultimo_corte(t.get("unidades"))
    m = ultimo_corte(t.get("maquinas_reativar"))
    if (u is None or not len(u)) and (m is None or not len(m)):
        return out
    frames = []
    if u is not None and len(u):
        frames.append(u.assign(entidade_id=u["entidade_id"].astype(str), unidade_id=u["unidade_id"].astype(str),
                               _tab=1))
    if m is not None and len(m):
        m = m.assign(entidade_id=m["entidade_id"].astype(str), unidade_id=m["unidade_id"].astype(str))
        so_m = m.drop_duplicates(["entidade_id", "unidade_id"])[["entidade_id", "unidade_id", "unidade_nome"]]
        frames.append(so_m.assign(_tab=0))
    un = pd.concat(frames, ignore_index=True).sort_values("_tab", ascending=False)
    un = un.drop_duplicates(["entidade_id", "unidade_id"])
    un = un[un["entidade_id"].isin(pos_cli)].reset_index(drop=True)
    fora_uni = 0 if u is None else int((~u["entidade_id"].astype(str).isin(pos_cli)).sum())
    nome = un["unidade_nome"].fillna("").astype(str).str.strip()
    nome = nome.where(nome != "", "unidade " + un["unidade_id"])
    dup = nome.duplicated(keep=False)
    rot = nome.where(~dup, nome + " (" + un["unidade_id"] + ")")
    tab = un["_tab"] == 1
    col = lambda c, nd=0: [_f(v, nd) if t_ else None for v, t_ in zip(un[c] if c in un else [None] * len(un), tab)]  # noqa: E731
    alerta = un["alerta"] if "alerta" in un else pd.Series("", index=un.index)
    out["uni"] = {
        "id": list(un["unidade_id"]), "nome": list(rot), "c": [pos_cli[e] for e in un["entidade_id"]],
        "tab": [int(x) for x in tab],
        "nome_lab": [_txt(v) for v in (un["laboratorio_principal"] if "laboratorio_principal" in un else [None] * len(un))],
        "a12": col("amostras_12m"), "a12a": col("amostras_12m_anterior"), "part": col("participacao", 3),
        "prev": col("prev_12m_p50_rateada"), "msc": col("meses_sem_coleta"),
        "al": [ALERTAS_UNIDADE.index(a) if a in ALERTAS_UNIDADE else 0 for a in alerta.fillna("").astype(str)],
        "rot_al": [ROTULOS_ALERTA[a] for a in ALERTAS_UNIDADE], "nota": NOTA_UNIDADE, "fora": fora_uni,
    }
    if m is not None and len(m):
        pos_uni = {(e, i): k for k, (e, i) in enumerate(zip(un["entidade_id"], un["unidade_id"]))}
        mm = m[m["entidade_id"].isin(pos_cli)]
        fora_m = int(len(m) - len(mm))
        g = (mm.assign(ult=pd.to_datetime(mm["ultima_coleta"]), rev=mm["cliente_revenda"].fillna(False).astype(bool))
             .groupby(["entidade_id", "unidade_id"], sort=True)
             .agg(n=("ult", "size"), aa=("amostras_ano_estimadas", "sum"), rev=("rev", "max"), ult=("ult", "max"))
             .reset_index())
        g = g.sort_values(["n", "entidade_id"], ascending=[False, True], ignore_index=True)
        out["mr"] = {"c": [pos_cli[e] for e in g["entidade_id"]],
                     "u": [pos_uni.get((e, i), -1) for e, i in zip(g["entidade_id"], g["unidade_id"])],
                     "n": [int(v) for v in g["n"]], "aa": [_f(v, 0) for v in g["aa"]],
                     "rev": [int(bool(v)) for v in g["rev"]],
                     "ult": [f"{v:%Y-%m}" if pd.notna(v) else "" for v in g["ult"]],
                     "regra": REGRA_REATIVAR, "fora": fora_m,
                     "corte": f"{pd.to_datetime(m['data_corte']).max():%Y-%m-%d}"}
    return out


def _pct(v) -> str:
    return "" if v is None or pd.isna(v) else f"{v:.1%}".replace(".", ",")


def _num(v) -> str:
    return "" if v is None or pd.isna(v) else f"{v:,.0f}".replace(",", ".")


def valor_kpi(v, unidade: str) -> str:
    return _pct(v) if unidade == "%" else _num(v)


def tabelas_tecnico(t: dict[str, pd.DataFrame], top: int = 15) -> dict[str, pd.DataFrame]:
    """Tabelas do relatório técnico: KPIs (agora × linha de base), máquinas por segmento, clientes com mais máquinas e
    unidades em alerta. Só as entradas presentes."""
    out: dict[str, pd.DataFrame] = {}
    kr = kpis(t.get("kpis_resultado"))
    if kr:
        out["kpis"] = pd.DataFrame({
            "indicador": [k["rot"] for k in kr], "valor": [valor_kpi(k["v"], k["un"]) or "sem dado ainda" for k in kr],
            "meta": [valor_kpi(k["meta"], k["un"]) for k in kr],
            "linha de base": [valor_kpi(k["base"], k["un"]) for k in kr],
            "melhor quando": ["maior" if k["sent"] == "maior" else "menor" for k in kr]})
    m = ultimo_corte(t.get("maquinas_reativar"))
    if m is not None and len(m):
        seg = m.assign(seg=m["segmento"].fillna("sem_segmento").map(glossario.segmento), rev=m["cliente_revenda"].fillna(False).astype(bool))
        s = (seg.groupby("seg").agg(maquinas=("entidade_id", "size"), clientes=("entidade_id", "nunique"),
                                     em_revenda=("rev", "sum"), amostras_ano=("amostras_ano_estimadas", "sum"))
             .sort_values("maquinas", ascending=False).reset_index())
        s[["maquinas", "clientes", "em_revenda"]] = s[["maquinas", "clientes", "em_revenda"]].astype(float)
        out["maquinas_segmento"] = s.rename(columns={"seg": "segmento", "maquinas": "máquinas",
                                                     "em_revenda": "em clientes revenda",
                                                     "amostras_ano": "amostras/ano (estimativa)"})
        nome = m["cliente_nome"] if "cliente_nome" in m else m["entidade_id"]
        c = (m.assign(nome=nome.fillna(m["entidade_id"]), rev=m["cliente_revenda"].fillna(False).astype(bool))
             .groupby(["entidade_id", "nome"]).agg(segmento=("segmento", "first"), revenda=("rev", "max"),
                                                    maquinas=("rev", "size"), unidades=("unidade_id", "nunique"),
                                                    amostras_ano=("amostras_ano_estimadas", "sum"),
                                                    ultima=("ultima_coleta", "max"))
             .sort_values("maquinas", ascending=False).head(top).reset_index())
        out["maquinas_clientes"] = pd.DataFrame({
            "cliente": c["nome"], "segmento": c["segmento"].fillna("sem_segmento").map(glossario.segmento),
            "revenda": np.where(c["revenda"], "sim", "não"), "máquinas": c["maquinas"].astype(float),
            "unidades": c["unidades"].astype(float),
            "amostras/ano (estimativa)": c["amostras_ano"],
            "última coleta": [f"{pd.Timestamp(v):%m/%Y}" if pd.notna(v) else "" for v in c["ultima"]]})
    u = ultimo_corte(t.get("unidades"))
    if u is not None and len(u):
        multi = u[u["n_unidades"] > 1] if "n_unidades" in u else u.iloc[0:0]
        tot = float(u["amostras_12m"].sum())
        out["unidades_resumo"] = pd.DataFrame({
            "medida": ["unidades com coleta em 24 meses", "clientes com mais de uma unidade",
                       "amostras de 12 meses nesses clientes", "unidades paradas", "unidades com queda acima de 20%"],
            "valor": [_num(len(u)), _num(multi["entidade_id"].nunique()),
                      f"{_num(multi['amostras_12m'].sum())} ({_pct(multi['amostras_12m'].sum() / tot if tot else None)})",
                      _num((u["alerta"] == "unidade parada").sum()), _num((u["alerta"] == "queda > 20%").sum())]})
        al = u[u["alerta"].isin(["unidade parada", "queda > 20%"])].copy()
        al["base"] = al[["amostras_12m", "amostras_12m_anterior"]].max(axis=1)
        al = al.sort_values("base", ascending=False).head(top)
        out["unidades_alerta"] = pd.DataFrame({
            "cliente": al["entidade_nome"] if "entidade_nome" in al else al["entidade_id"],
            "unidade": al["unidade_nome"], "alerta": al["alerta"].map(ROTULOS_ALERTA),
            "amostras 12 meses": al["amostras_12m"].astype(float),
            "12 meses anteriores": al["amostras_12m_anterior"].astype(float),
            "meses sem coleta": al["meses_sem_coleta"].astype(float)})
    return out
