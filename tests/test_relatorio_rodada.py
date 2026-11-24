"""scripts/relatorio_rodada.py: gera os dois relatórios a partir da pasta baixada do Fabric.

Roda sobre data/resultados/ quando existe (máquina do Rafael); no CI, sem dados, testa só a formatação.
"""
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import relatorio_rodada as rr  # noqa: E402

PASTA = RAIZ / "data" / "resultados"


def test_formatacao_pt_br():
    assert rr.mil(239_600) == "239,6 mil"
    assert rr.mil(1_010_000) == "1,01 mi"
    assert rr.pct(0.123, sinal=True) == "+12,3%"
    assert rr.n(15299) == "15.299"


@pytest.mark.skipif(not (PASTA / "relatorio_limpo.html").exists(), reason="sem resultados do Fabric baixados")
def test_gera_os_dois_relatorios(tmp_path):
    arquivos = rr.main([str(PASTA), str(tmp_path)])
    tec, exe = (p.read_text(encoding="utf-8") for p in arquivos)
    for chave in ("239,6 mil", "14,4%", "46,7%", "137/138"):
        assert chave in tec
    assert "239,6 mil" in exe and "89%" in exe
    texto = re.sub(r"data:image/[a-z]+;base64,[A-Za-z0-9+/=]+", "", exe)   # o logo embutido não é texto
    for sigla in ("WAPE", "p10", "G3", "G4", "sem_segmento"):
        assert sigla not in texto, sigla
    d = rr.carregar(PASTA)
    real = d["serie"]["realizado"].dropna()
    assert 850e3 < real.tail(12).sum() < 950e3  # bate com os 899,5 mil do relatório
