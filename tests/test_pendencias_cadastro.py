"""T114: pendências de cadastro para o Caio (s360 sem ponte, sem_segmento, rótulos de segmento quase duplicados),
gravadas em saida/pendencias_cadastro.csv no mensal e mostradas no relatório técnico."""
from pathlib import Path

import numpy as np
import pandas as pd
from src.serving import auditoria, relatorio, relatorio_html
from src.serving import pendencias_cadastro as pc

RAIZ = Path(__file__).resolve().parents[1]
CORTE = pd.Timestamp("2026-12-01")


def _rc():
    return pd.DataFrame({
        "cliente_id": ["00028986", "s360:8698", "s360:12", "00057240", "00099999", "s360:7"],
        "cliente_nome": ["ATLAS", "s360:8698", None, "CIPLAN", "BETA", "s360:7"],
        "segmento": ["sem_segmento", "sem_segmento", "sem_segmento", "Cement", "Mid Stream", "Mid-stream"],
        "realizado_12m": [400.0, 2989.0, 10.0, 5000.0, 1000.0, 0.0],
        "data_corte": CORTE})


def _pa():
    return pd.DataFrame({
        "nivel": ["cliente"] * 4 + ["segmento"],
        "entidade_id": ["00028986", "s360:8698", "00057240", "s360:12", "Cement"],
        "entidade_nome": ["ATLAS", "s360:8698", "CIPLAN", "s360:12", "Cement"],
        "segmento": ["sem_segmento", "sem_segmento", "Cement", "sem_segmento", "Cement"],
        "realizado_12m": [400.0, 2989.0, 5000.0, 10.0, 5000.0], "potencial_12m": [500.0, 9338.0, 6000.0, 20.0, 6000.0],
        "pct_achieved": [0.8, 2989 / 9338, 5 / 6, 0.5, 5 / 6], "data_corte": CORTE})


def test_rotulo_cliente_marca_so_o_id_cru_do_s360():
    assert pc.rotulo_cliente("s360:8698") == "s360:8698 (sem cadastro no Zoho)"
    assert pc.rotulo_cliente(None, "s360:8698") == "s360:8698 (sem cadastro no Zoho)"
    assert pc.rotulo_cliente("s360:8698 (sem cadastro no Zoho)") == "s360:8698 (sem cadastro no Zoho)"  # idempotente
    assert pc.rotulo_cliente("CIPLAN") == "CIPLAN"
    assert pc.rotulo_cliente("protheus:000123") == "protheus:000123"
    assert pd.isna(pc.rotulo_cliente(None))


def test_chave_de_rotulo_igual_a_da_auditoria():
    for s in ("Mid Stream", "Mid-stream", "Extraction (Up-stream)", "Sugar cane"):
        assert pc.chave_rotulo(s) == auditoria._norm_rotulo(s)


def test_tres_listas_ordenadas_por_volume_do_resumo_cliente():
    p = pc.gerar({"resumo_cliente": _rc()})
    assert list(p.columns) == pc.COLUNAS
    s = p[p["lista"] == pc.L_SEM_PONTE]
    assert list(s["chave"]) == ["s360:8698", "s360:12", "s360:7"]           # maior volume 12m primeiro
    assert list(s["posicao"]) == [1, 2, 3]
    assert s["nome"].iat[0] == "s360:8698 (sem cadastro no Zoho)"
    total = _rc()["realizado_12m"].sum()
    assert np.isclose(s["pct_amostras_12m"].iat[0], 2989 / total)
    seg = p[p["lista"] == pc.L_SEM_SEGMENTO]
    assert list(seg["chave"]) == ["s360:8698", "00028986", "s360:12"]
    dup = p[p["lista"] == pc.L_DUPLICADO]
    assert set(dup["segmento"]) == {"Mid Stream", "Mid-stream"}
    assert dup["detalhe"].str.contains("Mid Stream").all() and dup["detalhe"].str.contains("Mid-stream").all()
    assert (p["data_corte"] == "2026-12-01").all()


def test_sem_resumo_cliente_usa_o_pct_achieved_nivel_cliente():
    p = pc.gerar({"pct_achieved": _pa()})
    s = p[p["lista"] == pc.L_SEM_PONTE]
    assert list(s["chave"]) == ["s360:8698", "s360:12"]
    assert "Cement" not in set(p.loc[p["lista"] == pc.L_SEM_SEGMENTO, "chave"])   # nível segmento fora


def test_rotulos_duplicados_do_zoho_cru_e_detalhe_do_s360():
    contas = pd.DataFrame({"segmento": ["Mid Stream", "Mid Stream", "Mid-stream", "Sugar cane", "N/A", None, "-", "--"]})
    cli = pd.DataFrame({"cliente_id": [8698, 12], "id_cigam": ["C-99", None], "codigo_legado": [None, None]})
    p = pc.gerar({"resumo_cliente": _rc()}, contas=contas, clientes=cli)
    dup = p[p["lista"] == pc.L_DUPLICADO].set_index("segmento")
    assert dup.loc["Mid Stream", "n_contas"] == 2 and dup.loc["Mid-stream", "n_contas"] == 1
    assert "zoho" in dup.loc["Mid Stream", "detalhe"].lower()
    assert "-" not in dup.index and "--" not in dup.index                   # traço já é sem_segmento
    s = p[p["lista"] == pc.L_SEM_PONTE].set_index("chave")
    assert "C-99" in s.loc["s360:8698", "detalhe"]
    assert "sem id_cigam" in s.loc["s360:12", "detalhe"]


def test_vazio_sem_saidas_e_gravar_csv(tmp_path):
    assert pc.gerar({}).empty and list(pc.gerar({}).columns) == pc.COLUNAS
    arq = pc.gravar(pc.gerar({"resumo_cliente": _rc()}), tmp_path)
    assert arq == tmp_path / pc.ARQUIVO
    lido = pd.read_csv(arq, dtype={"chave": str})
    assert set(lido["lista"]) == {pc.L_SEM_PONTE, pc.L_SEM_SEGMENTO, pc.L_DUPLICADO}
    assert "00028986" in set(lido["chave"])                                 # zero à esquerda preservado


def test_relatorio_tecnico_rotula_id_cru_e_mostra_pendencias():
    saidas = {"pct_achieved": _pa(), "resumo_cliente": _rc()}
    r = relatorio.resumo(saidas, resultados=[])
    assert "s360:8698 (sem cadastro no Zoho)" in set(r["maior_gap_potencial"]["cliente"])
    assert "s360:8698" not in set(r["maior_gap_potencial"]["cliente"])
    assert set(r["pendencias_cadastro"]["lista"]) >= {pc.L_SEM_PONTE, pc.L_SEM_SEGMENTO}
    assert r["fatos"]["pend_sem_ponte"] == 3
    page = relatorio_html.render(r)
    assert "Pendências de cadastro" in page and "s360:8698 (sem cadastro no Zoho)" in page
    md = relatorio.markdown(saidas, [])
    assert "Pendências de cadastro" in md


def test_relatorio_usa_a_lista_do_csv_quando_vem_nos_extras():
    ext = pc.gerar({"resumo_cliente": _rc()}, contas=pd.DataFrame({"segmento": ["Up Stream", "Up-Stream"]}))
    r = relatorio.resumo({"pct_achieved": _pa()}, resultados=[], extras={"pendencias_cadastro": ext})
    assert "Up-Stream" in set(r["pendencias_cadastro"]["segmento"].dropna())


def test_quedas_tambem_rotulam_id_cru():
    al = pd.DataFrame({"entidade_id": ["s360:8698"], "entidade_nome": ["s360:8698"], "segmento": ["sem_segmento"],
                       "periodo": [pd.Timestamp("2026-10-01")], "tipo": ["queda"], "valor_base": [100.0],
                       "valor_atual": [10.0], "variacao_pct": [0.9], "detalhe": ["base=ano_anterior"]})
    r = relatorio.resumo({"alertas": al}, resultados=[])
    assert r["maiores_quedas"]["cliente"].iat[0] == "s360:8698 (sem cadastro no Zoho)"


def test_als_51_grava_as_pendencias_no_mensal():
    txt = (RAIZ / "notebooks/50_dev/als_51_views_saida.py").read_text(encoding="utf-8")
    assert "pendencias_cadastro" in txt and "pc.gravar(" in txt
    rel = (RAIZ / "notebooks/relatorio/relatorio_saidas.py").read_text(encoding="utf-8")
    assert "pendencias_cadastro" in rel
