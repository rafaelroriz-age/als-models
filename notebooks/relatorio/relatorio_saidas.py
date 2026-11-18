"""Relatório das saídas para ver no próprio notebook (sem baixar nada do OneLake).

Lê os parquet de Files/als_oilmodel/saida/, mostra o resumo em tabelas e imprime um texto Markdown para copiar e
colar no Teams/e-mail. Grava só relatorio.md e relatorio.html na mesma pasta. Nenhuma tabela.
"""
# %%
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402

from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving import relatorio  # noqa: E402
from src.serving.contrato import CONTRATOS  # noqa: E402

_PASTA_REL = Path(globals().get("pasta") or (pasta_dados(RAIZ) / "saida"))
saidas_rel = {k.nome: pd.read_parquet(_PASTA_REL / k.arquivo) for k in CONTRATOS.values() if (_PASTA_REL / k.arquivo).exists()}
# extras fora do contrato: escolha do backtest, erro das previsões anteriores e completude do último mês
_EXTRAS = {"vencedores": _PASTA_REL / "backtest" / "vencedores.parquet",
           "cobertura_calibrada": _PASTA_REL / "backtest" / "cobertura_calibrada.parquet",
           "calibracao": _PASTA_REL / "backtest" / "calibracao.parquet",
           "erro_snapshots": _PASTA_REL / "erro_snapshots.parquet", "completude": _PASTA_REL / "completude.parquet"}
extras_rel = {k: pd.read_parquet(v) for k, v in _EXTRAS.items() if v.exists()}
res_rel = relatorio.checagens(saidas_rel, extras_rel.get("cobertura_calibrada"))
texto_rel = relatorio.markdown(saidas_rel, res_rel, extras=extras_rel)
html_rel = relatorio.html(saidas_rel, res_rel, extras=extras_rel)
(_PASTA_REL / "relatorio.md").write_text(texto_rel, encoding="utf-8")
(_PASTA_REL / "relatorio.html").write_text(html_rel, encoding="utf-8")
try:
    displayHTML(html_rel)  # noqa: F821  (existe no Fabric)
except NameError:
    pass
print("=" * 30, "COPIE DAQUI PARA O TEAMS/E-MAIL", "=" * 30)
print(texto_rel)
