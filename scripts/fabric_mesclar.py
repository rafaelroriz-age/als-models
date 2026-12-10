"""Monta o notebook completo para substituir, de uma vez, o notebook que já existe no Fabric (sem API).

Pega as células do pacote de colagem (`dist/colar/<nb>.ipynb`, gerado por `fabric_colar.py`) e os metadados do
notebook do Fabric (lakehouse padrão, warehouses, sessão), lidos da cópia que a extensão do VS Code já baixou:
- `.vfscache/<workspace>/Notebooks/<nb>/<nb>.ipynb` (aberto pelo explorador remoto, `fdefs:/Workspaces/...`);
- `<guid-do-workspace>/SynapseNotebook/<id>/<nb>/<nb>.ipynb` (pasta local, *Download Notebook*).
Assim o lakehouse anexado e a referência das pipelines continuam os mesmos: só o conteúdo muda.

Uso: python scripts/fabric_mesclar.py [als_kpi_diario als_kpi_mensal ...] [--local] [--clipboard NB]
  sem nomes: os 3 da operação (D38);
  qualquer notebook do `fabric_colar.py --todos` (ex.: als_kpi_frequencia_real): se o pacote não estiver em
  dist/colar, é montado na hora com os parâmetros de produção (schema_gold = ds_forecast, gravar_gold = 1);
  --em ALVO: usa os metadados (lakehouse) do notebook ALVO que já existe no Fabric, para colar o conteúdo dentro
    dele (sem item novo). Ex.: aderência rodada por um momento no item als_kpi_backtest; depois, recolar o backtest;
  --local: grava também por cima da cópia da pasta local da extensão (se existir) para usar *Publish Notebook*;
  --clipboard NB: põe o JSON do notebook NB na área de transferência (colar no editor de texto do fdefs: e salvar).
Saída: dist/fabric/<nb>.ipynb. Quem publica é a pessoa, pela extensão; este script não fala com o Fabric.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fabric_guard import violacoes  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
WORKSPACE = "O&L Global - Prod - DA"
WORKSPACE_ID = "8b09f0ab-e3de-4ce6-9089-03fee03f5a85"
PADRAO = ["als_kpi_mensal", "als_kpi_diario", "als_kpi_backtest"]
POWERSHELL = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe")
CELULA_META = {"microsoft": {"language": "python", "language_group": "synapse_pyspark"}}


def _texto(c: dict) -> str:
    return "".join(c["source"]) if isinstance(c["source"], list) else c["source"]


def copias_fabric(nb: str, raiz: Path = RAIZ) -> list[Path]:
    """Cópias que a extensão baixou deste notebook (explorador remoto e pasta local)."""
    achados = [raiz / ".vfscache" / WORKSPACE / "Notebooks" / nb / f"{nb}.ipynb"]
    achados += sorted((raiz / WORKSPACE_ID / "SynapseNotebook").glob(f"*/{nb}/{nb}.ipynb"))
    return [p for p in achados if p.exists()]


def mesclar(pacote: dict, referencia: dict | None) -> dict:
    """Células do pacote com os metadados do notebook do Fabric; sem saídas nem estado de execução."""
    meta = dict(referencia["metadata"]) if referencia else dict(pacote["metadata"])
    cels = []
    for c in pacote["cells"]:
        novo = {"cell_type": c["cell_type"], "source": c["source"], "metadata": {}}
        if c["cell_type"] == "code":
            novo["metadata"] = {**CELULA_META, **({"tags": c["metadata"]["tags"]} if c.get("metadata", {}).get("tags") else {})}
            novo["outputs"], novo["execution_count"] = [], None
        cels.append(novo)
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": meta, "cells": cels}


def montar_pacote(nb: str, destino: Path) -> None:
    """Gera dist/colar/<nb> como `fabric_colar.py --producao --todos` faria, só para este notebook."""
    import fabric_colar  # noqa: PLC0415 (carrega src/ só quando precisa)
    pacotes, extras = fabric_colar.construtores()
    todos = {**pacotes, **extras}
    if nb not in todos:
        sys.exit(f"notebook desconhecido: {nb}. Disponíveis: {', '.join(todos)}")
    pac = fabric_colar.parametros_producao(todos[nb](), fabric_colar.SCHEMA_PRODUCAO, True)
    fabric_colar.escrever(nb, pac, destino)
    print(f"{nb}: pacote montado em {destino / nb} (parâmetros de produção)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("notebooks", nargs="*", default=PADRAO)
    ap.add_argument("--em", help="notebook do Fabric que recebe o conteúdo (metadados e pasta local dele)")
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--clipboard")
    a = ap.parse_args()
    saida = RAIZ / "dist" / "fabric"
    saida.mkdir(parents=True, exist_ok=True)
    for nb in a.notebooks:
        origem = RAIZ / "dist" / "colar" / f"{nb}.ipynb"
        if not origem.exists():
            montar_pacote(nb, origem.parent)
        pacote = json.loads(origem.read_text(encoding="utf-8"))
        achados = violacoes("\n".join(_texto(c) for c in pacote["cells"] if c["cell_type"] == "code"))
        if achados:
            sys.exit(f"{nb} bloqueado pela barreira do Fabric ({', '.join(achados)})")
        copias = copias_fabric(a.em or nb)
        ref = json.loads(copias[0].read_text(encoding="utf-8")) if copias else None
        novo = json.dumps(mesclar(pacote, ref), ensure_ascii=False, indent=1) + "\n"
        destino = saida / f"{nb}.ipynb"
        destino.write_text(novo, encoding="utf-8")
        n = sum(c["cell_type"] == "code" for c in pacote["cells"])
        lh = (ref or {}).get("metadata", {}).get("dependencies", {}).get("lakehouse", {}).get("default_lakehouse_name")
        print(f"{nb}: {n} células de código, lakehouse {lh or 'NÃO ENCONTRADO (anexe no Fabric)'} -> {destino}")
        if a.em and a.em != nb:
            print(f"  ATENÇÃO: cole dentro do item {a.em}. Antes do próximo dia 1 (pipeline als_pl_mensal), recole o "
                  f"original: python scripts/fabric_mesclar.py {a.em} --clipboard {a.em}")
        if a.local:
            for p in copias:
                if WORKSPACE_ID in p.parts:
                    shutil.copy2(p, p.with_suffix(".ipynb.bak"))
                    p.write_text(novo, encoding="utf-8")
                    print(f"  pasta local atualizada (backup .bak): {p}  -> clique em Publish Notebook")
            if not any(WORKSPACE_ID in p.parts for p in copias):
                print("  sem pasta local: na extensão, botão direito no notebook > Download Notebook, e rode de novo")
        if a.clipboard == nb:
            subprocess.run([POWERSHELL, "-NoProfile", "-Command",
                            f"Get-Content -Raw -Encoding UTF8 -LiteralPath '{destino}' | Set-Clipboard"], check=True)
            print(f"  JSON de {nb} copiado para a área de transferência")


if __name__ == "__main__":
    main()
