"""T30: pré-consultas e saídas dos notebooks de desenvolvimento (notebooks/50_dev), lakehouse por parâmetro.

Fase 5b (docs_fabric/09 §0): lê o lakehouse escolhido (padrão `LakehouseOel`) só com SELECT, monta as entradas
como temp views `v_als_src_*` / `v_als_amostras_mes` e as saídas do contrato da T28 (`v_als_*` + parquet em
`Files/als_oilmodel/saida/`). Nada de tabela permanente nem escrita em /Tables/.

Forecast: por nível, o modelo vencedor do backtest (`src.pipeline.backtest_fabric`, notebook als_52, T41/T43) com
a faixa calibrada; sem backtest, o ingênuo sazonal com intervalo pelos resíduos sazonais da própria série. O nível
equipamento só leva equipamento ativo (coleta nos 12 meses) e 13 meses de histórico (T43). Potencial = benchmark de
similares da T16 (`src.models.potencial`) sobre a frota ativa, com a família do equipamento do S360
(`familia_equipamento_id`; sem ela, família única `todas`). Alertas: queda > 20% e `sem_envio` (mês ≤ 1 amostra)
separados, com base mínima (T45). Churn e vendas ficam de fora (RN-06 com horímetro e KPI 2).
Pandas puro (sem Spark) para rodar igual local e no Fabric e ser testado sem acesso aos dados.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest.comparacao import SEM_SEGMENTO, rotular_segmento
from src.backtest.snapshot import versao_dados
from src.features.alertas import CONFIRMAR_MESES, alertar_queda, confirmar_queda
from src.features.base import ParametrosBase, mapa_zoho, mapear_s360
from src.features.regras import inicio_mes
from src.models import cenarios, churn, hierarquia
from src.models.potencial import ParametrosPotencial, potencial_intervalo, taxas_cliente
from src.pipeline import acompanhamento, backtest_fabric
from src.pipeline.segmento import ParametrosSegmento, segmento_final
from src.pipeline.laboratorio import (atributos_cliente, completar_laboratorio, fontes_laboratorio,  # noqa: F401
                                    mapa_entidade, mix_laboratorio, tabela_laboratorios)
from src.pipeline.views import criar_view, tipos_spark  # noqa: F401  (usados como dev.criar_view nos notebooks)
from src.serving import resumo_cliente
from src.serving.contrato import CONTRATOS, aprovado, validar

LAKEHOUSE_PADRAO = "LakehouseOel"
# S360 só existe em bronze_s360 no LakehouseOel (T14); Zoho e Protheus estão em silver_*.
SCHEMAS_PADRAO = {"s360": "bronze_s360", "zoho": "silver_zoho"}
MODELO = "ingenuo_sazonal_dev"
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
N_BOOT = 200          # reamostras do benchmark para potencial_p10/p90 (mesmo valor da T29)
JANELA_POTENCIAL = 12  # meses: frota ativa e realizado (T05, D6)
HIST_EQUIP = 13        # meses de histórico do nível equipamento no forecast_consumo (T43: volume do semântico)
BASE_MIN_ALERTA = 50.0  # amostras no mês base para alertar queda (T45: tira ruído de cliente pequeno)

# Temp views de entrada: só projeção das colunas usadas, sem filtro (o lakehouse de origem não é tocado).
FONTES = {
    "v_als_src_amostra": ("s360", "amostra",
                          "id, cliente_id, compartimento_id, laboratorio_id, operacao_id, data_coleta, "
                          "data_entrada_laboratorio, excluido"),
    "v_als_src_compartimento": ("s360", "compartimento", "id, equipamento_id"),
    "v_als_src_equipamento": ("s360", "equipamento", "id, familia_equipamento_id"),
    "v_als_src_cliente": ("s360", "cliente", "id AS cliente_id, TRIM(id_cigam) AS id_cigam, "
                                              "TRIM(codigo_legado) AS codigo_legado, CAST(ativo AS INT) AS ativo, "
                                              "operacao_id, currency, "
                                              "COALESCE(NULLIF(TRIM(razao_social), ''), NULLIF(TRIM(nome), '')) "
                                              "AS nome_s360"),   # T137: nome do S360 só para o cliente sem ponte
    # país do laboratório pelo operacao_id (T52/T53; o time_zone não serve)
    "v_als_src_laboratorio": ("s360", "laboratorio", "id, nome, operacao_id"),
    "v_als_src_zoho_accounts": ("zoho", "accounts", "zoho_id, cnpj, erp_id, conta, razao_social, segmento"),
}


def resolver_lakehouse(valor: str | None = None) -> str:
    """Parâmetro do notebook > ALS_LAKEHOUSE > LakehouseOel. Só identificador simples (vai para o SQL)."""
    lh = (valor or os.environ.get("ALS_LAKEHOUSE") or LAKEHOUSE_PADRAO).strip()
    if not _IDENT.match(lh):
        raise ValueError(f"nome de lakehouse inválido: {lh!r}")
    return lh


def qualificar(lakehouse: str, schema: str, tabela: str) -> str:
    for parte in (lakehouse, schema, tabela):
        if not _IDENT.match(parte):
            raise ValueError(f"identificador inválido: {parte!r}")
    return f"`{lakehouse}`.{schema}.{tabela}"


def sql_fontes(lakehouse: str, schemas: dict[str, str] | None = None) -> dict[str, str]:
    """temp view → SELECT no lakehouse de origem."""
    sch = {**SCHEMAS_PADRAO, **(schemas or {})}
    return {v: f"SELECT {cols} FROM {qualificar(lakehouse, sch[fonte], tab)}"
            for v, (fonte, tab, cols) in FONTES.items()}


def janela(data_corte: str | pd.Timestamp | None = None, meses: int = 36) -> tuple[pd.Timestamp, pd.Timestamp]:
    """(início do histórico, data de corte). Corte = 1º dia do mês corrente (ou do informado); histórico < corte."""
    corte = inicio_mes(pd.Timestamp(data_corte) if data_corte else pd.Timestamp.now().normalize())
    return corte - pd.DateOffset(months=meses), corte


def sql_amostras_mes(desde: pd.Timestamp, corte: pd.Timestamp, p: ParametrosBase = ParametrosBase()) -> str:
    """Amostras por cliente S360 × equipamento × laboratório × mês sobre as temp views; mesmas regras de data e
    exclusão da T14, sem avulsas (D9). Laboratório e operação (país) só abrem a contagem (mesmo total por
    cliente × mês)."""
    lim = corte.strftime("%Y-%m-%d")
    plaus = "{c} >= '" + p.data_min + "' AND {c} < '" + lim + "'"
    data = (f"CASE WHEN {plaus.format(c='a.data_coleta')} THEN a.data_coleta "
            f"WHEN {plaus.format(c='a.data_entrada_laboratorio')} THEN a.data_entrada_laboratorio END")
    return f"""
        SELECT a.cliente_id, e.id AS equipamento_id, e.familia_equipamento_id AS familia,
               a.laboratorio_id AS laboratorio, a.operacao_id AS operacao, YEAR({data}) AS ano, MONTH({data}) AS mes,
               COUNT(DISTINCT a.id) AS amostras
        FROM v_als_src_amostra a
        JOIN v_als_src_compartimento c ON c.id = a.compartimento_id
        JOIN v_als_src_equipamento e ON e.id = c.equipamento_id
        WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND ({data}) >= '{desde.strftime("%Y-%m-%d")}'
        GROUP BY a.cliente_id, e.id, e.familia_equipamento_id, a.laboratorio_id, a.operacao_id, YEAR({data}),
                 MONTH({data})"""


# ---------------------------------------------------------------- séries
def _nomes_s360(clientes: pd.DataFrame) -> pd.Series:
    """T137: `s360:<cliente_id>` → razão social (ou nome) do S360; vazio fica de fora. Sem a coluna, vazio."""
    if "nome_s360" not in clientes:
        return pd.Series(dtype=object)
    c = pd.DataFrame({"k": "s360:" + pd.to_numeric(clientes["cliente_id"]).astype("int64").astype(str),
                      "nome": clientes["nome_s360"].astype("string").str.strip().replace("", pd.NA)})
    return c.dropna(subset=["nome"]).drop_duplicates("k").set_index("k")["nome"].astype(object)


ARQ_SEGMENTO_FONTES = "entrada/segmento_fontes"            # .parquet ou .csv: entidade, origem, segmento
ARQ_SEGMENTO_S360 = "saida/segmento_alinhamento/alinhamento.parquet"   # T142: segmento_s360 por entidade


def ligado(valor) -> bool:
    """Parâmetro de notebook "1"/"true"/"sim" (texto, como o job injeta)."""
    return str(valor).strip().lower() in ("1", "true", "sim")


def fontes_segmento(pasta_als: Path) -> pd.DataFrame | None:
    """T50: fontes extras do segmento em `Files/als_oilmodel/` (só leitura; sem os arquivos, None = só o Zoho).

    - `entrada/segmento_fontes.parquet|csv` [entidade, origem, segmento], origem em outro_campo_zoho | planilha |
      s360 (ex.: a planilha Customer Status já com a entidade, carregada à mão; nunca versionada);
    - `saida/segmento_alinhamento/alinhamento.parquet` (T142, notebook als_58): `segmento_s360` vira origem `s360`."""
    pasta_als = Path(pasta_als)
    partes = []
    for ext in (".parquet", ".csv"):
        arq = pasta_als / (ARQ_SEGMENTO_FONTES + ext)
        if arq.is_file():
            f = pd.read_parquet(arq) if ext == ".parquet" else pd.read_csv(arq, dtype=str)
            falta = {"entidade", "origem", "segmento"} - set(f.columns)
            if falta:
                raise ValueError(f"{arq.name}: faltam as colunas {sorted(falta)}")
            partes.append(f[["entidade", "origem", "segmento"]])
            break
    arq = pasta_als / ARQ_SEGMENTO_S360
    if arq.is_file():
        s = pd.read_parquet(arq, columns=["entidade", "segmento_s360"]).dropna(subset=["segmento_s360"])
        partes.append(s.rename(columns={"segmento_s360": "segmento"}).assign(origem="s360"))
    if not partes:
        return None
    out = pd.concat(partes, ignore_index=True).astype({"entidade": str, "origem": str})
    return out[out["origem"].isin(("outro_campo_zoho", "planilha", "s360"))].reset_index(drop=True)


def frota_ativa(a: pd.DataFrame, corte: pd.Timestamp, meses: int = JANELA_POTENCIAL) -> pd.DataFrame:
    """[entidade, familia, n_equip]: equipamentos com coleta nos `meses` meses antes do corte, por cliente e família
    (entrada da inferência pela frota, T50). `a` = amostras com `cliente` (entidade), `equipamento_id`, `familia`."""
    if "familia" not in a or a.empty:
        return pd.DataFrame(columns=["entidade", "familia", "n_equip"])
    j = a[(a["periodo"] >= corte - pd.DateOffset(months=meses)) & (a["amostras"] > 0)].dropna(subset=["familia"])
    j = j.assign(familia=pd.to_numeric(j["familia"]).astype("int64").astype(str))
    return (j.groupby(["cliente", "familia"])["equipamento_id"].nunique().rename("n_equip").reset_index()
            .rename(columns={"cliente": "entidade"}))


def series_mensais(amostras_mes: pd.DataFrame, clientes: pd.DataFrame, accounts: pd.DataFrame,
                   desde: pd.Timestamp, corte: pd.Timestamp, segmentos: pd.DataFrame | None = None,
                   grupos: pd.DataFrame | None = None, p_seg: ParametrosSegmento = ParametrosSegmento(),
                   lista_segmentos: set[str] | None = None) -> pd.DataFrame:
    """[nivel, entidade_id, entidade_nome, cliente_id, segmento, periodo, y, segmento_origem] mensal contínuo (zeros)
    de max(desde, 1ª coleta da entidade) até o mês anterior ao corte, nos níveis segmento, cliente e equipamento.
    Cliente = entidade da ponte S360 → Zoho da T14 (raiz do CNPJ quando há).
    Segmento (T50, `segmento.segmento_final`): Zoho, depois `segmentos` [entidade, origem, segmento] na ordem
    outro_campo_zoho → planilha → s360, depois grupo (`grupos`) e frota só se ligados em `p_seg`; o resto fica
    `sem_segmento`. `segmento_origem` diz de onde veio (vazio no nível segmento). Nenhuma fonte é alterada."""
    z = mapa_zoho(accounts)
    mapa = mapa_entidade(clientes, z)
    nome = z.dropna(subset=["nome"]).groupby("entidade")["nome"].agg(lambda s: s.value_counts().idxmax())

    a = amostras_mes.dropna(subset=["ano", "mes"]).copy()
    a["periodo"] = pd.to_datetime(dict(year=a["ano"].astype(int), month=a["mes"].astype(int), day=1))
    a = a[(a["periodo"] >= desde) & (a["periodo"] < corte)]
    a["cliente"] = pd.to_numeric(a["cliente_id"]).astype("int64").map(mapa)
    a = a.dropna(subset=["cliente"])
    a["equipamento_id"] = a["equipamento_id"].astype("int64").astype(str)
    familia = None
    if "familia" in a:
        f = a.dropna(subset=["familia"])
        familia = (f.groupby(["equipamento_id", "familia"])["amostras"].sum().reset_index()
                   .sort_values("amostras").drop_duplicates("equipamento_id", keep="last")
                   .set_index("equipamento_id")["familia"].astype("int64").astype(str))
    dono = (a.groupby(["equipamento_id", "cliente"])["amostras"].sum().reset_index()
            .sort_values(["amostras", "cliente"], ascending=[False, True]).drop_duplicates("equipamento_id")
            .set_index("equipamento_id")["cliente"])
    frota = frota_ativa(a, corte) if p_seg.usar_inferido else None
    final = segmento_final(pd.Series(a["cliente"].unique()), accounts, segmentos, lista=lista_segmentos,
                           grupos=grupos, frota=frota, p=p_seg).set_index("entidade")

    meses = pd.date_range(max(desde, a["periodo"].min()) if len(a) else desde, corte - pd.DateOffset(months=1),
                          freq="MS")
    partes = []
    for nivel, chave in (("cliente", "cliente"), ("equipamento", "equipamento_id")):
        g = a.groupby([chave, "periodo"], as_index=False)["amostras"].sum().rename(columns={chave: "entidade_id"})
        primeiro = g.groupby("entidade_id")["periodo"].min()
        grade = pd.MultiIndex.from_product([primeiro.index, meses], names=["entidade_id", "periodo"]).to_frame(False)
        grade = grade[grade["periodo"] >= grade["entidade_id"].map(primeiro)]
        s = grade.merge(g, on=["entidade_id", "periodo"], how="left").fillna({"amostras": 0})
        s["cliente_id"] = s["entidade_id"] if nivel == "cliente" else s["entidade_id"].map(dono)
        s["nivel"] = nivel
        partes.append(s)
    s = pd.concat(partes, ignore_index=True).rename(columns={"amostras": "y"})
    s["segmento"] = rotular_segmento(s["cliente_id"].map(final["segmento"]))
    s["segmento_origem"] = s["cliente_id"].map(final["segmento_origem"]).fillna(SEM_SEGMENTO)
    s.loc[s["segmento"] == SEM_SEGMENTO, "segmento_origem"] = SEM_SEGMENTO
    # T137: cliente sem ponte (`s360:<id>`) sem nome do Zoho usa o nome do S360; a chave continua o ID
    s["entidade_nome"] = np.where(s["nivel"] == "cliente",
                                  s["cliente_id"].map(nome).fillna(s["cliente_id"].map(_nomes_s360(clientes)))
                                  .fillna(s["cliente_id"]),
                                  "equip " + s["entidade_id"].astype(str))
    porseg = (s[s["nivel"] == "cliente"].groupby(["segmento", "periodo"], as_index=False)["y"].sum()
              .assign(nivel="segmento", entidade_id=lambda x: x["segmento"], entidade_nome=lambda x: x["segmento"]))
    cols = ["nivel", "entidade_id", "entidade_nome", "segmento", "periodo", "y"]
    out = pd.concat([porseg[cols], s[cols]], ignore_index=True)
    out["y"] = out["y"].astype(float)
    out["entidade_id"] = out["entidade_id"].astype(str)
    out["entidade_nome"] = out["entidade_nome"].astype(str)
    cli = [None] * len(porseg) + [None if pd.isna(v) else str(v) for v in s["cliente_id"]]
    out.insert(3, "cliente_id", pd.Series(cli, dtype=object))
    out["segmento_origem"] = pd.Series([None] * len(porseg) + list(s["segmento_origem"]), dtype=object)
    if familia is not None:   # família do equipamento (S360) para o potencial; vazio nos outros níveis
        out["familia"] = out["entidade_id"].map(familia).where(out["nivel"] == "equipamento")
    return out


# ---------------------------------------------------------------- saídas do contrato
_CHAVE = ["nivel", "entidade_id"]
_DIM = ["nivel", "entidade_id", "entidade_nome", "cliente_id", "segmento", "segmento_origem"]


def _com_origem(serie: pd.DataFrame) -> pd.DataFrame:
    """Série de antes da T50 (sem `segmento_origem`, ex. montada à mão ou de snapshot antigo): coluna vazia."""
    return serie if "segmento_origem" in serie else serie.assign(segmento_origem=None)


def forecast_consumo(serie: pd.DataFrame, corte: pd.Timestamp, h: int = 12, modelo: str = MODELO,
                     potencial: pd.DataFrame | None = None, modelos: dict[str, str] | None = None,
                     calibracao: pd.DataFrame | None = None,
                     serie_modelo: pd.DataFrame | None = None, reconciliar: bool = True,
                     segmentos_sazonais: tuple[str, ...] | list[str] | None = None) -> pd.DataFrame:
    """Histórico (realizado) + h meses a partir do corte. p50 = y(t−12) (série com < 12 meses repete o último);
    p10/p90 = p50 + quantis 10/90 dos resíduos sazonais y(t) − y(t−12) da entidade (sem resíduo: p10 = p90 = p50).
    `modelos` {nivel: nome} (vencedores do backtest, `backtest_fabric.ler_escolha`): o nível listado usa esse
    modelo com a faixa de `calibracao`; os demais ficam no ingênuo acima.
    `potencial` (saída de `potencial()`): anual ÷ 12 em todas as linhas da entidade (vigente no corte, como na T29).
    Nível equipamento: histórico só dos últimos `HIST_EQUIP` meses (a previsão usa a série inteira).
    `serie_modelo` (T63): série que alimenta os modelos (ex.: último mês completado pela defasagem); o realizado
    publicado continua vindo de `serie`.
    `reconciliar` (T65): com modelo no nível segmento, os clientes de cada segmento são escalados para somar o p50
    do segmento (proporcional à previsão do cliente; p10/p90 pelo mesmo fator).
    `segmentos_sazonais` (T165, docs_fabric/43 §3): nesses segmentos, a previsão plana do nível segmento (média móvel)
    é multiplicada pelo índice sazonal do mês (`indice_sazonal`), antes da reconciliação dos clientes."""
    if not 1 <= h <= 12:
        raise ValueError("h entre 1 e 12: o ingênuo sazonal só usa meses já observados")
    real = _com_origem(serie).sort_values(_CHAVE + ["periodo"])
    s = real if serie_modelo is None else serie_modelo.sort_values(_CHAVE + ["periodo"])
    dim = real.drop_duplicates(_CHAVE)[_DIM]
    ant = s[_CHAVE + ["periodo", "y"]].assign(periodo=lambda x: x["periodo"] + pd.DateOffset(months=12))
    res = s.merge(ant, on=_CHAVE + ["periodo"], suffixes=("", "_12"))
    res = res.assign(r=res["y"] - res["y_12"]).groupby(_CHAVE)["r"]
    res = pd.DataFrame({"q10": res.quantile(0.1), "q90": res.quantile(0.9)})
    ult = s.groupby(_CHAVE).agg(ultimo=("y", "last"), n=("y", "size"))

    fut = pd.MultiIndex.from_product([range(len(dim)), pd.date_range(corte, periods=h, freq="MS")])
    f = dim.iloc[fut.get_level_values(0)].reset_index(drop=True).assign(periodo=fut.get_level_values(1))
    f = f.merge(ant.rename(columns={"y": "base"}), on=_CHAVE + ["periodo"], how="left")
    f = f.join(ult, on=_CHAVE).join(res, on=_CHAVE)
    p50 = np.where((f["n"] >= 12) & f["base"].notna(), f["base"], f["ultimo"]).astype(float)
    q10, q90 = f["q10"].fillna(0).to_numpy(), f["q90"].fillna(0).to_numpy()
    f["prev_p50"] = p50
    f["prev_p10"] = np.clip(np.minimum(p50, p50 + q10), 0, None)
    f["prev_p90"] = np.maximum(p50, p50 + q90)
    for nivel, nome in (modelos or {}).items():
        sn = s[s["nivel"] == nivel]
        if sn.empty:
            continue
        p = backtest_fabric.prever(sn.rename(columns={"entidade_id": "id"})[["id", "periodo", "y", "segmento"]],
                                   nome, h, calibracao, nivel=nivel)
        p = p.rename(columns={"id": "entidade_id", "yhat": "n50", "yhat_lo": "n10", "yhat_hi": "n90"})
        f = f.merge(p.assign(nivel=nivel), on=[*_CHAVE, "periodo"], how="left")
        tem = f["n50"].notna()
        for q in ("10", "50", "90"):
            f.loc[tem, f"prev_p{q}"] = f.loc[tem, f"n{q}"]
        f = f.drop(columns=["n10", "n50", "n90"])

    sazonais = aplicados = []
    if segmentos_sazonais:
        sazonais = sorted({str(x).strip() for x in segmentos_sazonais if str(x).strip()})
        if (modelos or {}).get("segmento", "") in MODELOS_PLANOS:
            f, aplicados = indice_sazonal(f, s, sazonais, h)

    if reconciliar and "segmento" in (modelos or {}):
        f = hierarquia.reconciliar_clientes(f)

    hist = real.rename(columns={"y": "realizado"})
    hist = hist[(hist["nivel"] != "equipamento") | (hist["periodo"] >= corte - pd.DateOffset(months=HIST_EQUIP))]
    out = pd.concat([hist, f[_DIM + ["periodo", "prev_p10", "prev_p50", "prev_p90"]]], ignore_index=True)
    out = out.assign(granularidade="mes", potencial=np.nan, potencial_p10=np.nan, potencial_p90=np.nan)
    if potencial is not None and len(potencial):
        pot = potencial.set_index(_CHAVE)
        idx = pd.MultiIndex.from_frame(out[_CHAVE])
        for c, origem in (("potencial", "potencial_12m"), ("potencial_p10", "potencial_p10"),
                          ("potencial_p90", "potencial_p90")):
            out[c] = pot[origem].reindex(idx).to_numpy(dtype=float) / 12
    rotulo = modelo if not modelos else ",".join(f"{k}={v}" for k, v in sorted(modelos.items()))
    if aplicados:   # T165: marca na versão quais segmentos levaram o índice do mês ("segmento=" continua igual)
        rotulo += ",indice_sazonal=" + ";".join(aplicados)
    vd = versao_dados(serie[["nivel", "entidade_id", "periodo", "y"]])
    out = out.assign(data_corte=corte, versao_modelo=f"{rotulo}+{vd}")
    return out[CONTRATOS["forecast_consumo"].nomes()]


MODELOS_PLANOS = ("media_movel_12", "media_movel_3")   # T165: só modelo plano recebe o índice do mês
ANOS_INDICE = 2   # anos completos no índice do mês (o teste da T160 usou 24 meses)


def indice_sazonal(f: pd.DataFrame, s: pd.DataFrame, segmentos: list[str], h: int,
                   anos: int = ANOS_INDICE) -> tuple[pd.DataFrame, list[str]]:
    """T165: nos `segmentos` (rótulo do nível segmento), prev_p10/p50/p90 × índice do mês de `media12_indice`
    (média do mês ÷ média dos últimos `anos` anos completos). Segmento sem 1 ano completo fica com índice 1.
    Devolve (previsão, segmentos em que o índice foi aplicado)."""
    from src.models import baselines
    sn = s[(s["nivel"] == "segmento") & s["entidade_id"].astype(str).isin(segmentos)]
    if sn.empty:
        return f, []
    tr = sn.rename(columns={"entidade_id": "id"})[["id", "periodo", "y"]]
    com = baselines.media12_indice(tr, h, anos=anos).rename(columns={"yhat": "_saz"})
    plano = backtest_fabric.media_movel(tr, h, 12).rename(columns={"yhat": "_pl"})
    m = com.merge(plano, on=["id", "periodo"])
    m["_fator"] = (m["_saz"] / m["_pl"].where(m["_pl"] > 0)).replace([np.inf, -np.inf], np.nan).fillna(1.0)
    fat = m.rename(columns={"id": "entidade_id"})[["entidade_id", "periodo", "_fator"]].assign(nivel="segmento")
    f = f.merge(fat, on=["nivel", "entidade_id", "periodo"], how="left")
    x = f["_fator"].fillna(1.0)
    for c in ("prev_p10", "prev_p50", "prev_p90"):
        f[c] = f[c] * x
    return f.drop(columns="_fator"), sorted(sn["entidade_id"].astype(str).unique())


def pct_achieved(serie: pd.DataFrame, corte: pd.Timestamp, potencial: pd.DataFrame | None = None,
                 completude: pd.DataFrame | None = None, leitura: pd.Timestamp | None = None) -> pd.DataFrame:
    """Realizado dos 12 meses maduros ÷ potencial anual (D6). T128: a janela é `medidas.janela_12m` (o mês ainda
    chegando pela curva de `completude` fica fora; sem curva, os 12 meses antes do corte), a mesma dos relatórios.
    Sem `potencial` [nivel, entidade_id, potencial_12m] (T16), potencial e % saem vazios."""
    from src.serving.medidas import janela_12m
    serie = _com_origem(serie)
    ini, fim = janela_12m(corte, completude, leitura)
    s = serie[(serie["periodo"] >= ini) & (serie["periodo"] <= fim)]
    out = s.groupby(_CHAVE, as_index=False).agg(realizado_12m=("y", "sum"))
    out = out.merge(serie.drop_duplicates(_CHAVE)[_DIM], on=_CHAVE)
    eq = s[(s["nivel"] == "equipamento") & (s["y"] > 0)]
    n_cli = eq.groupby("cliente_id")["entidade_id"].nunique()
    n_seg = eq.groupby("segmento")["entidade_id"].nunique()
    out["n_equip"] = np.select([out["nivel"] == "cliente", out["nivel"] == "segmento"],
                               [out["cliente_id"].map(n_cli), out["entidade_id"].map(n_seg)], 1.0)
    out["n_equip"] = out["n_equip"].fillna(0).astype("int64")
    if potencial is not None:
        cols = _CHAVE + ["potencial_12m"] + (["porte"] if "porte" in potencial else [])
        out = out.merge(potencial[cols], on=_CHAVE, how="left")
    else:
        out["potencial_12m"] = np.nan
    if "porte" not in out:
        out["porte"] = None
    out["porte"] = out["porte"].astype(object).where(out["porte"].notna(), None)
    out["potencial_12m"] = pd.to_numeric(out["potencial_12m"], errors="coerce").astype(float)
    out["pct_achieved"] = out["realizado_12m"] / out["potencial_12m"].where(out["potencial_12m"] > 0)
    out = out.assign(data_corte=corte)
    return out[CONTRATOS["pct_achieved"].nomes()]


def potencial(serie: pd.DataFrame, corte: pd.Timestamp, n_boot: int = N_BOOT,
              p: ParametrosPotencial = ParametrosPotencial(),
              inferido_no_potencial: bool = ParametrosSegmento.inferido_no_potencial) -> pd.DataFrame:
    """KPI 1 Potencial (T16) por nível: [nivel, entidade_id, potencial_12m, potencial_p10, potencial_p90, porte].

    Frota = equipamentos com coleta nos 12 meses antes do corte; família = `familia` da série (familia_equipamento_id
    do S360) quando houver, senão `todas` (similar = segmento × porte). Cliente: Σ frota × taxa de benchmark (quantil 0,75 dos
    similares), p10/p90 pelo bootstrap de clientes. Equipamento: a taxa de benchmark do seu cliente. Segmento:
    Σ dos clientes (p10/p90 somados: faixa conservadora). Cliente sem frota ativa fica sem potencial.
    T50: cliente com `segmento_origem = inferido` entra no benchmark como `sem_segmento` (o segmento estimado pela
    frota não muda o potencial até a validação; `inferido_no_potencial` liga), mas soma no segmento exibido."""
    ini = corte - pd.DateOffset(months=JANELA_POTENCIAL)
    eq = serie[(serie["nivel"] == "equipamento") & (serie["periodo"] >= ini) & (serie["periodo"] < corte)
               & (serie["y"] > 0) & serie["cliente_id"].notna()]
    vazio = pd.DataFrame({"nivel": pd.Series(dtype=object), "entidade_id": pd.Series(dtype=object),
                          "potencial_12m": pd.Series(dtype=float), "potencial_p10": pd.Series(dtype=float),
                          "potencial_p90": pd.Series(dtype=float), "porte": pd.Series(dtype=object)})
    if eq.empty:
        return vazio
    ativos = eq.groupby("entidade_id", as_index=False).agg(entidade=("cliente_id", "first"), amostras_12m=("y", "sum"))
    if "familia" in eq:
        fam = eq.drop_duplicates("entidade_id").set_index("entidade_id")["familia"]
        ativos["familia"] = ativos["entidade_id"].map(fam).fillna("sem_familia").astype(str)
    else:
        ativos["familia"] = "todas"
    frota = ativos.groupby(["entidade", "familia"], as_index=False).agg(n_equip=("entidade_id", "nunique"))
    real = ativos.groupby(["entidade", "familia"], as_index=False)["amostras_12m"].sum()
    seg = serie[serie["nivel"] == "cliente"].drop_duplicates("entidade_id")[["entidade_id", "segmento"]]
    bench = seg
    if not inferido_no_potencial and "segmento_origem" in serie:
        inf = set(serie.loc[(serie["nivel"] == "cliente") & (serie["segmento_origem"] == "inferido"), "entidade_id"])
        bench = seg.assign(segmento=seg["segmento"].where(~seg["entidade_id"].isin(inf), SEM_SEGMENTO))
    taxas = taxas_cliente(frota, real, bench.rename(columns={"entidade_id": "entidade"}), p)
    cli, linhas = potencial_intervalo(taxas, p, n_boot=n_boot)
    cli = cli.merge(linhas.drop_duplicates("entidade")[["entidade", "porte"]], on="entidade", how="left")
    cli = cli.rename(columns={"entidade": "entidade_id", "potencial": "potencial_12m"}).assign(nivel="cliente")

    taxa = linhas.set_index(["entidade", "familia"])
    k = pd.MultiIndex.from_frame(ativos[["entidade", "familia"]])
    peq = pd.DataFrame({"nivel": "equipamento", "entidade_id": ativos["entidade_id"].to_numpy(),
                        "potencial_12m": taxa["taxa_bench"].reindex(k).to_numpy(),
                        "potencial_p10": taxa["taxa_bench_p10"].reindex(k).to_numpy(),
                        "potencial_p90": taxa["taxa_bench_p90"].reindex(k).to_numpy(), "porte": None})

    sseg = cli.merge(seg, on="entidade_id", how="left").groupby("segmento", as_index=False)[
        ["potencial_12m", "potencial_p10", "potencial_p90"]].sum(min_count=1)
    sseg = sseg.rename(columns={"segmento": "entidade_id"}).assign(nivel="segmento", porte=None)
    out = pd.concat([sseg, cli, peq], ignore_index=True)[vazio.columns]
    out["entidade_id"] = out["entidade_id"].astype(str)
    return out


def _base_sem_envio(cli: pd.DataFrame, mes: pd.Timestamp, base: str) -> pd.Series:
    """Base de comparação por cliente para o mês `mes`: mesmo mês do ano anterior ou média dos 3/12 meses antes."""
    if base == "ano_anterior":
        return cli[cli["periodo"] == mes - pd.DateOffset(months=12)].set_index("entidade_id")["y"]
    n = 3 if base == "mm3" else 12
    jan = cli[(cli["periodo"] < mes) & (cli["periodo"] >= mes - pd.DateOffset(months=n))]
    cont = jan.groupby("entidade_id")["y"].agg(["mean", "size"])
    return cont.loc[cont["size"] == n, "mean"]


def alertas(serie: pd.DataFrame, corte: pd.Timestamp, base: str = "ano_anterior",
            base_min: float = BASE_MIN_ALERTA, confirmar: int = 1, mes: pd.Timestamp | None = None) -> pd.DataFrame:
    """Sinais do mês `mes` por cliente (RN-05, base configurável), só com base ≥ `base_min` amostras. `mes` padrão:
    o último mês fechado; o `gerar` passa o último mês já ≥ 95% lançado (`acompanhamento.mes_alerta`, T106).
    `queda`: mês com coleta (> 1 amostra) mais de 20% abaixo da base e, com `confirmar` = n > 1, também nos n − 1
    meses anteriores (T67). `sem_envio`: mês com 0 ou 1 amostra (atraso de envio, troca de cadastro ou perda;
    checar antes de tratar como queda). Churn de compartimento (RN-06) depende de horímetro e fica fora."""
    mes = corte - pd.DateOffset(months=1) if mes is None else pd.Timestamp(mes)
    serie = _com_origem(serie)
    cli = serie[serie["nivel"] == "cliente"]
    dim = serie.drop_duplicates(_CHAVE)[_DIM].query("nivel == 'cliente'")
    q = alertar_queda(cli, base=base, chave="entidade_id", valor="y")
    q = q.assign(alerta_queda=confirmar_queda(q, confirmar, chave="entidade_id"))
    q = q[(q["periodo"] == mes) & (q["y"] > 1) & q["alerta_queda"] & (q["base_valor"] >= base_min)]
    det = f"base={base}" + (f"; confirmada em {confirmar} meses" if confirmar > 1 else "")
    q = q[["entidade_id", "periodo", "y", "base_valor", "queda"]].assign(tipo="queda", detalhe=det)
    se = cli[(cli["periodo"] == mes) & (cli["y"] <= 1)][["entidade_id", "periodo", "y"]]
    se = se.assign(base_valor=se["entidade_id"].map(_base_sem_envio(cli, mes, base)))
    se = se[se["base_valor"] >= base_min]
    se = se.assign(queda=1 - se["y"] / se["base_valor"], tipo="sem_envio", detalhe=f"base={base}; mês com até 1 amostra")
    out = pd.concat([q, se], ignore_index=True).merge(dim, on="entidade_id")
    out = out.assign(valor_atual=out["y"].astype(float), valor_base=out["base_valor"].astype(float),
                     variacao_pct=out["queda"].astype(float), data_corte=pd.Timestamp(corte))
    return out[CONTRATOS["alertas"].nomes()].reset_index(drop=True)


def so_equipamento_ativo(serie: pd.DataFrame, corte: pd.Timestamp, meses: int = JANELA_POTENCIAL) -> pd.DataFrame:
    """Tira os equipamentos sem coleta nos `meses` meses antes do corte (T43: metade das linhas do nível equipamento
    era de equipamento parado). Segmento e cliente ficam inteiros."""
    eq = serie["nivel"] == "equipamento"
    jan = serie[eq & (serie["periodo"] >= corte - pd.DateOffset(months=meses)) & (serie["y"] > 0)]
    return serie[~eq | serie["entidade_id"].isin(jan["entidade_id"].unique())].reset_index(drop=True)


def gerar(serie: pd.DataFrame, corte: pd.Timestamp, h: int = 12, base_alerta: str = "ano_anterior",
          n_boot: int = N_BOOT, modelos: dict[str, str] | None = None, calibracao: pd.DataFrame | None = None,
          backtest_metricas: pd.DataFrame | None = None, base_min_alerta: float = BASE_MIN_ALERTA,
          completude: pd.DataFrame | None = None, leitura: pd.Timestamp | None = None,
          mix_lab: pd.DataFrame | None = None, churn_modelo: str | None = churn.PADRAO,
          atributos: pd.DataFrame | None = None,
          confirmar_alerta: int = CONFIRMAR_MESES,
          segmentos_sazonais: tuple[str, ...] | list[str] | None = None) -> dict:
    """Saídas do contrato. `modelos`, `calibracao` e `backtest_metricas` vêm da última rodada do backtest (als_52,
    `backtest_fabric.ler_escolha`); sem elas, ingênuo sazonal e sem `backtest_metricas`.
    `completude` (curva de `acompanhamento.completude`, T63): completa os meses ainda chegando antes dos modelos e
    dos alertas, com o fator limitado pelo teto de sanidade do fechamento (T126, D45: total, segmento e, no cliente e
    no equipamento, o fator do segmento); o realizado, o potencial e o % Achieved usam o observado (o % Achieved só nos 12 meses maduros, T128). Os alertas olham o último mês fechado
    já ≥ 95% lançado na `leitura` (padrão: o corte; `acompanhamento.mes_alerta`, T106). `confirmar_alerta`: meses seguidos
    em queda para alertar (T67). `churn_modelo` (T76, M4): lightgbm | logistica | None; histórico curto deixa o
    churn vazio. `mix_lab` (laboratorio.mix_laboratorio) e `atributos` (laboratorio.atributos_cliente, T53) dão
    laboratório, país e moeda ao resumo por cliente; o mix também sai como `mix_laboratorio`."""
    serie = so_equipamento_ativo(serie, corte)
    modelo_in = acompanhamento.completar(serie, corte, completude, leitura)
    mes_al = acompanhamento.mes_alerta(corte, completude, leitura)   # T106: só mês ≥ 95% lançado
    pot = potencial(serie, corte, n_boot)
    out = {"forecast_consumo": forecast_consumo(serie, corte, h, potencial=pot, modelos=modelos,
                                                calibracao=calibracao, serie_modelo=modelo_in,
                                                segmentos_sazonais=segmentos_sazonais),   # T165
           "pct_achieved": pct_achieved(serie, corte, pot, completude, leitura),   # T128: 12 meses maduros
           "alertas": acompanhamento.alertas_observados(alertas(modelo_in, corte, base_alerta, base_min_alerta,
                                                                confirmar_alerta, mes=mes_al),
                                                        serie, corte)}
    risco = churn.prever(churn.de_serie(modelo_in), corte, modelo=churn_modelo) if churn_modelo else None
    out["cenarios"] = cenarios.gerar(out["forecast_consumo"], corte)   # T78 (sem R$/amostra: vendas é à parte)
    out["resumo_cliente"] = resumo_cliente.montar(out, corte, mix_lab, churn=risco,   # T72; T76 (churn)
                                                  atributos=atributos)                  # T53 (país, moeda)
    if mix_lab is not None and len(mix_lab):
        out["mix_laboratorio"] = mix_lab.assign(data_corte=corte)[CONTRATOS["mix_laboratorio"].nomes()]
    if backtest_metricas is not None and len(backtest_metricas):
        out["backtest_metricas"] = backtest_metricas
    return out


def gravar(saidas: dict[str, pd.DataFrame], pasta: Path, cobertura_calibrada: pd.DataFrame | None = None) -> dict:
    """Valida cada saída no contrato (G4) e grava em `pasta` só as aprovadas; o relatório dos gates sempre."""
    pasta.mkdir(parents=True, exist_ok=True)
    rel = {"gravadas": [], "reprovadas": [], "gates": []}
    for nome, df in saidas.items():
        res = validar(nome, df, cobertura_calibrada)
        rel["gates"].extend(res)
        if aprovado(res):
            # Spark não lê TIMESTAMP(NANOS) (padrão do pandas 2+/pyarrow): grava em microssegundos
            df.to_parquet(pasta / CONTRATOS[nome].arquivo, index=False, coerce_timestamps="us",
                          allow_truncated_timestamps=True)
            rel["gravadas"].append({"saida": nome, "arquivo": CONTRATOS[nome].arquivo, "linhas": len(df)})
        else:
            rel["reprovadas"].append(nome)
    (pasta / "relatorio_dev.json").write_text(json.dumps(rel, indent=2, ensure_ascii=False, default=str),
                                             encoding="utf-8")
    return rel
