"""T152: seção "Perda progressiva" dos relatórios de consumo (técnico e executivo), a partir da tabela
`churn_progressivo` (contrato em `src/serving/contrato.py`, regra em `src/models/churn.py`, docs_fabric/37 R1–R3).

O cliente primeiro deixa de coletar alguns compartimentos, depois para equipamentos inteiros e por fim para de
enviar. As tabelas mostram, por segmento, família e tipo de compartimento: aderência (compartimentos coletados em 12
meses ÷ cadastrados), equipamentos com compartimento cortado, equipamentos parados de clientes que ainda enviam,
compartimentos cortados, clientes reduzindo a coleta e clientes parados. Os mesmos números nos dois relatórios: o
técnico abre por segmento; o executivo soma as linhas por segmento que passam no filtro de segmento.
Pandas puro, roda igual local e no Fabric.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.serving import glossario

TODOS = "todos"
TOP = 10
COL_EQUIP = "equipamentos"
COL_ADER = f"{glossario.ADERENCIA} (%)"
COL_CLI_PARADOS = "clientes parados"
COL_PAUSA = f"equipamentos {glossario.PAUSA_SAZONAL}"
# coluna da tabela → rótulo exibido (mesma ordem nos dois relatórios)
COLUNAS = {"equipamentos": COL_EQUIP, "aderencia": COL_ADER,
           "equipamentos_corte_compartimento": glossario.EQUIP_CORTE,
           "equipamentos_parados": glossario.EQUIP_PARADOS,
           "compartimentos_cortados": glossario.COMP_CORTADOS,
           "clientes_reduzindo": glossario.CLIENTES_REDUZINDO,
           "clientes_parados": COL_CLI_PARADOS,
           "equipamentos_pausa_sazonal": COL_PAUSA}
ROTULOS_JS = {"segmento": "Segmento", "familia": "Família", "compartimento": "Tipo de compartimento",
              "equip": COL_EQUIP, "aderencia": COL_ADER, "equip_corte": glossario.EQUIP_CORTE,
              "equip_parados": glossario.EQUIP_PARADOS, "comp_cortados": glossario.COMP_CORTADOS,
              "cli_reduzindo": glossario.CLIENTES_REDUZINDO, "cli_parados": COL_CLI_PARADOS,
              "pausa": COL_PAUSA}
# no payload do executivo: chave curta → coluna da tabela (somáveis entre segmentos)
CAMPOS_JS = {"eq": "equipamentos", "cad": "compartimentos_cadastrados", "col": "compartimentos_coletados",
             "cor": "equipamentos_corte_compartimento", "par": "equipamentos_parados",
             "cc": "compartimentos_cortados", "red": "clientes_reduzindo", "cp": "clientes_parados",
             "pau": "equipamentos_pausa_sazonal"}


def ultima(cp: pd.DataFrame | None) -> pd.DataFrame | None:
    """Só o último corte; None sem tabela."""
    if cp is None or not len(cp):
        return None
    if "data_corte" in cp:
        d = pd.to_datetime(cp["data_corte"])
        cp = cp[d == d.max()]
    return cp.reset_index(drop=True)


def _exibir(df: pd.DataFrame, chave: str, rotulo: str) -> pd.DataFrame:
    out = pd.DataFrame({rotulo: df[chave].astype(str).values})
    for c, r in COLUNAS.items():
        v = df[c].to_numpy(dtype=float)
        out[r] = v * 100 if c == "aderencia" else v.astype(int)
    if not out[COL_PAUSA].any():
        out = out.drop(columns=COL_PAUSA)
    return out


def _ordem(df: pd.DataFrame) -> pd.DataFrame:
    return df.assign(_o=df["equipamentos_parados"] + df["equipamentos_corte_compartimento"]).sort_values(
        ["_o", "compartimentos_cortados", "equipamentos"], ascending=False).drop(columns="_o")


def tabelas(cp: pd.DataFrame | None, top: int = TOP) -> tuple[dict[str, pd.DataFrame], dict]:
    """({perda_prog_segmento, perda_prog_familia, perda_prog_compartimento}, fatos `pp_*`) do relatório técnico.
    Sem tabela, ({}, {})."""
    cp = ultima(cp)
    if cp is None:
        return {}, {}
    tot = cp[cp["nivel"] == "total"]
    if not len(tot):
        return {}, {}
    t = tot.iloc[0]
    f = {"pp_equip": int(t["equipamentos"]), "pp_equip_corte": int(t["equipamentos_corte_compartimento"]),
         "pp_equip_parados": int(t["equipamentos_parados"]), "pp_comp_cortados": int(t["compartimentos_cortados"]),
         "pp_cli_reduzindo": int(t["clientes_reduzindo"]), "pp_cli_parados": int(t["clientes_parados"]),
         "pp_equip_pausa": int(t["equipamentos_pausa_sazonal"]),
         "pp_aderencia": float(t["aderencia"]) if pd.notna(t["aderencia"]) else np.nan,
         "pp_base": str(t["base"]), "pp_corte": pd.Timestamp(t["data_corte"]),
         "pp_janela_familia": (float(t["compartimentos_janela_familia"]) / float(t["compartimentos_cadastrados"])
                               if t["compartimentos_cadastrados"] else 0.0)}
    seg = _ordem(cp[cp["nivel"] == "segmento"])
    seg = seg.assign(segmento=seg["segmento"].map(glossario.segmento))
    fam = _ordem(cp[(cp["nivel"] == "familia") & (cp["segmento"] == TODOS)]).head(top)
    comp = _ordem(cp[(cp["nivel"] == "compartimento") & (cp["segmento"] == TODOS)]).head(top)
    out = {"perda_prog_segmento": _exibir(seg, "segmento", "segmento"),
           "perda_prog_familia": _exibir(fam, "familia", "família"),
           "perda_prog_compartimento": _exibir(comp, "tipo_compartimento", "tipo de compartimento")}
    return out, f


def payload(cp: pd.DataFrame | None, pos_seg: dict[str, int]) -> dict | None:
    """Linhas por segmento (família e tipo de compartimento) para o executivo somar conforme o filtro de segmento.
    `s` = índice do segmento em `dims.seg`; segmento fora de `pos_seg` não entra (quem chama inclui antes)."""
    cp = ultima(cp)
    if cp is None:
        return None
    sub = cp[cp["segmento"] != TODOS]

    def bloco(nivel: str, chave: str) -> dict:
        d = sub[(sub["nivel"] == nivel) & sub["segmento"].astype(str).isin(pos_seg)]
        out = {"s": [pos_seg[str(x)] for x in d["segmento"]], "k": [str(x) for x in d[chave]]}
        out.update({k: [int(v) for v in d[c]] for k, c in CAMPOS_JS.items()})
        return out

    base = str(cp["base"].iat[0]) if len(cp) else "cadastro"
    return {"seg": bloco("segmento", "segmento"), "fam": bloco("familia", "familia"),
            "comp": bloco("compartimento", "tipo_compartimento"), "rotulos": ROTULOS_JS, "top": TOP, "base": base}


def segmentos(cp: pd.DataFrame | None) -> set[str]:
    """Segmentos da tabela (para o executivo incluir no filtro)."""
    cp = ultima(cp)
    if cp is None:
        return set()
    return {str(s) for s in cp.loc[cp["segmento"] != TODOS, "segmento"]}
