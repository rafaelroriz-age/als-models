"""Página HTML autônoma da auditoria do medalhão (src/serving/auditoria.py), para o engenheiro de dados.

Sem bibliotecas externas: abre em qualquer navegador e no `displayHTML` do Fabric. Tema claro/escuro pelo sistema.
"""
from __future__ import annotations

import html as _h
from collections import Counter

from src.serving import layout_als

ORDEM_CAMADAS = ("gold_fato", "gold_modelo", "silver_proj", "diagnostico", "obsoleta", "relatorio")
ORDEM_STATUS = ("falha", "aviso", "inconclusivo", "ok")
GATES = {
    "EXP": "Integridade da exportação (arquivo truncado, duplicado, colunas trocadas)",
    "G4": "Contrato da saída: colunas, tipos, nulos, domínio, chave única, quantis, regras de negócio",
    "G5": "Calibração da faixa p10–p90 (cobertura ≈ 80% ± 10 pp); aviso, não bloqueia",
    "XT": "Consistência entre tabelas: chaves contidas, versão do modelo, resumo recalculado, v1 × v2",
    "DIAG": "Regras internas das tabelas de diagnóstico",
    "MED": "Prontidão para Delta: nomes, esquema declarado, chave, linhagem, partição, rótulos",
}

CSS = """
.mut{color:var(--muted)}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:12px 0}
.cards b{display:block;font-size:22px}.wrap{overflow-x:auto}
.st{border:1px solid currentColor;background:none}.st-ok{color:var(--ok)}.chip{display:inline-block;background:var(--soft);border-radius:4px;padding:0 6px;font-size:12px;margin:1px 2px 1px 0}.chip::before{content:none}
.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;align-items:stretch}
.flow .card{border-top:4px solid var(--c)}.flow h3{margin-bottom:6px}.seta{color:var(--muted);text-align:center}
@media (max-width:760px){.flow{grid-template-columns:1fr}}
dl{display:grid;grid-template-columns:150px 1fr;gap:2px 12px;margin:6px 0 12px}dt{color:var(--muted)}dd{margin:0}
.luis{border:1px dashed var(--muted);border-radius:6px;padding:8px 12px;margin:12px 0}
.luis span{display:inline-block;min-width:110px;margin-right:14px}
"""


def _e(v) -> str:
    return _h.escape("" if v is None else str(v))


def _st(s: str) -> str:
    return f"<span class='st st-{_e(s)}'>{_e(s)}</span>"


def _n(v) -> str:
    return "—" if v is None else f"{int(v):,}".replace(",", ".")


def _contagem(chs: list[dict]) -> str:
    c = Counter(x["status"] for x in chs)
    return " ".join(f"{_st(s)}&nbsp;{c[s]}" for s in ORDEM_STATUS if c.get(s)) or "<span class='mut'>—</span>"


def _fluxo(aud: dict) -> str:
    por = {}
    for f in aud["fichas"]:
        por.setdefault(f["camada"], []).append(f)
    def lista(cam):
        return "".join(f"<span class='chip'>{_e(f['nome'])}</span>" for f in por.get(cam, []))
    cam = aud["camadas"]
    return f"""
<div class='flow'>
 <div class='card' style='--c:var(--fonte)'><h3>{_e(cam['fonte']['titulo'])}</h3>
  <div class='mut'>{_e(cam['fonte']['descricao'])}</div>
  <div><span class='chip'>bronze_s360.amostra</span><span class='chip'>bronze_s360.equipamento</span>
  <span class='chip'>bronze_s360.cliente</span><span class='chip'>silver_zoho.accounts</span>
  <span class='chip'>silver_protheus.notassaida</span></div></div>
 <div class='card' style='--c:var(--silver)'><h3>{_e(cam['silver_proj']['titulo'])}</h3>
  <div class='mut'>{_e(cam['silver_proj']['descricao'])}</div>
  <div><span class='chip'>v_als_* (base agregada, temp view)</span>{lista('silver_proj')}</div></div>
 <div class='card' style='--c:var(--gold)'><h3>{_e(cam['gold_fato']['titulo'])}</h3>
  <div class='mut'>{_e(cam['gold_fato']['descricao'])}</div><div>{lista('gold_fato')}</div></div>
 <div class='card' style='--c:var(--gm)'><h3>{_e(cam['gold_modelo']['titulo'])}</h3>
  <div class='mut'>{_e(cam['gold_modelo']['descricao'])}</div><div>{lista('gold_modelo')}</div></div>
</div>
<p class='mut'>As saídas ficam em <code>Files/als_oilmodel/saida/</code> e, as de contrato, nas tabelas Delta
<code>als_fc_*</code> do schema <code>ds_forecast</code> (D27, D38). As medidas dos relatórios são calculadas nos notebooks e
gravadas em <code>als_fc_medidas_*</code> (D40). Fora do medalhão: {lista('diagnostico')} {lista('obsoleta')}</p>"""


def _achados(aud: dict) -> str:
    linhas = [c for c in aud["checagens"] if c["status"] != "ok"]
    linhas.sort(key=lambda c: (ORDEM_STATUS.index(c["status"]), c["gate"], c["arquivo"]))
    corpo = "".join(f"<tr><td>{_st(c['status'])}</td><td>{_e(c['gate'])}</td><td><code>{_e(c['arquivo'])}</code></td>"
                    f"<td>{_e(c['checagem'])}<br><span class='mut'>{_e(c['alvo'])}</span></td><td>{_e(c['detalhe'])}</td></tr>"
                    for c in linhas)
    return (f"<div class='wrap'><table><tr><th>status</th><th>gate</th><th>arquivo</th><th>checagem</th>"
            f"<th>detalhe</th></tr>{corpo}</table></div>")


def _catalogo(aud: dict) -> str:
    fs = sorted(aud["fichas"], key=lambda f: (ORDEM_CAMADAS.index(f["camada"]) if f["camada"] in ORDEM_CAMADAS
                                              else 99, f["arquivo"]))
    corpo = "".join(
        f"<tr><td><a href='#f-{_e(f['arquivo'])}'><code>{_e(f['arquivo'])}</code></a></td><td>{_e(f['nome'])}</td>"
        f"<td>{_e(f['camada_titulo'])}</td><td class='num'>{_n(f.get('linhas'))}</td>"
        f"<td class='num'>{_n(f.get('linhas_fabric'))}</td><td>{_contagem(f['checagens'])}</td></tr>" for f in fs)
    return (f"<div class='wrap'><table><tr><th>arquivo</th><th>tabela</th><th>camada proposta</th>"
            f"<th class='num'>linhas no arquivo</th><th class='num'>linhas no Fabric</th><th>checagens</th></tr>"
            f"{corpo}</table></div>")


def _ficha(f: dict) -> str:
    meta = [("camada proposta", f["camada_titulo"]), ("papel", f.get("papel")), ("origem no código", f.get("origem")),
            ("grão", f.get("grao")), ("chave", ", ".join(f.get("chave") or ()) or None),
            ("contrato", f.get("contrato")), ("versão", f.get("versao")),
            ("lido de", f.get("lido_de") if f.get("lido_de") != f["arquivo"] else None),
            ("substituído por", f.get("substituido_por"))]
    dl = "".join(f"<dt>{_e(k)}</dt><dd>{_e(v)}</dd>" for k, v in meta if v)
    if f.get("linhas") is not None:
        dl += f"<dt>linhas</dt><dd>{_n(f['linhas'])} no arquivo" + (
            f" · {_n(f['linhas_fabric'])} no Fabric" if f.get("linhas_fabric") else "") + "</dd>"
    chs = "".join(f"<tr><td>{_st(c['status'])}</td><td>{_e(c['gate'])}</td><td>{_e(c['checagem'])}</td>"
                  f"<td><span class='mut'>{_e(c['alvo'])}</span></td><td>{_e(c['detalhe'])}</td></tr>"
                  for c in sorted(f["checagens"], key=lambda c: (ORDEM_STATUS.index(c["status"]), c["gate"])))
    blocos = [f"<dl>{dl}</dl>"]
    if chs:
        blocos.append(f"<div class='wrap'><table><tr><th>status</th><th>gate</th><th>checagem</th><th>alvo</th>"
                      f"<th>detalhe</th></tr>{chs}</table></div>")
    if f.get("esquema"):
        esq = "".join(f"<tr><td><code>{_e(e['coluna'])}</code></td><td>{_e(e['tipo_spark'])}"
                      f"<span class='mut'> ({_e(e['origem_tipo'])})</span></td><td>{'sim' if e['anulavel'] else 'não'}</td>"
                      f"<td class='num'>{e['nulos_pct']}%</td><td class='num'>{_n(e['distintos'])}</td>"
                      f"<td><code>{_e(e['exemplo'])}</code></td><td class='mut'>{_e(e['descricao'])}</td></tr>"
                      for e in f["esquema"])
        blocos.append(f"<h3 style='margin-top:14px'>Esquema Delta proposto</h3><div class='wrap'><table><tr>"
                      f"<th>coluna</th><th>tipo Spark</th><th>anulável</th><th class='num'>nulos</th>"
                      f"<th class='num'>distintos</th><th>exemplo</th><th>descrição</th></tr>{esq}</table></div>")
    if f.get("exemplo"):
        cols = list(f["exemplo"][0].keys())
        cab = "".join(f"<th>{_e(c)}</th>" for c in cols)
        lin = "".join("<tr>" + "".join(f"<td>{_e(r.get(c))}</td>" for c in cols) + "</tr>" for r in f["exemplo"])
        blocos.append(f"<h3 style='margin-top:14px'>Primeiras linhas</h3><div class='wrap'><table><tr>{cab}</tr>"
                      f"{lin}</table></div>")
    if f["camada"] not in ("relatorio",):
        blocos.append("<div class='luis'><b>Decisão do engenheiro de dados</b><br>"
                      "<span>☐ aceita</span><span>☐ outra camada: ________</span><span>☐ não entra</span>"
                      "<br>Observações: ____________________________________________</div>")
    aus = "" if f.get("presente", True) else " <span class='st st-falha'>ausente</span>"
    return (f"<details id='f-{_e(f['arquivo'])}'><summary><code>{_e(f['arquivo'])}</code> · {_e(f['nome'])}{aus} "
            f"<span class='mut'>· {_e(f['camada_titulo'])}</span> {_contagem(f['checagens'])}</summary>"
            f"{''.join(blocos)}</details>")


def _gates_fabric(aud: dict) -> str:
    g = aud.get("gates_fabric") or []
    if not g:
        return "<p class='mut'>relatorio_dev.json ausente: sem gates dos dados completos.</p>"
    ok = sum(1 for r in g if r.get("ok"))
    ruins = "".join(f"<tr><td>{_st('falha' if r['gate'] == 'G4' else 'aviso')}</td><td>{_e(r['gate'])}</td>"
                    f"<td>{_e(r['checagem'])}</td><td>{_e(r['alvo'])}</td><td>{_e(r['detalhe'])}</td></tr>"
                    for r in g if not r.get("ok"))
    reais = ", ".join(f"<code>{_e(k)}</code> {_n(v)}" for k, v in (aud.get("linhas_fabric") or {}).items())
    return (f"<p><b>{ok} de {len(g)}</b> checagens passaram no Fabric, sobre as tabelas completas ({reais}).</p>"
            + (f"<div class='wrap'><table><tr><th>status</th><th>gate</th><th>checagem</th><th>alvo</th><th>detalhe</th>"
               f"</tr>{ruins}</table></div>" if ruins else ""))


def html(aud: dict, titulo: str = "Auditoria do medalhão") -> str:
    chs = aud["checagens"]
    c = Counter(x["status"] for x in chs)
    tabs = [f for f in aud["fichas"] if f.get("linhas") is not None]
    cards = (f"<div class='cards'><div class='card'><b>{len(aud['fichas'])}</b>arquivos</div>"
             f"<div class='card'><b>{len(tabs)}</b>tabelas</div>"
             f"<div class='card'><b>{len(chs)}</b>checagens</div>"
             + "".join(f"<div class='card'><b class='st-{s}' style='border:0'>{c.get(s, 0)}</b>{s}</div>"
                       for s in ORDEM_STATUS) + "</div>")
    veredito = ("Nenhuma falha de contrato (G4): as tabelas podem ser avaliadas para a camada proposta."
                if aud["aprovado"] else "Há falha de contrato (G4): resolver antes de promover qualquer tabela.")
    gates = "".join(f"<tr><td><b>{k}</b></td><td>{_e(v)}</td></tr>" for k, v in GATES.items())
    fichas = "".join(_ficha(f) for f in sorted(
        aud["fichas"], key=lambda f: (ORDEM_CAMADAS.index(f["camada"]) if f["camada"] in ORDEM_CAMADAS else 99,
                                      f["arquivo"])))
    corpo = f"""<header class="top"><span class="eyebrow">Validação das tabelas exportadas do Fabric</span>
<h1>{_e(titulo)} · ALS OilModel</h1>
<p class="mut">Camada proposta de cada tabela. Pasta: <code>{_e(aud['pasta'])}</code>.
Gerado por <code>{_e(aud.get('gerado_por') or 'python scripts/auditar_resultados.py')}</code> (código em <code>src/serving/auditoria.py</code>).</p>
{cards}<p><b>{_e(veredito)}</b> Avisos e inconclusivos não bloqueiam; estão abaixo, um a um.</p></header>
<section><h2>1. Arquitetura proposta</h2>{_fluxo(aud)}</section>
<section><h2>2. Como cada tabela é validada</h2><div class="wrap"><table><tr><th>gate</th><th>o que confere</th></tr>{gates}</table></div>
<p class="mut">Status: <b>ok</b>; <b>falha</b> (G4 bloqueia a promoção); <b>aviso</b> (precisa de decisão, não bloqueia);
<b>inconclusivo</b> (a amostra exportada não permite concluir; refazer no Fabric com a tabela completa).</p></section>
<section><h2>3. Gates na rodada do Fabric (dados completos)</h2>{_gates_fabric(aud)}</section>
<section><h2>4. Achados (tudo que não está ok)</h2>{_achados(aud)}</section>
<section><h2>5. Catálogo</h2>{_catalogo(aud)}</section>
<section><h2>6. Fichas por tabela</h2>{fichas}</section>"""
    return layout_als.pagina(titulo, corpo, eyebrow="ALS OilModel · auditoria do medalhão", css_extra=CSS)
