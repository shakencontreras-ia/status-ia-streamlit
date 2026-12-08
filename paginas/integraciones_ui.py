"""Integración GitHub / GitLab, trazabilidad global de PRs, configuración de workflow y auditoría."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

import integraciones_git
import pm_modelo
import pm_servicio
import pm_ui
from paginas import tema
from paginas.tema import ACCENT, ACCENT_2, ACCENT_3, TONOS, hero, kpi


def render() -> None:
    pm_ui.panel_acceso_pm("int_auth", en_sidebar=True)
    cfg = pm_ui.config()
    status = pm_ui.status_cargado()
    datos, snap = pm_ui.cargar_datos_pm(status)

    hero(
        "Control, Git y Auditoría",
        "Adaptadores GitHub/GitLab con deduplicación, workflow configurable e historial global",
        status.generado if status else None,
        resaltar="— Gobernanza PM/EM",
        eyebrow="Integraciones y Trazabilidad",
        lado=tema.stat_lateral(
            "Proveedores Git",
            f"GH: {'Listo' if cfg.github_sync_listo else 'Opcional'} · GL: {'Listo' if cfg.gitlab_sync_listo else 'Opcional'}",
            "La app funciona sin requerir tokens nuevos",
        ),
    )

    if snap.error:
        st.warning(f"No se pudo leer el almacén durable PM: {snap.error}", icon=":material/warning:")

    prs = list(datos.get("pull_requests", {}).values())
    pr_sin_t = pm_modelo.prs_sin_tarea(datos)
    t_sin_pr = pm_modelo.tareas_desarrollo_sin_pr(datos)

    tema.kpis(
        [
            kpi("PRs registrados", len(prs), "merge_type", ACCENT),
            kpi(
                "PRs abiertos / bloq.",
                sum(1 for p in prs if p.get("estado") in {"Abierto", "Bloqueado"}),
                "pending_actions",
                ACCENT_3,
            ),
            kpi(
                "PRs sin tarea",
                len(pr_sin_t),
                "link_off",
                TONOS["alerta" if pr_sin_t else "ok"][0],
            ),
            kpi(
                "Tareas dev sin PR",
                len(t_sin_pr),
                "code_off",
                TONOS["alerta" if t_sin_pr else "ok"][0],
            ),
            kpi("Eventos auditoría", len(datos.get("auditoria", [])), "history", ACCENT_2),
        ]
    )

    tab_git, tab_traz, tab_wf, tab_aud = st.tabs(
        [
            "Sincronización GitHub / GitLab",
            "Pull Requests y Trazabilidad",
            "Workflow de Tareas",
            "Auditoría Global y Respaldo",
        ]
    )

    productos = datos.get("productos", {})
    tareas = datos.get("tareas", {})

    with tab_git:
        st.markdown("#### Estado de credenciales opcionales (Streamlit Secrets)")
        c1, c2 = st.columns(2)
        if cfg.github_sync_listo:
            c1.success("GitHub (`GITHUB_TOKEN` / `PM_GITHUB_TOKEN`) configurado.", icon=":material/check_circle:")
        else:
            c1.info(
                "GitHub: sin token configurado. Para sincronización en vivo de repositorios privados "
                "agrega `GITHUB_TOKEN` en Streamlit Secrets.",
                icon=":material/info:",
            )
        if cfg.gitlab_sync_listo:
            c2.success(f"GitLab (`GITLAB_TOKEN`) configurado para `{cfg.gitlab_url}`.", icon=":material/check_circle:")
        else:
            c2.info(
                "GitLab: sin token configurado. Para sincronizar MRs desde GitLab agrega `GITLAB_TOKEN` "
                "(y opcionalmente `GITLAB_URL`) en Streamlit Secrets.",
                icon=":material/info:",
            )

        if not productos:
            st.info("Carga primero un `status.md` para vincular repositorios a productos.", icon=":material/info:")
        elif pm_ui.puede_escribir_equipo():
            st.markdown("#### Sincronizar desde API (GitHub o GitLab)")
            with st.form("int_sync_api"):
                col1, col2, col3 = st.columns(3)
                prov = col1.selectbox("Proveedor", ["github", "gitlab"])
                repo = col2.text_input("Repositorio / Proyecto", placeholder="dueño/repo o grupo/proyecto")
                pid_sel = col3.selectbox(
                    "Producto destino",
                    list(productos.keys()),
                    format_func=lambda k: f"{k} · {productos[k]['nombre']}",
                )
                tid_sel = st.selectbox(
                    "Tarea relacionada (opcional)",
                    ["", *[k for k, t in tareas.items() if t["producto_id"] == pid_sel]],
                )
                if st.form_submit_button("Sincronizar Pull Requests / Merge Requests", type="primary"):
                    try:
                        if prov == "github":
                            prs_norm = integraciones_git.GitHubAdapter(cfg.token_github).listar_prs(repo)
                        else:
                            prs_norm = integraciones_git.GitLabAdapter(
                                cfg.gitlab_token, base_url=cfg.gitlab_url
                            ).listar_prs(repo)
                    except integraciones_git.ErrorIntegracionGit as exc:
                        st.error(str(exc), icon=":material/error:")
                    else:
                        ok, res_s, msg = pm_ui.ejecutar_cambio(
                            lambda d: integraciones_git.sincronizar_prs_en_datos(
                                d,
                                prs_norm,
                                producto_id=pid_sel,
                                tarea_id=tid_sel,
                                actor=pm_ui.actor_actual(),
                                rol=pm_ui.rol_actual(),
                            )
                        )
                        if ok and res_s:
                            st.success(
                                f"Sincronizados {res_s['total_procesados']} PRs "
                                f"(creados: {len(res_s['creados'])}, actualizados sin duplicar: {len(res_s['actualizados'])})."
                            )
                            st.rerun()
                        else:
                            st.error(msg)

            with st.expander(":material/upload_file: Importar payload JSON de PRs/MRs (modo offline / pruebas)"):
                with st.form("int_import_json"):
                    ci1, ci2, ci3 = st.columns(3)
                    prov_j = ci1.selectbox("Formato del payload", ["github", "gitlab"], key="int_j_prov")
                    repo_j = ci2.text_input("Repositorio / Proyecto", key="int_j_repo", placeholder="org/repo")
                    pid_j = ci3.selectbox(
                        "Producto",
                        list(productos.keys()),
                        format_func=lambda k: f"{k} · {productos[k]['nombre']}",
                        key="int_j_pid",
                    )
                    raw_txt = st.text_area("Arreglo JSON de PRs/MRs (lista de objetos de API)")
                    if st.form_submit_button("Importar y deduplicar"):
                        try:
                            items = json.loads(raw_txt)
                            if not isinstance(items, list):
                                raise ValueError("El JSON debe ser una lista de objetos PR/MR.")
                            prs_norm = [
                                integraciones_git.parse_github_pr(repo_j, x)
                                if prov_j == "github"
                                else integraciones_git.parse_gitlab_mr(repo_j, x)
                                for x in items
                            ]
                        except Exception as exc:
                            st.error(f"JSON inválido: {exc}")
                        else:
                            ok, res_s, msg = pm_ui.ejecutar_cambio(
                                lambda d: integraciones_git.sincronizar_prs_en_datos(
                                    d,
                                    prs_norm,
                                    producto_id=pid_j,
                                    actor=pm_ui.actor_actual(),
                                    rol=pm_ui.rol_actual(),
                                )
                            )
                            if ok and res_s:
                                st.success(
                                    f"Importados {res_s['total_procesados']} "
                                    f"(creados: {len(res_s['creados'])}, actualizados: {len(res_s['actualizados'])})."
                                )
                                st.rerun()
                            else:
                                st.error(msg)
        else:
            st.info(
                "Desbloquea la **Sesión PM** en la barra lateral (`TEAM_PASSWORD` o `ADMIN_PASSWORD`) "
                "para sincronizar o importar Pull Requests.",
                icon=":material/lock:",
            )

    with tab_traz:
        est_filtro = st.multiselect("Filtrar PRs por estado", pm_modelo.ESTADOS_PR, default=[], key="int_pr_f")
        prs_f = [p for p in prs if not est_filtro or p.get("estado") in est_filtro]
        if prs_f:
            st.dataframe(
                pd.DataFrame(prs_f)[
                    ["id", "proveedor", "repositorio", "numero_original", "titulo", "estado", "producto_id", "tarea_id", "autor", "url"]
                ],
                hide_index=True,
                width="stretch",
            )
        else:
            st.info("No hay PRs registrados con ese filtro.", icon=":material/merge_type:")

        c_a, c_b = st.columns(2)
        with c_a:
            st.markdown("#### PRs sin tarea relacionada")
            if pr_sin_t:
                st.dataframe(pd.DataFrame(pr_sin_t)[["id", "proveedor", "repositorio", "titulo", "producto_id", "estado"]], hide_index=True, width="stretch")
                if pm_ui.puede_escribir_equipo() and productos and tareas:
                    with st.form("int_link_pr"):
                        pr_s = st.selectbox("PR a vincular", [p["id"] for p in pr_sin_t])
                        p_s = st.selectbox("Producto", list(productos.keys()), format_func=lambda k: f"{k} · {productos[k]['nombre']}")
                        t_opts = [k for k, t in tareas.items() if t["producto_id"] == p_s]
                        t_s = st.selectbox("Tarea", t_opts) if t_opts else None
                        if st.form_submit_button("Vincular PR a tarea", disabled=t_s is None):
                            ok, _, msg = pm_ui.ejecutar_cambio(
                                lambda d: pm_servicio.vincular_pr(
                                    d, pr_s, producto_id=p_s, tarea_id=t_s or "",
                                    actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual(),
                                )
                            )
                            if ok:
                                st.success(msg)
                                st.rerun()
                            else:
                                st.error(msg)
            else:
                st.success("No hay PRs huérfanos sin tarea.")
        with c_b:
            st.markdown("#### Tareas de desarrollo sin PR")
            if t_sin_pr:
                st.dataframe(pd.DataFrame(t_sin_pr)[["id", "producto_id", "nombre", "estado", "responsable"]], hide_index=True, width="stretch")
            else:
                st.success("Todas las tareas de desarrollo tienen PR asociado.")

    with tab_wf:
        wf = datos.get("config_workflow", pm_modelo.config_workflow_defecto())
        st.markdown("#### Estados configurados para tareas y transiciones permitidas")
        filas_wf = [
            {"Estado origen": e, "Destinos permitidos": ", ".join(wf.get("transiciones_tarea", {}).get(e, [])) or "—"}
            for e in wf.get("estados_tarea", [])
        ]
        st.dataframe(pd.DataFrame(filas_wf), hide_index=True, width="stretch")
        if pm_ui.puede_escribir_admin():
            with st.form("int_wf_form"):
                estados_txt = st.text_input("Estados (ordenados, separados por coma)", value=", ".join(wf.get("estados_tarea", [])))
                trans_json = st.text_area(
                    "Matriz de transiciones (JSON)",
                    value=json.dumps(wf.get("transiciones_tarea", {}), ensure_ascii=False, indent=2),
                    height=200,
                )
                if st.form_submit_button("Guardar configuración de workflow (Admin)", type="primary"):
                    try:
                        ests = [x.strip() for x in estados_txt.split(",") if x.strip()]
                        trans = json.loads(trans_json)
                    except Exception as exc:
                        st.error(f"Configuración inválida: {exc}")
                    else:
                        ok, _, msg = pm_ui.ejecutar_cambio(
                            lambda d: pm_servicio.actualizar_config_workflow(
                                d, estados_tarea=ests, transiciones_tarea=trans,
                                actor=pm_ui.actor_actual(), rol=pm_ui.rol_actual(),
                            )
                        )
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)
        else:
            st.info("Modificar los estados y transiciones del workflow requiere sesión **Admin (`ADMIN_PASSWORD`)**.", icon=":material/lock:")

    with tab_aud:
        aud = list(reversed(datos.get("auditoria", [])))
        if aud:
            df_aud = pd.DataFrame(aud)
            c1, c2 = st.columns(2)
            tipos_f = c1.multiselect("Filtrar por entidad", sorted(df_aud["entidad_tipo"].unique()), default=[])
            quien_f = c2.text_input("Filtrar por persona", placeholder="Ej. Shaken")
            if tipos_f:
                df_aud = df_aud[df_aud["entidad_tipo"].isin(tipos_f)]
            if quien_f.strip():
                df_aud = df_aud[df_aud["quien"].str.contains(quien_f.strip(), case=False, na=False, regex=False)]
            st.dataframe(df_aud[["id", "fecha", "quien", "rol", "accion", "entidad_tipo", "entidad_id", "producto_id", "detalle"]], hide_index=True, width="stretch")
        else:
            st.info("No hay eventos de auditoría registrados todavía.", icon=":material/history:")

        st.download_button(
            "Descargar respaldo JSON del portafolio PM",
            data=json.dumps(datos, ensure_ascii=False, indent=2) + "\n",
            file_name="portafolio_pm_respaldo.json",
            mime="application/json",
            icon=":material/download:",
        )
