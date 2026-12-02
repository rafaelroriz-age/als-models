"""T72 (E1, docs_fabric/25 §3): tabela larga `als_fc_resumo_cliente`, uma linha por cliente × data de corte.

É a tabela principal do Data Agent para "como está o cliente X": junta, do nível cliente das saídas do contrato,
a previsão de 3 e 12 meses, o realizado, o potencial e o % Achieved, a classe de recorrência, o alerta, o
laboratório principal e as colunas reservadas para o churn (M4, T76) e os frascos (M6, T77), e escreve uma ação
sugerida e uma frase de explicação a partir dos números.

Regras (documentadas no doc 10 §3.3):
- Faixas de 3 e 12 meses = soma dos p10 e p90 mensais (faixa conservadora, mais larga que a do período).
- Classe = recorrência das amostras (`regras.classificar_clientes` com valor = amostras), no último dia antes do corte.
- Ação sugerida (primeira regra que vale): sem amostra nos 12 meses antes do corte (inativo, T113: fora da lista de
  contato; inclui quem nunca mandou amostra, que a classe trata como churn) → sem envio → queda > 20% → parado há mais
  de 6 meses (classe churn) → zerado há 3 meses depois de volume (T130, classe `zerado`) → 12 meses mais de 30%
  abaixo dos anteriores com base ≥ 200 (T130) → risco de churn alto → abaixo de 50% do potencial → previsão 3m mais de 20% abaixo do mesmo
  período do ano anterior → manter acompanhamento.
- Prioridade (T113, `priorizar`): cada ação tem as amostras/ano em jogo (queda, sem envio e parado: realizado 12m;
  risco alto: probabilidade × realizado 12m; potencial: potencial − realizado 12m; previsão: 4 × a falta de 3 meses
  contra o ano anterior). Entre os clientes com ação, do maior para o menor em jogo: alta = os que entram antes de
  acumular 80% do total em jogo (Pareto) e todo alerta do mês (queda, sem envio); média = antes de 95%; baixa = o
  resto. `ordem_prioridade` 1..N segue alta → média → baixa e, dentro, o maior em jogo.
- Alerta: o do `periodo` mais recente da saída `alertas` antes do corte, que desde a T106 é o último mês maduro (pode
  ser corte − 2); `alerta_mes` leva esse mês e a frase cita ele, não o `ultimo_mes` (corte − 1).
- Frase: todo número vem comparado (com o ano anterior, com o potencial ou com a base do alerta); sem nome de função.

Pandas puro: roda igual local e no Fabric.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.features.regras import ParametrosRecorrencia, classificar_clientes
from src.serving.contrato import CONTRATOS, PRIORIDADES  # noqa: F401 (PRIORIDADES reexportado)

LIMIAR_POTENCIAL = 0.5        # abaixo disso de % Achieved = oportunidade
LIMIAR_PREVISAO = -0.20       # previsão 3m mais de 20% abaixo do mesmo período do ano anterior
PARETO_ALTA = 0.80            # T113: alta = clientes que somam os primeiros 80% das amostras em jogo
PARETO_MEDIA = 0.95           # média = até 95%; baixa = o resto
LIMIAR_QUEDA_12M = -0.30      # T130: 12 meses mais de 30% abaixo dos 12 meses anteriores...
BASE_MIN_QUEDA_12M = 200.0    # ...com pelo menos 200 amostras no ano anterior (evita ruído de cliente pequeno)
MESES_ZERADO = 3              # T130: sem nenhuma amostra nos últimos 3 meses...
VOLUME_MIN_ZERADO = 12.0      # ...depois de pelo menos 12 amostras nos 12 meses anteriores a esse período
CLASSE_ZERADO = "zerado"
FAIXAS_CHURN = ((0.0, 0.2, "baixo"), (0.2, 0.5, "medio"), (0.5, 1.01, "alto"))
ACOES = {
    "inativo": "Inativo: sem amostra nos últimos 12 meses (revisar o cadastro; fora da lista de contato)",
    "sem_envio": "Confirmar envio com o cliente: o último mês teve até 1 amostra",
    "queda": "Contato comercial: consumo caiu mais de 20% sobre a base",
    "queda_12m": "Contato comercial: consumo dos últimos 12 meses caiu mais de 30% sobre os 12 meses anteriores",
    "zerado": "Contato comercial: sem amostra nos últimos 3 meses depois de volume relevante (confirmar se parou)",
    "parado": "Cliente parado há mais de 6 meses: tentar reativar ou revisar o cadastro",
    "churn": "Prioridade de retenção: risco alto de parar de mandar amostra",
    "potencial": "Oportunidade: cliente abaixo de 50% do potencial da frota",
    "previsao": "Acompanhar: previsão abaixo do mesmo período do ano anterior",
    "manter": "Manter acompanhamento",
}
_MES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _n(v) -> str:
    s = f"{float(v):,.0f}"
    return s.replace(",", ".")


def _p(v, sinal: bool = False) -> str:
    s = f"{100 * float(v):.0f}%"
    return ("+" + s) if sinal and float(v) > 0 else s


def _m(d) -> str:
    d = pd.Timestamp(d)
    return f"{_MES[d.month - 1]}/{d.year % 100:02d}"


def _ok(v) -> bool:
    return v is not None and not (isinstance(v, float) and np.isnan(v)) and not pd.isna(v)


def faixa_churn(p: pd.Series) -> pd.Series:
    out = pd.Series(None, index=p.index, dtype=object)
    for lo, hi, rot in FAIXAS_CHURN:
        out[(p >= lo) & (p < hi)] = rot
    return out


def _soma_janela(fc: pd.DataFrame, ini: pd.Timestamp, n: int, col: str) -> pd.Series:
    j = fc[(fc["periodo"] >= ini) & (fc["periodo"] < ini + pd.DateOffset(months=n))]
    return j.groupby("entidade_id")[col].sum(min_count=1)


def _classe(hist: pd.DataFrame, corte: pd.Timestamp) -> pd.Series:
    m = hist.rename(columns={"entidade_id": "cliente", "realizado": "valor"})[["cliente", "periodo", "valor"]]
    if m.empty:
        return pd.Series(dtype=object)
    cl = classificar_clientes(m, corte - pd.Timedelta(days=1), ParametrosRecorrencia())
    classe = cl.set_index("cliente")["classe"]
    # T130: zerado há ≥ 3 meses depois de volume relevante não é "não recorrente ativo" nem "recorrente"
    mes = m.assign(periodo=pd.to_datetime(m["periodo"]).dt.to_period("M").dt.to_timestamp())
    corte_m = corte.to_period("M").to_timestamp()
    rec = mes[mes["periodo"] >= corte_m - pd.DateOffset(months=MESES_ZERADO)].groupby("cliente")["valor"].sum()
    ant = mes[(mes["periodo"] < corte_m - pd.DateOffset(months=MESES_ZERADO))
              & (mes["periodo"] >= corte_m - pd.DateOffset(months=MESES_ZERADO + 12))].groupby("cliente")["valor"].sum()
    z = (rec.reindex(classe.index).fillna(0.0) <= 0) & (ant.reindex(classe.index).fillna(0.0) >= VOLUME_MIN_ZERADO)
    return classe.where(~(z & classe.isin(["recorrente", "nao_recorrente_ativo"])), CLASSE_ZERADO)


def acao(r: dict) -> str:
    if "realizado_12m" in r and not (_ok(r["realizado_12m"]) and r["realizado_12m"] > 0):
        return ACOES["inativo"]
    if r.get("alerta_tipo") == "sem_envio":
        return ACOES["sem_envio"]
    if r.get("alerta_tipo") == "queda":
        return ACOES["queda"]
    if r.get("classe") == "churn":
        return ACOES["parado"]
    if r.get("classe") == CLASSE_ZERADO:
        return ACOES["zerado"]
    if (_ok(r.get("variacao_12m")) and r["variacao_12m"] < LIMIAR_QUEDA_12M
            and _ok(r.get("realizado_12m_anterior")) and r["realizado_12m_anterior"] >= BASE_MIN_QUEDA_12M):
        return ACOES["queda_12m"]
    if r.get("faixa_risco_churn") == "alto":
        return ACOES["churn"]
    if _ok(r.get("pct_achieved")) and r["pct_achieved"] < LIMIAR_POTENCIAL:
        return ACOES["potencial"]
    if _ok(r.get("variacao_prev_3m")) and r["variacao_prev_3m"] < LIMIAR_PREVISAO:
        return ACOES["previsao"]
    return ACOES["manter"]


def contar_acoes(acoes: pd.Series) -> dict:
    """T130: separa quem pede ação (contato, retenção, oportunidade, acompanhar) de inativo (fora da lista de contato),
    parado há mais de 6 meses (cadastro) e manter. `com_acao` não inclui inativos nem parados."""
    a = acoes.astype(str)
    ini, par, man = (a == ACOES["inativo"]), (a == ACOES["parado"]), (a == ACOES["manter"])
    return {"clientes": int(len(a)), "com_acao": int((~(ini | par | man)).sum()), "inativos": int(ini.sum()),
            "parados": int(par.sum()), "manter": int(man.sum())}


def _num(df: pd.DataFrame, c: str) -> pd.Series:
    return pd.to_numeric(df[c], errors="coerce").astype(float) if c in df else pd.Series(np.nan, df.index)


def amostras_em_jogo(df: pd.DataFrame) -> pd.Series:
    """Amostras por ano que a ação sugerida de cada cliente defende ou captura (0 em manter e inativo)."""
    a = df["acao_sugerida"]
    r12 = _num(df, "realizado_12m").fillna(0.0)
    v = pd.Series(0.0, index=df.index)
    m = a.isin([ACOES["sem_envio"], ACOES["queda"], ACOES["parado"], ACOES["zerado"], ACOES["queda_12m"]])
    v[m] = r12[m]
    m = a == ACOES["churn"]
    v[m] = (_num(df, "prob_churn_3m").fillna(0.0) * r12)[m]
    m = a == ACOES["potencial"]
    v[m] = (_num(df, "potencial_12m") - r12)[m]
    m = a == ACOES["previsao"]
    v[m] = (4 * (_num(df, "realizado_3m_ano_anterior") - _num(df, "prev_3m_p50")))[m]
    return v.fillna(0.0).clip(lower=0.0)


def priorizar(df: pd.DataFrame) -> pd.DataFrame:
    """`amostras_em_jogo`, `prioridade` e `ordem_prioridade` a partir de colunas do contrato `resumo_cliente`
    (acao_sugerida, realizado_12m, prob_churn_3m, potencial_12m, prev_3m_p50, realizado_3m_ano_anterior,
    alerta_tipo, cliente_id). Regra no docstring do módulo (T113)."""
    df = df.copy()
    df["amostras_em_jogo"] = amostras_em_jogo(df)
    pri = pd.Series("baixa", index=df.index, dtype=object)
    pri[df["acao_sugerida"] == ACOES["manter"]] = "manter"
    pri[df["acao_sugerida"] == ACOES["inativo"]] = "inativo"
    com = pri == "baixa"
    c = df.loc[com, ["cliente_id", "amostras_em_jogo"]].assign(_id=lambda x: x["cliente_id"].astype(str))
    c = c.sort_values(["amostras_em_jogo", "_id"], ascending=[False, True])
    tot = float(c["amostras_em_jogo"].sum())
    antes = (c["amostras_em_jogo"].cumsum() - c["amostras_em_jogo"]) / tot if tot > 0 else pd.Series(1.0, c.index)
    alerta = df.get("alerta_tipo", pd.Series(None, index=df.index)).isin(["queda", "sem_envio"])
    pri[c.index[antes < PARETO_MEDIA]] = "media"
    pri[c.index[antes < PARETO_ALTA]] = "alta"
    pri[com & alerta] = "alta"
    df["prioridade"] = pri
    nivel = pri[c.index].map({"alta": 0, "media": 1, "baixa": 2})
    c = c.assign(_n=nivel).sort_values(["_n", "amostras_em_jogo", "_id"], ascending=[True, False, True])
    df["ordem_prioridade"] = pd.Series(range(1, len(c) + 1), index=c.index).reindex(df.index).astype("Int64")
    return df


def explicacao(r: dict, corte: pd.Timestamp) -> str:
    """Frase curta com os números comparados; vazio vira omissão, nunca 'nan'."""
    partes = []
    if _ok(r.get("prev_3m_p50")):
        fim = corte + pd.DateOffset(months=2)
        t = (f"Previsão de {_n(r['prev_3m_p50'])} amostras de {_m(corte)} a {_m(fim)} "
             f"(faixa {_n(r['prev_3m_p10'])} a {_n(r['prev_3m_p90'])})")
        if _ok(r.get("variacao_prev_3m")):
            t += f", {_p(r['variacao_prev_3m'], True)} sobre o mesmo período do ano anterior"
        partes.append(t)
    t = f"{_n(r['realizado_12m'])} amostras nos últimos 12 meses"
    if _ok(r.get("variacao_12m")):
        t += f" ({_p(r['variacao_12m'], True)} sobre os 12 meses anteriores)"
    if _ok(r.get("pct_achieved")) and _ok(r.get("potencial_12m")):
        t += f", {_p(r['pct_achieved'])} do potencial estimado de {_n(r['potencial_12m'])} por ano"
    partes.append(t)
    mes = r.get("alerta_mes") if _ok(r.get("alerta_mes")) else r["ultimo_mes"]
    if r.get("alerta_tipo") == "queda" and _ok(r.get("alerta_variacao_pct")):
        partes.append(f"Em {_m(mes)} caiu {_p(r['alerta_variacao_pct'])} sobre a base de comparação")
    elif r.get("alerta_tipo") == "sem_envio":
        partes.append(f"Em {_m(mes)} mandou até 1 amostra, contra a média habitual")
    if _ok(r.get("prob_churn_3m")):
        partes.append(f"Risco de parar de mandar amostra em 3 meses: {_p(r['prob_churn_3m'])} ({r['faixa_risco_churn']})")
    if _ok(r.get("frascos_dias_ate_acabar")):
        partes.append(f"Frascos estimados para cerca de {_n(r['frascos_dias_ate_acabar'])} dias (aproximação)")
    return ". ".join(partes) + "."


def montar(saidas: dict[str, pd.DataFrame], corte: pd.Timestamp, mix_lab: pd.DataFrame | None = None,
           churn: pd.DataFrame | None = None, frascos: pd.DataFrame | None = None,
           atributos: pd.DataFrame | None = None) -> pd.DataFrame:
    """Resumo por cliente a partir de `forecast_consumo`, `pct_achieved` e `alertas` (saídas do contrato).
    Opcionais: `mix_lab` (laboratorio.mix_laboratorio), `churn` [cliente_id, prob_churn_3m, fatores_churn] (T76) e
    `frascos` [cliente_id, frascos_saldo_estimado, frascos_dias_ate_acabar] (T77) e `atributos`
    (laboratorio.atributos_cliente, índice cliente_id: pais, moeda, laboratorio_principal_nome, grupo_lab; T53)."""
    corte = pd.Timestamp(corte)
    cols = CONTRATOS["resumo_cliente"].nomes()
    fc = saidas["forecast_consumo"]
    fc = fc[(fc["nivel"] == "cliente") & (fc["granularidade"] == "mes")].copy()
    if fc.empty:
        return pd.DataFrame(columns=cols)
    fc["periodo"] = pd.to_datetime(fc["periodo"])
    hist = fc[fc["periodo"] < corte]
    ult = corte - pd.DateOffset(months=1)
    r = fc.drop_duplicates("entidade_id").set_index("entidade_id")[["entidade_nome", "segmento"]]
    r = r.rename(columns={"entidade_nome": "cliente_nome"})
    r["ultimo_mes"] = ult
    r["realizado_ultimo_mes"] = hist[hist["periodo"] == ult].set_index("entidade_id")["realizado"]
    r["realizado_12m"] = _soma_janela(hist, corte - pd.DateOffset(months=12), 12, "realizado")
    ant = _soma_janela(hist, corte - pd.DateOffset(months=24), 12, "realizado")
    primeiro = hist.groupby("entidade_id")["periodo"].min()
    tem_24 = primeiro <= corte - pd.DateOffset(months=24)
    tem_12 = primeiro <= corte - pd.DateOffset(months=12)
    r["realizado_12m_anterior"] = ant.where(tem_24.reindex(ant.index, fill_value=False))
    for n in (3, 12):
        for q in ("p10", "p50", "p90"):
            r[f"prev_{n}m_{q}"] = _soma_janela(fc, corte, n, f"prev_{q}")
    aa = _soma_janela(hist, corte - pd.DateOffset(months=12), 3, "realizado")
    r["realizado_3m_ano_anterior"] = aa.where(tem_12.reindex(aa.index, fill_value=False))
    r["realizado_ultimo_mes"] = r["realizado_ultimo_mes"].fillna(0.0)
    r["realizado_12m"] = r["realizado_12m"].fillna(0.0)
    r["variacao_12m"] = r["realizado_12m"] / r["realizado_12m_anterior"].where(r["realizado_12m_anterior"] > 0) - 1
    r["variacao_prev_3m"] = r["prev_3m_p50"] / r["realizado_3m_ano_anterior"].where(
        r["realizado_3m_ano_anterior"] > 0) - 1

    pa = saidas.get("pct_achieved")
    if pa is not None and len(pa):
        pa = pa[pa["nivel"] == "cliente"].set_index("entidade_id")
        for c in ("porte", "n_equip", "potencial_12m"):
            r[c] = pa[c].reindex(r.index)
    else:
        r["porte"], r["n_equip"], r["potencial_12m"] = None, np.nan, np.nan
    r["potencial_12m"] = pd.to_numeric(r["potencial_12m"], errors="coerce").astype(float)
    r["pct_achieved"] = r["realizado_12m"] / r["potencial_12m"].where(r["potencial_12m"] > 0)

    r["classe"] = _classe(hist[["entidade_id", "periodo", "realizado"]], corte).reindex(r.index)
    r["classe"] = r["classe"].fillna("churn")

    al = saidas.get("alertas")
    r["alerta_tipo"], r["alerta_variacao_pct"], r["alerta_mes"] = None, np.nan, pd.NaT
    if al is not None and len(al):
        a = al[(al["nivel"] == "cliente") & al["tipo"].isin(["queda", "sem_envio"])].copy()
        a["periodo"] = pd.to_datetime(a["periodo"])
        a = a[a["periodo"] < corte]                        # T106: mês maduro (pode ser corte − 2); só o mais recente
        a = a[a["periodo"] == a["periodo"].max()]
        a = a.sort_values("tipo", key=lambda s: s.map({"sem_envio": 0, "queda": 1})).drop_duplicates("entidade_id")
        a = a.set_index("entidade_id")
        r["alerta_tipo"] = a["tipo"].reindex(r.index)
        r["alerta_variacao_pct"] = a["variacao_pct"].reindex(r.index)
        r["alerta_mes"] = a["periodo"].reindex(r.index)
    r["alerta_mes"] = pd.to_datetime(r["alerta_mes"])

    r["laboratorio_principal"], r["pct_laboratorio_principal"] = None, np.nan
    if mix_lab is not None and len(mix_lab):
        pr = mix_lab[mix_lab["principal"]].set_index("cliente_id")
        r["laboratorio_principal"] = pr["laboratorio_id"].reindex(r.index)
        r["pct_laboratorio_principal"] = pr["participacao"].reindex(r.index)

    for c in ("laboratorio_principal_nome", "grupo_lab", "pais", "moeda"):
        r[c] = None
        if atributos is not None and len(atributos) and c in atributos:
            r[c] = atributos[c].reindex(r.index)
    if mix_lab is not None and len(mix_lab) and "laboratorio_nome" in mix_lab:   # sem atributos, o nome vem do mix
        pr = mix_lab[mix_lab["principal"]].set_index("cliente_id")
        r["laboratorio_principal_nome"] = r["laboratorio_principal_nome"].where(
            r["laboratorio_principal_nome"].notna(), pr["laboratorio_nome"].reindex(r.index))
        r["grupo_lab"] = r["grupo_lab"].where(r["grupo_lab"].notna(), pr["grupo_lab"].reindex(r.index))

    r["prob_churn_3m"], r["fatores_churn"] = np.nan, None
    if churn is not None and len(churn):
        ch = churn.set_index("cliente_id")
        r["prob_churn_3m"] = ch["prob_churn_3m"].reindex(r.index)
        r["fatores_churn"] = ch["fatores_churn"].reindex(r.index)
    r["prob_churn_3m"] = r["prob_churn_3m"].astype(float)
    r["faixa_risco_churn"] = faixa_churn(r["prob_churn_3m"])

    r["frascos_saldo_estimado"], r["frascos_dias_ate_acabar"] = np.nan, np.nan
    if frascos is not None and len(frascos):
        fr = frascos.set_index("cliente_id")
        for c in ("frascos_saldo_estimado", "frascos_dias_ate_acabar"):
            r[c] = fr[c].reindex(r.index).astype(float)

    r = r.reset_index().rename(columns={"entidade_id": "cliente_id"})
    for c in ("porte", "alerta_tipo", "laboratorio_principal", "fatores_churn", "faixa_risco_churn",
              "laboratorio_principal_nome", "grupo_lab", "pais", "moeda"):
        r[c] = r[c].astype(object).where(r[c].notna(), None)
    r["n_equip"] = pd.to_numeric(r["n_equip"], errors="coerce").astype("Int64")
    regs = r.to_dict("records")
    r["acao_sugerida"] = [acao(x) for x in regs]
    r["explicacao"] = [explicacao(x, corte) for x in regs]
    r = priorizar(r)
    r["data_corte"] = corte
    r["versao_modelo"] = fc["versao_modelo"].iat[0]
    return r[cols].sort_values("realizado_12m", ascending=False).reset_index(drop=True)
