"""Ficha individual integral de un Producto (11 pestañas de trazabilidad completa)."""

from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import integraciones_git
import pm_modelo
import pm_permisos
import pm_servicio
import pm_ui
from paginas import actualizar_status, tema
from paginas.tema import ACCENT, ACCENT_2, ACCENT_3, TONOS, hero, kpi, nombre_persona
from status_ia import ESTADO_COLOR


def _msg_resultado(ok: bool, msg: str) -> None:
    if ok:
        st.success(msg, icon=":material/check_circle:")
    else:
        st.error(msg, icon=":material/error:")


_NOTA_ADMIN = (
    "Aprobar o rechazar requiere la **Clave de administrador** (`ADMIN_PASSWORD`); "
    "la clave de equipo no alcanza para aprobaciones."
)


def _aviso_permiso(requiere_admin: bool = False) -> bool:
    if requiere_admin and not pm_ui.puede_escribir_admin():
        st.info(
            "Esta acción requiere la **Clave de administrador** (`ADMIN_PASSWORD`): abre "
            "**Sesión PM** en la barra lateral y entra con el nivel Administrador.",
            icon=":material/lock:",
        )
        return False
    if not requiere_admin and not pm_ui.puede_escribir_equipo():
        st.info(
            "Modo solo lectura: ingresa tu nombre y la **Clave de equipo** (`TEAM_PASSWORD`) en "
            "**Sesión PM** (barra lateral) para registrar cambios. "
            "No necesitas la clave de administrador.",
            icon=":material/lock:",
        )
        return False
    return True


def _render_resumen(datos: dict, prod: dict, status, pid: str) -> None:
    tareas = [t for t in datos["tareas"].values() if t["producto_id"] == pid]
    dels = [d for d in datos["entregables"].values() if d["producto_id"] == pid]
    prs = [pr for pr in datos["pull_requests"].values() if pr["producto_id"] == pid]
    decs = [d for d in datos["decisiones"].values() if d["producto_id"] == pid]
    scps = [s for s in datos["cambios_alcance"].values() if s["producto_id"] == pid]
    uxs = [u for u in datos["cambios_ux"].values() if u["producto_id"] == pid]
    qas = [q for q in datos["pruebas_qa"].values() if q["producto_id"] == pid]
    rels = [r for r in datos["releases"].values() if r["producto_id"] == pid]

    avance_tareas = pm_modelo.avance_calculado_producto(datos, pid)
    avance_plan = pm_modelo.avance_planificado_producto(prod)

    tema.kpis(
        [
            kpi(
                "Avance reportado",
                f"{prod.get('porcentaje_avance', 0)}%",
                "analytics",
                ESTADO_COLOR.get(prod.get("estado", ""), ACCENT),
                sub="conservado desde status.md",
                anillo_pct=float(prod.get("porcentaje_avance", 0)),
            ),
            kpi(
                "Avance por tareas",
                f"{avance_tareas}%" if avance_tareas is not None else "—",
                "task_alt",
                ACCENT_3,
                sub=f"<b>{len(tareas)}</b> tareas registradas"
                if tareas
                else "sin tareas operativas aún",
                anillo_pct=float(avance_tareas) if avance_tareas is not None else None,
            ),
            kpi(
                "Avance planificado",
                f"{avance_plan}%" if avance_plan is not None else "—",
                "calendar_month",
                ACCENT_2,
                sub=f"{prod.get('fecha_inicio')} → {prod.get('fecha_fin')}"
                if avance_plan is not None
                else "fechas pendientes de completar",
            ),
            kpi(
                "Entregables",
                f"{sum(1 for d in dels if d['estado_validacion'] == 'Aprobado')}/{len(dels)}",
                "verified",
                "#10b981",
                sub="aprobados / totales",
            ),
            kpi(
                "Trazabilidad",
                len(prs) + len(decs) + len(scps) + len(uxs) + len(qas) + len(rels),
                "hub",
                ACCENT,
                sub=f"PR:{len(prs)} · Dec:{len(decs)} · Alc:{len(scps)} · UX:{len(uxs)} · QA:{len(qas)} · Rel:{len(rels)}",
            ),
        ]
    )

    c1, c2 = st.columns([3, 2], gap="medium")
    with c1:
        st.markdown("#### Información general y alcance")
        st.write(f"**Identificador:** `{pid}`")
        st.write(f"**Descripción:** {prod.get('descripcion', pm_modelo.PENDIENTE)}")
        st.write(f"**Objetivo de negocio:** {prod.get('objetivo_negocio', pm_modelo.PENDIENTE)}")
        st.write(f"**Alcance actual (v{prod.get('alcance_actual_version', 0)}):** {prod.get('alcance_actual', pm_modelo.PENDIENTE)}")
        repos = prod.get("repositorios") or []
        st.write("**Repositorios vinculados:** " + (", ".join(f"`{r}`" for r in repos) if repos else pm_modelo.PENDIENTE))
        st.write(f"**Último comentario (status.md):** {prod.get('ultimo_comentario', pm_modelo.PENDIENTE)}")

    with c2:
        st.markdown("#### Equipo y asignaciones en `status.md`")
        equipo_nombres = [nombre_persona(n) for n in prod.get("equipo", [])]
        st.write(f"**Responsable principal:** {nombre_persona(prod.get('responsable_principal', pm_modelo.PENDIENTE))}")
        st.write("**Equipo asignado:** " + (", ".join(equipo_nombres) if equipo_nombres else pm_modelo.PENDIENTE))
        asigs = prod.get("asignaciones_status") or []
        if asigs:
            df_asig = pd.DataFrame(asigs).assign(
                desarrollador=lambda d: d["desarrollador"].map(nombre_persona)
            )[["desarrollador", "estado", "porcentaje_avance", "fecha_inicio", "fecha_fin"]].rename(
                columns={
                    "desarrollador": "Desarrollador",
                    "estado": "Estado",
                    "porcentaje_avance": "Avance",
                    "fecha_inicio": "Inicio",
                    "fecha_fin": "Fin",
                }
            )
            st.dataframe(
                df_asig,
                column_config={"Avance": st.column_config.NumberColumn(format="%d%%")},
                hide_index=True,
                width="stretch",
            )
        else:
            st.caption("Sin filas asociadas en el `status.md` actual.")

    # Compuerta de entrega del producto
    st.divider()
    ok_ent, motivos_ent = pm_modelo.validar_entrega_producto(datos, pid)
    col_g1, col_g2 = st.columns([3, 1], vertical_alignment="center")
    with col_g1:
        if ok_ent:
            st.success("Entregables obligatorios validados: el producto cumple la compuerta para entrega.", icon=":material/verified:")
        else:
            st.warning(
                "Compuerta de entrega pendiente:\n- " + "\n- ".join(motivos_ent),
                icon=":material/gpp_maybe:",
            )
    with col_g2:
        if st.button(
            "Marcar producto entregado",
            type="primary",
            disabled=not (pm_ui.puede_escribir_admin() and prod.get("estado") != "Producción"),
            help="Requiere la Clave de administrador (ADMIN_PASSWORD) y entregables aprobados.",
            key=f"fp_entregar_{pid}",
            width="stretch",
        ):
            ok, _, msg = pm_ui.ejecutar_cambio(
                lambda d: pm_servicio.marcar_producto_entregado(
                    d, pid, actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                )
            )
            _msg_resultado(ok, msg)
            if ok:
                st.rerun()

    with st.expander(
        ":material/edit_note: Actualizar mi avance, estado, fechas y comentario (Clave de equipo)"
    ):
        if status is None:
            st.info("Carga un status.md en **Status IA** para actualizar el avance de este producto.")
        else:
            actualizar_status.formulario(status, key=f"fp_{pid}", producto_id=pid)

    with st.expander(":material/edit: Completar o actualizar ficha general del producto"):
        if _aviso_permiso(False):
            with st.form(f"fp_edit_info_{pid}"):
                desc = st.text_area(
                    "Descripción",
                    value="" if pm_modelo.es_pendiente(prod.get("descripcion")) else prod["descripcion"],
                )
                obj = st.text_area(
                    "Objetivo de negocio",
                    value="" if pm_modelo.es_pendiente(prod.get("objetivo_negocio")) else prod["objetivo_negocio"],
                )
                alc_disabled = not pm_modelo.es_pendiente(prod.get("alcance_original"))
                alc = st.text_area(
                    "Alcance original (solo editable mientras esté pendiente; luego usar Cambios de alcance)",
                    value="" if pm_modelo.es_pendiente(prod.get("alcance_original")) else prod["alcance_original"],
                    disabled=alc_disabled,
                )
                repos_txt = st.text_input(
                    "Repositorios GitHub/GitLab (separados por coma)",
                    value=", ".join(prod.get("repositorios") or []),
                    placeholder="dueño/repo, grupo/proyecto",
                )
                if st.form_submit_button("Guardar información", type="primary"):
                    repos_l = [r.strip() for r in repos_txt.split(",") if r.strip()]
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda d: pm_servicio.actualizar_info_producto(
                            d,
                            pid,
                            descripcion=desc,
                            objetivo_negocio=obj,
                            alcance_original=None if alc_disabled else alc,
                            repositorios=repos_l,
                            actor=pm_ui.actor_actual(),
                            rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_plan_trabajo(datos: dict, prod: dict, pid: str) -> None:
    st.markdown("#### Cronograma y plan de trabajo")
    c1, c2, c3 = st.columns(3)
    c1.metric("Fecha inicio", prod.get("fecha_inicio", pm_modelo.PENDIENTE))
    c2.metric("Fecha fin", prod.get("fecha_fin", pm_modelo.PENDIENTE))
    c3.metric("Ventana de QA / Pruebas", prod.get("ventana_pruebas", pm_modelo.PENDIENTE))

    tareas = [t for t in datos["tareas"].values() if t["producto_id"] == pid]
    barras = []
    for t in tareas:
        ini = pm_modelo.extraer_fecha_iso(t.get("fecha_inicio"))
        fin = pm_modelo.extraer_fecha_iso(t.get("fecha_limite"))
        if ini != pm_modelo.PENDIENTE and fin != pm_modelo.PENDIENTE:
            barras.append(
                {
                    "Etiqueta": f"{t['id']} · {t['nombre'][:32]}",
                    "Inicio": pd.Timestamp(ini),
                    "Fin": max(pd.Timestamp(fin), pd.Timestamp(ini)),
                    "Estado": t["estado"],
                    "Avance": t["porcentaje_avance"],
                }
            )
    if barras:
        df_b = pd.DataFrame(barras)
        dur = ((df_b["Fin"] - df_b["Inicio"]).dt.total_seconds() * 1000).clip(lower=86_400_000)
        fig = go.Figure(
            go.Bar(
                y=df_b["Etiqueta"],
                x=dur,
                base=df_b["Inicio"].dt.strftime("%Y-%m-%d"),
                orientation="h",
                marker={"color": ACCENT, "cornerradius": 6},
                customdata=list(zip(df_b["Estado"], df_b["Avance"], strict=True)),
                hovertemplate="%{y}<br>%{customdata[0]} · %{customdata[1]}%<extra></extra>",
            )
        )
        fig.update_layout(
            xaxis={"type": "date", "side": "top"},
            yaxis={"autorange": "reversed", "title": None},
            showlegend=False,
        )
        tema.plotly(fig, alto=max(220, 70 + 36 * len(barras)))
    else:
        st.info(
            "Las tareas de este producto aún no tienen fechas de inicio y límite completas para "
            "dibujar un Gantt operativo (no se inventan fechas).",
            icon=":material/calendar_today:",
        )

    st.markdown("#### Dependencias entre tareas")
    con_deps = [t for t in tareas if t.get("dependencias")]
    if con_deps:
        for t in con_deps:
            st.write(f"- **{t['id']} ({t['nombre']})** depende de: {', '.join(f'`{d}`' for d in t['dependencias'])}")
    else:
        st.caption("No hay dependencias declaradas entre tareas de este producto.")

    st.markdown("#### Comparativa de alcance planificado vs actual")
    c_o, c_a = st.columns(2)
    c_o.info(f"**Alcance original:**\n\n{prod.get('alcance_original', pm_modelo.PENDIENTE)}")
    c_a.success(
        f"**Alcance actual (v{prod.get('alcance_actual_version', 0)}):**\n\n"
        f"{prod.get('alcance_actual', pm_modelo.PENDIENTE)}"
    )


def _render_tareas(datos: dict, prod: dict, status, pid: str) -> None:
    st.markdown("#### Subtareas heredadas de `status.md` y `subtareas.json`")
    subs_legacy = pm_ui.subtareas_legacy_producto(status, prod["nombre"])
    if subs_legacy:
        st.dataframe(
            pd.DataFrame(subs_legacy)[["ref", "desarrollador", "texto", "hecha", "responsable", "fecha", "origen"]],
            hide_index=True,
            width="stretch",
        )
        st.caption("Estas subtareas provienen del formato `status.md` / `subtareas.json` y se conservan íntegras sin inventar tareas históricas.")
    else:
        st.caption("Sin subtareas heredadas en el bloque `#### Subtareas` para este producto.")

    st.divider()
    st.markdown("#### Tareas operativas (`TASK-xxxx`)")
    tareas = [t for t in datos["tareas"].values() if t["producto_id"] == pid]
    wf = datos.get("config_workflow", {})
    estados_disp = wf.get("estados_tarea", pm_modelo.ESTADOS_TAREA_DEFECTO)
    transiciones = wf.get("transiciones_tarea", pm_modelo.TRANSICIONES_TAREA_DEFECTO)

    if not tareas:
        st.info("Aún no hay tareas operativas registradas para este producto.", icon=":material/task_alt:")
    else:
        for t in tareas:
            tid = t["id"]
            subs_t = pm_modelo.subtareas_de_tarea(datos, tid)
            titulo_exp = (
                f"{tid} · {t['nombre']} — {t['estado']} · {t['porcentaje_avance']}% "
                f"({t['prioridad']} · {t.get('tipo', 'Desarrollo')})"
            )
            with st.expander(titulo_exp, expanded=False):
                c1, c2, c3, c4 = st.columns(4)
                c1.write(f"**Responsable:** {t.get('responsable')}")
                c2.write(f"**Inicio / Límite:** {t.get('fecha_inicio')} → {t.get('fecha_limite')}")
                c3.write(f"**Avance calculado:** {t['porcentaje_avance']}%")
                c4.write(f"**Creada:** {t.get('fecha_creacion')}")
                st.caption(f"Cálculo automático de avance basado en: {t.get('avance_fuente', 'subtareas y criterios')}.")
                st.write(f"**Descripción:** {t.get('descripcion', pm_modelo.PENDIENTE)}")
                if t.get("dependencias"):
                    st.write("**Depende de:** " + ", ".join(f"`{d}`" for d in t["dependencias"]))

                # Transición controlada de estado
                permitidos = transiciones.get(t["estado"], [])
                if permitidos and pm_ui.puede_escribir_equipo():
                    col_st1, col_st2 = st.columns([2, 1], vertical_alignment="bottom")
                    nuevo_est = col_st1.selectbox(
                        "Transición de estado permitida",
                        permitidos,
                        key=f"fp_trans_{tid}",
                    )
                    if col_st2.button("Cambiar estado", key=f"fp_btn_trans_{tid}", width="stretch"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda d, tid_=tid, ne_=nuevo_est: pm_servicio.cambiar_estado_tarea(
                                d, tid_, ne_, actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()

                # Subtareas de la tarea
                st.markdown("**Subtareas (`SUB-xxxx`)**")
                if subs_t:
                    for s in subs_t:
                        sid = s["id"]
                        marcado = st.checkbox(
                            f"{sid} · {s['texto']} ({s['responsable']} · {s['fecha_limite']})",
                            value=bool(s["hecha"]),
                            disabled=not pm_ui.puede_escribir_equipo(),
                            key=f"fp_sub_chk_{sid}",
                        )
                        if marcado != bool(s["hecha"]) and pm_ui.puede_escribir_equipo():
                            ok, _, msg = pm_ui.ejecutar_cambio(
                                lambda d, sid_=sid, m_=marcado: pm_servicio.marcar_subtarea_pm(
                                    d, sid_, m_, actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                                )
                            )
                            _msg_resultado(ok, msg)
                            if ok:
                                st.rerun()
                else:
                    st.caption("Sin subtareas en esta tarea.")

                if pm_ui.puede_escribir_equipo():
                    with st.form(f"fp_add_sub_{tid}", border=True):
                        cs1, cs2, cs3 = st.columns([3, 2, 1])
                        sub_txt = cs1.text_input("Nueva subtarea", key=f"fp_sub_txt_{tid}")
                        sub_resp = cs2.text_input("Responsable", value=t.get("responsable", ""), key=f"fp_sub_r_{tid}")
                        sub_fec = cs3.date_input("Límite", value=None, key=f"fp_sub_f_{tid}")
                        if st.form_submit_button("Agregar subtarea"):
                            ok, _, msg = pm_ui.ejecutar_cambio(
                                lambda d, tid_=tid: pm_servicio.crear_subtarea_pm(
                                    d,
                                    tid_,
                                    texto=sub_txt,
                                    responsable=sub_resp,
                                    fecha_limite=sub_fec.isoformat() if isinstance(sub_fec, date) else pm_modelo.PENDIENTE,
                                    actor=pm_ui.actor_actual(),
                                    rol=pm_ui.rol_actual(),
                                )
                            )
                            _msg_resultado(ok, msg)
                            if ok:
                                st.rerun()

                # Criterios de aceptación
                st.markdown("**Criterios de aceptación verificables**")
                criterios = t.get("criterios_aceptacion") or []
                if criterios:
                    for c in criterios:
                        cid = c["id"]
                        ver = st.checkbox(
                            f"{cid}: {c['texto']}" + (f" · Evidencia: {c['evidencia']}" if c.get("evidencia") else ""),
                            value=bool(c.get("verificado")),
                            disabled=not pm_ui.puede_escribir_equipo(),
                            key=f"fp_ca_{tid}_{cid}",
                        )
                        if ver != bool(c.get("verificado")) and pm_ui.puede_escribir_equipo():
                            ok, _, msg = pm_ui.ejecutar_cambio(
                                lambda d, tid_=tid, cid_=cid, v_=ver: pm_servicio.verificar_criterio_aceptacion(
                                    d, tid_, cid_, v_, actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                                )
                            )
                            _msg_resultado(ok, msg)
                            if ok:
                                st.rerun()
                else:
                    st.caption("Sin criterios de aceptación registrados.")

                if pm_ui.puede_escribir_equipo():
                    with st.form(f"fp_add_ca_{tid}"):
                        ca_txt = st.text_input("Nuevo criterio verificable", key=f"fp_ca_txt_{tid}")
                        if st.form_submit_button("Agregar criterio"):
                            ok, _, msg = pm_ui.ejecutar_cambio(
                                lambda d, tid_=tid: pm_servicio.agregar_criterio_aceptacion(
                                    d, tid_, ca_txt, actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                                )
                            )
                            _msg_resultado(ok, msg)
                            if ok:
                                st.rerun()

                # Evidencias y comentarios
                ce1, ce2 = st.columns(2)
                with ce1:
                    st.markdown("**Evidencias**")
                    for ev in t.get("evidencias") or []:
                        st.write(f"- {ev['descripcion']} (`{ev['url_o_archivo']}`) · {ev['por']}")
                    if pm_ui.puede_escribir_equipo():
                        with st.form(f"fp_ev_{tid}"):
                            ev_d = st.text_input("Descripción evidencia", key=f"fp_ev_d_{tid}")
                            ev_u = st.text_input("URL o ruta", key=f"fp_ev_u_{tid}")
                            if st.form_submit_button("Adjuntar evidencia"):
                                ok, _, msg = pm_ui.ejecutar_cambio(
                                    lambda d, tid_=tid: pm_servicio.agregar_evidencia_tarea(
                                        d, tid_, descripcion=ev_d, url_o_archivo=ev_u,
                                        actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual(),
                                    )
                                )
                                _msg_resultado(ok, msg)
                                if ok:
                                    st.rerun()
                with ce2:
                    st.markdown("**Comentarios**")
                    for cm in t.get("comentarios") or []:
                        st.write(f"- `{cm['fecha'][:10]}` **{cm['autor']}**: {cm['texto']}")
                    if pm_ui.puede_escribir_equipo():
                        with st.form(f"fp_cm_{tid}"):
                            cm_t = st.text_input("Comentario", key=f"fp_cm_t_{tid}")
                            if st.form_submit_button("Comentar"):
                                ok, _, msg = pm_ui.ejecutar_cambio(
                                    lambda d, tid_=tid: pm_servicio.agregar_comentario_tarea(
                                        d, tid_, cm_t, actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                                    )
                                )
                                _msg_resultado(ok, msg)
                                if ok:
                                    st.rerun()

                if t.get("historial_cambios"):
                    st.caption("Historial reciente de la tarea:")
                    st.dataframe(pd.DataFrame(t["historial_cambios"]), hide_index=True, width="stretch")

    # Formulario crear nueva tarea
    with st.expander(":material/add_task: Nueva tarea operativa (`TASK-xxxx`)", expanded=False):
        if _aviso_permiso(False):
            with st.form(f"fp_new_task_{pid}"):
                c1, c2 = st.columns([2, 1])
                t_nom = c1.text_input("Nombre de la tarea")
                t_resp = c2.text_input("Responsable", value=nombre_persona(prod.get("responsable_principal", "")))
                t_desc = st.text_area("Descripción")
                c3, c4, c5 = st.columns(3)
                t_tipo = c3.selectbox("Tipo", pm_modelo.TIPOS_TAREA)
                t_prio = c4.selectbox("Prioridad", pm_modelo.PRIORIDADES_TAREA, index=2)
                t_est = c5.selectbox("Estado inicial", estados_disp)
                c6, c7 = st.columns(2)
                t_ini = c6.date_input("Fecha inicio (opcional)", value=None)
                t_lim = c7.date_input("Fecha límite (opcional)", value=None)
                deps_disp = [t["id"] for t in tareas]
                t_deps = st.multiselect("Dependencias", deps_disp)
                t_crit = st.text_area("Criterios de aceptación (uno por línea)")
                if st.form_submit_button("Crear tarea", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda d: pm_servicio.crear_tarea(
                            d,
                            pid,
                            nombre=t_nom,
                            descripcion=t_desc,
                            tipo=t_tipo,
                            responsable=t_resp,
                            prioridad=t_prio,
                            estado=t_est,
                            fecha_inicio=t_ini.isoformat() if isinstance(t_ini, date) else pm_modelo.PENDIENTE,
                            fecha_limite=t_lim.isoformat() if isinstance(t_lim, date) else pm_modelo.PENDIENTE,
                            dependencias=t_deps,
                            criterios_aceptacion=[x for x in t_crit.splitlines() if x.strip()],
                            actor=pm_ui.actor_actual(),
                            rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_entregables(datos: dict, prod: dict, pid: str) -> None:
    dels = [d for d in datos["entregables"].values() if d["producto_id"] == pid]
    tareas_ids = [t["id"] for t in datos["tareas"].values() if t["producto_id"] == pid]
    ok_ent, motivos = pm_modelo.validar_entrega_producto(datos, pid)
    if ok_ent:
        st.success("Todos los entregables obligatorios tienen evidencia y están aprobados.", icon=":material/verified:")
    else:
        st.warning("Para marcar este producto como entregado falta:\n- " + "\n- ".join(motivos), icon=":material/warning:")

    if not dels:
        st.info("No hay entregables (`DEL-xxxx`) registrados aún.", icon=":material/inventory:")
    else:
        for d in dels:
            did = d["id"]
            with st.expander(
                f"{did} · {d['nombre']} ({d['version']}) — {d['estado_validacion']}"
                + (" · Obligatorio" if d.get("obligatorio", True) else " · Opcional"),
                expanded=False,
            ):
                st.write(f"**Descripción:** {d.get('descripcion')}")
                st.write(f"**Responsable:** {d.get('responsable')} · **Fecha comprometida:** {d.get('fecha_comprometida')}")
                st.write(f"**Evidencia (archivo/URL):** `{d.get('evidencia_url')}`")
                st.write(f"**Tarea relacionada:** `{d.get('tarea_id') or pm_modelo.PENDIENTE}`")
                st.write(f"**Aprobador:** {d.get('aprobador')} · **Fecha aprobación:** {d.get('fecha_aprobacion')}")
                if not pm_ui.puede_escribir_admin():
                    st.caption(_NOTA_ADMIN)
                c1, c2, c3 = st.columns(3)
                if pm_ui.puede_escribir_equipo() and c1.button("Enviar a revisión", key=f"del_rev_{did}"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt, did_=did: pm_servicio.validar_entregable(
                            dt, did_, "En revisión", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()
                if pm_ui.puede_escribir_admin() and c2.button("Aprobar (clave de administrador)", type="primary", key=f"del_ok_{did}"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt, did_=did: pm_servicio.validar_entregable(
                            dt, did_, "Aprobado", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()
                if pm_ui.puede_escribir_admin() and c3.button("Rechazar (clave de administrador)", key=f"del_rej_{did}"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt, did_=did: pm_servicio.validar_entregable(
                            dt, did_, "Rechazado", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()

    with st.expander(":material/add_box: Registrar entregable (`DEL-xxxx`)", expanded=False):
        if _aviso_permiso(False):
            with st.form(f"fp_new_del_{pid}"):
                c1, c2 = st.columns([2, 1])
                nom = c1.text_input("Nombre del entregable")
                ver = c2.text_input("Versión", value="v1.0")
                desc = st.text_area("Descripción")
                c3, c4 = st.columns(2)
                resp = c3.text_input("Responsable", value=nombre_persona(prod.get("responsable_principal", "")))
                fec = c4.date_input("Fecha comprometida (opcional)", value=None)
                ev = st.text_input("Archivo / URL de evidencia (obligatorio)")
                c5, c6 = st.columns(2)
                t_rel = c5.selectbox("Tarea relacionada (opcional)", ["", *tareas_ids])
                oblig = c6.checkbox("Entregable obligatorio para entrega final", value=True)
                if st.form_submit_button("Registrar entregable", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda d: pm_servicio.crear_entregable(
                            d,
                            pid,
                            nombre=nom,
                            descripcion=desc,
                            responsable=resp,
                            fecha_comprometida=fec.isoformat() if isinstance(fec, date) else pm_modelo.PENDIENTE,
                            evidencia_url=ev,
                            tarea_id=t_rel,
                            version=ver,
                            obligatorio=oblig,
                            actor=pm_ui.actor_actual(),
                            rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_prs(datos: dict, prod: dict, pid: str) -> None:
    prs = [pr for pr in datos["pull_requests"].values() if pr["producto_id"] == pid]
    tareas = [t for t in datos["tareas"].values() if t["producto_id"] == pid]
    tareas_ids = [t["id"] for t in tareas]

    sin_tarea = [pr for pr in prs if not pr.get("tarea_id")]
    vinculadas = {pr.get("tarea_id") for pr in prs if pr.get("tarea_id")}
    dev_sin_pr = [t for t in tareas if t.get("tipo") == "Desarrollo" and t.get("estado") != "Cancelada" and t["id"] not in vinculadas]
    if sin_tarea:
        st.warning(f"Hay {len(sin_tarea)} PR(s) en este producto sin tarea relacionada.", icon=":material/link_off:")
    if dev_sin_pr:
        st.warning(
            "Tareas de desarrollo sin PR asociado: " + ", ".join(f"`{t['id']}`" for t in dev_sin_pr),
            icon=":material/code_off:",
        )

    est_fil = st.multiselect("Filtrar por estado de PR", pm_modelo.ESTADOS_PR, default=[], key=f"fp_pr_est_{pid}")
    visibles = [pr for pr in prs if not est_fil or pr.get("estado") in est_fil]
    if not visibles:
        st.info("No hay Pull Requests registrados para este producto con el filtro seleccionado.", icon=":material/merge_type:")
    else:
        for pr in visibles:
            pr_id = pr["id"]
            with st.expander(
                f"{pr_id} · [{pr['proveedor'].upper()}] {pr['repositorio']}#{pr['numero_original']} — {pr['estado']}",
                expanded=False,
            ):
                st.write(f"**Título:** {pr['titulo']}")
                st.write(f"**URL:** {pr['url']}")
                st.write(f"**Ramas:** `{pr['rama_origen']}` → `{pr['rama_destino']}` · **Autor:** {pr['autor']}")
                st.write(f"**Revisores:** {', '.join(pr.get('revisores') or []) or pm_modelo.PENDIENTE}")
                st.write(f"**Tarea relacionada:** `{pr.get('tarea_id') or 'Sin tarea vinculada'}`")
                st.write(
                    f"**Fechas:** Apertura `{pr.get('fecha_apertura')}` · "
                    f"Aprobación `{pr.get('fecha_aprobacion')}` · Merge `{pr.get('fecha_merge')}`"
                )
                if pr.get("componentes_afectados"):
                    st.write("**Componentes afectados:** " + ", ".join(f"`{c}`" for c in pr["componentes_afectados"]))
                if pr.get("archivos_afectados"):
                    st.caption("Archivos: " + ", ".join(pr["archivos_afectados"][:12]))

    with st.expander(":material/add_link: Registrar o actualizar PR manualmente (GitHub / GitLab)", expanded=False):
        if _aviso_permiso(False):
            with st.form(f"fp_new_pr_{pid}"):
                c1, c2, c3 = st.columns(3)
                prov = c1.selectbox("Proveedor", ["github", "gitlab"])
                repo = c2.text_input("Repositorio", value=(prod.get("repositorios") or [""])[0])
                id_orig = c3.text_input("ID / Número original en proveedor")
                url = st.text_input("URL del PR / MR")
                tit = st.text_input("Título")
                c4, c5, c6 = st.columns(3)
                r_ori = c4.text_input("Rama origen", value="feat/")
                r_des = c5.text_input("Rama destino", value="main")
                aut = c6.text_input("Autor")
                c7, c8 = st.columns(2)
                est_pr = c7.selectbox("Estado", pm_modelo.ESTADOS_PR)
                t_rel = c8.selectbox("Tarea relacionada (opcional)", ["", *tareas_ids])
                revs = st.text_input("Revisores (separados por coma)")
                archs = st.text_input("Archivos afectados (separados por coma)")
                if st.form_submit_button("Guardar PR (con deduplicación)", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda d: pm_servicio.registrar_o_actualizar_pr(
                            d,
                            proveedor=prov,
                            id_original=id_orig,
                            numero_original=id_orig,
                            url=url,
                            repositorio=repo,
                            titulo=tit,
                            rama_origen=r_ori,
                            rama_destino=r_des,
                            autor=aut,
                            revisores=[r.strip() for r in revs.split(",") if r.strip()],
                            estado=est_pr,
                            archivos_afectados=[a.strip() for a in archs.split(",") if a.strip()],
                            componentes_afectados=integraciones_git._componentes_desde_archivos(
                                [a.strip() for a in archs.split(",") if a.strip()]
                            ),
                            producto_id=pid,
                            tarea_id=t_rel,
                            actor=pm_ui.actor_actual(),
                            rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_decisiones(datos: dict, prod: dict, pid: str) -> None:
    decs = [d for d in datos["decisiones"].values() if d["producto_id"] == pid]
    tareas_ids = [t["id"] for t in datos["tareas"].values() if t["producto_id"] == pid]
    dels_ids = [d["id"] for d in datos["entregables"].values() if d["producto_id"] == pid]

    if not decs:
        st.info("No hay decisiones importantes (`DEC-xxxx`) registradas.", icon=":material/gavel:")
    else:
        for dec in decs:
            did = dec["id"]
            with st.expander(f"{did} · {dec['titulo']} — {dec['estado']} ({dec['fecha']})", expanded=False):
                st.write(f"**Contexto:** {dec['contexto']}")
                st.write(f"**Problema:** {dec['problema']}")
                st.write("**Alternativas:** " + (", ".join(dec.get("alternativas") or []) or pm_modelo.PENDIENTE))
                st.write(f"**Decisión final:** {dec['decision_final']}")
                st.write(f"**Justificación:** {dec['justificacion']}")
                st.write(f"**Impacto:** {dec['impacto']}")
                st.write(f"**Responsable:** {dec['responsable']} · **Aprobador:** {dec['aprobador']}")
                if dec.get("tareas_afectadas") or dec.get("entregables_afectados"):
                    st.write(
                        f"**Afecta a:** tareas `{dec.get('tareas_afectadas')}` · entregables `{dec.get('entregables_afectados')}`"
                    )
                st.markdown("**Historial inalterable de cambios y aprobación**")
                st.dataframe(pd.DataFrame(dec.get("historial_inalterable") or []), hide_index=True, width="stretch")
                if dec["estado"] == "Pendiente" and not pm_ui.puede_escribir_admin():
                    st.caption(_NOTA_ADMIN)
                if dec["estado"] == "Pendiente" and pm_ui.puede_escribir_admin():
                    c1, c2 = st.columns(2)
                    if c1.button("Aprobar decisión (clave de administrador)", type="primary", key=f"dec_ok_{did}"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda dt, did_=did: pm_servicio.resolver_decision(
                                dt, did_, "Aprobada", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()
                    if c2.button("Rechazar decisión (clave de administrador)", key=f"dec_rej_{did}"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda dt, did_=did: pm_servicio.resolver_decision(
                                dt, did_, "Rechazada", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()

    with st.expander(":material/gavel: Registrar nueva decisión (`DEC-xxxx`)", expanded=False):
        if _aviso_permiso(False):
            with st.form(f"fp_new_dec_{pid}"):
                tit = st.text_input("Título de la decisión")
                ctx = st.text_area("Contexto")
                prob = st.text_area("Problema")
                alts = st.text_area("Alternativas evaluadas (una por línea)")
                dfin = st.text_area("Decisión final propuesta")
                just = st.text_area("Justificación")
                c1, c2 = st.columns(2)
                resp = c1.text_input("Responsable", value=nombre_persona(prod.get("responsable_principal", "")))
                imp = c2.text_input("Impacto")
                t_af = st.multiselect("Tareas afectadas", tareas_ids)
                d_af = st.multiselect("Entregables afectados", dels_ids)
                if st.form_submit_button("Registrar decisión", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt: pm_servicio.crear_decision(
                            dt,
                            pid,
                            titulo=tit,
                            contexto=ctx,
                            problema=prob,
                            alternativas=[x for x in alts.splitlines() if x.strip()],
                            decision_final=dfin,
                            justificacion=just,
                            responsable=resp,
                            impacto=imp,
                            tareas_afectadas=t_af,
                            entregables_afectados=d_af,
                            actor=pm_ui.actor_actual(),
                            rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_alcance(datos: dict, prod: dict, pid: str) -> None:
    scps = [s for s in datos["cambios_alcance"].values() if s["producto_id"] == pid]
    dels_ids = [d["id"] for d in datos["entregables"].values() if d["producto_id"] == pid]

    c1, c2 = st.columns(2)
    c1.info(f"**Alcance original:**\n\n{prod.get('alcance_original', pm_modelo.PENDIENTE)}")
    c2.success(
        f"**Alcance actual aprobado (v{prod.get('alcance_actual_version', 0)}):**\n\n"
        f"{prod.get('alcance_actual', pm_modelo.PENDIENTE)}"
    )
    if prod.get("versiones_alcance"):
        with st.expander("Historial de versiones de alcance"):
            st.dataframe(pd.DataFrame(prod["versiones_alcance"]), hide_index=True, width="stretch")

    if not scps:
        st.info("No hay solicitudes de cambio de alcance (`SCP-xxxx`).", icon=":material/tune:")
    else:
        for s in scps:
            sid = s["id"]
            with st.expander(f"{sid} · {s['titulo']} — {s['estado']} ({s['fecha_solicitud']})", expanded=False):
                st.write(f"**Solicitante:** {s['solicitante']} · **Justificación:** {s['justificacion']}")
                st.write(f"**Alcance previo:** {s['alcance_original']}")
                st.write(f"**Cambio solicitado:** {s['cambio_solicitado']}")
                st.write(
                    f"**Impactos:** Cronograma `{s['impacto_cronograma']}` · Presupuesto `{s['impacto_presupuesto']}` · "
                    f"Técnico `{s['impacto_tecnico']}` · Funcional `{s['impacto_funcional']}`"
                )
                st.write(f"**Aprobador:** {s['aprobador']} · **Resolución:** {s['fecha_resolucion']}")
                if s["estado"] in {"Solicitado", "En evaluación"} and not pm_ui.puede_escribir_admin():
                    st.caption(_NOTA_ADMIN)
                if s["estado"] in {"Solicitado", "En evaluación"} and pm_ui.puede_escribir_admin():
                    col1, col2 = st.columns(2)
                    if col1.button("Aprobar e incorporar al alcance (clave de administrador)", type="primary", key=f"scp_ok_{sid}"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda dt, sid_=sid: pm_servicio.resolver_cambio_alcance(
                                dt, sid_, "Aprobado", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()
                    if col2.button("Rechazar cambio (clave de administrador)", key=f"scp_rej_{sid}"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda dt, sid_=sid: pm_servicio.resolver_cambio_alcance(
                                dt, sid_, "Rechazado", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()

    with st.expander(":material/add_circle: Solicitar cambio de alcance (`SCP-xxxx`)", expanded=False):
        if _aviso_permiso(False):
            with st.form(f"fp_new_scp_{pid}"):
                tit = st.text_input("Título del cambio")
                alc_orig = st.text_area(
                    "Alcance original de referencia",
                    value="" if pm_modelo.es_pendiente(prod.get("alcance_original")) else prod["alcance_original"],
                )
                cambio = st.text_area("Cambio solicitado")
                c1, c2 = st.columns(2)
                sol = c1.text_input("Solicitante")
                just = c2.text_input("Justificación")
                c3, c4 = st.columns(2)
                imp_c = c3.text_input("Impacto en cronograma")
                imp_p = c4.text_input("Impacto en presupuesto", value="No aplica")
                c5, c6 = st.columns(2)
                imp_t = c5.text_input("Impacto técnico")
                imp_f = c6.text_input("Impacto funcional")
                n_tareas = st.text_input("Nuevas tareas sugeridas (separadas por coma)")
                d_af = st.multiselect("Entregables afectados", dels_ids)
                if st.form_submit_button("Registrar solicitud (requiere aprobación con clave de administrador)", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt: pm_servicio.crear_cambio_alcance(
                            dt,
                            pid,
                            titulo=tit,
                            alcance_original=alc_orig,
                            cambio_solicitado=cambio,
                            solicitante=sol,
                            justificacion=just,
                            impacto_cronograma=imp_c,
                            impacto_presupuesto=imp_p,
                            impacto_tecnico=imp_t,
                            impacto_funcional=imp_f,
                            nuevas_tareas=[x.strip() for x in n_tareas.split(",") if x.strip()],
                            entregables_afectados=d_af,
                            actor=pm_ui.actor_actual(),
                            rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_ux(datos: dict, prod: dict, pid: str) -> None:
    uxs = [u for u in datos["cambios_ux"].values() if u["producto_id"] == pid]
    tareas_ids = [t["id"] for t in datos["tareas"].values() if t["producto_id"] == pid]
    dis = prod.get("diseno_original") or {}

    st.markdown("#### Diseño original / Línea base Look & Feel")
    c1, c2 = st.columns(2)
    c1.write(f"**Versión base:** {dis.get('version', pm_modelo.PENDIENTE)}")
    c1.write(f"**Mockups:** {dis.get('mockup_url', pm_modelo.PENDIENTE)}")
    c1.write(f"**Prototipos:** {dis.get('prototipo_url', pm_modelo.PENDIENTE)}")
    c2.write(f"**Componentes:** {dis.get('componentes', pm_modelo.PENDIENTE)}")
    c2.write(f"**Colores / Tipografías:** {dis.get('colores', pm_modelo.PENDIENTE)} · {dis.get('tipografias', pm_modelo.PENDIENTE)}")
    c2.write(f"**Responsive:** {dis.get('responsive', pm_modelo.PENDIENTE)}")

    with st.expander(":material/design_services: Actualizar línea base Look & Feel"):
        if _aviso_permiso(False):
            with st.form(f"fp_ux_base_{pid}"):
                v = st.text_input("Versión", value="" if pm_modelo.es_pendiente(dis.get("version")) else dis.get("version", ""))
                mk = st.text_input("URL Mockups", value="" if pm_modelo.es_pendiente(dis.get("mockup_url")) else dis.get("mockup_url", ""))
                pr = st.text_input("URL Prototipo", value="" if pm_modelo.es_pendiente(dis.get("prototipo_url")) else dis.get("prototipo_url", ""))
                co = st.text_input("Componentes", value="" if pm_modelo.es_pendiente(dis.get("componentes")) else dis.get("componentes", ""))
                cl = st.text_input("Colores", value="" if pm_modelo.es_pendiente(dis.get("colores")) else dis.get("colores", ""))
                tp = st.text_input("Tipografías", value="" if pm_modelo.es_pendiente(dis.get("tipografias")) else dis.get("tipografias", ""))
                rs = st.text_input("Responsive", value="" if pm_modelo.es_pendiente(dis.get("responsive")) else dis.get("responsive", ""))
                if st.form_submit_button("Guardar diseño base", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt: pm_servicio.actualizar_diseno_original(
                            dt, pid, mockup_url=mk, prototipo_url=pr, componentes=co, colores=cl,
                            tipografias=tp, responsive=rs, version=v,
                            actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()

    st.divider()
    st.markdown("#### Solicitudes y cambios visuales (`UX-xxxx`)")
    if not uxs:
        st.info("No hay cambios de Look & Feel (`UX-xxxx`) registrados aún.", icon=":material/palette:")
    else:
        for u in uxs:
            uid = u["id"]
            with st.expander(f"{uid} · {u['titulo']} ({u['version']}) — {u['estado']}", expanded=False):
                st.write(f"**Tipo:** {u['tipo_cambio']} · **Responsable:** {u['responsable']}")
                st.write(f"**Justificación:** {u['justificacion']}")
                st.write(f"**Evidencia antes:** `{u['evidencia_antes']}`")
                st.write(f"**Evidencia después:** `{u['evidencia_despues']}`")
                st.write(f"**Tarea relacionada:** `{u.get('tarea_id') or pm_modelo.PENDIENTE}` · **Aprobador:** {u['aprobador']}")
                if u["estado"] in {"Borrador", "En revisión"} and not pm_ui.puede_escribir_admin():
                    st.caption(_NOTA_ADMIN)
                if u["estado"] in {"Borrador", "En revisión"} and pm_ui.puede_escribir_admin():
                    col1, col2 = st.columns(2)
                    if col1.button("Aprobar diseño (clave de administrador)", type="primary", key=f"ux_ok_{uid}"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda dt, uid_=uid: pm_servicio.resolver_cambio_ux(
                                dt, uid_, "Aprobado", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()
                    if col2.button("Rechazar diseño (clave de administrador)", key=f"ux_rej_{uid}"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda dt, uid_=uid: pm_servicio.resolver_cambio_ux(
                                dt, uid_, "Rechazado", actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()

    with st.expander(":material/add_photo_alternate: Registrar cambio visual (`UX-xxxx`)", expanded=False):
        if _aviso_permiso(False):
            with st.form(f"fp_new_ux_{pid}"):
                c1, c2 = st.columns([2, 1])
                tit = c1.text_input("Título del cambio visual")
                ver = c2.text_input("Versión", value="v1.1")
                c3, c4 = st.columns(2)
                resp = c3.text_input("Responsable")
                tipo = c4.selectbox("Tipo de cambio", pm_modelo.TIPOS_UX)
                just = st.text_area("Justificación")
                c5, c6 = st.columns(2)
                ea = c5.text_input("Evidencia ANTES (URL o ruta)")
                ed = c6.text_input("Evidencia DESPUÉS (URL o ruta)")
                t_rel = st.selectbox("Tarea relacionada (opcional)", ["", *tareas_ids])
                if st.form_submit_button("Registrar cambio UX/UI", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt: pm_servicio.crear_cambio_ux(
                            dt,
                            pid,
                            titulo=tit,
                            version=ver,
                            responsable=resp,
                            justificacion=just,
                            tipo_cambio=tipo,
                            evidencia_antes=ea,
                            evidencia_despues=ed,
                            tarea_id=t_rel,
                            actor=pm_ui.actor_actual(),
                            rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_qa(datos: dict, prod: dict, pid: str) -> None:
    qas = [q for q in datos["pruebas_qa"].values() if q["producto_id"] == pid]
    tareas_ids = [t["id"] for t in datos["tareas"].values() if t["producto_id"] == pid]
    dels_ids = [d["id"] for d in datos["entregables"].values() if d["producto_id"] == pid]
    prs_ids = [p["id"] for p in datos["pull_requests"].values() if p["producto_id"] == pid]

    if not qas:
        st.info("No hay pruebas QA (`QA-xxxx`) registradas para este producto.", icon=":material/science:")
    else:
        for q in qas:
            qid = q["id"]
            with st.expander(f"{qid} · {q['nombre']} ({q['tipo']}) — {q['estado']}", expanded=False):
                st.write(f"**Responsable:** {q['responsable']} · **Fecha:** {q['fecha']}")
                st.write(f"**Evidencia:** `{q['evidencia']}` · **Observaciones:** {q['observaciones']}")
                st.write(f"**Vínculos:** Tarea `{q.get('tarea_id') or '—'}` · Entregable `{q.get('entregable_id') or '—'}` · PR `{q.get('pr_id') or '—'}`")
                if pm_ui.puede_escribir_equipo():
                    col1, col2 = st.columns([2, 1], vertical_alignment="bottom")
                    idx_qa = pm_modelo.ESTADOS_QA.index(q["estado"]) if q["estado"] in pm_modelo.ESTADOS_QA else 0
                    ne = col1.selectbox("Actualizar estado", pm_modelo.ESTADOS_QA, index=idx_qa, key=f"qa_est_{qid}")
                    if col2.button("Guardar estado QA", key=f"qa_btn_{qid}", width="stretch"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda dt, qid_=qid, ne_=ne: pm_servicio.actualizar_estado_qa(
                                dt, qid_, ne_, actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()

    with st.expander(":material/science: Registrar prueba QA (`QA-xxxx`)", expanded=False):
        if _aviso_permiso(False):
            with st.form(f"fp_new_qa_{pid}"):
                c1, c2 = st.columns([2, 1])
                nom = c1.text_input("Nombre de la prueba")
                tipo = c2.selectbox("Tipo", pm_modelo.TIPOS_QA)
                c3, c4 = st.columns(2)
                resp = c3.text_input("Responsable")
                est = c4.selectbox("Estado", pm_modelo.ESTADOS_QA)
                ev = st.text_input("Evidencia / Reporte")
                obs = st.text_area("Observaciones")
                c5, c6, c7 = st.columns(3)
                tid = c5.selectbox("Tarea (opcional)", ["", *tareas_ids])
                did = c6.selectbox("Entregable (opcional)", ["", *dels_ids])
                prid = c7.selectbox("PR (opcional)", ["", *prs_ids])
                if st.form_submit_button("Registrar prueba QA", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt: pm_servicio.crear_prueba_qa(
                            dt, pid, nombre=nom, tipo=tipo, responsable=resp, estado=est,
                            tarea_id=tid, entregable_id=did, pr_id=prid, evidencia=ev, observaciones=obs,
                            actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_releases(datos: dict, prod: dict, pid: str) -> None:
    rels = [r for r in datos["releases"].values() if r["producto_id"] == pid]
    dels_ids = [d["id"] for d in datos["entregables"].values() if d["producto_id"] == pid]
    prs_ids = [p["id"] for p in datos["pull_requests"].values() if p["producto_id"] == pid]
    qas_ids = [q["id"] for q in datos["pruebas_qa"].values() if q["producto_id"] == pid]

    if not rels:
        st.info("No hay releases ni despliegues (`REL-xxxx`) registrados para este producto.", icon=":material/rocket_launch:")
    else:
        for r in rels:
            rid = r["id"]
            with st.expander(f"{rid} · {r['version']} ({r['ambiente']}) — {r['estado']} ({r['fecha']})", expanded=False):
                st.write(f"**Responsable:** {r['responsable']} · **Aprobador:** {r['aprobador']}")
                st.write(f"**PRs incluidos:** {', '.join(r.get('prs_incluidos') or []) or '—'}")
                st.write(f"**Entregables incluidos:** {', '.join(r.get('entregables_incluidos') or []) or '—'}")
                st.write(f"**Validaciones QA:** {', '.join(r.get('qa_validaciones') or []) or '—'}")
                st.write(f"**Notas:** {r['notas']}")
                if pm_ui.puede_escribir_equipo():
                    col1, col2 = st.columns([2, 1], vertical_alignment="bottom")
                    idx_rel = pm_modelo.ESTADOS_RELEASE.index(r["estado"]) if r["estado"] in pm_modelo.ESTADOS_RELEASE else 0
                    ne = col1.selectbox("Actualizar estado", pm_modelo.ESTADOS_RELEASE, index=idx_rel, key=f"rel_est_{rid}")
                    if col2.button("Actualizar release", key=f"rel_btn_{rid}", width="stretch"):
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda dt, rid_=rid, ne_=ne: pm_servicio.actualizar_estado_release(
                                dt, rid_, ne_, actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual()
                            )
                        )
                        _msg_resultado(ok, msg)
                        if ok:
                            st.rerun()

    with st.expander(":material/rocket_launch: Registrar release (`REL-xxxx`)", expanded=False):
        if _aviso_permiso(False):
            with st.form(f"fp_new_rel_{pid}"):
                c1, c2, c3 = st.columns(3)
                ver = c1.text_input("Versión", value="v1.0.0")
                amb = c2.selectbox("Ambiente", pm_modelo.AMBIENTES_RELEASE)
                est = c3.selectbox("Estado", pm_modelo.ESTADOS_RELEASE)
                st.caption(
                    "Desplegar a **Producción** requiere la Clave de administrador (`ADMIN_PASSWORD`); "
                    "el resto de ambientes y estados, la clave de equipo."
                )
                resp = st.text_input("Responsable del despliegue", value=nombre_persona(prod.get("responsable_principal", "")))
                c4, c5, c6 = st.columns(3)
                prs_s = c4.multiselect("PRs incluidos", prs_ids)
                dels_s = c5.multiselect("Entregables incluidos", dels_ids)
                qas_s = c6.multiselect("Pruebas QA", qas_ids)
                notas = st.text_area("Notas de despliegue")
                if st.form_submit_button("Registrar release", type="primary"):
                    ok, _, msg = pm_ui.ejecutar_cambio(
                        lambda dt: pm_servicio.crear_release(
                            dt, pid, version=ver, ambiente=amb, responsable=resp, estado=est,
                            prs_incluidos=prs_s, entregables_incluidos=dels_s, qa_validaciones=qas_s, notas=notas,
                            actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual(),
                        )
                    )
                    _msg_resultado(ok, msg)
                    if ok:
                        st.rerun()


def _render_historial(datos: dict, pid: str) -> None:
    eventos = [
        e for e in reversed(datos.get("auditoria", []))
        if e.get("producto_id") == pid or e.get("entidad_id") == pid
    ]
    if not eventos:
        st.info("Aún no hay eventos en el historial de auditoría para este producto.", icon=":material/history:")
        return
    st.dataframe(
        pd.DataFrame(eventos)[["id", "fecha", "quien", "rol", "accion", "entidad_tipo", "entidad_id", "detalle"]],
        hide_index=True,
        width="stretch",
    )


def render() -> None:
    pm_ui.panel_acceso_pm("fp_auth", en_sidebar=True)
    status = pm_ui.status_cargado()
    datos, snap = pm_ui.cargar_datos_pm(status)

    if snap.error:
        st.warning(f"No se pudo leer el almacén durable PM: {snap.error}", icon=":material/warning:")

    productos = datos.get("productos", {})
    if not productos:
        hero("Ficha de Producto", "Vista integral con trazabilidad completa", resaltar="— 11 Dimensiones")
        st.info(
            "Aún no hay productos cargados. Sube un **status.md** en la página **Status IA** para explorar "
            "las fichas de cada producto.",
            icon=":material/info:",
        )
        return

    ids = list(productos.keys())
    qp_prod = st.query_params.get("producto")
    if isinstance(qp_prod, list):
        qp_prod = qp_prod[0] if qp_prod else None
    inicial = qp_prod if qp_prod in productos else st.session_state.get("pm_producto_activo")
    if inicial not in productos:
        inicial = ids[0]

    pid = st.selectbox(
        "Seleccionar producto",
        ids,
        index=ids.index(inicial),
        format_func=lambda k: f"{k} — {productos[k]['nombre']} ({productos[k]['estado']})",
        key="fp_selector_prod",
    )
    st.session_state["pm_producto_activo"] = pid
    if st.query_params.get("producto") != pid:
        st.query_params["producto"] = pid

    prod = productos[pid]
    hero(
        f"{pid} · {prod['nombre']}",
        f"Responsable: {nombre_persona(prod.get('responsable_principal', ''))} · Estado: {prod.get('estado')} · "
        f"Fechas: {prod.get('fecha_inicio')} → {prod.get('fecha_fin')}",
        status.generado if status else None,
        eyebrow="Ficha Individual de Producto",
        lado=tema.stat_lateral(
            "Avance reportado",
            f"{prod.get('porcentaje_avance', 0)}%",
            "Bloqueado" if prod.get("bloqueado") else "Sin bloqueo activo",
        ),
    )

    tabs = st.tabs(
        [
            "Resumen",
            "Plan de trabajo",
            "Tareas y subtareas",
            "Entregables",
            "Pull Requests",
            "Decisiones",
            "Cambios de alcance",
            "Look & Feel",
            "QA y Testing",
            "Releases",
            "Historial",
        ]
    )
    with tabs[0]:
        _render_resumen(datos, prod, status, pid)
    with tabs[1]:
        _render_plan_trabajo(datos, prod, pid)
    with tabs[2]:
        _render_tareas(datos, prod, status, pid)
    with tabs[3]:
        _render_entregables(datos, prod, pid)
    with tabs[4]:
        _render_prs(datos, prod, pid)
    with tabs[5]:
        _render_decisiones(datos, prod, pid)
    with tabs[6]:
        _render_alcance(datos, prod, pid)
    with tabs[7]:
        _render_ux(datos, prod, pid)
    with tabs[8]:
        _render_qa(datos, prod, pid)
    with tabs[9]:
        _render_releases(datos, prod, pid)
    with tabs[10]:
        _render_historial(datos, pid)
