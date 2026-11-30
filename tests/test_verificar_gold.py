"""D40 (T101): verificação da Gold e conferência medidas × origem, com um Spark de mentira sobre SQLite."""
import sqlite3

import pandas as pd
import pytest

from src.serving import gold_semantico, medidas, verificar_gold
from src.serving.contrato import contrato
from tests.test_relatorio_executivo import tabelas as tab_consumo  # noqa: F401  (fixture)
from tests.test_vendas import CORTE as CORTE_V, dados  # noqa: F401  (fixture)

S = "ds_forecast"


class _Res:
    def __init__(self, cur):
        self.columns = [d[0] for d in cur.description]
        self._rows = cur.fetchall()

    def first(self):
        return self._rows[0] if self._rows else None

    def collect(self):
        return self._rows


class FakeSpark:
    """`spark.sql` e `spark.catalog.tableExists` sobre SQLite (o prefixo `ds_forecast.` é tirado dos nomes)."""

    def __init__(self):
        self.con = sqlite3.connect(":memory:")
        self.catalog = self

    def tableExists(self, nome):  # noqa: N802 - API do Spark
        q = "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?"
        return self.con.execute(q, (nome.split(".")[-1],)).fetchone() is not None

    def sql(self, q):
        return _Res(self.con.execute(q.replace(f"{S}.", "")))

    def carregar(self, saida, df):
        df = df.copy()
        for c in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[c]):
                df[c] = df[c].dt.strftime("%Y-%m-%d")
        df.to_sql(f"als_fc_{saida}", self.con, index=False, if_exists="replace")


@pytest.fixture
def tabelas(tab_consumo, dados):  # noqa: F811
    """{saída: df} como o mensal e o diário gravam na Gold."""
    from src.pipeline import vendas
    r = vendas.montar(**dados, corte=CORTE_V, h_forecast=12)
    tv = vendas.saidas_contrato(r, CORTE_V)
    tv["backtest_vendas_metricas"] = r["backtest_vendas_metricas"]
    cons = {k: v for k, v in tab_consumo.items() if k != "acompanhamento_diario"}
    cons["cenarios"] = pd.DataFrame({c: [None] for c in contrato("cenarios").nomes()})
    cons["mix_laboratorio"] = pd.DataFrame({c: [None] for c in contrato("mix_laboratorio").nomes()})
    if not len(cons["alertas"]):   # a fixture não gera alerta; a Gold nunca grava tabela vazia
        cons["alertas"] = pd.DataFrame([{c: None for c in contrato("alertas").nomes()} | {"tipo": "queda"}])
    out = dict(gold_semantico.preparar(cons))
    out.update({n: tv[n] for n in ("vendas_mensal", "vendas_parametros", "vendas_classes", "forecast_vendas")})
    out["acompanhamento_diario"] = tab_consumo["acompanhamento_diario"]
    out["medidas_consumo"] = medidas.consumo({**tab_consumo, "alertas": cons["alertas"]})
    out["medidas_vendas"] = medidas.vendas(tv)
    out["medidas_diario"] = medidas.diario(tab_consumo["acompanhamento_diario"])
    return out


def _spark(tabelas, sem=()):
    sp = FakeSpark()
    for n, df in tabelas.items():
        if n not in sem:
            sp.carregar(n, df)
    return sp


def test_gold_pronta_e_falta_de_tabela(tabelas):
    assert verificar_gold.verificar(_spark(tabelas), S, ("consumo", "vendas", "diario")) == []   # backtest opcional
    sp = _spark(tabelas, sem=("vendas_classes",))
    assert verificar_gold.verificar(sp, S, "vendas") == [f"FALTA a tabela {S}.als_fc_vendas_classes"]


def test_medidas_conferem_com_a_origem_e_acusam_divergencia(tabelas):
    assert verificar_gold.conferir(_spark(tabelas), S) == []
    mv = tabelas["medidas_vendas"].copy()
    mv.loc[mv["medida"] == "Faturamento realizado", "valor"] += 1000
    probs = verificar_gold.conferir(_spark({**tabelas, "medidas_vendas": mv}), S)
    assert len(probs) == 1 and probs[0].startswith("Faturamento realizado")


def test_igual_trata_blank_como_zero():
    assert verificar_gold.igual(None, 0) and verificar_gold.igual(float("nan"), None)
    assert not verificar_gold.igual(None, 3) and verificar_gold.igual(10.0, 10.2)
