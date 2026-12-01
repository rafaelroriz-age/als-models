"""Laboratório e país da amostra como dimensão (doc 20 §3; T52/T53): mix por cliente a partir da `v_als_amostras_mes`.

Só dimensão (onde a amostra foi processada): nada de prazos nem TAT (D1).

País = `operacao_id` (T52, docs_fabric/27 §5): o do laboratório quando a amostra tem laboratório; senão o da própria
amostra (amostra que ainda não entrou no laboratório) e, por último, o do cliente. O `time_zone` do laboratório não
serve (Santiago está cadastrado com o fuso de São Paulo).
"""
from __future__ import annotations

import unicodedata
from collections import Counter

import numpy as np
import pandas as pd

from src.features.base import mapa_zoho, mapear_s360

SEM_LAB = "sem_laboratorio"
ROTULO_SEM_LAB = "sem laboratório"     # T119: o único rótulo de "sem laboratório" (pipeline e os dois executivos)
# operacao_id do S360 → rótulo do país (bronze_s360.laboratorio, consulta 1 de 25/11)
PAIS_OPERACAO = {"BRASIL": "Brasil", "CHILE": "Chile", "MEXICO": "México", "CZECH_REPUBLIC": "Rep. Tcheca",
                 "TURKEY": "Turquia", "EUA": "EUA", "SAUDI_ARABIA": "Arábia Saudita", "UK": "Reino Unido"}
# D21: 8 laboratórios principais = Chile, México, Tchéquia, Turquia e 4 do Brasil. Os 4 do Brasil são os de maior
# volume em 12 meses (consulta 8 de 25/11: Contagem Commercial, Ribeirão Preto, Cuiabá, Carajás); confirmar com o Caio.
LABS_PRINCIPAIS = ("1", "11", "10", "15", "5", "12", "13", "14")
COLS_MIX = ["cliente_id", "laboratorio_id", "laboratorio_nome", "pais", "grupo_lab", "lab_principal",
            "amostras_12m", "participacao", "principal"]


def mapa_entidade(clientes: pd.DataFrame, z: pd.DataFrame) -> pd.Series:
    """cliente_id do S360 → entidade cliente (ponte S360 → Zoho da T14)."""
    cli = clientes.assign(cliente_id=lambda x: pd.to_numeric(x["cliente_id"]).astype("int64"))
    return mapear_s360(cli, z).set_index("cliente_id")["entidade"]


def pais_de_operacao(op: pd.Series) -> pd.Series:
    """operacao_id → rótulo do país; valor fora do mapa fica como veio; vazio → None."""
    s = op.astype("string").str.strip().str.upper().replace("", pd.NA)
    return s.map(PAIS_OPERACAO).fillna(s).astype(object).where(s.notna(), None)


def tabela_laboratorios(labs: pd.DataFrame | None) -> pd.DataFrame:
    """[laboratorio_id, laboratorio_nome, pais, grupo_lab, lab_principal] da `bronze_s360.laboratorio`
    (`id, nome, operacao_id`), mais a linha `sem_laboratorio`. grupo_lab = nome do laboratório principal ou `outros`."""
    cols = ["laboratorio_id", "laboratorio_nome", "pais", "grupo_lab", "lab_principal"]
    sem = pd.DataFrame([{"laboratorio_id": SEM_LAB, "laboratorio_nome": ROTULO_SEM_LAB, "pais": None,
                         "grupo_lab": SEM_LAB, "lab_principal": False}])
    if labs is None or not len(labs):
        return sem[cols]
    t = pd.DataFrame({"laboratorio_id": pd.to_numeric(labs["id"]).astype("int64").astype(str),
                      "laboratorio_nome": labs["nome"].astype("string").str.strip().astype(object),
                      "pais": pais_de_operacao(labs["operacao_id"])})
    t["lab_principal"] = t["laboratorio_id"].isin(LABS_PRINCIPAIS)
    t["grupo_lab"] = np.where(t["lab_principal"], t["laboratorio_nome"], "outros")
    return pd.concat([t[cols], sem[cols]], ignore_index=True).drop_duplicates("laboratorio_id")


def _chave_rotulo(v: str) -> str:
    """Rótulo sem acento, caixa, `_` nem espaços repetidos: "Sem_Laboratorio" e "sem laboratório" dão a mesma chave."""
    s = "".join(c for c in unicodedata.normalize("NFKD", str(v)) if not unicodedata.combining(c))
    return " ".join(s.replace("_", " ").casefold().split())


def unificar_rotulos_lab(rotulos) -> list[str]:
    """T119: junta variantes de caixa/acento do mesmo laboratório num rótulo só (a forma mais frequente; empate → a
    menor em ordem); qualquer variante de "sem laboratório" vira ROTULO_SEM_LAB."""
    rot = [str(r) for r in rotulos]
    sem = _chave_rotulo(ROTULO_SEM_LAB)
    grupos: dict[str, Counter] = {}
    for r in rot:
        grupos.setdefault(_chave_rotulo(r), Counter())[r] += 1
    canon = {k: ROTULO_SEM_LAB if k == sem else min(c, key=lambda r: (-c[r], r)) for k, c in grupos.items()}
    return [canon[_chave_rotulo(r)] for r in rot]


def _moda(s: pd.Series):
    s = s.dropna()
    return s.value_counts().sort_index().idxmax() if len(s) else None


def mix_laboratorio(amostras_mes: pd.DataFrame, clientes: pd.DataFrame, accounts: pd.DataFrame,
                    corte: pd.Timestamp, meses: int = 12, labs: pd.DataFrame | None = None) -> pd.DataFrame:
    """Amostras dos `meses` meses antes do corte por cliente (entidade) × laboratório, com a participação de cada
    laboratório no cliente e o laboratório principal (maior participação; empate → menor id). Amostra sem laboratório
    vira `sem_laboratorio`. Com `labs` (tabela `laboratorio`), traz nome, país, grupo_lab e lab_principal; o país da
    linha `sem_laboratorio` vem do `operacao` da amostra (coluna opcional de `amostras_mes`). [COLS_MIX]"""
    tipos = (object, object, object, object, object, bool, float, float, bool)
    if "laboratorio" not in amostras_mes:
        return pd.DataFrame({c: pd.Series(dtype=t) for c, t in zip(COLS_MIX, tipos)})
    a = amostras_mes.dropna(subset=["ano", "mes"]).copy()
    a["periodo"] = pd.to_datetime(dict(year=a["ano"].astype(int), month=a["mes"].astype(int), day=1))
    a = a[(a["periodo"] >= corte - pd.DateOffset(months=meses)) & (a["periodo"] < corte)]
    a["cliente_id"] = pd.to_numeric(a["cliente_id"]).astype("int64").map(mapa_entidade(clientes, mapa_zoho(accounts)))
    a = a.dropna(subset=["cliente_id"])
    lab = pd.to_numeric(a["laboratorio"], errors="coerce")
    a["laboratorio_id"] = np.where(lab.notna(), lab.fillna(0).astype("int64").astype(str), SEM_LAB)
    a["pais_amostra"] = pais_de_operacao(a["operacao"]) if "operacao" in a else None
    a["cliente_id"] = a["cliente_id"].astype(str)
    m = a.groupby(["cliente_id", "laboratorio_id"], as_index=False)["amostras"].sum()
    m = m.rename(columns={"amostras": "amostras_12m"})
    m["amostras_12m"] = m["amostras_12m"].astype(float)
    tot = m.groupby("cliente_id")["amostras_12m"].transform("sum")
    m["participacao"] = m["amostras_12m"] / tot.where(tot > 0)
    m = m.sort_values(["cliente_id", "amostras_12m", "laboratorio_id"], ascending=[True, False, True])
    m["principal"] = ~m.duplicated("cliente_id")

    t = tabela_laboratorios(labs).set_index("laboratorio_id")
    for c in ("laboratorio_nome", "pais", "grupo_lab"):
        m[c] = m["laboratorio_id"].map(t[c]).astype(object)
    m["lab_principal"] = m["laboratorio_id"].map(t["lab_principal"]).eq(True)
    if labs is None or not len(labs):
        m["grupo_lab"] = np.where(m["laboratorio_id"] == SEM_LAB, SEM_LAB, None)
    # país da amostra (operacao_id) onde o laboratório não diz: sem laboratório ou laboratório fora da tabela
    pa = (a.dropna(subset=["pais_amostra"]).groupby(["cliente_id", "laboratorio_id"])["pais_amostra"]
          .agg(_moda) if a["pais_amostra"].notna().any() else pd.Series(dtype=object))
    k = pd.MultiIndex.from_frame(m[["cliente_id", "laboratorio_id"]])
    m["pais"] = m["pais"].where(m["pais"].notna(), pd.Series(pa.reindex(k).to_numpy(), index=m.index))
    for c in ("laboratorio_nome", "pais", "grupo_lab"):
        m[c] = m[c].astype(object).where(m[c].notna(), None)
    return m[COLS_MIX].reset_index(drop=True)


def atributos_cliente(mix: pd.DataFrame | None, clientes: pd.DataFrame, accounts: pd.DataFrame) -> pd.DataFrame:
    """Por cliente (entidade): [pais, moeda, laboratorio_principal_nome, grupo_lab].
    pais = o de mais amostras nos 12 meses (mix); sem amostra no período, o `operacao_id` do cadastro do cliente.
    moeda = `currency` mais frequente nos cadastros S360 da entidade."""
    ent = mapa_entidade(clientes, mapa_zoho(accounts))
    c = clientes.assign(cliente_id=pd.to_numeric(clientes["cliente_id"]).astype("int64"))
    c["entidade"] = c["cliente_id"].map(ent).astype(str)
    out = pd.DataFrame(index=pd.Index(sorted(c["entidade"].unique()), name="cliente_id"))
    cad = pais_de_operacao(c["operacao_id"]) if "operacao_id" in c else pd.Series(None, index=c.index, dtype=object)
    out["pais"] = c.assign(p=cad).groupby("entidade")["p"].agg(_moda).reindex(out.index)
    if "currency" in c:
        moeda = c["currency"].astype("string").str.strip().str.upper().replace("", pd.NA)
        out["moeda"] = c.assign(m=moeda).groupby("entidade")["m"].agg(_moda).reindex(out.index)
    else:
        out["moeda"] = None
    out["laboratorio_principal_nome"], out["grupo_lab"] = None, None
    if mix is not None and len(mix):
        porpais = mix.dropna(subset=["pais"]).groupby(["cliente_id", "pais"])["amostras_12m"].sum().reset_index()
        porpais = porpais.sort_values(["cliente_id", "amostras_12m", "pais"], ascending=[True, False, True])
        p = porpais.drop_duplicates("cliente_id").set_index("cliente_id")["pais"]
        out = out.reindex(out.index.union(mix["cliente_id"].unique()))
        out["pais"] = p.reindex(out.index).where(p.reindex(out.index).notna(), out["pais"])
        pr = mix[mix["principal"]].set_index("cliente_id")
        out["laboratorio_principal_nome"] = pr["laboratorio_nome"].reindex(out.index)
        out["grupo_lab"] = pr["grupo_lab"].reindex(out.index)
    for col in out:
        out[col] = out[col].astype(object).where(out[col].notna(), None)
    out.index.name = "cliente_id"
    return out
