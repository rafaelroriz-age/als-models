"""T153: frequência real de coleta no S360 (docs_fabric/38 §3 e §4, perguntas 1 a 3).

Pandas puro: recebe uma linha por amostra (já lida do lakehouse) e mede, por tipo de compartimento e por
`familia_equipamento_id`:

- `horas_oleo` (horas do óleo na coleta) e o salto do horímetro entre coletas consecutivas do mesmo compartimento:
  mediana, quartis, P90 e a parcela perto de 250 h e de 500 h (diz se a prática real é a v8 ou a v9 da Calculadora);
- horas por ano por equipamento (Δ horímetro ÷ Δ dias entre a primeira e a última leitura da janela);
- equipamentos ativos (com coleta em 12 meses) por família;
- modelos e fabricantes mais frequentes por família (entrada da T154, de-para da família);
- cobertura de `horimetro_equipado` e `horas_oleo` por família.

Qualidade do horímetro (doc 04: 85 negativos, P99 de 618 mil h): negativo é descartado; valor acima do percentil 99
(das leituras positivas, calculado sobre todas as amostras recebidas) é ignorado; salto zero ou negativo (relógio
zerado, regressão, coleta repetida) não vale como intervalo. Períodos: `12m` (12 meses antes do corte) e `36m_ant`
(os 36 meses anteriores a esses).

Só dados agregados saem daqui: nenhum identificador de cliente ou de equipamento entra nas tabelas de resultado.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.pipeline.dev import qualificar

RECENTE, ANTERIOR = "12m", "36m_ant"
SEM_FAMILIA = "sem_familia"
SEM_TIPO = "sem_tipo"
COLUNAS_AMOSTRA = ["amostra_id", "compartimento_id", "equipamento_id", "familia", "tipo_compartimento", "modelo",
                   "fabricante", "data", "horas_oleo", "horimetro"]


@dataclass(frozen=True)
class ParametrosFrequencia:
    meses_recente: int = 12
    meses_anterior: int = 36
    percentil_corte: float = 0.99
    alvos: tuple[int, ...] = (250, 500)
    tolerancia: float = 0.10          # "perto de" 250 h = de 225 a 275 h
    min_dias_horas_ano: int = 90      # leituras mais coladas que isso extrapolam ruído para o ano
    min_leituras_horas_ano: int = 2
    top_modelos: int = 10
    max_horas_ano: float = 8760.0     # 24 h × 365 d: acima disso o horímetro está em outra unidade ou zerou (T153, 16/12)
    tipos_sem_horas_oleo: tuple[str, ...] = ("ESPECIAL",)   # `horas_oleo` do tipo ESPECIAL não são horas (mediana 148 mil)


# ---------------------------------------------------------------- limpeza
def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce").astype("float64")


def preparar(amostras: pd.DataFrame, corte, p: ParametrosFrequencia = ParametrosFrequencia()) -> pd.DataFrame:
    """Tipos, período (12m / 36m_ant; fora da janela sai) e chaves de texto. Não filtra horímetro ainda."""
    df = amostras.copy()
    if "amostra_id" in df:   # 150 `amostra.id` duplicados no S360 (doc 04)
        df = df.drop_duplicates("amostra_id")
    for c in COLUNAS_AMOSTRA:
        if c not in df:
            df[c] = np.nan
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    corte = pd.Timestamp(corte)
    ini_rec = corte - pd.DateOffset(months=p.meses_recente)
    ini_ant = ini_rec - pd.DateOffset(months=p.meses_anterior)
    df = df[df["data"].notna() & (df["data"] >= ini_ant) & (df["data"] < corte)].copy()
    df["periodo"] = np.where(df["data"] >= ini_rec, RECENTE, ANTERIOR)
    df["familia"] = df["familia"].map(lambda v: SEM_FAMILIA if pd.isna(v) else str(int(v)) if isinstance(v, (int, float, np.integer, np.floating)) else str(v))
    df["tipo_compartimento"] = df["tipo_compartimento"].map(
        lambda v: SEM_TIPO if pd.isna(v) or not str(v).strip() else str(v).strip().upper())
    df["horas_oleo"] = _num(df["horas_oleo"])
    df["horimetro"] = _num(df["horimetro"])
    return df.reset_index(drop=True)


def limite_p99(serie: pd.Series, q: float = 0.99) -> float:
    """Percentil `q` das leituras positivas (o que passa dele é erro de digitação ou de unidade)."""
    v = _num(serie)
    v = v[v > 0]
    return float(v.quantile(q)) if len(v) else float("nan")


def limpar(df: pd.DataFrame, p: ParametrosFrequencia = ParametrosFrequencia()) -> tuple[pd.DataFrame, dict]:
    """Negativo vira vazio; acima do P99 vira vazio. Devolve (df limpo, relatório de descartes e limites)."""
    out = df.copy()
    rel: dict = {}
    for col in ("horas_oleo", "horimetro"):
        v = out[col]
        lim = limite_p99(v, p.percentil_corte)
        neg = v < 0
        alto = (v > lim) if np.isfinite(lim) else pd.Series(False, index=v.index)
        rel[col] = {"preenchido": int(v.notna().sum()), "negativos": int(neg.sum()), "acima_p99": int(alto.sum()),
                    "limite_p99": None if not np.isfinite(lim) else round(lim, 1)}
        out.loc[neg | alto, col] = np.nan
    sem_horas = out["tipo_compartimento"].isin(p.tipos_sem_horas_oleo)
    rel["horas_oleo"]["descartadas_por_tipo"] = int((sem_horas & out["horas_oleo"].notna()).sum())
    out.loc[sem_horas, "horas_oleo"] = np.nan
    return out, rel


# ---------------------------------------------------------------- saltos do horímetro
def saltos(df: pd.DataFrame, p: ParametrosFrequencia = ParametrosFrequencia()) -> pd.DataFrame:
    """Salto do horímetro entre coletas consecutivas do mesmo compartimento (só leituras válidas). O salto pertence ao
    período da coleta mais recente. Salto <= 0 (regressão, zeragem, coleta repetida) é descartado; depois disso o
    P99 dos saltos corta o resto (um salto de 600 mil h é leitura trocada, não intervalo)."""
    d = df[df["horimetro"].notna() & df["compartimento_id"].notna() & df["data"].notna()]
    d = d.sort_values(["compartimento_id", "data", "horimetro"], kind="mergesort")
    g = d.groupby("compartimento_id", sort=False)
    s = d.assign(salto=d["horimetro"] - g["horimetro"].shift(1), dias=(d["data"] - g["data"].shift(1)).dt.days)
    s = s[s["salto"].notna() & (s["salto"] > 0) & (s["dias"] > 0)]
    lim = limite_p99(s["salto"], p.percentil_corte)
    if np.isfinite(lim):
        s = s[s["salto"] <= lim]
    return s[["familia", "tipo_compartimento", "periodo", "salto", "dias"]].reset_index(drop=True)


# ---------------------------------------------------------------- distribuições
def _perto(v: pd.Series, alvo: int, tol: float) -> float:
    return float(((v >= alvo * (1 - tol)) & (v <= alvo * (1 + tol))).mean()) if len(v) else float("nan")


def _estat(v: pd.Series, p: ParametrosFrequencia) -> dict:
    v = v.dropna()
    linha = {"n": int(len(v)), "mediana": v.median() if len(v) else np.nan, "q1": v.quantile(.25) if len(v) else np.nan,
             "q3": v.quantile(.75) if len(v) else np.nan, "p90": v.quantile(.90) if len(v) else np.nan}
    for alvo in p.alvos:
        linha[f"perto_{alvo}h"] = _perto(v, alvo, p.tolerancia)
    return linha


def distribuicao(df: pd.DataFrame, valor: str, chaves: list[str], p: ParametrosFrequencia = ParametrosFrequencia(),
                 positivos: bool = True) -> pd.DataFrame:
    """`n`, mediana, quartis, P90 e parcela perto dos alvos de `valor`, por `chaves` + período. `chaves` vazio =
    geral. `positivos` ignora zero (horas_oleo 0 é a primeira coleta pós-troca, não frequência)."""
    d = df[df[valor].notna() & (df[valor] > 0 if positivos else True)]
    cols = [*chaves, "periodo"]
    linhas = [{**dict(zip(cols, k if isinstance(k, tuple) else (k,))), **_estat(g[valor], p)}
              for k, g in d.groupby(cols, sort=True)]
    return pd.DataFrame(linhas, columns=[*cols, "n", "mediana", "q1", "q3", "p90",
                                         *[f"perto_{a}h" for a in p.alvos]])


def tabelas_frequencia(df: pd.DataFrame, sal: pd.DataFrame, p: ParametrosFrequencia = ParametrosFrequencia()
                       ) -> dict[str, pd.DataFrame]:
    """As seis distribuições (horas_oleo e salto × tipo, família e tipo × família)."""
    out: dict[str, pd.DataFrame] = {}
    for nome, chaves in (("tipo", ["tipo_compartimento"]), ("familia", ["familia"]),
                         ("tipo_familia", ["tipo_compartimento", "familia"])):
        out[f"horas_oleo_{nome}"] = distribuicao(df, "horas_oleo", chaves, p)
        out[f"salto_horimetro_{nome}"] = distribuicao(sal, "salto", chaves, p)
    return out


# ---------------------------------------------------------------- horas por ano, ativos, modelos, cobertura
def horas_por_ano_equipamento(df: pd.DataFrame, p: ParametrosFrequencia = ParametrosFrequencia(),
                              periodo: str = RECENTE, aplicar_teto: bool = True) -> pd.DataFrame:
    """Por equipamento: (último − primeiro horímetro) ÷ dias × 365 dentro do `periodo`. Precisa de pelo menos
    `min_leituras_horas_ano` leituras distintas e `min_dias_horas_ano` dias entre a primeira e a última, e Δ > 0.
    Com `aplicar_teto`, horas por ano acima de `max_horas_ano` (8.760 h) também saem.
    Devolve uma linha por equipamento (uso interno: o resultado publicado é só a distribuição por família)."""
    d = df[(df["periodo"] == periodo) & df["horimetro"].notna() & df["equipamento_id"].notna() & df["data"].notna()]
    d = d.sort_values(["equipamento_id", "data", "horimetro"], kind="mergesort")
    g = d.groupby("equipamento_id", sort=False)
    r = g.agg(familia=("familia", "last"), leituras=("horimetro", "size"), d0=("data", "first"), d1=("data", "last"),
              h0=("horimetro", "first"), h1=("horimetro", "last"))
    r["dias"] = (r["d1"] - r["d0"]).dt.days
    r["horas_ano"] = (r["h1"] - r["h0"]) / r["dias"].where(r["dias"] > 0) * 365.0
    ok = (r["leituras"] >= p.min_leituras_horas_ano) & (r["dias"] >= p.min_dias_horas_ano) & (r["h1"] > r["h0"])
    if aplicar_teto:
        ok &= r["horas_ano"] <= p.max_horas_ano
    return r[ok][["familia", "leituras", "dias", "horas_ano"]].reset_index()


def horas_ano_familia(por_equip: pd.DataFrame, p: ParametrosFrequencia = ParametrosFrequencia()) -> pd.DataFrame:
    """Mediana, quartis e P90 das horas por ano por família; o P99 das próprias horas por ano corta o excesso."""
    lim = limite_p99(por_equip["horas_ano"], p.percentil_corte) if len(por_equip) else float("nan")
    d = por_equip if not np.isfinite(lim) else por_equip[por_equip["horas_ano"] <= lim]
    linhas = []
    for fam, g in d.groupby("familia", sort=True):
        v = g["horas_ano"]
        linhas.append({"familia": fam, "equipamentos": int(len(v)), "mediana": v.median(), "q1": v.quantile(.25),
                       "q3": v.quantile(.75), "p90": v.quantile(.90), "limite_p99": lim})
    return pd.DataFrame(linhas, columns=["familia", "equipamentos", "mediana", "q1", "q3", "p90", "limite_p99"])


def equipamentos_ativos(df: pd.DataFrame) -> pd.DataFrame:
    """Equipamentos com coleta, por família e período (`12m` = ativos hoje; `36m_ant` = coleta só no passado
    conta também aqui) e as amostras por equipamento ativo."""
    d = df[df["equipamento_id"].notna()]
    g = d.groupby(["familia", "periodo"]).agg(equipamentos=("equipamento_id", "nunique"),
                                              amostras=("amostra_id", "nunique")).reset_index()
    g["amostras_por_equipamento"] = g["amostras"] / g["equipamentos"].where(g["equipamentos"] > 0)
    return g


def modelos_frequentes(df: pd.DataFrame, p: ParametrosFrequencia = ParametrosFrequencia()) -> pd.DataFrame:
    """Por família, os `top_modelos` pares modelo × fabricante com mais equipamentos ativos (12 meses): entrada do
    de-para de família da T154."""
    d = df[(df["periodo"] == RECENTE) & df["equipamento_id"].notna()].copy()
    d["modelo"] = d["modelo"].map(lambda v: "(vazio)" if pd.isna(v) or not str(v).strip() else str(v).strip().upper())
    d["fabricante"] = d["fabricante"].map(lambda v: "" if pd.isna(v) else str(int(v)) if isinstance(v, (int, float, np.integer, np.floating)) else str(v))
    g = d.groupby(["familia", "modelo", "fabricante"]).agg(equipamentos=("equipamento_id", "nunique"),
                                                          amostras=("amostra_id", "nunique")).reset_index()
    tot = g.groupby("familia")["equipamentos"].transform("sum")
    g["parcela_da_familia"] = g["equipamentos"] / tot
    g = g.sort_values(["familia", "equipamentos", "amostras", "modelo"], ascending=[True, False, False, True])
    g["posicao"] = g.groupby("familia").cumcount() + 1
    return g[g["posicao"] <= p.top_modelos].reset_index(drop=True)


def cobertura(df: pd.DataFrame) -> pd.DataFrame:
    """Amostras e % com `horimetro_equipado` e `horas_oleo` preenchidos (antes da limpeza), por família e período."""
    g = df.groupby(["familia", "periodo"]).agg(amostras=("amostra_id", "size"),
                                               com_horimetro=("horimetro", lambda s: s.notna().mean()),
                                               com_horas_oleo=("horas_oleo", lambda s: s.notna().mean())).reset_index()
    return g


def calcular(amostras: pd.DataFrame, corte, p: ParametrosFrequencia = ParametrosFrequencia()
             ) -> tuple[dict[str, pd.DataFrame], dict]:
    """Roda tudo: devolve (tabelas por nome, resumo). A cobertura usa os dados antes da limpeza."""
    bruto = preparar(amostras, corte, p)
    cob = cobertura(bruto)
    limpo, rel = limpar(bruto, p)
    sal = saltos(limpo, p)
    tab = tabelas_frequencia(limpo, sal, p)
    por_eq = horas_por_ano_equipamento(limpo, p)
    sem_teto = len(horas_por_ano_equipamento(limpo, p, aplicar_teto=False))
    tab["horas_ano_familia"] = horas_ano_familia(por_eq, p)
    tab["equipamentos_ativos_familia"] = equipamentos_ativos(limpo)
    tab["modelos_familia"] = modelos_frequentes(limpo, p)
    tab["cobertura_familia"] = cob
    resumo = {"corte": str(pd.Timestamp(corte).date()), "amostras_na_janela": int(len(bruto)), "qualidade": rel,
              "saltos_validos": int(len(sal)), "equipamentos_com_horas_ano": int(len(por_eq)),
              "equipamentos_horas_ano_acima_teto": int(sem_teto - len(por_eq)), "teto_horas_ano": p.max_horas_ano,
              "alvos_h": list(p.alvos), "tolerancia": p.tolerancia}
    return tab, resumo


# ---------------------------------------------------------------- consulta do Fabric (só leitura)
def sql_amostras(lakehouse: str, corte, p: ParametrosFrequencia = ParametrosFrequencia(),
                 schema: str = "bronze_s360") -> str:
    """Uma linha por amostra não excluída na janela (12 + 36 meses antes do corte), com o compartimento, o
    equipamento (família, modelo, fabricante), o nome do tipo (tradução pt) e as duas medidas de horas. A data é a
    da coleta; sem ela, a de entrada no laboratório (mesma regra da T14). Só colunas pequenas: vai para pandas."""
    def t(nome: str) -> str:
        return qualificar(lakehouse, schema, nome)
    lim = pd.Timestamp(corte)
    ini = lim - pd.DateOffset(months=p.meses_recente + p.meses_anterior)
    lim_s, ini_s = lim.strftime("%Y-%m-%d"), ini.strftime("%Y-%m-%d")
    data = (f"CASE WHEN a.data_coleta >= '{ini_s}' AND a.data_coleta < '{lim_s}' THEN a.data_coleta "
            f"WHEN a.data_coleta IS NULL AND a.data_entrada_laboratorio >= '{ini_s}' "
            f"AND a.data_entrada_laboratorio < '{lim_s}' THEN a.data_entrada_laboratorio END")
    return f"""
        SELECT a.id AS amostra_id, a.compartimento_id, c.equipamento_id, e.familia_equipamento_id AS familia,
               COALESCE(n.nome, CONCAT('tipo ', CAST(c.tipo_compartimento_id AS STRING))) AS tipo_compartimento,
               e.modelo, e.fabricante_equipamento_id AS fabricante, {data} AS data,
               a.horas_oleo, a.horimetro_equipado AS horimetro
        FROM {t('amostra')} a
        JOIN {t('compartimento')} c ON c.id = a.compartimento_id
        LEFT JOIN {t('equipamento')} e ON e.id = c.equipamento_id
        LEFT JOIN (SELECT tipo_compartimento_id,
                          COALESCE(MAX(CASE WHEN LOWER(locale) LIKE 'pt%' THEN nome END), MIN(nome)) AS nome
                   FROM {t('tipo_compartimento_traducao')} GROUP BY tipo_compartimento_id) n
               ON n.tipo_compartimento_id = c.tipo_compartimento_id
        WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND ({data}) IS NOT NULL"""
