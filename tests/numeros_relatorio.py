"""T136: impressão numérica de um relatório HTML, para provar que a troca de texto não muda nenhum número.

Junta o que é dado (não texto): o bloco de totais (T96), os números do payload do executivo de consumo e do
`window.ALS_VENDAS`, os números dos gráficos estáticos (`data-plot`), as células numéricas das tabelas e os números
escritos no texto visível. Os textos e rótulos ficam de fora: são eles que a T136 reescreve.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))

import conferir_saida as cs  # noqa: E402
from src.serving import totais_relatorio  # noqa: E402

_NUM = re.compile(r"(?<![\w.,])[-+−]?\d[\d.]*(?:,\d+)?%?(?![\w])")


def folhas(obj, caminho: str = "") -> dict[str, float]:
    """Números de um JSON, com o caminho (chave/índice) de cada um. Textos ficam de fora."""
    out: dict[str, float] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(folhas(v, f"{caminho}/{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.update(folhas(v, f"{caminho}/{i}"))
    elif isinstance(obj, bool) or obj is None:
        pass
    elif isinstance(obj, (int, float)):
        out[caminho] = round(float(obj), 6)
    return out


def _figuras(h: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for pid, corpo in re.findall(r'<script type="application/json" data-plot="([^"]+)">(.*?)</script>', h, flags=re.S):
        d = json.loads(corpo.replace("<\\/", "</"))
        out.update(folhas(d.get("data"), pid))
    return out


def _tabelas(h: str) -> list[list[str]]:
    """Por tabela, as células que são só número (com %, sinal ou separador), na ordem."""
    return [[c for linha in linhas for c in linha if re.fullmatch(r"[-+−]?[\d.]+(,\d+)?\s*%?( p\.p\.)?", c)]
            for _, linhas in cs._tabelas(h)]


def numeros(h: str) -> dict:
    """Impressão numérica do HTML `h`."""
    return {"totais": totais_relatorio.ler(h) or {},
            "payload": folhas(cs._payload(h) or {}),
            "vendas": folhas(cs._dados_vendas(h) or {}),
            "figuras": _figuras(h),
            "tabelas": _tabelas(h),
            "texto": dict(sorted(Counter(_NUM.findall(cs._texto(h))).items()))}


def numeros_pasta(pasta: Path) -> dict[str, dict]:
    return {arq: numeros((Path(pasta) / arq).read_text(encoding="utf-8")) for arq in cs.RELATORIOS
            if (Path(pasta) / arq).exists()}
