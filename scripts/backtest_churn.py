"""T76: backtest do M4 (risco de churn) na base real cliente × mês, por corte mensal.

Uso: python scripts/backtest_churn.py [--cortes 12] [--modelos logistica lightgbm regra]
Lê <pasta_dados>/base/base_cliente_mes.parquet (ALS_PASTA_DADOS) e grava em <pasta_dados>/churn/ (fora do git)
as métricas por corte, a curva de calibração e um resumo agregado (só números, sem cliente).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from src.models import churn as ch  # noqa: E402
from src.pipeline.fabric import pasta_dados, salvar_json  # noqa: E402


def resumo(met: pd.DataFrame, k: int) -> pd.DataFrame:
    """Média por corte de cada métrica e, para precisão/recall/F1 no limiar, também o agregado de todos os cortes."""
    cols = ["n", "positivos", "taxa_base", "auc", "n_recentes", "positivos_recentes", "auc_recentes", "brier",
            "brier_ref", f"precisao_top{k}", f"recall_top{k}",
            "precisao_limiar", "recall_limiar", "f1_limiar", "previstos_limiar", "limiar_treino",
            "precisao_limiar_treino", "recall_limiar_treino", "f1_limiar_treino"]
    out = met.groupby("modelo")[[c for c in cols if c in met]].mean()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cortes", type=int, default=12)
    ap.add_argument("--modelos", nargs="+", default=["logistica", "lightgbm", "regra"])
    a = ap.parse_args()
    pasta = pasta_dados(RAIZ)
    b = pd.read_parquet(pasta / "base/base_cliente_mes.parquet", columns=["entidade", "periodo", "amostras", "segmento"])
    mensal = b.rename(columns={"entidade": "cliente", "amostras": "valor"})
    mensal["valor"] = mensal["valor"].fillna(0.0)
    p = ch.ParametrosChurn()
    ultimo = pd.Timestamp(mensal.loc[mensal["valor"] > 0, "periodo"].max())
    fim = ultimo - pd.DateOffset(months=p.horizonte - 1)
    cortes = pd.date_range(end=fim, periods=a.cortes, freq="MS")
    met, cal = ch.backtest(mensal, cortes, p, tuple(a.modelos))
    saida = pasta / "churn"
    saida.mkdir(parents=True, exist_ok=True)
    met.to_parquet(saida / "backtest_churn_metricas.parquet", index=False)
    cal.to_parquet(saida / "backtest_churn_calibracao.parquet", index=False)
    r = resumo(met, p.top_k)
    pd.set_option("display.width", 250, "display.max_columns", 40)
    print(f"cortes {cortes[0]:%Y-%m} a {cortes[-1]:%Y-%m} (último mês com dado {ultimo:%Y-%m})")
    print(met.drop(columns=["ultimo_corte_treino"]).round(3).to_string(index=False))
    print("\nmédia por corte:\n", r.round(3).to_string())
    for mod, d in met[met["modelo"] != "regra"].groupby("modelo"):
        tp = (d["precisao_limiar"].fillna(0) * d["previstos_limiar"]).sum()
        print(f"{mod}: agregado no limiar {p.limiar}: previstos {d['previstos_limiar'].sum():.0f}, "
              f"precisão {tp / max(d['previstos_limiar'].sum(), 1):.3f}, recall {tp / d['positivos'].sum():.3f}")
    print("\ncalibração (todos os cortes):\n", cal.round(3).to_string(index=False))
    salvar_json({"cortes": [str(c.date()) for c in cortes], "media_por_corte": r.round(4).reset_index().to_dict("records")},
                saida / "backtest_churn_resumo.json")


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
