"""T156 (docs_fabric/37 R3): sazonalidade do consumo real por segmento e cruzamento com a Calculadora.

- `indice_sazonal`: por segmento e mês de calendário, média das amostras do mês (soma do segmento em cada mês
  dos últimos `meses`) ÷ média geral do segmento. 1,0 = mês típico; < `limite` (0,70) = mês fraco.
  `indice_ajustado` repete a conta depois de tirar a tendência linear (crescimento do segmento não vira sazonalidade).
  `sazonal_real` = algum mês abaixo do limite; `confiavel` = segmento com clientes e amostras suficientes.
- `aplicar_regra_padrao`: o que fazer com o que a planilha não informa (meses vazios ou 0 = 12, contínuo;
  `sem_uso_informado` nunca vira "não coleta": coletas/ano fica vazio).
- `cruzar_calculadora`: segmento → setor (e, no Agro, famílias da cultura) da Calculadora, concordância entre `sazonal_real` e meses de uso < 12.

Só agregados (sem cliente). Pandas/numpy puro."""
from __future__ import annotations

import numpy as np
import pandas as pd

LIMITE = 0.70
MESES_JANELA = 36
MIN_CLIENTES = 20
MIN_AMOSTRAS = 5000
MESES_PADRAO = 12  # contínuo: o que a planilha deixa vazio

# Convenção da medição (docs_fabric/38 §3, T149): segmento do cliente → setor da Calculadora.
SEGMENTO_SETOR = {
    "Sugar cane": "Agro", "Grains": "Agro", "Cotton": "Agro",
    "Forestry": "Florestal", "Pulp and Paper": "Florestal",
    "Construction": "Construção/Mineração", "Mining": "Construção/Mineração",
    "Cement and Aggregates": "Construção/Mineração", "Preparation": "Construção/Mineração",
}
# Onde o setor mistura culturas (Agro), compara só com as famílias da cultura (palavras do nome, em maiúsculas).
FAMILIAS_SEGMENTO = {
    "Sugar cane": ("CANA",),
    "Grains": ("TRATOR DE PNEU", "COLHEITADEIRA", "PULVERIZADOR"),
    "Cotton": ("COTTON",),
}
_ALIAS = {"Cementand Aggregates": "Cement and Aggregates", "Extraction (Up-stream)": "Extraction Up Stream",
          "Mid-stream": "Mid Stream", "Consumer products.": "Consumer products"}


def _segmento(s: pd.Series) -> pd.Series:
    t = s.astype("object").where(s.notna(), None)
    t = t.map(lambda x: None if x is None else str(x).strip())
    t = t.map(lambda x: _ALIAS.get(x, x))
    return t.map(lambda x: "sem_segmento" if x in (None, "", "-", "--") else x)


def _ajustado(serie: pd.Series) -> pd.Series:
    """Série mensal dividida pela tendência linear (preserva a média)."""
    y = serie.to_numpy(float)
    if len(y) < 3 or y.mean() <= 0:
        return serie / (serie.mean() or 1.0)
    x = np.arange(len(y))
    a, b = np.polyfit(x, y, 1)
    tend = np.clip(a * x + b, 1e-9, None)
    return pd.Series(y / tend, index=serie.index)


def indice_sazonal(base: pd.DataFrame, meses: int = MESES_JANELA, limite: float = LIMITE,
                   min_clientes: int = MIN_CLIENTES, min_amostras: int = MIN_AMOSTRAS) -> pd.DataFrame:
    """Colunas: segmento, mes, indice, indice_ajustado, n_clientes, amostras, sazonal_real, confiavel.
    `base`: entidade, periodo (mês), amostras, segmento. Usa os `meses` finais (meses calendário completos)."""
    d = base[["entidade", "periodo", "amostras", "segmento"]].copy()
    d["periodo"] = pd.to_datetime(d["periodo"]).dt.to_period("M").dt.to_timestamp()
    fim = d["periodo"].max()
    d = d[d["periodo"] > fim - pd.DateOffset(months=meses)]
    d["segmento"] = _segmento(d["segmento"])
    d["amostras"] = d["amostras"].fillna(0.0)
    todos = pd.date_range(fim - pd.DateOffset(months=meses - 1), fim, freq="MS")
    linhas = []
    for seg, g in d.groupby("segmento"):
        serie = g.groupby("periodo")["amostras"].sum().reindex(todos, fill_value=0.0)
        media = serie.mean()
        if media <= 0:
            continue
        aj = _ajustado(serie)
        com = g[g["amostras"] > 0]
        for mes in range(1, 13):
            sel = serie.index.month == mes
            idx_ = serie[sel].mean() / media
            idx_aj = aj[sel].mean() / aj.mean()
            sub = com[com["periodo"].dt.month == mes]
            linhas.append((seg, mes, idx_, idx_aj, sub["entidade"].nunique(), float(serie[sel].sum()),
                           g["entidade"].nunique(), float(serie.sum())))
    r = pd.DataFrame(linhas, columns=["segmento", "mes", "indice", "indice_ajustado", "n_clientes", "amostras",
                                      "_clientes_seg", "_amostras_seg"])
    r["sazonal_real"] = r.groupby("segmento")["indice"].transform(lambda s: bool((s < limite).any()))
    r["confiavel"] = (r["_clientes_seg"] >= min_clientes) & (r["_amostras_seg"] >= min_amostras)
    return r.drop(columns=["_clientes_seg", "_amostras_seg"]).sort_values(["segmento", "mes"]).reset_index(drop=True)


def aplicar_regra_padrao(freq: pd.DataFrame) -> pd.DataFrame:
    """Regra padrão para o que a planilha não informa (frequencia_coleta_familias.csv):
    - meses de uso vazio ou 0 → 12 (contínuo): `meses_uso_efetivo`; `sazonal_efetivo` só se 0 < meses < 12 informado;
    - `sem_uso_informado` → `coletas_ano_efetivo` vazio (desconhecido), nunca 0 ("não coleta")."""
    r = freq.copy()
    m = pd.to_numeric(r["meses_ano"], errors="coerce")
    r["meses_uso_efetivo"] = m.where(m > 0, float(MESES_PADRAO))
    r["sazonal_efetivo"] = r["meses_uso_efetivo"] < MESES_PADRAO
    c = pd.to_numeric(r["coletas_ano"], errors="coerce")
    r["coletas_ano_efetivo"] = c.mask(r["sem_uso_informado"].astype(bool))
    return r


def cruzar_calculadora(indice: pd.DataFrame, freq: pd.DataFrame, mapa: dict[str, str] | None = None,
                       limite: float = LIMITE) -> pd.DataFrame:
    """Uma linha por segmento: meses fracos no consumo real × meses de uso da Calculadora no setor.
    concordancia: concordam_sazonal, concordam_continuo, calc_sazonal_real_continuo, real_sazonal_calc_continuo,
    sem_calculadora (segmento sem setor ou setor sem família com meses informados)."""
    mapa = SEGMENTO_SETOR if mapa is None else mapa
    f = aplicar_regra_padrao(freq)
    informado = f[pd.to_numeric(f["meses_ano"], errors="coerce") > 0]
    out = []
    for seg, g in indice.groupby("segmento"):
        setor = mapa.get(seg)
        baixos = int((g["indice"] < limite).sum())
        real = bool(baixos > 0)
        fs = informado[informado["setor"] == setor] if setor else informado.iloc[0:0]
        if seg in FAMILIAS_SEGMENTO and not fs.empty:
            nome = fs["familia"].astype(str).str.upper()
            fs = fs[nome.map(lambda n: any(k in n for k in FAMILIAS_SEGMENTO[seg]))]
        if fs.empty:
            out.append((seg, setor, real, baixos, np.nan, np.nan, np.nan, False, "sem_calculadora"))
            continue
        mu = fs["meses_ano"].astype(float)
        calc = bool((mu < MESES_PADRAO).mean() >= 0.5)  # maioria das famílias com pausa
        conc = ("concordam_sazonal" if real and calc else "concordam_continuo" if not real and not calc
                else "calc_sazonal_real_continuo" if calc else "real_sazonal_calc_continuo")
        out.append((seg, setor, real, baixos, float(mu.min()), float(mu.median()), float((mu < MESES_PADRAO).mean()),
                    calc, conc))
    return pd.DataFrame(out, columns=["segmento", "setor", "sazonal_real", "meses_baixos_real", "meses_uso_calc_min",
                                      "meses_uso_calc_mediana", "fracao_familias_sazonais", "calc_sazonal",
                                      "concordancia"])


def gerar(base_parquet, freq_csv, saida_indice, saida_cruz) -> tuple[pd.DataFrame, pd.DataFrame]:
    b = pd.read_parquet(base_parquet, columns=["entidade", "periodo", "amostras", "segmento"])
    idx = indice_sazonal(b)
    cruz = cruzar_calculadora(idx[idx["confiavel"]], pd.read_csv(freq_csv, encoding="utf-8"))
    idx.round(4).to_csv(saida_indice, index=False)
    cruz.round(4).to_csv(saida_cruz, index=False)
    return idx, cruz


if __name__ == "__main__":
    import os
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[2]
    pasta = Path(os.environ.get("ALS_PASTA_DADOS", raiz / "data"))
    gerar(pasta / "base" / "base_cliente_mes.parquet", raiz / "specs" / "frequencia_coleta_familias.csv",
          raiz / "specs" / "sazonalidade_segmento.csv", raiz / "specs" / "sazonalidade_cruzamento.csv")
