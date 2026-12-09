"""Texto do relatório das saídas (src/serving/relatorio.py): formatação pt-BR e a narrativa em linguagem de negócio
(Em resumo, Como chegamos aqui, Cuidados de leitura), a partir dos `fatos` calculados em `relatorio.resumo`.
T136: português claro, com os rótulos do glossário único (`glossario`); as siglas do técnico (p10/p50/p90, WAPE, G4,
G5) são explicadas na primeira vez."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.serving import glossario

MESES_PREV = 6
TOP = 10
_MES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


# ---------------------------------------------------------------- formatação pt-BR
def _vazio(v) -> bool:
    try:
        return v is None or bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _n(v, casas: int = 0) -> str:
    """Número pt-BR: 12.345 / 1,5."""
    if _vazio(v):
        return "—"
    s = f"{float(v):,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _mil(v) -> str:
    """Quantidade grande em 'mil' ou 'mi' (texto corrido)."""
    if _vazio(v):
        return "—"
    v = float(v)
    if abs(v) >= 1e6:
        return f"{_n(v / 1e6, 2)} mi"
    if abs(v) >= 1e4:
        return f"{_n(v / 1e3, 1)} mil"
    return _n(v)


def _pct(v, casas: int = 0, sinal: bool = False) -> str:
    if _vazio(v):
        return "—"
    s = _n(100 * float(v), casas) + "%"
    return ("+" + s) if sinal and float(v) > 0 else s


def _mes(d) -> str:
    d = pd.Timestamp(d)
    return f"{_MES[d.month - 1]}/{d.year % 100:02d}"


def _fmt(v) -> str:
    if _vazio(v):
        return "—"
    if isinstance(v, (float, np.floating)):
        return _n(v) if abs(v) >= 100 or float(v).is_integer() else _n(v, 1)
    if isinstance(v, pd.Timestamp):
        return _mes(v)
    return str(v)


def _md(df: pd.DataFrame) -> str:
    """Tabela Markdown sem depender de `tabulate` (pode não existir no Fabric)."""
    if df is None or df.empty:
        return "_(vazio)_"
    cab = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    lin = ["| " + " | ".join(_fmt(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join([cab, sep, *lin])


# ---------------------------------------------------------------- narrativa
def _modelos(f: dict) -> list[str]:
    """Nomes dos modelos em `versao_modelo` ('ingenuo_sazonal_dev' ou 'cliente=lgbm,segmento=theta')."""
    rot = str(f.get("modelo", ""))
    return [x.split("=")[-1] for x in rot.split(",") if x]


def _ingenuo(f: dict) -> bool:
    """Previsão = mesmo mês do ano anterior em todos os níveis (comparar com o ano anterior não informa nada)."""
    ms = _modelos(f)
    return bool(ms) and all(m.startswith("ingenuo") for m in ms)


def _modelo_total(modelo) -> str:
    """Modelo que forma o total do relatório (soma dos segmentos): o do nível `total` ou `segmento` em
    'cliente=lgbm,segmento=media_movel_12'; sem rótulo por nível, o próprio nome."""
    rot = str(modelo or "").split("+")[0]
    d = dict(x.split("=", 1) for x in rot.split(",") if "=" in x)
    return d.get("total") or d.get("segmento") or ("" if d else rot)


def sem_sazonalidade(modelo) -> bool:
    """T107: o total vem de um modelo plano (média móvel ou ingênuo não sazonal): comparar a previsão com o mesmo
    período do ano anterior mede a sazonalidade do ano passado, não crescimento."""
    m = _modelo_total(modelo)
    return m.startswith("media_movel") or (m.startswith("ingenuo") and "sazonal" not in m)


def _ritmo(f: dict) -> bool:
    """Comparar a previsão com o ritmo recente (modelo sem sazonalidade e ritmo calculado)."""
    return bool(f.get("sem_sazonalidade") and f.get("n_3m") and not _vazio(f.get("ritmo_3m")) and f["ritmo_3m"])


def nota_sem_sazonalidade(f: dict) -> str:
    """Nota da tabela mensal (seção 3) quando a previsão não tem sazonalidade."""
    if not f.get("sem_sazonalidade"):
        return ""
    return (f"Previsão sem sazonalidade: o modelo do total ({glossario.modelo(_modelo_total(f.get('modelo')))}) prevê "
            "o mesmo volume todo mês. A coluna do mesmo mês do ano anterior mostra a sazonalidade do ano passado; a "
            "variação não é crescimento esperado. Compare a previsão com o ritmo recente (média dos últimos 12 meses "
            "fechados).")


def nota_churn(f: dict | None = None) -> str:
    """T151: como ler as colunas de clientes perdidos e em risco alto da tabela de segmentos. Com os totais em `f`
    (técnico) a nota os cita; sem eles (executivo, cujos números mudam com os filtros) fica só a regra."""
    f = f or {}
    com = "churn_perdidos" in f
    tot = (f" ({_n(f['churn_perdidos'])} clientes, {_n(f['churn_perdidas'])} amostras por ano perdidas)" if com else "")
    risco = f" ({_n(f['churn_risco_alto'])} clientes ainda ativos)" if com else ""
    txt = (f"{glossario.CLIENTES_PERDIDOS.capitalize()}: classe parado, sem amostra há mais de 6 meses{tot}. "
           f"{glossario.EM_RISCO_ALTO.capitalize()}: chance de 50% ou mais de parar de enviar amostra em 3 meses{risco}. "
           f"{glossario.PERDIDAS_ANO.capitalize()}: realizado dos 12 meses anteriores aos últimos 12, dos clientes "
           f"perdidos; {glossario.PCT_SEGMENTO}: essas amostras ÷ o realizado desses mesmos 12 meses no segmento.")
    fora = []
    if not com or f.get("churn_sem_envio"):
        n = f" ({_n(f['churn_sem_envio'])})" if com else ""
        fora.append(f"{glossario.SEM_PRIMEIRO_ENVIO}{n}, que comprou e nunca enviou e é início de relacionamento")
    if not com or f.get("churn_sazonal"):
        n = f" ({_n(f['churn_sazonal'])})" if com else ""
        fora.append(f"{glossario.PAUSA_SAZONAL}{n}, que já parou nesta época em anos anteriores")
    return txt + " Não entram na contagem de perdidos, e têm coluna própria: " + "; ".join(fora) + "."


def nota_perda_progressiva(f: dict | None = None) -> str:
    """T152: como ler a seção de perda progressiva (família, equipamento e compartimento). Com os totais em `f`
    (técnico) cita os números; sem eles (executivo, que muda com o filtro de segmento) fica só a regra."""
    f = f or {}
    com = "pp_equip" in f
    txt = (f"{glossario.PERDA_PROGRESSIVA.capitalize()}: o cliente primeiro deixa de coletar alguns compartimentos, "
           "depois para equipamentos inteiros e por fim para de enviar. ")
    if com:
        txt += (f"Nesta rodada: {_n(f['pp_equip_corte'])} {glossario.EQUIP_CORTE} ({_n(f['pp_comp_cortados'])} "
                f"{glossario.COMP_CORTADOS}), {_n(f['pp_equip_parados'])} {glossario.EQUIP_PARADOS} de clientes que "
                f"ainda enviam, {_n(f['pp_cli_reduzindo'])} {glossario.CLIENTES_REDUZINDO} e "
                f"{_n(f['pp_cli_parados'])} clientes parados, em {_n(f['pp_equip'])} equipamentos; "
                f"{glossario.ADERENCIA} de {_pct(f['pp_aderencia'], 1)}. ")
    txt += (f"{glossario.ADERENCIA.capitalize()} = compartimentos coletados nos últimos 12 meses ÷ compartimentos "
            "cadastrados. Um compartimento só conta como cortado depois da janela de silêncio da família do "
            "equipamento (12 meses menos os meses de uso por ano da Calculadora de amostras, mais 3) ou, sem essa "
            f"informação, de 6 meses; cliente {glossario.PAUSA_SAZONAL} e compartimento nunca coletado ficam fora.")
    if com and f.get("pp_janela_familia", 0) < 0.5:
        txt += (f" A janela da família vale para {_pct(f.get('pp_janela_familia', 0), 0)} dos compartimentos: a "
                "ligação da família do S360 com a Calculadora ainda está pendente, e o resto usa 6 meses.")
    if com and f.get("pp_base") == "proxy":
        txt += (" Base aproximada: sem o cadastro de compartimentos, o cadastrado é o máximo coletado num mês em 36 "
                "meses, e família e tipo de compartimento ficam sem informação.")
    return txt


def _alerta_conf(f: dict) -> int:
    return int(f.get("alerta_confirmar") or 1)


def _incompletos(f: dict) -> str:
    """'nov/26 (~58% lançado)' para os meses do fim ainda chegando."""
    return ", ".join(f"{_mes(m['mes'])} (~{_pct(m['fracao'])} lançado)" for m in f.get("meses_incompletos") or [])


_DESCR = {"lgbm": f"{glossario.MODELO_ML} (aprende com todas as séries ao mesmo tempo)"}   # demais: glossario.modelo


def _tendencia(f: dict) -> float:
    """Variação dos últimos 12 meses realizados contra os 12 anteriores (NaN sem 24 meses de histórico)."""
    a, b = f.get("real_12m"), f.get("real_12m_ant")
    return np.nan if _vazio(a) or _vazio(b) or not b else a / b - 1


def _faixa(a, b) -> str:
    return f"{_mil(a)} a {_mil(b)}"


def como_ler(f: dict) -> list[str]:
    """Caixa "Como ler" (T57, doc 21): 5 linhas para quem não é de dados, cada número com uma comparação ao lado."""
    if _ritmo(f):
        prev = (f"Próximos {f['n_3m']} meses: {_mil(f['prev_3m'])} amostras, contra {_mil(f['ritmo_3m'])} no ritmo "
                f"recente, a média dos 12 meses fechados até {_mes(f['fim_12m'])} vezes {f['n_3m']} "
                f"({_pct(f['prev_3m'] / f['ritmo_3m'] - 1, 1, True)}).")
    elif f.get("n_3m") and not _vazio(f.get("aa_3m")) and f["aa_3m"]:
        prev = (f"Próximos {f['n_3m']} meses: {_mil(f['prev_3m'])} amostras, contra {_mil(f['aa_3m'])} no mesmo "
                f"período do ano anterior ({_pct(f['prev_3m'] / f['aa_3m'] - 1, 1, True)}).")
    elif f.get("n_3m"):
        prev = f"Próximos {f['n_3m']} meses: {_mil(f['prev_3m'])} amostras, faixa de {_faixa(f['prev_3m_p10'], f['prev_3m_p90'])}."
    else:
        prev = "Sem previsão nesta execução."
    if not _vazio(f.get("pot_12m_pa")) and f.get("pot_12m_pa"):
        pot = (f"Nos últimos 12 meses foram {_mil(f['real_12m_pa'])} amostras de {_mil(f['pot_12m_pa'])} possíveis "
               f"({_pct(f['real_12m_pa'] / f['pot_12m_pa'])}).")
    else:
        pot = f"O potencial não veio nesta execução, então o {glossario.PCT_POTENCIAL} fica vazio."
    n_cli = f.get("n_clientes")
    if f.get("alertas") is not None and n_cli:
        quando = f"Em {_mes(f['alerta_mes'])}" if f.get("alerta_mes") is not None else "Neste corte"
        ale = (f"{quando}: {_n(f['alertas'])} clientes em alerta de {_n(n_cli)} clientes com previsão "
               f"({_pct(f['alertas'] / n_cli, 1)}).")
    else:
        ale = "Sem alertas calculados nesta execução."
    if f.get("share_sem_segmento") is not None:
        seg = (f"Pesa {_pct(f['share_sem_segmento'], 1)} da previsão, contra a meta de no máximo 5%; "
               "corrige-se no cadastro, não no modelo.")
    else:
        seg = "Sem previsão por segmento nesta execução."
    if f.get("rc_clientes"):
        risco = (f", dos quais {_n(f['rc_risco_alto'])} com risco alto de parar (probabilidade de 50% ou mais em 3 meses)"
                 if f.get("rc_risco_alto") is not None else "")
        cli = (f"{_n(f['rc_acao'])} de {_n(f['rc_clientes'])} clientes pedem ação{risco}; outros "
               f"{_n(f.get('rc_inativos', 0))} estão inativos (sem amostra em 12 meses, fora da lista de contato) e "
               f"{_n(f.get('rc_parados', 0))} parados há mais de 6 meses (revisar cadastro). "
               f"O laboratório aparece pelo código ({_n(f['rc_labs'])} laboratórios principais); nome e país vêm depois.")
    else:
        cli = "A tabela por cliente não veio nesta execução."
    return [
        f"**Previsão**: o cenário provável (p50) é o número do meio; a **{glossario.FAIXA}** vai do cenário baixo (p10) "
        f"ao alto (p90) e é onde o real deve cair. {prev}",
        f"**Potencial** é o que a frota comportaria; **{glossario.PCT_POTENCIAL}** é o consumo real dividido pelo "
        f"potencial. {pot}",
        "**Alerta**: queda de mais de 20% contra o mesmo mês do ano anterior"
        + (f", por {_alerta_conf(f)} meses seguidos" if _alerta_conf(f) > 1 else "") + f". {ale}",
        f"**Sem segmento**: cliente sem segmento no cadastro comercial. {seg}",
        f"**Por cliente**: cada cliente traz uma **ação sugerida** e uma frase que explica o número. {cli}",
    ]


def frases_resumo(f: dict) -> list[str]:
    """As frases do 'Em resumo' (Markdown simples, sem tabela)."""
    s = []
    if f.get("n_3m"):
        txt = (f"**Próximos {f['n_3m']} meses ({_mes(f['ini_3m'])} a {_mes(f['fim_3m'])}): cerca de "
               f"{_mil(f['prev_3m'])} amostras** (cenário provável), numa faixa provável de "
               f"{_faixa(f['prev_3m_p10'], f['prev_3m_p90'])}.")
        if _ingenuo(f):
            txt += " É o mesmo volume do mesmo período do ano anterior: o modelo desta versão repete o ano anterior."
            tend = _tendencia(f)
            if not _vazio(tend) and abs(tend) >= 0.03:
                txt += (f" Como os últimos 12 meses ficaram {_pct(tend, 1, True)} contra os 12 anteriores, a previsão "
                        f"tende a estar {'otimista' if tend < 0 else 'conservadora'}.")
        elif _ritmo(f):
            txt += (f" Fica {_pct(f['prev_3m'] / f['ritmo_3m'] - 1, 1, True)} contra o ritmo recente "
                    f"({_mil(f['ritmo_3m'])}: média mensal de {_mes(f['ini_12m'])} a {_mes(f['fim_12m'])} vezes "
                    f"{f['n_3m']}). O modelo do total não tem sazonalidade; a comparação mês a mês está na seção 3.")
        elif not _vazio(f.get("aa_3m")) and f["aa_3m"]:
            txt += f" No mesmo período do ano anterior foram {_mil(f['aa_3m'])} ({_pct(f['prev_3m'] / f['aa_3m'] - 1, 1, True)})."
        s.append(txt)
    if not _vazio(f.get("real_12m")):
        per = f" ({_mes(f['ini_12m'])} a {_mes(f['fim_12m'])})" if f.get("ini_12m") is not None else ""
        txt = f"**Últimos 12 meses fechados{per}: {_mil(f['real_12m'])} amostras realizadas**"
        if not _vazio(f.get("real_12m_ant")) and f["real_12m_ant"]:
            txt += f", {_pct(f['real_12m'] / f['real_12m_ant'] - 1, 1, True)} contra os 12 meses anteriores"
        txt += f"; o último mês fechado ({_mes(f['ultimo_mes'])}) teve {_mil(f['ultimo_real'])}, contra média de " \
               f"{_mil(f['media_6m'])} nos 6 meses até ele."
        if f.get("meses_incompletos"):
            txt += f" {_incompletos(f)}: mês incompleto, fora dessas contas."
        s.append(txt)
    if not _vazio(f.get("pot_12m_pa")) and f.get("pot_12m_pa"):
        pa = f["real_12m_pa"] / f["pot_12m_pa"]
        txt = (f"**Potencial: a frota ativa comportaria {_mil(f['pot_12m_pa'])} amostras/ano; o realizado é "
               f"{_pct(pa)} disso ({glossario.PCT_POTENCIAL})**. É um valor líquido: clientes acima do potencial "
               f"compensam os abaixo. Só nos clientes abaixo da {glossario.REFERENCIA}, o {glossario.NAO_CAPTURADO} é de "
               f"{_mil(f.get('gap_total'))} amostras/ano (soma, cliente a cliente, de potencial − realizado).")
        if f.get("gap_segmentos_top3"):
            txt += " Ele se concentra em " + ", ".join(f"{glossario.segmento(k)} ({_pct(v)})"
                                                       for k, v in f["gap_segmentos_top3"]) + "."
        s.append(txt)
    elif f.get("clientes_pa") is not None:
        s.append(f"**Potencial ainda não calculado nesta execução** ({glossario.PCT_POTENCIAL} vazio).")
    if f.get("alertas"):
        segs = ", ".join(f"{k} ({v})" for k, v in f.get("alerta_seg_top", {}).items())
        k, m = _alerta_conf(f), pd.Timestamp(f["alerta_mes"])
        conf = (f" e também nos {k - 1} meses anteriores ({k} meses seguidos, de "
                f"{_mes(m - pd.DateOffset(months=k - 1))} a {_mes(m)})" if k > 1 else "")
        txt = (f"**{f['alertas']} clientes caíram mais de 20%** em {_mes(m)} contra o mesmo mês do ano anterior"
               f"{conf}, somando {_mil(f['alerta_perda'])} amostras a menos em {_mes(m)}; mais frequentes em {segs}.")
        if f.get("alertas_sem_envio"):
            txt += (f" Outros {f['alertas_sem_envio']} clientes grandes não mandaram amostra em {_mes(m)} "
                    "(alerta \"sem envio\"): checar atraso ou cadastro antes de tratar como perda.")
        s.append(txt)
    elif f.get("alertas") == 0:
        s.append("Nenhum cliente com queda acima de 20% "
                 + (f"em {_mes(f['alerta_mes'])}." if f.get("alerta_mes") is not None else "no último mês fechado."))
    s += confiabilidade(f)
    s.append(f"Validação do formato das saídas (G4: colunas, tipos e chaves): "
             f"**{'aprovada' if f['g4_ok'] else 'REPROVADA'}** "
             f"({f['g4_total'] - f['g4_falhas']}/{f['g4_total']} checagens).")
    return s


def como_chegamos(f: dict) -> list[str]:
    e = f.get("entidades", {})
    out = []
    if f.get("hist_ini") is not None:
        out.append(f"**Dados:** {_mil(f['amostras_hist'])} amostras de {_mes(f['hist_ini'])} a {_mes(f['hist_fim'])}, "
                   f"de {_n(e.get('cliente'))} clientes e {_n(e.get('equipamento'))} equipamentos em "
                   f"{_n(e.get('segmento'))} segmentos. Fonte: S360 (amostras, equipamentos) e Zoho (cliente e "
                   "segmento), lidos sem alterar nada no lakehouse. Ficam de fora amostras excluídas, avulsas (sem "
                   "equipamento cadastrado) e datas implausíveis.")
    out.append("**Cliente:** clientes do S360 com o mesmo CNPJ raiz no Zoho viram um cliente só; o segmento vem do "
               f"Zoho. Cliente sem segmento no Zoho aparece como \"{glossario.SEM_SEGMENTO}\".")
    if _ingenuo(f):
        out.append(f"**Previsão ({glossario.modelo(f.get('modelo', '—'))}):** para cada cliente, equipamento e "
                   "segmento, o cenário provável de cada mês é o realizado do mesmo mês do ano anterior; a faixa "
                   "provável vem de quanto ele variou de um ano para o outro. É a régua mínima: outro modelo só entra "
                   f"se errar menos que ela no {glossario.TESTE_PASSADO} (notebook als_52).")
    else:
        por = "; ".join(f"{k}: {_DESCR.get(v) or glossario.modelo(v)}" for k, v in
                        (x.split("=") for x in str(f.get("modelo", "")).split(",") if "=" in x))
        out.append(f"**Previsão:** em cada nível, o modelo que errou menos no {glossario.TESTE_PASSADO} (prever meses "
                   f"passados e comparar com o que aconteceu) sem aumentar o viés. {por}. A faixa provável foi ajustada "
                   "nesse teste para conter o realizado em 80% dos casos.")
    out.append("**Potencial (KPI 1 Potencial):** quantas amostras a frota ativa (equipamentos com coleta nos últimos "
               "12 meses) faria se cada cliente amostrasse como os 25% melhores clientes parecidos (mesmo segmento, "
               "família de equipamento e porte de frota). A faixa vem da reamostragem desses clientes parecidos. "
               f"**{glossario.PCT_POTENCIAL}** = realizado dos últimos 12 meses ÷ potencial anual (decisão D6).")
    mes = _mes(f["alerta_mes"]) if f.get("alerta_mes") is not None else "o último mês fechado"
    k = _alerta_conf(f)
    conf = (f" e também nos {k - 1} meses anteriores ({k} meses seguidos; a confirmação corta os falsos positivos "
            "de um mês só)" if k > 1 else "")
    out.append(f"**Alertas:** **queda** = cliente com coleta em {mes} mais de 20% abaixo do mesmo mês do ano "
               f"anterior (regra de negócio RN-05){conf}; **sem envio** = cliente que mandou 0 ou 1 amostra em {mes}. "
               "Só clientes com "
               "base de pelo menos 50 amostras, para tirar o ruído dos pequenos. **Borda:** alerta só se a queda passa de "
               "20,0% (20,0% exatos não alertam); a regra roda na série completada pela defasagem de lançamento, e a "
               "queda mostrada é a do realizado observado, então um cliente com −20,6% observado pode ficar fora se, "
               "completado o mês, a queda ficar em 20% ou menos. A queda é mostrada com 1 decimal, sem arredondar a regra.")
    return out


def aviso_sazonal(f: dict) -> str | None:
    """T125: como o T120 do vendas, avisa quando os primeiros meses previstos caem em meses que no ano anterior se
    afastaram ≥ 15% da média dos 12 meses maduros e a previsão não repete esse desvio (`f["sazonal"]`, calculado por
    `avisos.meses_fora_do_padrao`). None sem desvio."""
    saz = f.get("sazonal")
    if not saz:
        return None
    partes = [f"{_mes(m['mes_aa'])} teve {_mil(m['real_aa'])} amostras ({_pct(m['desvio'], 0, True)} sobre a média), "
              f"contra {_mil(m['prev'])} previstas para {_mes(m['mes'])}" for m in saz["meses"]]
    return (f"**Sazonalidade:** a previsão não repete o padrão do ano: {'; '.join(partes)}. A média dos 12 meses "
            f"fechados é {_mil(saz['media'])}; nesses meses o realizado tende a ficar {saz['lado']} da previsão.")


def frase_recorrente(f: dict) -> str | None:
    """T125: "recorrente" no consumo é a classe do S360; no faturamento é a do Forecast 27 (outro universo)."""
    n = f.get("n_recorrente")
    if n is None:
        return None
    return (f"**\"Recorrente\" aqui é a classe do S360:** {_n(n)} clientes mandaram amostra em pelo menos 6 dos "
            "últimos 12 meses, a última nos últimos 90 dias. No relatório de vendas, \"recorrente\" é a classe da "
            f"{glossario.PLANILHA_NOME}, com a mesma regra sobre o faturamento do Protheus e outro universo de "
            "clientes: os dois números não se comparam.")


def cuidados(f: dict) -> list[str]:
    """Limitações que o leitor precisa ter em mente, calculadas a partir das saídas."""
    c = []
    if f.get("share_sem_segmento", 0) >= 0.10:
        c.append(f"**{_pct(f['share_sem_segmento'])} da previsão está em \"{glossario.SEM_SEGMENTO}\"** (clientes sem "
                 "segmento no Zoho). Os números por segmento subestimam os segmentos reais; completar o cadastro no "
                 f"Zoho melhora a leitura e a {glossario.REFERENCIA} de potencial.")
    tend = _tendencia(f)
    if _ingenuo(f) and not _vazio(tend) and abs(tend) >= 0.03:
        c.append(f"**A previsão não acompanha a tendência:** o realizado dos últimos 12 meses ficou {_pct(tend, 1, True)} "
                 "contra os 12 anteriores, mas o modelo desta versão repete o ano anterior. Um modelo novo só é "
                 f"adotado se captar essa tendência no {glossario.TESTE_PASSADO}.")
    if f.get("sem_sazonalidade"):
        txt = (f"**Previsão sem sazonalidade:** o modelo do total ({glossario.modelo(_modelo_total(f.get('modelo')))}) "
               "prevê o mesmo volume todo mês, por isso o resumo compara a previsão com o ritmo recente (média dos 12 "
               "meses fechados), não com o ano anterior.")
        if not _vazio(f.get("var_aa_min")) and not _vazio(f.get("var_aa_max")):
            txt += (f" Na seção 3, a variação contra o mesmo mês do ano anterior vai de {_pct(f['var_aa_min'], 1, True)} "
                    f"a {_pct(f['var_aa_max'], 1, True)} só porque a previsão é plana e o ano passado não foi.")
        c.append(txt)
    saz = aviso_sazonal(f)
    if saz:
        c.append(saz)
    if not _vazio(f.get("faixa_media")) and f["faixa_media"] >= 0.2:
        c.append(f"**A faixa provável é larga (±{_pct(f['faixa_media'])} do cenário provável, em média).** Use o "
                 "cenário provável para planejar e a faixa como alerta de risco.")
    fr = f.get("fracao_ultimo")
    inc = f.get("meses_incompletos") or []
    if inc:
        for m in inc:
            txt = (f"**{_mes(m['mes'])} ainda está chegando:** pela defasagem medida, só ~{_pct(m['fracao'])} das "
                   "amostras dele estavam lançadas nesta data; ")
            if m.get("acima_teto"):      # T121: a conta direta passa do teto de sanidade, sem número final
                quando = (f"aguardar a leitura de ~{pd.Timestamp(m['conferir']):%d/%m}, quando a curva espera 85% "
                          "lançado" if m.get("conferir") is not None else "aguardar as próximas leituras")
                txt += ("a conta direta pela curva passa do teto de sanidade (mesmo mês do ano anterior ajustado pela "
                        "tendência dos últimos meses fechados, mais 20%), então ainda não há um número final: o mês "
                        f"deve fechar na faixa de {_mil(m['real'])} (já lançado) a {_mil(m['teto'])}; {quando}. ")
            else:
                txt += f"o número final deve ficar perto de {_mil(m['final'])}. "
            c.append(txt + "Ele fica fora dos 12 meses, do último mês fechado e do ritmo recente.")
        al = f.get("alerta_mes")
        m = next((x for x in inc if al is not None and pd.Timestamp(x["mes"]) == pd.Timestamp(al)), None)
        if m and f.get("alertas"):
            c.append(f"**Os alertas são de {_mes(m['mes'])}, mês ainda incompleto** (~{_pct(m['fracao'])} lançado): "
                     "parte das quedas pode ser só lançamento atrasado.")
    elif not _vazio(fr) and 0 < fr < 0.98:
        c.append(f"**O último mês fechado ({_mes(f['ultimo_mes'])}) ainda está chegando:** pela defasagem medida, só "
                 f"~{_pct(fr)} das amostras dele já estavam lançadas nesta data; o número final deve ficar perto de "
                 f"{_mil(f['ultimo_real'] / fr)}.")
    elif f.get("ultimo_real") and not _vazio(f.get("media_6m")) and f["ultimo_real"] < 0.92 * f["media_6m"]:
        c.append(f"**O último mês fechado ({_mes(f['ultimo_mes'])}) está {_pct(1 - f['ultimo_real'] / f['media_6m'])} "
                 "abaixo da média dos 6 meses anteriores.** Parte pode ser lançamento tardio de amostras; confirme "
                 "antes de tratar como queda real.")
    pend = f.get("erro_snap_pendente")
    if pend:
        c.append(f"**O acerto da previsão de {_mes(pend['mes'])} sai na próxima rodada:** só ~{_pct(pend['fracao'])} "
                 "do mês estava lançado nesta data, e comparar a previsão com o mês incompleto exageraria o erro e o viés.")
    retro = f.get("erro_snap_retro")
    if retro:
        c.append(f"**A previsão de {_mes(retro['mes'])} foi gerada em {pd.Timestamp(retro['gerado_em']):%d/%m/%Y}, "
                 f"depois do corte de {pd.Timestamp(retro['corte']):%d/%m/%Y}** (carga atrasada). Ela não entra em "
                 "\"Como acertamos\": não é a previsão que a gestão tinha no início do mês.")
    if f.get("clientes_com_pot") is not None:
        if f["clientes_com_pot"] == 0:
            c.append(f"**Potencial vazio:** esta execução não calculou o potencial; {glossario.PCT_POTENCIAL} e "
                     f"{glossario.NAO_CAPTURADO} ficam em branco.")
        else:
            txt = ("**Potencial é referência, não meta:** é o ritmo dos 25% melhores clientes parecidos. Cliente "
                   "acima de 100% já amostra mais que a referência. O critério dos 25% melhores ainda será validado "
                   "com o negócio.")
            acima = f.get("seg_acima_100") or []
            if acima:
                lst = ", ".join(f"{glossario.segmento(k)} ({_pct(v)})" for k, v in acima[:8]) + (
                    f" e mais {len(acima) - 8}" if len(acima) > 8 else "")
                txt += (f" Segmentos acima de 100%: {lst}. Neles a referência fica abaixo do que já se faz, o "
                        f"{glossario.NAO_CAPTURADO} conta 0 e o potencial deve ser lido com cautela.")
            c.append(txt)
    if f.get("alerta_zero"):
        c.append(f"**{f['alerta_zero']} alertas de queda têm mês atual com 0–1 amostra**: pode ser atraso de envio ou "
                 "troca de cadastro, não necessariamente perda do cliente.")
    rec = frase_recorrente(f)
    if rec:
        c.append(rec)
    fora = [x for x, falta in ((f"medidas do {glossario.TESTE_PASSADO} (rodar o notebook als_52)", not f.get("venc")),
                                ("previsão de vendas/faturamento (KPI 2)", not f.get("tem_vendas")),
                                ("compartimentos que deixam de ser amostrados (depende de horímetro)", True)) if falta]
    c.append(f"**Fora desta versão:** {', '.join(fora[:-1]) + ' e ' + fora[-1] if len(fora) > 1 else fora[0]}.")
    return c


def confiabilidade(f: dict) -> list[str]:
    """Quão confiável é a previsão: erro do modelo adotado no teste no passado e das previsões dos meses anteriores."""
    s = []
    for i, v in enumerate(f.get("venc", [])):
        txt = (f"**Confiabilidade ({v['nivel']}):** {_pct(v['wape_medio'], 1)} de erro no {glossario.TESTE_PASSADO}, "
               f"de 1 a 6 meses à frente ({glossario.modelo(v['modelo'])}")
        txt += f"; WAPE, {glossario.SIGLAS['WAPE']})" if i == 0 else "; WAPE)"
        if v.get("wape_baseline") and v["modelo"] != v.get("baseline"):
            txt += f", contra {_pct(v['wape_baseline'], 1)} da régua ({glossario.modelo(v['baseline'])})"
        s.append(txt + ".")
    s += f.get("explica_niveis") or []   # T135: candidato recusado (G3/viés), régua por nível, ingênuo sazonal
    if f.get("cob_frase"):
        s.append(f"**Faixa provável:** {f['cob_frase']}.")   # T128: medidas.frase_cobertura
    for e in f.get("erro_snap", []):
        s.append(f"**Como acertamos:** a previsão feita em {_mes(e['corte'])} para {_mes(e.get('mes', e['corte']))} errou "
                 f"{_pct(e['wape'], 1)} no nível {e['nivel']} (viés {_pct(e['bias_pct'], 1, True)}).")
    return s
