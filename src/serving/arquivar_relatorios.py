"""T157 (docs_fabric/29 §D.4): os 4 relatórios com data e hora de geração, para a cópia manual ao SharePoint.

Escolha: **os 4 nomes fixos continuam** (o link do SharePoint não muda) e ganham, ao lado, 4 cópias com o carimbo no
nome (`consumo_executivo_2026-12-09_0705.html`, hora de São Paulo). Nos dois jogos entram a data e a hora no `<title>`
e em `<meta name="als-gerado-em">`. As cópias carimbadas servem à conferência ("de quando é este arquivo?"); as de dias
anteriores são apagadas só depois de confirmar que as 4 novas foram gravadas e não estão vazias.
Pandas/Spark não entram: só `pathlib`, `re` e `datetime`.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.serving.totais_relatorio import ARQUIVOS, resolver  # noqa: F401  (resolver: reexportado)

FIXOS = tuple(a for par in ARQUIVOS.values() for a in par)
_TITULO = re.compile(r"<title>(.*?)</title>", re.S)
_SUFIXO = re.compile(r"\s*·\s*gerado em \d{2}/\d{2}/\d{4} \d{2}:\d{2}")
_META = re.compile(r'<meta name="als-gerado-em" content="[^"]*">')


def agora_sp() -> datetime:
    """Data e hora de São Paulo (sem fuso no objeto). Sem tzdata (Windows enxuto), usa UTC-3 fixo."""
    try:
        from zoneinfo import ZoneInfo   # noqa: PLC0415
        return datetime.now(ZoneInfo("America/Sao_Paulo")).replace(tzinfo=None)
    except Exception:  # noqa: BLE001
        return (datetime.now(timezone.utc) - timedelta(hours=3)).replace(tzinfo=None)


def carimbo(agora: datetime) -> str:
    return f"{agora:%Y-%m-%d_%H%M}"


def nome_carimbado(arq: str, agora: datetime) -> str:
    base, ext = arq.rsplit(".", 1)
    return f"{base}_{carimbo(agora)}.{ext}"


def _marcar(html: str, agora: datetime) -> str:
    """Põe "gerado em dd/mm/aaaa hh:mm" no <title> e a meta `als-gerado-em` (troca a anterior, não repete)."""
    texto = f"gerado em {agora:%d/%m/%Y %H:%M}"
    meta = f'<meta name="als-gerado-em" content="{agora:%Y-%m-%d %H:%M}">'
    html = _META.sub("", html)
    if _TITULO.search(html):
        html = _TITULO.sub(lambda m: f"<title>{_SUFIXO.sub('', m.group(1))} · {texto}</title>{meta}", html, count=1)
    else:
        html = meta + html
    return html


def arquivar_relatorios(pasta: str | Path, agora: datetime | None = None) -> list[Path]:
    """Grava os 4 HTML com carimbo no nome (e a marca no conteúdo dos 4 fixos) e limpa os carimbados antigos.
    Falta ou arquivo vazio nos 4 fixos: levanta erro antes de gravar e de apagar. Devolve as 4 cópias novas."""
    pasta = Path(pasta)
    agora = agora or agora_sp()
    conteudo: dict[str, str] = {}
    for a in FIXOS:
        f = pasta / a
        if not f.exists():
            raise FileNotFoundError(f"{a}: não existe em {pasta}; nada foi gravado nem apagado")
        h = f.read_text(encoding="utf-8")
        if not h.strip():
            raise ValueError(f"{a}: vazio; nada foi gravado nem apagado")
        conteudo[a] = _marcar(h, agora)
    novos: list[Path] = []
    for a, h in conteudo.items():
        (pasta / a).write_text(h, encoding="utf-8")
        n = pasta / nome_carimbado(a, agora)
        n.write_text(h, encoding="utf-8")
        novos.append(n)
    faltam = [n.name for n in novos if not n.exists() or n.stat().st_size == 0]
    if faltam:
        raise RuntimeError(f"cópias carimbadas não gravadas: {faltam}; antigas mantidas")
    dia = f"{agora:%Y-%m-%d}"
    for a in FIXOS:
        base, ext = a.rsplit(".", 1)
        for velho in pasta.glob(f"{base}_*.{ext}"):
            m = re.fullmatch(rf"{re.escape(base)}_(\d{{4}}-\d{{2}}-\d{{2}})_\d{{4}}\.{ext}", velho.name)
            if m and m.group(1) != dia:
                velho.unlink()
    return novos
