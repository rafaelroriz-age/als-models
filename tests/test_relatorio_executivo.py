"""D35: relatório executivo (filtros, Plotly, padrão ALS) gerado das tabelas als_fc_* (Gold ou parquet) e das saídas."""
import base64
import gzip
import json
import re

import pandas as pd
import pytest

from src.pipeline import acompanhamento as ac
from src.pipeline import dev
from src.serving import relatorio_executivo as rx
from src.serving import viz_als
from tests.test_dev import CORTE, DESDE, entradas


@pytest.fixture(scope="module")
def tabelas():
    amostras, clientes, accounts = entradas()
    serie = dev.series_mensais(amostras, clientes, accounts, DESDE, CORTE)
    s = dev.gerar(serie, CORTE, h=12, base_min_alerta=0, n_boot=20)
    fc = s["forecast_consumo"]
    mes = fc[(fc["periodo"] == CORTE) & fc["nivel"].isin(["segmento", "cliente"])]
    parcial = mes.assign(y=(mes["prev_p50"] * 0.3).round())[["nivel", "entidade_id", "entidade_nome", "cliente_id",
                                                             "segmento", "periodo", "y"]]
    diario = ac.acompanhamento_diario(parcial, fc, CORTE + pd.Timedelta(days=14), base_min=0)
    rc = s["resumo_cliente"].copy()
    rc["laboratorio_principal"] = ["12" if i % 2 else "7" for i in range(len(rc))]   # 2 laboratórios sintéticos
    return {"forecast_consumo": fc, "resumo_cliente": rc, "alertas": s["alertas"], "pct_achieved": s["pct_achieved"],
            "acompanhamento_diario": diario}


def _dados(h: str) -> dict:
    b64 = re.search(r'<script id="payload" type="text/plain">([^<]+)</script>', h).group(1)
    return json.loads(gzip.decompress(base64.b64decode(b64)))


def test_entrada_exige_forecast_e_colunas_do_contrato(tabelas):
    t = rx.de_saidas(tabelas)
    assert set(t["forecast_consumo"]["nivel"]) == {"segmento", "cliente"}
    rx.validar_entrada({"forecast_consumo": t["forecast_consumo"]})          # o resto é opcional
    with pytest.raises(rx.EntradaInvalida, match="forecast_consumo"):
        rx.validar_entrada({"resumo_cliente": tabelas["resumo_cliente"]})
    with pytest.raises(rx.EntradaInvalida, match="prev_p50"):
        rx.validar_entrada({"forecast_consumo": t["forecast_consumo"].drop(columns="prev_p50")})
    with pytest.raises(rx.EntradaInvalida, match="acao_sugerida"):
        rx.validar_entrada({**t, "resumo_cliente": t["resumo_cliente"].drop(columns="acao_sugerida")})


def test_entrada_colunas_exigidas_existem_no_contrato():
    from src.serving.contrato import contrato
    for nome, cols in rx.COLUNAS_ENTRADA.items():
        assert set(cols) <= set(contrato(nome).nomes()), nome


def test_pagina_no_padrao_da_referencia(tabelas):
    h = rx.html(rx.de_saidas(tabelas))
    assert h.startswith("<!DOCTYPE html>") and 'class="app-header"' in h and 'id="print-cover"' in h
    assert viz_als.head() in h and "window.ALS" in h          # Plotly embutido (T97) + base comum
    assert "class='filter-bar'" in h and "id='filter-grid'" in h            # painel de filtros com busca
    for sec in ("Visão geral", "Mês corrente", "Segmentos e laboratórios", "Potencial e % Achieved", "Clientes para agir"):
        assert f">{sec}</h2>" in h, sec
    assert "DecompressionStream" in h and len(h) - len(viz_als.head()) < 2_000_000   # dados; o Plotly embutido (T97) soma ~4,7 MB


def test_payload_tem_filtros_clientes_e_series_consistentes(tabelas):
    t = rx.de_saidas(tabelas)
    d = _dados(rx.html(t))
    chaves = [f["key"] for f in d["filtros"]]
    assert {"lab", "seg", "cli"} <= set(chaves)
    assert set(d["dims"]["lab"]) == {"Lab 12", "Lab 7"}
    n = len(d["cli"]["id"])
    assert n == t["resumo_cliente"]["cliente_id"].nunique()
    assert all(len(d["cli"][k]) == n for k in ("nome", "seg", "lab", "classe", "acao", "r12", "p12", "pot", "expl"))
    # clientes ordenados do maior realizado de 12 meses para o menor
    r12 = [v or 0 for v in d["cli"]["r12"]]
    assert r12 == sorted(r12, reverse=True)
    # a série do nível segmento fecha com o forecast do contrato
    fc = t["forecast_consumo"]
    seg = fc[(fc["nivel"] == "segmento") & (pd.to_datetime(fc["periodo"]) >= CORTE)]
    assert sum(v or 0 for v in d["ss"]["p50"]) == pytest.approx(seg["prev_p50"].sum(), rel=1e-3)
    assert d["meses"][d["ic"]] == f"{CORTE:%Y-%m-%d}"
    assert "dia" in d and d["dia"]["leitura"] == "2026-10-15" and len(d["dia"]["cli"]["c"]) > 0


def test_html_estavel_e_sem_opcionais(tabelas):
    t = rx.de_saidas(tabelas)
    assert rx.html(t) == rx.html({k: v.copy() for k, v in t.items()})       # sem hora de geração (SharePoint)
    so_fc = rx.html({"forecast_consumo": t["forecast_consumo"]})           # monta o resumo_cliente sozinho
    assert ">Mês corrente</h2>" not in so_fc and ">Clientes para agir</h2>" in so_fc
    assert len(_dados(so_fc)["cli"]["id"]) > 0


def test_faixa_do_total_vem_da_calibracao(tabelas):
    cal = pd.DataFrame({"nivel": ["total", "segmento"], "q_lo": [0.8, 0.5], "q_hi": [1.1, 1.6]})
    d = _dados(rx.html(rx.de_saidas({**tabelas, "calibracao": cal})))
    assert d["faixa_total"] == [[0.8, 1.1]]   # tabela antiga (horizonte 0): uma razão para todos os meses
    assert "faixa_total" not in _dados(rx.html(rx.de_saidas(tabelas)))


def test_ler_tabelas_local_pega_o_ultimo_corte(tabelas, tmp_path):
    fc = tabelas["forecast_consumo"]
    velho = fc.assign(data_corte=CORTE - pd.DateOffset(months=1))
    pd.concat([velho, fc]).to_parquet(tmp_path / "forecast_consumo.parquet")
    tabelas["resumo_cliente"].to_parquet(tmp_path / "resumo_cliente.parquet")
    t = rx.ler_tabelas(pasta=tmp_path)
    assert set(t) == {"forecast_consumo", "resumo_cliente"}
    assert (t["forecast_consumo"]["data_corte"] == CORTE).all()
    assert set(t["forecast_consumo"]["nivel"]) == {"segmento", "cliente"}
    with pytest.raises(rx.EntradaInvalida):
        rx.ler_tabelas(pasta=tmp_path / "vazia")
    with pytest.raises(ValueError):
        rx.ler_tabelas()


class _DF:
    def __init__(self, df):
        self.df = df

    def toPandas(self):  # noqa: N802
        return self.df


class _Spark:
    """Spark falso: só as tabelas Gold registradas existem; guarda o SQL pedido."""

    def __init__(self, tabelas):
        self.tabelas, self.sqls = tabelas, []
        spark = self

        class _Cat:
            def tableExists(self, nome):  # noqa: N802
                return nome in spark.tabelas

        self.catalog = _Cat()

    def sql(self, q):
        self.sqls.append(q)
        nome = re.search(r"FROM (\S+)", q).group(1)
        return _DF(self.tabelas[nome])


def test_ler_tabelas_da_gold_por_spark(tabelas):
    fc = tabelas["forecast_consumo"]
    sp = _Spark({"gold.als_fc_forecast_consumo": fc[fc["nivel"].isin(["segmento", "cliente"])],
                 "gold.als_fc_resumo_cliente": tabelas["resumo_cliente"],
                 "gold.als_fc_acompanhamento_diario": tabelas["acompanhamento_diario"]})
    t = rx.ler_tabelas(spark=sp, schema_gold="gold")
    assert set(t) == {"forecast_consumo", "resumo_cliente", "acompanhamento_diario"}
    q = {re.search(r"FROM (\S+)", s).group(1): s for s in sp.sqls}
    assert "nivel IN ('segmento', 'cliente')" in q["gold.als_fc_forecast_consumo"]
    assert "MAX(data_corte)" in q["gold.als_fc_forecast_consumo"]
    assert "MAX(data_leitura)" in q["gold.als_fc_acompanhamento_diario"]
    with pytest.raises(ValueError):
        rx.ler_tabelas(spark=sp, schema_gold="gold; DROP")


def test_gerar_grava_o_arquivo(tabelas, tmp_path):
    for nome, df in tabelas.items():
        df.to_parquet(tmp_path / f"{nome}.parquet")
    out = rx.gerar(tmp_path / "saida" / rx.ARQUIVO_HTML, pasta=tmp_path)
    txt = out.read_text(encoding="utf-8")
    assert txt == rx.html(rx.ler_tabelas(pasta=tmp_path), "parquets do contrato (als_fc_*)")
    assert rx.gerar(out, pasta=tmp_path).read_text(encoding="utf-8") == txt          # estável
    assert out.name == "relatorio_executivo.html"


def test_lista_de_clientes_prioriza(tabelas):
    """T113: prioridade e amostras em jogo vão para a página; a lista abre nos prioritários, na ordem do resumo."""
    t = rx.de_saidas(tabelas)
    d = _dados(rx.html(t))
    rc = t["resumo_cliente"].set_index("cliente_id")
    n = len(d["cli"]["id"])
    assert all(len(d["cli"][k]) == n for k in ("pri", "ord", "jogo"))
    assert set(d["dims"]["pri"]) <= set(rx.PRIORIDADES.values()) and d["pri_alta"] == rx.PRIORIDADES["alta"]
    for i, c in enumerate(d["cli"]["id"]):
        assert d["dims"]["pri"][d["cli"]["pri"][i]] == rx.PRIORIDADES[rc.at[c, "prioridade"]]
        o = rc.at[c, "ordem_prioridade"]
        assert d["cli"]["ord"][i] == (None if pd.isna(o) else int(o))
    h = rx.html(t)
    assert "Prioritários" in h and "modo.lista==='pri'" in h and "ordem={k:'ord',desc:false}" in h


def test_resumo_antigo_sem_prioridade_e_priorizado_no_relatorio(tabelas):
    rc = tabelas["resumo_cliente"].drop(columns=["prioridade", "ordem_prioridade", "amostras_em_jogo"])
    d = _dados(rx.html(rx.de_saidas({**tabelas, "resumo_cliente": rc})))
    assert len(d["cli"]["pri"]) == len(d["cli"]["id"]) and set(d["dims"]["pri"]) <= set(rx.PRIORIDADES.values())


def _sem_repetidos(rotulos) -> bool:
    import unicodedata
    def chave(x):
        return "".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c)).casefold().strip()
    return len({chave(r) for r in rotulos}) == len(rotulos)


VARIANTES_LAB = ["Sem laboratório", "SEM LABORATÓRIO", None, "sem laboratorio", "Santiago", "santiago"]


def test_dimensao_lab_sem_rotulos_iguais_ignorando_caixa(tabelas):
    """T119: "Sem laboratório" (pipeline) e "sem laboratório" (relatório) viravam duas opções no filtro."""
    from src.pipeline import laboratorio
    assert rx.SEM_LAB == laboratorio.ROTULO_SEM_LAB == "sem laboratório"
    rc = tabelas["resumo_cliente"].copy()
    rc["laboratorio_principal"] = ["sem_laboratorio" if i % 3 == 0 else "5" for i in range(len(rc))]
    rc["laboratorio_principal_nome"] = [VARIANTES_LAB[i % len(VARIANTES_LAB)] for i in range(len(rc))]
    d = _dados(rx.html(rx.de_saidas({**tabelas, "resumo_cliente": rc})))
    assert _sem_repetidos(d["dims"]["lab"]), d["dims"]["lab"]
    assert rx.SEM_LAB in d["dims"]["lab"] and "Sem laboratório" not in d["dims"]["lab"]


# ---------------------------------------------------------------- T118: faixa do total também pela Gold
CAL = pd.DataFrame({"nivel": ["total", "segmento"], "q_lo": [0.79, 0.5], "q_hi": [1.09, 1.6]})


def _gold(tabelas):
    fc = tabelas["forecast_consumo"]
    return {"gold.als_fc_forecast_consumo": fc[fc["nivel"].isin(["segmento", "cliente"])],
            "gold.als_fc_resumo_cliente": tabelas["resumo_cliente"]}


def test_ler_tabelas_pela_gold_le_a_calibracao_da_pasta(tabelas, tmp_path):
    """O diário lê a Gold; a faixa do total (calibracao) vem de saida/backtest/ e o payload traz `faixa_total`."""
    (tmp_path / "backtest").mkdir()
    CAL.to_parquet(tmp_path / "backtest" / "calibracao.parquet")
    t = rx.ler_tabelas(spark=_Spark(_gold(tabelas)), schema_gold="gold", pasta=tmp_path)
    assert "calibracao" in t
    assert _dados(rx.html(t))["faixa_total"] == [[0.79, 1.09]]
    # pela pasta, o mesmo resultado
    for nome in ("forecast_consumo", "resumo_cliente"):
        tabelas[nome].to_parquet(tmp_path / f"{nome}.parquet")
    assert _dados(rx.html(rx.ler_tabelas(pasta=tmp_path)))["faixa_total"] == [[0.79, 1.09]]


def test_ler_tabelas_pela_gold_le_a_calibracao_da_gold(tabelas, tmp_path):
    velho = CAL.assign(q_lo=0.5, data_corte=CORTE - pd.DateOffset(months=1))
    sp = _Spark({**_gold(tabelas), "gold.als_fc_calibracao": pd.concat([velho, CAL.assign(data_corte=CORTE)])})
    t = rx.ler_tabelas(spark=sp, schema_gold="gold", pasta=tmp_path / "sem_backtest")
    assert _dados(rx.html(t))["faixa_total"] == [[0.79, 1.09]]
    assert "faixa_total" not in _dados(rx.html(rx.ler_tabelas(spark=_Spark(_gold(tabelas)), schema_gold="gold")))


def test_quantis_degenerados_saem_do_payload(tabelas):
    """p10 = p50 = p90 com p50 > 0 não é faixa (jun/27 em diante na rodada de 01/12): vai como null."""
    fc = tabelas["forecast_consumo"].copy()
    fut = (pd.to_datetime(fc["periodo"]) >= CORTE + pd.DateOffset(months=6)) & (fc["prev_p50"] > 0)
    fc.loc[fut, ["prev_p10", "prev_p90"]] = fc.loc[fut, ["prev_p50", "prev_p50"]].to_numpy()
    d = _dados(rx.html(rx.de_saidas({**tabelas, "forecast_consumo": fc})))
    for S in (d["ss"], d["sc"]):
        for m, p10, p50, p90 in zip(S["m"], S["p10"], S["p50"], S["p90"]):
            if m >= d["ic"] + 6 and p50:
                assert p10 is None and p90 is None
            if p10 is not None and p50:
                assert p90 is not None and p90 > p10 or p10 == p50 == 0


def test_diario_passa_a_pasta_ao_executivo():
    from pathlib import Path
    txt = (Path(__file__).resolve().parents[1] / "notebooks" / "50_dev" / "als_56_diario.py").read_text(encoding="utf-8")
    chamada = re.search(r"relatorio_executivo\.gerar\((.*?)\)\n", txt, re.S).group(1)
    assert "pasta=SAIDA" in chamada and "pasta=None" not in chamada


# ---- o JS da série (node): faixa calibrada sem filtro; com filtro, sem largura zero e com aviso de soma
def _js_func(nome: str) -> str:
    from src.serving.relatorio_executivo_js import JS
    i = JS.index(f"function {nome}(")
    return JS[i:JS.index("\n}\n", i) + 2]


def _node(payload: dict, cenas: list[dict]) -> list:
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    from src.serving.relatorio_executivo_js import JS
    linha = lambda p: next(ln for ln in JS.splitlines() if ln.startswith(p))  # noqa: E731
    src = ("const A={ok:v=>v!=null&&isFinite(v),fmtInt:v=>(v!=null&&isFinite(v))?String(Math.round(v)):'—',"
           "mesAno:iso=>iso.slice(5,7)+'/'+iso.slice(2,4)};const ok=A.ok,fi=A.fmtInt;\n"
           + linha("const soma=") + "\n" + linha("const LIM_SEM_FAIXA=") + "\n"
           + f"const D={json.dumps(payload)};const M=D.meses.length;let sel={{}};\n"
           + _js_func("serie") + _js_func("faixaTxt")
           + f"const out=[];for(const c of {json.dumps(cenas)}){{sel={{seg:new Set(c.seg)}};"
           "const st={porCliente:c.porCliente,mask:new Uint8Array(c.mask||[])};const o=serie(st);"
           "out.push({p10:Array.from(o.p10).map(v=>isFinite(v)?v:null),p50:Array.from(o.p50),"
           "p90:Array.from(o.p90).map(v=>isFinite(v)?v:null),cal:o.calibrada,t3:faixaTxt(o,D.ic,D.ic+3),"
           "t6:faixaTxt(o,D.ic,D.ic+6)});}console.log(JSON.stringify(out));")
    r = subprocess.run([node, "-e", src], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _payload_js():
    """2 segmentos × 6 meses de previsão (ic = 1); do 4º mês em diante os segmentos não têm p10/p90."""
    meses = ["2026-11-01"] + [f"2026-12-01"] + [f"2027-0{i}-01" for i in range(1, 6)]
    ss = {"s": [], "m": [], "r": [], "p10": [], "p50": [], "p90": [], "pot": []}
    for s in (0, 1):
        ss["s"].append(s); ss["m"].append(0); ss["r"].append(50); ss["p10"].append(None)  # noqa: E702
        ss["p50"].append(None); ss["p90"].append(None); ss["pot"].append(None)  # noqa: E702
        for m in range(1, 7):
            tem = m <= 3
            ss["s"].append(s); ss["m"].append(m); ss["r"].append(None); ss["pot"].append(None)  # noqa: E702
            ss["p50"].append(100); ss["p10"].append(60 if tem else None); ss["p90"].append(150 if tem else None)  # noqa: E702
    sc = {"c": [0, 1], "m": [1, 1], "r": [None, None], "p10": [10, 20], "p50": [50, 50], "p90": [90, 80], "pot": [None, None]}
    return {"meses": meses, "ic": 1, "ss": ss, "sc": sc, "faixa_total": [[0.8, 1.1]]}


def test_js_faixa_sem_filtro_calibrada_e_com_filtro_sem_largura_zero():
    sem, seg, cli = _node(_payload_js(), [{"seg": [], "porCliente": False}, {"seg": [0], "porCliente": False},
                                          {"seg": [], "porCliente": True, "mask": [1, 1]}])
    # sem filtro: p50 × razões do total em todos os meses, inclusive os sem p10/p90 nos segmentos (igual ao técnico)
    assert sem["cal"] is True
    assert sem["p10"][1:] == pytest.approx([160.0] * 6) and sem["p90"][1:] == pytest.approx([220.0] * 6)
    assert sem["t6"] == "faixa 960–1320"
    # com filtro de segmento: soma das faixas, avisada; meses sem p10/p90 ficam sem faixa (não p10 = p50 = p90)
    assert seg["cal"] is False
    assert seg["p10"][1:4] == [60, 60, 60] and seg["p10"][4:] == [None, None, None] and seg["p90"][4:] == [None] * 3
    assert "soma das faixas" in seg["t3"] and "180–450" in seg["t3"] and "mais larga" in seg["t3"]
    assert seg["t6"].startswith("sem faixa") and "03/27" in seg["t6"]
    # por cliente: soma dos quantis dos clientes, com aviso
    assert cli["cal"] is False and cli["p10"][1] == 30 and cli["p90"][1] == 170 and "soma das faixas" in cli["t3"]


def test_js_faixa_do_total_por_horizonte():
    """T132: uma razão por mês previsto; além da última da lista, vale a última."""
    p = _payload_js()
    p["faixa_total"] = [[0.9, 1.05], [0.85, 1.1], [0.8, 1.2]]
    (sem,) = _node(p, [{"seg": [], "porCliente": False}])
    assert sem["p10"][1:] == pytest.approx([180.0, 170.0, 160.0, 160.0, 160.0, 160.0])
    assert sem["p90"][1:] == pytest.approx([210.0, 220.0, 240.0, 240.0, 240.0, 240.0])
