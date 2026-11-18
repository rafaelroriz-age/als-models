"""Audita as tabelas exportadas do Fabric para a arquitetura medalhão (doc 23) e gera o pacote para o engenheiro
de dados: auditoria.html (página autônoma), auditoria.json (todas as checagens) e checagens.csv.

Roda 100% local, sem login. A saída fica em data/ (git-ignorado): os exemplos têm nomes de clientes (L8);
use --anonimizar para enviar fora da empresa. Código de saída 0 se nenhuma checagem G4 falhar.
Uso: python scripts/auditar_resultados.py [--pasta data/resultados] [--saida data/resultados/auditoria] [--anonimizar]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.serving.auditoria import anonimizar, auditar, resumo  # noqa: E402
from src.serving.auditoria_html import html  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pasta", type=Path, default=RAIZ / "data" / "resultados")
    ap.add_argument("--saida", type=Path, default=None, help="padrão: <pasta>/auditoria")
    ap.add_argument("--anonimizar", action="store_true", help="troca entidade_nome por hash nos exemplos")
    a = ap.parse_args(argv)
    saida = a.saida or a.pasta / "auditoria"
    aud = auditar(a.pasta)
    if a.anonimizar:
        aud = anonimizar(aud)
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "auditoria.json").write_text(json.dumps(aud, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    pd.DataFrame(aud["checagens"]).to_csv(saida / "checagens.csv", index=False, encoding="utf-8")
    (saida / "auditoria.html").write_text(html(aud), encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(resumo(aud).to_string())
    print(f"\n{'APROVADO' if aud['aprovado'] else 'REPROVADO'} (G4) · {saida / 'auditoria.html'}")
    return 0 if aud["aprovado"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
