"""Acompanhamento do forecast (T42/T44): defasagem de lançamento, snapshot mensal e erro das previsões passadas.

- `sql_defasagem` + `completude` + `fracao_chegada`: quanto de um mês já tinha entrado no laboratório d dias depois
  do fim dele (o último mês fechado aparece menor do que vai ser).
- `gravar_snapshot` + `erro_snapshots`: congela a previsão de cada rodada em Files/als_oilmodel/saida/snapshots/ e,
  nas rodadas seguintes, mede o erro dela contra o realizado (docs_fabric/05: snapshot mensal e MAPE/MAE).
Pandas puro (o SQL roda nas temp views do als_50/als_52).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest.snapshot import erro_por, montar_snapshot

MODELO_PADRAO = "ingenuo_sazonal_dev"


DIAS_COMPLETUDE = (0, 7, 15, 30, 45, 60, 90)


def sql_defasagem(desde: pd.Timestamp, corte: pd.Timestamp) -> str:
    """Curva de completude do lançamento (T42): por mês de coleta, quantas amostras já tinham entrado no laboratório
    até d dias depois do fim do mês. Mostra quanto do último mês fechado ainda falta chegar."""
    soma = ", ".join(f"SUM(CASE WHEN DATEDIFF(a.data_entrada_laboratorio, LAST_DAY(a.data_coleta)) <= {d} "
                     f"THEN 1 ELSE 0 END) AS ate_{d}d" for d in DIAS_COMPLETUDE)
    return f"""
        SELECT YEAR(a.data_coleta) AS ano, MONTH(a.data_coleta) AS mes, COUNT(*) AS amostras, {soma}
        FROM v_als_src_amostra a
        WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND a.data_entrada_laboratorio IS NOT NULL
          AND a.data_coleta >= '{desde.strftime("%Y-%m-%d")}' AND a.data_coleta < '{corte.strftime("%Y-%m-%d")}'
        GROUP BY YEAR(a.data_coleta), MONTH(a.data_coleta)"""


def completude(defasagem: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Fração de cada mês que já tinha chegado d dias após o fim do mês (meses com ≥ 90 dias de maturação) e a
    estimativa para o último mês fechado, pelos dias decorridos até `corte` + a mediana dos meses maduros."""
    d = defasagem.copy()
    d["periodo"] = pd.to_datetime(dict(year=d["ano"].astype(int), month=d["mes"].astype(int), day=1))
    cols = [f"ate_{x}d" for x in DIAS_COMPLETUDE]
    maduros = d[d["periodo"] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=max(DIAS_COMPLETUDE)) < corte]
    curva = (maduros[cols].div(maduros["amostras"], axis=0).median()
             .rename(lambda c: int(c[4:-1])).rename("fracao").rename_axis("dias").reset_index())
    return curva


def fracao_chegada(curva: pd.DataFrame, dias: float) -> float:
    """Fração esperada de um mês já lançada `dias` após o fim dele (interpolação na curva de `completude`)."""
    if curva is None or curva.empty:
        return float("nan")
    return float(np.interp(dias, curva["dias"], curva["fracao"]))


NIVEIS_SNAPSHOT = ("segmento", "cliente")


def snapshot(fc: pd.DataFrame) -> pd.DataFrame:
    """Previsão congelada (segmento e cliente) no formato de `src.backtest.snapshot` (id = 'nivel:entidade')."""
    f = fc[fc["prev_p50"].notna() & fc["nivel"].isin(NIVEIS_SNAPSHOT)]
    prev = pd.DataFrame({"id": f["nivel"] + ":" + f["entidade_id"], "periodo": f["periodo"], "yhat": f["prev_p50"],
                         "yhat_lo": f["prev_p10"], "yhat_hi": f["prev_p90"], "segmento": f["segmento"]})
    v = str(fc["versao_modelo"].iat[0])
    return montar_snapshot(prev, fc["data_corte"].iat[0], v.split("+")[0], v, v.split("+")[-1])


def gravar_snapshot(fc: pd.DataFrame, raiz: Path) -> Path:
    """Grava em <raiz>/corte=AAAA-MM-DD/snapshot.parquet (regravar o mesmo corte substitui)."""
    snap = snapshot(fc)
    pasta = Path(raiz) / f"corte={pd.Timestamp(snap['corte'].iat[0]):%Y-%m-%d}"
    pasta.mkdir(parents=True, exist_ok=True)
    snap.to_parquet(pasta / "snapshot.parquet", index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
    return pasta / "snapshot.parquet"


def erro_snapshots(raiz: Path, serie: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Erro das previsões congeladas em cortes anteriores contra o realizado de hoje (só meses já fechados):
    MAPE/WAPE/MAE/viés por corte × nível × horizonte. Vazio se não houver snapshot anterior."""
    snaps = [pd.read_parquet(a) for a in sorted(Path(raiz).glob("corte=*/snapshot.parquet"))]
    snaps = [s for s in snaps if len(s) and pd.Timestamp(s["corte"].iat[0]) < corte]
    if not snaps:
        return pd.DataFrame()
    snap = pd.concat(snaps, ignore_index=True)
    snap = snap[pd.to_datetime(snap["periodo"]) < corte].assign(nivel=lambda d: d["id"].str.split(":").str[0])
    real = serie[serie["nivel"].isin(NIVEIS_SNAPSHOT)]
    real = pd.DataFrame({"id": real["nivel"] + ":" + real["entidade_id"], "periodo": real["periodo"], "y": real["y"]})
    return erro_por(snap, real, ["corte", "nivel", "horizonte"])
