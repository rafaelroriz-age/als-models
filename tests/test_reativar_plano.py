import pandas as pd

from src.pipeline import plano_segmento as ps
from src.pipeline import reativar as rv

CORTE = pd.Timestamp("2026-12-01")


def _eq():
    linhas = []
    # revenda "TRATORES X": 12 máquinas, 10 com 1 amostra em 2025 e paradas
    for i in range(10):
        linhas.append((i, "4442", 1, 1, "2025-03-10", "2025-03-10", 100, 7))
    linhas.append((10, "4442", 1, 8, "2024-01-10", "2026-11-05", 100, 7))
    linhas.append((11, "4442", 0, 1, "2025-05-10", "2025-05-10", 100, 7))   # cadastro inativo: fora
    # cliente comum: uma máquina com 2 amostras, recente (dentro da janela de 6 meses): fora
    linhas.append((20, "999", 1, 2, "2026-08-01", "2026-09-01", 200, 8))
    # máquina antiga com 2 amostras em 2021: fora (começou antes dos 36 meses)
    linhas.append((21, "999", 1, 2, "2021-01-01", "2021-02-01", 200, 8))
    # família com janela de 12 meses: parada há 8 meses não conta
    linhas.append((22, "555", 1, 1, "2026-03-01", "2026-03-01", 200, 8))
    e = pd.DataFrame(linhas, columns=["equipamento_id", "familia", "ativo", "amostras_vida", "primeira_coleta",
                                      "ultima_coleta", "cliente_id", "laboratorio_id"])
    e["entidade_id"] = e["cliente_id"].map({100: "111", 200: "222"})
    e["cliente_nome"] = e["cliente_id"].map({100: "TRATORES X LTDA", 200: "USINA Y"})
    e["segmento"] = e["cliente_id"].map({100: "Mobile", 200: "Sugar cane"})
    return e


def test_maquinas_a_reativar_regra_e_revenda():
    e = rv.maquinas(_eq(), CORTE, p=rv.ParametrosReativar(min_equip_revenda=10), janelas=pd.Series({"555": 12.0}), amostras_ano=pd.Series({"4442": 18.0}))
    t = rv.tabela(e)
    assert list(t.columns) == rv.COLUNAS_GOLD
    assert set(t["equipamento_id"].astype(int)) == set(range(10))
    assert t["cliente_revenda"].all()
    assert t["amostras_ano_estimadas"].sum() == 180  # família informada
    r = rv.resumo(t, e)
    assert r["maquinas_a_reativar"] == 10 and r["clientes_revenda"] == 1
    pc = rv.por_cliente(t, e)
    assert pc.loc[0, "maquinas_com_amostra"] == 12 and round(pc.loc[0, "pct_parque"], 3) == round(10 / 12, 3)


def test_amostras_ano_familia_soma_compartimentos():
    f = pd.DataFrame({"familia": ["A", "A", "B"], "variante": ["sem_diesel"] * 3, "coletas_ano": ["2", "3", "4"],
                      "familia_equipamento_id": ["1;2", "1;2", "3"], "de_para": ["casado_alta", "casado_alta",
                                                                                "casado_baixa"]})
    a = rv.amostras_ano_familia(f)
    assert a.to_dict() == {"1": 5.0, "2": 5.0}


def _pc():
    # plano 1: 95% Marine na base; plano 2: misto; plano 3: só usado pelo distribuidor
    return pd.DataFrame([
        (1, 1, "DIESEL MARITIMO", "motor", 95.0, 95), (2, 1, "DIESEL MARITIMO", "motor", 5.0, 5),
        (1, 2, "BASICO", "geral", 50.0, 50), (2, 2, "BASICO", "geral", 50.0, 50),
        (9, 1, "DIESEL MARITIMO", "motor", 40.0, 40), (9, 2, "BASICO", "geral", 20.0, 20),
        (9, 3, "ESPECIAL", None, 10.0, 10),
    ], columns=["cliente_id", "plano_id", "plano_nome", "aplicacao", "amostras", "amostras_brutas"])


def _seg():
    return pd.DataFrame({"cliente_id": [1, 2, 9], "entidade_id": ["a", "b", "mob"],
                         "cliente_nome": ["NAVEGACAO", "MINERA", "DISTRIBUIDORA LUB"],
                         "segmento": ["Maritime and Waterway", "Mining", "Lubricants"]})


def test_mapa_e_inferencia_pelo_plano():
    df = ps.com_segmento(_pc(), _seg())
    m = ps.mapa(df, min_amostras=10).set_index("plano_id")
    assert m.loc[1, "segmento_top"] == "Maritime and Waterway" and m.loc[1, "confianca"] == "alta"
    assert m.loc[2, "confianca"] == "baixa"
    assert m.loc[3, "confianca"] == "sem_base"
    assert m.loc[1, "amostras_alvo"] == 40
    a = ps.inferir(df, m.reset_index())
    pc = ps.por_cliente(a)
    assert pc.loc[0, "segmento_inferido_principal"] == "Maritime and Waterway"
    assert round(pc.loc[0, "pct_inferida"], 3) == round(40 / 70, 3)
    r = ps.resumo(df, m.reset_index(), a)
    assert r["amostras_alvo"] == 70 and r["segmentos_inferidos"] == {"Maritime and Waterway": 40}


def test_saidas_passam_no_contrato_g4():
    from src.pipeline import unidades as un
    from src.serving import kpis_resultado as kr
    from src.serving.contrato import aprovado, validar
    from tests.test_unidades import _amostras, _base
    mapa, clientes, resumo, labs = _base()
    uni = un.unidades(_amostras(), mapa, clientes, CORTE, resumo, labs)
    e = rv.maquinas(_eq(), CORTE, janelas=pd.Series({"555": 12.0}))
    maq = rv.tabela(e)
    df = ps.com_segmento(_pc(), _seg())
    m = ps.mapa(df, min_amostras=10)
    m = m.assign(data_corte=CORTE, plano_id=m["plano_id"].astype("int64").astype(str))[ps.COLUNAS_GOLD]
    k = kr.calcular(CORTE, maquinas=maq, unidades=uni, maquinas_anterior=maq.assign(ultima_coleta="2025-01-01"),
                    equipamentos_atuais=e[["equipamento_id", "ultima_coleta"]])
    assert k.set_index("kpi").loc["maquinas_reativadas", "valor"] == 10
    for nome, saida in {"unidades": uni, "maquinas_reativar": maq, "plano_segmento": m, "kpis_resultado": k}.items():
        r = validar(nome, saida)
        assert aprovado(r), (nome, [x for x in r if not x["ok"]])
