"""T86 (leitor) e T89 (R3 e R4): relatórios de vendas a partir das tabelas do contrato."""
import json

import pandas as pd
import pytest

from src.pipeline import vendas
from src.serving import leitor_gold, relatorio_vendas
from tests.test_vendas import CORTE, dados  # noqa: F401  (fixture)


@pytest.fixture
def tabelas(dados):  # noqa: F811
    r = vendas.montar(**dados, corte=CORTE, h_forecast=12)
    t = vendas.saidas_contrato(r, CORTE)
    t.update(cobertura=r["cobertura"], backtest_vendas=r["backtest_vendas"],
             backtest_vendas_metricas=r["backtest_vendas_metricas"])
    ids = sorted(set(t["forecast_vendas"].query("nivel == 'cliente'")["entidade_id"]))
    t["resumo_cliente"] = pd.DataFrame({"cliente_id": ids, "pais": ["Brasil", "Chile"][: len(ids)]})
    return t


def test_executivo_tem_previsao_recortes_e_e_estavel(tabelas):
    h1 = relatorio_vendas.html_executivo(tabelas, fonte="parquet")
    assert h1 == relatorio_vendas.html_executivo(tabelas, fonte="parquet")
    assert "Faturamento previsto · 3 meses" in h1 and "filter-grid" in h1 and "g-prev" in h1
    assert all(i in h1 for i in ("tab-seg", "tab-pais", "tab-lab")) and "Chile" in h1
    assert "CLIENTE SECRETO" not in h1                     # só agregados
    t = {**tabelas, "mes_corrente": {"data_leitura": CORTE + pd.Timedelta(days=9), "faturado_mes": 1500.0}}
    assert "Mês corrente (até 10/" in relatorio_vendas.html_executivo(t)


def test_executivo_filtra_por_segmento_pais_e_laboratorio(tabelas):
    rc = tabelas["resumo_cliente"]
    rc = rc.assign(laboratorio_principal="1", laboratorio_principal_nome=["Lab Santiago", None][: len(rc)])
    p = relatorio_vendas._payload({**tabelas, "resumo_cliente": rc})
    assert {"pais", "lab"} <= {f["key"] for f in p["filtros"]}
    assert "Lab Santiago" in p["dims"]["lab"] and "Chile" in p["dims"]["pais"]
    fv = tabelas["forecast_vendas"]
    soma_cli = fv.loc[fv["nivel"] == "cliente", "faturamento_p50"].sum()
    assert sum(sum(c["p50"]) for c in p["cubo"]) == pytest.approx(soma_cli, abs=1)   # o cubo não perde nem duplica
    assert all(set(c) == {"seg", "pais", "lab", "p10", "p50", "p90", "rec", "nrec", "churn"} for c in p["cubo"])
    sem_rc = relatorio_vendas._payload({k: v for k, v in tabelas.items() if k != "resumo_cliente"})
    assert sem_rc["dims"]["pais"] == ["sem país"] and sem_rc["dims"]["lab"] == ["sem laboratório"]


def test_executivo_lab_sem_rotulos_iguais_ignorando_caixa(tabelas):
    """T119: o filtro de laboratório não mostra "Sem laboratório" e "sem laboratório" como duas opções."""
    from tests.test_relatorio_executivo import _sem_repetidos
    rc = tabelas["resumo_cliente"]
    rc = rc.assign(laboratorio_principal="sem_laboratorio",
                   laboratorio_principal_nome=["Sem laboratório", None, "SEM LABORATÓRIO"][: len(rc)])
    p = relatorio_vendas._payload({**tabelas, "resumo_cliente": rc})
    assert _sem_repetidos(p["dims"]["lab"]) and p["dims"]["lab"] == ["sem laboratório"]


def test_tecnico_tem_backtest_h1_e_limitacoes(tabelas):
    h = relatorio_vendas.html_tecnico(tabelas)
    for txt in ("Componentes do total", "Teste no passado da regra", "Limitações", "Ponte e cobertura", "EBIT fora"):
        assert txt in h, txt
    assert "CLIENTE SECRETO" not in h


def _h1(h: str) -> str:
    i = h.index("<h2>H1 · oportunidades")
    return h[i:h.index("</section>", i)] if "</section>" in h[i:] else h[i:i + 2000]


def test_tecnico_h1_mostra_traco_e_motivo_quando_ha_poucas_oportunidades(tabelas):
    """T112: 0%/0% de 1 negócio não informa nada; mostra "—" e o funil (o caso da rodada de 01/12)."""
    dg = {"limiar": 80, "estrito": True, "vivos_no_corte": 40, "vivos_acima_limiar": 1, "vivos_no_limiar": 30,
          "negocios_no_horizonte": 1, "entidades_no_horizonte": 1, "entidades_em_escopo": 0, "opp_total": 70.0,
          "motivo": "poucas_oportunidades", "motivo_texto": "só 1 oportunidade(s) viva(s) acima de 80% no horizonte"}
    cob = {**tabelas["cobertura"], "dupla_contagem": {"opp_total": 70.0, "pct_em_escopo": 0.0, "pct_ja_projetada": 0.0},
           "h1_diagnostico": dg}
    s = _h1(relatorio_vendas.html_tecnico({**tabelas, "cobertura": cob}))
    assert "são de clientes" not in s and " 0% " not in s and "só 1 oportunidade" in s
    assert "30" in s                                         # vivas no limiar exato, fora pela regra estrita
    sem = {**cob, "dupla_contagem": {"opp_total": 0.0, "pct_em_escopo": None, "pct_ja_projetada": None},
           "h1_diagnostico": {**dg, "motivo": "sem_oportunidade_acima_do_limiar", "motivo_texto": "nenhuma viva"}}
    s = _h1(relatorio_vendas.html_tecnico({**tabelas, "cobertura": sem}))
    assert "nenhuma viva" in s
    ok = {**cob, "dupla_contagem": {"opp_total": 9e5, "pct_em_escopo": 63.18, "pct_ja_projetada": 12.7},
          "h1_diagnostico": {**dg, "motivo": "ok", "motivo_texto": ""}}
    s = _h1(relatorio_vendas.html_tecnico({**tabelas, "cobertura": ok}))
    assert "63%" in s and "13%" in s
    antigo = {k: v for k, v in ok.items() if k != "h1_diagnostico"}           # cobertura.json de rodada antiga
    assert "63%" in _h1(relatorio_vendas.html_tecnico({**tabelas, "cobertura": antigo}))


def test_tecnico_classes_em_percentual_e_fora_do_escopo_no_backtest(tabelas):
    """T112: pct_receita é fração (0,7) e saía crua; vira 70%. T111 (opcional): pct_fora_escopo no backtest."""
    cl = pd.DataFrame({"classe": ["recorrente", "novo"], "clientes": [222, 141], "receita_12m": [5.9e7, 7.0e5],
                       "receita_mensal": [4.9e6, 5.8e4], "pct_receita": [0.7012, 0.0083], "em_escopo": [True, False],
                       "data_corte": CORTE})
    h = relatorio_vendas.html_tecnico({**tabelas, "vendas_classes": cl})
    i = h.index("<h2>Classes de cliente")
    s = h[i:h.index("</section>", i)]
    assert "70%" in s and "0,8%" in s and "0,7" not in s.replace("70%", "")
    assert ">sim<" in s and ">não<" in s
    btm = tabelas["backtest_vendas_metricas"]
    sem_pares = {**tabelas, "backtest_vendas": tabelas["backtest_vendas"].drop(columns=["realizado_total"])}
    assert "realizado fora do escopo" not in relatorio_vendas.html_tecnico(sem_pares)    # tolera a ausência (antes da T111)
    h = relatorio_vendas.html_tecnico({**sem_pares, "backtest_vendas_metricas": btm.assign(pct_fora_escopo=0.05)})
    assert "realizado fora do escopo" in h and "5,0%" in h[h.index("<h2>Teste no passado da regra"):]


def test_sem_forecast_e_entrada_invalida(tabelas):
    t = {k: v for k, v in tabelas.items() if k != "forecast_vendas"}
    with pytest.raises(relatorio_vendas.EntradaInvalida):
        relatorio_vendas.html_executivo(t)


def test_leitor_parquet_ultima_rodada_e_gerar(tabelas, tmp_path):
    fv = tabelas["forecast_vendas"]
    antigo = fv.assign(data_corte=CORTE - pd.DateOffset(months=1))
    pd.concat([antigo, fv]).to_parquet(tmp_path / "forecast_vendas.parquet", index=False)
    for nome in ("vendas_mensal", "vendas_parametros", "vendas_classes", "resumo_cliente"):
        tabelas[nome].to_parquet(tmp_path / f"{nome}.parquet", index=False)
    (tmp_path / "vendas").mkdir()
    tabelas["backtest_vendas_metricas"].to_parquet(tmp_path / "vendas" / "backtest_vendas_metricas.parquet")
    (tmp_path / "vendas" / "cobertura.json").write_text(json.dumps(tabelas["cobertura"], default=float), encoding="utf-8")

    t, origem = leitor_gold.ler(["forecast_vendas", "nao_existe"], pasta=tmp_path)
    assert set(t) == {"forecast_vendas"} and origem == {"forecast_vendas": "parquet"}   # sem Spark: cai no parquet
    assert (pd.to_datetime(t["forecast_vendas"]["data_corte"]) == CORTE).all()

    tt, fonte = relatorio_vendas.ler(pasta=tmp_path)
    assert fonte == "parquet" and "cobertura" in tt and "backtest_vendas_metricas" in tt
    arqs = relatorio_vendas.gerar(tmp_path / "relatorios", tt, fonte)
    assert [a.name for a in arqs] == [relatorio_vendas.ARQ_EXECUTIVO, relatorio_vendas.ARQ_TECNICO]
    assert all(a.stat().st_size > 1000 for a in arqs)


def test_sql_faturado_mes_so_leitura():
    sql = vendas.sql_faturado_mes(pd.Timestamp("2026-11-01"), pd.Timestamp("2026-11-25"))
    assert sql.lstrip().upper().startswith("SELECT") and "'554'" in sql and "emissao < '2026-11-25'" in sql


def test_d44_aviso_de_escopo_no_tecnico_e_no_executivo(tabelas):
    """D44 (T111/T112): a regra cobre só a base; o aviso dá o erro na base, a parte de novos/reativados e o viés
    contra o total, nos dois relatórios; a tabela do backtest ganha as duas colunas por horizonte."""
    bt = tabelas["backtest_vendas"]
    assert {"realizado_total", "pct_fora_escopo"} <= set(bt.columns)      # vem do backtest da T111
    av = relatorio_vendas.aviso_escopo(tabelas)
    assert av and "novos e reativados" in av and "D3" not in av   # T136: sem sigla no texto do executivo
    tec = relatorio_vendas.html_tecnico(tabelas)
    sec = tec[tec.index("<h2>Teste no passado da regra"):]
    assert "fora do escopo" in sec and "viés contra o total" in sec and "realizado (base)" in sec
    assert av.split(":")[0] in tec
    exe = relatorio_vendas.html_executivo(tabelas)
    assert "novos e reativados" in exe and av.split(":")[0] in exe
    sem = {k: v for k, v in tabelas.items() if k != "backtest_vendas"}
    assert relatorio_vendas.aviso_escopo(sem) is None                       # sem pares: sem aviso, sem erro
    relatorio_vendas.html_tecnico(sem)


def _kpi_mes(h: str) -> str:
    i = h.index("Mês corrente")
    return h[i:i + 400]


def test_t120_mes_corrente_so_compara_com_a_previsao_do_mesmo_mes(tabelas):
    """T120 (1): na rodada de 01/12 a leitura era de novembro (30/11) e o cartão comparava com o p50 de dezembro
    (primeiro mês previsto), daí os "110%". Só compara quando a previsão é do mês da leitura."""
    mesmo = {**tabelas, "mes_corrente": {"data_leitura": CORTE + pd.Timedelta(days=9), "faturado_mes": 1500.0}}
    assert "do previsto para o mês" in _kpi_mes(relatorio_vendas.html_executivo(mesmo))
    antes = {**tabelas, "mes_corrente": {"data_leitura": CORTE - pd.Timedelta(days=1), "faturado_mes": 1500.0}}
    s = _kpi_mes(relatorio_vendas.html_executivo(antes))
    assert "Mês corrente (até 30/09)" in s and "do previsto" not in s and "%" not in s.split("kpi-sub")[-1][:80]
    assert "a previsão começa em out/26" in s


def test_t120_filtro_rateia_o_churn_e_bate_com_o_total(tabelas):
    """T120 (2): com país/laboratório o executivo somava os clientes sem churn e o total pulava (R$ 6,46 mi → 6,65 mi
    na rodada de 01/12). O churn do total é rateado pela base de cada cliente: tudo marcado = total sem filtro."""
    fv = tabelas["forecast_vendas"].copy()
    tot = fv["nivel"] == "total"
    churn = fv.loc[tot, "faturamento_p50"] * 0.03
    fv.loc[tot, "churn"] = churn
    for c in ("faturamento_p10", "faturamento_p50", "faturamento_p90"):
        fv.loc[tot, c] = fv.loc[tot, c] * 0.97
    p = relatorio_vendas._payload({**tabelas, "forecast_vendas": fv})
    n = len(p["m"])
    for k in ("p10", "p50", "p90", "churn"):
        soma = [sum(c[k][i] for c in p["cubo"]) for i in range(n)]
        assert soma == pytest.approx(p["total"][k], rel=1e-6, abs=0.05), k
    assert sum(p["total"]["churn"]) > 0
    exe = relatorio_vendas.html_executivo({**tabelas, "forecast_vendas": fv})
    assert "o churn é só do total" not in exe and "G.perda+' rateada pela base" in exe   # T136


def test_t120_aviso_de_sazonalidade_quando_o_mes_do_ano_anterior_foi_baixo(tabelas):
    """T120 (3): dez/25 faturou R$ 4,93 mi contra R$ 6,46 mi previstos para dez/26 (previsão plana)."""
    assert relatorio_vendas.aviso_sazonal(tabelas) is None              # série plana no fixture: sem aviso
    vm = tabelas["vendas_mensal"].copy()
    mes_aa = pd.to_datetime(vm["periodo"]) == CORTE - pd.DateOffset(years=1)
    vm.loc[mes_aa, "faturamento"] = vm.loc[mes_aa, "faturamento"] * 0.6
    t = {**tabelas, "vendas_mensal": vm}
    av = relatorio_vendas.aviso_sazonal(t)
    assert av and "out/25" in av and "out/26" in av and "plana" in av and "abaixo" in av
    assert av in relatorio_vendas.html_executivo(t) and av in relatorio_vendas.html_tecnico(t)
    assert relatorio_vendas.aviso_escopo(t).split(":")[0] in relatorio_vendas.html_executivo(t)   # D44 intacto
