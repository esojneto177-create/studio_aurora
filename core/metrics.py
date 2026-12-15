from __future__ import annotations

import pandas as pd


def filter_transactions(
    df: pd.DataFrame,
    start_date,
    end_date,
    categories: list[str],
    accounts: list[str],
) -> pd.DataFrame:
    if df.empty:
        return df.copy()

    mask = (df["data"].dt.date >= start_date) & (df["data"].dt.date <= end_date)
    if categories:
        mask &= df["categoria"].isin(categories)
    if accounts:
        mask &= df["conta"].isin(accounts)

    return df.loc[mask].sort_values("data").copy()


def compute_kpis(df: pd.DataFrame) -> dict[str, float]:
    revenues = float(df.loc[df["tipo"] == "receita", "valor"].sum())
    expenses = float(df.loc[df["tipo"] == "despesa", "valor"].sum())
    net_balance = revenues - expenses
    margin = ((net_balance / revenues) * 100) if revenues > 0 else 0.0
    return {
        "revenues": revenues,
        "expenses": expenses,
        "net_balance": net_balance,
        "margin": margin,
    }


def monthly_cashflow(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["mes_label", "receitas", "despesas", "saldo_acumulado"])

    temp = df.copy()
    temp["data"] = pd.to_datetime(temp["data"], errors="coerce")
    temp = temp.dropna(subset=["data"])
    if temp.empty:
        return pd.DataFrame(columns=["mes_label", "receitas", "despesas", "saldo_acumulado"])

    temp["valor"] = pd.to_numeric(temp["valor"], errors="coerce").fillna(0.0)
    temp["mes_periodo"] = temp["data"].dt.to_period("M")
    tipo_limpo = temp["tipo"].astype(str).str.strip().str.lower()

    receitas_mes = (
        temp.loc[tipo_limpo.isin(["receita", "receitas", "entrada", "entradas"])]
        .groupby("mes_periodo")["valor"]
        .sum()
    )
    despesas_mes = (
        temp.loc[tipo_limpo.isin(["despesa", "despesas", "saida", "saidas", "saída", "saídas"])]
        .groupby("mes_periodo")["valor"]
        .sum()
    )

    todos_meses = sorted(temp["mes_periodo"].unique())
    grouped = pd.DataFrame(index=pd.PeriodIndex(todos_meses, freq="M"))
    grouped["receitas"] = receitas_mes.reindex(grouped.index, fill_value=0.0).astype(float)
    grouped["despesas"] = despesas_mes.reindex(grouped.index, fill_value=0.0).astype(float)

    grouped["saldo_liquido_mes"] = grouped["receitas"] - grouped["despesas"]
    grouped["saldo_acumulado"] = grouped["saldo_liquido_mes"].cumsum()
    grouped["mes_label"] = grouped.index.to_timestamp().strftime("%b/%y")
    return grouped.reset_index(drop=True)


def expenses_by_category(df: pd.DataFrame) -> pd.DataFrame:
    exp = df[df["tipo"] == "despesa"]
    if exp.empty:
        return pd.DataFrame(columns=["categoria", "valor"])
    return (
        exp.groupby("categoria", as_index=False)["valor"]
        .sum()
        .sort_values("valor", ascending=False)
    )