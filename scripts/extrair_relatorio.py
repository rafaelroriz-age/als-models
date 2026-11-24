"""Extrai só o relatório (saída do displayHTML da célula do relatório) de um notebook exportado como HTML.

No Fabric, "Exportar > HTML" baixa o notebook inteiro (código, logs e saídas). Este script pega apenas o bloco do
relatório (`<style>.alsr{...}</style><div class="alsr">...</div>`; no backtest, `.alsb`; vale o último do arquivo) e grava uma página HTML autônoma, pronta para
abrir no navegador ou anexar no e-mail.

Uso: python scripts/extrair_relatorio.py [entrada.html] [saida.html]
     (padrão: data/relatorio.html -> data/relatorio_limpo.html)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from src.serving import layout_als  # noqa: E402
_INICIO = re.compile(r"<style>\.(als[a-z])\{")  # alsr = relatório de saídas; alsb = relatório do backtest
_TAG = re.compile(r"<(/?)div\b[^>]*>", re.I)


def extrair(html: str) -> str:
    """Devolve o fragmento `<style>…</style><div class="alsr">…</div>` do relatório."""
    achados = list(_INICIO.finditer(html))
    if not achados:
        raise ValueError("Bloco do relatório (.alsr/.alsb) não encontrado: exporte o notebook depois de rodar a célula do relatório.")
    m0 = achados[-1]  # o relatório da última célula
    i, cls = m0.start(), m0.group(1)
    j = html.find(f'<div class="{cls}">', i)
    if j < 0:
        raise ValueError(f"Abertura <div class='{cls}'> não encontrada.")
    profundidade = 0
    for m in _TAG.finditer(html, j):
        profundidade += -1 if m.group(1) else 1
        if profundidade == 0:
            return html[i:m.end()]
    raise ValueError("Fechamento do <div class='alsr'> não encontrado.")


def pagina(fragmento: str) -> str:
    """Embrulha o fragmento do notebook no layout ALS (cabeçalho com logo, botão de PDF, capa de impressão)."""
    return layout_als.pagina("ALS OilModel · relatório", f'<section id="relatorio">{fragmento}</section>',
                             eyebrow="ALS OilModel · Fabric")


def main(argv: list[str] | None = None) -> Path:
    a = list(sys.argv[1:] if argv is None else argv)
    entrada = Path(a[0]) if a else RAIZ / "data" / "relatorio.html"
    saida = Path(a[1]) if len(a) > 1 else entrada.with_name(entrada.stem + "_limpo.html")
    saida.write_text(pagina(extrair(entrada.read_text(encoding="utf-8"))), encoding="utf-8")
    print(f"{saida} ({saida.stat().st_size / 1024:.0f} KB)")
    return saida


if __name__ == "__main__":
    main()
