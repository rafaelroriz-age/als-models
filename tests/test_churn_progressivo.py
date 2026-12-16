"""T152 (docs_fabric/37 R1–R3): churn progressivo por família, equipamento e compartimento, Gold, medidas e relatórios."""
import base64
import gzip
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.models import churn as ch
from src.serving import contrato, glossario, gold, medidas

CORTE = pd.Timestamp("2026-10-01")


def _comp() -> pd.DataFrame:
    """10 compartimentos, 6 equipamentos, 4 clientes. Última amostra antes do corte de 01/10/2026."""
    linhas = [  # compartimento, equipamento, entidade, segmento, família, tipo, última amostra
        ("c1", "e1", "A", "mining", "F1", "MOTOR", "2026-09-10"),       # ativo
        ("c2", "e1", "A", "mining", "F1", "TRANSMISSAO", "2026-02-05"),  # 8 meses: cortado (e1 segue ativo)
        ("c3", "e1", "A", "mining", "F1", "HIDRAULICO", None),           # nunca coletado: fora do corte
        ("c4", "e2", "A", "mining", "F1", "MOTOR", "2025-12-01"),        # e2 parou; o cliente A segue ativo
        ("c5", "e2", "A", "mining", "F1", "TRANSMISSAO", "2025-11-20"),
        ("c6", "e3", "A", "mining", "F2", "MOTOR", "2026-08-01"),        # ativo
        ("c7", "e4", "B", "grains", "F2", "MOTOR", "2026-03-15"),        # 7 meses: dentro da janela de F2 (9)
        ("c8", "e4", "B", "grains", "F2", "TRANSMISSAO", "2026-03-15"),
        ("c9", "e5", "C", "mining", "F1", "MOTOR", "2025-01-10"),        # cliente C parou por inteiro
        ("c10", "e6", "D", "grains", "F1", "MOTOR", "2026-01-10"),       # cliente D em pausa sazonal (T141)
    ]
    df = pd.DataFrame(linhas, columns=["compartimento_id", "equipamento_id", "entidade", "segmento", "familia",
                                       "tipo_compartimento", "ultima"])
    df["ultima"] = pd.to_datetime(df["ultima"])
    return df


JAN_F2 = pd.Series({"F2": 9.0})


def _classificar(**kw):
    return ch.classificar_progressivo(_comp(), CORTE, janelas_familia=kw.pop("jf", JAN_F2),
                                      pausa=kw.pop("pausa", {"D"}), **kw)


def test_meses_desde_conta_meses_de_calendario_ate_o_corte():
    m = ch.meses_desde(pd.Series(pd.to_datetime(["2026-09-30", "2026-09-01", "2025-10-15", None])), CORTE)
    assert list(m[:3]) == [1, 1, 12] and np.isnan(m[3])


def test_classifica_compartimento_e_equipamento_na_escada_do_churn():
    comp, eq = _classificar()
    s = comp.set_index("compartimento_id")["situacao"]
    assert s["c1"] == "ativo" and s["c2"] == "cortado" and s["c3"] == "nunca_coletado"
    assert s["c4"] == s["c5"] == "parado" and s["c9"] == "parado" and s["c10"] == "pausa"
    assert s["c7"] == s["c8"] == "ativo"                       # janela da família sazonal (9 meses)
    e = eq.set_index("equipamento_id")["etapa"]
    assert dict(e) == {"e1": "corte_compartimento", "e2": "equipamento_parado", "e3": "ativo", "e4": "ativo",
                       "e5": "cliente_parado", "e6": "pausa_sazonal"}
    assert set(e) <= set(ch.ETAPAS_EQUIPAMENTO) and set(s) <= set(ch.SITUACOES_COMPARTIMENTO)


def test_sem_janela_da_familia_a_regua_base_corta_o_sazonal():
    comp, eq = _classificar(jf=None)
    e = eq.set_index("equipamento_id")["etapa"]
    assert e["e4"] == "cliente_parado"                          # 7 meses > 6 da régua base
    assert (comp["origem_janela"] == "base").all()


def test_janela_do_segmento_vale_quando_a_familia_nao_tem():
    comp, eq = _classificar(jf=None, janelas_segmento=pd.Series({"grains": 8.0}))
    assert eq.set_index("equipamento_id").loc["e4", "etapa"] == "ativo"
    o = comp.set_index("compartimento_id")["origem_janela"]
    assert o["c7"] == "segmento" and o["c1"] == "base"


def test_amostra_no_corte_ou_depois_nao_conta():
    c = _comp()
    c.loc[c["compartimento_id"] == "c9", "ultima"] = pd.Timestamp("2026-10-05")   # futuro: ignorado
    comp, eq = ch.classificar_progressivo(c, CORTE, janelas_familia=JAN_F2, pausa={"D"})
    assert comp.set_index("compartimento_id").loc["c9", "situacao"] == "nunca_coletado"
    assert eq.set_index("equipamento_id").loc["e5", "etapa"] == "nunca_coletado"


def test_janelas_familia_da_tabela_da_calculadora():
    freq = pd.DataFrame({"familia": ["Colhedora de cana", "Colhedora de cana", "Pá", "Escavadeira", "Sem"],
                         "meses_ano": [9.0, 6.0, 12.0, 0.0, 6.0],
                         "familia_equipamento_id": ["10;11", "10", "20", "30", ""]})
    j = ch.janelas_familia(freq)
    assert j["10"] == 9.0          # o bloco mais sazonal da família manda: 12 − 6 + 3
    assert j["11"] == 6.0          # 12 − 9 + 3 = 6
    assert j["20"] == 6.0 and j["30"] == 6.0     # contínua e sem dado de uso: régua base
    assert "" not in j.index and len(j) == 4
    assert ch.janelas_familia(None).empty


def test_janelas_familia_ignora_de_para_baixo():
    """T154: só de-para alto ou médio dá janela; o baixo fica na lista de validação da Bianca (38 §3.1)."""
    freq = pd.DataFrame({"familia": ["Cana", "Harvester", "Forwarder"], "meses_ano": [9.0, 9.0, 3.0],
                         "familia_equipamento_id": ["10", "12", "12;13"],
                         "de_para": ["casado_alta", "casado_média", "casado_baixa"]})
    j = ch.janelas_familia(freq)
    assert j.to_dict() == {"10": 6.0, "12": 6.0}       # o Forwarder (3 meses, baixa) não manda no id 12


def test_pacote_leva_as_janelas_da_familia_no_parametro():
    """No Fabric o pacote não leva specs/: as janelas vão no padrão do parâmetro `janelas_familia`."""
    from scripts import fabric_bundle
    freq = pd.read_csv(Path("specs/frequencia_coleta_familias.csv"), dtype={"familia_equipamento_id": str})
    esperado = ch.janelas_familia(freq)
    assert len(esperado) > 0
    nb = fabric_bundle.construir_aderencia()
    param = [c for c in nb["cells"] if c["metadata"].get("tags") == ["parameters"]][0]
    fonte = "".join(param["source"]) if isinstance(param["source"], list) else param["source"]
    linha = [x for x in fonte.splitlines() if x.startswith("janelas_familia")][0]
    ns = {"os": __import__("os")}
    exec(linha, ns)
    assert {k: float(v) for k, v in json.loads(ns["janelas_familia"]).items()} == esperado.to_dict()


def test_tabela_soma_e_aderencia_pela_soma():
    comp, eq = _classificar()
    t = ch.tabela_progressivo(comp, eq, CORTE)
    tot = t[t["nivel"] == "total"].iloc[0]
    assert tot["equipamentos"] == 6 and tot["equipamentos_corte_compartimento"] == 1
    assert tot["equipamentos_parados"] == 1 and tot["equipamentos_cliente_parado"] == 1
    assert tot["equipamentos_pausa_sazonal"] == 1 and tot["equipamentos_ativos"] == 2
    assert tot["compartimentos_cadastrados"] == 10 and tot["compartimentos_coletados"] == 8
    assert tot["aderencia"] == pytest.approx(0.8)
    assert (tot["compartimentos_ativos"], tot["compartimentos_cortados"], tot["compartimentos_parados"],
            tot["compartimentos_pausa"], tot["compartimentos_nunca_coletados"]) == (4, 1, 3, 1, 1)
    assert (tot["clientes"], tot["clientes_corte_compartimento"], tot["clientes_equipamento_parado"],
            tot["clientes_parados"]) == (4, 1, 1, 1)
    assert tot["compartimentos_janela_familia"] == 3                       # c6, c7, c8 (família F2)
    seg = t[t["nivel"] == "segmento"]
    num = [c for c in ch.COLUNAS_PROGRESSIVO if c not in ("nivel", "segmento", "familia", "tipo_compartimento",
                                                           "aderencia", "base", "data_corte")]
    assert (seg[num].sum() == tot[num]).all()                              # segmentos somam o total
    for nivel, col in (("familia", "familia"), ("compartimento", "tipo_compartimento")):
        porseg = t[(t["nivel"] == nivel) & (t["segmento"] != ch.TODOS)]
        todos = t[(t["nivel"] == nivel) & (t["segmento"] == ch.TODOS)]
        assert (porseg.groupby(col)["compartimentos_cadastrados"].sum().sort_index()
                == todos.set_index(col)["compartimentos_cadastrados"].sort_index()).all()
    f1 = t[(t["nivel"] == "familia") & (t["segmento"] == "mining") & (t["familia"] == "F1")].iloc[0]
    assert f1["equipamentos"] == 3 and f1["compartimentos_cortados"] == 1
    mo = t[(t["nivel"] == "compartimento") & (t["segmento"] == ch.TODOS) & (t["tipo_compartimento"] == "MOTOR")].iloc[0]
    assert mo["compartimentos_cadastrados"] == 6 and mo["equipamentos"] == 6


def test_proxy_da_base_equipamento_mes():
    base = pd.DataFrame({"equipamento_id": [1, 1, 2, 3], "entidade": ["A", "A", "A", "B"],
                         "periodo": pd.to_datetime(["2026-09-01", "2025-12-01", "2025-11-01", "2027-01-01"]),
                         "compartimentos": [2, 3, 2, 4]})
    c = ch.compartimentos_proxy(base, CORTE)
    assert len(c) == 5 and set(c["familia"]) == {ch.SEM} and set(c["tipo_compartimento"]) == {ch.SEM}
    comp, eq = ch.classificar_progressivo(c.assign(segmento="mining"), CORTE)
    e = eq.set_index("equipamento_id")["etapa"]
    assert e["1"] == "corte_compartimento" and e["2"] == "equipamento_parado"   # 3º compartimento parou em dez/25
    assert "3" not in e.index                                                   # só amostra depois do corte


def test_contrato_gold_e_validacao():
    comp, eq = _classificar()
    t = ch.tabela_progressivo(comp, eq, CORTE)
    k = contrato.contrato("churn_progressivo")
    assert list(t.columns) == k.nomes() == ch.COLUNAS_PROGRESSIVO
    assert contrato.aprovado(contrato.validar("churn_progressivo", t))
    plano = gold.especificar("churn_progressivo", t, "gold")
    assert plano.tabela == "gold.als_fc_churn_progressivo" and plano.condicao == "data_corte = DATE'2026-10-01'"
    assert "churn_progressivo" not in contrato.CONTRATOS          # fora do G4 do pipeline mensal
    ruim = t.copy()
    ruim.loc[0, "nivel"] = "cliente"
    assert not contrato.aprovado(contrato.validar("churn_progressivo", ruim))


def _tab() -> pd.DataFrame:
    comp, eq = _classificar()
    return ch.tabela_progressivo(comp, eq, CORTE)


def test_medidas_do_churn_progressivo():
    m = medidas.consumo({"churn_progressivo": _tab()})
    v = lambda n, r="total", x=medidas.TODOS: medidas.valor(m, n, r, x)   # noqa: E731
    assert v("Equipamentos parados (perda progressiva)") == 1
    assert v("Equipamentos com compartimento cortado") == 1
    assert v("Compartimentos cortados") == 1
    assert v("Clientes reduzindo a coleta") == 1                           # só o A (C parou, D é pausa)
    assert v("Aderência hierárquica", "segmento", "mining") == pytest.approx(5 / 7)
    assert v("Compartimentos cortados", "familia", "F1") == 1
    assert v("Equipamentos parados (perda progressiva)", "compartimento", "MOTOR") == 1
    novas = {"Equipamentos parados (perda progressiva)", "Equipamentos com compartimento cortado",
             "Compartimentos cortados", "Clientes reduzindo a coleta"}
    assert novas <= set(medidas.SO_PYTHON)
    assert contrato.aprovado(contrato.validar("medidas_consumo", m))


def test_medidas_sem_a_tabela_nao_mudam():
    assert medidas.consumo({}).empty or "Compartimentos cortados" not in set(medidas.consumo({})["medida"])


def test_rotulos_em_portugues_claro():
    for r in (glossario.PERDA_PROGRESSIVA, glossario.EQUIP_PARADOS, glossario.EQUIP_CORTE, glossario.COMP_CORTADOS,
              glossario.CLIENTES_REDUZINDO, glossario.ADERENCIA, *ch.ROTULOS_ETAPA.values()):
        assert not glossario.achados(r, executivo=True), r


# ---------------------------------------------------------------- relatórios
@pytest.fixture(scope="module")
def saidas():
    from src.pipeline import dev
    from tests.test_dev import CORTE as C, DESDE, entradas
    a, c, ac = entradas()
    s = dev.gerar(dev.series_mensais(a, c, ac, DESDE, C), C, h=12, base_min_alerta=0, n_boot=20)
    out = {k: s[k] for k in ("forecast_consumo", "resumo_cliente", "alertas", "pct_achieved")}
    segs = list(s["resumo_cliente"]["segmento"].dropna().astype(str).unique())[:2]
    comp = _comp()
    comp["segmento"] = np.where(comp["segmento"] == "mining", segs[0], segs[-1])
    cp, eq = ch.classificar_progressivo(comp, CORTE, janelas_familia=JAN_F2, pausa={"D"})
    return out, ch.tabela_progressivo(cp, eq, CORTE), segs


def test_tecnico_tem_a_secao_por_segmento_familia_e_compartimento(saidas):
    from src.serving import relatorio as rel
    s, cp, segs = saidas
    r = rel.resumo(s, extras={"churn_progressivo": cp})
    f = r["fatos"]
    assert f["pp_equip_parados"] == 1 and f["pp_equip_corte"] == 1 and f["pp_comp_cortados"] == 1
    assert f["pp_aderencia"] == pytest.approx(0.8)
    seg = r["perda_prog_segmento"]
    assert set(seg["segmento"]) == {glossario.segmento(x) for x in segs}
    assert seg[glossario.EQUIP_PARADOS].sum() == 1
    assert len(r["perda_prog_familia"]) == 2 and len(r["perda_prog_compartimento"]) == 3
    h, md = rel.html(s, extras={"churn_progressivo": cp}), rel.markdown(s, extras={"churn_progressivo": cp})
    assert "sec-perda-progressiva" in h and glossario.PERDA_PROGRESSIVA.capitalize() in md
    from src.serving.relatorio_texto import nota_perda_progressiva
    assert not glossario.achados(nota_perda_progressiva(f))


def test_tecnico_sem_a_tabela_nao_muda(saidas):
    from src.serving import relatorio as rel
    s, cp, _ = saidas
    com, sem = rel.resumo(s, extras={"churn_progressivo": cp}), rel.resumo(s)
    assert set(com) - set(sem) == {"perda_prog_segmento", "perda_prog_familia", "perda_prog_compartimento"}
    assert {k: v for k, v in com["fatos"].items() if not k.startswith("pp_")} == sem["fatos"]
    assert "sec-perda-progressiva" not in rel.html(s)


def _dados(h: str) -> dict:
    b64 = re.search(r'<script id="payload" type="text/plain">([^<]+)</script>', h).group(1)
    return json.loads(gzip.decompress(base64.b64decode(b64)))


def test_executivo_leva_as_linhas_por_segmento_e_o_js_usa_o_filtro(saidas):
    from src.serving import relatorio_executivo as rx
    s, cp, segs = saidas
    t = rx.de_saidas({**s, "churn_progressivo": cp})
    assert "churn_progressivo" in t
    p = rx.payload(t)
    pp = p["pp"]
    assert {p["dims"]["seg"][i] for i in pp["fam"]["s"]} == {glossario.segmento(x) for x in segs}
    assert sum(pp["fam"]["par"]) == 1 and sum(pp["comp"]["cad"]) == 10       # só linhas por segmento (somáveis)
    assert pp["rotulos"]["equip_parados"] == glossario.EQUIP_PARADOS
    h = rx.html(t)
    assert 'id="g-pp"' in h
    corpo = h.split("function renderPerdaProg")[1].split("\n}")[0]
    assert "sel.seg" in corpo
    sem = rx.payload(rx.de_saidas(s))
    assert "pp" not in sem and {k: v for k, v in p.items() if k != "pp"} == sem
    assert 'id="g-pp"' not in rx.html(rx.de_saidas(s))


def test_executivo_le_a_tabela_da_pasta(saidas, tmp_path):
    from src.serving import relatorio_executivo as rx
    s, cp, _ = saidas
    for nome in ("forecast_consumo", "resumo_cliente"):
        s[nome].to_parquet(tmp_path / f"{nome}.parquet")
    arq = tmp_path / contrato.contrato("churn_progressivo").arquivo
    arq.parent.mkdir(parents=True, exist_ok=True)
    pd.concat([cp.assign(data_corte=CORTE - pd.DateOffset(months=1)), cp]).to_parquet(arq)
    t = rx.ler_tabelas(pasta=tmp_path)
    assert (pd.to_datetime(t["churn_progressivo"]["data_corte"]) == CORTE).all()
    assert "MAX(data_corte)" in rx.sql_entrada("churn_progressivo", "gold.als_fc_churn_progressivo")


def _node_pp(pp: dict, dims_seg: list, cenas: list[dict]) -> list[dict]:
    """Roda o `renderPerdaProg` do executivo no node com um DOM falso; devolve o HTML e a nota de cada cena."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    from src.serving.relatorio_executivo_js import JS
    i = JS.index("function renderPerdaProg(")
    fn = JS[i:JS.index("\n}\n", i) + 2]
    src = ("const esc=s=>String(s),fi=v=>String(Math.round(v)),fp=v=>(100*v).toFixed(1)+'%';"
           "const els={};const document={getElementById:id=>(els[id]=els[id]||{innerHTML:'',textContent:''})};"
           f"const D={{pp:{json.dumps(pp)},dims:{{seg:{json.dumps(dims_seg)}}}}};let sel={{}},modo={{}};\n" + fn
           + f"const out=[];for(const c of {json.dumps(cenas)}){{sel={{seg:new Set(c.seg)}};modo={{pp:c.modo}};"
           "renderPerdaProg({});out.push({html:els['g-pp'].innerHTML,nota:els['g-pp-nota'].textContent});}"
           "console.log(JSON.stringify(out));")
    r = subprocess.run([node, "-e", src], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_perda_progressiva_soma_so_os_segmentos_do_filtro(saidas):
    from src.serving import relatorio_executivo as rx
    s, cp, segs = saidas
    p = rx.payload(rx.de_saidas({**s, "churn_progressivo": cp}))
    i_min, i_gr = (p["dims"]["seg"].index(glossario.segmento(x)) for x in (segs[0], segs[-1]))
    todos, so_min, comp, seg = _node_pp(p["pp"], p["dims"]["seg"], [
        {"seg": [], "modo": "fam"}, {"seg": [i_min], "modo": "fam"}, {"seg": [], "modo": "comp"},
        {"seg": [i_gr], "modo": "seg"}])
    lin = lambda h: re.findall(r"<tr[^>]*><td>([^<]+)</td><td class=\"r\">(\d+)</td>", h)   # noqa: E731
    # sem filtro: F1 (e1, e2, e5, e6) e F2 (e3, e4) e o total de 6 equipamentos
    assert dict(lin(todos["html"])) == {"F1": "4", "F2": "2", "Total": "6"}
    assert dict(lin(so_min["html"])) == {"F1": "3", "F2": "1", "Total": "4"}      # só o segmento do A e do C
    assert dict(lin(comp["html"]))["MOTOR"] == "6" and dict(lin(comp["html"]))["Total"] == "6"
    assert dict(lin(seg["html"])) == {glossario.segmento(segs[-1]): "2", "Total": "2"}
    assert "Só o filtro de segmento" in todos["nota"]


def test_notebook_e_pacote_levam_o_churn_progressivo_e_a_gold():
    import ast
    from pathlib import Path

    from scripts import fabric_bundle
    nb = Path("notebooks/50_dev/als_60_aderencia_hierarquica.py").read_text(encoding="utf-8")
    ast.parse(nb)
    assert "ch.classificar_progressivo" in nb and "gold.gravar" in nb and "churn_progressivo.parquet" in nb
    assert "saveAsTable" not in nb                      # a escrita fica só no src/serving/gold.py (prefixo als_fc_)
    pac = json.dumps(fabric_bundle.construir_aderencia(), ensure_ascii=False)
    assert "def tabela_progressivo" in pac and "def gravar(spark" in pac
    for arq in ("notebooks/50_dev/als_50_pre_consultas.py", "notebooks/relatorio/relatorio_saidas.py"):
        ast.parse(Path(arq).read_text(encoding="utf-8"))
