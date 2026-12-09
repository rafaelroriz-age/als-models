"""Gera o pacote para COLAR nos notebooks do Fabric pela interface (sem API, sem licença do dev).

Cenário (docs_fabric/17): quem cria os itens no Fabric é o Caio; o Rafael cola o código. Este script transforma os
notebooks de `notebooks/50_dev` em arquivos pequenos, um por célula, na ordem de colagem, e também em `.ipynb`
para importar de uma vez. Não chama nenhuma API, não precisa de login e passa pela mesma barreira de escrita.

Uso: python scripts/fabric_colar.py [--saida dist/colar] [--producao | --schema-gold NOME --gravar-gold] [--todos]
  padrão: só os 3 notebooks da operação (D38, docs_fabric/29): als_kpi_mensal, als_kpi_diario e als_kpi_backtest;
  --todos: também os notebooks antigos e de diagnóstico (als_kpi_completo, als_kpi_vendas, als_49, als_53 ...);
  --producao = --schema-gold ds_forecast --gravar-gold: grava esses valores na célula de parâmetros (a execução
  agendada usa a célula salva); sem a opção, os notebooks não gravam tabela.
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
           "CRM/ERP (T52) e, no fim, o diagnóstico de segmento (T49: campos candidatos do Zoho e do S360 entre os clientes sem "
           "segmento, concordância e cruzamento com laboratório e país). Grava JSON em `Files/als_oilmodel/saida/`. Não cria tabela "
           "(docs_fabric/27, docs_fabric/20 §4).")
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
    v1 = next((i for i, (_, _, _, t) in enumerate(linhas, 1) if t.startswith("Etapa V1")), None)
    if v1 and any(t.startswith("Etapa 1") for *_, t in linhas):
        manifesto += ["", f"**KPI 2 começa na célula {v1}.** Se o KPI 2 falhar depois de o KPI 1 gravar, rode de novo "
                          f"da célula {v1} em diante (na mesma sessão) ou o notebook inteiro: regravar o mesmo corte "
                          "substitui só as linhas dele."]
    par = next((_texto(c) for c in nb["cells"] if c["metadata"].get("tags") == ["parameters"]), "")
    vals = [ln.split("#")[0].strip() for ln in par.splitlines() if ln.startswith(("schema_gold", "gravar_gold"))]
    if vals:
        manifesto += ["", "Parâmetros de gravação na célula 01: " + "; ".join(f"`{v}`" for v in vals)]
    (pasta / "MANIFESTO.md").write_text("\n".join(manifesto) + "\n", encoding="utf-8")
    return linhas


SCHEMA_PRODUCAO = "ds_forecast"   # D38: schema da Gold no LakehouseOel
PRINCIPAIS = ("als_kpi_mensal", "als_kpi_diario", "als_kpi_backtest")


def parametros_producao(nb: dict, schema_gold: str | None, gravar: bool) -> dict:
    """Troca os valores padrão de `schema_gold` e `gravar_gold` na célula de parâmetros (a variável de ambiente
    continua podendo sobrescrever). Notebook sem esses parâmetros (backtest) fica igual."""
    if not schema_gold and not gravar:
        return nb
    if schema_gold:
        sys.path.insert(0, str(RAIZ))
        from src.serving.gold import validar_schema  # noqa: PLC0415
        validar_schema(schema_gold)
    cels = []
    for c in nb["cells"]:
        if c["metadata"].get("tags") == ["parameters"]:
            txt = _texto(c)
            if schema_gold:
                txt = txt.replace('os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")', f'os.environ.get("ALS_SCHEMA_GOLD", "{schema_gold}")')
            if gravar:
                txt = txt.replace('os.environ.get("ALS_GRAVAR_GOLD", "0")', 'os.environ.get("ALS_GRAVAR_GOLD", "1")')
            c = {**c, "source": txt}
        cels.append(c)
    return {**nb, "cells": cels}


def main(argv: list[str] | None = None) -> dict[str, list]:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", default=str(RAIZ / "dist/colar"))
    ap.add_argument("--todos", action="store_true", help="inclui os notebooks antigos e de diagnóstico")
    ap.add_argument("--producao", action="store_true", help=f"= --schema-gold {SCHEMA_PRODUCAO} --gravar-gold")
    ap.add_argument("--schema-gold", dest="schema_gold", help="valor padrão de schema_gold na célula de parâmetros")
    ap.add_argument("--gravar-gold", dest="gravar_gold", action="store_true", help="gravar_gold = \"1\" na célula")
    a = ap.parse_args(argv)
    schema = a.schema_gold or (SCHEMA_PRODUCAO if a.producao else None)
    gravar = a.gravar_gold or a.producao
    if gravar and not schema:
        sys.exit("--gravar-gold exige --schema-gold (ou use --producao)")
    destino = Path(a.saida)
    pacotes = {"als_kpi_mensal": fabric_bundle.construir_mensal, "als_kpi_diario": fabric_bundle.construir_diario,
               "als_kpi_backtest": fabric_bundle.construir_backtest}
    extras = {"als_49_diagnostico": _nb_diagnostico, "als_53_diagnostico_segmento_lab": _nb_paises,
              "als_kpi_completo": lambda: fabric_bundle.construir(dividir=True),
              "als_kpi_vendas": fabric_bundle.construir_vendas,
              "als_kpi_avaliacao_agente": fabric_bundle.construir_avaliacao_agente,
              "als_kpi_registro_cenario": fabric_bundle.construir_registro_cenario,
              "als_kpi_sem_primeiro_envio": fabric_bundle.construir_sem_primeiro_envio,
              "als_58_alinhamento_segmento": fabric_bundle.construir_alinhamento_segmento,
              "als_60_aderencia_hierarquica": fabric_bundle.construir_aderencia}
    if a.todos:
        pacotes.update(extras)
    else:   # pacote antigo esquecido na pasta confunde a colagem: só ficam os 3 da operação
        for nome in extras:
            shutil.rmtree(destino / nome, ignore_errors=True)
            (destino / f"{nome}.ipynb").unlink(missing_ok=True)
    res = {}
    for nome, construir in pacotes.items():
        res[nome] = escrever(nome, parametros_producao(construir(), schema, gravar), destino)
        print(f"{nome}: {len(res[nome])} células -> {destino / nome}")
    if schema:
        print(f"parâmetros: schema_gold = {schema!r}, gravar_gold = {'1' if gravar else '0'} (célula 01)")
    return res


if __name__ == "__main__":
    main()
