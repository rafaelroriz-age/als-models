"""Texto do relatório das saídas (src/serving/relatorio.py): formatação pt-BR e a narrativa em linguagem de negócio
(Em resumo, Como chegamos aqui, Cuidados de leitura), a partir dos `fatos` calculados em `relatorio.resumo`."""
from __future__ import annotations

import numpy as np
import pandas as pd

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


_DESCR = {"ingenuo_sazonal": "repete o mesmo mês do ano anterior", "media_movel_3": "média dos últimos 3 meses",
          "media_movel_12": "média dos últimos 12 meses", "theta": "Theta (tendência amortecida + sazonalidade)",
          "tsb": "TSB (consumo intermitente)", "lgbm": "LightGBM global (aprende com todas as séries ao mesmo tempo)"}


def _tendencia(f: dict) -> float:
    """Variação dos últimos 12 meses realizados contra os 12 anteriores (NaN sem 24 meses de histórico)."""
    a, b = f.get("real_12m"), f.get("real_12m_ant")
    return np.nan if _vazio(a) or _vazio(b) or not b else a / b - 1


def _faixa(a, b) -> str:
    return f"{_mil(a)} a {_mil(b)}"


def como_ler(f: dict) -> list[str]:
    """Caixa "Como ler" (T57, doc 21): 5 linhas para quem não é de dados, cada número com uma comparação ao lado."""
    if f.get("n_3m") and not _vazio(f.get("aa_3m")) and f["aa_3m"]:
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
        pot = "O potencial não veio nesta execução, então o % Achieved fica vazio."
    n_cli = f.get("n_clientes")
    if f.get("alertas") is not None and n_cli:
        ale = f"Neste corte: {_n(f['alertas'])} clientes em alerta de {_n(n_cli)} clientes com previsão ({_pct(f['alertas'] / n_cli, 1)})."
    else:
        ale = "Sem alertas calculados nesta execução."
    if f.get("share_sem_segmento") is not None:
        seg = (f"Pesa {_pct(f['share_sem_segmento'], 1)} da previsão, contra a meta de no máximo 5%; "
               "corrige-se no cadastro, não no modelo.")
    else:
        seg = "Sem previsão por segmento nesta execução."
    if f.get("rc_clientes"):
        cli = (f"{_n(f['rc_acao'])} de {_n(f['rc_clientes'])} clientes têm ação diferente de manter acompanhamento. "
               f"O laboratório aparece pelo código ({_n(f['rc_labs'])} laboratórios principais); nome e país vêm depois.")
    else:
        cli = "A tabela por cliente não veio nesta execução."
    return [
        f"**Previsão**: o número do meio (p50) é o mais provável e a **faixa** (p10 a p90) é onde o real deve cair. {prev}",
        f"**Potencial** é o que a frota comportaria; **% Achieved** é o consumo real dividido pelo potencial. {pot}",
        f"**Alerta**: queda de mais de 20% contra o mesmo mês do ano anterior. {ale}",
        f"**Sem segmento**: cliente sem segmento no cadastro comercial. {seg}",
        f"**Por cliente**: cada cliente traz uma **ação sugerida** e uma frase que explica o número. {cli}",
    ]


def frases_resumo(f: dict) -> list[str]:
    """As frases do 'Em resumo' (Markdown simples, sem tabela)."""
    s = []
    if f.get("n_3m"):
        txt = (f"**Próximos {f['n_3m']} meses ({_mes(f['ini_3m'])} a {_mes(f['fim_3m'])}): cerca de "
               f"{_mil(f['prev_3m'])} amostras** (cenário central), numa faixa provável de "
               f"{_faixa(f['prev_3m_p10'], f['prev_3m_p90'])}.")
        if _ingenuo(f):
            txt += " É o mesmo volume do mesmo período do ano anterior: o modelo desta versão repete o ano anterior."
            tend = _tendencia(f)
            if not _vazio(tend) and abs(tend) >= 0.03:
                txt += (f" Como os últimos 12 meses ficaram {_pct(tend, 1, True)} contra os 12 anteriores, a previsão "
                        f"tende a estar {'otimista' if tend < 0 else 'conservadora'}.")
        elif not _vazio(f.get("aa_3m")) and f["aa_3m"]:
            txt += f" No mesmo período do ano anterior foram {_mil(f['aa_3m'])} ({_pct(f['prev_3m'] / f['aa_3m'] - 1, 1, True)})."
        s.append(txt)
    if not _vazio(f.get("real_12m")):
        txt = f"**Últimos 12 meses: {_mil(f['real_12m'])} amostras realizadas**"
        if not _vazio(f.get("real_12m_ant")) and f["real_12m_ant"]:
            txt += f", {_pct(f['real_12m'] / f['real_12m_ant'] - 1, 1, True)} contra os 12 meses anteriores"
        txt += f"; o último mês fechado ({_mes(f['ultimo_mes'])}) teve {_mil(f['ultimo_real'])}, contra média de " \
               f"{_mil(f['media_6m'])} nos últimos 6 meses."
        s.append(txt)
    if not _vazio(f.get("pot_12m_pa")) and f.get("pot_12m_pa"):
        pa = f["real_12m_pa"] / f["pot_12m_pa"]
        txt = (f"**Potencial: a frota ativa comportaria {_mil(f['pot_12m_pa'])} amostras/ano; o realizado é "
               f"{_pct(pa)} disso (% Achieved)**, ou seja, cerca de {_mil(f.get('gap_total'))} amostras/ano não "
               f"capturadas nos clientes abaixo do benchmark.")
        if f.get("gap_segmentos_top3"):
            txt += " O espaço se concentra em " + ", ".join(f"{k} ({_pct(v)})" for k, v in f["gap_segmentos_top3"]) + "."
        s.append(txt)
    elif f.get("clientes_pa") is not None:
        s.append("**Potencial ainda não calculado nesta execução** (% Achieved vazio).")
    if f.get("alertas"):
        segs = ", ".join(f"{k} ({v})" for k, v in f.get("alerta_seg_top", {}).items())
        txt = (f"**{f['alertas']} clientes caíram mais de 20%** em {_mes(f['alerta_mes'])} contra o mesmo mês do ano "
               f"anterior, somando {_mil(f['alerta_perda'])} amostras a menos; mais frequentes em {segs}.")
        if f.get("alertas_sem_envio"):
            txt += (f" Outros {f['alertas_sem_envio']} clientes grandes não mandaram amostra no mês (`sem_envio`): "
                    "checar atraso ou cadastro antes de tratar como perda.")
        s.append(txt)
    elif f.get("alertas") == 0:
        s.append("Nenhum cliente com queda acima de 20% no último mês fechado.")
    s += confiabilidade(f)
    s.append(f"Validação do contrato das saídas (G4): **{'aprovada' if f['g4_ok'] else 'REPROVADA'}** "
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
               "Zoho. Cliente sem segmento no Zoho aparece como `sem_segmento`.")
    if _ingenuo(f):
        out.append(f"**Previsão (modelo `{f.get('modelo', '—')}`):** para cada cliente, equipamento e segmento, o "
                   "cenário central de cada mês é o realizado do mesmo mês do ano anterior; a faixa provável (p10 a "
                   "p90) vem de quanto essa entidade variou de um ano para o outro. É a régua mínima: o modelo do "
                   "backtest (notebook als_52) só entra se errar menos que ela.")
    else:
        por = "; ".join(f"{k}: {_DESCR.get(v, v)}" for k, v in
                        (x.split("=") for x in str(f.get("modelo", "")).split(",") if "=" in x))
        out.append(f"**Previsão:** em cada nível, o modelo que errou menos no backtest (cortes passados comparados com o "
                   f"que aconteceu) sem aumentar o viés. {por}. A faixa p10–p90 foi calibrada no backtest para "
                   "conter o realizado em 80% dos casos.")
    out.append("**Potencial (KPI 1 Potencial):** quantas amostras a frota ativa (equipamentos com coleta nos últimos "
               "12 meses) faria se cada cliente amostrasse como os 25% melhores clientes parecidos (mesmo segmento, "
               "família de equipamento e porte de frota). A faixa vem da reamostragem desses clientes parecidos. "
               "**% Achieved** = realizado dos últimos 12 meses ÷ potencial anual (decisão D6).")
    out.append("**Alertas:** `queda` = cliente com coleta no último mês fechado mais de 20% abaixo do mesmo mês do ano "
               "anterior (RN-05); `sem_envio` = cliente que mandou 0 ou 1 amostra no mês. Só clientes com base de pelo "
               "menos 50 amostras, para tirar o ruído dos pequenos.")
    return out


def cuidados(f: dict) -> list[str]:
    """Limitações que o leitor precisa ter em mente, calculadas a partir das saídas."""
    c = []
    if f.get("share_sem_segmento", 0) >= 0.10:
        c.append(f"**{_pct(f['share_sem_segmento'])} da previsão está em `sem_segmento`** (clientes sem segmento no "
                 "Zoho). Os números por segmento subestimam os segmentos reais; completar o cadastro no Zoho melhora "
                 "a leitura e o benchmark de potencial.")
    tend = _tendencia(f)
    if _ingenuo(f) and not _vazio(tend) and abs(tend) >= 0.03:
        c.append(f"**A previsão não acompanha a tendência:** o realizado dos últimos 12 meses ficou {_pct(tend, 1, True)} "
                 "contra os 12 anteriores, mas o modelo desta versão repete o ano anterior. O modelo do backtest (T15) "
                 "precisa capturar essa tendência para ser adotado.")
    if not _vazio(f.get("faixa_media")) and f["faixa_media"] >= 0.2:
        c.append(f"**A faixa provável é larga (±{_pct(f['faixa_media'])} do cenário central, em média).** Use o cenário "
                 "central para planejar e a faixa como alerta de risco.")
    fr = f.get("fracao_ultimo")
    if not _vazio(fr) and 0 < fr < 0.98:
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
            c.append("**Potencial vazio:** esta execução não calculou o potencial; % Achieved e não capturado ficam em branco.")
        else:
            c.append("**Potencial é referência, não meta:** é o ritmo dos 25% melhores clientes parecidos. Cliente "
                     "acima de 100% já amostra mais que o benchmark. O critério (quantil 75%) ainda será validado "
                     "com o negócio.")
    if f.get("alerta_zero"):
        c.append(f"**{f['alerta_zero']} alertas de queda têm mês atual com 0–1 amostra**: pode ser atraso de envio ou "
                 "troca de cadastro, não necessariamente perda do cliente.")
    fora = "previsão de vendas/faturamento (KPI 2) e churn de compartimento (depende de horímetro)"
    if not f.get("venc"):
        fora = "métricas de backtest (rodar o notebook als_52), " + fora
    c.append(f"**Fora desta versão:** {fora}.")
    return c


def confiabilidade(f: dict) -> list[str]:
    """Quão confiável é a previsão: erro do modelo adotado no backtest e das previsões dos meses anteriores."""
    s = []
    for v in f.get("venc", []):
        txt = (f"**Confiabilidade ({v['nivel']}):** no backtest, `{v['modelo']}` errou {_pct(v['wape_medio'], 1)} "
               "(WAPE médio de 1 a 6 meses à frente)")
        if v.get("wape_baseline") and v["modelo"] != v.get("baseline"):
            txt += f", contra {_pct(v['wape_baseline'], 1)} da régua `{v['baseline']}`"
        s.append(txt + ".")
    if not _vazio(f.get("cob_min")):
        s.append(f"**Faixa p10–p90 calibrada:** cobriu o realizado em {_pct(f['cob_min'])} a {_pct(f['cob_max'])} dos "
                 "casos no backtest (alvo 80%).")
    for e in f.get("erro_snap", []):
        s.append(f"**Como acertamos:** a previsão feita em {_mes(e['corte'])} para {_mes(e.get('mes', e['corte']))} errou "
                 f"{_pct(e['wape'], 1)} no nível {e['nivel']} (viés {_pct(e['bias_pct'], 1, True)}).")
    return s
