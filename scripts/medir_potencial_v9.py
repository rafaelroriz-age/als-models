"""T149: mede o efeito da Calculadora v9 (Bianca) sobre o Potencial. Só medição: não altera relatório, Gold nem medidas.

Compara, por família, a taxa de amostras/ano por máquina da v8 e da v9 (specs/calculadora_familias.csv, regra
⌊horas ÷ intervalo⌋, sem diesel) com o Real observado (equipamento ativo, 12 meses, data/potencial); estima o
efeito da queda sobre o Potencial por segmento caso o Potencial adotasse a Calculadora (hipótese; decisão = T150,
pergunta 7).

Limite dos dados: em data/ o equipamento não traz a família (S360 só tem equipamento_id; doc 38 §3.1), então o Real
é comparado por **setor** da Calculadora (Agro, Florestal, Construção/Mineração) e não por família. O setor vem do
segmento do cliente (`SEGMENTO_SETOR`, convenção desta medição; o que não entra fica "fora da Calculadora").

Uso: ALS_PASTA_DADOS=<checkout>/data python scripts/medir_potencial_v9.py [--saida pasta]
Saída (fora do git): <dados>/potencial/medicao_v9/*.csv e resumo.json; o resumo também sai na tela.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
TICKET = 1950.0       # R$ por serviço (dealer), Calculadora v8 = v9
CONVERSAO = 0.05      # conversão de amostra em serviço
# Convenção desta medição (segmento S360/Zoho em inglês → setor da aba da Calculadora). Road e Mobile ficam fora:
# são frota rodoviária/móvel sem aba própria na Calculadora.
SEGMENTO_SETOR = {
    "sugar cane": "Agro", "grains": "Agro", "cotton": "Agro",
    "forestry": "Florestal", "pulp and paper": "Florestal",
    "construction": "Construção/Mineração", "mining": "Construção/Mineração",
    "cement and aggregates": "Construção/Mineração", "preparation": "Construção/Mineração",
}


def setor_do_segmento(segmento) -> str | None:
    if segmento is None or (isinstance(segmento, float) and np.isnan(segmento)) or pd.isna(segmento):
        return None
    return SEGMENTO_SETOR.get(" ".join(str(segmento).lower().split()))


def reais(amostras: float, ticket: float = TICKET, conversao: float = CONVERSAO) -> float:
    return amostras * conversao * ticket


def _sem_diesel(blocos: pd.DataFrame) -> pd.DataFrame:
    return blocos[blocos["variante"] == "sem_diesel"]


def fatores_setor(blocos: pd.DataFrame) -> dict[str, float]:
    """v9 ÷ v8 das amostras/ano (sem diesel) por setor."""
    s = _sem_diesel(blocos).groupby(["setor", "versao"])["amostras_ano_python"].sum().unstack("versao")
    return (s["v9"] / s["v8"]).to_dict()


def fator_total(blocos: pd.DataFrame) -> float:
    s = _sem_diesel(blocos).groupby("versao")["amostras_ano_python"].sum()
    return float(s["v9"] / s["v8"])


def taxas_calculadora(blocos: pd.DataFrame) -> pd.DataFrame:
    """Por setor × família × detalhe (sem diesel, com máquina): amostras/ano por máquina na v8 e na v9."""
    b = _sem_diesel(blocos).fillna({"detalhe": ""})
    chave = ["setor", "familia", "detalhe"]
    ag = b.groupby(chave + ["versao"]).agg(maq=("maquinas", "sum"), am=("amostras_ano_python", "sum")).reset_index()
    w = ag.pivot(index=chave, columns="versao", values=["maq", "am"])
    w.columns = [f"{a}_{v}" for a, v in w.columns]
    w = w.reset_index()
    w = w[(w["maq_v8"] > 0) & (w["maq_v9"] > 0)].copy()
    w["taxa_v8"] = w["am_v8"] / w["maq_v8"]
    w["taxa_v9"] = w["am_v9"] / w["maq_v9"]
    w["var_pct"] = np.where(w["taxa_v8"] > 0, w["taxa_v9"] / w["taxa_v8"] - 1, np.nan)
    return w.rename(columns={"maq_v9": "maquinas", "am_v8": "amostras_v8", "am_v9": "amostras_v9"}).drop(
        columns=["maq_v8"]).reset_index(drop=True)


def familias_vs_real(taxas: pd.DataFrame, equip: pd.DataFrame) -> pd.DataFrame:
    """Para cada família, a fatia dos equipamentos ativos do **setor** cujo Real (12 meses) passa do que a Calculadora
    espera por máquina (v8 e v9). `equip`: setor, amostras_12m. Sem de-para de família, o Real é do setor inteiro."""
    linhas = []
    for r in taxas.itertuples():
        x = equip.loc[equip["setor"] == r.setor, "amostras_12m"]
        n = len(x)
        linhas.append({"setor": r.setor, "familia": r.familia, "detalhe": r.detalhe, "taxa_v8": r.taxa_v8,
                       "taxa_v9": r.taxa_v9, "n_equip_setor": n,
                       "real_mediana_setor": float(x.median()) if n else np.nan,
                       "real_p75_setor": float(x.quantile(0.75)) if n else np.nan,
                       "pct_real_acima_v8": float((x > r.taxa_v8).mean()) if n else np.nan,
                       "pct_real_acima_v9": float((x > r.taxa_v9).mean()) if n else np.nan})
    return pd.DataFrame(linhas)


def efeito_potencial(cli: pd.DataFrame, fatores: dict[str, float], uniforme: float) -> pd.DataFrame:
    """Por segmento, o efeito de trocar a v8 pela v9 no Potencial, se ele adotasse a Calculadora.

    `cli`: segmento, potencial, realizado_12m (um cliente por linha). `efeito_setor` usa o fator do setor do segmento
    (0 se o segmento não tem aba); `efeito_uniforme` aplica a queda total da Calculadora a todos. Também traz a fatia
    de clientes com Real acima do Potencial hoje e com o Potencial reduzido pelo fator do setor."""
    c = cli.copy()
    c["setor"] = c["segmento"].map(setor_do_segmento)
    c["f_setor"] = c["setor"].map(fatores).fillna(1.0)
    c["acima_atual"] = c["realizado_12m"] > c["potencial"]
    c["acima_v9"] = c["realizado_12m"] > c["potencial"] * c["f_setor"]
    g = c.groupby("segmento", dropna=False)
    out = g.agg(setor=("setor", "first"), clientes=("segmento", "size"), potencial_atual=("potencial", "sum"),
                realizado_12m=("realizado_12m", "sum"), pct_clientes_real_acima_atual=("acima_atual", "mean"),
                pct_clientes_real_acima_v9=("acima_v9", "mean")).reset_index()
    out["potencial_v9_setor"] = g.apply(lambda d: (d["potencial"] * d["f_setor"]).sum(), include_groups=False).to_numpy()
    out["efeito_setor"] = out["potencial_v9_setor"] - out["potencial_atual"]
    out["efeito_uniforme"] = out["potencial_atual"] * (uniforme - 1)
    out["efeito_setor_reais"] = out["efeito_setor"].map(reais)
    out["efeito_uniforme_reais"] = out["efeito_uniforme"].map(reais)
    return out.sort_values("potencial_atual", ascending=False).reset_index(drop=True)


# ------------------------------------------------------------------ dados reais (só leitura de data/)
def _pasta_dados() -> Path:
    return Path(os.environ.get("ALS_PASTA_DADOS", RAIZ / "data"))


def carregar(pasta: Path) -> dict:
    pot = pd.read_parquet(pasta / "potencial" / "potencial_cliente.parquet")
    ativos = pd.read_parquet(pasta / "potencial" / "equipamentos_ativos.parquet")
    cs = pd.read_parquet(pasta / "planilhas" / "customer_status.parquet")
    blocos = pd.read_csv(RAIZ / "specs" / "calculadora_familias.csv")
    return {"pot": pot, "ativos": ativos, "cs": cs, "blocos": blocos}


def medir(d: dict) -> dict:
    blocos, pot, ativos, cs = d["blocos"], d["pot"], d["ativos"], d["cs"]
    fat, uni = fatores_setor(blocos), fator_total(blocos)
    taxas = taxas_calculadora(blocos)
    seg_cli = pot.set_index("entidade")["segmento"]
    eq = ativos.assign(setor=ativos["entidade"].map(seg_cli).map(setor_do_segmento))
    eq_setor = eq.dropna(subset=["setor"])
    fam = familias_vs_real(taxas, eq_setor)
    ef = efeito_potencial(pot[["segmento", "potencial", "realizado_12m"]], fat, uni)

    # (3) o Potencial publicado não muda: T16 e Customer Status
    cs_pot = pd.to_numeric(cs["Annual Sample Potential"], errors="coerce")
    cs_seg = cs.loc[cs_pot.notna() & (cs_pot > 0), ["Segment"]].assign(potencial=cs_pot[cs_pot > 0])
    cs_seg["setor"] = cs_seg["Segment"].map(setor_do_segmento)
    cs_setor = cs_seg.groupby(cs_seg["setor"].fillna("fora da Calculadora"))["potencial"].agg(["size", "sum"])
    cs_setor["fator_v9"] = [fat.get(x, np.nan) for x in cs_setor.index]
    cs_setor["efeito_amostras"] = cs_setor["sum"] * (cs_setor["fator_v9"].fillna(1) - 1)
    cs_setor["efeito_reais"] = cs_setor["efeito_amostras"].map(reais)
    t16_setor = (pot.assign(setor=pot["segmento"].map(setor_do_segmento).fillna("fora da Calculadora"))
                 .groupby("setor").agg(clientes=("entidade", "size"), n_equip=("n_equip", "sum"),
                                       potencial=("potencial", "sum"), realizado_12m=("realizado_12m", "sum")))
    t16_setor["real_por_equip"] = t16_setor["realizado_12m"] / t16_setor["n_equip"]
    t16_setor["fator_v9"] = [fat.get(s, np.nan) for s in t16_setor.index]
    t16_setor["efeito_amostras"] = t16_setor["potencial"] * (t16_setor["fator_v9"].fillna(1) - 1)
    t16_setor["efeito_reais"] = t16_setor["efeito_amostras"].map(reais)
    cal = _sem_diesel(blocos).groupby(["setor", "versao"]).agg(maq=("maquinas", "sum"),
                                                                  am=("amostras_ano_python", "sum")).unstack("versao")
    resumo = {
        "fator_total_v9_sobre_v8": uni, "fatores_setor": fat,
        "calculadora_amostras_sem_diesel": {"v8": float(_sem_diesel(blocos).query("versao=='v8'")["amostras_ano_python"].sum()),
                                            "v9": float(_sem_diesel(blocos).query("versao=='v9'")["amostras_ano_python"].sum())},
        "t16": {"clientes": int(len(pot)), "potencial": float(pot["potencial"].sum()),
                "realizado_12m": float(pot["realizado_12m"].sum()),
                "pct_clientes_real_acima": float((pot["realizado_12m"] > pot["potencial"]).mean())},
        "customer_status": {"clientes_com_potencial": int(len(cs_seg)), "potencial": float(cs_seg["potencial"].sum()),
                            "efeito_setor_amostras": float(cs_setor["efeito_amostras"].sum()),
                            "efeito_setor_reais": float(cs_setor["efeito_reais"].sum())},
        "efeito_total_uniforme_amostras": float(pot["potencial"].sum() * (uni - 1)),
        "efeito_total_setor_amostras": float(ef["efeito_setor"].sum()),
        "efeito_total_uniforme_reais": reais(float(pot["potencial"].sum() * (uni - 1))),
        "efeito_total_setor_reais": reais(float(ef["efeito_setor"].sum())),
        "familias_com_real_acima_v9": int((fam["pct_real_acima_v9"] > fam["pct_real_acima_v8"]).sum()),
        "familia_equipamento_no_data": False,
    }
    return {"resumo": resumo, "familias": fam, "efeito": ef, "t16_setor": t16_setor.reset_index(),
            "cs_setor": cs_setor.reset_index(), "calc_setor": cal}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--saida", default=None, help="pasta de saída (padrão: <dados>/potencial/medicao_v9)")
    a = ap.parse_args()
    pasta = _pasta_dados()
    r = medir(carregar(pasta))
    saida = Path(a.saida) if a.saida else pasta / "potencial" / "medicao_v9"
    saida.mkdir(parents=True, exist_ok=True)
    for k in ("familias", "efeito", "t16_setor", "cs_setor"):
        r[k].to_csv(saida / f"{k}.csv", index=False)
    (saida / "resumo.json").write_text(json.dumps(r["resumo"], ensure_ascii=False, indent=2), encoding="utf-8")
    pd.set_option("display.width", 220, "display.max_columns", 30, "display.float_format", "{:,.3f}".format)
    print(json.dumps(r["resumo"], ensure_ascii=False, indent=2))
    for k in ("calc_setor", "t16_setor", "cs_setor", "familias", "efeito"):
        print(f"\n== {k} ==\n{r[k].to_string()}")
    print(f"\nSaída em {saida}")


if __name__ == "__main__":
    main()
