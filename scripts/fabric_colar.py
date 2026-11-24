"""Gera o pacote para COLAR nos notebooks do Fabric pela interface (sem API, sem licença do dev).

Cenário (docs_fabric/17): quem cria os itens no Fabric é o Caio; o Rafael cola o código. Este script transforma os
notebooks de `notebooks/50_dev` em arquivos pequenos, um por célula, na ordem de colagem, e também em `.ipynb`
para importar de uma vez. Não chama nenhuma API, não precisa de login e passa pela mesma barreira de escrita.

Uso: python scripts/fabric_colar.py [--saida dist/colar]
Saída:
  dist/colar/<notebook>/NN_<tipo>.py   uma célula por arquivo (cole na ordem do nome)
  dist/colar/<notebook>/MANIFESTO.md   ordem, tamanho e o que cada célula faz
  dist/colar/<notebook>.ipynb          o mesmo notebook para Importar de uma vez
Passo a passo: docs_fabric/18_passo_a_passo_rafael.md
"""
from __future__ import annotations

import argparse
import ast
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fabric_bundle  # noqa: E402
from fabric_deploy import celulas_codigo  # noqa: E402
from fabric_guard import violacoes  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
DIAG = RAIZ / "notebooks/50_dev/als_49_diagnostico.py"
PAISES = RAIZ / "notebooks/50_dev/als_53_diagnostico_segmento_lab.py"


def _nb_autocontido(py: Path, doc: str) -> dict:
    """Notebook que não usa `src/`: um texto de abertura e as células do próprio .py, depois da barreira."""
    fonte = py.read_text(encoding="utf-8")
    achados = violacoes(fonte)
    if achados:
        sys.exit(f"{py.name} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    meta = {"language_info": {"name": "python"}, "kernel_info": {"name": "synapse_pyspark"},
            "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"}}
    cels = [fabric_bundle._celula("markdown", doc), *celulas_codigo(fonte)]
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": meta, "cells": cels}


def _nb_paises() -> dict:
    doc = ("# als_53_diagnostico_segmento_lab\n\nPor que só aparece o Brasil? Só leitura: laboratórios, funil por país e "
           "CRM/ERP. Grava um JSON em `Files/als_oilmodel/saida/`. Não cria tabela (docs_fabric/27).")
    return _nb_autocontido(PAISES, doc)


def _nb_diagnostico() -> dict:
    doc = ("# als_49_diagnostico\n\nRodar PRIMEIRO. Lê 5 tabelas de origem (LIMIT 5), confere bibliotecas e lakehouse "
           "anexado, varre o catálogo atrás de pedido/kit/frasco (T80) e grava arquivos pequenos em "
           "`Files/als_oilmodel/saida/`. Não cria tabela.")
    return _nb_autocontido(DIAG, doc)


def _texto(c: dict) -> str:
    return "".join(c["source"]) if isinstance(c["source"], list) else c["source"]


def _so_docstring(c: dict) -> bool:
    """Célula de código que é só a docstring do .py (o trecho antes do primeiro `# %%`): não serve para colar."""
    if c["cell_type"] != "code":
        return False
    try:
        corpo = ast.parse(_texto(c)).body
    except SyntaxError:
        return False
    return len(corpo) == 1 and isinstance(corpo[0], ast.Expr) and isinstance(getattr(corpo[0], "value", None), ast.Constant)


def limpar(nb: dict) -> dict:
    """Cópia do notebook sem as células que são só docstring."""
    return {**nb, "cells": [c for c in nb["cells"] if not _so_docstring(c)]}


def _titulo(c: dict, i: int) -> str:
    if c["metadata"].get("tags") == ["parameters"]:
        return "PARÂMETROS: edite os valores se precisar (marcar como 'Parameter cell' é opcional)"
    primeira = next((ln.strip() for ln in _texto(c).splitlines() if ln.strip()), "")
    if "_gravar(" in _texto(c):
        n = _texto(c).count("_gravar(") - (1 if "def _gravar" in _texto(c) else 0)
        return f"grava {n} arquivos de src/" + (" e prepara /tmp/als_bundle (rodar primeiro)" if "def _gravar" in _texto(c) else "")
    dicas = {"import sys": "Etapa 1: cria spark, LH, DESDE, CORTE (lê o lakehouse)", "# pré-consultas": "Etapa 1: lê as tabelas (toPandas) e cria `amostras`",
             "serie = dev": "Etapa 1: gera forecast/potencial/alertas e GRAVA a saída", "import json": "Etapa 2: recarrega a saída e revalida G4"}
    if primeira.startswith(("# Etapa B", "# Etapa V")):
        return primeira[2:72]
    if "relatorio.markdown(" in _texto(c):
        return "Etapa 3: relatórios técnico (na tela) e executivo (com filtros) + texto para o Teams/e-mail"
    for ini, dica in dicas.items():
        if primeira.startswith(ini):
            return dica
    return primeira[:70]


def escrever(nome: str, nb: dict, destino: Path) -> list[tuple[str, int, int, str]]:
    """Grava as células em `destino/nome/` e o .ipynb em `destino/`. Devolve (arquivo, linhas, bytes, o que faz)."""
    nb = limpar(nb)
    pasta = destino / nome
    if pasta.exists():
        shutil.rmtree(pasta)
    pasta.mkdir(parents=True)
    linhas = []
    codigo = [c for c in nb["cells"] if c["cell_type"] == "code"]   # texto (markdown) não é colado: só no .ipynb
    for i, c in enumerate(codigo, 1):
        txt = _texto(c)
        arq = f"{i:02d}_{'parametros' if c['metadata'].get('tags') == ['parameters'] else 'codigo'}.py"
        (pasta / arq).write_text(txt if txt.endswith("\n") else txt + "\n", encoding="utf-8", newline="\n")
        linhas.append((arq, txt.count("\n") + 1, len(txt.encode("utf-8")), _titulo(c, i)))
    (destino / f"{nome}.ipynb").write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    manifesto = [f"# Manifesto: {nome}", "",
                 "Crie **uma célula de código por arquivo** e cole **nesta ordem** (todas as células são de código; o texto de título não é necessário). Se preferir, importe o `.ipynb` irmão desta pasta.", "",
                 "| # | Arquivo | Linhas | KB | O que faz |", "|---|---|---|---|---|"]
    manifesto += [f"| {i} | `{a}` | {n} | {b / 1024:.1f} | {t} |" for i, (a, n, b, t) in enumerate(linhas, 1)]
    manifesto += ["", f"Total: {len(linhas)} células, {sum(b for _, _, b, _ in linhas) / 1024:.0f} KB. "
                      "Lakehouse padrão do notebook: `LakehouseOel` (anexar antes de executar)."]
    (pasta / "MANIFESTO.md").write_text("\n".join(manifesto) + "\n", encoding="utf-8")
    return linhas


def main(argv: list[str] | None = None) -> dict[str, list]:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", default=str(RAIZ / "dist/colar"))
    a = ap.parse_args(argv)
    destino = Path(a.saida)
    pacotes = {"als_49_diagnostico": _nb_diagnostico(), "als_53_diagnostico_segmento_lab": _nb_paises(),
               "als_kpi_completo": fabric_bundle.construir(dividir=True),
               "als_kpi_backtest": fabric_bundle.construir_backtest(),
               "als_kpi_avaliacao_agente": fabric_bundle.construir_avaliacao_agente(),
               "als_kpi_diario": fabric_bundle.construir_diario(), "als_kpi_vendas": fabric_bundle.construir_vendas(),
               "als_kpi_registro_cenario": fabric_bundle.construir_registro_cenario()}
    res = {}
    for nome, nb in pacotes.items():
        res[nome] = escrever(nome, nb, destino)
        print(f"{nome}: {len(res[nome])} células -> {destino / nome}")
    return res


if __name__ == "__main__":
    main()
