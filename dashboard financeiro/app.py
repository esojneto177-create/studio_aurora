import streamlit as st
import pandas as pd
from files import data_loader
import metrics

# Configuração da página
st.set_page_config(page_title="Dashboard Financeiro", layout="wide")
st.title("📊 Meu Dashboard Financeiro")

# Carregamento de dados usando as funções reais do data_loader.py
try:
    df_transacoes = data_loader.get_transactions()
    df_orcamento = data_loader.get_budget()
except Exception as e:
    st.error(f"Erro ao carregar dados: {e}")
    st.info("Confira se os arquivos CSV de exemplo existem na pasta 'data' ou na pasta 'files'.")
    st.stop()

# Cálculo de métricas básicas usando as funções reais do metrics.py
saldo_atual = metrics.current_balance(df_transacoes)
realizado = df_transacoes[df_transacoes["status"] == metrics.REALIZADO]
total_entradas = float(realizado.loc[realizado["tipo"] == metrics.ENTRADA, "valor"].sum())
total_saidas = float(realizado.loc[realizado["tipo"] == metrics.SAIDA, "valor"].sum())

# Exibição dos KPIs em reais (R$)
col1, col2, col3 = st.columns(3)
col1.metric("Saldo Atual", f"R$ {saldo_atual:,.2f}")
col2.metric("Entradas", f"R$ {total_entradas:,.2f}")
col3.metric("Saídas", f"R$ {total_saidas:,.2f}")

st.divider()

# Exibição de Gráficos e Tabelas
st.subheader("Visão Geral das Transações")
tab1, tab2 = st.tabs(["Gráfico de Gastos", "Tabela de Dados"])

with tab1:
    if not df_transacoes.empty and {"valor", "categoria", "tipo"}.issubset(df_transacoes.columns):
        gastos = (
            df_transacoes[df_transacoes["tipo"] == metrics.SAIDA]
            .groupby("categoria")["valor"]
            .sum()
        )
        if not gastos.empty:
            st.bar_chart(gastos)
        else:
            st.write("Nenhuma saída encontrada para gerar o gráfico.")
    else:
        st.write("Dados insuficientes para gerar o gráfico.")

with tab2:
    st.dataframe(df_transacoes)