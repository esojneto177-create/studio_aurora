import streamlit as st

from core.data_loader import load_financial_data
from core.metrics import compute_kpis, expenses_by_category, filter_transactions, monthly_cashflow
from theme import apply_theme
from ui.components import (
    record_state_step,
    render_cashflow_chart,
    render_category_donut,
    render_header,
    render_kpis,
    render_recent_transactions,
    render_sidebar,
)

st.set_page_config(
    page_title="Studio Aurora",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_theme()

uploaded_preview = st.session_state.get("uploaded_csv_cache")
base_df, status_msg = load_financial_data(uploaded_preview)

uploaded_file, start_date, end_date, categories, accounts = render_sidebar(base_df, status_msg)

if uploaded_file is not None:
    st.session_state["uploaded_csv_cache"] = uploaded_file
    try:
        base_df, status_msg = load_financial_data(uploaded_file)
    except ValueError as exc:
        st.error(str(exc))

filtered_df = filter_transactions(base_df, start_date, end_date, categories, accounts)
kpis = compute_kpis(filtered_df)
monthly_df = monthly_cashflow(filtered_df)
cat_df = expenses_by_category(filtered_df)

render_header(
    "STUDIO AURORA",
    "Painel financeiro interativo • Fluxo de caixa, categorias e lançamentos",
)
render_kpis(kpis)

col_left, col_right = st.columns([1.65, 1])
with col_left:
    render_cashflow_chart(monthly_df)
with col_right:
    render_category_donut(cat_df)

render_recent_transactions(filtered_df)
record_state_step()