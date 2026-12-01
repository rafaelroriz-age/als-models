"""T81: acompanhamento diário (mês corrente parcial × previsão da última rodada mensal), sem retreinar."""
import numpy as np
import pandas as pd
import pytest

from src.pipeline import acompanhamento as ac
from src.pipeline import dev
from src.serving import gold
from src.serving.contrato import aprovado, contrato, validar

MES = pd.Timestamp("2026-11-01")
LEITURA = pd.Timestamp("2026-11-15")      # 15 de 30 dias: metade do mês


def _serie(valores: dict[str, float]) -> pd.DataFrame:
    """Série mensal (formato de dev.series_mensais) só com o mês corrente parcial: clientes + soma por segmento."""
    seg = {"c1": "Mineração", "c2": "Mineração", "c3": "Transporte", "c9": "Transporte"}
    cli = pd.DataFrame({"nivel": "cliente", "entidade_id": list(valores), "entidade_nome": [f"Cliente {c}" for c in valores],
                        "cliente_id": list(valores), "segmento": [seg[c] for c in valores], "periodo": MES,
                        "y": [float(v) for v in valores.values()]})
    s = cli.groupby("segmento", as_index=False)["y"].sum().assign(
        nivel="segmento", entidade_id=lambda d: d["segmento"], entidade_nome=lambda d: d["segmento"], cliente_id=None,
        periodo=MES)
    return pd.concat([s[cli.columns], cli], ignore_index=True)


def _previsao(corte="2026-11-01") -> pd.DataFrame:
    """forecast_consumo da última rodada mensal: c1, c2 (Mineração), c3 (Transporte), p50 = 100 no mês corrente."""
    linhas = []
    for nivel, ent, seg, p in (("segmento", "Mineração", "Mineração", 200.0), ("segmento", "Transporte", "Transporte", 100.0),
                               ("cliente", "c1", "Mineração", 100.0), ("cliente", "c2", "Mineração", 100.0),
                               ("cliente", "c3", "Transporte", 100.0)):
        for per, real, p50 in ((pd.Timestamp("2026-10-01"), 90.0, None), (MES, None, p), (pd.Timestamp("2026-12-01"), None, p)):
            linhas.append({"nivel": nivel, "entidade_id": ent, "entidade_nome": f"Cliente {ent}" if nivel == "cliente" else ent,
                           "cliente_id": ent if nivel == "cliente" else None, "segmento": seg, "granularidade": "mes",
                           "periodo": per, "realizado": real, "prev_p10": None if p50 is None else 0.8 * p50,
                           "prev_p50": p50, "prev_p90": None if p50 is None else 1.2 * p50, "potencial": None,
                           "potencial_p10": None, "potencial_p90": None, "data_corte": pd.Timestamp(corte),
                           "versao_modelo": "theta+abc"})
    return pd.DataFrame(linhas)


def test_janela_diaria_usa_ontem_e_fecha_o_mes_anterior_no_dia_1():
    j = ac.janela_diaria("2026-11-15")
    assert j == (MES, pd.Timestamp("2026-11-16"), pd.Timestamp("2026-12-01"), pd.Timestamp("2026-11-15"))
    # rodando em 01/12 sem data: a leitura é ontem (30/11) e o mês acompanhado é novembro inteiro
    assert ac.janela_diaria(None, hoje=pd.Timestamp("2026-12-01"))[0] == MES
    assert ac.janela_diaria(None, hoje=pd.Timestamp("2026-12-01"))[3] == pd.Timestamp("2026-11-30")


def test_mes_parcial_realizado_pct_e_projecao():
    d = ac.acompanhamento_diario(_serie({"c1": 50, "c2": 20, "c3": 0}), _previsao(), LEITURA)
    c1 = d[(d["nivel"] == "cliente") & (d["entidade_id"] == "c1")].iloc[0]
    assert c1["dias_decorridos"] == 15 and c1["dias_no_mes"] == 30
    assert c1["fracao_esperada"] == pytest.approx(0.5)
    assert c1["realizado_mes"] == 50 and c1["prev_p50"] == 100
    assert c1["esperado_ate_hoje"] == pytest.approx(50)
    assert c1["pct_previsto"] == pytest.approx(0.5)          # metade do mês previsto já realizado
    assert c1["pct_ritmo"] == pytest.approx(1.0)              # no ritmo esperado para o dia 15
    assert c1["projecao_mes"] == pytest.approx(100)
    assert c1["situacao"] == "dentro" and pd.isna(c1["alerta_tipo"])
    assert c1["data_corte_previsao"] == MES and c1["periodo"] == MES and c1["data_leitura"] == LEITURA


def test_alertas_do_mes_parcial_queda_e_sem_envio():
    d = ac.acompanhamento_diario(_serie({"c1": 50, "c2": 20, "c3": 0}), _previsao(), LEITURA).set_index("entidade_id")
    assert d.at["c2", "alerta_tipo"] == "queda_no_mes"            # 20 contra 50 esperados: 60% abaixo do ritmo
    assert d.at["c2", "alerta_variacao_pct"] == pytest.approx(0.6)
    assert d.at["c2", "situacao"] == "abaixo"                     # projeção 40 < p10 80
    assert d.at["c3", "alerta_tipo"] == "sem_envio_no_mes"        # nada no mês até a metade
    assert d.at["c3", "alerta_variacao_pct"] == pytest.approx(1.0)


def test_sem_alerta_no_comeco_do_mes_nem_com_base_pequena():
    cedo = ac.acompanhamento_diario(_serie({"c1": 1, "c2": 0, "c3": 0}), _previsao(), pd.Timestamp("2026-11-05"))
    assert cedo["alerta_tipo"].isna().all()                       # 5/30 dias: cedo demais para alertar
    pequeno = ac.acompanhamento_diario(_serie({"c1": 1, "c2": 0, "c3": 0}), _previsao(), LEITURA, base_min=500)
    assert pequeno["alerta_tipo"].isna().all()


def test_total_soma_segmentos_e_cliente_sem_previsao():
    d = ac.acompanhamento_diario(_serie({"c1": 50, "c2": 20, "c3": 0, "c9": 7}), _previsao(), LEITURA)
    tot = d[d["nivel"] == "total"].iloc[0]
    assert tot["entidade_id"] == "total" and tot["realizado_mes"] == 77 and tot["prev_p50"] == 300
    assert tot["prev_p10"] == pytest.approx(240) and tot["prev_p90"] == pytest.approx(360)
    novo = d[d["entidade_id"] == "c9"].iloc[0]                    # mandou amostra mas não estava na previsão
    assert novo["situacao"] == "sem_previsao" and np.isnan(novo["prev_p50"]) and novo["realizado_mes"] == 7
    assert set(d["nivel"]) == {"total", "segmento", "cliente"}


def test_usa_a_ultima_rodada_que_tem_o_mes():
    prev = pd.concat([_previsao("2026-10-01").assign(prev_p50=lambda x: x["prev_p50"] * 9), _previsao("2026-11-01")])
    d = ac.acompanhamento_diario(_serie({"c1": 50, "c2": 20, "c3": 0}), prev, LEITURA)
    assert (d["data_corte_previsao"].dropna() == MES).all()
    assert d.loc[d["entidade_id"] == "c1", "prev_p50"].iat[0] == 100


def test_dias_de_defasagem_reduzem_o_esperado():
    d = ac.acompanhamento_diario(_serie({"c1": 50, "c2": 20, "c3": 0}), _previsao(), LEITURA, dias_defasagem=3)
    c1 = d[d["entidade_id"] == "c1"].iloc[0]
    assert c1["fracao_esperada"] == pytest.approx(12 / 30) and c1["esperado_ate_hoje"] == pytest.approx(40)


def test_sem_previsao_do_mes_erro_claro():
    prev = _previsao()
    with pytest.raises(ValueError, match="previsão"):
        ac.acompanhamento_diario(_serie({"c1": 1}), prev[prev["periodo"] != MES], LEITURA)


def test_passa_no_g4_e_grava_na_gold_por_data_leitura():
    d = ac.acompanhamento_diario(_serie({"c1": 50, "c2": 20, "c3": 0, "c9": 7}), _previsao(), LEITURA)
    assert list(d.columns) == contrato("acompanhamento_diario").nomes()
    res = validar("acompanhamento_diario", d)
    assert aprovado(res), [r for r in res if not r["ok"]]
    p = gold.especificar("acompanhamento_diario", d, "gold")
    assert p.tabela == "gold.als_fc_acompanhamento_diario"
    # só o dia lido é substituído: a previsão mensal e os outros dias ficam intactos
    assert p.condicao == "data_leitura = DATE'2026-11-15'" and p.data_corte == "2026-11-15"


def test_g4_pega_pct_inconsistente_e_leitura_misturada():
    d = ac.acompanhamento_diario(_serie({"c1": 50, "c2": 20, "c3": 0}), _previsao(), LEITURA)
    ruim = d.copy()
    ruim.loc[ruim.index[0], "pct_previsto"] = 9.0
    assert not aprovado(validar("acompanhamento_diario", ruim))
    dois = pd.concat([d, d.assign(data_leitura=pd.Timestamp("2026-11-14"))])
    assert not aprovado(validar("acompanhamento_diario", dois))


def test_sql_previsao_do_mes_le_so_o_necessario():
    sql = ac.sql_previsao_mes("gold.als_fc_forecast_consumo", MES)
    assert "gold.als_fc_forecast_consumo" in sql and "periodo = DATE'2026-11-01'" in sql
    assert "'segmento'" in sql and "'cliente'" in sql and "equipamento" not in sql
    with pytest.raises(ValueError):
        ac.sql_previsao_mes("gold.x; DROP", MES)


def test_serie_do_mes_parcial_pela_rota_do_notebook():
    """O notebook diário lê as amostras até a leitura e monta a série com corte = mês seguinte (inclui o parcial)."""
    from tests.test_dev import entradas
    amostras, clientes, accounts = entradas()
    nov = amostras[amostras["mes"] == 9].assign(ano=2026, mes=11)     # coletas de novembro até o dia lido
    desde, _, corte_serie, _ = ac.janela_diaria("2026-11-15")
    s = dev.series_mensais(pd.concat([amostras, nov]), clientes, accounts, desde, corte_serie)
    assert set(s["periodo"]) == {MES}
    assert s.loc[s["nivel"] == "cliente", "y"].sum() == nov["amostras"].sum()


def test_gravar_diario_valida_e_grava_parquet_e_json(tmp_path):
    d = ac.acompanhamento_diario(_serie({"c1": 50, "c2": 20, "c3": 0}), _previsao(), LEITURA)
    rel = ac.gravar_diario(d, tmp_path)
    assert rel["aprovado"] and rel["data_leitura"] == "2026-11-15"
    assert rel["alertas"] == {"queda_no_mes": 1, "sem_envio_no_mes": 1}
    assert len(pd.read_parquet(tmp_path / "acompanhamento_diario.parquet")) == len(d)
    assert (tmp_path / "relatorio_diario.json").exists()
    ruim = d.assign(pct_previsto=9.0)
    assert not ac.gravar_diario(ruim, tmp_path / "x")["aprovado"]
    assert not (tmp_path / "x" / "acompanhamento_diario.parquet").exists()


# ---------------------------------------------------------------- T104: atraso de lançamento no diário
def _atraso(pares: dict[int, int]) -> pd.DataFrame:
    """Resultado de sql_atraso_amostra: [dias, amostras] (dias entre coleta e entrada no laboratório)."""
    return pd.DataFrame({"dias": list(pares), "amostras": list(pares.values())})


def test_sql_atraso_amostra_le_so_meses_maduros():
    sql = ac.sql_atraso_amostra(MES)
    assert "DATEDIFF(a.data_entrada_laboratorio, a.data_coleta)" in sql
    assert "a.data_coleta >= '2025-11-01'" in sql                 # 12 meses antes do mês acompanhado
    assert "a.data_coleta < '2026-08-03'" in sql                  # só coletas que já tiveram 90 dias para entrar
    assert "GROUP BY" in sql and "excluido" in sql


def test_curva_atraso_relativa_ao_fim_e_vazia_sem_dado():
    g = ac.curva_atraso(_atraso({0: 2, 10: 2, 200: 6}), max_dias=30)   # 200 dias passa do fim: fica de fora
    assert g.index[0] == 0 and g.index[-1] == 30
    assert g.loc[0] == pytest.approx(0.5) and g.loc[9] == pytest.approx(0.5) and g.loc[10] == pytest.approx(1.0)
    assert ac.curva_atraso(_atraso({})) is None and ac.curva_atraso(None) is None


def test_fracao_chegada_mes_coleta_uniforme():
    sem_atraso = ac.curva_atraso(_atraso({0: 1}))
    assert ac.fracao_chegada_mes(sem_atraso, 15, 30) == pytest.approx(0.5)      # sem atraso = dias corridos
    assert ac.fracao_chegada_mes(None, 15, 30) == pytest.approx(0.5)
    dez = ac.curva_atraso(_atraso({10: 1}))                                       # toda amostra leva 10 dias
    assert ac.fracao_chegada_mes(dez, 30, 30) == pytest.approx(20 / 30)          # coletas dos dias 1–20
    assert ac.fracao_chegada_mes(dez, 10, 30) == 0.0
    assert ac.fracao_chegada_mes(dez, 0, 30) == 0.0


def test_ultimo_dia_com_atraso_nao_vira_queda():
    """Leitura de 30/11 (caso de 01/12/2026): com 10 dias de atraso só 2/3 do mês chegou; 66 de p50 100 está no ritmo."""
    fim = pd.Timestamp("2026-11-30")
    dez = ac.curva_atraso(_atraso({10: 1}))
    sem = ac.acompanhamento_diario(_serie({"c1": 66, "c2": 66, "c3": 66}), _previsao(), fim)
    assert (sem["alerta_tipo"] == "queda_no_mes").sum() == 3                    # sem curva: 66% do mês inteiro = queda
    d = ac.acompanhamento_diario(_serie({"c1": 66, "c2": 66, "c3": 66}), _previsao(), fim, curva_atraso=dez)
    c1 = d.set_index("entidade_id").loc["c1"]
    assert c1["fracao_esperada"] == pytest.approx(20 / 30)
    assert c1["esperado_ate_hoje"] == pytest.approx(100 * 20 / 30)
    assert c1["pct_ritmo"] == pytest.approx(0.99) and c1["projecao_mes"] == pytest.approx(99)
    assert c1["situacao"] == "dentro" and d["alerta_tipo"].isna().all()
    assert aprovado(validar("acompanhamento_diario", d))


def test_com_atraso_alerta_exige_esperado_minimo():
    """Com 10 dias de atraso, no dia 13 só as coletas dos dias 1–3 podiam ter chegado (esperado 10 < 50/3):
    zero amostras ainda não é queda. No dia 16 o esperado (20) já basta e zero amostras vira sem envio."""
    dez = ac.curva_atraso(_atraso({10: 1}))
    zeros = _serie({"c1": 0, "c2": 0, "c3": 0})
    cedo = ac.acompanhamento_diario(zeros, _previsao(), pd.Timestamp("2026-11-13"), curva_atraso=dez)
    assert cedo.set_index("entidade_id").at["c1", "esperado_ate_hoje"] == pytest.approx(10)
    assert cedo["alerta_tipo"].isna().all()
    sem = ac.acompanhamento_diario(zeros, _previsao(), pd.Timestamp("2026-11-13"))
    assert (sem["alerta_tipo"] == "queda_no_mes").sum() == 3                   # sem curva, o mesmo dia alertava
    d16 = ac.acompanhamento_diario(zeros, _previsao(), pd.Timestamp("2026-11-16"), curva_atraso=dez)
    assert d16.set_index("entidade_id").at["c1", "esperado_ate_hoje"] == pytest.approx(20)
    assert (d16["alerta_tipo"] == "sem_envio_no_mes").sum() == 3
