"""Copia as saídas do Fabric da pasta do OneLake File Explorer para data/saida/ (D62). Sem API e sem download manual.

A pasta do OneLake sincroniza nos dois sentidos: este script só lê dela, e nada deve ser gravado ou apagado lá.
Uso: python scripts/onelake_copiar.py                                  # tudo de Files/als_oilmodel/saida
     python scripts/onelake_copiar.py frequencia_real aderencia        # só essas subpastas ou arquivos
Outra máquina ou lakehouse: ALS_ONELAKE_SAIDA = caminho da pasta `saida` dentro do OneLake.
"""
from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

ORIGEM = Path(os.environ.get("ALS_ONELAKE_SAIDA") or Path.home() / "OneLake - Microsoft"
              / "O&L Global - Prod - DA/LakehouseOeL.Lakehouse/Files/als_oilmodel/saida")
DESTINO = Path(__file__).resolve().parents[1] / "data" / "saida"


def copiar(pedidos: list[str], origem: Path = ORIGEM, destino: Path = DESTINO) -> list[Path]:
    """Copia os arquivos pedidos (subpasta ou arquivo, relativos à origem; vazio = tudo). Devolve os relativos."""
    if not origem.is_dir():
        raise SystemExit(f"pasta não encontrada: {origem}\nAbra o OneLake File Explorer e entre com a conta da empresa.")
    base, copiados = origem.resolve(), []
    for pedido in pedidos or ["."]:
        alvo = (base / pedido).resolve()
        if alvo != base and base not in alvo.parents:
            raise SystemExit(f"caminho fora da saída: {pedido}")
        if not alvo.exists():
            raise SystemExit(f"não existe no OneLake: {pedido} (no Explorer: botão direito na pasta > Sync from OneLake)")
        for arq in [alvo] if alvo.is_file() else sorted(p for p in alvo.rglob("*") if p.is_file()):
            rel = arq.relative_to(base)
            (destino / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(arq, destino / rel)
            copiados.append(rel)
    return copiados


if __name__ == "__main__":
    for rel in copiar(sys.argv[1:]):
        print(f"{datetime.fromtimestamp((DESTINO / rel).stat().st_mtime):%d/%m %H:%M}  {rel.as_posix()}")
