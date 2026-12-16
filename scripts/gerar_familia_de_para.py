"""T154: gera specs/familia_de_para.csv (e preenche o de_para em specs/frequencia_coleta_familias.csv).

Uso: python scripts/gerar_familia_de_para.py [data/saida/frequencia_real/modelos_familia.csv]
Sem argumento, grava só as regras (ids vazios, confiança `aguarda_saida_t153`). Com a saída da T153
(`modelos_familia.csv`: familia, modelo, fabricante, equipamentos), propõe os ids e a confiança; se na mesma pasta
houver `horas_oleo_tipo_familia.csv` e `salto_horimetro_tipo_familia.csv` (tipos de compartimento por id) e
`equipamentos_ativos_familia.csv`, usa-os para conferir os compartimentos e contar os equipamentos ativos.
Só agregados por família e id (sem cliente, sem equipamento, sem modelo no arquivo gravado)."""
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from src.features.calculadora import REGRAS_FAMILIA, propor_de_para  # noqa: E402

if len(sys.argv) > 1:
    arq = Path(sys.argv[1])
    pasta = arq.parent
    tipos = [pd.read_csv(pasta / n) for n in ("horas_oleo_tipo_familia.csv", "salto_horimetro_tipo_familia.csv")
             if (pasta / n).exists()]
    ativos = pasta / "equipamentos_ativos_familia.csv"
    dp = propor_de_para(pd.read_csv(arq), tipos=pd.concat(tipos) if tipos else None,
                        ativos=pd.read_csv(ativos) if ativos.exists() else None)
else:
    dp = pd.DataFrame([dict(familia=f, familia_equipamento_ids="", regra="; ".join(r["palavras"]),
                            equipamentos_cobertos=0, confianca="aguarda_saida_t153") for f, r in REGRAS_FAMILIA.items()])
dp.to_csv(RAIZ / "specs" / "familia_de_para.csv", index=False, encoding="utf-8")
f = pd.read_csv(RAIZ / "specs" / "frequencia_coleta_familias.csv", dtype={"familia_equipamento_id": str})
f["familia_equipamento_id"] = None
f["de_para"] = "sem_de_para"
m = dp[dp["familia_equipamento_ids"].astype(str) != ""].set_index("familia")
ok = f["familia"].isin(m.index)
f.loc[ok, "familia_equipamento_id"] = f.loc[ok, "familia"].map(m["familia_equipamento_ids"])
f.loc[ok, "de_para"] = "casado_" + f.loc[ok, "familia"].map(m["confianca"]).astype(str)
f.to_csv(RAIZ / "specs" / "frequencia_coleta_familias.csv", index=False, encoding="utf-8")
print(dp.drop(columns=["regra"]).to_string(index=False))
print(f"{len(dp)} famílias; {int(ok.sum())} linhas casadas de {len(f)}")
