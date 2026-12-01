"""T60: forecast mensal de faturamento (KPI 2) por componente do Forecast 27, nos níveis total, segmento e cliente.

Regra (docs_fabric/16, D3): componentes calculados dos dados no corte (`receita.componentes_forecast27`, base = média
dos 12 meses de cada classe), total = recorrente + não recorrente − churn (novos e reativados = 0, fora do escopo),
ajustado pela variação de mercado (0 sem fonte). Por cliente: recorrente e não recorrente ativo valem a própria média
de 12 meses; o churn é uma perda agregada, rateada entre os segmentos pela base de cada um e fora do nível cliente
(a soma dos clientes passa do total pelo churn).

Faixa p10–p90: razões realizado ÷ previsto do backtest rolling origin da própria regra no total (até `n_origens`
cortes anteriores, horizontes juntos), quantis 10 e 90, aplicadas ao p50 de todos os níveis. Sem backtest suficiente,
faixa de ±15%. O backtest sai também como métricas (WAPE, viés, cobertura) por horizonte no formato de
`backtest_metricas` (kpi = faturamento), gravado só em `saida/vendas/` para não sobrescrever o backtest de consumo na
Gold. EBIT fica vazio (sem fonte, D2).

T111 (D44, "medir certo + avisar"): o `realizado` do backtest é o faturamento de quem estava no escopo na origem
(recorrente + não recorrente ativo, `receita.realizado_por_corte`), o mesmo universo que a regra prevê; WAPE, viés e
faixa saem do erro no escopo. O faturamento total e a parte de novos/reativados (fora da previsão, D3) ficam à parte:
`realizado_total` e `pct_fora_escopo` nos pares e `fora_escopo_por_horizonte` (com o viés contra o total, para o
aviso nos relatórios). O contrato `backtest_metricas` não muda.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.backtest.comparacao import rotular_segmento
from src.backtest.harness import metricas
from src.backtest.snapshot import versao_dados
from src.features.receita import CLASSES_ESCOPO, classes_no_corte, componentes_forecast27, realizado_por_corte
from src.features.regras import ParametrosRecorrencia, inicio_mes
from src.models.baselines import regra_forecast27
from src.serving.contrato import CONTRATOS

MODELO = "forecast27"
FAIXA_PADRAO = (0.85, 1.15)
N_ORIGENS = 12
COMP = ["recorrente_base", "nao_recorrente", "novos", "reativados", "churn", "var_mercado"]
# pares do backtest: realizado = em escopo na origem (T111); realizado_total inclui novos/reativados (fora, D3)
COLS_BACKTEST = ["origem", "h", "periodo", "previsto", "realizado", "realizado_total", "pct_fora_escopo"]
COLS_FORA_ESCOPO = ["horizonte", "n", "realizado_escopo", "realizado_total", "pct_fora_escopo", "bias_total_pct"]


def _total(comp: pd.DataFrame) -> np.ndarray:
    return np.clip(regra_forecast27(comp)["total_ajustado"].to_numpy(dtype=float), 0, None)


def backtest(serie_fat: pd.DataFrame, corte, h: int = 3, n_origens: int = N_ORIGENS,
             p: ParametrosRecorrencia = ParametrosRecorrencia()) -> pd.DataFrame:
    """Pares previsto × realizado da regra no total: origens = os `n_origens` meses anteriores ao último mês completo
    com 12 meses de histórico antes; alvo = meses já fechados. `realizado` = faturamento de quem estava no escopo na
    origem (recorrente + não recorrente ativo, T111); `realizado_total` = todos; `pct_fora_escopo` = 1 − escopo ÷ total
    (novos e reativados, que a regra zera, D3). Colunas em `COLS_BACKTEST`."""
    m = serie_fat.assign(periodo=inicio_mes(serie_fat["periodo"]))
    ult = inicio_mes(pd.Timestamp(corte)) - pd.DateOffset(months=1)        # último mês fechado
    real = m.groupby("periodo")["valor"].sum()
    if real.empty:
        return pd.DataFrame(columns=COLS_BACKTEST)
    linhas = []
    for k in range(1, n_origens + 1):
        orig = ult - pd.DateOffset(months=k)                              # último mês visto pela origem
        if orig - pd.DateOffset(months=p.janela_meses - 1) < real.index.min():
            break
        ref = orig + pd.offsets.MonthEnd(0)
        hist = m[m["periodo"] <= orig]
        comp = componentes_forecast27(hist, ref, h, p=p)
        prev = _total(comp)
        alvo = pd.DatetimeIndex([mes for mes in comp["mes"] if mes <= ult])
        if not len(alvo):
            continue
        rz = realizado_por_corte(m, ref, alvo, p).set_index("mes")
        for j, mes in enumerate(alvo):
            esc, tot = float(rz.at[mes, "realizado_escopo"]), float(rz.at[mes, "realizado_total"])
            linhas.append({"origem": orig, "h": j + 1, "periodo": mes, "previsto": float(prev[j]), "realizado": esc,
                           "realizado_total": tot, "pct_fora_escopo": 1.0 - esc / tot if tot > 0 else 0.0})
    return pd.DataFrame(linhas, columns=COLS_BACKTEST)


def fora_escopo_por_horizonte(bt: pd.DataFrame) -> pd.DataFrame:
    """Aviso da T111 por horizonte: quanto do faturamento realizado veio de fora do escopo (novos/reativados) e o viés
    da regra contra o faturamento total. pct_fora_escopo = 1 − Σ realizado_escopo ÷ Σ realizado_total;
    bias_total_pct = Σ(previsto − realizado_total) ÷ Σ realizado_total. Colunas em `COLS_FORA_ESCOPO`."""
    if bt is None or not len(bt):
        return pd.DataFrame(columns=COLS_FORA_ESCOPO)
    out = []
    for hh, g in bt.groupby("h"):
        esc, tot, prev = float(g["realizado"].sum()), float(g["realizado_total"].sum()), float(g["previsto"].sum())
        out.append({"horizonte": int(hh), "n": int(len(g)), "realizado_escopo": esc, "realizado_total": tot,
                    "pct_fora_escopo": 1.0 - esc / tot if tot > 0 else np.nan,
                    "bias_total_pct": (prev - tot) / tot if tot > 0 else np.nan})
    return pd.DataFrame(out, columns=COLS_FORA_ESCOPO)


def faixa(bt: pd.DataFrame) -> tuple[float, float]:
    """(multiplicador p10, multiplicador p90) das razões realizado ÷ previsto (realizado em escopo, T111); nunca
    cruza o p50."""
    b = bt[(bt["previsto"] > 0)] if len(bt) else bt
    if len(b) < 4:
        return FAIXA_PADRAO
    r = b["realizado"] / b["previsto"]
    return float(min(r.quantile(0.1), 1.0)), float(max(r.quantile(0.9), 1.0))


def metricas_backtest(bt: pd.DataFrame, mult: tuple[float, float], corte, versao: str) -> pd.DataFrame:
    """Métricas por horizonte no formato do contrato `backtest_metricas` (kpi faturamento, nível total)."""
    cols = CONTRATOS["backtest_metricas"].nomes()
    if not len(bt):
        return pd.DataFrame(columns=cols)
    out = []
    for hh, g in bt.groupby("h"):
        mt = metricas(g["realizado"], g["previsto"], g["previsto"] * mult[0], g["previsto"] * mult[1])
        out.append({"kpi": "faturamento", "modelo": MODELO, "nivel": "total", "segmento": "todos", "horizonte": int(hh),
                    "data_corte": pd.Timestamp(corte), "versao_modelo": versao, **mt})
    return pd.DataFrame(out)[cols]


def prever(serie_fat: pd.DataFrame, corte, h: int = 12, segmento: pd.Series | None = None,
           mult: tuple[float, float] = FAIXA_PADRAO, p: ParametrosRecorrencia = ParametrosRecorrencia()) -> pd.DataFrame:
    """`forecast_vendas` no contrato. serie_fat: [cliente, periodo, valor] (R$ por entidade da ponte e mês, < corte);
    segmento: entidade → segmento (sem → sem_segmento); corte: 1º dia do mês da rodada."""
    corte = pd.Timestamp(corte)
    ref = corte - pd.Timedelta(days=1)
    m = serie_fat.assign(periodo=inicio_mes(serie_fat["periodo"]))
    m = m[m["periodo"] < corte]
    comp = componentes_forecast27(m, ref, h, p=p)
    meses = list(comp["mes"])
    churn_tot = comp["churn"].to_numpy(dtype=float)
    var = comp["var_mercado"].to_numpy(dtype=float)

    cl = classes_no_corte(m, ref, p)
    cl = cl[cl["classe"].isin(CLASSES_ESCOPO)].set_index("cliente")["classe"]
    mes_corte = inicio_mes(ref)
    ini = mes_corte - pd.DateOffset(months=p.janela_meses - 1)
    janela = m[(m["periodo"] >= ini) & (m["periodo"] <= mes_corte)]
    base = (janela.groupby("cliente")["valor"].sum() / p.janela_meses).reindex(cl.index).fillna(0.0)
    cli = pd.DataFrame({"cliente": cl.index.astype(str), "classe": cl.to_numpy(), "base": base.to_numpy()})
    seg = (segmento if segmento is not None else pd.Series(dtype=object))
    cli["segmento"] = rotular_segmento(cli["cliente"].map(seg.rename(index=str)))

    def linhas(nivel: str, ent: str, rec: float, nrec: float, churn: np.ndarray) -> list[dict]:
        out = []
        for k, mes in enumerate(meses):
            tot = max((rec + nrec - churn[k]) * (1 + var[k]), 0.0)
            out.append({"nivel": nivel, "entidade_id": ent, "periodo": mes, "h": k + 1, "recorrente_base": rec,
                        "nao_recorrente": nrec, "novos": 0.0, "reativados": 0.0, "churn": float(churn[k]),
                        "var_mercado": float(var[k]), "faturamento_p50": tot})
        return out

    rec_t = comp["recorrente_base"].to_numpy(dtype=float)
    nrec_t = comp["nao_recorrente"].to_numpy(dtype=float)
    reg = []
    for k, mes in enumerate(meses):     # total: exatamente a regra do Forecast 27
        reg.append({"nivel": "total", "entidade_id": "total", "periodo": mes, "h": k + 1,
                    "recorrente_base": float(rec_t[k]), "nao_recorrente": float(nrec_t[k]), "novos": 0.0,
                    "reativados": 0.0, "churn": float(min(churn_tot[k], rec_t[k] + nrec_t[k])),
                    "var_mercado": float(var[k]),
                    "faturamento_p50": float(max((rec_t[k] + nrec_t[k] - churn_tot[k]) * (1 + var[k]), 0.0))})
    tot_base = float(cli["base"].sum())
    for s, g in cli.groupby("segmento"):
        rec = float(g.loc[g["classe"] == "recorrente", "base"].sum())
        nrec = float(g.loc[g["classe"] == "nao_recorrente_ativo", "base"].sum())
        share = (rec + nrec) / tot_base if tot_base > 0 else 0.0
        reg += linhas("segmento", str(s), rec, nrec, np.minimum(churn_tot * share, rec + nrec))
    for r in cli.itertuples(index=False):
        rec = float(r.base) if r.classe == "recorrente" else 0.0
        nrec = float(r.base) if r.classe == "nao_recorrente_ativo" else 0.0
        reg += linhas("cliente", r.cliente, rec, nrec, np.zeros(len(meses)))

    out = pd.DataFrame(reg)
    out["faturamento_p10"] = out["faturamento_p50"] * mult[0]
    out["faturamento_p90"] = out["faturamento_p50"] * mult[1]
    out[["ebit_p10", "ebit_p50", "ebit_p90"]] = np.nan
    vd = versao_dados(m.rename(columns={"cliente": "entidade_id", "valor": "y"})[["entidade_id", "periodo", "y"]]
                      .assign(nivel="cliente"))
    out = out.assign(data_corte=corte, versao_modelo=f"{MODELO}+{vd}")
    out["periodo"] = pd.to_datetime(out["periodo"])
    out["h"] = out["h"].astype("int64")
    return out[CONTRATOS["forecast_vendas"].nomes()].reset_index(drop=True)


def gerar(serie_fat: pd.DataFrame, corte, h: int = 12, segmento: pd.Series | None = None,
          h_backtest: int = 3) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(forecast_vendas, pares do backtest, métricas do backtest)."""
    bt = backtest(serie_fat, corte, h_backtest)
    mult = faixa(bt)
    fv = prever(serie_fat, corte, h, segmento, mult)
    versao = fv["versao_modelo"].iat[0] if len(fv) else MODELO
    return fv, bt, metricas_backtest(bt, mult, corte, versao)
