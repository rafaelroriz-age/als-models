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
    assert set(lido["lista"]) == {pc.L_SEM_PONTE, pc.L_SEM_SEGMENTO, pc.L_DUPLICADO, pc.L_SO_ID}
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


# ---------------------------------------------------------------- T122: só ID cru, nome repetido, % Achieved > 300%


def _rc122():
    return pd.DataFrame({
        "cliente_id": ["33592510", "33931478", "02502844", "33000092", "s360:5", "zoho:70843", "protheus:A1",
                       "05016300", "11111111", "08006300", "zoho:1", "zoho:2", "00000001"],
        "cliente_nome": ["VALE", "VALE", "RUMO MALHA PAULISTA", "COSAN LUBRIFICANTES", "s360:5", "zoho:70843",
                         None, "TECHNICO NORTE", "TECHNICO NORTE", "PAULO E OUTROS", "PAULO E OUTROS",
                         "Paulo e Outros ", "MRS"],
        "segmento": ["Mobile", "sem_segmento", "Railway", "Lubricants", "sem_segmento", "Sugar cane", "sem_segmento",
                     "Construction", "Grains", "Sugar cane", "Sugar cane", "Sugar cane", "Railway"],
        "realizado_12m": [19361.0, 0.0, 20284.0, 19967.0, 300.0, 3120.0, 50.0, 250.0, 0.0, 6.0, 0.0, 0.0, 301.0],
        "potencial_12m": [18738.1, None, 3013.2, 85.2, None, 2901.0, None, 482.5, None, 28.0, None, None, 100.0],
        "data_corte": CORTE})


def test_t122_so_id_cru_inclui_s360_zoho_e_protheus_por_volume():
    p = pc.gerar({"resumo_cliente": _rc122()})
    s = p[p["lista"] == pc.L_SO_ID]
    assert list(s["chave"]) == ["zoho:70843", "s360:5", "protheus:A1"]       # nome = ID cru (ou vazio)
    assert list(s["posicao"]) == [1, 2, 3]
    d = s.set_index("chave")["detalhe"]
    assert "Zoho" in d["s360:5"] and "CNPJ" in d["zoho:70843"] and "Protheus" in d["protheus:A1"]
    assert "COSAN LUBRIFICANTES" not in set(s["nome"])


def test_t122_nomes_repetidos_com_ids_diferentes_e_raiz_ficticia():
    p = pc.gerar({"resumo_cliente": _rc122()})
    r = p[p["lista"] == pc.L_NOME_REPETIDO]
    assert set(r["chave"]) == {"33592510", "33931478", "05016300", "11111111", "08006300", "zoho:1", "zoho:2"}
    assert list(r["chave"])[:2] == ["33592510", "33931478"]                  # grupo de maior volume primeiro
    vale = r.set_index("chave").loc["33931478"]
    assert vale["n_contas"] == 2 and "33592510 (Mobile)" in vale["detalhe"] and "33931478 (sem_segmento)" in vale["detalhe"]
    assert "fictícia" in r.set_index("chave").loc["11111111", "detalhe"]
    assert r.set_index("chave").loc["zoho:2", "n_contas"] == 3              # grafia "Paulo e Outros " casa
    assert "s360:5" not in set(r["chave"])                                    # ID cru não conta como nome


def test_t122_raiz_ficticia_sozinha_tambem_entra():
    rc = pd.DataFrame({"cliente_id": ["11111111", "22222222", "12345678", "33592510"],
                       "cliente_nome": ["X", "Y", "Z", "VALE"], "segmento": ["A"] * 4,
                       "realizado_12m": [1.0, 2.0, 3.0, 9.0], "data_corte": CORTE})
    r = pc.gerar({"resumo_cliente": rc})
    r = r[r["lista"] == pc.L_NOME_REPETIDO]
    assert set(r["chave"]) == {"11111111", "22222222", "12345678"}
    assert pc.raiz_ficticia("11111111") and pc.raiz_ficticia("00000000") and not pc.raiz_ficticia("33592510")
    assert not pc.raiz_ficticia("s360:11111111")


def test_t122_achieved_acima_de_300_pct():
    p = pc.gerar({"resumo_cliente": _rc122()})
    a = p[p["lista"] == pc.L_ACHIEVED_ALTO]
    assert list(a["chave"]) == ["02502844", "33000092", "00000001"]          # por volume; VALE (103%) fora
    d = a.set_index("chave")["detalhe"]
    assert "673%" in d["02502844"] and "terceiros" in d["02502844"]
    assert "85" in d["33000092"] and "19.967" in d["33000092"]
    assert "301%" in d["00000001"]                                            # acima de 300%, não igual
    assert pc.LIMITE_ACHIEVED == 3.0


def test_t122_achieved_pelo_pct_achieved_quando_falta_o_resumo():
    p = pc.gerar({"pct_achieved": _pa().assign(realizado_12m=[400.0, 2989.0, 50000.0, 10.0, 5000.0])})
    a = p[p["lista"] == pc.L_ACHIEVED_ALTO]
    assert list(a["chave"]) == ["00057240"]                                   # nível segmento fora


def test_t122_resumo_top_e_relatorio_mostram_as_novas_listas():
    pend = pc.gerar({"resumo_cliente": _rc122()})
    rp = pc.resumo(pend)
    assert rp[pc.L_SO_ID]["n"] == 3 and rp[pc.L_ACHIEVED_ALTO]["n"] == 3
    assert rp[pc.L_NOME_REPETIDO]["n"] == 7 and rp[pc.L_NOME_REPETIDO]["grupos"] == 3
    t = pc.top(pend, 1)
    assert list(t[pc.L_NOME_REPETIDO]["cliente"]) == ["VALE", "VALE"]        # top por grupo, como os rótulos
    assert "o que falta" in t[pc.L_ACHIEVED_ALTO] and "o que falta" in t[pc.L_SO_ID]
    r = relatorio.resumo({"resumo_cliente": _rc122()}, resultados=[])
    f = r["fatos"]
    assert f["pend_so_id"] == 3 and f["pend_nome_repetido"] == 7 and f["pend_achieved_alto"] == 3
    txt = relatorio.pendencias_texto(f)
    assert "só pelo ID" in txt and "300%" in txt
    page = relatorio_html.render(r)
    assert pc.TITULOS[pc.L_ACHIEVED_ALTO] in page and pc.TITULOS[pc.L_NOME_REPETIDO] in page


def test_t122_csv_antigo_sem_as_listas_novas_ainda_resume(tmp_path):
    velho = pc.gerar({"resumo_cliente": _rc()})
    velho = velho[velho["lista"].isin([pc.L_SEM_PONTE, pc.L_SEM_SEGMENTO, pc.L_DUPLICADO])]
    rp = pc.resumo(velho)
    assert rp[pc.L_SO_ID]["n"] == 0 and rp[pc.L_ACHIEVED_ALTO]["n"] == 0


def test_t137_sem_ponte_mostra_nome_do_s360_com_marca():
    rc = pd.DataFrame({"cliente_id": ["s360:8698", "s360:12", "00057240"],
                       "cliente_nome": ["LAB CHILE SPA", "s360:12", "CIPLAN"],
                       "segmento": ["sem_segmento", "sem_segmento", "Cement"],
                       "realizado_12m": [2989.0, 10.0, 5000.0], "data_corte": CORTE})
    p = pc.gerar({"resumo_cliente": rc}, clientes=pd.DataFrame(
        {"cliente_id": [8698, 12], "id_cigam": [None, None], "codigo_legado": [None, None]}))
    sp = p[p["lista"] == pc.L_SEM_PONTE].set_index("chave")
    assert sp.loc["s360:8698", "nome"] == "LAB CHILE SPA (sem cadastro no Zoho)"      # nome do S360, não o ID
    assert sp.loc["s360:12", "nome"] == "s360:12 (sem cadastro no Zoho)"              # sem nome: continua o ID
    assert sp["detalhe"].str.contains("sem ponte com o Zoho").all()
    assert "s360:8698" not in set(p.loc[p["lista"] == pc.L_SO_ID, "chave"])           # não é mais "só pelo ID"
    assert pc.rotulo_sem_ponte("LAB CHILE SPA", "s360:8698") == "LAB CHILE SPA (sem cadastro no Zoho)"
    assert pc.rotulo_sem_ponte("LAB CHILE SPA (sem cadastro no Zoho)", "s360:8698") == "LAB CHILE SPA (sem cadastro no Zoho)"
