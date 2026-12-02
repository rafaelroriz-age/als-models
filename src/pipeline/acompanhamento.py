"""Acompanhamento do forecast (T42/T44): defasagem de lançamento, snapshot mensal e erro das previsões passadas.

- `sql_defasagem` + `completude` + `fracao_chegada`: quanto de um mês já tinha entrado no laboratório d dias depois
  do fim dele (o último mês fechado aparece menor do que vai ser).
- `gravar_snapshot` + `erro_snapshots`: congela a previsão de cada rodada em Files/als_oilmodel/saida/snapshots/ e,
  nas rodadas seguintes, mede o erro dela contra o realizado (docs_fabric/05: snapshot mensal e MAPE/MAE).
Pandas puro (o SQL roda nas temp views do als_50/als_52).
"""
from __future__ import annotations

import re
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


FRACAO_MIN = 0.5    # abaixo disso o mês está cru demais para completar (fator > 2×): fica como está
FRACAO_COMPLETA = 0.995


def fatores_completude(meses, curva: pd.DataFrame | None, leitura: pd.Timestamp | None = None,
                       fracao_min: float = FRACAO_MIN) -> pd.Series:
    """Fator multiplicativo por mês (1 / fração já lançada na data da `leitura`, relativa ao fim da curva), pela
    curva de `completude` (T63).
    Mês com fração ≥ `FRACAO_COMPLETA` ou < `fracao_min`, ou sem curva, fica com fator 1."""
    meses = pd.DatetimeIndex(pd.to_datetime(pd.Series(meses).drop_duplicates()))
    if curva is None or curva.empty:
        return pd.Series(1.0, index=meses)
    fr, dias = _fracao_relativa(meses, curva, leitura)
    ok = (fr >= fracao_min) & (fr < FRACAO_COMPLETA) & (dias >= 0)
    return pd.Series(np.where(ok, 1 / np.where(fr > 0, fr, 1), 1.0), index=meses)


def _fracao_relativa(meses: pd.DatetimeIndex, curva: pd.DataFrame,
                     leitura: pd.Timestamp | None) -> tuple[np.ndarray, np.ndarray]:
    """(fração já lançada na `leitura`, relativa ao fim da curva; dias desde o fim do mês) por mês."""
    leitura = pd.Timestamp.now().normalize() if leitura is None else pd.Timestamp(leitura).normalize()
    dias = np.asarray((leitura - (meses + pd.offsets.MonthEnd(0))).days)
    # relativo ao fim da curva (90 dias): o que ainda não chegou até lá não é contado em mês nenhum
    fr = np.array([fracao_chegada(curva, max(int(d), 0)) for d in dias]) / float(curva["fracao"].iloc[-1])
    return fr, dias


def completar(serie: pd.DataFrame, corte: pd.Timestamp, curva: pd.DataFrame | None,
              leitura: pd.Timestamp | None = None, fracao_min: float = FRACAO_MIN,
              teto: bool = True) -> pd.DataFrame:
    """Série com os meses fechados ainda chegando completados (T63): y ÷ fração esperada já lançada na `leitura`
    (padrão: hoje, que é quando o notebook lê a base). Usado só como entrada dos modelos e dos alertas; o realizado
    publicado continua o observado. Sem curva, devolve a série igual.
    `teto` (T126): o fator passa pelo teto de sanidade do fechamento (`teto_fechamento`, D45), como no texto: total e
    segmento pelo teto de cada um (segmento ≤ total), cliente e equipamento pelo fator do total; detalhe em
    `fatores_modelo`. `teto=False` é o T63 puro (y ÷ fração sem limite)."""
    if curva is None or curva.empty:
        return serie
    s = serie.copy()
    if teto:
        f = fatores_modelo(s, corte, curva, leitura, fracao_min)[0]
    else:
        fat = fatores_completude(s.loc[s["periodo"] < corte, "periodo"], curva, leitura, fracao_min)
        f = s["periodo"].map(fat).fillna(1.0).where(s["periodo"] < corte, 1.0).to_numpy()
    s["y"] = s["y"].astype(float) * f
    return s


# ---------------------------------------------------------------- teto de sanidade do fechamento (T121)
# Na rodada de 01/12/2026 a curva dizia ~56% de novembro lançado e a conta direta deu ~101 mil, +39% sobre nov/25 com
# ago–out/26 6% abaixo do ano anterior. Duas leituras sucessivas de setembro e outubro mostraram que a curva superestima
# o que ainda chega (~metade do previsto), por isso a estimativa passa por um teto antes de virar número no texto.
MARGEM_TETO = 0.20       # folga sobre a referência (mesmo mês do ano anterior × tendência a/a dos meses maduros)
MESES_TENDENCIA = 3      # meses maduros mais recentes que medem a tendência contra o ano anterior
MESES_MEDIA_TETO = 6     # sem o ano anterior: média dos últimos meses maduros
FRACAO_CONFERIR = 0.85   # data a partir da qual a curva espera ≥ 85% lançado: "aguardar a leitura de ~dd/mm"


def referencia_fechamento(realizado: pd.Series, mes, maduros) -> float:
    """Fechamento plausível do `mes` (T121): o mesmo mês do ano anterior × a variação a/a dos `MESES_TENDENCIA`
    últimos meses `maduros` (soma deles ÷ soma dos mesmos meses do ano anterior); sem a tendência, só o ano anterior;
    sem o ano anterior, a média dos `MESES_MEDIA_TETO` últimos maduros. `realizado`: total por mês (índice = 1º dia).
    NaN sem mês maduro."""
    r = pd.Series(realizado, dtype=float)
    r.index = pd.to_datetime(r.index)
    mes = pd.Timestamp(mes)
    mad = r[r.index.isin(pd.to_datetime(pd.Index(list(maduros)))) & (r.index < mes)].dropna().sort_index()
    if mad.empty:
        return float("nan")
    ly = r.get(mes - pd.DateOffset(months=12), np.nan)
    if not pd.isna(ly) and ly > 0:
        ult = mad.tail(MESES_TENDENCIA)
        ant = r.reindex(pd.DatetimeIndex([m - pd.DateOffset(months=12) for m in ult.index]))
        if len(ult) == MESES_TENDENCIA and ant.notna().all() and ant.sum() > 0:
            return float(ly * ult.sum() / ant.sum())
        return float(ly)
    return float(mad.tail(MESES_MEDIA_TETO).mean())


def teto_fechamento(realizado: pd.Series, mes, maduros, margem: float = MARGEM_TETO) -> float:
    """Teto de sanidade do fechamento estimado (T121): `referencia_fechamento` × (1 + `margem`). NaN sem referência."""
    return referencia_fechamento(realizado, mes, maduros) * (1 + margem)


def dia_conferir(curva: pd.DataFrame | None, mes, alvo: float = FRACAO_CONFERIR) -> pd.Timestamp | None:
    """Primeiro dia em que a curva de `completude` espera ≥ `alvo` do `mes` lançado (relativo ao fim da curva)."""
    if curva is None or curva.empty or float(curva["fracao"].iloc[-1]) <= 0:
        return None
    rel = np.maximum.accumulate(curva["fracao"].to_numpy(dtype=float) / float(curva["fracao"].iloc[-1]))
    if rel[-1] < alvo:
        return None
    dias = 0.0 if rel[0] >= alvo else float(np.interp(alvo, rel, curva["dias"].to_numpy(dtype=float)))
    return pd.Timestamp(mes) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=int(np.ceil(dias - 1e-9)))


FRACAO_ALERTA = 0.90   # mês maduro (T106, D43): ≥ 90% lançado; no dia 1 cai em corte − 2 (out/26 em 01/12: 94,4%).
# Mesma régua do "Como acertamos" (relatorio.FRACAO_ACERTO)
MESES_ALERTA_MAX = 12  # trava: nunca recua mais que isso


def mes_alerta(corte: pd.Timestamp, curva: pd.DataFrame | None, leitura: pd.Timestamp | None = None,
               fracao_min: float = FRACAO_ALERTA) -> pd.Timestamp:
    """Mês avaliado pelos alertas do mensal (T106): o último mês fechado antes de `corte` com fração já lançada
    (relativa ao fim da curva de `completude`, como em `fatores_completude`) ≥ `fracao_min` na `leitura`
    (padrão: o próprio corte). Sem curva, o último mês fechado. Na rodada de 01/12, novembro estava ~57% lançado
    e virou 28 quedas falsas; com a curva de 24/11 e leitura em 01/12, outubro está a 94,4% e o alerta é de
    setembro (outubro passa de 95% a partir de 05/12)."""
    mes = pd.Timestamp(corte).normalize().replace(day=1) - pd.DateOffset(months=1)
    if curva is None or curva.empty:
        return mes
    leitura = pd.Timestamp(corte if leitura is None else leitura).normalize()
    fim = float(curva["fracao"].iloc[-1])
    if fim <= 0:
        return mes
    for _ in range(MESES_ALERTA_MAX):
        dias = (leitura - (mes + pd.offsets.MonthEnd(0))).days
        if dias >= 0 and fracao_chegada(curva, dias) / fim >= fracao_min:
            return mes
        mes = mes - pd.DateOffset(months=1)
    return mes


# ---------------------------------------------------------------- teto na entrada dos modelos (T126)
# Em 01/12/2026 o teto do T121 só valia para o texto: nov/26 entrava nos modelos com ~102 mil (teto 81,6 mil) e a média
# de 12 meses do total saía 78,3 mil, +3,9% sobre os 12 meses fechados. O mesmo teto agora limita o fator de `completar`.
COLUNAS_LOG = ["mes", "dias", "fracao", "fator_curva", "total_observado", "total_curva", "teto", "fator",
               "total_modelo", "cortou", "segmentos_cortados"]


def _por_nivel(serie: pd.DataFrame, niveis: tuple[str, ...], por: list[str]) -> pd.Series | None:
    """Soma de y por `por` no primeiro dos `niveis` presente na série (sem coluna `nivel`: a série toda)."""
    if "nivel" not in serie:
        return serie.groupby(por)["y"].sum().astype(float)
    for nv in niveis:
        t = serie[serie["nivel"] == nv]
        if len(t):
            return t.groupby(por)["y"].sum().astype(float)
    return None


def _limitar(obs: float, fator: float, teto: float) -> float:
    """Maior fator ≤ `fator` com obs × fator ≤ `teto`; nunca abaixo de 1 (o observado fica como está)."""
    if np.isnan(teto) or obs <= 0 or obs * fator <= teto:
        return fator
    return max(teto / obs, 1.0)


def fatores_modelo(serie: pd.DataFrame, corte: pd.Timestamp, curva: pd.DataFrame | None,
                   leitura: pd.Timestamp | None = None, fracao_min: float = FRACAO_MIN,
                   margem: float = MARGEM_TETO) -> tuple[np.ndarray, pd.DataFrame]:
    """(fator por linha da `serie`, log por mês) da completude com teto (T126).
    Por mês fechado antes do `corte`: fator da curva (`fatores_completude`); total (nível total, ou a soma dos
    clientes, ou dos segmentos) limitado por `teto_fechamento` com os meses ≥ `FRACAO_ALERTA` lançados como maduros;
    cada segmento limitado pelo próprio teto e pelo fator do total; cliente e equipamento com o fator do total (um
    teto por cliente seria ruído; o do segmento cortaria clientes de séries que não somam o segmento). O teto nunca
    põe o fator abaixo de 1. Linhas do corte em diante: 1.
    Log (`COLUNAS_LOG`): meses com fração < `FRACAO_COMPLETA` na leitura."""
    s = serie
    if curva is None or curva.empty:
        return np.ones(len(s)), pd.DataFrame(columns=COLUNAS_LOG)
    corte = pd.Timestamp(corte)
    meses = pd.DatetimeIndex(sorted(pd.to_datetime(s.loc[s["periodo"] < corte, "periodo"].unique())))
    if meses.empty:
        return np.ones(len(s)), pd.DataFrame(columns=COLUNAS_LOG)
    fr, dias = _fracao_relativa(meses, curva, leitura)
    fat = fatores_completude(meses, curva, leitura, fracao_min)
    maduros = meses[(fr >= FRACAO_ALERTA) & (dias >= 0)]
    tot = _por_nivel(s, ("total", "cliente", "segmento"), ["periodo"])
    tot = pd.Series(dtype=float) if tot is None else tot
    seg = _por_nivel(s, ("segmento", "cliente"), ["segmento", "periodo"]) if "segmento" in s else None
    segs = {} if seg is None else {g: x.droplevel(0) for g, x in seg.groupby(level=0)}

    f_tot, f_seg, log = {}, {}, []
    for i, m in enumerate(meses):
        fc = float(fat[m])
        obs = float(tot.get(m, 0.0))
        teto = teto_fechamento(tot, m, maduros, margem) if fc > 1 else float("nan")
        ft = _limitar(obs, fc, teto)
        f_tot[m] = ft
        cortados = []
        if fc > 1:
            for g, x in segs.items():
                fs = min(ft, _limitar(float(x.get(m, 0.0)), fc, teto_fechamento(x, m, maduros, margem)))
                f_seg[(g, m)] = fs
                if fs < ft - 1e-12:
                    cortados.append(str(g))
        if fr[i] < FRACAO_COMPLETA:
            log.append({"mes": m, "dias": int(dias[i]), "fracao": float(fr[i]), "fator_curva": fc,
                        "total_observado": obs, "total_curva": obs * fc, "teto": teto, "fator": ft,
                        "total_modelo": obs * ft, "cortou": bool(ft < fc - 1e-12),
                        "segmentos_cortados": ", ".join(sorted(cortados))})

    per = pd.to_datetime(s["periodo"])
    f = per.map(pd.Series(f_tot)).fillna(1.0).to_numpy(dtype=float)
    if f_seg and {"nivel", "segmento"} <= set(s.columns):
        chave = pd.MultiIndex.from_arrays([s["segmento"], per])
        fs = pd.Series(f_seg).reindex(chave).to_numpy(dtype=float)
        usa = (s["nivel"] == "segmento").to_numpy() & ~np.isnan(fs)   # cliente e equipamento: fator do total
        f = np.where(usa, fs, f)
    f = np.where((per < corte).to_numpy(), f, 1.0)
    return f, pd.DataFrame(log, columns=COLUNAS_LOG)


def log_completude(serie: pd.DataFrame, corte: pd.Timestamp, curva: pd.DataFrame | None,
                   leitura: pd.Timestamp | None = None, fracao_min: float = FRACAO_MIN) -> pd.DataFrame:
    """Log por mês da completude que entra nos modelos (T126): fração lançada, fator da curva, teto, fator aplicado
    ao total e se o teto cortou (`COLUNAS_LOG`). Mesma conta de `completar`."""
    return fatores_modelo(serie, corte, curva, leitura, fracao_min)[1]


def texto_log_completude(log: pd.DataFrame) -> list[str]:
    """Uma linha por mês do `log_completude`, para o print do notebook."""
    linhas = []
    for r in log.itertuples(index=False):
        teto = "sem teto" if pd.isna(r.teto) else f"teto {r.teto:,.0f}"
        corte = "teto cortou" if r.cortou else "teto não cortou"
        seg = f"; segmentos cortados: {r.segmentos_cortados}" if r.segmentos_cortados else ""
        linhas.append(f"{pd.Timestamp(r.mes):%Y-%m}: fração lançada {r.fracao:.1%} ({r.dias} dias) | fator curva "
                      f"{r.fator_curva:.3f} -> aplicado {r.fator:.3f} | total {r.total_observado:,.0f} -> "
                      f"{r.total_modelo:,.0f} (curva {r.total_curva:,.0f}; {teto}) | {corte}{seg}")
    return linhas


def alertas_observados(al: pd.DataFrame, serie: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Alertas detectados na série completada (T63): `valor_atual` volta ao observado em `serie` (no `periodo` de
    cada alerta, que desde a T106 pode ser anterior ao último mês fechado) e o `detalhe` registra o valor completado
    usado na comparação (a `variacao_pct` continua a da série completada)."""
    if al.empty:
        return al
    cli = serie[serie["nivel"] == "cliente"]
    obs = cli.set_index(["entidade_id", pd.to_datetime(cli["periodo"])])["y"]
    al = al.copy()
    completado = al["valor_atual"].to_numpy()
    chave = pd.MultiIndex.from_arrays([al["entidade_id"], pd.to_datetime(al["periodo"])])
    al["valor_atual"] = obs.reindex(chave).fillna(0).astype(float).to_numpy()
    comp_pct = al["variacao_pct"].to_numpy(dtype=float)   # queda na série completada (a que decide o alerta)
    base = al["valor_base"].to_numpy(dtype=float)
    obs_pct = np.where(base > 0, 1 - al["valor_atual"].to_numpy() / np.where(base > 0, base, 1), comp_pct)
    # T133: a queda mostrada é a do observado (bate com valor_atual ÷ valor_base); a completada vai no detalhe
    al["variacao_pct"] = obs_pct
    al["detalhe"] = [f"{d}; mês completado pela defasagem: {c:.0f}; queda na série completada: "
                     f"{p * 100:.1f}%".replace(".", ",") if abs(c - v) > 1e-9 else d
                     for d, c, v, p in zip(al["detalhe"], completado, al["valor_atual"], comp_pct, strict=True)]
    return al


NIVEIS_SNAPSHOT = ("segmento", "cliente")


def snapshot(fc: pd.DataFrame) -> pd.DataFrame:
    """Previsão congelada (segmento e cliente) no formato de `src.backtest.snapshot` (id = 'nivel:entidade')."""
    f = fc[fc["prev_p50"].notna() & fc["nivel"].isin(NIVEIS_SNAPSHOT)]
    prev = pd.DataFrame({"id": f["nivel"] + ":" + f["entidade_id"], "periodo": f["periodo"], "yhat": f["prev_p50"],
                         "yhat_lo": f["prev_p10"], "yhat_hi": f["prev_p90"], "segmento": f["segmento"]})
    v = str(fc["versao_modelo"].iat[0])
    return montar_snapshot(prev, fc["data_corte"].iat[0], v.split("+")[0], v, v.split("+")[-1])


RETROATIVO_DIAS = 7   # T105: snapshot gerado mais de 7 dias depois do corte é previsão retroativa (carga atrasada)


def gravar_snapshot(fc: pd.DataFrame, raiz: Path, gerado_em=None) -> Path:
    """Grava em <raiz>/corte=AAAA-MM-DD/snapshot.parquet (regravar o mesmo corte substitui), com `gerado_em`
    (padrão: agora) para o `erro_snapshots` separar a previsão feita no prazo da retroativa (T105)."""
    snap = snapshot(fc)
    snap["gerado_em"] = pd.Timestamp.now() if gerado_em is None else pd.Timestamp(gerado_em)
    pasta = Path(raiz) / f"corte={pd.Timestamp(snap['corte'].iat[0]):%Y-%m-%d}"
    pasta.mkdir(parents=True, exist_ok=True)
    snap.to_parquet(pasta / "snapshot.parquet", index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
    return pasta / "snapshot.parquet"


def erro_snapshots(raiz: Path, serie: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Erro das previsões congeladas em cortes anteriores contra o realizado de hoje (só meses já fechados):
    MAPE/WAPE/MAE/viés por corte × nível × horizonte. Vazio se não houver snapshot anterior."""
    snaps = []
    for a in sorted(Path(raiz).glob("corte=*/snapshot.parquet")):
        s = pd.read_parquet(a)
        if not len(s) or pd.Timestamp(s["corte"].iat[0]) >= corte:
            continue
        if "gerado_em" not in s:   # snapshot anterior à T105: vale a data do arquivo
            s["gerado_em"] = pd.Timestamp(a.stat().st_mtime, unit="s")
        snaps.append(s)
    if not snaps:
        return pd.DataFrame()
    snap = pd.concat(snaps, ignore_index=True)
    snap = snap[pd.to_datetime(snap["periodo"]) < corte].assign(nivel=lambda d: d["id"].str.split(":").str[0])
    real = serie[serie["nivel"].isin(NIVEIS_SNAPSHOT)]
    real = pd.DataFrame({"id": real["nivel"] + ":" + real["entidade_id"], "periodo": real["periodo"], "y": real["y"]})
    err = erro_por(snap, real, ["corte", "nivel", "horizonte"])
    if err.empty:
        return err
    ger = snap.groupby("corte")["gerado_em"].max()
    err["gerado_em"] = pd.to_datetime(err["corte"].map(ger))
    err["retroativo"] = (err["gerado_em"].dt.normalize()
                         > pd.to_datetime(err["corte"]) + pd.Timedelta(days=RETROATIVO_DIAS))
    return err


# ---------------------------------------------------------------- acompanhamento diário (T81, D34)
# Caminho leve, sem retreinar: o realizado do mês corrente (parcial) contra a previsão do mês inteiro feita na última
# rodada mensal. Grava `acompanhamento_diario` (Gold `als_fc_acompanhamento_diario`, replaceWhere por data_leitura);
# não toca nas tabelas da rodada mensal (forecast, resumo, alertas), que só o als_kpi_completo regrava.
NIVEIS_DIARIO = ("segmento", "cliente")         # o total é a soma dos segmentos; equipamento fica no mensal
FRACAO_MIN_ALERTA = 1 / 3                      # antes de ~10 dias o ritmo do mês é ruído: sem alerta
FRACAO_MIN_SEM_ENVIO = 0.5                     # "nada no mês" só alerta a partir da metade do mês
LIMIAR_QUEDA_RITMO = 0.20                      # RN-05: mais de 20% abaixo do esperado até a leitura
BASE_MIN_DIARIO = 50.0                         # previsão do mês mínima para alertar (mesma base mínima da T45)
# T104: com atraso de lançamento, alerta só quando já devia ter chegado o mínimo que a regra sem atraso exigia
# (base mínima × 1/3 do mês, ~17 amostras); abaixo disso, 0 ou poucas amostras ainda é atraso normal
ESPERADO_MIN_ALERTA = BASE_MIN_DIARIO * FRACAO_MIN_ALERTA
MAX_DIAS_ATRASO = max(DIAS_COMPLETUDE)          # mesma janela da curva mensal: o que passa de 90 dias não conta
_IDENT_TABELA = re.compile(r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*){0,2}$")


def sql_atraso_amostra(mes, meses: int = 12, max_dias: int = MAX_DIAS_ATRASO) -> str:
    """Atraso de lançamento por amostra (T104): quantas amostras entraram no laboratório `dias` depois da coleta
    (0 a `max_dias`; acima disso, `max_dias` + 1), nas coletas dos `meses` anteriores ao mês acompanhado que já
    tiveram `max_dias` dias para entrar. Base da `curva_atraso` do diário."""
    mes = pd.Timestamp(mes)
    desde = mes - pd.DateOffset(months=int(meses))
    ate = mes - pd.Timedelta(days=int(max_dias))
    return f"""
        SELECT LEAST(GREATEST(DATEDIFF(a.data_entrada_laboratorio, a.data_coleta), 0), {int(max_dias) + 1}) AS dias,
               COUNT(*) AS amostras
        FROM v_als_src_amostra a
        WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND a.data_entrada_laboratorio IS NOT NULL
          AND a.data_coleta >= '{desde:%Y-%m-%d}' AND a.data_coleta < '{ate:%Y-%m-%d}'
        GROUP BY 1"""


def curva_atraso(atraso: pd.DataFrame | None, max_dias: int = MAX_DIAS_ATRASO) -> pd.Series | None:
    """G(x), x = 0..`max_dias`: fração das amostras que entram até x dias depois da coleta, relativa às que entram
    até `max_dias` (mesma base da `completude` mensal). `atraso`: [dias, amostras] de `sql_atraso_amostra`.
    None sem dado."""
    if atraso is None or atraso.empty:
        return None
    n = (atraso.assign(dias=atraso["dias"].astype(int).clip(lower=0, upper=max_dias + 1))
         .groupby("dias")["amostras"].sum().reindex(range(max_dias + 2), fill_value=0))
    acum = n.cumsum().astype(float)
    base = float(acum.iloc[max_dias])
    if base <= 0:
        return None
    return (acum.iloc[: max_dias + 1] / base).clip(upper=1.0).rename("fracao").rename_axis("dias")


def fracao_chegada_mes(curva: pd.Series | None, dias: int, dias_mes: int) -> float:
    """Fração do mês inteiro que já devia estar na base no fim do dia `dias` (T104): coleta uniforme no mês; a
    amostra coletada no dia c já entrou se o atraso ≤ dias − c. Sem curva, dias corridos (dias ÷ dias do mês)."""
    dias = max(int(dias), 0)
    if curva is None:
        return min(dias, dias_mes) / dias_mes
    g = curva.to_numpy(dtype=float)
    lags = np.minimum(np.arange(min(dias, dias_mes)), len(g) - 1)   # dias − c, para c = 1..dias
    return float(g[lags].sum() / dias_mes)


def fracao_mes_lancada(curva: pd.Series | None, mes, leitura) -> float:
    """Fração de um mês qualquer (`mes`) já na base na `leitura` pela curva de atraso por amostra (T121): coleta
    uniforme; a coletada no dia c entrou se o atraso ≤ leitura − c. Igual à `fracao_chegada_mes` no mês da leitura.
    Sem curva, a fração de dias do mês até a leitura."""
    dias = pd.date_range(pd.Timestamp(mes), periods=int(pd.Timestamp(mes).days_in_month), freq="D")
    lags = np.asarray((pd.Timestamp(leitura).normalize() - dias).days)
    if curva is None:
        return float((lags >= 0).mean())
    g = curva.to_numpy(dtype=float)
    return float(np.where(lags >= 0, g[np.clip(lags, 0, len(g) - 1)], 0.0).sum() / len(dias))


def sql_total_mensal(mes, meses: int = 13) -> str:
    """Total de amostras por mês nos `meses` anteriores ao mês acompanhado (T121), com as regras de data e exclusão de
    `dev.sql_amostras_mes`: base do teto de sanidade da projeção do diário. Inclui clientes sem ponte Zoho, que a
    série do diário descarta (diferença pequena diante da folga do teto)."""
    from src.pipeline import dev
    mes = pd.Timestamp(mes)
    return (f"SELECT ano, mes, SUM(amostras) AS amostras FROM ({dev.sql_amostras_mes(mes - pd.DateOffset(months=meses), mes)}"
            ") t GROUP BY ano, mes")


def total_mensal(df: pd.DataFrame | None) -> pd.Series | None:
    """[ano, mes, amostras] de `sql_total_mensal` → total por mês (índice = 1º dia). None sem dado."""
    if df is None or df.empty:
        return None
    d = df.dropna(subset=["ano", "mes"])
    per = pd.to_datetime(dict(year=d["ano"].astype(int), month=d["mes"].astype(int), day=1))
    return d["amostras"].astype(float).groupby(per.to_numpy()).sum().sort_index()


def teto_diario(historico: pd.Series | None, mes, leitura, curva: pd.Series | None) -> float:
    """Teto do fechamento do mês acompanhado (T121): `teto_fechamento` com os meses do `historico` já ≥
    `FRACAO_ALERTA` lançados na leitura (`fracao_mes_lancada`). NaN sem histórico."""
    if historico is None or not len(historico):
        return float("nan")
    h = pd.Series(historico, dtype=float)
    h.index = pd.to_datetime(h.index)
    h = h[h.index < pd.Timestamp(mes)]
    maduros = [m for m in h.index if fracao_mes_lancada(curva, m, leitura) >= FRACAO_ALERTA]
    return teto_fechamento(h, mes, maduros)


def janela_diaria(data_leitura=None, hoje: pd.Timestamp | None = None):
    """(início do mês acompanhado, limite exclusivo do SQL, corte da série, data de leitura).
    Leitura = último dia com dado (padrão: ontem, porque a Silver carrega de madrugada). No dia 1 a leitura cai no
    último dia do mês anterior, que fecha o acompanhamento dele com o mês inteiro."""
    if data_leitura:
        leitura = pd.Timestamp(data_leitura).normalize()
    else:
        leitura = (pd.Timestamp.now() if hoje is None else pd.Timestamp(hoje)).normalize() - pd.Timedelta(days=1)
    mes = leitura.replace(day=1)
    return mes, leitura + pd.Timedelta(days=1), mes + pd.DateOffset(months=1), leitura


def sql_previsao_mes(tabela: str, mes: pd.Timestamp) -> str:
    """Previsão do mês `mes` nos níveis do diário, de todas as rodadas gravadas na Gold (append por data_corte);
    `previsao_do_mes` escolhe a última. Só lê as linhas do mês (o forecast inteiro tem ~250 mil linhas)."""
    t = tabela.strip()
    if not _IDENT_TABELA.match(t):
        raise ValueError(f"nome de tabela inválido: {tabela!r}")
    niveis = ", ".join(f"'{n}'" for n in NIVEIS_DIARIO)
    return (f"SELECT * FROM {t} WHERE periodo = DATE'{pd.Timestamp(mes):%Y-%m-%d}' AND nivel IN ({niveis}) "
            "AND granularidade = 'mes' AND prev_p50 IS NOT NULL")


def previsao_do_mes(previsao: pd.DataFrame, mes: pd.Timestamp) -> pd.DataFrame:
    """Linhas de `forecast_consumo` com a previsão do mês `mes`, só da última rodada que o previu."""
    f = previsao[(previsao["nivel"].isin(NIVEIS_DIARIO)) & previsao["prev_p50"].notna()].copy()
    if "granularidade" in f:
        f = f[f["granularidade"] == "mes"]
    f["periodo"] = pd.to_datetime(f["periodo"])
    f = f[f["periodo"] == pd.Timestamp(mes)]
    if f.empty:
        raise ValueError(f"nenhuma previsão para {pd.Timestamp(mes):%Y-%m} no forecast_consumo: rode a rodada mensal "
                         "(als_kpi_completo) antes do diário")
    f["data_corte"] = pd.to_datetime(f["data_corte"])
    return f[f["data_corte"] == f["data_corte"].max()]


def acompanhamento_diario(serie: pd.DataFrame, previsao: pd.DataFrame, data_leitura, dias_defasagem: int = 0,
                          base_min: float = BASE_MIN_DIARIO, curva_atraso: pd.Series | None = None,
                          historico: pd.Series | None = None) -> pd.DataFrame:
    """Realizado do mês corrente até `data_leitura` × previsão do mês inteiro (p50 da última rodada mensal).

    `serie`: [nivel, entidade_id, entidade_nome, cliente_id, segmento, periodo, y] (dev.series_mensais com o mês
    parcial; só o mês da leitura é usado). `previsao`: forecast_consumo (Gold ou parquet) com o mês da leitura.
    Esperado até hoje = p50 × fração do mês que já devia estar na base: com `curva_atraso` (T104), a
    `fracao_chegada_mes` (coletas até a leitura que já entraram no laboratório); sem ela, dias corridos ÷ dias do
    mês. `dias_defasagem` desconta, além disso, dias de carga da Silver atrasados. Alertas só no nível cliente, com
    previsão do mês ≥ `base_min` e esperado até hoje ≥ `ESPERADO_MIN_ALERTA`: `sem_envio_no_mes` (até 1 amostra e
    metade do mês passada) e `queda_no_mes` (ritmo mais de 20% abaixo do esperado, depois de 1/3 do mês). Churn
    continua no mensal (M4, `resumo_cliente`).
    `historico` (T121): total por mês antes do mês acompanhado (`total_mensal`). Quando a projeção do total passa do
    `teto_diario`, a curva de atraso não sustenta um número: `projecao_mes` fica vazia em todas as linhas e a
    `situacao` só marca `abaixo` (a projeção, que tende a sair alta, já está abaixo de p10) ou `acima` (o realizado
    já passou de p90)."""
    from src.serving.contrato import CONTRATOS_ACOMPANHAMENTO
    cols = CONTRATOS_ACOMPANHAMENTO["acompanhamento_diario"].nomes()
    leitura = pd.Timestamp(data_leitura).normalize()
    mes = leitura.replace(day=1)
    prev = previsao_do_mes(previsao, mes)
    dim = ["nivel", "entidade_id", "entidade_nome", "cliente_id", "segmento"]

    s = serie[serie["nivel"].isin(NIVEIS_DIARIO)].copy()
    s = s[pd.to_datetime(s["periodo"]) == mes]
    real = s.groupby(["nivel", "entidade_id"], as_index=False)["y"].sum().rename(columns={"y": "realizado_mes"})
    p = prev[dim + ["prev_p10", "prev_p50", "prev_p90"]].drop_duplicates(["nivel", "entidade_id"])
    d = p.merge(real, on=["nivel", "entidade_id"], how="outer")
    rotulo = s.drop_duplicates(["nivel", "entidade_id"]).set_index(["nivel", "entidade_id"])[dim[2:]]
    falta = d["entidade_nome"].isna()
    if falta.any():   # entidade com coleta e sem previsão: rótulo vem da série
        idx = pd.MultiIndex.from_frame(d.loc[falta, ["nivel", "entidade_id"]])
        for c in dim[2:]:
            d.loc[falta, c] = rotulo[c].reindex(idx).to_numpy()
    d["realizado_mes"] = d["realizado_mes"].fillna(0.0).astype(float)

    seg = d[d["nivel"] == "segmento"]
    tot = pd.DataFrame([{"nivel": "total", "entidade_id": "total", "entidade_nome": "Total", "cliente_id": None,
                         "segmento": "todos", "realizado_mes": float(seg["realizado_mes"].sum()),
                         **{c: seg[c].sum(min_count=1) for c in ("prev_p10", "prev_p50", "prev_p90")}}])
    d = pd.concat([tot, d], ignore_index=True)

    dias_mes = int(mes.days_in_month)
    dias = int(leitura.day)
    fr = fracao_chegada_mes(curva_atraso, dias - int(dias_defasagem), dias_mes)
    fr_cal = dias / dias_mes                     # tempo decorrido do mês: só para liberar os alertas
    p50 = d["prev_p50"].astype(float)
    d["periodo"], d["data_leitura"] = mes, leitura
    d["dias_decorridos"], d["dias_no_mes"], d["fracao_esperada"] = dias, dias_mes, fr
    d["esperado_ate_hoje"] = p50 * fr
    d["pct_previsto"] = d["realizado_mes"] / p50.where(p50 > 0)
    d["pct_ritmo"] = d["realizado_mes"] / d["esperado_ate_hoje"].where(d["esperado_ate_hoje"] > 0)
    d["projecao_mes"] = d["realizado_mes"] / fr if fr > 0 else np.nan
    proj = d["projecao_mes"]
    teto = teto_diario(historico, mes, leitura, curva_atraso)
    proj_tot = float(proj[d["nivel"] == "total"].iat[0])
    if not np.isnan(teto) and proj_tot > teto:           # T121: acima do teto de sanidade, sem número
        d["projecao_mes"] = np.nan
        acima = d["realizado_mes"] > d["prev_p90"]
    else:
        acima = proj > d["prev_p90"]
    d["situacao"] = np.select([p50.isna(), proj < d["prev_p10"], acima],
                              ["sem_previsao", "abaixo", "acima"], "dentro")

    pode = ((d["nivel"] == "cliente") & (p50 >= base_min) & (fr_cal >= FRACAO_MIN_ALERTA)
            & (d["esperado_ate_hoje"] >= ESPERADO_MIN_ALERTA - 1e-9))
    sem_envio = pode & (fr_cal >= FRACAO_MIN_SEM_ENVIO) & (d["realizado_mes"] <= 1)
    queda = pode & ~sem_envio & (d["pct_ritmo"] < 1 - LIMIAR_QUEDA_RITMO)
    tipo = pd.Series(None, index=d.index, dtype=object)
    tipo[queda] = "queda_no_mes"
    tipo[sem_envio] = "sem_envio_no_mes"
    d["alerta_tipo"] = tipo
    d["alerta_variacao_pct"] = (1 - d["pct_ritmo"]).where(sem_envio | queda)
    d["data_corte_previsao"] = pd.Series(prev["data_corte"].iat[0], index=d.index).where(p50.notna())
    d["versao_modelo"] = str(prev["versao_modelo"].iat[0])
    d["cliente_id"] = d["cliente_id"].astype(object).where(d["cliente_id"].notna(), None)
    d["_o"] = d["nivel"].map({"total": 0, "segmento": 1, "cliente": 2})
    d = d.sort_values(["_o", "entidade_id"])
    return d[cols].reset_index(drop=True)


def gravar_diario(diario: pd.DataFrame, pasta: Path) -> dict:
    """Valida no contrato (G4) e grava `acompanhamento_diario.parquet` (só a leitura de hoje) e
    `relatorio_diario.json` em `pasta`. Reprovado no G4: não grava o parquet e devolve `aprovado=False`."""
    import json

    from src.serving.contrato import CONTRATOS_ACOMPANHAMENTO, aprovado, validar
    k = CONTRATOS_ACOMPANHAMENTO["acompanhamento_diario"]
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    res = validar(k.nome, diario)
    ok = aprovado(res)
    if ok:
        diario.to_parquet(pasta / k.arquivo, index=False, coerce_timestamps="us", allow_truncated_timestamps=True)
    cli = diario[diario["nivel"] == "cliente"]
    tot = diario[diario["nivel"] == "total"]
    rel = {"saida": k.nome, "aprovado": ok, "linhas": len(diario),
           "data_leitura": str(pd.Timestamp(diario["data_leitura"].iat[0]).date()) if len(diario) else None,
           "realizado_total": float(tot["realizado_mes"].sum()), "previsto_total_p50": float(tot["prev_p50"].sum()),
           "alertas": {str(a): int(n) for a, n in cli["alerta_tipo"].value_counts().items()},
           "falhas_g4": [r for r in res if not r["ok"]]}
    (pasta / "relatorio_diario.json").write_text(json.dumps(rel, indent=2, ensure_ascii=False, default=str),
                                                 encoding="utf-8")
    return rel
