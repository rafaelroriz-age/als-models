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
    assert d["faixa_total"] == [0.8, 1.1]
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
