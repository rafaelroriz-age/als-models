"""T131: manifesto da rodada, data_corte nas saídas que não tinham e conferência de cortes iguais."""
import json
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import conferir_saida as cs  # noqa: E402
from src.pipeline import dev  # noqa: E402
from src.serving import manifesto  # noqa: E402
from src.serving.contrato import CONTRATOS  # noqa: E402

D1, D2 = "2026-12-01", "2026-11-01"


def _df(corte, n=3):
    return pd.DataFrame({"x": range(n), "data_corte": pd.to_datetime([corte] * n)})


def _pasta(tmp_path, cortes: dict[str, str], backtest=None, pend=None):
    for nome, c in cortes.items():
        _df(c).to_parquet(tmp_path / f"{nome}.parquet", index=False)
    if backtest:
        (tmp_path / "backtest").mkdir(exist_ok=True)
        pd.DataFrame({"nivel": ["segmento"], "data_corte": pd.to_datetime([backtest])}).to_parquet(
            tmp_path / "backtest" / "cobertura_calibrada.parquet", index=False)
    if pend:
        pd.DataFrame({"lista": ["a"], "data_corte": [pend]}).to_csv(tmp_path / "pendencias_cadastro.csv", index=False)
    return tmp_path


# ---------------------------------------------------------------- manifesto
def test_montar_registra_linhas_corte_e_hash():
    m = manifesto.montar({"forecast_consumo": _df(D1, 4), "alertas": _df(D1, 2)}, notebook="als_51",
                         data_leitura="2026-11-30", gerado_em="2026-12-01T08:00:00")
    assert m["data_corte"] == D1 and m["data_leitura"] == "2026-11-30"
    assert m["notebook"] == "als_51" and m["gerado_em"] == "2026-12-01T08:00:00"
    t = m["tabelas"]["forecast_consumo"]
    assert t["linhas"] == 4 and t["data_corte"] == D1 and len(t["hash"]) == 16
    assert m["tabelas"]["alertas"]["linhas"] == 2


def test_hash_muda_com_o_conteudo_e_nao_com_a_ordem_das_colunas():
    a, b = _df(D1), _df(D1)
    assert manifesto.hash_tabela(a) == manifesto.hash_tabela(b)
    b.loc[0, "x"] = 99
    assert manifesto.hash_tabela(a) != manifesto.hash_tabela(b)
    assert manifesto.hash_tabela(a) == manifesto.hash_tabela(a[["data_corte", "x"]])


def test_gravar_e_ler(tmp_path):
    m = manifesto.montar({"alertas": _df(D1)}, notebook="n", gerado_em="2026-12-01T00:00:00")
    arq = manifesto.gravar(m, tmp_path)
    assert arq.name == "manifesto.json" and manifesto.ler(tmp_path) == m
    assert manifesto.ler(tmp_path / "nada") is None


def test_tabela_sem_corte_fica_none():
    m = manifesto.montar({"cenarios": pd.DataFrame({"a": [1]})}, notebook="n")
    assert m["tabelas"]["cenarios"]["data_corte"] is None and m["data_corte"] is None


# ---------------------------------------------------------------- data_corte nas saídas
def test_contratos_alertas_tem_data_corte_e_continua_substituindo_a_tabela_inteira():
    k = CONTRATOS["alertas"]
    assert "data_corte" in k.nomes()
    from src.serving import gold
    df = pd.DataFrame({c: ["x"] for c in k.nomes()}).assign(data_corte=pd.Timestamp(D1))
    assert gold._condicao(k, df) == (None, None)   # retrato atual: sem replaceWhere


def test_dev_alertas_leva_o_corte_da_rodada():
    idx = pd.date_range("2025-01-01", "2026-11-01", freq="MS")
    y = [100.0] * (len(idx) - 1) + [10.0]
    s = pd.DataFrame({"nivel": "cliente", "entidade_id": "c1", "entidade_nome": "C1", "cliente_id": "c1",
                      "segmento": "Mineração", "periodo": idx, "y": y})
    al = dev.alertas(s, pd.Timestamp(D1), base_min=0)
    assert len(al) and set(pd.to_datetime(al["data_corte"])) == {pd.Timestamp(D1)}


def test_cobertura_calibrada_leva_o_corte():
    from src.pipeline import backtest_fabric as bf
    assert "corte" in bf.avaliar.__code__.co_varnames
    cob = pd.DataFrame({"nivel": ["segmento"], "horizonte": [1], "cobertura_calibrada": [0.8]})
    out = bf.com_corte(cob, pd.Timestamp(D1))
    assert pd.Timestamp(out["data_corte"].iat[0]) == pd.Timestamp(D1) and "data_corte" in out


# ---------------------------------------------------------------- cortes divergentes
def test_cortes_lidos_da_pasta(tmp_path):
    p = _pasta(tmp_path, {"forecast_consumo": D1, "alertas": D1}, backtest=D1, pend=D1)
    c = manifesto.cortes_da_pasta(p)
    assert c == {"forecast_consumo": D1, "alertas": D1, "backtest/cobertura_calibrada": D1,
                 "pendencias_cadastro": D1}


def test_cortes_iguais_nao_reprovam(tmp_path):
    p = _pasta(tmp_path, {"forecast_consumo": D1, "alertas": D1, "backtest_metricas": D1}, backtest=D1, pend=D1)
    r = cs.conferir_cortes(p)
    assert r["problemas"] == [] and r["referencia"] == D1


def test_backtest_de_corte_anterior_reprova_e_diz_qual(tmp_path):
    p = _pasta(tmp_path, {"forecast_consumo": D1, "backtest_metricas": D2})
    r = cs.conferir_cortes(p)
    assert len(r["problemas"]) == 1
    msg = r["problemas"][0]
    assert "backtest_metricas" in msg and "01/11/2026" in msg and "01/12/2026" in msg and "anterior" in msg
    assert "als_52" in msg   # diz o que fazer


def test_diario_e_medidas_diario_nao_entram_na_comparacao(tmp_path):
    p = _pasta(tmp_path, {"forecast_consumo": D1, "medidas_diario": D2, "acompanhamento_diario": D2})
    assert cs.conferir_cortes(p)["problemas"] == []


def test_manifesto_dessincronizado_reprova(tmp_path):
    p = _pasta(tmp_path, {"forecast_consumo": D1, "alertas": D1})
    m = manifesto.montar({"forecast_consumo": _df(D1, 3), "alertas": _df(D1, 3)}, notebook="n")
    m["tabelas"]["alertas"]["linhas"] = 99
    m["data_corte"] = D2
    manifesto.gravar(m, p)
    probs = cs.conferir_cortes(p)["problemas"]
    assert any("manifesto" in x and "alertas" in x and "99" in x for x in probs)
    assert any("manifesto" in x and "01/11/2026" in x for x in probs)


def test_comparar_com_outra_rodada_avisa_em_vez_de_revisar():
    fab = pd.DataFrame({"nivel": ["segmento"] * 2, "realizado": [1.0, 1.0], "prev_p50": [1.0, 1.0],
                        "data_corte": pd.to_datetime([D1] * 2)})
    loc = pd.DataFrame({"nivel": ["segmento"], "realizado": [50.0], "prev_p50": [50.0],
                        "data_corte": pd.to_datetime([D2])})
    r = cs.comparar({"forecast_consumo": fab}, {"forecast_consumo": loc})
    assert {x["situacao"] for x in r} == {"outra rodada"}
    mesma = loc.assign(data_corte=pd.Timestamp(D1))
    assert any(x["situacao"] == "REVISAR" for x in cs.comparar({"forecast_consumo": fab}, {"forecast_consumo": mesma}))


def test_main_reprova_corte_divergente(tmp_path, capsys):
    pasta = _pasta(tmp_path, {})
    k = CONTRATOS["forecast_consumo"]
    # pasta sem contrato válido já reprova no G4; o que importa aqui é o relatório trazer os cortes
    _df(D1).to_parquet(pasta / "forecast_consumo.parquet", index=False)
    _df(D2).to_parquet(pasta / "backtest_metricas.parquet", index=False)
    assert cs.main(["--fabric", str(pasta), "--local", str(tmp_path / "x")]) == 1
    j = json.loads((pasta / "conferencia.json").read_text(encoding="utf-8"))
    assert j["cortes"]["problemas"] and k.nome


@pytest.mark.skipif("ALS_PASTA_DADOS" not in os.environ, reason="dados reais fora do git")
def test_rodada_real_0112_1949_acusa_backtest_de_01_11():
    pasta = Path(os.environ["ALS_PASTA_DADOS"]) / "resultados" / "resultados_0112_1949"
    if not pasta.exists():
        pytest.skip("rodada de 01/12 ausente")
    r = cs.conferir_cortes(pasta)
    assert any("backtest_metricas" in x and "01/11/2026" in x for x in r["problemas"])


def test_montar_nao_quebra_com_celulas_nao_hashaveis():
    """Fabric 02/12: célula do manifesto falhou; lista/dict/array nas células não podem derrubar o manifesto."""
    import pandas as pd

    from src.serving import manifesto as m
    df = pd.DataFrame({"data_corte": ["2026-12-01", "2026-12-01"], "lst": [[1, 2], [3]], "d": [{"a": 1}, None]})
    out = m.montar({"forecast_consumo": df, "x": pd.DataFrame({"data_corte": ["lixo"]})}, notebook="t",
                   data_leitura="não é data")
    assert out["data_corte"] == "2026-12-01" and out["tabelas"]["forecast_consumo"]["hash"]
    assert out["data_leitura"] is None and out["tabelas"]["x"]["data_corte"] is None
