from __future__ import annotations

from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from theme import PALETTE, format_brl

MAX_UNDO_STEPS = 6


def build_whatsapp_support_url(phone_digits: str, message: str) -> str:
    clean_phone = "".join(ch for ch in phone_digits if ch.isdigit())
    encoded_msg = quote(message.strip())
    if clean_phone:
        return f"https://wa.me/{clean_phone}?text={encoded_msg}"
    return f"https://wa.me/?text={encoded_msg}"


def init_history_state(df: pd.DataFrame) -> None:
    min_date = df["data"].min().date()
    max_date = df["data"].max().date()
    all_categories = sorted(df["categoria"].unique().tolist())
    all_accounts = sorted(df["conta"].unique().tolist())
    data_sig = (len(df), str(min_date), str(max_date), tuple(all_categories), tuple(all_accounts))

    if st.session_state.get("data_sig") != data_sig:
        st.session_state["data_sig"] = data_sig
        st.session_state["filtro_periodo"] = (min_date, max_date)
        st.session_state["filtro_categorias"] = all_categories
        st.session_state["filtro_contas"] = all_accounts
        st.session_state["transacao_isolada"] = "Todas (visão geral)"
        st.session_state["undo_stack"] = []
        st.session_state["last_snapshot"] = None

    if "undo_stack" not in st.session_state:
        st.session_state["undo_stack"] = []
    if "last_snapshot" not in st.session_state:
        st.session_state["last_snapshot"] = None


def _current_snapshot() -> dict:
    return {
        "filtro_periodo": st.session_state.get("filtro_periodo"),
        "filtro_categorias": list(st.session_state.get("filtro_categorias", [])),
        "filtro_contas": list(st.session_state.get("filtro_contas", [])),
        "transacao_isolada": st.session_state.get("transacao_isolada", "Todas (visão geral)"),
    }


def record_state_step() -> None:
    atual = _current_snapshot()
    ultimo = st.session_state.get("last_snapshot")
    if ultimo is None:
        st.session_state["last_snapshot"] = atual
        return
    if atual != ultimo:
        pilha = st.session_state.get("undo_stack", [])
        pilha.append(ultimo)
        if len(pilha) > MAX_UNDO_STEPS:
            pilha = pilha[-MAX_UNDO_STEPS:]
        st.session_state["undo_stack"] = pilha
        st.session_state["last_snapshot"] = atual


def _apply_undo_step() -> None:
    pilha = st.session_state.get("undo_stack", [])
    if not pilha:
        return
    anterior = pilha.pop()
    st.session_state["undo_stack"] = pilha
    st.session_state["filtro_periodo"] = anterior["filtro_periodo"]
    st.session_state["filtro_categorias"] = anterior["filtro_categorias"]
    st.session_state["filtro_contas"] = anterior["filtro_contas"]
    st.session_state["transacao_isolada"] = anterior["transacao_isolada"]
    st.session_state["last_snapshot"] = anterior


def render_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="aurora-topbar">
            <div class="aurora-topbar-inner">
                <div class="aurora-badge">A</div>
                <div class="aurora-title-group">
                    <div class="aurora-title">{title}</div>
                    <div class="aurora-subtitle">{subtitle}</div>
                </div>
            </div>
            <div class="aurora-infinite-bar"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar(df: pd.DataFrame, status_msg: str):
    init_history_state(df)

    with st.sidebar:
        st.markdown("### CONFIGURAÇÕES & FILTROS")
        uploaded = st.file_uploader(
            "Carregar dados (CSV / XLSX)",
            type=["csv", "xlsx", "xls"],
        )

        pilha = st.session_state.get("undo_stack", [])
        qtd_passos = len(pilha)
        st.button(
            f"↩ Voltar / Desfazer ({qtd_passos}/{MAX_UNDO_STEPS})",
            on_click=_apply_undo_step,
            disabled=(qtd_passos == 0),
            use_container_width=True,
            help="Desfaz até as últimas 6 alterações de filtro ou seleção.",
        )

        min_date = df["data"].min().date()
        max_date = df["data"].max().date()
        date_range = st.date_input(
            "Período",
            min_value=min_date,
            max_value=max_date,
            key="filtro_periodo",
        )

        if isinstance(date_range, tuple) and len(date_range) == 2:
            start_date, end_date = date_range
        else:
            start_date = end_date = min_date

        all_categories = sorted(df["categoria"].unique().tolist())
        selected_categories = st.multiselect(
            "Categorias",
            options=all_categories,
            key="filtro_categorias",
        )

        all_accounts = sorted(df["conta"].unique().tolist())
        selected_accounts = st.multiselect(
            "Contas",
            options=all_accounts,
            key="filtro_contas",
        )

        st.button("Atualizar Métricas", use_container_width=True)

        st.divider()
        st.caption("Status")
        st.write(status_msg)

        st.divider()
        st.caption("Atendimento & Demonstração")
        support_url = build_whatsapp_support_url(
            phone_digits="",
            message="Olá! Vi o painel Studio Aurora e gostaria de solicitar uma demonstração.",
        )
        whatsapp_svg = '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M20.52 3.48A11.82 11.82 0 0 0 12.04 0C5.46 0 .1 5.36.1 11.94c0 2.1.55 4.15 1.6 5.96L0 24l6.28-1.65a11.9 11.9 0 0 0 5.76 1.47h.01c6.58 0 11.94-5.36 11.94-11.94 0-3.19-1.24-6.19-3.47-8.4zm-8.48 18.33h-.01a9.9 9.9 0 0 1-5.05-1.38l-.36-.21-3.73.98 1-3.64-.24-.37a9.88 9.88 0 0 1-1.52-5.27c0-5.46 4.45-9.91 9.92-9.91 2.65 0 5.13 1.03 7 2.9a9.84 9.84 0 0 1 2.9 7c0 5.46-4.45 9.91-9.92 9.91zm5.44-7.42c-.3-.15-1.77-.87-2.04-.97-.27-.1-.47-.15-.67.15-.2.3-.77.97-.95 1.17-.17.2-.35.22-.65.07-.3-.15-1.26-.46-2.4-1.48-.89-.79-1.49-1.77-1.66-2.07-.17-.3-.02-.46.13-.61.13-.13.3-.35.45-.52.15-.17.2-.3.3-.5.1-.2.05-.37-.02-.52-.07-.15-.67-1.62-.92-2.22-.24-.58-.49-.5-.67-.51h-.57c-.2 0-.52.07-.8.37-.27.3-1.05 1.02-1.05 2.5s1.07 2.9 1.22 3.1c.15.2 2.11 3.22 5.11 4.52.71.31 1.27.49 1.7.63.72.23 1.37.2 1.89.12.58-.09 1.77-.72 2.02-1.42.25-.7.25-1.3.17-1.42-.07-.12-.27-.2-.57-.35z"/></svg>'
        botao_html = f'<a href="{support_url}" target="_blank" rel="noopener noreferrer" style="display:flex;align-items:center;justify-content:center;gap:8px;padding:0.55rem 0.9rem;border-radius:0.5rem;background-color:#25D366;color:#0b141a;font-weight:600;text-decoration:none;width:100%;box-sizing:border-box;">{whatsapp_svg}<span>Falar no WhatsApp</span></a>'
        st.markdown(botao_html, unsafe_allow_html=True)

    return uploaded, start_date, end_date, selected_categories, selected_accounts


def render_kpis(kpis: dict[str, float], target_margin: float = 35.0) -> None:
    c1, c2, c3, c4 = st.columns(4)

    cards = [
        (c1, "RECEITAS TOTAIS", format_brl(kpis["revenues"]), "Entradas no período selecionado"),
        (c2, "DESPESAS TOTAIS", format_brl(kpis["expenses"]), "Saídas consolidadas"),
        (c3, "SALDO LÍQUIDO", format_brl(kpis["net_balance"]), "Receitas menos despesas"),
        (
            c4,
            "MARGEM OPERACIONAL",
            f"{kpis['margin']:.1f}%".replace(".", ","),
            f"Meta de referência: {target_margin:.0f}%",
        ),
    ]

    for col, title, value, sub in cards:
        with col:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-title">{title}</div>
                    <div class="kpi-value">{value}</div>
                    <div class="kpi-sub">{sub}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_cashflow_chart(monthly_df: pd.DataFrame) -> None:
    st.markdown('<div class="section-box">', unsafe_allow_html=True)
    st.markdown("**FLUXO DE CAIXA MENSAL (ENTRADAS VS SAÍDAS)**")

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=monthly_df["mes_label"],
            y=monthly_df["receitas"],
            name="Receitas",
            marker_color=PALETTE["revenue"],
        )
    )
    fig.add_trace(
        go.Bar(
            x=monthly_df["mes_label"],
            y=monthly_df["despesas"],
            name="Despesas",
            marker_color=PALETTE["expense"],
        )
    )
    fig.add_trace(
        go.Scatter(
            x=monthly_df["mes_label"],
            y=monthly_df["saldo_acumulado"],
            name="Saldo Acumulado",
            mode="lines+markers",
            line=dict(color=PALETTE["balance"], width=2.5),
        )
    )

    fig.update_layout(
        barmode="group",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=PALETTE["text"]),
        legend=dict(orientation="h", y=-0.2),
        margin=dict(l=10, r=10, t=20, b=10),
        height=320,
    )
    st.plotly_chart(fig, use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)


def render_category_donut(cat_df: pd.DataFrame) -> None:
    st.markdown('<div class="section-box">', unsafe_allow_html=True)
    st.markdown("**DISTRIBUIÇÃO DE DESPESAS POR CATEGORIA**")

    if cat_df.empty:
        st.info("Sem despesas no recorte atual.")
    else:
        fig = go.Figure(
            data=[
                go.Pie(textposition="inside"
                    labels=cat_df["categoria"],
                    values=cat_df["valor"],
                    hole=0.58,
                    textinfo="percent+label",
                )
            ]
        )
        fig.update_layout(
            showlegend=False,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color=PALETTE["text"]),
            margin=dict(l=10, r=10, t=20, b=10),
            height=320,
        )
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("</div>", unsafe_allow_html=True)


def _render_transaction_mini_chart(item: pd.Series, df: pd.DataFrame) -> None:
    valor_atual = float(item["valor"])
    media_categoria = float(df.loc[df["categoria"] == item["categoria"], "valor"].mean())
    media_conta = float(df.loc[df["conta"] == item["conta"], "valor"].mean())

    labels = [
        "Esta transação",
        f"Média ({item['categoria']})",
        f"Média ({item['conta']})",
    ]
    values = [valor_atual, media_categoria, media_conta]
    cores = [
        PALETTE["revenue"] if item["tipo"] == "receita" else PALETTE["expense"],
        PALETTE["balance"],
        "#64748B",
    ]

    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                marker_color=cores,
                text=[format_brl(v) for v in values],
                textposition="outside",
            )
        ]
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=PALETTE["text"]),
        yaxis=dict(showgrid=True, gridcolor="rgba(148,163,184,0.18)"),
        margin=dict(l=10, r=10, t=28, b=10),
        height=230,
    )
    st.plotly_chart(fig, use_container_width=True)


def render_recent_transactions(df: pd.DataFrame, limit: int = 24) -> None:
    st.markdown('<div class="section-box">', unsafe_allow_html=True)
    st.markdown("**ÚLTIMAS TRANSAÇÕES (CLIQUE NA LINHA PARA DETALHAR)**")

    if df.empty:
        st.info("Nenhuma transação encontrada para os filtros selecionados.")
        st.markdown("</div>", unsafe_allow_html=True)
        return

    recent = df.sort_values("data", ascending=False).head(limit).copy().reset_index(drop=True)
    recent["Data"] = recent["data"].dt.strftime("%d/%m/%Y")
    recent["Valor_Fmt"] = recent["valor"].apply(format_brl)
    recent["etiqueta"] = recent.apply(
        lambda r: f"{r['Data']} • {r['descricao']} ({r['Valor_Fmt']})",
        axis=1,
    )

    display_df = recent[["Data", "descricao", "categoria", "conta", "Valor_Fmt", "status"]].rename(
        columns={
            "descricao": "Descrição",
            "categoria": "Categoria",
            "conta": "Conta",
            "Valor_Fmt": "Valor",
            "status": "Status",
        }
    )

    event = st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="tabela_transacoes_recentes",
    )

    selected_rows = event.selection.rows if hasattr(event, "selection") else []

    if selected_rows:
        idx = selected_rows[0]
        if 0 <= idx < len(recent):
            item = recent.iloc[idx]
            st.session_state["transacao_isolada"] = item["etiqueta"]
            tipo_label = "Entrada (Receita)" if item["tipo"] == "receita" else "Saída (Despesa)"

            st.divider()
            st.markdown("#### Ficha Completa da Transação Selecionada")
            col_info, col_chart = st.columns([1.25, 1])

            with col_info:
                d1, d2 = st.columns(2)
                with d1:
                    st.write("**Empresa:**", item.get("empresa", "Empresa Demonstrativa"))
                    st.write("**Cliente / Fornecedor:**", item.get("cliente_fornecedor", "Não informado"))
                    st.write("**Data:**", item["Data"])
                    st.write("**Tipo:**", tipo_label)
                with d2:
                    st.write("**Descrição:**", item["descricao"])
                    st.write("**Categoria:**", item["categoria"])
                    st.write("**Conta:**", item["conta"])
                    st.write("**Valor:**", item["Valor_Fmt"])

                st.write("**Status / Pagamento:**", f"{item['status']} • {item.get('forma_pagamento', 'PIX / TED')}")
                st.info(f"**Observações:** {item.get('observacoes', 'Sem observações adicionais.')}")

            with col_chart:
                st.caption("Comparativo de valor (transação x médias)")
                _render_transaction_mini_chart(item, df)
    else:
        st.session_state["transacao_isolada"] = "Todas (visão geral)"
        st.caption("Dica: clique em qualquer linha da tabela acima para isolar os detalhes e ver o gráfico comparativo.")

    st.markdown("</div>", unsafe_allow_html=True)
