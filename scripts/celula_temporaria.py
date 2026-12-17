"""Gera UMA célula autocontida para rodar uma análise avulsa no Fabric pela célula temporária (D64).

A célula traz o código de `src/` necessário (fecho dos imports do notebook, como o `fabric_bundle`), compactado
(zlib + base64), grava em /tmp/als_bundle e executa o corpo do notebook `notebooks/50_dev/<nb>.py` com os parâmetros
informados. Mesma barreira de escrita do `fabric_guard`. Não fala com o Fabric: só gera o texto (e copia para a área
de transferência com --clipboard). No Fabric: "+ Add cell" no fim do `als_kpi_backtest`, Ctrl+V, Ctrl+Enter só nela,
depois apagar a célula (o item volta a 45 células).

Uso:
    python scripts/celula_temporaria.py notebooks/50_dev/als_61_unidades.py [--param nome=valor ...] [--clipboard]
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fabric_bundle import PASTA, fecho  # noqa: E402
from fabric_guard import violacoes  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
_RX_PARAM = re.compile(r"^(?P<nome>[A-Za-z_][A-Za-z0-9_]*)\s*=", re.M)


def com_parametros(corpo: str, params: dict[str, str]) -> str:
    """Troca a linha `nome = ...` da célula de parâmetros pelo literal informado (string Python)."""
    for nome, valor in params.items():
        rx = re.compile(rf"^{re.escape(nome)}\s*=.*$", re.M)
        if not rx.search(corpo):
            raise SystemExit(f"parâmetro {nome!r} não existe no notebook")
        corpo = rx.sub(lambda _m, n=nome, v=valor: f"{n} = {v!r}", corpo, count=1)
    return corpo


def montar(nb_py: Path, params: dict[str, str] | None = None) -> str:
    corpo = com_parametros(nb_py.read_text(encoding="utf-8"), params or {})
    fontes = fecho([], (nb_py,))
    for nome, txt in [*fontes.items(), (nb_py.name, corpo)]:
        achados = violacoes(txt)
        if achados:
            raise SystemExit(f"{nome} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    pacote = base64.b64encode(zlib.compress(json.dumps(fontes).encode("utf-8"), 9)).decode()
    corpo_b64 = base64.b64encode(zlib.compress(corpo.encode("utf-8"), 9)).decode()
    return "\n".join([
        f"# celula temporaria ({nb_py.stem}): so leitura + arquivos em saida/; APAGAR depois de rodar (D64)",
        "import base64, json, os, sys, zlib",
        "from pathlib import Path",
        f"_B = Path('{PASTA}')",
        f"_F = json.loads(zlib.decompress(base64.b64decode('{pacote}')).decode())",
        "for _r, _t in _F.items():",
        "    _p = _B / _r; _p.parent.mkdir(parents=True, exist_ok=True); _p.write_text(_t, encoding='utf-8')",
        "sys.path.insert(0, str(_B)); os.chdir(str(_B))",
        f"_C = zlib.decompress(base64.b64decode('{corpo_b64}')).decode()",
        f"exec(compile(_C, '{nb_py.name}', 'exec'))",
        "",
    ])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("notebook")
    ap.add_argument("--param", action="append", default=[], help="nome=valor (string)")
    ap.add_argument("--clipboard", action="store_true")
    ap.add_argument("--saida", default="")
    a = ap.parse_args()
    nb = Path(a.notebook)
    params = dict(p.split("=", 1) for p in a.param)
    txt = montar(nb if nb.is_absolute() else RAIZ / nb, params)
    saida = Path(a.saida) if a.saida else RAIZ / "dist" / "colar" / f"{nb.stem}_celula.py"
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(txt, encoding="utf-8")
    print(f"{saida} ({len(txt) // 1024} KB)")
    if a.clipboard:
        ps = shutil.which("powershell") or r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
        subprocess.run([ps, "-NoProfile", "-Command",
                        f"Set-Clipboard -Value ([IO.File]::ReadAllText('{saida}'))"], check=True)
        print("copiado para a área de transferência (conferir a 1ª linha antes de rodar)")


if __name__ == "__main__":
    main()
