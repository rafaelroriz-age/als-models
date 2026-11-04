"""Gera UM notebook autocontido (KPIs 1 e 2 em desenvolvimento) para importar pela interface do Fabric.

Junta als_50_pre_consultas + als_51_views_saida e embute o código de `src/` necessário (fecho transitivo dos
imports `src.*`), sem wheel e sem subir nada ao OneLake. Mesma barreira de escrita do fabric_deploy.
Uso: python scripts/fabric_bundle.py [--saida dist/fabric/als_kpi_completo.ipynb]
Depois: Fabric > Importar notebook > anexar o lakehouse > Executar tudo (ou colar as células no notebook do Caio).
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fabric_deploy import _celula, celulas_codigo  # noqa: E402
from fabric_guard import violacoes  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
NB50 = RAIZ / "notebooks/50_dev/als_50_pre_consultas.py"
NB51 = RAIZ / "notebooks/50_dev/als_51_views_saida.py"
PASTA = "/tmp/als_bundle"


def _modulo(nome: str) -> Path | None:
    base = RAIZ.joinpath(*nome.split("."))
    for c in (base.with_suffix(".py"), base / "__init__.py"):
        if c.exists():
            return c
    return None


def fecho(raizes: list[str]) -> dict[str, str]:
    """Módulos `src.*` alcançáveis (inclui __init__ dos pacotes), por caminho relativo -> código."""
    fila, vistos, arqs = list(raizes), set(), {}
    while fila:
        nome = fila.pop()
        if nome in vistos:
            continue
        vistos.add(nome)
        p = _modulo(nome)
        if p is None:
            continue
        arqs[p.relative_to(RAIZ).as_posix()] = p.read_text(encoding="utf-8")
        partes = nome.split(".")
        fila += [".".join(partes[:i]) for i in range(1, len(partes))]
        for no in ast.walk(ast.parse(arqs[p.relative_to(RAIZ).as_posix()])):
            if isinstance(no, ast.ImportFrom) and no.module and no.module.startswith("src") and not no.level:
                fila.append(no.module)
                fila += [f"{no.module}.{a.name}" for a in no.names]
            elif isinstance(no, ast.Import):
                fila += [a.name for a in no.names if a.name.startswith("src")]
    return arqs


def _codigo(py: Path) -> list[dict]:
    cels = celulas_codigo(py.read_text(encoding="utf-8"))
    return cels


def construir() -> dict:
    fontes = {**fecho(["src.pipeline.dev", "src.pipeline.fabric", "src.serving.contrato"])}
    for caminho, txt in fontes.items():
        achados = violacoes(txt)
        if achados:
            sys.exit(f"{caminho} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    for py in (NB50, NB51):
        achados = violacoes(py.read_text(encoding="utf-8"))
        if achados:
            sys.exit(f"{py.name} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    escrita = (f"# código de src/ embutido (sem wheel): {len(fontes)} arquivos\nimport sys\nfrom pathlib import Path\n"
               f"_B = Path('{PASTA}')\n_FONTES = {json.dumps(fontes, ensure_ascii=False)}\n"
               "for _rel, _txt in _FONTES.items():\n    _p = _B / _rel\n    _p.parent.mkdir(parents=True, exist_ok=True)\n"
               "    _p.write_text(_txt, encoding='utf-8')\nsys.path.insert(0, str(_B))\n"
               "import os\nos.chdir(str(_B))  # RAIZ = cwd nas células dos notebooks")
    c50, c51 = _codigo(NB50), _codigo(NB51)
    param50 = [c for c in c50 if c["metadata"].get("tags") == ["parameters"]]
    param51 = [c for c in c51 if c["metadata"].get("tags") == ["parameters"]]
    corpo50 = [c for c in c50 if c not in param50]
    corpo51 = [c for c in c51 if c not in param51]
    # a célula de parâmetros precisa vir antes do chdir; RAIZ nos corpos usa cwd -> pasta_dados(RAIZ) tem de achar o Files
    doc = ("# als_kpi_completo\n\nKPI 1 (consumo de amostras) e KPI 2 (vendas derivadas) em desenvolvimento, num notebook só: "
           "pré-consultas `v_als_*` em temp views, saídas do contrato em `Files/als_oilmodel/saida/` e revalidação G4/G5 "
           "(ex-als_50 + als_51). Autocontido: o código de `src/` vai embutido, sem wheel. Anexe o lakehouse e use "
           "*Executar tudo*. Nenhuma tabela permanente.")
    meta = {"language_info": {"name": "python"}, "kernel_info": {"name": "synapse_pyspark"},
            "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"}}
    cels = [_celula("markdown", doc), *param50, *param51, _celula("code", escrita),
            _celula("markdown", "## Etapa 1: pré-consultas e saídas (ex-als_50)"), *corpo50,
            _celula("markdown", "## Etapa 2: recarrega as saídas e revalida G4/G5 (ex-als_51)"), *corpo51]
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": meta, "cells": cels}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default=str(RAIZ / "dist/fabric/als_kpi_completo.ipynb"))
    a = ap.parse_args()
    nb = construir()
    s = Path(a.saida)
    s.parent.mkdir(parents=True, exist_ok=True)
    s.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{s} ({s.stat().st_size // 1024} KB, {len(nb['cells'])} células)")


if __name__ == "__main__":
    main()
