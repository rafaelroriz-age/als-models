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


# --- T154: de-para da família da Calculadora com familia_equipamento_id do S360 ---
# Palavras (sem acento, palavra inteira) buscadas no `modelo` do equipamento; chaves = `familia` do spec da Calculadora.
REGRAS_FAMILIA: dict[str, dict[str, tuple[str, ...]]] = {
    "Retroescavadeira": {"palavras": ("RETROESCAVADEIRA", "BACKHOE")},
    "Pá carregadeira": {"palavras": ("CARREGADEIRA", "WHEEL LOADER")},
    "Escavadeira": {"palavras": ("ESCAVADEIRA", "EXCAVATOR")},
    "Tratores de esteira": {"palavras": ("TRATOR DE ESTEIRA", "TRATOR ESTEIRA", "DOZER")},
    "Motoniveladora": {"palavras": ("MOTONIVELADORA", "MOTOGRADER"), "excluir": ("6WD",)},
    "Motoniveladora com 6WD": {"palavras": ("6WD",), "exigir": ("MOTONIVELADORA", "MOTOGRADER")},
    "TRATOR DE PNEU": {"palavras": ("TRATOR", "TRACTOR"), "excluir": ("ESTEIRA", "5000", "CAMINHAO")},
    "TRATOR DE PNEU (5000)": {"palavras": ("5000",), "exigir": ("TRATOR", "TRACTOR")},
    "COLHEITADEIRA": {"palavras": ("COLHEITADEIRA", "COMBINE")},
    "COLHEDORA DE CANA": {"palavras": ("COLHEDORA", "CANE HARVESTER"), "excluir": ("ALGODAO",)},
    "COTTON PICKER": {"palavras": ("COTTON", "ALGODAO")},
    "PULVERIZADOR": {"palavras": ("PULVERIZADOR", "SPRAYER")},
    "MOTO-BOMBA": {"palavras": ("MOTOBOMBA", "MOTO BOMBA")},
    "UTILITÁRIO": {"palavras": ("UTILITARIO", "UTV")},
    "Manipulador": {"palavras": ("MANIPULADOR", "TELEHANDLER", "TELESCOPIC")},
    "FORWARDER": {"palavras": ("FORWARDER",)},
    "HARVESTER": {"palavras": ("HARVESTER",), "excluir": ("CANE",)},
    "SKIDDER": {"palavras": ("SKIDDER",)},
    "FELLER": {"palavras": ("FELLER", "BUNCHER")},
    "CAMINHÕES": {"palavras": ("CAMINHAO", "TRUCK", "CAVALO MEC", "CAVALO MECANICO"), "excluir": ("CANA", "LINHA")},
    "CAMINHÕES CANA": {"palavras": ("CANA",), "exigir": ("CAMINHAO", "TRUCK", "TRANSBORDO")},
    "PLATAFORMAS?": {"palavras": ("PLATAFORMA", "MANLIFT")},
}

# T154 (16/12/2026): na saída da T153 o `modelo` quase nunca traz o tipo da máquina, e sim o código comercial
# (5080E, CH570, 310P, 524K, PC210). Expressões sobre o modelo normalizado (sem acento, maiúsculas, pontuação vira
# espaço), por linha de produto conhecida; `^...$` = o modelo inteiro é o código (números soltos como "320").
# Código vale antes da palavra ("COLHEITADEIRA ... CP690" é cotton picker). Nenhum id do S360 entra aqui.
CODIGOS_FAMILIA: dict[str, dict[str, tuple[str, ...]]] = {
    "Retroescavadeira": {"re": (r"\b(310|315|410|710) ?(K|L|P|G|J|SJ|SK|SL|SG)\b", r"\b[34]CX\b",
                                r"\b(570|580|590) ?(N|M|L|SN|SM|SL|ST|SR)\b", r"\bB ?(90|95|100|110|115) ?[A-C]\b",
                                r"\b(416|420|428|432|444) ?[A-F]\d?\b", r"\bRD ?40\d\b")},
    "Pá carregadeira": {"re": (r"\b(344|444|524|544|624|644|724|744|824|844) ?[A-Z]{1,2}\b",
                               r"\bL ?(20|25|30|35|45|50|60|70|90|110|120|150|180|220|260|350) ?[A-H]\b",
                               r"\b(906|907|908|914|924|926|928|930|938|950|962|966|972|980|982|988|990|992) ?[A-M]{1,2}\d?\b",
                               r"\bWA ?\d{3}\b", r"\b(521|621|721|821|921) ?[A-G]\b",
                               r"\bW ?(20|50|60|80|110|130|170|190|191|270) ?[A-D]\b", r"\bCLG ?\d{3}\b",
                               r"\bLG ?9\d{2}\b", r"\bLW ?\d{3}\b", r"\bHL ?\d{3}\b")},
    "Escavadeira": {"re": (r"^3(0[5-9]|1[1-9]|2\d|3\d|4\d|5\d|7\d|90)( ?[A-Z]{1,2}\d?)?( (L|LC|GC|NG|ME))?$",
                           r"\b(130|135|160|180|200|210|225|250|290|300|350|380|470) ?[GP] ?(LC)?\b",
                           r"\bEC ?\d{2,3}", r"\bPC ?\d{2,4}", r"\bZX ?\d{2,3}", r"\bDX ?\d{3} ?(LC|LCA|LL|NLC)",
                           r"\bCX ?\d{2,3}\b", r"\b(R|HX) ?\d{3} ?(LC|NLC)", r"\bXE ?\d{2,3}\b",
                           r"\bSK ?\d{2,3}\b", r"\bR ?9\d{2}\b", r"\bECR ?\d{2,3}", r"\bSY ?\d{2,3}[A-Z]?\b")},
    "Tratores de esteira": {"re": (r"\bD ?(3|4|5|6|7|8|9|10|11) ?[CGHKMNRT]\d?\b", r"\bD ?\d{2,3} ?(EX|PX|E|P|A)\b",
                                   r"\b(450|550|650|700|750|850|950|1050) ?[CGHJKLP]\b", r"\b(1150|1650|2050) ?[A-Z]\b")},
    "Motoniveladora": {"re": (r"\b(120|135|140|143|160|163|12|14|16|24) ?[GHKM]\d?\b", r"^(120|140|160)$",
                              r"\b(620|622|670|770) ?[GP]\b", r"\bRG ?\d{3}", r"\bGD ?\d{3}", r"\b(845|865|885) ?[AB]\b",
                              r"\bG ?9[0-9]{2}\b"), "excluir": (r"\b6WD\b",)},
    "Motoniveladora com 6WD": {"re": (r"\b(672|772|872) ?[GP]\b", r"\b6WD\b")},
    "TRATOR DE PNEU": {"re": (r"\b[6-9]\d{3} ?(J|M|R|RT|RX|D)\b", r"\b[6-9]R ?\d{3}\b", r"\bT[5-9] ?\d{2,3}\b",
                              r"\bTM ?\d{3}\b", r"\bMF ?\d{3,4}\b", r"\b(BH|BM) ?\d{3}\b",
                              r"\b(PUMA|MAGNUM|FARMALL|STEIGER|QUADTRAC|MAXXUM)\b")},
    "TRATOR DE PNEU (5000)": {"re": (r"\b5\d{3} ?(E|EN)\b",)},
    "COLHEITADEIRA": {"re": (r"\bS ?(540|550|660|670|680|690|760|770|780|790)\b", r"\bSTS\b", r"\bCR ?\d",
                             r"\b(4130|5130|6130|7130|7150|8120|8230|8250|9230|9250)\b", r"\bAXIAL\b")},
    "COLHEDORA DE CANA": {"re": (r"\bC ?H? ?[5-9][57]0\b", r"\b352[02]\b", r"\bAUSTOFT\b",
                                 r"\bA ?(4000|7000|7700|8000|8010|8800|8810|8900|9000)\b")},
    "COTTON PICKER": {"re": (r"\bCP? ?(690|770)\b", r"\b(7760|7460|9970|9996)\b")},
    "PULVERIZADOR": {"re": (r"\b(M|R|PV)? ?4(025|030|038|040|045|630|730|830|930) ?(DN|N)?\b",
                            r"\b(UNIPORT|IMPERADOR|PATRIOT|DEFENSOR)\b")},
    "MOTO-BOMBA": {"re": ()},
    "UTILITÁRIO": {"re": (r"\bGATOR\b", r"\bRANGER\b")},
    "Manipulador": {"re": (r"\bMT ?X? ?\d{3,4}\b", r"\bMLT\b",
                           r"\b(520|525|526|527|530|531|535|536|540|541|550|560) (40|50|60|70|95|110|125|140|170|180)\b",
                           r"\bTH ?\d{3}\b")},
    "FORWARDER": {"re": (r"\b8[3-9]5( \d)?\b", r"\b(1010|1110|1210|1410|1510|1910|2010) ?[A-H]\b",
                         r"\b(ELEPHANT|BUFFALO|ELK|WISENT|MAMMOTH|BISON|GAZELLE)\b", r"\b1075 ?[A-C]?\b")},
    "HARVESTER": {"re": (r"\b(ERGO|BEAR|SCORPION|BEAVER|COBRA)\b", r"\b(1070|1170|1270|1470) ?[A-H]\b",
                         r"\b9[0-5]1( \d|XC)?\b", r"\b(2144|2154|2156|3156) ?[GH]?\b",
                         r"\b(853|859|953) ?MH\b", r"\bH ?(822|845|855|860|870) ?[C-F]?\b")},
    "SKIDDER": {"re": (r"\b(540|548|640|648|748|848|948) ?[A-L]{1,2}\b", r"\b5(25|35|45|55) ?[A-D]\b",
                       r"\b6(10|25|30|32|35) ?[A-H]\b", r"\b768 ?[A-L]\b")},
    "FELLER": {"re": (r"\b(643|843|853|859|903|909|953|959) ?[GJKLM]?\b",
                      r"\b(L|LX)? ?(718|720|724|726|822|845|855|857|860|870|880) ?[C-F]?\b")},
    "CAMINHÕES": {"re": (r"\b(FH|FM|FMX|VM|NH|NL) ?\d{3}\b", r"\b(AXOR|ACTROS|ATEGO|ACCELO|ATRON|AROCS)",
                         r"\b(STRALIS|TECTOR|HI WAY|S WAY|TRAKKER|CONSTELLATION|DELIVERY|WORKER)\b",
                         r"\b(VW|VOLKSWAGEN)\b.*\b\d{2} \d{3}\b", r"\b[GPRS] ?\d{3} ?[AB] ?\dX\d\b",
                         r"\bK ?(380|440|460|480|520)\b", r"\bT ?(680|800|880)\b", r"\b(XF|CF) ?\d{3}\b",
                         r"\b7(7[0-7]|8[59]|9[3-7]) ?[A-G]\b", r"\bHD ?\d{3}\b", r"\b(830|930|960|980) ?E\b",
                         r"\bA ?(25|30|35|40|45|60) ?[D-J]\b", r"\bRK ?\d{3}\b", r"\bSKT ?\d{2,3}", r"\bXGA ?\d")},
    "CAMINHÕES CANA": {"re": ()},
    "PLATAFORMAS?": {"re": (r"\b\d{3,4} ?AJP?\b", r"\b\d{2,4} ?SJP?\b", r"\bZ ?\d{2} \d{2}\b(?! \d)", r"\bGS ?\d{4}\b", r"\bHA ?\d{2}[A-Z]*\b",
                            r"\bJCPT ?\d", r"\b(JLG|GENIE|HAULOTTE|SKYJACK)\b")},
}
# Caminhão com palavra de cana (transbordo, CCT, vinhaça) é da família Caminhões cana.
_CANA = r"\b(CANA|CANAVIEIRO|TRANSBORDO|TRANS|CCT|VINHACA|RODOTREM|TREMINHAO)\b"
# Famílias irmãs: o S360 não as separa (mesmo id); dividir o id entre elas não é "misto".
IRMAS = ({"TRATOR DE PNEU", "TRATOR DE PNEU (5000)"}, {"Motoniveladora", "Motoniveladora com 6WD"},
         {"CAMINHÕES", "CAMINHÕES CANA"})
MIN_EQUIPAMENTOS = 5      # equipamentos casados mínimos para o id entrar na família
MIN_PARCELA = 0.15        # parcela mínima da família nos equipamentos com modelo informado do id
_SEM_MODELO = {"", "VAZIO", "SN", "S N", "NI", "MODELO", "NAO INFORMADO", "SEM MODELO DEFINIDO", "XXXX", "XXX",
               "NAN", "NONE", "OTRO", "INDUSTRIAL", "SIN ESPECIFICAR", "NO LIST"}


def _norm(txt) -> str:
    import re
    import unicodedata
    if txt is None or (isinstance(txt, float) and pd.isna(txt)):
        return ""
    t = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]+", " ", t).strip()


def _tem(txt: str, palavras) -> bool:
    import re
    return any(re.search(rf"(?<![A-Z0-9]){re.escape(_norm(p))}(?![A-Z0-9])", txt) for p in palavras)


def casar_modelo(modelo) -> list[str]:
    """Famílias da Calculadora cujas palavras aparecem (inteiras, sem acento) no modelo; vazio se nenhuma."""
    t = _norm(modelo)
    if not t:
        return []
    return [f for f, r in REGRAS_FAMILIA.items()
            if _tem(t, r["palavras"]) and not _tem(t, r.get("excluir", ())) and (not r.get("exigir") or _tem(t, r["exigir"]))]


def casar_codigo(modelo) -> list[str]:
    """Famílias da Calculadora cujo código comercial aparece no modelo (`CODIGOS_FAMILIA`)."""
    import re
    t = _norm(modelo)
    if not t:
        return []
    return [f for f, r in CODIGOS_FAMILIA.items()
            if any(re.search(e, t) for e in r["re"]) and not any(re.search(e, t) for e in r.get("excluir", ()))]


def classificar_modelo(modelo) -> str | None:
    """Uma família da Calculadora para o modelo, ou None (sem modelo, desconhecido ou ambíguo).
    Código comercial primeiro; sem código, a palavra; caminhão com palavra de cana vira Caminhões cana."""
    import re
    t = _norm(modelo)
    if t in _SEM_MODELO:
        return None
    achadas = casar_codigo(t)
    if len(achadas) != 1:
        palavras = casar_modelo(t)
        achadas = palavras if len(palavras) == 1 else (achadas if len(achadas) == 1 else [])
    if len(achadas) != 1:
        return None
    if achadas[0] == "CAMINHÕES" and re.search(_CANA, t):
        return "CAMINHÕES CANA"
    return achadas[0]


def _tipo_s360(comp) -> set[str]:
    """Nome de compartimento da Calculadora → tipo de compartimento do S360 (`tipo_compartimento_traducao`)."""
    t = _norm(comp)
    tipos = set()
    if "MOTOR" in t:
        tipos.add("MOTOR DE COMBUSTAO")
    if "TRANSMISS" in t:
        tipos.add("TRANSMISSAO")
    if "HIDR" in t or t == "COMANDOS":
        tipos.add("HIDRAULICO")
    if "RADIADOR" in t or "ARREFECIMENTO" in t:
        tipos.add("RADIADOR")
    if "DIESEL" in t:
        tipos.add("GASOLEO")
    if not tipos or "DIF" in t:
        tipos.add("ENGRENAGENS")      # diferencial, redução, eixo, tandem, cubo, boogie, comando final, caixas
    return tipos


_TIPOS_NEUTROS = {"OLEO NOVO", "OLEO NOVO PARA MOTOR", "OLEO NOVO ENGRENAGENS", "DEF", "MASSA LUBRIFICANTE"}
_TIPOS_MOVEIS = {"MOTOR DE COMBUSTAO", "TRANSMISSAO", "HIDRAULICO", "RADIADOR", "GASOLEO", "ENGRENAGENS"}


def conferir_compartimentos(tipos_id: pd.Series, esperados: set[str] | None = None) -> str:
    """`tipos_id`: amostras por tipo de compartimento do S360 num id. `consistente` se ≥ 80% das amostras caem nos
    tipos de máquina móvel esperados (motor, transmissão, hidráulico, radiador, gasóleo, engrenagens) e o motor
    aparece; `inconsistente` se não; `sem_dado` sem amostras."""
    if tipos_id is None or not len(tipos_id) or tipos_id.sum() <= 0:
        return "sem_dado"
    s = tipos_id.groupby(tipos_id.index.map(_norm)).sum()
    s = s[~s.index.isin(_TIPOS_NEUTROS)]
    if s.sum() <= 0:
        return "sem_dado"
    esp = esperados or _TIPOS_MOVEIS
    dentro = s[s.index.isin(esp)].sum() / s.sum()
    motor = s.get("MOTOR DE COMBUSTAO", 0) / s.sum()
    return "consistente" if dentro >= 0.8 and motor >= 0.05 else "inconsistente"


_NIVEIS = ("baixa", "média", "alta")


def _nivel(p: float) -> str:
    return "alta" if p >= 0.9 else "média" if p >= 0.6 else "baixa"


def _rebaixar(c: str, n: int = 1) -> str:
    return _NIVEIS[max(_NIVEIS.index(c) - n, 0)]


def propor_de_para(modelos: pd.DataFrame, tipos: pd.DataFrame | None = None,
                   ativos: pd.DataFrame | None = None) -> pd.DataFrame:
    """Proposta de de-para (docs_fabric/38 §3.1). `modelos`: familia (= familia_equipamento_id), modelo, fabricante,
    equipamentos (saída `modelos_familia` da T153). Cada modelo vira uma família da Calculadora
    (`classificar_modelo`); por id, pureza = equipamentos casados à família ÷ equipamentos com modelo informado.
    O id entra na família com ≥ `MIN_EQUIPAMENTOS` casados e pureza ≥ `MIN_PARCELA`.

    Confiança do par (família, id): alta ≥ 0,9, média ≥ 0,6, baixa abaixo (contando junto as famílias irmãs, que o
    S360 não separa: a irmã menor no id fica no máximo média); id com outra família não irmã ≥ `MIN_PARCELA` = baixa
    (misto). `tipos` (tipo_compartimento × familia × n, saída da T153): compartimentos que não são de máquina móvel
    rebaixam um nível (e, com pureza < 0,6, o id sai: é indústria). Ids de confiança baixa vão para `ids_a_validar` quando
    a família tem outro id alto ou médio. Confiança da família = a do id com mais equipamentos casados, um nível abaixo se ids de
    confiança menor somam mais de 20% dos casados. `ativos` (equipamentos_ativos_familia): `equipamentos_cobertos` =
    ativos em 12 meses dos ids; sem ele, os equipamentos casados."""
    m = modelos.copy()
    m["eq"] = pd.to_numeric(m["equipamentos"], errors="coerce").fillna(0)
    m["calc"] = m["modelo"].map(classificar_modelo)
    m["inf"] = ~m["modelo"].map(_norm).isin(_SEM_MODELO)
    m["id"] = m["familia"].astype(str)
    inf_id = m[m["inf"]].groupby("id")["eq"].sum()
    por = m[m["calc"].notna()].groupby(["calc", "id"])["eq"].sum()
    irma = {f: g for g in IRMAS for f in g}
    tipos_por_id = None
    if tipos is not None and len(tipos):
        t = tipos.assign(id=tipos["familia"].astype(str), n=pd.to_numeric(tipos["n"], errors="coerce").fillna(0))
        tipos_por_id = t.groupby(["id", "tipo_compartimento"])["n"].sum()
    ativos_id = None
    if ativos is not None and len(ativos):
        a = ativos[ativos["periodo"] == "12m"] if "periodo" in ativos else ativos
        ativos_id = a.assign(id=a["familia"].astype(str)).groupby("id")["equipamentos"].sum()

    pares = []
    for (calc, i), eq in por.items():
        parcela = eq / inf_id.get(i, eq) if inf_id.get(i, 0) else 0.0
        if eq < MIN_EQUIPAMENTOS or parcela < MIN_PARCELA:
            continue
        outras = por.xs(i, level="id").drop(calc, errors="ignore") / inf_id[i]
        grupo = irma.get(calc, {calc})
        irmas_no_id = outras[outras.index.isin(grupo)]
        misto = bool((outras[~outras.index.isin(grupo)] >= MIN_PARCELA).any())
        conf = _nivel(parcela + irmas_no_id.sum())
        if len(irmas_no_id) and (irmas_no_id > parcela).any() and conf == "alta":
            conf = "média"                                    # irmã menor no mesmo id
        if misto:
            conf = "baixa"
        comp = "sem_dado"
        if tipos_por_id is not None and i in tipos_por_id.index.get_level_values(0):
            comp = conferir_compartimentos(tipos_por_id.xs(i, level="id"))
        if comp == "inconsistente":
            if parcela < 0.6:
                continue                                      # poucos modelos casados e compartimentos de indústria
            conf = _rebaixar(conf)
        pares.append(dict(calc=calc, id=i, eq=eq, parcela=parcela, conf=conf, comp=comp))
    p = pd.DataFrame(pares, columns=["calc", "id", "eq", "parcela", "conf", "comp"])

    linhas = []
    for fam in REGRAS_FAMILIA:
        regra = "; ".join(REGRAS_FAMILIA[fam]["palavras"] + (("códigos de modelo",) if CODIGOS_FAMILIA[fam]["re"] else ()))
        q = p[p["calc"] == fam].sort_values("eq", ascending=False)
        if q.empty:
            linhas.append(dict(familia=fam, familia_equipamento_ids="", regra=regra, equipamentos_cobertos=0,
                               equipamentos_casados=0, confianca="sem_correspondencia", compartimentos="",
                               ids_detalhe="", ids_a_validar=""))
            continue
        validar = q[q["conf"] == "baixa"]
        if len(validar) < len(q):
            q = q[q["conf"] != "baixa"]                       # id baixo fica só na lista de validação
        conf = q.iloc[0]["conf"]
        menores = q[q["conf"].map(_NIVEIS.index) < _NIVEIS.index(conf)]["eq"].sum()
        if menores > 0.2 * q["eq"].sum():
            conf = _rebaixar(conf)
        ids = sorted(q["id"], key=lambda x: (len(x), x))
        a_validar = sorted(set(validar["id"]) - set(ids), key=lambda x: (len(x), x))
        cobertos = int(ativos_id.reindex(ids).fillna(0).sum()) if ativos_id is not None else int(q["eq"].sum())
        comps = set(q["comp"])
        linhas.append(dict(
            familia=fam, familia_equipamento_ids=";".join(ids), regra=regra, equipamentos_cobertos=cobertos,
            equipamentos_casados=int(q["eq"].sum()), confianca=conf,
            compartimentos="inconsistente" if "inconsistente" in comps else "consistente" if "consistente" in comps else "sem_dado",
            ids_detalhe=" ".join(f"{r.id}:{r.conf}:{r.parcela:.2f}" for r in q.itertuples()),
            ids_a_validar=" ".join(f"{r.id}:{r.parcela:.2f}" for r in validar[validar["id"].isin(a_validar)].itertuples())))
    return pd.DataFrame(linhas)


def frequencia_coleta(blocos: pd.DataFrame, comps: pd.DataFrame, versao: str | None = None,
                      de_para: pd.DataFrame | None = None) -> pd.DataFrame:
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
    saida = pd.DataFrame(linhas)
    if de_para is not None and len(de_para):
        mp = de_para[de_para["familia_equipamento_ids"].astype(str) != ""].set_index("familia")
        ok = saida["familia"].isin(mp.index)
        saida.loc[ok, "familia_equipamento_id"] = saida.loc[ok, "familia"].map(mp["familia_equipamento_ids"])
        saida.loc[ok, "de_para"] = "casado_" + saida.loc[ok, "familia"].map(mp["confianca"]).astype(str)
    return saida
