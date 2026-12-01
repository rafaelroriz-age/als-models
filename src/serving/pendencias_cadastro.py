"""Pendências de cadastro para o Caio (T114): o que corrigir no S360/Zoho para a previsão ganhar nome e segmento.

Três listas, cada uma por volume de amostras em 12 meses (maior primeiro), num CSV só (`saida/pendencias_cadastro.csv`,
gravado no mensal pelo als_51) e no relatório técnico (seção "Pendências de cadastro", top 10 de cada):
  s360_sem_ponte            cliente S360 sem ponte com o Zoho (regra `sem_ponte` de `features/base.mapear_s360`: a
                            entidade fica `s360:<cliente_id>`, sem nome nem segmento); com o cadastro S360 em mãos
                            (`clientes`), o detalhe diz quais códigos (id_cigam, codigo_legado) existem e não casaram
  sem_segmento              cliente cuja entidade não tem segmento no Zoho (pesa na meta ≤ 5% da previsão)
  segmento_quase_duplicado  grafias do mesmo segmento que só diferem em maiúsculas, espaço ou pontuação (mesma chave da
                            auditoria, `_norm_rotulo`). Com as contas do Zoho cru (`contas`), a lista é a da origem (o que
                            a T115 padroniza no pipeline, mas segue duplicado no cadastro); sem elas, a das saídas.
Base de clientes: `resumo_cliente` (cliente_id, cliente_nome, segmento, realizado_12m); sem ele, `pct_achieved` no
nível cliente. Pandas puro: roda igual local e no Fabric.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ARQUIVO = "pendencias_cadastro.csv"
L_SEM_PONTE, L_SEM_SEGMENTO, L_DUPLICADO = "s360_sem_ponte", "sem_segmento", "segmento_quase_duplicado"
LISTAS = (L_SEM_PONTE, L_SEM_SEGMENTO, L_DUPLICADO)
TITULOS = {L_SEM_PONTE: "Clientes S360 sem cadastro no Zoho (sem ponte)",
           L_SEM_SEGMENTO: "Clientes sem segmento no Zoho",
           L_DUPLICADO: "Rótulos de segmento quase duplicados"}
COLUNAS = ["lista", "posicao", "chave", "nome", "segmento", "amostras_12m", "pct_amostras_12m", "n_contas", "detalhe",
           "data_corte"]
SEM_SEGMENTO = "sem_segmento"
PREFIXO_S360 = "s360:"
MARCA = " (sem cadastro no Zoho)"


def chave_rotulo(s) -> str:
    """Mesma chave de `auditoria._norm_rotulo` e de `base.padronizar_segmento`: minúsculas, só [a-z0-9]."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def sem_cadastro(cliente_id) -> bool:
    return isinstance(cliente_id, str) and cliente_id.startswith(PREFIXO_S360)


def rotulo_cliente(nome, cliente_id=None):
    """Nome para mostrar: o ID cru `s360:<id>` (sem nome porque não há ponte com o Zoho) vira
    "s360:<id> (sem cadastro no Zoho)". Nome vazio cai no id. Idempotente."""
    v = nome if isinstance(nome, str) and nome.strip() else cliente_id
    if not isinstance(v, str):
        return v
    v = v.strip()
    return v + MARCA if re.fullmatch(r"s360:\S+", v) else v


def _colunas(df: pd.DataFrame, id_col: str, nome_col: str) -> pd.DataFrame:
    vazio = pd.Series(pd.NA, index=df.index, dtype=object)
    return pd.DataFrame({"chave": df[id_col], "nome": df[nome_col] if nome_col in df else vazio,
                         "segmento": df["segmento"] if "segmento" in df else vazio,
                         "amostras_12m": df["realizado_12m"] if "realizado_12m" in df else vazio})


def _base(saidas: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Uma linha por cliente: chave, nome, segmento, amostras_12m."""
    rc = saidas.get("resumo_cliente")
    if rc is not None and len(rc):
        b = _colunas(rc, "cliente_id", "cliente_nome")
    else:
        pa = saidas.get("pct_achieved")
        if pa is None or not len(pa):
            return pd.DataFrame(columns=["chave", "nome", "segmento", "amostras_12m"])
        pa = pa[pa["nivel"] == "cliente"] if "nivel" in pa else pa
        b = _colunas(pa, "entidade_id", "entidade_nome")
    b = b.assign(chave=b["chave"].astype(str), amostras_12m=pd.to_numeric(b["amostras_12m"], errors="coerce").fillna(0.0),
                 segmento=b["segmento"].fillna(SEM_SEGMENTO).astype(str))
    return b.sort_values("amostras_12m", ascending=False).drop_duplicates("chave").reset_index(drop=True)


def _detalhe_s360(chaves: pd.Series, clientes: pd.DataFrame | None) -> pd.Series:
    if clientes is None or not len(clientes) or "cliente_id" not in clientes:
        return pd.Series("sem ponte com o Zoho: o S360 não traz id_cigam/codigo_legado que case", index=chaves.index)
    c = clientes.assign(_id=clientes["cliente_id"].astype(str)).drop_duplicates("_id").set_index("_id")
    out = []
    for k in chaves:
        ident = k[len(PREFIXO_S360):]
        cods = []
        if ident in c.index:
            for col in ("id_cigam", "codigo_legado"):
                v = c.at[ident, col] if col in c else None
                if isinstance(v, str) and v.strip():
                    cods.append(f"{col}={v.strip()}")
        out.append(("S360 tem " + ", ".join(cods) + ", mas nenhum casa com erp_id/conta do Zoho") if cods else
                   "sem id_cigam e codigo_legado no S360: cadastrar o código ERP/Protheus do cliente")
    return pd.Series(out, index=chaves.index)


def _duplicados(base: pd.DataFrame, contas: pd.DataFrame | None) -> pd.DataFrame:
    vol = base.groupby("segmento")["amostras_12m"].sum()
    if contas is not None and "segmento" in contas:
        s = contas["segmento"].astype("string").str.strip().replace({"N/A": pd.NA, "": pd.NA}).dropna()
        n = s.value_counts()
        origem = "no Zoho (accounts.segmento)"
    else:
        n = pd.Series(dtype="int64", index=pd.Index(sorted(set(base["segmento"]) - {SEM_SEGMENTO})))
        origem = "nas saídas"
    grupos: dict[str, list] = {}
    for rot in n.index:
        grupos.setdefault(chave_rotulo(rot), []).append(str(rot))
    lin = []
    for ch, g in grupos.items():
        if len(g) < 2 or not ch:   # só traços ("-", "--") já viram sem_segmento: não é grafia de segmento
            continue
        txt = f"grafias {origem}: " + " | ".join(sorted(g)) + " (padronizar numa só)"
        for rot in sorted(g):
            lin.append({"chave": chave_rotulo(rot), "nome": rot, "segmento": rot,
                        "amostras_12m": float(vol.get(rot, 0.0)),
                        "n_contas": int(n[rot]) if len(n) and pd.notna(n.get(rot)) else pd.NA, "detalhe": txt})
    d = pd.DataFrame(lin, columns=["chave", "nome", "segmento", "amostras_12m", "n_contas", "detalhe"])
    if d.empty:
        return d
    peso = d.groupby("chave")["amostras_12m"].transform("sum") + d.groupby("chave")["n_contas"].transform(
        lambda x: pd.to_numeric(x, errors="coerce").fillna(0).sum()) * 1e-9
    return d.assign(_p=peso).sort_values(["_p", "chave", "amostras_12m"], ascending=[False, True, False]).drop(columns="_p")


def _corte(saidas: dict[str, pd.DataFrame]) -> str:
    for nome in ("resumo_cliente", "pct_achieved", "forecast_consumo"):
        df = saidas.get(nome)
        if df is not None and len(df) and "data_corte" in df:
            return f"{pd.to_datetime(df['data_corte']).max():%Y-%m-%d}"
    return ""


def gerar(saidas: dict[str, pd.DataFrame], contas: pd.DataFrame | None = None,
          clientes: pd.DataFrame | None = None) -> pd.DataFrame:
    """As três listas num DataFrame só (colunas `COLUNAS`), cada uma por volume 12m e numerada a partir de 1.
    `contas`: contas Zoho cruas (coluna `segmento`), para a lista de rótulos da origem; `clientes`: cadastro S360
    (`cliente_id`, `id_cigam`, `codigo_legado`), para dizer por que o cliente ficou sem ponte."""
    b = _base(saidas)
    if b.empty and contas is None:
        return pd.DataFrame(columns=COLUNAS)
    total = float(b["amostras_12m"].sum())
    sp = b.loc[b["chave"].map(sem_cadastro).astype(bool)].copy()
    sp["nome"] = [rotulo_cliente(n, k) for n, k in zip(sp["nome"], sp["chave"], strict=True)]
    sp["detalhe"] = _detalhe_s360(sp["chave"], clientes)
    ss = b[b["segmento"] == SEM_SEGMENTO].copy()
    ss["nome"] = [rotulo_cliente(n, k) for n, k in zip(ss["nome"], ss["chave"], strict=True)]
    ss["detalhe"] = "sem segmento no Zoho" + pd.Series(
        [" (e sem ponte S360→Zoho)" if sem_cadastro(k) else "" for k in ss["chave"]], index=ss.index, dtype=object)
    partes = [(L_SEM_PONTE, sp), (L_SEM_SEGMENTO, ss), (L_DUPLICADO, _duplicados(b, contas))]
    out = [df.assign(lista=nome, posicao=range(1, len(df) + 1)) for nome, df in partes if len(df)]
    if not out:
        return pd.DataFrame(columns=COLUNAS)
    r = pd.concat(out, ignore_index=True)
    r["pct_amostras_12m"] = r["amostras_12m"] / total if total > 0 else pd.NA
    r["data_corte"] = _corte(saidas)
    for c in COLUNAS:
        if c not in r:
            r[c] = pd.NA
    return r[COLUNAS]


def gravar(pend: pd.DataFrame, pasta: Path) -> Path:
    """Grava `pasta/pendencias_cadastro.csv` (UTF-8 com BOM, abre certo no Excel)."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / ARQUIVO
    pend.to_csv(arq, index=False, encoding="utf-8-sig")
    return arq


def ler(pasta: Path) -> pd.DataFrame | None:
    """Lê o CSV da rodada (ids como texto, zero à esquerda preservado); None se não existir."""
    arq = Path(pasta) / ARQUIVO
    return pd.read_csv(arq, dtype={"chave": str, "nome": str, "segmento": str}, encoding="utf-8-sig") if arq.exists() else None


def resumo(pend: pd.DataFrame | None) -> dict:
    """Contagens e participação no volume 12m por lista (para o texto do relatório)."""
    if pend is None or not len(pend):
        return {L: {"n": 0, "pct": 0.0} for L in LISTAS}
    out = {}
    for L in LISTAS:
        d = pend[pend["lista"] == L]
        n = int(d["chave"].nunique()) if L == L_DUPLICADO else len(d)
        out[L] = {"n": n, "pct": float(pd.to_numeric(d["pct_amostras_12m"], errors="coerce").sum())}
    return out


def top(pend: pd.DataFrame | None, n: int = 10) -> dict[str, pd.DataFrame]:
    """Top `n` de cada lista, com colunas para leitura (para o relatório técnico)."""
    if pend is None or not len(pend):
        return {}
    out = {}
    for L in LISTAS:
        d = pend[pend["lista"] == L]
        if L == L_DUPLICADO:
            d = d[d["chave"].isin(d["chave"].drop_duplicates().head(n))]
        else:
            d = d.head(n)
        if not len(d):
            continue
        t = pd.DataFrame({"cliente" if L != L_DUPLICADO else "grafia": d["nome"].astype(str),
                          "amostras 12m": pd.to_numeric(d["amostras_12m"], errors="coerce"),
                          "% do volume": pd.to_numeric(d["pct_amostras_12m"], errors="coerce") * 100})
        if L == L_SEM_PONTE and d["detalhe"].nunique() > 1:   # sem o cadastro S360 o texto é igual para todos
            t["o que falta"] = d["detalhe"].astype(str).to_numpy()
        elif L == L_DUPLICADO:
            t["contas no Zoho"] = pd.to_numeric(d["n_contas"], errors="coerce").to_numpy()
        out[L] = t.reset_index(drop=True)
    return out
