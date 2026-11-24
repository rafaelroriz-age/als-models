"""T75: perguntas-ouro, comparação com tolerância e gate G6."""
import pandas as pd
import pytest

from src.gates import agente as ag
from src.pipeline import dev
from tests.test_contrato import backtest, vendas
from tests.test_dev import CORTE, DESDE, entradas


@pytest.fixture(scope="module")
def saidas():
    serie = dev.series_mensais(*entradas(), DESDE, CORTE)
    s = dev.gerar(serie, CORTE, h=12, base_min_alerta=0, n_boot=20, churn_modelo=None)
    s["forecast_vendas"] = vendas()
    s["backtest_metricas"] = backtest()
    return s


@pytest.fixture(scope="module")
def perguntas(saidas):
    return ag.perguntas_ouro(saidas)


def test_perguntas_cobrem_temas_e_tem_resposta(perguntas):
    assert 15 <= len(perguntas) <= ag.N_PERGUNTAS
    assert len({p.id for p in perguntas}) == len(perguntas)
    assert {"kpi1", "alertas", "kpi2", "backtest", "frascos"} <= {p.tema for p in perguntas}
    for p in perguntas:
        assert p.esperado is not None and p.pergunta.endswith("?")


def test_esperado_bate_com_as_tabelas(saidas, perguntas):
    rc = saidas["resumo_cliente"].set_index("cliente_nome")
    p = next(p for p in perguntas if "mandou nos últimos 12 meses" in p.pergunta)
    nome = p.pergunta.split("cliente ")[1].split(" mandou")[0]
    assert p.esperado == pytest.approx(rc.at[nome, "realizado_12m"])
    tot = next(p for p in perguntas if p.pergunta == "Quanto a ALS deve faturar nos próximos 3 meses?")
    assert tot.esperado == pytest.approx(vendas()["faturamento_p50"].sum())


def test_respostas_certas_dao_100_e_g6_aprova(perguntas):
    def certa(p):
        if p.tipo == "numero":
            v = f"{p.esperado:,.0f}".replace(",", ".") if p.esperado >= 1000 else f"{p.esperado:.1f}".replace(".", ",")
            return f"A previsão é de {v} amostras, comparada ao ano anterior."
        if p.tipo == "fracao":
            return f"Está em {100 * p.esperado:.1f}%".replace(".", ",")
        if p.tipo == "lista":
            return "Os clientes são: " + ", ".join(p.esperado)
        return f"Resposta: {p.esperado} (o modelo ainda não calculou esse dado)"
    placar = ag.avaliar(perguntas, {p.id: certa(p) for p in perguntas})
    assert placar["acerto"].all(), placar.loc[~placar["acerto"], ["pergunta", "detalhe"]].to_dict("records")
    g = ag.g6(placar)
    assert g[0]["ok"] and g[0]["gate"] == "G6"


def test_respostas_erradas_reprovam(perguntas):
    placar = ag.avaliar(perguntas, {p.id: "Não sei responder." for p in perguntas[:-3]})
    assert not placar["acerto"].any()
    assert not ag.g6(placar)[0]["ok"]
    assert not ag.g6(pd.DataFrame())[0]["ok"]


def test_tolerancias():
    num = ag.Pergunta("P", "kpi1", "q?", "numero", 10_000.0, "x")
    assert ag.comparar("cerca de 10.150 amostras", num)[0]          # 1,5% de diferença
    assert not ag.comparar("cerca de 10.400 amostras", num)[0]      # 4%
    assert ag.comparar("cerca de 10 mil amostras", num)[0]
    fr = ag.Pergunta("P", "kpi1", "q?", "fracao", 0.354, "x")
    assert ag.comparar("35,4%", fr)[0] and not ag.comparar("38%", fr)[0]
    lista = ag.Pergunta("P", "kpi1", "q?", "lista", ["Alfa Ltda", "Beta SA", "Gama"], "x")
    assert ag.comparar("ALFA LTDA e Beta SA", lista)[0] and not ag.comparar("só a Gama", lista)[0]
    txt = ag.Pergunta("P", "f", "q?", "texto", "Mineração", "x")
    assert ag.comparar("o segmento é mineracao", txt)[0]
    assert not ag.comparar(None, num)[0]
