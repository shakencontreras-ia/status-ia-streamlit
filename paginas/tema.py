"""Identidad visual compartida con el tablero de I+D (tema de Carlos)."""

from __future__ import annotations

import streamlit as st

INK = "#191919"
INK_MUTED = "#666666"
GRID = "#e7e7e7"
SURFACE = "#ffffff"
FONT_FAMILY = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'

CSS = f"""
<style>
  .stMainBlockContainer {{ padding: 2rem 2.5rem 3rem; max-width: 1360px; }}
  .stApp h1, .stApp h2, .stApp h3 {{ font-family: {FONT_FAMILY}; letter-spacing: -0.01em;
                                     color: {INK}; }}
  .stApp h1 {{ font-weight: 600; font-size: 1.7rem; padding-bottom: 0.1rem; }}
  .stApp h3 {{ font-weight: 600; font-size: 1.05rem; padding: 0.9rem 0 0.1rem; }}
  [data-testid="stMetric"] {{ background: {SURFACE}; }}
  [data-testid="stMetricLabel"] p {{ color: {INK_MUTED}; font-size: 0.82rem; }}
  [data-testid="stMetricValue"] {{ font-weight: 600; }}
  [data-testid="stCaptionContainer"] {{ color: {INK_MUTED}; }}
  .rd-note {{ color: {INK_MUTED}; font-size: 0.85rem; border-left: 2px solid {GRID};
              padding-left: 0.75rem; margin: 0.25rem 0 1rem; }}
</style>
"""


def aplicar() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str) -> None:
    st.title(title, anchor=False)
    st.caption(subtitle)
