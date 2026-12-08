"""Clientes "sem primeiro envio" (T145, 37 R4): compraram no Protheus e nunca enviaram amostra ao S360.

É caso de **onboarding**, não de churn (o cliente nunca começou a enviar) nem de nova venda (já comprou). Rótulo
próprio, separado do churn do M4. Uma linha por cliente (entidade da ponte T14: raiz de CNPJ do Zoho, `zoho:<id>`,
`protheus:<código>` ou `s360:<id>`), com o que o Max precisa para ligar: cadastro, 1ª e última compra, valor e itens
comprados, tipo de compra (kit, análise, outros pelo CFOP), segmento, país, laboratório (filial do Protheus que
faturou), vendedor e uma observação sobre o cadastro.

Regras:
- **Compra** = nota de saída do Protheus (`notassaida`) desde `desde` (padrão: toda a base), sem os CFOP fora do
  faturamento (`ParametrosBase.cfop_excluidos`: remessa de ativo, uso e consumo, simples faturamento).
- **Enviou** = a entidade tem ao menos uma amostra não excluída no S360 em **qualquer** data e em **qualquer** dos
  seus cadastros S360 (empresa com dois cadastros, um com amostra, não entra). Sem data mínima: quem enviou há anos
  e parou é churn, não onboarding.
- Ponte de clientes = a mesma do KPI 2 (`features.base.mapear_s360` e `mapear_protheus`). Código Protheus sem conta
  Zoho nem cadastro S360 entra com a observação "conferir": pode ser cliente que envia por outro código.
- Situação pelo tipo de CFOP: **Onboarding** = comprou kit e não faturou análise (a lista de trabalho, filtro
  inicial do HTML); **Conferir cadastro** = faturou análise (x933 = amostra processada), então o cliente envia por
  um código sem ligação com o S360; **Só outras saídas** = sem kit nem análise (remessa, bonificação etc.).
- País = `operacao_id` do cadastro S360 (T53); sem cadastro, "não informado". Vendedor = dono da conta no Zoho
  (`proprietario`) ou, sem ele, `nome_vendedor` do contas a receber do Protheus.

Saída: `saida/relatorios/sem_primeiro_envio.html`, autocontido (layout ALS, sem internet), com filtros (segmento,
país, laboratório, vendedor, busca), ordenação por coluna e dois botões: **Baixar XLSX** (planilha gerada na rodada
com openpyxl e embutida em base64) e **Baixar PDF** (impressão da tabela filtrada, CSS de impressão em paisagem).
Roda igual local (base agregada de `data/base/bruto`, sem produto, filial nem vendedor) e no Fabric (als_59).
Traz nome de cliente: o HTML fica fora do git.
"""
from __future__ import annotations

import base64
import io
from pathlib import Path

import numpy as np
import pandas as pd

from src.features.base import ParametrosBase, mapa_zoho, mapear_protheus, mapear_s360
from src.features.receita import tipo_cfop
from src.pipeline.laboratorio import pais_de_operacao
from src.serving.layout_als import esc, pagina

ARQUIVO = "sem_primeiro_envio.html"
ROTULO = "sem primeiro envio"
NAO_INFORMADO = "não informado"
SEM_SEGMENTO = "sem segmento"
SCHEMA_PROTHEUS = "silver_protheus"
SCHEMA_S360 = "bronze_s360"
SCHEMA_ZOHO = "silver_zoho"
MAX_PRODUTOS = 5          # produtos listados por cliente (os de maior valor); o resto vira "+N outros"
TIPOS = {"kit": "Kit", "analise": "Análise", "outros": "Outros"}
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Situação pelo tipo de CFOP: só a compra de kit sem análise é onboarding; análise faturada = amostra processada
SIT_ONBOARDING = "Onboarding: comprou kit e não enviou"
SIT_CADASTRO = "Conferir cadastro: faturou análise sem amostra ligada"
SIT_OUTRAS = "Só outras saídas: conferir se é venda"
SITUACOES = (SIT_ONBOARDING, SIT_CADASTRO, SIT_OUTRAS)

# (coluna, título na tabela e na planilha, tipo: t texto, n número, r reais, d data)
COLUNAS = [
    ("cliente", "Cliente", "t"),
    ("situacao", "Situação", "t"),
    ("cod_protheus", "Código Protheus", "t"),
    ("cnpj_raiz", "CNPJ (raiz)", "t"),
    ("no_zoho", "Cadastro no Zoho", "t"),
    ("no_s360", "Cadastro no S360", "t"),
    ("primeira_compra", "Data da 1ª compra", "d"),
    ("ultima_compra", "Data da última compra", "d"),
    ("dias_desde_primeira_compra", "Dias desde a 1ª compra", "n"),
    ("valor_comprado", "Valor comprado (R$)", "r"),
    ("valor_kit", "Valor em kits (R$)", "r"),
    ("linhas_nota", "Itens faturados (linhas de nota)", "n"),
    ("quantidade", "Quantidade comprada", "n"),
    ("itens_comprados", "Itens comprados (código e quantidade)", "t"),
    ("tipo_compra", "Tipo de compra", "t"),
    ("segmento", "Segmento", "t"),
    ("pais", "País", "t"),
    ("laboratorio", "Laboratório (filial que faturou)", "t"),
    ("vendedor", "Vendedor", "t"),
    ("observacao", "Observação", "t"),
    ("entidade", "Identificador do cliente", "t"),
]
FILTROS = [("situacao", "f-situacao", "Situação"), ("segmento", "f-segmento", "Segmento"), ("pais", "f-pais", "País"),
           ("laboratorio", "f-laboratorio", "Laboratório"), ("vendedor", "f-vendedor", "Vendedor")]

# Temp views próprias (só SELECT, projeção de colunas): as de S360 (`v_als_src_cliente`) vêm de `dev.FONTES`.
FONTES = {
    "v_als_spe_notas": ("protheus", "notassaida",
                        "TRIM(cod_cliente) AS cod_cliente, TRIM(cfop) AS cfop, emissao, total, "
                        "TRIM(cod_produto) AS cod_produto, quantidade, TRIM(numero) AS numero, TRIM(filial) AS filial"),
    "v_als_spe_vendedor": ("protheus", "contasreceber",
                           "TRIM(cliente) AS cod_cliente, nome_cliente, nome_vendedor"),
    "v_als_spe_contas": ("zoho", "accounts",
                         "zoho_id, cnpj, erp_id, conta, razao_social, segmento, proprietario"),
    "v_als_spe_amostra": ("s360", "amostra", "id, cliente_id, excluido"),
}
SQL_AMOSTRAS_CLIENTE = """SELECT cliente_id, COUNT(DISTINCT id) AS amostras FROM v_als_spe_amostra
        WHERE COALESCE(CAST(excluido AS INT), 0) = 0 GROUP BY cliente_id"""
SQL_VENDEDOR = """SELECT cod_cliente, MAX(nome_cliente) AS nome_cliente, MAX(nome_vendedor) AS nome_vendedor
        FROM v_als_spe_vendedor WHERE cod_cliente IS NOT NULL GROUP BY cod_cliente"""
SQL_CONTAS = "SELECT * FROM v_als_spe_contas"


def sql_fontes(lakehouse: str, schemas: dict[str, str] | None = None) -> dict[str, str]:
    """temp view → SELECT no lakehouse de origem (Protheus, Zoho e S360)."""
    from src.pipeline.dev import qualificar
    sch = {"protheus": SCHEMA_PROTHEUS, "zoho": SCHEMA_ZOHO, "s360": SCHEMA_S360, **(schemas or {})}
    return {v: f"SELECT {cols} FROM {qualificar(lakehouse, sch[f], t)}" for v, (f, t, cols) in FONTES.items()}


def sql_notas(desde: pd.Timestamp | None = None) -> str:
    """Linhas de nota de saída desde `desde` (sem data = toda a base); o filtro de CFOP fica no pandas."""
    filtro = f" WHERE emissao >= '{pd.Timestamp(desde).strftime('%Y-%m-%d')}'" if desde is not None else ""
    return f"SELECT * FROM v_als_spe_notas{filtro}"


# ---------------------------------------------------------------- montagem
def _txt(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().replace("", pd.NA)


def _moda_ordenada(s: pd.Series):
    """Valor mais frequente; empate pelo menor (estável)."""
    s = s.dropna()
    if not len(s):
        return None
    vc = s.value_counts()
    return sorted(vc[vc == vc.max()].index)[0]


def _linhas_notas(notas: pd.DataFrame, desde, hoje) -> pd.DataFrame:
    """Linhas de nota (detalhadas do Fabric ou agregadas por mês da base local) → formato único."""
    n = notas.copy()
    if "emissao" in n:
        n["data"] = pd.to_datetime(n["emissao"], errors="coerce")
    else:                                        # base local: cod_cliente, cfop, ano, mes, itens, total
        n["data"] = pd.to_datetime(dict(year=n["ano"].astype(int), month=n["mes"].astype(int), day=1))
    n["linhas"] = pd.to_numeric(n["itens"], errors="coerce").fillna(1) if "itens" in n else 1
    n["cod_cliente"] = _txt(n["cod_cliente"]).str.upper()
    n["total"] = pd.to_numeric(n["total"], errors="coerce").fillna(0.0)
    for c in ("cod_produto", "filial", "numero"):
        n[c] = _txt(n[c]) if c in n else pd.Series(pd.NA, index=n.index, dtype="string")
    n["quantidade"] = pd.to_numeric(n["quantidade"], errors="coerce") if "quantidade" in n else np.nan
    n = n.dropna(subset=["cod_cliente", "data"])
    n = n[~n["cfop"].astype(str).str.strip().str[-3:].isin(ParametrosBase().cfop_excluidos)]
    if desde is not None:
        n = n[n["data"] >= pd.Timestamp(desde)]
    if hoje is not None:
        n = n[n["data"] <= pd.Timestamp(hoje)]
    n["tipo"] = tipo_cfop(n["cfop"])
    return n


def _num_br(v, casas: int = 0) -> str:
    if v is None or pd.isna(v):
        return "—"
    s = f"{float(v):,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _itens(g: pd.DataFrame) -> str:
    """Produtos comprados pelo valor (maior primeiro): "KIT01 (120); FRASCO (30); +2 outros"."""
    p = g.dropna(subset=["cod_produto"])
    if not len(p):
        return NAO_INFORMADO
    t = p.groupby("cod_produto").agg(valor=("total", "sum"), qtd=("quantidade", lambda s: s.sum(min_count=1)))
    t = t.reset_index().sort_values(["valor", "cod_produto"], ascending=[False, True], kind="stable")
    partes = [f"{r.cod_produto} ({_num_br(r.qtd, 0 if pd.isna(r.qtd) or float(r.qtd).is_integer() else 2)})"
              for r in t.head(MAX_PRODUTOS).itertuples()]
    resto = len(t) - MAX_PRODUTOS
    return "; ".join(partes) + (f"; +{resto} outros" if resto > 0 else "")


def _tipo_compra(g: pd.DataFrame) -> str:
    tot = g.groupby("tipo")["total"].sum()
    tot = tot[tot > 0].sort_values(ascending=False)
    if not len(tot):
        return NAO_INFORMADO
    return " · ".join(f"{TIPOS.get(k, k)} {v / tot.sum():.0%}" for k, v in tot.items())


def _laboratorio(g: pd.DataFrame) -> str:
    f = g.dropna(subset=["filial"])
    if not len(f):
        return NAO_INFORMADO
    v = f.groupby("filial")["total"].sum().reset_index().sort_values(["total", "filial"], ascending=[False, True])
    return f"Filial {v.iloc[0]['filial']}"


def _situacao(g: pd.DataFrame) -> str:
    v = g.groupby("tipo")["total"].sum()
    if v.get("analise", 0.0) > 0:
        return SIT_CADASTRO
    return SIT_ONBOARDING if v.get("kit", 0.0) > 0 else SIT_OUTRAS


def _observacao(no_zoho: bool, no_s360: bool, dias: int, situacao: str = SIT_ONBOARDING) -> str:
    if situacao == SIT_CADASTRO:
        return ("Faturou análise, então o laboratório processou amostras deste cliente: falta ligar o código "
                "Protheus ao cadastro do S360 (não é onboarding).")
    if not no_zoho and not no_s360:
        txt = "Sem conta no Zoho e sem cadastro no S360: conferir se o cliente envia amostras por outro código."
    elif not no_s360:
        txt = "Sem cadastro no S360: criar o cadastro antes do primeiro envio."
    elif not no_zoho:
        txt = "Sem conta no Zoho: o vendedor e o segmento podem faltar."
    else:
        txt = "Cadastro completo: falta só o primeiro envio."
    return txt + (" Compra recente (menos de 30 dias)." if dias < 30 else "")


def vazio() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="datetime64[ns]" if t == "d" else object) for c, _, t in COLUNAS})


def montar(notas: pd.DataFrame, amostras: pd.DataFrame, clientes: pd.DataFrame, accounts: pd.DataFrame,
           nomes: pd.DataFrame | None = None, hoje=None, desde=None) -> pd.DataFrame:
    """Uma linha por cliente que comprou e nunca enviou amostra, na ordem do valor comprado (maior primeiro).

    notas: Protheus, linha de nota (cod_cliente, cfop, emissao, total e, se houver, cod_produto, quantidade, numero,
    filial) ou agregado mensal da base local (cod_cliente, cfop, ano, mes, itens, total).
    amostras: cliente_id do S360 e a contagem (`amostras` ou `n`), em qualquer data.
    clientes: cadastro S360 (cliente_id, id_cigam, codigo_legado; opcionais operacao_id e nome_s360).
    accounts: contas Zoho (zoho_id, cnpj, erp_id, conta, razao_social, segmento; opcional proprietario).
    nomes: Protheus por código (cod_cliente, nome_cliente; opcional nome_vendedor).
    hoje: data da rodada (conta os dias desde a 1ª compra); desde: início da janela de compras (padrão: toda a base).
    """
    hoje = pd.Timestamp(hoje).normalize() if hoje is not None else pd.Timestamp.now().normalize()
    acc = accounts.reset_index(drop=True)
    z = mapa_zoho(acc)
    z["razao"] = _txt(acc["razao_social"]) if "razao_social" in acc else pd.NA
    z["dono"] = _txt(acc["proprietario"]) if "proprietario" in acc else pd.NA
    cli = clientes.copy()
    cli["cliente_id"] = pd.to_numeric(cli["cliente_id"]).astype("int64")
    for c in ("id_cigam", "codigo_legado"):
        if c not in cli:
            cli[c] = None
    m_s360 = mapear_s360(cli, z)
    cli_ent = cli.merge(m_s360[["cliente_id", "entidade"]], on="cliente_id", how="left")

    n = _linhas_notas(notas, desde, hoje)
    nm = vend = None
    if nomes is not None and len(nomes):
        nn = nomes.assign(cod_cliente=_txt(nomes["cod_cliente"]).str.upper()).dropna(subset=["cod_cliente"])
        nn = nn.drop_duplicates("cod_cliente").set_index("cod_cliente")
        nm = _txt(nn["nome_cliente"]) if "nome_cliente" in nn else None
        vend = _txt(nn["nome_vendedor"]) if "nome_vendedor" in nn else None
    if not len(n):
        return vazio()
    m_prot = mapear_protheus(n["cod_cliente"], z, cli, m_s360, nm)
    n = n.merge(m_prot[["cod_cliente", "entidade"]], on="cod_cliente", how="left")

    a = amostras.copy()
    col = "amostras" if "amostras" in a else "n"
    a["cliente_id"] = pd.to_numeric(a["cliente_id"], errors="coerce")
    ids = set(a.loc[pd.to_numeric(a[col], errors="coerce").fillna(0).gt(0) & a["cliente_id"].notna(), "cliente_id"]
              .astype("int64"))
    enviaram = set(cli_ent.loc[cli_ent["cliente_id"].isin(ids), "entidade"].dropna()) | {f"s360:{i}" for i in ids}
    n = n[~n["entidade"].isin(enviaram)]
    if not len(n):
        return vazio()

    cli = cli_ent
    ent_zoho, ent_s360 = set(z["entidade"].dropna()), set(cli["entidade"].dropna())
    razao = z.dropna(subset=["razao"]).groupby("entidade")["razao"].agg(_moda_ordenada)
    seg = z.dropna(subset=["segmento"]).groupby("entidade")["segmento"].agg(_moda_ordenada)
    dono = z.dropna(subset=["dono"]).groupby("entidade")["dono"].agg(_moda_ordenada)
    pais = pd.Series(dtype=object)
    if "operacao_id" in cli:
        pais = cli.assign(p=pais_de_operacao(cli["operacao_id"])).dropna(subset=["p", "entidade"]) \
            .groupby("entidade")["p"].agg(_moda_ordenada)
    nome_s360 = pd.Series(dtype=object)
    if "nome_s360" in cli:
        nome_s360 = cli.assign(nm=_txt(cli["nome_s360"])).dropna(subset=["nm", "entidade"]) \
            .groupby("entidade")["nm"].agg(_moda_ordenada)

    linhas = []
    for ent, g in n.groupby("entidade", sort=True):
        valor = float(g["total"].sum())
        if valor <= 0:
            continue
        cods = sorted(g["cod_cliente"].unique())
        primeira, ultima = g["data"].min().normalize(), g["data"].max().normalize()
        dias = int((hoje - primeira).days)
        no_zoho, no_s360 = ent in ent_zoho, ent in ent_s360
        nome_prot = _moda_ordenada(pd.Series([nm.get(c) for c in cods] if nm is not None else [], dtype=object))
        vend_prot = _moda_ordenada(pd.Series([vend.get(c) for c in cods] if vend is not None else [], dtype=object))
        qtd = g["quantidade"].sum(min_count=1)
        sit = _situacao(g)
        linhas.append({
            "cliente": razao.get(ent) or nome_prot or nome_s360.get(ent) or ent,
            "situacao": sit,
            "cod_protheus": ", ".join(cods),
            "cnpj_raiz": ent if str(ent).isdigit() and len(str(ent)) == 8 else "",
            "no_zoho": "Sim" if no_zoho else "Não",
            "no_s360": "Sim" if no_s360 else "Não",
            "primeira_compra": primeira, "ultima_compra": ultima, "dias_desde_primeira_compra": dias,
            "valor_comprado": round(valor, 2),
            "valor_kit": round(float(g.loc[g["tipo"] == "kit", "total"].sum()), 2),
            "linhas_nota": int(g["linhas"].sum()),
            "quantidade": None if pd.isna(qtd) else float(qtd),
            "itens_comprados": _itens(g), "tipo_compra": _tipo_compra(g),
            "segmento": seg.get(ent) or SEM_SEGMENTO,
            "pais": pais.get(ent) or NAO_INFORMADO,
            "laboratorio": _laboratorio(g),
            "vendedor": dono.get(ent) or vend_prot or NAO_INFORMADO,
            "observacao": _observacao(no_zoho, no_s360, dias, sit),
            "entidade": ent,
        })
    if not linhas:
        return vazio()
    df = pd.DataFrame(linhas)[[c for c, _, _ in COLUNAS]]
    return df.sort_values(["valor_comprado", "cliente"], ascending=[False, True], kind="stable").reset_index(drop=True)


# ---------------------------------------------------------------- planilha
COMO_LER = [
    "Clientes sem primeiro envio (onboarding, reunião de 02/12/2026, R4)",
    "",
    "Quem está na lista: cliente que comprou no Protheus (nota de saída) e nunca enviou nenhuma amostra ao "
    "laboratório (S360), em nenhum dos seus cadastros e em nenhuma data.",
    "Não é churn (o cliente nunca começou a enviar) nem nova venda (ele já comprou): é um cliente para acompanhar "
    "até o primeiro envio.",
    "Situação: 'Onboarding' = comprou kit (venda de mercadoria) e não enviou; é a lista de trabalho. 'Conferir "
    "cadastro' = faturou análise (o laboratório processou amostras), então o cliente envia, mas o código Protheus "
    "não está ligado ao S360. 'Só outras saídas' = só remessa, bonificação ou outra saída que não é venda.",
    "Compras com CFOP fora do faturamento (remessa de ativo, material de uso e consumo, simples faturamento) "
    "não contam.",
    "Laboratório: a filial do Protheus que emitiu a nota de maior valor (o cliente ainda não tem amostra, "
    "então não tem laboratório no S360).",
    "País: o do cadastro do cliente no S360. Vendedor: o dono da conta no Zoho ou, sem ele, o vendedor do "
    "contas a receber do Protheus.",
    "Observação 'conferir': o código Protheus não tem conta no Zoho nem cadastro no S360; o cliente pode "
    "estar enviando por outro código.",
]


def gerar_xlsx(df: pd.DataFrame, data_rodada: str = "") -> bytes:
    """Planilha da rodada (aba Clientes com filtro e aba Como ler), em bytes."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Clientes"
    ws.append([t for _, t, _ in COLUNAS])
    for r in df.itertuples(index=False):
        linha = []
        for (_c, _, t), v in zip(COLUNAS, r, strict=True):
            if v is None or (not isinstance(v, str) and pd.isna(v)):
                linha.append(None)
            elif t == "d":
                linha.append(pd.Timestamp(v).date())
            elif t in ("n", "r"):
                linha.append(float(v) if t == "r" or not float(v).is_integer() else int(v))
            else:
                linha.append(str(v))
        ws.append(linha)
    cab = Font(bold=True, color="FFFFFF")
    fundo = PatternFill("solid", fgColor="003DA5")
    for i, (_, _titulo, t) in enumerate(COLUNAS, start=1):
        cel = ws.cell(1, i)
        cel.font, cel.fill = cab, fundo
        cel.alignment = Alignment(wrap_text=True, vertical="center")
        fmt = {"r": "#,##0.00", "d": "DD/MM/YYYY", "n": "#,##0"}.get(t)
        if fmt:
            for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                row[0].number_format = fmt
        largo = COLUNAS[i - 1][0] in ("cliente", "situacao", "itens_comprados", "observacao")
        ws.column_dimensions[get_column_letter(i)].width = 48 if largo else 18
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    leia = wb.create_sheet("Como ler")
    for txt in COMO_LER + ([f"Rodada: {data_rodada}"] if data_rodada else []):
        leia.append([txt])
    leia["A1"].font = Font(bold=True, size=13, color="003DA5")
    leia.column_dimensions["A"].width = 120
    wb.properties.creator = "ALS OilModel"
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


# ---------------------------------------------------------------- HTML
CSS = """
#btn-print{display:none}
.acoes{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.acoes .field-hint{margin-left:4px}
a.btn{text-decoration:none;display:inline-block}
.busca{min-height:36px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;font:inherit;font-size:12px}
.filter-group select{min-height:36px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:#fff;font:inherit;font-size:12px}
#tab-spe td{font-size:12.5px}#tab-spe td.long{min-width:220px}
th.sort[data-dir=asc]::after{content:" \\25B2"}th.sort[data-dir=desc]::after{content:" \\25BC"}
@media print{
@page{size:A4 landscape;margin:9mm 8mm}
.acoes,.filter-bar,.no-print{display:none!important}
.scroll{overflow:visible}#tab-spe{break-inside:auto;font-size:7.5pt}
#tab-spe th{white-space:normal;font-size:6.5pt;padding:2px 3px}#tab-spe td{font-size:7.5pt;padding:2px 3px}
#tab-spe td.long{min-width:0}#tab-spe tr{break-inside:avoid}thead{display:table-header-group}
.kpi-row{grid-template-columns:repeat(4,1fr)}}
"""

JS = """<script>(function(){
var T=document.getElementById('tab-spe');if(!T)return;var B=T.tBodies[0],R=[].slice.call(B.rows);
var F=[['f-situacao','sit','Situação'],['f-segmento','seg','Segmento'],['f-pais','pais','País'],['f-laboratorio','lab','Laboratório'],['f-vendedor','vend','Vendedor']];
var Q=document.getElementById('f-busca');
function br(v,c){return v.toLocaleString('pt-BR',{minimumFractionDigits:c,maximumFractionDigits:c})}
function txt(id,v){var e=document.getElementById(id);if(e)e.textContent=v}
function aplicar(){var q=(Q.value||'').toLowerCase().trim(),n=0,v=0,a=0,s=0,d=[];
F.forEach(function(f){var e=document.getElementById(f[0]);if(e.value)d.push(f[2]+': '+e.value)});if(q)d.push('Busca: '+q);
R.forEach(function(r){var ok=F.every(function(f){var e=document.getElementById(f[0]);return !e.value||r.getAttribute('data-'+f[1])===e.value});
if(ok&&q)ok=r.getAttribute('data-busca').indexOf(q)>=0;r.hidden=!ok;
if(ok){n++;v+=parseFloat(r.getAttribute('data-valor'))||0;if(+r.getAttribute('data-dias')>=30)a++;if(r.getAttribute('data-s360')==='Não')s++}});
txt('k-clientes',br(n,0));txt('k-valor','R$ '+br(v,2));txt('k-30',br(a,0));txt('k-s360',br(s,0));
var m=document.getElementById('sem-linhas');if(m)m.hidden=(n>0||!R.length);
txt('filtros-print',d.length?'Filtros: '+d.join(' · '):'Sem filtros: todos os clientes da lista.')}
F.forEach(function(f){document.getElementById(f[0]).addEventListener('change',aplicar)});Q.addEventListener('input',aplicar);
document.getElementById('btn-limpar').onclick=function(){F.forEach(function(f){document.getElementById(f[0]).value=''});Q.value='';aplicar()};
[].forEach.call(T.tHead.rows[0].cells,function(th,i){th.onclick=function(){var t=th.getAttribute('data-t'),asc=th.getAttribute('data-dir')!=='asc';
[].forEach.call(T.tHead.rows[0].cells,function(o){o.removeAttribute('data-dir')});th.setAttribute('data-dir',asc?'asc':'desc');
R.sort(function(x,y){var p=x.cells[i].getAttribute('data-v'),q=y.cells[i].getAttribute('data-v'),c;
if(t==='t'){c=p.localeCompare(q,'pt-BR')}else{p=parseFloat(p);q=parseFloat(q);if(isNaN(p))p=-1e300;if(isNaN(q))q=-1e300;c=p<q?-1:p>q?1:0}
return asc?c:-c});R.forEach(function(r){B.appendChild(r)})}});
document.getElementById('btn-pdf').onclick=function(){window.print()};
document.getElementById('btn-xlsx').addEventListener('click',function(ev){try{var h=this.getAttribute('href'),b=atob(h.slice(h.indexOf(',')+1)),
u=new Uint8Array(b.length);for(var i=0;i<b.length;i++)u[i]=b.charCodeAt(i);
var bl=new Blob([u],{type:'""" + XLSX_MIME + """'}),nm=this.getAttribute('download');
if(window.navigator&&window.navigator.msSaveOrOpenBlob){window.navigator.msSaveOrOpenBlob(bl,nm);ev.preventDefault();return}
var l=document.createElement('a');l.href=URL.createObjectURL(bl);l.download=nm;document.body.appendChild(l);l.click();ev.preventDefault();
setTimeout(function(){URL.revokeObjectURL(l.href);l.remove()},1000)}catch(e){}});
aplicar()})();</script>"""

_HTML_FORA = {"entidade"}     # só na planilha


def _celula(v, t: str) -> tuple[str, str]:
    """(texto exibido, valor de ordenação) de uma célula."""
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return "—", ""
    if t == "d":
        d = pd.Timestamp(v)
        return d.strftime("%d/%m/%Y"), d.strftime("%Y%m%d")
    if t == "r":
        return "R$ " + _num_br(v, 2), f"{float(v):.2f}"
    if t == "n":
        f = float(v)
        return _num_br(f, 0 if f.is_integer() else 2), f"{f:g}"
    return str(v), str(v).lower()


def _filtro(df: pd.DataFrame, col: str, ident: str, rotulo: str, inicial: str = "") -> str:
    vc = df[col].value_counts() if len(df) else pd.Series(dtype=int)
    ordem = sorted(vc.items(), key=lambda kv: (SITUACOES.index(kv[0]) if kv[0] in SITUACOES else 9, kv[0]))
    opts = "".join(f'<option value="{esc(k)}"{" selected" if k == inicial else ""}>{esc(k)} ({int(c)})</option>'
                   for k, c in ordem)
    return (f'<div class="filter-group"><label class="field-label" for="{ident}">{rotulo}</label>'
            f'<select id="{ident}"><option value="">Todos</option>{opts}</select></div>')


def gerar_html(df: pd.DataFrame, data_rodada: str = "", fonte: str = "") -> str:
    """HTML autocontido no layout ALS: tabela filtrável e ordenável, botões Baixar XLSX e Baixar PDF."""
    df = df if len(df) else vazio()
    xlsx = base64.b64encode(gerar_xlsx(df, data_rodada)).decode()
    sufixo = "".join(ch for ch in data_rodada if ch.isdigit())
    nome_xlsx = f"sem_primeiro_envio{'_' + sufixo if sufixo else ''}.xlsx"
    cols = [(c, t, k) for c, t, k in COLUNAS if c not in _HTML_FORA]
    cab = "".join(f'<th class="sort{" r" if k in ("n", "r", "d") else ""}" data-t="{"t" if k == "t" else "n"}">'
                  f"{esc(t)}</th>" for c, t, k in cols)
    inicial = SIT_ONBOARDING if len(df) and (df["situacao"] == SIT_ONBOARDING).any() else ""
    vis = df[df["situacao"] == inicial] if inicial else df
    linhas = []
    for r in df.to_dict("records"):
        busca = " ".join(str(r[c]) for c in ("cliente", "cod_protheus", "cnpj_raiz", "entidade")).lower()
        attrs = ("hidden " if inicial and r["situacao"] != inicial else "") + (
                 f'data-sit="{esc(r["situacao"])}" data-seg="{esc(r["segmento"])}" data-pais="{esc(r["pais"])}" data-lab="{esc(r["laboratorio"])}" '
                 f'data-vend="{esc(r["vendedor"])}" data-busca="{esc(busca)}" data-valor="{float(r["valor_comprado"]):.2f}" '
                 f'data-dias="{int(r["dias_desde_primeira_compra"])}" data-s360="{esc(r["no_s360"])}"')
        tds = []
        for c, _, k in cols:
            txt, v = _celula(r[c], k)
            classe = ' class="r"' if k in ("n", "r", "d") else (' class="long"' if c in ("itens_comprados", "observacao") else "")
            tds.append(f'<td{classe} data-v="{esc(v)}">{esc(txt)}</td>')
        linhas.append(f"<tr {attrs}>{''.join(tds)}</tr>")
    total = float(vis["valor_comprado"].sum()) if len(vis) else 0.0
    n30 = int((vis["dias_desde_primeira_compra"] >= 30).sum()) if len(vis) else 0
    ns360 = int((vis["no_s360"] == "Não").sum()) if len(vis) else 0
    vazio_msg = ('<p class="empty-msg">Nenhum cliente comprou sem enviar amostra nesta rodada.</p>' if not len(df)
                 else '<p id="sem-linhas" class="empty-msg" hidden>Nenhum cliente com estes filtros.</p>')
    kpis = (
        '<div class="kpi-row">'
        f'<div class="kpi"><span class="kpi-label">Clientes na lista</span><span class="kpi-value" id="k-clientes">{len(vis)}</span>'
        '<span class="kpi-sub">compraram e nunca enviaram amostra</span></div>'
        f'<div class="kpi"><span class="kpi-label">Valor comprado</span><span class="kpi-value" id="k-valor">R$ {_num_br(total, 2)}</span>'
        '<span class="kpi-sub">soma das notas desses clientes</span></div>'
        f'<div class="kpi"><span class="kpi-label">Compraram há 30 dias ou mais</span><span class="kpi-value warn" id="k-30">{n30}</span>'
        '<span class="kpi-sub">já deveriam ter enviado</span></div>'
        f'<div class="kpi"><span class="kpi-label">Sem cadastro no S360</span><span class="kpi-value" id="k-s360">{ns360}</span>'
        '<span class="kpi-sub">precisam de cadastro para enviar</span></div></div>')
    filtros = (
        '<div class="filter-bar"><div class="filter-head"><h3>Filtros</h3><div class="filter-actions">'
        '<button id="btn-limpar" class="btn btn-sm" type="button">Limpar filtros</button></div></div>'
        '<div class="filter-grid">' + "".join(_filtro(df, c, i, r, inicial if c == "situacao" else "") for c, i, r in FILTROS) +
        '<div class="filter-group"><label class="field-label" for="f-busca">Buscar cliente ou código</label>'
        '<input id="f-busca" class="busca" type="search" placeholder="nome, código Protheus ou CNPJ"></div>'
        '</div></div>')
    acoes = (
        '<div class="acoes">'
        f'<a id="btn-xlsx" class="btn btn-primary" href="data:{XLSX_MIME};base64,{xlsx}" download="{esc(nome_xlsx)}">'
        'Baixar XLSX</a>'
        '<button id="btn-pdf" class="btn btn-primary" type="button">Baixar PDF</button>'
        '<span class="field-hint">A planilha traz a lista inteira (use o filtro do Excel). O PDF imprime a tabela '
        'com os filtros desta tela: na janela de impressão, escolha "Salvar como PDF".</span></div>')
    fonte_txt = f" Fonte: {esc(fonte)}." if fonte else ""
    corpo = (
        '<header class="top"><span class="eyebrow">Onboarding · rótulo "sem primeiro envio"</span>'
        f'<p>Clientes que <b>compraram</b> e <b>nunca enviaram amostra</b> ao laboratório. Rodada de {esc(data_rodada or "—")}.'
        f"{fonte_txt}</p></header>"
        '<section id="como-ler"><h2>Como ler</h2><div class="purpose">'
        '<p>Cada linha é um cliente que tem nota de venda no Protheus e nenhuma amostra no S360, em nenhum dos seus '
        'cadastros e em nenhuma data. <b>Não é churn</b>: o cliente nunca começou a enviar. <b>Não é nova venda</b>: '
        'ele já comprou. É um cliente para acompanhar até o primeiro envio.</p></div>'
        '<ul class="tight">'
        '<li><b>Situação</b>: <b>Onboarding</b> = comprou kit e não enviou (a lista de trabalho, aberta por padrão). '
        '<b>Conferir cadastro</b> = faturou análise, então o laboratório processou amostras: o cliente envia, mas o '
        'código Protheus não está ligado ao S360. <b>Só outras saídas</b> = remessa, bonificação ou outra saída que '
        'não é venda. Troque no filtro Situação.</li>'
        '<li><b>Valor comprado</b>: soma das notas de saída, sem remessa de ativo, material de uso e consumo e '
        'simples faturamento.</li>'
        '<li><b>Laboratório</b>: a filial do Protheus que faturou a maior parte (sem amostra, o cliente ainda não '
        'tem laboratório no S360).</li>'
        '<li><b>País</b>: o do cadastro no S360. <b>Vendedor</b>: o dono da conta no Zoho ou, sem ele, o do contas '
        'a receber do Protheus.</li>'
        '<li><b>Observação "conferir"</b>: o código Protheus não tem conta no Zoho nem cadastro no S360; o cliente '
        'pode estar enviando por outro código.</li>'
        '<li>Clique no título de uma coluna para ordenar. A lista começa pelo maior valor comprado.</li></ul></section>'
        '<section id="lista"><h2>Clientes sem primeiro envio</h2>'
        f"{kpis}{acoes}{filtros}"
        '<p class="print-only" id="filtros-print"></p>'
        f'<div class="scroll"><table id="tab-spe"><thead><tr>{cab}</tr></thead><tbody>{"".join(linhas)}</tbody></table></div>'
        f"{vazio_msg}</section>"
        f"<footer>ALS OilModel · T145 · rótulo próprio, separado do churn (reunião de 02/12/2026, R4).</footer>")
    return pagina("Clientes que compraram e não enviaram amostra", corpo, eyebrow="ALS OilModel · Onboarding",
                  data=data_rodada, css_extra=CSS, scripts=JS)


def gravar(df: pd.DataFrame, pasta_saida: Path, data_rodada: str = "", fonte: str = "") -> Path:
    """Grava `relatorios/sem_primeiro_envio.html` dentro de `pasta_saida` (a `saida/` do projeto)."""
    destino = Path(pasta_saida) / "relatorios" / ARQUIVO
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(gerar_html(df, data_rodada, fonte), encoding="utf-8")
    return destino
