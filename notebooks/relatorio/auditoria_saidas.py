"""Auditoria das saídas sobre os dados completos (T70): célula final do als_kpi_completo.

Lê todos os parquet de Files/als_oilmodel/saida/ e de saida/backtest/ sem limite de linhas, roda as checagens de
src/serving/auditoria.py (EXP, G4, G5, XT, DIAG, MED), mostra a página na tela e grava só saida/auditoria.html.
Nenhuma tabela. Com as tabelas inteiras, as checagens entre tabelas (XT) deixam de ser inconclusivas.
"""
# %%
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
sys.path.insert(0, str(RAIZ))

from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving import auditoria  # noqa: E402

_PASTA_AUD = Path(globals().get("pasta") or (pasta_dados(RAIZ) / "saida"))
aud, html_aud = auditoria.auditar_saida(_PASTA_AUD)
try:
    displayHTML(html_aud)  # noqa: F821  (existe no Fabric)
except NameError:
    pass
print(auditoria.resumo(aud).to_string())
print(f"{'APROVADO' if aud['aprovado'] else 'REPROVADO'} (G4) · {_PASTA_AUD / 'auditoria.html'}")
