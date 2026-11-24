import re
from pathlib import Path

import pytest

from src.serving.contrato import contrato
from src.serving.semantico import gerar as gs

TIPOS = {"str": "string", "int": "int64", "float": "double", "date": "dateTime", "bool": "boolean"}
SEMS = list(gs.SEMANTICOS.values())
IDS = [s.nome for s in SEMS]


def _nome(texto):
    texto = texto.strip()
    return texto[1:-1].replace("''", "'") if texto.startswith("'") else texto


def ler_tabela(texto):
    """Parser mínimo de TMDL por indentação: colunas (propriedades), medidas (DAX) e partições."""
    tab = {"colunas": {}, "medidas": {}, "particoes": {}}
    atual, corpo = None, None
    for linha in texto.splitlines():
        if not linha.strip() or linha.lstrip().startswith("///"):
            continue
        nivel = len(linha) - len(linha.lstrip("\t"))
        conteudo = linha.strip()
        if nivel == 0:
            tab["nome"] = _nome(conteudo.removeprefix("table "))
        elif nivel == 1:
            corpo = None
            m = re.match(r"(column|measure|partition) ('(?:[^']|'')+'|\S+)(?: = ?(.*))?$", conteudo)
            if not m:
                atual = None
                continue
            tipo, nome, resto = m.group(1), _nome(m.group(2)), (m.group(3) or "")
            if tipo == "column":
                atual = tab["colunas"].setdefault(nome, {})
            elif tipo == "measure":
                atual = tab["medidas"].setdefault(nome, {"dax": resto})
                corpo = "dax"
            else:
                atual = tab["particoes"].setdefault(nome, {"tipo": resto, "fonte": ""})
        elif nivel == 2 and atual is not None:
            corpo = None
            chave, _, valor = conteudo.partition(":")
            atual[chave.strip()] = valor.strip() or True
            if chave.strip() == "source =":
                corpo = "fonte"
        elif atual is not None and corpo:
            atual[corpo] = (atual.get(corpo) or "") + "\n" + conteudo
        elif atual is not None and nivel == 3:          # partição entity (DirectLake)
            chave, _, valor = conteudo.partition(":")
            atual[chave.strip()] = valor.strip()
    return tab


def ler_modelo(pasta):
    tabelas = {}
    for p in sorted((pasta / "tables").glob("*.tmdl")):
        t = ler_tabela(p.read_text(encoding="utf-8"))
        tabelas[t["nome"]] = t
    rels = re.findall(r"^relationship (\S+)\n\tfromColumn: (\w+)\.(\w+)\n\ttoColumn: (\w+)\.(\w+)",
                      (pasta / "relationships.tmdl").read_text(encoding="utf-8"), re.M)
    expr = (pasta / "expressions.tmdl").read_text(encoding="utf-8")
    return tabelas, rels, expr


def _def(sem):
    return sem.pasta_import / "definition"


@pytest.fixture(scope="module", params=SEMS, ids=IDS)
def sem(request):
    return request.param


@pytest.fixture(scope="module")
def modelo(sem):
    return ler_modelo(_def(sem))


def test_dois_semanticos_um_por_kpi():
    assert set(gs.SEMANTICOS) == {"consumo", "vendas"}
    assert {s.modelo for s in SEMS} == {"als_consumo", "als_vendas"}
    consumo, vendas = gs.SEMANTICOS["consumo"], gs.SEMANTICOS["vendas"]
    # cada fato pertence a um KPI só, exceto backtest_metricas (uma tabela Gold com a coluna kpi)
    assert set(consumo.fatos) & set(vendas.fatos) == {"backtest_metricas"}
    assert "forecast_vendas" in vendas.fatos and "forecast_consumo" in consumo.fatos
    assert "acompanhamento_diario" in consumo.fatos and "vendas_mensal" in vendas.fatos


def test_tabelas_do_contrato_com_colunas_e_tipos(sem, modelo):
    tabelas, _, _ = modelo
    for nome in sem.fatos:
        k = contrato(nome)
        assert nome in tabelas, nome
        cols = tabelas[nome]["colunas"]
        for c in k.colunas:
            assert c.nome in cols, f"{nome}.{c.nome}"
            assert cols[c.nome]["dataType"] == TIPOS[c.tipo], f"{nome}.{c.nome}"
            assert cols[c.nome]["sourceColumn"] == c.nome
        extras = set(cols) - set(k.nomes())
        assert extras == {c.nome for c in gs.DERIVADAS.get(nome, ())}, nome
        assert all(cols[e].get("isHidden") for e in extras)


def test_sem_tabela_fora_do_modelo(sem, modelo):
    tabelas, _, _ = modelo
    esperado = set(sem.fatos) | set(sem.dimensoes) | {"Medidas"}
    assert set(tabelas) == esperado
    refs = re.findall(r"^ref table (\S+)", (_def(sem) / "model.tmdl").read_text(encoding="utf-8"), re.M)
    assert set(map(_nome, refs)) == esperado


def test_colunas_de_fato_nao_somam_implicitamente(sem, modelo):
    tabelas, _, _ = modelo
    assert "discourageImplicitMeasures" in (_def(sem) / "model.tmdl").read_text(encoding="utf-8")
    for nome in sem.fatos:
        assert all(c["summarizeBy"] == "none" for c in tabelas[nome]["colunas"].values()), nome


def test_import_le_parquet_da_saida_parametrizado(sem, modelo):
    tabelas, _, expr = modelo
    for nome in sem.fatos:
        k = contrato(nome)
        part = tabelas[nome]["particoes"][nome]
        assert part["tipo"] == "m" and part["mode"] == "import"
        assert part["fonte"].strip() == f"base_{nome}"
        bloco = expr.split(f"expression base_{nome} =", 1)[1].split("\nexpression ", 1)[0]
        assert f'LerSaida("{k.arquivo}")' in bloco
        for c in k.colunas:
            assert f'"{c.nome}"' in bloco, f"{nome}.{c.nome} fora do SelectColumns"
    for p in ("Workspace", "Lakehouse", "PastaSaida"):
        assert re.search(rf"^expression {p} = \".*\" meta \[IsParameterQuery=true", expr, re.M), p
    assert '"Files/als_oilmodel/saida"' in expr
    assert re.search(r"OneLake & \"/\" & Workspace & \"/\" & Lakehouse & \"/\" & PastaSaida", expr)


def test_import_nao_le_fato_de_outro_modelo(sem, modelo):
    """As dimensões do Import só citam `base_*` das fatos do próprio modelo."""
    tabelas, _, expr = modelo
    definidas = set(re.findall(r"^expression base_(\w+) =", expr, re.M))
    assert definidas == set(sem.fatos)
    usadas = set()
    for d in sem.dimensoes:
        usadas |= set(re.findall(r"\bbase_(\w+)", tabelas[d]["particoes"][d]["fonte"]))
    assert usadas <= definidas, f"dimensão lê fato de outro modelo: {usadas - definidas}"


def test_sem_credenciais_nem_endpoint(sem):
    texto = "\n".join(p.read_text(encoding="utf-8") for p in sem.pasta_import.rglob("*") if p.is_file())
    assert not re.search(r"datawarehouse\.fabric\.microsoft\.com|pbidedicated|secret|password|senha|token",
                         texto, re.I)
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", texto, re.I)
    for p in ("Workspace", "Lakehouse"):
        valor = re.search(rf'^expression {p} = "([^"]*)"', texto, re.M).group(1)
        assert valor.startswith("<") and valor.endswith(">"), p


def test_relacionamentos_ligam_colunas_existentes_sem_ambiguidade(sem, modelo):
    tabelas, rels, _ = modelo
    assert len(rels) == len(gs.relacoes(sem)) > 0
    dims = {d.nome: d.chave for d in gs.dimensoes(sem)}
    pares = set()
    for _, t1, c1, t2, c2 in rels:
        assert c1 in tabelas[t1]["colunas"], f"{t1}.{c1}"
        assert c2 in tabelas[t2]["colunas"], f"{t2}.{c2}"
        assert t1 in sem.fatos and dims.get(t2) == c2, "só fato → chave da dimensão"
        assert (t1, t2) not in pares, f"dois caminhos {t1} → {t2}"
        pares.add((t1, t2))


def test_relacoes_esperadas_por_modelo():
    consumo = {(r[0], r[2]) for r in gs.relacoes(gs.SEMANTICOS["consumo"])}
    for fato in ("forecast_consumo", "alertas"):
        assert {(fato, d) for d in ("dim_entidade", "dim_cliente", "dim_segmento", "dim_periodo")} <= consumo
    assert {("pct_achieved", d) for d in ("dim_entidade", "dim_cliente", "dim_segmento")} <= consumo
    assert {("acompanhamento_diario", d) for d in ("dim_cliente", "dim_segmento", "dim_periodo")} <= consumo
    vendas = {(r[0], r[2]) for r in gs.relacoes(gs.SEMANTICOS["vendas"])}
    assert {("forecast_vendas", d) for d in ("dim_cliente", "dim_segmento", "dim_periodo")} <= vendas
    assert ("vendas_mensal", "dim_periodo") in vendas
    assert not any(d == "dim_entidade" for _, d in vendas)


def test_dimensoes_tem_chave_e_calendario(sem, modelo):
    tabelas, _, _ = modelo
    for d in gs.dimensoes(sem):
        assert tabelas[d.nome]["colunas"][d.chave].get("isKey"), d.nome
    assert "dataCategory: Time" in (_def(sem) / "tables" / "dim_periodo.tmdl").read_text(encoding="utf-8")


def test_medidas_referenciam_colunas_e_medidas_existentes(sem, modelo):
    tabelas, _, _ = modelo
    medidas = tabelas["Medidas"]["medidas"]
    assert len(medidas) == len(gs.medidas(sem)) > 5
    for nome, m in medidas.items():
        dax = m["dax"]
        assert dax.count("(") == dax.count(")"), nome
        for tq, tb, col in re.findall(r"(?:'([^']+)'|\b([A-Za-z_]\w*))\[([^\]]+)\]", dax):
            tabela = tq or tb
            assert tabela in tabelas and col in tabelas[tabela]["colunas"], f"{nome}: {tabela}[{col}]"
        for ref in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", dax):
            assert ref in medidas, f"{nome}: [{ref}]"
        variaveis = set(re.findall(r"\bVAR\s+(\w+)", dax))
        for tabela in re.findall(r"\b(?:ISFILTERED|COUNTROWS|FILTER|CALCULATETABLE)\s*\(\s*([A-Za-z_]\w*)\s*[,)]", dax):
            assert tabela in tabelas or tabela in variaveis, f"{nome}: {tabela}"


def test_medidas_de_consumo():
    medidas = ler_modelo(_def(gs.SEMANTICOS["consumo"]))[0]["Medidas"]["medidas"]
    for nome in ("Consumo realizado", "Consumo previsto p50", "Consumo Real", "Consumo potencial",
                 "% Achieved", "Consumo previsto p10", "Consumo previsto p90", "Potencial p10", "Potencial p90",
                 "Alertas de queda", "Alertas de churn", "Realizado no mês", "Previsto do mês (p50)",
                 "% do previsto no mês", "Ritmo no mês", "Projeção do mês", "Última leitura diária",
                 "Clientes em queda no mês", "Clientes sem envio no mês", "WAPE (backtest)"):
        assert nome in medidas, nome
    assert not any("Faturamento" in n or "EBIT" in n for n in medidas)
    # D6: razão das somas de realizado_12m e potencial_12m, só com potencial > 0
    dax = medidas["% Achieved"]["dax"]
    assert "pct_achieved[realizado_12m]" in dax and "pct_achieved[potencial_12m] > 0" in dax
    assert "DIVIDE" in dax and "pct_achieved[pct_achieved]" not in dax
    # quantis não somam: p10/p90 só com uma linha no contexto
    for nome in ("Consumo previsto p10", "Consumo previsto p90", "Potencial p10", "Potencial p90"):
        assert "COUNTROWS ( _linhas ) = 1" in medidas[nome]["dax"], nome
    # o backtest de consumo não mistura a rodada do faturamento
    wape = medidas["WAPE (backtest)"]["dax"]
    assert '"consumo_real"' in wape and '"faturamento"' not in wape
    # o diário lê só a leitura mais recente, no nível do filtro
    assert "acompanhamento_diario[data_leitura] = _leitura" in medidas["Realizado no mês"]["dax"]


def test_medidas_de_vendas():
    medidas = ler_modelo(_def(gs.SEMANTICOS["vendas"]))[0]["Medidas"]["medidas"]
    for nome in ("Faturamento p10", "Faturamento p50", "Faturamento p90", "Faturamento previsto 3 meses",
                 "Faturamento previsto 12 meses", "Faturamento realizado", "Faturamento de análises",
                 "Faturamento de kits", "R$ por amostra (faturamento)", "R$ por amostra (análise)",
                 "Receita 12m por classe", "WAPE do faturamento (backtest)", "Rodada de vendas (data de corte)"):
        assert nome in medidas, nome
    assert not any("Consumo" in n or "EBIT" in n for n in medidas)       # EBIT sem fonte (D2)
    assert "forecast_vendas[h] <= 3" in medidas["Faturamento previsto 3 meses"]["dax"]
    assert 'vendas_parametros[alvo] = "analise"' in medidas["R$ por amostra (análise)"]["dax"]
    assert '"faturamento"' in medidas["WAPE do faturamento (backtest)"]["dax"]
    for nome in ("Faturamento p10", "Faturamento p90"):
        assert "COUNTROWS ( _linhas ) = 1" in medidas[nome]["dax"], nome


@pytest.mark.parametrize("modo", ["import", "directlake"])
def test_definicao_versionada_igual_ao_gerador(sem, modo):
    esperado = gs.arquivos(sem, modo)
    for rel, texto in esperado.items():
        p = sem.pasta(modo) / rel
        assert p.exists(), rel
        assert p.read_text(encoding="utf-8") == texto, f"{rel} desatualizado: rode python -m src.serving.semantico.gerar"
    em_disco = {p.relative_to(sem.pasta(modo)).as_posix() for p in sem.pasta(modo).rglob("*") if p.is_file()}
    assert em_disco == set(esperado), "arquivo sobrando ou faltando na pasta versionada"


def test_variante_directlake(sem, tmp_path):
    gs.gravar(sem, tmp_path, "directlake")
    tabelas, rels, expr = ler_modelo(tmp_path / "definition")
    assert "expression DatabaseQuery" in expr and "LerSaida" not in expr
    for nome, t in tabelas.items():
        if nome == "Medidas":
            continue
        part = t["particoes"][nome]
        assert part["tipo"] == "entity" and part["mode"] == "directLake"
        assert part["entityName"] == "als_fc_" + nome and part["schemaName"] == gs.SCHEMA_GOLD
    for nome in sem.fatos:
        assert set(contrato(nome).nomes()) <= set(tabelas[nome]["colunas"])
    assert len(rels) == len(gs.relacoes(sem))
    with pytest.raises(ValueError):
        gs.arquivos(sem, "outro")
    with pytest.raises(ValueError):
        gs.semantico("outro")


def test_toda_tabela_do_directlake_tem_quem_grave_na_gold():
    """Tabela exigida pelo modelo precisa estar no contrato (fato) ou nas dimensões gravadas pela Gold."""
    from src.serving.gold_semantico import CONTRATOS_DIM
    for s in SEMS:
        for t in s.fatos:
            contrato(t)                                # KeyError se ninguém definiu a saída
        for d in s.dimensoes:
            assert d in CONTRATOS_DIM, d
        assert gs.tabelas_gold(s) == ["als_fc_" + n for n in (*s.fatos, *s.dimensoes)]


def test_listar_tabelas_da_gold(capsys):
    gs.main(["--listar"])
    out = capsys.readouterr().out
    assert "als_consumo: als_fc_forecast_consumo" in out and "als_vendas: als_fc_forecast_vendas" in out
    assert "als_fc_vendas_mensal" in out and "als_fc_acompanhamento_diario" in out
