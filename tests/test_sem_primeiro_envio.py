"""T145: clientes que compraram (Protheus) e nunca enviaram amostra (S360), rótulo "sem primeiro envio" (37 R4).

Só dados sintéticos: nenhum nome, código ou valor real.
"""
import base64
import io
import re
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest
from src.serving import sem_primeiro_envio as spe

RAIZ = Path(__file__).resolve().parents[1]
NB = RAIZ / "notebooks/50_dev/als_59_sem_primeiro_envio.py"
HOJE = pd.Timestamp("2026-12-02")


@pytest.fixture
def fontes():
    accounts = pd.DataFrame({
        "zoho_id": ["1", "2", "3"],
        "cnpj": ["11222333000181", "44555666000199", "77888999000100"],
        "erp_id": ["C00001", "C00002", "C00003"],
        "conta": ["Mineradora Alfa", "Agro Beta", "Transportes Gama"],
        "razao_social": ["MINERADORA ALFA LTDA", "AGRO BETA SA", "TRANSPORTES GAMA"],
        "segmento": ["Mineração", "Agro", "Transporte"],
        "proprietario": ["Ana Souza", "Bruno Lima", None],
    })
    clientes = pd.DataFrame({
        "cliente_id": [10, 20, 30, 31],
        "id_cigam": ["C00001", "C00002", "C00003", "C00003"],
        "codigo_legado": [None, None, None, None],
        "operacao_id": ["BRASIL", "CHILE", "BRASIL", "BRASIL"],
        "nome_s360": ["Alfa", "Beta", "Gama 1", "Gama 2"],
    })
    # Alfa (10) e Gama (31, outro cadastro da mesma empresa) enviaram; Beta (20) não
    amostras = pd.DataFrame({"cliente_id": [10, 31, 20], "amostras": [500, 3, 0]})
    notas = pd.DataFrame({
        "cod_cliente": ["C00001", "C00002", "C00002", "C00002", "C00003", "D00004", "E00005", "F00006", "G00007"],
        "cfop": ["5102", "5102", "5102", "5102", "5102", "6102", "5922", "5933", "5949"],
        "emissao": pd.to_datetime(["2026-05-01", "2026-08-10", "2026-08-10", "2026-10-03", "2026-06-01",
                                   "2026-11-20", "2026-09-01", "2026-07-01", "2026-07-15"]),
        "total": [9000.0, 12000.0, 3000.0, 500.0, 800.0, 2500.0, 999.0, 700.0, 50.0],
        "cod_produto": ["KIT01", "KIT01", "FRASCO", "KIT03", "KIT01", "KIT02", "BRINDE", "ANALISE", "REMESSA"],
        "quantidade": [100, 120, 30, 5, 10, 25, 1, 7, 1],
        "numero": ["N1", "N2", "N2", "N3", "N4", "N5", "N6", "N7", "N8"],
        "filial": ["0101", "0101", "0101", "0102", "0101", "0103", "0101", "0101", "0101"],
    })
    nomes = pd.DataFrame({"cod_cliente": ["D00004", "C00002"], "nome_cliente": ["OFICINA DELTA ME", "AGRO BETA SA"],
                          "nome_vendedor": ["Carla Dias", "Outro Nome"]})
    return dict(notas=notas, amostras=amostras, clientes=clientes, accounts=accounts, nomes=nomes)


def test_lista_so_quem_comprou_e_nunca_enviou(fontes):
    df = spe.montar(**fontes, hoje=HOJE)
    # ordenado pelo valor comprado (maior primeiro); F00006 faturou análise e G00007 só teve outra saída
    assert list(df["cod_protheus"]) == ["C00002", "D00004", "F00006", "G00007"]
    beta, delta = df.iloc[0], df.iloc[1]
    assert beta["cliente"] == "AGRO BETA SA" and beta["cnpj_raiz"] == "44555666"
    assert beta["valor_comprado"] == pytest.approx(15500.0)
    assert beta["primeira_compra"] == pd.Timestamp("2026-08-10") and beta["ultima_compra"] == pd.Timestamp("2026-10-03")
    assert beta["dias_desde_primeira_compra"] == (HOJE - pd.Timestamp("2026-08-10")).days
    assert beta["linhas_nota"] == 3 and beta["quantidade"] == 155
    assert beta["itens_comprados"].startswith("KIT01 (120)")         # produto de maior valor primeiro
    assert "FRASCO (30)" in beta["itens_comprados"] and "KIT03 (5)" in beta["itens_comprados"]
    assert beta["segmento"] == "Agro" and beta["pais"] == "Chile" and beta["laboratorio"] == "Filial 0101"
    assert beta["vendedor"] == "Bruno Lima"                           # dono da conta no Zoho vem antes do Protheus
    assert beta["no_zoho"] == "Sim" and beta["no_s360"] == "Sim"
    assert beta["tipo_compra"] == "Kit 100%" and beta["valor_kit"] == pytest.approx(15500.0)
    assert beta["situacao"] == spe.SIT_ONBOARDING
    # sem Zoho nem S360: nome e vendedor do Protheus, cadastro a conferir
    assert delta["cliente"] == "OFICINA DELTA ME" and delta["vendedor"] == "Carla Dias"
    assert delta["no_zoho"] == "Não" and delta["no_s360"] == "Não" and delta["cnpj_raiz"] == ""
    assert delta["pais"] == "não informado" and delta["segmento"] == "sem segmento"
    assert "conferir" in delta["observacao"].lower() and delta["situacao"] == spe.SIT_ONBOARDING
    # faturou análise = o laboratório processou amostra: é cadastro a ligar, não onboarding
    f6, g7 = df.iloc[2], df.iloc[3]
    assert f6["situacao"] == spe.SIT_CADASTRO and "análise" in f6["observacao"].lower()
    assert g7["situacao"] == spe.SIT_OUTRAS and g7["valor_kit"] == 0


def test_compra_so_com_cfop_excluido_nao_entra(fontes):
    df = spe.montar(**fontes, hoje=HOJE)
    assert "E00005" not in set(df["cod_protheus"])


def test_janela_de_compra(fontes):
    df = spe.montar(**fontes, hoje=HOJE, desde=pd.Timestamp("2026-09-01"))
    beta = df.set_index("cod_protheus").loc["C00002"]
    assert beta["valor_comprado"] == pytest.approx(500.0)              # só a nota de outubro
    assert beta["primeira_compra"] == pd.Timestamp("2026-10-03")


def test_modo_local_com_faturamento_agregado(fontes):
    """Base local (data/base/bruto): faturamento por mês, sem produto, filial nem vendedor; amostras na coluna `n`."""
    f = fontes["notas"]
    agg = f.assign(ano=f["emissao"].dt.year, mes=f["emissao"].dt.month).groupby(
        ["cod_cliente", "cfop", "ano", "mes"], as_index=False).agg(itens=("total", "size"), total=("total", "sum"))
    am = fontes["amostras"].rename(columns={"amostras": "n"})
    acc = fontes["accounts"].drop(columns="proprietario")
    df = spe.montar(agg, am, fontes["clientes"].drop(columns=["operacao_id", "nome_s360"]), acc,
                    nomes=fontes["nomes"][["cod_cliente", "nome_cliente"]], hoje=HOJE)
    assert list(df["cod_protheus"]) == ["C00002", "D00004", "F00006", "G00007"]
    beta = df.iloc[0]
    assert beta["primeira_compra"] == pd.Timestamp("2026-08-01") and beta["linhas_nota"] == 3
    assert beta["itens_comprados"] == "não informado" and beta["laboratorio"] == "não informado"
    assert beta["vendedor"] == "não informado" and beta["pais"] == "não informado"


def test_lista_vazia(fontes):
    am = pd.DataFrame({"cliente_id": [20], "amostras": [1]})
    df = spe.montar(fontes["notas"][fontes["notas"]["cod_cliente"] == "C00002"], am, fontes["clientes"],
                    fontes["accounts"], hoje=HOJE)
    assert df.empty and list(df.columns) == [c for c, _, _ in spe.COLUNAS]
    html = spe.gerar_html(df, data_rodada="02/12/2026")
    assert 'id="btn-xlsx"' in html and "Nenhum cliente" in html
    assert openpyxl.load_workbook(io.BytesIO(_xlsx(html))).active.max_row == 1


def _xlsx(html: str) -> bytes:
    m = re.search(r'id="btn-xlsx"[^>]*href="data:application/vnd\.openxmlformats-officedocument\.spreadsheetml\.sheet;'
                  r'base64,([A-Za-z0-9+/=]+)"', html)
    assert m, "XLSX embutido não encontrado no botão"
    return base64.b64decode(m.group(1))


def test_html_tem_os_dois_botoes_filtros_e_xlsx_que_abre(fontes):
    df = spe.montar(**fontes, hoje=HOJE)
    html = spe.gerar_html(df, data_rodada="02/12/2026", fonte="teste sintético")
    assert html.startswith("<!DOCTYPE html>")
    assert 'id="btn-xlsx"' in html and "Baixar XLSX" in html
    assert 'id="btn-pdf"' in html and "Baixar PDF" in html and "window.print()" in html
    assert "@media print" in html and "landscape" in html
    for f in ("f-situacao", "f-segmento", "f-pais", "f-laboratorio", "f-vendedor", "f-busca"):
        assert f'id="{f}"' in html
    # filtro inicial = onboarding: as linhas de outra situação começam ocultas (e fora do PDF)
    assert re.search(r'<option value="' + re.escape(spe.SIT_ONBOARDING) + r'" selected>', html)
    assert html.count("<tr hidden ") == 2
    assert html.count('class="sort') >= 10                         # todas as colunas ordenáveis
    assert "sem primeiro envio" in html.lower() and "churn" in html.lower()
    # autocontido: nenhum recurso externo
    assert not re.search(r'(src|href)="(https?:)?//', html) and "<link" not in html
    wb = openpyxl.load_workbook(io.BytesIO(_xlsx(html)))
    ws = wb["Clientes"]
    cab = [c.value for c in ws[1]]
    assert cab[0] == "Cliente" and "Valor comprado (R$)" in cab and "Data da 1ª compra" in cab
    assert ws.max_row == 1 + len(df)
    assert ws.cell(2, 1).value == "AGRO BETA SA"
    assert ws.cell(2, cab.index("Valor comprado (R$)") + 1).value == pytest.approx(15500.0)
    assert "Como ler" in wb.sheetnames


def test_html_escapa_texto(fontes):
    fontes["accounts"].loc[1, "razao_social"] = "<script>alert(1)</script> & CIA"
    html = spe.gerar_html(spe.montar(**fontes, hoje=HOJE), data_rodada="02/12/2026")
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


def test_gravar_em_relatorios(fontes, tmp_path):
    df = spe.montar(**fontes, hoje=HOJE)
    arq = spe.gravar(df, tmp_path / "saida", data_rodada="02/12/2026")
    assert arq == tmp_path / "saida" / "relatorios" / "sem_primeiro_envio.html"
    assert "Baixar XLSX" in arq.read_text(encoding="utf-8")


def test_sql_fontes_so_leem(fontes):
    sqls = spe.sql_fontes("LakehouseOel")
    assert {"v_als_spe_notas", "v_als_spe_vendedor", "v_als_spe_contas"} <= set(sqls)
    for s in [*sqls.values(), spe.sql_notas(pd.Timestamp("2024-01-01")), spe.SQL_AMOSTRAS_CLIENTE]:
        assert s.strip().upper().startswith("SELECT")
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|MERGE)\b", s.upper())


def test_notebook_registrado_e_barreira(monkeypatch):
    monkeypatch.delenv("ALS_FABRIC_ESCRITA", raising=False)
    sys.path.insert(0, str(RAIZ / "scripts"))
    import fabric_bundle
    from fabric_guard import violacoes
    texto = NB.read_text(encoding="utf-8")
    assert violacoes(texto) == []
    assert "# %% [parameters]" in texto and "createOrReplaceTempView" in texto
    assert "sem_primeiro_envio.gravar" in texto and "saveAsTable" not in texto
    nb = fabric_bundle.construir_sem_primeiro_envio()
    fontes = "".join("".join(c["source"]) for c in nb["cells"])
    assert "src/serving/sem_primeiro_envio.py" in fontes and "src/serving/layout_als.py" in fontes
