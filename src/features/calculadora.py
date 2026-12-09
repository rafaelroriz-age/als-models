"""Calculadora de amostras (v8 out/2022, v9 maio/2026) reproduzida em Python: regra do potencial por família de equipamento.

Regra por família: amostras/ano = máquinas × Σ_compartimentos ⌊uso_ano / intervalo_compartimento⌋,
onde uso_ano = horas trabalhadas, ou km rodados quando horas ≤ 1 (caminhões).
Faturamento (dealer) = amostras × conversão × ticket.
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path

import pandas as pd

PADRAO_ARQUIVO = "Calculadora de amostras v*.xlsx"
_RE_VERSAO = re.compile(r"Calculadora de amostras v(\d+)", re.IGNORECASE)
PASTA_PADRAO = Path(__file__).resolve().parents[2]
TICKET_PADRAO = 1950.0
CONVERSAO_PADRAO = 0.05
ABAS_SETOR = {
    "CONST-MIN-Calc Real base prevt": "Construção/Mineração",
    "AGRO-Calc Real base preventiva": "Agro",
    "FLORESTA-Calc Real base prevent": "Florestal",
}
_ROTULOS = {
    "maquinas": ("TOTAL DE MÁQUINAS", "MÁQUINAS"),
    "horas": ("HORAS TRABALHADAS",),
    "meses": ("MESES TRABALHADOS",),
    "total": ("QUANTIDADE AMOSTRAS POR ANO",),
    "km": ("KM",),
}
_PARADA = ("PONTO DE COLETA", "TOTAL DE MÁQUINAS", "MÁQUINAS", "QUANTIDADE", "HORAS", "MESES", "KM")


def coletas_compartimento(uso_ano: float, intervalo: float) -> int:
    if not intervalo or intervalo <= 0 or uso_ano is None:
        return 0
    return math.floor(uso_ano / intervalo)


def amostras_ano(maquinas: float, uso_ano: float, intervalos: list[float]) -> float:
    return maquinas * sum(coletas_compartimento(uso_ano, i) for i in intervalos)


def amostras_3_por_compartimento(maquinas: float, n_compartimentos: int) -> float:
    return n_compartimentos * 3 * maquinas


def faturamento_dealer(amostras: float, conversao: float = CONVERSAO_PADRAO, ticket: float = TICKET_PADRAO) -> float:
    return amostras * conversao * ticket


def msc_amostras_ano(frota: float, horas_ano: float = 500, amostras_por_ciclo: float = 12, ciclo_h: float = 1000) -> float:
    """Aba MSC: amostras/ano = horas/ano ÷ ciclo × amostras por ciclo × frota."""
    return horas_ano / ciclo_h * amostras_por_ciclo * frota


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _rotulo(v) -> str:
    return " ".join(str(v).upper().split()) if v is not None else ""


def _uso(params: dict) -> float:
    horas = params.get("horas") or 0
    return horas if horas > 1 else (params.get("km") or 0)


def versao_da_planilha(path: str | Path) -> str:
    """'Calculadora de amostras v9 - ....xlsx' -> 'v9'."""
    m = _RE_VERSAO.search(Path(path).name)
    if not m:
        raise ValueError(f"nome sem versão (esperado 'Calculadora de amostras vN'): {Path(path).name}")
    return f"v{int(m.group(1))}"


def calculadoras(pasta: str | Path | None = None) -> dict[str, Path]:
    """Todas as versões na pasta, da mais antiga para a mais nova (pelo número, não pelo texto)."""
    pasta = Path(pasta or os.environ.get("ALS_PASTA_PLANILHAS", PASTA_PADRAO))
    achadas: dict[str, Path] = {}
    for p in pasta.glob(PADRAO_ARQUIVO):
        v = versao_da_planilha(p)
        if v in achadas:
            raise ValueError(f"duas planilhas {v} em {pasta}: {achadas[v].name} e {p.name}")
        achadas[v] = p
    return dict(sorted(achadas.items(), key=lambda kv: int(kv[0][1:])))


def achar_calculadora(pasta: str | Path | None = None, versao: str | None = None) -> Path:
    """Arquivo da Calculadora. ALS_CALCULADORA (caminho completo) tem prioridade; sem ela, a versão pedida
    ou, por padrão, a mais nova da pasta (ALS_PASTA_PLANILHAS ou raiz do repositório)."""
    env = os.environ.get("ALS_CALCULADORA")
    if env:
        return Path(env)
    achadas = calculadoras(pasta)
    if not achadas:
        raise FileNotFoundError(f"nenhuma '{PADRAO_ARQUIVO}' em {pasta or PASTA_PADRAO}")
    if versao is None:
        return next(reversed(achadas.values()))
    return achadas[versao]


def ler_calculadora(path: str | Path, versao: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna (blocos, compartimentos), ambos com a coluna `versao` na primeira posição.
    Usa valores calculados da planilha só para validar a reprodução."""
    import openpyxl

    versao = versao or versao_da_planilha(path)

    wv = openpyxl.load_workbook(path, data_only=True)
    blocos, comps = [], []
    for aba, setor in ABAS_SETOR.items():
        ws = wv[aba]
        ocorrencias: dict[int, int] = {}
        for row in ws.iter_rows():
            for cel in row:
                if _rotulo(cel.value) != "PONTO DE COLETA":
                    continue
                r, c = cel.row, cel.column
                variante_idx = ocorrencias.get(c, 0)
                ocorrencias[c] = variante_idx + 1
                params, linha_maquinas = {}, None
                for rr in range(r - 1, max(r - 9, 0), -1):
                    lab = _rotulo(ws.cell(rr, c).value)
                    for k, pref in _ROTULOS.items():
                        if k not in params and any(lab.startswith(p) for p in pref):
                            params[k] = _num(ws.cell(rr, c + 2).value)
                            if k == "maquinas":
                                linha_maquinas = rr
                familia = ws.cell(linha_maquinas - 1, c).value if linha_maquinas else None
                detalhe = ws.cell(linha_maquinas - 1, c + 1).value if linha_maquinas else None
                detalhe = None if _num(detalhe) is not None else detalhe
                uso = _uso(params)
                linhas = []
                for rr in range(r + 1, r + 16):
                    lab = _rotulo(ws.cell(rr, c).value)
                    if not lab:
                        continue
                    proximo = _rotulo(ws.cell(rr + 1, c).value)
                    if (any(lab.startswith(p) for p in _PARADA) or lab == _rotulo(familia)
                            or any(proximo.startswith(p) for p in _ROTULOS["maquinas"])):
                        break
                    intervalo = _num(ws.cell(rr, c + 1).value)
                    coletas_planilha = _num(ws.cell(rr, c + 2).value)
                    linhas.append((rr, str(ws.cell(rr, c).value).strip(), intervalo, coletas_planilha))
                # "3 amostra/comp.ano" fica na coluna do intervalo, logo após o bloco "com diesel"
                tres = None
                for rr in range(r + 1, r + 16):
                    if _rotulo(ws.cell(rr, c + 1).value).startswith("3 AMOSTRA"):
                        tres = _num(ws.cell(rr, c + 2).value)
                        break
                maquinas = params.get("maquinas") or 0
                calc = sum(coletas_compartimento(uso, i) if i else (cp or 0) for _, _, i, cp in linhas) * maquinas
                variante = ["sem_diesel", "com_diesel"][min(variante_idx, 1)]
                blocos.append({
                    "aba": aba, "setor": setor, "familia": str(familia).strip() if familia else None,
                    "detalhe": detalhe, "variante": variante, "maquinas": maquinas,
                    "horas_ano": params.get("horas"), "km_ano": params.get("km"), "meses_ano": params.get("meses"),
                    "n_compartimentos": len(linhas), "amostras_ano_planilha": params.get("total"),
                    "amostras_ano_python": calc, "amostras_3_por_comp_planilha": tres if variante == "com_diesel" else None,
                })
                for rr, nome, intervalo, cp in linhas:
                    comps.append({
                        "aba": aba, "setor": setor, "familia": blocos[-1]["familia"], "variante": variante,
                        "linha": rr, "compartimento": nome, "intervalo": intervalo, "coletas_planilha": cp,
                        "coletas_python": coletas_compartimento(uso, intervalo) if intervalo else cp,
                    })
    b = pd.DataFrame(blocos)
    b["reproduz"] = (b["amostras_ano_planilha"].fillna(-1) == b["amostras_ano_python"]) | (
        b["amostras_ano_planilha"].isna() & (b["amostras_ano_python"] == 0))
    c = pd.DataFrame(comps)
    b.insert(0, "versao", versao)
    c.insert(0, "versao", versao)
    return b, c


_CHAVE_DIFF = ["aba", "familia", "variante", "compartimento"]


def diff_versoes(comps: pd.DataFrame, antiga: str = "v8", nova: str = "v9") -> pd.DataFrame:
    """Compara o intervalo de cada compartimento entre duas versões da Calculadora (docs_fabric/38 §1).

    Chave: aba + família + variante + compartimento + `ordem`, a posição da ocorrência desse compartimento
    dentro da chave na ordem do arquivo. A `ordem` separa famílias repetidas na aba (Trator de pneu, Forwarder,
    Harvester), em que o mesmo MOTOR aparece em mais de um bloco.

    Motivos (só linhas que diferem): `intervalo_mudou`; `vazio_<versao>` (célula vazia numa versão só);
    `so_<versao>` (compartimento que existe em uma versão e não na outra); `vazio_nas_duas` (sem diferença, marcado
    para conferir). Iguais não entram."""
    for v in (antiga, nova):
        if not (comps["versao"] == v).any():
            raise ValueError(f"sem compartimentos da versão {v}")
    lados = {}
    for v in (antiga, nova):
        c = comps[comps["versao"] == v].copy()
        c["ordem"] = c.groupby(_CHAVE_DIFF).cumcount()
        lados[v] = c[_CHAVE_DIFF + ["ordem", "setor", "intervalo"]].rename(
            columns={"intervalo": f"intervalo_{v}", "setor": f"setor_{v}"})
    m = lados[antiga].merge(lados[nova], on=_CHAVE_DIFF + ["ordem"], how="outer", indicator=True)
    m["setor"] = m[f"setor_{antiga}"].fillna(m[f"setor_{nova}"])
    a, n = m[f"intervalo_{antiga}"], m[f"intervalo_{nova}"]
    motivo = pd.Series(None, index=m.index, dtype=object)
    motivo[m["_merge"] == "left_only"] = f"so_{antiga}"
    motivo[m["_merge"] == "right_only"] = f"so_{nova}"
    ambos = m["_merge"] == "both"
    motivo[ambos & a.isna() & n.notna()] = f"vazio_{antiga}"
    motivo[ambos & a.notna() & n.isna()] = f"vazio_{nova}"
    motivo[ambos & a.notna() & n.notna() & (a != n)] = "intervalo_mudou"
    m["motivo"] = motivo
    # vazio nas duas versões: não mudou, mas é célula a verificar (marcada, não some do arquivo)
    m.loc[ambos & a.isna() & n.isna(), "motivo"] = "vazio_nas_duas"
    saida = m[m["motivo"].notna()][["aba", "setor", "familia", "variante", "compartimento", "ordem",
                                    f"intervalo_{antiga}", f"intervalo_{nova}", "motivo"]]
    return saida.sort_values(["aba", "familia", "variante", "ordem", "compartimento"], kind="stable").reset_index(drop=True)


def frequencia_coleta(blocos: pd.DataFrame, comps: pd.DataFrame, versao: str | None = None) -> pd.DataFrame:
    """Uma linha por compartimento de cada bloco (família × detalhe × variante): intervalo, coletas/ano por máquina,
    uso anual (h ou km), meses de uso e nº de compartimentos cadastrados (denominador da aderência, 37 R2).

    `comps` não traz o detalhe, e a mesma família repete na aba (Trator de pneu, Harvester, Forwarder): os
    compartimentos são atribuídos aos blocos pela ordem, com `n_compartimentos` como tamanho de cada fatia.
    `familia_equipamento_id` fica vazio: o S360 só tem o código, sem nome de família (docs_fabric/14 §2)."""
    versao = versao or blocos["versao"].iloc[-1]
    b = blocos[blocos["versao"] == versao].reset_index(drop=True)
    c = comps[comps["versao"] == versao].reset_index(drop=True)
    if int(b["n_compartimentos"].sum()) != len(c):
        raise ValueError(f"{versao}: {int(b['n_compartimentos'].sum())} compartimentos nos blocos, {len(c)} nas linhas")
    linhas, i = [], 0
    for _, bl in b.iterrows():
        n = int(bl["n_compartimentos"])
        fatia = c.iloc[i:i + n]
        i += n
        if not (fatia["aba"].eq(bl["aba"]).all() and fatia["familia"].eq(bl["familia"]).all()
                and fatia["variante"].eq(bl["variante"]).all()):
            raise ValueError(f"{versao}: compartimentos fora de ordem em {bl['familia']} ({bl['variante']})")
        uso = _uso({"horas": bl["horas_ano"] if pd.notna(bl["horas_ano"]) else 0,
                    "km": bl["km_ano"] if pd.notna(bl["km_ano"]) else 0})
        sem_horas = (bl["horas_ano"] if pd.notna(bl["horas_ano"]) else 0) <= 1
        meses = bl["meses_ano"]
        for _, cp in fatia.iterrows():
            linhas.append({
                "versao": versao, "setor": bl["setor"], "aba": bl["aba"], "familia": bl["familia"],
                "detalhe": bl["detalhe"], "variante": bl["variante"], "compartimento": cp["compartimento"],
                "intervalo": cp["intervalo"], "unidade": "km" if sem_horas and (uso > 0 or (cp["intervalo"] or 0) >= 5000) else "h",
                "uso_ano": uso or None, "sem_uso_informado": not uso,
                "horas_ano": bl["horas_ano"], "km_ano": bl["km_ano"], "meses_ano": meses,
                "sazonal": bool(pd.notna(meses) and 0 < meses < 12), "coletas_ano": cp["coletas_python"],
                "n_compartimentos": n, "familia_equipamento_id": None, "de_para": "sem_de_para",
            })
    return pd.DataFrame(linhas)
