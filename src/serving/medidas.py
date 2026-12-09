"""D40: camada de medidas dos notebooks (substitui as medidas DAX dos semânticos `als_consumo` e `als_vendas`).

Sem licença Power BI para criar ou editar os semânticos (docs_fabric/31), as medidas passam a ser calculadas aqui, em
pandas, com os **mesmos nomes, pastas e formatos** das medidas DAX de `src/serving/semantico/gerar.py` (`MEDIDAS`,
congelado). A regra de cada uma repete a do DAX:
- só a rodada mais recente (`data_corte`; `data_leitura` no mês corrente);
- consumo no nível segmento e granularidade mês (o "Nível ativo" sem filtro de cliente); vendas no nível total, ou
  segmento no recorte por segmento;
- quantis (p10/p90) não somam: só têm valor quando o recorte cai em exatamente uma linha (segmento × mês);
- backtest ponderado pelo nº de pares (`n`);
- DIVIDE: divisão por zero ou vazio = vazio; soma de vazios = vazio (BLANK).

`consumo(tabelas)`, `vendas(tabelas)` e `diario(acompanhamento)` devolvem a tabela longa dos contratos
`medidas_consumo`, `medidas_vendas` e `medidas_diario` (src/serving/contrato.py): uma linha por medida × recorte
(total, segmento, país, laboratório, classe) × período (vazio = todos os períodos). `gravar` valida (G4) e grava o
parquet; a Gold `als_fc_medidas_*` é gravada pelo notebook com `gold.gravar`. Pandas puro, roda igual local e no Fabric.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

_N, _P, _R, _R2, _D = "#,##0", "0.0%", "R$ #,##0", "R$ #,##0.00", "dd/mm/yyyy"
COBERTURA_DECLARADA = 0.8
TODOS = "todos"
KPIS_CONSUMO = ("consumo_real", "consumo_potencial")


# ---------------------------------------------------------------- T128: regras comuns aos relatórios
FRACAO_MADURO = 0.90    # T107/D43: mês com ≥ 90% lançado (relativo ao fim da curva de completude) é maduro
                        # (mesmo limiar de acompanhamento.FRACAO_ALERTA, T106)
ROTULO_3M = {"igual": "= mesmo período do ano anterior", "ritmo": "vs ritmo recente",
             "ano_anterior": "vs ano anterior"}


def leitura_da_rodada(corte, diario: pd.DataFrame | None = None) -> pd.Timestamp:
    """Data em que se mede a maturidade dos meses: o corte ou, se houver leitura diária posterior, a última leitura."""
    c = pd.Timestamp(corte).normalize()
    if diario is not None and len(diario) and "data_leitura" in diario:
        d = pd.to_datetime(diario["data_leitura"]).max()
        if pd.notna(d):
            return max(c, pd.Timestamp(d).normalize())
    return c


def fracao_relativa(mes, curva: pd.DataFrame | None, leitura) -> float:
    """Fração do `mes` já lançada na `leitura`, relativa ao fim da curva de `completude` (NaN sem curva)."""
    if curva is None or not len(curva):
        return np.nan
    from src.pipeline.acompanhamento import fracao_chegada
    fim = float(curva["fracao"].iloc[-1]) or 1.0
    dias = (pd.Timestamp(leitura) - (pd.Timestamp(mes) + pd.offsets.MonthEnd(0))).days
    return fracao_chegada(curva, max(int(dias), 0)) / fim


def ultimo_mes_maduro(corte, completude: pd.DataFrame | None = None, leitura=None) -> pd.Timestamp:
    """T128: último mês fechado antes do `corte` com ≥ FRACAO_MADURO lançado na `leitura` (padrão: o corte). Sem curva,
    ou sem mês maduro nos 24 meses anteriores (rodada antiga), o mês anterior ao corte."""
    c = pd.Timestamp(corte).to_period("M").to_timestamp()
    ult = c - pd.DateOffset(months=1)
    if completude is None or not len(completude):
        return ult
    lei = pd.Timestamp(corte if leitura is None else leitura)
    for k in range(24):
        m = ult - pd.DateOffset(months=k)
        if fracao_relativa(m, completude, lei) >= FRACAO_MADURO:
            return m
    return ult


def janela_12m(corte, completude: pd.DataFrame | None = None, leitura=None) -> tuple[pd.Timestamp, pd.Timestamp]:
    """T128: (primeiro, último) mês dos 12 meses maduros, inclusive. Função única do "realizado 12 meses" do técnico,
    do executivo, do % Achieved (`dev.pct_achieved`) e das amostras de 12 meses do relatório de vendas."""
    fim = ultimo_mes_maduro(corte, completude, leitura)
    return fim - pd.DateOffset(months=11), fim


def comparacao_3m(modelo) -> str:
    """T128: com o que a previsão de 3 meses é comparada, igual no técnico e no executivo (T107/T125): `igual` (o
    modelo repete o ano anterior em todos os níveis), `ritmo` (o total vem de modelo sem sazonalidade: média dos 12
    meses maduros × meses) ou `ano_anterior` (mesmos meses do ano anterior). Rótulos em ROTULO_3M."""
    from src.serving.relatorio_texto import _ingenuo, sem_sazonalidade
    rot = str(modelo or "").split("+")[0]
    if _ingenuo({"modelo": rot}):
        return "igual"
    return "ritmo" if sem_sazonalidade(rot) else "ano_anterior"


def frase_cobertura(cob: pd.DataFrame | None) -> str:
    """T128: a frase da faixa p10–p90 vem da cobertura medida no backtest (`cobertura_calibrada`, G5), não de um
    número fixo. Sem a tabela, diz que a medida não veio."""
    s = pd.Series(dtype=float) if cob is None or "cobertura_calibrada" not in cob else \
        pd.to_numeric(cob["cobertura_calibrada"], errors="coerce").dropna()
    alvo = f"{COBERTURA_DECLARADA * 100:.0f}%"
    if not len(s):
        return f"a medida de quantas vezes ela acertou não veio nesta rodada (alvo {alvo})"  # T136: sem estrangeirismo
    a, b = (f"{v * 100:.0f}%" for v in (s.min(), s.max()))
    faixa = a if a == b else f"{a} a {b}"
    return f"no teste no passado, ela cobriu o realizado em {faixa} dos casos (alvo {alvo})"   # T136


@dataclass(frozen=True)
class Medida:
    nome: str
    pasta: str
    formato: str
    kpi: str                  # consumo | vendas | diario (mês corrente, KPI 1)
    materializada: bool = True   # False: contexto (nível ativo) ou data, que já está nas colunas da tabela


# catálogo: mesma ordem e mesmos nomes do semântico (o teste confere contra gerar.MEDIDAS)
CATALOGO: tuple[Medida, ...] = (
    Medida("Nível ativo", "Contexto", "", "consumo", False),
    Medida("Granularidade ativa", "Contexto", "", "consumo", False),
    Medida("Nível vendas ativo", "Contexto", "", "vendas", False),
    Medida("Consumo realizado", "Consumo Real", _N, "consumo"),
    Medida("Consumo previsto p50", "Consumo Real", _N, "consumo"),
    Medida("Consumo Real", "Consumo Real", _N, "consumo"),
    Medida("Consumo previsto p10", "Intervalo p10-p90", _N, "consumo"),
    Medida("Consumo previsto p90", "Intervalo p10-p90", _N, "consumo"),
    Medida("Amplitude do intervalo", "Intervalo p10-p90", _N, "consumo"),
    Medida("Consumo potencial", "Potencial", _N, "consumo"),
    Medida("Potencial p10", "Potencial", _N, "consumo"),
    Medida("Potencial p90", "Potencial", _N, "consumo"),
    Medida("Gap para o potencial", "Potencial", _N, "consumo"),
    Medida("Realizado 12m", "% Achieved", _N, "consumo"),
    Medida("Potencial 12m", "% Achieved", _N, "consumo"),
    Medida("% Achieved", "% Achieved", _P, "consumo"),
    Medida("Alertas abertos", "Alertas", _N, "consumo"),
    Medida("Alertas de queda", "Alertas", _N, "consumo"),
    Medida("Alertas de churn", "Alertas", _N, "consumo"),
    Medida("Queda média", "Alertas", _P, "consumo"),
    Medida("Clientes em queda", "Alertas", _N, "consumo"),
    Medida("Equipamentos em churn", "Alertas", _N, "consumo"),
    Medida("Faturamento p10", "Vendas (KPI 2)", _R, "vendas"),
    Medida("Faturamento p50", "Vendas (KPI 2)", _R, "vendas"),
    Medida("Faturamento p90", "Vendas (KPI 2)", _R, "vendas"),
    Medida("WAPE (backtest)", "Backtest", _P, "consumo"),
    Medida("Viés (backtest)", "Backtest", _P, "consumo"),
    Medida("Cobertura p10-p90 (backtest)", "Backtest", _P, "consumo"),
    Medida("Cobertura declarada", "Backtest", _P, "consumo"),     # também no vendas
    Medida("Clientes no resumo", "Resumo por cliente", _N, "consumo"),
    Medida("Previsão 3 meses (clientes)", "Resumo por cliente", _N, "consumo"),
    Medida("Previsão 12 meses (clientes)", "Resumo por cliente", _N, "consumo"),
    Medida("Realizado 12m (clientes)", "Resumo por cliente", _N, "consumo"),
    Medida("Clientes em risco alto", "Resumo por cliente", _N, "consumo"),
    Medida("Clientes com alerta", "Resumo por cliente", _N, "consumo"),
    Medida("Clientes abaixo de 50% do potencial", "Resumo por cliente", _N, "consumo"),
    Medida("Amostras 12m por laboratório", "Laboratório e país", _N, "consumo"),
    Medida("Clientes no laboratório", "Laboratório e país", _N, "consumo"),
    Medida("Rodada de consumo (data de corte)", "Contexto", _D, "consumo", False),
    Medida("Nível diário ativo", "Contexto", "", "diario", False),
    Medida("Última leitura diária", "Mês corrente", _D, "diario", False),
    Medida("Realizado no mês", "Mês corrente", _N, "diario"),
    Medida("Previsto do mês (p50)", "Mês corrente", _N, "diario"),
    Medida("% do previsto no mês", "Mês corrente", _P, "diario"),
    Medida("Esperado até a leitura", "Mês corrente", _N, "diario"),
    Medida("Ritmo no mês", "Mês corrente", _P, "diario"),
    Medida("Projeção do mês", "Mês corrente", _N, "diario"),
    Medida("Clientes em queda no mês", "Mês corrente", _N, "diario"),
    Medida("Clientes sem envio no mês", "Mês corrente", _N, "diario"),
    Medida("Rodada de vendas (data de corte)", "Vendas (KPI 2)", _R, "vendas", False),
    Medida("Faturamento previsto 3 meses", "Vendas (KPI 2)", _R, "vendas"),
    Medida("Faturamento previsto 12 meses", "Vendas (KPI 2)", _R, "vendas"),
    Medida("Receita recorrente (base)", "Vendas (KPI 2)", _R, "vendas"),
    Medida("Receita não recorrente", "Vendas (KPI 2)", _R, "vendas"),
    Medida("Perda por churn (receita)", "Vendas (KPI 2)", _R, "vendas"),
    Medida("Faturamento realizado", "Faturamento realizado", _R, "vendas"),
    Medida("Faturamento de análises", "Faturamento realizado", _R, "vendas"),
    Medida("Faturamento de kits", "Faturamento realizado", _R, "vendas"),
    Medida("Outros faturamentos", "Faturamento realizado", _R, "vendas"),
    Medida("Amostras na base de vendas", "Faturamento realizado", _N, "vendas"),
    Medida("R$ por amostra (faturamento)", "R$ por amostra", _R2, "vendas"),
    Medida("R$ por amostra (análise)", "R$ por amostra", _R2, "vendas"),
    Medida("Mediana de R$ por amostra (clientes)", "R$ por amostra", _R2, "vendas"),
    Medida("Receita 12m por classe", "Classes de cliente", _R, "vendas"),
    Medida("Clientes por classe", "Classes de cliente", _N, "vendas"),
    Medida("% da receita 12m", "Classes de cliente", _P, "vendas"),
    # T143 (37 R2): só no Python (o semântico está congelado, D40); `SO_PYTHON` tira estas da conferência com o DAX
    Medida("Aderência hierárquica", "Aderência", _P, "consumo"),
    Medida("Compartimentos cadastrados", "Aderência", _N, "consumo"),
    Medida("Compartimentos coletados", "Aderência", _N, "consumo"),
    Medida("Equipamentos com corte parcial", "Aderência", _N, "consumo"),
    Medida("Equipamentos parados (aderência)", "Aderência", _N, "consumo"),
    # T152 (37 R1–R3): perda progressiva (família → equipamento → compartimento), também só no Python
    Medida("Equipamentos parados (perda progressiva)", "Perda progressiva", _N, "consumo"),
    Medida("Equipamentos com compartimento cortado", "Perda progressiva", _N, "consumo"),
    Medida("Compartimentos cortados", "Perda progressiva", _N, "consumo"),
    Medida("Clientes reduzindo a coleta", "Perda progressiva", _N, "consumo"),
    Medida("Clientes parados (perda progressiva)", "Perda progressiva", _N, "consumo"),
    Medida("WAPE do faturamento (backtest)", "Backtest", _P, "vendas"),
    Medida("Viés do faturamento (backtest)", "Backtest", _P, "vendas"),
    Medida("Cobertura p10-p90 do faturamento (backtest)", "Backtest", _P, "vendas"),
)
SO_PYTHON = ("Aderência hierárquica", "Compartimentos cadastrados", "Compartimentos coletados",
             "Equipamentos com corte parcial", "Equipamentos parados (aderência)",
             "Equipamentos parados (perda progressiva)", "Equipamentos com compartimento cortado",
             "Compartimentos cortados", "Clientes reduzindo a coleta", "Clientes parados (perda progressiva)")
_POR_NOME = {m.nome: m for m in CATALOGO}


# ---------------------------------------------------------------- aritmética do DAX (BLANK)
def _f(v) -> float:
    return np.nan if v is None or pd.isna(v) else float(v)


def _soma(s: pd.Series) -> float:
    return float(s.sum(min_count=1)) if len(s) else np.nan


def _mais(a, b) -> float:
    a, b = _f(a), _f(b)
    return np.nan if np.isnan(a) and np.isnan(b) else np.nansum([a, b])


def _menos(a, b) -> float:
    a, b = _f(a), _f(b)
    return np.nan if np.isnan(a) and np.isnan(b) else (0.0 if np.isnan(a) else a) - (0.0 if np.isnan(b) else b)


def dividir(a, b) -> float:
    a, b = _f(a), _f(b)
    return np.nan if np.isnan(a) or np.isnan(b) or b == 0 else a / b


def _quantil(s: pd.Series) -> float:
    nn = s.dropna()
    return float(nn.iat[0]) if len(nn) == 1 else np.nan


def _ultima(df: pd.DataFrame | None, col: str = "data_corte") -> pd.DataFrame:
    if df is None or not len(df):
        return pd.DataFrame()
    if col not in df:
        return df.reset_index(drop=True)
    d = pd.to_datetime(df[col])
    return df[d == d.max()].reset_index(drop=True)


def _data(df: pd.DataFrame, col: str = "data_corte"):
    return pd.Timestamp(pd.to_datetime(df[col]).max()) if len(df) and col in df else pd.NaT


def _grupos(df: pd.DataFrame, por: dict[str, str]):
    """(recorte, valor, linhas): o total e, para cada recorte em `por` ({recorte: coluna}), cada valor da coluna."""
    yield "total", TODOS, df
    for recorte, col in por.items():
        if col in df:
            for v, g in df.groupby(df[col].fillna("sem " + recorte).astype(str), sort=True):
                yield recorte, v, g


class _Linhas:
    def __init__(self):
        self.out: list[dict] = []

    def add(self, nome: str, recorte: str, valor_recorte: str, valor, periodo=None):
        m = _POR_NOME[nome]
        self.out.append({"pasta": m.pasta, "medida": nome, "formato": m.formato, "recorte": recorte,
                         "recorte_valor": str(valor_recorte), "periodo": periodo, "valor": _f(valor)})

    def frame(self, kpi: str, **extra) -> pd.DataFrame:
        df = pd.DataFrame(self.out, columns=["pasta", "medida", "formato", "recorte", "recorte_valor", "periodo",
                                             "valor"])
        df.insert(0, "kpi", kpi)
        df["periodo"] = pd.to_datetime(df["periodo"])
        for k, v in extra.items():
            df[k] = pd.Timestamp(v) if v is not None and not pd.isna(v) else pd.NaT
        return df


def _ponderada(bt: pd.DataFrame, col: str) -> float:
    t = bt[bt[col].notna()] if col in bt else bt.iloc[0:0]
    return dividir((t[col] * t["n"]).sum(), t["n"].sum()) if len(t) else np.nan


# ---------------------------------------------------------------- consumo (KPI 1)
def _forecast(L: _Linhas, fc: pd.DataFrame) -> None:
    if not len(fc):
        return
    m = fc["nivel"] == "segmento"
    if "granularidade" in fc:
        m &= fc["granularidade"] == "mes"
    f = fc[m]
    if not len(f):
        return
    f = f.assign(_p=pd.to_datetime(f["periodo"]))
    for recorte, v, g in _grupos(f, {"segmento": "segmento"}):
        for periodo, gg in [(None, g), *((p, x) for p, x in g.groupby("_p", sort=True))]:
            real, p50 = _soma(gg["realizado"]), _soma(gg["prev_p50"])
            p10, p90 = _quantil(gg["prev_p10"]), _quantil(gg["prev_p90"])
            pot = _soma(gg["potencial"])
            cr = _mais(real, p50)
            for nome, val in (("Consumo realizado", real), ("Consumo previsto p50", p50), ("Consumo Real", cr),
                              ("Consumo previsto p10", p10), ("Consumo previsto p90", p90),
                              ("Amplitude do intervalo", _menos(p90, p10)), ("Consumo potencial", pot),
                              ("Potencial p10", _quantil(gg["potencial_p10"])),
                              ("Potencial p90", _quantil(gg["potencial_p90"])),
                              ("Gap para o potencial", _menos(pot, cr))):
                L.add(nome, recorte, v, val, periodo)


def _achieved(L: _Linhas, pa: pd.DataFrame) -> None:
    p = pa[pa["nivel"] == "segmento"] if len(pa) else pa
    if not len(p):
        return
    for recorte, v, g in _grupos(p, {"segmento": "segmento"}):
        base = g[g["potencial_12m"] > 0]
        L.add("Realizado 12m", recorte, v, _soma(g["realizado_12m"]))
        L.add("Potencial 12m", recorte, v, _soma(g["potencial_12m"]))
        L.add("% Achieved", recorte, v, dividir(base["realizado_12m"].sum(), base["potencial_12m"].sum())
              if len(base) else np.nan)


def _alertas(L: _Linhas, al: pd.DataFrame) -> None:
    if al is None or not len(al):
        return
    for recorte, v, g in _grupos(al, {"segmento": "segmento"}):
        q, c = g[g["tipo"] == "queda"], g[g["tipo"] == "churn"]
        L.add("Alertas abertos", recorte, v, len(g))
        L.add("Alertas de queda", recorte, v, len(q) or np.nan)
        L.add("Alertas de churn", recorte, v, len(c) or np.nan)
        L.add("Queda média", recorte, v, q["variacao_pct"].mean() if len(q) else np.nan)
        L.add("Clientes em queda", recorte, v, q["entidade_id"].nunique() or np.nan)
        L.add("Equipamentos em churn", recorte, v, c["entidade_id"].nunique() or np.nan)


def _backtest(L: _Linhas, bt: pd.DataFrame | None, kpis, nomes: tuple[str, str, str]) -> None:
    if bt is None or not len(bt):
        return
    if "kpi" in bt:
        bt = bt[bt["kpi"].isin(kpis)]
    bt = _ultima(bt)
    if not len(bt):
        return
    for nome, col in zip(nomes, ("wape", "bias_pct", "cobertura")):
        L.add(nome, "total", TODOS, _ponderada(bt, col))


def _resumo(L: _Linhas, rc: pd.DataFrame) -> None:
    if not len(rc):
        return
    por = {"segmento": "segmento", "pais": "pais", "laboratorio": "laboratorio_principal_nome"}
    for recorte, v, g in _grupos(rc, por):
        L.add("Clientes no resumo", recorte, v, len(g))
        L.add("Previsão 3 meses (clientes)", recorte, v, _soma(g["prev_3m_p50"]))
        L.add("Previsão 12 meses (clientes)", recorte, v, _soma(g["prev_12m_p50"]))
        L.add("Realizado 12m (clientes)", recorte, v, _soma(g["realizado_12m"]))
        L.add("Clientes em risco alto", recorte, v, int((g["faixa_risco_churn"] == "alto").sum()) or np.nan)
        L.add("Clientes com alerta", recorte, v, int(g["alerta_tipo"].notna().sum()) or np.nan)
        L.add("Clientes abaixo de 50% do potencial", recorte, v, int((g["pct_achieved"] < 0.5).sum()) or np.nan)


def _mix(L: _Linhas, mx: pd.DataFrame) -> None:
    if not len(mx):
        return
    for recorte, v, g in _grupos(mx, {"laboratorio": "laboratorio_nome", "pais": "pais"}):
        L.add("Amostras 12m por laboratório", recorte, v, _soma(g["amostras_12m"]))
        L.add("Clientes no laboratório", recorte, v, g["cliente_id"].nunique() or np.nan)


def _aderencia(L: _Linhas, ad: pd.DataFrame) -> None:
    """Aderência hierárquica (T143): uma linha da tabela vira um recorte (geral = total; cliente, família, compartimento).
    A razão é recalculada da soma dos compartimentos, não da média das linhas."""
    if not len(ad):
        return
    for _, r in ad.iterrows():
        if r["nivel"] == "geral":
            recorte, v = "total", TODOS
        elif r["nivel"] == "cliente":
            recorte, v = "cliente", r["entidade_id"]
        elif r["nivel"] == "familia":
            recorte, v = "familia", r["familia"] if r["entidade_id"] == TODOS else f"{r['entidade_id']} | {r['familia']}"
        else:
            recorte, v = "compartimento", r["tipo_compartimento"]
        L.add("Aderência hierárquica", recorte, v, dividir(r["compartimentos_coletados"], r["compartimentos_cadastrados"]))
        L.add("Compartimentos cadastrados", recorte, v, r["compartimentos_cadastrados"])
        L.add("Compartimentos coletados", recorte, v, r["compartimentos_coletados"])
        L.add("Equipamentos com corte parcial", recorte, v, r["equipamentos_parciais"] or np.nan)
        L.add("Equipamentos parados (aderência)", recorte, v, r["equipamentos_parados"] or np.nan)


def _perda_progressiva(L: _Linhas, cp: pd.DataFrame) -> None:
    """Perda progressiva (T152): total, cada segmento, cada família e cada tipo de compartimento (linhas com
    `segmento = todos`). A aderência entra aqui só por segmento: o total, a família e o compartimento já vêm da
    `aderencia_hierarquica` (T143), e as duas tabelas não podem repetir a mesma medida × recorte."""
    if not len(cp):
        return
    for _, r in cp.iterrows():
        if r["nivel"] == "total":
            recorte, v = "total", TODOS
        elif r["nivel"] == "segmento":
            recorte, v = "segmento", r["segmento"]
            L.add("Aderência hierárquica", recorte, v, dividir(r["compartimentos_coletados"],
                                                                r["compartimentos_cadastrados"]))
        elif r["segmento"] != TODOS:
            continue                                   # segmento × família/compartimento: fica só na tabela
        elif r["nivel"] == "familia":
            recorte, v = "familia", r["familia"]
        else:
            recorte, v = "compartimento", r["tipo_compartimento"]
        L.add("Equipamentos parados (perda progressiva)", recorte, v, r["equipamentos_parados"] or np.nan)
        L.add("Equipamentos com compartimento cortado", recorte, v, r["equipamentos_corte_compartimento"] or np.nan)
        L.add("Compartimentos cortados", recorte, v, r["compartimentos_cortados"] or np.nan)
        L.add("Clientes reduzindo a coleta", recorte, v, r["clientes_reduzindo"] or np.nan)
        L.add("Clientes parados (perda progressiva)", recorte, v, r["clientes_parados"] or np.nan)


def consumo(t: dict) -> pd.DataFrame:
    """Medidas do KPI 1 (rodada mensal) a partir das saídas de consumo: forecast_consumo, pct_achieved, alertas,
    backtest_metricas, resumo_cliente, mix_laboratorio (as ausentes ficam sem linhas)."""
    fc = _ultima(t.get("forecast_consumo"))
    L = _Linhas()
    _forecast(L, fc)
    _achieved(L, _ultima(t.get("pct_achieved")))
    _alertas(L, t.get("alertas"))              # retrato atual (sem filtro de rodada, como no DAX)
    _backtest(L, t.get("backtest_metricas"), KPIS_CONSUMO,
              ("WAPE (backtest)", "Viés (backtest)", "Cobertura p10-p90 (backtest)"))
    L.add("Cobertura declarada", "total", TODOS, COBERTURA_DECLARADA)
    _resumo(L, _ultima(t.get("resumo_cliente")))
    _mix(L, _ultima(t.get("mix_laboratorio")))
    _aderencia(L, _ultima(t.get("aderencia_hierarquica")))
    _perda_progressiva(L, _ultima(t.get("churn_progressivo")))
    corte = _data(fc)
    for nome in ("resumo_cliente", "churn_progressivo", "aderencia_hierarquica"):   # sem forecast: a 1ª que houver
        if pd.isna(corte):
            corte = _data(_ultima(t.get(nome)))
    return L.frame("consumo", data_corte=corte)


# ---------------------------------------------------------------- vendas (KPI 2)
def vendas(t: dict) -> pd.DataFrame:
    """Medidas do KPI 2 a partir de forecast_vendas, vendas_mensal, vendas_parametros, vendas_classes e do
    backtest de faturamento (`backtest_vendas_metricas` de saida/vendas/, fora da Gold)."""
    fv = _ultima(t.get("forecast_vendas"))
    L = _Linhas()
    if len(fv):
        fv = fv.assign(_p=pd.to_datetime(fv["periodo"]))
        grupos = [("total", TODOS, fv[fv["nivel"] == "total"])]
        seg = fv[fv["nivel"] == "segmento"]
        grupos += [("segmento", str(v), g) for v, g in seg.groupby(seg["entidade_id"].astype(str), sort=True)]
        for recorte, v, g in grupos:
            if not len(g):
                continue
            for periodo, gg in [(None, g), *((p, x) for p, x in g.groupby("_p", sort=True))]:
                L.add("Faturamento p10", recorte, v, _quantil(gg["faturamento_p10"]), periodo)
                L.add("Faturamento p50", recorte, v, _soma(gg["faturamento_p50"]), periodo)
                L.add("Faturamento p90", recorte, v, _quantil(gg["faturamento_p90"]), periodo)
                L.add("Receita recorrente (base)", recorte, v, _soma(gg["recorrente_base"]), periodo)
                L.add("Receita não recorrente", recorte, v, _soma(gg["nao_recorrente"]), periodo)
                L.add("Perda por churn (receita)", recorte, v, _soma(gg["churn"]), periodo)
            L.add("Faturamento previsto 3 meses", recorte, v, _soma(g.loc[g["h"] <= 3, "faturamento_p50"]))
            L.add("Faturamento previsto 12 meses", recorte, v, _soma(g.loc[g["h"] <= 12, "faturamento_p50"]))
    vm = _ultima(t.get("vendas_mensal"))
    if len(vm):
        vm = vm.assign(_p=pd.to_datetime(vm["periodo"]))
        for periodo, g in [(None, vm), *((p, x) for p, x in vm.groupby("_p", sort=True))]:
            for nome, col in (("Faturamento realizado", "faturamento"), ("Faturamento de análises", "analise"),
                              ("Faturamento de kits", "kit"), ("Outros faturamentos", "outros"),
                              ("Amostras na base de vendas", "amostras")):
                L.add(nome, "total", TODOS, _soma(g[col]), periodo)
    vp = _ultima(t.get("vendas_parametros"))
    if len(vp):
        def par(col, alvo):
            s = vp.loc[vp["alvo"] == alvo, col].dropna()
            return s.max() if len(s) else np.nan
        L.add("R$ por amostra (faturamento)", "total", TODOS, par("receita_por_amostra", "faturamento"))
        L.add("R$ por amostra (análise)", "total", TODOS, par("receita_por_amostra", "analise"))
        L.add("Mediana de R$ por amostra (clientes)", "total", TODOS, par("mediana_por_entidade", "faturamento"))
    vc = _ultima(t.get("vendas_classes"))
    if len(vc):
        for recorte, v, g in _grupos(vc, {"classe": "classe"}):
            L.add("Receita 12m por classe", recorte, v, _soma(g["receita_12m"]))
            L.add("Clientes por classe", recorte, v, _soma(g["clientes"]))
            L.add("% da receita 12m", recorte, v, _soma(g["pct_receita"]))
    _backtest(L, t.get("backtest_vendas_metricas"), ("faturamento",),
              ("WAPE do faturamento (backtest)", "Viés do faturamento (backtest)",
               "Cobertura p10-p90 do faturamento (backtest)"))
    L.add("Cobertura declarada", "total", TODOS, COBERTURA_DECLARADA)
    corte = next((_data(x) for x in (fv, vm, vp, vc) if len(x)), pd.NaT)
    return L.frame("vendas", data_corte=corte)


# ---------------------------------------------------------------- mês corrente (diário, KPI 1)
def diario(acomp: pd.DataFrame) -> pd.DataFrame:
    """Medidas do mês corrente a partir do `acompanhamento_diario` (última leitura)."""
    d = _ultima(acomp, "data_leitura")
    L = _Linhas()
    if len(d):
        grupos = [("total", TODOS, d[d["nivel"] == "total"])]
        seg = d[d["nivel"] == "segmento"]
        grupos += [("segmento", str(v), g) for v, g in seg.groupby(seg["entidade_id"].astype(str), sort=True)]
        cli = d[d["nivel"] == "cliente"]
        for recorte, v, g in grupos:
            c = cli if recorte == "total" else cli[cli["segmento"].astype(str) == v]
            real, prev, esp = _soma(g["realizado_mes"]), _soma(g["prev_p50"]), _soma(g["esperado_ate_hoje"])
            L.add("Realizado no mês", recorte, v, real)
            L.add("Previsto do mês (p50)", recorte, v, prev)
            L.add("% do previsto no mês", recorte, v, dividir(real, prev))
            L.add("Esperado até a leitura", recorte, v, esp)
            L.add("Ritmo no mês", recorte, v, dividir(real, esp))
            L.add("Projeção do mês", recorte, v, _soma(g["projecao_mes"]))
            L.add("Clientes em queda no mês", recorte, v, int((c["alerta_tipo"] == "queda_no_mes").sum()) or np.nan)
            L.add("Clientes sem envio no mês", recorte, v,
                  int((c["alerta_tipo"] == "sem_envio_no_mes").sum()) or np.nan)
    dc = _data(d, "data_corte_previsao") if len(d) and "data_corte_previsao" in d else pd.NaT
    return L.frame("consumo", data_leitura=_data(d, "data_leitura"), data_corte_previsao=dc)


# ---------------------------------------------------------------- consulta e gravação
def valor(med: pd.DataFrame, nome: str, recorte: str = "total", recorte_valor: str = TODOS, periodo=None) -> float:
    """Valor de uma medida da tabela longa (vazio se não houver)."""
    m = (med["medida"] == nome) & (med["recorte"] == recorte) & (med["recorte_valor"] == recorte_valor)
    m &= med["periodo"].isna() if periodo is None else pd.to_datetime(med["periodo"]) == pd.Timestamp(periodo)
    s = med.loc[m, "valor"]
    return float(s.iat[0]) if len(s) else np.nan


def gravar(medidas: dict[str, pd.DataFrame], pasta: Path) -> dict:
    """Valida no G4 (contratos `medidas_*`) e grava `<nome>.parquet` em `pasta` só das aprovadas."""
    from src.serving.contrato import aprovado, contrato, validar
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    rel: dict = {"gravadas": [], "reprovadas": [], "falhas_g4": []}
    for nome, df in medidas.items():
        res = validar(nome, df)
        rel["falhas_g4"] += [g for g in res if not g["ok"]]
        if aprovado(res):
            df.to_parquet(pasta / contrato(nome).arquivo, index=False, coerce_timestamps="us",
                          allow_truncated_timestamps=True)
            rel["gravadas"].append({"saida": nome, "arquivo": contrato(nome).arquivo, "linhas": len(df)})
        else:
            rel["reprovadas"].append(nome)
    return rel
