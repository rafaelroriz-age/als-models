"""T73: o que o semântico DirectLake precisa já gravado na Gold (DirectLake não aceita Power Query nem coluna calculada).

- Chaves derivadas de uma coluna nas fatos (`entidade_chave`, `cliente_chave`, `segmento_chave`), com as mesmas regras
  das fórmulas M de `src/serving/semantico/gerar.py` (`DERIVADAS`); o teste de drift compara as duas.
- Dimensões `als_fc_dim_entidade`, `als_fc_dim_cliente`, `als_fc_dim_segmento` e `als_fc_dim_periodo`, montadas das
  saídas do contrato com as mesmas regras das consultas M de `DIMENSOES`. Sem `data_corte`: cada gravação substitui
  a dimensão inteira (retrato da última rodada).

Pandas puro: roda igual local e no Fabric.
"""
from __future__ import annotations

import pandas as pd

from src.serving.contrato import Contrato, _c

# coluna derivada → (tipo, descrição) por saída; a ordem é a das colunas acrescentadas na Gold
_ENT = ("entidade_chave", "nivel|entidade_id, liga à dim_entidade")
_CLI_DONO = ("cliente_chave", "o próprio id no nível cliente, senão cliente_id; liga à dim_cliente")
_CLI_SO = ("cliente_chave", "entidade_id no nível cliente, senão vazio; liga à dim_cliente")
_SEG = ("segmento_chave", "entidade_id no nível segmento, senão vazio; liga à dim_segmento")
DERIVADAS_GOLD: dict[str, tuple[tuple[str, str], ...]] = {
    "forecast_consumo": (_ENT, _CLI_DONO),
    "pct_achieved": (_ENT, _CLI_SO),
    "alertas": (_ENT, _CLI_DONO),
    "forecast_vendas": (_CLI_SO, _SEG),
}


def _str(s: pd.Series) -> pd.Series:
    return s.astype(object).where(s.notna(), None)


def com_chaves(nome: str, df: pd.DataFrame) -> pd.DataFrame:
    """Saída do contrato + colunas derivadas (as regras das fórmulas M do Import)."""
    if nome not in DERIVADAS_GOLD:
        return df
    out = df.copy()
    nivel = out["nivel"].astype(str)
    for col, _ in DERIVADAS_GOLD[nome]:
        if col == "entidade_chave":
            out[col] = nivel + "|" + out["entidade_id"].astype(str)
        elif col == "cliente_chave" and nome in ("forecast_consumo", "alertas"):
            out[col] = _str(out["entidade_id"].where(nivel == "cliente", out["cliente_id"]))
        elif col == "cliente_chave":
            out[col] = _str(out["entidade_id"].where(nivel == "cliente"))
        elif col == "segmento_chave":
            out[col] = _str(out["entidade_id"].where(nivel == "segmento"))
    return out


def _distintos(*series: pd.Series) -> list[str]:
    v = pd.concat([s for s in series if s is not None], ignore_index=True).dropna().astype(str)
    return sorted(set(v[v != ""]))


def dimensoes(saidas: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """As 4 dimensões do semântico a partir das saídas presentes (as ausentes só não contribuem)."""
    fc = com_chaves("forecast_consumo", saidas["forecast_consumo"]) if "forecast_consumo" in saidas else None
    al = com_chaves("alertas", saidas["alertas"]) if "alertas" in saidas else None
    pa = com_chaves("pct_achieved", saidas["pct_achieved"]) if "pct_achieved" in saidas else None
    fv = com_chaves("forecast_vendas", saidas["forecast_vendas"]) if "forecast_vendas" in saidas else None
    rc = saidas.get("resumo_cliente")
    campos = ["entidade_chave", "nivel", "entidade_id", "entidade_nome", "cliente_id", "segmento"]

    ent = pd.concat([d[[c for c in campos if c in d]] for d in (fc, al, pa) if d is not None], ignore_index=True)
    ent = ent.reindex(columns=campos).drop_duplicates("entidade_chave").reset_index(drop=True)
    for c in campos:
        ent[c] = _str(ent[c])

    partes = []
    if rc is not None and len(rc):
        partes.append(rc[[c for c in ("cliente_id", "cliente_nome", "segmento", "pais", "moeda") if c in rc]])
    for d in (fc, pa):
        if d is not None:
            c = d[d["nivel"] == "cliente"][["entidade_id", "entidade_nome", "segmento"]]
            partes.append(c.rename(columns={"entidade_id": "cliente_id", "entidade_nome": "cliente_nome"}))
    for d, cols in ((fc, ["cliente_chave", "segmento"]), (al, ["cliente_chave", "segmento"]), (fv, ["cliente_chave"])):
        if d is not None:
            x = d[cols].rename(columns={"cliente_chave": "cliente_id"})
            partes.append(x.assign(cliente_nome=x["cliente_id"]))
    cli = pd.concat(partes, ignore_index=True).reindex(columns=["cliente_id", "cliente_nome", "segmento", "pais",
                                                                "moeda"])
    cli = cli[cli["cliente_id"].notna() & (cli["cliente_id"].astype(str) != "")]
    cli = cli.drop_duplicates("cliente_id").reset_index(drop=True)
    for c in cli:
        cli[c] = _str(cli[c])

    seg = _distintos(*(d["segmento"] for d in (fc, pa, al, rc) if d is not None),
                     fv["segmento_chave"] if fv is not None else None)
    seg = pd.DataFrame({"segmento": pd.Series(seg, dtype=object)})

    vm, ad = saidas.get("vendas_mensal"), saidas.get("acompanhamento_diario")   # só alargam o calendário (D35)
    datas = pd.concat([pd.to_datetime(d["periodo"]) for d in (fc, al, fv, vm, ad) if d is not None], ignore_index=True)
    if datas.dropna().empty:
        dias = pd.DatetimeIndex([])
    else:
        ini = datas.min().to_period("M").to_timestamp()
        fim = datas.max().to_period("M").to_timestamp() + pd.offsets.MonthEnd(0)
        dias = pd.date_range(ini, fim, freq="D")
    per = pd.DataFrame({"data": dias, "ano": dias.year.astype("int64"), "trimestre": dias.quarter.astype("int64"),
                        "mes_num": dias.month.astype("int64"), "ano_mes": dias.strftime("%Y-%m").astype(object),
                        "inicio_mes": dias.to_period("M").to_timestamp(),
                        "inicio_semana": dias - pd.to_timedelta(dias.weekday, unit="D")})
    return {"dim_entidade": ent, "dim_cliente": cli, "dim_segmento": seg, "dim_periodo": per}


def _k(nome: str, colunas: tuple, chave: str, descricao: str) -> Contrato:
    return Contrato(nome=nome, pre_consulta=f"v_als_{nome}", arquivo=f"{nome}.parquet", colunas=colunas,
                    chave=(chave,), granularidade=descricao, corte="retrato da última rodada (sem data_corte)",
                    corte_unico=False)


CONTRATOS_DIM: dict[str, Contrato] = {k.nome: k for k in (
    _k("dim_entidade", (
        _c("entidade_chave", "str", descricao="nivel|entidade_id"),
        _c("nivel", "str", descricao="segmento | cliente | equipamento"),
        _c("entidade_id", "str", descricao="id no nível (raiz do CNPJ no cliente; id do equipamento)"),
        _c("entidade_nome", "str", True, "rótulo exibido"),
        _c("cliente_id", "str", True, "cliente dono (vazio no nível segmento)"),
        _c("segmento", "str", True, "segmento do cliente")),
       "entidade_chave", "uma linha por nível × entidade das saídas de consumo"),
    _k("dim_cliente", (
        _c("cliente_id", "str", descricao="id do cliente (raiz do CNPJ quando há)"),
        _c("cliente_nome", "str", True, "nome do cliente"),
        _c("segmento", "str", True, "segmento do cliente"),
        _c("pais", "str", True, "país das amostras do cliente (operacao_id do S360, T53)"),
        _c("moeda", "str", True, "moeda do cadastro do cliente no S360")),
       "cliente_id", "clientes citados nas saídas"),
    _k("dim_segmento", (_c("segmento", "str", descricao="segmento de mercado do cliente"),),
       "segmento", "segmentos citados nas saídas"),
    _k("dim_periodo", (
        _c("data", "date", descricao="dia"), _c("ano", "int", descricao="ano"),
        _c("trimestre", "int", descricao="trimestre do ano (1 a 4)"), _c("mes_num", "int", descricao="mês (1 a 12)"),
        _c("ano_mes", "str", descricao="AAAA-MM"), _c("inicio_mes", "date", descricao="1º dia do mês"),
        _c("inicio_semana", "date", descricao="segunda-feira da semana")),
       "data", "calendário diário do 1º ao último mês das saídas"),
)}


def preparar(saidas: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """O que vai para a Gold: as saídas (fatos com as chaves derivadas) + as dimensões."""
    out = {n: com_chaves(n, df) for n, df in saidas.items()}
    if "forecast_consumo" in saidas:
        out.update(dimensoes(saidas))
    return out
