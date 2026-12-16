"""Identidad visual del Status IA: paleta, estilos, plantilla Plotly y componentes HTML.

Los componentes devuelven HTML (se pintan con `st.html`) para controlar tipografía,
espaciado y color sin depender del estilo por defecto de cada widget.
"""

from __future__ import annotations

import html
import zlib
from datetime import date, datetime

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

import pm_modelo

INK = "#0f172a"
INK_SOFT = "#334155"
INK_MUTED = "#64748b"
GRID = "#e6eaf2"
SURFACE = "#ffffff"
CANVAS = "#f5f7fb"
ACCENT = "#4f46e5"
ACCENT_2 = "#7c3aed"
ACCENT_3 = "#06b6d4"
FONT_FAMILY = 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'

# Severidad → (color de acento, fondo suave)
TONOS = {
    "critico": ("#dc2626", "#fef2f2"),
    "alerta": ("#d97706", "#fffbeb"),
    "ok": ("#16a34a", "#f0fdf4"),
    "info": (ACCENT, "#eef2ff"),
    "neutro": ("#64748b", "#f8fafc"),
}
SEMAFORO = {"verde": "#22c55e", "ámbar": "#f59e0b", "rojo": "#ef4444"}
CARGA_COLOR = {"Sobre cupo": "#dc2626", "Al límite": "#d97706", "Con capacidad": "#16a34a"}

_AVATARES = [
    ("#6366f1", "#8b5cf6"),
    ("#06b6d4", "#3b82f6"),
    ("#f59e0b", "#ef4444"),
    ("#10b981", "#14b8a6"),
    ("#ec4899", "#f43f5e"),
    ("#a855f7", "#d946ef"),
    ("#64748b", "#334155"),
    ("#84cc16", "#10b981"),
]
_ORDEN_PERSONAS: dict[str, int] = {}

PLOTLY_TEMPLATE = "status_ia"
PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}

CSS = f"""
<style>
  .stApp {{ background: {CANVAS}; }}
  header[data-testid="stHeader"] {{ background: transparent; }}
  .stMainBlockContainer {{ padding: 1.6rem 2.4rem 3.5rem; max-width: 1400px; }}
  .stApp h1, .stApp h2, .stApp h3 {{ letter-spacing: -0.02em; color: {INK}; }}
  .stApp h3 {{ font-weight: 700; font-size: 1.08rem; padding: 1rem 0 0.15rem; }}
  [data-testid="stCaptionContainer"] {{ color: {INK_MUTED}; }}
  .material-symbols-rounded, .sx-ic {{
    font-family: "Material Symbols Rounded"; font-weight: normal; font-style: normal;
    font-size: 1.15rem; line-height: 1; letter-spacing: normal; text-transform: none;
    display: inline-block; white-space: nowrap; direction: ltr;
    font-feature-settings: "liga"; -webkit-font-smoothing: antialiased; }}

  /* barra lateral */
  [data-testid="stSidebar"] {{ background: linear-gradient(180deg, #0b1224 0%, #111a33 100%); }}
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {{ font-size: 0.88rem; }}
  [data-testid="stSidebarNavLink"] {{ border-radius: 0.6rem; margin: 1px 0; }}
  [data-testid="stSidebarNavLink"][aria-current="page"] {{
    background: linear-gradient(90deg, rgba(99,102,241,.35), rgba(124,58,237,.18)); }}
  [data-testid="stSidebarNavLink"][aria-current="page"] span {{ color: #fff; font-weight: 600; }}
  [data-testid="stSidebar"] [data-testid="stExpander"] details {{ background: #111a33; }}
  .sx-side-t {{ color: #94a3b8; font-size: .7rem; font-weight: 700; letter-spacing: .12em;
               text-transform: uppercase; margin: .4rem 0 -.3rem; }}

  /* pestañas tipo "segmented" */
  [data-testid="stTabs"] [role="tablist"] {{ gap: .35rem; background: #e9edf6; padding: .3rem;
    border-radius: .85rem; width: fit-content; max-width: 100%; border: none; }}
  [data-testid="stTab"] {{ border-radius: .65rem; padding: .45rem 1rem; height: auto;
    color: {INK_MUTED}; font-weight: 600; }}
  [data-testid="stTab"] p {{ font-weight: 600; font-size: .88rem; }}
  [data-testid="stTab"][aria-selected="true"] {{ background: {SURFACE}; color: {INK};
    box-shadow: 0 1px 2px rgba(15,23,42,.08), 0 2px 8px rgba(15,23,42,.06); }}
  [data-testid="stTabs"] [role="tablist"] > div:last-child[class] {{ }}
  [data-testid="stTabPanel"] {{ padding-top: 1.1rem; }}

  /* contenedores nativos */
  [data-testid="stExpander"] details {{ background: {SURFACE}; border-radius: .9rem; }}
  [data-testid="stDataFrame"] {{ border-radius: .75rem; overflow: hidden; }}
  [data-testid="stPlotlyChart"] {{ background: {SURFACE}; border: 1px solid {GRID};
    border-radius: 1rem; padding: .6rem .4rem .2rem; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  [data-testid="stVegaLiteChart"] {{ background: {SURFACE}; border: 1px solid {GRID};
    border-radius: 1rem; padding: 1rem 1rem .4rem; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  [data-testid="stAlert"] {{ border-radius: .9rem; }}
  .rd-note {{ color: {INK_MUTED}; font-size: 0.85rem; border-left: 2px solid {GRID};
              padding-left: 0.75rem; margin: 0.25rem 0 1rem; }}

  /* hero */
  .sx-hero {{ position: relative; overflow: hidden; border-radius: 1.4rem; color: #fff;
    padding: 1.7rem 1.9rem; margin: .2rem 0 1.2rem; display: flex; gap: 1.5rem;
    align-items: stretch; justify-content: space-between; flex-wrap: wrap;
    background:
      radial-gradient(900px 320px at 92% -30%, rgba(139,92,246,.65), transparent 60%),
      radial-gradient(700px 300px at -5% 130%, rgba(6,182,212,.45), transparent 60%),
      linear-gradient(135deg, #0b1224 0%, #1e1b4b 55%, #312e81 100%);
    box-shadow: 0 20px 45px -20px rgba(49,46,129,.55); }}
  .sx-hero::after {{ content: ""; position: absolute; inset: 0; pointer-events: none;
    background-image: radial-gradient(rgba(255,255,255,.09) 1px, transparent 1px);
    background-size: 18px 18px; mask-image: linear-gradient(90deg, transparent, #000 70%); }}
  .sx-hero > * {{ position: relative; z-index: 1; }}
  .sx-hero-main {{ display: flex; flex-direction: column; justify-content: center; gap: .55rem;
    min-width: 280px; flex: 1 1 420px; }}
  .sx-eyebrow {{ display: inline-flex; align-items: center; gap: .5rem; font-size: .74rem;
    font-weight: 700; letter-spacing: .14em; text-transform: uppercase; color: #c7d2fe; }}
  .sx-mark {{ width: 26px; height: 26px; border-radius: 8px; display: inline-grid;
    place-items: center; background: linear-gradient(135deg, #818cf8, #22d3ee);
    box-shadow: 0 0 0 1px rgba(255,255,255,.25) inset; color: #0b1224; }}
  .sx-mark .sx-ic {{ font-size: 1rem; font-weight: 700; }}
  .sx-hero-t {{ font-size: 2.15rem; line-height: 1.1; font-weight: 800; letter-spacing: -.03em;
    margin: 0; color: #fff; }}
  .sx-hero-t span {{ background: linear-gradient(90deg, #a5b4fc, #67e8f9); -webkit-background-clip: text;
    background-clip: text; color: transparent; }}
  .sx-hero-s {{ color: #cbd5e1; font-size: .95rem; display: flex; flex-wrap: wrap; gap: .5rem;
    align-items: center; }}
  .sx-hero-s .sep {{ opacity: .45; }}
  .sx-fresh {{ display: inline-flex; align-items: center; gap: .4rem; padding: 3px 11px;
    border-radius: 999px; font-size: .76rem; font-weight: 700; color: #fff;
    background: rgba(255,255,255,.1); border: 1px solid rgba(255,255,255,.18); }}
  .sx-fresh::before {{ content: ""; width: 7px; height: 7px; border-radius: 50%;
    background: var(--c); box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 30%, transparent); }}
  .sx-fresh.light {{ color: var(--c); background: color-mix(in srgb, var(--c) 10%, #fff);
    border-color: color-mix(in srgb, var(--c) 25%, #fff); }}
  .sx-hero-side {{ flex: 0 1 400px; min-width: 280px; border-radius: 1.1rem; padding: 1.05rem 1.2rem;
    background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.16);
    backdrop-filter: blur(6px); display: flex; flex-direction: column; gap: .7rem; }}
  .sx-health {{ display: flex; align-items: center; gap: .85rem; }}
  .sx-light {{ width: 46px; height: 46px; border-radius: 50%; flex: none; position: relative;
    background: radial-gradient(circle at 35% 30%, #fff8, transparent 45%), var(--c);
    box-shadow: 0 0 0 6px color-mix(in srgb, var(--c) 22%, transparent),
                0 0 28px 4px color-mix(in srgb, var(--c) 55%, transparent); }}
  .sx-light::after {{ content: ""; position: absolute; inset: -6px; border-radius: 50%;
    border: 2px solid var(--c); animation: sx-pulse 2.4s ease-out infinite; }}
  @keyframes sx-pulse {{ 0% {{ transform: scale(.85); opacity: .9; }}
                         100% {{ transform: scale(1.45); opacity: 0; }} }}
  .sx-health .k {{ font-size: .7rem; font-weight: 700; letter-spacing: .12em;
    text-transform: uppercase; color: #a5b4fc; }}
  .sx-health .v {{ font-size: 1.35rem; font-weight: 800; letter-spacing: -.02em; color: #fff; }}
  .sx-health .r {{ font-size: .86rem; color: #e2e8f0; line-height: 1.35; margin-top: .1rem; }}
  .sx-signals {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: .4rem; }}
  .sx-signal {{ border-radius: .7rem; padding: .45rem .55rem; background: rgba(15,23,42,.35);
    border: 1px solid rgba(255,255,255,.1); }}
  .sx-signal b {{ display: block; font-size: 1.15rem; font-weight: 800; color: var(--c); }}
  .sx-signal span {{ font-size: .68rem; color: #cbd5e1; font-weight: 600; }}
  .sx-hero-stat {{ display: flex; flex-direction: column; justify-content: center; gap: .3rem; }}
  .sx-hero-stat .k {{ font-size: .7rem; font-weight: 700; letter-spacing: .12em;
    text-transform: uppercase; color: #a5b4fc; }}
  .sx-hero-stat .v {{ font-size: 1.6rem; font-weight: 800; color: #fff; letter-spacing: -.02em; }}
  .sx-hero-stat .r {{ font-size: .85rem; color: #cbd5e1; }}

  /* KPIs */
  .sx-kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: .9rem; margin: 0 0 1.3rem; }}
  .sx-kpi {{ position: relative; background: {SURFACE}; border: 1px solid {GRID};
    border-radius: 1.1rem; padding: 1rem 1.1rem 1rem; overflow: hidden;
    box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 8px 24px -12px rgba(15,23,42,.12);
    display: flex; flex-direction: column; gap: .55rem; transition: transform .15s, box-shadow .15s; }}
  .sx-kpi:hover {{ transform: translateY(-2px);
    box-shadow: 0 2px 4px rgba(15,23,42,.05), 0 14px 30px -14px rgba(15,23,42,.22); }}
  .sx-kpi::before {{ content: ""; position: absolute; inset: 0 0 auto 0; height: 3px;
    background: linear-gradient(90deg, var(--c), color-mix(in srgb, var(--c) 35%, #fff)); }}
  .sx-kpi .top {{ display: flex; align-items: center; gap: .55rem; }}
  .sx-kpi .ic {{ width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center;
    color: var(--c); background: color-mix(in srgb, var(--c) 12%, #fff); }}
  .sx-kpi .lbl {{ font-size: .8rem; font-weight: 600; color: {INK_MUTED}; }}
  .sx-kpi .lbl .sx-ic {{ font-size: .95rem; vertical-align: -2px; color: #94a3b8; cursor: help; }}
  .sx-kpi .mid {{ display: flex; align-items: center; justify-content: space-between; gap: .5rem;
    min-height: 56px; }}
  .sx-kpi .val {{ font-size: 2.1rem; line-height: 1; font-weight: 800; color: {INK};
    letter-spacing: -.03em; font-variant-numeric: tabular-nums; }}
  .sx-kpi .val small {{ font-size: 1rem; color: {INK_MUTED}; font-weight: 700; margin-left: 2px; }}
  .sx-kpi .sub {{ font-size: .78rem; color: {INK_MUTED}; font-weight: 500; }}
  .sx-kpi .sub b {{ color: var(--c); font-weight: 700; }}
  .sx-ring {{ width: 56px; height: 56px; flex: none; border-radius: 50%; position: relative;
    display: grid; place-items: center;
    background: conic-gradient(var(--c) calc(var(--p) * 1%), #eef1f7 0); }}
  .sx-ring::before {{ content: ""; position: absolute; inset: 6px; border-radius: 50%;
    background: {SURFACE}; }}
  .sx-ring span {{ position: relative; font-size: .74rem; font-weight: 800; color: {INK};
    font-variant-numeric: tabular-nums; }}

  /* secciones */
  .sx-sec {{ display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem;
    margin: 1.4rem 0 .7rem; flex-wrap: wrap; }}
  .sx-sec .t {{ display: flex; align-items: center; gap: .55rem; font-size: 1.1rem; font-weight: 750;
    color: {INK}; letter-spacing: -.01em; }}
  .sx-sec .t .sx-ic {{ color: {ACCENT}; font-size: 1.25rem; }}
  .sx-sec .s {{ font-size: .84rem; color: {INK_MUTED}; }}

  /* pipeline por estado */
  .sx-pipe {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 1.1rem;
    padding: 1rem 1.1rem 1.05rem; margin-bottom: 1rem;
    box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  .sx-pipe .h {{ display: flex; justify-content: space-between; align-items: baseline;
    margin-bottom: .65rem; }}
  .sx-pipe .h .t {{ font-weight: 700; font-size: .95rem; color: {INK}; }}
  .sx-pipe .h .s {{ font-size: .8rem; color: {INK_MUTED}; }}
  .sx-pipe-bar {{ display: flex; height: 16px; border-radius: 999px; overflow: hidden; gap: 2px;
    background: #eef1f7; }}
  .sx-pipe-bar span {{ display: block; height: 100%; }}
  .sx-pipe-leg {{ display: flex; flex-wrap: wrap; gap: .4rem .5rem; margin-top: .8rem; }}
  .sx-leg {{ display: inline-flex; align-items: center; gap: .4rem; font-size: .78rem; font-weight: 600;
    color: {INK_SOFT}; padding: 3px 9px 3px 7px; border-radius: 999px; background: #f6f8fc;
    border: 1px solid {GRID}; }}
  .sx-leg i {{ width: 9px; height: 9px; border-radius: 3px; background: var(--c); }}
  .sx-leg b {{ color: {INK}; font-weight: 800; }}

  /* tarjetas de alertas */
  .sx-card {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 1.1rem;
    overflow: hidden; margin-bottom: 1rem; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  .sx-card-h {{ display: flex; align-items: center; gap: .65rem; padding: .85rem 1.1rem;
    border-bottom: 1px solid {GRID};
    background: linear-gradient(90deg, color-mix(in srgb, var(--c) 7%, #fff), #fff 70%); }}
  .sx-card-h .ic {{ width: 32px; height: 32px; border-radius: 10px; display: grid; place-items: center;
    background: color-mix(in srgb, var(--c) 14%, #fff); color: var(--c); }}
  .sx-card-h .t {{ font-weight: 700; font-size: .96rem; color: {INK}; }}
  .sx-card-h .s {{ font-size: .76rem; color: {INK_MUTED}; }}
  .sx-card-h .n {{ margin-left: auto; font-weight: 800; font-size: .82rem; padding: 2px 10px;
    border-radius: 999px; color: var(--c); background: color-mix(in srgb, var(--c) 12%, #fff); }}
  .sx-card-b {{ padding: .2rem 1.1rem .4rem; }}
  .sx-oks {{ display: flex; flex-wrap: wrap; gap: .5rem; margin: -.2rem 0 1rem; }}
  .sx-ok {{ display: inline-flex; align-items: center; gap: .4rem; padding: .45rem .8rem;
    border-radius: .8rem; font-size: .82rem; font-weight: 600; color: #166534;
    background: #f0fdf4; border: 1px solid #bbf7d0; }}
  .sx-ok .sx-ic {{ font-size: 1rem; color: #16a34a; }}
  .sx-vacio {{ color: {INK_MUTED}; font-size: .85rem; padding: .75rem 0; display: flex;
    align-items: center; gap: .4rem; }}
  .sx-row {{ padding: .75rem 0; border-bottom: 1px solid #f0f2f7; }}
  .sx-row:last-child {{ border-bottom: none; }}
  .sx-row .l1 {{ display: flex; align-items: center; gap: .55rem; flex-wrap: wrap; }}
  .sx-row .p {{ font-weight: 700; color: {INK}; font-size: .93rem; }}
  .sx-row .d {{ color: {INK_MUTED}; font-size: .83rem; display: inline-flex; align-items: center;
    gap: .35rem; }}
  .sx-row .x {{ margin-left: auto; display: flex; align-items: center; gap: .55rem;
    font-size: .8rem; color: {INK_MUTED}; font-variant-numeric: tabular-nums; font-weight: 600; }}
  .sx-row .c {{ color: {INK_MUTED}; font-size: .82rem; margin-top: .3rem; line-height: 1.45; }}
  .sx-row .c time {{ font-weight: 700; color: {INK_SOFT}; }}
  .sx-bar {{ width: 84px; height: 7px; border-radius: 999px; background: #eef1f7; overflow: hidden;
    display: inline-block; }}
  .sx-bar > span {{ display: block; height: 100%; border-radius: 999px; }}
  .sx-tag {{ display: inline-flex; align-items: center; gap: .3rem; padding: 2px 9px;
    border-radius: 999px; font-size: .72rem; font-weight: 700; white-space: nowrap;
    color: var(--c); background: color-mix(in srgb, var(--c) 10%, #fff);
    border: 1px solid color-mix(in srgb, var(--c) 28%, #fff); }}
  .sx-tag::before {{ content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--c); }}
  .sx-av {{ width: 22px; height: 22px; border-radius: 50%; display: inline-grid; place-items: center;
    color: #fff; font-size: .58rem; font-weight: 800; letter-spacing: .02em; flex: none;
    background: linear-gradient(135deg, var(--a), var(--b)); }}
  .sx-av.lg {{ width: 44px; height: 44px; font-size: .9rem; border-radius: 14px;
    box-shadow: 0 6px 16px -6px var(--a); }}

  /* tarjetas de personas */
  .sx-devs {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
    gap: .9rem; margin-bottom: 1.1rem; }}
  .sx-dev {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 1.1rem;
    padding: 1rem 1.05rem; display: flex; flex-direction: column; gap: .8rem;
    box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 8px 24px -14px rgba(15,23,42,.14); }}
  .sx-dev .h {{ display: flex; align-items: center; gap: .7rem; }}
  .sx-dev .h .n {{ font-weight: 750; color: {INK}; font-size: .98rem; line-height: 1.2; }}
  .sx-dev .h .r {{ color: {INK_MUTED}; font-size: .78rem; line-height: 1.3; margin-top: 2px;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
  .sx-dev .h .sx-tag {{ margin-left: auto; align-self: flex-start; }}
  .sx-cap .l {{ display: flex; justify-content: space-between; font-size: .76rem; color: {INK_MUTED};
    font-weight: 600; margin-bottom: .35rem; }}
  .sx-cap .l b {{ color: {INK}; }}
  .sx-slots {{ display: flex; gap: 4px; }}
  .sx-slots i {{ flex: 1; height: 9px; border-radius: 4px; background: #eef1f7; }}
  .sx-slots i.on {{ background: var(--c); }}
  .sx-slots i.over {{ background: repeating-linear-gradient(135deg, #dc2626 0 4px, #f87171 4px 8px); }}
  .sx-dev .f {{ display: flex; align-items: center; gap: .9rem; border-top: 1px solid #f0f2f7;
    padding-top: .75rem; }}
  .sx-dev .f .sx-ring, .sx-panel-h .sx-ring {{ width: 46px; height: 46px; }}
  .sx-dev .f .sx-ring::before, .sx-panel-h .sx-ring::before {{ inset: 5px; }}
  .sx-dev .f .sx-ring span, .sx-panel-h .sx-ring span {{ font-size: .68rem; }}
  .sx-mini {{ display: flex; gap: 1rem; flex: 1; justify-content: space-around; }}
  .sx-mini div {{ text-align: center; }}
  .sx-mini b {{ display: block; font-size: 1.05rem; font-weight: 800; color: {INK}; }}
  .sx-mini b.warn {{ color: #dc2626; }}
  .sx-mini span {{ font-size: .68rem; color: {INK_MUTED}; font-weight: 600; }}
  .sx-aus {{ font-size: .76rem; color: #92400e; background: #fffbeb; border: 1px solid #fde68a;
    padding: .35rem .6rem; border-radius: .6rem; display: flex; gap: .35rem; align-items: center; }}

  /* panel de persona con productos */
  .sx-panel {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 1.1rem;
    margin-bottom: .9rem; overflow: hidden; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  .sx-panel-h {{ display: flex; align-items: center; gap: .8rem; padding: .9rem 1.1rem;
    flex-wrap: wrap; border-bottom: 1px solid {GRID}; background: #fbfcfe; }}
  .sx-panel-h .who {{ display: flex; align-items: center; gap: .7rem; min-width: 240px; flex: 1; }}
  .sx-panel-h .n {{ font-weight: 750; font-size: 1rem; color: {INK}; }}
  .sx-panel-h .r {{ font-size: .8rem; color: {INK_MUTED}; }}
  .sx-panel-h .st {{ display: flex; align-items: center; gap: 1.2rem; flex-wrap: wrap; }}
  .sx-panel-h .st div {{ font-size: .72rem; color: {INK_MUTED}; font-weight: 600; text-align: right; }}
  .sx-panel-h .st b {{ display: block; font-size: 1rem; color: {INK}; font-weight: 800; }}
  .sx-prod {{ display: grid; grid-template-columns: minmax(180px, 1.3fr) 130px 150px 170px minmax(220px, 2.2fr);
    gap: .9rem; align-items: center; padding: .7rem 1.1rem; border-bottom: 1px solid #f0f2f7;
    font-size: .84rem; }}
  .sx-prod:last-child {{ border-bottom: none; }}
  .sx-prod.hd {{ font-size: .68rem; font-weight: 700; color: #94a3b8; text-transform: uppercase;
    letter-spacing: .08em; padding: .5rem 1.1rem; background: #fbfcfe; }}
  .sx-prod .p {{ font-weight: 650; color: {INK}; }}
  .sx-prod .a {{ display: flex; align-items: center; gap: .45rem; font-weight: 700; color: {INK_SOFT};
    font-variant-numeric: tabular-nums; }}
  .sx-prod .fx {{ color: {INK_MUTED}; font-size: .78rem; line-height: 1.4; font-variant-numeric: tabular-nums; }}
  .sx-prod .cm {{ color: {INK_MUTED}; font-size: .8rem; line-height: 1.4; display: -webkit-box;
    -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
  .sx-prod .cm time {{ font-weight: 700; color: {INK_SOFT}; }}
  @media (max-width: 1100px) {{
    .sx-prod {{ grid-template-columns: 1fr 1fr; }}
    .sx-prod.hd {{ display: none; }}
    .sx-signals {{ grid-template-columns: repeat(2, 1fr); }}
  }}

  /* subtareas por producto */
  .sx-pw {{ border-bottom: 1px solid #f0f2f7; }}
  .sx-pw:last-child {{ border-bottom: none; }}
  .sx-pw > .sx-prod {{ border-bottom: none; padding-bottom: .4rem; }}
  .sx-subs {{ padding: 0 1.1rem .75rem; }}
  .sx-subs > summary {{ list-style: none; cursor: pointer; user-select: none; display: inline-flex;
    align-items: center; gap: .5rem; padding: 3px 11px 3px 5px; border-radius: 999px;
    font-size: .74rem; font-weight: 700; color: {ACCENT}; background: #eef2ff;
    border: 1px solid #e0e7ff; }}
  .sx-subs > summary::-webkit-details-marker {{ display: none }}
  .sx-subs > summary:hover {{ background: #e0e7ff; }}
  .sx-subs > summary .sx-ic {{ font-size: 1.05rem; transition: transform .15s; }}
  .sx-subs[open] > summary .sx-ic {{ transform: rotate(90deg); }}
  .sx-subs > summary b {{ font-variant-numeric: tabular-nums; color: {INK}; }}
  .sx-subs .sx-bar {{ width: 54px; height: 5px; }}
  .sx-sublist {{ list-style: none; margin: .55rem 0 0 .6rem; padding: 0 0 0 1rem;
    border-left: 2px solid #e0e7ff; display: flex; flex-direction: column; gap: .35rem; }}
  .sx-sub {{ display: flex; align-items: center; gap: .55rem; font-size: .83rem; color: {INK_SOFT}; }}
  .sx-sub .ck {{ width: 17px; height: 17px; border-radius: 6px; border: 1.5px solid #c7d2fe;
    background: #fff; display: grid; place-items: center; flex: none; color: #fff; }}
  .sx-sub .ck .sx-ic {{ font-size: .85rem; font-weight: 700; }}
  .sx-sub.ok .ck {{ border-color: transparent;
    background: linear-gradient(135deg, {ACCENT}, {ACCENT_2}); }}
  .sx-sub.ok .t {{ color: #94a3b8; text-decoration: line-through; }}
  .sx-sub .m {{ margin-left: auto; display: flex; align-items: center; gap: .4rem; flex: none; }}
  .sx-dev .sx-sbar {{ display: flex; align-items: center; gap: .6rem; }}
  .sx-dev .sx-sbar .sx-bar {{ flex: 1; width: auto; }}

  /* lista de entregas */
  .sx-dl {{ display: flex; align-items: center; gap: .9rem; padding: .7rem 0;
    border-bottom: 1px solid #f0f2f7; }}
  .sx-dl:last-child {{ border-bottom: none; }}
  .sx-date {{ width: 56px; flex: none; text-align: center; border-radius: .8rem; padding: .35rem 0;
    background: linear-gradient(160deg, #eef2ff, #f5f3ff); border: 1px solid #e0e7ff; }}
  .sx-date b {{ display: block; font-size: 1.2rem; font-weight: 800; color: {ACCENT}; line-height: 1.1; }}
  .sx-date span {{ font-size: .62rem; font-weight: 700; color: {INK_MUTED}; text-transform: uppercase;
    letter-spacing: .06em; }}
  .sx-dl .m {{ flex: 1; min-width: 0; }}
  .sx-dl .m .p {{ font-weight: 700; color: {INK}; font-size: .92rem; }}
  .sx-dl .m .d {{ display: flex; align-items: center; gap: .5rem; margin-top: .25rem; flex-wrap: wrap;
    font-size: .78rem; color: {INK_MUTED}; }}
  .sx-count {{ text-align: right; flex: none; }}
  .sx-count b {{ display: block; font-size: 1.15rem; font-weight: 800; color: {INK}; }}
  .sx-count span {{ font-size: .7rem; color: {INK_MUTED}; font-weight: 600; }}
  .sx-foot {{ font-size: .8rem; color: {INK_MUTED}; display: flex; align-items: center; gap: .35rem;
    margin: .3rem 0 0; }}
  .sx-foot .sx-ic {{ font-size: 1rem; }}

  /* qué estamos haciendo, por área */
  .sx-areas-wrap {{ margin: .4rem 0 1.4rem; }}
  .sx-areas-hdr {{ display: flex; align-items: center; justify-content: space-between;
    gap: .6rem 1.2rem; flex-wrap: wrap; margin: 0 0 .75rem; }}
  .sx-areas-eyebrow {{ font-size: .78rem; font-weight: 700; letter-spacing: .1em;
    text-transform: uppercase; color: {INK_MUTED}; }}
  .sx-areas-leg {{ display: flex; align-items: center; flex-wrap: wrap; gap: .4rem .85rem; }}
  .sx-areas-leg-i {{ display: inline-flex; align-items: center; gap: .35rem;
    font-size: .74rem; font-weight: 500; color: {INK_MUTED}; }}
  .sx-areas-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 1rem; }}
  @media (max-width: 980px) {{
    .sx-areas-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 640px) {{
    .sx-areas-grid {{ grid-template-columns: 1fr; }}
  }}
  .sx-area-card {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 1rem;
    padding: 1.15rem 1.25rem 1.25rem; box-shadow: 0 1px 2px rgba(15,23,42,.04);
    display: flex; flex-direction: column; }}
  .sx-area-t {{ font-weight: 700; font-size: 1rem; color: {INK}; line-height: 1.25;
    margin: 0 0 .2rem; }}
  .sx-area-s {{ font-size: .78rem; color: {INK_MUTED}; margin: 0 0 .85rem;
    font-variant-numeric: tabular-nums; }}
  .sx-area-chips {{ display: flex; flex-wrap: wrap; gap: .45rem; }}
  .sx-area-chip {{ display: inline-flex; align-items: center; gap: .42rem;
    padding: .28rem .72rem; border-radius: 999px; background: #f8fafc;
    border: 1px solid #e2e8f0; font-size: .8rem; font-weight: 500; color: {INK_SOFT};
    line-height: 1.3; }}
  .sx-area-dot {{ width: 7px; height: 7px; border-radius: 50%; background: var(--c);
    flex: none; display: inline-block; }}
</style>
"""


def _registrar_plotly() -> None:
    axis = {
        "showgrid": True,
        "gridcolor": "#eef1f7",
        "zeroline": False,
        "linecolor": GRID,
        "ticks": "",
        "tickfont": {"color": INK_MUTED, "size": 12},
        "title": {"font": {"color": INK_MUTED, "size": 12}},
        "automargin": True,
    }
    pio.templates[PLOTLY_TEMPLATE] = go.layout.Template(
        layout={
            "font": {"family": FONT_FAMILY, "color": INK, "size": 13},
            "paper_bgcolor": "rgba(0,0,0,0)",
            "plot_bgcolor": "rgba(0,0,0,0)",
            "colorway": [ACCENT, ACCENT_3, "#f59e0b", "#10b981", "#ec4899", ACCENT_2],
            "margin": {"l": 8, "r": 16, "t": 16, "b": 8},
            "xaxis": axis,
            "yaxis": {**axis, "showgrid": False},
            "legend": {
                "orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0,
                "font": {"color": INK_MUTED, "size": 12}, "title": {"text": ""},
            },
            "hoverlabel": {
                "bgcolor": INK, "bordercolor": INK,
                "font": {"family": FONT_FAMILY, "color": "#fff", "size": 12},
            },
            "bargap": 0.35,
        }
    )


def aplicar() -> None:
    _registrar_plotly()
    st.html(CSS)
    st.logo(_LOGO, icon_image=_MARCA, size="large")


_MARCA_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#818cf8"/><stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>'
    '<rect width="40" height="40" rx="11" fill="url(#g)"/>'
    '<path d="M20 8l3.2 8.8L32 20l-8.8 3.2L20 32l-3.2-8.8L8 20l8.8-3.2z" fill="#0b1224"/></svg>'
)
_LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 40">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#818cf8"/><stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>'
    '<rect width="40" height="40" rx="11" fill="url(#g)"/>'
    '<path d="M20 8l3.2 8.8L32 20l-8.8 3.2L20 32l-3.2-8.8L8 20l8.8-3.2z" fill="#0b1224"/>'
    '<text x="52" y="19" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="16" font-weight="800" '
    'fill="#ffffff">Status IA</text>'
    '<text x="52" y="35" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" font-weight="600" '
    'fill="#94a3b8" letter-spacing="1.2">EQUIPO PRODUCTO IA</text></svg>'
)
_MARCA = _MARCA_SVG
_LOGO = _LOGO_SVG


# ---------- utilidades ----------
def esc(texto: object) -> str:
    return html.escape("" if texto is None else str(texto))


def icono(nombre: str) -> str:
    return f'<span class="sx-ic">{nombre}</span>'


def nombre_persona(dev: str) -> str:
    """CARLOS JIMENEZ → Carlos Jimenez (solo para mostrar)."""
    return dev.title() if dev.isupper() else dev


def iniciales(nombre: str) -> str:
    partes = [p for p in nombre.replace("—", " ").split() if p[:1].isalpha()]
    return "".join(p[0] for p in partes[:2]).upper() or "?"


def registrar_personas(nombres: list[str]) -> None:
    """Fija el color de avatar de cada persona por su orden en el status (sin repetir hasta 8)."""
    _ORDEN_PERSONAS.clear()
    _ORDEN_PERSONAS.update({n.strip().upper(): i for i, n in enumerate(nombres)})


def avatar(nombre: str, grande: bool = False) -> str:
    clave = nombre.strip().upper()
    i = _ORDEN_PERSONAS.get(clave, zlib.crc32(clave.encode()))
    a, b = _AVATARES[i % len(_AVATARES)]
    clase = "sx-av lg" if grande else "sx-av"
    return (f'<span class="{clase}" style="--a:{a};--b:{b}" title="{esc(nombre_persona(nombre))}">'
            f"{esc(iniciales(nombre))}</span>")


def anillo(pct: float, color: str = ACCENT, texto: str | None = None) -> str:
    """Anillo de progreso con conic-gradient (st.html descarta el SVG en línea)."""
    p = max(0.0, min(100.0, float(pct)))
    etiqueta = f"{round(p)}%" if texto is None else texto
    return (f'<div class="sx-ring" style="--p:{p:.1f};--c:{color}" title="{esc(etiqueta)}">'
            f"<span>{esc(etiqueta)}</span></div>")


def tag(texto: str, color: str) -> str:
    return f'<span class="sx-tag" style="--c:{color}">{esc(texto)}</span>'


def barra(pct: int, color: str = ACCENT) -> str:
    pct = max(0, min(100, pct))
    return f'<span class="sx-bar"><span style="width:{pct}%;background:{color}"></span></span>'


def dias_desde(generado: str, *, hoy: datetime | None = None) -> int | None:
    try:
        fecha = datetime.strptime(generado[:10], "%Y-%m-%d")
    except ValueError:
        return None
    ahora = hoy or pm_modelo.ahora_local()
    if ahora.tzinfo is not None:
        ahora = ahora.astimezone(pm_modelo.zona_horaria())
    return (ahora.date() - fecha.date()).days


def frescura(generado: str, *, hoy: datetime | None = None, claro: bool = False) -> str:
    """Badge 'Actualizado hoy / hace N días' (verde ≤1, ámbar ≤3, rojo >3)."""
    dias = dias_desde(generado, hoy=hoy)
    if dias is None:
        return ""
    texto = "Actualizado hoy" if dias <= 0 else "Actualizado ayer" if dias == 1 else f"Hace {dias} días"
    tono = "ok" if dias <= 1 else "alerta" if dias <= 3 else "critico"
    if dias > 3:
        texto += " · puede estar desactualizado"
    color = {"ok": "#22c55e", "alerta": "#f59e0b", "critico": "#ef4444"}[tono]
    if claro:
        color = TONOS[tono][0]
    return f'<span class="sx-fresh{" light" if claro else ""}" style="--c:{color}">{texto}</span>'


# ---------- bloques ----------
def hero(titulo: str, subtitulo: str, generado: str | None = None, lado: str = "",
         eyebrow: str = "Equipo Producto IA", resaltar: str = "") -> None:
    """Encabezado con degradado de marca; `resaltar` se pinta con el degradado del título."""
    t = esc(titulo) + (f" <span>{esc(resaltar)}</span>" if resaltar else "")
    meta = [f"<span>{esc(subtitulo)}</span>"] if subtitulo else []
    if generado:
        meta += ['<span class="sep">•</span>', f"<span>Datos al {esc(generado)}</span>",
                 frescura(generado)]
    st.html(
        f'<div class="sx-hero"><div class="sx-hero-main">'
        f'<div class="sx-eyebrow"><span class="sx-mark">{icono("auto_awesome")}</span>{esc(eyebrow)}</div>'
        f'<div class="sx-hero-t">{t}</div><div class="sx-hero-s">{"".join(meta)}</div></div>'
        + (f'<div class="sx-hero-side">{lado}</div>' if lado else "")
        + "</div>"
    )


def panel_salud(nivel: str, titulo: str, resumen: str, senales: list[tuple[str, int, str]]) -> str:
    color = SEMAFORO.get(nivel, SEMAFORO["ámbar"])
    sen_color = {"critico": "#fca5a5", "alerta": "#fcd34d", "ok": "#86efac"}
    celdas = "".join(
        f'<div class="sx-signal" style="--c:{sen_color[t]}"><b>{n}</b><span>{esc(e)}</span></div>'
        for e, n, t in senales
    )
    return (
        f'<div class="sx-health" style="--c:{color}"><div class="sx-light"></div>'
        f'<div><div class="k">Salud del equipo</div><div class="v">{esc(titulo)}</div>'
        f'<div class="r">{esc(resumen)}</div></div></div>'
        f'<div class="sx-signals">{celdas}</div>'
    )


def stat_lateral(clave: str, valor: str, detalle: str = "") -> str:
    return (f'<div class="sx-hero-stat"><div class="k">{esc(clave)}</div>'
            f'<div class="v">{esc(valor)}</div>'
            + (f'<div class="r">{esc(detalle)}</div>' if detalle else "") + "</div>")


def kpi(etiqueta: str, valor: object, ic: str, color: str = ACCENT, sub: str = "",
        anillo_pct: float | None = None, ayuda: str = "", sufijo: str = "") -> str:
    """Tarjeta de indicador: icono, valor grande, texto secundario y anillo opcional."""
    info = f' <span class="sx-ic" title="{esc(ayuda)}">info</span>' if ayuda else ""
    ring = anillo(anillo_pct, color) if anillo_pct is not None else ""
    suf = f"<small>{esc(sufijo)}</small>" if sufijo else ""
    return (
        f'<div class="sx-kpi" style="--c:{color}">'
        f'<div class="top"><span class="ic">{icono(ic)}</span><span class="lbl">{esc(etiqueta)}{info}</span></div>'
        f'<div class="mid"><div class="val">{esc(valor)}{suf}</div>{ring}</div>'
        + (f'<div class="sub">{sub}</div>' if sub else "")
        + "</div>"
    )


def kpis(tarjetas: list[str]) -> None:
    st.html(f'<div class="sx-kpis">{"".join(tarjetas)}</div>')


def seccion(titulo: str, subtitulo: str = "", ic: str = "") -> None:
    st.html(
        f'<div class="sx-sec"><div class="t">{icono(ic) if ic else ""}{esc(titulo)}</div>'
        + (f'<div class="s">{esc(subtitulo)}</div>' if subtitulo else "")
        + "</div>"
    )


def pipeline(conteo: dict[str, int], colores: dict[str, str], titulo: str, subtitulo: str = "") -> str:
    total = sum(conteo.values()) or 1
    segs = "".join(
        f'<span style="width:{n / total * 100:.2f}%;background:{colores.get(e, "#94a3b8")}" '
        f'title="{esc(e)}: {n}"></span>'
        for e, n in conteo.items() if n
    )
    leyenda = "".join(
        f'<span class="sx-leg" style="--c:{colores.get(e, "#94a3b8")}"><i></i>{esc(e)}<b>{n}</b></span>'
        for e, n in conteo.items() if n
    )
    return (
        f'<div class="sx-pipe"><div class="h"><span class="t">{esc(titulo)}</span>'
        f'<span class="s">{esc(subtitulo)}</span></div>'
        f'<div class="sx-pipe-bar">{segs}</div><div class="sx-pipe-leg">{leyenda}</div></div>'
    )


def tarjeta(titulo: str, filas: list[str], tono: str, vacio: str = "Sin pendientes",
            ic: str = "flag", subtitulo: str = "") -> str:
    color, _ = TONOS[tono if filas else "ok"]
    cuerpo = "".join(filas) or f'<div class="sx-vacio">{icono("check_circle")} {esc(vacio)}</div>'
    return (
        f'<div class="sx-card" style="--c:{color}">'
        f'<div class="sx-card-h"><span class="ic">{icono(ic)}</span>'
        f'<div><div class="t">{esc(titulo)}</div>'
        + (f'<div class="s">{esc(subtitulo)}</div>' if subtitulo else "")
        + f'</div><span class="n">{len(filas)}</span></div>'
        f'<div class="sx-card-b">{cuerpo}</div></div>'
    )


def sin_pendientes(titulos: list[str]) -> str:
    if not titulos:
        return ""
    oks = "".join(f'<span class="sx-ok">{icono("check_circle")}{esc(t)}: sin pendientes</span>'
                  for t in titulos)
    return f'<div class="sx-oks">{oks}</div>'


def slots(activos: int, cupo: int, color: str) -> str:
    total = max(activos, cupo, 1)
    celdas = []
    for i in range(total):
        if i < min(activos, cupo):
            celdas.append('<i class="on"></i>')
        elif i < activos:
            celdas.append('<i class="over"></i>')
        else:
            celdas.append("<i></i>")
    return f'<div class="sx-slots" style="--c:{color}">{"".join(celdas)}</div>'


def tarjeta_persona(fila: dict, ausencias: str = "",
                    subtareas_persona: tuple[int, int] | None = None) -> str:
    """Tarjeta de una persona del panorama de capacidad (fila de equipo._panorama)."""
    carga = fila["Carga"]
    color = CARGA_COLOR.get(carga, ACCENT)
    barra_color = {"Sobre cupo": ACCENT, "Al límite": "#f59e0b"}.get(carga, "#10b981")
    activos, cupo = int(fila["Activos"]), int(fila["Cupo"])
    libres = cupo - activos
    lib = (f"{libres} libre{'s' if libres != 1 else ''}" if libres > 0
           else "sin espacio" if libres == 0 else f"{-libres} sobre cupo")
    bloq = int(fila["Bloqueados"])
    aus = (f'<div class="sx-aus">{icono("event_busy")}Ausencias: {esc(ausencias)}</div>'
           if ausencias else "")
    return (
        f'<div class="sx-dev"><div class="h">{avatar(fila["Desarrollador"], grande=True)}'
        f'<div><div class="n">{esc(nombre_persona(fila["Desarrollador"]))}</div>'
        f'<div class="r">{esc(fila.get("Rol", ""))}</div></div>{tag(carga, color)}</div>'
        f'<div class="sx-cap"><div class="l"><span>Capacidad · <b>{activos}/{cupo} activos</b></span>'
        f'<span>{lib}</span></div>{slots(activos, cupo, barra_color)}</div>{aus}'
        f'{progreso_subtareas(*subtareas_persona) if subtareas_persona else ""}'
        f'<div class="f">{anillo(fila["Avance medio"], ACCENT)}'
        f'<div class="sx-mini"><div><b>{int(fila["Productos"])}</b><span>Productos</span></div>'
        f'<div><b class="{"warn" if bloq else ""}">{bloq}</b><span>Bloqueados</span></div>'
        f'<div><b>{int(fila["En QA/Testing"])}</b><span>QA/Testing</span></div>'
        f'<div><b>{int(fila["En producción"])}</b><span>Producción</span></div></div></div></div>'
    )


def subtareas(subs: list, *, hoy: date | None = None) -> str:
    """Bloque desplegable con las subtareas de un producto (vacío si no hay ninguna)."""
    if not subs:
        return ""
    hoy = hoy or pm_modelo.hoy_local()
    hechas = sum(1 for s in subs if s.hecha)
    color = "#16a34a" if hechas == len(subs) else ACCENT
    items = []
    for s in subs:
        meta = []
        if s.responsable:
            meta.append(tag(f"@{s.responsable}", ACCENT_2))
        if s.fecha:
            vencida = not s.hecha and s.fecha < hoy.isoformat()
            meta.append(tag(s.fecha, "#dc2626" if vencida else "#64748b"))
        items.append(
            f'<li class="sx-sub{" ok" if s.hecha else ""}"><span class="ck">'
            f'{icono("check") if s.hecha else ""}</span><span class="t">{esc(s.texto)}</span>'
            f'<span class="m">{"".join(meta)}</span></li>'
        )
    return (
        f'<details class="sx-subs"><summary>{icono("chevron_right")}Subtareas '
        f'<b>{hechas}/{len(subs)}</b>{barra(round(hechas / len(subs) * 100), color)}</summary>'
        f'<ul class="sx-sublist">{"".join(items)}</ul></details>'
    )


def producto_con_subtareas(fila: str, subs: list) -> str:
    """La fila de un producto; con subtareas, la fila más su bloque desplegable."""
    return f'<div class="sx-pw">{fila}{subtareas(subs)}</div>' if subs else fila


def progreso_subtareas(hechas: int, total: int) -> str:
    """Resumen de subtareas para la tarjeta de una persona (vacío si no tiene ninguna)."""
    if not total:
        return ""
    color = "#16a34a" if hechas == total else ACCENT
    return (
        f'<div class="sx-cap"><div class="l"><span>Subtareas · <b>{hechas}/{total}</b></span>'
        f'<span>{round(hechas / total * 100)}%</span></div>'
        f'<div class="sx-sbar">{barra(round(hechas / total * 100), color)}</div></div>'
    )


def personas(filas: list[str]) -> None:
    st.html(f'<div class="sx-devs">{"".join(filas)}</div>')


def nota(texto: str, ic: str = "info") -> None:
    st.html(f'<div class="sx-foot">{icono(ic)}{esc(texto)}</div>')


def plotly(fig: go.Figure, alto: int | None = None) -> None:
    fig.update_layout(template=PLOTLY_TEMPLATE)
    if alto:
        fig.update_layout(height=alto)
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, theme=None)


# ---------- compatibilidad con las páginas ----------
def page_header(title: str, subtitle: str) -> None:
    hero(title, subtitle)


def encabezado(titulo: str, generado: str | None, detalle: str = "") -> None:
    hero(titulo, detalle, generado)
