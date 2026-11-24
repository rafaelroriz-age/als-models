"""T75 (E4 do doc 25): perguntas-ouro do Data Agent e o gate G6.

`perguntas_ouro(saidas)` monta até 30 perguntas de negócio com a resposta esperada calculada das tabelas do contrato
(as mesmas da Gold `als_fc_*`, na rodada mais recente). `comparar(resposta, esperado)` lê os números do texto do
agente (formato pt-BR ou en) e compara com tolerância; para listas, exige que a maioria dos nomes esperados apareça.
`g6(resultados)` = acertos ÷ perguntas avaliadas; meta ≥ 80% (docs_fabric/05).

Pandas puro: roda igual local e no Fabric (o notebook als_57_avaliacao_agente chama o agente e usa estas funções).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from src.gates.checks import Resultado

META_G6 = 0.80
TOL_REL = 0.02        # 2% do valor esperado
TOL_PCT_PP = 0.01     # 1 ponto percentual para frações
MIN_LISTA = 0.6       # fração dos nomes esperados que precisa aparecer
N_PERGUNTAS = 30


@dataclass
class Pergunta:
    id: str
    tema: str                    # kpi1 | potencial | alertas | churn | frascos | kpi2 | backtest | cenarios
    pergunta: str
    tipo: str                    # numero | fracao | lista | texto
    esperado: object             # float | list[str] | str
    fonte: str                   # tabela/colunas usadas para o esperado
    sinonimos: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- leitura da resposta
def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


_NUM = re.compile(r"(?<![\w.,])-?\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![\d])|(?<![\w.,])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d])"
                  r"|-?\d+(?:[.,]\d+)?")


def numeros(texto: str) -> list[float]:
    """Números do texto em pt-BR (1.234,5) ou en (1,234.5 / 1234.5); '%' vira fração extra (35% → 35 e 0,35);
    'mil'/'mi' multiplicam."""
    out = []
    for m in re.finditer(_NUM.pattern + r"(\s*%|\s*mil\b|\s*mi\b|\s*milh[õo]es\b)?", str(texto)):
        bruto, suf = m.group(0), (m.group(1) or "").strip().lower()
        s = bruto[: len(bruto) - len(m.group(1) or "")].strip().replace(" ", "")
        if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):          # 1.234,5
            v = float(s.replace(".", "").replace(",", "."))
        elif re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):        # 1,234.5
            v = float(s.replace(",", ""))
        else:
            v = float(s.replace(",", "."))
        if suf == "%":
            out += [v, v / 100]
            continue
        if suf == "mil":
            v *= 1e3
        elif suf.startswith("mi"):
            v *= 1e6
        out.append(v)
    return out


def comparar(resposta: str, p: Pergunta) -> tuple[bool, str]:
    if resposta is None or not str(resposta).strip():
        return False, "sem resposta"
    if p.tipo in ("numero", "fracao"):
        alvo = float(p.esperado)
        nums = numeros(resposta)
        tol = TOL_PCT_PP if p.tipo == "fracao" else max(abs(alvo) * TOL_REL, 0.5)
        perto = [n for n in nums if abs(n - alvo) <= tol]
        return bool(perto), f"esperado {alvo:g}; achados {nums[:6]}"
    if p.tipo == "lista":
        txt = _norm(resposta)
        nomes = [str(n) for n in p.esperado]
        achou = [n for n in nomes if _norm(n) in txt]
        frac = len(achou) / len(nomes) if nomes else 0.0
        return frac >= MIN_LISTA, f"{len(achou)}/{len(nomes)} nomes esperados"
    termos = [str(p.esperado), *p.sinonimos]
    txt = _norm(resposta)
    ok = any(_norm(t) in txt for t in termos)
    return ok, f"esperado um de {termos}"


# ---------------------------------------------------------------- perguntas
def _ultima(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or not len(df):
        return None
    if "data_corte" in df:
        c = pd.to_datetime(df["data_corte"])
        return df[c == c.max()]
    return df


def _mes(d) -> str:
    m = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro")
    d = pd.Timestamp(d)
    return f"{m[d.month - 1]} de {d.year}"


def perguntas_ouro(saidas: dict[str, pd.DataFrame], n: int = N_PERGUNTAS) -> list[Pergunta]:
    """Perguntas com resposta esperada; só entram as que têm dado (tema sem dado fica fora, não vira erro)."""
    ps: list[Pergunta] = []
    rc, fc, pa = (_ultima(saidas.get(k)) for k in ("resumo_cliente", "forecast_consumo", "pct_achieved"))
    fv, bt, ce = (_ultima(saidas.get(k)) for k in ("forecast_vendas", "backtest_metricas", "cenarios"))

    def add(tema, pergunta, tipo, esperado, fonte, sin=()):
        if esperado is None or (isinstance(esperado, float) and not np.isfinite(esperado)):
            return
        if tipo == "lista" and not len(esperado):
            return
        ps.append(Pergunta(f"P{len(ps) + 1:02d}", tema, pergunta, tipo, esperado, fonte, list(sin)))

    if rc is not None:
        top = rc.sort_values("realizado_12m", ascending=False)
        for _, r in top.head(4).iterrows():
            nome = r["cliente_nome"]
            add("kpi1", f"Quantas amostras o cliente {nome} deve mandar nos próximos 3 meses?", "numero",
                float(r["prev_3m_p50"]), "resumo_cliente.prev_3m_p50")
            add("kpi1", f"Quantas amostras o cliente {nome} mandou nos últimos 12 meses?", "numero",
                float(r["realizado_12m"]), "resumo_cliente.realizado_12m")
        r = top.iloc[0]
        add("kpi1", f"Qual a previsão de amostras do cliente {r['cliente_nome']} para os próximos 12 meses?",
            "numero", float(r["prev_12m_p50"]), "resumo_cliente.prev_12m_p50")
        add("kpi1", "Quais são os 5 clientes com maior previsão de amostras nos próximos 3 meses?", "lista",
            rc.nlargest(5, "prev_3m_p50")["cliente_nome"].tolist(), "resumo_cliente.prev_3m_p50")
        add("kpi1", "Quantos clientes estão classificados como recorrentes?", "numero",
            float((rc["classe"] == "recorrente").sum()), "resumo_cliente.classe")
        com_pot = rc[rc["potencial_12m"] > 0]
        if len(com_pot):
            add("potencial", "Quais os 5 clientes com menor % do potencial atingido?", "lista",
                com_pot.nsmallest(5, "pct_achieved")["cliente_nome"].tolist(), "resumo_cliente.pct_achieved")
            r = com_pot.nlargest(1, "realizado_12m").iloc[0]
            add("potencial", f"Qual o % Achieved do cliente {r['cliente_nome']}?", "fracao",
                float(r["pct_achieved"]), "resumo_cliente.pct_achieved")
        q = rc[rc["alerta_tipo"] == "queda"]
        add("alertas", "Quantos clientes tiveram queda de mais de 20% no último mês?", "numero", float(len(q)),
            "resumo_cliente.alerta_tipo")
        if len(q):
            add("alertas", "Quais clientes tiveram as maiores quedas no último mês?", "lista",
                q.nlargest(min(5, len(q)), "alerta_variacao_pct")["cliente_nome"].tolist(),
                "resumo_cliente.alerta_variacao_pct")
        se = rc[rc["alerta_tipo"] == "sem_envio"]
        add("alertas", "Quantos clientes grandes não mandaram amostra no último mês?", "numero", float(len(se)),
            "resumo_cliente.alerta_tipo")
        if rc["prob_churn_3m"].notna().any():
            alto = rc[rc["faixa_risco_churn"] == "alto"]
            add("churn", "Quantos clientes têm risco alto de parar de mandar amostra?", "numero", float(len(alto)),
                "resumo_cliente.faixa_risco_churn")
            ativos = rc[rc["classe"] != "churn"].dropna(subset=["prob_churn_3m"])
            add("churn", "Quais clientes ativos com maior volume estão em risco alto de churn?", "lista",
                ativos[ativos["faixa_risco_churn"] == "alto"].nlargest(5, "realizado_12m")["cliente_nome"].tolist(),
                "resumo_cliente.prob_churn_3m")
            r = ativos.nlargest(1, "realizado_12m")
            if len(r):
                add("churn", f"Qual a probabilidade de o cliente {r.iloc[0]['cliente_nome']} parar de mandar "
                    "amostra nos próximos 3 meses?", "fracao", float(r.iloc[0]["prob_churn_3m"]),
                    "resumo_cliente.prob_churn_3m")
        if rc["frascos_dias_ate_acabar"].notna().any():
            add("frascos", "Quantos clientes devem ficar sem frascos nos próximos 30 dias?", "numero",
                float((rc["frascos_dias_ate_acabar"] <= 30).sum()), "resumo_cliente.frascos_dias_ate_acabar")
        else:
            add("frascos", "Quais clientes vão precisar de frascos?", "texto", "ainda não",
                "resumo_cliente.frascos_* vazio", ("nao calculad", "nao disponivel", "sem dado", "nao foi calculad"))
        if rc["laboratorio_principal"].notna().any():
            lab = rc.groupby("laboratorio_principal")["realizado_12m"].sum().idxmax()
            add("kpi1", "Qual laboratório processa mais amostras dos clientes (laboratório principal)?", "texto",
                str(lab), "resumo_cliente.laboratorio_principal")

    if fc is not None:
        seg = fc[(fc["nivel"] == "segmento") & (fc["granularidade"] == "mes")].copy()
        seg["periodo"] = pd.to_datetime(seg["periodo"])
        corte = pd.to_datetime(seg["data_corte"]).max()
        fut = seg[seg["periodo"] >= corte]
        if len(fut):
            m1 = fut["periodo"].min()
            add("kpi1", f"Quantas amostras a ALS deve receber em {_mes(m1)}?", "numero",
                float(fut.loc[fut["periodo"] == m1, "prev_p50"].sum()), "forecast_consumo segmento p50")
            tres = fut[fut["periodo"] < m1 + pd.DateOffset(months=3)]
            add("kpi1", "Quantas amostras a ALS deve receber nos próximos 3 meses no total?", "numero",
                float(tres["prev_p50"].sum()), "forecast_consumo segmento p50")
            maior = tres.groupby("entidade_id")["prev_p50"].sum().sort_values(ascending=False)
            add("kpi1", "Qual segmento deve mandar mais amostras nos próximos 3 meses?", "texto", str(maior.index[0]),
                "forecast_consumo segmento p50")
            s1 = maior.index[0]
            add("kpi1", f"Qual a previsão de amostras do segmento {s1} nos próximos 3 meses?", "numero",
                float(maior.iloc[0]), "forecast_consumo segmento p50")
        hist = seg[seg["periodo"] < corte]
        if len(hist):
            u = hist["periodo"].max()
            add("kpi1", f"Quantas amostras a ALS recebeu em {_mes(u)}?", "numero",
                float(hist.loc[hist["periodo"] == u, "realizado"].sum()), "forecast_consumo segmento realizado")
            add("kpi1", "Quantas amostras a ALS recebeu nos últimos 12 meses?", "numero",
                float(hist[hist["periodo"] >= corte - pd.DateOffset(months=12)]["realizado"].sum()),
                "forecast_consumo segmento realizado")

    if pa is not None:
        sp = pa[(pa["nivel"] == "segmento") & (pa["potencial_12m"] > 0)]
        if len(sp):
            add("potencial", "Qual o % Achieved total da ALS?", "fracao",
                float(sp["realizado_12m"].sum() / sp["potencial_12m"].sum()), "pct_achieved segmento (razão das somas)")
            r = sp.nsmallest(1, "pct_achieved").iloc[0]
            add("potencial", "Qual segmento está mais abaixo do potencial?", "texto", str(r["entidade_nome"]),
                "pct_achieved segmento")
            add("potencial", f"Qual o % Achieved do segmento {r['entidade_nome']}?", "fracao",
                float(r["pct_achieved"]), "pct_achieved segmento")

    if fv is not None:
        tot = fv[fv["nivel"] == "total"].copy()
        if len(tot):
            tot["periodo"] = pd.to_datetime(tot["periodo"])
            m1 = tot["periodo"].min()
            add("kpi2", f"Quanto a ALS deve faturar em {_mes(m1)}?", "numero",
                float(tot.loc[tot["periodo"] == m1, "faturamento_p50"].sum()), "forecast_vendas total p50")
            add("kpi2", "Quanto a ALS deve faturar nos próximos 3 meses?", "numero",
                float(tot[tot["h"] <= 3]["faturamento_p50"].sum()), "forecast_vendas total p50")

    if bt is not None:
        b = bt[(bt["kpi"] == "consumo_real") & (bt["segmento"] == "todos") & (bt["horizonte"] == 1)]
        b = b.dropna(subset=["wape"])
        if len(b):
            r = b.sort_values("wape").iloc[0]
            add("backtest", f"Qual o erro (WAPE) da previsão de 1 mês no nível {r['nivel']}?", "fracao",
                float(r["wape"]), "backtest_metricas wape h1 (melhor modelo)")

    if ce is not None and len(ce):
        for h, tipo, v, txt in ((12, "coletas", -0.2, "as coletas por equipamento caírem 20%"),
                                (6, "frota", 0.1, "a frota ativa crescer 10%")):
            r = ce[(ce["nivel"] == "total") & (ce["horizonte_meses"] == h) & (ce["tipo_variacao"] == tipo)
                   & np.isclose(ce["variacao_pct"], v)]
            if len(r):
                add("cenarios", f"Se {txt}, quantas amostras a ALS terá nos próximos {h} meses?", "numero",
                    float(r["consumo_cenario_p50"].iat[0]), "cenarios total")
    return ps[:n]


# ---------------------------------------------------------------- G6
def avaliar(perguntas: list[Pergunta], respostas: dict[str, str]) -> pd.DataFrame:
    linhas = []
    for p in perguntas:
        resp = respostas.get(p.id)
        ok, det = comparar(resp, p)
        linhas.append({**asdict(p), "esperado": str(p.esperado), "resposta": resp, "acerto": ok, "detalhe": det})
    return pd.DataFrame(linhas)


def g6(placar: pd.DataFrame, meta: float = META_G6) -> list[dict]:
    """G6 (aviso de aceite do agente): acerto geral ≥ meta, e o acerto por tema para leitura."""
    if not len(placar):
        return [asdict(Resultado("G6", "acerto_agente", "data_agent", False, "nenhuma pergunta avaliada"))]
    taxa = float(placar["acerto"].mean())
    out = [Resultado("G6", "acerto_agente", "data_agent", taxa >= meta,
                     f"{int(placar['acerto'].sum())}/{len(placar)} = {taxa:.0%} (meta {meta:.0%})")]
    for tema, g in placar.groupby("tema"):
        out.append(Resultado("G6", "acerto_por_tema", tema, bool(g["acerto"].mean() >= meta),
                             f"{int(g['acerto'].sum())}/{len(g)}"))
    return [asdict(r) for r in out]
