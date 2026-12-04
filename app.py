"""Status IA — tablero Streamlit (sin GitHub para los datos).

El status.md se carga desde la propia app (barra lateral, con contraseña) y se
guarda en data/status.md en el servidor. Streamlit Cloud borra ese archivo si la
app se reinicia o se duerme: en ese caso basta con volver a cargarlo.
La contraseña se define en .streamlit/secrets.toml (local) o en
Settings → Secrets (Streamlit Cloud) como:  ADMIN_PASSWORD = "..."
"""
from __future__ import annotations

import hmac
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).parent / "data" / "status.md"

st.set_page_config(page_title="Status IA — Equipo Producto IA", page_icon="📊", layout="wide")

ESTADO_COLOR = {
    "Bloqueado": "#dc2626", "Freezado": "#64748b", "Pendiente": "#a16207",
    "En desarrollo": "#2563eb", "Elaborando": "#7c3aed", "QA": "#0891b2",
    "Testing": "#0d9488", "Fixing bugs": "#ea580c", "Producción": "#16a34a",
}


# ---------- carga / guardado ----------
@st.cache_data(show_spinner=False)
def _leer(mtime: float) -> str:  # mtime invalida la caché cuando cambia el archivo
    return DATA.read_text(encoding="utf-8")


def cargar_status() -> str:
    return _leer(DATA.stat().st_mtime) if DATA.exists() else ""


def guardar_status(texto: str) -> None:
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(texto, encoding="utf-8")


def password_configurada() -> tuple[str, str]:
    """Devuelve (contraseña, diagnóstico). Acepta ADMIN_PASSWORD en cualquier
    mayúscula/minúscula, también dentro de una sección [..]. El diagnóstico
    solo muestra NOMBRES de claves, nunca valores."""
    try:
        sec = st.secrets.to_dict()
    except Exception as e:  # TOML inválido o sin secrets
        return "", f"Los secrets no se pudieron leer ({type(e).__name__}). Formato esperado: ADMIN_PASSWORD = \"tu-contraseña\" (con comillas)."
    def buscar(d: dict) -> str:
        for k, v in d.items():
            if isinstance(v, dict):
                r = buscar(v)
                if r:
                    return r
            elif k.strip().lower() == "admin_password" and str(v).strip():
                return str(v).strip()
        return ""
    clave = buscar(sec)
    if clave:
        return clave, ""
    nombres = ", ".join(sec.keys()) or "ninguna"
    return "", f"Falta ADMIN_PASSWORD en los secrets. Claves encontradas: {nombres}."


def panel_carga() -> None:
    """Barra lateral: subir un status.md nuevo (protegido con contraseña)."""
    with st.sidebar.expander("⤒ Cargar status.md", expanded=not DATA.exists()):
        clave, diag = password_configurada()
        if not clave:
            st.warning(diag)
            return
        pwd = st.text_input("Contraseña", type="password", key="pwd")
        archivo = st.file_uploader("status.md del portafolio", type=["md"], key="up")
        if st.button("Publicar", type="primary", width="stretch", disabled=archivo is None):
            if not hmac.compare_digest(pwd.encode(), clave.encode()):
                st.error("Contraseña incorrecta.")
                return
            texto = archivo.getvalue().decode("utf-8", errors="replace")
            if not re.search(r"^Generado:", texto, re.M):
                st.error("No parece un status.md del portafolio (falta 'Generado:').")
                return
            guardar_status(texto)
            st.success("Status publicado.")
            st.rerun()


# ---------- parser de status.md ----------
def secciones(md: str, nivel: int) -> dict[str, str]:
    """Divide el texto por encabezados del nivel dado (## o ###)."""
    marca = "#" * nivel + " "
    out: dict[str, str] = {}
    actual = None
    buf: list[str] = []
    for line in md.splitlines():
        if line.startswith(marca) and not line.startswith(marca + "#"):
            if actual is not None:
                out[actual] = "\n".join(buf).strip()
            actual, buf = line[len(marca):].strip(), []
        elif actual is not None:
            buf.append(line)
    if actual is not None:
        out[actual] = "\n".join(buf).strip()
    return out


def tabla(texto: str) -> pd.DataFrame:
    filas = [l.strip() for l in texto.splitlines() if l.strip().startswith("|")]
    if len(filas) < 2:
        return pd.DataFrame()
    celdas = lambda l: [c.strip() for c in l.strip("|").split("|")]
    cab = celdas(filas[0])
    datos = [celdas(l) for l in filas[2:]]
    return pd.DataFrame([d for d in datos if len(d) == len(cab)], columns=cab)


def vinetas(texto: str) -> list[str]:
    return [l[2:].strip() for l in texto.splitlines() if l.startswith("- ")]


def pct(s: str) -> int:
    m = re.search(r"-?\d+", str(s))
    return int(m.group()) if m else 0


def parse(md: str) -> dict:
    g = re.search(r"^Generado:\s*(.+)$", md, re.M)
    h2 = secciones(md, 2)
    detalle = {}
    for dev, cuerpo in secciones(h2.get("Detalle por desarrollador", ""), 3).items():
        lineas = [l for l in cuerpo.splitlines() if l.strip() and not l.startswith("|")]
        aus = next((l.split(":", 1)[1].strip() for l in lineas if l.startswith("Ausencias:")), "")
        desc = " ".join(l for l in lineas if not l.startswith("Ausencias:"))
        detalle[dev] = {"desc": desc, "ausencias": aus, "tabla": tabla(cuerpo)}
    return {
        "generado": g.group(1).strip() if g else "—",
        "resumen": vinetas(h2.get("Resumen", "")),
        "atencion": {k: [v for v in vinetas(t) if v != "Ninguno"]
                     for k, t in secciones(h2.get("Requiere atención", ""), 3).items()},
        "capacidad": tabla(h2.get("Capacidad", "")),
        "capacidad_nota": next((l for l in h2.get("Capacidad", "").splitlines()
                                if l.startswith("Con capacidad")), ""),
        "detalle": detalle,
        "prodqa": [v for v in vinetas(h2.get("Producción y QA", "")) if v != "Ninguno"],
    }


def resumen_valor(resumen: list[str], clave: str) -> str:
    for r in resumen:
        if r.lower().startswith(clave.lower()):
            return r.split(":", 1)[1].strip()
    return "—"


def chip(estado: str) -> str:
    c = ESTADO_COLOR.get(estado, "#475569")
    return (f'<span style="background:{c}1a;color:{c};border:1px solid {c};'
            f'padding:2px 8px;border-radius:999px;font-size:12px;font-weight:700">{estado}</span>')


def md_inline(s: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)


# ---------- roadmap ----------
_FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")


def _f(s) -> pd.Timestamp | None:
    m = _FECHA.search(str(s or ""))
    return pd.Timestamp(m.group()) if m else None


def roadmap_df(detalle: dict) -> tuple[pd.DataFrame, list[dict]]:
    """Barras de Desarrollo (Inicio→Fin) y QA (Pruebas). Igual que el portafolio:
    si falta una de las dos fechas se estima ±3 meses y se marca como estimada."""
    barras, sin_fechas = [], []
    for dev, d in detalle.items():
        t = d["tabla"]
        if t.empty:
            continue
        for _, r in t.iterrows():
            ini, fin, est = _f(r.get("Inicio")), _f(r.get("Fin")), False
            if ini is not None and fin is None:
                fin, est = ini + pd.DateOffset(months=3), True
            elif fin is not None and ini is None:
                ini, est = fin - pd.DateOffset(months=3), True
            base = {"Desarrollador": dev, "Producto": r["Producto"], "Estado": r["Estado"],
                    "Avance": pct(r["Avance"])}
            if ini is not None:
                barras.append({**base, "Fase": "Desarrollo", "Inicio": ini, "Fin": max(fin, ini),
                               "Fechas": f"{ini:%Y-%m-%d} → {fin:%Y-%m-%d}" + (" (estimado)" if est else ""),
                               "Estimado": est})
            pr = _FECHA.findall(str(r.get("Pruebas", "")))
            if pr:
                qi, qf = pd.Timestamp(pr[0]), pd.Timestamp(pr[-1])
                barras.append({**base, "Fase": "QA / Pruebas", "Inicio": qi, "Fin": max(qf, qi),
                               "Fechas": f"{qi:%Y-%m-%d} → {qf:%Y-%m-%d}", "Estimado": False})
            if ini is None and not pr:
                sin_fechas.append({**base, "Último comentario": r.get("Último comentario", "")})
    return pd.DataFrame(barras), sin_fechas


# ---------- UI ----------
panel_carga()
md = cargar_status()
st.markdown("## 📊 Status IA — Equipo Producto IA")
if not md:
    st.info("Aún no hay status cargado. En el portafolio pulsa **⤓ status.md** y "
            "súbelo desde **⤒ Cargar status.md** en la barra lateral.")
    st.stop()
S = parse(md)
st.caption(f"Generado: **{S['generado']}**")

# filtros (sidebar)
devs = list(S["detalle"].keys())
todas = pd.concat([d["tabla"].assign(Desarrollador=n) for n, d in S["detalle"].items()
                   if not d["tabla"].empty], ignore_index=True) if devs else pd.DataFrame()
with st.sidebar:
    st.header("Filtros")
    f_dev = st.multiselect("Desarrollador", devs)
    estados = sorted(todas["Estado"].unique()) if not todas.empty else []
    f_est = st.multiselect("Estado", estados)
    f_txt = st.text_input("Buscar producto")

# KPIs
prod = resumen_valor(S["resumen"], "Productos asignados")
k = st.columns(5)
k[0].metric("Desarrolladores", resumen_valor(S["resumen"], "Desarrolladores"))
k[1].metric("Productos", prod.split(" ")[0] if prod != "—" else "—")
m = re.search(r"activos:\s*(\d+)", prod)
k[2].metric("Activos", m.group(1) if m else "—")
k[3].metric("Avance medio", resumen_valor(S["resumen"], "Avance medio"))
n_alert = sum(len(v) for v in S["atencion"].values())
k[4].metric("Alertas", n_alert)

tab_res, tab_det, tab_rm, tab_cap = st.tabs(
    ["⚠️ Requiere atención", "📋 Detalle", "🗓️ Roadmap", "👥 Capacidad"])

with tab_res:
    por_estado = resumen_valor(S["resumen"], "Por estado")
    if por_estado != "—":
        st.markdown(" ".join(chip(re.sub(r"\s+\d+$", "", e.strip())) + f" <b>{pct(e.split()[-1])}</b>&nbsp;"
                             for e in por_estado.split("·")), unsafe_allow_html=True)
        st.write("")
    cols = st.columns(2)
    for i, (titulo, items) in enumerate(S["atencion"].items()):
        with cols[i % 2].container(border=True):
            st.markdown(f"**{titulo}**")
            if items:
                for it in items:
                    st.markdown(f"<div style='font-size:14px;margin:4px 0'>• {md_inline(it)}</div>",
                                unsafe_allow_html=True)
            else:
                st.caption("Ninguno ✅")
    with st.container(border=True):
        st.markdown(f"**Producción y QA ({len(S['prodqa'])})**")
        for it in S["prodqa"] or ["Ninguno"]:
            st.markdown(f"<div style='font-size:14px;margin:4px 0'>• {md_inline(it)}</div>",
                        unsafe_allow_html=True)

with tab_det:
    for dev, d in S["detalle"].items():
        if f_dev and dev not in f_dev:
            continue
        t = d["tabla"].copy()
        if t.empty:
            continue
        if f_est:
            t = t[t["Estado"].isin(f_est)]
        if f_txt:
            t = t[t["Producto"].str.contains(f_txt, case=False, na=False)]
        if t.empty:
            continue
        t["Avance"] = t["Avance"].map(pct)
        prom = round(d["tabla"]["Avance"].map(pct).mean())
        with st.expander(f"**{dev}** · {len(d['tabla'])} productos · {prom}% promedio", expanded=True):
            if d["desc"]:
                st.caption(d["desc"])
            if d["ausencias"]:
                st.info(f"Ausencias: {d['ausencias']}")
            st.dataframe(
                t, hide_index=True, width="stretch",
                column_config={
                    "Avance": st.column_config.ProgressColumn("Avance", min_value=0, max_value=100, format="%d%%"),
                    "Último comentario": st.column_config.TextColumn(width="large"),
                })

with tab_rm:
    rm, sin_fechas = roadmap_df(S["detalle"])
    if not rm.empty:
        if f_dev:
            rm = rm[rm["Desarrollador"].isin(f_dev)]
        if f_est:
            rm = rm[rm["Estado"].isin(f_est)]
        if f_txt:
            rm = rm[rm["Producto"].str.contains(f_txt, case=False, na=False)]
    c1, c2 = st.columns([3, 1])
    vista = c1.segmented_control("Vista", ["Todo", "3 meses", "6 meses", "Año"], default="Todo",
                                 label_visibility="collapsed")
    ver_qa = c2.toggle("Mostrar QA / Pruebas", value=True)
    if not ver_qa and not rm.empty:
        rm = rm[rm["Fase"] == "Desarrollo"]
    if rm.empty:
        st.info("No hay productos con fechas para los filtros seleccionados.")
    else:
        hoy = pd.Timestamp.today().normalize()
        meses = {"3 meses": 3, "6 meses": 6, "Año": 12}.get(vista or "Todo")
        if meses:
            dom = [hoy - pd.DateOffset(months=1), hoy + pd.DateOffset(months=meses)]
        else:
            dom = [min(rm["Inicio"].min(), hoy) - pd.Timedelta(days=7),
                   max(rm["Fin"].max(), hoy) + pd.Timedelta(days=7)]
        dom = [d.strftime("%Y-%m-%d") for d in dom]
        orden_est = list(ESTADO_COLOR)
        rm = rm.copy()
        rm["Fila"] = rm.apply(lambda r: r["Producto"] if r["Fase"] == "Desarrollo"
                              else f"{r['Producto']} · QA", axis=1)
        rm["Ini"] = rm["Inicio"].dt.strftime("%Y-%m-%d")
        rm["Fn"] = rm["Fin"].dt.strftime("%Y-%m-%d")
        meses_es = "['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']"
        eje = alt.Axis(format="%b", labelAngle=0, grid=True, tickCount={"interval": "month", "step": 1},
                       labelExpr=f"{meses_es}[month(datum.value)] + ' ' + timeFormat(datum.value, '%y')",
                       orient="top")
        base = alt.Chart().encode(
            y=alt.Y("Fila:N", title=None, sort=None, axis=alt.Axis(labelLimit=260)))
        barras = base.mark_bar(cornerRadius=4).encode(
            x=alt.X("Ini:T", title=None, scale=alt.Scale(domain=dom, clamp=True), axis=eje),
            x2="Fn:T",
            color=alt.Color("Estado:N", scale=alt.Scale(domain=orden_est,
                            range=[ESTADO_COLOR[k] for k in orden_est]),
                            legend=alt.Legend(orient="top", title=None, columns=9)),
            opacity=alt.condition("datum.Estimado", alt.value(0.45), alt.value(1)),
            strokeDash=alt.condition("datum.Fase == 'QA / Pruebas'", alt.value([4, 2]), alt.value([0])),
            stroke=alt.condition("datum.Fase == 'QA / Pruebas'", alt.value("#111827"), alt.value(None)),
            tooltip=["Producto", "Desarrollador", "Fase", "Estado",
                     alt.Tooltip("Avance:Q", format="d", title="Avance %"), "Fechas"])
        hoy_s = hoy.strftime("%Y-%m-%d")
        rm["Hoy"] = hoy_s
        regla = alt.Chart().mark_rule(color="#dc2626", strokeWidth=2).encode(
            x=alt.X("Hoy:T", scale=alt.Scale(domain=dom, clamp=True)), tooltip=alt.value(None))
        graf = (alt.layer(barras, regla, data=rm)
                .properties(width="container", height=alt.Step(24))
                .facet(row=alt.Row("Desarrollador:N", sort=list(dict.fromkeys(rm["Desarrollador"])),
                                   title=None, header=alt.Header(labelAngle=0, labelAlign="left",
                                                                  labelAnchor="start", labelOrient="top",
                                                                  labelFontWeight="bold", labelFontSize=13)))
                .resolve_scale(y="independent")
                .configure_view(stroke="#e5e7eb")
                .configure_axis(labelFontSize=11))
        st.altair_chart(graf, width="stretch")
        st.caption("Barras sólidas: desarrollo · barras con borde punteado: QA / pruebas · "
                   "semitransparentes: fin o inicio estimado (±3 meses) · línea roja: hoy.")
    if sin_fechas:
        sf = pd.DataFrame(sin_fechas)
        if f_dev:
            sf = sf[sf["Desarrollador"].isin(f_dev)]
        if f_est:
            sf = sf[sf["Estado"].isin(f_est)]
        if not sf.empty:
            with st.expander(f"Productos sin fechas ({len(sf)})"):
                st.dataframe(sf, hide_index=True, width="stretch", column_config={
                    "Avance": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%")})

with tab_cap:
    cap = S["capacidad"].copy()
    if not cap.empty:
        for c in ["Productos", "Activos", "Cupo", "Disponible"]:
            cap[c] = cap[c].map(pct)
        cap["Avance medio"] = cap["Avance medio"].map(pct)
        st.bar_chart(cap.set_index("Desarrollador")[["Activos", "Cupo"]], stack=False, height=300)
        st.dataframe(cap, hide_index=True, width="stretch", column_config={
            "Avance medio": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%")})
    if S["capacidad_nota"]:
        st.success(S["capacidad_nota"])
