"""Identidad visual compartida con el tablero de I+D (tema de Carlos) + componentes del Status IA."""

from __future__ import annotations

import html
from datetime import datetime

import streamlit as st

INK = "#191919"
INK_MUTED = "#666666"
GRID = "#e7e7e7"
SURFACE = "#ffffff"
ACCENT = "#257de0"
FONT_FAMILY = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'

# Severidad → (color de acento, fondo suave)
TONOS = {
    "critico": ("#dc2626", "#fef2f2"),
    "alerta": ("#d97706", "#fffbeb"),
    "ok": ("#16a34a", "#f0fdf4"),
    "info": (ACCENT, "#eff6ff"),
    "neutro": ("#64748b", "#f8fafc"),
}

CSS = f"""
<style>
  .stMainBlockContainer {{ padding: 2rem 2.5rem 3rem; max-width: 1360px; }}
  .stApp h1, .stApp h2, .stApp h3 {{ font-family: {FONT_FAMILY}; letter-spacing: -0.01em;
                                     color: {INK}; }}
  .stApp h1 {{ font-weight: 650; font-size: 1.7rem; padding-bottom: 0.1rem; }}
  .stApp h3 {{ font-weight: 600; font-size: 1.05rem; padding: 0.9rem 0 0.1rem; }}
  [data-testid="stMetric"] {{ background: {SURFACE}; height: 100%; }}
  /* tarjetas de indicadores de la misma altura dentro de una fila de columnas */
  [data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] > [data-testid="stMetric"]),
  [data-testid="stElementContainer"]:has(> [data-testid="stMetric"]) {{ height: 100%; }}
  [data-testid="stMetricLabel"] p {{ color: {INK_MUTED}; font-size: 0.82rem; }}
  [data-testid="stMetricValue"] {{ font-weight: 650; }}
  [data-testid="stCaptionContainer"] {{ color: {INK_MUTED}; }}
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {{ font-size: 0.9rem; }}
  .stTabs [data-baseweb="tab-list"] {{ gap: 1.25rem; }}
  .stTabs [data-baseweb="tab"] {{ font-weight: 550; }}
  .rd-note {{ color: {INK_MUTED}; font-size: 0.85rem; border-left: 2px solid {GRID};
              padding-left: 0.75rem; margin: 0.25rem 0 1rem; }}

  /* encabezado */
  .sia-head {{ display:flex; align-items:center; gap:.6rem; flex-wrap:wrap; margin:.1rem 0 1.1rem; }}
  .sia-head .sub {{ color:{INK_MUTED}; font-size:.88rem; }}
  .sia-badge {{ display:inline-flex; align-items:center; gap:.35rem; padding:2px 10px;
                border-radius:999px; font-size:.78rem; font-weight:600; }}
  .sia-badge::before {{ content:""; width:7px; height:7px; border-radius:50%;
                        background:currentColor; }}

  /* chips de estado */
  .sia-chips {{ display:flex; flex-wrap:wrap; gap:.4rem; margin:.2rem 0 1rem; }}
  .sia-chip {{ display:inline-flex; align-items:center; gap:.4rem; padding:3px 4px 3px 10px;
               border-radius:999px; font-size:.8rem; font-weight:600; border:1px solid; }}
  .sia-chip b {{ background:#fff; border-radius:999px; padding:0 7px; font-size:.75rem;
                 color:{INK}; }}
  .sia-tag {{ display:inline-block; padding:1px 8px; border-radius:999px; font-size:.72rem;
              font-weight:600; border:1px solid; white-space:nowrap; }}

  /* tarjetas de alertas */
  .sia-card {{ border:1px solid {GRID}; border-radius:12px; background:{SURFACE};
               overflow:hidden; margin-bottom:1rem; }}
  .sia-card-h {{ display:flex; align-items:center; justify-content:space-between;
                 padding:.7rem 1rem; border-bottom:1px solid {GRID}; }}
  .sia-card-h .t {{ font-weight:650; font-size:.95rem; color:{INK}; }}
  .sia-card-h .n {{ font-weight:700; font-size:.8rem; padding:1px 9px; border-radius:999px; }}
  .sia-card-b {{ padding:.25rem 1rem .5rem; }}
  .sia-vacio {{ color:{INK_MUTED}; font-size:.85rem; padding:.6rem 0; }}
  .sia-row {{ padding:.6rem 0; border-bottom:1px dashed {GRID}; }}
  .sia-row:last-child {{ border-bottom:none; }}
  .sia-row .l1 {{ display:flex; align-items:center; gap:.5rem; flex-wrap:wrap; }}
  .sia-row .p {{ font-weight:650; color:{INK}; font-size:.92rem; }}
  .sia-row .d {{ color:{INK_MUTED}; font-size:.84rem; }}
  .sia-row .x {{ margin-left:auto; display:flex; align-items:center; gap:.5rem;
                 font-size:.8rem; color:{INK_MUTED}; font-variant-numeric:tabular-nums; }}
  .sia-bar {{ width:70px; height:6px; border-radius:999px; background:#eef0f3; overflow:hidden; }}
  .sia-bar > span {{ display:block; height:100%; border-radius:999px; }}
  .sia-row .c {{ color:{INK_MUTED}; font-size:.82rem; margin-top:.2rem; line-height:1.4; }}
  .sia-row .c time {{ font-weight:600; color:#475569; }}
</style>
"""


def aplicar() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str) -> None:
    st.title(title, anchor=False)
    st.caption(subtitle)


def esc(texto: object) -> str:
    return html.escape(str(texto or ""))


def frescura(generado: str, *, hoy: datetime | None = None) -> str:
    """Badge 'Actualizado hoy / hace N días' (verde ≤1, ámbar ≤3, rojo >3)."""
    try:
        fecha = datetime.strptime(generado[:10], "%Y-%m-%d")
    except ValueError:
        return ""
    dias = ((hoy or datetime.now()).date() - fecha.date()).days
    texto = "Actualizado hoy" if dias <= 0 else "Actualizado ayer" if dias == 1 else f"Hace {dias} días"
    tono = "ok" if dias <= 1 else "alerta" if dias <= 3 else "critico"
    if dias > 3:
        texto += " · puede estar desactualizado"
    color, fondo = TONOS[tono]
    return f'<span class="sia-badge" style="color:{color};background:{fondo}">{texto}</span>'


def encabezado(titulo: str, generado: str | None, detalle: str = "") -> None:
    """Título + fecha del status + badge de frescura."""
    st.title(titulo, anchor=False)
    if not generado:
        if detalle:
            st.caption(detalle)
        return
    partes = [f'<span class="sub">Datos al {esc(generado)}</span>', frescura(generado)]
    if detalle:
        partes.append(f'<span class="sub">· {esc(detalle)}</span>')
    st.markdown(f'<div class="sia-head">{"".join(partes)}</div>', unsafe_allow_html=True)


def tag(texto: str, color: str) -> str:
    return (f'<span class="sia-tag" style="color:{color};border-color:{color}55;'
            f'background:{color}12">{esc(texto)}</span>')


def barra(pct: int, color: str = ACCENT) -> str:
    pct = max(0, min(100, pct))
    return f'<span class="sia-bar"><span style="width:{pct}%;background:{color}"></span></span>'


def tarjeta(titulo: str, filas: list[str], tono: str, vacio: str = "Sin pendientes") -> str:
    color, fondo = TONOS[tono if filas else "ok"]
    cuerpo = "".join(filas) or f'<div class="sia-vacio">✓ {esc(vacio)}</div>'
    return (
        f'<div class="sia-card" style="border-top:3px solid {color}">'
        f'<div class="sia-card-h"><span class="t">{esc(titulo)}</span>'
        f'<span class="n" style="color:{color};background:{fondo}">{len(filas)}</span></div>'
        f'<div class="sia-card-b">{cuerpo}</div></div>'
    )
