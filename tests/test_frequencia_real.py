"""T153: frequência real de coleta (horas entre coletas, horas por ano, ativos, modelos). Só dados sintéticos."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from src.pipeline import frequencia_real as fr

RAIZ = Path(__file__).resolve().parents[1]
NB = RAIZ / "notebooks/50_dev/als_60_frequencia_real.py"
CORTE = pd.Timestamp("2026-10-01")


def amostras(linhas):
    """linhas: (compartimento, equipamento, familia, tipo, data, horas_oleo, horimetro, modelo, fabricante)."""
    df = pd.DataFrame(linhas, columns=["compartimento_id", "equipamento_id", "familia", "tipo_compartimento", "data",
                                       "horas_oleo", "horimetro", "modelo", "fabricante"])
    df.insert(0, "amostra_id", range(1, len(df) + 1))
    return df


def serie(comp, eq, fam, tipo, inicio, passo_dias, n, h0, salto, oleo, modelo="M1", fab=1):
    return [(comp, eq, fam, tipo, pd.Timestamp(inicio) + pd.Timedelta(days=passo_dias * i), oleo, h0 + salto * i,
             modelo, fab) for i in range(n)]


def test_preparar_periodos_dedup_e_chaves():
    df = amostras(serie(1, 1, 7, "motor", "2026-08-01", 10, 2, 100, 50, 250)
                  + [(1, 1, 7, "motor", "2024-01-15", 250, 10, "M1", 1),      # 36m anteriores
                     (1, 1, 7, "motor", "2019-01-15", 250, 10, "M1", 1),      # fora da janela
                     (1, 1, np.nan, " ", "2026-10-02", 250, 10, "M1", 1)])    # depois do corte
    df = pd.concat([df, df.iloc[[0]]])                                          # id duplicado
    p = fr.preparar(df, CORTE)
    assert len(p) == 3 and sorted(p["periodo"]) == [fr.RECENTE, fr.RECENTE, fr.ANTERIOR]
    assert set(p["familia"]) == {"7"} and set(p["tipo_compartimento"]) == {"MOTOR"}


def test_limpar_descarta_negativo_e_acima_do_p99():
    h = list(range(100, 200)) + [-5, 10_000_000]
    df = amostras([(1, 1, 7, "motor", "2026-05-01", 250, v, "M", 1) for v in h])
    limpo, rel = fr.limpar(fr.preparar(df, CORTE))
    assert rel["horimetro"]["negativos"] == 1 and rel["horimetro"]["acima_p99"] >= 1
    assert limpo["horimetro"].notna().sum() < len(df) - 1
    assert limpo["horimetro"].max() < 10_000


def test_saltos_ignora_regressao_repetida_e_leitura_trocada():
    linhas = serie(1, 1, 7, "motor", "2026-01-01", 30, 4, 1000, 250, 250)         # saltos 250 ×3
    linhas += [(1, 1, 7, "motor", pd.Timestamp("2026-05-10"), 250, 900, "M", 1)]   # regressão (−)
    linhas += [(1, 1, 7, "motor", pd.Timestamp("2026-05-10"), 250, 900, "M", 1)]   # repetida (0 dias)
    linhas += serie(2, 2, 7, "motor", "2026-01-01", 8, 30, 0, 480, 500)            # 29 saltos de 480 h
    d = fr.preparar(amostras(linhas), CORTE)
    s = fr.saltos(d)
    assert (s["salto"] > 0).all()
    assert (s["salto"] == 250).sum() == 3 and (s["salto"] == 480).sum() == 29
    assert len(s) == 32                                                            # sem regressão nem repetida


def test_saltos_nao_misturam_compartimentos():
    linhas = serie(1, 1, 7, "motor", "2026-01-01", 30, 2, 100, 100, 100)
    linhas += serie(2, 1, 7, "hidraulico", "2026-01-05", 30, 2, 50000, 100, 100)
    s = fr.saltos(fr.preparar(amostras(linhas), CORTE))
    assert sorted(s["salto"]) == [100, 100] and set(s["tipo_compartimento"]) == {"MOTOR", "HIDRAULICO"}


def test_distribuicao_perto_de_250_e_500_e_horas_oleo_zero_ignorado():
    oleo = [250] * 6 + [500] * 3 + [1000] + [0] * 5                              # zero não conta
    linhas = [(i, i, 7, "motor", "2026-06-01", v, np.nan, "M", 1) for i, v in enumerate(oleo)]
    d = fr.distribuicao(fr.preparar(amostras(linhas), CORTE), "horas_oleo", ["tipo_compartimento"])
    r = d.iloc[0]
    assert r["n"] == 10 and r["mediana"] == 250 and r["p90"] == pytest.approx(550)   # interpolação linear entre 500 e 1000
    assert r["perto_250h"] == pytest.approx(0.6) and r["perto_500h"] == pytest.approx(0.3)
    # tolerância: 270 h está perto de 250 h; 300 h não
    linhas = [(i, i, 7, "motor", "2026-06-01", v, np.nan, "M", 1) for i, v in enumerate([270, 300])]
    r = fr.distribuicao(fr.preparar(amostras(linhas), CORTE), "horas_oleo", []).iloc[0]
    assert r["perto_250h"] == pytest.approx(0.5)


def test_horas_por_ano_e_regras_minimas():
    linhas = []
    linhas += serie(1, 10, 7, "motor", "2025-11-01", 60, 6, 0, 250, 250)           # 250 h/60 d ≈ 1.521 h/ano
    linhas += serie(2, 11, 7, "motor", "2026-03-01", 10, 3, 0, 100, 100)           # só 20 dias: fora
    linhas += serie(3, 12, 7, "motor", "2026-03-01", 100, 1, 500, 0, 100)          # 1 leitura: fora
    linhas += serie(4, 13, 7, "motor", "2025-11-01", 60, 4, 900, -10, 100)         # horímetro cai: fora
    d, _ = fr.limpar(fr.preparar(amostras(linhas), CORTE))
    h = fr.horas_por_ano_equipamento(d)
    assert list(h["equipamento_id"]) == [10]
    assert h["horas_ano"].iloc[0] == pytest.approx(1250 / 300 * 365)
    f = fr.horas_ano_familia(h)
    assert f.iloc[0]["familia"] == "7" and f.iloc[0]["equipamentos"] == 1


def test_ativos_modelos_e_cobertura():
    linhas = []
    for eq in range(1, 6):                                                            # 5 equipamentos da família 7
        linhas += serie(eq, eq, 7, "motor", "2026-02-01", 30, 2, 0, 250, 250, modelo="320D" if eq <= 3 else "336", fab=9)
    linhas += serie(9, 9, 8, "motor", "2024-02-01", 30, 2, 0, 250, 250)               # só no passado
    linhas += [(99, 20, 8, "motor", pd.Timestamp("2026-03-01"), np.nan, np.nan, None, np.nan)]   # sem medidas
    d = fr.preparar(amostras(linhas), CORTE)
    a = fr.equipamentos_ativos(d).set_index(["familia", "periodo"])
    assert a.loc[("7", fr.RECENTE), "equipamentos"] == 5 and a.loc[("8", fr.ANTERIOR), "equipamentos"] == 1
    assert a.loc[("7", fr.RECENTE), "amostras_por_equipamento"] == 2
    m = fr.modelos_frequentes(d)
    m7 = m[m["familia"] == "7"]
    assert list(m7["modelo"]) == ["320D", "336"] and list(m7["equipamentos"]) == [3, 2]
    assert m7["parcela_da_familia"].iloc[0] == pytest.approx(0.6)
    assert "(vazio)" in set(m[m["familia"] == "8"]["modelo"])
    c = fr.cobertura(d).set_index(["familia", "periodo"])
    assert c.loc[("8", fr.RECENTE), "com_horimetro"] == 0 and c.loc[("7", fr.RECENTE), "com_horas_oleo"] == 1


def test_teto_de_horas_por_ano_e_tipo_especial():
    linhas = []
    linhas += serie(1, 10, 7, "motor", "2025-11-01", 60, 6, 0, 250, 250)            # ≈ 1.521 h/ano: fica
    linhas += serie(2, 11, 7, "motor", "2025-11-01", 60, 6, 0, 5000, 250)           # ≈ 30 mil h/ano: acima de 8.760
    linhas += serie(3, 12, 7, "especial", "2025-11-01", 60, 4, 0, 250, 148000)      # horas_oleo que não são horas
    tab, res = fr.calcular(amostras(linhas), CORTE)
    assert list(tab["horas_ano_familia"]["equipamentos"]) == [2]                      # equipamentos 10 e 12; o 11 sai
    assert res["equipamentos_horas_ano_acima_teto"] == 1 and res["teto_horas_ano"] == 8760.0
    assert res["qualidade"]["horas_oleo"]["descartadas_por_tipo"] == 4
    h = tab["horas_oleo_tipo"]
    assert h[h["tipo_compartimento"] == "ESPECIAL"]["n"].fillna(0).sum() == 0
    assert tab["horas_ano_familia"]["q3"].max() <= 8760


def test_calcular_devolve_tabelas_e_sem_identificador():
    linhas = []
    for eq in range(1, 4):
        linhas += serie(eq, eq, 7, "motor", "2025-11-01", 45, 8, 1000 * eq, 250, 250)
    tab, res = fr.calcular(amostras(linhas), CORTE)
    esperado = {f"{m}_{n}" for m in ("horas_oleo", "salto_horimetro") for n in ("tipo", "familia", "tipo_familia")}
    esperado |= {"horas_ano_familia", "equipamentos_ativos_familia", "modelos_familia", "cobertura_familia"}
    assert set(tab) == esperado
    assert res["saltos_validos"] == 20 and res["equipamentos_com_horas_ano"] == 3
    for nome, d in tab.items():
        assert not {"equipamento_id", "cliente_id", "compartimento_id", "amostra_id"} & set(d.columns), nome
    r = tab["salto_horimetro_tipo"].iloc[0]
    assert r["perto_250h"] == 1.0 and r["mediana"] == 250


def test_calcular_sem_dados_nao_quebra():
    tab, res = fr.calcular(amostras([]), CORTE)
    assert res["amostras_na_janela"] == 0 and tab["horas_ano_familia"].empty


def test_sql_somente_select_e_parametros():
    sql = fr.sql_amostras("LakehouseOel", CORTE)
    assert "2022-10-01" in sql and "2026-10-01" in sql and "tipo_compartimento_traducao" in sql
    assert sql.strip().upper().startswith("SELECT")
    with pytest.raises(ValueError):
        fr.sql_amostras("lake; DROP", CORTE)


def test_notebook_somente_leitura_e_registrado(monkeypatch):
    monkeypatch.delenv("ALS_FABRIC_ESCRITA", raising=False)
    sys.path.insert(0, str(RAIZ / "scripts"))
    import fabric_bundle
    from fabric_guard import violacoes
    texto = NB.read_text(encoding="utf-8")
    assert violacoes(texto) == []
    assert "# %% [parameters]" in texto and "saveAsTable" not in texto and "saida\" / \"frequencia_real" in texto
    nb = fabric_bundle.construir_frequencia_real()
    fontes = "".join("".join(c["source"]) for c in nb["cells"])
    assert "src/pipeline/frequencia_real.py" in fontes and "src/pipeline/dev.py" in fontes
