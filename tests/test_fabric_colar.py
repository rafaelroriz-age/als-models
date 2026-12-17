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
    # T114: 34 com pendencias_cadastro (o pacote já estava no teto de 32)
    # arquivo maior que a célula vai em pedaços (`_gravar(..., anexar=True)`): nenhuma célula passa de 25 KB
    # 02/12: o fecho inclui os imports `src.*` das células dos notebooks (manifesto e cia.) -> 39 células
    # 09/12 (T151): churn_segmento.py entra no pacote -> 43 células
    # 09/12 (T152): perda_progressiva.py (seção dos relatórios) entra no pacote -> 45 células
    assert 2 <= len(cel) <= 46 and all(len(c) < 25_000 for c in cel)
    ns = {}
    for txt in cel:  # as células rodam em sequência, na mesma sessão; só trocamos o destino e o chdir
        exec(txt.replace("/tmp/als_bundle", base.as_posix()).replace("os.chdir(str(_B))", "pass"), ns)  # noqa: S102
    gravados = {p.relative_to(base).as_posix() for p in base.rglob("*.py")}
    assert {"src/pipeline/dev.py", "src/serving/contrato.py", "src/__init__.py"} <= gravados
    for rel in gravados:
        esperado = fabric_bundle._com_logo((RAIZ / rel).read_text(encoding="utf-8"))   # só o logo muda (D35)
        assert (base / rel).read_text(encoding="utf-8") == esperado.replace(chr(13) + chr(10), chr(10))


def test_pacote_gera_arquivos_manifesto_e_ipynb(tmp_path):
    res = fabric_colar.main(["--saida", str(tmp_path), "--todos"])
    assert set(res) == {"als_49_diagnostico", "als_53_diagnostico_segmento_lab", "als_kpi_completo", "als_kpi_backtest", "als_kpi_diario",
                        "als_kpi_avaliacao_agente", "als_kpi_vendas",
                        "als_kpi_registro_cenario", "als_kpi_mensal", "als_kpi_sem_primeiro_envio",
                        "als_58_alinhamento_segmento", "als_60_aderencia_hierarquica", "als_kpi_frequencia_real"}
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
    assert "Formato das saídas (G4)" in md and "Total mensal" in md and "nan" not in md.lower()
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


# ---------------------------------------------------------------- D38: 3 notebooks (T93, T94, T96)
def _codigo_nb(nb):
    return [("".join(c["source"])) for c in nb["cells"] if c["cell_type"] == "code"]


def test_pacote_padrao_so_tem_os_3_notebooks_e_limpa_os_antigos(tmp_path):
    fabric_colar.main(["--saida", str(tmp_path), "--todos"])
    res = fabric_colar.main(["--saida", str(tmp_path)])
    assert set(res) == set(fabric_colar.PRINCIPAIS) == {"als_kpi_mensal", "als_kpi_diario", "als_kpi_backtest"}
    sobra = {p.name for p in tmp_path.iterdir()}
    assert sobra == {*res, *(f"{n}.ipynb" for n in res)}


def test_mensal_junta_kpi1_e_kpi2_com_parametros_unicos():
    nb = fabric_bundle.construir_mensal()
    cods = _codigo_nb(nb)
    for c in cods:
        ast.parse(c)
        assert not violacoes(c), c[:80]
    param = [c for c in nb["cells"] if c["metadata"].get("tags") == ["parameters"]]
    assert len(param) == 1
    nomes = [n.targets[0].id for n in ast.parse("".join(param[0]["source"])).body if isinstance(n, ast.Assign)]
    assert len(nomes) == len(set(nomes))
    assert {"meses_historico", "meses_historico_vendas", "horizonte", "horizonte_forecast", "gravar_gold",
            "schema_gold", "pasta"} <= set(nomes)
    tudo = chr(10).join(cods)
    # KPI 1 inteiro antes do KPI 2; o KPI 2 recomeça a sessão e não reaproveita `res` do KPI 1
    assert tudo.index("dev.gerar(") < tudo.index("auditoria.auditar_saida(") < tudo.index("# Etapa V1")
    # T165: unidades, máquinas a reativar e KPIs (Etapa 2b) depois da rodada e antes dos relatórios; janelas no padrão
    assert tudo.index("dev.gerar(") < tudo.index("# Etapa R3 (T159)") < tudo.index("relatorio_executivo.gerar(")
    assert {"segmentos_sazonais", "janelas_familia", "reativar_max_amostras"} <= set(nomes)
    assert 'os.environ.get("ALS_JANELAS_FAMILIA", "")' not in "".join(param[0]["source"])
    assert "res_vendas = vendas.montar(" in tudo and "vendas.saidas_contrato(res_vendas" in tudo
    assert "src/pipeline/vendas.py" in tudo and "src/serving/auditoria.py" in tudo
    # fontes de src/ sem repetição: cada arquivo gravado uma vez (pedaços extras só com anexar=True)
    primeiros = [ln for ln in tudo.splitlines() if ln.startswith("print('src/") and ln.endswith("')")]
    assert len(primeiros) == len(set(primeiros)) >= 40
    assert all(len(c) < 25_000 for c in cods)


def test_parametros_de_producao_so_com_a_opcao(tmp_path):
    padrao = fabric_colar.parametros_producao(fabric_bundle.construir_mensal(), None, False)
    p0 = "".join(next(c for c in padrao["cells"] if c["metadata"].get("tags") == ["parameters"])["source"])
    assert 'os.environ.get("ALS_GRAVAR_GOLD", "0")' in p0 and 'os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")' in p0
    fabric_colar.main(["--saida", str(tmp_path), "--producao"])
    for nome in ("als_kpi_mensal", "als_kpi_diario"):
        par = (tmp_path / nome / "01_parametros.py").read_text(encoding="utf-8")
        assert 'os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")' in par and 'os.environ.get("ALS_GRAVAR_GOLD", "1")' in par
        ns = {}
        exec(par, ns)  # noqa: S102
        assert ns["schema_gold"] == "ds_forecast" and ns["gravar_gold"] == "1"
    assert "gravar_gold" not in (tmp_path / "als_kpi_backtest" / "01_parametros.py").read_text(encoding="utf-8")
    man = (tmp_path / "als_kpi_mensal" / "MANIFESTO.md").read_text(encoding="utf-8")
    assert "KPI 2 começa na célula" in man and "ds_forecast" in man


def test_diario_termina_com_a_checagem_dos_4_relatorios():
    cods = _codigo_nb(fabric_bundle.construir_diario())
    assert "totais_relatorio.conferir(PASTA_4" in cods[-1] and "raise RuntimeError" in cods[-1]
    assert "T_INICIO" in chr(10).join(cods) and "src/serving/totais_relatorio.py" in chr(10).join(cods)


def test_d40_sem_semantico_com_medidas_e_verificacao_da_gold():
    """D40: nenhum notebook da operação usa sempy; mensal e diário gravam as medidas e terminam conferindo a Gold."""
    mensal = _codigo_nb(fabric_bundle.construir_mensal())
    diario = _codigo_nb(fabric_bundle.construir_diario())
    for cods in (mensal, diario, _codigo_nb(fabric_bundle.construir_backtest())):
        tudo = chr(10).join(cods)
        assert "sempy" not in tudo and "refresh_dataset" not in tudo and "evaluate_dax" not in tudo
    m = chr(10).join(mensal)
    assert "src/serving/medidas.py" in m and "src/serving/verificar_gold.py" in m
    assert m.index('{"medidas_consumo": med_consumo}') < m.index("# Etapa V1") < m.index('{"medidas_vendas": med_vendas}')
    assert "verificar_gold.verificar(" in mensal[-1] and "raise RuntimeError" in mensal[-1]
    d = chr(10).join(diario)
    assert '{"medidas_diario": med_diario}' in d
    assert "verificar_gold.conferir(" in diario[-1] and "totais_relatorio.conferir(PASTA_4" in diario[-1]


def test_todo_import_src_das_celulas_esta_embutido():
    """02/12: `from src.serving import manifesto` (T131) falhou no Fabric porque o módulo não entrou no pacote."""
    for construir in (fabric_bundle.construir_mensal, fabric_bundle.construir_diario, fabric_bundle.construir_backtest,
                      fabric_bundle.construir_vendas):
        nb = construir()
        cods = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
        embutidos = "\n".join(t for t in cods if "_gravar(" in t)
        for t in cods:
            if "_gravar(" in t:
                continue
            for m in fabric_bundle.imports_src(t):
                rel = m.replace(".", "/")
                existe = (RAIZ / f"{rel}.py").exists() or (RAIZ / rel / "__init__.py").exists()
                if existe:
                    assert f"'{rel}.py'" in embutidos or f"'{rel}/__init__.py'" in embutidos, (construir.__name__, m)


# ---------------------------------------------------------------- T62: modo --arquivo (código como zip em Files/)
def test_modo_arquivo_zip_identico_a_src_e_notebooks_curtos(tmp_path):
    import hashlib
    import zipfile
    res = fabric_colar.main(["--saida", str(tmp_path), "--arquivo"])
    assert set(res) == set(fabric_colar.PRINCIPAIS)
    z = zipfile.ZipFile(tmp_path / fabric_colar.ZIP_NOME)
    nomes = set(z.namelist())
    versao = json.loads(z.read("VERSAO.json"))
    arqs = nomes - {"VERSAO.json"}
    assert {"src/__init__.py", "src/pipeline/dev.py", "src/serving/gold.py", "src/serving/medidas.py",
            "src/pipeline/vendas.py", "src/pipeline/backtest_fabric.py", "src/serving/relatorio_backtest.py"} <= arqs
    h = hashlib.sha256()
    for rel in sorted(arqs):
        txt = z.read(rel).decode("utf-8")
        esperado = fabric_bundle._com_logo((RAIZ / rel).read_text(encoding="utf-8")).replace(chr(13) + chr(10), chr(10))
        assert txt == esperado, rel                      # idêntico a src/ (só o logo é embutido, D35)
        assert not violacoes(txt), rel
        h.update(rel.encode() + b"\0" + txt.encode("utf-8") + b"\0")
    assert versao["hash"] == h.hexdigest() and versao["arquivos"] == len(arqs)
    # notebooks curtos: parâmetros + carregador + etapas, sem as células de fontes embutidas
    for nome, linhas in res.items():
        cods = _codigo_nb(json.loads((tmp_path / f"{nome}.ipynb").read_text(encoding="utf-8")))
        assert not any("_gravar(" in c for c in cods)
        assert sum("ZipFile" in c for c in cods) == 1
        for c in cods:
            ast.parse(c)
            assert not violacoes(c)
        assert len(linhas) < len(_codigo_nb(fabric_bundle.construir_mensal() if nome == "als_kpi_mensal"
                                              else fabric_bundle.construir_diario() if nome == "als_kpi_diario"
                                              else fabric_bundle.construir_backtest()))


def test_carregador_extrai_confere_versao_e_falha_se_adulterado(tmp_path, monkeypatch):
    fabric_colar.main(["--saida", str(tmp_path / "p"), "--arquivo"])
    carregador = fabric_colar.CARREGADOR.replace("/tmp/als_bundle", (tmp_path / "b").as_posix()).replace(
        "os.chdir(str(_B))", "pass")
    monkeypatch.setenv("ALS_ZIP_CODIGO", str(tmp_path / "p"))
    monkeypatch.setattr(sys, "path", list(sys.path))
    exec(carregador, {})  # noqa: S102
    assert (tmp_path / "b" / "src" / "pipeline" / "dev.py").exists()
    (tmp_path / "p" / fabric_colar.ZIP_NOME).unlink()
    with __import__("pytest").raises(FileNotFoundError):
        exec(carregador, {})  # noqa: S102


def test_modo_celulas_continua_padrao(tmp_path):
    res = fabric_colar.main(["--saida", str(tmp_path)])
    assert not (tmp_path / fabric_colar.ZIP_NOME).exists()
    assert any("_gravar(" in c for c in _codigo_nb(json.loads((tmp_path / "als_kpi_diario.ipynb").read_text(encoding="utf-8"))))
    assert set(res) == set(fabric_colar.PRINCIPAIS)
