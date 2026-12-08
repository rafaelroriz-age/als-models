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


# --- T138: laboratório e país inferidos por outras tabelas ------------------------------------------------------
# Ordem de confiança (docs_fabric/36 §3). Só preenche o que a amostra não deu; o medido nunca é trocado.
ORDEM_FONTES_LAB = ("recebimento", "historico_cliente", "filial_protheus", "usuario_padrao")
ORDEM_FONTES_PAIS = ("laboratorio_inferido", "operacao_cliente", "zoho_pais")
ORIGEM_MEDIDO, ORIGEM_INFERIDO = "medido", "inferido"


def _por_cliente(df: pd.DataFrame | None, col: str, peso: str | None = None) -> pd.Series:
    """Série cliente_id → valor mais frequente de `col` (peso opcional); vazio/ausente → série vazia."""
    if df is None or not len(df) or col not in df:
        return pd.Series(dtype=object)
    d = df.dropna(subset=["cliente_id", col]).copy()
    d["cliente_id"] = d["cliente_id"].astype(str)
    d["_p"] = pd.to_numeric(d[peso], errors="coerce").fillna(0.0) if peso and peso in d else 1.0
    g = d.groupby(["cliente_id", col], as_index=False)["_p"].sum()
    g = g.sort_values(["cliente_id", "_p", col], ascending=[True, False, True]).drop_duplicates("cliente_id")
    return g.set_index("cliente_id")[col]


def _id_lab(s: pd.Series) -> pd.Series:
    n = pd.to_numeric(s, errors="coerce")
    return pd.Series(np.where(n.notna(), n.fillna(0).astype("int64").astype(str), None), index=s.index, dtype=object)


def fontes_laboratorio(*, recebimento: pd.DataFrame | None = None, historico: pd.DataFrame | None = None,
                       filial_cliente: pd.DataFrame | None = None, filial_lab: pd.DataFrame | None = None,
                       usuario: pd.DataFrame | None = None) -> dict[str, pd.Series]:
    """Normaliza as fontes de laboratório para {fonte: Series cliente_id(entidade) → laboratorio_id (str)}.
    recebimento/historico: [cliente_id, laboratorio_id, amostras]; filial_cliente: [cliente_id, filial, valor?];
    filial_lab: [filial, laboratorio_id] (tabela do Caio); usuario: [cliente_id, laboratorio_id]."""
    out = {"recebimento": _id_lab(_por_cliente(recebimento, "laboratorio_id", "amostras")),
           "historico_cliente": _id_lab(_por_cliente(historico, "laboratorio_id", "amostras"))}
    fil = pd.Series(dtype=object)
    if filial_cliente is not None and len(filial_cliente) and filial_lab is not None and len(filial_lab):
        fl = filial_lab.assign(filial=lambda x: x["filial"].astype(str).str.strip())
        mapa = fl.dropna(subset=["laboratorio_id"]).drop_duplicates("filial").set_index("filial")["laboratorio_id"]
        f = filial_cliente.assign(filial=lambda x: x["filial"].astype(str).str.strip())
        f = f[f["filial"].isin(mapa.index)].assign(laboratorio_id=lambda x: x["filial"].map(mapa))
        fil = _id_lab(_por_cliente(f, "laboratorio_id", "valor"))
    out["filial_protheus"] = fil
    out["usuario_padrao"] = _id_lab(_por_cliente(usuario, "laboratorio_id"))
    return out


def completar_laboratorio(atributos: pd.DataFrame, mix: pd.DataFrame | None, labs: pd.DataFrame | None,
                          fontes: dict[str, pd.Series], *, entidades=None, operacao_cliente: pd.Series | None = None,
                          pais_zoho: pd.Series | None = None, peso: pd.Series | None = None):
    """Completa laboratório e país por cliente (entidade) com as fontes de `fontes_laboratorio`, na ordem de
    ORDEM_FONTES_LAB, e o país por ORDEM_FONTES_PAIS. Devolve (atributos, cobertura).

    O que a amostra deu (laboratório principal que não seja `sem_laboratorio`) é `medido` e nunca muda; o que veio
    das outras tabelas é `inferido`. Colunas novas: `origem_laboratorio` (medido/inferido/None) e
    `fonte_laboratorio`/`fonte_pais` (de onde veio). `entidades` acrescenta clientes só de vendas (sem ponte com o
    S360). `cobertura` = [campo, fonte, clientes, peso, pct_peso] (cada fonte sobre o que ainda faltava; `peso` =
    ex.: previsão de vendas por cliente). Números de totais não mudam: só preenche atributos."""
    out = atributos.copy()
    if entidades is not None:
        novos = pd.Index([str(e) for e in entidades]).difference(out.index.astype(str))
        out = out.reindex(out.index.astype(str).append(novos))
    out.index = out.index.astype(str)
    out.index.name = "cliente_id"
    for c in ("pais", "laboratorio_principal_nome", "grupo_lab"):
        if c not in out:
            out[c] = None
    w = (pd.to_numeric(peso, errors="coerce").fillna(0.0).groupby(peso.index.astype(str)).sum()
         .reindex(out.index).fillna(0.0)) if peso is not None else pd.Series(1.0, index=out.index)
    tot = float(w.sum()) or 1.0

    t = tabela_laboratorios(labs).set_index("laboratorio_id")
    medido = pd.Series(False, index=out.index)
    if mix is not None and len(mix):
        pr = mix[mix["principal"]].set_index("cliente_id")
        medido = pd.Series(pr["laboratorio_id"].reindex(out.index).fillna(SEM_LAB).ne(SEM_LAB), index=out.index)
    out["origem_laboratorio"] = pd.Series(np.where(medido, ORIGEM_MEDIDO, None), index=out.index, dtype=object)
    out["fonte_laboratorio"] = pd.Series(np.where(medido, "amostra", None), index=out.index, dtype=object)
    out["fonte_pais"] = pd.Series(np.where(out["pais"].notna(), "amostra", None), index=out.index, dtype=object)
    out["laboratorio_id_inferido"] = pd.Series(None, index=out.index, dtype=object)
    linhas = []

    def _cob(campo, fonte, idx):
        linhas.append({"campo": campo, "fonte": fonte, "clientes": int(len(idx)), "peso": float(w.reindex(idx).sum()),
                       "pct_peso": float(w.reindex(idx).sum()) / tot})

    for nome in ORDEM_FONTES_LAB:
        s = fontes.get(nome)
        if s is None or not len(s):
            _cob("laboratorio", nome, out.index[:0])
            continue
        s = s.copy()
        s.index = s.index.astype(str)
        s = s[s.index.isin(out.index) & s.notna()]
        s = s[s.map(lambda v: v in t.index and v != SEM_LAB)]      # laboratório que existe na tabela
        falta = out["origem_laboratorio"].isna()
        idx = s.index[falta.reindex(s.index).to_numpy()]
        _cob("laboratorio", nome, idx)
        out.loc[idx, "laboratorio_id_inferido"] = s.loc[idx]
        out.loc[idx, "origem_laboratorio"] = ORIGEM_INFERIDO
        out.loc[idx, "fonte_laboratorio"] = nome
    inf = out["origem_laboratorio"].eq(ORIGEM_INFERIDO)
    ids = out.loc[inf, "laboratorio_id_inferido"]
    out.loc[inf, "laboratorio_principal_nome"] = ids.map(t["laboratorio_nome"]).to_numpy()
    out.loc[inf, "grupo_lab"] = ids.map(t["grupo_lab"]).to_numpy()

    # país: o da amostra (já em `atributos`) → o do laboratório inferido → operacao_id do cliente → Zoho
    def _preenche_pais(nome, s):
        if s is None or not len(s):
            _cob("pais", nome, out.index[:0])
            return
        s = s.copy()
        s.index = s.index.astype(str)
        s = s[s.index.isin(out.index) & s.notna()]
        idx = s.index[out["pais"].isna().reindex(s.index).to_numpy()]
        _cob("pais", nome, idx)
        out.loc[idx, "pais"] = s.loc[idx]
        out.loc[idx, "fonte_pais"] = nome

    _preenche_pais("laboratorio_inferido", ids.map(t["pais"]).dropna())
    _preenche_pais("operacao_cliente", operacao_cliente)
    _preenche_pais("zoho_pais", pais_zoho)
    out = out.drop(columns="laboratorio_id_inferido")
    for col in out:
        out[col] = out[col].astype(object).where(out[col].notna(), None)
    return out, pd.DataFrame(linhas, columns=["campo", "fonte", "clientes", "peso", "pct_peso"])
