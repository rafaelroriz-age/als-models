"""T136: os 4 relatórios em português claro, sem estrangeirismo e, nos executivos, sem jargão técnico.

- glossário único (`src/serving/glossario.py`) usado pelos 4 relatórios;
- `conferir_saida.py --html` ganha a checagem `estrangeirismo` (e `jargao` nos executivos), que reprova os HTML de
  01/12 (data/resultados/resultados_0112_1949, fora do git) e aprova os gerados pelo código atual;
- os números não mudam: a impressão numérica dos 4 HTML do caso sintético é a mesma de antes da T136
  (`tests/t136_numeros_antes.json`, gravada com o código anterior; regravar só com ALS_T136_GRAVAR=1).
"""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from tests.numeros_relatorio import numeros_pasta
from tests.test_qualidade_relatorios import consumo_atual, pasta_atual, tab_vendas  # noqa: F401  (fixtures)
from tests.test_relatorio_executivo import tabelas as tab_consumo  # noqa: F401  (fixture)
from tests.test_vendas import dados  # noqa: F401  (fixture)

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import conferir_saida as cs  # noqa: E402

ANTES = Path(__file__).with_name("t136_numeros_antes.json")
RODADA_0112 = Path(os.environ.get("ALS_PASTA_DADOS", RAIZ / "data")) / "resultados/resultados_0112_1949"


# ---------------------------------------------------------------- os números não mudam
def test_numeros_iguais_aos_de_antes_da_t136(pasta_atual):  # noqa: F811
    atual = numeros_pasta(pasta_atual)
    if os.environ.get("ALS_T136_GRAVAR") == "1":
        ANTES.write_text(json.dumps(atual, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    antes = json.loads(ANTES.read_text(encoding="utf-8"))
    assert set(atual) == set(antes) == set(cs.RELATORIOS)
    for arq in cs.RELATORIOS:
        a, b = antes[arq], json.loads(json.dumps(atual[arq], sort_keys=True))
        for parte in ("totais", "payload", "vendas", "figuras", "tabelas"):
            assert b[parte] == a[parte], (arq, parte)
        # texto: nenhum número novo; os que saíram são só os de sigla ou de termo trocado (ex.: "top 10")
        novos = set(b["texto"]) - set(a["texto"])
        assert not novos, (arq, sorted(novos))
