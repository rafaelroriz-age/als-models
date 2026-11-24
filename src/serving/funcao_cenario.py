"""T79 (E5, degrau 2 do sob demanda, doc 25 §3; D30): função `prever_cenario` para o orquestrador (Azure AI Foundry).

Diferente da grade pré-calculada (T78), aceita qualquer cliente ou segmento, horizonte de 1 a 12 meses e variação
entre −50% e +100%. Usa a previsão da rodada mais recente (`forecast_consumo`) e, se houver, o R$ por amostra.
Empacotamento: `ModeloCenario` (mlflow.pyfunc), registrado pelo notebook `als_55_registro_modelo` com a versão =
commit + `versao_dados`; servido como User Data Function ou endpoint de modelo pelo Caio (roteiro no doc 07).
Contrato de entrada e saída em `ENTRADA`/`SAIDA`; erro de entrada levanta `EntradaInvalida` com mensagem em português.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ENTRADA = {"entidade": "nome do cliente, id do cliente, nome do segmento ou 'total'",
           "horizonte": "inteiro de 1 a 12 (meses a partir do corte)",
           "variacao": "fração entre -0,5 e 1,0 (0,1 = +10%)",
           "tipo": "frota | coletas (só muda a frase; o efeito no volume é o mesmo)"}
SAIDA = ("entidade", "nivel", "horizonte", "variacao", "tipo", "consumo_base_p50", "consumo_base_p10",
         "consumo_base_p90", "consumo_cenario_p50", "delta_amostras", "delta_faturamento", "data_corte",
         "versao_modelo", "explicacao")
TIPOS = ("frota", "coletas")


class EntradaInvalida(ValueError):
    pass


def _validar(entidade, horizonte, variacao, tipo) -> tuple[str, int, float, str]:
    if not isinstance(entidade, str) or not entidade.strip():
        raise EntradaInvalida("entidade vazia: informe um cliente, um segmento ou 'total'")
    try:
        h = int(horizonte)
    except (TypeError, ValueError):
        raise EntradaInvalida(f"horizonte inválido: {horizonte!r} (inteiro de 1 a 12)") from None
    if h != horizonte and not (isinstance(horizonte, float) and float(horizonte).is_integer()):
        raise EntradaInvalida(f"horizonte inválido: {horizonte!r} (inteiro de 1 a 12)")
    if not 1 <= h <= 12:
        raise EntradaInvalida(f"horizonte fora de 1 a 12: {h}")
    try:
        v = float(variacao)
    except (TypeError, ValueError):
        raise EntradaInvalida(f"variação inválida: {variacao!r}") from None
    if not -0.5 <= v <= 1.0 or not np.isfinite(v):
        raise EntradaInvalida(f"variação fora de -50% a +100%: {v:.0%}")
    if tipo not in TIPOS:
        raise EntradaInvalida(f"tipo deve ser frota ou coletas, não {tipo!r}")
    return entidade.strip(), h, v, tipo


def _achar(fc: pd.DataFrame, entidade: str) -> tuple[str, pd.DataFrame]:
    e = entidade.casefold()
    if e == "total":
        return "total", fc[fc["nivel"] == "segmento"]
    for nivel in ("segmento", "cliente"):
        f = fc[fc["nivel"] == nivel]
        por_id = f[f["entidade_id"].astype(str).str.casefold() == e]
        if len(por_id):
            return nivel, por_id
        por_nome = f[f["entidade_nome"].astype(str).str.casefold() == e]
        if por_nome["entidade_id"].nunique() == 1:
            return nivel, por_nome
        if por_nome["entidade_id"].nunique() > 1:
            raise EntradaInvalida(f"'{entidade}' corresponde a mais de um {nivel}; use o id")
    parecidos = fc[(fc["nivel"] == "cliente") & fc["entidade_nome"].astype(str).str.casefold().str.contains(e, regex=False)]
    dica = ", ".join(sorted(parecidos["entidade_nome"].astype(str).unique())[:3])
    raise EntradaInvalida(f"'{entidade}' não encontrado" + (f"; parecidos: {dica}" if dica else ""))


def prever_cenario(forecast_consumo: pd.DataFrame, entidade: str, horizonte: int, variacao: float,
                   tipo: str = "frota", receita_por_amostra: float | None = None) -> dict:
    """Cenário "e se" sob demanda sobre a rodada mais recente de `forecast_consumo` (contrato T28)."""
    entidade, h, v, tipo = _validar(entidade, horizonte, variacao, tipo)
    fc = forecast_consumo[forecast_consumo["granularidade"] == "mes"].copy()
    fc["data_corte"] = pd.to_datetime(fc["data_corte"])
    fc = fc[fc["data_corte"] == fc["data_corte"].max()]
    fc["periodo"] = pd.to_datetime(fc["periodo"])
    corte = fc["data_corte"].iat[0]
    nivel, linhas = _achar(fc, entidade)
    jan = linhas[(linhas["periodo"] >= corte) & (linhas["periodo"] < corte + pd.DateOffset(months=h))]
    if jan["prev_p50"].notna().sum() == 0:
        raise EntradaInvalida(f"sem previsão para '{entidade}' nos próximos {h} meses")
    b50, b10, b90 = (float(jan[c].sum()) for c in ("prev_p50", "prev_p10", "prev_p90"))
    novo = b50 * (1 + v)
    d = novo - b50
    df = d * receita_por_amostra if receita_por_amostra is not None and np.isfinite(receita_por_amostra) else None
    nome = "toda a base" if nivel == "total" else str(linhas["entidade_nome"].iat[0])
    sinal = "+" if v > 0 else ""
    txt = (f"Com {'equipamentos ativos' if tipo == 'frota' else 'coletas por equipamento'} {sinal}{v:.0%} em {nome}, "
           f"a previsão de {h} meses passa de {b50:,.0f} para {novo:,.0f} amostras ({d:+,.0f}; faixa original "
           f"{b10:,.0f} a {b90:,.0f})").replace(",", "X").replace(".", ",").replace("X", ".")
    if df is not None:
        txt += f" e o faturamento muda cerca de R$ {df:+,.0f}".replace(",", ".")
    return {"entidade": nome, "nivel": nivel, "horizonte": h, "variacao": v, "tipo": tipo, "consumo_base_p50": b50,
            "consumo_base_p10": b10, "consumo_base_p90": b90, "consumo_cenario_p50": novo, "delta_amostras": d,
            "delta_faturamento": df, "data_corte": str(corte.date()), "versao_modelo": str(jan["versao_modelo"].iat[0]),
            "explicacao": txt + "."}


def modelo_pyfunc():
    """Classe `ModeloCenario` (mlflow.pyfunc): artefato `forecast` (parquet da rodada) e, opcional, `receita`
    ([segmento, receita_por_amostra]). Entrada: DataFrame com as colunas de ENTRADA; saída: DataFrame com SAIDA
    (+ `erro` quando a linha é inválida, sem derrubar as demais)."""
    import mlflow.pyfunc

    class ModeloCenario(mlflow.pyfunc.PythonModel):
        def load_context(self, context):
            self.fc = pd.read_parquet(context.artifacts["forecast"])
            rec = context.artifacts.get("receita")
            self.taxa = (pd.read_parquet(rec).set_index("segmento")["receita_por_amostra"].to_dict() if rec else {})

        def predict(self, context, model_input, params=None):
            out = []
            for r in pd.DataFrame(model_input).to_dict("records"):
                try:
                    res = prever_cenario(self.fc, r.get("entidade"), r.get("horizonte"), r.get("variacao"),
                                         r.get("tipo", "frota"), self.taxa.get("total"))
                    out.append({**res, "erro": None})
                except EntradaInvalida as e:
                    out.append({c: None for c in SAIDA} | {"erro": str(e)})
            return pd.DataFrame(out, columns=[*SAIDA, "erro"])

    return ModeloCenario
