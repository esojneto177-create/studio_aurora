"""
Dashboard financeiro / explorador de dados - ETAPA 2
Upload/arrastar CSV (incluindo CSV do Excel) + filtros em cascata + gráficos automáticos.

Como rodar (no terminal do PyCharm):
    streamlit run app_simples.py
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

# ---------------------------------------------------------------------------
# 1) CONFIGURAÇÕES PADRÃO (usadas quando nenhum arquivo é arrastado)
# ---------------------------------------------------------------------------
try:
    PASTA_DO_PROJETO = Path(_file_).resolve().parent
except NameError:
    PASTA_DO_PROJETO = Path.cwd()

ARQUIVO_CSV_PADRAO = PASTA_DO_PROJETO / "metadata.csv"

SEPARADOR_PADRAO = ","
CODIFICACAO_PADRAO = "utf-8"
COLUNA_DATA = ""  # ex.: "data" (se existir no CSV, ativa o filtro de datas)

COLUNAS_FILTRO_CASCATA = ["dataset_name", "suffix", "file_name"]
COLUNA_EIXO_X_GRAFICO_1 = "dataset_name"
COLUNA_VALOR_GRAFICO_1 = "bytes"
COLUNA_EIXO_GRAFICO_2 = "suffix"

OPCAO_TODAS = "Choose an option"

# ---------------------------------------------------------------------------
# 2) CONFIGURAÇÃO DA PÁGINA
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Dashboard Financeiro", page_icon="📊", layout="wide")


# ---------------------------------------------------------------------------
# 3) LEITURA INTELIGENTE DE CSV (suporta vírgula, ponto e vírgula e Excel)
# ---------------------------------------------------------------------------
def _ler_com_fallback(fonte, sep_preferido: str, encoding_preferido: str) -> pd.DataFrame:
    separadores = [sep_preferido] + [s for s in [";", ",", "\t"] if s != sep_preferido]
    codificacoes = [encoding_preferido] + [
        c for c in ["utf-8-sig", "utf-8", "latin1", "cp1252"] if c != encoding_preferido
    ]

    ultimo_erro = None
    for enc in codificacoes:
        for sep in separadores:
            try:
                if hasattr(fonte, "seek"):
                    fonte.seek(0)
                df_teste = pd.read_csv(fonte, sep=sep, encoding=enc)
                # Se veio só 1 coluna mas há ';' ou ',' nela, tenta o próximo separador
                if len(df_teste.columns) == 1 and sep != ";":
                    nome_col = str(df_teste.columns[0])
                    if ";" in nome_col:
                        continue
                return df_teste
            except Exception as exc:
                ultimo_erro = exc

    raise ultimo_erro if ultimo_erro else ValueError("Não foi possível ler o CSV.")


@st.cache_data
def ler_csv_de_caminho(caminho_csv: Path, sep: str, encoding: str) -> pd.DataFrame:
    return _ler_com_fallback(caminho_csv, sep, encoding)


@st.cache_data
def ler_csv_de_upload(arquivo_bytes: bytes, sep: str, encoding: str) -> pd.DataFrame:
    import io

    return _ler_com_fallback(io.BytesIO(arquivo_bytes), sep, encoding)


def preparar_datas(df_base: pd.DataFrame, coluna_data: str) -> pd.DataFrame:
    df_out = df_base.copy()
    if coluna_data and coluna_data in df_out.columns:
        df_out[coluna_data] = pd.to_datetime(df_out[coluna_data], errors="coerce")
    return df_out


# ---------------------------------------------------------------------------
# 4) CABEÇALHO + ARRASTAR / UPLOAD DE CSV
# ---------------------------------------------------------------------------
st.title("📊 Dashboard Financeiro")
st.caption("Studio Aurora · arraste um CSV (inclusive exportado do Excel) ou use o padrão")

arquivo_enviado = st.file_uploader(
    "Upload a file",
    type=["csv"],
    help="Arraste um arquivo .csv aqui ou clique em Browse files para selecionar.",
)

if arquivo_enviado is not None:
    df = ler_csv_de_upload(arquivo_enviado.getvalue(), SEPARADOR_PADRAO, CODIFICACAO_PADRAO)
    origem_dados = f"Arquivo carregado: {arquivo_enviado.name}"
else:
    if not ARQUIVO_CSV_PADRAO.exists():
        st.error(
            f"Arquivo não encontrado: {ARQUIVO_CSV_PADRAO.name}. "
            f"Arraste um CSV acima ou coloque o arquivo na pasta '{PASTA_DO_PROJETO.name}'."
        )
        st.stop()
    df = ler_csv_de_caminho(ARQUIVO_CSV_PADRAO, SEPARADOR_PADRAO, CODIFICACAO_PADRAO)
    origem_dados = f"Arquivo local: {ARQUIVO_CSV_PADRAO.name}"

df = preparar_datas(df, COLUNA_DATA)

if df.empty:
    st.warning("O arquivo CSV está vazio.")
    st.stop()

# ---------------------------------------------------------------------------
# 5) BARRA LATERAL: FILTROS EM CASCATA
# ---------------------------------------------------------------------------
st.sidebar.header("Choose your filter:")

colunas_filtro_ativas = [c for c in COLUNAS_FILTRO_CASCATA if c in df.columns]

if not colunas_filtro_ativas:
    # Para qualquer CSV novo (ex.: planilha financeira), pega até 3 colunas de texto/categoria
    candidatas = [
        c for c in df.columns if df[c].dtype == "object" or str(df[c].dtype) == "string"
    ]
    colunas_filtro_ativas = candidatas[:3] if candidatas else list(df.columns[:2])

df_filtrado = df.copy()

for idx, coluna in enumerate(colunas_filtro_ativas):
    opcoes_disponiveis = sorted(
        df_filtrado[coluna].dropna().astype(str).unique().tolist()
    )
    rotulo = f"Pick {coluna.replace('_', ' ')}"
    escolha = st.sidebar.selectbox(
        rotulo,
        options=[OPCAO_TODAS] + opcoes_disponiveis,
        index=0,
        key=f"filtro_{origem_dados}{idx}{coluna}",
    )
    if escolha != OPCAO_TODAS:
        df_filtrado = df_filtrado[df_filtrado[coluna].astype(str) == escolha]

# ---------------------------------------------------------------------------
# 6) FILTRO DE DATAS (se existir coluna de data válida)
# ---------------------------------------------------------------------------
if COLUNA_DATA and COLUNA_DATA in df_filtrado.columns:
    datas_validas = df_filtrado[COLUNA_DATA].dropna()
    if not datas_validas.empty:
        data_min = datas_validas.min().date()
        data_max = datas_validas.max().date()

        col_data_inicio, col_data_fim = st.columns(2)
        with col_data_inicio:
            data_inicio = st.date_input(
                "Start Date", value=data_min, min_value=data_min, max_value=data_max
            )
        with col_data_fim:
            data_fim = st.date_input(
                "End Date", value=data_max, min_value=data_min, max_value=data_max
            )

        if data_inicio <= data_fim:
            mascara_data = (df_filtrado[COLUNA_DATA].dt.date >= data_inicio) & (
                df_filtrado[COLUNA_DATA].dt.date <= data_fim
            )
            df_filtrado = df_filtrado[mascara_data]
        else:
            st.warning("A 'Start Date' deve ser anterior ou igual à 'End Date'.")

# ---------------------------------------------------------------------------
# 7) TABELA + INTERPRETAÇÃO NOS GRÁFICOS
# ---------------------------------------------------------------------------
st.caption(origem_dados)

if df_filtrado.empty:
    st.warning("Nenhum registro encontrado com os filtros selecionados.")
    st.stop()

st.write(f"Mostrando *{len(df_filtrado)}* de {len(df)} registros.")
st.dataframe(df_filtrado, hide_index=True, width="stretch")

st.divider()
st.subheader("Visualizações interativas")

colunas_numericas = df_filtrado.select_dtypes(include="number").columns.tolist()
colunas_categoricas = [c for c in df_filtrado.columns if c not in colunas_numericas]

eixo_x_1 = (
    COLUNA_EIXO_X_GRAFICO_1
    if COLUNA_EIXO_X_GRAFICO_1 in df_filtrado.columns
    else (colunas_categoricas[0] if colunas_categoricas else df_filtrado.columns[0])
)
coluna_valor = (
    COLUNA_VALOR_GRAFICO_1
    if COLUNA_VALOR_GRAFICO_1 in colunas_numericas
    else (colunas_numericas[0] if colunas_numericas else None)
)
eixo_2 = (
    COLUNA_EIXO_GRAFICO_2
    if COLUNA_EIXO_GRAFICO_2 in df_filtrado.columns
    else (
        colunas_categoricas[1]
        if len(colunas_categoricas) > 1
        else (colunas_categoricas[0] if colunas_categoricas else df_filtrado.columns[0])
    )
)

col_esq, col_dir = st.columns(2)

with col_esq:
    if coluna_valor:
        df_g1 = (
            df_filtrado.groupby(eixo_x_1, as_index=False)[coluna_valor]
            .sum()
            .sort_values(coluna_valor, ascending=False)
            .head(15)
        )
        fig_barras = px.bar(
            df_g1,
            x=eixo_x_1,
            y=coluna_valor,
            title=f"{coluna_valor} por {eixo_x_1}",
            text_auto=".2s",
        )
    else:
        df_g1 = (
            df_filtrado.groupby(eixo_x_1, as_index=False)
            .size()
            .rename(columns={"size": "quantidade"})
            .sort_values("quantidade", ascending=False)
            .head(15)
        )
        fig_barras = px.bar(
            df_g1,
            x=eixo_x_1,
            y="quantidade",
            title=f"Quantidade por {eixo_x_1}",
            text_auto=True,
        )

    fig_barras.update_layout(xaxis_tickangle=-35, margin=dict(t=50, b=60))
    st.plotly_chart(fig_barras, width="stretch")

with col_dir:
    if coluna_valor:
        df_g2 = (
            df_filtrado.groupby(eixo_2, as_index=False)[coluna_valor]
            .sum()
            .sort_values(coluna_valor, ascending=False)
        )
        fig_rosca = px.pie(
            df_g2,
            names=eixo_2,
            values=coluna_valor,
            hole=0.45,
            title=f"Distribuição de {coluna_valor} por {eixo_2}",
        )
    else:
        df_g2 = (
            df_filtrado.groupby(eixo_2, as_index=False)
            .size()
            .rename(columns={"size": "quantidade"})
        )
        fig_rosca = px.pie(
            df_g2,
            names=eixo_2,
            values="quantidade",
            hole=0.45,
            title=f"Distribuição por {eixo_2}",
        )

    fig_rosca.update_layout(margin=dict(t=50, b=40))
    st.plotly_chart(fig_rosca, width="stretch")