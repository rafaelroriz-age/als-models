import numpy as np
import pandas as pd

from src.serving import diagnostico_erro as de


def _serie():
    idx = pd.date_range("2023-12-01", "2026-11-01", freq="MS")
    saz = 100 * (1 + 0.6 * np.sin((idx.month - 3) / 12 * 2 * np.pi))   # forte sazonalidade
    plano = np.full(len(idx), 100.0)
    return pd.DataFrame({"Cana": saz, "Plano": plano}, index=idx)


def test_indice_sazonal_ganha_so_no_segmento_sazonal():
    e = de.erro_sazonal(_serie(), "2025-12-01", "2026-11-01").set_index("segmento")
    assert e.loc["Cana", "ganho_sazonal"] > 0.2
    assert abs(e.loc["Plano", "ganho_sazonal"]) < 1e-9
    assert de.amplitude(_serie())["Cana"] > 3


def test_causas_separa_potencial_sazonalidade_e_dado():
    e = de.erro_sazonal(_serie(), "2025-12-01", "2026-11-01")
    p = pd.DataFrame({"entidade_id": ["Cana", "Plano", "Lubricants"], "realizado_12m": [1200, 1200, 500],
                      "potencial_12m": [2000, 500, 250], "pct_achieved": [0.6, 2.4, 2.0]})
    c = de.causas(p, e).set_index("segmento")
    assert "sazonal" in c.loc["Cana", "causa"] and "superestimado" in c.loc["Cana", "causa"]
    assert "subestimado" in c.loc["Plano", "causa"]
    assert "misto" in c.loc["Lubricants", "causa"]
