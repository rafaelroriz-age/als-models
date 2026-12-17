"""Contrato das saídas do projeto (T28): pré-consultas `v_als_*`, arquivos em `Files/als_oilmodel/saida/`,
colunas, tipos, chaves e validação ligada aos gates G4 (modelo → saída) e G5 (saída → consumo).

Regra da Fase 5b (docs_fabric/09 §0): nenhuma tabela permanente. Cada saída existe como (a) temp view Spark
`v_als_*` na sessão do notebook e (b) um parquet em `Files/als_oilmodel/saida/`, que o dashboard (a) e o
semântico (b, modo Import) consomem. Os nomes `fct_*` do doc 09 §1 são o alvo de produção (T36) e os `als_*`
do SQL da T20 são as entradas de cada consulta: ver o mapa em docs_fabric/10 §3.3.

Pandas puro, roda igual local e no Fabric. `validar(nome, df)` devolve `list[dict]` no formato dos gates
(`gate, checagem, alvo, ok, detalhe`).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from src.gates.checks import Resultado

PASTA_SAIDA = "Files/als_oilmodel/saida"
NIVEIS_CONSUMO = ("segmento", "cliente", "equipamento")
# T50 (doc 20 §4): de onde vem o segmento do cliente, na ordem de confiança (src/pipeline/segmento.py)
ORIGENS_SEGMENTO = ("zoho", "outro_campo_zoho", "planilha", "s360", "grupo", "inferido", "sem_segmento")
NIVEIS_VENDAS = ("total", "segmento", "cliente")
GRANULARIDADES = ("mes", "semana")
TIPOS_ALERTA = ("queda", "sem_envio", "churn")
PRIORIDADES = ("alta", "media", "baixa", "inativo", "manter")   # T113 (resumo_cliente.priorizar)
CLASSES_CLIENTE = ("recorrente", "nao_recorrente_ativo", "novo", "reativado", "churn", "zerado")
FAIXAS_RISCO = ("baixo", "medio", "alto")
COBERTURA_DECLARADA = 0.80      # intervalo p10–p90
TOLERANCIA_COBERTURA = 0.10     # G5: cobertura empírica dentro de ±10 pp da declarada


@dataclass(frozen=True)
class Coluna:
    nome: str
    tipo: str                    # str | int | float | date | bool
    anulavel: bool = False
    descricao: str = ""
    dominio: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Contrato:
    nome: str
    pre_consulta: str
    arquivo: str
    colunas: tuple[Coluna, ...]
    chave: tuple[str, ...]
    granularidade: str
    corte: str
    nao_negativas: tuple[str, ...] = ()
    # trios (p10, p50, p90) que precisam respeitar p10 <= p50 <= p90 (linhas com os três preenchidos)
    quantis: tuple[tuple[str, str, str], ...] = ()
    # colunas que só podem estar preenchidas em período passado (<) ou futuro (>=) da data de corte
    so_passado: tuple[str, ...] = ()
    so_futuro: tuple[str, ...] = ()
    coluna_periodo: str = "periodo"
    corte_unico: bool = True
    # coluna que particiona a gravação na Gold (replaceWhere, src/serving/gold.py) e que precisa ser única por arquivo
    coluna_particao: str = "data_corte"

    @property
    def caminho(self) -> str:
        return f"{PASTA_SAIDA}/{self.arquivo}"

    def nomes(self) -> list[str]:
        return [c.nome for c in self.colunas]


def _c(nome, tipo, anulavel=False, descricao="", dominio=None) -> Coluna:
    return Coluna(nome, tipo, anulavel, descricao, dominio)


_IDENT = (
    _c("nivel", "str", dominio=NIVEIS_CONSUMO, descricao="segmento | cliente | equipamento"),
    _c("entidade_id", "str", descricao="id no nível (raiz do CNPJ no cliente; id do equipamento)"),
    _c("entidade_nome", "str", descricao="rótulo exibido"),
    _c("cliente_id", "str", True, "cliente dono (vazio no nível segmento)"),
    _c("segmento", "str", descricao="segmento do cliente"),
    _c("segmento_origem", "str", True, "T50: de onde vem o segmento (zoho, outro_campo_zoho, planilha, s360, grupo, inferido = estimado pela frota, sem_segmento); vazio no nível segmento", dominio=ORIGENS_SEGMENTO),
)

FORECAST_CONSUMO = Contrato(
    nome="forecast_consumo",
    pre_consulta="v_als_forecast_consumo",
    arquivo="forecast_consumo.parquet",
    colunas=_IDENT + (
        _c("granularidade", "str", dominio=GRANULARIDADES, descricao="mes | semana"),
        _c("periodo", "date", descricao="1º dia do mês ou segunda-feira da semana"),
        _c("realizado", "float", True, "amostras coletadas (vazio em período futuro)"),
        _c("prev_p10", "float", True, "forecast Real, percentil 10 (vazio em período passado)"),
        _c("prev_p50", "float", True, "forecast Real, mediana"),
        _c("prev_p90", "float", True, "forecast Real, percentil 90"),
        _c("potencial", "float", True, "potencial do período, valor central (benchmark T16)"),
        _c("potencial_p10", "float", True, "potencial, percentil 10 (incerteza do benchmark)"),
        _c("potencial_p90", "float", True, "potencial, percentil 90"),
        _c("data_corte", "date", descricao="data de corte do forecast"),
        _c("versao_modelo", "str", descricao="modelo + hash dos dados (snapshot.versao_dados)"),
    ),
    chave=("nivel", "entidade_id", "granularidade", "periodo", "data_corte"),
    granularidade="entidade × mês (ou semana) × data de corte; histórico + horizonte",
    corte="uma data_corte por arquivo (a última rodada); histórico de rodadas fica no snapshot",
    nao_negativas=("realizado", "prev_p10", "prev_p50", "prev_p90", "potencial", "potencial_p10", "potencial_p90"),
    quantis=(("prev_p10", "prev_p50", "prev_p90"), ("potencial_p10", "potencial", "potencial_p90")),
    so_passado=("realizado",),
    so_futuro=("prev_p10", "prev_p50", "prev_p90"),
)

PCT_ACHIEVED = Contrato(
    nome="pct_achieved",
    pre_consulta="v_als_pct_achieved",
    arquivo="pct_achieved.parquet",
    colunas=(
        _c("nivel", "str", dominio=NIVEIS_CONSUMO, descricao="segmento | cliente | equipamento"),
        _c("entidade_id", "str", descricao="id no nível (raiz do CNPJ no cliente)"),
        _c("entidade_nome", "str", descricao="rótulo exibido"),
        _c("segmento", "str", descricao="segmento do cliente"),
        _c("segmento_origem", "str", True, "T50: de onde vem o segmento (zoho, outro_campo_zoho, planilha, s360, grupo, inferido = estimado pela frota, sem_segmento); vazio no nível segmento", dominio=ORIGENS_SEGMENTO),
        _c("porte", "str", True, "faixa de porte por nº de equipamentos (potencial.porte)"),
        _c("n_equip", "int", True, "equipamentos com coleta nos 12 meses antes do corte"),
        _c("data_corte", "date", descricao="data de corte da rodada"),
        _c("realizado_12m", "float", descricao="amostras dos 12 meses até o corte"),
        _c("potencial_12m", "float", True, "potencial anual (benchmark); nulo/zero → % vazio"),
        _c("pct_achieved", "float", True, "D6: realizado_12m ÷ potencial_12m (fração, pode passar de 1)"),
    ),
    chave=("nivel", "entidade_id", "data_corte"),
    granularidade="entidade × data de corte (janela de 12 meses)",
    corte="uma data_corte por arquivo",
    nao_negativas=("realizado_12m", "potencial_12m", "pct_achieved"),
)

ALERTAS = Contrato(
    nome="alertas",
    pre_consulta="v_als_alertas",
    arquivo="alertas.parquet",
    colunas=(
        _c("tipo", "str", dominio=TIPOS_ALERTA, descricao="queda | sem_envio | churn"),
        _c("nivel", "str", dominio=("cliente", "equipamento"), descricao="cliente (queda) | equipamento (churn)"),
        _c("entidade_id", "str", descricao="id do cliente ou do equipamento"),
        _c("entidade_nome", "str", descricao="rótulo exibido"),
        _c("cliente_id", "str", True, "cliente dono"),
        _c("segmento", "str", descricao="segmento do cliente"),
        _c("segmento_origem", "str", True, "T50: de onde vem o segmento (zoho, outro_campo_zoho, planilha, s360, grupo, inferido = estimado pela frota, sem_segmento); vazio no nível segmento", dominio=ORIGENS_SEGMENTO),
        _c("periodo", "date", descricao="mês do alerta (queda) ou mês de corte (churn)"),
        _c("valor_atual", "float", descricao="queda: amostras do mês; churn: horas sem coleta"),
        _c("valor_base", "float", descricao="queda: base de comparação; churn: intervalo esperado (h)"),
        _c("variacao_pct", "float", True, "queda: 1 − atual ÷ base (fração, > 0,20); churn: vazio"),
        _c("detalhe", "str", descricao="texto curto (base usada, compartimento)"),
        _c("data_corte", "date", descricao="data de corte da rodada que gerou o alerta (T131)"),
    ),
    chave=("tipo", "entidade_id", "periodo", "detalhe"),
    granularidade="um alerta aberto por entidade × período (× compartimento no churn)",
    corte="mês fechado mais recente (queda) / mês de corte (churn)",
    nao_negativas=("valor_atual", "valor_base"),
    corte_unico=False,
    coluna_particao="",    # retrato atual: a Gold substitui a tabela inteira (data_corte só identifica a rodada)
)

FORECAST_VENDAS = Contrato(
    nome="forecast_vendas",
    pre_consulta="v_als_forecast_vendas",
    arquivo="forecast_vendas.parquet",
    colunas=(
        _c("nivel", "str", dominio=NIVEIS_VENDAS, descricao="total | segmento | cliente"),
        _c("entidade_id", "str", descricao="'total' no nível total"),
        _c("data_corte", "date", descricao="data de corte da rodada"),
        _c("periodo", "date", descricao="mês projetado (1º dia)"),
        _c("h", "int", descricao="horizonte em meses a partir do corte (1..H)"),
        _c("recorrente_base", "float", descricao="componente 1: base dos clientes recorrentes"),
        _c("nao_recorrente", "float", descricao="componente 2: clientes não recorrentes ativos"),
        _c("novos", "float", descricao="componente 3: fora do escopo (D3), 0"),
        _c("reativados", "float", descricao="componente 4: fora do escopo (D3), 0"),
        _c("churn", "float", descricao="componente 5: perda (valor positivo, subtraída no total)"),
        _c("var_mercado", "float", descricao="componente 6: variação de mercado (fração, pode ser negativa)"),
        _c("faturamento_p10", "float", True, "KPI 2: faturamento, percentil 10 (R$)"),
        _c("faturamento_p50", "float", True, "KPI 2: faturamento, cenário central (R$)"),
        _c("faturamento_p90", "float", True, "KPI 2: faturamento, percentil 90 (R$)"),
        _c("ebit_p10", "float", True, "KPI 2: EBIT como target separado, percentil 10 (R$)"),
        _c("ebit_p50", "float", True, "KPI 2: EBIT, cenário central (R$)"),
        _c("ebit_p90", "float", True, "KPI 2: EBIT, percentil 90 (R$)"),
        _c("versao_modelo", "str", descricao="modelo + hash dos dados"),
    ),
    chave=("nivel", "entidade_id", "data_corte", "periodo"),
    granularidade="entidade × mês projetado × data de corte",
    corte="uma data_corte por arquivo (a última rodada)",
    nao_negativas=("recorrente_base", "nao_recorrente", "novos", "reativados", "churn", "faturamento_p10",
                   "faturamento_p50", "faturamento_p90"),
    quantis=(("faturamento_p10", "faturamento_p50", "faturamento_p90"), ("ebit_p10", "ebit_p50", "ebit_p90")),
)

BACKTEST_METRICAS = Contrato(
    nome="backtest_metricas",
    pre_consulta="v_als_backtest_metricas",
    arquivo="backtest_metricas.parquet",
    colunas=(
        _c("kpi", "str", dominio=("consumo_real", "consumo_potencial", "faturamento", "ebit"),
           descricao="consumo_real | consumo_potencial | faturamento | ebit"),
        _c("modelo", "str", descricao="nome do modelo avaliado"),
        _c("nivel", "str", dominio=NIVEIS_CONSUMO + ("total",), descricao="segmento | cliente | equipamento | total"),
        _c("segmento", "str", descricao="'todos' quando a métrica não é por segmento"),
        _c("horizonte", "int", descricao="meses à frente (1..H)"),
        _c("data_corte", "date", descricao="último corte avaliado no backtest"),
        _c("versao_modelo", "str", descricao="modelo + hash dos dados"),
        _c("n", "int", descricao="pares previsto × realizado"),
        _c("wape", "float", True, "src.backtest.harness.metricas"),
        _c("mae", "float", True, "erro absoluto médio (amostras)"),
        _c("bias_pct", "float", True, "viés: Σ(previsto − realizado) ÷ Σ realizado (fração)"),
        _c("smape", "float", True, "erro percentual absoluto simétrico médio (fração)"),
        _c("cobertura", "float", True, "fração do realizado dentro de [p10, p90]; declarada = 0,80"),
    ),
    chave=("kpi", "modelo", "nivel", "segmento", "horizonte", "data_corte"),
    granularidade="modelo × nível × segmento × horizonte, agregando a janela rolling-origin",
    corte="data_corte = último corte do backtest; uma por arquivo",
    nao_negativas=("n", "wape", "mae", "smape"),
)

RESUMO_CLIENTE = Contrato(
    nome="resumo_cliente",
    pre_consulta="v_als_resumo_cliente",
    arquivo="resumo_cliente.parquet",
    colunas=(
        _c("cliente_id", "str", descricao="id do cliente (raiz do CNPJ quando há; s360:<id> sem ponte com o Zoho)"),
        _c("cliente_nome", "str", descricao="nome do cliente (razão social do Zoho)"),
        _c("segmento", "str", descricao="segmento do cliente; sem_segmento quando o cadastro não informa"),
        _c("porte", "str", True, "faixa de porte por nº de equipamentos ativos"),
        _c("n_equip", "int", True, "equipamentos com coleta nos 12 meses antes do corte"),
        _c("classe", "str", dominio=CLASSES_CLIENTE,
           descricao="recorrência das amostras no corte: recorrente, nao_recorrente_ativo, novo, reativado, churn"),
        _c("laboratorio_principal", "str", True, "laboratório que mais processou amostras do cliente em 12 meses"),
        _c("pct_laboratorio_principal", "float", True, "fração das amostras de 12 meses no laboratório principal"),
        _c("laboratorio_principal_nome", "str", True, "nome do laboratório principal (T53)"),
        _c("grupo_lab", "str", True, "laboratório principal entre os 8 da D21, 'outros' ou 'sem_laboratorio' (T53)"),
        _c("pais", "str", True, "país das amostras do cliente pelo operacao_id do S360 (T53); vazio sem cadastro"),
        _c("moeda", "str", True, "moeda do cadastro S360 do cliente (currency); KPI 2 não soma moedas diferentes"),
        _c("ultimo_mes", "date", descricao="último mês fechado antes do corte"),
        _c("realizado_ultimo_mes", "float", descricao="amostras no último mês fechado"),
        _c("realizado_12m", "float", descricao="amostras nos 12 meses antes do corte"),
        _c("realizado_12m_anterior", "float", True, "amostras nos 12 meses anteriores a esses (vazio sem 24 meses)"),
        _c("variacao_12m", "float", True, "realizado_12m ÷ realizado_12m_anterior − 1 (fração)"),
        _c("prev_3m_p10", "float", True, "previsão de amostras nos 3 meses a partir do corte, soma dos p10 mensais"),
        _c("prev_3m_p50", "float", True, "previsão de amostras nos 3 meses a partir do corte, cenário central"),
        _c("prev_3m_p90", "float", True, "previsão de amostras nos 3 meses, soma dos p90 mensais"),
        _c("realizado_3m_ano_anterior", "float", True, "amostras nos mesmos 3 meses do ano anterior"),
        _c("variacao_prev_3m", "float", True, "prev_3m_p50 ÷ realizado_3m_ano_anterior − 1 (fração)"),
        _c("prev_12m_p10", "float", True, "previsão de amostras nos 12 meses a partir do corte, soma dos p10"),
        _c("prev_12m_p50", "float", True, "previsão de amostras nos 12 meses a partir do corte, cenário central"),
        _c("prev_12m_p90", "float", True, "previsão de amostras nos 12 meses, soma dos p90"),
        _c("potencial_12m", "float", True, "potencial anual de amostras da frota ativa (benchmark de similares)"),
        _c("pct_achieved", "float", True, "realizado_12m ÷ potencial_12m (fração, pode passar de 1)"),
        _c("alerta_tipo", "str", True, "queda (> 20% sobre a base) | sem_envio (mês com até 1 amostra) | vazio",
           dominio=("queda", "sem_envio")),
        _c("alerta_variacao_pct", "float", True, "queda do mês do alerta sobre a base (fração)"),
        _c("alerta_mes", "date", True, "mês avaliado pelo alerta (último mês maduro, T106; pode ser corte − 2)"),
        _c("prob_churn_3m", "float", True, "probabilidade calibrada de parar de mandar amostra em 3 meses (M4)"),
        _c("faixa_risco_churn", "str", True, "baixo (< 20%) | medio (20–50%) | alto (≥ 50%)", dominio=FAIXAS_RISCO),
        _c("fatores_churn", "str", True, "3 fatores que mais pesaram no risco de churn"),
        _c("frascos_saldo_estimado", "float", True, "frascos estimados em estoque no cliente (M6, aproximação)"),
        _c("frascos_dias_ate_acabar", "float", True, "dias até acabar os frascos pelo consumo previsto (M6)"),
        _c("acao_sugerida", "str", descricao="ação recomendada pela regra do resumo (uma por cliente)"),
        _c("amostras_em_jogo", "float", descricao="amostras/ano que a ação defende ou captura (0 em manter e inativo; T113)"),
        _c("prioridade", "str", dominio=PRIORIDADES,
           descricao="alta (80% das amostras em jogo + alertas do mês) | media (até 95%) | baixa | inativo "
                     "(sem amostra em 12 meses) | manter (T113)"),
        _c("ordem_prioridade", "int", True, "posição na lista de contato (1 = primeiro; vazio em manter e inativo)"),
        _c("explicacao", "str", descricao="frase curta com os números do cliente, sempre comparados"),
        _c("data_corte", "date", descricao="data de corte da rodada"),
        _c("versao_modelo", "str", descricao="modelo de consumo + hash dos dados"),
    ),
    chave=("cliente_id", "data_corte"),
    granularidade="cliente × data de corte (uma linha por cliente)",
    corte="uma data_corte por arquivo",
    nao_negativas=("realizado_ultimo_mes", "realizado_12m", "realizado_12m_anterior", "prev_3m_p10", "prev_3m_p50",
                   "prev_3m_p90", "realizado_3m_ano_anterior", "prev_12m_p10", "prev_12m_p50", "prev_12m_p90",
                   "potencial_12m", "pct_achieved", "prob_churn_3m", "pct_laboratorio_principal", "amostras_em_jogo",
                   "frascos_dias_ate_acabar"),
    quantis=(("prev_3m_p10", "prev_3m_p50", "prev_3m_p90"), ("prev_12m_p10", "prev_12m_p50", "prev_12m_p90")),
)

CENARIOS = Contrato(
    nome="cenarios",
    pre_consulta="v_als_cenarios",
    arquivo="cenarios.parquet",
    colunas=(
        _c("nivel", "str", dominio=("total", "segmento"), descricao="total | segmento"),
        _c("segmento", "str", descricao="segmento; 'total' no nível total"),
        _c("horizonte_meses", "int", descricao="meses a partir do corte somados no cenário (3, 6 ou 12)"),
        _c("tipo_variacao", "str", dominio=("frota", "coletas"),
           descricao="frota (equipamentos ativos) | coletas (coletas por equipamento)"),
        _c("variacao_pct", "float", descricao="variação aplicada (fração: -0,2 = −20%)"),
        _c("consumo_base_p50", "float", descricao="amostras previstas no horizonte, cenário central sem variação"),
        _c("consumo_cenario_p50", "float", descricao="amostras previstas no horizonte com a variação"),
        _c("delta_amostras", "float", descricao="consumo_cenario_p50 − consumo_base_p50"),
        _c("receita_por_amostra", "float", True, "R$ por amostra do segmento (KPI 2, T58); vazio sem a taxa"),
        _c("delta_faturamento", "float", True, "efeito aproximado no faturamento (R$) = delta_amostras × R$/amostra"),
        _c("descricao", "str", descricao="frase do cenário com os números"),
        _c("data_corte", "date", descricao="data de corte da rodada"),
        _c("versao_modelo", "str", descricao="modelo de consumo + hash dos dados"),
    ),
    chave=("nivel", "segmento", "horizonte_meses", "tipo_variacao", "variacao_pct", "data_corte"),
    granularidade="segmento (ou total) × horizonte × tipo × variação × data de corte",
    corte="uma data_corte por arquivo",
    nao_negativas=("consumo_base_p50", "consumo_cenario_p50", "receita_por_amostra"),
)

MIX_LABORATORIO = Contrato(
    nome="mix_laboratorio",
    pre_consulta="v_als_mix_laboratorio",
    arquivo="mix_laboratorio.parquet",
    colunas=(
        _c("cliente_id", "str", descricao="id do cliente (mesma chave do resumo_cliente)"),
        _c("laboratorio_id", "str", descricao="id do laboratório no S360; 'sem_laboratorio' = amostra que ainda não "
                                              "entrou no laboratório"),
        _c("laboratorio_nome", "str", True, "nome do laboratório"),
        _c("pais", "str", True, "país pelo operacao_id (do laboratório; sem laboratório, o da amostra)"),
        _c("grupo_lab", "str", True, "nome do laboratório se for um dos 8 principais (D21), senão 'outros'"),
        _c("lab_principal", "bool", descricao="laboratório é um dos 8 principais (D21)"),
        _c("amostras_12m", "float", descricao="amostras do cliente nesse laboratório nos 12 meses antes do corte"),
        _c("participacao", "float", True, "fração das amostras de 12 meses do cliente nesse laboratório"),
        _c("principal", "bool", descricao="laboratório com mais amostras do cliente (empate: menor id)"),
        _c("data_corte", "date", descricao="data de corte da rodada"),
    ),
    chave=("cliente_id", "laboratorio_id", "data_corte"),
    granularidade="cliente × laboratório (12 meses antes do corte); a soma por cliente fecha com o realizado",
    corte="uma data_corte por arquivo",
    nao_negativas=("amostras_12m", "participacao"),
)

CONTRATOS: dict[str, Contrato] = {c.nome: c for c in (
    FORECAST_CONSUMO, PCT_ACHIEVED, ALERTAS, FORECAST_VENDAS, BACKTEST_METRICAS, RESUMO_CLIENTE, CENARIOS,
    MIX_LABORATORIO)}

NIVEIS_DIARIO = ("total", "segmento", "cliente")
SITUACOES_DIARIO = ("abaixo", "dentro", "acima", "sem_previsao")
ALERTAS_DIARIO = ("queda_no_mes", "sem_envio_no_mes")

ACOMPANHAMENTO_DIARIO = Contrato(
    nome="acompanhamento_diario",
    pre_consulta="v_als_acompanhamento_diario",
    arquivo="acompanhamento_diario.parquet",
    colunas=(
        _c("nivel", "str", dominio=NIVEIS_DIARIO, descricao="total | segmento | cliente"),
        _c("entidade_id", "str", descricao="'total' no nível total; segmento; id do cliente (raiz do CNPJ)"),
        _c("entidade_nome", "str", descricao="rótulo exibido"),
        _c("cliente_id", "str", True, "cliente (vazio nos níveis total e segmento)"),
        _c("segmento", "str", descricao="segmento do cliente; 'todos' no nível total"),
        _c("periodo", "date", descricao="mês acompanhado (1º dia), o mês da data de leitura"),
        _c("data_leitura", "date", descricao="último dia com dado considerado (padrão: ontem); uma por gravação"),
        _c("dias_decorridos", "int", descricao="dias do mês até a data de leitura, inclusive"),
        _c("dias_no_mes", "int", descricao="dias do mês acompanhado"),
        _c("fracao_esperada", "float",
           descricao="fração do mês que já devia estar na base na leitura: coletas até a leitura que já "
                     "entraram no laboratório pela curva de atraso (T104); sem curva, dias corridos ÷ dias do mês"),
        _c("realizado_mes", "float", descricao="amostras coletadas no mês até a data de leitura (observado)"),
        _c("prev_p10", "float", True, "previsão do mês inteiro, percentil 10, da última rodada mensal"),
        _c("prev_p50", "float", True, "previsão do mês inteiro, cenário central, da última rodada mensal"),
        _c("prev_p90", "float", True, "previsão do mês inteiro, percentil 90"),
        _c("esperado_ate_hoje", "float", True, "prev_p50 × fracao_esperada: quanto devia ter chegado até a leitura"),
        _c("pct_previsto", "float", True, "realizado_mes ÷ prev_p50: fração do mês previsto já realizada"),
        _c("pct_ritmo", "float", True, "realizado_mes ÷ esperado_ate_hoje: 1 = no ritmo da previsão"),
        _c("projecao_mes", "float", True, "realizado_mes ÷ fracao_esperada: fechamento do mês no ritmo atual"),
        _c("situacao", "str", dominio=SITUACOES_DIARIO,
           descricao="projeção do mês contra a faixa p10–p90: abaixo, dentro, acima ou sem_previsao"),
        _c("alerta_tipo", "str", True, "queda_no_mes (ritmo > 20% abaixo do previsto) | sem_envio_no_mes | vazio",
           dominio=ALERTAS_DIARIO),
        _c("alerta_variacao_pct", "float", True, "1 − pct_ritmo (fração abaixo do esperado até a leitura)"),
        _c("data_corte_previsao", "date", True, "data de corte da rodada mensal de onde veio a previsão"),
        _c("versao_modelo", "str", descricao="modelo da rodada mensal usada (versao_modelo do forecast_consumo)"),
    ),
    chave=("nivel", "entidade_id", "periodo", "data_leitura"),
    granularidade="entidade × mês acompanhado × data de leitura (uma gravação por dia)",
    corte="uma data_leitura por arquivo; a Gold acumula os dias (replaceWhere por data_leitura)",
    nao_negativas=("realizado_mes", "prev_p10", "prev_p50", "prev_p90", "esperado_ate_hoje", "pct_previsto",
                   "pct_ritmo", "projecao_mes", "dias_decorridos", "dias_no_mes", "fracao_esperada"),
    quantis=(("prev_p10", "prev_p50", "prev_p90"),),
    coluna_particao="data_leitura",
)

# T143 (37 R2): aderência hierárquica, fora de CONTRATOS (o G4 do pipeline mensal, o semântico e a conferência não
# mudam). Gerada pelo notebook `als_60_aderencia_hierarquica` (`src/features/aderencia.py`), que também a grava na Gold
# (`als_fc_aderencia_hierarquica`, com `gravar_gold`; T152).
NIVEIS_ADERENCIA = ("geral", "cliente", "familia", "compartimento")
ADERENCIA_HIERARQUICA = Contrato(
    nome="aderencia_hierarquica",
    pre_consulta="v_als_aderencia_hierarquica",
    arquivo="aderencia_hierarquica.parquet",
    colunas=(
        _c("nivel", "str", dominio=NIVEIS_ADERENCIA, descricao="geral | cliente | familia | compartimento"),
        _c("entidade_id", "str", descricao="cliente (entidade do pipeline) nos níveis cliente e família do piloto; "
                                           "'todos' nos demais"),
        _c("familia", "str", descricao="família do equipamento; 'todos' fora do nível família; 'sem_informacao' sem de-para"),
        _c("tipo_compartimento", "str", descricao="nome do tipo de compartimento (nível compartimento); 'todos' nos demais"),
        _c("equipamentos", "int", descricao="equipamentos do recorte (com compartimento cadastrado)"),
        _c("equipamentos_multi", "int", descricao="equipamentos com 2+ compartimentos (onde há corte parcial)"),
        _c("compartimentos_cadastrados", "int", descricao="denominador: compartimentos cadastrados (base cadastro) ou "
                                                          "máximo coletado em 36 meses (base proxy)"),
        _c("compartimentos_coletados", "int", descricao="numerador: compartimentos com amostra nos 12 meses antes do corte"),
        _c("aderencia", "float", True, "coletados ÷ cadastrados (0 a 1); 6 cadastrados e 1 coletado = 17%"),
        _c("equipamentos_parados", "int", descricao="equipamentos sem nenhum compartimento coletado (churn de equipamento)"),
        _c("equipamentos_parciais", "int", descricao="equipamentos com corte parcial: 0 < coletados < cadastrados"),
        _c("equipamentos_plenos", "int", descricao="equipamentos com todos os compartimentos coletados"),
        _c("piloto", "bool", descricao="linha do grupo-piloto (clientes escolhidos por volume, 37 R2/T143)"),
        _c("base", "str", dominio=("cadastro", "proxy"),
           descricao="cadastro = compartimentos ativos do S360; proxy = máximo coletado em 36 meses (sem cadastro)"),
        _c("data_corte", "date", descricao="data de corte da rodada"),
    ),
    chave=("nivel", "entidade_id", "familia", "tipo_compartimento", "data_corte"),
    granularidade="geral, cliente do piloto (e sua família), família e tipo de compartimento, 12 meses antes do corte",
    corte="uma data_corte por arquivo",
    nao_negativas=("equipamentos", "equipamentos_multi", "compartimentos_cadastrados", "compartimentos_coletados",
                   "aderencia", "equipamentos_parados", "equipamentos_parciais", "equipamentos_plenos"),
)
# T152 (37 R1–R3): churn progressivo (família → equipamento → compartimento) com a aderência por segmento. Gerado
# pelo `als_60_aderencia_hierarquica` (`src/models/churn.py`, `tabela_progressivo`); Gold `als_fc_churn_progressivo`.
NIVEIS_PROGRESSIVO = ("total", "segmento", "familia", "compartimento")
_N_PROG = (
    ("clientes", "clientes com equipamento no recorte (distintos)"),
    ("clientes_reduzindo", "clientes que ainda enviam mas cortaram compartimento ou pararam um equipamento"),
    ("clientes_corte_compartimento", "clientes com ao menos um equipamento com compartimento cortado"),
    ("clientes_equipamento_parado", "clientes ainda ativos com ao menos um equipamento parado"),
    ("clientes_parados", "clientes sem nenhum equipamento ativo (fora da pausa sazonal)"),
    ("equipamentos", "equipamentos do recorte"),
    ("equipamentos_ativos", "equipamentos com todos os compartimentos já coletados dentro da janela"),
    ("equipamentos_corte_compartimento", "equipamentos ativos com compartimento cortado (fora da janela)"),
    ("equipamentos_parados", "equipamentos sem amostra na janela, com o cliente ainda enviando de outro"),
    ("equipamentos_cliente_parado", "equipamentos de cliente que parou de enviar"),
    ("equipamentos_pausa_sazonal", "equipamentos parados de cliente em pausa sazonal (T141): não é churn"),
    ("equipamentos_nunca_coletados", "equipamentos cadastrados sem nenhuma amostra no histórico: fora do churn"),
    ("compartimentos_cadastrados", "denominador da aderência: compartimentos cadastrados (ou proxy)"),
    ("compartimentos_coletados", "compartimentos com amostra nos 12 meses antes do corte"),
)
_N_PROG2 = (
    ("compartimentos_ativos", "compartimentos com amostra dentro da janela"),
    ("compartimentos_cortados", "compartimentos fora da janela num equipamento ainda ativo (corte de compartimento)"),
    ("compartimentos_parados", "compartimentos de equipamento parado (inclui cliente parado)"),
    ("compartimentos_pausa", "compartimentos parados de cliente em pausa sazonal"),
    ("compartimentos_nunca_coletados", "compartimentos sem nenhuma amostra no histórico"),
    ("compartimentos_janela_familia", "compartimentos cuja janela veio da família (de-para da T154); o resto usa a "
                                      "janela do segmento ou a régua de 6 meses"),
)
CHURN_PROGRESSIVO = Contrato(
    nome="churn_progressivo",
    pre_consulta="v_als_churn_progressivo",
    arquivo="aderencia/churn_progressivo.parquet",
    colunas=(
        _c("nivel", "str", dominio=NIVEIS_PROGRESSIVO, descricao="total | segmento | familia | compartimento"),
        _c("segmento", "str", descricao="segmento do cliente; 'todos' no total e nas linhas de família e "
                                        "compartimento sem segmento (as linhas por segmento somam o 'todos')"),
        _c("familia", "str", descricao="família do equipamento (familia_equipamento_id); 'todos' fora do nível família"),
        _c("tipo_compartimento", "str", descricao="nome do tipo de compartimento; 'todos' fora do nível compartimento"),
        *(_c(n, "int", descricao=d) for n, d in _N_PROG),
        _c("aderencia", "float", True, "compartimentos coletados ÷ cadastrados (0 a 1), aderência hierárquica (R2)"),
        *(_c(n, "int", descricao=d) for n, d in _N_PROG2),
        _c("base", "str", dominio=("cadastro", "proxy"),
           descricao="cadastro = compartimentos ativos do S360; proxy = máximo coletado num mês em 36 meses"),
        _c("data_corte", "date", descricao="data de corte da rodada"),
    ),
    chave=("nivel", "segmento", "familia", "tipo_compartimento", "data_corte"),
    granularidade="total, segmento, segmento × família e segmento × tipo de compartimento (e 'todos'), no corte",
    corte="uma data_corte por arquivo",
    nao_negativas=tuple(n for n, _ in (*_N_PROG, *_N_PROG2)) + ("aderencia",),
)
CONTRATOS_ADERENCIA: dict[str, Contrato] = {c.nome: c for c in (ADERENCIA_HIERARQUICA, CHURN_PROGRESSIVO)}


# T159, T161–T163 (reunião de validação de 14/12/2026, docs_fabric/43): análises gravadas pelo `als_61_reuniao_validacao`
# na Gold `als_fc_*` (autorizado pelo usuário em 17/12), fora de CONTRATOS (o G4 do mensal não muda).
_CORTE_R = _c("data_corte", "date", descricao="data de corte da rodada (1º dia do mês)")
UNIDADES = Contrato(
    nome="unidades",
    pre_consulta="v_als_unidades",
    arquivo="reuniao_validacao/unidades.parquet",
    colunas=(
        _CORTE_R,
        _c("entidade_id", "str", descricao="cliente do relatório (raiz do CNPJ ou s360:/protheus:)"),
        _c("entidade_nome", "str", True, "nome do cliente no relatório"),
        _c("segmento", "str", True, "segmento do cliente (resumo_cliente)"),
        _c("unidade_id", "str", descricao="cliente do S360 (unidade dentro do grupo)"),
        _c("unidade_nome", "str", descricao="nome da unidade no S360"),
        _c("laboratorio_principal", "str", True, "laboratório com mais amostras da unidade em 12 meses"),
        _c("pais", "str", True, "país do cliente"),
        _c("amostras_12m", "float", descricao="amostras nos 12 meses antes do corte"),
        _c("amostras_12m_anterior", "float", descricao="amostras nos 12 meses anteriores a esses"),
        _c("variacao_12m", "float", True, "amostras_12m ÷ amostras_12m_anterior − 1"),
        _c("participacao", "float", True, "parcela da unidade nas amostras de 12 meses do cliente"),
        _c("prev_12m_p50_rateada", "float", True, "previsão de 12 meses do cliente × participação"),
        _c("ultimo_mes", "date", descricao="último mês com coleta"),
        _c("meses_sem_coleta", "int", descricao="meses entre o último mês com coleta e o mês anterior ao corte"),
        _c("n_unidades", "int", descricao="unidades do cliente com coleta em 24 meses"),
        _c("alerta", "str", dominio=("", "unidade parada", "queda > 20%"), descricao="alerta da unidade"),
    ),
    chave=("entidade_id", "unidade_id", "data_corte"),
    granularidade="unidade (cliente S360) com coleta nos 24 meses antes do corte",
    corte="uma data_corte por arquivo",
    nao_negativas=("amostras_12m", "amostras_12m_anterior", "participacao", "prev_12m_p50_rateada",
                   "meses_sem_coleta", "n_unidades"),
)
MAQUINAS_REATIVAR = Contrato(
    nome="maquinas_reativar",
    pre_consulta="v_als_maquinas_reativar",
    arquivo="reuniao_validacao/maquinas_reativar.parquet",
    colunas=(
        _CORTE_R,
        _c("equipamento_id", "str", descricao="equipamento do S360"),
        _c("entidade_id", "str", descricao="cliente do relatório"),
        _c("cliente_nome", "str", True, "nome do cliente"),
        _c("unidade_id", "str", descricao="cliente do S360 da última amostra"),
        _c("unidade_nome", "str", True, "nome da unidade"),
        _c("segmento", "str", True, "segmento do cliente"),
        _c("familia", "str", True, "familia_equipamento_id"),
        _c("modelo", "str", True, "modelo do equipamento"),
        _c("tag_frota", "str", True, "tag de frota"),
        _c("laboratorio", "str", True, "laboratório da última amostra"),
        _c("amostras_vida", "int", descricao="amostras do equipamento em toda a história"),
        _c("primeira_coleta", "date", descricao="primeira coleta"),
        _c("ultima_coleta", "date", descricao="última coleta"),
        _c("meses_sem_coleta", "int", descricao="meses sem coleta até o mês anterior ao corte"),
        _c("janela_meses", "float", descricao="janela de silêncio da família (T154) ou 6"),
        _c("amostras_ano_estimadas", "float", descricao="amostras por ano da família (Calculadora) ou 4"),
        _c("cliente_revenda", "bool", descricao="cliente com perfil ou nome de revenda de máquinas"),
    ),
    chave=("equipamento_id", "data_corte"),
    granularidade="equipamento com 1–2 amostras, começado nos últimos 36 meses, parado além da janela, cadastro ativo",
    corte="uma data_corte por arquivo",
    nao_negativas=("amostras_vida", "meses_sem_coleta", "janela_meses", "amostras_ano_estimadas"),
)
PLANO_SEGMENTO = Contrato(
    nome="plano_segmento",
    pre_consulta="v_als_plano_segmento",
    arquivo="reuniao_validacao/plano_segmento.parquet",
    colunas=(
        _CORTE_R,
        _c("plano_id", "str", descricao="plano de análise do S360"),
        _c("plano_nome", "str", True, "nome do plano"),
        _c("aplicacao", "str", True, "aplicação do plano (tradução)"),
        _c("amostras_base", "float", descricao="amostras (peso 1/nº de planos) de clientes com segmento confiável"),
        _c("segmento_top", "str", True, "segmento com mais amostras do plano na base"),
        _c("pureza", "float", True, "parcela do segmento_top nas amostras do plano"),
        _c("segundo_segmento", "str", True, "segundo segmento do plano"),
        _c("confianca", "str", dominio=("alta", "media", "baixa", "pouca_base", "sem_base"),
           descricao="alta ≥ 0,9; média ≥ 0,6; pouca_base < 30 amostras; sem_base: só usado pelo alvo"),
        _c("amostras_alvo", "float", descricao="amostras do plano em clientes Lubricants e sem segmento"),
    ),
    chave=("plano_id", "data_corte"),
    granularidade="plano de análise com amostra nos 12 meses antes do corte",
    corte="uma data_corte por arquivo",
    nao_negativas=("amostras_base", "pureza", "amostras_alvo"),
)
KPIS_RESULTADO = Contrato(
    nome="kpis_resultado",
    pre_consulta="v_als_kpis_resultado",
    arquivo="reuniao_validacao/kpis_resultado.parquet",
    colunas=(
        _CORTE_R,
        _c("kpi", "str", descricao="código do KPI (src/serving/kpis_resultado.py)"),
        _c("rotulo", "str", descricao="nome em português"),
        _c("valor", "float", True, "valor no corte (vazio = sem dado ainda)"),
        _c("unidade", "str", descricao="% ou contagem"),
        _c("meta", "float", True, "meta, quando definida"),
        _c("sentido", "str", dominio=("maior", "menor"), descricao="maior ou menor é melhor"),
        _c("fonte", "str", descricao="saída de onde vem o número"),
    ),
    chave=("kpi", "data_corte"),
    granularidade="um KPI por corte",
    corte="uma data_corte por arquivo",
)
CONTRATOS_REUNIAO: dict[str, Contrato] = {c.nome: c for c in (UNIDADES, MAQUINAS_REATIVAR, PLANO_SEGMENTO,
                                                               KPIS_RESULTADO)}


# T81: saídas do caminho diário, fora de CONTRATOS (o G4 do pipeline mensal, o semântico e a conferência não mudam)
CONTRATOS_ACOMPANHAMENTO: dict[str, Contrato] = {ACOMPANHAMENTO_DIARIO.nome: ACOMPANHAMENTO_DIARIO}


# T85 (D35): saídas do KPI 2 que o semântico `als_vendas` lê, fora de CONTRATOS (o G4 do pipeline mensal de consumo,
# a conferência e o semântico `als_consumo` não mudam). Gravadas pelo `als_kpi_vendas` (`src/pipeline/vendas.py`).
_CORTE_VENDAS = _c("data_corte", "date", descricao="data de corte da rodada (1º dia do mês; histórico < corte)")

VENDAS_MENSAL = Contrato(
    nome="vendas_mensal",
    pre_consulta="v_als_vendas_mensal",
    arquivo="vendas_mensal.parquet",
    colunas=(
        _c("periodo", "date", descricao="mês realizado (1º dia)"),
        _c("amostras", "float", descricao="amostras coletadas no mês, dos clientes ligados à ponte S360 ↔ Protheus"),
        _c("faturamento", "float", descricao="faturamento do mês em R$ (notas de saída, sem os CFOP excluídos)"),
        _c("analise", "float", descricao="faturamento de análises (CFOP de análise) em R$"),
        _c("kit", "float", descricao="faturamento de kits/frascos (CFOP de kit) em R$"),
        _c("outros", "float", descricao="faturamento dos demais CFOP em R$"),
        _c("clientes_com_amostras", "int", descricao="clientes com amostra no mês"),
        _c("clientes_com_faturamento", "int", descricao="clientes com faturamento no mês"),
        _CORTE_VENDAS,
    ),
    chave=("periodo", "data_corte"),
    granularidade="mês realizado × data de corte (total da ALS)",
    corte="uma data_corte por arquivo (a última rodada)",
    nao_negativas=("amostras", "clientes_com_amostras", "clientes_com_faturamento"),
)

VENDAS_PARAMETROS = Contrato(
    nome="vendas_parametros",
    pre_consulta="v_als_vendas_parametros",
    arquivo="vendas_parametros.parquet",
    colunas=(
        _c("alvo", "str", dominio=("faturamento", "analise"),
           descricao="receita usada na razão: faturamento (tudo) ou analise (só CFOP de análise)"),
        _c("linhas", "int", descricao="cliente × mês com amostra e receita nos 12 meses antes do corte"),
        _c("entidades", "int", True, "clientes nessas linhas"),
        _c("amostras", "float", descricao="amostras nessas linhas"),
        _c("receita", "float", descricao="receita nessas linhas, R$"),
        _c("receita_por_amostra", "float", True, "R$ por amostra: razão das somas (receita ÷ amostras)"),
        _c("mediana_por_entidade", "float", True, "mediana do R$ por amostra entre os clientes"),
        _CORTE_VENDAS,
    ),
    chave=("alvo", "data_corte"),
    granularidade="alvo da receita × data de corte (janela de 12 meses)",
    corte="uma data_corte por arquivo",
    nao_negativas=("linhas", "amostras", "receita"),
)

VENDAS_CLASSES = Contrato(
    nome="vendas_classes",
    pre_consulta="v_als_vendas_classes",
    arquivo="vendas_classes.parquet",
    colunas=(
        _c("classe", "str", descricao="classe do cliente no Forecast 27 (recorrente, não recorrente ativo, churn, ...)"),
        _c("clientes", "int", descricao="clientes na classe"),
        _c("receita_12m", "float", descricao="faturamento dos 12 meses até o corte, R$"),
        _c("receita_mensal", "float", descricao="receita_12m ÷ 12, R$"),
        _c("pct_receita", "float", True, "fatia da classe no faturamento de 12 meses (fração)"),
        _c("em_escopo", "bool", descricao="a classe entra na previsão (D3 deixa novos e reativados de fora)"),
        _CORTE_VENDAS,
    ),
    chave=("classe", "data_corte"),
    granularidade="classe de cliente × data de corte",
    corte="uma data_corte por arquivo",
    nao_negativas=("clientes",),
)

CONTRATOS_VENDAS: dict[str, Contrato] = {c.nome: c for c in (VENDAS_MENSAL, VENDAS_PARAMETROS, VENDAS_CLASSES)}


# D40: camada de medidas nos notebooks (substitui as medidas DAX dos semânticos, src/serving/medidas.py). Uma linha
# por medida × recorte × período; gravadas pelo mensal (consumo, vendas) e pelo diário (mês corrente).
RECORTES_MEDIDA = ("total", "segmento", "pais", "laboratorio", "classe", "cliente", "familia", "compartimento")
_MEDIDA_COLS = (
    _c("kpi", "str", dominio=("consumo", "vendas"), descricao="consumo (KPI 1) | vendas (KPI 2)"),
    _c("pasta", "str", descricao="grupo da medida (o mesmo displayFolder do semântico: Consumo Real, % Achieved, ...)"),
    _c("medida", "str", descricao="nome da medida (idêntico ao da medida DAX do semântico, D40)"),
    _c("formato", "str", descricao="formato de exibição (#,##0 | 0.0% | R$ #,##0 ...)"),
    _c("recorte", "str", dominio=RECORTES_MEDIDA, descricao="total | segmento | pais | laboratorio | classe | cliente | familia | compartimento (os 3 últimos: aderência e perda progressiva, T143/T152)"),
    _c("recorte_valor", "str", descricao="valor do recorte ('todos' no total)"),
    _c("periodo", "date", True, "mês (1º dia) quando a medida é por período; vazio = todos os períodos"),
    _c("valor", "float", True, "valor da medida (vazio = sem valor no recorte, como BLANK() no DAX)"),
)
MEDIDAS_CONSUMO = Contrato(
    nome="medidas_consumo", pre_consulta="v_als_medidas_consumo", arquivo="medidas_consumo.parquet",
    colunas=(*_MEDIDA_COLS, _c("data_corte", "date", descricao="data de corte da rodada mensal de consumo")),
    chave=("medida", "recorte", "recorte_valor", "periodo"),
    granularidade="medida × recorte × período (rodada mensal de consumo)", corte="uma data_corte por arquivo")
MEDIDAS_VENDAS = Contrato(
    nome="medidas_vendas", pre_consulta="v_als_medidas_vendas", arquivo="medidas_vendas.parquet",
    colunas=(*_MEDIDA_COLS, _CORTE_VENDAS),
    chave=("medida", "recorte", "recorte_valor", "periodo"),
    granularidade="medida × recorte × período (rodada mensal de vendas)", corte="uma data_corte por arquivo")
MEDIDAS_DIARIO = Contrato(
    nome="medidas_diario", pre_consulta="v_als_medidas_diario", arquivo="medidas_diario.parquet",
    colunas=(*_MEDIDA_COLS,
             _c("data_leitura", "date", descricao="último dia com dado considerado; uma por gravação"),
             _c("data_corte_previsao", "date", True, "data de corte da rodada mensal de onde veio a previsão")),
    chave=("medida", "recorte", "recorte_valor", "periodo"),
    granularidade="medida do mês corrente × recorte (uma gravação por dia)",
    corte="uma data_leitura por arquivo; a Gold acumula os dias (replaceWhere por data_leitura)",
    coluna_particao="data_leitura")
CONTRATOS_MEDIDAS: dict[str, Contrato] = {c.nome: c for c in (MEDIDAS_CONSUMO, MEDIDAS_VENDAS, MEDIDAS_DIARIO)}


def contrato(nome: str) -> Contrato:
    """Contrato pelo nome: saídas do pipeline (CONTRATOS) ou artefatos do backtest (contrato_backtest, import tardio
    para não pesar o pacote colado no Fabric nem criar import circular)."""
    if nome in CONTRATOS:
        return CONTRATOS[nome]
    if nome.startswith("dim_"):   # dimensões do semântico DirectLake gravadas na Gold (T73)
        from src.serving.gold_semantico import CONTRATOS_DIM
        return CONTRATOS_DIM[nome]
    if nome in CONTRATOS_ACOMPANHAMENTO:
        return CONTRATOS_ACOMPANHAMENTO[nome]
    if nome in CONTRATOS_ADERENCIA:
        return CONTRATOS_ADERENCIA[nome]
    if nome in CONTRATOS_VENDAS:
        return CONTRATOS_VENDAS[nome]
    if nome in CONTRATOS_MEDIDAS:
        return CONTRATOS_MEDIDAS[nome]
    if nome in CONTRATOS_REUNIAO:
        return CONTRATOS_REUNIAO[nome]
    from src.serving.contrato_backtest import CONTRATOS_BACKTEST
    return CONTRATOS_BACKTEST[nome]


# ---------------------------------------------------------------- validação
def _tipo_ok(s: pd.Series, tipo: str) -> bool:
    nn = s.dropna()
    if nn.empty:
        return True
    if tipo == "str":
        return bool(nn.map(lambda v: isinstance(v, str)).all())
    if tipo == "bool":
        return bool(nn.map(lambda v: isinstance(v, (bool, np.bool_))).all())
    if tipo == "int":
        return bool(pd.api.types.is_integer_dtype(nn) or
                    (pd.api.types.is_float_dtype(nn) and (nn == np.floor(nn)).all()))
    if tipo == "float":
        return bool(pd.api.types.is_numeric_dtype(nn) and not pd.api.types.is_bool_dtype(nn))
    if tipo == "date":
        if pd.api.types.is_datetime64_any_dtype(nn):
            return True
        return bool(pd.to_datetime(nn, errors="coerce", format="%Y-%m-%d").notna().all())
    raise ValueError(f"tipo desconhecido: {tipo}")


def _datas(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce")


def validar(nome: str, df: pd.DataFrame, cobertura_calibrada: pd.DataFrame | None = None) -> list[dict]:
    """G4 (contrato da saída) para a saída `nome`; para `backtest_metricas` inclui também G5 (calibração).
    G5 (T66): com `cobertura_calibrada` (nivel, horizonte, cobertura_calibrada do backtest, só do modelo adotado), a
    checagem lê a cobertura calibrada do adotado por nível × horizonte; sem ela, cai na cobertura bruta das linhas."""
    k = contrato(nome)
    out: list[Resultado] = []

    def reg(gate, checagem, alvo, ok, detalhe=""):
        out.append(Resultado(gate, checagem, f"{nome}.{alvo}" if alvo else nome, bool(ok), detalhe))

    falta = [c for c in k.nomes() if c not in df.columns]
    extra = [c for c in df.columns if c not in k.nomes()]
    reg("G4", "colunas_presentes", "", not falta, f"ausentes {falta}" if falta else f"{len(k.nomes())} colunas")
    reg("G4", "sem_colunas_extras", "", not extra, f"extras {extra}" if extra else "ok")
    if falta:
        return [asdict(r) for r in out]
    reg("G4", "nao_vazia", "", len(df) > 0, f"{len(df)} linhas")

    for c in k.colunas:
        s = df[c.nome]
        reg("G4", "tipo", c.nome, _tipo_ok(s, c.tipo), c.tipo)
        if not c.anulavel:
            n = int(s.isna().sum())
            reg("G4", "sem_nulos", c.nome, n == 0, f"{n} nulos")
        if c.dominio is not None:
            fora = sorted({str(v) for v in s.dropna().unique()} - set(c.dominio))
            reg("G4", "dominio", c.nome, not fora, f"fora do domínio {fora}" if fora else "ok")

    dup = int(df.duplicated(list(k.chave)).sum())
    reg("G4", "chave_unica", "+".join(k.chave), dup == 0, f"{dup} duplicadas")

    for c in k.nao_negativas:
        neg = int((df[c].dropna() < 0).sum())
        reg("G4", "nao_negativo", c, neg == 0, f"{neg} negativos")

    for lo, mid, hi in k.quantis:
        g = df[[lo, mid, hi]].dropna()
        ruim = int(((g[lo] > g[mid]) | (g[mid] > g[hi])).sum())
        reg("G4", "quantis_ordenados", f"{lo}<={mid}<={hi}", ruim == 0, f"{ruim} linhas fora de ordem")
        parcial = df[[lo, mid, hi]].notna().sum(axis=1)
        n_parcial = int(((parcial > 0) & (parcial < 3)).sum())
        reg("G4", "quantis_completos", f"{lo},{mid},{hi}", n_parcial == 0, f"{n_parcial} linhas com quantil faltando")

    if "data_corte" in k.nomes():
        corte = _datas(df["data_corte"])
        if k.corte_unico:
            reg("G4", "corte_unico", "data_corte", corte.nunique() == 1, f"{corte.nunique()} datas de corte")
        if (k.so_passado or k.so_futuro) and corte.nunique() == 1:
            per, c0 = _datas(df[k.coluna_periodo]), corte.iloc[0]
            for c in k.so_passado:
                n = int((df[c].notna() & (per >= c0)).sum())
                reg("G4", "so_periodo_passado", c, n == 0, f"{n} valores em período >= corte")
            for c in k.so_futuro:
                n = int((df[c].notna() & (per < c0)).sum())
                reg("G4", "so_periodo_futuro", c, n == 0, f"{n} valores em período < corte")
            if k.so_futuro:
                fut = per >= c0
                n = int((fut & df[k.so_futuro[1]].isna()).sum())
                reg("G4", "horizonte_completo", k.so_futuro[1], n == 0, f"{n} períodos futuros sem previsão")
    if k.coluna_particao != "data_corte" and k.coluna_particao in k.nomes() and k.corte_unico:
        n = _datas(df[k.coluna_particao]).nunique()
        reg("G4", "corte_unico", k.coluna_particao, n == 1, f"{n} valores de {k.coluna_particao}")

    out.extend(_regras_especificas(nome, df, cobertura_calibrada))
    return [asdict(r) for r in out]


def _regras_especificas(nome: str, df: pd.DataFrame, cobertura_calibrada: pd.DataFrame | None = None) -> list[Resultado]:
    out: list[Resultado] = []

    def reg(gate, checagem, alvo, ok, detalhe=""):
        out.append(Resultado(gate, checagem, f"{nome}.{alvo}", bool(ok), detalhe))

    if nome == "pct_achieved":
        calc = df["realizado_12m"] / df["potencial_12m"].where(df["potencial_12m"] > 0)
        ambos = df["pct_achieved"].notna() | calc.notna()
        dif = int((ambos & ~np.isclose(df["pct_achieved"], calc, rtol=1e-6, atol=1e-9, equal_nan=False)).sum())
        reg("G4", "pct_igual_realizado_sobre_potencial", "pct_achieved", dif == 0, f"{dif} linhas divergentes (D6)")
    elif nome == "alertas":
        q = df[df["tipo"] == "queda"]
        reg("G4", "queda_acima_de_20pct", "variacao_pct", bool((q["variacao_pct"] > 0.20).all()),
            f"{int((~(q['variacao_pct'] > 0.20)).sum())} quedas <= 20%")
        ch = df[df["tipo"] == "churn"]
        reg("G4", "churn_sem_variacao", "variacao_pct", bool(ch["variacao_pct"].isna().all()), "churn não tem variação")
        reg("G4", "churn_acima_do_intervalo", "valor_atual", bool((ch["valor_atual"] > ch["valor_base"]).all()),
            f"{int((~(ch['valor_atual'] > ch['valor_base'])).sum())} churns com horas <= intervalo")
    elif nome == "forecast_vendas":
        base = df["recorrente_base"] + df["nao_recorrente"] + df["novos"] + df["reativados"] - df["churn"]
        reg("G4", "total_sem_churn_negativo", "componentes", bool((base >= 0).all()),
            f"{int((base < 0).sum())} linhas com total negativo")
        reg("G4", "horizonte_a_partir_de_1", "h", bool((df["h"] >= 1).all()), "h >= 1")
        meses = _datas(df["periodo"])
        reg("G4", "periodo_inicio_de_mes", "periodo", bool((meses.dt.day == 1).all()), "1º dia do mês")
        reg("G4", "periodo_apos_corte", "periodo", bool((meses >= _datas(df["data_corte"])).all()),
            "periodo >= corte (o mês do corte já é previsto, como no consumo)")
    elif nome == "backtest_metricas":
        com = df.dropna(subset=["cobertura"])
        fora = com[(com["cobertura"] < 0) | (com["cobertura"] > 1)]
        reg("G4", "cobertura_entre_0_e_1", "cobertura", fora.empty, f"{len(fora)} fora de [0,1]")
        if cobertura_calibrada is not None and len(cobertura_calibrada):
            cc = cobertura_calibrada.dropna(subset=["cobertura_calibrada"])
            mal = int(((cc["cobertura_calibrada"] - COBERTURA_DECLARADA).abs() > TOLERANCIA_COBERTURA).sum())
            reg("G5", "calibracao_intervalo", "cobertura_calibrada", mal == 0,
                f"{mal}/{len(cc)} recortes nível × horizonte do modelo adotado a mais de {TOLERANCIA_COBERTURA:.0%} "
                f"da declarada {COBERTURA_DECLARADA:.0%} (cobertura calibrada)")
        else:
            desvio = (com["cobertura"] - COBERTURA_DECLARADA).abs()
            mal = int((desvio > TOLERANCIA_COBERTURA).sum())
            reg("G5", "calibracao_intervalo", "cobertura", mal == 0,
                f"{mal}/{len(com)} linhas a mais de {TOLERANCIA_COBERTURA:.0%} da declarada {COBERTURA_DECLARADA:.0%}")
    elif nome == "resumo_cliente":
        calc = df["realizado_12m"] / df["potencial_12m"].where(df["potencial_12m"] > 0)
        ambos = df["pct_achieved"].notna() | calc.notna()
        dif = int((ambos & ~np.isclose(df["pct_achieved"], calc, rtol=1e-6, atol=1e-9, equal_nan=False)).sum())
        reg("G4", "pct_igual_realizado_sobre_potencial", "pct_achieved", dif == 0, f"{dif} linhas divergentes (D6)")
        p = df["prob_churn_3m"].dropna()
        reg("G4", "probabilidade_entre_0_e_1", "prob_churn_3m", bool(((p >= 0) & (p <= 1)).all()),
            f"{int(((p < 0) | (p > 1)).sum())} fora de [0,1]")
        sem = int((df["prob_churn_3m"].notna() & df["faixa_risco_churn"].isna()).sum())
        reg("G4", "faixa_com_probabilidade", "faixa_risco_churn", sem == 0, f"{sem} probabilidades sem faixa")
        vazia = int(df["explicacao"].fillna("").str.contains("nan|None").sum())
        reg("G4", "explicacao_sem_vazio", "explicacao", vazia == 0, f"{vazia} frases com valor vazio")
        if "prioridade" in df:
            inat = int(((df["prioridade"] == "inativo") != ~(df["realizado_12m"].fillna(0) > 0)).sum())
            reg("G4", "inativo_sem_amostra_12m", "prioridade", inat == 0, f"{inat} linhas com inativo incoerente (T113)")
    elif nome == "acompanhamento_diario":
        calc = df["realizado_mes"] / df["prev_p50"].where(df["prev_p50"] > 0)
        ambos = df["pct_previsto"].notna() | calc.notna()
        dif = int((ambos & ~np.isclose(df["pct_previsto"], calc, rtol=1e-6, atol=1e-9, equal_nan=False)).sum())
        reg("G4", "pct_igual_realizado_sobre_previsto", "pct_previsto", dif == 0, f"{dif} linhas divergentes")
        fr = df["fracao_esperada"]
        reg("G4", "fracao_entre_0_e_1", "fracao_esperada", bool(((fr >= 0) & (fr <= 1)).all()),
            f"{int(((fr < 0) | (fr > 1)).sum())} fora de [0,1]")
        per, lei = _datas(df["periodo"]), _datas(df["data_leitura"])
        fora = int(((per.dt.year != lei.dt.year) | (per.dt.month != lei.dt.month) | (per.dt.day != 1)).sum())
        reg("G4", "periodo_mes_da_leitura", "periodo", fora == 0, f"{fora} linhas com período fora do mês lido")
        sem = int((df["prev_p50"].isna() != (df["situacao"] == "sem_previsao")).sum())
        reg("G4", "situacao_sem_previsao", "situacao", sem == 0, f"{sem} linhas com situação incoerente")
    elif nome == "cenarios":
        calc = df["consumo_base_p50"] * (1 + df["variacao_pct"])
        dif = int((~np.isclose(df["consumo_cenario_p50"], calc, rtol=1e-6)).sum())
        reg("G4", "cenario_igual_base_vezes_variacao", "consumo_cenario_p50", dif == 0, f"{dif} linhas divergentes")
    elif nome == "vendas_mensal":
        soma = df["analise"] + df["kit"] + df["outros"]
        dif = int((~np.isclose(soma, df["faturamento"], rtol=1e-6, atol=0.01)).sum())
        reg("G4", "componentes_somam_faturamento", "faturamento", dif == 0, f"{dif} meses em que análise + kit + outros ≠ total")
        meses = _datas(df["periodo"])
        reg("G4", "periodo_inicio_de_mes", "periodo", bool((meses.dt.day == 1).all()), "1º dia do mês")
        reg("G4", "periodo_antes_do_corte", "periodo", bool((meses < _datas(df["data_corte"])).all()), "periodo < corte")
    elif nome in CONTRATOS_VENDAS:
        pass   # só o contrato (colunas, tipos, domínio, chave) vale para vendas_parametros e vendas_classes
    elif nome not in CONTRATOS:
        from src.serving.contrato_backtest import regras
        out.extend(regras(nome, df))
    return out


def validar_todas(saidas: dict[str, pd.DataFrame], cobertura_calibrada: pd.DataFrame | None = None) -> list[dict]:
    """Valida cada saída presente em `saidas`; saída ausente do dicionário vira falha de G4.
    `cobertura_calibrada` (backtest) entra no G5 de `backtest_metricas`."""
    out: list[dict] = []
    for nome in CONTRATOS:
        if nome in saidas:
            out.extend(validar(nome, saidas[nome], cobertura_calibrada))
        else:
            out.append(asdict(Resultado("G4", "saida_presente", nome, False, "saída não gerada")))
    return out


def aprovado(resultados: list[dict], bloqueantes: tuple[str, ...] = ("G4",)) -> bool:
    """Publicação só segue se nenhuma checagem dos gates bloqueantes falhar (G5 é aviso por padrão)."""
    return all(r["ok"] for r in resultados if r["gate"] in bloqueantes)


def esquema_markdown() -> str:
    """Tabela markdown do contrato, para colar em docs_fabric/10 §3.3."""
    linhas = []
    for k in CONTRATOS.values():
        linhas.append(f"**{k.nome}** — `{k.pre_consulta}` → `{k.caminho}` · chave `{', '.join(k.chave)}`\n")
        linhas.append("| coluna | tipo | nulo | descrição |\n|---|---|---|---|")
        for c in k.colunas:
            linhas.append(f"| `{c.nome}` | {c.tipo} | {'sim' if c.anulavel else 'não'} | {c.descricao} |")
        linhas.append("")
    return "\n".join(linhas)
