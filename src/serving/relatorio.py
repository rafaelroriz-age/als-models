"""Relatório das saídas para ler DENTRO do notebook do Fabric (sem baixar arquivos; docs_fabric/18).

Quem roda o notebook não consegue baixar `Files/als_oilmodel/saida/` (OneLake sem sincronizar, sem licença). Este
módulo conta o resultado como uma história curta, para quem não acompanhou o projeto:
  1. Em resumo           — 4 a 6 frases com os números que importam (previsão, potencial, alertas)
  2. Como chegamos aqui  — dados lidos, regras e modelos, em linguagem de negócio
  3. Total mensal        — o que esperar mês a mês, comparado ao mesmo mês do ano anterior
  4. Segmentos           — onde está o volume e o espaço para crescer (% Achieved, potencial não capturado) e
                           de onde vem o segmento de cada cliente (T50, `segmento_origem`)
  5. Clientes            — maior potencial não capturado e distribuição do % Achieved
  6. Alertas             — quedas > 20% no mês do alerta (periodo de `alertas`), confirmadas em meses seguidos
  7. Cuidados de leitura — limitações calculadas a partir das próprias saídas
  8. Pendências de cadastro — s360 sem ponte, sem_segmento e rótulos quase duplicados (T114, pendencias_cadastro);
                            só ID cru, nome repetido/raiz fictícia e % Achieved > 300% (T122)
  9. Apêndice técnico    — contrato G4, tabelas e níveis
Sai em Markdown (copiar para o Teams/e-mail) e em HTML com gráfico (`displayHTML` no Fabric); grava `relatorio.md`
e `relatorio.html` na pasta de saída. Texto e formatação em `relatorio_texto`, HTML em `relatorio_html`.
Pandas puro, roda igual local e no Fabric.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from src.models.calibracao import razoes_total
from src.serving import avisos, glossario, medidas, pendencias_cadastro, relatorio_html, totais_relatorio
from src.serving import resumo_cliente as rcm
from src.serving import churn_segmento, perda_progressiva
from src.serving.contrato import ORIGENS_SEGMENTO, aprovado, validar_todas
from src.serving.relatorio_texto import (
    MESES_PREV,
    TOP,
    _md,
    _mes,
    _n,
    _pct,
    como_chegamos,
    como_ler,
    cuidados,
    frases_resumo,
    nota_churn,
    nota_perda_progressiva,
    nota_sem_sazonalidade,
    sem_sazonalidade,
)

AUSENTES_NA_DEV = ("forecast_vendas", "backtest_metricas", "mix_laboratorio")   # não geradas na versão dev (docs_fabric/09 §6)
_FAIXAS_PCT = ((0, .5, "abaixo de 50%"), (.5, .8, "50% a 80%"), (.8, 1.0, "80% a 100%"), (1.0, np.inf, "acima de 100%"))
_COLS_TOT = ["realizado", "prev_p10", "prev_p50", "prev_p90", "potencial"]


# ---------------------------------------------------------------- cálculo
def checagens(saidas: dict[str, pd.DataFrame], cobertura_calibrada: pd.DataFrame | None = None) -> list[dict]:
    """validar_todas sem a ausência esperada das saídas que a versão dev não gera (mesma regra do conferir_saida).
    `cobertura_calibrada` (backtest) faz o G5 ler a cobertura calibrada do modelo adotado (T66)."""
    return [r for r in validar_todas(saidas, cobertura_calibrada)
            if not (r["checagem"] == "saida_presente" and r["alvo"] in AUSENTES_NA_DEV)]


def _base_total(fc: pd.DataFrame) -> pd.DataFrame:
    """Nível mais agregado, mensal: soma dos segmentos (ou de tudo, se não houver segmento)."""
    m = fc[fc["granularidade"] == "mes"]
    b = m[m["nivel"] == "segmento"]
    return b if len(b) else m


def _faixa_total_calibrada(tot: pd.DataFrame, corte, cal: pd.DataFrame | None) -> pd.DataFrame:
    """T66: p10/p90 do total = p50 × razões calibradas no próprio total (nível `total` de `calibracao`), em vez da soma
    das faixas dos segmentos. Sem a linha do total na calibração, mantém a soma.
    T132: razão do horizonte de cada mês (1º mês previsto = h1; além do último da tabela, o último). Tabela antiga
    (uma linha, horizonte 0) vale para todos os meses."""
    q = razoes_total(cal)
    if q is None:
        return tot
    fut = tot.index >= corte
    tot = tot.copy()
    h = np.minimum(np.arange(1, int(fut.sum()) + 1), len(q)) - 1
    tot.loc[fut, "prev_p10"] = tot.loc[fut, "prev_p50"].to_numpy() * q[h, 0]
    tot.loc[fut, "prev_p90"] = tot.loc[fut, "prev_p50"].to_numpy() * q[h, 1]
    tot.loc[fut, "prev_p10"] = np.minimum(tot.loc[fut, "prev_p10"], tot.loc[fut, "prev_p50"])
    tot.loc[fut, "prev_p90"] = np.maximum(tot.loc[fut, "prev_p90"], tot.loc[fut, "prev_p50"])
    return tot


FRACAO_MADURO = medidas.FRACAO_MADURO    # T107/D43/T128: regra única em medidas (12m, último mês e ritmo)


def _hoje(h) -> pd.Timestamp:
    return pd.Timestamp.now().normalize() if h is None else pd.Timestamp(h).normalize()


def _maduros(hist: pd.DataFrame, comp: pd.DataFrame | None, hoje: pd.Timestamp) -> tuple[pd.DataFrame, list[dict]]:
    """(histórico até o último mês maduro, [meses do fim ainda chegando: mes, real, fracao, final, teto, acima_teto,
    conferir]) pela curva de `completude` (fração relativa ao fim da curva, como em
    `acompanhamento.fatores_completude`). Sem curva, tudo maduro. T121: `final` (real ÷ fração) é comparado com o teto
    de sanidade (`acompanhamento.teto_fechamento`, mesmo mês do ano anterior × tendência dos meses maduros + folga);
    `conferir` = dia em que a curva espera ≥ 85% lançado."""
    if comp is None or not len(comp) or not len(hist):
        return hist, []
    from src.pipeline.acompanhamento import dia_conferir, teto_fechamento
    fr = pd.Series([medidas.fracao_relativa(m, comp, hoje) for m in hist.index], index=hist.index)
    if not (fr >= FRACAO_MADURO).any():   # leitura anterior ao histórico (re-render de rodada antiga): não corta nada
        return hist, []
    # T128: o mesmo último mês maduro de `medidas.janela_12m` (executivo, % Achieved, vendas)
    ult = medidas.ultimo_mes_maduro(hist.index.max() + pd.DateOffset(months=1), comp, hoje)
    maduros = hist.index[hist.index <= ult]
    inc = []
    for m in hist.index[hist.index > ult]:
        real = float(hist.at[m, "realizado"])
        final = real / float(fr[m]) if fr[m] > 0 else np.nan
        teto = teto_fechamento(hist["realizado"], m, maduros)
        inc.append({"mes": m, "real": real, "fracao": float(fr[m]), "final": final, "teto": teto,
                    "acima_teto": bool(not np.isnan(teto) and not np.isnan(final) and final > teto),
                    "conferir": dia_conferir(comp, m)})
    return hist[hist.index <= ult], inc


def _confirmacao(detalhe: pd.Series) -> int:
    """Meses seguidos exigidos na queda (T67, `features/alertas.confirmar_queda`), lidos do `detalhe` da saída
    `alertas` ("...; confirmada em 3 meses"); sem a marca, 1 (só o mês do alerta)."""
    for d in detalhe.dropna().astype(str):
        m = re.search(r"confirmad\w*\s+em\s+(\d+)\s+mes", d)
        if m:
            return int(m.group(1))
    return 1


def resumo(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None, extras: dict | None = None) -> dict:
    """Tabelas e fatos do relatório, por nome. `resultados` = checagens(saidas) (recalcula se None).
    Tabelas (DataFrame): checagens, tabelas, niveis, total_mensal, prev_por_segmento, segmentos, pct_achieved_resumo,
    pct_faixas, maior_gap_potencial, alertas_por_tipo, maiores_quedas. Fatos (dict): `fatos`.
    `extras` (fora do contrato, opcionais): vencedores, cobertura_calibrada e calibracao (faixa do total) do backtest (als_52), erro_snapshots
    (erro das previsões de meses anteriores) e completude (defasagem de lançamento)."""
    ex = extras or {}
    res = checagens(saidas, ex.get("cobertura_calibrada")) if resultados is None else resultados
    hoje = None if ex.get("hoje") is None else _hoje(ex["hoje"])
    out: dict = {}
    f: dict = {"g4_ok": aprovado(res), "g4_total": len(res), "g4_falhas": sum(not r["ok"] for r in res)}
    out["checagens"] = pd.DataFrame([{"gate": r.get("gate"), "checagem": r.get("checagem"), "alvo": r.get("alvo"),
                                      "detalhe": str(r.get("detalhe", ""))[:120]} for r in res if not r["ok"]],
                                    columns=["gate", "checagem", "alvo", "detalhe"])
    linhas = []
    for nome, df in saidas.items():
        d = {"tabela": nome, "linhas": len(df)}
        for col in ("periodo", "data_corte"):
            if col in df and len(df):
                d[f"{col} min"], d[f"{col} max"] = pd.to_datetime(df[col]).min(), pd.to_datetime(df[col]).max()
        linhas.append(d)
    out["tabelas"] = pd.DataFrame(linhas)

    fc = saidas.get("forecast_consumo")
    if fc is not None and len(fc):
        fc = fc.assign(periodo=pd.to_datetime(fc["periodo"]))
        corte = pd.to_datetime(fc["data_corte"]).max()
        f["corte"] = corte
        if hoje is None:   # T128: a mesma data do executivo (corte ou última leitura diária), não o relógio
            hoje = medidas.leitura_da_rodada(corte, saidas.get("acompanhamento_diario"))
        f["modelo"] = str(fc["versao_modelo"].iat[0]).split("+")[0] if "versao_modelo" in fc else "—"
        out["niveis"] = fc.groupby(["nivel", "granularidade"]).agg(
            entidades=("entidade_id", "nunique"), linhas=("periodo", "size")).reset_index()
        f["entidades"] = out["niveis"].groupby("nivel")["entidades"].sum().to_dict()
        f["n_clientes"] = int(fc.loc[fc["nivel"] == "cliente", "entidade_id"].nunique())
        base = _base_total(fc)
        tot = base.groupby("periodo")[_COLS_TOT].sum(min_count=1)
        tot = _faixa_total_calibrada(tot, corte, (extras or {}).get("calibracao"))
        hist, prev = tot[tot.index < corte], tot[tot.index >= corte]
        f["hist_ini"], f["hist_fim"] = (hist.index.min(), hist.index.max()) if len(hist) else (None, None)
        f["amostras_hist"] = hist["realizado"].sum()
        # T107: 12m, último mês e ritmo só com meses maduros (fração lançada ≥ FRACAO_MADURO); os de fim avisam
        hm, f["meses_incompletos"] = _maduros(hist, ex.get("completude"), hoje)
        f["ultimo_obs"] = hist.index.max() if len(hist) else None
        f["real_12m"] = hm["realizado"].tail(12).sum() if len(hm) >= 12 else np.nan
        f["real_12m_ant"] = hm["realizado"].iloc[-24:-12].sum() if len(hm) >= 24 else np.nan
        f["ini_12m"], f["fim_12m"] = (hm.index[-12], hm.index[-1]) if len(hm) >= 12 else (None, None)
        f["ultimo_mes"], f["ultimo_real"] = (hm.index.max(), hm["realizado"].iat[-1]) if len(hm) else (None, np.nan)
        f["media_6m"] = hm["realizado"].tail(6).mean() if len(hm) else np.nan
        f["media_12m"] = hm["realizado"].tail(12).mean() if len(hm) >= 12 else np.nan
        f["sem_sazonalidade"] = sem_sazonalidade(f["modelo"])
        # T125: mês do ano anterior fora do padrão contra a previsão (só meses maduros, D43; helper comum com vendas)
        f["sazonal"] = avisos.meses_fora_do_padrao(hm["realizado"], prev["prev_p50"])

        # mês a mês: previsão contra o mesmo mês do ano anterior
        p = prev.head(MESES_PREV).copy()
        p["ano_anterior"] = [tot["realizado"].get(m - pd.DateOffset(months=12), np.nan) for m in p.index]
        p["var_aa"] = p["prev_p50"] / p["ano_anterior"] - 1
        p["faixa_pct"] = (p["prev_p90"] - p["prev_p10"]) / p["prev_p50"] / 2
        out["previsao_mensal"] = p.reset_index()
        h6 = hist.tail(6)
        out["total_mensal"] = pd.concat([h6, prev.head(MESES_PREV)]).reset_index()
        out["serie_grafico"] = tot.reset_index()
        for k, n in (("3m", 3), ("6m", MESES_PREV)):
            q = p.head(n)
            f[f"prev_{k}"], f[f"prev_{k}_p10"], f[f"prev_{k}_p90"] = (q["prev_p50"].sum(), q["prev_p10"].sum(),
                                                                       q["prev_p90"].sum())
            f[f"aa_{k}"] = q["ano_anterior"].sum(min_count=1)
            f[f"n_{k}"], f[f"ini_{k}"], f[f"fim_{k}"] = len(q), (q.index.min() if len(q) else None), (
                q.index.max() if len(q) else None)
        f["ritmo_3m"] = f["media_12m"] * f["n_3m"] if f["n_3m"] else np.nan   # T107: ritmo recente (12m maduros)
        f["var_aa_min"], f["var_aa_max"] = (p["var_aa"].min(), p["var_aa"].max()) if len(p) else (np.nan, np.nan)
        f["faixa_media"] = p["faixa_pct"].mean() if len(p) else np.nan
        f["potencial_anual"] = prev["potencial"].head(12).sum(min_count=1) if len(prev) else np.nan

        if "segmento" in base and len(p):
            seg = base[base["periodo"].isin(p.index)].groupby("segmento")[["prev_p50", "potencial"]].sum(min_count=1)
            out["prev_por_segmento"] = seg.sort_values("prev_p50", ascending=False).reset_index()
            share = seg["prev_p50"] / seg["prev_p50"].sum()
            f["share_sem_segmento"] = float(share.get("sem_segmento", 0.0))
            f["top3_segmentos"] = list(share.sort_values(ascending=False).drop("sem_segmento", errors="ignore")
                                       .head(3).items())

    pa = saidas.get("pct_achieved")
    if pa is not None and len(pa):
        cli = pa[pa["nivel"] == "cliente"] if "nivel" in pa else pa
        com = cli.dropna(subset=["pct_achieved"])
        f["clientes_pa"], f["clientes_com_pot"] = len(cli), len(com)
        out["pct_achieved_resumo"] = pd.DataFrame([{
            "clientes": len(cli), "com potencial": len(com),
            "mediana %": com["pct_achieved"].median() * 100 if len(com) else None,
            "abaixo de 50%": int((com["pct_achieved"] < 0.5).sum()),
            "acima de 100%": int((com["pct_achieved"] > 1).sum())}])
        if len(com):
            f["pa_mediana"] = com["pct_achieved"].median()
            out["pct_faixas"] = pd.DataFrame([{
                COL_FAIXA: rot, "clientes": int(((com["pct_achieved"] >= a) & (com["pct_achieved"] < b)).sum()),
                "% dos clientes": ((com["pct_achieved"] >= a) & (com["pct_achieved"] < b)).mean() * 100,
                "potencial não capturado": (com.loc[(com["pct_achieved"] >= a) & (com["pct_achieved"] < b),
                                                    "potencial_12m"] - com.loc[(com["pct_achieved"] >= a)
                                                    & (com["pct_achieved"] < b), "realizado_12m"]).clip(lower=0).sum()}
                for a, b, rot in _FAIXAS_PCT])
        gap = com.assign(gap=(com["potencial_12m"] - com["realizado_12m"]).clip(lower=0))
        f["gap_total"] = gap["gap"].sum() if len(gap) else np.nan
        cols = ["entidade_nome", "segmento", "realizado_12m", "potencial_12m", "pct_achieved", "gap"]
        top = gap.nlargest(TOP, "gap")[cols].reset_index(drop=True)
        f["gap_top10"] = top["gap"].sum() if len(top) else np.nan
        out["maior_gap_potencial"] = top.assign(pct_achieved=top["pct_achieved"] * 100).rename(columns={
            "entidade_nome": "cliente", "realizado_12m": "realizado 12m", "potencial_12m": "potencial anual",
            "pct_achieved": PCT, "gap": "não capturado"})
        out["maior_gap_potencial"]["cliente"] = out["maior_gap_potencial"]["cliente"].map(_rotulo)   # T114
        out["maior_gap_potencial"]["segmento"] = out["maior_gap_potencial"]["segmento"].map(glossario.segmento)
        sg = pa[pa["nivel"] == "segmento"] if "nivel" in pa else pd.DataFrame()
        if len(sg):
            s = sg.set_index("entidade_id")[["realizado_12m", "potencial_12m"]]
            s[PCT] = s["realizado_12m"] / s["potencial_12m"].where(s["potencial_12m"] > 0) * 100
            # T133: uma definição só: soma, por cliente com potencial, de max(0, potencial − realizado); o líquido do
            # segmento (potencial − realizado) deixa clientes acima do benchmark compensarem os abaixo
            s["não capturado"] = gap.groupby("segmento")["gap"].sum().reindex(s.index).fillna(0.0)
            if "prev_por_segmento" in out:
                s = s.join(out["prev_por_segmento"].set_index("segmento")["prev_p50"].rename(f"previsão {MESES_PREV}m"))
            s = s.sort_values("realizado_12m", ascending=False)
            out["segmentos"] = s.rename(columns={"realizado_12m": "realizado 12m", "potencial_12m": "potencial anual"}
                                        ).rename_axis("segmento").reset_index()
            out["segmentos"]["segmento"] = out["segmentos"]["segmento"].map(glossario.segmento)   # T136
            com_pot = s.dropna(subset=["potencial anual"]) if "potencial anual" in s else s
            if len(com_pot) and com_pot["não capturado"].sum() > 0:
                top_gap = com_pot["não capturado"].sort_values(ascending=False)
                f["gap_segmentos_top3"] = list((top_gap / top_gap.sum()).head(3).items())
            r = (s["realizado_12m"] / s["potencial_12m"].where(s["potencial_12m"] > 0)).dropna()
            f["seg_acima_100"] = list(r[r > 1].sort_values(ascending=False).items())   # T107: benchmark curto
            f["real_12m_pa"] = s["realizado_12m"].sum()
            f["pot_12m_pa"] = s["potencial_12m"].sum(min_count=1)

    og = origem_segmento(saidas)   # T50: de onde vem o segmento (sem_segmento sempre visível)
    if og is not None:
        out["origem_segmento"] = og
        pct = og.set_index("chave")["pct_amostras"]
        f["seg_sem_segmento_pct"] = float(pct.get("sem_segmento", 0.0))
        f["seg_inferido_pct"] = float(pct.get("inferido", 0.0))
        f["seg_cadastro_pct"] = float(pct.drop(["sem_segmento", "inferido", "grupo"], errors="ignore").sum())

    al = saidas.get("alertas")
    if al is not None:
        f["alertas"] = int((al["tipo"] == "queda").sum())
        f["alertas_sem_envio"] = int((al["tipo"] == "sem_envio").sum())
        if len(al):
            q = al[al["tipo"] == "queda"]
            f["alerta_mes"] = pd.to_datetime(al["periodo"]).max()
            f["alerta_perda"] = (q["valor_base"] - q["valor_atual"]).sum()
            f["alerta_seg_top"] = q["segmento"].value_counts().head(3).to_dict()
            f["alerta_zero"] = int((q["valor_atual"] <= 1).sum())
            f["alerta_confirmar"] = _confirmacao(q["detalhe"] if "detalhe" in q else pd.Series(dtype=str))
        out["alertas_por_tipo"] = (al.groupby(["tipo", "segmento"]).size().rename("alertas").reset_index()
                                   .sort_values("alertas", ascending=False) if len(al) else
                                   pd.DataFrame(columns=["tipo", "segmento", "alertas"]))
        out["alertas_por_tipo"] = out["alertas_por_tipo"].assign(   # T136: rótulos do glossário
            tipo=out["alertas_por_tipo"]["tipo"].map(lambda x: glossario.ALERTAS.get(str(x), str(x))),
            segmento=out["alertas_por_tipo"]["segmento"].map(glossario.segmento))
        f["alertas_seg_total"] = len(out["alertas_por_tipo"])
        f["alertas_seg_mostrados"] = min(TOP, f["alertas_seg_total"])   # T133: a tabela corta em TOP linhas
        q = al[al["tipo"] == "queda"].nlargest(TOP, "valor_base") if len(al) else al
        q = q.assign(variacao_pct=q["variacao_pct"] * 100, perda=q["valor_base"] - q["valor_atual"])
        out["maiores_quedas"] = q[["entidade_nome", "segmento", "periodo", "valor_base", "valor_atual", "perda",
                                   "variacao_pct"]].rename(columns={
            "entidade_nome": "cliente", "periodo": "mês", "valor_base": "mesmo mês ano anterior",
            "valor_atual": "mês atual", "variacao_pct": "queda %"}).reset_index(drop=True)
        out["maiores_quedas"]["cliente"] = out["maiores_quedas"]["cliente"].map(_rotulo)   # T114
        out["maiores_quedas"]["segmento"] = out["maiores_quedas"]["segmento"].map(glossario.segmento)
    rc = saidas.get("resumo_cliente")
    if rc is not None and len(rc):   # T72: ação sugerida e laboratório principal por cliente
        acao = rc["acao_sugerida"].astype(str) if "acao_sugerida" in rc else pd.Series(dtype=str)
        f["rc_clientes"] = len(rc)
        if "classe" in rc:          # T125: "recorrente" do consumo = classe do S360 (universo explícito)
            f["n_recorrente"] = int((rc["classe"].astype(str) == "recorrente").sum())
        cont = rcm.contar_acoes(acao)           # T130: com ação = sem inativos (fora da lista) e sem parados
        f["rc_acao"], f["rc_inativos"], f["rc_parados"] = cont["com_acao"], cont["inativos"], cont["parados"]
        if "faixa_risco_churn" in rc:
            f["rc_risco_alto"] = int((rc["faixa_risco_churn"].astype(str) == "alto").sum())
        f["rc_labs"] = int(rc["laboratorio_principal"].dropna().nunique()) if "laboratorio_principal" in rc else 0
        ch = churn_segmento.por_segmento(rc)   # T151: clientes perdidos e em risco alto por segmento
        if ch is not None:
            ch["segmento"] = ch["segmento"].map(glossario.segmento)
            out["churn_segmento"] = ch
            f["churn_perdidos"] = int(ch[glossario.CLIENTES_PERDIDOS].sum())
            f["churn_risco_alto"] = int(ch[churn_segmento.COL_RISCO].sum())
            f["churn_perdidas"] = float(ch[churn_segmento.COL_PERDIDAS].sum())
            f["churn_sem_envio"] = int(ch[churn_segmento.COL_SEM_ENVIO].sum())
            f["churn_sazonal"] = int(ch[churn_segmento.COL_SAZONAL].sum())
            if "segmentos" in out:
                cols = list(churn_segmento.COLUNAS)
                cols += [c for c in (churn_segmento.COL_SEM_ENVIO, churn_segmento.COL_SAZONAL) if ch[c].sum() > 0]
                out["segmentos"] = out["segmentos"].merge(ch[["segmento", *cols]], on="segmento", how="left")
                for c in cols:   # segmento sem cliente no resumo: sem perdido, em vez de vazio
                    if c != churn_segmento.COL_PCT:
                        out["segmentos"][c] = out["segmentos"][c].fillna(0).astype(int if c != churn_segmento.COL_PERDIDAS else float)
    # T152: perda progressiva por segmento, família e compartimento (tabela churn_progressivo, fora do contrato
    # mensal: vem em `extras` ou nas saídas; sem ela, nada muda)
    pp, fpp = perda_progressiva.tabelas(ex.get("churn_progressivo", saidas.get("churn_progressivo")))
    out.update(pp)
    f.update(fpp)
    # T114: pendências de cadastro (CSV da rodada, gravado no als_51; sem ele, calculadas das próprias saídas)
    pend = ex.get("pendencias_cadastro")
    if pend is None:
        pend = pendencias_cadastro.gerar(saidas)
    if len(pend):
        out["pendencias_cadastro"] = pend
        rp = pendencias_cadastro.resumo(pend)
        f["pend_sem_ponte"], f["pend_sem_ponte_pct"] = rp["s360_sem_ponte"]["n"], rp["s360_sem_ponte"]["pct"]
        f["pend_sem_segmento"], f["pend_sem_segmento_pct"] = rp["sem_segmento"]["n"], rp["sem_segmento"]["pct"]
        f["pend_duplicados"] = rp["segmento_quase_duplicado"]["n"]
        pc_ = pendencias_cadastro   # T122: só ID cru, nome repetido/raiz fictícia e % Achieved > 300%
        f["pend_so_id"], f["pend_so_id_pct"] = rp[pc_.L_SO_ID]["n"], rp[pc_.L_SO_ID]["pct"]
        f["pend_nome_repetido"] = rp[pc_.L_NOME_REPETIDO]["n"]
        f["pend_nome_repetido_grupos"] = rp[pc_.L_NOME_REPETIDO]["grupos"]
        f["pend_achieved_alto"], f["pend_achieved_alto_pct"] = rp[pc_.L_ACHIEVED_ALTO]["n"], rp[pc_.L_ACHIEVED_ALTO]["pct"]
    fv = saidas.get("forecast_vendas")
    f["tem_vendas"] = bool(fv is not None and len(fv)) or "forecast_vendas" in (ex.get("fora_da_rodada") or {})
    bm = saidas.get("backtest_metricas")
    _extras(f, ex if bm is None or "backtest_metricas" in ex else {**ex, "backtest_metricas": bm}, hoje)
    out["fatos"] = f
    return out


def origem_segmento(saidas: dict[str, pd.DataFrame]) -> pd.DataFrame | None:
    """T50: clientes e amostras de 12 meses por origem do segmento, uma linha por origem na ordem de confiança
    (`ORIGENS_SEGMENTO`), `sem_segmento` sempre presente. Lê `pct_achieved` (nível cliente, realizado dos 12 meses
    maduros); sem ela, os 12 últimos meses de realizado do `forecast_consumo`. Sem a coluna (rodada anterior à
    T50), None."""
    pa = saidas.get("pct_achieved")
    if pa is not None and len(pa) and "segmento_origem" in pa:
        c = pa[pa["nivel"] == "cliente"][["entidade_id", "segmento_origem", "realizado_12m"]]
    else:
        fc = saidas.get("forecast_consumo")
        if fc is None or not len(fc) or "segmento_origem" not in fc:
            return None
        cli = fc[(fc["nivel"] == "cliente") & fc["realizado"].notna()]
        per = pd.to_datetime(cli["periodo"])
        cli = cli[per > per.max() - pd.DateOffset(months=12)] if len(cli) else cli
        c = cli.groupby(["entidade_id", "segmento_origem"], dropna=False, as_index=False)["realizado"].sum()
        c = c.rename(columns={"realizado": "realizado_12m"})
    if c["segmento_origem"].isna().all():
        return None
    c = c.assign(segmento_origem=c["segmento_origem"].astype(object).where(c["segmento_origem"].notna(),
                                                                           "sem_segmento"))
    g = c.groupby("segmento_origem").agg(clientes=("entidade_id", "nunique"), amostras=("realizado_12m", "sum"))
    g = g.reindex(list(ORIGENS_SEGMENTO), fill_value=0)
    tot = float(g["amostras"].sum())
    g["pct_amostras"] = g["amostras"] / tot if tot else 0.0
    g = g.rename_axis("chave").reset_index()
    return pd.DataFrame({"chave": g["chave"], "origem": g["chave"].map(glossario.ORIGEM_SEGMENTO),
                         "clientes": g["clientes"].astype(int), "amostras 12m": g["amostras"].astype(float),
                         "% das amostras": g["pct_amostras"] * 100, "pct_amostras": g["pct_amostras"]})


def churn_texto(f: dict) -> str:
    """T151: nota sob a tabela de segmentos (mesmo texto no executivo, `relatorio_texto.nota_churn`)."""
    return nota_churn(f)


def tabela_origem(og: pd.DataFrame) -> pd.DataFrame:
    """Tabela exibida (sem as colunas internas)."""
    return og.drop(columns=["chave", "pct_amostras"])


def origem_texto(f: dict) -> str:
    """Frase da seção "De onde vem o segmento" (T50)."""
    txt = (f"{_pct(f.get('seg_cadastro_pct', 0), 1)} das amostras de 12 meses têm o segmento de um cadastro (Zoho, "
           f"planilha Customer Status ou S360) e {_pct(f.get('seg_sem_segmento_pct', 0), 1)} seguem em "
           f"\"{glossario.SEM_SEGMENTO}\" (meta proposta: até 5%).")
    if f.get("seg_inferido_pct", 0) > 0:
        txt += (f" {_pct(f['seg_inferido_pct'], 1)} têm segmento **estimado pela frota**, a confirmar com o "
                "comercial; esse segmento não entra no cálculo do potencial.")
    return txt + " O segmento de cada cliente vem da primeira fonte preenchida, na ordem da tabela; nenhum cadastro é alterado."


def _rotulo(nome):
    """T114: ID cru `s360:<id>` aparece como "s360:<id> (sem cadastro no Zoho)"."""
    return pendencias_cadastro.rotulo_cliente(nome)


PCT = glossario.PCT_POTENCIAL                 # T136: coluna de % Achieved (D6) nas tabelas
COL_FAIXA = f"faixa de {glossario.ROTULOS_JS['pct_pot']}"
MESMA_RODADA = ("forecast_vendas",)   # T105: saídas do KPI 2 que o KPI 1 lê antes de o KPI 2 regravar
FRACAO_ACERTO = FRACAO_MADURO          # T105/D43: "Como acertamos" só com o mês maduro (≥ 90% lançado)


def da_rodada(saidas: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Tira de `saidas` as de `MESMA_RODADA` com `data_corte` diferente da do `forecast_consumo` (T105): no mensal,
    o KPI 1 valida e publica antes de o KPI 2 regravar o `forecast_vendas`, que ainda é o da rodada anterior.
    Devolve (saídas mantidas, {saída descartada: corte dela})."""
    fc = saidas.get("forecast_consumo")
    if fc is None or not len(fc) or "data_corte" not in fc:
        return dict(saidas), {}
    ref = pd.to_datetime(fc["data_corte"]).max()
    out, fora = dict(saidas), {}
    for nome in MESMA_RODADA:
        df = out.get(nome)
        if df is not None and len(df) and "data_corte" in df:
            c = pd.to_datetime(df["data_corte"]).max()
            if c != ref:
                fora[nome] = f"{c:%Y-%m-%d}"
                del out[nome]
    return out, fora


def _extras(f: dict, ex: dict, hoje: pd.Timestamp | None = None) -> None:
    """Fatos de confiabilidade e de completude a partir dos arquivos fora do contrato.
    "Como acertamos" (T107) avalia o mês maduro mais recente: entre os erros de `erro_snapshots`, o par (corte,
    horizonte) cujo mês avaliado (corte + horizonte) é o último mês maduro, de snapshot não retroativo, com o corte
    mais recente. Sem esse par, vale a regra da T105 (último snapshot no horizonte mínimo: retroativo ou mês ainda
    chegando saem do resumo e viram cuidado)."""
    v = ex.get("vencedores")
    if v is not None and len(v):
        f["venc"] = v.to_dict("records")
        bm = ex.get("backtest_metricas")   # T135: por que cada nível ficou com o modelo que ficou (G3 + viés)
        if bm is not None and len(bm):
            from src.serving.relatorio_backtest import explicacao_niveis
            f["explica_niveis"] = explicacao_niveis({"tabela": bm, "vencedores": v})
    c = ex.get("cobertura_calibrada")
    if c is not None and len(c):
        f["cob_min"], f["cob_max"] = c["cobertura_calibrada"].min(), c["cobertura_calibrada"].max()
        f["cob_frase"] = medidas.frase_cobertura(c)       # T128: a mesma frase do executivo
    hoje = _hoje(hoje)
    comp = ex.get("completude")
    fr_rel = np.nan
    ref = f.get("ultimo_obs") or f.get("ultimo_mes")     # T107: o último mês observado, maduro ou não
    if comp is not None and len(comp) and ref is not None:
        from src.pipeline.acompanhamento import fracao_chegada
        dias = (hoje - (pd.Timestamp(ref) + pd.offsets.MonthEnd(0))).days
        f["fracao_ultimo"] = fracao_chegada(comp, dias)
        fim = float(comp["fracao"].iloc[-1])
        fr_rel = f["fracao_ultimo"] / fim if fim > 0 else np.nan
    e = ex.get("erro_snapshots")
    if "ultimo_obs" in f:                                  # resumo já separou os meses maduros
        maduro = f.get("ultimo_mes")
    else:
        maduro = ref if ref is not None and (np.isnan(fr_rel) or fr_rel >= FRACAO_ACERTO) else None
    if e is not None and len(e) and maduro is not None:
        mes = pd.to_datetime(e["corte"])
        mes = pd.DatetimeIndex([c + pd.DateOffset(months=int(h)) for c, h in zip(mes, e["horizonte"], strict=True)])
        ok = (mes == pd.Timestamp(maduro))
        if "retroativo" in e:
            ok &= ~e["retroativo"].fillna(False).astype(bool).to_numpy()
        cand = e[ok]
        if len(cand):
            ult = pd.to_datetime(cand["corte"]).max()
            cand = cand[pd.to_datetime(cand["corte"]) == ult].assign(corte=ult)
            f["erro_snap"] = cand.assign(mes=pd.Timestamp(maduro)).to_dict("records")
            return
    if e is not None and len(e):
        e = e[e["horizonte"] == e["horizonte"].min()]
        ult = pd.to_datetime(e["corte"]).max()
        e = e[pd.to_datetime(e["corte"]) == ult].assign(corte=ult)
        alvo = ult + pd.DateOffset(months=int(e["horizonte"].iat[0]))
        if "retroativo" in e and bool(e["retroativo"].any()):
            f["erro_snap_retro"] = {"corte": ult, "mes": alvo, "gerado_em": pd.Timestamp(e["gerado_em"].max())}
        elif (ref is not None and alvo == pd.Timestamp(ref) and not np.isnan(fr_rel)
              and fr_rel < FRACAO_ACERTO):
            f["erro_snap_pendente"] = {"mes": alvo, "fracao": fr_rel}
        else:
            f["erro_snap"] = e.assign(mes=alvo).to_dict("records")


# ---------------------------------------------------------------- saída Markdown
def _aviso_corte(f: dict) -> list[str]:
    """T133: frase quando a tabela de alertas por segmento mostra só parte das linhas."""
    n, m = f.get("alertas_seg_total", 0), f.get("alertas_seg_mostrados", 0)
    return [f"_Mostrando {m} de {n} combinações de tipo e segmento (as mais frequentes)._", ""] if n > m else []


def markdown(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None, titulo: str = "",
             extras: dict | None = None) -> str:
    """Texto para colar no Teams/e-mail."""
    res = checagens(saidas) if resultados is None else resultados
    t = resumo(saidas, res, extras)
    f = t["fatos"]
    corte = f" · corte {f['corte']:%d/%m/%Y}" if f.get("corte") is not None else ""
    p = [f"## {titulo or 'ALS OilModel: previsão de consumo de amostras'}{corte}", "",
         f"**Formato das saídas (G4): {'APROVADO' if f['g4_ok'] else 'REPROVADO'}** ({f['g4_total'] - f['g4_falhas']}/{f['g4_total']} checagens ok)", "",
         "> **Como ler**", ">"] + [f"> {i}. {x}" for i, x in enumerate(como_ler(f), 1)] + ["",
         "### 1. Em resumo", ""] + [f"- {x}" for x in frases_resumo(f)] + ["", "### 2. Como chegamos aqui", ""]
    p += [f"- {x}" for x in como_chegamos(f)] + [""]
    if "previsao_mensal" in t:
        pm = t["previsao_mensal"]
        tab = pd.DataFrame({"mês": [_mes(m) for m in pm["periodo"]], "previsão (p50)": pm["prev_p50"],
                            "faixa provável (p10–p90)": [f"{_n(a)}–{_n(b)}" for a, b in zip(pm["prev_p10"], pm["prev_p90"])],
                            "mesmo mês ano anterior": pm["ano_anterior"],
                            "variação": [_pct(v, 1, True) for v in pm["var_aa"]]})
        if pm["var_aa"].abs().max() < 0.005:   # ingênuo sazonal: previsão = ano anterior, a coluna não informa
            tab = tab.drop(columns="variação")
        hist = t["total_mensal"]
        hist = hist[hist["realizado"].notna()]
        nota = nota_sem_sazonalidade(f)
        inc = {pd.Timestamp(m["mes"]) for m in f.get("meses_incompletos") or []}
        p += ["### 3. Total mensal: o que esperar", "",
              "Realizado recente: " + " · ".join(f"{_mes(m)} {_n(v)}" + (" (incompleto)" if m in inc else "")
                                                 for m, v in zip(hist["periodo"], hist["realizado"])) + ".",
              "", _md(tab), ""] + ([f"_{nota}_", ""] if nota else [])
    if "segmentos" in t:
        p += ["### 4. Segmentos: volume e espaço para crescer", "", _md(t["segmentos"].head(15)), ""]
        if "churn_perdidos" in f:   # T151
            p += [churn_texto(f), ""]
    elif "prev_por_segmento" in t:
        p += [f"### 4. Previsão dos próximos {MESES_PREV} meses por segmento", "", _md(t["prev_por_segmento"].head(15)), ""]
    if "origem_segmento" in t:   # T50
        p += ["#### De onde vem o segmento", "", origem_texto(f), "", _md(tabela_origem(t["origem_segmento"])), ""]
    if "perda_prog_segmento" in t:   # T152
        p += [f"#### {glossario.PERDA_PROGRESSIVA.capitalize()}: família, equipamento e compartimento", "",
              nota_perda_progressiva(f), "", "Por segmento:", "", _md(t["perda_prog_segmento"]), "",
              f"Por família ({glossario.maiores(TOP)}):", "", _md(t["perda_prog_familia"]), "",
              f"Por tipo de compartimento ({glossario.maiores(TOP)}):", "", _md(t["perda_prog_compartimento"]), ""]
    if "pct_faixas" in t:
        p += [f"### 5. Clientes: {PCT} e potencial não capturado", "", _md(t["pct_faixas"]), "",
              _md(t["maior_gap_potencial"]), ""]
    if "maiores_quedas" in t:
        p += ["### 6. Alertas de queda e sem envio", "", _md(t["alertas_por_tipo"].head(TOP)), "", *_aviso_corte(f), f"As {glossario.maiores(TOP)} quedas (clientes de maior base):", "",
              _md(t["maiores_quedas"]), ""]
    p += ["### 7. Cuidados de leitura", ""] + [f"- {x}" for x in cuidados(f)] + [""]
    if "pendencias_cadastro" in t:
        p += ["### 8. Pendências de cadastro", "", pendencias_texto(f), ""]
        for lst, tab in pendencias_cadastro.top(t["pendencias_cadastro"], TOP).items():
            p += [f"{pendencias_cadastro.TITULOS[lst]} ({glossario.maiores(TOP)}):", "", _md(tab), ""]
    p += ["### 9. Apêndice técnico", "", _md(t["tabelas"]), ""]
    if "niveis" in t:
        p += [_md(t["niveis"]), ""]
    if not t["checagens"].empty:
        p += ["Checagens com falha:", "", _md(t["checagens"]), ""]
    return "\n".join(p)


def pendencias_texto(f: dict) -> str:
    """Duas frases com o tamanho das listas de pendências (T114; a segunda, T122)."""
    t122 = (f" Além disso, {_n(f.get('pend_so_id', 0))} clientes aparecem só pelo ID (s360:/zoho:/protheus:, "
            f"{_pct(f.get('pend_so_id_pct', 0), 1)} das amostras), {_n(f.get('pend_nome_repetido', 0))} IDs repetem "
            f"{_n(f.get('pend_nome_repetido_grupos', 0))} nome(s) ou usam raiz de CNPJ fictícia e "
            f"{_n(f.get('pend_achieved_alto', 0))} clientes passam de 300% de {PCT} "
            f"({_pct(f.get('pend_achieved_alto_pct', 0), 1)} das amostras): a frota cadastrada não explica o volume "
            "(frota de terceiros ou equipamento sem cadastro).")
    return (f"{_n(f.get('pend_sem_ponte', 0))} clientes S360 sem cadastro no Zoho "
            f"({_pct(f.get('pend_sem_ponte_pct', 0), 1)} das amostras de 12 meses), "
            f"{_n(f.get('pend_sem_segmento', 0))} clientes sem segmento ({_pct(f.get('pend_sem_segmento_pct', 0), 1)}) e "
            f"{_n(f.get('pend_duplicados', 0))} segmento(s) com grafias quase duplicadas. Lista completa em "
            f"`saida/{pendencias_cadastro.ARQUIVO}`; corrigir no Zoho/S360 tira esses clientes de "
            f"\"{glossario.SEM_SEGMENTO}\"." + t122)


def html(saidas: dict[str, pd.DataFrame], resultados: list[dict] | None = None, extras: dict | None = None) -> str:
    """Mesmo conteúdo em HTML, com cartões e gráfico (para `displayHTML` no Fabric)."""
    res = checagens(saidas) if resultados is None else resultados
    r = resumo(saidas, res, extras)
    r["totais"] = totais_relatorio.consumo(saidas.get("forecast_consumo"))   # T96: conferência com o executivo e a Gold
    from src.serving import resultado_relatorio   # T165: KPIs de resultado, máquinas a reativar e unidades
    r["resultado"] = resultado_relatorio.tabelas_tecnico({k: (extras or {}).get(k) for k in resultado_relatorio.TABELAS})
    return relatorio_html.render(r)
