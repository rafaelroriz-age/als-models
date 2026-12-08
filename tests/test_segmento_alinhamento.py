"""T142: alinhamento de segmento Zoho × S360 (src/pipeline/segmento_alinhamento.py).

Sintéticos cobrem as quatro origens, a prioridade (antigos e maior volume 12m), a cobertura antes/depois, o de-para
e o vocabulário fora da lista; os de dados reais usam `resultados_0112_1949` e a base bruta local (fora do git).
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import pytest

from src.pipeline import segmento_alinhamento as sa

RAIZ = Path(__file__).resolve().parents[1]
DADOS = Path(os.environ.get("ALS_PASTA_DADOS", RAIZ / "data"))
RODADA = DADOS / "resultados" / "resultados_0112_1949"
CORTE = pd.Timestamp("2026-10-01")


def _accounts():
    # entidade = raiz do CNPJ (8 dígitos); erp_id liga ao S360 por id_cigam/codigo_legado (ponte T14)
    return pd.DataFrame({
        "zoho_id": ["z1", "z2", "z3", "z4", "z5"],
        "cnpj": ["11111111000100", "22222222000100", "33333333000100", "44444444000100", "55555555000100"],
        "erp_id": ["C1", "C2", "C3", "C4", "C5"],
        "conta": [None] * 5,
        "razao_social": ["A", "B", "C", "D", "E"],
        "segmento": ["Mineração", "Agrícola", None, "Transporte", None],
    })


def _clientes():
    return pd.DataFrame({"cliente_id": [1, 2, 3, 4, 5, 6],
                         "id_cigam": ["C1", "C2", "C3", "C4", "C5", None],
                         "codigo_legado": [None] * 6})


def _amostras():
    # (cliente_id, ano, mes, amostras): cliente 6 sem ponte; 5 é novo (primeira amostra dentro dos 12 meses)
    linhas = [(1, 2023, 1, 10), (1, 2026, 3, 500), (2, 2024, 5, 5), (2, 2026, 6, 300), (3, 2022, 1, 1),
              (3, 2026, 9, 50), (4, 2025, 1, 2), (4, 2026, 8, 900), (5, 2026, 2, 800), (6, 2021, 1, 1),
              (6, 2026, 1, 40), (1, 2026, 10, 999)]   # outubro/2026 = no corte, fica fora
    return pd.DataFrame(linhas, columns=["cliente_id", "ano", "mes", "amostras"])


def _s360():
    return pd.DataFrame({"cliente_id": [1, 2, 3, 4, 6],
                         "segmento_s360": ["MINERACAO ", "Construção", "Agrícola", None, "Mineração"]})


@pytest.fixture
def res():
    return sa.alinhar(_clientes(), _accounts(), _amostras(), _s360(), CORTE)


def test_chave_ignora_acento_caixa_e_espacos():
    assert sa.chave_segmento(pd.Series([" Mineração ", "MINERACAO", None])).tolist()[:2] == ["mineracao"] * 2
    assert pd.isna(sa.chave_segmento(pd.Series([None, "", "-"]))).all()


def test_origens(res):
    al = res["alinhamento"].set_index("entidade")
    assert set(al["origem"]) <= set(sa.ORIGENS)
    # 1: Zoho e S360 iguais (só acento/caixa) → s360, concorda
    assert al.loc["11111111", ["origem", "segmento_alinhado", "concorda"]].tolist() == ["s360", "Mineração", True]
    # 2: Zoho Agrícola × S360 Construção → conflito, vale o Zoho
    assert al.loc["22222222", ["origem", "segmento_alinhado"]].tolist() == ["conflito", "Agrícola"]
    # 3: Zoho vazio, S360 Agrícola → s360
    assert al.loc["33333333", ["origem", "segmento_alinhado"]].tolist() == ["s360", "Agrícola"]
    # 4: S360 vazio, Zoho Transporte → zoho (o caso da tarefa)
    assert al.loc["44444444", ["origem", "segmento_alinhado"]].tolist() == ["zoho", "Transporte"]
    # 5: nenhum dos dois
    assert al.loc["55555555", "origem"] == "sem_segmento" and pd.isna(al.loc["55555555", "segmento_alinhado"])
    # 6: sem ponte com o Zoho, entra pelo S360
    assert al.loc["s360:6", ["origem", "segmento_alinhado", "regra_ponte"]].tolist() == ["s360", "Mineração",
                                                                                         "sem_ponte"]


def test_volume_e_prioridade(res):
    al = res["alinhamento"]
    assert al["amostras_12m"].sum() == 500 + 300 + 50 + 900 + 800 + 40   # outubro/2026 e anteriores a 10/2025 fora
    assert al["ordem_prioridade"].tolist() == list(range(1, len(al) + 1))
    # antigos primeiro (1ª amostra antes de 10/2025), maior volume 12m dentro de cada grupo
    assert al["cliente_antigo"].tolist() == sorted(al["cliente_antigo"], reverse=True)
    antigos = al[al["cliente_antigo"]]
    assert antigos["amostras_12m"].is_monotonic_decreasing
    assert al.set_index("entidade").loc["55555555", "cliente_antigo"] == False   # noqa: E712 - novo (só 2026)
    assert al.iloc[0]["entidade"] == "44444444"


def test_cobertura_antes_e_depois(res):
    cob = res["cobertura"].set_index("fonte")
    assert list(cob.index) == ["s360", "zoho", "alinhado"]
    assert cob.loc["s360", "clientes_com_segmento"] == 4      # 1, 2, 3, 6
    assert cob.loc["zoho", "clientes_com_segmento"] == 3      # 1, 2, 4
    assert cob.loc["alinhado", "clientes_com_segmento"] == 5
    assert (cob["clientes"] == 6).all()
    tot = 2590
    assert cob.loc["alinhado", "amostras_com_segmento"] == tot - 800
    assert cob.loc["alinhado", "pct_amostras"] == pytest.approx(100 * (tot - 800) / tot)
    assert (cob.loc["alinhado", "pct_clientes"] >= cob.loc[["s360", "zoho"], "pct_clientes"]).all()


def test_conflitos_e_resumo(res):
    c = res["conflitos"]
    assert c["entidade"].tolist() == ["22222222"]
    assert c.iloc[0][["segmento_s360", "segmento_zoho"]].tolist() == ["Construção", "Agrícola"]
    r = res["resumo"]
    assert r["por_origem"] == {"s360": 3, "zoho": 1, "conflito": 1, "sem_segmento": 1}
    assert r["clientes"] == 6 and r["conflitos"] == 1


def test_fora_da_lista_nao_vira_conflito():
    s = _s360().assign(segmento_s360=["Moagem", "Construção", "Agrícola", None, "Mineração"])
    res = sa.alinhar(_clientes(), _accounts(), _amostras(), s, CORTE, lista=["Mineração", "Agrícola", "Transporte"])
    al = res["alinhamento"].set_index("entidade")
    # "Moagem" (área da planta) e "Construção" estão fora da lista: não comparáveis → vale o Zoho
    assert al.loc["11111111", ["origem", "segmento_alinhado"]].tolist() == ["zoho", "Mineração"]
    assert al.loc["22222222", ["origem", "segmento_alinhado"]].tolist() == ["zoho", "Agrícola"]
    v = res["vocabulario_s360"].set_index("segmento_s360")
    assert set(v.index[~v["na_lista"]]) == {"Moagem", "Construção"}
    assert set(v.index[v["na_lista"]]) == {"Agrícola", "Mineração"}


def test_de_para_aplica_antes_de_comparar():
    res = sa.alinhar(_clientes(), _accounts(), _amostras(), _s360(), CORTE, de_para={"construcao": "Agrícola"})
    al = res["alinhamento"].set_index("entidade")
    assert al.loc["22222222", ["origem", "concorda"]].tolist() == ["s360", True]
    assert res["conflitos"].empty


def test_s360_varios_clientes_por_entidade_usa_o_de_mais_amostras():
    cli = pd.concat([_clientes(), pd.DataFrame({"cliente_id": [7], "id_cigam": ["C1"], "codigo_legado": [None]})])
    am = pd.concat([_amostras(), pd.DataFrame([(7, 2026, 5, 2000)], columns=_amostras().columns)])
    s = pd.concat([_s360(), pd.DataFrame({"cliente_id": [7], "segmento_s360": ["Transporte"]})])
    al = sa.alinhar(cli, _accounts(), am, s, CORTE)["alinhamento"].set_index("entidade")
    assert al.loc["11111111", "segmento_s360"] == "Transporte"
    assert al.loc["11111111", "n_segmentos_s360"] == 2
    assert al.loc["11111111", "origem"] == "conflito"


def test_sem_s360_alinhado_igual_ao_zoho():
    res = sa.alinhar(_clientes(), _accounts(), _amostras(), None, CORTE)
    cob = res["cobertura"].set_index("fonte")
    assert cob.loc["s360", "clientes_com_segmento"] == 0
    assert cob.loc["alinhado"].equals(cob.loc["zoho"].rename("alinhado"))


def test_escolher_dominio():
    tabs = [("bronze_s360", "cliente", ["id", "nome"]),
            ("bronze_s360", "seguimento_cliente", ["id", "version", "descricao"]),
            ("silver_s360", "setor_cliente", ["id", "nome"])]
    assert sa.escolher_dominio(tabs) == ("bronze_s360", "seguimento_cliente", "descricao")
    assert sa.escolher_dominio([("bronze_s360", "seguimento_cliente", ["id", "version"])]) is None
    assert sa.escolher_dominio([]) is None


def test_sql_so_leitura_e_identificadores():
    sqls = [sa.sql_segmento_s360("2026-10-01"),
            sa.sql_segmento_s360("2026-10-01", dominio=("bronze_s360", "seguimento_cliente", "descricao"),
                                 lakehouse="LakehouseOel"),
            sa.sql_relacao_zoho_s360("2026-10-01")]
    for q in sqls:
        u = q.upper()
        assert u.lstrip().startswith(("SELECT", "WITH"))
        for proibido in ("INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "MERGE", "ALTER", "TRUNCATE"):
            assert f"{proibido} " not in u
    assert "seguimento_cliente_id" in sqls[1] and "`LakehouseOel`.bronze_s360.seguimento_cliente" in sqls[1]
    with pytest.raises(ValueError):
        sa.sql_segmento_s360("2026-10-01", dominio=("bronze_s360", "x; DROP", "descricao"))


def test_gravar_so_em_arquivos(tmp_path, res):
    arqs = sa.gravar(res, tmp_path / "saida" / "segmento_alinhamento")
    nomes = {Path(a).name for a in arqs}
    assert {"alinhamento.parquet", "cobertura.csv", "conflitos.csv", "vocabulario_s360.csv",
            "resumo.json"} <= nomes
    assert pd.read_parquet(tmp_path / "saida/segmento_alinhamento/alinhamento.parquet").shape[0] == 6


def test_notebook_als58_empacota_com_o_modulo_e_passa_na_barreira():
    import sys
    sys.path.insert(0, str(RAIZ / "scripts"))
    import fabric_bundle
    from fabric_guard import violacoes
    nb = fabric_bundle.construir_alinhamento_segmento()
    texto = "\n".join("".join(c["source"]) if isinstance(c["source"], list) else c["source"] for c in nb["cells"])
    assert "def alinhar(" in texto and "def mapear_s360(" in texto     # módulo e ponte embutidos
    assert "segmento_alinhamento" in texto and "saveAsTable" not in texto
    assert violacoes((RAIZ / "notebooks/50_dev/als_58_alinhamento_segmento.py").read_text(encoding="utf-8")) == []


# ------------------------------------------------------------------ dados reais (fora do git)
@pytest.mark.skipif(not (RODADA / "resumo_cliente.parquet").exists(), reason="resultados_0112_1949 fora do git")
def test_real_resumo_cliente_vira_lado_zoho():
    """O segmento do resumo_cliente de 01/12 é o do Zoho (pipeline atual). Sem S360, o alinhado é igual a ele, a
    ordem segue antigos/volume e a cobertura em amostras confere com o resumo."""
    r = pd.read_parquet(RODADA / "resumo_cliente.parquet", columns=["cliente_id", "segmento", "realizado_12m"])
    al = sa.alinhar_resumo(r)
    assert len(al["alinhamento"]) == r["cliente_id"].nunique()
    assert set(al["alinhamento"]["origem"]) <= {"zoho", "sem_segmento"}
    com = r[~r["segmento"].isin(["sem_segmento"]) & r["segmento"].notna()]
    cob = al["cobertura"].set_index("fonte")
    assert cob.loc["zoho", "amostras_com_segmento"] == pytest.approx(com["realizado_12m"].sum())
    assert cob.loc["alinhado", "pct_amostras"] == pytest.approx(cob.loc["zoho", "pct_amostras"])
    assert al["alinhamento"]["amostras_12m"].is_monotonic_decreasing


@pytest.mark.skipif(not (DADOS / "base" / "bruto" / "zoho.parquet").exists(), reason="base bruta fora do git")
def test_real_base_local_ponte_e_cobertura():
    res = sa.rodar_local(DADOS, corte="2026-10-01")
    al, cob = res["alinhamento"], res["cobertura"].set_index("fonte")
    assert al["entidade"].is_unique and len(al) > 1000
    assert set(al["origem"]) <= {"zoho", "sem_segmento"}          # base local não tem segmento do S360
    assert 0 < cob.loc["zoho", "pct_amostras"] < 100
    assert cob.loc["alinhado", "clientes_com_segmento"] == cob.loc["zoho", "clientes_com_segmento"]
