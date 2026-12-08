import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

# Planilhas de cliente ficam fora do git: em worktree, ALS_PASTA_PLANILHAS aponta para o checkout principal.
PASTA_PLANILHAS = Path(os.environ.get("ALS_PASTA_PLANILHAS", RAIZ))


def _planilha(padrao: str) -> Path:
    return next(PASTA_PLANILHAS.glob(padrao), PASTA_PLANILHAS / f"(ausente) {padrao}")


CALCULADORA_V8 = _planilha("Calculadora de amostras v8*.xlsx")
CALCULADORA_V9 = _planilha("Calculadora de amostras v9*.xlsx")
CALCULADORA = CALCULADORA_V9
FORECAST27 = RAIZ / "Forecast 27.xlsx"
CUSTOMER_STATUS = RAIZ / "Customer Status Novo_Geral_Novas Carteiras 2026.xlsx"


def exige(path: Path):
    return pytest.mark.skipif(not path.exists(), reason=f"planilha ausente: {path.name}")
