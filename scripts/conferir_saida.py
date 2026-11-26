"""Confere a saída baixada do Fabric (Files/als_oilmodel/saida/ -> data/saida/) contra o contrato e a saída local.

Roda 100% local, sem login. O que confere:
  1. Contrato G4 (colunas, tipos, chaves únicas, p10<=p50<=p90) via src/serving/contrato.py;
  2. contagem de linhas por tabela e por nível, Σ realizado e Σ prev_p50 do Fabric contra a referência local
     (padrão data/serving, gerada pelo mesmo pipeline de dev sobre a tabela-base da T14).
Diferença pequena é esperada (o Fabric lê o dado vivo, a referência é de uma extração anterior); acima de --tol
(5% por padrão) o relatório marca REVISAR.
  3. Os 4 relatórios finais em `relatorios/` (T96, docs_fabric/29 §H.2): existem, executivo e técnico de cada KPI têm
     o mesmo corte e o mesmo total previsto, e os totais batem com os parquets (`forecast_consumo`, `forecast_vendas`).
A aprovação (código de saída 0) exige o contrato G4 e, se a pasta `relatorios/` existir, os 4 relatórios conferidos.
Uso: python scripts/conferir_saida.py [--fabric data/saida] [--local data/serving] [--tol 0.05]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.serving import totais_relatorio  # noqa: E402
from src.serving.contrato import CONTRATOS, aprovado, validar_todas  # noqa: E402


AUSENTES_NA_DEV = ("forecast_vendas", "backtest_metricas", "mix_laboratorio")


def carregar(pasta: Path) -> dict[str, pd.DataFrame]:
    return {k.nome: pd.read_parquet(pasta / k.arquivo) for k in CONTRATOS.values() if (pasta / k.arquivo).exists()}


def _rel(a: float, b: float) -> float | None:
    return None if not b else (a - b) / abs(b)


def comparar(fab: dict[str, pd.DataFrame], loc: dict[str, pd.DataFrame], tol: float = 0.05) -> list[dict]:
    """Uma linha por métrica: tabela, métrica, valor no Fabric, valor local, diferença relativa, situação."""
    linhas = []

    def add(tabela, metrica, a, b):
        d = _rel(float(a), float(b)) if b is not None else None
        sit = "sem referência" if d is None and b is None else ("REVISAR" if d is None or abs(d) > tol else "ok")
        linhas.append({"tabela": tabela, "metrica": metrica, "fabric": float(a), "local": None if b is None else float(b),
                       "dif_rel": d, "situacao": sit})

    for nome, df in fab.items():
        ref = loc.get(nome)
        add(nome, "linhas", len(df), None if ref is None else len(ref))
        if "nivel" in df:
            for nv, g in df.groupby("nivel"):
                r = None if ref is None else ref[ref["nivel"] == nv]
                add(nome, f"linhas[{nv}]", len(g), None if r is None else len(r))
        for col in ("realizado", "prev_p50"):
            if col in df:
                add(nome, f"soma {col}", df[col].sum(), None if ref is None else ref[col].sum())
    for nome in loc:
        if nome not in fab:
            linhas.append({"tabela": nome, "metrica": "presente no Fabric", "fabric": 0.0, "local": 1.0,
                           "dif_rel": -1.0, "situacao": "REVISAR"})
    return linhas


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fabric", default=str(RAIZ / "data/saida"))
    ap.add_argument("--local", default=str(RAIZ / "data/serving"))
    ap.add_argument("--tol", type=float, default=0.05)
    a = ap.parse_args(argv)
    pf, pl = Path(a.fabric), Path(a.local)
    fab = carregar(pf) if pf.exists() else {}
    if not fab:
        print(f"nenhum parquet do contrato em {pf}: baixe Files/als_oilmodel/saida/ (docs_fabric/18, passo 7)")
        return 2
    loc = carregar(pl) if pl.exists() else {}
    _cob = pf / "backtest" / "cobertura_calibrada.parquet"   # G5 lê a cobertura calibrada do adotado (T66)
    res = validar_todas(fab, pd.read_parquet(_cob) if _cob.exists() else None)
    # versão dev: forecast_vendas e backtest_metricas não são gerados (docs_fabric/09 §6); só a ausência delas é esperada
    res = [r for r in res if not (r["checagem"] == "saida_presente" and r["alvo"] in AUSENTES_NA_DEV)]
    g4 = aprovado(res)
    falhas = [r for r in res if not r["ok"]]
    cmp_ = comparar(fab, loc, a.tol)
    print(f"G4 {'APROVADO' if g4 else 'REPROVADO'}: {len(res) - len(falhas)}/{len(res)} checagens ok")
    for r in falhas[:15]:
        print("  falha:", {k: r[k] for k in ("gate", "checagem", "alvo", "detalhe") if k in r})
    print(f"\n{'tabela':<18}{'métrica':<26}{'Fabric':>16}{'local':>16}{'dif':>9}  situação")
    for c in cmp_:
        d = "" if c["dif_rel"] is None else f"{c['dif_rel']:+.1%}"
        lo = "" if c["local"] is None else f"{c['local']:,.0f}"
        print(f"{c['tabela']:<18}{c['metrica']:<26}{c['fabric']:>16,.0f}{lo:>16}{d:>9}  {c['situacao']}")
    rel = conferir_relatorios(pf)
    (pf / "conferencia.json").write_text(json.dumps({"g4_aprovado": g4, "falhas": falhas, "comparacao": cmp_,
                                                     "relatorios": rel}, indent=2, ensure_ascii=False, default=str),
                                         encoding="utf-8")
    print(f"\nrelatório: {pf / 'conferencia.json'}")
    return 0 if g4 and not (rel and rel["problemas"]) else 1


def conferir_relatorios(pasta: Path) -> dict | None:
    """T96: os 4 HTML de `relatorios/` contra eles mesmos (executivo × técnico) e contra os parquets da pasta."""
    rp = pasta / "relatorios"
    if not rp.exists():
        print("\nrelatórios: pasta relatorios/ não baixada (não conferidos)")
        return None
    esperado = totais_relatorio.esperado_pasta(pasta)
    problemas = totais_relatorio.conferir(rp, esperado)
    print(f"\nrelatórios: {'OK' if not problemas else 'REVISAR'} (esperado dos parquets: {esperado})")
    for p in problemas:
        print("  -", p)
    return {"esperado": esperado, "problemas": problemas}


if __name__ == "__main__":
    sys.exit(main())
