# Reporte de Implementación — Evolución a Product Management & Engineering Management

**Fecha:** 2026-12-08  
**Rama:** `cursor/evolucion-product-management-7560`  
**Base:** `main` (`5ca35d5`)

---

## 1. Resumen de arquitectura y hallazgos clave

- **No se creó una plataforma paralela:** Toda la evolución se construyó sobre `app.py`, `status_ia.py`, `subtareas.py` y `paginas/tema.py`, manteniendo 100% compatibles las páginas actuales (`Status IA`, `Roadmap`, `Entregas`, `Equipo`) y el formato `status.md` con bloques `#### Subtareas`.
- **Nota sobre cantidad de productos en ejemplos vs producción:** Los archivos en `ejemplos/` contienen **7 productos** (`ejemplo_con_subtareas.md`, `ejemplo_sin_subtareas.md`) y **3 productos** (`plantilla_status.md`), no 24. La migración en `pm_migracion.py` es dinámica e idempotente: conserva exactamente los *N* productos presentes en el `status.md` cargado (7 en el ejemplo, 24 o cualquier total en el `status.md` real de producción), sin inventar registros históricos.
- **Persistencia durable sin nuevos secretos obligatorios:** Se extrajo `almacen_json.py` reutilizando la estrategia de JSON en rama dedicada (`subtareas-data`) vía API de GitHub (`data/portafolio_pm.json` junto a `data/subtareas.json`), con reintentos optimistas (`sha`) y respaldo local (`PM_LOCAL`) para pruebas. Sin tokens, la app arranca y opera limpiamente en solo lectura.

---

## 2. Estado de funcionalidades (Terminado con pruebas vs Pendiente)

### Terminado y verificado con pruebas
| Módulo / Requisito | Archivos | Verificación |
|---|---|---|
| Auditoría de arquitectura actual | `docs/auditoria_arquitectura.md` | Revisión directa de los 22 archivos existentes. |
| Modelo de datos, IDs únicos (`PROD`..`REL`, `AUD`) y Mermaid | `pm_modelo.py`, `docs/modelo_datos.md` | `test_ids_unicos_y_monotonos`, `test_resumen_ejecutivo_y_auditoria`. |
| Almacén durable reutilizable (`AlmacenLocal` / `AlmacenGitHub`) | `almacen_json.py`, `subtareas.py`, `pm_permisos.py` | `test_almacen_local`, `test_github_*`, `test_permisos_secretos_y_almacen_sin_secretos`. |
| Migración idempotente desde `status.md` (sin duplicados ni datos inventados) | `pm_migracion.py` | `test_migracion_conserva_productos_sin_inventar_historicos`, `test_migracion_idempotente_y_deduplica_producto_compartido`. |
| Tareas (`TASK`), Subtareas (`SUB`), dependencias anti-ciclo, workflow configurable y avance automático | `pm_servicio.py`, `pm_modelo.py` | `test_tareas_transiciones_dependencias_y_avance_automatico`. |
| Entregables (`DEL`) con evidencia y bloqueo de entrega/producción | `pm_servicio.py`, `pm_modelo.py` | `test_entregables_bloquean_entrega_hasta_validacion_admin`. |
| Decisiones (`DEC`) con historial inalterable y Alcance (`SCP`) con versionado controlado | `pm_servicio.py` | `test_control_cambios_alcance_y_decisiones_inalterables`, `test_filtros_ejecutivos_rechazo_alcance_y_adaptadores_http`. |
| Look & Feel (`UX`), QA (`QA`) y Releases (`REL`) | `pm_servicio.py` | `test_ux_qa_y_pull_requests_con_dedupe_github_gitlab`. |
| Integración GitHub y GitLab (adaptadores + deduplicación por ID original) | `integraciones_git.py` | `test_ux_qa_y_pull_requests_con_dedupe_github_gitlab`, `test_filtros_ejecutivos_rechazo_alcance_y_adaptadores_http`. |
| Permisos `TEAM_PASSWORD` / `ADMIN_PASSWORD` y auditoría `quién/cuándo/qué` | `pm_permisos.py`, `pm_ui.py` | `test_permisos_secretos_y_almacen_sin_secretos`, `test_desbloqueo_sesion_pm_y_sincronizacion_status`. |
| Dashboard Ejecutivo y Ficha de Producto (11 pestañas) + Control Git | `paginas/dashboard_ejecutivo.py`, `paginas/ficha_producto.py`, `paginas/integraciones_ui.py`, `app.py` | `test_todas_las_paginas_arrancan_*` (14 casos), `test_flujo_completo_dashboard_y_ficha_con_persistencia_local`, verificación en Chrome headless. |
| Prevención de regresión de caché `st.cache_data` (PR #3) | `status_ia.py`, `pm_modelo.py`, `pm_ui.py` | `test_regresion_cache.py` (6 tests) + `test_regresion_cache_pm_descarta_snapshot_obsoleto`. |
| Documentación completa y manual de uso en español | `docs/*.md`, `README.md` | Revisión de cobertura completa en `docs/`. |

### Pendiente o sujeto a configuración / decisión del PO
1. **Secretos en Streamlit Cloud (acción operativa del PO):**
   - Para persistencia durable en producción: verificar que `GITHUB_TOKEN` (o `SUBTAREAS_GITHUB_TOKEN`) tenga permiso `Contents: Read and write` sobre `shakencontreras-ia/status-ia-streamlit` (ya requerido por `subtareas.py`).
   - Para sincronización en vivo con repositorios de GitLab: agregar `GITLAB_TOKEN` (y `GITLAB_URL` si es instancia privada).
2. **Carga inicial del `status.md` de producción (24 productos):**
   - Una vez desplegado tras el merge, subir el `status.md` real de producción desde la barra lateral con `ADMIN_PASSWORD`; la migración poblará automáticamente los 24 productos reales en `data/portafolio_pm.json` y los campos sin historial quedarán como `Pendiente de completar`.
3. **Mapeo de repositorios por producto y `config/dashboard.yml`:**
   - El PO/equipo deberá asignar los repositorios GitHub/GitLab reales a cada `PROD-xxxx` en la ficha del producto y actualizar `owners` en `config/dashboard.yml` (actualmente tiene `mi-organizacion` en `main`) para la sincronización automática.
4. **Criterio de sincronización automática de PRs (decisión del PO):**
   - La sincronización desde GitHub/GitLab quedó lista bajo demanda desde UI (o mediante payload JSON) para no agregar latencia ni consumir cuota de API en cada carga de página; si el PO desea sincronización periódica automática o por webhook, se puede habilitar sobre los adaptadores existentes.
5. **Política de edición para entregables sin evidencia o avance manual histórico:**
   - Actualmente todo entregable requiere evidencia para crearse y aprobarse, y el porcentaje reportado en `status.md` no se sobrescribe automáticamente con el avance calculado de tareas. Si el PO desea que las tareas operativas reemplacen el porcentaje reportado de `status.md`, requiere confirmación explícita.

---

## 3. Archivos modificados y creados

### Creados
- `almacen_json.py`
- `pm_modelo.py`
- `pm_permisos.py`
- `pm_migracion.py`
- `pm_servicio.py`
- `integraciones_git.py`
- `pm_ui.py`
- `paginas/dashboard_ejecutivo.py`
- `paginas/ficha_producto.py`
- `paginas/integraciones_ui.py`
- `tests/test_pm_backend.py`
- `tests/test_app_integracion.py`
- `docs/auditoria_arquitectura.md`
- `docs/arquitectura.md`
- `docs/modelo_datos.md`
- `docs/documentacion_tecnica.md`
- `docs/manual_de_uso.md`
- `docs/reporte_implementacion.md`

### Modificados
- `app.py` (registro de las nuevas páginas en `st.navigation`)
- `status_ia.py` (extracción de `panorama_capacidad` compartida)
- `subtareas.py` (reutilización de `almacen_json.py` manteniendo compatibilidad total)
- `paginas/status_ia.py` (sincronización PM al publicar `status.md`, eliminación de importación circular y selector rápido a Ficha)
- `paginas/equipo.py` (delegación de `_panorama` a `status_ia.panorama_capacidad`)
- `paginas/entregas.py` (selector rápido a Ficha de Producto)
- `README.md` (documentación actualizada de nuevas páginas, secretos opcionales y enlace a `docs/`)

---

## 4. Resultado de pruebas

- `pytest tests -v`: **43 pruebas pasando** (16 existentes + 27 nuevas unitarias, integración, permisos, trazabilidad, adaptadores HTTP simulados y `AppTest` de las 7 páginas con y sin `status.md`).
- Ejecución real `streamlit run app.py` + verificación en Chromium headless en las 7 rutas: **0 excepciones**.
