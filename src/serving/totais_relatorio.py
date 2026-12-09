"""T96 (docs_fabric/29 §E.4, §H.2): totais de conferência dos 4 relatórios finais.

Cada relatório leva no HTML um bloco `<script id="als-totais" type="application/json">` com os números-chave,
calculados das tabelas de entrada por uma regra fixa (a mesma em todos):
- consumo: `data_corte` e previsão p50 dos 3 primeiros meses a partir do corte, nível segmento, granularidade mês
  (o total "sem filtro" dos relatórios de consumo vem do nível segmento); no executivo com leitura diária,
  `data_leitura` e `realizado_mes` do nível total do acompanhamento diário;
- vendas: `data_corte` e faturamento p50 dos 3 primeiros meses do nível total; com o mês corrente,
  `data_leitura` e `faturado_mes`.

`esperado_gold` refaz os mesmos totais direto na Gold (SQL agregado, independente do relatório) e `esperado_pasta`
nos parquets do contrato. `conferir` compara: os 4 arquivos existem e foram gravados nesta execução, executivo e
técnico de cada KPI têm o mesmo corte e o mesmo total, e os totais batem com o esperado (Gold ou parquet).
Pandas puro; Spark só em `esperado_gold`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

ARQUIVOS = {"consumo": ("consumo_executivo.html", "consumo_tecnico.html"),
            "vendas": ("vendas_executivo.html", "vendas_tecnico.html")}
_TAG = re.compile(r'<script id="als-totais" type="application/json">(.*?)</script>', re.S)
MESES = 3


def resolver(pasta: str | Path, arq: str) -> Path | None:
    """T157: o arquivo de nome fixo; se não existir, a cópia com carimbo (`nome_AAAA-MM-DD_HHMM.html`) mais
    recente; senão None."""
    pasta = Path(pasta)
    f = pasta / arq
    if f.exists():
        return f
    base, ext = arq.rsplit(".", 1)
    rx = re.compile(rf"{re.escape(base)}_\d{{4}}-\d{{2}}-\d{{2}}_\d{{4}}\.{re.escape(ext)}")
    achados = sorted(a for a in pasta.glob(f"{base}_*.{ext}") if rx.fullmatch(a.name))
    return achados[-1] if achados else None


def _data(v) -> str | None:
    return None if v is None or pd.isna(v) else f"{pd.Timestamp(v):%Y-%m-%d}"


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else round(float(v), 2)


def consumo(fc: pd.DataFrame | None, diario: pd.DataFrame | None = None) -> dict:
    """Totais de consumo a partir de `forecast_consumo` (qualquer recorte que contenha o nível segmento)."""
    out: dict = {"kpi": "consumo"}
    if fc is not None and len(fc):
        f = fc[fc["nivel"] == "segmento"]
        if "granularidade" in f:
            f = f[f["granularidade"] == "mes"]
        dc = pd.to_datetime(f["data_corte"])
        corte = dc.max()
        f = f[dc == corte]
        per = pd.to_datetime(f["periodo"])
        janela = (per >= corte) & (per < corte + pd.DateOffset(months=MESES))
        out.update(data_corte=_data(corte), prev_3m_p50=_num(f.loc[janela, "prev_p50"].sum()))
    out.update(diario_totais(diario))
    return out


def diario_totais(diario: pd.DataFrame | None) -> dict:
    """`data_leitura` e `realizado_mes` do nível total da leitura mais recente (vazio sem acompanhamento)."""
    if diario is None or not len(diario):
        return {}
    d = diario[diario["nivel"] == "total"]
    if not len(d):
        return {}
    dl = pd.to_datetime(d["data_leitura"])
    d = d[dl == dl.max()]
    return {"data_leitura": _data(dl.max()), "realizado_mes": _num(d["realizado_mes"].sum())}


def vendas(fv: pd.DataFrame | None, mes_corrente: dict | None = None) -> dict:
    """Totais de vendas a partir de `forecast_vendas` (nível total) e do faturado do mês (diário)."""
    out: dict = {"kpi": "vendas"}
    if fv is not None and len(fv):
        dc = pd.to_datetime(fv["data_corte"])
        t = fv[(fv["nivel"] == "total") & (dc == dc.max())].assign(_p=lambda x: pd.to_datetime(x["periodo"]))
        out.update(data_corte=_data(dc.max()),
                   fat_3m_p50=_num(t.sort_values("_p").head(MESES)["faturamento_p50"].sum()))
    if mes_corrente and mes_corrente.get("faturado_mes") is not None:
        out.update(data_leitura=_data(mes_corrente.get("data_leitura")), faturado_mes=_num(mes_corrente["faturado_mes"]))
    return out


def tag(totais: dict | None) -> str:
    """Bloco JSON para o <head> do relatório (vazio se não houver totais)."""
    if not totais:
        return ""
    txt = json.dumps(totais, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    return f'<script id="als-totais" type="application/json">{txt}</script>'


def ler(pagina: str) -> dict | None:
    m = _TAG.search(pagina)
    return json.loads(m.group(1)) if m else None


# ---------------------------------------------------------------- esperado (Gold ou parquet)
def sql_consumo(tabela: str) -> str:
    return (f"SELECT CAST(MAX(data_corte) AS STRING) AS data_corte, SUM(prev_p50) AS prev_3m_p50 FROM {tabela} "
            f"WHERE nivel = 'segmento' AND granularidade = 'mes' AND data_corte = (SELECT MAX(data_corte) FROM {tabela}) "
            f"AND periodo >= data_corte AND periodo < add_months(data_corte, {MESES})")


def sql_vendas(tabela: str) -> str:
    return (f"SELECT CAST(MAX(data_corte) AS STRING) AS data_corte, SUM(faturamento_p50) AS fat_3m_p50 FROM "
            f"(SELECT data_corte, faturamento_p50 FROM {tabela} WHERE nivel = 'total' "
            f"AND data_corte = (SELECT MAX(data_corte) FROM {tabela}) ORDER BY periodo LIMIT {MESES})")


def esperado_gold(spark, schema_gold: str) -> dict:
    """Totais refeitos na Gold por SQL agregado (só leitura). Tabela ausente = KPI sem esperado."""
    from src.serving import gold   # noqa: PLC0415
    s = gold.validar_schema(schema_gold)
    out: dict = {}
    for kpi, saida, sql in (("consumo", "forecast_consumo", sql_consumo), ("vendas", "forecast_vendas", sql_vendas)):
        tabela = f"{s}.{gold.nome_tabela(saida)}"
        if spark.catalog.tableExists(tabela):
            r = spark.sql(sql(tabela)).first()
            out[kpi] = {k: (r[k] if k == "data_corte" else _num(r[k])) for k in r.asDict()}
    return out


def esperado_pasta(pasta: str | Path) -> dict:
    """Mesmos totais a partir dos parquets do contrato (`forecast_consumo` e `forecast_vendas`)."""
    p = Path(pasta)
    out: dict = {}
    if (p / "forecast_consumo.parquet").exists():
        fc = pd.read_parquet(p / "forecast_consumo.parquet", filters=[("nivel", "==", "segmento")])
        out["consumo"] = {k: v for k, v in consumo(fc).items() if k != "kpi"}
    if (p / "forecast_vendas.parquet").exists():
        out["vendas"] = {k: v for k, v in vendas(pd.read_parquet(p / "forecast_vendas.parquet")).items() if k != "kpi"}
    return out


# ---------------------------------------------------------------- conferência
def _igual(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= max(0.5, 1e-6 * abs(float(b)))
    return a == b


def conferir(pasta: str | Path, esperado: dict | None = None, desde: float | None = None,
             mes: dict | None = None, exige_leitura: bool = False) -> list[str]:
    """Problemas encontrados nos 4 HTML de `pasta` (lista vazia = tudo certo).
    `esperado`: {"consumo": {...}, "vendas": {...}} da Gold ou dos parquets; `desde`: epoch do início da execução
    (arquivo mais antigo = não regravado); `mes`: totais do mês corrente que o executivo de cada KPI deve trazer
    ({"consumo": {"data_leitura", "realizado_mes"}, "vendas": {"data_leitura", "faturado_mes"}}).
    `exige_leitura` (T91): o bloco de totais do executivo tem de trazer `data_leitura`; se o técnico também trouxer,
    as duas datas batem."""
    pasta = Path(pasta)
    problemas: list[str] = []
    for kpi, (arq_exec, arq_tec) in ARQUIVOS.items():
        tot = {}
        for arq in (arq_exec, arq_tec):
            f = resolver(pasta, arq)
            if f is None:
                problemas.append(f"{arq}: não existe")
                continue
            if desde is not None and f.stat().st_mtime < desde - 1:
                problemas.append(f"{arq}: não foi regravado nesta execução")
            t = ler(f.read_text(encoding="utf-8"))
            if not t:
                problemas.append(f"{arq}: sem o bloco de totais (gerado por código anterior à T96)")
                continue
            tot[arq] = t
        chave = "prev_3m_p50" if kpi == "consumo" else "fat_3m_p50"
        if exige_leitura and arq_exec in tot and "data_leitura" not in tot[arq_exec]:
            problemas.append(f"{arq_exec}: sem a data da leitura no bloco de totais")
        if len(tot) == 2:
            e, t = tot[arq_exec], tot[arq_tec]
            for k in ("data_corte", chave):
                if not _igual(e.get(k), t.get(k)):
                    problemas.append(f"{kpi}: {k} difere entre executivo ({e.get(k)}) e técnico ({t.get(k)})")
            if "data_leitura" in t and e.get("data_leitura") != t["data_leitura"]:
                problemas.append(f"{kpi}: data_leitura difere entre executivo ({e.get('data_leitura')}) e "
                                 f"técnico ({t['data_leitura']})")
        esp = (esperado or {}).get(kpi)
        for arq, t in tot.items():
            for k, v in (esp or {}).items():
                if not _igual(t.get(k), v):
                    problemas.append(f"{arq}: {k} = {t.get(k)}, esperado {v}")
        for k, v in ((mes or {}).get(kpi) or {}).items():
            if arq_exec in tot and not _igual(tot[arq_exec].get(k), v):
                problemas.append(f"{arq_exec}: {k} = {tot[arq_exec].get(k)}, esperado {v}")
    return problemas
