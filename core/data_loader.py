from __future__ import annotations

import pandas as pd
import streamlit as st

REQUIRED_COLUMNS = ["data", "descricao", "categoria", "conta", "tipo", "valor"]
MAX_UPLOAD_MB = 5
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024


def _sanitizar_texto(valor: str) -> str:
    texto = str(valor).strip()
    if texto.startswith(("=", "+", "-", "@")):
        return "'" + texto
    return texto


def _sample_dataframe() -> pd.DataFrame:
    data = [
        {"data": "2026-01-15", "empresa": "Aurora Soluções Digitais (Demo)", "descricao": "Contrato Mensal", "categoria": "Operacional", "conta": "Banco Principal", "tipo": "receita", "valor": 32000.0, "status": "Aprovado", "cliente_fornecedor": "Cliente Alfa Ltda", "forma_pagamento": "PIX", "observacoes": "Contrato recorrente mensal."},
        {"data": "2026-01-22", "empresa": "Aurora Soluções Digitais (Demo)", "descricao": "Infraestrutura & Cloud", "categoria": "Operacional", "conta": "Banco Principal", "tipo": "despesa", "valor": 14500.0, "status": "Pago", "cliente_fornecedor": "CloudBR", "forma_pagamento": "Boleto", "observacoes": "Servidores e banco de dados."},
        {"data": "2026-02-10", "empresa": "Aurora Soluções Digitais (Demo)", "descricao": "Consultoria Técnica", "categoria": "Operacional", "conta": "Banco Principal", "tipo": "receita", "valor": 35000.0, "status": "Aprovado", "cliente_fornecedor": "Grupo Beta S/A", "forma_pagamento": "TED", "observacoes": "Implantação de automação."},
        {"data": "2026-02-18", "empresa": "Aurora Soluções Digitais (Demo)", "descricao": "Campanha Aquisição", "categoria": "Marketing", "conta": "Caixa", "tipo": "despesa", "valor": 16200.0, "status": "Pago", "cliente_fornecedor": "Agência Impulso", "forma_pagamento": "Cartão Corporativo", "observacoes": "Campanha digital B2B."},
        {"data": "2026-03-12", "empresa": "Aurora Soluções Digitais (Demo)", "descricao": "Projeto Automação", "categoria": "Operacional", "conta": "Banco Principal", "tipo": "receita", "valor": 38000.0, "status": "Aprovado", "cliente_fornecedor": "Indústria Gama", "forma_pagamento": "PIX", "observacoes": "Integração de planilhas e alertas."},
        {"data": "2026-03-25", "empresa": "Aurora Soluções Digitais (Demo)", "descricao": "Equipe & Encargos", "categoria": "Pessoal", "conta": "Banco Principal", "tipo": "despesa", "valor": 19100.0, "status": "Pago", "cliente_fornecedor": "Folha Interna", "forma_pagamento": "Transferência", "observacoes": "Competência mensal."},
    ]
    df = pd.DataFrame(data)
    df["data"] = pd.to_datetime(df["data"])
    return df


@st.cache_data(show_spinner=False)
def load_financial_data(uploaded_file) -> tuple[pd.DataFrame, str]:
    if uploaded_file is None:
        return _sample_dataframe(), "Dados demonstrativos carregados (nenhum arquivo enviado)."

    if getattr(uploaded_file, "size", 0) > MAX_UPLOAD_BYTES:
        raise ValueError(f"Arquivo maior que o limite seguro de {MAX_UPLOAD_MB} MB para demonstração.")

    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)

    name = str(getattr(uploaded_file, "name", "")).lower()
    try:
        if name.endswith(".csv"):
            df = pd.read_csv(uploaded_file)
        elif name.endswith((".xlsx", ".xls")):
            df = pd.read_excel(uploaded_file)
        else:
            raise ValueError("Formato não suportado. Envie um arquivo .csv ou .xlsx.")
    except pd.errors.EmptyDataError as exc:
        raise ValueError("O arquivo enviado está vazio ou não contém colunas válidas.") from exc

    df.columns = [str(col).strip().lower() for col in df.columns]
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Colunas obrigatórias ausentes: {', '.join(missing)}")

    extras_defaults = {
        "status": "Concluído",
        "empresa": "Empresa Demonstrativa",
        "cliente_fornecedor": "Não informado",
        "forma_pagamento": "Transferência / PIX",
        "observacoes": "Sem observações adicionais.",
    }
    for col, default_val in extras_defaults.items():
        if col not in df.columns:
            df[col] = default_val
        df[col] = df[col].fillna(default_val).apply(_sanitizar_texto).replace("", default_val)

    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce").abs()
    df["tipo"] = df["tipo"].astype(str).str.strip().str.lower()
    df["categoria"] = df["categoria"].fillna("Outros").apply(_sanitizar_texto).replace("", "Outros")
    df["conta"] = df["conta"].fillna("Principal").apply(_sanitizar_texto).replace("", "Principal")
    df["descricao"] = df["descricao"].fillna("Sem descrição").apply(_sanitizar_texto).replace("", "Sem descrição")

    df = df.dropna(subset=["data", "valor"])
    df = df[df["tipo"].isin(["receita", "despesa", "entrada", "saida", "saída"])].copy()
    df["tipo"] = df["tipo"].replace({
        "entrada": "receita",
        "saida": "despesa",
        "saída": "despesa",
    })
    df = df.sort_values("data").reset_index(drop=True)
    return df, f"Arquivo '{uploaded_file.name}' validado com segurança ({len(df)} lançamentos)."