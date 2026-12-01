"""Auditoria de explicabilidade do M4 (risco de churn, LightGBM calibrado) com SHAP e LIME.

Uso: python scripts/auditoria_xai_churn.py [--casos 60] [--amostras-lime 3000]
Requer `shap`, `lime` e `lightgbm` (só local; não vai para o Fabric). Lê <pasta_dados>/base/base_cliente_mes.parquet
e grava em <pasta_dados>/churn/auditoria_xai/ (fora do git): figuras PNG, `resumo.json` (só números agregados) e
`casos_lime.csv` (com cliente, não versionar). Registro: docs_fabric/33_auditoria_xai_churn.md.

O que confere:
 1. Fidelidade: os `fatores_churn` da produção vêm do `pred_contrib` do LightGBM; compara com o TreeExplainer do
    SHAP e confere que a calibração (Platt) não inverte a ordem (a > 0).
 2. Importância global (média |SHAP|) no corte de produção e no último corte com rótulo.
 3. Direção: correlação de Spearman entre valor do atributo e SHAP, contra o sinal esperado pelo negócio.
 4. Estabilidade: importância em 5 cortes (um a cada 3 meses).
 5. Segmento: peso do segmento e calibração por segmento no último corte com rótulo.
 6. Quanto é só recência: AUC de modelos só com recência e sem ela.
 7. LIME: explicação local de casos estratificados por risco; concordância com o SHAP e ajuste local (R²).
 8. Texto da produção: clientes cujo "fator de risco" na verdade reduz o risco.
"""
from __future__ import annotations

import argparse
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from src.models import churn as ch  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402

warnings.filterwarnings("ignore")
COLS = ch.NUMERICOS + ["segmento"]
# sinal esperado de corr(valor, SHAP): + = quanto maior o atributo, maior o risco
ESPERADO = {"meses_sem_amostra": +1, "meses_com_amostra_3m": -1, "meses_com_amostra_12m": -1, "log_amostras_3m": -1,
            "log_amostras_12m": -1, "ritmo_3m_12m": -1, "variacao_ano": -1, "sem_ano_anterior": +1,
            "irregularidade_12m": +1, "maior_intervalo_12m": +1, "idade_meses": -1}


def carregar() -> pd.DataFrame:
    b = pd.read_parquet(pasta_dados(RAIZ) / "base/base_cliente_mes.parquet",
                        columns=["entidade", "periodo", "amostras", "segmento"])
    m = b.rename(columns={"entidade": "cliente", "amostras": "valor"})
    m["valor"] = m["valor"].fillna(0.0)
    return m


def shap_tree(aj: ch.Ajuste, X: pd.DataFrame) -> tuple[np.ndarray, float]:
    import shap
    ex = shap.TreeExplainer(aj.booster)
    sv = ex.shap_values(aj._lgb(X))
    sv = sv[1] if isinstance(sv, list) else sv
    sv = sv[:, :, 1] if sv.ndim == 3 else sv
    base = ex.expected_value
    base = float(np.ravel(base)[-1])
    return np.asarray(sv), base


def importancia(sv: np.ndarray) -> pd.Series:
    return pd.Series(np.abs(sv).mean(axis=0), index=COLS).sort_values(ascending=False)


def direcao(X: pd.DataFrame, sv: np.ndarray) -> pd.DataFrame:
    linhas = []
    for j, c in enumerate(ch.NUMERICOS):
        x = X[c].astype(float)
        rho = x.rank().corr(pd.Series(sv[:, j], index=X.index).rank()) if x.nunique() > 1 else np.nan
        linhas.append({"atributo": c, "spearman_valor_shap": rho, "esperado": ESPERADO[c],
                       "ok": bool(np.sign(rho) == ESPERADO[c]) if rho == rho else None,
                       "media_abs_shap": float(np.abs(sv[:, j]).mean())})
    return pd.DataFrame(linhas)


def auc_sub(W, seg, corte, cols: list[str], p) -> float:
    """AUC no corte de um LightGBM só com `cols` (mesmo treino/calibração da produção)."""
    from lightgbm import LGBMClassifier
    cache = {c: ch.base_corte(W, seg, c, p) for c in ch.cortes_de_treino(W, corte, p)}
    fit = pd.concat(list(cache.values())[:-1])
    te = ch.base_corte(W, seg, corte, p)
    num = [c for c in cols if c != "segmento"]

    def prep(d):
        o = d[num].astype(float).copy()
        if "segmento" in cols:
            o["segmento"] = pd.Categorical(ch.normalizar_segmento(d["segmento"]))
        return o
    m = LGBMClassifier(**p.lgbm).fit(prep(fit), fit["churn"])
    return ch.auc(te["churn"], m.predict_proba(prep(te))[:, 1])


def lime_casos(aj: ch.Ajuste, Xtr: pd.DataFrame, Xc: pd.DataFrame, sv: np.ndarray, n: int, amostras: int,
               semente: int = 0) -> pd.DataFrame:
    from lime.lime_tabular import LimeTabularExplainer
    cats = aj.segmentos + ["outros"]

    def enc(X):
        a = X[ch.NUMERICOS].to_numpy(dtype=float)
        s = pd.Categorical(aj._seg(X), categories=cats).codes.astype(float)
        return np.column_stack([a, s])

    def dec(A):
        d = pd.DataFrame(A[:, :-1], columns=ch.NUMERICOS)
        d["segmento"] = [cats[int(round(v))] for v in np.clip(A[:, -1], 0, len(cats) - 1)]
        return d

    def prever(A):
        p1 = aj.prob(dec(A))
        return np.column_stack([1 - p1, p1])

    ex = LimeTabularExplainer(enc(Xtr), feature_names=COLS, class_names=["fica", "churn"],
                              categorical_features=[len(COLS) - 1], categorical_names={len(COLS) - 1: cats},
                              discretize_continuous=True, mode="classification", random_state=semente)
    prob = aj.prob(Xc)
    rng = np.random.default_rng(semente)
    faixas = {"baixo (<0,2)": prob < 0.2, "meio (0,35–0,65)": (prob >= 0.35) & (prob <= 0.65),
              "alto (>0,8)": prob > 0.8}
    linhas = []
    Ac = enc(Xc)
    for faixa, msk in faixas.items():
        idx = np.flatnonzero(msk)
        for i in rng.choice(idx, size=min(n // 3, len(idx)), replace=False):
            e = ex.explain_instance(Ac[i], prever, num_features=len(COLS), num_samples=amostras, labels=(1,))
            pesos = dict(e.as_map()[1])
            lime_rank = sorted(pesos, key=lambda k: -abs(pesos[k]))
            shap_rank = list(np.argsort(-np.abs(sv[i])))
            shap_pos = [j for j in np.argsort(-sv[i]) if sv[i, j] > 0][:3]
            lime_pos = [k for k in sorted(pesos, key=lambda k: -pesos[k]) if pesos[k] > 0][:3]
            top3 = len(set(lime_rank[:3]) & set(shap_rank[:3]))
            sinais = [np.sign(pesos.get(j, 0)) == np.sign(sv[i, j]) for j in shap_rank[:3]]
            linhas.append({"cliente": Xc.index[i], "faixa": faixa, "prob": float(prob[i]),
                           "lime_r2": float(e.score), "lime_pred_local": float(np.ravel(e.local_pred)[0]),
                           "top1_igual": lime_rank[0] == shap_rank[0], "top3_comum": top3,
                           "sinal_top3_igual": float(np.mean(sinais)),
                           "fatores_risco_comum": len(set(shap_pos) & set(lime_pos)),
                           "shap_top3": "; ".join(COLS[j] for j in shap_rank[:3]),
                           "lime_top3": "; ".join(e.as_list(1)[k][0] for k in range(3))})
    return pd.DataFrame(linhas)


def figuras(sv, X, aj, imp_cortes: pd.DataFrame, cal_seg: pd.DataFrame, saida: Path) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import shap
    feitas = []
    Xn = aj._lgb(X).assign(segmento=lambda d: d["segmento"].cat.codes)
    plt.figure()
    shap.summary_plot(sv, Xn, show=False, max_display=12)
    plt.title("M4 churn · SHAP por cliente (log-odds antes da calibração)")
    plt.tight_layout(); plt.savefig(saida / "shap_beeswarm.png", dpi=130); plt.close("all"); feitas.append("shap_beeswarm.png")
    top = importancia(sv).index[:4]
    fig, axs = plt.subplots(2, 2, figsize=(10, 7))
    for ax, c in zip(axs.ravel(), top):
        j = COLS.index(c)
        xv = Xn[c].to_numpy(dtype=float)
        ax.scatter(xv, sv[:, j], s=6, alpha=.4)
        ax.axhline(0, color="k", lw=.6); ax.set_xlabel(c); ax.set_ylabel("SHAP")
    fig.suptitle("Dependência dos 4 atributos mais importantes"); fig.tight_layout()
    fig.savefig(saida / "shap_dependencia.png", dpi=130); plt.close(fig); feitas.append("shap_dependencia.png")
    fig, ax = plt.subplots(figsize=(9, 5))
    (imp_cortes.div(imp_cortes.sum(axis=0), axis=1)).T.plot(ax=ax, marker="o")
    ax.set_ylabel("participação na média |SHAP|"); ax.set_title("Estabilidade da importância por corte")
    ax.legend(fontsize=7, ncol=2); fig.tight_layout(); fig.savefig(saida / "shap_estabilidade.png", dpi=130)
    plt.close(fig); feitas.append("shap_estabilidade.png")
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(cal_seg["prob_media"], cal_seg["taxa_observada"], s=cal_seg["n"] / 3)
    for _, r in cal_seg.iterrows():
        ax.annotate(r["segmento"], (r["prob_media"], r["taxa_observada"]), fontsize=7)
    ax.plot([0, 1], [0, 1], "k--", lw=.6); ax.set_xlabel("probabilidade média"); ax.set_ylabel("taxa observada")
    ax.set_title("Calibração por segmento (último corte com rótulo)"); fig.tight_layout()
    fig.savefig(saida / "calibracao_segmento.png", dpi=130); plt.close(fig); feitas.append("calibracao_segmento.png")
    return feitas


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", type=int, default=60)
    ap.add_argument("--amostras-lime", type=int, default=3000)
    a = ap.parse_args()
    p = ch.ParametrosChurn()
    mensal = carregar()
    ultimo = pd.Timestamp(mensal.loc[mensal["valor"] > 0, "periodo"].max())
    corte_prod = ultimo + pd.DateOffset(months=1)              # o que o dev.gerar faria com esta base
    corte_rot = ultimo - pd.DateOffset(months=p.horizonte - 1)   # último corte com rótulo fechado
    W, seg = ch.matriz(mensal)
    saida = pasta_dados(RAIZ) / "churn/auditoria_xai"
    saida.mkdir(parents=True, exist_ok=True)
    R: dict = {"corte_producao": str(corte_prod.date()), "corte_rotulado": str(corte_rot.date())}

    # 1. fidelidade
    aj = ch.treinar(W, seg, corte_prod, p, "lightgbm")
    X = ch.atributos(W, seg, corte_prod, p)
    sv, base = shap_tree(aj, X)
    pc = aj.contribuicoes(X).to_numpy()
    R["fidelidade"] = {"n_clientes": len(X), "max_dif_pred_contrib_vs_shap": float(np.abs(pc - sv).max()),
                       "soma_shap_igual_logit": float(np.abs(sv.sum(1) + base - ch._logit(aj.bruto(X))).max()),
                       "platt_a": aj.platt[0], "platt_b": aj.platt[1], "platt_preserva_ordem": aj.platt[0] > 0}
    # 2-3. importância e direção
    imp = importancia(sv)
    R["importancia_producao"] = (imp / imp.sum()).round(4).to_dict()
    dirc = direcao(X, sv)
    R["direcao"] = dirc.round(3).to_dict("records")

    # 4. estabilidade
    cortes = [corte_prod - pd.DateOffset(months=3 * k) for k in range(4, -1, -1)]
    imps = {}
    for c in cortes:
        a_c = ch.treinar(W, seg, c, p, "lightgbm")
        s_c, _ = shap_tree(a_c, ch.atributos(W, seg, c, p))
        imps[f"{c:%Y-%m}"] = importancia(s_c)
    imp_cortes = pd.DataFrame(imps)
    rk = imp_cortes.rank(ascending=False)
    R["estabilidade"] = {"cortes": list(imps), "spearman_min_entre_cortes": float(rk.corr(method="spearman").min().min()),
                         "top3_por_corte": {k: list(v.sort_values(ascending=False).index[:3]) for k, v in imps.items()}}

    # 5. segmento e calibração por segmento (corte com rótulo)
    aj_r = ch.treinar(W, seg, corte_rot, p, "lightgbm")
    te = ch.base_corte(W, seg, corte_rot, p)
    pr = aj_r.prob(te)
    sv_r, _ = shap_tree(aj_r, te)
    R["importancia_rotulado"] = (importancia(sv_r) / importancia(sv_r).sum()).round(4).to_dict()
    d = pd.DataFrame({"segmento": aj_r._seg(te).values, "y": te["churn"].values, "p": pr,
                      "shap_seg": sv_r[:, -1]})
    cal_seg = d.groupby("segmento").agg(n=("y", "size"), taxa_observada=("y", "mean"), prob_media=("p", "mean"),
                                        shap_segmento_medio=("shap_seg", "mean")).reset_index()
    cal_seg["auc"] = [ch.auc(g["y"], g["p"]) for _, g in d.groupby("segmento")]
    cal_seg["desvio_pp"] = 100 * (cal_seg["prob_media"] - cal_seg["taxa_observada"])
    R["segmento"] = {"peso_no_total_abs_shap": float(R["importancia_producao"]["segmento"]),
                     "por_segmento": cal_seg.round(3).to_dict("records"),
                     "max_desvio_calibracao_pp_n_ge_50": float(cal_seg.loc[cal_seg["n"] >= 50, "desvio_pp"].abs().max())}
    R["auc_rotulado"] = {"completo": ch.auc(te["churn"], pr),
                         "so_recencia": auc_sub(W, seg, corte_rot, ["meses_sem_amostra"], p),
                         "recencia_e_frequencia": auc_sub(W, seg, corte_rot, ["meses_sem_amostra", "meses_com_amostra_12m"], p),
                         "sem_recencia": auc_sub(W, seg, corte_rot, [c for c in COLS if c != "meses_sem_amostra"], p),
                         "sem_segmento": auc_sub(W, seg, corte_rot, ch.NUMERICOS, p)}

    # 7. LIME
    Xtr = pd.concat([ch.base_corte(W, seg, c, p) for c in ch.cortes_de_treino(W, corte_prod, p)[:-1]])
    lc = lime_casos(aj, Xtr, X, sv, a.casos, a.amostras_lime)
    lc.to_csv(saida / "casos_lime.csv", index=False)
    R["lime"] = {"casos": len(lc), "por_faixa": lc.groupby("faixa").agg(
        n=("prob", "size"), r2_mediano=("lime_r2", "median"), top1_igual=("top1_igual", "mean"),
        top3_comum_medio=("top3_comum", "mean"), sinal_top3_igual=("sinal_top3_igual", "mean"),
        fatores_risco_comum=("fatores_risco_comum", "mean")).round(3).reset_index().to_dict("records"),
        "r2_mediano": float(lc["lime_r2"].median()), "top1_igual": float(lc["top1_igual"].mean()),
        "top3_comum_medio": float(lc["top3_comum"].mean())}

    # 8. texto dos fatores
    prob = aj.prob(X)
    npos = (pc > 0).sum(axis=1)
    top1 = np.array(COLS)[np.argmax(pc, axis=1)]
    txt = ch.fatores(aj, X)
    R["fatores_texto"] = {
        "clientes_sem_nenhum_fator_que_eleva": int((npos == 0).sum()),
        "clientes_com_menos_de_3_fatores": int((npos < 3).sum()),
        "fator1_meses_sem_amostra": float((top1 == "meses_sem_amostra").mean()),
        "fator1_por_atributo": pd.Series(top1).value_counts(normalize=True).round(3).to_dict(),
        "baixo_risco_lt_0_2": int((prob < 0.2).sum()),
        "texto_amostra_no_ultimo_mes_como_fator": int(txt.str.contains("amostra no último mês").sum()),
        "mediana_prob": float(np.median(prob)), "alto_ge_0_5": int((prob >= 0.5).sum())}

    R["figuras"] = figuras(sv, X, aj, imp_cortes, cal_seg, saida)
    (saida / "resumo.json").write_text(json.dumps(R, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
    print(json.dumps(R, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
