"""T133: "não capturado" com uma definição só, rótulo da linha de potencial, tabela de alertas que avisa o corte,
e a borda da queda > 20% (variação mostrada = observado; a regra roda na série completada)."""
import pandas as pd
from src.pipeline import acompanhamento as ac
from src.serving import relatorio
from src.serving.relatorio_texto import como_chegamos, frases_resumo

CORTE = pd.Timestamp("2026-12-01")
MES = pd.Timestamp("2026-10-01")


def _pa():
    """Dois segmentos; cliente c1 acima do potencial compensa c2 abaixo dentro do segmento A."""
    cli = pd.DataFrame({"nivel": "cliente", "entidade_id": ["c1", "c2", "c3"], "entidade_nome": ["X", "Y", "Z"],
                        "segmento": ["A", "A", "B"], "realizado_12m": [300.0, 100.0, 50.0],
                        "potencial_12m": [200.0, 400.0, 150.0]})
    seg = pd.DataFrame({"nivel": "segmento", "entidade_id": ["A", "B"], "entidade_nome": ["A", "B"],
                        "segmento": ["A", "B"], "realizado_12m": [400.0, 50.0], "potencial_12m": [600.0, 150.0]})
    d = pd.concat([cli, seg], ignore_index=True)
    d["pct_achieved"] = d["realizado_12m"] / d["potencial_12m"]
    return d


def test_nao_capturado_do_segmento_e_soma_dos_clientes_abaixo():
    t = relatorio.resumo({"pct_achieved": _pa()})
    s = t["segmentos"].set_index("segmento")
    assert s.loc["A", "não capturado"] == 300.0      # só c2 (400 − 100); c1 acima do potencial não compensa
    assert s.loc["B", "não capturado"] == 100.0
    assert t["fatos"]["gap_total"] == 400.0           # mesma definição no total
    assert dict(t["fatos"]["gap_segmentos_top3"])["A"] == 0.75


def test_texto_nao_liga_gap_ao_percentual_liquido():
    f = relatorio.resumo({"pct_achieved": _pa()})["fatos"]
    f.update(real_12m_pa=450.0, pot_12m_pa=750.0)
    txt = " ".join(frases_resumo(f))
    assert "% do potencial atingido" in txt and "clientes abaixo da referência" in txt   # T136
    assert "líquido" in txt


def _al(n):
    return pd.DataFrame({"entidade_id": [f"c{i}" for i in range(n)], "entidade_nome": [f"N{i}" for i in range(n)],
                         "segmento": [f"S{i}" for i in range(n)], "periodo": MES, "tipo": "queda",
                         "valor_base": 100.0, "valor_atual": 50.0, "variacao_pct": 0.5,
                         "detalhe": "base=ano_anterior; confirmada em 3 meses"})


def test_tabela_de_alertas_avisa_quando_corta():
    saidas = {"alertas": _al(14)}
    t = relatorio.resumo(saidas)
    assert t["fatos"]["alertas_seg_total"] == 14 and t["fatos"]["alertas_seg_mostrados"] == 10
    assert "10 de 14" in relatorio.markdown(saidas) and "10 de 14" in relatorio.html(saidas)
    assert "10 de" not in relatorio.markdown({"alertas": _al(4)})


def test_variacao_do_alerta_e_a_observada_e_a_completada_vai_no_detalhe():
    serie = pd.DataFrame({"nivel": "cliente", "entidade_id": "c1", "periodo": [MES - pd.DateOffset(months=12), MES],
                          "y": [200.0, 160.0]})
    al = _al(1).assign(entidade_id="c1", valor_base=200.0, valor_atual=170.0, variacao_pct=0.15)
    obs = ac.alertas_observados(al, serie, CORTE)
    assert abs(obs["variacao_pct"].iat[0] - 0.2) < 1e-12         # 1 − 160/200 (observado)
    assert "série completada: 15,0%" in obs["detalhe"].iat[0]


def test_borda_20_por_cento_documentada():
    c = " ".join(como_chegamos({"alertas": 1, "alerta_mes": MES}))
    assert "20,0%" in c and "completada" in c


def test_linha_de_potencial_rotulada_no_executivo():
    from src.serving import relatorio_executivo_js as js
    with open(js.__file__, encoding="utf-8") as fh:
        src = fh.read()
    assert "potencial por segmento" in src and "só a partir do primeiro mês de cada cliente" in src
