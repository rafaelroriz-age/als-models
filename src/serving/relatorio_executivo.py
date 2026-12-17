"""Relatório EXECUTIVO de consumo de amostras: visual, com filtros, no padrão da referência
(`relatorio_entrada_producao.html`: layout ALS, painel de filtros com busca, gráficos Plotly, KPIs em cartão).

Filtros (listas com busca, como os slicers do Power BI: cada lista mostra só o que tem dado nos demais filtros):
laboratório principal, segmento, classe do cliente, porte, alerta, prioridade (T113), ação sugerida e cliente. Seções: visão geral
(KPIs e série mensal realizado × previsão com faixa), mês corrente (se houver leitura diária), segmentos e
laboratórios, mapa de calor por mês, potencial e % do potencial atingido, clientes para agir e cenários (se houver).
Textos e rótulos em português claro, pelo glossário único (`glossario`, T136): sem estrangeirismo nem jargão.

Entrada única (`ler_tabelas`): no Fabric, as tabelas Gold `<schema_gold>.als_fc_*` por Spark SQL (só o último corte);
local ou sem Gold, os parquets do contrato em `Files/als_oilmodel/saida/`. Obrigatório: `forecast_consumo` (níveis
segmento e cliente). Sem `resumo_cliente` na entrada, ele é montado aqui (`resumo_cliente.montar`).
Regras de agregação:
- Sem filtro de cliente (só segmento ou nenhum), os totais vêm do nível segmento (modelo adotado, igual ao relatório
  técnico); com filtro de laboratório, classe, porte, alerta, ação ou cliente, vêm da soma dos clientes filtrados.
- Laboratório = laboratório principal do cliente (o que mais processou amostras dele em 12 meses).
- Faixa p10–p90 do total (sem filtro) = p50 × razões calibradas no próprio total (`calibracao` do backtest, nível
  `total`, T66; uma razão por mês previsto, que abre com o horizonte, T132), igual ao relatório técnico, também quando a entrada é a Gold (T118: a calibração vem de
  `saida/backtest/`). Em qualquer recorte, soma das faixas, avisada na página como mais larga que a real; mês em que
  mais de 1% do p50 do recorte não tem p10/p90 (ou tem p10 = p50 = p90) fica sem faixa, em vez de largura zero.
O HTML é estável (mesma entrada → mesmo texto; a data de emissão é preenchida pelo navegador), com os dados
compactados (gzip + base64) dentro da página. Biblioteca de gráficos embutida (T97: abre sem internet) e bloco de
totais de conferência (`totais_relatorio`, T96).
Uso local: python -m src.serving.relatorio_executivo --pasta <pasta com os parquets> --saida relatorio_executivo.html
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.models.calibracao import razoes_total
from src.pipeline.laboratorio import ROTULO_SEM_LAB, unificar_rotulos_lab
from src.serving import (avisos, churn_segmento, glossario, layout_als, medidas, perda_progressiva,
                         resultado_relatorio, totais_relatorio, viz_als)
from src.serving.contrato import contrato
from src.serving.relatorio_executivo_js import JS
from src.serving.relatorio_texto import nota_churn, nota_perda_progressiva

ARQUIVO_HTML = "relatorio_executivo.html"
OBRIGATORIAS = ("forecast_consumo",)
OPCIONAIS = ("resumo_cliente", "pct_achieved", "alertas", "acompanhamento_diario", "cenarios",
             "churn_progressivo",   # T152: aderencia/churn_progressivo.parquet (als_60) ou als_fc_churn_progressivo
             *resultado_relatorio.TABELAS)   # T165: unidades, máquinas a reativar e KPIs (Etapa 2b do mensal)
COLUNAS_ENTRADA: dict[str, tuple[str, ...]] = {
    "forecast_consumo": ("nivel", "entidade_id", "entidade_nome", "segmento", "granularidade", "periodo", "realizado",
                         "prev_p10", "prev_p50", "prev_p90", "potencial", "data_corte", "versao_modelo"),
    "resumo_cliente": ("cliente_id", "cliente_nome", "segmento", "porte", "classe", "laboratorio_principal",
                       "potencial_12m", "alerta_tipo", "acao_sugerida", "explicacao", "data_corte"),
    "acompanhamento_diario": ("nivel", "entidade_id", "segmento", "periodo", "data_leitura", "dias_decorridos",
                              "dias_no_mes", "realizado_mes", "prev_p10", "prev_p50", "prev_p90", "esperado_ate_hoje",
                              "projecao_mes", "situacao"),
    "cenarios": ("nivel", "segmento", "horizonte_meses", "tipo_variacao", "variacao_pct", "consumo_base_p50",
                 "consumo_cenario_p50", "delta_amostras", "delta_faturamento"),
    "alertas": ("tipo", "nivel", "entidade_id", "cliente_id", "periodo"),
    "churn_progressivo": ("nivel", "segmento", "familia", "tipo_compartimento", *perda_progressiva.CAMPOS_JS.values(),
                          "base", "data_corte"),
    **resultado_relatorio.COLUNAS_ENTRADA,   # T165
}
MESES_HIST = 36          # meses de histórico no payload (mais o horizonte da previsão)
MANTER = "Manter acompanhamento"
SEM_LAB = ROTULO_SEM_LAB          # T119: um rótulo só, definido em src/pipeline/laboratorio.py
SEM_PAIS = "sem país"
CLASSES = glossario.CLASSES       # T136: os mesmos rótulos nos 4 relatórios
ALERTAS = glossario.ALERTAS
SEM_ALERTA = "Sem alerta"
PRIORIDADES = {"alta": "Alta", "media": "Média", "baixa": "Baixa", "inativo": "Inativo (12 meses sem amostra)",
               "manter": "Manter"}   # T113 (resumo_cliente.priorizar)
SITUACOES = ("abaixo", "dentro", "acima", "sem_previsao")
FILTROS = (("pais", "País"), ("lab", "Laboratório"), ("seg", "Segmento"), ("classe", "Classe do cliente (S360)"), ("porte", "Porte"),
           ("alerta", "Alerta"), ("pri", "Prioridade"), ("acao", "Ação sugerida"), ("cli", "Cliente"))


class EntradaInvalida(ValueError):
    """Tabela obrigatória ausente ou coluna do contrato faltando na entrada do relatório."""


# ---------------------------------------------------------------- leitura (função única: Gold ou parquet)
def sql_entrada(nome: str, tabela: str) -> str:
    """SQL que lê da Gold só o que o relatório usa (último corte; no forecast, níveis segmento e cliente, mensal)."""
    if nome in resultado_relatorio.TABELAS:   # T165
        return resultado_relatorio.sql_entrada(nome, tabela)
    if nome == "forecast_consumo":
        cols = ", ".join(COLUNAS_ENTRADA["forecast_consumo"] + ("cliente_id",))
        return (f"SELECT {cols} FROM {tabela} WHERE nivel IN ('segmento', 'cliente') AND granularidade = 'mes' "
                f"AND data_corte = (SELECT MAX(data_corte) FROM {tabela})")
    if nome in ("resumo_cliente", "cenarios", "pct_achieved", "churn_progressivo"):
        return f"SELECT * FROM {tabela} WHERE data_corte = (SELECT MAX(data_corte) FROM {tabela})"
    if nome == "acompanhamento_diario":
        return f"SELECT * FROM {tabela} WHERE data_leitura = (SELECT MAX(data_leitura) FROM {tabela})"
    return f"SELECT * FROM {tabela}"


def _filtrar(nome: str, df: pd.DataFrame) -> pd.DataFrame:
    """Mesmo recorte de `sql_entrada`, em pandas (parquet local ou saídas já na memória)."""
    if nome in resultado_relatorio.TABELAS:   # T165
        return resultado_relatorio.filtrar(nome, df)
    if nome == "forecast_consumo":
        df = df[df["nivel"].isin(["segmento", "cliente"])]
        if "granularidade" in df:
            df = df[df["granularidade"] == "mes"]
    col = {"forecast_consumo": "data_corte", "resumo_cliente": "data_corte", "cenarios": "data_corte",
           "pct_achieved": "data_corte", "acompanhamento_diario": "data_leitura",
           "churn_progressivo": "data_corte"}.get(nome)
    if col and col in df and len(df):
        d = pd.to_datetime(df[col])
        df = df[d == d.max()]
    if nome == "alertas" and len(df) and "periodo" in df:      # alerta aberto: o período mais recente de cada tipo
        p = pd.to_datetime(df["periodo"])
        df = df[p == p.groupby(df["tipo"]).transform("max")]
    return df.reset_index(drop=True)


def _calibracao_pasta(pasta: str | Path) -> pd.DataFrame | None:
    """Calibração do backtest (fora do contrato: só a faixa do total, T66): `<pasta>/backtest/` ou `<pasta>/`."""
    for arq in (Path(pasta) / "backtest" / "calibracao.parquet", Path(pasta) / "calibracao.parquet"):
        if arq.exists():
            return pd.read_parquet(arq)
    return None


def _cobertura_pasta(pasta: str | Path) -> pd.DataFrame | None:
    """Cobertura p10–p90 medida no backtest (fora do contrato; G5): `<pasta>/backtest/` ou `<pasta>/`. Dá a frase da
    faixa no "Como ler" (T128), em vez de um número fixo."""
    for arq in (Path(pasta) / "backtest" / "cobertura_calibrada.parquet", Path(pasta) / "cobertura_calibrada.parquet"):
        if arq.exists():
            return pd.read_parquet(arq)
    return None


def _completude_pasta(pasta: str | Path) -> pd.DataFrame | None:
    """Curva de completude da rodada (als_50, fora do contrato), para o aviso de sazonalidade só com meses maduros
    (T125, D43). Sem ela, todos os meses contam como maduros."""
    arq = Path(pasta) / "completude.parquet"
    return pd.read_parquet(arq) if arq.exists() else None


def ler_tabelas(spark=None, schema_gold: str | None = None, pasta: str | Path | None = None) -> dict[str, pd.DataFrame]:
    """Entradas do relatório. Com `spark` + `schema_gold`: Gold `<schema>.als_fc_<nome>` (opcionais ausentes ficam de
    fora) e a `calibracao` de `pasta/backtest/` (ou de `als_fc_calibracao`, se existir na Gold; T118). Só com `pasta`:
    parquets do contrato. Valida o contrato de entrada no fim."""
    out: dict[str, pd.DataFrame] = {}
    if spark is not None:
        from src.serving import gold
        schema = gold.validar_schema(schema_gold)
        for nome in (*OBRIGATORIAS, *OPCIONAIS):
            tabela = f"{schema}.{gold.nome_tabela(nome)}"
            if spark.catalog.tableExists(tabela):
                out[nome] = _filtrar(nome, spark.sql(sql_entrada(nome, tabela)).toPandas())
        cal = _calibracao_pasta(pasta) if pasta is not None else None
        if cal is None and spark.catalog.tableExists(tab_cal := f"{schema}.{gold.nome_tabela('calibracao')}"):
            cal = spark.sql(f"SELECT * FROM {tab_cal}").toPandas()
            if "data_corte" in cal and len(cal):
                d = pd.to_datetime(cal["data_corte"])
                cal = cal[d == d.max()].reset_index(drop=True)
        if cal is not None:      # T118: a faixa do total também na leitura pela Gold (o diário)
            out["calibracao"] = cal
        comp = _completude_pasta(pasta) if pasta is not None else None
        if comp is not None:     # T125
            out["completude"] = comp
        cob = _cobertura_pasta(pasta) if pasta is not None else None
        if cob is None and spark.catalog.tableExists(tab_cob := f"{schema}.{gold.nome_tabela('cobertura_calibrada')}"):
            cob = spark.sql(f"SELECT * FROM {tab_cob}").toPandas()
        if cob is not None:      # T128
            out["cobertura_calibrada"] = cob
    elif pasta is not None:
        for nome in (*OBRIGATORIAS, *OPCIONAIS):
            arq = Path(pasta) / contrato(nome).arquivo
            if not arq.exists():
                continue
            filtros = [("nivel", "in", ["segmento", "cliente"])] if nome == "forecast_consumo" else None
            out[nome] = _filtrar(nome, pd.read_parquet(arq, filters=filtros))
        cal = _calibracao_pasta(pasta)
        if cal is not None:
            out["calibracao"] = cal
        comp = _completude_pasta(pasta)
        if comp is not None:     # T125
            out["completude"] = comp
        cob = _cobertura_pasta(pasta)
        if cob is not None:      # T128
            out["cobertura_calibrada"] = cob
    else:
        raise ValueError("informe spark + schema_gold (Fabric) ou pasta (parquets do contrato)")
    validar_entrada(out)
    return out


def de_saidas(saidas: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Entradas a partir das saídas já na memória do notebook (mesmo recorte da leitura)."""
    t = {n: _filtrar(n, df) for n, df in saidas.items() if n in (*OBRIGATORIAS, *OPCIONAIS) and df is not None}
    for extra in ("calibracao", "completude", "cobertura_calibrada"):   # fora do contrato: faixa do total (T118),
        # meses maduros (T125, T128) e cobertura medida no backtest (T128)
        if saidas.get(extra) is not None:
            t[extra] = saidas[extra]
    validar_entrada(t)
    return t


def validar_entrada(tabelas: dict[str, pd.DataFrame]) -> None:
    """Contrato de entrada: `forecast_consumo` obrigatório; em toda tabela presente, as colunas que o relatório usa."""
    erros = [f"tabela obrigatória ausente: {n}" for n in OBRIGATORIAS if tabelas.get(n) is None]
    for nome, cols in COLUNAS_ENTRADA.items():
        df = tabelas.get(nome)
        if df is None:
            continue
        falta = [c for c in cols if c not in df.columns]
        if falta:
            erros.append(f"{nome}: colunas ausentes {falta}")
    if not erros and tabelas["forecast_consumo"].empty:
        erros.append("forecast_consumo: sem linhas nos níveis segmento e cliente")
    if erros:
        raise EntradaInvalida("; ".join(erros))


# ---------------------------------------------------------------- payload
def _f(v, nd: int = 1):
    """Número para o JSON: None quando vazio; inteiro quando nd=0."""
    if v is None or pd.isna(v):
        return None
    x = float(v)
    if not np.isfinite(x):
        return None
    return int(round(x)) if nd == 0 else round(x, nd)


def _col(s: pd.Series, nd: int = 1) -> list:
    return [_f(v, nd) for v in s.to_numpy()]


def _rotulo_lab(v) -> str:
    if v is None or pd.isna(v) or str(v) in ("", "sem_laboratorio"):
        return SEM_LAB
    s = str(v)
    return f"Lab {s}" if s.isdigit() else s


def rotulos_lab(rc: pd.DataFrame, ids) -> list[str]:
    """Rótulo do laboratório principal de cada cliente (rc indexado por cliente_id); o mesmo nos dois executivos."""
    labs = [_rotulo_lab(v) for v in rc["laboratorio_principal"].reindex(ids)] if "laboratorio_principal" in rc \
        else [SEM_LAB] * len(ids)
    if "laboratorio_principal_nome" in rc:     # T53: nome do laboratório no lugar do id
        labs = [str(n) if pd.notna(n) and str(n) else lab
                for n, lab in zip(rc["laboratorio_principal_nome"].reindex(ids), labs)]
    return unificar_rotulos_lab(labs)          # T119: variantes de caixa/acento viram uma opção só


def _dim(valores: pd.Series, ordem: list[str] | None = None) -> tuple[list[str], list[int]]:
    """Valores categóricos → (lista ordenada de rótulos, índice de cada linha)."""
    vals = valores.astype(str)
    rot = ordem if ordem is not None else sorted(vals.unique(), key=lambda x: x.lower())
    pos = {r: i for i, r in enumerate(rot)}
    return rot, [pos[v] for v in vals]


def _resumo(t: dict[str, pd.DataFrame], corte: pd.Timestamp) -> pd.DataFrame:
    rc = t.get("resumo_cliente")
    if rc is not None and len(rc):
        return rc
    from src.serving import resumo_cliente
    saidas = {k: t[k] for k in ("forecast_consumo", "pct_achieved", "alertas") if t.get(k) is not None}
    return resumo_cliente.montar(saidas, corte)


def _prioridade(rc: pd.DataFrame) -> pd.DataFrame:
    """Prioridade do resumo (T113); resumo de antes da T113 (sem as colunas) é priorizado aqui pela mesma regra."""
    cols = ["prioridade", "ordem_prioridade", "amostras_em_jogo"]
    if all(c in rc for c in cols):
        return rc[cols]
    if "acao_sugerida" not in rc:
        return pd.DataFrame({"prioridade": "manter", "ordem_prioridade": pd.NA, "amostras_em_jogo": 0.0}, index=rc.index)
    from src.serving import resumo_cliente
    return resumo_cliente.priorizar(rc.rename_axis("cliente_id").reset_index()).set_index("cliente_id")[cols]


def payload(t: dict[str, pd.DataFrame]) -> dict:
    """Dados do relatório num dicionário compacto (colunas em listas, categorias como índice)."""
    fc = t["forecast_consumo"].copy()
    fc["periodo"] = pd.to_datetime(fc["periodo"])
    corte = pd.to_datetime(fc["data_corte"]).max()
    ini = corte - pd.DateOffset(months=MESES_HIST)
    fc = fc[fc["periodo"] >= ini]
    meses = sorted(fc["periodo"].unique())
    im = {pd.Timestamp(m): i for i, m in enumerate(meses)}
    ic = next((i for i, m in enumerate(meses) if pd.Timestamp(m) >= corte), len(meses))
    versao = str(fc["versao_modelo"].iat[0]) if len(fc) else ""
    # T128: os 12 meses maduros da regra única (medidas.janela_12m), na mesma data de leitura do técnico
    ini12, fim12 = medidas.janela_12m(corte, t.get("completude"), medidas.leitura_da_rodada(
        corte, t.get("acompanhamento_diario")))
    j12 = [int(sum(pd.Timestamp(m) < ini12 for m in meses)), int(sum(pd.Timestamp(m) <= fim12 for m in meses))]

    seg_s = fc[fc["nivel"] == "segmento"]
    cli_s = fc[fc["nivel"] == "cliente"].copy()
    cli_s["entidade_id"] = cli_s["entidade_id"].astype(str)

    # clientes: atributos do resumo; números de volume recalculados da série (mesma base dos gráficos)
    rc = _resumo(t, corte).copy()
    rc["cliente_id"] = rc["cliente_id"].astype(str)
    rc = rc.drop_duplicates("cliente_id").set_index("cliente_id")
    base = cli_s.drop_duplicates("entidade_id").set_index("entidade_id")[["entidade_nome", "segmento"]]
    ids = sorted(set(rc.index) | set(base.index))
    cl = pd.DataFrame(index=pd.Index(ids, name="cliente_id"))
    cl["nome"] = rc["cliente_nome"].reindex(ids).fillna(base["entidade_nome"].reindex(ids)).fillna(pd.Series(ids, ids))
    cl["seg"] = rc["segmento"].reindex(ids).fillna(base["segmento"].reindex(ids)).fillna("sem_segmento")
    cl["lab"] = rotulos_lab(rc, ids)
    cl["pais"] = (rc["pais"].reindex(ids) if "pais" in rc else pd.Series(None, ids, dtype=object)).fillna(SEM_PAIS).astype(str)
    cl["classe"] = [CLASSES.get(str(v), str(v)) if pd.notna(v) else "—" for v in
                    (rc["classe"].reindex(ids) if "classe" in rc else pd.Series(None, ids))]
    cl["porte"] = (rc["porte"].reindex(ids) if "porte" in rc else pd.Series(None, ids)).fillna("sem porte").astype(str)
    cl["alerta"] = [ALERTAS.get(str(v), SEM_ALERTA) if pd.notna(v) else SEM_ALERTA for v in
                    (rc["alerta_tipo"].reindex(ids) if "alerta_tipo" in rc else pd.Series(None, ids))]
    cl["acao"] = (rc["acao_sugerida"].reindex(ids) if "acao_sugerida" in rc else pd.Series(None, ids)).fillna(MANTER)
    cl["expl"] = (rc["explicacao"].reindex(ids) if "explicacao" in rc else pd.Series(None, ids)).fillna("")
    cl["pot"] = pd.to_numeric(rc["potencial_12m"].reindex(ids), errors="coerce") if "potencial_12m" in rc else np.nan
    ch = churn_segmento.marcar(rc.reindex(ids))   # T151: mesmo cálculo do técnico, sobre o resumo
    cl["ch"] = ch["status"].map({k: i for i, k in enumerate(churn_segmento.CODIGOS)}).fillna(0).astype(int)
    cl["ch_perd"] = ch["perdidas"]
    cl["ch_ant"] = (pd.to_numeric(rc["realizado_12m_anterior"], errors="coerce").reindex(ids).fillna(0.0)
                    if "realizado_12m_anterior" in rc else 0.0)
    pr = _prioridade(rc)
    cl["pri"] = pr["prioridade"].reindex(ids).fillna("manter").map(PRIORIDADES)
    cl["ord"] = pr["ordem_prioridade"].reindex(ids)
    cl["jogo"] = pd.to_numeric(pr["amostras_em_jogo"].reindex(ids), errors="coerce")

    def janela(col: str, a: int, b: int, ref: pd.Timestamp = corte) -> pd.Series:   # soma por cliente, meses [a, b)
        lo, hi = ref + pd.DateOffset(months=a), ref + pd.DateOffset(months=b)            # relativos a `ref`
        w = cli_s[(cli_s["periodo"] >= lo) & (cli_s["periodo"] < hi)]
        return w.groupby("entidade_id")[col].sum(min_count=1).reindex(ids)

    cl["r12"] = janela("realizado", 0, 12, ini12).fillna(0.0)      # T128: 12 meses maduros
    cl["r12a"] = janela("realizado", -12, 0, ini12)
    cl["p3"] = janela("prev_p50", 0, 3)
    cl["aa3"] = janela("realizado", -12, -9)
    cl["p12"] = janela("prev_p50", 0, 12)
    cl = cl.reset_index().sort_values(["r12", "cliente_id"], ascending=[False, True]).reset_index(drop=True)
    pos_cli = {c: i for i, c in enumerate(cl["cliente_id"])}

    segs = sorted(set(cl["seg"]) | set(seg_s["segmento"].astype(str))
                  | perda_progressiva.segmentos(t.get("churn_progressivo")), key=lambda x: x.lower())   # T152
    dims: dict[str, list[str]] = {"seg": [glossario.segmento(s) for s in segs]}   # T136: "Sem segmento" no filtro
    cli_cols: dict[str, list] = {}
    for k in ("pais", "lab", "classe", "porte", "alerta", "pri", "acao"):
        ordem = None
        if k == "alerta":
            ordem = [v for v in (*ALERTAS.values(), SEM_ALERTA) if v in set(cl[k])]
        elif k == "pri":
            ordem = [v for v in PRIORIDADES.values() if v in set(cl[k])]
        dims[k], cli_cols[k] = _dim(cl[k], ordem)
    _, cli_cols["seg"] = _dim(cl["seg"], segs)
    cli = {"id": list(cl["cliente_id"]), "nome": [str(v) for v in cl["nome"]], **cli_cols,
           "r12": _col(cl["r12"], 0), "r12a": _col(cl["r12a"], 0), "p3": _col(cl["p3"]), "aa3": _col(cl["aa3"], 0),
           "p12": _col(cl["p12"]), "pot": _col(cl["pot"]), "expl": [str(v) for v in cl["expl"]],
           "ord": [None if pd.isna(v) else int(v) for v in cl["ord"]], "jogo": _col(cl["jogo"], 0),
           "ch": [int(v) for v in cl["ch"]], "ch_perd": _col(cl["ch_perd"], 0), "ch_ant": _col(cl["ch_ant"], 0)}

    def serie(df: pd.DataFrame, chave: str, pos: dict) -> dict:
        v = df[["realizado", "prev_p10", "prev_p50", "prev_p90", "potencial"]]
        df = df[v.fillna(0).abs().sum(axis=1) > 0]
        # T118: p10 = p50 = p90 com p50 > 0 não é faixa (modelo sem quantis naquele horizonte): vai como null
        sem_q = (df["prev_p50"] > 0) & (df["prev_p10"] == df["prev_p50"]) & (df["prev_p90"] == df["prev_p50"])
        return {chave: [pos[x] for x in df["_k"]], "m": [im[pd.Timestamp(p)] for p in df["periodo"]],
                "r": _col(df["realizado"], 0), "p10": _col(df["prev_p10"].mask(sem_q)), "p50": _col(df["prev_p50"]),
                "p90": _col(df["prev_p90"].mask(sem_q)), "pot": _col(df["potencial"])}

    pos_seg = {s: i for i, s in enumerate(segs)}
    ss = serie(seg_s.assign(_k=seg_s["segmento"].astype(str)).sort_values(["_k", "periodo"]), "s", pos_seg)
    sc = serie(cli_s.assign(_k=cli_s["entidade_id"]).sort_values(["_k", "periodo"]), "c", pos_cli)

    out = {"corte": f"{corte:%Y-%m-%d}", "ic": ic, "j12": j12, "cmp3": medidas.comparacao_3m(versao),
           "rot3": medidas.ROTULO_3M, "versao": versao, "meses": [f"{pd.Timestamp(m):%Y-%m-%d}" for m in meses],
           "dims": dims, "cli": cli, "ss": ss, "sc": sc, "churn": _churn_meta(),
           "filtros": [{"key": k, "label": r} for k, r in FILTROS if k == "cli" or len(dims[k]) > 1],
           "manter": MANTER, "sem_alerta": SEM_ALERTA, "pri_alta": PRIORIDADES["alta"],
           "pri_com": [PRIORIDADES[k] for k in ("alta", "media", "baixa")], "inativo": PRIORIDADES["inativo"]}
    fx = faixa_total(t.get("calibracao"))
    if fx:
        out["faixa_total"] = fx
    dia = _diario(t.get("acompanhamento_diario"), pos_seg, pos_cli)
    if dia:
        out["dia"] = dia
    cen = _cenarios(t.get("cenarios"))
    if cen:
        out["cen"] = cen
    out.update(resultado_relatorio.payload(t, pos_cli, pos_seg))   # T165: kr, uni, mr
    if "uni" in out:   # filtro Unidade logo depois do Cliente
        out["filtros"].append({"key": "uni", "label": "Unidade (cliente do S360)"})
    pp = perda_progressiva.payload(t.get("churn_progressivo"), pos_seg)   # T152: só o filtro de segmento se aplica
    if pp:
        out["pp"] = {**pp, "nota": nota_perda_progressiva() + " Só o filtro de segmento muda esta tabela: ela vem "
                                   "somada por segmento, sem o cliente."}
    return out


def _churn_meta() -> dict:
    """T151: códigos de `cli.ch`, rótulos do glossário e a nota da tabela (só a regra: os números seguem os filtros)."""
    return {"codigos": {k: i for i, k in enumerate(churn_segmento.CODIGOS) if k}, "rotulos": churn_segmento.ROTULOS_JS,
            "nota": nota_churn()}


def faixa_total(cal: pd.DataFrame | None) -> list[list[float]] | None:
    """Razões [[q_lo, q_hi], ...] calibradas no total por horizonte (item i = i-ésimo mês previsto; T132), ou None.
    Tabela antiga (horizonte 0) dá um item só, que o JS usa em todos os meses."""
    q = razoes_total(cal)
    return None if q is None else [[round(float(lo), 4), round(float(hi), 4)] for lo, hi in q]


def _diario(d: pd.DataFrame | None, pos_seg: dict, pos_cli: dict) -> dict | None:
    if d is None or d.empty:
        return None
    tot = d[d["nivel"] == "total"]
    ref = tot.iloc[0] if len(tot) else d.iloc[0]

    def linhas(df: pd.DataFrame, chave: str, pos: dict, col: str) -> dict:
        df = df[df[col].astype(str).isin(pos)]
        return {chave: [pos[str(x)] for x in df[col]], "r": _col(df["realizado_mes"], 0), "p10": _col(df["prev_p10"]),
                "p50": _col(df["prev_p50"]), "p90": _col(df["prev_p90"]), "esp": _col(df["esperado_ate_hoje"]),
                "proj": _col(df["projecao_mes"]),
                "sit": [SITUACOES.index(s) if s in SITUACOES else 3 for s in df["situacao"].astype(str)]}

    out = {"periodo": f"{pd.Timestamp(ref['periodo']):%Y-%m-%d}", "leitura": f"{pd.Timestamp(ref['data_leitura']):%Y-%m-%d}",
           "dias": int(ref["dias_decorridos"]), "ndias": int(ref["dias_no_mes"]),
           "seg": linhas(d[d["nivel"] == "segmento"], "s", pos_seg, "entidade_id"),
           "cli": linhas(d[d["nivel"] == "cliente"], "c", pos_cli, "entidade_id")}
    if len(tot):
        out["tot"] = linhas(tot.assign(_t="t"), "t", {"t": 0}, "_t")
    # T121: projeção acima do teto de sanidade sai vazia no diário; o cartão mostra "aguardar" em vez de 0
    proj = tot["projecao_mes"] if len(tot) else d["projecao_mes"]
    if proj.isna().all() and float(d["realizado_mes"].sum()) > 0:
        out["semproj"] = True
    return out


def _cenarios(c: pd.DataFrame | None) -> list | None:
    if c is None or c.empty:
        return None
    c = c.sort_values(["nivel", "segmento", "horizonte_meses", "tipo_variacao", "variacao_pct"])
    return [[glossario.segmento(r.segmento), int(r.horizonte_meses), str(r.tipo_variacao), _f(r.variacao_pct, 3), _f(r.consumo_base_p50),
             _f(r.consumo_cenario_p50), _f(r.delta_amostras), _f(r.delta_faturamento, 0)] for r in c.itertuples()]


def _b64gz(obj) -> str:
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return base64.b64encode(gzip.compress(txt.encode("utf-8"), compresslevel=9, mtime=0)).decode()


# ---------------------------------------------------------------- página
def _bloco(pid: str, titulo: str, nota: str = "", seg: str = "", altura: int = 340, scroll: bool = False) -> str:
    sub = f'<p class="chart-sub" id="{pid}-nota">{layout_als.esc(nota)}</p>'
    plot = f'<div class="plot" id="{pid}" style="min-height:{altura}px"></div>'
    return (f'<figure class="chart-block"><div class="chart-head"><figcaption>{layout_als.esc(titulo)}</figcaption>'
            f'<div class="head-controls">{seg}</div></div>{sub}'
            + (f'<div class="plot-scroll">{plot}</div>' if scroll else plot) + "</figure>")


def _seg(chave: str, opcoes: list[tuple[str, str]]) -> str:
    return (f'<div class="seg" data-seg="{chave}">' + "".join(
        f'<button type="button" data-v="{v}">{layout_als.esc(r)}</button>' for v, r in opcoes) + "</div>")


def aviso_sazonal(t: dict[str, pd.DataFrame]) -> str | None:
    """T125: o mesmo aviso do técnico (`relatorio_texto.aviso_sazonal`), no total (soma dos segmentos), com a média
    só dos meses maduros (curva `completude`, lida na data da leitura diária ou no corte). None sem desvio."""
    from src.serving.relatorio import _maduros
    from src.serving.relatorio_texto import aviso_sazonal as _texto
    fc = t["forecast_consumo"]
    seg = fc[fc["nivel"] == "segmento"]
    if "granularidade" in seg:
        seg = seg[seg["granularidade"] == "mes"]
    if seg.empty:
        return None
    corte = pd.to_datetime(fc["data_corte"]).max()
    tot = seg.assign(periodo=pd.to_datetime(seg["periodo"])).groupby("periodo")[["realizado", "prev_p50"]].sum(
        min_count=1)
    hoje = medidas.leitura_da_rodada(corte, t.get("acompanhamento_diario"))   # T128: regra única
    hm, _ = _maduros(tot[tot.index < corte], t.get("completude"), hoje)
    saz = avisos.meses_fora_do_padrao(hm["realizado"], tot.loc[tot.index >= corte, "prev_p50"])
    txt = _texto({"sazonal": saz})
    return txt.replace("**", "") if txt else None


def html(tabelas: dict[str, pd.DataFrame], fonte: str = "") -> str:
    """Página completa e estável do relatório executivo a partir das tabelas de entrada."""
    validar_entrada(tabelas)
    p = payload(tabelas)
    corte = pd.Timestamp(p["corte"])
    mes = _mes_ano(corte)
    saz = aviso_sazonal(tabelas)
    secoes = [
        f"<header class='top'><div class='eyebrow'>ALS OilModel · consumo de amostras</div>"
        f"<h1>Previsão de consumo de amostras · {mes}</h1>"
        f"<p class='muted'>Rodada mensal com corte em {corte:%d/%m/%Y}. Use os filtros para ver um laboratório, um "
        f"segmento, um grupo de clientes ou um cliente; todos os números e gráficos se ajustam.</p></header>",
        "<div class='filter-bar'><div class='filter-head'><h3>Filtros</h3><div class='filter-actions'>"
        "<button type='button' class='btn btn-sm' id='btn-limpar'>Limpar todos</button></div></div>"
        "<div class='filter-grid' id='filter-grid'></div><div class='notice' id='aviso-fonte' hidden></div></div>",
        "<div id='loading'>Carregando dados…</div>",
        "<section id='sec-geral' hidden><h2>Visão geral</h2>"
        "<div class='purpose'><b>Como ler.</b> <b>Previsão</b> é o cenário provável dos próximos meses. A "
        f"<b>{glossario.FAIXA}</b> vai do cenário baixo ao alto: "
        f"{layout_als.esc(medidas.frase_cobertura(tabelas.get('cobertura_calibrada')))}. <b>Realizado</b> são as "
        "amostras coletadas nos últimos 12 meses já lançados (o mês que ainda está chegando fica fora). "
        f"<b>{glossario.PCT_POTENCIAL}</b> é o realizado dividido pelo que a frota comportaria se o cliente coletasse "
        "como os melhores clientes parecidos. "
        f"{layout_als.esc(_como_comparar(p['cmp3']))}</div>"
        + (f"<div class='notice'>{layout_als.esc(saz)} Vale para o total, sem filtro.</div>" if saz else "")
        + "<div class='kpi-row' id='kpis'></div>"
        + _bloco("g-serie", "Consumo mensal: realizado e previsão", "", _seg("serie", [("mes", "Mês"), ("tri", "Trimestre")]),
                 360) + "</section>",
    ]
    if "kr" in p:   # T165: KPIs de resultado (não mudam com os filtros)
        secoes.append("<section id='sec-kr' hidden><h2>Resultado: indicadores para acompanhar</h2>"
                      "<p class='chart-sub' id='kr-nota'></p><div class='kpi-row' id='kpis-kr'></div></section>")
    if "dia" in p:
        secoes.append("<section id='sec-mes' hidden><h2>Mês corrente</h2><div class='kpi-row' id='kpis-dia'></div>"
                      + _bloco("g-dia", "Ritmo do mês por segmento", "", "", 320) + "</section>")
    secoes += [
        "<section id='sec-seg' hidden><h2>Segmentos e laboratórios</h2>"
        + _bloco("g-seg", "Por segmento", "", _seg("seg", [("amostras", "Amostras"), ("pa", PCT)]))
        + _bloco("g-lab", "Por laboratório", "", _seg("lab", [("amostras", "Amostras"), ("pa", PCT)]))
        + _bloco("g-churn", f"Clientes perdidos e em risco alto por segmento", "", "", 120, scroll=False)
        + _bloco("g-heat", "Consumo por mês", "", _seg("heat", [("seg", "Segmento"), ("lab", "Laboratório"),
                                                                 ("cli", "Cliente")]), 420) + "</section>",
        "<section id='sec-pot' hidden><h2>Potencial da frota</h2>"
        + _bloco("g-faixas", f"Clientes por {glossario.PCT_POTENCIAL}", "", "", 300)
        + _bloco("g-naocap", "Clientes com mais potencial não capturado", "", "", 420) + "</section>",
        "<section id='sec-cli' hidden><h2>Clientes para agir</h2>"
        + _bloco("g-acoes", "Ações sugeridas", "", "", 300)
        + "<figure class='chart-block'><div class='chart-head'><figcaption>Lista de clientes</figcaption>"
          "<div class='head-controls'>" + _seg("lista", [("pri", "Prioritários"), ("acao", "Com ação sugerida"),
                                                      ("todos", "Todos")])
        + "</div></div><p class='chart-sub' id='lista-nota'></p><div class='scroll' id='lista'></div></figure></section>",
    ]
    if "uni" in p:   # T165
        secoes.append("<section id='sec-uni' hidden><h2>Unidades do cliente</h2><div class='kpi-row' id='kpis-uni'></div>"
                      "<figure class='chart-block'><div class='chart-head'><figcaption>Unidades</figcaption>"
                      "<div class='head-controls'>" + _seg("uni", [("alerta", "Com alerta"), ("multi", "Clientes com várias unidades"),
                                                              ("todas", "Todas")])
                      + "</div></div><p class='chart-sub' id='uni-nota'></p><div class='scroll' id='uni-lista'></div></figure></section>")
    if "mr" in p:   # T165
        secoes.append("<section id='sec-mr' hidden><h2>Máquinas a reativar</h2><div class='kpi-row' id='kpis-mr'></div>"
                      "<figure class='chart-block'><div class='chart-head'><figcaption>Onde estão</figcaption>"
                      "<div class='head-controls'>" + _seg("mr", [("cli", "Cliente"), ("uni", "Unidade"), ("seg", "Segmento")])
                      + "</div></div><p class='chart-sub' id='mr-nota'></p><div class='scroll' id='mr-lista'></div></figure></section>")
    if "pp" in p:   # T152
        secoes.append(f"<section id='sec-pp' hidden><h2>{glossario.PERDA_PROGRESSIVA.capitalize()}: família, "
                      "equipamento e compartimento</h2>"
                      + _bloco("g-pp", "Onde o cliente está deixando de coletar", "",
                               _seg("pp", [("fam", "Família"), ("comp", "Compartimento"), ("seg", "Segmento")]),
                               120) + "</section>")
    if "cen" in p:
        secoes.append("<section id='sec-cen' hidden><h2>E se? Cenários</h2>"
                      + _bloco("g-cen", "Efeito de variações da frota e das coletas", "",
                               _seg("cen", [("3", "3 meses"), ("6", "6 meses"), ("12", "12 meses")]), 340) + "</section>")
    secoes.append("<footer>Fonte: <code>" + layout_als.esc(fonte or "tabelas als_fc_*") + "</code> · versão "
                  f"<code>{layout_als.esc(p['versao'].split('+')[-1])}</code>"
                  " · laboratório = laboratório principal do cliente (o que mais processou amostras dele em 12 meses)."
                  "</footer>")
    meta = {"corte": p["corte"]}
    scripts = (f'<script id="payload" type="text/plain">{_b64gz(p)}</script>'
               f'<script id="report-meta" type="application/json">{json.dumps(meta)}</script>'
               + viz_als.JS_BASE + f"<script>{JS}</script>")
    capa = ("<div class='pc-meta'><div><span class='k'>Emitido em</span><span id='pc-date'></span></div>"
            "<div><span class='k'>Filtros</span><span id='pc-filters'></span></div></div>")
    return layout_als.pagina(f"Previsão de consumo · {mes}", "".join(secoes), eyebrow="ALS OilModel · relatório executivo",
                             head=viz_als.head() + totais_relatorio.tag(totais_relatorio.consumo(
                                 tabelas.get("forecast_consumo"), tabelas.get("acompanhamento_diario"))), scripts=scripts, capa_meta=capa)


PCT = glossario.ROTULOS_JS["pct_pot"]     # rótulo curto (botões e colunas)


def _como_comparar(modo: str) -> str:
    """T128: a mesma comparação da previsão de 3 meses do técnico (medidas.comparacao_3m)."""
    if modo == "ritmo":
        return ("A previsão do total não muda de um mês para o outro, por isso os 3 próximos meses são comparados com "
                "o ritmo recente (média mensal dos últimos 12 meses × 3), não com o ano anterior. O realizado de 12 meses "
                "é comparado com os 12 meses anteriores.")
    if modo == "igual":
        return ("A previsão repete o mesmo período do ano anterior. O realizado de 12 meses é comparado com os 12 "
                "meses anteriores.")
    return ("A previsão de 3 meses é comparada com o mesmo período do ano anterior; o realizado de 12 meses, com os 12 "
            "meses anteriores.")


def _mes_ano(d: pd.Timestamp) -> str:
    return f"{('jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez')[d.month - 1]}/{d.year}"


def gerar(destino: str | Path, spark=None, schema_gold: str | None = None, pasta: str | Path | None = None,
          tabelas: dict[str, pd.DataFrame] | None = None) -> Path:
    """Lê as entradas (ou usa `tabelas`) e grava o HTML em `destino` (no Fabric: Files/als_oilmodel/saida/)."""
    if tabelas is None:
        tabelas = ler_tabelas(spark=spark, schema_gold=schema_gold, pasta=pasta)
        fonte = f"Gold {schema_gold}.als_fc_*" if spark is not None else "parquets do contrato (als_fc_*)"
    else:
        fonte = "saídas da rodada (Files/als_oilmodel/saida/)"
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html(tabelas, fonte), encoding="utf-8")
    return destino


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser(description="Relatório executivo (com filtros) a partir dos parquets do contrato")
    ap.add_argument("--pasta", required=True, help="pasta com os parquets do contrato (ex.: data/serving)")
    ap.add_argument("--saida", default=ARQUIVO_HTML)
    a = ap.parse_args(argv)
    out = gerar(a.saida, pasta=a.pasta)
    print(out)
    return out


if __name__ == "__main__":
    main()
