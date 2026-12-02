"""T128: uma janela de 12 meses maduros (medidas.janela_12m) no técnico, no executivo, no % Achieved e no realizado
que o relatório de vendas lê; a mesma comparação da previsão de 3 meses nos dois relatórios de consumo; a frase da
faixa vem da cobertura medida; "% do volume" sai em %."""
import json
import re
import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest

from src.serving import medidas, pendencias_cadastro, relatorio, relatorio_html
from src.serving import relatorio_executivo as rx
from tests.test_vendas import CORTE as CV
from tests.test_vendas import dados  # noqa: F401  (fixture)

CORTE = pd.Timestamp("2026-12-01")
# curva de lançamento: 1 dia após o fim do mês ~58%, 31 dias ~96% (maduro), 90 dias 100%
COMP = pd.DataFrame({"dias": [0, 30, 60, 90], "fracao": [0.57, 0.96, 0.99, 1.0]})
MESES = pd.date_range("2023-12-01", "2026-11-01", freq="MS")
FUT = pd.date_range("2026-12-01", periods=12, freq="MS")
COB = pd.DataFrame({"nivel": ["cliente", "cliente", "segmento", "total"], "horizonte": [1, 6, 1, 0],
                    "cobertura_calibrada": [0.536, 0.552, 0.796, 0.778]})


# ---------------------------------------------------------------- a janela única
def test_janela_12m_so_com_meses_maduros():
    # 01/12: novembro tem ~58% lançado (imaturo); outubro, ~96% → nov/25 a out/26
    assert medidas.janela_12m(CORTE, COMP) == (pd.Timestamp("2025-11-01"), pd.Timestamp("2026-10-01"))
    # sem curva, todo mês fechado conta como maduro
    assert medidas.janela_12m(CORTE) == (pd.Timestamp("2025-12-01"), pd.Timestamp("2026-11-01"))
    # leitura no fim de dezembro: novembro já maduro
    assert medidas.janela_12m(CORTE, COMP, pd.Timestamp("2026-12-31"))[1] == pd.Timestamp("2026-11-01")
    assert medidas.ultimo_mes_maduro(CORTE, COMP) == pd.Timestamp("2026-10-01")


def test_leitura_da_rodada_e_o_maior_entre_corte_e_leitura_diaria():
    d = pd.DataFrame({"data_leitura": pd.to_datetime(["2026-11-30", "2026-11-29"])})
    assert medidas.leitura_da_rodada(CORTE, d) == CORTE
    d2 = pd.DataFrame({"data_leitura": pd.to_datetime(["2026-12-15"])})
    assert medidas.leitura_da_rodada(CORTE, d2) == pd.Timestamp("2026-12-15")
    assert medidas.leitura_da_rodada(CORTE, None) == CORTE


def test_pct_achieved_usa_a_janela_madura():
    from src.pipeline import dev
    lin = []
    for m in MESES:
        y = 50.0 if m == pd.Timestamp("2026-11-01") else 100.0
        lin.append({"nivel": "segmento", "entidade_id": "A", "entidade_nome": "A", "cliente_id": None,
                    "segmento": "A", "periodo": m, "y": y})
    serie = pd.DataFrame(lin)
    pot = pd.DataFrame({"nivel": ["segmento"], "entidade_id": ["A"], "potencial_12m": [2000.0]})
    sem = dev.pct_achieved(serie, CORTE, pot)
    com = dev.pct_achieved(serie, CORTE, pot, completude=COMP)
    assert sem["realizado_12m"].iat[0] == 1150.0            # dez/25–nov/26, com novembro pela metade
    assert com["realizado_12m"].iat[0] == 1200.0            # nov/25–out/26, só meses maduros
    assert com["pct_achieved"].iat[0] == pytest.approx(0.6)


def test_amostras_12m_do_relatorio_de_vendas_usam_a_janela_madura(dados):
    from src.pipeline import vendas
    d = dados
    sem = vendas.montar(**d, corte=CV)["cobertura"]
    comp = vendas.montar(**d, corte=CV, completude=COMP)["cobertura"]
    am = d["amostras_mes"]
    per = pd.to_datetime(dict(year=am["ano"], month=am["mes"], day=1))
    ini, fim = medidas.janela_12m(CV, COMP)
    assert fim == pd.Timestamp("2026-08-01")
    assert comp["amostras_12m"] == float(am.loc[(per >= ini) & (per <= fim), "amostras"].sum())
    assert sem["amostras_12m"] == float(am.loc[per >= CV - pd.DateOffset(months=12), "amostras"].sum())
    assert (comp["amostras_12m_ini"], comp["amostras_12m_fim"]) == ("2025-09-01", "2026-08-01")


# ---------------------------------------------------------------- técnico × executivo no mesmo dado
def _fc(modelo="cliente=lgbm,segmento=media_movel_12"):
    real = {m: (62_000.0 if m.month in (12, 1, 2) else 80_000.0) for m in MESES}
    real[pd.Timestamp("2026-11-01")] = 45_000.0                    # novembro ainda chegando
    lin = []
    for nivel in ("segmento", "cliente"):
        for seg, peso in (("A", 0.7), ("B", 0.3)):
            ent = seg if nivel == "segmento" else f"c{seg}"
            for m in MESES:
                lin.append({"nivel": nivel, "entidade_id": ent, "entidade_nome": ent, "segmento": seg, "periodo": m,
                            "realizado": real[m] * peso, "prev_p10": np.nan, "prev_p50": np.nan, "prev_p90": np.nan,
                            "potencial": 90_000.0 * peso})
            for m in FUT:
                lin.append({"nivel": nivel, "entidade_id": ent, "entidade_nome": ent, "segmento": seg, "periodo": m,
                            "realizado": np.nan, "prev_p10": 61_500.0 * peso, "prev_p50": 78_000.0 * peso,
                            "prev_p90": 85_000.0 * peso, "potencial": 90_000.0 * peso})
    return pd.DataFrame(lin).assign(granularidade="mes", data_corte=CORTE, versao_modelo=modelo + "+v1")


def _rc():
    return pd.DataFrame({"cliente_id": ["cA", "cB"], "cliente_nome": ["cA", "cB"], "segmento": ["A", "B"],
                         "porte": ["grande", "medio"], "classe": ["recorrente", "recorrente"],
                         "laboratorio_principal": ["7", "12"], "potencial_12m": [756_000.0, 324_000.0],
                         "alerta_tipo": [None, None], "acao_sugerida": [None, None], "explicacao": ["", ""],
                         "data_corte": [CORTE, CORTE]})


def _tabelas(modelo="cliente=lgbm,segmento=media_movel_12", cob=True):
    t = {"forecast_consumo": _fc(modelo), "resumo_cliente": _rc(), "completude": COMP}
    if cob:
        t["cobertura_calibrada"] = COB
    return t


def _tecnico(modelo="cliente=lgbm,segmento=media_movel_12"):
    return relatorio.resumo({"forecast_consumo": _fc(modelo)},
                            extras={"completude": COMP, "cobertura_calibrada": COB})["fatos"]


def _js_func(nome: str) -> str:
    from src.serving.relatorio_executivo_js import JS
    i = JS.index(f"function {nome}(")
    return JS[i:JS.index("\n}\n", i) + 2]


def _topo_node(payload: dict) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("node não instalado")
    from src.serving.relatorio_executivo_js import JS
    linha = lambda p: next(ln for ln in JS.splitlines() if ln.startswith(p))  # noqa: E731
    src = ("const A={ok:v=>v!=null&&isFinite(v)};const ok=A.ok;\n"
           + linha("const soma=") + "\n" + linha("const LIM_SEM_FAIXA=") + "\n"
           + f"const D={json.dumps(payload)};const M=D.meses.length;let sel={{seg:new Set()}};\n"
           + _js_func("serie") + _js_func("topo")
           + "const o=serie({porCliente:false,mask:new Uint8Array(0)});console.log(JSON.stringify(topo(o)));")
    r = subprocess.run([node, "-e", src], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_tecnico_e_executivo_mesma_janela_e_mesma_comparacao():
    f = _tecnico()
    p = rx.payload(_tabelas())
    # janela madura no payload: [ini, fim) em índices de `meses`
    a, b = p["j12"]
    assert (p["meses"][a], p["meses"][b - 1]) == ("2025-11-01", "2026-10-01")
    assert (pd.Timestamp(f["ini_12m"]), pd.Timestamp(f["fim_12m"])) == (pd.Timestamp("2025-11-01"),
                                                                         pd.Timestamp("2026-10-01"))
    # realizado por cliente (base do % Achieved do executivo) na mesma janela
    assert sum(p["cli"]["r12"]) == pytest.approx(f["real_12m"])
    t = _topo_node(p)
    assert t["r12"] == pytest.approx(f["real_12m"]) and t["r12a"] == pytest.approx(f["real_12m_ant"])
    assert t["p3"] == pytest.approx(f["prev_3m"])
    # modelo sem sazonalidade: os dois comparam com o ritmo recente (média dos 12 meses maduros × 3)
    assert p["cmp3"] == "ritmo" and t["ref3"] == pytest.approx(f["ritmo_3m"])
    assert medidas.ROTULO_3M["ritmo"] in relatorio_html._cartoes(f)


def test_comparacao_3m_segue_o_modelo_do_total():
    assert medidas.comparacao_3m("cliente=lgbm,segmento=media_movel_12") == "ritmo"
    assert medidas.comparacao_3m("ingenuo_sazonal_dev") == "igual"
    assert medidas.comparacao_3m("cliente=lgbm,segmento=theta") == "ano_anterior"
    f = _tecnico("cliente=lgbm,segmento=theta")
    p = rx.payload(_tabelas("cliente=lgbm,segmento=theta"))
    t = _topo_node(p)
    assert p["cmp3"] == "ano_anterior" and t["ref3"] == pytest.approx(f["aa_3m"])
    assert medidas.ROTULO_3M["ano_anterior"] in relatorio_html._cartoes(f)


def test_executivo_sem_8_em_cada_10_fixo():
    h = rx.html(_tabelas())
    assert "8 em cada 10" not in h and "Toda variação compara com o mesmo período" not in h
    assert medidas.frase_cobertura(COB) in h and "54%" in h and "80%" in h
    h2 = rx.html(_tabelas(cob=False))
    assert "8 em cada 10" not in h2 and medidas.frase_cobertura(None) in h2


def test_frase_cobertura():
    assert medidas.frase_cobertura(COB) == "no teste no passado, ela cobriu o realizado em 54% a 80% dos casos (alvo 80%)"
    assert "não veio" in medidas.frase_cobertura(None)
    assert "não veio" in medidas.frase_cobertura(pd.DataFrame(columns=["cobertura_calibrada"]))


def test_executivo_le_cobertura_e_completude_da_pasta(tmp_path):
    from src.serving.contrato import contrato
    fc = _fc()
    fc.to_parquet(tmp_path / contrato("forecast_consumo").arquivo, index=False)
    (tmp_path / "backtest").mkdir()
    COB.to_parquet(tmp_path / "backtest" / "cobertura_calibrada.parquet", index=False)
    COMP.to_parquet(tmp_path / "completude.parquet", index=False)
    t = rx.ler_tabelas(pasta=tmp_path)
    assert "cobertura_calibrada" in t and "completude" in t
    assert set(rx.de_saidas({**_tabelas()})) >= {"cobertura_calibrada", "completude"}


def test_notebook_passa_completude_e_cobertura_ao_executivo():
    from pathlib import Path
    txt = (Path(__file__).resolve().parents[1] / "notebooks" / "relatorio" / "relatorio_saidas.py").read_text(
        encoding="utf-8")
    chamada = re.search(r"relatorio_executivo\.de_saidas\((.*?)\)\)", txt, re.S).group(1)
    assert "completude" in chamada and "cobertura_calibrada" in chamada


def test_notebook_de_vendas_passa_completude():
    from pathlib import Path
    txt = (Path(__file__).resolve().parents[1] / "notebooks" / "50_dev" / "als_54_kpi_vendas.py").read_text(
        encoding="utf-8")
    assert re.search(r"vendas\.montar\(.*?completude=COMPLETUDE\)", txt, re.S)


# ---------------------------------------------------------------- "% do volume" em %
def test_pct_do_volume_sai_em_porcentagem():
    pend = pd.DataFrame({"lista": [pendencias_cadastro.L_SEM_PONTE] * 3, "posicao": [1, 2, 3],
                         "chave": ["s360:1", "s360:2", "s360:3"], "nome": ["a", "b", "c"], "segmento": [None] * 3,
                         "amostras_12m": [3000.0, 2000.0, 10.0], "pct_amostras_12m": [0.003, 0.002, 0.00001],
                         "n_contas": [None] * 3, "detalhe": ["x"] * 3})
    t = pendencias_cadastro.top(pend)[pendencias_cadastro.L_SEM_PONTE]
    assert list(t["% do volume"]) == ["0,3%", "0,2%", "0,0%"]
