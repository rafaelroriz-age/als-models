"""T73: semântico DirectLake sobre als_fc_*, descrições, sinônimos, Prep data for AI e o que a Gold precisa gravar."""
import json
import re

import pandas as pd
import pytest

from src.serving import gold, gold_semantico as gsem
from src.serving.contrato import CONTRATOS
from src.serving.semantico import gerar as gs, linguagem
from tests.test_semantico import ler_modelo


@pytest.fixture(scope="module")
def dl():
    return ler_modelo(gs.PASTA_DIRECTLAKE / "definition")


def _descricoes(texto):
    """nome do objeto → tem `///` logo acima (colunas, medidas e a própria tabela)."""
    linhas = texto.splitlines()
    out = {}
    for i, l in enumerate(linhas):
        m = re.match(r"^\t?(table|column|measure) ('(?:[^']|'')+'|[^ =]+)", l)
        if m:
            out[(m.group(1), m.group(2).strip("'"))] = i > 0 and linhas[i - 1].lstrip("\t").startswith("///")
    return out


@pytest.mark.parametrize("pasta", [gs.PASTA_MODELO, gs.PASTA_DIRECTLAKE])
def test_tudo_tem_descricao(pasta):
    for p in (pasta / "definition" / "tables").glob("*.tmdl"):
        sem = [k for k, ok in _descricoes(p.read_text(encoding="utf-8")).items() if not ok and k[1] != "vazio"]
        assert not sem, f"{p.name}: {sem}"


def test_directlake_versionado_le_als_fc_com_dimensoes(dl):
    tabelas, rels, expr = dl
    assert "Sql.Database(\"<endpoint-sql-do-lakehouse>\"" in expr
    for nome in [*CONTRATOS, *(d.nome for d in gs.DIMENSOES)]:
        part = tabelas[nome]["particoes"][nome]
        assert part["entityName"] == gold.PREFIXO + nome and part["schemaName"] == "<schema_gold>"
    assert len(rels) == len(gs.RELACOES)
    assert gs.arquivos("directlake") == {r: (gs.PASTA_DIRECTLAKE / r).read_text(encoding="utf-8")
                                         for r in gs.arquivos("directlake")}


def test_schema_preenchido_so_fora_do_git(tmp_path):
    with pytest.raises(SystemExit):
        gs.main(["--modo", "directlake", "--schema", "gold_als"])
    gs.main(["--modo", "directlake", "--schema", "gold_als", "--saida", str(tmp_path)])
    t = (tmp_path / "definition/tables/resumo_cliente.tmdl").read_text(encoding="utf-8")
    assert "schemaName: gold_als" in t and "entityName: als_fc_resumo_cliente" in t


def test_medidas_leem_so_o_corte_mais_recente():
    for m in (m for m in gs.MEDIDAS if m.pasta != "Contexto"):   # medidas de contexto só leem filtros
        tabelas = set(re.findall(r"\b(forecast_consumo|pct_achieved|forecast_vendas|backtest_metricas|resumo_cliente)\[",
                                 m.dax))
        for t in tabelas:
            assert f"{t}[data_corte]" in m.dax, f"{m.nome}: sem filtro de data_corte em {t}"


def test_cultura_pt_br_com_sinonimos_validos():
    texto = (gs.PASTA_MODELO / "definition/cultures/pt-BR.tmdl").read_text(encoding="utf-8")
    assert texto.startswith("cultureInfo pt-BR") and "contentType: json" in texto
    js = json.loads(texto.split("linguisticMetadata =", 1)[1].split("contentType", 1)[0])
    cols, meds = gs.colunas_do_modelo(), [m.nome for m in gs.MEDIDAS]
    assert js["Language"] == "pt-BR" and len(js["Entities"]) >= 40
    for ent in js["Entities"].values():
        b = ent["Definition"]["Binding"]
        if b["ConceptualEntity"] == "Medidas":
            assert b["ConceptualProperty"] in meds
        else:
            assert b["ConceptualEntity"] in cols
            assert b.get("ConceptualProperty") is None or b["ConceptualProperty"] in cols[b["ConceptualEntity"]]
        assert ent["Terms"]
    assert "ref cultureInfo pt-BR" in (gs.PASTA_MODELO / "definition/model.tmdl").read_text(encoding="utf-8")
    # todo sinônimo declarado aponta para um objeto existente (nenhum some calado)
    assert len(js["Entities"]) == len(linguagem.SINONIMOS)


def test_prep_ai_versionado_e_coerente():
    for nome, texto in gs.prep_ai().items():
        assert (gs.PASTA_PREP_AI / nome).read_text(encoding="utf-8") == texto, nome
    cols = gs.colunas_do_modelo()
    for r in linguagem.RESPOSTAS_VERIFICADAS:
        assert r["tabela"] in cols and set(r["campos"]) <= set(cols[r["tabela"]]), r["pergunta"]
    esq = json.loads((gs.PASTA_PREP_AI / "esquema_ia.json").read_text(encoding="utf-8"))
    assert all("versao_modelo" not in c and "entidade_chave" not in c for c in esq["tabelas"].values())
    assert "TAT" in linguagem.INSTRUCOES_IA and len(linguagem.INSTRUCOES_IA) < 10_000


def _saidas():
    fc = pd.DataFrame({"nivel": ["segmento", "cliente", "equipamento"], "entidade_id": ["Agro", "c1", "e1"],
                       "entidade_nome": ["Agro", "Cli 1", "equip e1"], "cliente_id": [None, "c1", "c1"],
                       "segmento": "Agro", "granularidade": "mes", "periodo": pd.Timestamp("2026-10-01"),
                       "realizado": 1.0, "prev_p10": None, "prev_p50": None, "prev_p90": None, "potencial": None,
                       "potencial_p10": None, "potencial_p90": None, "data_corte": pd.Timestamp("2026-11-01"),
                       "versao_modelo": "m"})
    al = pd.DataFrame({"tipo": ["churn"], "nivel": ["equipamento"], "entidade_id": ["e2"], "entidade_nome": ["E2"],
                       "cliente_id": ["c2"], "segmento": ["Mineração"], "periodo": [pd.Timestamp("2026-10-01")],
                       "valor_atual": [9.0], "valor_base": [5.0], "variacao_pct": [None], "detalhe": ["x"]})
    return {"forecast_consumo": fc, "alertas": al}


def test_chaves_derivadas_iguais_as_formulas_m():
    s = _saidas()
    fc = gsem.com_chaves("forecast_consumo", s["forecast_consumo"])
    assert list(fc["entidade_chave"]) == ["segmento|Agro", "cliente|c1", "equipamento|e1"]
    assert list(fc["cliente_chave"]) == [None, "c1", "c1"]      # if nivel = cliente then entidade_id else cliente_id
    for nome, derivadas in gsem.DERIVADAS_GOLD.items():
        assert [n for n, _ in derivadas] == [c.nome for c in gs.DERIVADAS[nome]], nome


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
