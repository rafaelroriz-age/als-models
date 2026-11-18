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
        "segmento": "Mining", "granularidade": "mes", "periodo": per,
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
