"""T73 + D35: semânticos DirectLake sobre als_fc_*, descrições, sinônimos, Prep data for AI e o que a Gold precisa gravar."""
import json
import re

import pandas as pd
import pytest

from src.serving import gold, gold_semantico as gsem
from src.serving.contrato import contrato
from src.serving.semantico import gerar as gs, linguagem
from tests.test_semantico import ler_modelo

SEMS = list(gs.SEMANTICOS.values())
IDS = [s.nome for s in SEMS]


@pytest.fixture(scope="module", params=SEMS, ids=IDS)
def sem(request):
    return request.param


def _descricoes(texto):
    """nome do objeto → tem `///` logo acima (colunas, medidas e a própria tabela)."""
    linhas = texto.splitlines()
    out = {}
    for i, l in enumerate(linhas):
        m = re.match(r"^\t?(table|column|measure) ('(?:[^']|'')+'|[^ =]+)", l)
        if m:
            out[(m.group(1), m.group(2).strip("'"))] = i > 0 and linhas[i - 1].lstrip("\t").startswith("///")
    return out


@pytest.mark.parametrize("modo", ["import", "directlake"])
def test_tudo_tem_descricao(sem, modo):
    for p in (sem.pasta(modo) / "definition" / "tables").glob("*.tmdl"):
        sem_desc = [k for k, ok in _descricoes(p.read_text(encoding="utf-8")).items() if not ok and k[1] != "vazio"]
        assert not sem_desc, f"{p.name}: {sem_desc}"


def test_directlake_versionado_le_als_fc_com_dimensoes(sem):
    tabelas, rels, expr = ler_modelo(sem.pasta_directlake / "definition")
    assert "Sql.Database(\"<endpoint-sql-do-lakehouse>\"" in expr
    for nome in [*sem.fatos, *sem.dimensoes]:
        part = tabelas[nome]["particoes"][nome]
        assert part["entityName"] == gold.PREFIXO + nome and part["schemaName"] == "ds_forecast"
    assert len(rels) == len(gs.relacoes(sem))


def test_schema_preenchido_so_fora_do_git(tmp_path):
    with pytest.raises(SystemExit):
        gs.main(["--modo", "directlake", "--schema", "gold_als"])
    gs.main(["--modo", "directlake", "--schema", "gold_als", "--saida", str(tmp_path)])
    t = (tmp_path / "als_consumo_directlake.SemanticModel/definition/tables/resumo_cliente.tmdl").read_text(encoding="utf-8")
    assert "schemaName: gold_als" in t and "entityName: als_fc_resumo_cliente" in t
    v = (tmp_path / "als_vendas_directlake.SemanticModel/definition/tables/vendas_mensal.tmdl").read_text(encoding="utf-8")
    assert "schemaName: gold_als" in v and "entityName: als_fc_vendas_mensal" in v
    assert not (tmp_path / "als_consumo.SemanticModel").exists()     # só o modo pedido


def test_so_um_modelo_quando_pedido(tmp_path):
    gs.main(["--semantico", "vendas", "--modo", "directlake", "--saida", str(tmp_path)])
    assert [p.name for p in tmp_path.iterdir()] == ["als_vendas_directlake.SemanticModel"]


def test_medidas_leem_so_o_corte_mais_recente(sem):
    corte = {"forecast_consumo": "data_corte", "pct_achieved": "data_corte", "forecast_vendas": "data_corte",
             "backtest_metricas": "data_corte", "resumo_cliente": "data_corte", "vendas_mensal": "data_corte",
             "vendas_parametros": "data_corte", "vendas_classes": "data_corte",
             "acompanhamento_diario": "data_leitura"}
    for m in (m for m in gs.medidas(sem) if m.pasta != "Contexto"):   # medidas de contexto só leem filtros
        for t in set(re.findall(r"\b(" + "|".join(corte) + r")\[", m.dax)):
            assert f"{t}[{corte[t]}]" in m.dax, f"{m.nome}: sem filtro de {corte[t]} em {t}"


def _entidades(sem):
    texto = (sem.pasta_import / "definition/cultures/pt-BR.tmdl").read_text(encoding="utf-8")
    assert texto.startswith("cultureInfo pt-BR") and "contentType: json" in texto
    return json.loads(texto.split("linguisticMetadata =", 1)[1].split("contentType", 1)[0])


def test_cultura_pt_br_com_sinonimos_validos(sem):
    js = _entidades(sem)
    cols, meds = gs.colunas_do_modelo(sem), [m.nome for m in gs.medidas(sem)]
    assert js["Language"] == "pt-BR" and len(js["Entities"]) >= 20
    for ent in js["Entities"].values():
        b = ent["Definition"]["Binding"]
        if b["ConceptualEntity"] == "Medidas":
            assert b["ConceptualProperty"] in meds
        else:
            assert b["ConceptualEntity"] in cols
            assert b.get("ConceptualProperty") is None or b["ConceptualProperty"] in cols[b["ConceptualEntity"]]
        assert ent["Terms"]
    assert "ref cultureInfo pt-BR" in (sem.pasta_import / "definition/model.tmdl").read_text(encoding="utf-8")


def test_todo_sinonimo_declarado_cai_em_algum_modelo():
    """Nenhum sinônimo some calado: cada chave de SINONIMOS existe em ao menos um dos dois modelos."""
    vivos = set()
    for s in SEMS:
        for ent in _entidades(s)["Entities"].values():
            b = ent["Definition"]["Binding"]
            vivos.add((b["ConceptualEntity"], b.get("ConceptualProperty")))
    for alvo in linguagem.SINONIMOS:
        tabela, _, prop = alvo.partition(".")
        assert (tabela, prop or None) in vivos, alvo


def test_prep_ai_versionado_e_coerente(sem):
    for nome, texto in gs.prep_ai(sem).items():
        assert (sem.pasta_prep_ai / nome).read_text(encoding="utf-8") == texto, nome
    cols = gs.colunas_do_modelo(sem)
    resp = linguagem.respostas(sem.nome)
    assert resp
    for r in resp:
        assert r["tabela"] in cols and set(r["campos"]) <= set(cols[r["tabela"]]), r["pergunta"]
    esq = json.loads((sem.pasta_prep_ai / "esquema_ia.json").read_text(encoding="utf-8"))
    assert all("versao_modelo" not in c and "entidade_chave" not in c for c in esq["tabelas"].values())
    instrucoes = linguagem.instrucoes_ia(sem.nome)
    assert "TAT" in instrucoes and len(instrucoes) < 10_000


def test_instrucoes_nao_misturam_os_kpis():
    assert "EBIT" in linguagem.instrucoes_ia("vendas") and "Faturamento" not in linguagem.instrucoes_ia("consumo").replace(
        "Faturamento: está no modelo de vendas", "")
    assert "als_consumo" in linguagem.instrucoes_ia("vendas") and "als_vendas" in linguagem.instrucoes_ia("consumo")
    assert not any(r["tabela"] == "forecast_vendas" for r in linguagem.respostas("consumo"))
    assert {r["tabela"] for r in linguagem.respostas("vendas")} >= {"forecast_vendas", "vendas_mensal"}


def _saidas():
    fc = pd.DataFrame({"nivel": ["segmento", "cliente", "equipamento"], "entidade_id": ["Agro", "c1", "e1"],
                       "entidade_nome": ["Agro", "Cli 1", "equip e1"], "cliente_id": [None, "c1", "c1"],
                       "segmento": "Agro", "segmento_origem": [None, "zoho", "zoho"], "granularidade": "mes",
                       "periodo": pd.Timestamp("2026-10-01"), "realizado": 1.0, "prev_p10": None, "prev_p50": None, "prev_p90": None, "potencial": None,
                       "potencial_p10": None, "potencial_p90": None, "data_corte": pd.Timestamp("2026-11-01"),
                       "versao_modelo": "m"})
    al = pd.DataFrame({"tipo": ["churn"], "nivel": ["equipamento"], "entidade_id": ["e2"], "entidade_nome": ["E2"],
                       "cliente_id": ["c2"], "segmento": ["Mineração"], "segmento_origem": ["zoho"], "periodo": [pd.Timestamp("2026-10-01")],
                       "valor_atual": [9.0], "valor_base": [5.0], "variacao_pct": [None], "detalhe": ["x"]})
    return {"forecast_consumo": fc, "alertas": al}


def test_chaves_derivadas_iguais_as_formulas_m():
    s = _saidas()
    fc = gsem.com_chaves("forecast_consumo", s["forecast_consumo"])
    assert list(fc["entidade_chave"]) == ["segmento|Agro", "cliente|c1", "equipamento|e1"]
    assert list(fc["cliente_chave"]) == [None, "c1", "c1"]      # if nivel = cliente then entidade_id else cliente_id
    for nome, derivadas in gsem.DERIVADAS_GOLD.items():
        assert [n for n, _ in derivadas] == [c.nome for c in gs.DERIVADAS[nome]], nome
    # fato do modelo sem chave derivada não pode aparecer na Gold com coluna a mais
    for nome in {n for s_ in SEMS for n in s_.fatos} - set(gsem.DERIVADAS_GOLD):
        assert not gs.DERIVADAS.get(nome), nome


def test_dimensoes_e_plano_da_gold():
    s = _saidas()
    dims = gsem.dimensoes(s)
    assert set(dims["dim_cliente"]["cliente_id"]) == {"c1", "c2"}
    assert set(dims["dim_segmento"]["segmento"]) == {"Agro", "Mineração"}
    assert dims["dim_periodo"]["data"].min() == pd.Timestamp("2026-10-01") and len(dims["dim_periodo"]) == 31
    assert dims["dim_entidade"]["entidade_chave"].is_unique
    for d, k in gsem.CONTRATOS_DIM.items():
        assert list(dims[d].columns) == k.nomes()
        p = gold.especificar(d, dims[d], "gold")
        assert p.tabela == f"gold.als_fc_{d}" and p.condicao is None    # dimensão: substitui inteira
    prep = gsem.preparar(s)
    p = gold.especificar("forecast_consumo", prep["forecast_consumo"], "gold")
    assert [c[0] for c in p.colunas][-2:] == ["entidade_chave", "cliente_chave"]
    assert gold.especificar("forecast_consumo", s["forecast_consumo"], "gold").colunas[-1][0] == "versao_modelo"


def test_dimensoes_cobrem_o_periodo_do_faturamento_realizado():
    """O calendário da Gold vai do 1º mês de qualquer saída presente (consumo, diário e vendas)."""
    s = _saidas()
    s["vendas_mensal"] = pd.DataFrame({"periodo": [pd.Timestamp("2026-07-01")]})
    assert gsem.dimensoes(s)["dim_periodo"]["data"].min() == pd.Timestamp("2026-07-01")


def test_gold_de_vendas_nao_regrava_as_dimensoes():
    """As dimensões saem só da rodada de consumo: a rodada de vendas não pode substituí-las por uma versão menor."""
    vm = pd.DataFrame({"periodo": [pd.Timestamp("2026-07-01")]})
    assert set(gsem.preparar({"vendas_mensal": vm})) == {"vendas_mensal"}
    assert contrato("vendas_mensal").coluna_particao == "data_corte"
