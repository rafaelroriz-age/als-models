"""Pacote de colagem (docs_fabric/17 e 18): uma célula por arquivo, ordem estável, código idêntico ao de src/."""
import ast
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import fabric_bundle  # noqa: E402
import fabric_colar  # noqa: E402
from fabric_guard import violacoes  # noqa: E402


def test_cada_celula_de_codigo_compila_e_passa_na_barreira():
    for nb in (fabric_colar._nb_diagnostico(), fabric_colar._nb_paises(), fabric_bundle.construir(dividir=True), fabric_bundle.construir_vendas()):
        for c in nb["cells"]:
            if c["cell_type"] == "code":
                txt = "".join(c["source"])
                ast.parse(txt)
                assert not violacoes(txt), txt[:80]


def test_celulas_de_fonte_reproduzem_src_exatamente(tmp_path):
    nb = fabric_bundle.construir(dividir=True)
    base = tmp_path / "als_bundle"
    cel = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code" and "_gravar(" in "".join(c["source"])]
    # T43: o pipeline mensal embute o backtest/modelos (lgbm, theta, calibração) -> ~12 células de fonte (15 com a T66)
    # arquivo maior que a célula vai em pedaços (`_gravar(..., anexar=True)`): nenhuma célula passa de 25 KB
    assert 2 <= len(cel) <= 28 and all(len(c) < 25_000 for c in cel)
    ns = {}
    for txt in cel:  # as células rodam em sequência, na mesma sessão; só trocamos o destino e o chdir
        exec(txt.replace("/tmp/als_bundle", base.as_posix()).replace("os.chdir(str(_B))", "pass"), ns)  # noqa: S102
    gravados = {p.relative_to(base).as_posix() for p in base.rglob("*.py")}
    assert {"src/pipeline/dev.py", "src/serving/contrato.py", "src/__init__.py"} <= gravados
    for rel in gravados:
        esperado = fabric_bundle._com_logo((RAIZ / rel).read_text(encoding="utf-8"))   # só o logo muda (D35)
        assert (base / rel).read_text(encoding="utf-8") == esperado.replace(chr(13) + chr(10), chr(10))


def test_pacote_gera_arquivos_manifesto_e_ipynb(tmp_path):
    res = fabric_colar.main(["--saida", str(tmp_path)])
    assert set(res) == {"als_49_diagnostico", "als_53_diagnostico_segmento_lab", "als_kpi_completo", "als_kpi_backtest", "als_kpi_diario",
                        "als_kpi_avaliacao_agente", "als_kpi_vendas",
                        "als_kpi_registro_cenario"}
    for nome, linhas in res.items():
        pasta = tmp_path / nome
        assert (pasta / "MANIFESTO.md").exists()
        arqs = sorted(p.name for p in pasta.iterdir() if p.name != "MANIFESTO.md")
        assert arqs == sorted(a for a, *_ in linhas)
        assert arqs == sorted(arqs)  # ordem de colagem = ordem alfabética
        nb = json.loads((tmp_path / f"{nome}.ipynb").read_text(encoding="utf-8"))
        assert sum(c["cell_type"] == "code" for c in nb["cells"]) == len(linhas)
        assert all(b < 25 * 1024 for _, _, b, _ in linhas)  # nenhuma célula gigante para colar
    assert not any(c["cell_type"] == "code" and "".join(c["source"]).lstrip().startswith(('"""', "'''"))
                   for c in json.loads((tmp_path / "als_kpi_completo.ipynb").read_text(encoding="utf-8"))["cells"])


def test_bundle_antigo_continua_igual():
    um = fabric_bundle.construir()
    assert sum("_FONTES" in "".join(c["source"]) for c in um["cells"]) == 1


def test_pipeline_le_datas_antigas_do_parquet():
    """Fabric real (05/11): data 0001-01-01 em data_coleta abortava o toPandas por READ_ANCIENT_DATETIME."""
    nb = fabric_bundle.construir(dividir=True)
    codigo = chr(10).join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert "datetimeRebaseModeInRead" in codigo and "int96RebaseModeInRead" in codigo
    assert codigo.index("datetimeRebaseModeInRead") < codigo.index("for nome, sql in dev.sql_fontes")


def test_relatorio_no_notebook_resume_saidas_e_vai_no_pacote():
    import pandas as pd
    sys.path.insert(0, str(RAIZ))
    from src.serving import relatorio
    from src.serving.dashboard import gerar_sintetico
    fc, al = gerar_sintetico()
    s = {"forecast_consumo": fc, "alertas": al}
    md = relatorio.markdown(s)
    assert "Contrato G4" in md and "Total mensal" in md and "nan" not in md.lower()
    assert "<table" in relatorio.html(s)
    nb = fabric_bundle.construir(dividir=True)
    codigo = "".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert "src/serving/relatorio.py" in codigo and "relatorio.markdown(" in codigo
    assert isinstance(relatorio.resumo(s)["tabelas"], pd.DataFrame)


def test_notebook_diario_leve_e_so_grava_o_acompanhamento(tmp_path):
    """T81: als_kpi_diario embute só o necessário (sem backtest/relatório) e só grava acompanhamento_diario."""
    nb = fabric_bundle.construir_diario()
    codigo = chr(10).join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert not violacoes(codigo)
    for c in nb["cells"]:
        if c["cell_type"] == "code":
            ast.parse("".join(c["source"]))
    assert "src/pipeline/acompanhamento.py" in codigo and "src/serving/gold.py" in codigo
    assert "acompanhamento.acompanhamento_diario(" in codigo
    assert 'gold.gravar(spark, {"acompanhamento_diario": diario}' in codigo
    assert "dev.gerar(" not in codigo   # não roda modelo nem regrava as saídas mensais
    assert "src/serving/relatorio_executivo.py" in codigo and "relatorio_executivo.gerar(" in codigo   # D35
    assert sum(c["metadata"].get("tags") == ["parameters"] for c in nb["cells"]) == 1


def test_auditoria_e_a_celula_final_do_kpi_completo():
    """T70: a última célula de código do als_kpi_completo audita os parquet completos e mostra o HTML."""
    nb = fabric_bundle.construir(dividir=True)
    codigo = [("".join(c["source"])) for c in nb["cells"] if c["cell_type"] == "code"]
    assert "auditoria.auditar_saida(" in codigo[-1] and "displayHTML" in codigo[-1]
    tudo = chr(10).join(codigo)
    assert "src/serving/auditoria.py" in tudo and "src/serving/auditoria_html.py" in tudo


def test_pacote_vendas_so_leitura_e_grava_em_saida_vendas():
    """T58: als_kpi_vendas embute src/pipeline/vendas.py, lê por temp view e grava só em saida/vendas."""
    nb = fabric_bundle.construir_vendas()
    codigo = chr(10).join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert "src/pipeline/vendas.py" in codigo and "src/features/crosscheck.py" in codigo
    assert "vendas.sql_fontes(LH)" in codigo and "createOrReplaceTempView" in codigo
    assert '"saida" / "vendas"' in codigo
    # T85: grava as saídas do contrato do als_vendas (G4) e só vai à Gold com gravar_gold e schema_gold (só als_fc_*)
    assert "vendas.gravar_saidas(" in codigo and "gold.gravar(spark, saidas_vendas, schema_gold" in codigo
    assert 'gravar_gold = os.environ.get("ALS_GRAVAR_GOLD", "0")' in codigo and "src/serving/gold.py" in codigo
    assert all(len("".join(c["source"])) < 25_000 for c in nb["cells"])


def test_diagnostico_varre_catalogo_so_lendo(tmp_path):
    """T80: a célula do catálogo só usa SHOW/SELECT/schema, grava o resumo em saida/ e acha coluna e nome casados."""
    from types import SimpleNamespace as NS

    from fabric_deploy import celulas_codigo
    txt = next("".join(c["source"]) for c in celulas_codigo(fabric_colar.DIAG.read_text(encoding="utf-8"))
               if "varrer_catalogo" in "".join(c["source"]))
    assert not violacoes(txt)
    sqls = []

    class Row(dict):
        def __getitem__(self, k):
            return list(self.values())[k] if isinstance(k, int) else dict.__getitem__(self, k)

    def campo(nome, tipo="string"):
        return NS(name=nome, dataType=NS(typeName=lambda tipo=tipo: tipo))

    tabelas = {"bronze_s360": ["amostra", "kit_envio"], "silver_protheus": ["pedidovenda", "notassaida"]}
    campos = {"amostra": [campo("id"), campo("ordem_servico_id"), campo("data_coleta", "timestamp")],
              "kit_envio": [campo("id"), campo("data", "date")], "pedidovenda": [campo("num")]}

    def sql(q):
        sqls.append(q)
        if q.startswith("SHOW SCHEMAS"):
            rows = [Row(namespace=s) for s in tabelas]
        elif q.startswith("SHOW TABLES"):
            sch = q.split("`.`")[-1].strip("`")
            rows = [Row(namespace=sch, tableName=t, isTemporary=False) for t in tabelas[sch]]
        elif "COUNT(*)" in q:
            rows = [Row(n=10)]
        else:
            rows = [Row(mi="2020-01-01", ma="2026-10-31")]
        return NS(collect=lambda: rows)

    spark = NS(sql=sql, table=lambda nome: NS(schema=NS(fields=campos.get(nome.split(".")[-1].strip("`"), []))))
    res = []
    ns = {"spark": spark, "lakehouse": "LakehouseOel", "saida": str(tmp_path), "json": json, "os": __import__("os"),
          "checar": lambda nome, fn: res.append(fn())}
    exec(txt, ns)  # noqa: S102
    assert all(q.startswith(("SHOW", "SELECT")) for q in sqls)
    out = json.loads((tmp_path / "_catalogo_pedidos.json").read_text(encoding="utf-8"))
    achados = {a["tabela"]: a for a in out["achados"]}
    assert set(achados) == {"amostra", "kit_envio", "pedidovenda"}   # notassaida não casa
    assert achados["amostra"]["colunas_casadas"] == ["ordem_servico_id"] and achados["amostra"]["linhas"] == 10
    assert achados["kit_envio"]["min_data"] == "2020-01-01"
