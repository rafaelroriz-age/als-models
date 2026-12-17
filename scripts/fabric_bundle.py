"""Gera UM notebook autocontido (KPIs 1 e 2 em desenvolvimento) para importar pela interface do Fabric.

Junta als_50_pre_consultas + als_51_views_saida (+ relatório e auditoria das saídas) e embute o código de `src/` necessário (fecho transitivo dos
imports `src.*`), sem wheel e sem subir nada ao OneLake. Mesma barreira de escrita do fabric_deploy.
Uso: python scripts/fabric_bundle.py [--saida dist/fabric/als_kpi_completo.ipynb]
Depois: Fabric > Importar notebook > anexar o lakehouse > Executar tudo (ou colar as células no notebook do Caio).
"""
from __future__ import annotations

import argparse
import ast
import base64
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fabric_deploy import _celula, celulas_codigo  # noqa: E402
from fabric_guard import violacoes  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
NB50 = RAIZ / "notebooks/50_dev/als_50_pre_consultas.py"
NB51 = RAIZ / "notebooks/50_dev/als_51_views_saida.py"
NB52 = RAIZ / "notebooks/relatorio/relatorio_saidas.py"
NB_BT = RAIZ / "notebooks/50_dev/als_52_backtest.py"
NB_G6 = RAIZ / "notebooks/50_dev/als_57_avaliacao_agente.py"
NB_REG = RAIZ / "notebooks/50_dev/als_55_registro_modelo.py"
NB_DIARIO = RAIZ / "notebooks/50_dev/als_56_diario.py"
FONTES_DIARIO = ["src.pipeline.acompanhamento", "src.pipeline.dev", "src.pipeline.fabric", "src.serving.contrato",
                 "src.serving.gold", "src.serving.relatorio_executivo", "src.serving.relatorio_vendas",
                 "src.serving.leitor_gold", "src.serving.medidas", "src.serving.verificar_gold", "src.pipeline.vendas"]
NB53 = RAIZ / "notebooks/relatorio/auditoria_saidas.py"
NB_VENDAS = RAIZ / "notebooks/50_dev/als_54_kpi_vendas.py"
NB_SPE = RAIZ / "notebooks/50_dev/als_59_sem_primeiro_envio.py"
NB_SEGMENTO = RAIZ / "notebooks/50_dev/als_58_alinhamento_segmento.py"
NB_ADERENCIA = RAIZ / "notebooks/50_dev/als_60_aderencia_hierarquica.py"
NB_FREQ = RAIZ / "notebooks/50_dev/als_60_frequencia_real.py"
NB_REUNIAO = RAIZ / "notebooks/50_dev/als_61_reuniao_validacao.py"   # T165: entra no mensal (Etapa 2b)
PASTA = "/tmp/als_bundle"


def _modulo(nome: str) -> Path | None:
    base = RAIZ.joinpath(*nome.split("."))
    for c in (base.with_suffix(".py"), base / "__init__.py"):
        if c.exists():
            return c
    return None


LOGO = RAIZ / "data" / "assets" / "logo_als.png"   # fora do git (repo público); vai embutido no pacote de colagem


def _com_logo(txt: str) -> str:
    """Troca o marcador do logo do layout ALS pelo PNG local em base64 (sem o arquivo, o relatório mostra "ALS")."""
    marca = 'LOGO_PNG_B64 = "__LOGO__"'
    if marca not in txt or not LOGO.exists():
        return txt
    return txt.replace(marca, f'LOGO_PNG_B64 = "{base64.b64encode(LOGO.read_bytes()).decode()}"')


def imports_src(txt: str) -> list[str]:
    """Módulos `src.*` importados por um código (`from src.x import y` também lista `src.x.y`, que pode ser módulo)."""
    out: list[str] = []
    for no in ast.walk(ast.parse(txt)):
        if isinstance(no, ast.ImportFrom) and no.module and no.module.startswith("src") and not no.level:
            out += [no.module, *(f"{no.module}.{a.name}" for a in no.names)]
        elif isinstance(no, ast.Import):
            out += [a.name for a in no.names if a.name.startswith("src")]
    return out


def fecho(raizes: list[str], notebooks: tuple[Path, ...] = ()) -> dict[str, str]:
    """Módulos `src.*` alcançáveis (inclui __init__ dos pacotes), por caminho relativo -> código. `notebooks`: os
    imports `src.*` das células também entram (02/12: o `manifesto` do als_51 ficou fora do pacote e a célula falhou
    no Fabric com ModuleNotFoundError)."""
    raizes = list(raizes) + [m for py in notebooks for m in imports_src(py.read_text(encoding="utf-8"))]
    fila, vistos, arqs = list(raizes), set(), {}
    while fila:
        nome = fila.pop()
        if nome in vistos:
            continue
        vistos.add(nome)
        p = _modulo(nome)
        if p is None:
            continue
        arqs[p.relative_to(RAIZ).as_posix()] = _com_logo(p.read_text(encoding="utf-8"))
        partes = nome.split(".")
        fila += [".".join(partes[:i]) for i in range(1, len(partes))]
        fila += imports_src(arqs[p.relative_to(RAIZ).as_posix()])
    return arqs


def _codigo(py: Path) -> list[dict]:
    cels = celulas_codigo(py.read_text(encoding="utf-8"))
    return cels


def _literal(txt: str) -> str:
    """Literal Python do texto: string crua legível quando seguro (cola melhor no editor), JSON caso contrário."""
    aspas = "'" * 3
    if aspas not in txt and not txt.endswith("\\") and "\r" not in txt:
        return "r" + aspas + txt + aspas
    return json.dumps(txt, ensure_ascii=False)


LIMITE_CELULA = 22_000  # caracteres por célula de fontes: poucas células para colar, nenhuma gigante


def _partes(txt: str, limite: int = LIMITE_CELULA - 2_000) -> list[str]:
    """Texto em pedaços de até `limite` caracteres, cortando só em fim de linha (concatenar devolve o original)."""
    if len(txt) <= limite:
        return [txt]
    partes, atual = [], ""
    for linha in txt.splitlines(keepends=True):
        if atual and len(atual) + len(linha) > limite:
            partes.append(atual)
            atual = ""
        atual += linha
    return partes + ([atual] if atual else [])


def celulas_fontes(fontes: dict[str, str]) -> list[dict]:
    """Fontes de src/ agrupadas em poucas células (até ~22 KB cada); a primeira também define `_gravar` e o sys.path."""
    cab = "\n".join([
        f"# código de src/ embutido (sem wheel): {len(fontes)} arquivos em poucas células (rodar todas, nesta ordem)",
        "import os", "import sys", "from pathlib import Path", f"_B = Path('{PASTA}')", "",
        "", "def _gravar(rel, txt, anexar=False):", "    p = _B / rel", "    p.parent.mkdir(parents=True, exist_ok=True)",
        "    with open(p, 'a' if anexar else 'w', encoding='utf-8', newline='') as f:", "        f.write(txt)", "", "",
        "_B.mkdir(parents=True, exist_ok=True)", "sys.path.insert(0, str(_B))",
        "os.chdir(str(_B))  # RAIZ = cwd nas células dos notebooks", ""])
    grupos, atual, tam = [], [cab], len(cab)
    for rel, txt in sorted(fontes.items()):
        for i, parte in enumerate(_partes(txt)):   # arquivo grande vai em pedaços (do 2º em diante, anexa)
            extra = (", anexar=True", f", {f'(parte {i + 1})'!r}") if i else ("", "")
            bloco = f"_gravar({rel!r}, {_literal(parte)}{extra[0]})\nprint({rel!r}{extra[1]})\n"
            if tam + len(bloco) > LIMITE_CELULA and atual and atual != [cab]:
                grupos.append(atual)
                atual, tam = [], 0
            atual.append(bloco)
            tam += len(bloco)
    grupos.append(atual)
    return [_celula("code", "\n".join(g).rstrip("\n") + "\n") for g in grupos]


def construir(dividir: bool = False) -> dict:
    fontes = {**fecho(["src.pipeline.dev", "src.pipeline.fabric", "src.serving.contrato", "src.serving.gold",
                         "src.serving.relatorio", "src.serving.relatorio_executivo", "src.serving.auditoria",
               "src.serving.medidas"], (NB50, NB51, NB52, NB53))}
    for caminho, txt in fontes.items():
        achados = violacoes(txt)
        if achados:
            sys.exit(f"{caminho} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    for py in (NB50, NB51, NB52, NB53):
        achados = violacoes(py.read_text(encoding="utf-8"))
        if achados:
            sys.exit(f"{py.name} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    escrita = None if dividir else (f"# código de src/ embutido (sem wheel): {len(fontes)} arquivos\nimport sys\nfrom pathlib import Path\n"
               f"_B = Path('{PASTA}')\n_FONTES = {json.dumps(fontes, ensure_ascii=False)}\n"
               "for _rel, _txt in _FONTES.items():\n    _p = _B / _rel\n    _p.parent.mkdir(parents=True, exist_ok=True)\n"
               "    _p.write_text(_txt, encoding='utf-8')\n_B.mkdir(parents=True, exist_ok=True)\nsys.path.insert(0, str(_B))\n"
               "import os\nos.chdir(str(_B))  # RAIZ = cwd nas células dos notebooks")
    c50, c51, c52, c53 = _codigo(NB50), _codigo(NB51), _codigo(NB52), _codigo(NB53)
    param50 = [c for c in c50 if c["metadata"].get("tags") == ["parameters"]]
    param51 = [c for c in c51 if c["metadata"].get("tags") == ["parameters"]]
    corpo50 = [c for c in c50 if c not in param50]
    corpo51 = [c for c in c51 if c not in param51]
    # a célula de parâmetros precisa vir antes do chdir; RAIZ nos corpos usa cwd -> pasta_dados(RAIZ) tem de achar o Files
    doc = ("# als_kpi_completo\n\nKPI 1 (consumo de amostras) e KPI 2 (vendas derivadas) em desenvolvimento, num notebook só: "
           "pré-consultas `v_als_*` em temp views, saídas do contrato em `Files/als_oilmodel/saida/` e revalidação G4/G5 "
           "(ex-als_50 + als_51), os relatórios técnico e executivo (`saida/relatorio_tecnico.html` e `saida/relatorio_executivo.html`, D35) e, no fim, a auditoria dos parquet completos em `saida/auditoria.html` (T70). Autocontido: o código de `src/` vai embutido, sem wheel. Anexe o lakehouse e use "
           "*Executar tudo*. Tabelas permanentes só `als_fc_*` e só com `gravar_gold` ligado e `schema_gold` informado (T56, D27/D31).")
    meta = {"language_info": {"name": "python"}, "kernel_info": {"name": "synapse_pyspark"},
            "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"}}
    if dividir and param50 and param51:   # uma só célula de parâmetros (as duas definem variáveis independentes)
        juntos = "".join("".join(c["source"]) for c in (param50[0], param51[0]))
        param50, param51 = [_celula("code", juntos, ["parameters"])], []
    cels = [_celula("markdown", doc), *param50, *param51,
            *(celulas_fontes(fontes) if dividir else [_celula("code", escrita)]),
            _celula("markdown", "## Etapa 1: pré-consultas e saídas (ex-als_50)"), *corpo50,
            _celula("markdown", "## Etapa 2: recarrega as saídas e revalida G4/G5 (ex-als_51)"), *corpo51,
            _celula("markdown", "## Etapa 3: relatórios técnico (aqui) e executivo (com filtros, abrir no navegador)"), *c52,
            _celula("markdown", "## Etapa 4: auditoria das saídas sobre os dados completos (T70)"), *c53]
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": meta, "cells": cels}


def construir_backtest() -> dict:
    """Notebook `als_kpi_backtest` (T41): parâmetros, fontes de src/ embutidas e as etapas B1–B5 do als_52."""
    fontes = fecho(["src.pipeline.backtest_fabric", "src.pipeline.acompanhamento", "src.pipeline.dev",
                    "src.pipeline.fabric", "src.serving.relatorio_backtest"], (NB_BT,))
    for nome, txt in [*fontes.items(), (NB_BT.name, NB_BT.read_text(encoding="utf-8"))]:
        achados = violacoes(txt)
        if achados:
            sys.exit(f"{nome} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    cels = _codigo(NB_BT)
    param = [c for c in cels if c["metadata"].get("tags") == ["parameters"]]
    corpo = [c for c in cels if c not in param]
    doc = ("# als_kpi_backtest\n\nBacktest do consumo (KPI 1 Real): cada modelo é treinado em cortes passados e comparado "
           "com o que aconteceu; escolhe o modelo por nível (G3 + viés), calibra a faixa p10–p90 e grava em "
           "`Files/als_oilmodel/saida/backtest/`. Rodar primeiro com `niveis = \"segmento,cliente\"` e depois com "
           "`\"equipamento\"`. Nenhuma tabela permanente.")
    meta = {"language_info": {"name": "python"}, "kernel_info": {"name": "synapse_pyspark"},
            "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"}}
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": meta,
            "cells": [_celula("markdown", doc), *param, *celulas_fontes(fontes), *corpo]}


def construir_simples(nb_py: Path, raizes: list[str], doc: str) -> dict:
    """Notebook autocontido genérico: documentação, parâmetros, fontes de src/ embutidas (fecho de `raizes`) e o
    corpo de `nb_py`, com a mesma barreira de escrita."""
    fontes = fecho(raizes, (nb_py,))
    for nome, txt in [*fontes.items(), (nb_py.name, nb_py.read_text(encoding="utf-8"))]:
        achados = violacoes(txt)
        if achados:
            sys.exit(f"{nome} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    cels = _codigo(nb_py)
    param = [c for c in cels if c["metadata"].get("tags") == ["parameters"]]
    corpo = [c for c in cels if c not in param]
    meta = {"language_info": {"name": "python"}, "kernel_info": {"name": "synapse_pyspark"},
            "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"}}
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": meta,
            "cells": [_celula("markdown", doc), *param, *celulas_fontes(fontes), *corpo]}


def construir_diario() -> dict:
    """Notebook `als_kpi_diario` (T81, D34): parâmetros, fontes de src/ embutidas e as etapas D1–D3 do als_56.
    Leve: só o mês da leitura, sem modelo; grava só `acompanhamento_diario` (Files e, se ligado, a Gold)."""
    doc = ("# als_kpi_diario\n\nAcompanhamento diário do mês corrente (T81, D34), sem retreinar: realizado até ontem, "
           "% da previsão mensal, ritmo, projeção do mês e alertas do mês parcial. Grava "
           "`Files/als_oilmodel/saida/acompanhamento_diario.parquet` e, com `gravar_gold` ligado e `schema_gold` "
           "informado, a Delta `als_fc_acompanhamento_diario` (replaceWhere por `data_leitura`). Agendar depois da "
           "carga diária da Silver; precisa de uma rodada mensal (`als_kpi_mensal`) antes. Calcula as medidas do mês "
           "corrente (`als_fc_medidas_diario`, D40), regrava os 4 relatórios em `saida/relatorios/` e, no fim, confere "
           "os relatórios, a Gold e as medidas: qualquer divergência falha a execução. Sem modelo semântico (D40).")
    return construir_simples(NB_DIARIO, FONTES_DIARIO, doc)


def construir_vendas() -> dict:
    """Notebook `als_kpi_vendas` (T58): parâmetros, fontes de src/ embutidas e as etapas V1–V4 do als_54 (só leitura)."""
    doc = ("# als_kpi_vendas\n\nKPI 2 (vendas derivadas do consumo), só leitura: Protheus (faturamento), S360 (amostras) "
           "e Zoho (oportunidades) em temp views; receita por tipo, R$ por amostra, classes do Forecast 27 e previsão "
           "com as oportunidades. Grava só agregados em `Files/als_oilmodel/saida/vendas/` e as saídas do semântico "
           "`als_vendas` (G4) em `saida/`; tabelas permanentes só `als_fc_vendas_*`, com `gravar_gold` ligado e "
           "`schema_gold` informado (T85, D27/D31).")
    return construir_simples(NB_VENDAS, ["src.pipeline.vendas", "src.pipeline.dev", "src.pipeline.fabric",
                                         "src.serving.contrato", "src.serving.gold", "src.serving.relatorio_vendas",
                                         "src.serving.leitor_gold", "src.serving.medidas", "src.serving.verificar_gold"], doc)


FONTES_KPI1 = ["src.pipeline.dev", "src.pipeline.fabric", "src.serving.contrato", "src.serving.gold",
               "src.serving.relatorio", "src.serving.relatorio_executivo", "src.serving.auditoria",
               "src.serving.medidas"]
FONTES_KPI2 = ["src.pipeline.vendas", "src.pipeline.dev", "src.pipeline.fabric", "src.serving.contrato",
               "src.serving.gold", "src.serving.relatorio_vendas", "src.serving.leitor_gold", "src.serving.medidas",
               "src.serving.verificar_gold"]
MARCA_KPI2 = "## KPI 2 · vendas"


def _parametros_unicos(celulas: list[dict]) -> dict:
    """Junta células de parâmetros numa só: linhas idênticas uma vez; a mesma variável com valores diferentes é erro
    (renomeie na origem, como `meses_historico_vendas`)."""
    linhas, vistas, valores = [], set(), {}
    for c in celulas:
        for ln in "".join(c["source"]).splitlines():
            chave = ln.split("#", 1)[0].strip()      # o código, sem o comentário (parâmetros não têm # em texto)
            if chave and chave in vistas:
                continue
            if chave:
                vistas.add(chave)
            if "=" in chave and not ln.startswith(" ") and chave.split("=", 1)[0].strip().isidentifier():
                nome = chave.split("=", 1)[0].strip()
                if nome in valores:
                    raise ValueError(f"parâmetro {nome!r} definido duas vezes com valores diferentes no notebook mensal")
                valores[nome] = chave
            linhas.append(ln)
    texto = chr(10).join(linhas).strip(chr(10)) + chr(10)
    return _celula("code", texto, ["parameters"])


def construir_mensal() -> dict:
    """Notebook `als_kpi_mensal` (T93, D38, docs_fabric/29 §A.2): KPI 1 (ex-als_kpi_completo) e depois KPI 2
    (ex-als_kpi_vendas) num notebook só, com uma célula de parâmetros e as fontes de src/ sem repetição.
    O bloco do KPI 2 não usa variável do KPI 1 (recomeça a sessão na V1); só lê `saida/resumo_cliente.parquet`."""
    fontes = fecho(FONTES_KPI1 + FONTES_KPI2, (NB50, NB51, NB_REUNIAO, NB52, NB53, NB_VENDAS))
    for nome, txt in [*fontes.items(), *((py.name, py.read_text(encoding="utf-8"))
                                         for py in (NB50, NB51, NB_REUNIAO, NB52, NB53, NB_VENDAS))]:
        achados = violacoes(txt)
        if achados:
            sys.exit(f"{nome} bloqueado pela barreira do Fabric ({', '.join(achados)})")
    c50, c51, c61, c52, c53, cv = (_codigo(py) for py in (NB50, NB51, NB_REUNIAO, NB52, NB53, NB_VENDAS))
    eh_param = lambda c: c["metadata"].get("tags") == ["parameters"]   # noqa: E731
    param = _parametros_unicos([c for c in (*c50, *c51, *c61, *cv) if eh_param(c)])
    corpo = lambda cs: [c for c in cs if not eh_param(c)]   # noqa: E731
    doc = ("# als_kpi_mensal\n\nOperação **mensal** (dia 1), D38: KPI 1 (consumo de amostras: previsão, potencial, "
           "% Achieved, alertas, resumo por cliente, cenários, mix de laboratório, dimensões, unidades do cliente, "
           "máquinas a reativar e KPIs de resultado, relatórios técnico e executivo, auditoria) e depois KPI 2 (vendas: faturamento mensal, R$ por amostra, classes, previsão de "
           "faturamento, relatórios de vendas). Saídas em `Files/als_oilmodel/saida/` e, com `gravar_gold` ligado e "
           "`schema_gold` informado, as tabelas `als_fc_*` da Gold, inclusive a camada de medidas `als_fc_medidas_consumo` e "
           "`als_fc_medidas_vendas` (D40: as medidas dos antigos semânticos, em Python). A última célula confere a "
           "Gold e as medidas (falha a execução se algo não bater). Anexe o `LakehouseOel` e use *Executar tudo*. "
           "Se o KPI 2 falhar, rode de novo a partir da seção **KPI 2** (na mesma sessão) ou o notebook inteiro "
           "(regravar o mesmo corte é idempotente).")
    meta = {"language_info": {"name": "python"}, "kernel_info": {"name": "synapse_pyspark"},
            "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"}}
    cels = [_celula("markdown", doc), param, *celulas_fontes(fontes),
            _celula("markdown", "## KPI 1 · Etapa 1: pré-consultas, previsão e saídas"), *corpo(c50),
            _celula("markdown", "## KPI 1 · Etapa 2: recarrega as saídas e revalida G4/G5"), *corpo(c51),
            _celula("markdown", "## KPI 1 · Etapa 2b: unidades do cliente, máquinas a reativar e KPIs de resultado "
                                "(T165; docs_fabric/43)"), *corpo(c61),
            _celula("markdown", "## KPI 1 · Etapa 3: relatórios técnico e executivo de consumo"), *c52,
            _celula("markdown", "## KPI 1 · Etapa 4: auditoria das saídas"), *c53,
            _celula("markdown", MARCA_KPI2 + " (se falhar, recomece daqui: a V1 reabre a sessão)"), *corpo(cv)]
    return _com_janelas_familia({"nbformat": 4, "nbformat_minor": 5, "metadata": meta, "cells": cels})


def construir_registro_cenario() -> dict:
    """Notebook `als_kpi_registro_cenario` (T79): testa e registra `prever_cenario` como modelo MLflow."""
    doc = ("# als_kpi_registro_cenario" + chr(10) * 2 + "Função de cenário sob demanda (degrau 2, D30): lê a rodada "
           "mais recente de `als_fc_forecast_consumo`, testa `prever_cenario` e, com `registrar = 1`, registra o modelo "
           "MLflow `als_fc_prever_cenario`. Não grava tabela.")
    return construir_simples(NB_REG, ["src.serving.funcao_cenario", "src.serving.gold"], doc)


def construir_avaliacao_agente() -> dict:
    """Notebook `als_kpi_avaliacao_agente` (T75): perguntas-ouro contra o Data Agent e o gate G6."""
    doc = ("# als_kpi_avaliacao_agente\n\nAvaliação do Data Agent (G6, meta ≥ 80%): calcula a resposta esperada de "
           "cada pergunta-ouro nas tabelas Gold `als_fc_*`, pergunta ao agente e compara. Preencha `schema_gold` e "
           "`data_agent`; na 1ª vez rode `%pip install fabric-data-agent-sdk`. Grava só em "
           "`Files/als_oilmodel/saida/g6/`.")
    return construir_simples(NB_G6, ["src.gates.agente", "src.serving.gold", "src.pipeline.fabric"], doc)


def construir_sem_primeiro_envio() -> dict:
    """Notebook `als_kpi_sem_primeiro_envio` (T145): clientes que compraram e nunca enviaram amostra (37 R4)."""
    doc = ("# als_kpi_sem_primeiro_envio\n\nOnboarding (rótulo \"sem primeiro envio\", separado do churn): clientes com "
           "nota de saída no Protheus e nenhuma amostra no S360. Só leitura (temp views); grava só "
           "`Files/als_oilmodel/saida/relatorios/sem_primeiro_envio.html`, com filtros e os botões Baixar XLSX e "
           "Baixar PDF. Não cria tabela.")
    return construir_simples(NB_SPE, ["src.serving.sem_primeiro_envio", "src.pipeline.dev", "src.pipeline.fabric"], doc)
def construir_alinhamento_segmento() -> dict:
    """Notebook `als_58_alinhamento_segmento` (T142): segmento Zoho × S360 pela ponte da T14, só leitura."""
    doc = ("# als_58_alinhamento_segmento\n\nAlinhamento de setor/segmento Zoho × S360 (T142, docs_fabric/37). Só "
           "leitura: relaciona o cliente S360 à conta Zoho pela ponte existente, mede a cobertura de segmento antes e "
           "depois, lista os conflitos e usa o Zoho onde o S360 falta (coluna `origem`: s360/zoho/conflito/"
           "sem_segmento), clientes antigos e de maior volume 12m primeiro. Grava só arquivos em "
           "`Files/als_oilmodel/saida/segmento_alinhamento/`; nenhuma tabela.")
    return construir_simples(NB_SEGMENTO, ["src.pipeline.segmento_alinhamento", "src.pipeline.dev",
                                           "src.pipeline.fabric"], doc)


def construir_aderencia() -> dict:
    """Notebook `als_60_aderencia_hierarquica` (T143): compartimentos coletados ÷ cadastrados, piloto por volume."""
    doc = ("# als_60_aderencia_hierarquica\n\nPiloto de aderência hierárquica (T143, docs_fabric/37 R2): "
           "compartimentos coletados nos 12 meses ÷ compartimentos ativos do cadastro do S360, no geral, por família, "
           "por tipo de compartimento e nos 10 clientes de maior volume. Só leitura; grava só arquivos em "
           "`Files/als_oilmodel/saida/aderencia/`. T152: também o churn progressivo (família → equipamento → "
           "compartimento, `churn_progressivo.parquet`) e, com `gravar_gold` ligado e `schema_gold` informado, as Delta "
           "`als_fc_aderencia_hierarquica` e `als_fc_churn_progressivo` (só as aprovadas no G4).")
    nb = construir_simples(NB_ADERENCIA, ["src.features.aderencia", "src.models.churn", "src.pipeline.dev",
                                          "src.pipeline.fabric", "src.serving.contrato", "src.serving.gold"], doc)
    return _com_janelas_familia(nb)


def janelas_familia_json() -> str:
    """T154: janelas de silêncio por `familia_equipamento_id` (de-para da Calculadora, `specs/`), em JSON. O pacote não
    leva `specs/` ao Fabric; as janelas vão no padrão do parâmetro `janelas_familia` do als_60_aderencia_hierarquica."""
    import pandas as pd
    sys.path.insert(0, str(RAIZ))
    from src.models.churn import janelas_familia
    arq = RAIZ / "specs" / "frequencia_coleta_familias.csv"
    if not arq.exists():
        return ""
    j = janelas_familia(pd.read_csv(arq, dtype={"familia_equipamento_id": str}))
    return json.dumps({k: float(v) for k, v in sorted(j.items())}, separators=(",", ":")) if len(j) else ""


def _com_janelas_familia(nb: dict) -> dict:
    jf = janelas_familia_json()
    if not jf:
        return nb
    velho = 'janelas_familia = os.environ.get("ALS_JANELAS_FAMILIA", "")'
    for c in nb["cells"]:
        if c["metadata"].get("tags") == ["parameters"]:
            fonte = "".join(c["source"]) if isinstance(c["source"], list) else c["source"]
            if velho not in fonte:
                sys.exit("parâmetro janelas_familia não achado na célula de parâmetros")
            novo = fonte.replace(velho, f"janelas_familia = os.environ.get(\"ALS_JANELAS_FAMILIA\", {jf!r})")
            c["source"] = novo.splitlines(keepends=True) if isinstance(c["source"], list) else novo
    return nb


def construir_frequencia_real() -> dict:
    """Notebook `als_kpi_frequencia_real` (T153): horas reais entre coletas por tipo de compartimento e família."""
    doc = ("# als_kpi_frequencia_real\n\nFrequência real de coleta no S360 (T153, docs_fabric/38 §3 e §4): horas_oleo e "
           "salto do horímetro por tipo de compartimento e por família (mediana, quartis, P90, parcela perto de 250 h e "
           "500 h), horas por ano por equipamento, equipamentos ativos e modelos mais frequentes. Só leitura; "
           "negativos e valores acima do P99 saem; grava só CSV agregados em "
           "`Files/als_oilmodel/saida/frequencia_real/`. Nenhuma tabela.")
    return construir_simples(NB_FREQ, ["src.pipeline.frequencia_real", "src.pipeline.dev", "src.pipeline.fabric"], doc)


def publicar(nb: dict, workspace: str | None, lakehouse: str, pasta: str) -> None:
    """Cria `als_kpi_completo` na pasta indicada (ou atualiza se já existir), com o lakehouse anexado. Sem wheel."""
    from fabric_deploy import Cliente
    if not workspace:
        sys.exit("--workspace (ou ALS_WORKSPACE) é obrigatório com --publicar")
    cli = Cliente()
    ws = [w for w in cli.api("GET", "/workspaces")["value"] if w["displayName"] == workspace]
    if not ws:
        sys.exit(f"workspace não encontrado: {workspace}")
    ws_id = ws[0]["id"]
    lhs = [x for x in cli.api("GET", f"/workspaces/{ws_id}/lakehouses")["value"] if x["displayName"].lower() == lakehouse.lower()]
    if not lhs:
        sys.exit(f"lakehouse não encontrado: {lakehouse}")
    pastas = [f for f in cli.api("GET", f"/workspaces/{ws_id}/folders")["value"] if f["displayName"] == pasta]
    if not pastas:
        sys.exit(f"pasta não encontrada no workspace: {pasta}")
    nb["metadata"]["dependencies"] = {"lakehouse": {"default_lakehouse": lhs[0]["id"],
                                                    "default_lakehouse_name": lhs[0]["displayName"],
                                                    "default_lakehouse_workspace_id": ws_id}}
    b64 = base64.b64encode(json.dumps(nb, ensure_ascii=False).encode("utf-8")).decode()
    definicao = {"format": "ipynb", "parts": [{"path": "notebook-content.ipynb", "payload": b64, "payloadType": "InlineBase64"}]}
    nome = "als_kpi_completo"
    existentes = {n["displayName"]: n["id"] for n in cli.api("GET", f"/workspaces/{ws_id}/notebooks")["value"]}
    if nome in existentes:
        cli.api("POST", f"/workspaces/{ws_id}/notebooks/{existentes[nome]}/updateDefinition", json={"definition": definicao})
        print(f"atualizado: {nome}")
    else:
        cli.api("POST", f"/workspaces/{ws_id}/notebooks",
                json={"displayName": nome, "folderId": pastas[0]["id"], "definition": definicao})
        print(f"criado: {nome} na pasta {pasta}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default=str(RAIZ / "dist/fabric/als_kpi_completo.ipynb"))
    ap.add_argument("--publicar", action="store_true", help="cria/atualiza só este notebook via API (produção: só com confirmação)")
    ap.add_argument("--workspace", default=os.environ.get("ALS_WORKSPACE"))
    ap.add_argument("--lakehouse", default=os.environ.get("ALS_LAKEHOUSE", "LakehouseOel"))
    ap.add_argument("--pasta", default="Rafael Roriz", help="pasta do workspace onde o notebook é criado")
    a = ap.parse_args()
    nb = construir()
    if a.publicar:
        publicar(nb, a.workspace, a.lakehouse, a.pasta)
    s = Path(a.saida)
    s.parent.mkdir(parents=True, exist_ok=True)
    s.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{s} ({s.stat().st_size // 1024} KB, {len(nb['cells'])} células)")


if __name__ == "__main__":
    main()
