import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import conferir_saida as cs  # noqa: E402

LOCAL = RAIZ / "data/serving"


def test_comparar_marca_revisar_acima_da_tolerancia():
    base = pd.DataFrame({"nivel": ["cliente", "cliente", "segmento"], "realizado": [10.0, 10.0, 20.0],
                         "prev_p50": [1.0, 1.0, 2.0]})
    maior = pd.concat([base, base.iloc[[0]]], ignore_index=True)
    r = {(x["tabela"], x["metrica"]): x for x in cs.comparar({"forecast_consumo": maior}, {"forecast_consumo": base}, 0.05)}
    assert r[("forecast_consumo", "linhas")]["situacao"] == "REVISAR"
    assert r[("forecast_consumo", "linhas[segmento]")]["situacao"] == "ok"
    assert cs.comparar({"forecast_consumo": base}, {}, 0.05)[0]["situacao"] == "sem referência"
    assert any(x["metrica"] == "presente no Fabric" for x in cs.comparar({}, {"alertas": base}))


def test_sem_saida_baixada_devolve_2(tmp_path, capsys):
    assert cs.main(["--fabric", str(tmp_path / "nao_existe")]) == 2


def test_referencia_local_confere_com_ela_mesma(tmp_path):
    if not (LOCAL / "forecast_consumo.parquet").exists():
        import pytest
        pytest.skip("data/serving ausente (fora do git)")
    # T91: a pasta data/serving não tem relatorios/; a única pendência aceitável é essa (a saída do Fabric tem os 4 HTML)
    assert cs.main(["--fabric", str(LOCAL), "--local", str(LOCAL)]) == 1
    import json
    rel = json.loads((LOCAL / "conferencia.json").read_text(encoding="utf-8"))["relatorios"]
    assert rel["problemas"] == ["pasta relatorios/ não baixada: os 4 HTML não foram conferidos"]
