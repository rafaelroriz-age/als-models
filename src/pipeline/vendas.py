"""KPI 2 (vendas derivadas do consumo) no Fabric (T58): tabelas a partir do Protheus, do S360 e do Zoho.

Só leitura: as fontes viram temp views (projeção de colunas, sem filtro) e as consultas agregam sobre elas.
Ponte de clientes da T14 (`src/features/base.py`), receita por tipo de CFOP, R$/amostra, defasagem e classes do
Forecast 27 (`src/features/receita.py`) e previsão de faturamento com as oportunidades do Zoho nas quatro variantes
(`src/features/crosscheck.py`, H1). Tudo o que sai daqui é agregado (sem nome nem código de cliente): mensal total,
R$/amostra, correlação, classes, previsão e cobertura da ponte. Gravação só em `Files/als_oilmodel/saida/vendas/`.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.features.base import ParametrosBase, mapa_zoho, mapear_protheus, mapear_s360
from src.features.crosscheck import VARIANTES, diagnostico_h1, previsoes_corte, risco_dupla_contagem
from src.features.receita import (CLASSES_ESCOPO, classes_no_corte, correlacao_defasada, decompor_receita,
                                  receita_por_amostra, receita_por_tipo)
from src.features.regras import inicio_mes
from src.pipeline import dev, forecast_vendas
from src.serving.relatorio_texto import _md, _mes, _mil, _n, _pct

SCHEMA_PROTHEUS = "silver_protheus"
LIMIAR_OPP = 80          # probabilidade (%) acima da qual a oportunidade entra (Power BI atual, T18)
H_PADRAO = 3

# temp views extras do KPI 2 (as de S360 e Zoho accounts vêm de dev.FONTES)
FONTES = {
    "v_als_src_notassaida": ("protheus", "notassaida",
                             "TRIM(cod_cliente) AS cod_cliente, TRIM(cfop) AS cfop, emissao, total"),
    "v_als_src_contasreceber": ("protheus", "contasreceber", "TRIM(cliente) AS cod_cliente, nome_cliente"),
    "v_als_src_zoho_deals": ("zoho", "deals",
                             "zoho_id, conta_id, estagio, probabilidade, valor, prazo_meses, data_criacao, "
                             "data_fechamento_prevista, data_fechamento_real"),
}
SQL_NOMES = """SELECT cod_cliente, MAX(nome_cliente) AS nome_cliente FROM v_als_src_contasreceber
        WHERE nome_cliente IS NOT NULL GROUP BY cod_cliente"""
SQL_DEALS = "SELECT * FROM v_als_src_zoho_deals"


def sql_fontes(lakehouse: str, schemas: dict[str, str] | None = None) -> dict[str, str]:
    """temp view → SELECT no lakehouse de origem (S360 e Zoho do dev + Protheus e deals)."""
    sch = {**dev.SCHEMAS_PADRAO, "protheus": SCHEMA_PROTHEUS, **(schemas or {})}
    extra = {v: f"SELECT {cols} FROM {dev.qualificar(lakehouse, sch[f], t)}" for v, (f, t, cols) in FONTES.items()}
    return {**dev.sql_fontes(lakehouse, sch), **extra}


def sql_faturamento_mes(desde: pd.Timestamp, corte: pd.Timestamp) -> str:
    """Notas de saída por código × CFOP × mês de emissão (mesmo agregado da T14), entre `desde` e o corte."""
    return f"""
        SELECT cod_cliente, cfop, YEAR(emissao) AS ano, MONTH(emissao) AS mes, COUNT(*) AS itens,
               SUM(total) AS total
        FROM v_als_src_notassaida
        WHERE emissao >= '{desde.strftime("%Y-%m-%d")}' AND emissao < '{corte.strftime("%Y-%m-%d")}'
        GROUP BY cod_cliente, cfop, YEAR(emissao), MONTH(emissao)"""


def sql_faturado_mes(mes: pd.Timestamp, limite: pd.Timestamp, excluir: tuple[str, ...] | None = None) -> str:
    """Faturamento do mês corrente até a leitura (T90): soma das notas de saída de `mes` até antes de `limite`, sem os
    CFOP excluídos (mesma regra do faturamento mensal)."""
    excl = ", ".join(f"'{c}'" for c in (excluir if excluir is not None else ParametrosBase().cfop_excluidos))
    filtro = f" AND RIGHT(TRIM(cfop), 3) NOT IN ({excl})" if excl else ""
    return f"""
        SELECT COALESCE(SUM(total), 0) AS faturado_mes, COUNT(*) AS itens
        FROM v_als_src_notassaida
        WHERE emissao >= '{pd.Timestamp(mes):%Y-%m-%d}' AND emissao < '{pd.Timestamp(limite):%Y-%m-%d}'{filtro}"""


def _id_texto(s: pd.Series) -> pd.Series:
    """Identificador do Zoho como texto aparado, sem o ".0" que o pandas põe em inteiro de coluna com nulo."""
    return s.astype("string").str.strip().str.replace(r"\.0$", "", regex=True).replace("", pd.NA)


def _periodo(df: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(dict(year=df["ano"].astype(int), month=df["mes"].astype(int), day=1))


def montar(amostras_mes: pd.DataFrame, clientes: pd.DataFrame, accounts: pd.DataFrame, faturamento: pd.DataFrame,
           deals: pd.DataFrame, corte: pd.Timestamp, nomes: pd.DataFrame | None = None, h: int = H_PADRAO,
           limiar: float = LIMIAR_OPP, h_forecast: int = 12, completude: pd.DataFrame | None = None) -> dict:
    """Tabelas do KPI 2 no corte (1º dia do mês; histórico < corte).

    amostras_mes: cliente_id, ano, mes, amostras (como `dev.sql_amostras_mes`); faturamento: cod_cliente, cfop,
    ano, mes, total; deals: nível de negócio do Zoho; nomes (opcional): cod_cliente, nome_cliente (só para a ponte).
    Também devolve o forecast de faturamento da T60 (`forecast_vendas`, `h_forecast` meses) e o backtest dele.
    `completude` (curva do als_50, T128): as amostras de 12 meses da cobertura usam os 12 meses maduros
    (`medidas.janela_12m`, a mesma janela do realizado e do % Achieved do consumo); sem curva, os 12 meses antes do corte.
    """
    corte = pd.Timestamp(corte)
    ref = corte - pd.Timedelta(days=1)            # último dia do último mês completo
    p = ParametrosBase()
    z = mapa_zoho(accounts)
    cli = clientes.assign(cliente_id=pd.to_numeric(clientes["cliente_id"]).astype("int64"))
    m_s360 = mapear_s360(cli, z)
    f = faturamento.dropna(subset=["ano", "mes"]).copy()
    f["cod_cliente"] = f["cod_cliente"].astype("string").str.strip().str.upper()
    f["total"] = pd.to_numeric(f["total"], errors="coerce").fillna(0.0)
    f = f[_periodo(f) < corte]
    nm = None if nomes is None else nomes.set_index("cod_cliente")["nome_cliente"]
    m_prot = mapear_protheus(f["cod_cliente"], z, cli, m_s360, nm)
    rec = receita_por_tipo(f, m_prot, excluir=p.cfop_excluidos).rename(columns={"total": "faturamento"})

    a = amostras_mes.dropna(subset=["ano", "mes"]).copy()
    a["periodo"] = _periodo(a)
    a = a[a["periodo"] < corte]
    a["entidade"] = pd.to_numeric(a["cliente_id"]).astype("int64").map(m_s360.set_index("cliente_id")["entidade"])
    a = a.dropna(subset=["entidade"]).groupby(["entidade", "periodo"], as_index=False)["amostras"].sum()

    ent = a.merge(rec, on=["entidade", "periodo"], how="outer").fillna(0.0)
    ent["amostras"] = ent["amostras"].astype(float)
    g = ent.groupby("periodo")
    mensal = g[["amostras", "faturamento", "analise", "kit", "outros"]].sum()
    mensal["clientes_com_amostras"] = g["amostras"].apply(lambda s: int((s > 0).sum()))
    mensal["clientes_com_faturamento"] = g["faturamento"].apply(lambda s: int((s > 0).sum()))
    mensal = mensal.reset_index()

    ini12 = corte - pd.DateOffset(months=12)
    e12 = ent[ent["periodo"] >= ini12]
    rpa = pd.concat([receita_por_amostra(e12, alvo).assign(alvo=alvo) for alvo in ("faturamento", "analise")],
                    ignore_index=True)
    rpa = rpa[["alvo", "linhas", "entidades", "amostras", "receita", "receita_por_amostra", "mediana_por_entidade"]]
    ambos = ent[ent.groupby("entidade")["amostras"].transform("sum").gt(0)
                & ent.groupby("entidade")["faturamento"].transform("sum").gt(0)]
    corr = correlacao_defasada(ambos, "amostras", "faturamento", por="entidade", centrar=True)

    serie_fat = ent.loc[ent["faturamento"] > 0, ["entidade", "periodo", "faturamento"]].rename(
        columns={"entidade": "cliente", "faturamento": "valor"})
    classes = decompor_receita(serie_fat, ref) if len(serie_fat) else pd.DataFrame(
        columns=["classe", "clientes", "receita_12m", "receita_mensal", "pct_receita", "em_escopo"])
    # T112: conta_id e zoho_id como texto aparado (bigint × string, ou "123.0" de coluna com nulo, não casavam)
    zc = z[["zoho_id", "entidade"]].assign(conta_id=_id_texto(z["zoho_id"])).drop(columns="zoho_id") \
        .drop_duplicates("conta_id")
    d = deals.assign(conta_id=_id_texto(deals["conta_id"])).merge(zc, on="conta_id", how="left")
    prev = previsoes_corte(serie_fat, d, ref, h, limiar=limiar) if len(serie_fat) else pd.DataFrame()
    risco = risco_dupla_contagem(prev) if len(prev) else {}
    if len(serie_fat):
        cl = classes_no_corte(serie_fat[serie_fat["periodo"] <= ref], ref)
        escopo = set(cl.loc[cl["classe"].isin(CLASSES_ESCOPO), "cliente"])
    else:
        escopo = set()
    meses_h1 = pd.date_range(inicio_mes(ref) + pd.DateOffset(months=1), periods=h, freq="MS")
    diag_h1 = diagnostico_h1(d, ref, meses_h1, escopo, limiar=limiar)
    seg = z.dropna(subset=["segmento"]).groupby("entidade")["segmento"].agg(lambda s: s.value_counts().idxmax())
    if len(serie_fat):
        fv, bt, btm = forecast_vendas.gerar(serie_fat, corte, h_forecast, seg)
    else:
        fv, bt, btm = pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    fat12 = rec[rec["periodo"] >= ini12]
    from src.serving.medidas import janela_12m
    am_ini, am_fim = janela_12m(corte, completude)               # T128: amostras só dos 12 meses maduros
    am12 = a[(a["periodo"] >= am_ini) & (a["periodo"] <= am_fim)]
    ponte_ok = set(m_prot.loc[m_prot["regra"].ne("sem_ponte"), "entidade"])
    tot_f, tot_a = float(fat12["faturamento"].sum()), float(am12["amostras"].sum())
    com_am, com_fat = set(am12.loc[am12["amostras"] > 0, "entidade"]), set(fat12.loc[fat12["faturamento"] > 0, "entidade"])
    excl = f["cfop"].astype(str).str[-3:].isin(p.cfop_excluidos) & (_periodo(f) >= ini12)
    cobertura = {
        "corte": str(corte.date()), "faturamento_12m": tot_f, "amostras_12m": tot_a,
        "amostras_12m_ini": str(am_ini.date()), "amostras_12m_fim": str(am_fim.date()),
        "cfop_excluido_12m": float(f.loc[excl, "total"].sum()),
        "pct_faturamento_com_entidade": (float(fat12.loc[fat12["entidade"].isin(ponte_ok), "faturamento"].sum()) / tot_f
                                         if tot_f else np.nan),
        "pct_faturamento_de_quem_tem_amostras": (float(fat12.loc[fat12["entidade"].isin(com_am), "faturamento"].sum())
                                                 / tot_f if tot_f else np.nan),
        "pct_amostras_de_quem_tem_faturamento": (float(am12.loc[am12["entidade"].isin(com_fat), "amostras"].sum())
                                                 / tot_a if tot_a else np.nan),
        "clientes_com_amostras_12m": len(com_am), "clientes_com_faturamento_12m": len(com_fat),
        "clientes_com_os_dois_12m": len(com_am & com_fat),
        "deals_lidos": int(len(deals)), "deals_sem_conta": int(d["entidade"].isna().sum()),
        "limiar_oportunidade": limiar, "horizonte": h, "dupla_contagem": risco, "h1_diagnostico": diag_h1,
    }
    return {"mensal": mensal, "receita_por_amostra": rpa, "correlacao": corr, "classes": classes,
            "previsao": prev, "cobertura": cobertura, "forecast_vendas": fv, "backtest_vendas": bt,
            "backtest_vendas_metricas": btm}


# ---------------------------------------------------------------- relatório e gravação
def relatorio_markdown(r: dict) -> str:
    """Relatório só com agregados (Teams/e-mail). Todo número vem com uma comparação ao lado."""
    c = r["cobertura"]
    m = r["mensal"].tail(12)
    l = [f"# KPI 2: vendas derivadas do consumo (corte {c['corte']})", ""]
    l += ["## Em resumo", "",
          f"- Faturamento dos últimos 12 meses: R$ {_mil(c['faturamento_12m'])}, para {_mil(c['amostras_12m'])} "
          f"amostras analisadas no mesmo período.",
          f"- {_pct(c['pct_faturamento_com_entidade'])} do faturamento casa com um cliente da ponte "
          f"(o resto fica sem cliente e não entra nas comparações por cliente).",
          f"- {_pct(c['pct_faturamento_de_quem_tem_amostras'])} do faturamento vem de clientes que também enviaram "
          f"amostras; {_pct(c['pct_amostras_de_quem_tem_faturamento'])} das amostras são de clientes que faturaram.",
          f"- Clientes com os dois no período: {_n(c['clientes_com_os_dois_12m'])} de "
          f"{_n(c['clientes_com_amostras_12m'])} com amostras e {_n(c['clientes_com_faturamento_12m'])} com faturamento.",
          ""]
    tab = m.assign(mes=m["periodo"].map(_mes))[["mes", "amostras", "faturamento", "analise", "kit", "outros"]]
    l += ["## Mês a mês (12 meses)", "", _md(tab.rename(columns={"analise": "análise", "kit": "kit/frasco"})), ""]
    rpa = r["receita_por_amostra"]
    l += ["## R$ por amostra (12 meses)", "",
          "Só meses e clientes com amostras e faturamento ao mesmo tempo. A mediana por cliente mostra o cliente típico; "
          "a razão das somas pesa os grandes.", "",
          _md(rpa.rename(columns={"receita_por_amostra": "R$ por amostra (somas)",
                                  "mediana_por_entidade": "mediana por cliente", "entidades": "clientes"})), ""]
    corr = r["correlacao"]
    l += ["## Amostras de hoje explicam o faturamento de quando? (correlação dentro do cliente)", "",
          _md(corr.assign(pearson=corr["pearson"].map(lambda v: _n(v, 2)), spearman=corr["spearman"].map(lambda v: _n(v, 2)))
              .rename(columns={"lag": "meses depois", "n": "pares"})), ""]
    cl = r["classes"]
    if len(cl):
        cl = cl.assign(pct_receita=cl["pct_receita"].map(_pct), em_escopo=cl["em_escopo"].map({True: "sim", False: "não"}))
        l += ["## Faturamento de 12 meses por classe de cliente (regra do Forecast 27)", "",
              _md(cl[["classe", "clientes", "receita_12m", "pct_receita", "em_escopo"]]), ""]
    pv = r["previsao"]
    if len(pv):
        t = pv.pivot_table(index="mes", columns="variante", values="previsto").reindex(columns=list(VARIANTES))
        t = t.reset_index().assign(mes=lambda x: x["mes"].map(_mes))
        base = pv[pv["variante"] == "base"]["previsto"].sum()
        soma = pv[pv["variante"] == "soma"]["previsto"].sum()
        l += [f"## Previsão de faturamento dos próximos {c['horizonte']} meses", "",
              f"Base = regra do Forecast 27 calculada dos dados. As outras colunas somam as oportunidades do Zoho com "
              f"probabilidade acima de {_n(c['limiar_oportunidade'])}%: `soma` soma tudo (como o Power BI), "
              f"`desconta_escopo` só as de quem não está na base, `desconta_parcial` só o que passa da base do cliente.",
              "", _md(t), "",
              f"Somar todas as oportunidades muda a previsão do período em {_pct(soma / base - 1, 1, True) if base else '—'} "
              "contra a base."]
        dc = c.get("dupla_contagem") or {}
        dg = c.get("h1_diagnostico") or {}
        if dg.get("motivo", "ok") != "ok":      # T112: sem % de 1 ou 2 negócios; o motivo explica
            l += [f"Sem % de dupla contagem: {dg.get('motivo_texto')}."]
        elif dc.get("opp_total"):
            l += [f"Das oportunidades somadas, {_n(dc.get('pct_em_escopo'))}% são de clientes que a base já projeta "
                  f"(risco de contar duas vezes) e {_n(dc.get('pct_ja_projetada'))}% do valor já está na base."]
        l += [""]
    l += ["## Cuidados de leitura", "",
          f"- Remessas de ativo, material de consumo e faturamento de entrega futura (CFOP terminado em 554, 557, 922) "
          f"ficam fora: R$ {_mil(c['cfop_excluido_12m'])} em 12 meses.",
          f"- {_n(c['deals_sem_conta'])} de {_n(c['deals_lidos'])} oportunidades não casam com uma conta do Zoho.",
          "- O Zoho guarda só o estado atual de cada oportunidade; a probabilidade é a de hoje.", ""]
    return "\n".join(l)


def saidas_contrato(r: dict, corte) -> dict[str, pd.DataFrame]:
    """As tabelas de `montar` no contrato do semântico `als_vendas` (T85, D35): `vendas_mensal`, `vendas_parametros` e
    `vendas_classes`, cada uma com a `data_corte` da rodada. Vazias ficam de fora (o G4 pede linhas)."""
    corte = pd.Timestamp(corte)
    out: dict[str, pd.DataFrame] = {}
    m = r["mensal"]
    if m is not None and len(m):
        v = m[["periodo", "amostras", "faturamento", "analise", "kit", "outros", "clientes_com_amostras",
               "clientes_com_faturamento"]].copy()
        v["periodo"] = pd.to_datetime(v["periodo"])
        v[["clientes_com_amostras", "clientes_com_faturamento"]] = v[["clientes_com_amostras",
                                                                      "clientes_com_faturamento"]].astype("int64")
        out["vendas_mensal"] = v.assign(data_corte=corte).reset_index(drop=True)
    rpa = r["receita_por_amostra"]
    if rpa is not None and len(rpa):
        v = rpa[["alvo", "linhas", "entidades", "amostras", "receita", "receita_por_amostra",
                 "mediana_por_entidade"]].copy()
        v[["linhas"]] = v[["linhas"]].astype("int64")
        v["entidades"] = v["entidades"].astype("Int64")
        out["vendas_parametros"] = v.assign(data_corte=corte).reset_index(drop=True)
    cl = r["classes"]
    if cl is not None and len(cl):
        v = cl[["classe", "clientes", "receita_12m", "receita_mensal", "pct_receita", "em_escopo"]].copy()
        v["classe"] = v["classe"].astype(str)
        v["clientes"] = v["clientes"].astype("int64")
        v["em_escopo"] = v["em_escopo"].astype(bool)
        out["vendas_classes"] = v.assign(data_corte=corte).reset_index(drop=True)
    fv = r.get("forecast_vendas")
    if fv is not None and len(fv):      # T60: já no contrato
        out["forecast_vendas"] = fv.reset_index(drop=True)
    return out


def gravar_saidas(saidas: dict[str, pd.DataFrame], pasta: Path) -> dict:
    """Valida cada saída de `saidas_contrato` no G4 e grava `<nome>.parquet` em `pasta` (a raiz de
    `Files/als_oilmodel/saida/`, de onde o semântico em Import lê) só das aprovadas. Devolve `gravadas`, `reprovadas`
    e as falhas do G4."""
    from src.serving.contrato import aprovado, contrato, validar
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    rel: dict = {"gravadas": [], "reprovadas": [], "falhas_g4": []}
    for nome, df in saidas.items():
        res = validar(nome, df)
        rel["falhas_g4"] += [g for g in res if not g["ok"]]
        if aprovado(res):
            df.to_parquet(pasta / contrato(nome).arquivo, index=False, coerce_timestamps="us",
                          allow_truncated_timestamps=True)
            rel["gravadas"].append({"saida": nome, "arquivo": contrato(nome).arquivo, "linhas": len(df)})
        else:
            rel["reprovadas"].append(nome)
    return rel


def gravar(r: dict, pasta: Path) -> list[str]:
    """Parquet das tabelas agregadas, cobertura.json e relatorio_vendas.md em `pasta` (Files/als_oilmodel/saida/vendas)."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    arqs = []
    for nome in ("mensal", "receita_por_amostra", "correlacao", "classes", "previsao", "backtest_vendas",
                 "backtest_vendas_metricas"):
        if nome not in r:
            continue
        df = r[nome]
        if df is None or not len(df):
            continue
        arq = pasta / f"{nome}.parquet"
        df.to_parquet(arq, index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
        arqs.append(str(arq))
    (pasta / "cobertura.json").write_text(json.dumps(r["cobertura"], ensure_ascii=False, indent=1, default=float),
                                          encoding="utf-8")
    (pasta / "relatorio_vendas.md").write_text(relatorio_markdown(r), encoding="utf-8")
    return arqs + [str(pasta / "cobertura.json"), str(pasta / "relatorio_vendas.md")]


__all__ = ["CLASSES_ESCOPO", "FONTES", "SQL_DEALS", "SQL_NOMES", "gravar", "montar", "relatorio_markdown",
           "sql_faturado_mes", "sql_faturamento_mes", "sql_fontes"]
