"""
Tema visual do dashboard: formatação em R$, paleta, CSS e estilo dos gráficos.

O que há aqui
-------------
1. Formatadores no padrão brasileiro (R$ 1.234,56, 12,5%, nov/2026), sem
   depender de locale do sistema, e por isso iguais no Community Cloud.
2. Paleta de cores semântica (entrada, saída, saldo, projeção, semáforo).
3. ``setup_page`` e ``inject_css``: configuração da página e CSS dos cards.
4. ``style_figure`` / ``show_chart``: deixam os gráficos Plotly consistentes
   com o tema claro ou escuro escolhido pelo usuário.

As cores de fundo e texto da aplicação ficam em ``.streamlit/config.toml``
(seções ``[theme.light]`` e ``[theme.dark]``); o usuário alterna entre elas no
menu do Streamlit (Settings > Theme).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

EMPTY = "—"
INFINITE_RUNWAY = "Sem consumo de caixa"

_MONTHS_SHORT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
_MONTHS_LONG = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
                "agosto", "setembro", "outubro", "novembro", "dezembro"]


# --------------------------------------------------------------------------- #
# Formatação (padrão brasileiro)
# --------------------------------------------------------------------------- #
def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return math.isnan(float(value))
    except (TypeError, ValueError):
        return True


def _quantize(value: float, decimals: int) -> Decimal:
    """Valor absoluto arredondado 'meio para cima' (12,5 -> 13), como se espera em reais."""
    exponent = Decimal(1).scaleb(-decimals)
    return Decimal(str(abs(float(value)))).quantize(exponent, rounding=ROUND_HALF_UP)


def _br_number(value: float, decimals: int) -> str:
    """1234567.891 -> '1.234.567,89' (sem sinal)."""
    text = f"{_quantize(value, decimals):,.{decimals}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _sign_prefix(value: float, decimals: int, show_plus: bool) -> str:
    if _quantize(value, decimals) == 0:
        return ""  # evita '-R$ 0,00' e '+R$ 0,00'
    if value < 0:
        return "-"
    return "+" if show_plus else ""


def format_number(value: float | None, decimals: int = 0) -> str:
    if _is_missing(value):
        return EMPTY
    if math.isinf(value):
        return "∞"
    return _sign_prefix(value, decimals, False) + _br_number(value, decimals)


def format_brl(value: float | None, decimals: int = 2, sign: bool = False) -> str:
    """12345.6 -> 'R$ 12.345,60'. Negativos viram '-R$ 1.234,56'; ``sign`` mostra o '+'."""
    if _is_missing(value):
        return EMPTY
    if math.isinf(value):
        return "∞"
    return f"{_sign_prefix(value, decimals, sign)}R$ {_br_number(value, decimals)}"


def format_brl_compact(value: float | None, decimals: int = 1, sign: bool = False) -> str:
    """Versão curta para cards e eixos: 479171 -> 'R$ 479,2 mil'; 1.2e6 -> 'R$ 1,2 mi'."""
    if _is_missing(value):
        return EMPTY
    if math.isinf(value):
        return "∞"

    units = [(1.0, ""), (1e3, " mil"), (1e6, " mi"), (1e9, " bi")]
    idx = max((i for i, (div, _) in enumerate(units) if abs(value) >= div), default=0)
    # 999.960 arredondaria para '1.000,0 mil': promove para a próxima unidade
    while idx < len(units) - 1 and round(abs(value) / units[idx][0], decimals) >= 1000 and idx > 0:
        idx += 1
    divisor, suffix = units[idx]

    digits = 0 if idx == 0 else decimals
    text = _br_number(value / divisor, digits)
    if digits and "," in text:
        text = text.rstrip("0").rstrip(",")  # 'R$ 479 mil' em vez de 'R$ 479,0 mil'
    return f"{_sign_prefix(value / divisor, digits, sign)}R$ {text}{suffix}"


def format_pct(value: float | None, decimals: int = 1, sign: bool = False) -> str:
    """Recebe fração: 0.125 -> '12,5%'. Com ``sign=True``: '+12,5%'."""
    if _is_missing(value):
        return EMPTY
    return f"{_sign_prefix(value * 100, decimals, sign)}{_br_number(value * 100, decimals)}%"


def format_months(value: float | None, decimals: int = 1) -> str:
    """5.63 -> '5,6 meses'; infinito -> 'Sem consumo de caixa'."""
    if _is_missing(value):
        return EMPTY
    if math.isinf(value):
        return INFINITE_RUNWAY
    unit = "mês" if round(value, decimals) == 1 else "meses"
    return f"{_br_number(value, decimals)} {unit}"


def format_date(value: Any) -> str:
    """-> '30/11/2026'."""
    if value is None or pd.isna(value):
        return EMPTY
    return pd.Timestamp(value).strftime("%d/%m/%Y")


def format_month(value: Any, long: bool = False) -> str:
    """-> 'nov/2026' (ou 'novembro de 2026'). Aceita Timestamp ou texto 'AAAA-MM'."""
    if value is None or pd.isna(value):
        return EMPTY
    ts = pd.Timestamp(value)
    if long:
        return f"{_MONTHS_LONG[ts.month - 1]} de {ts.year}"
    return f"{_MONTHS_SHORT[ts.month - 1]}/{ts.year}"


# --------------------------------------------------------------------------- #
# Paleta
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Palette:
    entrada: str = "#16A34A"  # verde
    saida: str = "#DC2626"  # vermelho
    saldo: str = "#2563EB"  # azul
    projecao: str = "#60A5FA"  # azul claro (linhas tracejadas)
    neutro: str = "#94A3B8"
    ok: str = "#16A34A"
    atencao: str = "#F59E0B"
    critico: str = "#DC2626"


COLORS = Palette()

SCENARIO_COLORS = {"pessimista": "#F97316", "base": "#2563EB", "otimista": "#16A34A"}
STATUS_COLORS = {"ok": COLORS.ok, "atencao": COLORS.atencao, "critico": COLORS.critico,
                 "sem_orcamento": COLORS.neutro}
STATUS_LABELS = {"ok": "No orçamento", "atencao": "Atenção", "critico": "Acima do limite",
                 "sem_orcamento": "Sem orçamento"}

# Para rosca/treemap de categorias (legíveis nos dois temas)
CATEGORY_COLORS = ["#2563EB", "#7C3AED", "#0891B2", "#F59E0B", "#DB2777",
                   "#16A34A", "#EA580C", "#4F46E5", "#0D9488", "#CA8A04"]


@dataclass(frozen=True)
class Trend:
    arrow: str
    css_class: str  # 'good' | 'bad' | 'neutral'


def trend_info(change: float | None, higher_is_better: bool = True, neutral_band: float = 0.0005) -> Trend:
    """
    Seta e cor de uma variação. Para saídas use ``higher_is_better=False``:
    saída subindo é ruim (vermelho), caindo é bom (verde).
    """
    if _is_missing(change) or abs(change) <= neutral_band:
        return Trend("▬", "neutral")
    went_up = change > 0
    good = went_up == higher_is_better
    return Trend("▲" if went_up else "▼", "good" if good else "bad")


# --------------------------------------------------------------------------- #
# Tema atual e CSS
# --------------------------------------------------------------------------- #
def current_theme_mode() -> str:
    """'light' ou 'dark', conforme o tema ativo no navegador (padrão: 'light')."""
    try:
        mode = st.context.theme.type
    except Exception:  # noqa: BLE001 - versões antigas ou execução sem navegador
        mode = None
    return mode if mode in ("light", "dark") else "light"


_CSS_TEMPLATE = """
<style>
:root {
  --aurora-good: __GOOD__;
  --aurora-bad: __BAD__;
  --aurora-warn: __WARN__;
  --aurora-accent: __ACCENT__;
  --aurora-border: rgba(128, 128, 128, 0.28);
  --aurora-surface: rgba(128, 128, 128, 0.07);
}
[data-testid="stMainBlockContainer"], .block-container {
  padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1280px;
}

/* Cards de KPI */
.kpi-card {
  height: 100%; box-sizing: border-box;
  padding: 1rem 1.15rem;
  border: 1px solid var(--aurora-border);
  border-left: 4px solid var(--kpi-accent, var(--aurora-accent));
  border-radius: 14px;
  background: var(--aurora-surface);
}
.kpi-label {
  font-size: 0.74rem; font-weight: 600; letter-spacing: 0.06em;
  text-transform: uppercase; opacity: 0.7;
}
.kpi-value { font-size: 1.8rem; font-weight: 700; line-height: 1.25; margin: 0.2rem 0 0.35rem; }
.kpi-help { font-size: 0.76rem; opacity: 0.65; margin-top: 0.4rem; }
.kpi-delta {
  display: inline-flex; align-items: center; gap: 0.3rem;
  padding: 0.1rem 0.55rem; border-radius: 999px;
  font-size: 0.8rem; font-weight: 600;
}
.kpi-delta.good { color: var(--aurora-good); background: color-mix(in srgb, var(--aurora-good) 14%, transparent); }
.kpi-delta.bad { color: var(--aurora-bad); background: color-mix(in srgb, var(--aurora-bad) 14%, transparent); }
.kpi-delta.neutral { opacity: 0.75; background: rgba(128, 128, 128, 0.14); }

/* Selos de status (semáforo orçado vs. realizado) */
.status-pill {
  display: inline-block; padding: 0.1rem 0.6rem; border-radius: 999px;
  font-size: 0.78rem; font-weight: 600;
}
.status-ok { color: var(--aurora-good); background: color-mix(in srgb, var(--aurora-good) 14%, transparent); }
.status-atencao { color: var(--aurora-warn); background: color-mix(in srgb, var(--aurora-warn) 16%, transparent); }
.status-critico { color: var(--aurora-bad); background: color-mix(in srgb, var(--aurora-bad) 14%, transparent); }
.status-sem_orcamento { opacity: 0.75; background: rgba(128, 128, 128, 0.14); }

/* Cabeçalho de página */
.page-title { font-size: 1.9rem; font-weight: 700; margin: 0; line-height: 1.2; }
.page-subtitle { opacity: 0.7; margin: 0.25rem 0 1.4rem; }
</style>
"""

_MODE_VARS = {
    # tons mais escuros no tema claro e mais claros no escuro: contraste decente nos dois
    "light": {"__GOOD__": "#15803D", "__BAD__": "#B91C1C", "__WARN__": "#B45309", "__ACCENT__": "#2563EB"},
    "dark": {"__GOOD__": "#4ADE80", "__BAD__": "#F87171", "__WARN__": "#FBBF24", "__ACCENT__": "#60A5FA"},
}


def inject_css() -> None:
    """Injeta o CSS dos componentes. Reexecuta a cada rerun, então acompanha a troca de tema."""
    css = _CSS_TEMPLATE
    for token, value in _MODE_VARS[current_theme_mode()].items():
        css = css.replace(token, value)
    st.markdown(css, unsafe_allow_html=True)


def setup_page(title: str, icon: str = "💰", layout: str = "wide") -> None:
    """Chame como primeira instrução Streamlit de cada página."""
    st.set_page_config(page_title=f"{title} · Studio Aurora", page_icon=icon, layout=layout)
    inject_css()


# --------------------------------------------------------------------------- #
# Plotly
# --------------------------------------------------------------------------- #
FONT_FAMILY = "Source Sans Pro, Inter, system-ui, -apple-system, Segoe UI, sans-serif"
HOVER_BRL = "R$ %{y:,.2f}"  # use com separators=',.' (aplicado por style_figure)


def style_figure(fig: go.Figure, height: int = 420, title: str | None = None, legend: bool = True) -> go.Figure:
    """
    Aplica o visual padrão: fundo transparente, grade suave, legenda no topo,
    separadores brasileiros (milhar '.', decimal ',') e cores do tema ativo.
    """
    dark = current_theme_mode() == "dark"
    text = "#E2E8F0" if dark else "#1E293B"
    grid = "rgba(148, 163, 184, 0.20)"

    fig.update_layout(
        template="plotly_dark" if dark else "plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": FONT_FAMILY, "size": 13, "color": text},
        colorway=CATEGORY_COLORS,
        height=height,
        title={"text": title, "x": 0.0, "xanchor": "left", "font": {"size": 16}} if title else None,
        margin={"l": 8, "r": 8, "t": 56 if title else 24, "b": 8},
        separators=",.",
        showlegend=legend,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0.0, "title": None},
        hovermode="x unified",
        hoverlabel={"font": {"family": FONT_FAMILY}},
    )
    fig.update_xaxes(showgrid=False, linecolor=grid, zeroline=False)
    fig.update_yaxes(gridcolor=grid, zerolinecolor=grid, zeroline=True, linecolor="rgba(0,0,0,0)")
    return fig


def format_axis_brl(fig: go.Figure, axis: str = "y", compact: bool = False) -> go.Figure:
    """Eixo em reais: 'R$ 1.200' (ou, no modo compacto, 'R$ 1,2k' via SI)."""
    update = fig.update_yaxes if axis == "y" else fig.update_xaxes
    update(tickprefix="R$ ", tickformat="~s" if compact else ",.0f")
    return fig


def format_axis_month(fig: go.Figure) -> go.Figure:
    """Eixo X de datas como '11/2026' (o Plotly usaria nomes de mês em inglês)."""
    fig.update_xaxes(tickformat="%m/%Y")
    return fig


def show_chart(fig: go.Figure, key: str | None = None, **style_kwargs: Any) -> None:
    """Estiliza e exibe o gráfico (use no lugar de ``st.plotly_chart``)."""
    style_figure(fig, **style_kwargs)
    st.plotly_chart(fig, theme=None, width="stretch", key=key,
                    config={"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]})
