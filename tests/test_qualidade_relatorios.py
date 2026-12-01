"""T116: os achados da revisão dos 5 HTML de 01/12 viram checagem automática no `conferir_saida.py`.

Reprova os HTML reais de 01/12 (data/resultados/resultados_0112_1520, fora do git) e aprova os gerados pelo código
atual; confere as medidas (`medidas_*.parquet`) contra o catálogo e contra os parquets de origem.
"""
import os
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest
from src.pipeline import acompanhamento as ac
from src.serving import medidas, relatorio, relatorio_executivo, relatorio_vendas
from tests.test_relatorio_executivo import tabelas as tab_consumo  # noqa: F401  (fixture)
from tests.test_vendas import CORTE as CORTE_V  # noqa: F401  (fixture)
from tests.test_vendas import dados

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import conferir_saida as cs  # noqa: E402

RODADA_0112 = Path(os.environ.get("ALS_PASTA_DADOS", RAIZ / "data")) / "resultados/resultados_0112_1520"


# ---------------------------------------------------------------- caso sintético (código atual)
@pytest.fixture
def tab_vendas(dados):  # noqa: F811
    from src.pipeline import vendas
    r = vendas.montar(**dados, corte=CORTE_V, h_forecast=12)
    t = vendas.saidas_contrato(r, CORTE_V)
    t.update(cobertura=r["cobertura"], backtest_vendas=r["backtest_vendas"],
             backtest_vendas_metricas=r["backtest_vendas_metricas"])
    return t


@pytest.fixture
def consumo_atual(tab_consumo):  # noqa: F811
    """Saídas de consumo com o diário descontando o atraso de lançamento (T104), como no Fabric."""
    t = dict(tab_consumo)
    fc = t["forecast_consumo"]
    corte = pd.to_datetime(fc["data_corte"]).max()
    mes = fc[(fc["periodo"] == corte) & fc["nivel"].isin(["segmento", "cliente"])]
    parcial = mes.assign(y=(mes["prev_p50"] * 0.3).round())[["nivel", "entidade_id", "entidade_nome", "cliente_id",
                                                             "segmento", "periodo", "y"]]
    curva = ac.curva_atraso(pd.DataFrame({"dias": [0, 2, 5, 10, 30], "amostras": [10, 30, 30, 20, 10]}))
    t["acompanhamento_diario"] = ac.acompanhamento_diario(parcial, fc, corte + pd.Timedelta(days=14), base_min=0,
                                                          curva_atraso=curva)
    return t


@pytest.fixture
def pasta_atual(consumo_atual, tab_vendas, tmp_path):
    """Os 4 HTML do código atual em relatorios/ + a auditoria na pasta (como em Files/als_oilmodel/saida/)."""
    pasta = tmp_path / "relatorios"
    pasta.mkdir()
    (pasta / "consumo_tecnico.html").write_text(relatorio.html({**consumo_atual, **{
        "forecast_vendas": tab_vendas["forecast_vendas"]}}), encoding="utf-8")
    relatorio_executivo.gerar(pasta / "consumo_executivo.html", tabelas=relatorio_executivo.de_saidas(consumo_atual))
    mc = {"data_leitura": CORTE_V + pd.Timedelta(days=9), "faturado_mes": 1500.0}
    relatorio_vendas.gerar(pasta, {**tab_vendas, "mes_corrente": mc})
    from src.serving import auditoria
    from tests.test_auditoria import _pasta
    aud_dir = tmp_path / "aud"
    aud_dir.mkdir()
    _, pagina = auditoria.auditar_saida(_pasta(aud_dir))
    (tmp_path / "auditoria.html").write_text(pagina, encoding="utf-8")
    return pasta


def _ids(problemas) -> set[str]:
    return {p["checagem"] for p in problemas}


def test_relatorios_do_codigo_atual_passam(pasta_atual):
    probs = cs.qualidade_relatorios(pasta_atual, pasta_atual.parent / "auditoria.html")
    assert probs == [], probs


def _mexer(pasta: Path, arq: str, de: str, para: str) -> None:
    f = pasta / arq
    h = f.read_text(encoding="utf-8")
    assert de in h, de
    f.write_text(h.replace(de, para, 1), encoding="utf-8")


def test_fora_desta_versao_com_kpi2_quando_vendas_existe(pasta_atual):
    _mexer(pasta_atual, "consumo_tecnico.html", "<b>Fora desta versão:</b> ",
           "<b>Fora desta versão:</b> previsão de vendas/faturamento (KPI 2) e ")
    probs = cs.qualidade_relatorios(pasta_atual)
    assert _ids(probs) == {"fora_desta_versao_kpi2"}
    assert "vendas" in probs[0]["mensagem"] and probs[0]["arquivo"] == "consumo_tecnico.html"


def test_valor_cru_em_tabela(pasta_atual):
    h = (pasta_atual / "vendas_tecnico.html").read_text(encoding="utf-8")
    i = h.index("<td", h.index("<h2>Classes de cliente"))
    j = h.index("</td>", i)
    (pasta_atual / "vendas_tecnico.html").write_text(h[:i] + "<td>NaN" + h[j:], encoding="utf-8")
    assert "valor_cru" in _ids(cs.qualidade_relatorios(pasta_atual))


def test_auditoria_com_texto_de_semantico(pasta_atual, tmp_path):
    aud = pasta_atual.parent / "auditoria.html"
    aud.write_text(aud.read_text(encoding="utf-8").replace("</main>", "<p>Consumo: semântico em Import (T35).</p></main>"),
                   encoding="utf-8")
    probs = cs.qualidade_relatorios(pasta_atual, aud)
    assert _ids(probs) == {"auditoria_texto_antigo"} and probs[0]["arquivo"] == "auditoria.html"


def test_regras_de_texto_isoladas():
    corte = pd.Timestamp("2026-12-01")
    # "Como acertamos" do mês que ainda está chegando (corte − 1) ou na redação antiga
    t = "Como acertamos: a previsão feita em nov/26 para o mês seguinte errou 60,1% no nível cliente."
    assert _ids(cs._regras_consumo_tecnico(t, "", corte, tem_vendas=False)) == {"como_acertamos_mes_imaturo"}
    t = "Como acertamos: a previsão feita em set/26 para out/26 errou 9,0% no nível cliente."
    assert cs._regras_consumo_tecnico(t, "", corte, tem_vendas=False) == []
    t = "Como acertamos: a previsão feita em out/26 para nov/26 errou 9,0% no nível cliente."
    assert _ids(cs._regras_consumo_tecnico(t, "", corte, tem_vendas=False)) == {"como_acertamos_mes_imaturo"}
    # último mês fechado declarado incompleto e usado na comparação
    t = ("o último mês fechado (nov/26) teve 56,8 mil, contra média de 80,0 mil. "
         "O último mês fechado (nov/26) ainda está chegando: só ~56% lançadas.")
    assert "ultimo_mes_incompleto" in _ids(cs._regras_consumo_tecnico(t, "", corte, tem_vendas=False))
    t = ("o último mês fechado (out/26) teve 80,0 mil. nov/26 (~57% lançado): mês incompleto, fora dessas contas. "
         "nov/26 ainda está chegando: só ~57% das amostras.")
    assert cs._regras_consumo_tecnico(t, "", corte, tem_vendas=False) == []
    # alertas no mês imaturo sem aviso; com aviso explícito passa
    t = "28 clientes caíram mais de 20% em nov/26 contra o mesmo mês do ano anterior."
    assert _ids(cs._regras_consumo_tecnico(t, "", corte, tem_vendas=False)) == {"alertas_mes_imaturo"}
    t += " Os alertas são de nov/26, mês ainda incompleto (~57% lançado)."
    assert cs._regras_consumo_tecnico(t, "", corte, tem_vendas=False) == []
    t = "Alertas de queda > 20% 28 clientes em nov/26 · −6.513 amostras"
    assert _ids(cs._regras_consumo_tecnico(t, "", corte, tem_vendas=False)) == {"alertas_mes_imaturo"}
    # apêndice: forecast_vendas de outra rodada
    h = ("<tr><td>forecast_consumo</td><td class='r'>10</td><td>dez/23</td><td>nov/27</td><td>dez/26</td>"
         "<td>dez/26</td></tr><tr><td>forecast_vendas</td><td class='r'>5</td><td>nov/26</td><td>out/27</td>"
         "<td>nov/26</td><td>nov/26</td></tr>")
    assert _ids(cs._regras_consumo_tecnico("", h, corte, tem_vendas=False)) == {"forecast_vendas_outra_rodada"}
    assert cs._regras_consumo_tecnico("", h.replace("<td>nov/26</td><td>nov/26</td>",
                                                    "<td>dez/26</td><td>dez/26</td>"), corte, tem_vendas=False) == []


def test_regras_de_vendas_isoladas():
    h = ("<h2>H1 · oportunidades do Zoho</h2><p>Oportunidades acima de 80% de probabilidade: <b>0%</b> são de "
         "clientes que a base já projeta. <b>0%</b> do valor delas já está na base.</p></section>"
         "<section><h2>Classes de cliente</h2><table><thead><tr><th>classe</th><th class='r'>pct_receita</th>"
         "</tr></thead><tbody><tr><td>recorrente</td><td class='r'>0,7</td></tr></tbody></table></section>")
    assert _ids(cs._regras_vendas_tecnico(h)) == {"h1_zero_sem_diagnostico", "percentual_como_fracao"}
    ok = h.replace("<b>0%</b> são", "<b>—</b> são").replace("0,7", "70%")
    assert cs._regras_vendas_tecnico(ok) == []


def test_diario_sem_desconto_do_atraso():
    dia = {"dias": 30, "ndias": 30, "leitura": "2026-11-30", "tot": {"p50": [75805.3], "esp": [75805.3]}}
    assert _ids(cs._regra_diario(dia)) == {"diario_sem_atraso"}
    assert cs._regra_diario({**dia, "tot": {"p50": [75805.3], "esp": [43000.0]}}) == []
    assert cs._regra_diario(None) == []


def test_rotulos_quase_duplicados():
    dims = {"seg": ["Mid Stream", "Mid-stream", "Mobile"], "lab": ["Sem laboratório", "sem laboratorio"],
            "pais": ["Brasil", "Chile"]}
    probs = cs._regra_rotulos(dims, "vendas_executivo.html")
    assert [p["checagem"] for p in probs] == ["rotulos_quase_duplicados"] * 2
    assert "Mid Stream × Mid-stream" in probs[0]["mensagem"] and "'lab'" in probs[1]["mensagem"]
    assert cs._regra_rotulos({"seg": ["Mobile", "Road"]}, "x") == [] and cs._regra_rotulos(None, "x") == []


# ---------------------------------------------------------------- caso real: os 5 HTML de 01/12 reprovam
@pytest.mark.skipif(not (RODADA_0112 / "consumo_tecnico.html").exists(), reason="HTML de 01/12 fora do git")
def test_html_da_rodada_de_0112_reprova(tmp_path):
    for f in RODADA_0112.glob("*.html"):
        shutil.copy(f, tmp_path / f.name)
    probs = cs.qualidade_relatorios(tmp_path, tmp_path / "auditoria.html")
    ids = _ids(probs)
    for esperado in ("como_acertamos_mes_imaturo", "fora_desta_versao_kpi2", "ultimo_mes_incompleto",
                     "alertas_mes_imaturo", "forecast_vendas_outra_rodada", "h1_zero_sem_diagnostico",
                     "percentual_como_fracao", "valor_cru", "diario_sem_atraso", "auditoria_texto_antigo",
                     "rotulos_quase_duplicados"):
        assert esperado in ids, esperado
    assert {p["arquivo"] for p in probs} == {"consumo_tecnico.html", "consumo_executivo.html", "vendas_tecnico.html",
                                            "vendas_executivo.html", "auditoria.html"}     # os 5 reprovam
    assert all(p["mensagem"] for p in probs)
    assert cs.main(["--html", str(tmp_path)]) == 1
    import json
    j = json.loads((tmp_path / "conferencia.json").read_text(encoding="utf-8"))
    assert len(j["qualidade"]) == len(probs)


def test_modo_html_aprova_relatorios_atuais(pasta_atual):
    assert cs.main(["--html", str(pasta_atual)]) == 0
    assert (pasta_atual / "conferencia.json").exists()


# ---------------------------------------------------------------- medidas (D40)
@pytest.fixture
def saida_medidas(consumo_atual, tab_vendas, tmp_path):
    """Pasta saida/ com as origens e as 3 tabelas de medidas, como o notebook grava."""
    pasta = tmp_path / "saida"
    pasta.mkdir()
    t = {**consumo_atual, **tab_vendas}
    for nome in ("forecast_consumo", "forecast_vendas", "acompanhamento_diario", "vendas_mensal", "alertas",
                 "resumo_cliente", "pct_achieved"):
        if nome in t and isinstance(t[nome], pd.DataFrame):
            t[nome].to_parquet(pasta / f"{nome}.parquet")
    rel = medidas.gravar({"medidas_consumo": medidas.consumo(t), "medidas_vendas": medidas.vendas(t),
                          "medidas_diario": medidas.diario(t["acompanhamento_diario"])}, pasta)
    assert not rel["reprovadas"], rel
    return pasta


def _carregar(pasta):
    return {k: pd.read_parquet(pasta / f"{k}.parquet") for k in ("medidas_consumo", "medidas_vendas", "medidas_diario")}


def test_medidas_conferem(saida_medidas):
    r = cs.conferir_medidas(saida_medidas)
    assert r["problemas"] == [], r["problemas"]
    assert set(r["arquivos"]) == {"medidas_consumo", "medidas_vendas", "medidas_diario"}
    assert r["totais"]["medidas_consumo"]["Consumo previsto p50"] > 0


def test_medidas_acusa_catalogo_total_e_falta(saida_medidas):
    m = _carregar(saida_medidas)
    mc = m["medidas_consumo"]
    mc.loc[mc["medida"] == "Consumo Real", "medida"] = "Consumo real (antigo)"
    alvo = (mc["medida"] == "Consumo previsto p50") & (mc["recorte"] == "total") & mc["periodo"].isna()
    mc.loc[alvo, "valor"] = mc.loc[alvo, "valor"] * 2
    mc.to_parquet(saida_medidas / "medidas_consumo.parquet")
    mv = m["medidas_vendas"]
    mv = mv[mv["medida"] != "Faturamento previsto 3 meses"]
    mv.to_parquet(saida_medidas / "medidas_vendas.parquet")
    probs = cs.conferir_medidas(saida_medidas)["problemas"]
    txt = " | ".join(probs)
    assert "Consumo real (antigo)" in txt and "fora do catálogo" in txt
    assert "Consumo previsto p50" in txt and "Faturamento previsto 3 meses" in txt


def test_medidas_do_diario_sem_atraso(saida_medidas):
    md = _carregar(saida_medidas)["medidas_diario"]
    leitura = pd.Timestamp(md["data_leitura"].iloc[0])
    frac = leitura.day / leitura.days_in_month
    prev = md.loc[md["medida"] == "Previsto do mês (p50)", ["recorte", "recorte_valor", "valor"]]
    esp = md["medida"] == "Esperado até a leitura"
    md.loc[esp, "valor"] = md.loc[esp].merge(prev, on=["recorte", "recorte_valor"], how="left")["valor_y"].to_numpy() * frac
    md.to_parquet(saida_medidas / "medidas_diario.parquet")
    probs = cs.conferir_medidas(saida_medidas)["problemas"]
    assert any("atraso" in p for p in probs), probs


def test_main_grava_medidas_e_qualidade_no_json(saida_medidas, tmp_path):
    import json
    cs.main(["--fabric", str(saida_medidas), "--local", str(tmp_path / "sem_ref")])   # G4 reprova: faltam saídas
    j = json.loads((saida_medidas / "conferencia.json").read_text(encoding="utf-8"))
    assert j["medidas"]["problemas"] == [] and len(j["medidas"]["arquivos"]) == 3 and j["qualidade"] == []


def test_sem_medidas_nao_quebra(tmp_path):
    r = cs.conferir_medidas(tmp_path)
    assert r["arquivos"] == [] and r["problemas"] == []
