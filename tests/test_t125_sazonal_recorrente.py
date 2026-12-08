"""T125: aviso de sazonalidade também no consumo (técnico e executivo), com o mesmo helper do vendas (T120), e
"recorrente" com o universo explícito (consumo = classe do S360; vendas = classe do Forecast 27)."""
import html

import pandas as pd
import pytest

from src.serving import avisos, relatorio, relatorio_executivo, relatorio_vendas
from src.serving.relatorio_texto import aviso_sazonal as aviso_consumo
from src.serving.relatorio_texto import _mes, cuidados
from tests.test_relatorio_executivo import _dados
from tests.test_relatorio_executivo import tabelas  # noqa: F401  (fixture)
from tests.test_relatorio_vendas import tabelas as tab_vendas  # noqa: F401  (fixture)
from tests.test_t107_comparacoes_relatorio import COMP, HOJE, _fc
from tests.test_vendas import CORTE as CORTE_V
from tests.test_vendas import dados  # noqa: F401  (fixture)


# ---------------------------------------------------------------- helper comum
def _serie(valores: dict, ini="2025-01-01", n=23, base=100.0) -> pd.Series:
    idx = pd.date_range(ini, periods=n, freq="MS")
    return pd.Series([valores.get(f"{m:%Y-%m}", base) for m in idx], index=idx)


def test_helper_aponta_mes_do_ano_anterior_abaixo_da_media_com_previsao_plana():
    real = _serie({"2025-12": 70.0, "2026-01": 120.0})                # jan/25 a nov/26
    prev = pd.Series(100.0, index=pd.date_range("2026-12-01", periods=12, freq="MS"))
    r = avisos.meses_fora_do_padrao(real, prev)
    assert r is not None
    media = float(real.tail(12).mean())
    assert r["media"] == pytest.approx(media)                         # calculada da série, sem número fixo
    assert [m["mes_aa"] for m in r["meses"]] == [pd.Timestamp("2025-12-01"), pd.Timestamp("2026-01-01")]
    assert r["meses"][0]["desvio"] == pytest.approx(70 / media - 1)
    assert r["meses"][0]["prev"] == 100.0 and r["lado"] == "abaixo ou acima"


def test_helper_sem_aviso_quando_desvio_pequeno_ou_previsao_acompanha():
    prev = pd.Series(100.0, index=pd.date_range("2026-12-01", periods=12, freq="MS"))
    assert avisos.meses_fora_do_padrao(_serie({"2025-12": 90.0}), prev) is None          # −10%: abaixo do limiar
    # previsão sazonal que já repete o vale: sem aviso
    real = _serie({"2025-12": 70.0})
    prev_saz = prev.copy()
    prev_saz.iloc[0] = 70.0
    assert avisos.meses_fora_do_padrao(real, prev_saz) is None
    assert avisos.meses_fora_do_padrao(real.tail(11), prev) is None                      # menos de 12 meses maduros
    assert avisos.LIMIAR_SAZONAL == relatorio_vendas.LIMIAR_SAZONAL == 0.15


# ---------------------------------------------------------------- consumo técnico
def _fatos(saidas=None):
    s = saidas if saidas is not None else {"forecast_consumo": _fc()}
    return relatorio.resumo(s, extras={"completude": COMP, "hoje": HOJE})["fatos"]


def test_consumo_tecnico_avisa_sazonalidade_com_meses_maduros():
    f = _fatos()
    saz = f["sazonal"]
    # média dos 12 meses MADUROS (nov/25–out/26; nov/26 ainda chegando fica fora, D43) = a do resumo
    assert saz["media"] == pytest.approx(f["media_12m"]) == pytest.approx((3 * 62_000 + 9 * 80_000) / 12)
    assert [m["mes_aa"] for m in saz["meses"]] == list(pd.date_range("2025-12-01", periods=3, freq="MS"))
    av = aviso_consumo(f)
    assert av and "dez/25" in av and "dez/26" in av and "abaixo da previsão" in av and "Sazonalidade" in av
    assert "62,0 mil" in av and "78,0 mil" in av
    assert av in cuidados(f)
    h = relatorio.html({"forecast_consumo": _fc()}, extras={"completude": COMP, "hoje": HOJE})
    assert "Sazonalidade" in h and "dez/25" in h


def test_consumo_tecnico_sem_aviso_quando_ano_foi_estavel():
    fc = _fc()
    fc.loc[fc["realizado"].notna(), "realizado"] = fc.loc[fc["realizado"].notna(), "segmento"].map(
        {"A": 56_000.0, "B": 24_000.0})
    f = _fatos({"forecast_consumo": fc})
    assert f.get("sazonal") is None and aviso_consumo(f) is None


def test_consumo_tecnico_explica_recorrente_do_s360():
    rc = pd.DataFrame({"cliente_id": list("abcde"), "classe": ["recorrente"] * 3 + ["churn", "novo"]})
    f = _fatos({"forecast_consumo": _fc(), "resumo_cliente": rc})
    assert f["n_recorrente"] == 3
    frase = next(c for c in cuidados(f) if "Recorrente" in c)
    assert "S360" in frase and "3 clientes" in frase and "Forecast 27" in frase
    assert "Recorrente" not in " ".join(cuidados(_fatos()))           # sem resumo_cliente, sem a frase


# ---------------------------------------------------------------- consumo executivo
def test_consumo_executivo_avisa_sazonalidade_e_rotula_classe(tabelas):  # noqa: F811
    t = relatorio_executivo.de_saidas(tabelas)
    fc = t["forecast_consumo"].copy()
    corte = pd.to_datetime(fc["data_corte"]).max()
    aa = pd.to_datetime(fc["periodo"]) == corte - pd.DateOffset(years=1)
    fc.loc[aa, "realizado"] = fc.loc[aa, "realizado"] * 0.3
    t2 = {**t, "forecast_consumo": fc}
    av = relatorio_executivo.aviso_sazonal(t2)
    assert av and "Sazonalidade" in av and _mes(corte) in av
    h = relatorio_executivo.html(t2)
    assert av in h and h == relatorio_executivo.html(t2)               # estável
    rotulos = {f["key"]: f["label"] for f in _dados(h)["filtros"]}
    assert rotulos["classe"] == "Classe do cliente (S360)" and "'Classe (S360)'" in h


# ---------------------------------------------------------------- vendas
def test_vendas_aviso_sazonal_usa_o_helper_comum(tab_vendas):  # noqa: F811
    vm = tab_vendas["vendas_mensal"].copy()
    mes_aa = pd.to_datetime(vm["periodo"]) == CORTE_V - pd.DateOffset(years=1)
    vm.loc[mes_aa, "faturamento"] = vm.loc[mes_aa, "faturamento"] * 0.6
    t = {**tab_vendas, "vendas_mensal": vm}
    av = relatorio_vendas.aviso_sazonal(t)
    v = vm.assign(periodo=pd.to_datetime(vm["periodo"])).set_index("periodo")["faturamento"].sort_index()
    media = float(v[v.index < CORTE_V].tail(12).mean())
    assert av and relatorio_vendas._r(media) in av


def test_vendas_tecnico_explica_recorrente_do_forecast27(tab_vendas):  # noqa: F811
    h = relatorio_vendas.html_tecnico(tab_vendas)
    assert "Classes de cliente (planilha comercial)" in h   # T136
    vc = tab_vendas["vendas_classes"]
    n = int(vc.loc[vc["classe"] == "recorrente", "clientes"].sum())
    frase = relatorio_vendas.frase_recorrente(tab_vendas)
    assert frase and f"{n} cliente" in frase and "planilha comercial" in frase and "S360" in frase
    assert html.escape(frase) in h
