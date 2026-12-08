"""T135: segmentos unificados no backtest e explicação da régua por nível no relatório técnico.

Escrito antes da implementação (testes primeiro): ainda falham até existirem
`backtest_fabric.unificar_segmentos` e `relatorio_backtest.explicacao_niveis`.
"""
import pandas as pd

from src.backtest.comparacao import TODOS
from src.pipeline import backtest_fabric as bf
from src.serving import relatorio_backtest as rb


def _serie():
    per = pd.date_range("2025-01-01", periods=3, freq="MS")
    linhas = []
    for seg, y in (("Mid Stream", 10.0), ("Mid-stream", 5.0), ("Extraction (Up-stream)", 1.0), ("Extraction Up Stream", 2.0)):
        for p in per:
            linhas.append(("segmento", seg, seg, p, y))
            linhas.append(("cliente", f"c_{seg}", seg, p, y))
    return pd.DataFrame(linhas, columns=["nivel", "entidade_id", "segmento", "periodo", "y"])


def test_series_por_nivel_unifica_rotulos_e_soma_o_segmento():
    s = bf.series_por_nivel(_serie(), niveis=("segmento", "cliente"))
    seg = s["segmento"]
    assert set(seg["id"]) == {"Mid-stream", "Extraction (Up-stream)"}
    assert seg.groupby("id").size().eq(3).all()
    assert seg.loc[seg["id"] == "Mid-stream", "y"].tolist() == [15.0] * 3
    assert seg.loc[seg["id"] == "Extraction (Up-stream)", "y"].tolist() == [3.0] * 3
    assert set(s["cliente"]["segmento"]) == {"Mid-stream", "Extraction (Up-stream)"}


def test_rodar_entrega_previsoes_com_rotulo_unico():
    per = pd.date_range("2023-01-01", periods=30, freq="MS")
    cru = pd.DataFrame({"id": "Mid Stream", "periodo": per, "y": 5.0, "segmento": "Mid Stream"})
    prev = bf.rodar({"segmento": cru}, [pd.Timestamp("2025-03-01")], h=2,
                    modelos_por_nivel={"segmento": ("ingenuo_sazonal",)}, log=lambda *_: None)
    assert set(prev["segmento"]) == {"Mid-stream"} and set(prev["id"]) == {"Mid-stream"}


def _res(vies_lgbm=0.12, vies_mm12=0.02):
    linhas = []
    for h, (w_l, w_m, w_i) in enumerate([(0.17, 0.20, 0.25), (0.20, 0.22, 0.25), (0.22, 0.24, 0.26)], start=1):
        linhas += [("segmento", "lgbm", h, w_l, vies_lgbm), ("segmento", "media_movel_12", h, w_m, vies_mm12),
                   ("segmento", "ingenuo_sazonal", h, w_i, 0.05),
                   ("cliente", "media_movel_3", h, 0.50, 0.03), ("cliente", "ingenuo_sazonal", h, 0.58, 0.04),
                   ("cliente", "lgbm", h, 0.40, 0.02)]
    t = pd.DataFrame(linhas, columns=["nivel", "modelo", "horizonte", "wape", "bias_pct"]).assign(segmento=TODOS, n=10)
    v = pd.DataFrame([
        {"nivel": "segmento", "modelo": "media_movel_12", "baseline": "media_movel_12",
         "motivo": "nenhum candidato passou o G3 + viés", "wape_medio": 0.22, "vies_medio": vies_mm12,
         "wape_baseline": 0.22},
        {"nivel": "cliente", "modelo": "lgbm", "baseline": "media_movel_3", "motivo": "passa G3",
         "wape_medio": 0.40, "vies_medio": 0.02, "wape_baseline": 0.50}])
    return {"tabela": t, "vencedores": v}


def test_tecnico_explica_rejeicao_do_lgbm_no_segmento_com_vies_de_cada_um():
    txt = " ".join(rb.explicacao_niveis(_res()))
    assert "modelo de aprendizado de máquina com faixa" in txt and "viés" in txt
    assert "17" in txt and "22" in txt
    assert "+12,0%" in txt and "+2,0%" in txt and "na régua" in txt
    assert "média dos últimos 12 meses" in txt and "média dos últimos 3 meses" in txt


def test_explicacao_aparece_no_relatorio_e_some_sem_o_caso():
    assert any("modelo de aprendizado de máquina com faixa" in f for f in rb.frases(_res()))
    res = _res()
    res["tabela"] = res["tabela"][res["tabela"]["modelo"] != "lgbm"]
    assert not any("modelo de aprendizado de máquina com faixa" in f for f in rb.explicacao_niveis(res))


def test_ingenuo_sazonal_puro_e_o_pior_registrado_na_explicacao():
    txt = " ".join(rb.explicacao_niveis(_res()))
    assert "ingênuo sazonal" in txt and "índice" in txt


def test_rotulos_unificados_trata_nulo_traco_e_ponto_final():
    s = pd.Series(["Mid Stream", None, "-", "Extraction Up Stream.", "Road", "Mid-stream"])
    assert bf.rotulos_unificados(s).tolist() == [
        "Mid-stream", "sem_segmento", "sem_segmento", "Extraction (Up-stream)", "Road", "Mid-stream"]


def test_unificar_segmentos_e_idempotente():
    s = bf.series_por_nivel(_serie(), niveis=("segmento",))["segmento"]
    pd.testing.assert_frame_equal(bf.unificar_segmentos(s, "segmento"), s)


def _res_perde_h3():
    """LightGBM erra menos na média, mas perde para a régua no h3 e tem viés menor: o motivo é o G3, não o viés."""
    r = _res(vies_lgbm=0.01, vies_mm12=0.05)
    t = r["tabela"]
    t.loc[(t["nivel"] == "segmento") & (t["modelo"] == "lgbm") & (t["horizonte"] == 3), "wape"] = 0.25
    return r


def test_explicacao_diz_o_horizonte_perdido_quando_o_motivo_e_o_g3():
    txt = " ".join(rb.explicacao_niveis(_res_perde_h3()))
    assert "modelo de aprendizado de máquina com faixa" in txt and "h3" in txt and "25,0%" in txt and "24,0%" in txt
    assert "+1,0%" in txt and "+5,0%" in txt
    assert "viés maior" not in txt


def test_explicacao_aceita_backtest_metricas_do_contrato():
    """No relatório técnico do consumo a tabela vem do contrato `backtest_metricas` (segmento 'todos')."""
    r = _res()
    bm = r["tabela"].assign(segmento="todos")
    txt = " ".join(rb.explicacao_niveis({"tabela": bm, "vencedores": r["vencedores"]}))
    assert "modelo de aprendizado de máquina com faixa" in txt and "+12,0%" in txt


def test_relatorio_tecnico_do_consumo_traz_a_explicacao():
    from src.serving import relatorio_texto as rt

    f = {"venc": _res()["vencedores"].to_dict("records"),
         "explica_niveis": rb.explicacao_niveis(_res())}
    txt = " ".join(rt.confiabilidade(f))
    assert "modelo de aprendizado de máquina com faixa" in txt and "média dos últimos 3 meses" in txt


def test_fatos_do_relatorio_montam_a_explicacao_com_backtest_metricas():
    from src.serving import relatorio

    r = _res()
    bm = r["tabela"].assign(segmento="todos", kpi="consumo_real", data_corte=pd.Timestamp("2026-12-01"))
    f = {}
    relatorio._extras(f, {"vencedores": r["vencedores"], "backtest_metricas": bm})
    assert any("modelo de aprendizado de máquina com faixa" in x for x in f["explica_niveis"])


def test_vies_comparado_em_modulo_por_horizonte_como_na_regra():
    """Viés da régua troca de sinal entre horizontes: a média dá +1%, mas a regra compara a média do módulo (5%)."""
    r = _res(vies_lgbm=0.04)
    t = r["tabela"]
    m = (t["nivel"] == "segmento") & (t["modelo"] == "media_movel_12")
    t.loc[m, "bias_pct"] = [0.08, -0.02, -0.03]   # média +1,0%; módulo 4,33%
    txt = " ".join(rb.explicacao_niveis(r))
    assert "o viés não foi o problema" in txt and "em módulo" in txt and "4,3%" in txt


def test_empate_no_arredondamento_mostra_duas_casas():
    r = _res()
    t = r["tabela"]
    t.loc[(t["nivel"] == "segmento") & (t["modelo"] == "lgbm") & (t["horizonte"] == 2), "wape"] = 0.22003
    txt = " ".join(rb.explicacao_niveis(r))
    assert "h2 (22,00% contra 22,00%)" in txt
