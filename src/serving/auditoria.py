"""Auditoria das tabelas exportadas do Fabric para a arquitetura medalhão (doc 23).

Cada arquivo de `data/resultados/` (ou de `Files/als_oilmodel/saida/`) recebe uma ficha: o que é, de onde vem,
grão, chave, camada **proposta** (a decisão é do engenheiro de dados) e o resultado de cinco grupos de checagem:

- EXP  integridade da exportação: tabela truncada no limite de exibição, arquivo duplicado, colunas esperadas,
       booleano exportado como 1/vazio;
- G4/G5 contrato da saída (`src/serving/contrato.py`), inclusive os contratos dos artefatos do backtest;
- XT   consistência entre tabelas (contenção de chaves, versão do modelo × vencedores, resumo G3 recalculado,
       v1 × v2);
- DIAG regras internas das tabelas de diagnóstico;
- MED  prontidão para Delta: nomes, esquema declarado, chave, linhagem, partição, colunas todas nulas, rótulos
       quase duplicados.

Pandas puro (roda local e no Fabric). A auditoria não grava tabela; as saídas auditadas viram as tabelas Delta
`als_fc_*` do schema `ds_forecast` (D27, D38) e as medidas, `als_fc_medidas_*` (D40, sem modelo semântico).
Status de cada checagem: ok | falha | aviso | inconclusivo (amostra truncada não permite concluir).

Duas entradas (T70): os CSV exportados à mão (`data/resultados/`, nomes do catálogo) ou a própria pasta
`Files/als_oilmodel/saida/` com os parquet completos e a subpasta `backtest/` (`PARQUET_NO_CATALOGO` traduz os nomes).
Parquet lido inteiro conta como tabela completa: as checagens XT deixam de ser inconclusivas. `auditar_saida` é a
célula final do `als_kpi_completo` (grava só `auditoria.html` na mesma pasta).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest.comparacao import resumo_g3 as _resumo_g3
from src.pipeline.views import tipos_spark
from src.serving import contrato as ct
from src.serving import contrato_backtest as ct_bt

LIMITE_EXIBICAO = 1000          # linhas que a célula do notebook mostra/exporta por padrão
COLS_TEXTO = ("entidade_id", "cliente_id", "id")   # ids com zero à esquerda: sempre texto
BLOQUEANTES = ("G4",)

CAMADAS: dict[str, tuple[str, str]] = {
    "fonte": ("Bronze/Silver existentes", "LakehouseOel: bronze_/silver_ de S360, Protheus e Zoho. Só leitura (D7)."),
    "silver_proj": ("Silver do projeto (proposta)",
                    "Grão fino, reprocessável a partir da fonte; insumo das métricas. Não vira tabela als_fc_*."),
    "gold_fato": ("Gold · fatos de consumo (proposta)",
                  "Saídas com contrato G4, gravadas como tabelas als_fc_* (ds_forecast); delas saem as medidas (als_fc_medidas_*) e os 4 relatórios."),
    "gold_modelo": ("Gold · qualidade do modelo (proposta)",
                    "Métricas e decisões do backtest que governam qual modelo é publicado."),
    "diagnostico": ("Fora do medalhão · diagnóstico",
                    "Leitura pontual da rodada, derivável das tabelas acima. Fica como arquivo/relatório."),
    "relatorio": ("Fora do medalhão · relatório e execução", "HTML/JSON da execução do notebook. Não é tabela."),
    "obsoleta": ("Obsoleta (v1)", "Substituída pela v2 da mesma saída; mantida só para comparação."),
}

SPARK_DO_CONTRATO = {"str": "StringType", "int": "LongType", "float": "DoubleType", "date": "DateType",
                     "bool": "BooleanType"}


@dataclass(frozen=True)
class Item:
    arquivo: str
    nome: str
    camada: str
    tipo: str = "tabela"                 # tabela | json | html
    contrato: str | None = None
    versao: str = ""
    substituido_por: str = ""
    origem: str = ""
    grao: str = ""
    chave: tuple[str, ...] = ()
    papel: str = ""
    saida_fabric: str | None = None      # nome em relatorio_dev.json (contagem real de linhas no Fabric)
    colunas_esperadas: tuple[str, ...] = ()
    par_v1: str = ""                     # arquivo v1 equivalente (comparação v1 × v2)


_K = ct.CONTRATOS
_B = ct_bt.CONTRATOS_BACKTEST
_ORIG_PIPE = "notebook als_kpi_completo · src/pipeline/dev.py"
_ORIG_BT = "notebook als_52_backtest · src/pipeline/backtest_fabric.py"

CATALOGO: tuple[Item, ...] = (
    Item("forecast_consumo_v2.csv", "forecast_consumo", "gold_fato", contrato="forecast_consumo", versao="v2",
         origem=f"{_ORIG_PIPE} (modelo vencedor por nível, T43)", grao=_K["forecast_consumo"].granularidade,
         chave=_K["forecast_consumo"].chave, saida_fabric="forecast_consumo", par_v1="consumo_als.csv",
         papel="Fato principal do KPI 1: realizado, previsão p10/p50/p90 e potencial por entidade e mês."),
    Item("potencial_alcancado_v2.csv", "pct_achieved", "gold_fato", contrato="pct_achieved", versao="v2",
         origem=f"{_ORIG_PIPE} · src/models/potencial.py", grao=_K["pct_achieved"].granularidade,
         chave=_K["pct_achieved"].chave, saida_fabric="pct_achieved", par_v1="potencial_alcancado.csv",
         papel="% Achieved (D6) por entidade na janela de 12 meses; uma linha por entidade e corte."),
    Item("alertas_v2.csv", "alertas", "gold_fato", contrato="alertas", versao="v2",
         origem=f"{_ORIG_PIPE} · src/models/alertas.py (base mínima, T45)", grao=_K["alertas"].granularidade,
         chave=_K["alertas"].chave, saida_fabric="alertas", par_v1="alertas_als.csv",
         papel="Eventos de queda > 20% e sem envio; fato de evento, sem data_corte única."),
    Item("resumo_cliente.csv", "resumo_cliente", "gold_fato", contrato="resumo_cliente",
         origem=f"{_ORIG_PIPE} · src/serving/resumo_cliente.py (T72)", grao=_K["resumo_cliente"].granularidade,
         chave=_K["resumo_cliente"].chave, saida_fabric="resumo_cliente",
         papel="Tabela larga por cliente para o Data Agent: realizado, previsão 3/12 meses, potencial, alerta e ação."),
    Item("forecast_vendas.csv", "forecast_vendas", "gold_fato", contrato="forecast_vendas",
         origem=f"{_ORIG_PIPE} (KPI 2)", grao=_K["forecast_vendas"].granularidade, chave=_K["forecast_vendas"].chave,
         saida_fabric="forecast_vendas", papel="Vendas/faturamento derivados do consumo (KPI 2), quando existir."),
    Item("back_metricas.csv", "backtest_metricas", "gold_modelo", contrato="backtest_metricas",
         origem=f"{_ORIG_BT} · backtest_metricas()", grao=_K["backtest_metricas"].granularidade,
         chave=_K["backtest_metricas"].chave, saida_fabric="backtest_metricas",
         papel="Métricas por modelo × nível × segmento × horizonte; é o contrato que as medidas e o relatório técnico leem."),
    Item("previsoes.csv", "previsoes", "silver_proj", contrato="previsoes", origem=f"{_ORIG_BT} · rodar()",
         grao=_B["previsoes"].granularidade, chave=_B["previsoes"].chave,
         papel="Previsões longas do rolling origin; tudo do backtest é agregado a partir dela."),
    Item("calibracao.csv", "calibracao", "gold_modelo", contrato="calibracao",
         origem=f"{_ORIG_BT} · src/models/calibracao.py", grao=_B["calibracao"].granularidade,
         chave=_B["calibracao"].chave, papel="Fatores da faixa p10–p90 aplicados na previsão de produção."),
    Item("g3_contrato.csv", "g3_contrato", "gold_modelo", contrato="g3_contrato",
         origem=f"{_ORIG_BT} · comparacao.avaliar_g3()", grao=_B["g3_contrato"].granularidade,
         chave=_B["g3_contrato"].chave, papel="Gate G3: cada candidato contra o melhor baseline do recorte."),
    Item("resumo_g3.csv", "resumo_g3", "gold_modelo", contrato="resumo_g3",
         origem=f"{_ORIG_BT} · comparacao.resumo_g3()", grao=_B["resumo_g3"].granularidade,
         chave=_B["resumo_g3"].chave, papel="Quantos horizontes e segmentos cada candidato ganha."),
    Item("vencedores.csv", "vencedores", "gold_modelo", contrato="vencedores",
         origem=f"{_ORIG_BT} · vencedores()", grao=_B["vencedores"].granularidade, chave=_B["vencedores"].chave,
         papel="Modelo adotado por nível e o motivo; a versao_modelo do forecast tem de apontar para ele."),
    Item("tabela.csv", "tabela_comparativa", "diagnostico", origem=f"{_ORIG_BT} · comparacao.tabela_comparativa()",
         grao="modelo × nível × segmento × horizonte", chave=("nivel", "segmento", "modelo", "horizonte"),
         papel="Mesmas métricas do backtest_metricas sem kpi/data_corte/versao; redundante.",
         colunas_esperadas=("nivel", "segmento", "modelo", "horizonte", "wape")),
    Item("cobertura_calibrada.csv", "cobertura_calibrada", "diagnostico", origem=f"{_ORIG_BT} · avaliar()",
         grao="nível × horizonte", chave=("nivel", "horizonte"), colunas_esperadas=("nivel", "horizonte"),
         papel="Cobertura p10–p90 depois da calibração, no próprio backtest."),
    Item("erro_por_cliente.csv", "erro_por_cliente", "diagnostico", origem=f"{_ORIG_BT} · erro_por()",
         grao="modelo × cliente (50 maiores)", chave=("modelo", "id"), colunas_esperadas=("modelo", "id", "mape"),
         papel="MAPE/MAE dos 50 maiores clientes (doc 05)."),
    Item("erro_por_mes.csv", "erro_por_mes", "diagnostico", origem=f"{_ORIG_BT} · erro_por()",
         grao="nível × modelo × mês", chave=("nivel", "modelo", "periodo"),
         colunas_esperadas=("nivel", "modelo", "periodo", "mape"), papel="MAPE/MAE por mês (doc 05)."),
    Item("erro_por_segmento.csv", "erro_por_segmento", "diagnostico", origem=f"{_ORIG_BT} · erro_por()",
         grao="nível × modelo × segmento", chave=("nivel", "modelo", "segmento"),
         colunas_esperadas=("nivel", "modelo", "segmento", "mape"), papel="MAPE/MAE por segmento (doc 05)."),
    Item("completude.csv", "completude", "diagnostico", origem="src/pipeline/acompanhamento.py · completude()",
         grao="dias após o fim do mês", chave=("dias",), colunas_esperadas=("dias", "fracao"),
         papel="Quanto de um mês já entrou no laboratório d dias depois (defasagem de lançamento, T42)."),
    Item("falso_positivo_alertas.csv", "falso_positivo_alertas", "diagnostico",
         origem="backtest_fabric.falso_positivo_alertas()", grao="mês × tipo de alerta × meses de confirmação", chave=("mes", "tipo", "confirmar"),
         colunas_esperadas=("mes", "tipo", "alertas", "recuperaram", "taxa_falso_positivo"),
         papel="Alertas que se recuperaram em até 2 meses (taxa de falso positivo), sem e com confirmação (T67)."),
    Item("erro_snapshots.csv", "erro_snapshots", "diagnostico", origem="acompanhamento.erro_snapshots()",
         grao="corte × nível × horizonte", chave=("corte", "nivel", "horizonte"),
         papel="Erro das previsões congeladas em cortes anteriores contra o realizado (doc 05)."),
    Item("mix_laboratorio.csv", "mix_laboratorio", "diagnostico",
         origem=f"{_ORIG_PIPE} · laboratorio.mix_laboratorio()", grao="cliente × laboratório",
         chave=("cliente_id", "laboratorio_id"),
         papel="Participação de cada laboratório nas amostras do cliente (12 meses); insumo do resumo_cliente."),
    Item("consumo_als.csv", "forecast_consumo", "obsoleta", contrato="forecast_consumo", versao="v1",
         substituido_por="forecast_consumo_v2.csv", origem=f"{_ORIG_PIPE} (ingênuo sazonal)",
         chave=_K["forecast_consumo"].chave, papel="1ª rodada, antes do backtest escolher o modelo."),
    Item("potencial_alcancado.csv", "pct_achieved", "obsoleta", contrato="pct_achieved", versao="v1",
         substituido_por="potencial_alcancado_v2.csv", origem=_ORIG_PIPE, chave=_K["pct_achieved"].chave,
         papel="1ª rodada, sem porte nem potencial."),
    Item("alertas_als.csv", "alertas", "obsoleta", contrato="alertas", versao="v1", substituido_por="alertas_v2.csv",
         origem=_ORIG_PIPE, chave=_K["alertas"].chave, papel="1ª rodada, antes da base mínima de alertas."),
    Item("vencedores.json", "vencedores (json)", "relatorio", tipo="json", origem="vencedores.json do backtest",
         papel="Lista dos modelos adotados; duplica vencedores.csv."),
    Item("diag.json", "diagnóstico do ambiente", "relatorio", tipo="json", origem="notebook als_49_diagnostico",
         papel="Python, Spark, bibliotecas, leitura das fontes e escrita em Files/."),
    Item("relatorio_dev.json", "contagens e gates da rodada", "relatorio", tipo="json", origem=_ORIG_PIPE,
         papel="Linhas reais de cada saída e os gates G4/G5 rodados sobre os dados completos no Fabric."),
    Item("relatorio_views.json", "pré-consultas e gates", "relatorio", tipo="json", origem=_ORIG_PIPE,
         papel="Temp views v_als_* criadas e gates que falharam."),
    Item("relatorio.html", "notebook exportado", "relatorio", tipo="html", origem="Exportar > HTML do notebook"),
    Item("Notebook_2.html", "notebook exportado", "relatorio", tipo="html", origem="Exportar > HTML do notebook"),
    Item("relatorio_limpo.html", "relatório das saídas", "relatorio", tipo="html",
         origem="scripts/extrair_relatorio.py"),
    Item("relatorio_backtest.html", "relatório do backtest", "relatorio", tipo="html",
         origem="src/serving/relatorio_backtest.py"),
    Item("relatorio_tecnico.html", "relatório técnico", "relatorio", tipo="html", origem="src/serving/relatorio_html.py",
         papel="Relatório da rodada no padrão ALS (G4, resumo, total mensal, segmentos, % Achieved, alertas), D35."),
    Item("relatorio_executivo.html", "relatório executivo", "relatorio", tipo="html",
         origem="src/serving/relatorio_executivo.py",
         papel="Relatório visual com filtros (laboratório, segmento, classe, porte, alerta, ação, cliente), D35."),
    Item("relatorio.md", "relatório das saídas (texto)", "relatorio", tipo="md", origem="src/serving/relatorio.py"),
    Item("relatorio_backtest.md", "relatório do backtest (texto)", "relatorio", tipo="md",
         origem="src/serving/relatorio_backtest.py"),
)
POR_ARQUIVO = {i.arquivo: i for i in CATALOGO}

# T70: parquet de Files/als_oilmodel/saida/ (e de saida/backtest/) -> nome no catálogo; os demais viram <nome>.csv
PARQUET_NO_CATALOGO = {"forecast_consumo.parquet": "forecast_consumo_v2.csv",
                       "pct_achieved.parquet": "potencial_alcancado_v2.csv", "alertas.parquet": "alertas_v2.csv",
                       "backtest_metricas.parquet": "back_metricas.csv", "g3.parquet": "g3_contrato.csv"}
SUBPASTAS = ("backtest",)
IGNORAR = ("auditoria.html", "auditoria.json")   # a própria saída da auditoria; nome com "_" no início = checkpoint


# ------------------------------------------------------------------------------------------------ leitura
def desembrulhar(obj):
    """JSON no formato de exibição do Fabric ({"fields":…, "rows":[{"0": v}, …]}) → lista dos valores."""
    if isinstance(obj, dict) and "rows" in obj and "fields" in obj:
        return [r.get("0") for r in obj["rows"]]
    return obj


def _ler_csv(caminho: Path, item: Item | None) -> pd.DataFrame:
    cab = pd.read_csv(caminho, nrows=0).columns
    df = pd.read_csv(caminho, dtype={c: str for c in COLS_TEXTO if c in cab})
    if item is not None and item.contrato:
        for c in ct.contrato(item.contrato).colunas:
            if c.tipo == "bool" and c.nome in df and pd.api.types.is_numeric_dtype(df[c.nome]):
                df.attrs.setdefault("bool_numerico", []).append(c.nome)
                df[c.nome] = df[c.nome].fillna(0).astype(bool)
    return df


def _ler_parquet(caminho: Path, rel: str) -> pd.DataFrame:
    df = pd.read_parquet(caminho)
    for c in COLS_TEXTO:
        if c in df and not pd.api.types.is_string_dtype(df[c]) and df[c].notna().any():
            df[c] = df[c].astype("string").astype(object)
    df.attrs.update(lido_de=rel, completa=True)
    return df


def ler_pasta(pasta: Path) -> dict[str, object]:
    """{arquivo do catálogo: DataFrame | objeto JSON desembrulhado | bytes (html/md)} para todo arquivo da pasta e das
    `SUBPASTAS` (saida/backtest/). Parquet é lido inteiro e marcado como completo (`attrs['completa']`); o nome vem de
    `PARQUET_NO_CATALOGO` ou vira <nome>.csv. Se o mesmo nome aparecer duas vezes, vale o da pasta principal."""
    pasta = Path(pasta)
    out: dict[str, object] = {}
    arquivos = [p for p in sorted(pasta.iterdir()) if p.is_file()]
    for sub in SUBPASTAS:
        if (pasta / sub).is_dir():
            arquivos += [p for p in sorted((pasta / sub).iterdir()) if p.is_file()]
    for p in arquivos:
        rel = p.relative_to(pasta).as_posix()
        if p.name.startswith("_") or p.name in IGNORAR:
            continue
        nome = PARQUET_NO_CATALOGO.get(p.name, p.stem + ".csv") if p.suffix == ".parquet" else p.name
        if nome in out:
            continue
        if p.suffix == ".parquet":
            out[nome] = _ler_parquet(p, rel)
        elif p.suffix == ".csv":
            out[nome] = _ler_csv(p, POR_ARQUIVO.get(p.name))
        elif p.suffix == ".json":
            out[nome] = desembrulhar(json.loads(p.read_text(encoding="utf-8", errors="replace")))
        else:
            out[nome] = p.read_bytes()
    return out


def linhas_fabric(dados: dict[str, object]) -> dict[str, int]:
    """Linhas reais de cada saída no Fabric, do relatorio_dev.json (1º bloco: saida, arquivo, linhas)."""
    rel = dados.get("relatorio_dev.json")
    if isinstance(rel, dict):                       # arquivo gravado pelo dev.gravar (T70)
        rel = [rel.get("gravadas") or []]
    if not isinstance(rel, list) or not rel or not isinstance(rel[0], list):
        return {}
    return {r["saida"]: int(r["linhas"]) for r in rel[0] if isinstance(r, dict) and "saida" in r}


def gates_fabric(dados: dict[str, object]) -> list[dict]:
    """Gates G4/G5 rodados no Fabric sobre os dados completos (3º bloco do relatorio_dev.json)."""
    rel = dados.get("relatorio_dev.json")
    if isinstance(rel, dict):
        rel = [None, None, rel.get("gates") or []]
    if isinstance(rel, list) and len(rel) >= 3 and isinstance(rel[2], list):
        return [r for r in rel[2] if isinstance(r, dict) and "gate" in r]
    return []


# ------------------------------------------------------------------------------------------------ checagens
@dataclass
class Checagens:
    linhas: list[dict] = field(default_factory=list)

    def add(self, arquivo, gate, checagem, alvo, status, detalhe=""):
        self.linhas.append({"arquivo": arquivo, "gate": gate, "checagem": checagem, "alvo": alvo,
                            "status": status, "detalhe": str(detalhe)})

    def bool(self, arquivo, gate, checagem, alvo, ok, detalhe="", se_falha="falha"):
        self.add(arquivo, gate, checagem, alvo, "ok" if ok else se_falha, detalhe)


def truncada(df: pd.DataFrame, real: int | None = None) -> bool:
    if real is not None:
        return len(df) < real
    return len(df) == LIMITE_EXIBICAO and not df.attrs.get("completa")


def _hash(df: pd.DataFrame) -> str:
    """Impressão digital do conteúdo sem serializar em CSV (forecast_consumo tem milhões de linhas no Fabric)."""
    try:
        h = pd.util.hash_pandas_object(df, index=False).to_numpy().tobytes()
        return hashlib.sha1(h + "|".join(map(str, df.columns)).encode()).hexdigest()
    except TypeError:
        return hashlib.sha1(df.to_csv(index=False).encode()).hexdigest()


def _exportacao(ck: Checagens, dados: dict, reais: dict[str, int]) -> None:
    hashes: dict[str, list[str]] = {}
    for arq, obj in dados.items():
        if isinstance(obj, pd.DataFrame):
            hashes.setdefault(_hash(obj), []).append(arq)
        elif isinstance(obj, bytes):
            hashes.setdefault(hashlib.sha1(obj).hexdigest(), []).append(arq)
    for grupo in hashes.values():
        if len(grupo) > 1:
            for arq in grupo:
                ck.add(arq, "EXP", "arquivo_duplicado", arq, "falha",
                       f"conteúdo idêntico a {', '.join(a for a in grupo if a != arq)}: exportação da célula errada")
    for arq, obj in dados.items():
        it = POR_ARQUIVO.get(arq)
        if it is None:
            ck.add(arq, "EXP", "no_catalogo", arq, "aviso", "arquivo sem ficha no catálogo")
            continue
        if not isinstance(obj, pd.DataFrame):
            continue
        real = reais.get(it.saida_fabric) if it.saida_fabric and it.versao != "v1" else None
        if truncada(obj, real):
            ref = f"{real:,} no Fabric".replace(",", ".") if real else f"limite de exibição de {LIMITE_EXIBICAO}"
            ck.add(arq, "EXP", "tabela_completa", arq, "aviso", f"{len(obj)} linhas exportadas; {ref} → amostra")
        else:
            ck.add(arq, "EXP", "tabela_completa", arq, "ok",
                   f"{len(obj)} linhas" + (f" = {real} no Fabric" if real else ""))
        if it.colunas_esperadas:
            falta = [c for c in it.colunas_esperadas if c not in obj.columns]
            ck.bool(arq, "EXP", "colunas_esperadas", arq, not falta,
                    f"faltam {falta}; colunas {list(obj.columns)}" if falta else "ok")
        for c in obj.attrs.get("bool_numerico", []):
            ck.add(arq, "EXP", "booleano_exportado", c, "aviso", "veio como 1/vazio no CSV; lido como bool")


def _contratos(ck: Checagens, dados: dict) -> None:
    for arq, obj in dados.items():
        it = POR_ARQUIVO.get(arq)
        if it is None or not it.contrato or not isinstance(obj, pd.DataFrame):
            continue
        cc = dados.get("cobertura_calibrada.csv") if it.contrato == "backtest_metricas" else None
        for r in ct.validar(it.contrato, obj, cc if isinstance(cc, pd.DataFrame) else None):
            st = "ok" if r["ok"] else ("aviso" if r["gate"] not in BLOQUEANTES else "falha")
            ck.add(arq, r["gate"], r["checagem"], r["alvo"], st, r["detalhe"])


def _contem(ck, arq, checagem, alvo, filhos: pd.Series, pais: pd.Series, inconclusivo: bool):
    fora = sorted(set(filhos.dropna()) - set(pais.dropna()))
    if not fora:
        ck.add(arq, "XT", checagem, alvo, "ok", f"{filhos.nunique()} ids contidos")
    elif inconclusivo:
        ck.add(arq, "XT", checagem, alvo, "inconclusivo",
               f"{len(fora)} ids fora, mas a tabela de referência é amostra truncada")
    else:
        ck.add(arq, "XT", checagem, alvo, "falha", f"{len(fora)} ids fora (ex.: {fora[:3]})")


def _consistencia(ck: Checagens, dados: dict, reais: dict[str, int]) -> None:
    fc, pa, al = (dados.get(a) for a in ("forecast_consumo_v2.csv", "potencial_alcancado_v2.csv", "alertas_v2.csv"))
    venc, res, g3 = (dados.get(a) for a in ("vencedores.csv", "resumo_g3.csv", "g3_contrato.csv"))
    tab, bm = dados.get("tabela.csv"), dados.get("back_metricas.csv")
    df_ = lambda x: isinstance(x, pd.DataFrame)   # noqa: E731

    if df_(fc):
        fc_trunc = truncada(fc, reais.get("forecast_consumo"))
        if df_(pa):
            for nv, g in pa.groupby("nivel"):
                _contem(ck, "potencial_alcancado_v2.csv", "entidades_no_forecast", f"pct_achieved[{nv}]",
                        g["entidade_id"], fc.loc[fc["nivel"] == nv, "entidade_id"], fc_trunc)
        if df_(al):
            _contem(ck, "alertas_v2.csv", "clientes_no_forecast", "alertas.cliente_id", al["cliente_id"],
                    fc.loc[fc["nivel"] == "cliente", "entidade_id"], fc_trunc)
        rc = dados.get("resumo_cliente.csv")
        if df_(rc) and "cliente_id" in rc:
            _contem(ck, "resumo_cliente.csv", "clientes_no_forecast", "resumo_cliente.cliente_id", rc["cliente_id"],
                    fc.loc[fc["nivel"] == "cliente", "entidade_id"], fc_trunc)
        if df_(venc):
            versoes = set(fc["versao_modelo"].dropna())
            for _, v in venc.iterrows():
                marca = f"{v['nivel']}={v['modelo']}"
                ok = any(marca in s for s in versoes)
                ck.bool("forecast_consumo_v2.csv", "XT", "versao_modelo_igual_vencedor", f"versao_modelo[{v['nivel']}]",
                        ok, f"procura '{marca}' em {sorted(versoes)}")
        if fc["nivel"].nunique() > 1 and not fc_trunc:
            s = fc[fc["realizado"].notna()].groupby(["nivel", "periodo"])["realizado"].sum().unstack(0)
            if {"segmento", "cliente"} <= set(s.columns):
                dif = (s["segmento"] - s["cliente"]).abs() > 1e-6 * s["cliente"].abs().clip(lower=1)
                ck.bool("forecast_consumo_v2.csv", "XT", "soma_segmentos_igual_clientes", "realizado",
                        not dif.any(), f"{int(dif.sum())} meses divergentes")
        else:
            ck.add("forecast_consumo_v2.csv", "XT", "soma_segmentos_igual_clientes", "realizado", "inconclusivo",
                   f"amostra com níveis {sorted(fc['nivel'].unique())}; precisa da tabela completa")

    if df_(g3) and df_(res):
        g = g3.copy()
        g["bate"] = g["bate"].astype(bool)
        calc = _resumo_g3(g).set_index(["nivel", "modelo"])
        r = res.set_index(["nivel", "modelo"])
        comum = calc.index.intersection(r.index)
        dif = [k for k in comum if not (
            int(calc.at[k, "horizontes_ganhos"]) == int(r.at[k, "horizontes_ganhos"])
            and int(calc.at[k, "horizontes"]) == int(r.at[k, "horizontes"])
            and np.isclose(calc.at[k, "ganho_medio"], r.at[k, "ganho_medio"])
            and bool(calc.at[k, "passa_g3"]) == bool(r.at[k, "passa_g3"]))]
        ok = not dif and len(comum) == len(r) == len(calc)
        ck.bool("resumo_g3.csv", "XT", "resumo_recalculado_do_g3", "resumo_g3", ok,
                f"{len(comum)} linhas comparadas; divergentes {dif}" if dif or not ok else f"{len(comum)} linhas iguais")
    if df_(venc) and df_(res):
        for _, v in venc.iterrows():
            passa = res[(res["nivel"] == v["nivel"]) & (res["modelo"] == v["modelo"])]["passa_g3"].astype(bool)
            ok = v["modelo"] == v["baseline"] or bool(passa.any())
            ck.bool("vencedores.csv", "XT", "vencedor_e_baseline_ou_passa_g3", f"vencedores[{v['nivel']}]", ok,
                    f"{v['modelo']} ({v['motivo']})")
    if df_(tab) and df_(bm):
        t = tab.assign(segmento=tab["segmento"].replace({"TODOS": "todos"}))
        m = t.merge(bm, on=["nivel", "segmento", "modelo", "horizonte"], suffixes=("_t", "_b"))
        dif = int((~np.isclose(m["wape_t"], m["wape_b"], equal_nan=True)).sum())
        st = "ok" if dif == 0 else "falha"
        ck.add("tabela.csv", "XT", "igual_backtest_metricas", "wape", st,
               f"{len(m)} chaves em comum, {dif} com WAPE diferente; 'TODOS' aqui = 'todos' no backtest_metricas")

    for it in CATALOGO:
        v1, v2 = dados.get(it.par_v1), dados.get(it.arquivo)
        if not (it.par_v1 and df_(v1) and df_(v2)):
            continue
        chave = [c for c in ct.contrato(it.contrato).chave if c not in ("data_corte",)]
        m = v1.merge(v2, on=chave, suffixes=("_v1", "_v2"))
        det = f"v1 {len(v1)} linhas, v2 {len(v2)}, {len(m)} chaves em comum"
        for col in ("realizado", "realizado_12m", "valor_atual"):
            if f"{col}_v1" in m:
                n = int((~np.isclose(m[f"{col}_v1"], m[f"{col}_v2"], equal_nan=True)).sum())
                det += f"; {col} mudou em {n}"
        ck.add(it.arquivo, "XT", "comparacao_v1_v2", it.nome, "aviso" if "mudou em 0" not in det else "ok",
               det + " (dado vivo: ver completude)" if "mudou em 0" not in det else det)


def _diagnosticos(ck: Checagens, dados: dict) -> None:
    c = dados.get("completude.csv")
    if isinstance(c, pd.DataFrame) and {"dias", "fracao"} <= set(c.columns):
        c = c.sort_values("dias")
        ck.bool("completude.csv", "DIAG", "fracao_crescente_0_1", "fracao",
                c["fracao"].between(0, 1).all() and c["fracao"].is_monotonic_increasing,
                f"de {c['fracao'].iloc[0]:.0%} em {c['dias'].iloc[0]} d a {c['fracao'].iloc[-1]:.0%} em {c['dias'].iloc[-1]} d")
    f = dados.get("falso_positivo_alertas.csv")
    if isinstance(f, pd.DataFrame) and {"alertas", "recuperaram", "taxa_falso_positivo"} <= set(f.columns):
        dif = int((~np.isclose(f["recuperaram"] / f["alertas"], f["taxa_falso_positivo"])).sum())
        ck.bool("falso_positivo_alertas.csv", "DIAG", "taxa_igual_recuperaram_sobre_alertas", "taxa_falso_positivo",
                dif == 0 and (f["recuperaram"] <= f["alertas"]).all(), f"{dif} linhas divergentes")
    cc = dados.get("cobertura_calibrada.csv")
    if isinstance(cc, pd.DataFrame) and "cobertura_calibrada" in cc:
        fora = cc[(cc["cobertura_calibrada"] - ct.COBERTURA_DECLARADA).abs() > ct.TOLERANCIA_COBERTURA]
        ck.bool("cobertura_calibrada.csv", "G5", "calibracao_intervalo", "cobertura_calibrada", fora.empty,
                f"{len(fora)}/{len(cc)} recortes fora de {ct.COBERTURA_DECLARADA:.0%} ± "
                f"{ct.TOLERANCIA_COBERTURA:.0%} (níveis {sorted(fora['nivel'].unique()) if len(fora) else []})",
                se_falha="aviso")


_SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")


def _norm_rotulo(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def esquema(item: Item, df: pd.DataFrame) -> list[dict]:
    """Esquema Delta proposto: tipo do contrato quando há; senão o inferido (views.tipos_spark)."""
    decl = {c.nome: c for c in ct.contrato(item.contrato).colunas} if item.contrato else {}
    inf = tipos_spark(df)
    out = []
    for col in df.columns:
        c = decl.get(col)
        nn = df[col].dropna()
        out.append({"coluna": col, "tipo_spark": SPARK_DO_CONTRATO[c.tipo] if c else inf[col],
                    "origem_tipo": "contrato" if c else "inferido", "anulavel": (c.anulavel if c else True),
                    "nulos_pct": round(float(df[col].isna().mean()) * 100, 1) if len(df) else 0.0,
                    "distintos": int(nn.nunique()), "exemplo": "" if nn.empty else str(nn.iloc[0])[:40],
                    "descricao": c.descricao if c else ""})
    return out


def _medalhao(ck: Checagens, dados: dict) -> None:
    for arq, obj in dados.items():
        it = POR_ARQUIVO.get(arq)
        if it is None or not isinstance(obj, pd.DataFrame) or it.camada not in ("silver_proj", "gold_fato",
                                                                                   "gold_modelo"):
            continue
        ruins = [c for c in obj.columns if not _SNAKE.match(c)]
        ck.bool(arq, "MED", "nomes_snake_case", arq, not ruins, f"fora do padrão {ruins}" if ruins else "ok")
        ck.bool(arq, "MED", "esquema_declarado", arq, bool(it.contrato),
                f"contrato '{it.contrato}'" if it.contrato else "sem contrato: tipos seriam inferidos")
        if it.chave and set(it.chave) <= set(obj.columns):
            dup = int(obj.duplicated(list(it.chave)).sum())
            ck.bool(arq, "MED", "chave_primaria", "+".join(it.chave), dup == 0, f"{dup} duplicadas")
        lin = [c for c in ("data_corte", "versao_modelo") if c not in obj.columns]
        ck.bool(arq, "MED", "colunas_de_linhagem", "data_corte,versao_modelo", not lin,
                f"faltam {lin}: sem isso não dá para empilhar rodadas numa tabela só" if lin else "ok",
                se_falha="aviso")
        if "data_corte" in obj.columns:
            n = obj["data_corte"].nunique()
            ck.add(arq, "MED", "particao_candidata", "data_corte", "ok",
                   f"{n} valor(es) por arquivo; append por data_corte + replaceWhere idempotente")
        if it.contrato:
            decl = {c.nome: c for c in ct.contrato(it.contrato).colunas}
            nulas = [c for c in obj.columns if obj[c].isna().all() and len(obj)]
            sem_tipo = [c for c in nulas if c not in decl]
            ck.bool(arq, "MED", "colunas_todas_nulas", arq, not nulas,
                    (f"{nulas} toda nula na amostra; tipo vem do contrato" if not sem_tipo
                     else f"{sem_tipo} toda nula e sem tipo declarado") if nulas else "ok", se_falha="aviso")
        for col in ("segmento",):
            if col in obj.columns:
                grupos: dict[str, set] = {}               # 'Mid Stream' × 'Mid-stream' caem no mesmo grupo
                for v in obj[col].dropna().unique():
                    grupos.setdefault(_norm_rotulo(v), set()).add(v)
                quase = [sorted(g) for g in grupos.values() if len(g) > 1]
                ck.bool(arq, "MED", "rotulos_quase_duplicados", col, not quase,
                        f"{quase}: padronizar na Silver antes da Gold" if quase else "ok", se_falha="aviso")


# ------------------------------------------------------------------------------------------------ auditoria
def auditar(pasta: Path) -> dict:
    """Lê a pasta, roda os cinco grupos de checagem e monta as fichas. Devolve dict serializável em JSON."""
    dados = ler_pasta(pasta)
    reais = linhas_fabric(dados)
    ck = Checagens()
    _exportacao(ck, dados, reais)
    _contratos(ck, dados)
    _consistencia(ck, dados, reais)
    _diagnosticos(ck, dados)
    _medalhao(ck, dados)
    fichas = []
    for arq, obj in dados.items():
        it = POR_ARQUIVO.get(arq) or Item(arq, arq, "relatorio", tipo=Path(arq).suffix.lstrip("."))
        f = {**asdict(it), "camada_titulo": CAMADAS[it.camada][0], "presente": True,
             "checagens": [c for c in ck.linhas if c["arquivo"] == arq],
             "lido_de": obj.attrs.get("lido_de", arq) if isinstance(obj, pd.DataFrame) else arq}
        if isinstance(obj, pd.DataFrame):
            f.update(linhas=len(obj), linhas_fabric=reais.get(it.saida_fabric) if it.versao != "v1" else None,
                     esquema=esquema(it, obj), exemplo=obj.head(5).astype(object).where(obj.head(5).notna(), None)
                     .to_dict("records"))
        else:
            f.update(linhas=None, tamanho_kb=round(len(obj) / 1024, 1) if isinstance(obj, bytes) else None)
        fichas.append(f)
    for it in CATALOGO:
        if it.arquivo not in dados:
            fichas.append({**asdict(it), "camada_titulo": CAMADAS[it.camada][0], "presente": False, "checagens": []})
    fab = gates_fabric(dados)
    return {"pasta": str(pasta), "camadas": {k: {"titulo": t, "descricao": d} for k, (t, d) in CAMADAS.items()},
            "linhas_fabric": reais, "gates_fabric": fab, "checagens": ck.linhas, "fichas": fichas,
            "aprovado": all(c["status"] != "falha" for c in ck.linhas if c["gate"] in BLOQUEANTES)}


def resumo(aud: dict) -> pd.DataFrame:
    """Contagem de status por gate."""
    c = pd.DataFrame(aud["checagens"])
    if c.empty:
        return c
    return c.pivot_table(index="gate", columns="status", values="checagem", aggfunc="count", fill_value=0)


def anonimizar(aud: dict, colunas=("entidade_nome",)) -> dict:
    """Troca nomes de clientes nos exemplos por um hash curto (para enviar fora da empresa)."""
    for f in aud["fichas"]:
        for linha in f.get("exemplo", []) or []:
            for c in colunas:
                if linha.get(c):
                    linha[c] = "cli_" + hashlib.sha1(str(linha[c]).encode()).hexdigest()[:8]
        for e in f.get("esquema", []) or []:
            if e["coluna"] in colunas and e["exemplo"]:
                e["exemplo"] = "cli_" + hashlib.sha1(e["exemplo"].encode()).hexdigest()[:8]
    return aud


def auditar_saida(pasta: Path, titulo: str = "Auditoria das saídas (dados completos)") -> tuple[dict, str]:
    """Célula final do `als_kpi_completo` (T70): audita os parquet completos de `pasta` (Files/als_oilmodel/saida/,
    com backtest/) e grava só `pasta/auditoria.html`. Devolve (auditoria, html) para o `displayHTML`."""
    from src.serving.auditoria_html import html

    aud = auditar(Path(pasta))
    aud["gerado_por"] = "célula final do notebook als_kpi_completo (auditoria.auditar_saida)"
    pagina = html(aud, titulo)
    (Path(pasta) / "auditoria.html").write_text(pagina, encoding="utf-8")
    return aud, pagina
