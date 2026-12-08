"""Por que só aparecem dados do Brasil? (T52; docs_fabric/27). Autocontido: não usa `src/`.

Só lê (SHOW, SELECT e schema das tabelas) e grava um arquivo pequeno em
Files/als_oilmodel/saida/_diagnostico_paises.json. Imprime só agregados (nenhum nome de cliente). Procura Brasil,
Turquia, Chile, México e República Tcheca e mostra em que etapa cada um some. Uma falha não para o resto.
T49 (segmento, no fim): campos candidatos do Zoho `accounts` e do S360 `cliente` (e a tabela de nomes dos códigos,
se existir) entre os clientes sem segmento: preenchimento (clientes e amostras), concordância entre campos e
cruzamento com laboratório e país. Grava _diagnostico_segmento.json. Nada de prazos de laboratório (TAT fora do escopo).
"""
# %% [parameters]
lakehouse = "LakehouseOel"   # lakehouse de origem da leitura
meses = 36                   # janela do histórico (a mesma do als_kpi_completo)
meses_segmento = 12          # T49: janela das amostras do diagnóstico de segmento
dominios_json = "{}"         # T49: {"seguimento_cliente_id": "schema.tabela.coluna_do_nome"} se a busca automática errar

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
# T49: segmento. Regras puras (pandas, sem Spark): o que é "vazio", preenchimento, concordância e cruzamento com laboratório.
import pandas as pd  # noqa: E402

CAMPOS_ZOHO = ("segmento", "segmentacao_cliente", "setor", "classificacao")
CAMPOS_S360 = ("seguimento_cliente_id", "setor_cliente_id", "mercado_cliente_id", "grupo_clientes_id")
VAZIOS = {"", "-", "--", "nan", "none", "null", "n/a"}


def vazio(v):
    """Nulo, branco, traço ou 'N/A' contam como sem preenchimento (mesma ideia da T48)."""
    return v is None or (not isinstance(v, str) and pd.isna(v)) or str(v).strip().lower() in VAZIOS


def _chave(v):
    s = re.sub(r"[^a-z0-9]", "", _simples(v))
    return s or None


def sql_clientes_segmento(q, desde, corte, zoho_cols, cli_cols):
    """Um registro por cliente S360 com amostra na janela: amostras, laboratório de mais amostras, se casa com o Zoho
    (erp_id = id_cigam ou codigo_legado) e os campos candidatos do Zoho (z_*) e do S360 (s_*). Só colunas que existem."""
    data = "COALESCE(a.data_coleta, a.data_entrada_laboratorio)"
    zsel = ",\n               ".join(f"MAX(NULLIF(TRIM({c}), '')) AS {c}" for c in zoho_cols)
    zcoal = ",\n               ".join(f"COALESCE(z1.{c}, z2.{c}) AS z_{c}" for c in zoho_cols)
    ssel = ",\n               ".join(f"cl.{c} AS s_{c}" for c in cli_cols)
    return f"""
        WITH am AS (
            SELECT a.cliente_id, a.laboratorio_id, COUNT(DISTINCT a.id) AS n
            FROM {q('bronze_s360', 'amostra')} a
            WHERE COALESCE(CAST(a.excluido AS INT), 0) = 0 AND {data} >= '{desde}' AND {data} < '{corte}'
            GROUP BY a.cliente_id, a.laboratorio_id
        ), tot AS (
            SELECT cliente_id, SUM(n) AS amostras FROM am GROUP BY cliente_id
        ), lab AS (
            SELECT cliente_id, laboratorio_id,
                   ROW_NUMBER() OVER (PARTITION BY cliente_id ORDER BY n DESC, laboratorio_id) AS rk,
                   COUNT(*) OVER (PARTITION BY cliente_id) AS n_labs
            FROM am
        ), zoho AS (
            SELECT UPPER(TRIM(erp_id)) AS k, 1 AS tem,
               {zsel}
            FROM {q('silver_zoho', 'accounts')} WHERE erp_id IS NOT NULL GROUP BY UPPER(TRIM(erp_id))
        )
        SELECT cl.id AS cliente_id, t.amostras, l.laboratorio_id, l.n_labs,
               CASE WHEN z1.tem IS NOT NULL OR z2.tem IS NOT NULL THEN 1 ELSE 0 END AS casa_zoho,
               {zcoal},
               {ssel}
        FROM tot t
        JOIN {q('bronze_s360', 'cliente')} cl ON cl.id = t.cliente_id
        JOIN lab l ON l.cliente_id = t.cliente_id AND l.rk = 1
        LEFT JOIN zoho z1 ON z1.k = UPPER(TRIM(cl.id_cigam))
        LEFT JOIN zoho z2 ON z2.k = UPPER(TRIM(cl.codigo_legado))"""


def preparar(df, nomes_s360=None):
    """Padroniza o quadro por cliente: `p_<campo>` = texto limpo (None se vazio); códigos do S360 viram o nome do
    domínio quando há mapa em `nomes_s360` ({coluna: {id: nome}}), senão 'cod:<id>'. `sem_segmento` = Zoho `segmento` vazio."""
    d = df.copy()
    d["amostras"] = pd.to_numeric(d["amostras"], errors="coerce").fillna(0)
    campos = []
    for c in [c[2:] for c in d.columns if c.startswith("z_")]:
        d["p_zoho_" + c] = [None if vazio(v) else str(v).strip() for v in d["z_" + c]]
        campos.append("zoho_" + c)
    for c in [c[2:] for c in d.columns if c.startswith("s_")]:
        mapa = (nomes_s360 or {}).get(c, {})

        def conv(v, mapa=mapa):
            if vazio(v):
                return None
            k = str(int(float(v))) if re.fullmatch(r"-?\d+(\.0+)?", str(v).strip()) else str(v).strip()
            return mapa.get(k) or f"cod:{k}"
        d["p_s360_" + c] = [conv(v) for v in d["s_" + c]]
        campos.append("s360_" + c)
    d["sem_segmento"] = d["p_zoho_segmento"].isna() if "p_zoho_segmento" in d else True
    return d, campos


def preenchimento(d, campos):
    """Entre os clientes sem segmento: quantos clientes e amostras têm cada campo candidato preenchido, e 'algum'/'nenhum'."""
    s = d[d["sem_segmento"]]
    tot_c, tot_a = len(s), float(s["amostras"].sum())
    linhas = [{"campo": "(todos sem segmento)", "clientes": tot_c, "amostras": int(tot_a), "pct_clientes": 100.0,
               "pct_amostras": 100.0}]
    cols = ["p_" + c for c in campos if "p_" + c != "p_zoho_segmento"]
    for c in cols:
        m = s[c].notna()
        linhas.append({"campo": c[2:], "clientes": int(m.sum()), "amostras": int(s.loc[m, "amostras"].sum()),
                       "pct_clientes": round(100 * m.sum() / max(tot_c, 1), 1),
                       "pct_amostras": round(100 * s.loc[m, "amostras"].sum() / max(tot_a, 1), 1)})
    alg = s[cols].notna().any(axis=1) if cols else pd.Series(False, index=s.index)
    for nome, m in (("ALGUM campo candidato", alg), ("NENHUM campo candidato", ~alg)):
        linhas.append({"campo": nome, "clientes": int(m.sum()), "amostras": int(s.loc[m, "amostras"].sum()),
                       "pct_clientes": round(100 * m.sum() / max(tot_c, 1), 1),
                       "pct_amostras": round(100 * s.loc[m, "amostras"].sum() / max(tot_a, 1), 1)})
    return linhas


def concordancia(d, campos):
    """Para cada par de campos (de todos os clientes com amostra): quantos têm os dois, quantos iguais e diferentes
    (comparação sem acento, caixa e pontuação). Só pares com algum cliente nos dois."""
    out = []
    for i, a in enumerate(campos):
        for b in campos[i + 1:]:
            ka, kb = d["p_" + a].map(_chave), d["p_" + b].map(_chave)
            ambos = ka.notna() & kb.notna()
            if not ambos.any():
                continue
            igual = ambos & (ka == kb)
            out.append({"campo_a": a, "campo_b": b, "clientes_com_os_dois": int(ambos.sum()),
                        "iguais": int(igual.sum()), "diferentes": int((ambos & ~igual).sum()),
                        "pct_iguais": round(100 * igual.sum() / ambos.sum(), 1),
                        "amostras_diferentes": int(d.loc[ambos & ~igual, "amostras"].sum())})
    return out


def mapa_codigo_zoho(d, campos, topo=15):
    """Para códigos do S360 sem nome: o segmento do Zoho mais frequente de cada código (clientes com segmento no Zoho).
    É uma pista de de-para, não uma regra."""
    out = []
    for c in [c for c in campos if c.startswith("s360_")]:
        base = d[d["p_" + c].notna() & d["p_zoho_segmento"].notna()]
        for cod, g in base.groupby("p_" + c):
            vc = g["p_zoho_segmento"].value_counts()
            out.append({"campo": c, "valor": cod, "clientes": len(g), "segmento_zoho_mais_comum": vc.index[0],
                        "pct": round(100 * vc.iloc[0] / len(g), 1), "segmentos_zoho_distintos": int(len(vc))})
    out.sort(key=lambda x: -x["clientes"])
    return out[:topo * 4]


def cruzamento_lab(d, campos, labs):
    """Por laboratório (dominante do cliente): amostras, amostras sem segmento, % e quanto desse sem segmento tem
    algum campo candidato. `labs` = [{id, nome, pais, operacao_id}]."""
    cols = ["p_" + c for c in campos if c != "zoho_segmento"]
    d = d.copy()
    d["_alg"] = d[cols].notna().any(axis=1) if cols else False
    info = {str(x["id"]): x for x in labs}
    out = []
    for lab, g in d.groupby(d["laboratorio_id"].astype(str)):
        sem = g[g["sem_segmento"]]
        x = info.get(lab, {})
        out.append({"laboratorio_id": lab, "nome": x.get("nome"), "pais": x.get("pais", "?"),
                    "operacao_id": x.get("operacao_id"), "clientes": len(g), "amostras": int(g["amostras"].sum()),
                    "amostras_sem_segmento": int(sem["amostras"].sum()),
                    "pct_sem_segmento": round(100 * sem["amostras"].sum() / max(g["amostras"].sum(), 1), 1),
                    "sem_segmento_com_candidato": int(sem.loc[sem["_alg"], "amostras"].sum()),
                    "sem_segmento_sem_zoho": int(sem.loc[sem["casa_zoho"] == 0, "amostras"].sum())})
    return sorted(out, key=lambda x: -x["amostras"])


def por_pais(linhas):
    """Soma o cruzamento por país do laboratório."""
    soma = {}
    for x in linhas:
        s = soma.setdefault(x["pais"], {"pais": x["pais"], "laboratorios": 0, "amostras": 0, "amostras_sem_segmento": 0,
                                        "sem_segmento_com_candidato": 0, "sem_segmento_sem_zoho": 0})
        s["laboratorios"] += 1
        for k in ("amostras", "amostras_sem_segmento", "sem_segmento_com_candidato", "sem_segmento_sem_zoho"):
            s[k] += x[k]
    for s in soma.values():
        s["pct_sem_segmento"] = round(100 * s["amostras_sem_segmento"] / max(s["amostras"], 1), 1)
    return sorted(soma.values(), key=lambda x: -x["amostras"])


# %%
# T49: leitura. Descobre as colunas existentes, procura a tabela de nomes dos códigos e monta o quadro por cliente.
SEG_CHAVES = ["seg_colunas", "seg_dominios", "seg_preenchimento", "seg_concordancia", "seg_mapa_codigo_zoho",
              "seg_cruzamento_lab", "seg_cruzamento_pais"]
PADRAO_DOMINIO = {"seguimento_cliente_id": r"segu|segm", "setor_cliente_id": r"setor", "mercado_cliente_id": r"merc",
                  "grupo_clientes_id": r"grupo"}
NOMES_COL = ("descricao", "nome", "description", "name", "valor", "segmento", "seguimento")
quadro = {}


def colunas_segmento():
    zc = {f.name.lower() for f in spark.table(_q("silver_zoho", "accounts")).schema.fields}  # noqa: F821
    sc = {f.name.lower() for f in spark.table(_q("bronze_s360", "cliente")).schema.fields}  # noqa: F821
    quadro["zoho"] = [c for c in CAMPOS_ZOHO if c in zc]
    quadro["s360"] = [c for c in CAMPOS_S360 if c in sc]
    print("  Zoho accounts: candidatos existentes", quadro["zoho"], "| ausentes", [c for c in CAMPOS_ZOHO if c not in zc])
    print("  S360 cliente: candidatos existentes", quadro["s360"], "| ausentes", [c for c in CAMPOS_S360 if c not in sc])
    if "segmento" not in quadro["zoho"]:
        raise RuntimeError("silver_zoho.accounts não tem a coluna `segmento`")
    return mostrar("seg_colunas", [{"fonte": "zoho.accounts", "colunas": ", ".join(quadro["zoho"])},
                                   {"fonte": "s360.cliente", "colunas": ", ".join(quadro["s360"])}])


def achar_dominios():
    """Tabelas de nomes dos códigos (id + coluna de nome) nos schemas do S360 e imprime o que achou (nome, colunas, linhas).
    `dominios_json` força a tabela de um código."""
    forcado = json.loads(dominios_json or "{}")
    cands, achados = [], []
    for sch in ("bronze_s360", "silver_s360"):
        try:
            tabs = [r["tableName"] for r in spark.sql(f"SHOW TABLES IN {_q(sch)}").collect() if not r["isTemporary"]]  # noqa: F821
        except Exception:  # noqa: BLE001
            continue
        for t in tabs:
            if t.lower() in ("cliente", "equipamento", "amostra", "compartimento") or not re.search(
                    r"segu|segm|setor|merc|grupo|classif", t, re.I):
                continue
            cols = [f.name for f in spark.table(_q(sch, t)).schema.fields]  # noqa: F821
            cands.append((sch, t, cols))
    for campo, padrao in PADRAO_DOMINIO.items():
        alvo = None
        if campo in forcado:
            sch, t, col = forcado[campo].split(".")
            alvo = (sch, t, col)
        else:
            for sch, t, cols in cands:
                nome = next((n for n in NOMES_COL if n in [c.lower() for c in cols]), None)
                if re.search(padrao, t, re.I) and "id" in [c.lower() for c in cols] and nome:
                    alvo = (sch, t, nome)
                    break
        if alvo:
            achados.append({"codigo": campo, "tabela": f"{alvo[0]}.{alvo[1]}", "coluna_nome": alvo[2]})
        else:
            achados.append({"codigo": campo, "tabela": "NÃO ENCONTRADA", "coluna_nome": ""})
    print("  tabelas candidatas a domínio:", [f"{s}.{t}({', '.join(c)})" for s, t, c in cands] or "nenhuma")
    quadro["dominios"] = achados
    return mostrar("seg_dominios", achados)


def carregar_nomes():
    mapas = {}
    for a in quadro.get("dominios", []):
        if a["tabela"] == "NÃO ENCONTRADA" or a["codigo"] not in quadro["s360"]:
            continue
        sch, t = a["tabela"].split(".")
        for x in consultar(f"SELECT id, TRIM(CAST(`{a['coluna_nome']}` AS STRING)) AS nome FROM {_q(sch, t)}"):
            mapas.setdefault(a["codigo"], {})[str(int(x["id"]))] = x["nome"]
    quadro["nomes"] = mapas
    return {k: f"{len(v)} nomes" for k, v in mapas.items()} or "nenhum nome resolvido (códigos aparecem como cod:<id>)"


def carregar_quadro():
    corte = dt.date.today().replace(day=1)
    m = corte.year * 12 + corte.month - 1 - meses_segmento
    desde = dt.date(m // 12, m % 12 + 1, 1)
    sql = sql_clientes_segmento(_q, desde.isoformat(), corte.isoformat(), quadro["zoho"], quadro["s360"])
    df = pd.DataFrame(consultar(sql))
    quadro["d"], quadro["campos"] = preparar(df, quadro.get("nomes"))
    d = quadro["d"]
    print(f"  janela {desde} a {corte} | clientes com amostra: {len(d)} | amostras: {int(d['amostras'].sum())}")
    print(f"  casam com o Zoho: {int(d['casa_zoho'].sum())} clientes | sem segmento (Zoho `segmento` vazio ou traço): "
          f"{int(d['sem_segmento'].sum())} clientes, {int(d.loc[d['sem_segmento'], 'amostras'].sum())} amostras")
    return f"{len(d)} clientes"


def mostrar_segmento():
    d, campos = quadro["d"], quadro["campos"]
    print("\n-- Preenchimento dos campos candidatos entre os clientes SEM segmento")
    mostrar("seg_preenchimento", preenchimento(d, campos))
    print("\n-- Concordância entre campos (todos os clientes com amostra; códigos sem nome ficam como cod:<id>)")
    mostrar("seg_concordancia", concordancia(d, campos))
    print("\n-- Código do S360 x segmento do Zoho (pista de de-para; só clientes com segmento no Zoho)")
    mostrar("seg_mapa_codigo_zoho", mapa_codigo_zoho(d, campos), 60)
    return "ok"


def cruzar_lab():
    labs = dados.get("laboratorios")
    if not labs:
        labs = consultar(f"SELECT id, nome, time_zone, operacao_id FROM {_q('bronze_s360', 'laboratorio')}")
        for x in labs:
            x["pais"], _ = pais_sugerido(x["nome"], x["time_zone"])
    linhas = cruzamento_lab(quadro["d"], quadro["campos"], labs)
    print("\n-- Por país do laboratório (sugerido; confirme na lista da T52)")
    mostrar("seg_cruzamento_pais", por_pais(linhas))
    print("\n-- Por laboratório (laboratório de mais amostras de cada cliente)")
    return mostrar("seg_cruzamento_lab", linhas, 60)


checar("T49: colunas candidatas (Zoho accounts e S360 cliente)", colunas_segmento)
checar("T49: tabela de nomes dos códigos do S360", achar_dominios)
checar("T49: carregar nomes dos códigos", carregar_nomes)
checar("T49: clientes com amostra, campos candidatos e laboratório", carregar_quadro)
checar("T49: preenchimento, concordância e de-para", mostrar_segmento)
checar("T49: cruzamento com laboratório e país", cruzar_lab)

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
    with open(os.path.join(pasta, "_diagnostico_segmento.json"), "w", encoding="utf-8") as f:
        json.dump({"lakehouse": lakehouse, "meses_segmento": meses_segmento, **{k: dados.get(k) for k in SEG_CHAVES}}, f,
                  ensure_ascii=False, indent=1, default=str)
    print("gravado: Files/als_oilmodel/saida/_diagnostico_segmento.json")
except Exception as e:  # noqa: BLE001
    print(f"não gravou o arquivo: {e}")
