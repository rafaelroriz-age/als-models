"""T136: os 4 relatórios em português claro, sem estrangeirismo e, nos executivos, sem jargão técnico.

- glossário único (`src/serving/glossario.py`) usado pelos 4 relatórios;
- `conferir_saida.py --html` ganha a checagem `estrangeirismo` (e `jargao` nos executivos), que reprova os HTML de
  01/12 (data/resultados/resultados_0112_1949, fora do git) e aprova os gerados pelo código atual;
- os números não mudam: a impressão numérica dos 4 HTML do caso sintético é a mesma de antes da T136
  (`tests/t136_numeros_antes.json`, gravada com o código anterior; regravar só com ALS_T136_GRAVAR=1).
"""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from tests.numeros_relatorio import numeros_pasta
from tests.test_qualidade_relatorios import consumo_atual, pasta_atual, tab_vendas  # noqa: F401  (fixtures)
from tests.test_relatorio_executivo import tabelas as tab_consumo  # noqa: F401  (fixture)
from tests.test_vendas import dados  # noqa: F401  (fixture)

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import conferir_saida as cs  # noqa: E402

ANTES = Path(__file__).with_name("t136_numeros_antes.json")
RODADA_0112 = Path(os.environ.get("ALS_PASTA_DADOS", RAIZ / "data")) / "resultados/resultados_0112_1949"


# ---------------------------------------------------------------- os números não mudam
def test_numeros_iguais_aos_de_antes_da_t136(pasta_atual):  # noqa: F811
    atual = numeros_pasta(pasta_atual)
    if os.environ.get("ALS_T136_GRAVAR") == "1":
        ANTES.write_text(json.dumps(atual, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    antes = json.loads(ANTES.read_text(encoding="utf-8"))
    assert set(atual) == set(antes) == set(cs.RELATORIOS)
    for arq in cs.RELATORIOS:
        a, b = antes[arq], json.loads(json.dumps(atual[arq], sort_keys=True))
        for parte in ("totais", "payload", "vendas", "figuras", "tabelas"):
            assert b[parte] == a[parte], (arq, parte)
        # texto: nenhum número novo; os que saíram são só os de sigla ou de termo trocado (ex.: "top 10")
        novos = set(b["texto"]) - set(a["texto"])
        assert not novos, (arq, sorted(novos))


# ---------------------------------------------------------------- glossário único
def test_glossario_acha_estrangeirismo_e_jargao():
    from src.serving import glossario as g
    t = "% Achieved 82%; churn; Forecast; backtest; benchmark; Top 10 quedas; gap; lgbm; LightGBM; baseline"
    a = g.achados(t)
    assert set(a) == {"estrangeirismo"}
    assert sum(a["estrangeirismo"].values()) == 10
    assert g.achados("faixa p10–p90, WAPE 18%, G4, D3, H1, T53, quantil 75%, horizonte, gate, nivel, sem_segmento") == {}
    j = g.achados("faixa p10–p90, WAPE 18%, G4, D3, H1, T53, quantil 75%, horizonte, gate, nivel, sem_segmento",
                  executivo=True)["jargao"]
    for termo in ("p10", "p90", "WAPE", "G4", "D3", "H1", "T53", "quantil", "horizonte", "gate", "nivel", "sem_segmento"):
        assert termo in j, termo
    # português comum não conta: topo, nível, gaveta, previsão, cor #D97941, ano 2026
    assert g.achados("no topo, nível segmento, gaveta, previsão, #D97941, 2026, Grupo 4", executivo=True) == {}
    assert g.sugestao("Achieved") == g.PCT_POTENCIAL and g.sugestao("p50", True).startswith("cenário")


def test_nome_proprio_uma_vez_entre_parenteses():
    from src.serving import glossario as g
    assert g.achados("Regra da planilha comercial (Forecast 27). Depois, só planilha comercial.") == {}
    assert g.achados("Forecast 27 sem parênteses") != {}
    assert g.achados("planilha comercial (Forecast 27) e de novo (Forecast 27)")["estrangeirismo"] == {"Forecast": 1}


def test_rotulos_do_glossario():
    from src.serving import glossario as g
    assert g.segmento("sem_segmento") == g.SEM_SEGMENTO and g.segmento("Mobile") == "Mobile"
    assert g.modelo("lgbm") == g.MODELO_ML and g.modelo("media_movel_12+abc") == "média dos últimos 12 meses"
    assert g.modelo("ingenuo_sazonal_dev").startswith("repetição") and g.modelo("xyz") == "xyz"
    assert g.maiores(10) == "10 maiores"
    for rot in (*g.CLASSES.values(), *g.ALERTAS.values(), *g.COMPONENTES.values(), *g.ROTULOS_JS.values(),
                *g.MODELOS.values()):
        assert g.achados(rot, executivo=True) == {}, rot     # o próprio glossário passa na checagem


def test_os_4_relatorios_usam_o_glossario():
    from src.serving import glossario as g
    from src.serving import relatorio_executivo, relatorio_vendas, viz_als
    assert relatorio_executivo.CLASSES is g.CLASSES and relatorio_executivo.ALERTAS is g.ALERTAS
    assert relatorio_vendas.COMPONENTES is g.COMPONENTES
    assert json.dumps(g.ROTULOS_JS, ensure_ascii=False) in viz_als.JS_BASE    # window.ALS.G no JavaScript


def test_relatorios_atuais_com_rotulos_do_glossario(pasta_atual):  # noqa: F811
    from src.serving import glossario as g
    txt = {a: cs.textos_visiveis((pasta_atual / a).read_text(encoding="utf-8")) for a in cs.RELATORIOS}
    assert g.PCT_POTENCIAL in txt["consumo_tecnico.html"]
    assert g.ROTULOS_JS["pct_pot"] in txt["consumo_executivo.html"]          # pelo JavaScript (window.ALS.G)
    assert g.FAIXA in txt["consumo_executivo.html"] and g.FAIXA in txt["vendas_executivo.html"]
    assert g.PERDA_CLIENTES in txt["vendas_executivo.html"] and g.PERDA_CLIENTES in txt["vendas_tecnico.html"]
    assert g.TESTE_PASSADO in txt["consumo_tecnico.html"] and g.TESTE_PASSADO in txt["vendas_tecnico.html"]
    assert g.maiores(10) in txt["consumo_tecnico.html"]
    for a in cs.RELATORIOS:
        assert g.achados(txt[a], executivo="executivo" in a) == {}, (a, g.achados(txt[a], "executivo" in a))


# ---------------------------------------------------------------- checagem no conferir_saida
def test_literais_js_le_textos_e_ignora_regex_e_comentario():
    js = ("const a='% Achieved',b=\"churn\";// backtest no comentário\n"
          "const esc=s=>s.replace(/[&<>\"']/g,c=>c);/* gap */"
          "x.textContent=`Faixa ${fi(o.p10)}–${fi(o.p90)} (${ok?'calibrada':`soma ${n}`})`;")
    lit = cs._literais_js(js)
    assert "% Achieved" in lit and "churn" in lit and "calibrada" in lit and "soma  " in lit
    assert any(x.startswith("Faixa ") for x in lit)
    assert not any("backtest" in x or "gap" in x for x in lit)


def test_textos_visiveis_inclui_js_dados_e_graficos_e_ignora_code_e_plotly():
    h = ("<html><body><p>Texto <code>forecast_consumo</code> visível</p>"
         "<script id='plotly-embutido'>var x='Achieved backtest';</script>"
         "<script>el.textContent='Top 10 clientes';</script>"
         "<script type=\"application/json\" data-plot=\"g\">{\"data\":[{\"type\":\"bar\",\"name\":\"churn\","
         "\"x\":[1],\"y\":[2]}],\"layout\":{}}</script>"
         "<script>window.ALS_VENDAS={\"dims\":{\"seg\":[\"sem_segmento\"]}};</script></body></html>")
    t = cs.textos_visiveis(h)
    assert "Top 10 clientes" in t and "churn" in t and "sem_segmento" in t
    assert "forecast_consumo" not in t and "Achieved" not in t
    probs = cs._regra_linguagem(h, "vendas_executivo.html")
    assert {p["checagem"] for p in probs} == {"estrangeirismo", "jargao"}
    assert cs._regra_linguagem(h, "vendas_tecnico.html")[0]["checagem"] == "estrangeirismo"
    assert len(cs._regra_linguagem(h, "vendas_tecnico.html")) == 1      # jargão só nos executivos


@pytest.mark.skipif(not (RODADA_0112 / "consumo_tecnico.html").exists(), reason="HTML de 01/12 fora do git")
def test_html_de_0112_reprova_por_estrangeirismo_e_jargao(tmp_path):
    for f in RODADA_0112.glob("*.html"):
        shutil.copy(f, tmp_path / f.name)
    probs = [p for p in cs.qualidade_relatorios(tmp_path) if p["checagem"] in ("estrangeirismo", "jargao")]
    por = {(p["arquivo"], p["checagem"]) for p in probs}
    assert {(a, "estrangeirismo") for a in cs.RELATORIOS} <= por                  # os 4 reprovam
    assert {("consumo_executivo.html", "jargao"), ("vendas_executivo.html", "jargao")} <= por
    assert not {a for a, c in por if c == "jargao"} - {"consumo_executivo.html", "vendas_executivo.html"}
    msg = " ".join(p["mensagem"] for p in probs)
    for termo in ("Achieved", "churn", "backtest", "benchmark", "lgbm", "p10", "D3"):
        assert f'"{termo}"' in msg, termo
    assert cs.main(["--html", str(tmp_path)]) == 1


def test_relatorios_atuais_passam_na_checagem_de_linguagem(pasta_atual):  # noqa: F811
    probs = [p for p in cs.qualidade_relatorios(pasta_atual) if p["checagem"] in ("estrangeirismo", "jargao")]
    assert probs == [], probs
