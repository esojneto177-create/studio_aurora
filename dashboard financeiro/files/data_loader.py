"""
Carregamento, validação e cache dos dados do dashboard.

Camadas:
    1. Funções puras (sem Streamlit): ler arquivo -> normalizar -> validar.
       São fáceis de testar com pytest.
    2. Funções com `st.cache_data`: evitam reler/revalidar o mesmo arquivo.
    3. Estado da sessão: guarda os dados enviados pelo cliente e permite
       voltar aos dados de exemplo.

Formatos aceitos no upload: .csv (separador ; , ou tab; UTF-8 ou Latin-1),
.xlsx e .xlsm. Números no padrão brasileiro (1.234,56) ou internacional
(1234.56) e datas em AAAA-MM-DD ou DD/MM/AAAA.
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import streamlit as st

# --------------------------------------------------------------------------- #
# Constantes
# --------------------------------------------------------------------------- #
HERE = Path(__file__).resolve().parent
_ALT_DATA_DIR = HERE.parent / "data"
DATA_DIR = HERE if (HERE / "sample_transactions.csv").exists() else _ALT_DATA_DIR

SAMPLE_TRANSACTIONS_PATH = DATA_DIR / "sample_transactions.csv"
SAMPLE_BUDGET_PATH = DATA_DIR / "sample_budget.csv"
TEMPLATE_PATH = DATA_DIR / "template_importacao.csv"

TRANSACTION_COLUMNS = ["data", "descricao", "valor", "tipo", "categoria", "conta", "status"]
BUDGET_COLUMNS = ["mes", "categoria", "valor_orcado"]

DEFAULT_CATEGORY = "Sem categoria"
DEFAULT_ACCOUNT = "Conta Corrente"
DEFAULT_STATUS = "realizado"

# Saldo em caixa antes da primeira transação dos dados de exemplo (Studio Aurora).
DEFAULT_OPENING_BALANCE = 75_000.00

MAX_ROWS = 200_000
MAX_FILE_MB = 10
ROWS_SHOWN_IN_ERRORS = 5

# Nomes alternativos aceitos nos cabeçalhos (já sem acento e em minúsculas)
_COLUMN_ALIASES = {
    "date": "data", "dt": "data", "data lancamento": "data", "data da transacao": "data",
    "descricao": "descricao", "description": "descricao", "historico": "descricao",
    "lancamento": "descricao",
    "valor": "valor", "amount": "valor", "value": "valor", "valor (r$)": "valor",
    "tipo": "tipo", "type": "tipo", "natureza": "tipo",
    "categoria": "categoria", "category": "categoria",
    "conta": "conta", "account": "conta", "banco": "conta",
    "status": "status", "situacao": "status",
    "mes": "mes", "month": "mes", "competencia": "mes",
    "valor_orcado": "valor_orcado", "valor orcado": "valor_orcado", "orcado": "valor_orcado",
    "orcamento": "valor_orcado", "budget": "valor_orcado",
}

_TIPO_MAP = {
    "entrada": "entrada", "entradas": "entrada", "receita": "entrada", "credito": "entrada",
    "c": "entrada", "in": "entrada", "recebimento": "entrada",
    "saida": "saida", "saidas": "saida", "despesa": "saida", "debito": "saida",
    "d": "saida", "out": "saida", "gasto": "saida", "pagamento": "saida",
}

_STATUS_MAP = {
    "realizado": "realizado", "pago": "realizado", "paga": "realizado",
    "recebido": "realizado", "efetivado": "realizado", "liquidado": "realizado",
    "concluido": "realizado",
    "previsto": "previsto", "prevista": "previsto", "pendente": "previsto",
    "agendado": "previsto", "a pagar": "previsto", "a receber": "previsto",
    "futuro": "previsto", "provisionado": "previsto",
}


# --------------------------------------------------------------------------- #
# Tipos
# --------------------------------------------------------------------------- #
class DataLoadError(ValueError):
    """Erro de leitura com mensagem amigável para exibir ao usuário."""


@dataclass
class ValidationResult:
    """Resultado da validação: dados limpos + mensagens para a interface."""

    data: pd.DataFrame
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def empty_transactions() -> pd.DataFrame:
    return pd.DataFrame({
        "data": pd.Series(dtype="datetime64[ns]"),
        "descricao": pd.Series(dtype="object"),
        "valor": pd.Series(dtype="float64"),
        "tipo": pd.Series(dtype="object"),
        "categoria": pd.Series(dtype="object"),
        "conta": pd.Series(dtype="object"),
        "status": pd.Series(dtype="object"),
    })


def empty_budget() -> pd.DataFrame:
    return pd.DataFrame({
        "mes": pd.Series(dtype="object"),
        "categoria": pd.Series(dtype="object"),
        "valor_orcado": pd.Series(dtype="float64"),
    })


# --------------------------------------------------------------------------- #
# Utilidades de normalização
# --------------------------------------------------------------------------- #
def _normalize_text(value: str) -> str:
    """Minúsculas, sem acentos e sem espaços nas pontas."""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.strip().lower()


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    renamed = {col: _COLUMN_ALIASES.get(_normalize_text(col), _normalize_text(col)) for col in df.columns}
    df = df.rename(columns=renamed)
    return df.loc[:, ~df.columns.duplicated()]  # mantém a primeira se houver repetidas


def _clean_strings(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for col in columns:
        df[col] = df[col].fillna("").astype(str).str.strip()
    return df


def _to_number(text: str) -> float:
    """
    Converte texto em número aceitando 'R$ 1.234,56', '1234.56', '(500,00)' e '-500'.
    Retorna NaN quando não é possível interpretar.

    Observação: um único ponto seguido de exatamente 3 dígitos (ex.: '1.500')
    é lido como separador de milhar.
    """
    t = text.replace("R$", "").replace("\u00a0", "").replace(" ", "")
    if not t:
        return float("nan")

    negative = False
    if t.startswith("(") and t.endswith(")"):
        negative, t = True, t[1:-1]
    if t.startswith("-"):
        negative, t = True, t[1:]
    elif t.endswith("-"):
        negative, t = True, t[:-1]
    t = t.lstrip("+")

    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):  # 1.234,56
            t = t.replace(".", "").replace(",", ".")
        else:  # 1,234.56
            t = t.replace(",", "")
    elif t.count(",") > 1:  # 1,234,567
        t = t.replace(",", "")
    elif "," in t:  # 1234,56
        t = t.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):  # 1.234 ou 1.234.567
        t = t.replace(".", "")

    if not re.fullmatch(r"\d+(\.\d+)?", t):
        return float("nan")
    value = float(t)
    return -value if negative else value


def _parse_numbers(series: pd.Series) -> pd.Series:
    return series.map(_to_number).astype("float64")


def _parse_dates(series: pd.Series) -> pd.Series:
    """Datas em AAAA-MM-DD (com ou sem hora) ou DD/MM/AAAA, DD-MM-AAAA, DD/MM/AA."""
    text = series.fillna("").astype(str).str.strip()
    text = text.str.replace(r"^(\d{4}-\d{2}-\d{2})[ T].*$", r"\1", regex=True)

    parsed = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        missing = parsed.isna() & (text != "")
        if not missing.any():
            break
        parsed = parsed.fillna(pd.to_datetime(text.where(missing, ""), format=fmt, errors="coerce"))
    return parsed


def _parse_months(series: pd.Series) -> pd.Series:
    """Converte para texto 'AAAA-MM'. Aceita AAAA-MM, MM/AAAA e datas completas."""
    text = series.fillna("").astype(str).str.strip()
    parsed = pd.to_datetime(text, format="%Y-%m", errors="coerce")
    for fmt in ("%m/%Y", "%Y-%m-%d", "%d/%m/%Y"):
        missing = parsed.isna() & (text != "")
        if not missing.any():
            break
        parsed = parsed.fillna(pd.to_datetime(text.where(missing, ""), format=fmt, errors="coerce"))
    return parsed.dt.strftime("%Y-%m")


def _rows(lines: pd.Series) -> str:
    """Lista curta de números de linha: '3, 7, 12 e mais 4'."""
    numbers = [str(n) for n in lines.tolist()]
    shown = ", ".join(numbers[:ROWS_SHOWN_IN_ERRORS])
    extra = len(numbers) - ROWS_SHOWN_IN_ERRORS
    return f"{shown} e mais {extra}" if extra > 0 else shown


# --------------------------------------------------------------------------- #
# Leitura de arquivos
# --------------------------------------------------------------------------- #
def read_table(content: bytes, filename: str) -> pd.DataFrame:
    """Lê CSV ou Excel como texto, para validarmos tudo de forma controlada."""
    if not content:
        raise DataLoadError("O arquivo está vazio.")
    if len(content) > MAX_FILE_MB * 1024 * 1024:
        raise DataLoadError(f"O arquivo excede o limite de {MAX_FILE_MB} MB.")

    suffix = Path(filename).suffix.lower()
    try:
        if suffix in {".xlsx", ".xlsm"}:
            return pd.read_excel(io.BytesIO(content), dtype=str, engine="openpyxl")

        if suffix in {".csv", ".txt"}:
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = content.decode("latin-1")
            first_line = text.splitlines()[0] if text.strip() else ""
            sep = max([";", ",", "\t"], key=first_line.count)
            return pd.read_csv(io.StringIO(text), sep=sep, dtype=str, skip_blank_lines=True)
    except DataLoadError:
        raise
    except Exception as exc:  # noqa: BLE001 - qualquer falha de parsing vira mensagem amigável
        raise DataLoadError(f"Não foi possível ler o arquivo '{filename}'. Verifique se ele não está corrompido.") from exc

    raise DataLoadError("Formato não suportado. Envie um arquivo .csv ou .xlsx.")


# --------------------------------------------------------------------------- #
# Validação: transações
# --------------------------------------------------------------------------- #
def validate_transactions(raw: pd.DataFrame) -> ValidationResult:
    """
    Valida e padroniza as transações.

    Obrigatórias: data, descricao, valor.
    Opcionais: tipo (se ausente, é inferido pelo sinal do valor), categoria,
    conta e status. Qualquer linha inválida impede a importação, e as mensagens
    dizem em quais linhas do arquivo está o problema.
    """
    errors: list[str] = []
    warnings: list[str] = []

    df = _normalize_columns(raw.copy())
    df["_linha"] = range(2, len(df) + 2)  # linha 1 é o cabeçalho
    content_cols = [c for c in df.columns if c != "_linha"]
    df = _clean_strings(df, content_cols)
    df = df[(df[content_cols] != "").any(axis=1)].copy()  # descarta linhas totalmente vazias

    if df.empty:
        return ValidationResult(empty_transactions(), ["O arquivo não contém nenhuma transação."])
    if len(df) > MAX_ROWS:
        return ValidationResult(empty_transactions(), [f"O arquivo tem mais de {MAX_ROWS:,} linhas.".replace(",", ".")])

    missing = [c for c in ("data", "descricao", "valor") if c not in df.columns]
    if missing:
        found = ", ".join(content_cols)
        return ValidationResult(
            empty_transactions(),
            [f"Colunas obrigatórias ausentes: {', '.join(missing)}. Colunas encontradas: {found}. "
             "Baixe o modelo de importação para ver o formato esperado."],
        )

    # --- valor
    valor = _parse_numbers(df["valor"])
    bad = df.loc[valor.isna(), "_linha"]
    if not bad.empty:
        errors.append(f"Valor ausente ou inválido nas linhas: {_rows(bad)}.")
    zero = df.loc[valor == 0, "_linha"]
    if not zero.empty:
        errors.append(f"Valor igual a zero nas linhas: {_rows(zero)}.")

    # --- tipo
    if "tipo" in df.columns:
        tipo = df["tipo"].map(lambda v: _TIPO_MAP.get(_normalize_text(v)))
        bad = df.loc[tipo.isna(), "_linha"]
        if not bad.empty:
            errors.append(f"Tipo inválido ou ausente nas linhas: {_rows(bad)}. Use 'entrada' ou 'saida'.")
        negatives = int((valor < 0).sum())
        if negatives:
            warnings.append(f"{negatives} valores negativos foram convertidos para positivo "
                            "(o sinal é dado pela coluna 'tipo').")
    else:
        tipo = pd.Series(["saida" if v < 0 else "entrada" for v in valor.fillna(1)], index=df.index)
        warnings.append("Coluna 'tipo' não encontrada: classifiquei pelo sinal do valor "
                        "(positivo = entrada, negativo = saída).")

    # --- data
    data = _parse_dates(df["data"])
    bad = df.loc[data.isna(), "_linha"]
    if not bad.empty:
        errors.append(f"Data inválida ou ausente nas linhas: {_rows(bad)}. Use AAAA-MM-DD ou DD/MM/AAAA.")

    # --- descrição
    blank_desc = (df["descricao"] == "").sum()
    if blank_desc:
        warnings.append(f"{blank_desc} transações sem descrição receberam o texto '(sem descrição)'.")
    descricao = df["descricao"].replace("", "(sem descrição)")

    # --- categoria, conta e status (opcionais)
    if "categoria" in df.columns:
        categoria = df["categoria"].replace("", DEFAULT_CATEGORY)
    else:
        categoria = pd.Series(DEFAULT_CATEGORY, index=df.index)
    uncategorized = int((categoria == DEFAULT_CATEGORY).sum())
    if uncategorized:
        warnings.append(f"{uncategorized} transações sem categoria ficaram como '{DEFAULT_CATEGORY}' "
                        "e serão candidatas à categorização automática.")

    conta = df["conta"].replace("", DEFAULT_ACCOUNT) if "conta" in df.columns \
        else pd.Series(DEFAULT_ACCOUNT, index=df.index)

    if "status" in df.columns:
        status = df["status"].map(lambda v: DEFAULT_STATUS if v == "" else _STATUS_MAP.get(_normalize_text(v)))
        bad = df.loc[status.isna(), "_linha"]
        if not bad.empty:
            errors.append(f"Status inválido nas linhas: {_rows(bad)}. Use 'realizado' ou 'previsto'.")
    else:
        status = pd.Series(DEFAULT_STATUS, index=df.index)

    if errors:
        return ValidationResult(empty_transactions(), errors, warnings)

    clean = pd.DataFrame({
        "data": data,
        "descricao": descricao,
        "valor": valor.abs().round(2),
        "tipo": tipo,
        "categoria": categoria,
        "conta": conta,
        "status": status,
    })

    duplicated = int(clean.duplicated(subset=["data", "descricao", "valor", "tipo", "conta"]).sum())
    if duplicated:
        warnings.append(f"{duplicated} linhas parecem duplicadas (mesma data, descrição, valor e conta). "
                        "Foram mantidas; confira se são lançamentos repetidos de verdade.")

    clean = clean.sort_values("data", kind="stable").reset_index(drop=True)
    return ValidationResult(clean[TRANSACTION_COLUMNS], errors, warnings)


# --------------------------------------------------------------------------- #
# Validação: orçamento
# --------------------------------------------------------------------------- #
def validate_budget(raw: pd.DataFrame) -> ValidationResult:
    """Valida o orçamento: colunas mes (AAAA-MM), categoria e valor_orcado (>= 0)."""
    errors: list[str] = []
    warnings: list[str] = []

    df = _normalize_columns(raw.copy())
    df["_linha"] = range(2, len(df) + 2)
    content_cols = [c for c in df.columns if c != "_linha"]
    df = _clean_strings(df, content_cols)
    df = df[(df[content_cols] != "").any(axis=1)].copy()

    if df.empty:
        return ValidationResult(empty_budget(), ["O arquivo de orçamento não contém nenhuma linha."])

    missing = [c for c in BUDGET_COLUMNS if c not in df.columns]
    if missing:
        return ValidationResult(
            empty_budget(),
            [f"Colunas obrigatórias ausentes no orçamento: {', '.join(missing)}. "
             f"Esperado: {', '.join(BUDGET_COLUMNS)}."],
        )

    mes = _parse_months(df["mes"])
    bad = df.loc[mes.isna(), "_linha"]
    if not bad.empty:
        errors.append(f"Mês inválido nas linhas: {_rows(bad)}. Use AAAA-MM (ex.: 2026-03).")

    valor = _parse_numbers(df["valor_orcado"])
    bad = df.loc[valor.isna(), "_linha"]
    if not bad.empty:
        errors.append(f"Valor orçado ausente ou inválido nas linhas: {_rows(bad)}.")
    negative = df.loc[valor < 0, "_linha"]
    if not negative.empty:
        errors.append(f"Valor orçado negativo nas linhas: {_rows(negative)}.")

    bad = df.loc[df["categoria"] == "", "_linha"]
    if not bad.empty:
        errors.append(f"Categoria ausente nas linhas: {_rows(bad)}.")

    if errors:
        return ValidationResult(empty_budget(), errors, warnings)

    clean = pd.DataFrame({"mes": mes, "categoria": df["categoria"], "valor_orcado": valor.round(2)})
    duplicated = int(clean.duplicated(subset=["mes", "categoria"]).sum())
    if duplicated:
        warnings.append(f"{duplicated} linhas repetiam mês e categoria; os valores foram somados.")
        clean = clean.groupby(["mes", "categoria"], as_index=False)["valor_orcado"].sum()

    clean = clean.sort_values(["mes", "categoria"]).reset_index(drop=True)
    return ValidationResult(clean[BUDGET_COLUMNS], errors, warnings)


# --------------------------------------------------------------------------- #
# Leitura + validação (com cache para uploads)
# --------------------------------------------------------------------------- #
def _parse_upload(content: bytes, filename: str, validator) -> ValidationResult:
    empty = empty_budget() if validator is validate_budget else empty_transactions()
    try:
        raw = read_table(content, filename)
    except DataLoadError as exc:
        return ValidationResult(empty, [str(exc)])
    return validator(raw)


@st.cache_data(show_spinner=False, max_entries=20)
def load_transactions_from_upload(content: bytes, filename: str) -> ValidationResult:
    """Lê e valida um upload de transações. O cache usa o conteúdo do arquivo como chave."""
    return _parse_upload(content, filename, validate_transactions)


@st.cache_data(show_spinner=False, max_entries=20)
def load_budget_from_upload(content: bytes, filename: str) -> ValidationResult:
    """Lê e valida um upload de orçamento."""
    return _parse_upload(content, filename, validate_budget)


def _load_sample(path: Path, validator) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"Arquivo de exemplo não encontrado: {path.name}. "
            "Gere os dados com: python data/generate_sample.py"
        )
    result = _parse_upload(path.read_bytes(), path.name, validator)
    if not result.ok:
        raise RuntimeError(f"Dados de exemplo inválidos ({path.name}): {' '.join(result.errors)}")
    return result.data


@st.cache_data(show_spinner=False)
def load_sample_transactions() -> pd.DataFrame:
    return _load_sample(SAMPLE_TRANSACTIONS_PATH, validate_transactions)


@st.cache_data(show_spinner=False)
def load_sample_budget() -> pd.DataFrame:
    return _load_sample(SAMPLE_BUDGET_PATH, validate_budget)


def load_template_bytes() -> bytes:
    """Conteúdo do modelo de importação, para o botão de download."""
    return TEMPLATE_PATH.read_bytes()


# --------------------------------------------------------------------------- #
# Estado da sessão: dados ativos no dashboard
# --------------------------------------------------------------------------- #
_KEY_TRANSACTIONS = "dados_transacoes"
_KEY_BUDGET = "dados_orcamento"
_KEY_SOURCE = "dados_fonte"


def get_transactions() -> pd.DataFrame:
    """Transações ativas: as do cliente (se houver upload) ou as de exemplo."""
    uploaded = st.session_state.get(_KEY_TRANSACTIONS)
    return uploaded.copy() if uploaded is not None else load_sample_transactions()


def get_budget() -> pd.DataFrame:
    """Orçamento ativo (vazio quando o cliente enviou transações sem orçamento)."""
    if _KEY_TRANSACTIONS in st.session_state:
        return st.session_state.get(_KEY_BUDGET, empty_budget()).copy()
    return load_sample_budget()


def set_uploaded_data(transactions: pd.DataFrame, budget: pd.DataFrame | None = None,
                      source_name: str = "arquivo enviado") -> None:
    """Substitui os dados de exemplo pelos dados validados do cliente."""
    st.session_state[_KEY_TRANSACTIONS] = transactions.copy()
    st.session_state[_KEY_BUDGET] = (budget if budget is not None else empty_budget()).copy()
    st.session_state[_KEY_SOURCE] = source_name


def reset_to_sample() -> None:
    """Volta para os dados de exemplo da Studio Aurora."""
    for key in (_KEY_TRANSACTIONS, _KEY_BUDGET, _KEY_SOURCE):
        st.session_state.pop(key, None)


def is_using_sample() -> bool:
    return _KEY_TRANSACTIONS not in st.session_state


def data_source_label() -> str:
    """Texto curto para mostrar na barra lateral."""
    if is_using_sample():
        return "Dados de exemplo (Studio Aurora)"
    return f"Dados importados: {st.session_state.get(_KEY_SOURCE, 'arquivo enviado')}"