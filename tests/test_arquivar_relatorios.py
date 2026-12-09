"""T157: relatórios com data e hora no nome, limpeza dos antigos só depois de gravar os 4 novos."""
from datetime import datetime

import pytest

from src.serving import arquivar_relatorios as ar
from src.serving import totais_relatorio

FIXOS = [a for par in totais_relatorio.ARQUIVOS.values() for a in par]
AGORA = datetime(2026, 12, 9, 7, 5)


def _pasta(tmp_path, conteudo="<html><head><title>Relatório</title></head><body>x</body></html>"):
    for a in FIXOS:
        (tmp_path / a).write_text(conteudo, encoding="utf-8")
    return tmp_path


def test_carimbo_e_nome(tmp_path):
    assert ar.carimbo(AGORA) == "2026-12-09_0705"
    assert ar.nome_carimbado("consumo_executivo.html", AGORA) == "consumo_executivo_2026-12-09_0705.html"


def test_grava_4_carimbados_e_mantem_fixos(tmp_path):
    p = _pasta(tmp_path)
    novos = ar.arquivar_relatorios(p, AGORA)
    assert sorted(f.name for f in novos) == sorted(ar.nome_carimbado(a, AGORA) for a in FIXOS)
    for a in FIXOS:
        assert (p / a).exists()                                  # nome fixo continua (link do SharePoint)
        assert (p / ar.nome_carimbado(a, AGORA)).stat().st_size > 0


def test_titulo_e_meta_com_data_e_hora(tmp_path):
    p = _pasta(tmp_path)
    ar.arquivar_relatorios(p, AGORA)
    for a in FIXOS:
        for f in (p / a, p / ar.nome_carimbado(a, AGORA)):
            h = f.read_text(encoding="utf-8")
            assert "gerado em 09/12/2026 07:05" in h.split("</title>")[0]
            assert 'name="als-gerado-em" content="2026-12-09 07:05"' in h
        # idempotente: rodar de novo no mesmo minuto não repete o texto
    ar.arquivar_relatorios(p, AGORA)
    assert (p / FIXOS[0]).read_text(encoding="utf-8").count("gerado em") == 1


def test_apaga_antigos_so_depois_dos_novos(tmp_path):
    p = _pasta(tmp_path)
    ant = datetime(2026, 12, 8, 7, 0)
    ar.arquivar_relatorios(p, ant)
    ar.arquivar_relatorios(p, AGORA)
    nomes = {f.name for f in p.glob("*.html")}
    assert not any("2026-12-08" in n for n in nomes)
    assert sum("2026-12-09" in n for n in nomes) == 4
    assert all(a in nomes for a in FIXOS)


def test_mantem_os_de_hoje(tmp_path):
    p = _pasta(tmp_path)
    ar.arquivar_relatorios(p, datetime(2026, 12, 9, 6, 0))
    ar.arquivar_relatorios(p, AGORA)
    assert sum("2026-12-09_0600" in f.name for f in p.glob("*.html")) == 4
    assert sum("2026-12-09_0705" in f.name for f in p.glob("*.html")) == 4


def test_falta_um_fixo_nao_grava_nem_apaga(tmp_path):
    p = _pasta(tmp_path)
    ar.arquivar_relatorios(p, datetime(2026, 12, 8, 7, 0))
    (p / "vendas_tecnico.html").unlink()
    with pytest.raises(FileNotFoundError):
        ar.arquivar_relatorios(p, AGORA)
    nomes = {f.name for f in p.glob("*.html")}
    assert sum("2026-12-08" in n for n in nomes) == 4           # antigos preservados
    assert not any("2026-12-09" in n for n in nomes)


def test_arquivo_vazio_mantem_antigos(tmp_path):
    p = _pasta(tmp_path)
    ar.arquivar_relatorios(p, datetime(2026, 12, 8, 7, 0))
    (p / "vendas_executivo.html").write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        ar.arquivar_relatorios(p, AGORA)
    assert sum("2026-12-08" in f.name for f in p.glob("*.html")) == 4


def test_nao_apaga_outros_arquivos(tmp_path):
    p = _pasta(tmp_path)
    (p / "outro_2026-12-01_0700.html").write_text("x", encoding="utf-8")
    (p / "nota.txt").write_text("x", encoding="utf-8")
    ar.arquivar_relatorios(p, AGORA)
    assert (p / "outro_2026-12-01_0700.html").exists() and (p / "nota.txt").exists()


def test_hora_de_sao_paulo():
    d = ar.agora_sp()
    assert d.tzinfo is None


def test_resolver_prefere_fixo_e_cai_no_carimbado(tmp_path):
    p = _pasta(tmp_path)
    ar.arquivar_relatorios(p, datetime(2026, 12, 8, 7, 0))
    ar.arquivar_relatorios(p, AGORA)
    assert ar.resolver(p, "consumo_tecnico.html").name == "consumo_tecnico.html"
    (p / "consumo_tecnico.html").unlink()
    assert ar.resolver(p, "consumo_tecnico.html").name == "consumo_tecnico_2026-12-09_0705.html"
    assert ar.resolver(p, "inexistente.html") is None


def test_totais_aceita_so_carimbados(tmp_path):
    p = _pasta(tmp_path)
    ar.arquivar_relatorios(p, AGORA)
    for a in FIXOS:
        (p / a).unlink()
    probs = totais_relatorio.conferir(p)
    assert not any("não existe" in x for x in probs)
