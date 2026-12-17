"""Confere a saída baixada do Fabric (Files/als_oilmodel/saida/ -> data/saida/) contra o contrato e a saída local.

Roda 100% local, sem login. O que confere:
  1. Contrato G4 (colunas, tipos, chaves únicas, p10<=p50<=p90) via src/serving/contrato.py;
  2. contagem de linhas por tabela e por nível, Σ realizado e Σ prev_p50 do Fabric contra a referência local
     (padrão data/serving, gerada pelo mesmo pipeline de dev sobre a tabela-base da T14).
Diferença pequena é esperada (o Fabric lê o dado vivo, a referência é de uma extração anterior); acima de --tol
(5% por padrão) o relatório marca REVISAR.
  3. Os 4 relatórios finais em `relatorios/` (T96, docs_fabric/29 §H.2; T91, docs_fabric/26 §7): existem (a pasta é
     obrigatória), o executivo de cada KPI traz a data da leitura, executivo e técnico de cada KPI têm o mesmo corte e o
     mesmo total previsto, e os totais batem com os parquets (`forecast_consumo`, `forecast_vendas`).
  3b. (T131) Cortes: todas as tabelas com `data_corte` da pasta (e o `backtest/cobertura_calibrada`) têm o mesmo corte
     do `forecast_consumo` e batem com `manifesto.json`; backtest de corte anterior reprova. A comparação com
     `--local` de outra rodada vira "outra rodada" (aviso), não REVISAR.
  4. (T116) Medidas (`medidas_consumo/vendas/diario.parquet`, D40): nomes, pastas e formatos do catálogo de
     src/serving/medidas.py, medidas essenciais presentes, totais iguais aos recalculados das tabelas de origem da pasta
     e aos totais dos relatórios, e o esperado do diário descontando o atraso de lançamento (T104).
  5. (T116) Qualidade do texto dos HTML (`relatorios/` e `auditoria.html`): os achados da revisão dos 5 HTML de 01/12
     (docs_fabric/13 §3) viram regra: "Como acertamos" de mês que ainda está chegando, último mês fechado incompleto
     usado na comparação, alertas de mês imaturo sem aviso, "Fora desta versão: KPI 2" com o KPI 2 publicado,
     forecast_vendas de outra rodada no apêndice, H1 0%/0% sem diagnóstico, percentual como fração crua, valor cru
     (nan/None/True/False) em tabela, diário sem desconto do atraso, rótulos quase duplicados nos filtros dos
     executivos e texto antigo de semântico na auditoria.
  5b. (T136) Linguagem dos 4 HTML: `estrangeirismo` (Achieved, churn, Forecast, backtest, benchmark, top 10, gap,
     lgbm...) nos 4 e `jargao` (p10/p50/p90, WAPE, G4/G5, D3, H1, quantil, horizonte, sem_segmento...) nos executivos,
     pela lista do glossário único (src/serving/glossario.py). Olha o texto que o leitor vê: o HTML, os textos do
     JavaScript do próprio relatório (a biblioteca Plotly fica de fora), os rótulos dos dados embutidos e dos gráficos.
     Texto dentro de <code> (nome de tabela, versão do modelo) é identificador e não conta.
A aprovação (código de saída 0) exige o contrato G4, nenhum problema nas medidas e, se a pasta `relatorios/` existir,
os 4 relatórios conferidos e sem problema de qualidade. Tudo vai para `conferencia.json`.
Uso: python scripts/conferir_saida.py [--fabric data/saida] [--local data/serving] [--tol 0.05]
     python scripts/conferir_saida.py --html PASTA   (só a qualidade dos HTML de PASTA; auditoria.html em PASTA ou
                                                      na pasta de cima)
"""
from __future__ import annotations

import argparse
import base64
import gzip
import html as _html
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.serving import glossario  # noqa: E402
from src.serving import manifesto as _man  # noqa: E402
from src.serving import medidas as _med  # noqa: E402
from src.serving import totais_relatorio  # noqa: E402
from src.serving.contrato import CONTRATOS, aprovado, validar_todas  # noqa: E402

AUSENTES_NA_DEV = ("forecast_vendas", "backtest_metricas", "mix_laboratorio")


def carregar(pasta: Path) -> dict[str, pd.DataFrame]:
    return {k.nome: pd.read_parquet(pasta / k.arquivo) for k in CONTRATOS.values() if (pasta / k.arquivo).exists()}


def _rel(a: float, b: float) -> float | None:
    return None if not b else (a - b) / abs(b)


def comparar(fab: dict[str, pd.DataFrame], loc: dict[str, pd.DataFrame], tol: float = 0.05) -> list[dict]:
    """Uma linha por métrica: tabela, métrica, valor no Fabric, valor local, diferença relativa, situação."""
    linhas = []

    def add(tabela, metrica, a, b, outra=False):
        d = _rel(float(a), float(b)) if b is not None else None
        sit = "sem referência" if d is None and b is None else ("REVISAR" if d is None or abs(d) > tol else "ok")
        if outra and b is not None:
            sit = "outra rodada"
        linhas.append({"tabela": tabela, "metrica": metrica, "fabric": float(a), "local": None if b is None else float(b),
                       "dif_rel": d, "situacao": sit})

    for nome, df in fab.items():
        ref = loc.get(nome)
        outra = ref is not None and (c1 := _man.corte_de(df)) is not None and (c2 := _man.corte_de(ref)) is not None             and c1 != c2          # T131: corte diferente = rodada diferente; diferença de valor não é defeito
        add(nome, "linhas", len(df), None if ref is None else len(ref), outra)
        if "nivel" in df:
            for nv, g in df.groupby("nivel"):
                r = None if ref is None else ref[ref["nivel"] == nv]
                add(nome, f"linhas[{nv}]", len(g), None if r is None else len(r), outra)
        for col in ("realizado", "prev_p50"):
            if col in df:
                add(nome, f"soma {col}", df[col].sum(), None if ref is None else ref[col].sum(), outra)
    for nome in loc:
        if nome not in fab:
            linhas.append({"tabela": nome, "metrica": "presente no Fabric", "fabric": 0.0, "local": 1.0,
                           "dif_rel": -1.0, "situacao": "REVISAR"})
    return linhas


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):      # console cp1252 do Windows: não quebrar com "×", "—" etc.
        try:
            fluxo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fabric", default=str(RAIZ / "data/saida"))
    ap.add_argument("--local", default=str(RAIZ / "data/serving"))
    ap.add_argument("--tol", type=float, default=0.05)
    ap.add_argument("--html", default=None, help="só a qualidade dos HTML desta pasta (sem parquets)")
    a = ap.parse_args(argv)
    if a.html:
        return main_html(Path(a.html))
    pf, pl = Path(a.fabric), Path(a.local)
    fab = carregar(pf) if pf.exists() else {}
    if not fab:
        print(f"nenhum parquet do contrato em {pf}: baixe Files/als_oilmodel/saida/ (docs_fabric/18, passo 7)")
        return 2
    loc = carregar(pl) if pl.exists() else {}
    _cob = pf / "backtest" / "cobertura_calibrada.parquet"   # G5 lê a cobertura calibrada do adotado (T66)
    res = validar_todas(fab, pd.read_parquet(_cob) if _cob.exists() else None)
    # versão dev: forecast_vendas e backtest_metricas não são gerados (docs_fabric/09 §6); só a ausência delas é esperada
    res = [r for r in res if not (r["checagem"] == "saida_presente" and r["alvo"] in AUSENTES_NA_DEV)]
    g4 = aprovado(res)
    falhas = [r for r in res if not r["ok"]]
    cmp_ = comparar(fab, loc, a.tol)
    print(f"G4 {'APROVADO' if g4 else 'REPROVADO'}: {len(res) - len(falhas)}/{len(res)} checagens ok")
    for r in falhas[:15]:
        print("  falha:", {k: r[k] for k in ("gate", "checagem", "alvo", "detalhe") if k in r})
    print(f"\n{'tabela':<18}{'métrica':<26}{'Fabric':>16}{'local':>16}{'dif':>9}  situação")
    for c in cmp_:
        d = "" if c["dif_rel"] is None else f"{c['dif_rel']:+.1%}"
        lo = "" if c["local"] is None else f"{c['local']:,.0f}"
        print(f"{c['tabela']:<18}{c['metrica']:<26}{c['fabric']:>16,.0f}{lo:>16}{d:>9}  {c['situacao']}")
    cortes = conferir_cortes(pf)
    _imprimir_cortes(cortes, fab, loc)
    rel = conferir_relatorios(pf)
    med = conferir_medidas(pf)
    _imprimir_medidas(med)
    aud = pf / "auditoria.html"
    qual = qualidade_relatorios(pf / "relatorios", aud if aud.exists() else None)
    _imprimir_qualidade(qual)
    (pf / "conferencia.json").write_text(json.dumps({"g4_aprovado": g4, "falhas": falhas, "comparacao": cmp_,
                                                     "relatorios": rel, "medidas": med, "qualidade": qual,
                                                     "cortes": cortes},
                                                    indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\nrelatório: {pf / 'conferencia.json'}")
    return 0 if (g4 and not (rel and rel["problemas"]) and not med["problemas"] and not qual
                 and not cortes["problemas"]) else 1


def main_html(pasta: Path) -> int:
    """Só a qualidade dos HTML de `pasta` (ex.: os HTML baixados de uma rodada); grava `pasta/conferencia.json`."""
    if not pasta.exists():
        print(f"pasta {pasta} não existe")
        return 2
    qual = qualidade_relatorios(pasta)
    _imprimir_qualidade(qual)
    (pasta / "conferencia.json").write_text(json.dumps({"qualidade": qual}, indent=2, ensure_ascii=False),
                                            encoding="utf-8")
    print(f"\nrelatório: {pasta / 'conferencia.json'}")
    return 1 if qual else 0


def _br(iso: str) -> str:
    return f"{pd.Timestamp(iso):%d/%m/%Y}"


def conferir_cortes(pasta: Path) -> dict:
    """T131: todas as tabelas da pasta são da mesma rodada (mesmo `data_corte` do `forecast_consumo`) e batem com o
    `manifesto.json`, se ele existir. Lista de problemas vazia = aprovado."""
    pasta = Path(pasta)
    cortes = _man.cortes_da_pasta(pasta)
    ref = cortes.get("forecast_consumo") or (max(cortes.values()) if cortes else None)
    probs: list[str] = []
    for nome, c in cortes.items():
        if ref and c != ref:
            ordem = "anterior" if c < ref else "posterior"
            dica = (" (o backtest, als_52, não roda no mensal: rodar antes de fechar a rodada, ver docs_fabric/31 §3.9)"
                    if nome.startswith("backtest") or nome == "backtest_metricas" else "")
            probs.append(f"{nome}: corte {_br(c)} {ordem} ao da rodada ({_br(ref)}){dica}")
    m = _man.ler(pasta)
    if m:
        if ref and m.get("data_corte") and m["data_corte"] != ref:
            probs.append(f"manifesto: data_corte {_br(m['data_corte'])}, as tabelas da pasta são de {_br(ref)}")
        for nome, t in (m.get("tabelas") or {}).items():
            f = pasta / f"{nome}.parquet"
            if f.exists():
                n = _man.linhas_parquet(f)
                if n != t.get("linhas"):
                    probs.append(f"manifesto: {nome} tem {t.get('linhas')} linhas, o arquivo da pasta tem {n} "
                                 "(arquivo de outra rodada ou regravado depois)")
            c = cortes.get(nome)
            if c and t.get("data_corte") and c != t["data_corte"]:
                probs.append(f"manifesto: {nome} com corte {_br(t['data_corte'])}, o arquivo da pasta é de {_br(c)}")
    return {"referencia": ref, "cortes": cortes, "manifesto": bool(m), "problemas": probs}


def _imprimir_cortes(r: dict, fab: dict, loc: dict) -> None:
    ref = r["referencia"]
    print(f"\ncortes: {'OK' if not r['problemas'] else 'REVISAR'} (rodada {_br(ref) if ref else 'sem corte'}; "
          f"manifesto {'lido' if r['manifesto'] else 'ausente'})")
    for p in r["problemas"]:
        print("  -", p)
    outras = [n for n, df in fab.items() if n in loc and (a := _man.corte_de(df)) and (b := _man.corte_de(loc[n]))
              and a != b]
    if outras:
        print(f"  aviso: a referência --local é de outra rodada ({', '.join(outras)}): a comparação abaixo mostra "
              "\"outra rodada\" e não vale como conferência de valores")


QUATRO_HTML = ("consumo_executivo.html", "consumo_tecnico.html", "vendas_executivo.html", "vendas_tecnico.html")


def conferir_relatorios(pasta: Path) -> dict:
    """T96/T91: os 4 HTML de `relatorios/` existem, têm a data da leitura no executivo, e batem entre si (executivo ×
    técnico) e com os parquets da pasta (Gold)."""
    rp = pasta / "relatorios"
    if not rp.exists():
        msg = "pasta relatorios/ não baixada: os 4 HTML não foram conferidos"
        print(f"\nrelatórios: REVISAR ({msg})")
        return {"esperado": None, "problemas": [msg]}
    faltam = [a for a in QUATRO_HTML if totais_relatorio.resolver(rp, a) is None]   # T157: aceita nome com carimbo
    esperado = totais_relatorio.esperado_pasta(pasta)
    problemas = totais_relatorio.conferir(rp, esperado, exige_leitura=True)
    print(f"\nrelatórios: {'OK' if not problemas else 'REVISAR'} ({len(QUATRO_HTML) - len(faltam)}/4 HTML; "
          f"esperado dos parquets: {esperado})")
    for p in problemas:
        print("  -", p)
    return {"esperado": esperado, "problemas": problemas}


# ================================================================ T116: medidas (D40)
MEDIDAS = ("medidas_consumo", "medidas_vendas", "medidas_diario")
KPI_ARQUIVO = {"medidas_consumo": "consumo", "medidas_vendas": "vendas", "medidas_diario": "diario"}
COMUNS = ("Cobertura declarada",)          # no catálogo como consumo, também gravada no vendas
ESSENCIAIS = {
    "medidas_consumo": ("Consumo previsto p50", "Consumo Real", "Cobertura declarada"),
    "medidas_vendas": ("Faturamento p50", "Faturamento previsto 3 meses", "Faturamento previsto 12 meses"),
    "medidas_diario": ("Realizado no mês", "Previsto do mês (p50)", "Esperado até a leitura", "Ritmo no mês",
                       "Projeção do mês"),
}
# totais refeitos das tabelas de origem da mesma pasta (recorte total, todos os períodos)
RECALCULO = {
    "medidas_consumo": ("Consumo realizado", "Consumo previsto p50", "Consumo potencial"),
    "medidas_vendas": ("Faturamento p50", "Faturamento previsto 3 meses", "Faturamento previsto 12 meses",
                       "Faturamento realizado"),
    "medidas_diario": ("Realizado no mês", "Previsto do mês (p50)", "Esperado até a leitura", "Projeção do mês"),
}


def _n(v: float, nd: int = 0) -> str:
    """Número no formato brasileiro (1.234,5)."""
    return f"{v:,.{nd}f}".replace(",", "#").replace(".", ",").replace("#", ".")


def _igual_num(a, b) -> bool:
    a, b = float(a), float(b)
    if np.isnan(a) and np.isnan(b):
        return True
    return abs(a - b) <= max(0.5, 1e-6 * abs(b))


def _ler_parquet(pasta: Path, nome: str, **kw) -> pd.DataFrame | None:
    f = pasta / f"{nome}.parquet"
    return pd.read_parquet(f, **kw) if f.exists() else None


def _total(med: pd.DataFrame, nome: str) -> float:
    return _med.valor(med, nome)


def _recalculadas(pasta: Path, nome: str) -> pd.DataFrame | None:
    """As mesmas medidas, refeitas por src/serving/medidas.py a partir das tabelas de origem gravadas na pasta."""
    if nome == "medidas_consumo":
        fc = _ler_parquet(pasta, "forecast_consumo", filters=[("nivel", "==", "segmento")])
        return None if fc is None else _med.consumo({"forecast_consumo": fc})
    if nome == "medidas_vendas":
        t = {k: v for k in ("forecast_vendas", "vendas_mensal") if (v := _ler_parquet(pasta, k)) is not None}
        return _med.vendas(t) if t else None
    ad = _ler_parquet(pasta, "acompanhamento_diario")
    return None if ad is None else _med.diario(ad)


def _conferir_catalogo(nome: str, med: pd.DataFrame) -> list[str]:
    out = []
    kpi = KPI_ARQUIVO[nome]
    for (m, pasta_m, fmt), _g in med.groupby(["medida", "pasta", "formato"], dropna=False):
        cat = _med._POR_NOME.get(m)
        if cat is None:
            out.append(f"{nome}: medida '{m}' fora do catálogo de src/serving/medidas.py (nome mudou ou sobrou de "
                       "versão antiga)")
            continue
        if (pasta_m, fmt) != (cat.pasta, cat.formato):
            out.append(f"{nome}: medida '{m}' com pasta/formato ('{pasta_m}', '{fmt}'), o catálogo diz "
                       f"('{cat.pasta}', '{cat.formato}')")
        if cat.kpi != kpi and m not in COMUNS:
            out.append(f"{nome}: medida '{m}' é do KPI '{cat.kpi}' no catálogo, não de '{kpi}'")
    return out


def _conferir_diario_atraso(med: pd.DataFrame) -> list[str]:
    """T104: o esperado até a leitura desconta o atraso de lançamento; igual aos dias corridos = não descontou."""
    if "data_leitura" not in med or med["data_leitura"].isna().all():
        return []
    leit = pd.Timestamp(med["data_leitura"].dropna().iloc[0])
    prev, esp = _total(med, "Previsto do mês (p50)"), _total(med, "Esperado até a leitura")
    cal = leit.day / leit.days_in_month
    if np.isnan(prev) or np.isnan(esp) or prev <= 0 or esp < 0.999 * prev * cal:
        return []
    return [f"medidas_diario: esperado até a leitura ({_n(esp)}) = {esp / prev:.0%} do previsto do mês, igual aos "
            f"dias corridos ({leit.day}/{leit.days_in_month} em {leit:%d/%m/%Y}): o atraso de lançamento não foi "
            "descontado (T104, curva de atraso ausente?); ritmo e projeção saem pessimistas"]


def _conferir_com_relatorios(pasta: Path, meds: dict[str, pd.DataFrame]) -> list[str]:
    """Os totais das medidas batem com os do bloco `als-totais` dos relatórios (T96)."""
    rp = pasta / "relatorios"
    out = []

    def tag(arq):
        f = totais_relatorio.resolver(rp, arq)
        return totais_relatorio.ler(f.read_text(encoding="utf-8")) if f else None

    mc, tc = meds.get("medidas_consumo"), tag("consumo_tecnico.html")
    if mc is not None and tc and tc.get("prev_3m_p50") is not None and tc.get("data_corte"):
        c = pd.Timestamp(tc["data_corte"])
        s = mc[(mc["medida"] == "Consumo previsto p50") & (mc["recorte"] == "total") & mc["periodo"].notna()]
        p = pd.to_datetime(s["periodo"])
        v = float(s.loc[(p >= c) & (p < c + pd.DateOffset(months=3)), "valor"].sum())
        if not _igual_num(v, tc["prev_3m_p50"]):
            out.append(f"medidas_consumo: previsão de 3 meses = {_n(v)}, o relatório técnico diz "
                       f"{_n(tc['prev_3m_p50'])}")
    mv, tv = meds.get("medidas_vendas"), tag("vendas_tecnico.html")
    if mv is not None and tv and tv.get("fat_3m_p50") is not None:
        v = _total(mv, "Faturamento previsto 3 meses")
        if not np.isnan(v) and not _igual_num(v, tv["fat_3m_p50"]):
            out.append(f"medidas_vendas: Faturamento previsto 3 meses = {_n(v, 2)}, o relatório técnico diz "
                       f"{_n(tv['fat_3m_p50'], 2)}")
    md, te = meds.get("medidas_diario"), tag("consumo_executivo.html")
    if md is not None and te and te.get("realizado_mes") is not None and "data_leitura" in md:
        leit = md["data_leitura"].dropna()
        if len(leit) and f"{pd.Timestamp(leit.iloc[0]):%Y-%m-%d}" == te.get("data_leitura"):
            v = _total(md, "Realizado no mês")
            if not _igual_num(v, te["realizado_mes"]):
                out.append(f"medidas_diario: Realizado no mês = {_n(v)}, o executivo de consumo diz "
                           f"{_n(te['realizado_mes'])}")
    return out


def conferir_medidas(pasta: Path) -> dict:
    """T116: as 3 tabelas de medidas da pasta contra o catálogo, as tabelas de origem e os relatórios."""
    pasta = Path(pasta)
    meds = {n: d for n in MEDIDAS if (d := _ler_parquet(pasta, n)) is not None}
    probs: list[str] = []
    totais: dict = {}
    for nome, med in meds.items():
        if not len(med):
            probs.append(f"{nome}: tabela vazia")
            continue
        probs += _conferir_catalogo(nome, med)
        tot = med[(med["recorte"] == "total") & (med["recorte_valor"] == _med.TODOS) & med["periodo"].isna()]
        presentes = set(tot["medida"])
        faltam = [m for m in ESSENCIAIS[nome] if m not in presentes]
        if faltam:
            probs.append(f"{nome}: sem as medidas essenciais no recorte total: {', '.join(faltam)}")
        totais[nome] = {m: _total(med, m) for m in ESSENCIAIS[nome] if m in presentes}
        rec = _recalculadas(pasta, nome)
        if rec is not None and len(rec):
            for m in RECALCULO[nome]:
                a, b = _total(med, m), _total(rec, m)
                if m in presentes and not np.isnan(b) and not _igual_num(a, b):
                    probs.append(f"{nome}: '{m}' = {_n(a, 2)}, refeito das tabelas de origem da pasta = {_n(b, 2)}")
            for col in ("data_corte", "data_leitura"):
                if col in med and col in rec and med[col].notna().any() and rec[col].notna().any():
                    a, b = pd.Timestamp(med[col].dropna().iloc[0]), pd.Timestamp(rec[col].dropna().iloc[0])
                    if a != b:
                        probs.append(f"{nome}: {col} = {a:%d/%m/%Y}, a origem na pasta é de {b:%d/%m/%Y} "
                                     "(outra rodada)")
        if nome == "medidas_diario":
            probs += _conferir_diario_atraso(med)
    probs += _conferir_com_relatorios(pasta, meds)
    return {"arquivos": list(meds), "problemas": probs, "totais": totais}


def _imprimir_medidas(r: dict) -> None:
    if not r["arquivos"]:
        print("\nmedidas: nenhuma medidas_*.parquet na pasta (não conferidas)")
        return
    print(f"\nmedidas ({', '.join(r['arquivos'])}): {'OK' if not r['problemas'] else 'REVISAR'}")
    for nome, t in r["totais"].items():
        print(f"  {nome}: " + " · ".join(f"{k} {_n(v, 2)}" for k, v in t.items()))
    for p in r["problemas"]:
        print("  -", p)


# ================================================================ T116: qualidade do texto dos HTML
_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
M = r"(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)/\d{2}"
RELATORIOS = ("consumo_tecnico.html", "consumo_executivo.html", "vendas_tecnico.html", "vendas_executivo.html")
VALORES_CRUS = {"nan", "NaN", "None", "NaT", "inf", "-inf", "undefined", "null", "True", "False"}
AUDITORIA_PROIBIDO = ("semântico", "Import (T35)", "nada disso é tabela")   # T109 (D27/D40)


def _mes(txt: str) -> pd.Timestamp:
    m, a = txt.split("/")
    return pd.Timestamp(2000 + int(a), _MESES.index(m) + 1, 1)


def _sem_scripts(h: str) -> str:
    return re.sub(r"<(script|style)\b.*?</\1>", " ", h, flags=re.S | re.I)


def _limpo(h: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def _texto(h: str) -> str:
    return _limpo(_sem_scripts(h))


def _corte(h: str) -> pd.Timestamp | None:
    t = totais_relatorio.ler(h) or {}
    if t.get("data_corte"):
        return pd.Timestamp(t["data_corte"])
    m = re.search(r"[Cc]orte (\d{2})/(\d{2})/(\d{4})", _texto(h))
    return pd.Timestamp(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def _p(arquivo: str, checagem: str, mensagem: str) -> dict:
    return {"arquivo": arquivo, "checagem": checagem, "mensagem": mensagem}


def _incompletos(texto: str) -> set[pd.Timestamp]:
    """Meses que o próprio relatório declara incompletos (ainda chegando, ~N% lançado)."""
    pad = (rf"({M})\)? ainda está chegando", rf"({M}) \(~\d+% lançad", rf"alertas são de ({M}), mês ainda incompleto")
    return {_mes(x) for p in pad for x in re.findall(p, texto)}


def _regras_consumo_tecnico(texto: str, h: str, corte: pd.Timestamp | None, tem_vendas: bool,
                            arq: str = "consumo_tecnico.html") -> list[dict]:
    """Achados de 01/12 no técnico de consumo (T105, T106, T107). `texto` = texto visível; `h` = HTML bruto."""
    out = []
    inc = _incompletos(texto)
    anterior = corte - pd.DateOffset(months=1) if corte is not None else None
    imaturos = inc | ({anterior} if anterior is not None else set())
    # T105/T107: "Como acertamos" só com mês maduro e com o mês avaliado escrito
    for feita, para in re.findall(rf"Como acertamos:\s*a previsão feita em ({M}) para (o mês seguinte|{M})", texto):
        if para == "o mês seguinte":
            out.append(_p(arq, "como_acertamos_mes_imaturo",
                          f"\"Como acertamos\" na redação anterior à T105 (\"feita em {feita} para o mês seguinte\"): "
                          "o mês avaliado não é dito e era o mês que ainda está chegando"))
        elif _mes(para) in imaturos or (anterior is not None and _mes(para) >= anterior):
            out.append(_p(arq, "como_acertamos_mes_imaturo",
                          f"\"Como acertamos\" avalia {para}, mês que ainda está chegando: o erro e o viés saem "
                          "exagerados (T105; usar o último mês maduro, T107)"))
    # T107: último mês fechado incompleto usado na comparação
    for mes in sorted(set(re.findall(rf"último mês fechado \(({M})\) teve", texto))):
        if _mes(mes) in inc:
            out.append(_p(arq, "ultimo_mes_incompleto",
                          f"\"o último mês fechado ({mes}) teve ...\" compara um mês que o próprio relatório diz que "
                          "ainda está chegando (T107: comparações só com meses maduros)"))
    # T106: alertas no último mês maduro; mês imaturo só com aviso explícito
    alertas = set(re.findall(rf"caíram mais de 20%\s*em ({M})", texto))
    alertas |= set(re.findall(rf"\bclientes em ({M})", texto))
    alertas |= set(re.findall(rf"queda acima de 20% em ({M})", texto))
    for mes in sorted(alertas):
        if _mes(mes) in imaturos and not re.search(rf"alertas são de {re.escape(mes)}, mês ainda incompleto", texto):
            out.append(_p(arq, "alertas_mes_imaturo",
                          f"alertas de queda em {mes}, mês que ainda está chegando, sem aviso: parte das quedas é "
                          "lançamento atrasado (T106: alerta no último mês com 90% ou mais lançado)"))
    # T107: o KPI 2 está na mesma entrega
    if tem_vendas and re.search(r"Fora desta versão:[^.]*?(KPI 2|vendas/faturamento)", texto):
        out.append(_p(arq, "fora_desta_versao_kpi2",
                      "\"Fora desta versão\" cita a previsão de vendas/faturamento (KPI 2), mas os relatórios de "
                      "vendas estão na mesma entrega (T107)"))
    # T105: apêndice com forecast_vendas de outra rodada
    cortes = dict(re.findall(r"<tr><td>(?:<code>)?(forecast_consumo|forecast_vendas)(?:</code>)?</td>(?:<td[^>]*>[^<]*</td>){4}"
                             r"<td[^>]*>([^<]*)</td></tr>", h))
    fc, fv = (cortes.get(k, "").strip() for k in ("forecast_consumo", "forecast_vendas"))
    if fc and fv and "—" not in (fc, fv) and fc != fv:
        out.append(_p(arq, "forecast_vendas_outra_rodada",
                      f"o apêndice mostra forecast_vendas com corte {fv} e forecast_consumo com corte {fc}: o KPI 1 "
                      "leu o forecast_vendas da rodada anterior (T105)"))
    return list({(x["checagem"], x["mensagem"]): x for x in out}.values())


def _tabelas(h: str) -> list[tuple[list[str], list[list[str]]]]:
    out = []
    for tb in re.findall(r"<table\b.*?</table>", _sem_scripts(h), flags=re.S | re.I):
        cab = [_limpo(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", tb, flags=re.S)]
        linhas = [[_limpo(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, flags=re.S)]
                  for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", tb, flags=re.S)]
        out.append((cab, [x for x in linhas if x]))
    return out


def _regras_tabelas(h: str, arq: str) -> list[dict]:
    """Valor cru de pandas/Python em célula e coluna de percentual mostrada como fração (0,7 em vez de 70%)."""
    out = []
    tabs = _tabelas(h)
    crus = sorted({c for _, ls in tabs for linha in ls for c in linha if c in VALORES_CRUS})
    if crus:
        out.append(_p(arq, "valor_cru", f"tabela com valor cru ({', '.join(crus)}): formatar (vazio = \"—\", "
                                        "booleano = sim/não)"))
    for cab, linhas in tabs:
        for j, nome in enumerate(cab):
            if not ("pct" in nome.lower() or "%" in nome):
                continue
            vals = [ls[j] for ls in linhas if j < len(ls) and ls[j] not in ("", "—")]
            nums = [v for v in vals if re.fullmatch(r"-?\d+(,\d+)?", v)]
            if not nums or len(nums) != len(vals):
                continue
            x = [float(v.replace(",", ".")) for v in nums]
            if all(abs(v) <= 1 for v in x) and any(v != 0 for v in x):
                out.append(_p(arq, "percentual_como_fracao",
                              f"coluna '{nome}' mostra fração crua ({', '.join(nums[:3])}) em vez de % (T112)"))
    return out


def _regras_vendas_tecnico(h: str, arq: str = "vendas_tecnico.html") -> list[dict]:
    out = []
    i = h.find("<h2>H1")
    if i >= 0:
        j = h.find("</section>", i)
        t = _texto(h[i:j if j > 0 else i + 3000])
        if re.search(r"(?<![\d,])0% são de clientes", t) and re.search(r"(?<![\d,])0% do valor", t):
            out.append(_p(arq, "h1_zero_sem_diagnostico",
                          "H1 mostra 0% / 0% sem dizer quantas oportunidades havia: com poucas ou nenhuma, mostrar "
                          "\"—\" e o motivo (T112)"))
    return out + _regras_tabelas(h, arq)


def _payload(h: str) -> dict | None:
    m = re.search(r'<script id="payload" type="text/plain">([^<]+)</script>', h)
    if not m:
        return None
    try:
        return json.loads(gzip.decompress(base64.b64decode(m.group(1))))
    except (ValueError, OSError):
        return None


def _regra_diario(dia: dict | None, arq: str = "consumo_executivo.html") -> list[dict]:
    """T104: no mês corrente, o esperado até a leitura desconta o atraso de lançamento (fica abaixo dos dias corridos)."""
    if not dia or not dia.get("tot") or not dia.get("ndias"):
        return []
    try:
        p50, esp = float(dia["tot"]["p50"][0]), float(dia["tot"]["esp"][0])
    except (KeyError, IndexError, TypeError, ValueError):
        return []
    cal = int(dia["dias"]) / int(dia["ndias"])
    if not p50 > 0 or esp < 0.999 * p50 * cal:
        return []
    return [_p(arq, "diario_sem_atraso",
               f"mês corrente (leitura {dia.get('leitura')}, {dia['dias']} de {dia['ndias']} dias): esperado até a "
               f"leitura = {_n(esp)} = {esp / p50:.0%} do previsto, igual aos dias corridos; o atraso normal de "
               "lançamento não foi descontado (T104) e ritmo, projeção e alertas do mês saem pessimistas")]


def _norm(r: str) -> str:
    r = unicodedata.normalize("NFKD", str(r)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", r.lower())


def _regra_rotulos(dims: dict | None, arq: str) -> list[dict]:
    """Opções de filtro que só diferem em caixa, acento, espaço ou pontuação viram dois itens no filtro (T115)."""
    out = []
    for chave, vals in (dims or {}).items():
        if not isinstance(vals, list):
            continue
        grupos: dict[str, list[str]] = {}
        for v in vals:
            if isinstance(v, str):
                grupos.setdefault(_norm(v), []).append(v)
        dup = [g for g in grupos.values() if len(g) > 1]
        if dup:
            out.append(_p(arq, "rotulos_quase_duplicados",
                          f"filtro '{chave}' com rótulos quase iguais: " + "; ".join(" × ".join(g) for g in dup)
                          + ": aparecem como dois itens no filtro (padronizar o rótulo na origem; segmentos do Zoho: T115)"))
    return out


def _dados_vendas(h: str) -> dict | None:
    m = re.search(r"window\.ALS_VENDAS=(\{.*?\});?\s*</script>", h, flags=re.S)
    try:
        return json.loads(m.group(1)) if m else None
    except ValueError:
        return None


def _regras_auditoria(h: str, arq: str = "auditoria.html") -> list[dict]:
    t = _texto(h)
    return [_p(arq, "auditoria_texto_antigo",
               f"auditoria com texto antigo \"{x}\": não há modelo semântico (D40) e as saídas são tabelas als_fc_* "
               "(D27); regerar com o código atual (T109)") for x in AUDITORIA_PROIBIDO if x in t]


# ---------------------------------------------------------------- T136: linguagem (estrangeirismo e jargão)
_SCRIPTS_FORA = ("plotly-embutido", "payload", "als-totais", "report-meta")   # biblioteca e dados (lidos à parte)
_CHAVES_FORA = {"nome", "id", "versao", "corte", "meses", "periodo", "leitura", "key", "cli_nome", "type", "mode",
                "nome_lab", "kpi", "sent", "un", "kr_corte",   # T165: dado (laboratório da unidade) e códigos internos
                "fill", "fillcolor", "color", "hoverinfo", "textposition", "orientation", "xref", "yref", "barmode",
                "tickformat", "hoverformat", "family", "dash", "yanchor", "xanchor", "rangemode", "x", "y", "z"}
_NAO_TEXTO = r"\d[\d\-T:.]*|#[0-9A-Fa-f]{3,8}|rgba?\([^)]*\)"   # data, número ou cor
_IDENT = re.compile(r"[a-z0-9_\-.#:/]*|" + _NAO_TEXTO)   # no JavaScript: também chave, classe CSS e id
_DADO = re.compile(_NAO_TEXTO)


def _literais_js(js: str) -> list[str]:
    """Textos ('...', "..." e `...`) de um código JavaScript. Em template, cada ${...} vira espaço (e o código dentro
    dele é lido também). Comentários e expressões regulares (/.../) ficam de fora."""
    out: list[str] = []
    n = len(js)

    def ler(i: int, fecha: bool) -> int:          # código normal até o fim (ou até a "}" que fecha um ${)
        prof, ant = 0, "("
        while i < n:
            c = js[i]
            if c in "'\"":
                j, buf = i + 1, []
                while j < n and js[j] != c:
                    buf.append(js[j:j + 2] if js[j] == "\\" else js[j])
                    j += 2 if js[j] == "\\" else 1
                out.append("".join(buf))
                i, ant = j + 1, "a"
                continue
            if c == "`":
                i, ant = tpl(i + 1), "a"
                continue
            if js.startswith("//", i):
                i = js.find(chr(10), i)
                i = n if i < 0 else i
                continue
            if js.startswith("/*", i):
                i = js.find("*/", i)
                i = n if i < 0 else i + 2
                continue
            if c == "/" and ant in "(,=:[!&|?{};+-*%<>~^":   # expressão regular
                j, classe = i + 1, False
                while j < n and (js[j] != "/" or classe):
                    classe = (classe or js[j] == "[") and js[j] != "]"
                    j += 2 if js[j] == "\\" else 1
                i, ant = j + 1, "a"
                continue
            if c == "{":
                prof += 1
            elif c == "}":
                if fecha and prof == 0:
                    return i + 1
                prof -= 1
            if not c.isspace():
                ant = c
            i += 1
        return i

    def tpl(i: int) -> int:                        # template literal até a crase que fecha
        buf = []
        while i < n and js[i] != "`":
            if js.startswith("${", i):
                buf.append(" ")
                i = ler(i + 2, True)
                continue
            buf.append(js[i:i + 2] if js[i] == "\\" else js[i])
            i += 2 if js[i] == "\\" else 1
        out.append("".join(buf))
        return i + 1

    ler(0, False)
    return out


def _strings(obj, chave: str = "") -> list[str]:
    """Textos de um JSON (rótulos dos dados e dos gráficos), sem os campos que não são texto para o leitor."""
    if isinstance(obj, dict):
        return [s for k, v in obj.items() if k not in _CHAVES_FORA for s in _strings(v, k)]
    if isinstance(obj, list):
        return [s for v in obj for s in _strings(v, chave)]
    return [obj] if isinstance(obj, str) else []


def _visivel(s: str, rx: re.Pattern = _DADO) -> str | None:
    s = _limpo(s.replace("<br>", " "))
    s = re.sub(r"%\{[^}]*\}", " ", s).strip()               # campos do hovertemplate do Plotly
    return None if not s or rx.fullmatch(s) else s


def textos_visiveis(h: str) -> str:
    """Todo texto que o leitor pode ver no HTML `h`: a página, os textos do JavaScript do relatório, os rótulos dos
    dados embutidos (payload do consumo, ALS_VENDAS) e dos gráficos estáticos. Sem <code> e sem a biblioteca Plotly."""
    h = re.sub(r"<code\b[^>]*>.*?</code>", " ", h, flags=re.S | re.I)
    partes, js = [_texto(h)], []
    for attrs, corpo in re.findall(r"<script\b([^>]*)>(.*?)</script>", h, flags=re.S | re.I):
        if re.search(r"\bid=[\"'](%s)[\"']" % "|".join(_SCRIPTS_FORA), attrs) or "src=" in attrs:
            continue
        if "application/json" in attrs:
            try:
                partes += _strings(json.loads(corpo.replace("<\\/", "</")))
            except ValueError:
                pass
            continue
        m = re.match(r"\s*window\.ALS_VENDAS=(\{.*?\});?\s*$", corpo, flags=re.S)
        if m:
            partes += _strings(_dados_vendas(f"<script>{corpo}</script>") or {})
            continue
        js += _literais_js(corpo)
    partes += _strings(_payload(h) or {})
    return " · ".join([v for v in map(_visivel, partes) if v] + [v for x in js if (v := _visivel(x, _IDENT))])


def _regra_linguagem(h: str, arq: str) -> list[dict]:
    """T136: estrangeirismo nos 4 relatórios e jargão técnico nos executivos (lista do glossário único)."""
    executivo = "executivo" in arq
    out = []
    for grupo, termos in glossario.achados(textos_visiveis(h), executivo).items():
        lst = "; ".join(f"\"{t}\" {n}×" + (f" (→ {s})" if (s := glossario.sugestao(t, executivo)) else "")
                        for t, n in termos.items())
        quem = "nos executivos" if grupo == "jargao" else "nos relatórios"
        out.append(_p(arq, grupo, f"{sum(termos.values())} termo(s) fora do glossário {quem} (T136): {lst}"))
    return out


def qualidade_relatorios(pasta: Path, auditoria: Path | None = None) -> list[dict]:
    """T116: problemas de texto e formatação nos HTML de `pasta` e em `auditoria` (padrão: `auditoria.html` em
    `pasta` ou na pasta de cima). Lista vazia = aprovado. Arquivo ausente não conta aqui (é do T96)."""
    pasta = Path(pasta)
    out: list[dict] = []
    tem_vendas = any(totais_relatorio.resolver(pasta, a) for a in RELATORIOS[2:])
    for arq in RELATORIOS:
        f = totais_relatorio.resolver(pasta, arq)   # T157: aceita nome com carimbo
        if f is None:
            continue
        h = f.read_text(encoding="utf-8")
        out += _regra_linguagem(h, arq)
        if arq == "consumo_tecnico.html":
            out += _regras_consumo_tecnico(_texto(h), h, _corte(h), tem_vendas, arq)
            out += _regras_tabelas(h, arq)
        elif arq == "vendas_tecnico.html":
            out += _regras_vendas_tecnico(h, arq)
        else:
            out += _regras_tabelas(h, arq)
            if arq == "consumo_executivo.html":
                pl = _payload(h) or {}
                out += _regra_diario(pl.get("dia"), arq) + _regra_rotulos(pl.get("dims"), arq)
            else:
                out += _regra_rotulos((_dados_vendas(h) or {}).get("dims"), arq)
    if auditoria is None:
        auditoria = next((a for a in (pasta / "auditoria.html", pasta.parent / "auditoria.html") if a.exists()), None)
    if auditoria is not None and Path(auditoria).exists():
        out += _regras_auditoria(Path(auditoria).read_text(encoding="utf-8"), Path(auditoria).name)
    return out


def _imprimir_qualidade(q: list[dict]) -> None:
    print(f"\nqualidade dos HTML: {'OK' if not q else f'REVISAR ({len(q)} problema(s))'}")
    for p in q:
        print(f"  - {p['arquivo']} [{p['checagem']}]: {p['mensagem']}")


if __name__ == "__main__":
    sys.exit(main())
