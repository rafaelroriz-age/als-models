"""T81 (D34): acompanhamento diário leve, sem retreinar. Vira o notebook `als_kpi_diario` no pacote de colagem.

Agendado pelo Caio depois da carga diária da Silver. Lê o lakehouse do parâmetro `lakehouse` só com SELECT (mesmas
pré-consultas do als_kpi_completo, só o mês da leitura), monta o realizado do mês corrente até `data_leitura`
(padrão: ontem) e compara com a previsão do mês inteiro da última rodada mensal (Gold `als_fc_forecast_consumo` com
`gravar_gold` ligado; senão o parquet `forecast_consumo.parquet` da saída). Calcula % do previsto, ritmo,
projeção do mês e os alertas do mês parcial (src/pipeline/acompanhamento.py).
Grava em Files/als_oilmodel/saida/: acompanhamento_diario.parquet (a leitura do dia) e relatorio_diario.json. Com
`gravar_gold` ligado e `schema_gold` informado, grava também a Delta `<schema_gold>.als_fc_acompanhamento_diario`
com replaceWhere por `data_leitura` (só o dia lido é substituído). Não toca nas tabelas da rodada mensal.
No fim regrava Files/als_oilmodel/saida/relatorio_executivo.html (D35: relatório executivo com filtros, agora com a
seção "Mês corrente" desta leitura) a partir das tabelas `als_fc_*` (Gold com `gravar_gold` ligado; senão os parquets
da saída), para o fluxo do SharePoint (T83) publicar.
D40 (docs_fabric/31): sem semânticos. O diário calcula as medidas do mês corrente (`medidas_diario`, Files e Gold),
não pede mais o reframe de semântico nenhum e, na D6, confere a Gold e as medidas contra a origem.
"""
# %% [parameters]
import os

lakehouse = os.environ.get("ALS_LAKEHOUSE", "LakehouseOel")
data_leitura = os.environ.get("ALS_DATA_LEITURA", "")     # vazio = ontem (último dia carregado na Silver)
dias_defasagem = int(os.environ.get("ALS_DIAS_DEFASAGEM", "0"))  # dias de carga da Silver atrasados (o atraso de
# lançamento do laboratório já sai da curva de atraso, T104)
gravar_gold = os.environ.get("ALS_GRAVAR_GOLD", "0")       # "1"/"true" grava als_fc_acompanhamento_diario (D27)
schema_gold = os.environ.get("ALS_SCHEMA_GOLD", "ds_forecast")   # schema da Gold no lakehouse (D38)
segmento_extra = os.environ.get("ALS_SEGMENTO_EXTRA", "0")   # T50: "1" completa o segmento com entrada/segmento_fontes e o S360 do als_58 (padrão: só o Zoho)

# %%
# Etapa D1: sessão, lakehouse e janela do mês da leitura
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2] if "__file__" in globals() else Path.cwd()
for _m in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
    del sys.modules[_m]
_ALVO = Path("src") / "pipeline" / "acompanhamento.py"
if not (RAIZ / _ALVO).is_file() and (Path("/tmp/als_bundle") / _ALVO).is_file():
    RAIZ = Path("/tmp/als_bundle")  # cwd mudou, mas o código embutido completo ainda está em /tmp
if not (RAIZ / _ALVO).is_file():
    raise RuntimeError("src/pipeline/acompanhamento.py ausente: o código embutido está incompleto. Reinicie a sessão "
                       "e rode TODAS as células, a partir da 1.")
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from src.pipeline import acompanhamento, dev  # noqa: E402
from src.pipeline.fabric import pasta_dados  # noqa: E402

spark = SparkSession.builder.getOrCreate()
for _k in ("spark.sql.parquet.datetimeRebaseModeInRead", "spark.sql.parquet.int96RebaseModeInRead"):
    spark.conf.set(_k, "CORRECTED")
LH = dev.resolver_lakehouse(lakehouse)
MES, LIMITE_SQL, CORTE_SERIE, LEITURA = acompanhamento.janela_diaria(data_leitura or None)
SAIDA = pasta_dados(RAIZ) / "saida"
GOLD = str(gravar_gold).strip().lower() in ("1", "true", "sim")
T_INICIO = __import__("time").time()   # T96: os 4 HTML têm de ser regravados nesta execução
print(f"lakehouse={LH} mês={MES:%Y-%m} leitura={LEITURA.date()} defasagem={dias_defasagem}d gold={GOLD}")

# %%
# Etapa D2: realizado do mês até a leitura (só SELECT) e previsão do mês da última rodada mensal
for nome, sql in dev.sql_fontes(LH).items():
    spark.sql(sql).createOrReplaceTempView(nome)
amostras = spark.sql(dev.sql_amostras_mes(MES, LIMITE_SQL)).toPandas()
clientes = spark.sql("SELECT * FROM v_als_src_cliente").toPandas()
accounts = spark.sql("SELECT * FROM v_als_src_zoho_accounts").toPandas()
serie = dev.series_mensais(amostras, clientes, accounts, MES, CORTE_SERIE,
                           segmentos=dev.fontes_segmento(pasta_dados(RAIZ)) if dev.ligado(segmento_extra) else None)
if GOLD:
    from src.serving import gold  # noqa: E402
    _tab = f"{gold.validar_schema(schema_gold)}.{gold.nome_tabela('forecast_consumo')}"
    previsao = spark.sql(acompanhamento.sql_previsao_mes(_tab, MES)).toPandas()
    print(f"previsão: {_tab} ({len(previsao)} linhas do mês)")
else:
    previsao = pd.read_parquet(SAIDA / "forecast_consumo.parquet")
    print(f"previsão: {SAIDA / 'forecast_consumo.parquet'}")
print(f"amostras do mês: {int(amostras['amostras'].sum()) if len(amostras) else 0}")
# T104: atraso entre coleta e entrada no laboratório nos 12 meses anteriores (coletas maduras); sem ele, o fim do mês
# compara um mês ainda chegando com a previsão inteira e tudo vira queda
CURVA_ATRASO = acompanhamento.curva_atraso(spark.sql(acompanhamento.sql_atraso_amostra(MES)).toPandas())
_fr = acompanhamento.fracao_chegada_mes(CURVA_ATRASO, LEITURA.day - dias_defasagem, MES.days_in_month)
print(f"fração do mês que já devia estar na base em {LEITURA:%d/%m}: {_fr:.1%} "
      f"(dias corridos: {LEITURA.day / MES.days_in_month:.1%})" + ("" if CURVA_ATRASO is not None else "; sem curva"))
# T121: total dos 13 meses anteriores (só SELECT, 13 linhas) para o teto de sanidade da projeção do mês
HISTORICO = acompanhamento.total_mensal(spark.sql(acompanhamento.sql_total_mensal(MES)).toPandas())
_teto = acompanhamento.teto_diario(HISTORICO, MES, LEITURA, CURVA_ATRASO)
print(f"teto de sanidade do fechamento de {MES:%m/%Y}: {_teto:,.0f}")

# %%
# Etapa D3: % do previsto, ritmo e alertas do mês parcial; grava Files e (se ligado) a Gold
diario = acompanhamento.acompanhamento_diario(serie, previsao, LEITURA, dias_defasagem=dias_defasagem,
                                             curva_atraso=CURVA_ATRASO, historico=HISTORICO)
rel_diario = acompanhamento.gravar_diario(diario, SAIDA)
rel_diario["gold"] = []
if GOLD and rel_diario["aprovado"]:
    from src.serving import gold  # noqa: E402
    rel_diario["gold"] = gold.gravar(spark, {"acompanhamento_diario": diario}, schema_gold,
                                     aprovadas=["acompanhamento_diario"])
print({k: v for k, v in rel_diario.items() if k != "falhas_g4"})
dev.criar_view(spark, diario, "v_als_acompanhamento_diario")
if not rel_diario["aprovado"]:
    raise RuntimeError(f"acompanhamento_diario reprovado no G4: {rel_diario['falhas_g4'][:5]}")

# camada de medidas do mês corrente (D40): saida/medidas_diario.parquet e, se ligado, als_fc_medidas_diario
from src.serving import medidas  # noqa: E402

med_diario = medidas.diario(diario)
rel_med = medidas.gravar({"medidas_diario": med_diario}, SAIDA)
if rel_med["reprovadas"]:
    raise RuntimeError(f"medidas_diario reprovada no G4: {rel_med['falhas_g4'][:5]}")
if GOLD:
    print("gold:", gold.gravar(spark, {"medidas_diario": med_diario}, schema_gold, aprovadas=["medidas_diario"]))
print(med_diario[med_diario["recorte"] == "total"][["medida", "valor"]].to_string(index=False))

# %%
# Etapa D4 (D35): relatório executivo com filtros a partir das tabelas als_fc_* (Gold, ou os parquets da saída)
# T118: a pasta vai também com a Gold, para a faixa do total vir calibrada (saida/backtest/calibracao.parquet)
from src.serving import relatorio_executivo  # noqa: E402

_html = relatorio_executivo.gerar(SAIDA / relatorio_executivo.ARQUIVO_HTML, spark=spark if GOLD else None,
                                  schema_gold=schema_gold if GOLD else None, pasta=SAIDA)
print(f"relatório: {_html} ({_html.stat().st_size // 1024} KB)")

# %%
# Etapa D5 (T90, D35): faturamento do mês até a leitura e os 4 relatórios em saida/relatorios/ (D40: sem semântico)
import shutil  # noqa: E402

from src.pipeline import vendas  # noqa: E402
from src.serving import relatorio_vendas  # noqa: E402

PASTA_4 = SAIDA / "relatorios"
PASTA_4.mkdir(parents=True, exist_ok=True)
shutil.copyfile(_html, PASTA_4 / "consumo_executivo.html")               # R1 com o mês corrente
if (SAIDA / "relatorio_tecnico.html").exists():                           # R2 (rodada mensal)
    shutil.copyfile(SAIDA / "relatorio_tecnico.html", PASTA_4 / "consumo_tecnico.html")
try:
    for _v, _sql in vendas.sql_fontes(LH).items():
        if _v not in dev.FONTES:
            spark.sql(_sql).createOrReplaceTempView(_v)
    _fat = spark.sql(vendas.sql_faturado_mes(MES, LIMITE_SQL)).toPandas()
    MES_CORRENTE = {"data_leitura": LEITURA, "faturado_mes": float(_fat["faturado_mes"].iat[0])}
    print(f"faturado no mês até {LEITURA:%d/%m}: R$ {MES_CORRENTE['faturado_mes']:,.0f}")
except Exception as e:  # noqa: BLE001 - sem Protheus o relatório sai sem o mês corrente de vendas
    MES_CORRENTE = None
    print(f"aviso: faturamento do mês não lido: {type(e).__name__}: {str(e)[:200]}")
try:
    _tv, _fonte = relatorio_vendas.ler(spark=spark if GOLD else None, schema_gold=schema_gold if GOLD else None,
                                       pasta=SAIDA)
    _tv["mes_corrente"] = MES_CORRENTE
    for _arq in relatorio_vendas.gerar(PASTA_4, _tv, fonte=_fonte):
        print("relatório:", _arq)
except relatorio_vendas.EntradaInvalida as e:
    print(f"aviso: R3/R4 não gerados ({e})")
# T157: data e hora no título e cópias com carimbo no nome (os 4 nomes fixos seguem para o link do SharePoint);
# as carimbadas de dias anteriores só somem depois de gravadas as 4 novas
from src.serving import arquivar_relatorios  # noqa: E402

for _c in arquivar_relatorios.arquivar_relatorios(PASTA_4):
    print("carimbado:", _c.name)
print("relatórios em", PASTA_4, ":", sorted(p.name for p in PASTA_4.glob("*.html")))

# %%
# Etapa D6 (T96, D40): checagem final. Falha a execução (e dispara o e-mail de falha da pipeline) se faltar um dos 4
# HTML, se algum não foi regravado agora, se executivo e técnico divergirem, se o total não bater com a Gold, se faltar
# tabela da Gold ou se uma medida (als_fc_medidas_*) não bater com a tabela de origem
from src.serving import totais_relatorio  # noqa: E402

_esperado = (totais_relatorio.esperado_gold(spark, schema_gold) if GOLD
             else totais_relatorio.esperado_pasta(SAIDA))
_mes = {"consumo": totais_relatorio.diario_totais(diario)}
if MES_CORRENTE is not None:
    _mes["vendas"] = {"data_leitura": f"{LEITURA:%Y-%m-%d}", "faturado_mes": round(MES_CORRENTE["faturado_mes"], 2)}
_problemas = totais_relatorio.conferir(PASTA_4, _esperado, desde=T_INICIO, mes=_mes)
print("esperado:", _esperado)
if GOLD:
    from src.serving import verificar_gold  # noqa: E402

    _problemas += verificar_gold.verificar(spark, schema_gold, ("consumo", "vendas", "diario"))
    _problemas += verificar_gold.conferir(spark, schema_gold)
if _problemas:
    raise RuntimeError("relatórios não conferem (T96): " + " | ".join(_problemas))
print("CHECAGEM OK: 4 relatórios regravados, executivo = técnico e totais iguais aos da", "Gold" if GOLD else "saída",
      "; Gold completa e medidas conferidas" if GOLD else "")
