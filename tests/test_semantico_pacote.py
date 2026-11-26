"""D35: pacote do Caio para criar os dois semânticos (scripts/semantico_pacote.py)."""
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import semantico_pacote as sp  # noqa: E402
from fabric_guard import violacoes  # noqa: E402

from src.serving.semantico import gerar as gs  # noqa: E402


@pytest.fixture(scope="module")
def pacote(tmp_path_factory):
    d = tmp_path_factory.mktemp("sem")
    sp.gerar(d, "gold_als", "ep.sql.exemplo", "lh-123")
    return d


def test_pacote_tem_os_dois_modelos_nas_duas_variantes(pacote):
    nomes = {p.name for p in pacote.iterdir()}
    assert {"als_consumo.SemanticModel", "als_consumo_directlake.SemanticModel", "als_vendas.SemanticModel",
            "als_vendas_directlake.SemanticModel", "prep_ai", "verificar_gold.py", "conferencia_dax.md",
            "roteiro_caio.md"} <= nomes
    for s in gs.SEMANTICOS.values():
        assert (pacote / "prep_ai" / s.nome / "instrucoes_ia.md").exists()


def test_schema_endpoint_e_lakehouse_preenchidos_so_no_pacote(pacote):
    for s in gs.SEMANTICOS.values():
        pasta = pacote / s.pasta_directlake.name / "definition"
        assert "schemaName: gold_als" in (pasta / "tables" / f"{s.fatos[0]}.tmdl").read_text(encoding="utf-8")
        expr = (pasta / "expressions.tmdl").read_text(encoding="utf-8")
        assert "ep.sql.exemplo" in expr and "lh-123" in expr and "<endpoint" not in expr
        # a definição versionada segue com marcadores (o repositório é público)
        git = (s.pasta_directlake / "definition" / "expressions.tmdl").read_text(encoding="utf-8")
        assert "<endpoint-sql-do-lakehouse>" in git and "ep.sql.exemplo" not in git


def test_celula_de_verificacao_so_le(pacote):
    codigo = (pacote / "verificar_gold.py").read_text(encoding="utf-8")
    compile(codigo, "verificar_gold.py", "exec")
    assert not violacoes(codigo)
    assert "SHOW TABLES IN" in codigo and "saveAsTable" not in codigo and ".write" not in codigo
    for s in gs.SEMANTICOS.values():
        for t in gs.tabelas_gold(s):
            assert f"'{t}'" in codigo, t


class _Df:
    def __init__(self, df):
        self.df = df
        self.columns = list(df.columns)

    def count(self):
        return len(self.df)

    def selectExpr(self, expr):
        col = re.match(r"max\((\w+)\)", expr).group(1)
        return _Primeiro(self.df[col].max())


class _Primeiro:
    def __init__(self, v):
        self.v = v

    def first(self):
        return (self.v,)


class _Spark:
    def __init__(self, tabelas):
        self.tabelas = tabelas

    def sql(self, q):
        assert q.startswith("SHOW TABLES IN gold_als")

        class R:
            def collect(s, tabelas=self.tabelas):
                return [{"namespace": "gold_als", "tableName": t, "isTemporary": False} for t in tabelas]
        return R()

    def table(self, nome):
        return _Df(self.tabelas[nome.split(".", 1)[1]])


def _gold_completa():
    cols = {}
    for s in gs.SEMANTICOS.values():
        for t, info in sp.esperado(s).items():
            df = pd.DataFrame({c: [pd.Timestamp("2026-11-01")] for c in info["colunas"]})
            cols[t] = df
    return cols


def _rodar(spark, capsys):
    codigo = sp.codigo_verificacao("gold_als")
    exec(compile(codigo, "verificar_gold.py", "exec"), {"spark": spark})
    return capsys.readouterr().out


def test_verificacao_diz_pronto_com_a_gold_completa(capsys):
    out = _rodar(_Spark(_gold_completa()), capsys)
    assert re.search(r"^PRONTO als_consumo", out, re.M) and re.search(r"^PRONTO als_vendas", out, re.M)
    assert "NÃO PRONTO" not in out


def test_verificacao_acusa_tabela_e_coluna_faltando(capsys):
    gold = _gold_completa()
    del gold["als_fc_forecast_vendas"]                                   # T60 ainda não gravou
    gold["als_fc_vendas_mensal"] = gold["als_fc_vendas_mensal"].drop(columns=["kit"])
    out = _rodar(_Spark(gold), capsys)
    assert re.search(r"^PRONTO als_consumo", out, re.M) and re.search(r"^NÃO PRONTO als_vendas", out, re.M)
    assert "FALTA a tabela als_fc_forecast_vendas" in out and "faltam colunas ['kit']" in out


def test_conferencia_dax_usa_medidas_que_existem_e_o_schema(pacote):
    texto = (pacote / "conferencia_dax.md").read_text(encoding="utf-8")
    assert "gold_als.als_fc_vendas_mensal" in texto and "<schema_gold>" not in texto
    for nome, itens in sp.CONFERENCIAS.items():
        medidas = {m.nome for m in gs.medidas(gs.semantico(nome))}
        for rotulo, medida, sql in itens:
            assert medida.strip("[]") in medidas, f"{nome}: {medida}"
            assert sql.lstrip().upper().startswith("SELECT") and not violacoes(sql.format(s="gold_als")), rotulo


def test_roteiro_em_ordem_fixa(pacote):
    t = (pacote / "roteiro_caio.md").read_text(encoding="utf-8")
    ordem = [t.index(x) for x in ("## 0.", "## 1.", "## 2.", "## 3.", "## 4.")]
    assert ordem == sorted(ordem)
    assert "als_consumo" in t and "als_vendas" in t and "gold_als" in t and "T60" in t


def test_scripts_web_para_modelo_vazio(pacote):
    """Modelo vazio criado no serviço: conexão OneLake, todas as tabelas e medidas, e os relacionamentos à parte."""
    nl, tab = chr(10), chr(9)
    for sem in gs.SEMANTICOS.values():
        pasta = pacote / "web" / sem.modelo
        um = (pasta / "1_tabelas_e_medidas.tmdl").read_text(encoding="utf-8")
        dois = (pasta / "2_relacionamentos.tmdl").read_text(encoding="utf-8")
        assert um.startswith("createOrReplace" + nl * 2 + tab)
        assert dois.startswith("createOrReplace" + nl * 2 + tab + "relationship ")
        assert "AzureStorage.DataLake(" in um and "Sql.Database" not in um and "<id-do-workspace>" in um
        linhas = um.split(nl)
        for nome in (*sem.fatos, *sem.dimensoes):
            assert f"{tab}table {nome}" in linhas and f"entityName: als_fc_{nome}" + nl in um
        assert f"{tab}table Medidas" in linhas
        assert sum(ln.startswith(tab * 2 + "measure ") for ln in linhas) == len(gs.medidas(sem))
        assert all(ln.startswith(tab) or not ln for ln in linhas[1:])
        assert not any(ln.startswith(tab + "relationship") for ln in linhas)
        assert sum(ln.startswith(tab + "relationship ") for ln in dois.split(nl)) >= 4
