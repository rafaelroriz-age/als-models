import json

import numpy as np
import pandas as pd
import pytest

from scripts.fabric_guard import violacoes
from src.pipeline import acompanhamento, dev
from src.serving.contrato import aprovado, validar

CORTE = pd.Timestamp("2026-10-01")
DESDE = CORTE - pd.DateOffset(months=36)


def entradas(seed=3):
    """3 clientes S360 (dois com a mesma raiz de CNPJ → mesma entidade), 4 equipamentos, 36 meses."""
    rng = np.random.default_rng(seed)
    meses = pd.date_range(DESDE, CORTE - pd.DateOffset(months=1), freq="MS")
    linhas = []
    for cli, eqs, nivel in ((1, (10, 11), 20), (2, (20,), 8), (3, (30,), 5)):
        for eq in eqs:
            for i, m in enumerate(meses):
                if cli == 3 and i < 30:      # cliente novo: só 6 meses de histórico
                    continue
                n = max(0, int(nivel + 4 * np.sin(2 * np.pi * m.month / 12) + rng.normal(0, 2)))
                if cli == 1 and m == meses[-1]:
                    n = 1                     # queda forte no último mês fechado
                if n:
                    linhas.append((cli, eq, m.year, m.month, n))
    amostras = pd.DataFrame(linhas, columns=["cliente_id", "equipamento_id", "ano", "mes", "amostras"])
    clientes = pd.DataFrame({"cliente_id": [1, 2, 3], "id_cigam": ["A1", "B2", None],
                             "codigo_legado": [None, None, None], "ativo": [1, 1, 1]})
    accounts = pd.DataFrame({"zoho_id": ["z1", "z2"], "cnpj": ["11.111.111/0001-11", "22.222.222/0001-22"],
                             "erp_id": ["A1", "B2"], "conta": [None, None],
                             "razao_social": ["Mineradora Alfa Ltda", "Transportes Beta SA"],
                             "segmento": ["Mineração", "Transporte"]})
    return amostras, clientes, accounts


@pytest.fixture(scope="module")
def serie():
    return dev.series_mensais(*entradas(), DESDE, CORTE)


def test_lakehouse_parametro_env_e_padrao(monkeypatch):
    monkeypatch.delenv("ALS_LAKEHOUSE", raising=False)
    assert dev.resolver_lakehouse() == "LakehouseOel"
    monkeypatch.setenv("ALS_LAKEHOUSE", "OutroLH")
    assert dev.resolver_lakehouse() == "OutroLH"
    assert dev.resolver_lakehouse("Lh_Param") == "Lh_Param"
    for ruim in ("x; DROP", "a.b", "`x`"):
        with pytest.raises(ValueError):
            dev.resolver_lakehouse(ruim)


def test_sql_fontes_qualifica_lakehouse_e_so_le():
    sql = dev.sql_fontes("LakehouseX")
    assert set(sql) == set(dev.FONTES) and all(k.startswith("v_als_src_") for k in sql)
    assert "FROM `LakehouseX`.bronze_s360.amostra" in sql["v_als_src_amostra"]
    assert "FROM `LakehouseX`.silver_zoho.accounts" in sql["v_als_src_zoho_accounts"]
    assert dev.sql_fontes("L", {"zoho": "outro_zoho"})["v_als_src_zoho_accounts"].endswith("`L`.outro_zoho.accounts")
    texto = "\n".join([*sql.values(), dev.sql_amostras_mes(DESDE, CORTE)])
    assert all(t.lstrip().upper().startswith("SELECT") for t in [*sql.values(), dev.sql_amostras_mes(DESDE, CORTE)])
    assert violacoes(texto) == []


def test_janela_corta_no_mes():
    assert dev.janela("2026-10-28", 12) == (pd.Timestamp("2025-10-01"), CORTE)


def test_series_niveis_ponte_e_grade(serie):
    assert set(serie["nivel"]) == {"segmento", "cliente", "equipamento"}
    cli = serie[serie["nivel"] == "cliente"]
    assert cli["entidade_id"].nunique() == 3 and "11111111" in set(cli["entidade_id"])
    assert serie["periodo"].max() == CORTE - pd.DateOffset(months=1)
    novo = cli[cli["entidade_id"] == "s360:3"]
    assert len(novo) == 6 and (novo["segmento"] == "sem_segmento").all()
    eq = serie[serie["nivel"] == "equipamento"]
    assert eq.groupby("periodo")["y"].sum().equals(cli.groupby("periodo")["y"].sum())
    seg = serie[serie["nivel"] == "segmento"].groupby("periodo")["y"].sum()
    assert seg.equals(cli.groupby("periodo")["y"].sum())


def test_saidas_passam_no_contrato(serie):
    saidas = dev.gerar(serie, CORTE, h=6, base_min_alerta=0, confirmar_alerta=1)
    for nome, df in saidas.items():
        res = validar(nome, df)
        assert aprovado(res), [r for r in res if not r["ok"]]
    fc = saidas["forecast_consumo"]
    fut = fc[fc["periodo"] >= CORTE]
    assert fut["periodo"].nunique() == 6 and fut["realizado"].isna().all()
    assert (fc.loc[fc["periodo"] < CORTE, "prev_p50"].isna()).all()
    assert fc["versao_modelo"].nunique() == 1 and fc["versao_modelo"].iat[0].startswith(dev.MODELO + "+")


def test_forecast_ingenuo_sazonal_e_fallback(serie):
    fc = dev.forecast_consumo(serie, CORTE, h=3)
    alvo = fc[(fc["entidade_id"] == "22222222") & (fc["periodo"] == CORTE)]["prev_p50"].iat[0]
    base = serie[(serie["entidade_id"] == "22222222") & (serie["periodo"] == CORTE - pd.DateOffset(months=12))]
    assert alvo == base["y"].iat[0]
    novo = fc[(fc["entidade_id"] == "s360:3") & fc["prev_p50"].notna()]
    ultimo = serie[serie["entidade_id"] == "s360:3"].sort_values("periodo")["y"].iat[-1]
    assert (novo["prev_p50"] == ultimo).all() and (novo["prev_p10"] == novo["prev_p90"]).all()
    with pytest.raises(ValueError):
        dev.forecast_consumo(serie, CORTE, h=13)


def test_pct_achieved_sem_e_com_potencial(serie):
    sem = dev.pct_achieved(serie, CORTE)
    assert sem["pct_achieved"].isna().all() and (sem["realizado_12m"] > 0).all()
    assert sem.loc[sem["entidade_id"] == "11111111", "n_equip"].iat[0] == 2
    pot = sem[["nivel", "entidade_id"]].assign(potencial_12m=1000.0)
    com = dev.pct_achieved(serie, CORTE, pot)
    assert np.allclose(com["pct_achieved"], com["realizado_12m"] / 1000)
    assert aprovado(validar("pct_achieved", com))


def test_potencial_por_nivel_soma_e_vai_para_as_saidas(serie):
    """T16 na versão dev: cliente = Σ equipamentos, segmento = Σ clientes; forecast leva potencial anual ÷ 12."""
    pot = dev.potencial(serie, CORTE, n_boot=20)
    assert set(pot["nivel"]) == {"segmento", "cliente", "equipamento"}
    assert (pot["potencial_p10"] <= pot["potencial_12m"] + 1e-9).all()
    assert (pot["potencial_12m"] <= pot["potencial_p90"] + 1e-9).all()
    por = pot.groupby("nivel")["potencial_12m"].sum()
    assert np.isclose(por["cliente"], por["equipamento"]) and np.isclose(por["cliente"], por["segmento"])
    assert pot.loc[pot["nivel"] == "cliente", "porte"].notna().all()
    saidas = dev.gerar(serie, CORTE, h=3, n_boot=20, base_min_alerta=0, confirmar_alerta=1)
    pa = saidas["pct_achieved"]
    assert pa.loc[pa["nivel"] == "cliente", "pct_achieved"].notna().all()
    fc = saidas["forecast_consumo"]
    c = pot[pot["nivel"] == "cliente"].iloc[0]
    linhas = fc[(fc["nivel"] == "cliente") & (fc["entidade_id"] == c["entidade_id"])]
    assert np.allclose(linhas["potencial"], c["potencial_12m"] / 12)
    for nome, df in saidas.items():
        assert aprovado(validar(nome, df)), nome


def test_alerta_sem_envio_e_base_minima(serie):
    """Cliente com 0–1 amostra no último mês é `sem_envio` (não `queda`); base pequena some com base_min."""
    s = serie.copy()
    s.loc[(s["entidade_id"] == "11111111") & (s["periodo"] == CORTE - pd.DateOffset(months=1)), "y"] = 1
    al = dev.alertas(s, CORTE, base_min=0)
    assert list(al["entidade_id"]) == ["11111111"] and al["tipo"].iat[0] == "sem_envio"
    assert al["variacao_pct"].iat[0] > 0.2 and al["periodo"].iat[0] == CORTE - pd.DateOffset(months=1)
    assert dev.alertas(s, CORTE, base_min=1e6).empty


def test_alerta_de_queda_com_coleta(serie):
    s = serie.copy()
    ult = (s["entidade_id"] == "11111111") & (s["periodo"] == CORTE - pd.DateOffset(months=1))
    base = s.loc[(s["entidade_id"] == "11111111") & (s["periodo"] == CORTE - pd.DateOffset(months=13)), "y"].iat[0]
    s.loc[ult, "y"] = round(base * 0.5)                          # metade do mesmo mês do ano anterior, com coleta
    al = dev.alertas(s, CORTE, base_min=0)
    assert list(al["tipo"]) == ["queda"] and abs(al["variacao_pct"].iat[0] - 0.5) < 0.05


def test_alerta_de_queda_confirmado_em_2_meses(serie):
    """T67: com confirmar=2, a queda só alerta se o mês anterior também caiu mais de 20% contra a própria base."""
    s = serie.copy()
    cli = (s["nivel"] == "cliente") & (s["entidade_id"] == "11111111")
    ult, pen = CORTE - pd.DateOffset(months=1), CORTE - pd.DateOffset(months=2)
    for m in (ult, pen):
        base = s.loc[cli & (s["periodo"] == m - pd.DateOffset(months=12)), "y"].iat[0]
        s.loc[cli & (s["periodo"] == m), "y"] = round(base * (0.5 if m == ult else 1.0))
    assert list(dev.alertas(s, CORTE, base_min=0)["tipo"]) == ["queda"]
    assert dev.alertas(s, CORTE, base_min=0, confirmar=2).empty            # queda isolada: espera o 2º mês
    base = s.loc[cli & (s["periodo"] == pen - pd.DateOffset(months=12)), "y"].iat[0]
    s.loc[cli & (s["periodo"] == pen), "y"] = round(base * 0.6)
    al = dev.alertas(s, CORTE, base_min=0, confirmar=2)
    assert list(al["tipo"]) == ["queda"] and "confirmada em 2 meses" in al["detalhe"].iat[0]
    assert aprovado(validar("alertas", al))


def test_sem_envio_nao_depende_da_confirmacao(serie):
    s = serie.copy()
    s.loc[(s["entidade_id"] == "11111111") & (s["periodo"] == CORTE - pd.DateOffset(months=1)), "y"] = 1
    assert list(dev.alertas(s, CORTE, base_min=0, confirmar=2)["tipo"]) == ["sem_envio"]


def test_equipamento_ativo_historico_curto_e_modelo_escolhido(serie):
    """T43: equipamento parado sai, histórico do equipamento fica em 13 meses e o nível listado usa o modelo dado."""
    s = serie.copy()
    parado = (s["nivel"] == "equipamento") & (s["entidade_id"] == "20") & (s["periodo"] >= CORTE - pd.DateOffset(months=12))
    s.loc[parado, "y"] = 0
    out = dev.gerar(s, CORTE, h=3, n_boot=10, base_min_alerta=0, confirmar_alerta=1, modelos={"cliente": "media_movel_3"})
    fc = out["forecast_consumo"]
    eq = fc[fc["nivel"] == "equipamento"]
    assert "20" not in set(eq["entidade_id"])
    assert eq.loc[eq["realizado"].notna(), "periodo"].min() >= CORTE - pd.DateOffset(months=dev.HIST_EQUIP)
    c = fc[(fc["nivel"] == "cliente") & (fc["entidade_id"] == "22222222")]
    mm3 = s[(s["nivel"] == "cliente") & (s["entidade_id"] == "22222222")].sort_values("periodo")["y"].tail(3).mean()
    assert np.allclose(c.loc[c["prev_p50"].notna(), "prev_p50"], mm3)
    assert fc["versao_modelo"].iat[0].startswith("cliente=media_movel_3+")


def test_snapshot_e_erro_do_corte_anterior(serie, tmp_path):
    antes = CORTE - pd.DateOffset(months=3)
    s_antes = serie[serie["periodo"] < antes]
    fc = dev.gerar(s_antes, antes, h=6, n_boot=10, base_min_alerta=0, confirmar_alerta=1)["forecast_consumo"]
    acompanhamento.gravar_snapshot(fc, tmp_path)
    assert (tmp_path / f"corte={antes:%Y-%m-%d}" / "snapshot.parquet").exists()
    err = acompanhamento.erro_snapshots(tmp_path, serie, CORTE)
    assert set(err["nivel"]) == {"segmento", "cliente"} and set(err["horizonte"]) == {0, 1, 2}
    assert {"mape", "wape", "mae"} <= set(err.columns)
    assert acompanhamento.erro_snapshots(tmp_path, serie, antes).empty


def test_familia_e_completude():
    a, c, z = entradas()
    a = a.assign(familia=np.where(a["equipamento_id"] == 10, 7, 9))
    s = dev.series_mensais(a, c, z, DESDE, CORTE)
    eq = s[s["nivel"] == "equipamento"]
    assert eq.drop_duplicates("entidade_id").set_index("entidade_id")["familia"].to_dict()["10"] == "7"
    assert s.loc[s["nivel"] != "equipamento", "familia"].isna().all()
    pot = dev.potencial(s, CORTE, n_boot=5)
    assert pot.loc[pot["nivel"] == "cliente", "potencial_12m"].notna().all()
    d = pd.DataFrame({"ano": 2026, "mes": [1, 2, 9], "amostras": 100, "ate_0d": [50, 60, 10], "ate_7d": [70, 80, 20],
                      "ate_15d": 85, "ate_30d": 95, "ate_45d": 98, "ate_60d": 99, "ate_90d": 100})
    curva = acompanhamento.completude(d, CORTE)
    assert list(curva["dias"]) == list(acompanhamento.DIAS_COMPLETUDE) and curva["fracao"].iat[0] == 0.55
    assert abs(acompanhamento.fracao_chegada(curva, 11) - 0.8) < 0.01
    assert "DATEDIFF" in acompanhamento.sql_defasagem(DESDE, CORTE) and "familia_equipamento_id" in dev.sql_amostras_mes(DESDE, CORTE)


def test_gravar_so_aprovadas(serie, tmp_path):
    saidas = dev.gerar(serie, CORTE, h=3, base_min_alerta=0, confirmar_alerta=1)
    saidas["alertas"] = saidas["alertas"].iloc[0:0]   # vazia → reprovada no G4 (nao_vazia)
    rel = dev.gravar(saidas, tmp_path)
    assert rel["reprovadas"] == ["alertas"] and not (tmp_path / "alertas.parquet").exists()
    lido = pd.read_parquet(tmp_path / "forecast_consumo.parquet")
    assert aprovado(validar("forecast_consumo", lido))
    assert json.loads((tmp_path / "relatorio_dev.json").read_text(encoding="utf-8"))["reprovadas"] == ["alertas"]


def test_gravar_timestamps_em_microssegundos(serie, tmp_path):
    """Spark não lê TIMESTAMP(NANOS) (Illegal Parquet type INT64) — as datas saem em µs."""
    import pyarrow.parquet as pq
    dev.gravar(dev.gerar(serie, CORTE, h=3, base_min_alerta=0, confirmar_alerta=1), tmp_path)
    tipos = {str(f.type) for a in tmp_path.glob("*.parquet") for f in pq.read_schema(a) if "timestamp" in str(f.type)}
    assert tipos == {"timestamp[us]"}


def test_tipos_spark_coluna_toda_nula_vira_string():
    df = pd.DataFrame({"porte": [None, None], "x": [1.0, float("nan")], "n": [1, 2],
                       "d": pd.to_datetime(["2026-01-01", "2026-02-01"]), "s": ["a", "b"]})
    assert dev.tipos_spark(df) == {"porte": "StringType", "x": "DoubleType", "n": "LongType",
                                   "d": "TimestampType", "s": "StringType"}


def _curva():
    return pd.DataFrame({"dias": list(acompanhamento.DIAS_COMPLETUDE),
                         "fracao": [0.55, 0.72, 0.85, 0.94, 0.97, 0.98, 1.0]})


def test_completar_ultimo_mes_pela_defasagem(serie):
    """T63: o mês fechado ainda chegando é dividido pela fração lançada na data da leitura; o resto não muda."""
    curva = _curva()
    ult = CORTE - pd.DateOffset(months=1)
    leitura = CORTE + pd.Timedelta(days=14)          # 15 dias após o fim do último mês → 85% lançado
    fat = acompanhamento.fatores_completude([ult, ult - pd.DateOffset(months=1), DESDE], curva, leitura)
    assert abs(fat[ult] - 1 / 0.85) < 1e-9
    assert abs(fat[ult - pd.DateOffset(months=1)] - 1 / 0.97) < 0.002   # 45 dias
    assert fat[DESDE] == 1.0                                              # mês maduro
    c = acompanhamento.completar(serie, CORTE, curva, leitura)
    m = serie["periodo"] == ult
    assert np.allclose(c.loc[m, "y"], serie.loc[m, "y"] / 0.85)
    maduro = serie["periodo"] < ult - pd.DateOffset(months=3)            # > 90 dias: curva = 100%
    assert np.allclose(c.loc[maduro, "y"], serie.loc[maduro, "y"])
    assert acompanhamento.completar(serie, CORTE, None) is serie
    # mês cru demais (leitura no dia do fechamento, 55% < fracao_min 0,6) fica como está
    assert acompanhamento.fatores_completude([ult], curva, CORTE - pd.Timedelta(days=1), fracao_min=0.6)[ult] == 1.0


def test_gerar_com_completude_muda_modelo_e_alertas_nao_o_realizado(serie):
    """T63: MM3 e alertas usam o mês completado; o realizado publicado continua o observado."""
    s = serie.copy()
    ult = CORTE - pd.DateOffset(months=1)
    cli = (s["nivel"] == "cliente") & (s["entidade_id"] == "11111111")
    base = s.loc[cli & (s["periodo"] == ult - pd.DateOffset(months=12)), "y"].iat[0]
    s.loc[cli & (s["periodo"] == ult), "y"] = round(base * 0.7)        # 30% abaixo: queda só pelo atraso
    leitura = CORTE + pd.Timedelta(days=-1)                                 # 0 dias → 55% lançado
    kw = dict(h=3, n_boot=10, base_min_alerta=0, confirmar_alerta=1, modelos={"cliente": "media_movel_3"})
    cru = dev.gerar(s, CORTE, **kw)
    comp = dev.gerar(s, CORTE, completude=_curva(), leitura=leitura, **kw)
    assert "11111111" in set(cru["alertas"]["entidade_id"])
    assert "11111111" not in set(comp["alertas"]["entidade_id"])
    fc0, fc1 = cru["forecast_consumo"], comp["forecast_consumo"]
    sel = lambda fc: fc[(fc["nivel"] == "cliente") & (fc["entidade_id"] == "11111111")]
    assert sel(fc1)["prev_p50"].dropna().iat[0] > sel(fc0)["prev_p50"].dropna().iat[0]
    pd.testing.assert_series_equal(sel(fc0)["realizado"].reset_index(drop=True), sel(fc1)["realizado"].reset_index(drop=True))
    assert aprovado(validar("forecast_consumo", fc1))
    # alerta que continua depois de completar: valor_atual é o observado e o detalhe mostra o completado.
    # T106: o mês só é avaliado com ≥ 95% lançado; aos 45 dias (97%) ainda há um fator pequeno de completude
    s.loc[cli & (s["periodo"] == ult), "y"] = round(base * 0.3)
    leitura = ult + pd.offsets.MonthEnd(0) + pd.Timedelta(days=45)
    al = dev.gerar(s, CORTE, completude=_curva(), leitura=leitura, **kw)["alertas"].set_index("entidade_id")
    assert al.loc["11111111", "valor_atual"] == round(base * 0.3)
    assert "completado" in al.loc["11111111", "detalhe"] and aprovado(validar("alertas", al.reset_index()))


def test_reconciliar_clientes_somam_o_segmento(serie):
    """T65: com modelo no segmento, Σ p50 dos clientes = p50 do segmento em cada mês; p10 ≤ p50 ≤ p90 mantidos."""
    kw = dict(h=3, n_boot=10, base_min_alerta=0, confirmar_alerta=1, modelos={"cliente": "media_movel_3", "segmento": "media_movel_12"})
    fc = dev.gerar(serie, CORTE, **kw)["forecast_consumo"]
    fut = fc[fc["prev_p50"].notna()]
    seg = fut[fut["nivel"] == "segmento"].set_index(["entidade_id", "periodo"])["prev_p50"]
    soma = fut[fut["nivel"] == "cliente"].groupby(["segmento", "periodo"])["prev_p50"].sum()
    soma.index.names = seg.index.names
    assert np.allclose(soma.sort_index(), seg.reindex(soma.index).sort_index())
    assert (fut["prev_p10"] <= fut["prev_p50"] + 1e-9).all() and (fut["prev_p50"] <= fut["prev_p90"] + 1e-9).all()
    assert aprovado(validar("forecast_consumo", fc))
    sem = dev.forecast_consumo(serie, CORTE, 3, modelos=kw["modelos"], reconciliar=False)
    c0 = sem[(sem["nivel"] == "cliente") & sem["prev_p50"].notna()]
    assert not np.allclose(c0.groupby(["segmento", "periodo"])["prev_p50"].sum().sort_index().to_numpy(),
                           seg.reindex(soma.index).sort_index().to_numpy())


def test_laboratorio_na_projecao_e_no_agrupamento():
    assert "laboratorio_id" in dev.FONTES["v_als_src_amostra"][2]
    sql = dev.sql_amostras_mes(DESDE, CORTE)
    assert "a.laboratorio_id AS laboratorio" in sql and "a.laboratorio_id, a.operacao_id, YEAR" in sql
    assert "a.operacao_id AS operacao" in sql and "operacao_id" in dev.FONTES["v_als_src_amostra"][2]
    assert "v_als_src_laboratorio" in dev.FONTES and "currency" in dev.FONTES["v_als_src_cliente"][2]


def test_laboratorio_abre_a_contagem_sem_mudar_a_serie():
    amostras, clientes, accounts = entradas()
    # cliente 2 divide as amostras entre dois laboratórios; os outros ficam num só
    lab = amostras.assign(laboratorio=np.where(amostras["cliente_id"] == 2, 7, 3))
    metade = lab[lab["cliente_id"] == 2].assign(laboratorio=9, amostras=lambda x: x["amostras"] // 2)
    lab.loc[lab["cliente_id"] == 2, "amostras"] -= metade["amostras"].to_numpy()
    lab = pd.concat([lab, metade[metade["amostras"] > 0]], ignore_index=True)
    s_lab = dev.series_mensais(lab, clientes, accounts, DESDE, CORTE)
    s_ori = dev.series_mensais(amostras, clientes, accounts, DESDE, CORTE)
    chave = ["nivel", "entidade_id", "periodo"]
    pd.testing.assert_frame_equal(s_lab.sort_values(chave).reset_index(drop=True),
                                  s_ori.sort_values(chave).reset_index(drop=True))

    mix = dev.mix_laboratorio(lab, clientes, accounts, CORTE)
    assert list(mix.columns) == ["cliente_id", "laboratorio_id", "laboratorio_nome", "pais", "grupo_lab",
                                 "lab_principal", "amostras_12m", "participacao", "principal"]
    assert np.allclose(mix.groupby("cliente_id")["participacao"].sum(), 1.0)
    assert mix.groupby("cliente_id")["principal"].sum().eq(1).all()
    c2 = mix[mix["cliente_id"] == "22222222"]
    assert set(c2["laboratorio_id"]) == {"7", "9"}
    assert set(mix.loc[mix["cliente_id"] == "11111111", "laboratorio_id"]) == {"3"}
    ini = CORTE - pd.DateOffset(months=12)
    no_ano = lab[pd.to_datetime(dict(year=lab["ano"], month=lab["mes"], day=1)) >= ini]["amostras"].sum()
    assert mix["amostras_12m"].sum() == no_ano


def test_mix_laboratorio_sem_coluna_e_sem_laboratorio():
    amostras, clientes, accounts = entradas()
    assert dev.mix_laboratorio(amostras, clientes, accounts, CORTE).empty
    nulo = amostras.assign(laboratorio=np.nan)
    mix = dev.mix_laboratorio(nulo, clientes, accounts, CORTE)
    assert set(mix["laboratorio_id"]) == {"sem_laboratorio"} and mix["principal"].all()


def test_tabela_laboratorios_usa_o_rotulo_unico_de_sem_laboratorio():
    """T119: um só rótulo ("sem laboratório") no pipeline e nos relatórios; variantes de caixa se juntam."""
    from src.pipeline import laboratorio
    tab = dev.tabela_laboratorios(None).set_index("laboratorio_id")
    assert tab.at["sem_laboratorio", "laboratorio_nome"] == laboratorio.ROTULO_SEM_LAB == "sem laboratório"
    assert laboratorio.unificar_rotulos_lab(["Sem laboratório", "sem laboratorio", "Santiago", "santiago", "Santiago"])         == ["sem laboratório", "sem laboratório", "Santiago", "Santiago", "Santiago"]


def _dois_paises():
    """Cliente 1 no laboratório 1 (Brasil); cliente 2 no 5 (Chile) e, em parte, sem laboratório com operação CHILE;
    cliente 3 sem amostra em laboratório conhecido e cadastro TURKEY."""
    amostras, clientes, accounts = entradas()
    lab = amostras.assign(laboratorio=np.select([amostras["cliente_id"] == 1, amostras["cliente_id"] == 2],
                                                [1, 5], np.nan),
                          operacao=np.select([amostras["cliente_id"] == 1, amostras["cliente_id"] == 2],
                                             ["BRASIL", "CHILE"], None))
    sem = lab[lab["cliente_id"] == 2].assign(laboratorio=np.nan, amostras=1)
    lab = pd.concat([lab, sem], ignore_index=True)
    clientes = clientes.assign(operacao_id=["BRASIL", "CHILE", "TURKEY"], currency=["BRL", "CLP", "TRY"])
    labs = pd.DataFrame({"id": [1, 5, 99], "nome": ["Contagem – Commercial", "Santiago – Commercial", "Outro"],
                         "operacao_id": ["BRASIL", "CHILE", "UK"]})
    return lab, clientes, accounts, labs


def test_pais_e_laboratorio_de_dois_paises():
    lab, clientes, accounts, labs = _dois_paises()
    mix = dev.mix_laboratorio(lab, clientes, accounts, CORTE, labs=labs)
    tab = dev.tabela_laboratorios(labs).set_index("laboratorio_id")
    assert tab.at["5", "pais"] == "Chile" and tab.at["5", "lab_principal"] and tab.at["99", "grupo_lab"] == "outros"
    c2 = mix[mix["cliente_id"] == "22222222"].set_index("laboratorio_id")
    assert c2.at["5", "pais"] == "Chile" and c2.at["5", "laboratorio_nome"] == "Santiago – Commercial"
    assert c2.at["sem_laboratorio", "pais"] == "Chile"      # sem laboratório: país da operação da amostra
    # a soma por laboratório fecha com o total de amostras dos 12 meses
    ini = CORTE - pd.DateOffset(months=12)
    no_ano = lab[pd.to_datetime(dict(year=lab["ano"], month=lab["mes"], day=1)) >= ini]["amostras"].sum()
    assert mix["amostras_12m"].sum() == no_ano

    atr = dev.atributos_cliente(mix, clientes, accounts)
    assert atr.at["11111111", "pais"] == "Brasil" and atr.at["22222222", "pais"] == "Chile"
    assert atr.at["22222222", "moeda"] == "CLP" and atr.at["11111111", "grupo_lab"] == "Contagem – Commercial"
    assert atr.at["s360:3", "pais"] == "Turquia"            # sem laboratório nem operação na amostra: cadastro

    serie = dev.series_mensais(lab, clientes, accounts, DESDE, CORTE)
    saidas = dev.gerar(serie, CORTE, h=3, n_boot=10, base_min_alerta=0, confirmar_alerta=1, churn_modelo=None,
                       mix_lab=mix, atributos=atr)
    r = saidas["resumo_cliente"].set_index("cliente_id")
    assert r.at["22222222", "pais"] == "Chile" and r.at["11111111", "moeda"] == "BRL"
    assert r.at["22222222", "laboratorio_principal_nome"] == "Santiago – Commercial"
    for nome in ("resumo_cliente", "mix_laboratorio"):
        res = validar(nome, saidas[nome])
        assert aprovado(res), [x for x in res if not x["ok"]]


def test_t137_sql_fontes_le_razao_social_ou_nome_do_s360():
    sql = dev.sql_fontes("L")["v_als_src_cliente"]
    assert "COALESCE(NULLIF(TRIM(razao_social), ''), NULLIF(TRIM(nome), '')) AS nome_s360" in sql
    assert "FROM `L`.bronze_s360.cliente" in sql


def test_t137_nome_s360_so_entra_no_cliente_sem_ponte_e_nao_muda_numeros():
    a, c, z = entradas()
    sem = dev.series_mensais(a, c, z, DESDE, CORTE)
    assert sem.loc[sem["entidade_id"] == "s360:3", "entidade_nome"].iat[0] == "s360:3"   # sem nome: cai no ID
    com = c.assign(nome_s360=["Lab Alfa S360", "Lab Beta S360", "Lab Gama S360"])
    s = dev.series_mensais(a, com, z, DESDE, CORTE)
    cli = s[s["nivel"] == "cliente"]
    assert cli.loc[cli["entidade_id"] == "s360:3", "entidade_nome"].eq("Lab Gama S360").all()   # sem ponte: nome do S360
    zoho = cli[cli["entidade_id"] != "s360:3"]
    assert not zoho["entidade_nome"].str.contains("S360").any()                                  # Zoho continua ganhando
    cols = ["nivel", "entidade_id", "cliente_id", "segmento", "periodo", "y"]
    pd.testing.assert_frame_equal(s[cols].reset_index(drop=True), sem[cols].reset_index(drop=True))  # chave e números iguais
    vazio = dev.series_mensais(a, c.assign(nome_s360=["", None, "  "]), z, DESDE, CORTE)
    assert vazio.loc[vazio["entidade_id"] == "s360:3", "entidade_nome"].iat[0] == "s360:3"


# ---------------------------------------------------------------- T50: segmento final com origem
def test_t50_serie_tem_segmento_origem_padrao_zoho(serie):
    cli = serie[serie["nivel"] == "cliente"].drop_duplicates("entidade_id").set_index("entidade_id")
    assert cli.loc["s360:3", "segmento"] == "sem_segmento" and cli.loc["s360:3", "segmento_origem"] == "sem_segmento"
    assert set(cli.drop(index="s360:3")["segmento_origem"]) == {"zoho"}
    eq = serie[serie["nivel"] == "equipamento"]
    assert eq["segmento_origem"].notna().all()
    assert serie.loc[serie["nivel"] == "segmento", "segmento_origem"].isna().all()


def _serie_com_planilha():
    fontes = pd.DataFrame({"entidade": ["s360:3"], "origem": ["planilha"], "segmento": ["Grains"]})
    return dev.series_mensais(*entradas(), DESDE, CORTE, segmentos=fontes)


def test_t50_planilha_completa_o_sem_segmento_e_reabre_o_nivel_segmento(serie):
    s = _serie_com_planilha()
    c3 = s[(s["nivel"] == "cliente") & (s["entidade_id"] == "s360:3")]
    assert set(c3["segmento"]) == {"Grains"} and set(c3["segmento_origem"]) == {"planilha"}
    assert "Grains" in set(s.loc[s["nivel"] == "segmento", "entidade_id"])
    assert "sem_segmento" not in set(s.loc[s["nivel"] == "segmento", "entidade_id"])
    # só o rótulo muda: o volume total é o mesmo
    assert s.loc[s["nivel"] == "segmento", "y"].sum() == serie.loc[serie["nivel"] == "segmento", "y"].sum()


def test_t50_saidas_levam_segmento_origem_e_passam_no_g4():
    s = _serie_com_planilha()
    saidas = dev.gerar(s, CORTE, h=3, n_boot=5, base_min_alerta=0, confirmar_alerta=1)
    for nome in ("forecast_consumo", "pct_achieved", "alertas"):
        df = saidas[nome]
        assert "segmento_origem" in df, nome
        assert aprovado(validar(nome, df)), [r for r in validar(nome, df) if not r["ok"]]
    pa = saidas["pct_achieved"].set_index(["nivel", "entidade_id"])
    assert pa.loc[("cliente", "s360:3"), "segmento_origem"] == "planilha"
    assert pd.isna(pa.loc[("segmento", "Grains"), "segmento_origem"])


def test_t50_inferido_fica_fora_do_benchmark_do_potencial():
    a, c, z = entradas()
    a = a.assign(familia=7)
    base = dev.series_mensais(a, c, z, DESDE, CORTE)
    inf = base.copy()
    m = inf["cliente_id"].eq("s360:3") | inf["entidade_id"].eq("s360:3")
    inf.loc[m & inf["nivel"].ne("segmento"), ["segmento", "segmento_origem"]] = ["Mineração", "inferido"]
    p0 = dev.potencial(base, CORTE, n_boot=5).set_index(["nivel", "entidade_id"])
    p1 = dev.potencial(inf, CORTE, n_boot=5).set_index(["nivel", "entidade_id"])
    # o cliente inferido mantém o benchmark de sem_segmento (mesmo potencial de antes)
    assert p1.loc[("cliente", "s360:3"), "potencial_12m"] == pytest.approx(p0.loc[("cliente", "s360:3"), "potencial_12m"])
    # e a soma do segmento exibido inclui o cliente (consistente com o realizado do segmento)
    assert p1.loc[("segmento", "Mineração"), "potencial_12m"] == pytest.approx(
        p0.loc[("segmento", "Mineração"), "potencial_12m"] + p0.loc[("cliente", "s360:3"), "potencial_12m"])


def test_t50_serie_sem_coluna_de_origem_ainda_gera(serie):
    """Série antiga (sem `segmento_origem`, ex. snapshot de rodada anterior) continua gerando as saídas."""
    saidas = dev.gerar(serie.drop(columns="segmento_origem"), CORTE, h=3, n_boot=5, base_min_alerta=0,
                       confirmar_alerta=1)
    assert saidas["forecast_consumo"]["segmento_origem"].isna().all()
    assert aprovado(validar("forecast_consumo", saidas["forecast_consumo"]))


def test_t50_relatorio_mostra_de_onde_vem_o_segmento_com_sem_segmento():
    from src.serving import relatorio
    saidas = dev.gerar(dev.series_mensais(*entradas(), DESDE, CORTE), CORTE, h=3, n_boot=5, base_min_alerta=0,
                       confirmar_alerta=1)
    t = relatorio.resumo(saidas)
    og = t["origem_segmento"]
    assert "Sem segmento" in set(og["origem"])                   # sempre visível, mesmo com 0
    assert og["clientes"].sum() == saidas["pct_achieved"].query("nivel == 'cliente'").shape[0]
    assert t["fatos"]["seg_sem_segmento_pct"] > 0
    md = relatorio.markdown(saidas)
    assert "De onde vem o segmento" in md
    assert "De onde vem o segmento" in relatorio.html(saidas)


def test_t50_fontes_segmento_dos_arquivos(tmp_path):
    assert dev.fontes_segmento(tmp_path) is None                       # sem arquivo: só o Zoho
    (tmp_path / "entrada").mkdir()
    pd.DataFrame({"entidade": ["s360:3", "x"], "origem": ["planilha", "outra_coisa"],
                  "segmento": ["Grains", "Road"]}).to_csv(tmp_path / "entrada/segmento_fontes.csv", index=False)
    al = tmp_path / "saida/segmento_alinhamento"
    al.mkdir(parents=True)
    pd.DataFrame({"entidade": ["s360:3", "y"], "segmento_s360": ["Mining", None],
                  "segmento_zoho": [None, None]}).to_parquet(al / "alinhamento.parquet")
    f = dev.fontes_segmento(tmp_path)
    assert sorted(map(tuple, f[["entidade", "origem", "segmento"]].to_numpy())) == [
        ("s360:3", "planilha", "Grains"), ("s360:3", "s360", "Mining")]   # origem desconhecida e vazio fora
    s = dev.series_mensais(*entradas(), DESDE, CORTE, segmentos=f)
    c3 = s[(s["nivel"] == "cliente") & (s["entidade_id"] == "s360:3")]
    assert set(c3["segmento_origem"]) == {"planilha"}                  # planilha vale mais que o S360
    assert dev.ligado("1") and dev.ligado(" Sim ") and not dev.ligado("0")


def test_indice_sazonal_so_nos_segmentos_escolhidos(serie):
    """T165: o segmento escolhido sai do plano (p50 muda com o mês do ano, mesma média), os outros ficam planos, a
    versão marca o índice e os clientes continuam somando o segmento."""
    mods = {"cliente": "media_movel_3", "segmento": "media_movel_12"}
    seg_alvo = serie.loc[serie["nivel"] == "segmento", "entidade_id"].value_counts().index[0]
    base = dev.forecast_consumo(serie, CORTE, 12, modelos=mods)
    saz = dev.forecast_consumo(serie, CORTE, 12, modelos=mods, segmentos_sazonais=[seg_alvo, "Inexistente"])
    f = lambda d, e: d[(d["nivel"] == "segmento") & (d["entidade_id"] == e) & d["prev_p50"].notna()]["prev_p50"]  # noqa: E731
    assert f(base, seg_alvo).nunique() == 1 and f(saz, seg_alvo).nunique() > 1
    assert abs(f(saz, seg_alvo).mean() - f(base, seg_alvo).mean()) < 0.05 * f(base, seg_alvo).mean()
    outros = set(serie.loc[serie["nivel"] == "segmento", "entidade_id"]) - {seg_alvo}
    for e in outros:
        assert np.allclose(f(saz, e).to_numpy(), f(base, e).to_numpy())
    v = saz["versao_modelo"].iat[0]
    assert f"segmento=media_movel_12,indice_sazonal={seg_alvo}" in v and "Inexistente" not in v
    assert "indice_sazonal" not in base["versao_modelo"].iat[0]
    fut = saz[saz["prev_p50"].notna()]
    s = fut[fut["nivel"] == "segmento"].set_index(["entidade_id", "periodo"])["prev_p50"]
    c = fut[fut["nivel"] == "cliente"].groupby(["segmento", "periodo"])["prev_p50"].sum()
    c.index.names = s.index.names
    assert np.allclose(c.sort_index(), s.reindex(c.index).sort_index())
    # modelo que já tem forma (não plano) não recebe o índice
    outro = dev.forecast_consumo(serie, CORTE, 12, modelos={"segmento": "ingenuo_sazonal"}, segmentos_sazonais=[seg_alvo])
    assert "indice_sazonal" not in outro["versao_modelo"].iat[0]
