"""Por que só aparecem dados do Brasil? (T52; docs_fabric/27). Autocontido: não usa `src/`.

Só lê (SHOW, SELECT e schema das tabelas) e grava um arquivo pequeno em
Files/als_oilmodel/saida/_diagnostico_paises.json. Imprime só agregados (nenhum nome de cliente). Procura Brasil,
Turquia, Chile, México e República Tcheca e mostra em que etapa cada um some. Uma falha não para o resto.
A parte de segmento da T49 não está aqui. Nada de prazos de laboratório (TAT fora do escopo).
"""
# %% [parameters]
lakehouse = "LakehouseOel"   # lakehouse de origem da leitura
meses = 36                   # janela do histórico (a mesma do als_kpi_completo)

# %%
import datetime as dt
import json
import os
import re
import unicodedata

res, dados = [], {}


def checar(nome, fn):
    print(f"\n=== {nome}")
    try:
        det = fn()
        res.append({"checagem": nome, "ok": True, "detalhe": str(det)[:300]})
    except Exception as e:  # noqa: BLE001 - o objetivo é relatar, não parar
        res.append({"checagem": nome, "ok": False, "detalhe": f"{type(e).__name__}: {str(e)[:300]}"})
    r = res[-1]
    print(("OK    " if r["ok"] else "FALHA ") + r["checagem"] + " -> " + r["detalhe"])


def _q(*partes):
    return ".".join([f"`{lakehouse}`"] + [f"`{p}`" for p in partes])


def consultar(sql):
    return [r.asDict() for r in spark.sql(sql).collect()]  # noqa: F821 - `spark` já existe no notebook do Fabric


def mostrar(chave, linhas, limite=60):
    dados[chave] = linhas
    for ln in linhas[:limite]:
        print("  " + " | ".join(f"{k}={v}" for k, v in ln.items()))
    if len(linhas) > limite:
        print(f"  ... mais {len(linhas) - limite} linhas (no JSON)")
    return f"{len(linhas)} linhas"


# datas antigas (0001-01-01) não podem abortar a leitura (visto no Fabric em 05/11)
for chave in ("datetimeRebaseModeInRead", "int96RebaseModeInRead"):
    try:
        spark.conf.set(f"spark.sql.parquet.{chave}", "CORRECTED")  # noqa: F821
    except Exception:  # noqa: BLE001
        pass

# %%
# Regras puras: país pelo fuso do laboratório e, se não der, pelo nome. Confira a lista impressa: é uma sugestão.
PAISES = ("Brasil", "Turquia", "Chile", "México", "Rep. Tcheca")
FUSOS = {
    "Chile": r"america/(santiago|punta_arenas)|pacific/easter",
    "México": r"america/(mexico_city|monterrey|tijuana|hermosillo|chihuahua|mazatlan|merida|cancun|matamoros|ojinaga)|mexico/",
    "Turquia": r"(europe|asia)/istanbul|^turkey$",
    "Rep. Tcheca": r"europe/prague",
    "Brasil": r"brazil/|america/(sao_paulo|bahia|belem|fortaleza|recife|maceio|manaus|cuiaba|campo_grande|porto_velho|"
              r"boa_vista|rio_branco|araguaina|santarem|noronha|eirunepe)",
}
NOMES = {
    "Chile": r"chile|santiago|antofagasta|calama|iquique|copiapo",
    "México": r"mexic|monterrey|guadalajara|queretaro|hermosillo",
    "Turquia": r"turk|turqu|istanbul|ankara|izmir",
    "Rep. Tcheca": r"czech|tchec|ceska|cesko|praha|prague|praga",
    "Brasil": r"bra[sz]il|sao paulo|belo horizonte|parauapebas|curitiba|goiania|contagem|cuiaba|sorocaba|maraba",
}


def _simples(texto):
    return unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower().strip()


def pais_sugerido(nome, fuso):
    """(país sugerido, de onde veio). Fuso primeiro; nome quando o fuso não diz; fora dos cinco vira 'outro'."""
    for origem, texto, regras in (("fuso", _simples(fuso), FUSOS), ("nome", _simples(nome), NOMES)):
        for pais, padrao in regras.items():
            if texto and re.search(padrao, texto):
                return pais, origem
    return ("outro/indefinido", "fuso" if _simples(fuso) else "sem informação")


ETAPAS = ("total", "nao_excluida", "com_compartimento", "com_equipamento", "data_na_janela", "cliente_cadastrado")


def veredito(laboratorios, funil):
    """Por país: laboratórios achados, amostras em cada etapa e onde o país some."""
    pais_de = {str(x["id"]): x["pais"] for x in laboratorios}
    out = []
    for pais in PAISES:
        soma = {e: sum(int(f[e] or 0) for f in funil if pais_de.get(str(f["laboratorio_id"])) == pais) for e in ETAPAS}
        labs = sum(1 for p in pais_de.values() if p == pais)
        if not labs:
            situacao = "NÃO ESTÁ na tabela laboratorio (ingestão, permissão ou outro sistema: H1 a H3)"
        elif not soma["total"]:
            situacao = "laboratório cadastrado, SEM amostras na bronze (H2 ou H3)"
        else:
            zerou = next((e for e in ETAPAS if not soma[e]), None)
            situacao = (f"SOME na etapa '{zerou}' do pipeline (H5)" if zerou
                        else "chega até o fim do pipeline; falta identificar nas saídas (H6)")
        out.append({"pais": pais, "laboratorios": labs, **soma, "situacao": situacao})
    return out


def sql_funil(q, data_min, desde, corte):
    """Amostras distintas por laboratório que sobrevivem a cada etapa, com as regras do pipeline (dev.sql_amostras_mes).
    `chave_no_zoho` é só informativo: cliente sem ponte com o CRM não é descartado pelo pipeline."""
    plaus = "{c} >= '" + data_min + "' AND {c} < '" + corte + "'"
    data = (f"CASE WHEN {plaus.format(c='a.data_coleta')} THEN a.data_coleta "
            f"WHEN {plaus.format(c='a.data_entrada_laboratorio')} THEN a.data_entrada_laboratorio END")
    ok = "COALESCE(CAST(a.excluido AS INT), 0) = 0"
    comp = ok + " AND c.id IS NOT NULL"
    equip = comp + " AND e.id IS NOT NULL"
    janela = equip + f" AND ({data}) >= '{desde}'"
    cli_ok = janela + " AND cl.id IS NOT NULL"
    passos = {"nao_excluida": ok, "com_compartimento": comp, "com_equipamento": equip, "data_na_janela": janela,
              "cliente_cadastrado": cli_ok, "chave_no_zoho": cli_ok + " AND (z1.k IS NOT NULL OR z2.k IS NOT NULL)"}
    colunas = ",\n".join(f"COUNT(DISTINCT CASE WHEN {cond} THEN a.id END) AS {n}" for n, cond in passos.items())
    zoho = f"(SELECT DISTINCT UPPER(TRIM(erp_id)) AS k FROM {q('silver_zoho', 'accounts')} WHERE erp_id IS NOT NULL)"
    return f"""
        SELECT a.laboratorio_id AS laboratorio_id, COUNT(DISTINCT a.id) AS total,
               {colunas}
        FROM {q('bronze_s360', 'amostra')} a
        LEFT JOIN {q('bronze_s360', 'compartimento')} c ON c.id = a.compartimento_id
        LEFT JOIN {q('bronze_s360', 'equipamento')} e ON e.id = c.equipamento_id
        LEFT JOIN {q('bronze_s360', 'cliente')} cl ON cl.id = a.cliente_id
        LEFT JOIN {zoho} z1 ON z1.k = UPPER(TRIM(cl.id_cigam))
        LEFT JOIN {zoho} z2 ON z2.k = UPPER(TRIM(cl.codigo_legado))
        GROUP BY a.laboratorio_id"""


# %%
# H1: o que a sua conta enxerga (outros lakehouses, schemas e colunas de país/moeda/operação/filial)
PADRAO_COL = re.compile(r"pais|country|operac|operation|currency|moeda|laborator|filial|time_zone|locale|idioma", re.I)


def listar_lakehouses():
    import notebookutils  # noqa: PLC0415 - só existe no Fabric

    return mostrar("lakehouses_no_workspace", [{"nome": x["displayName"]} for x in notebookutils.lakehouse.list()])


def varrer_colunas():
    schemas = [str(r[0]).split(".")[-1].strip("`") for r in spark.sql(f"SHOW SCHEMAS IN `{lakehouse}`").collect()]  # noqa: F821
    achados, resumo = [], []
    for sch in schemas:
        tabs = [r["tableName"] for r in spark.sql(f"SHOW TABLES IN {_q(sch)}").collect() if not r["isTemporary"]]  # noqa: F821
        resumo.append({"schema": sch, "tabelas": len(tabs)})
        for t in tabs:
            try:
                cols = [f.name for f in spark.table(_q(sch, t)).schema.fields if PADRAO_COL.search(f.name)]  # noqa: F821
            except Exception:  # noqa: BLE001
                continue
            if cols:
                achados.append({"schema": sch, "tabela": t, "colunas": ", ".join(cols)})
    dados["colunas_de_pais"] = achados
    return mostrar("schemas", resumo)


checar("H1: lakehouses visíveis no workspace", listar_lakehouses)
checar("H1: schemas do lakehouse e colunas de país/moeda/operação", varrer_colunas)


# %%
# H2/H3: laboratórios, amostras por laboratório e códigos de operação/moeda no S360
def listar_laboratorios():
    labs = consultar(f"SELECT id, nome, time_zone, operacao_id FROM {_q('bronze_s360', 'laboratorio')} ORDER BY id")
    for x in labs:
        x["pais"], x["pais_origem"] = pais_sugerido(x["nome"], x["time_zone"])
    return mostrar("laboratorios", labs, 200)


def amostras_por_laboratorio():
    um_ano = (dt.date.today() - dt.timedelta(days=365)).isoformat()
    hoje = dt.date.today().isoformat()
    return mostrar("amostras_por_laboratorio", consultar(f"""
        SELECT a.laboratorio_id, l.nome, COUNT(*) AS amostras,
               SUM(CASE WHEN a.data_entrada_laboratorio >= '{um_ano}' THEN 1 ELSE 0 END) AS ultimos_12m,
               CAST(MIN(CASE WHEN a.data_entrada_laboratorio >= '2010-01-01' THEN a.data_entrada_laboratorio END) AS STRING) AS primeira,
               CAST(MAX(CASE WHEN a.data_entrada_laboratorio <= '{hoje}' THEN a.data_entrada_laboratorio END) AS STRING) AS ultima
        FROM {_q('bronze_s360', 'amostra')} a
        LEFT JOIN {_q('bronze_s360', 'laboratorio')} l ON l.id = a.laboratorio_id
        GROUP BY a.laboratorio_id, l.nome ORDER BY amostras DESC"""), 200)


def distribuicao(schema, tabela, colunas):
    def fazer():
        existentes = {f.name.lower() for f in spark.table(_q(schema, tabela)).schema.fields}  # noqa: F821
        feitas = [c for c in colunas if c in existentes]
        for c in feitas:
            print(f"  -- {schema}.{tabela}.{c}")
            mostrar(f"{schema}.{tabela}.{c}", consultar(
                f"SELECT CAST(`{c}` AS STRING) AS valor, COUNT(*) AS linhas FROM {_q(schema, tabela)} "
                f"GROUP BY `{c}` ORDER BY linhas DESC LIMIT 30"), 30)
        return f"colunas lidas: {feitas}" if feitas else "nenhuma das colunas existe"

    return fazer


checar("H2: tabela laboratorio (país sugerido)", listar_laboratorios)
checar("H2: amostras por laboratório", amostras_por_laboratorio)
for tab, cols in (("cliente", ("operacao_id", "currency", "idioma_interpretacao", "estrangeiro_na_operacao")),
                  ("amostra", ("operacao_id", "operation_id", "valor_servico_moeda")),
                  ("laboratorio", ("operacao_id", "time_zone"))):
    checar(f"H2/H3: bronze_s360.{tab}", distribuicao("bronze_s360", tab, cols))


# %%
# H4: a silver perde algum laboratório que a bronze tem?
def comparar_silver():
    silver = consultar(f"SELECT laboratorio_id, COUNT(*) AS concluidas FROM {_q('silver_s360', 'fato_amostra_concluida')} "
                       "GROUP BY laboratorio_id")
    dim = consultar(f"SELECT laboratorio_id, nome_origem, nome_canonico FROM {_q('silver_s360', 'dim_laboratorio')}")
    mostrar("silver_dim_laboratorio", dim, 200)
    bronze = {str(x["laboratorio_id"]) for x in dados.get("amostras_por_laboratorio", [])}
    na_silver = {str(x["laboratorio_id"]) for x in silver}
    mostrar("silver_concluidas_por_laboratorio", silver, 200)
    dados["labs_so_na_bronze"] = sorted(bronze - na_silver)
    return f"laboratórios com amostra na bronze e nenhuma concluída na silver: {dados['labs_so_na_bronze']}"


checar("H4: bronze x silver_s360", comparar_silver)


# %%
# H5/H6: funil das amostras pelo pipeline, por laboratório
def funil():
    corte = dt.date.today().replace(day=1)
    m = corte.year * 12 + corte.month - 1 - meses
    desde = dt.date(m // 12, m % 12 + 1, 1)
    return mostrar("funil", consultar(sql_funil(_q, "2010-01-01", desde.isoformat(), corte.isoformat())), 200)


checar("H5: funil por laboratório (mesmas regras do pipeline)", funil)

# %%
# H7: CRM e ERP têm outros países?
for sch, tab, cols in (("silver_zoho", "accounts", ("pais_cobranca", "billing_country", "moeda", "currency")),
                       ("silver_zoho", "deals", ("moeda", "currency")),
                       ("silver_protheus", "notassaida", ("filial", "moeda")),
                       ("silver_protheus", "contasreceber", ("filial", "moeda"))):
    checar(f"H7: {sch}.{tab}", distribuicao(sch, tab, cols))


# %%
def concluir():
    if "laboratorios" not in dados or "funil" not in dados:
        raise RuntimeError("faltou a lista de laboratórios ou o funil (veja as falhas acima)")
    return mostrar("veredito", veredito(dados["laboratorios"], dados["funil"]))


checar("VEREDITO por país", concluir)
falhas = [r for r in res if not r["ok"]]
print(f"\nRESUMO: {len(res) - len(falhas)} OK, {len(falhas)} FALHA")
for r in falhas:
    print(f"  FALHA: {r['checagem']} -> {r['detalhe']}")
try:
    pasta = "/lakehouse/default/Files/als_oilmodel/saida"
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, "_diagnostico_paises.json"), "w", encoding="utf-8") as f:
        json.dump({"lakehouse": lakehouse, "resultados": res, **dados}, f, ensure_ascii=False, indent=1, default=str)
    print("gravado: Files/als_oilmodel/saida/_diagnostico_paises.json")
except Exception as e:  # noqa: BLE001
    print(f"não gravou o arquivo: {e}")
