"""Glossário único dos 4 relatórios (T136): os rótulos de negócio e os termos que não entram no texto.

Pedido do usuário (02/12/2026): os 4 HTML (consumo e vendas, técnico e executivo) em português claro, para quem não é
da área de dados. Todo rótulo que aparece em mais de um relatório vem daqui (Python e, pelo `viz_als.JS_BASE`, o
JavaScript dos executivos), para os quatro falarem a mesma língua:

- termo de negócio: "% do potencial atingido" (era "% Achieved"), "clientes perdidos" (churn), "previsão"
  (forecast), "teste no passado" (backtest), "referência" (benchmark), "10 maiores" (top 10), "diferença" (gap) e
  "modelo de aprendizado de máquina" (LightGBM);
- faixa da previsão: "cenário baixo / provável / alto" no lugar de p10 / p50 / p90 nos executivos;
- nome de planilha ou sistema oficial (`NOMES_PROPRIOS`) aparece uma vez só, entre parênteses
  ("planilha comercial (Forecast 27)"); depois, só o nome em português.

`achados(texto, executivo)` conta os termos proibidos de um texto: `ESTRANGEIRISMOS` nos 4 relatórios e, nos
executivos, também `JARGAO_EXECUTIVO` (siglas de validação, decisões e tarefas, p10/p50/p90, WAPE, quantil, horizonte e
identificadores de código como `sem_segmento`). É a regra da checagem `estrangeirismo`/`jargao` do
`scripts/conferir_saida.py --html`. No técnico as siglas ficam, explicadas na primeira vez (`SIGLAS`).
Texto dentro de `<code>` (nome de tabela, versão do modelo) é identificador e não conta.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- rótulos de negócio (os 4 relatórios)
PREVISAO = "previsão"
REALIZADO = "realizado"
POTENCIAL = "potencial"
PCT_POTENCIAL = "% do potencial atingido"            # % Achieved (D6): realizado de 12 meses ÷ potencial anual
NAO_CAPTURADO = "potencial não capturado"            # soma, por cliente, de max(0, potencial − realizado)
FAIXA = "faixa provável"                             # p10 a p90
CENARIO_BAIXO, CENARIO_PROVAVEL, CENARIO_ALTO = "cenário baixo", "cenário provável", "cenário alto"   # p10, p50, p90
CLIENTE_PERDIDO, CLIENTES_PERDIDOS = "cliente perdido", "clientes perdidos"                          # churn
PERDA_CLIENTES = "perda com clientes perdidos"       # componente "churn" da regra de vendas
TESTE_PASSADO = "teste no passado"                   # backtest: prever cortes passados e comparar com o que houve
REFERENCIA = "referência"                            # benchmark do potencial (25% melhores clientes parecidos)
DIFERENCA = "diferença"                              # gap
ERRO_MEDIO = "erro médio"                            # WAPE, no executivo
MODELO_ML = "modelo de aprendizado de máquina"       # LightGBM
EM_RISCO_ALTO = "em risco alto"                      # T151: M4 com chance de 50% ou mais de parar em 3 meses
PERDIDAS_ANO = "amostras por ano perdidas"           # T151: realizado do ano anterior dos clientes perdidos
PCT_SEGMENTO = "% do segmento"                       # T151: perdidas ÷ realizado do ano anterior do segmento
SEM_PRIMEIRO_ENVIO = "sem primeiro envio"            # T145: comprou e nunca enviou amostra (onboarding, não perda)
PAUSA_SAZONAL = "em pausa sazonal"                   # T141: silêncio que o cliente já fez nos anos anteriores
PERDA_PROGRESSIVA = "perda progressiva"              # T152: churn progressivo (37 R1): compartimento → equipamento → cliente
ADERENCIA = "aderência"                              # T143/T152: compartimentos coletados em 12 meses ÷ cadastrados (37 R2)
EQUIP_PARADOS = "equipamentos parados"               # T152: sem amostra na janela, com o cliente ainda enviando
EQUIP_CORTE = "equipamentos com compartimento cortado"   # T152: equipamento ativo que deixou de coletar parte
COMP_CORTADOS = "compartimentos cortados"            # T152: compartimento fora da janela num equipamento ativo
CLIENTES_REDUZINDO = "clientes reduzindo a coleta"   # T152: ainda enviam, mas cortaram compartimento ou equipamento
SEM_SEGMENTO = "Sem segmento"                        # sem_segmento (cliente sem segmento no Zoho)
# T50: de onde vem o segmento do cliente (contrato.ORIGENS_SEGMENTO), na ordem de confiança
ORIGEM_SEGMENTO = {"zoho": "cadastro do Zoho (campo segmento)", "outro_campo_zoho": "outro campo do Zoho",
                   "planilha": "planilha Customer Status", "s360": "cadastro do S360",
                   "grupo": "herdado do grupo do cliente", "inferido": "estimado pela frota (a confirmar)",
                   "sem_segmento": SEM_SEGMENTO}
PLANILHA = "planilha comercial"                      # Forecast 27 (regra de vendas)
PLANILHA_NOME = "planilha comercial (Forecast 27)"   # 1ª menção em cada relatório


def maiores(n: int) -> str:
    """"10 maiores" (top 10)."""
    return f"{n} maiores"


def segmento(s) -> str:
    """Rótulo do segmento: `sem_segmento` vira "Sem segmento"; os demais ficam como no Zoho."""
    return SEM_SEGMENTO if str(s) == "sem_segmento" else str(s)


MODELOS = {"lgbm": MODELO_ML, "media_movel_12": "média dos últimos 12 meses",
           "media_movel_3": "média dos últimos 3 meses", "media_movel_6": "média dos últimos 6 meses",
           "ingenuo_sazonal": "repetição do mesmo mês do ano anterior", "ingenuo": "repetição do último mês",
           "theta": "tendência amortecida com sazonalidade (Theta)", "tsb": "modelo de consumo intermitente (TSB)",
           "ets": "suavização exponencial", "forecast27": f"regra da {PLANILHA}"}


def modelo(m) -> str:
    """Nome do modelo em português ('lgbm' → 'modelo de aprendizado de máquina'); desconhecido fica como veio."""
    m = str(m or "").split("+")[0]
    return MODELOS.get(m) or next((v for k, v in MODELOS.items() if m.startswith(k + "_")), m)


NIVEIS = {"total": "total", "segmento": "segmento", "cliente": "cliente", "equipamento": "equipamento"}

# classes de cliente: a mesma regra nos dois KPI (bases diferentes; avisos.ORIGEM_CLASSE)
CLASSES = {"recorrente": "Recorrente", "nao_recorrente_ativo": "Não recorrente ativo", "novo": "Novo",
           "reativado": "Reativado", "churn": "Parado (cliente perdido)",
           "zerado": "Zerado (3+ meses sem amostra)"}
ALERTAS = {"queda": "Queda > 20%", "sem_envio": "Sem envio"}

# componentes da previsão de vendas (forecast_vendas)
COMPONENTES = {"recorrente_base": "base recorrente", "nao_recorrente": "não recorrente", "churn": PERDA_CLIENTES,
               "var_mercado": "variação de mercado", "faturamento_p10": CENARIO_BAIXO,
               "faturamento_p50": CENARIO_PROVAVEL, "faturamento_p90": CENARIO_ALTO}

# siglas do técnico: explicadas na primeira vez que aparecem
SIGLAS = {
    "p10/p50/p90": "p50 é o cenário provável; p10 e p90 são os cenários baixo e alto (a faixa provável)",
    "WAPE": "erro médio ponderado: soma dos erros ÷ soma do realizado",
    "G4": "validação do formato das saídas (colunas, tipos e chaves)",
    "G5": "validação da faixa provável (se cobre o realizado na proporção prometida)",
}

# rótulos que o JavaScript dos executivos usa (window.ALS.G, em viz_als.JS_BASE)
ROTULOS_JS = {"pct_pot": "% do potencial", "pct_pot_longo": PCT_POTENCIAL, "nao_cap": NAO_CAPTURADO, "faixa": FAIXA,
              "baixo": CENARIO_BAIXO, "provavel": CENARIO_PROVAVEL, "alto": CENARIO_ALTO,
              "perda": PERDA_CLIENTES, "perdidos": CLIENTES_PERDIDOS, "risco_alto": EM_RISCO_ALTO,
              "perdidas_ano": PERDIDAS_ANO, "pct_seg": PCT_SEGMENTO, "sem_envio": SEM_PRIMEIRO_ENVIO,
              "sazonal": PAUSA_SAZONAL, "teste": TESTE_PASSADO, "referencia": REFERENCIA}

# ---------------------------------------------------------------- termos proibidos
NOMES_PROPRIOS = ("Forecast 27",)    # nome oficial: uma vez só, entre parênteses

ESTRANGEIRISMOS: dict[str, str] = {   # padrão (sem diferenciar caixa) → como escrever
    r"achieved": PCT_POTENCIAL,
    r"churns?": CLIENTES_PERDIDOS,
    r"forecast\w*": PREVISAO,
    r"backtests?": TESTE_PASSADO,
    r"benchmarks?": REFERENCIA,
    r"top[\s-]?\d+": maiores(10),
    r"gaps?": DIFERENCA,
    r"lgbm|lightgbm": MODELO_ML,
    r"baselines?": "régua",
    r"naive": "repetição do ano anterior",
    r"cross[\s-]?check": "conferência",
}
JARGAO_EXECUTIVO: dict[str, str] = {   # só nos executivos (no técnico, explicado na 1ª vez)
    r"p(?:10|50|90)": "cenário baixo / provável / alto",
    r"wape": "erro médio de X%",
    r"quantil|quantis": FAIXA,
    r"horizontes?": "próximos N meses",
    r"gates?": "validação",
    r"nivel": "nível",
    r"[GDHT]\d{1,3}": "sigla de validação, decisão ou tarefa: tirar",
    r"RN-\d+": "regra de negócio: dizer a regra",
    r"[a-z]+(?:_[a-z0-9]+)+": "identificador de código: usar o rótulo (ex.: sem_segmento → Sem segmento)",
}

_LIMITE = r"(?<![A-Za-zÀ-ÿ0-9#]){}(?![A-Za-zÀ-ÿ0-9])"


def _padrao(p: str, caixa: bool = False) -> re.Pattern:
    return re.compile(_LIMITE.format(f"(?:{p})"), 0 if caixa else re.I)


_EST = {p: _padrao(p) for p in ESTRANGEIRISMOS}
_JAR = {p: _padrao(p, caixa=p.startswith(("[GDHT]", "RN", "[a-z]"))) for p in JARGAO_EXECUTIVO}


def _sem_nome_proprio(texto: str) -> tuple[str, list[str]]:
    """Tira a 1ª menção de cada nome próprio, se estiver entre parênteses; as demais ficam (e contam)."""
    extra = []
    for nome in NOMES_PROPRIOS:
        m = re.search(r"\([^()]*" + re.escape(nome) + r"[^()]*\)", texto)
        if m:
            texto = texto[:m.start()] + m.group(0).replace(nome, " ") + texto[m.end():]
        if nome in texto:
            extra.append(nome)
    return texto, extra


def achados(texto: str, executivo: bool = False) -> dict[str, dict[str, int]]:
    """Termos proibidos em `texto`: {"estrangeirismo": {termo: n}, "jargao": {termo: n}} (só os grupos com achado)."""
    texto, _ = _sem_nome_proprio(texto)
    out: dict[str, dict[str, int]] = {}
    for grupo, padroes in (("estrangeirismo", _EST), ("jargao", _JAR if executivo else {})):
        cont: dict[str, int] = {}
        for rx in padroes.values():
            for m in rx.findall(texto):
                cont[m] = cont.get(m, 0) + 1
        if cont:
            out[grupo] = dict(sorted(cont.items(), key=lambda kv: (-kv[1], kv[0].lower())))
    return out


def sugestao(termo: str, executivo: bool = False) -> str:
    """Como escrever `termo` (achado de `achados`) em português."""
    for p, rx in (*_EST.items(), *(_JAR.items() if executivo else ())):
        if rx.fullmatch(termo) or rx.search(termo):
            return {**ESTRANGEIRISMOS, **JARGAO_EXECUTIVO}[p]
    return ""
