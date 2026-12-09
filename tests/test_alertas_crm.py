"""T144 (37 R5/R6): alertas por exceção. Dados sintéticos."""
import pandas as pd

from src.features import alertas_crm as al

CORTE = pd.Timestamp("2026-10-01")


def mensal(serie: dict):
    linhas = []
    for ent, f in serie.items():
        for m in pd.date_range("2025-01-01", "2026-09-01", freq="MS"):
            linhas.append({"entidade": ent, "mes": m, "amostras": f(m)})
    return pd.DataFrame(linhas)


def base():
    return mensal({"cai": lambda m: 10 if m < pd.Timestamp("2026-07-01") else 2,
                   "estavel": lambda m: 10,
                   "pequeno": lambda m: 1 if m < pd.Timestamp("2026-07-01") else 0,
                   "nova": lambda m: 0 if m < pd.Timestamp("2026-01-01") else 10})


def test_queda_so_entra_cliente_que_cai_com_volume():
    q = al.alertas_queda(base(), CORTE)
    assert list(q["entidade"]) == ["cai"]            # estável, pequeno (volume) e nova (sem ano anterior) ficam de fora
    assert q.iloc[0]["valor"] == 0.8 and "80%" in q.iloc[0]["mensagem"]


def test_pausa_sazonal_suprime_queda():
    assert al.alertas_queda(base(), CORTE, pausa=pd.Series({"cai": True})).empty


def test_compartimento_so_corte_parcial_acima_do_minimo():
    eq = pd.DataFrame({"equipamento_id": range(1, 9), "entidade": ["A"] * 4 + ["B"] * 2 + ["C"] * 2, "familia": "x",
                       "cadastrados": [6, 6, 6, 6, 6, 6, 3, 3], "coletados": [1, 2, 3, 6, 1, 1, 0, 3]})
    c = al.alertas_compartimento(eq)
    assert list(c["entidade"]) == ["A"]               # A: 3 parciais; B: 2 (< mínimo); parado e pleno não contam
    assert c.iloc[0]["valor"] == 5 + 4 + 3


def test_recuperacao_depois_de_queda():
    f = lambda m: 10 if m < pd.Timestamp("2026-04-01") else (2 if m < pd.Timestamp("2026-07-01") else 10)
    m = mensal({"x": f})
    assert list(al.alertas_queda(m, pd.Timestamp("2026-07-01"))["entidade"]) == ["x"]
    r = al.alertas_recuperacao(m, CORTE, pd.Timestamp("2026-07-01"))
    assert list(r["entidade"]) == ["x"] and r.iloc[0]["valor"] >= 0.9


def test_gerar_respeita_teto_e_colunas():
    m = mensal({f"e{i}": (lambda m, i=i: 10 + i if m < pd.Timestamp("2026-07-01") else 1) for i in range(10)})
    out = al.gerar(m, None, CORTE, p=al.ParametrosAlerta(teto=4))
    assert len(out) == 4 and list(out.columns) == al.COLUNAS
    assert out.iloc[0]["entidade"] == "e9"            # maior desvio × volume primeiro


def test_roi_rotulado_como_estimativa():
    r = al.roi_estimado(100)
    assert "ESTIMATIVA" in r["rotulo"] and r["custo"] == 5000 and r["ganho_estimado"] == 100 * 0.02 * 30000
    assert al.roi_estimado(0)["roi"] != al.roi_estimado(0)["roi"]   # NaN sem alertas
