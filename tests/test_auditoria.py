import json

import numpy as np
import pandas as pd
from scripts.auditar_resultados import main
from src.serving import auditoria as au
from src.serving import contrato as ct


def _status(aud, arquivo, checagem):
    return [c["status"] for c in aud["checagens"] if c["arquivo"] == arquivo and c["checagem"] == checagem]


def _forecast(versao="cliente=media_movel_3,segmento=theta+abc"):
    per = ["2026-09-01", "2026-10-01", "2026-11-01", "2026-12-01"]
    return pd.DataFrame({
        "nivel": "cliente", "entidade_id": "00012345", "entidade_nome": "Cliente Um", "cliente_id": "00012345",
        "segmento": "Mining", "segmento_origem": "zoho", "granularidade": "mes", "periodo": per,
        "realizado": [10.0, 12.0, np.nan, np.nan], "prev_p10": [np.nan, np.nan, 8.0, 9.0],
        "prev_p50": [np.nan, np.nan, 10.0, 11.0], "prev_p90": [np.nan, np.nan, 13.0, 14.0],
        "potencial": 12.0, "potencial_p10": 10.0, "potencial_p90": 14.0, "data_corte": "2026-11-01",
        "versao_modelo": versao})


def _g3():
    linhas = []
    for nivel, modelo, wapes in (("cliente", "lgbm", (0.4, 0.6)), ("segmento", "theta", (0.1, 0.1))):
        for seg in ("TODOS", "Mining"):
            for h, w in zip((1, 2), wapes, strict=True):
                linhas.append({"nivel": nivel, "segmento": seg, "horizonte": h, "modelo": modelo, "wape": w,
                               "bias_pct": 0.0, "cobertura": np.nan, "baseline": "media_movel_3",
                               "wape_baseline": 0.5, "ganho": 1 - w / 0.5, "bate": 1.0 if w < 0.5 else np.nan})
    return pd.DataFrame(linhas)


def _pasta(tmp_path, forecast=None, vencedor_cliente="media_movel_3"):
    (forecast if forecast is not None else _forecast()).to_csv(tmp_path / "forecast_consumo_v2.csv", index=False)
    _g3().to_csv(tmp_path / "g3_contrato.csv", index=False)
    pd.DataFrame({"nivel": ["cliente", "segmento"], "modelo": ["lgbm", "theta"], "horizontes_ganhos": [1, 2],
                  "horizontes": [2, 2], "ganho_medio": [0.0, 0.8], "recortes_segmento_ganhos": [1, 2],
                  "recortes_segmento": [2, 2], "passa_g3": [np.nan, 1.0]}).to_csv(tmp_path / "resumo_g3.csv", index=False)
    pd.DataFrame({"nivel": ["cliente", "segmento"], "modelo": [vencedor_cliente, "theta"],
                  "baseline": ["media_movel_3", "media_movel_3"], "motivo": ["x", "y"], "wape_medio": [0.5, 0.1],
                  "vies_medio": [0.0, 0.0], "wape_baseline": [0.5, 0.5]}).to_csv(tmp_path / "vencedores.csv", index=False)
    erro = pd.DataFrame({"modelo": ["m"], "id": ["1"], "mape": [0.1]})
    erro.to_csv(tmp_path / "erro_por_cliente.csv", index=False)
    erro.to_csv(tmp_path / "erro_por_mes.csv", index=False)
    (tmp_path / "vencedores.json").write_text(json.dumps({"fields": [], "rows": [{"0": "media_movel_3"}]}))
    return tmp_path


def test_desembrulhar_formato_de_exibicao_do_fabric():
    assert au.desembrulhar({"fields": [], "rows": [{"0": 1}, {"0": [2]}]}) == [1, [2]]
    assert au.desembrulhar({"a": 1}) == {"a": 1}


def test_contratos_do_backtest_regras():
    g = _g3()
    g["bate"] = g["bate"].fillna(0).astype(bool)
    assert all(r["ok"] for r in ct.validar("g3_contrato", g))
    g.loc[0, "ganho"] = 0.99
    assert not next(r for r in ct.validar("g3_contrato", g) if r["checagem"] == "ganho_igual_1_menos_razao")["ok"]
    prev = pd.DataFrame({"id": "A", "periodo": ["2026-02-01", "2026-03-01"], "yhat": [10.0, 10.0], "y": [9.0, 9.0],
                         "segmento": "A", "horizonte": [1, 2], "modelo": "theta", "origem": "2026-01-01",
                         "nivel": "segmento", "yhat_lo": [np.nan, 12.0], "yhat_hi": [np.nan, 15.0]})
    falhas = {r["checagem"] for r in ct.validar("previsoes", prev) if not r["ok"]}
    assert falhas == {"faixa_contem_yhat"}          # faixa vazia é aceita; faixa que não contém yhat, não


def test_auditoria_acha_duplicado_colunas_trocadas_e_le_bool(tmp_path):
    aud = au.auditar(_pasta(tmp_path))
    assert _status(aud, "erro_por_mes.csv", "arquivo_duplicado") == ["falha"]
    assert _status(aud, "erro_por_mes.csv", "colunas_esperadas") == ["falha"]
    assert _status(aud, "g3_contrato.csv", "booleano_exportado") == ["aviso"]
    assert _status(aud, "resumo_g3.csv", "resumo_recalculado_do_g3") == ["ok"]
    assert _status(aud, "forecast_consumo_v2.csv", "versao_modelo_igual_vencedor") == ["ok", "ok"]
    assert aud["aprovado"]
    assert {f["arquivo"] for f in aud["fichas"] if not f["presente"]} >= {"alertas_v2.csv"}


def test_versao_do_forecast_diferente_do_vencedor_falha(tmp_path):
    aud = au.auditar(_pasta(tmp_path, vencedor_cliente="ingenuo_sazonal"))
    assert "falha" in _status(aud, "forecast_consumo_v2.csv", "versao_modelo_igual_vencedor")
    assert "falha" in _status(aud, "vencedores.csv", "vencedor_e_baseline_ou_passa_g3")


def test_truncada_e_rotulos_quase_duplicados(tmp_path):
    f = pd.concat([_forecast()] * 250, ignore_index=True)
    f["entidade_id"] = np.repeat([f"{i:08d}" for i in range(250)], 4)
    f.loc[f.index % 2 == 0, "segmento"] = "Mid Stream"
    f.loc[f.index % 2 == 1, "segmento"] = "Mid-stream"
    aud = au.auditar(_pasta(tmp_path, forecast=f))
    assert _status(aud, "forecast_consumo_v2.csv", "tabela_completa") == ["aviso"]
    assert _status(aud, "forecast_consumo_v2.csv", "rotulos_quase_duplicados") == ["aviso"]
    assert _status(aud, "forecast_consumo_v2.csv", "soma_segmentos_igual_clientes") == ["inconclusivo"]
    esq = {e["coluna"]: e for e in au.esquema(au.POR_ARQUIVO["forecast_consumo_v2.csv"], f)}
    assert esq["entidade_id"]["exemplo"] == "00000000"       # zeros à esquerda preservados
    assert esq["periodo"]["tipo_spark"] == "DateType"


def test_script_gera_html_e_anonimiza(tmp_path):
    (tmp_path / "r").mkdir()
    pasta = _pasta(tmp_path / "r")
    saida = tmp_path / "out"
    assert main(["--pasta", str(pasta), "--saida", str(saida), "--anonimizar"]) == 0
    pagina = (saida / "auditoria.html").read_text(encoding="utf-8")
    assert "Auditoria do medalhão" in pagina and "forecast_consumo_v2.csv" in pagina
    assert "Cliente Um" not in pagina and "cli_" in pagina
    assert (saida / "checagens.csv").exists() and json.loads((saida / "auditoria.json").read_text(encoding="utf-8"))


# --- T70: auditoria sobre os parquet completos de Files/als_oilmodel/saida/ (célula final do als_kpi_completo) --------

def _forecast_completo():
    """1.000 linhas (o limite de exibição) com segmento e cliente: na leitura de CSV seria 'amostra truncada'."""
    cli = pd.concat([_forecast()] * 249, ignore_index=True)
    cli["entidade_id"] = np.repeat([f"{i:08d}" for i in range(249)], 4)
    cli["cliente_id"] = cli["entidade_id"]
    seg = cli.groupby(["segmento", "periodo"], as_index=False)["realizado"].sum(min_count=1)
    seg = seg.assign(nivel="segmento", entidade_id="Mining", entidade_nome="Mining", cliente_id=None, segmento_origem=None,
                     granularidade="mes", data_corte="2026-11-01", versao_modelo=cli["versao_modelo"].iat[0])
    seg = seg.merge(cli.drop_duplicates("periodo")[["periodo", "prev_p10", "prev_p50", "prev_p90", "potencial",
                                                    "potencial_p10", "potencial_p90"]], on="periodo")
    f = pd.concat([cli, seg[cli.columns]], ignore_index=True)
    assert len(f) == 1000
    f["periodo"] = pd.to_datetime(f["periodo"])
    f["data_corte"] = pd.to_datetime(f["data_corte"])
    return f


def _saida_parquet(tmp_path):
    saida, bt = tmp_path / "saida", tmp_path / "saida" / "backtest"
    bt.mkdir(parents=True)
    fc = _forecast_completo()
    fc.to_parquet(saida / "forecast_consumo.parquet", index=False)
    alertas = pd.DataFrame({"tipo": ["queda"], "nivel": "cliente", "entidade_id": ["00000001"],
                            "entidade_nome": "Cliente Um", "cliente_id": ["00000001"], "segmento": "Mining", "segmento_origem": "zoho",
                            "periodo": pd.Timestamp("2026-10-01"), "valor_atual": 5.0, "valor_base": 10.0,
                            "variacao_pct": 0.5, "detalhe": "base=ano_anterior"})
    alertas.to_parquet(saida / "alertas.parquet", index=False)
    pd.DataFrame({"cliente_id": ["00000001", "99999999"], "data_corte": pd.Timestamp("2026-11-01")}).to_parquet(
        saida / "resumo_cliente.parquet", index=False)
    rel = {"gravadas": [{"saida": "forecast_consumo", "arquivo": "forecast_consumo.parquet", "linhas": len(fc)},
                        {"saida": "alertas", "arquivo": "alertas.parquet", "linhas": 1}],
           "reprovadas": [], "gates": [{"gate": "G4", "checagem": "nao_vazia", "alvo": "alertas", "ok": True,
                                         "detalhe": ""}]}
    (saida / "relatorio_dev.json").write_text(json.dumps(rel), encoding="utf-8")
    (saida / "auditoria.html").write_text("<html>rodada anterior</html>", encoding="utf-8")
    g = _g3()
    g["bate"] = g["bate"].fillna(0).astype(bool)
    g.to_parquet(bt / "g3.parquet", index=False)
    pd.read_csv(_pasta(tmp_path / "csv")/"resumo_g3.csv").to_parquet(bt / "resumo_g3.parquet", index=False)
    pd.read_csv(tmp_path / "csv" / "vencedores.csv").to_parquet(bt / "vencedores.parquet", index=False)
    (bt / "vencedores.json").write_text(json.dumps({"cliente": "media_movel_3", "segmento": "theta"}))
    pd.DataFrame({"x": [1]}).to_parquet(bt / "_prev_segmento_cliente_202611.parquet", index=False)   # checkpoint
    (bt / "relatorio_backtest.md").write_text("# backtest", encoding="utf-8")
    return saida


def test_ler_pasta_le_parquet_de_saida_e_backtest_com_nomes_do_catalogo(tmp_path):
    (tmp_path / "csv").mkdir()
    dados = au.ler_pasta(_saida_parquet(tmp_path))
    assert {"forecast_consumo_v2.csv", "alertas_v2.csv", "resumo_cliente.csv", "g3_contrato.csv", "resumo_g3.csv",
            "vencedores.csv", "vencedores.json", "relatorio_dev.json"} <= set(dados)
    assert not any(k.startswith("_") or k == "auditoria.html" for k in dados)   # checkpoint e a própria saída ficam fora
    fc = dados["forecast_consumo_v2.csv"]
    assert fc.attrs["lido_de"] == "forecast_consumo.parquet" and fc.attrs["completa"]
    assert dados["g3_contrato.csv"].attrs["lido_de"] == "backtest/g3.parquet"
    assert au.linhas_fabric(dados) == {"forecast_consumo": 1000, "alertas": 1}   # relatorio_dev.json do pipeline
    assert len(au.gates_fabric(dados)) == 1


def test_auditoria_sobre_parquet_completo_nao_fica_inconclusiva(tmp_path):
    (tmp_path / "csv").mkdir()
    aud = au.auditar(_saida_parquet(tmp_path))
    assert _status(aud, "forecast_consumo_v2.csv", "tabela_completa") == ["ok"]          # 1.000 linhas, mas completa
    xt = [c for c in aud["checagens"] if c["gate"] == "XT"]
    assert xt and not [c for c in xt if c["status"] == "inconclusivo"]
    assert _status(aud, "forecast_consumo_v2.csv", "soma_segmentos_igual_clientes") == ["ok"]
    assert _status(aud, "alertas_v2.csv", "clientes_no_forecast") == ["ok"]
    assert _status(aud, "resumo_cliente.csv", "clientes_no_forecast") == ["falha"]       # 99999999 não está no forecast
    assert "resumo_cliente.csv" in au.POR_ARQUIVO and au.POR_ARQUIVO["resumo_cliente.csv"].camada == "gold_fato"
    ficha = next(f for f in aud["fichas"] if f["arquivo"] == "forecast_consumo_v2.csv")
    assert ficha["lido_de"] == "forecast_consumo.parquet"


def test_auditar_saida_grava_html_so_na_pasta_de_saida(tmp_path):
    (tmp_path / "csv").mkdir()
    saida = _saida_parquet(tmp_path)
    antes = {p.relative_to(tmp_path) for p in tmp_path.rglob("*")}
    aud, pagina = au.auditar_saida(saida)
    depois = {p.relative_to(tmp_path) for p in tmp_path.rglob("*")}
    assert depois == antes and (saida / "auditoria.html").read_text(encoding="utf-8") == pagina
    assert "forecast_consumo_v2.csv" in pagina and "forecast_consumo.parquet" in pagina
    assert isinstance(aud["aprovado"], bool)


def test_t109_textos_sem_semantico_e_com_a_gold(tmp_path):
    """D40: não há modelo semântico; D27: as saídas viram tabelas als_fc_* no ds_forecast."""
    from src.serving.auditoria_html import html
    pagina = html(au.auditar(_pasta(tmp_path)))
    textos = " ".join(d for _, d in au.CAMADAS.values()) + " ".join(i.papel for i in au.CATALOGO)
    for proibido in ("semântico", "Import (T35)", "nada disso é tabela"):
        assert proibido not in pagina and proibido not in textos, proibido
    assert "als_fc_" in pagina and "als_fc_medidas_" in pagina
