from __future__ import annotations

import streamlit as st

PALETTE = {
    "bg": "#0D1117",
    "surface": "#161B22",
    "surface_alt": "#1F2630",
    "border": "rgba(240, 246, 252, 0.12)",
    "text": "#E6EDF3",
    "muted": "#8B949E",
    "revenue": "#10B981",
    "expense": "#F97316",
    "balance": "#38BDF8",
}


def format_brl(value: float) -> str:
    formatted = f"{float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def apply_theme() -> None:
    st.markdown(
        """
        <style>
            .stApp {
                background-color: #0D1117;
                background-image:
                    radial-gradient(circle at 20% 15%, rgba(148, 163, 184, 0.06) 0%, transparent 45%),
                    radial-gradient(circle at 80% 85%, rgba(100, 116, 139, 0.05) 0%, transparent 50%),
                    linear-gradient(to right, rgba(255, 255, 255, 0.02) 1px, transparent 1px),
                    linear-gradient(to bottom, rgba(255, 255, 255, 0.02) 1px, transparent 1px);
                background-size: 100% 100%, 100% 100%, 36px 36px, 36px 36px;
                color: #E6EDF3;
            }

            [data-testid="stSidebar"] {
                background-color: #11161F;
                border-right: 1px solid rgba(240, 246, 252, 0.10);
            }

            .aurora-topbar {
                width: 100%;
                margin-top: -8px;
                margin-bottom: 18px;
                padding-top: 8px;
            }

            .aurora-topbar-inner {
                display: flex;
                align-items: center;
                gap: 12px;
                padding-bottom: 12px;
            }

            .aurora-badge {
                width: 38px;
                height: 38px;
                border-radius: 10px;
                background: linear-gradient(135deg, #38BDF8, #10B981);
                display: flex;
                align-items: center;
                justify-content: center;
                color: #08101E;
                font-weight: 800;
                font-size: 1.05rem;
                flex-shrink: 0;
                box-shadow: 0 0 18px rgba(56, 189, 248, 0.22);
            }

            .aurora-title {
                font-size: 1.4rem;
                font-weight: 800;
                letter-spacing: 0.06em;
                color: #F0F6FC;
                line-height: 1.15;
                text-transform: uppercase;
            }

            .aurora-subtitle {
                font-size: 0.84rem;
                color: #8B949E;
                margin-top: 2px;
            }

            .aurora-infinite-bar {
                position: relative;
                width: 100%;
                height: 2px;
                background: linear-gradient(
                    90deg,
                    rgba(56, 189, 248, 0.08) 0%,
                    rgba(56, 189, 248, 0.75) 35%,
                    rgba(16, 185, 129, 0.75) 70%,
                    rgba(16, 185, 129, 0.08) 100%
                );
                overflow: hidden;
                border-radius: 999px;
            }

            .aurora-infinite-bar::after {
                content: "";
                position: absolute;
                top: 0;
                left: -35%;
                width: 35%;
                height: 100%;
                background: linear-gradient(
                    90deg,
                    transparent,
                    rgba(255, 255, 255, 0.85),
                    transparent
                );
                animation: auroraSweep 3.2s linear infinite;
            }

            @keyframes auroraSweep {
                0% {
                    left: -35%;
                }
                100% {
                    left: 100%;
                }
            }

            .kpi-card {
                background: #161B22;
                border: 1px solid rgba(240, 246, 252, 0.14);
                border-radius: 12px;
                padding: 16px 18px;
                box-shadow: 0 10px 26px rgba(0, 0, 0, 0.35);
                transition: transform 0.15s ease, border-color 0.15s ease;
            }

            .kpi-card:hover {
                transform: translateY(-2px);
                border-color: rgba(56, 189, 248, 0.45);
            }

            .kpi-title {
                font-size: 0.72rem;
                font-weight: 700;
                letter-spacing: 0.08em;
                color: #8B949E;
                text-transform: uppercase;
                margin-bottom: 6px;
            }

            .kpi-value {
                font-size: 1.55rem;
                font-weight: 700;
                color: #F0F6FC;
                line-height: 1.2;
                margin-bottom: 6px;
            }

            .kpi-sub {
                font-size: 0.78rem;
                color: #6E7681;
            }

            .section-box {
                background: #161B22;
                border: 1px solid rgba(240, 246, 252, 0.12);
                border-radius: 12px;
                padding: 16px 18px;
                margin-bottom: 14px;
                box-shadow: 0 8px 24px rgba(0, 0, 0, 0.30);
            }

            div[data-testid="stDataFrame"] {
                border-radius: 10px;
                overflow: hidden;
                border: 1px solid rgba(240, 246, 252, 0.12);
            }
        </style>
        """,
        unsafe_allow_html=True,
    )