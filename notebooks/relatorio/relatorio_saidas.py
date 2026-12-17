"""Relatórios das saídas: técnico (para ver no próprio notebook) e executivo (com filtros), sem baixar nada do OneLake.

Lê os parquet de Files/als_oilmodel/saida/ e grava, na mesma pasta, os dois relatórios finais no padrão ALS
(docs_fabric/13 D35): `relatorio_tecnico.html` (o relatório da rodada: G4, resumo, total mensal, segmentos, % Achieved,
alertas, cuidados e apêndice; aparece aqui embaixo) e `relatorio_executivo.html` (visual, com filtros por laboratório,
segmento, classe, porte, alerta, ação e cliente; abrir no navegador). Também grava `relatorio.md` e imprime o texto
para copiar no Teams/e-mail. Nenhuma tabela.
"""
# %%
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402

from src.pipeline.fabric import pasta_dados  # noqa: E402
from src.serving import relatorio, relatorio_executivo, relatorio_html, viz_als  # noqa: E402
from src.serving.contrato import CONTRATOS  # noqa: E402

_PASTA_REL = Path(globals().get("pasta") or (pasta_dados(RAIZ) / "saida"))
saidas_rel = {k.nome: pd.read_parquet(_PASTA_REL / k.arquivo) for k in CONTRATOS.values() if (_PASTA_REL / k.arquivo).exists()}
saidas_rel, _fora_rel = relatorio.da_rodada(saidas_rel)   # T105: sem o forecast_vendas da rodada anterior
# extras fora do contrato: escolha do backtest, erro das previsões anteriores e completude do último mês
_EXTRAS = {"vencedores": _PASTA_REL / "backtest" / "vencedores.parquet",
           "cobertura_calibrada": _PASTA_REL / "backtest" / "cobertura_calibrada.parquet",
           "calibracao": _PASTA_REL / "backtest" / "calibracao.parquet",
           "erro_snapshots": _PASTA_REL / "erro_snapshots.parquet", "completude": _PASTA_REL / "completude.parquet",
           "churn_progressivo": _PASTA_REL / "aderencia" / "churn_progressivo.parquet",   # T152 (als_60)
           **{_n: _PASTA_REL / "reuniao_validacao" / f"{_n}.parquet"   # T165: Etapa 2b do mensal
              for _n in ("unidades", "maquinas_reativar", "kpis_resultado")}}
extras_rel = {k: pd.read_parquet(v) for k, v in _EXTRAS.items() if v.exists()}
extras_rel["fora_da_rodada"] = _fora_rel
from src.serving import pendencias_cadastro as _pc  # noqa: E402

_pend_rel = _pc.ler(_PASTA_REL)   # T114: CSV gravado no als_51 (com o Zoho cru); sem ele, o relatório calcula
if _pend_rel is not None:
    extras_rel["pendencias_cadastro"] = _pend_rel   # T107: KPI 2 existe mesmo sem o forecast_vendas desta rodada
res_rel = relatorio.checagens(saidas_rel, extras_rel.get("cobertura_calibrada"))
texto_rel = relatorio.markdown(saidas_rel, res_rel, extras=extras_rel)
html_rel = relatorio.html(saidas_rel, res_rel, extras=extras_rel)
(_PASTA_REL / "relatorio.md").write_text(texto_rel, encoding="utf-8")
(_PASTA_REL / relatorio_html.ARQUIVO_HTML).write_text(html_rel, encoding="utf-8")
_exec = relatorio_executivo.gerar(_PASTA_REL / relatorio_executivo.ARQUIVO_HTML, tabelas=relatorio_executivo.de_saidas(
    {**saidas_rel, "calibracao": extras_rel.get("calibracao"), "completude": extras_rel.get("completude"),
     "cobertura_calibrada": extras_rel.get("cobertura_calibrada"),
     "churn_progressivo": extras_rel.get("churn_progressivo"),
     **{_n: extras_rel.get(_n) for _n in ("unidades", "maquinas_reativar", "kpis_resultado")}}))   # T128; T152; T165
# os 4 relatórios da entrega (D35) ficam juntos em saida/relatorios/ (o diário regrava os executivos)
_PASTA_4 = _PASTA_REL / "relatorios"
_PASTA_4.mkdir(parents=True, exist_ok=True)
(_PASTA_4 / "consumo_tecnico.html").write_text(html_rel, encoding="utf-8")
(_PASTA_4 / "consumo_executivo.html").write_text(_exec.read_text(encoding="utf-8"), encoding="utf-8")
try:
    displayHTML(viz_als.para_notebook(html_rel))  # noqa: F821  (existe no Fabric)
except NameError:
    pass
print(f"relatório técnico:   {_PASTA_REL / relatorio_html.ARQUIVO_HTML} ({len(html_rel) // 1024} KB)")
print("gráficos:", viz_als.origem_plotly())
print(f"relatório executivo: {_exec} ({_exec.stat().st_size // 1024} KB) · abrir no navegador (filtros e gráficos)")
print("=" * 30, "COPIE DAQUI PARA O TEAMS/E-MAIL", "=" * 30)
print(texto_rel)
