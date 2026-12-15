"""
Métricas financeiras do dashboard: KPIs, agregações, saldo acumulado e runway.

Este módulo é puro pandas (não importa Streamlit), então pode ser testado
isoladamente e reaproveitado em scripts e relatórios.

Convenções
----------
* Todas as funções recebem o DataFrame padronizado de ``core.data_loader``
  (colunas: data, descricao, valor, tipo, categoria, conta, status).
* ``valor`` é sempre positivo; o sinal vem de ``tipo`` ('entrada' soma,
  'saida' subtrai).
* Por padrão só entram lançamentos 'realizado'. Passe ``status=None`` para
  incluir os 'previsto'.
* Meses são ``pd.Timestamp`` no primeiro dia do mês (bom para o Plotly).
* **Saldo e filtros:** o saldo acumulado só é correto se calculado sobre todo o
  histórico. Por isso ``daily_balance`` aceita ``start``/``end`` e fatia
  *depois* de acumular, em vez de filtrar antes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Literal

import pandas as pd

ENTRADA = "entrada"
SAIDA = "saida"
REALIZADO = "realizado"
PREVISTO = "previsto"

# Semáforo do orçado vs. realizado (sobre o desvio *desfavorável*)
WARN_THRESHOLD = 0.05  # até 5%: ok
CRITICAL_THRESHOLD = 0.15  # acima de 15%: crítico

OTHERS_LABEL = "Outras categorias"


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def _month_start(series: pd.Series) -> pd.Series:
    return series.dt.to_period("M").dt.to_timestamp()


def _as_month(value) -> pd.Timestamp:
    """Aceita Timestamp, date ou texto ('2026-03') e devolve o 1º dia do mês."""
    return pd.Timestamp(value).to_period("M").to_timestamp()


def _as_list(value: str | Iterable[str] | None) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        return [value]
    values = list(value)
    return values or None  # lista vazia = sem filtro (multiselect vazio mostra tudo)


def _by_status(df: pd.DataFrame, status: str | None) -> pd.DataFrame:
    return df if status is None else df[df["status"] == status]


def _pct_change(current: float, previous: float | None) -> float | None:
    """Variação relativa; None quando não há base de comparação."""
    if previous is None or previous == 0:
        return None
    return (current - previous) / abs(previous)


def signed_values(df: pd.DataFrame) -> pd.Series:
    """Valor com sinal: entradas positivas, saídas negativas."""
    return df["valor"].where(df["tipo"] == ENTRADA, -df["valor"])


def filter_transactions(
    df: pd.DataFrame,
    start=None,
    end=None,
    accounts: Iterable[str] | None = None,
    categories: Iterable[str] | None = None,
    tipos: str | Iterable[str] | None = None,
    status: str | Iterable[str] | None = None,
) -> pd.DataFrame:
    """Filtros usados pela barra lateral. ``end`` é inclusivo; listas vazias não filtram."""
    mask = pd.Series(True, index=df.index)
    if start is not None:
        mask &= df["data"] >= pd.Timestamp(start)
    if end is not None:
        mask &= df["data"] <= pd.Timestamp(end)
    for column, values in (
        ("conta", _as_list(accounts)),
        ("categoria", _as_list(categories)),
        ("tipo", _as_list(tipos)),
        ("status", _as_list(status)),
    ):
        if values:
            mask &= df[column].isin(values)
    return df[mask]


def reference_date(df: pd.DataFrame) -> pd.Timestamp | None:
    """Data do último lançamento realizado, o 'hoje' dos dados."""
    realized = df.loc[df["status"] == REALIZADO, "data"]
    return None if realized.empty else realized.max()


# --------------------------------------------------------------------------- #
# Agregações mensais
# --------------------------------------------------------------------------- #
MONTHLY_COLUMNS = ["mes", "entradas", "saidas", "resultado", "saldo_inicial", "saldo_final"]


def monthly_summary(
    df: pd.DataFrame,
    opening_balance: float = 0.0,
    status: str | None = REALIZADO,
    fill_gaps: bool = True,
) -> pd.DataFrame:
    """
    Entradas, saídas, resultado e saldo por mês.

    Colunas: mes, entradas, saidas, resultado (entradas - saídas),
    saldo_inicial e saldo_final (acumulados a partir de ``opening_balance``).
    Com ``fill_gaps`` os meses sem movimento aparecem com zeros.
    """
    base = _by_status(df, status)
    if base.empty:
        return pd.DataFrame({col: pd.Series(dtype="float64" if col != "mes" else "datetime64[ns]")
                             for col in MONTHLY_COLUMNS})

    pivot = (
        base.assign(mes=_month_start(base["data"]))
        .pivot_table(index="mes", columns="tipo", values="valor", aggfunc="sum", fill_value=0.0)
        .reindex(columns=[ENTRADA, SAIDA], fill_value=0.0)
    )
    if fill_gaps:
        pivot = pivot.reindex(pd.date_range(pivot.index.min(), pivot.index.max(), freq="MS"), fill_value=0.0)

    out = pivot.rename(columns={ENTRADA: "entradas", SAIDA: "saidas"})
    out["resultado"] = out["entradas"] - out["saidas"]
    out["saldo_final"] = opening_balance + out["resultado"].cumsum()
    out["saldo_inicial"] = out["saldo_final"] - out["resultado"]
    out.index.name = "mes"
    return out.reset_index()[MONTHLY_COLUMNS]


# --------------------------------------------------------------------------- #
# Saldo acumulado
# --------------------------------------------------------------------------- #
def daily_balance(
    df: pd.DataFrame,
    opening_balance: float = 0.0,
    status: str | None = REALIZADO,
    start=None,
    end=None,
) -> pd.Series:
    """
    Saldo de caixa dia a dia (um ponto por dia corrido, sem buracos).

    O saldo é acumulado sobre todo o histórico e só depois recortado por
    ``start``/``end``, para o valor do primeiro dia do recorte continuar certo.
    """
    base = _by_status(df, status)
    if base.empty:
        return pd.Series(dtype="float64", name="saldo", index=pd.DatetimeIndex([], name="data"))

    flows = signed_values(base).groupby(base["data"].dt.normalize()).sum()
    full_range = pd.date_range(flows.index.min(), flows.index.max(), freq="D", name="data")
    balance = opening_balance + flows.reindex(full_range, fill_value=0.0).cumsum()
    balance.name = "saldo"

    if start is not None:
        balance = balance[balance.index >= pd.Timestamp(start)]
    if end is not None:
        balance = balance[balance.index <= pd.Timestamp(end)]
    return balance


def current_balance(df: pd.DataFrame, opening_balance: float = 0.0, as_of=None) -> float:
    """Saldo realizado até ``as_of`` (padrão: último lançamento realizado)."""
    realized = df[df["status"] == REALIZADO]
    if as_of is not None:
        realized = realized[realized["data"] <= pd.Timestamp(as_of)]
    return float(opening_balance + signed_values(realized).sum())


# --------------------------------------------------------------------------- #
# Runway
# --------------------------------------------------------------------------- #
def runway_months(balance: float, monthly_net_burn: float) -> float:
    """
    Quantos meses o caixa dura no ritmo atual de consumo.

    * saldo <= 0               -> 0
    * consumo líquido <= 0     -> ``math.inf`` (a empresa não está queimando caixa)
    * caso contrário           -> saldo / consumo líquido mensal
    """
    if balance <= 0:
        return 0.0
    if monthly_net_burn <= 0:
        return math.inf
    return balance / monthly_net_burn


# --------------------------------------------------------------------------- #
# KPIs
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class KPIs:
    """Indicadores do mês de referência (variações em fração: 0.12 = +12%)."""

    data_referencia: pd.Timestamp | None
    mes_referencia: pd.Timestamp | None
    mes_parcial: bool  # há lançamentos 'previsto' ainda pendentes no próprio mês
    saldo_atual: float
    entradas_mes: float
    saidas_mes: float
    resultado_mes: float
    margem: float | None  # resultado / entradas
    var_entradas: float | None  # vs. mês anterior
    var_saidas: float | None
    var_resultado: float | None
    consumo_liquido_mensal: float  # média de (saídas - entradas); negativo = geração de caixa
    saidas_medias_mensais: float
    meses_na_media: int
    runway_meses: float  # math.inf quando não há consumo líquido
    cobertura_meses: float | None  # saldo / saídas médias: "meses de despesas cobertos"


def calculate_kpis(
    df: pd.DataFrame,
    opening_balance: float = 0.0,
    month=None,
    burn_window: int = 3,
) -> KPIs:
    """
    Calcula os KPIs do mês de referência (padrão: mês do último realizado).

    * **Variações** comparam com o mês anterior.
    * **Consumo líquido e saídas médias** usam os últimos ``burn_window`` meses
      *fechados*. Se o mês de referência ainda tem lançamentos previstos
      pendentes (``mes_parcial``), ele fica de fora da média.
    * **Runway** = saldo / consumo líquido médio (∞ se a empresa gera caixa).
      **Cobertura** = saldo / saídas médias, e sempre existe, mesmo com lucro.
    """
    realized = df[df["status"] == REALIZADO]
    if realized.empty:
        return KPIs(None, None, False, float(opening_balance), 0.0, 0.0, 0.0, None, None, None, None,
                    0.0, 0.0, 0, runway_months(opening_balance, 0.0), None)

    last_date = realized["data"].max()
    ref_month = _as_month(month) if month is not None else _as_month(last_date)
    month_end = ref_month + pd.offsets.MonthEnd(0)

    pending_in_month = df[(df["status"] == PREVISTO) & (df["data"] >= ref_month) & (df["data"] <= month_end)]
    partial = not pending_in_month.empty

    monthly = monthly_summary(df, opening_balance, status=REALIZADO).set_index("mes")

    def row(m: pd.Timestamp) -> pd.Series | None:
        return monthly.loc[m] if m in monthly.index else None

    current = row(ref_month)
    entradas = float(current["entradas"]) if current is not None else 0.0
    saidas = float(current["saidas"]) if current is not None else 0.0
    resultado = entradas - saidas

    previous = row(ref_month - pd.offsets.MonthBegin(1))
    prev_in = float(previous["entradas"]) if previous is not None else None
    prev_out = float(previous["saidas"]) if previous is not None else None
    prev_res = (prev_in - prev_out) if previous is not None else None

    balance = current_balance(df, opening_balance, as_of=min(last_date, month_end))

    last_closed = ref_month - pd.offsets.MonthBegin(1) if partial else ref_month
    window = monthly[monthly.index <= last_closed].tail(burn_window)
    if window.empty and current is not None:
        window = monthly.loc[[ref_month]]
    net_burn = float((window["saidas"] - window["entradas"]).mean()) if not window.empty else 0.0
    avg_out = float(window["saidas"].mean()) if not window.empty else 0.0

    return KPIs(
        data_referencia=min(last_date, month_end),
        mes_referencia=ref_month,
        mes_parcial=partial,
        saldo_atual=balance,
        entradas_mes=entradas,
        saidas_mes=saidas,
        resultado_mes=resultado,
        margem=(resultado / entradas) if entradas > 0 else None,
        var_entradas=_pct_change(entradas, prev_in),
        var_saidas=_pct_change(saidas, prev_out),
        var_resultado=_pct_change(resultado, prev_res),
        consumo_liquido_mensal=net_burn,
        saidas_medias_mensais=avg_out,
        meses_na_media=len(window),
        runway_meses=runway_months(balance, net_burn),
        cobertura_meses=(max(balance, 0.0) / avg_out) if avg_out > 0 else None,
    )


# --------------------------------------------------------------------------- #
# Categorias
# --------------------------------------------------------------------------- #
def category_summary(
    df: pd.DataFrame,
    tipo: Literal["entrada", "saida"] = SAIDA,
    status: str | None = REALIZADO,
    top_n: int | None = None,
) -> pd.DataFrame:
    """
    Total por categoria, do maior para o menor.

    Colunas: categoria, valor, participacao (fração do total). Com ``top_n``,
    as categorias restantes são agrupadas em "Outras categorias".
    """
    base = _by_status(df, status)
    base = base[base["tipo"] == tipo]
    if base.empty:
        return pd.DataFrame({"categoria": pd.Series(dtype="object"),
                             "valor": pd.Series(dtype="float64"),
                             "participacao": pd.Series(dtype="float64")})

    totals = base.groupby("categoria")["valor"].sum().sort_values(ascending=False)
    if top_n and len(totals) > top_n:
        rest = totals.iloc[top_n:].sum()
        totals = pd.concat([totals.iloc[:top_n], pd.Series({OTHERS_LABEL: rest})])
    totals.index.name = "categoria"

    out = totals.rename("valor").reset_index()
    out["participacao"] = out["valor"] / out["valor"].sum()
    return out


def category_types(df: pd.DataFrame) -> dict[str, str]:
    """Mapa categoria -> tipo predominante ('entrada' ou 'saida')."""
    if df.empty:
        return {}
    return df.groupby("categoria")["tipo"].agg(lambda s: s.mode().iat[0]).to_dict()


# --------------------------------------------------------------------------- #
# Orçado vs. realizado
# --------------------------------------------------------------------------- #
BUDGET_COMPARISON_COLUMNS = [
    "grupo", "tipo", "orcado", "realizado", "variacao", "variacao_pct",
    "desvio_desfavoravel_pct", "status",
]


def variance_status(tipo: pd.Series, orcado: pd.Series, realizado: pd.Series) -> pd.Series:
    """
    Semáforo do desvio *desfavorável*:
    gastar acima do orçado (saída) ou receber abaixo (entrada).

    Retorna 'ok', 'atencao', 'critico' ou 'sem_orcamento' (realizado sem orçamento).
    """
    unfavorable = (realizado - orcado).where(tipo == SAIDA, orcado - realizado)
    pct = (unfavorable / orcado).where(orcado > 0)

    status = pd.Series("ok", index=orcado.index, dtype="object")
    status[pct > WARN_THRESHOLD] = "atencao"
    status[pct > CRITICAL_THRESHOLD] = "critico"
    status[(orcado <= 0) & (realizado > 0)] = "sem_orcamento"
    return status


def budget_vs_actual(
    df: pd.DataFrame,
    budget: pd.DataFrame,
    start=None,
    end=None,
    by: Literal["categoria", "mes"] = "categoria",
) -> pd.DataFrame:
    """
    Compara orçamento e realizado, por categoria ou por mês.

    O período padrão vai do primeiro mês do orçamento até o mês de referência
    dos dados, de modo que meses futuros não aparecem como 'não realizados'.

    Colunas: grupo (categoria ou mês), tipo, orcado, realizado, variacao
    (realizado - orçado), variacao_pct, desvio_desfavoravel_pct e status.
    Categorias sem orçamento aparecem com status 'sem_orcamento'.
    """
    empty = pd.DataFrame({c: pd.Series(dtype="object") for c in BUDGET_COMPARISON_COLUMNS})
    ref = reference_date(df)
    if budget.empty or ref is None:
        return empty

    plan = budget.assign(mes=pd.to_datetime(budget["mes"] + "-01"))
    first = _as_month(start) if start is not None else plan["mes"].min()
    last = _as_month(end) if end is not None else _as_month(ref)
    plan = plan[(plan["mes"] >= first) & (plan["mes"] <= last)]

    realized = df[df["status"] == REALIZADO]
    realized = realized.assign(mes=_month_start(realized["data"]))
    realized = realized[(realized["mes"] >= first) & (realized["mes"] <= last)]
    actual = realized.groupby(["mes", "categoria"], as_index=False)["valor"].sum().rename(columns={"valor": "realizado"})

    merged = plan.rename(columns={"valor_orcado": "orcado"}).merge(actual, on=["mes", "categoria"], how="outer")
    merged[["orcado", "realizado"]] = merged[["orcado", "realizado"]].fillna(0.0)
    if merged.empty:
        return empty

    types = category_types(df)
    merged["tipo"] = merged["categoria"].map(types).fillna(SAIDA)
    merged["grupo"] = merged["categoria"] if by == "categoria" else merged["mes"]

    out = merged.groupby(["grupo", "tipo"], as_index=False)[["orcado", "realizado"]].sum()
    out["variacao"] = out["realizado"] - out["orcado"]
    out["variacao_pct"] = (out["variacao"] / out["orcado"]).where(out["orcado"] > 0)
    unfavorable = out["variacao"].where(out["tipo"] == SAIDA, -out["variacao"])
    out["desvio_desfavoravel_pct"] = (unfavorable / out["orcado"]).where(out["orcado"] > 0)
    out["status"] = variance_status(out["tipo"], out["orcado"], out["realizado"])

    sort_cols = ["tipo", "grupo"] if by == "mes" else ["tipo", "orcado"]
    ascending = [True, True] if by == "mes" else [True, False]
    return out.sort_values(sort_cols, ascending=ascending).reset_index(drop=True)[BUDGET_COMPARISON_COLUMNS]
