"""Contratos dos artefatos do backtest (Files/als_oilmodel/saida/backtest/, T41/T43), usados na auditoria do
medalhão (doc 23). Ficam fora de `contrato.CONTRATOS`: `validar_todas` (G4 do pipeline) não muda e o pacote
colado no Fabric não cresce; `contrato.validar(nome, df)` reconhece estes nomes por import tardio.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.gates.checks import Resultado
from src.serving.contrato import NIVEIS_CONSUMO, PASTA_SAIDA, Contrato, _c, _datas

NIVEIS_CALIBRACAO = (*NIVEIS_CONSUMO, "total")   # T66: o total tem calibração própria (horizonte 0 = todos)

PASTA_BACKTEST = f"{PASTA_SAIDA}/backtest"
_BT = dict(corte="uma rodada do backtest por pasta (sem data_corte na tabela)", corte_unico=False)

PREVISOES = Contrato(
    nome="previsoes", pre_consulta="-", arquivo="backtest/previsoes.parquet",
    colunas=(
        _c("id", "str", descricao="entidade no nível (segmento, raiz do CNPJ, equipamento)"),
        _c("periodo", "date", descricao="mês previsto"),
        _c("yhat", "float", descricao="previsão pontual"),
        _c("y", "float", descricao="realizado do mês"),
        _c("segmento", "str"),
        _c("horizonte", "int", descricao="meses à frente da origem (1..H)"),
        _c("modelo", "str"),
        _c("origem", "date", descricao="data de corte simulada (rolling origin)"),
        _c("nivel", "str", dominio=NIVEIS_CONSUMO),
        _c("yhat_lo", "float", True, "limite inferior da faixa (p10)"),
        _c("yhat_hi", "float", True, "limite superior da faixa (p90)"),
    ),
    chave=("nivel", "id", "modelo", "origem", "periodo"),
    granularidade="entidade × modelo × origem × mês previsto", nao_negativas=("yhat", "y", "yhat_lo", "yhat_hi"),
    **_BT,   # faixa opcional (baselines não têm): regra própria em _regras_especificas
)

CALIBRACAO = Contrato(
    nome="calibracao", pre_consulta="-", arquivo="backtest/calibracao.parquet",
    colunas=(
        _c("modelo", "str"), _c("nivel", "str", dominio=NIVEIS_CALIBRACAO),
        _c("horizonte", "int", descricao="1 a 12; no total, todos os horizontes vêm de um modelo só (T132; tabela antiga: 0)"),
        _c("faixa", "int", descricao="faixa de volume (tercil do yhat); 0 = sem faixa"),
        _c("vol_min", "float", True, "borda inferior da faixa no yhat (exclusiva)"),
        _c("vol_max", "float", True, "borda superior da faixa no yhat (inclusiva)"),
        _c("modo", "str", dominio=("fator", "razao")), _c("s", "float", True),
        _c("q_lo", "float", True, "fator do limite inferior"), _c("q_hi", "float", True, "fator do limite superior"),
        _c("n", "int"), _c("cobertura_antes", "float", True), _c("cobertura_depois", "float", True),
    ),
    chave=("modelo", "nivel", "horizonte", "faixa"), granularidade="modelo vencedor × nível × horizonte × faixa de volume",
    nao_negativas=("n", "q_lo", "q_hi", "faixa"), **_BT,
)

G3_CONTRATO = Contrato(
    nome="g3_contrato", pre_consulta="-", arquivo="backtest/g3.parquet",
    colunas=(
        _c("nivel", "str", dominio=NIVEIS_CONSUMO), _c("segmento", "str", descricao="'TODOS' = recorte geral"),
        _c("horizonte", "int"), _c("modelo", "str", descricao="candidato"), _c("wape", "float"),
        _c("bias_pct", "float", True), _c("cobertura", "float", True),
        _c("baseline", "str", descricao="melhor baseline do recorte"), _c("wape_baseline", "float"),
        _c("ganho", "float", descricao="1 − wape ÷ wape_baseline"), _c("bate", "bool", descricao="wape < wape_baseline"),
    ),
    chave=("nivel", "segmento", "horizonte", "modelo"), granularidade="candidato × nível × segmento × horizonte",
    nao_negativas=("wape", "wape_baseline"), **_BT,
)

RESUMO_G3 = Contrato(
    nome="resumo_g3", pre_consulta="-", arquivo="backtest/resumo_g3.parquet",
    colunas=(
        _c("nivel", "str", dominio=NIVEIS_CONSUMO), _c("modelo", "str"), _c("horizontes_ganhos", "int"),
        _c("horizontes", "int"), _c("ganho_medio", "float"), _c("recortes_segmento_ganhos", "int", True),
        _c("recortes_segmento", "int", True), _c("passa_g3", "bool"),
    ),
    chave=("nivel", "modelo"), granularidade="candidato × nível", nao_negativas=("horizontes_ganhos", "horizontes"),
    **_BT,
)

VENCEDORES = Contrato(
    nome="vencedores", pre_consulta="-", arquivo="backtest/vencedores.parquet",
    colunas=(
        _c("nivel", "str", dominio=NIVEIS_CONSUMO), _c("modelo", "str", descricao="modelo adotado"),
        _c("baseline", "str"), _c("motivo", "str"), _c("wape_medio", "float"), _c("vies_medio", "float", True),
        _c("wape_baseline", "float"),
    ),
    chave=("nivel",), granularidade="nível", nao_negativas=("wape_medio", "wape_baseline"), **_BT,
)

CONTRATOS_BACKTEST: dict[str, Contrato] = {c.nome: c for c in (PREVISOES, CALIBRACAO, G3_CONTRATO, RESUMO_G3, VENCEDORES)}


def regras(nome: str, df: pd.DataFrame) -> list[Resultado]:
    """Regras específicas de cada artefato do backtest (formato dos gates)."""
    out: list[Resultado] = []

    def reg(gate, checagem, alvo, ok, detalhe=""):
        out.append(Resultado(gate, checagem, f"{nome}.{alvo}", bool(ok), detalhe))

    if nome == "previsoes":
        reg("G4", "horizonte_a_partir_de_1", "horizonte", bool((df["horizonte"] >= 1).all()), "horizonte >= 1")
        per, ori = _datas(df["periodo"]), _datas(df["origem"])
        reg("G4", "periodo_apos_origem", "periodo", bool((per > ori).all()), f"{int((per <= ori).sum())} linhas")
        lo, hi = df["yhat_lo"].notna(), df["yhat_hi"].notna()
        reg("G4", "faixa_completa", "yhat_lo,yhat_hi", bool((lo == hi).all()), f"{int((lo != hi).sum())} só com um limite")
        g = df[lo & hi]
        ruim = int(((g["yhat_lo"] > g["yhat"]) | (g["yhat"] > g["yhat_hi"])).sum())
        reg("G4", "faixa_contem_yhat", "yhat_lo<=yhat<=yhat_hi", ruim == 0, f"{ruim} de {len(g)} com faixa fora de ordem")
    elif nome == "calibracao":
        g = df.dropna(subset=["q_lo", "q_hi"])
        reg("G4", "q_lo_menor_q_hi", "q_lo,q_hi", bool((g["q_lo"] <= g["q_hi"]).all()),
            f"{int((g['q_lo'] > g['q_hi']).sum())} linhas invertidas")
        for c in ("cobertura_antes", "cobertura_depois"):
            v = df[c].dropna()
            reg("G4", "cobertura_entre_0_e_1", c, bool(v.between(0, 1).all()), f"{int((~v.between(0, 1)).sum())} fora")
    elif nome == "g3_contrato":
        calc = 1 - df["wape"] / df["wape_baseline"]
        dif = int((~np.isclose(df["ganho"], calc, rtol=1e-6, atol=1e-9)).sum())
        reg("G4", "ganho_igual_1_menos_razao", "ganho", dif == 0, f"{dif} linhas divergentes")
        bate = (df["wape"] < df["wape_baseline"])
        dif = int((df["bate"].astype(bool) != bate).sum())
        reg("G4", "bate_igual_wape_menor", "bate", dif == 0, f"{dif} linhas divergentes")
    elif nome == "resumo_g3":
        dif = int((df["passa_g3"].astype(bool) != (df["horizontes_ganhos"] == df["horizontes"])).sum())
        reg("G4", "passa_g3_igual_todos_horizontes", "passa_g3", dif == 0, f"{dif} linhas divergentes")
        reg("G4", "ganhos_ate_horizontes", "horizontes_ganhos",
            bool((df["horizontes_ganhos"] <= df["horizontes"]).all()), "horizontes_ganhos <= horizontes")
    return out
