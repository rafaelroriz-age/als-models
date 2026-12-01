"""T106: os alertas do mensal olham o último mês fechado já ≥ 95% lançado, não o mês que ainda está chegando.

Rodada de 01/12: novembro só ~57% lançado virou 28 quedas (MRS −96%, WEG −99%)."""
import pandas as pd
import pytest

from src.pipeline import acompanhamento as ac
from src.pipeline import dev
from src.serving.contrato import aprovado, validar
from tests.test_dev import CORTE, DESDE, entradas

SET, AGO = CORTE - pd.DateOffset(months=1), CORTE - pd.DateOffset(months=2)


def _curva() -> pd.DataFrame:
    """Curva de completude: 55% no dia do fechamento, 95% em 30 dias, 100% em 90."""
    return pd.DataFrame({"dias": list(ac.DIAS_COMPLETUDE), "fracao": [0.55, 0.75, 0.85, 0.95, 0.98, 0.99, 1.0]})


@pytest.fixture(scope="module")
def serie():
    return dev.series_mensais(*entradas(), DESDE, CORTE)


def _muda(s: pd.DataFrame, cli: str, mes: pd.Timestamp, fator: float) -> pd.DataFrame:
    s = s.copy()
    m = (s["nivel"] == "cliente") & (s["entidade_id"] == cli)
    base = s.loc[m & (s["periodo"] == mes - pd.DateOffset(months=12)), "y"].iat[0]
    s.loc[m & (s["periodo"] == mes), "y"] = round(base * fator)
    return s


def test_mes_alerta_pula_mes_ainda_chegando():
    assert ac.mes_alerta(CORTE, None) == SET                                   # sem curva: último mês fechado
    assert ac.mes_alerta(CORTE, pd.DataFrame(columns=["dias", "fracao"])) == SET
    assert ac.mes_alerta(CORTE, _curva()) == AGO                               # leitura = corte: set. ~55% lançado
    assert ac.mes_alerta(CORTE, _curva(), leitura=pd.Timestamp("2026-10-31")) == SET   # 31 dias: ≥ 95%
    assert ac.mes_alerta(CORTE, _curva(), leitura=pd.Timestamp("2026-10-31"), fracao_min=0.99) == AGO
    assert ac.FRACAO_ALERTA == 0.95


def test_mes_alerta_relativo_ao_fim_da_curva():
    """A fração é relativa ao fim da curva (90 dias), como nos fatores de completude."""
    c = _curva().assign(fracao=lambda d: d["fracao"] * 0.9)                    # mesmo formato, fim em 0,9
    assert ac.mes_alerta(CORTE, c) == AGO


def test_alertas_no_mes_dado(serie):
    s = _muda(_muda(serie, "11111111", AGO, 0.5), "11111111", SET, 1.0)
    assert dev.alertas(s, CORTE, base_min=0).empty                             # setembro normal: nada
    al = dev.alertas(s, CORTE, base_min=0, mes=AGO)
    assert list(al["tipo"]) == ["queda"] and (al["periodo"] == AGO).all()
    assert aprovado(validar("alertas", al))


def test_alertas_observados_usa_o_mes_do_alerta(serie):
    s = _muda(serie, "11111111", AGO, 0.5)
    al = dev.alertas(s, CORTE, base_min=0, mes=AGO)
    obs = ac.alertas_observados(al, s, CORTE)
    esperado = s.loc[(s["nivel"] == "cliente") & (s["entidade_id"] == "11111111") & (s["periodo"] == AGO), "y"].iat[0]
    assert obs["valor_atual"].iat[0] == esperado


def test_gerar_nao_alerta_o_mes_cru(serie):
    """Com a curva, o mês ainda chegando (setembro, lido no corte) não gera queda; o alerta é de agosto."""
    s = _muda(_muda(serie, "11111111", SET, 0.3), "22222222", AGO, 0.4)
    out = dev.gerar(s, CORTE, h=3, n_boot=5, base_min_alerta=0, confirmar_alerta=1, completude=_curva(),
                    leitura=CORTE)
    al = out["alertas"]
    assert (pd.to_datetime(al["periodo"]) == AGO).all()
    assert "11111111" not in set(al.loc[al["tipo"] == "queda", "entidade_id"])
    assert "22222222" in set(al.loc[al["tipo"] == "queda", "entidade_id"])
    sem = dev.gerar(s, CORTE, h=3, n_boot=5, base_min_alerta=0, confirmar_alerta=1)
    assert "11111111" in set(sem["alertas"].loc[sem["alertas"]["tipo"] == "queda", "entidade_id"])   # sem curva: set.
