"""Funil de causas do `sem_segmento` (T48, doc 20 §4): por que cada cliente ficou sem segmento.

O segmento do cliente (entidade da ponte T14) é o mesmo do pipeline (`dev.series_mensais`): a moda do `segmento`
das contas Zoho da entidade, com nulo, vazio e "N/A" descartados antes da moda e traço virando `sem_segmento`
depois. Cada cliente sem segmento recebe **uma** causa pelo Zoho, testada nesta ordem:

- C1: nenhuma conta Zoho na entidade (ponte só S360/Protheus; hipótese S1: cliente de fora ou só no S360);
- C4: alguma conta da entidade tem segmento da lista, mas a moda caiu em traço (conflito entre contas);
- C3: só há texto fora da lista (ex.: "N/A", que o pipeline trata como vazio);
- C2: todas as contas com segmento nulo, vazio ou traço.

C5 ("outro campo preenchido") sobrepõe a causa do Zoho quando outra fonte (`outros`: planilha Customer Status,
outro campo do Zoho, S360, grupo) traz um segmento da lista; a causa do Zoho fica em `causa_zoho`. Lista válida =
segmentos do Customer Status. Grafias unificadas por `potencial.normalizar_segmento` (T68).

Saída só agregada no repositório; a lista dos maiores (com nomes) vai para `data/segmento/`, fora do git.
Uso local: `python -m src.pipeline.segmento` (lê `ALS_PASTA_DADOS` ou `data/`).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest.comparacao import SEM_SEGMENTO, rotular_segmento
from src.features.base import mapa_zoho
from src.models.potencial import normalizar_segmento

CAUSAS = ("C1", "C2", "C3", "C4", "C5")
DESCRICAO = {
    "C1": "não casa com conta do Zoho",
    "C2": "Zoho com segmento vazio ou traço",
    "C3": "Zoho com texto fora da lista",
    "C4": "contas da mesma entidade em conflito",
    "C5": "segmento em outro campo/fonte",
}
FAIXAS = (10, 50, 100, 144)


def limpar_rotulo(s: pd.Series) -> pd.Series:
    """Rótulo comparável: sem espaços extras e ponto final, grafia unificada; nulo, vazio e só traços → NA.
    Texto como "N/A" é mantido (é texto fora da lista, C3)."""
    t = s.astype("string").str.strip().str.lstrip("'").str.rstrip(".").str.strip()
    t = t.where(t.notna() & ~t.str.fullmatch(r"-*").fillna(True))
    return t.map(lambda v: normalizar_segmento(v) if pd.notna(v) else pd.NA).astype("string")


def lista_valida(segmentos: pd.Series) -> set[str]:
    """Segmentos aceitos (Customer Status), já limpos."""
    return set(limpar_rotulo(segmentos).dropna())


def _canon(lista: set[str]) -> dict[str, str]:
    return {v.casefold(): v for v in lista}


def segmento_atual(accounts: pd.DataFrame) -> pd.Series:
    """entidade → segmento como o pipeline rotula hoje (moda das contas; traço/sem valor → `sem_segmento`)."""
    z = mapa_zoho(accounts)
    seg = z.dropna(subset=["segmento"]).groupby("entidade")["segmento"].agg(lambda s: s.value_counts().idxmax())
    return rotular_segmento(seg.reindex(pd.Index(z["entidade"].unique(), name="entidade")))


def classificar_causas(entidades: pd.Series, accounts: pd.DataFrame, lista: set[str],
                       outros: pd.DataFrame | None = None) -> pd.DataFrame:
    """Uma linha por entidade sem segmento: entidade, n_contas, causa_zoho (C1–C4), outro_campo, causa (C1–C5),
    segmento_sugerido. `outros`: [entidade, origem, segmento] em ordem de prioridade (a 1ª da lista vence)."""
    canon = _canon(lista)
    seg = segmento_atual(accounts)
    ents = pd.Series(pd.unique(entidades.astype(str)), name="entidade")
    atual = ents.map(seg).fillna(SEM_SEGMENTO)
    ents = ents[atual.eq(SEM_SEGMENTO)].reset_index(drop=True)

    z = mapa_zoho(accounts)[["entidade"]].assign(rotulo=limpar_rotulo(accounts["segmento"]).to_numpy())
    z["valido"] = z["rotulo"].str.casefold().map(canon)
    z = z[z["entidade"].isin(set(ents))]
    g = z.groupby("entidade").agg(n_contas=("entidade", "size"), n_texto=("rotulo", "count"),
                                  n_valido=("valido", "count"))
    sug_zoho = z.dropna(subset=["valido"]).groupby("entidade")["valido"].agg(lambda s: s.value_counts().idxmax())

    out = pd.DataFrame({"entidade": ents})
    out = out.join(g, on="entidade").fillna({"n_contas": 0, "n_texto": 0, "n_valido": 0})
    out["causa_zoho"] = np.select([out["n_contas"].eq(0), out["n_valido"].gt(0), out["n_texto"].gt(0)],
                                  ["C1", "C4", "C3"], default="C2")
    out["segmento_sugerido"] = out["entidade"].map(sug_zoho).astype(object)

    out["outro_campo"] = None
    if outros is not None and len(outros):
        o = outros.assign(valido=limpar_rotulo(outros["segmento"]).str.casefold().map(canon).to_numpy())
        o = o.dropna(subset=["valido"]).drop_duplicates("entidade")
        o = o.assign(entidade=o["entidade"].astype(str)).set_index("entidade")
        tem = out["entidade"].isin(o.index)
        out.loc[tem, "outro_campo"] = out.loc[tem, "entidade"].map(o["origem"])
        sem_sug = tem & out["segmento_sugerido"].isna()
        out.loc[sem_sug, "segmento_sugerido"] = out.loc[sem_sug, "entidade"].map(o["valido"])
    out["causa"] = np.where(out["outro_campo"].notna(), "C5", out["causa_zoho"])
    out["n_contas"] = out["n_contas"].astype(int)
    return out[["entidade", "n_contas", "causa_zoho", "outro_campo", "causa", "segmento_sugerido"]]


def _por(df: pd.DataFrame, chave: str, total_grupo: float, total_geral: float) -> pd.DataFrame:
    t = df.groupby(chave, dropna=False).agg(clientes=("entidade", "size"), amostras=("amostras_12m", "sum"))
    t["pct_clientes_grupo"] = t["clientes"] / max(len(df), 1)
    t["pct_amostras_grupo"] = t["amostras"] / total_grupo if total_grupo else np.nan
    t["pct_amostras_total"] = t["amostras"] / total_geral if total_geral else np.nan
    return t.reset_index()


def funil(causas: pd.DataFrame, consumo: pd.DataFrame, faixas: tuple[int, ...] = FAIXAS) -> dict[str, pd.DataFrame]:
    """Tabelas agregadas do funil. `consumo`: entidade, amostras_12m e, se houver, classe. Universo = consumo > 0.

    geral (medida, valor); por_causa; por_faixa (top N maiores sem segmento, com clientes por causa);
    por_classe (sem segmento contra o total da classe); cruzado (causa_zoho × outro_campo)."""
    u = consumo[consumo["amostras_12m"] > 0].copy()
    u["entidade"] = u["entidade"].astype(str)
    if "classe" not in u:
        u["classe"] = "sem_classe"
    s = u.merge(causas, on="entidade", how="inner").sort_values("amostras_12m", ascending=False, ignore_index=True)
    tot, tot_s = float(u["amostras_12m"].sum()), float(s["amostras_12m"].sum())
    geral = pd.DataFrame({"medida": ["clientes", "amostras", "sem_segmento_clientes", "sem_segmento_amostras",
                                     "pct_clientes", "pct_amostras"],
                          "valor": [len(u), tot, len(s), tot_s, len(s) / max(len(u), 1),
                                    tot_s / tot if tot else np.nan]})
    por_causa = _por(s, "causa", tot_s, tot)
    por_causa["descricao"] = por_causa["causa"].map(DESCRICAO)

    linhas = []
    for n in faixas:
        top = s.head(n)
        cont = top["causa"].value_counts()
        linhas.append({"faixa": f"top {n}", "clientes": len(top), "amostras": float(top["amostras_12m"].sum()),
                       "pct_amostras_grupo": top["amostras_12m"].sum() / tot_s if tot_s else np.nan,
                       "pct_amostras_total": top["amostras_12m"].sum() / tot if tot else np.nan,
                       "menor_volume": float(top["amostras_12m"].min()) if len(top) else np.nan,
                       **{c: int(cont.get(c, 0)) for c in CAUSAS}})
    por_faixa = pd.DataFrame(linhas)

    por_classe = _por(s, "classe", tot_s, tot)
    base = u.groupby("classe").agg(clientes_total=("entidade", "size"), amostras_total=("amostras_12m", "sum"))
    por_classe = por_classe.join(base, on="classe")
    por_classe["pct_amostras_da_classe"] = por_classe["amostras"] / por_classe["amostras_total"]
    cruzado = (s.assign(outro_campo=s["outro_campo"].fillna("nenhum"))
               .groupby(["causa_zoho", "outro_campo"]).agg(clientes=("entidade", "size"),
                                                           amostras=("amostras_12m", "sum")).reset_index())
    return {"geral": geral, "por_causa": por_causa, "por_faixa": por_faixa, "por_classe": por_classe,
            "cruzado": cruzado, "lista": s}


def concordancia(zoho: pd.Series, planilha: pd.Series) -> dict:
    """Concordância do segmento do Zoho com o do Customer Status onde os dois existem (índice = entidade)."""
    z = zoho[zoho.notna() & zoho.ne(SEM_SEGMENTO)].astype(str)
    p = planilha[planilha.notna() & planilha.ne(SEM_SEGMENTO)].astype(str)
    p = p[~p.index.duplicated()]
    j = pd.DataFrame({"zoho": z, "planilha": p}).dropna()
    iguais = j["zoho"].str.casefold().eq(j["planilha"].str.casefold())
    pares = (j[~iguais].value_counts().head(10).reset_index(name="clientes")
             .to_dict(orient="records"))
    return {"ambos": int(len(j)), "iguais": int(iguais.sum()),
            "pct": float(iguais.mean()) if len(j) else float("nan"), "divergencias_mais_comuns": pares}


# ---------------------------------------------------------------- execução local (data/, fora do git)

def entidade_customer_status(cs: pd.DataFrame, clientes: pd.DataFrame, mapa_s360: pd.DataFrame) -> pd.Series:
    """Entidade de cada linha do Customer Status: ERP ID → cliente S360 (id_cigam/codigo_legado) → entidade da
    ponte; sem casamento, a raiz do CNPJ (8 dígitos)."""
    m = clientes.merge(mapa_s360[["cliente_id", "entidade"]], on="cliente_id")
    idx = {}
    for col in ("codigo_legado", "id_cigam"):
        k = m[col].astype("string").str.strip().str.upper()
        idx.update(dict(zip(k[k.notna()], m.loc[k.notna(), "entidade"].astype(str))))
    erp = cs["ERP ID"].astype("string").str.strip().str.upper().map(idx)
    raiz = pd.to_numeric(cs["Raiz CNPJ"], errors="coerce")
    raiz = raiz.where(raiz > 0).map(lambda v: f"{int(v):08d}" if pd.notna(v) else pd.NA)
    return erp.fillna(raiz).astype("string")


def rodar_local(pasta: str | Path, corte: str = "2026-10-01", meses: int = 12) -> dict:
    """Mede o funil na base local e grava `data/segmento/` (lista dos maiores com nomes, só local)."""
    pasta = Path(pasta)
    accounts = pd.read_parquet(pasta / "base/bruto/zoho.parquet")
    clientes = pd.read_parquet(pasta / "base/bruto/clientes.parquet")
    mapa = pd.read_parquet(pasta / "base/mapa_s360.parquet")
    base = pd.read_parquet(pasta / "base/base_cliente_mes.parquet")
    cs = pd.read_parquet(pasta / "planilhas/customer_status.parquet")
    classes = pd.read_parquet(pasta / "classificacao/clientes_classe.parquet")

    fim = pd.Timestamp(corte)
    w = base[(base["periodo"] >= fim - pd.DateOffset(months=meses)) & (base["periodo"] < fim)]
    consumo = w.groupby("entidade", as_index=False)["amostras"].sum().rename(columns={"amostras": "amostras_12m"})

    cs = cs.assign(entidade=entidade_customer_status(cs, clientes, mapa).to_numpy())
    cls = classes.assign(entidade=cs["entidade"].to_numpy()).dropna(subset=["entidade"])
    cls = cls.drop_duplicates("entidade").set_index("entidade")["classe"]
    consumo["classe"] = consumo["entidade"].map(cls.astype(str)).fillna("fora_customer_status")

    lista = lista_valida(cs["Segment"])
    outros = (cs.dropna(subset=["entidade"]).assign(origem="planilha")
              [["entidade", "origem", "Segment"]].rename(columns={"Segment": "segmento"}))
    causas = classificar_causas(consumo["entidade"], accounts, lista, outros)
    r = funil(causas, consumo)

    seg = segmento_atual(accounts)
    seg_cs = cs.dropna(subset=["entidade"]).drop_duplicates("entidade").set_index("entidade")["Segment"]
    seg_cs = limpar_rotulo(seg_cs)
    ativos = consumo.loc[consumo["amostras_12m"] > 0, "entidade"]
    conc = concordancia(limpar_rotulo(seg.reindex(ativos).dropna()), seg_cs.reindex(ativos).dropna())

    # texto fora da lista entre clientes COM segmento (não vira sem_segmento, mas é ruído de cadastro)
    canon = _canon(lista)
    com = seg.reindex(ativos).dropna()
    com = com[com.ne(SEM_SEGMENTO)]
    fora = com[limpar_rotulo(com).str.casefold().map(canon).isna().to_numpy()]
    vol = consumo.set_index("entidade")["amostras_12m"]
    fora_lista = {"clientes": int(len(fora)), "amostras": float(vol.reindex(fora.index).sum()),
                  "valores": sorted(set(fora.astype(str)))}

    saida = pasta / "segmento"
    saida.mkdir(parents=True, exist_ok=True)
    z = mapa_zoho(accounts).dropna(subset=["nome"])
    nome = z.groupby("entidade")["nome"].agg(lambda s: s.value_counts().idxmax())
    nome_cs = cs.dropna(subset=["entidade"]).drop_duplicates("entidade").set_index("entidade")["CLIENT"]
    lista_m = r["lista"].head(max(FAIXAS)).copy()
    lista_m.insert(1, "nome", lista_m["entidade"].map(nome).fillna(lista_m["entidade"].map(nome_cs)))
    lista_m.to_csv(saida / "maiores_sem_segmento.csv", index=False, encoding="utf-8-sig")
    r["lista"].to_parquet(saida / "sem_segmento_causas.parquet", index=False)
    resumo = {k: v.to_dict(orient="records") for k, v in r.items() if k != "lista"}
    resumo.update(concordancia=conc, fora_lista_com_segmento=fora_lista, lista_valida=sorted(lista),
                  corte=corte, meses=meses)
    (saida / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1, default=float),
                                       encoding="utf-8")
    return resumo


if __name__ == "__main__":
    pasta = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ALS_PASTA_DADOS", "data")
    res = rodar_local(pasta)
    for k in ("geral", "por_causa", "por_faixa", "por_classe", "cruzado"):
        print(f"\n== {k}\n{pd.DataFrame(res[k]).to_string(index=False)}")
    print("\n== concordância", {k: v for k, v in res["concordancia"].items()})
    print("\n== fora da lista (com segmento)", res["fora_lista_com_segmento"])
