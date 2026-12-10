# Documentación Técnica — Status IA PM/EM

## 1. Visión general de módulos

| Archivo | Función principal | Dependencias clave |
|---|---|---|
| `app.py` | Punto de entrada Streamlit, tema y `st.navigation` agrupada en *Tablero Operativo* y *Product Management*. | `paginas/*`, `pm_ui` |
| `almacen_json.py` | Protocolo `Almacen`, `AlmacenLocal` y `AlmacenGitHub` (GitHub Contents API con rama dedicada y reintento optimista por `sha`). | `urllib.request`, `base64`, `json` |
| `status_ia.py` | Parser original de `status.md`, `ESQUEMA`, `vigente()`, `salud()`, `roadmap()`, `panorama_capacidad()`. | `pandas` |
| `subtareas.py` | Almacén y exportación compatible de `data/subtareas.json` y bloques `#### Subtareas`. | `almacen_json`, `status_ia` |
| `pm_modelo.py` | Constantes, esquema `ESQUEMA_PM` + `vigente_pm()`, generador de IDs, cálculo automático de avance de tareas, detección de ciclos, compuerta de entregables y `resumen_ejecutivo()`. | Puro Python (`dataclasses`, `datetime`) |
| `pm_permisos.py` | `ConfigPM`, `desde_secretos()`, verificación `TEAM_PASSWORD` vs `ADMIN_PASSWORD` con `hmac.compare_digest`, `exigir_permiso()` y `registrar_auditoria()`. | `almacen_json`, `pm_modelo` |
| `pm_migracion.py` | `migrar_desde_status()` y `migrar_desde_markdown()`: migración idempotente de productos sin duplicados y sin inventar datos históricos. | `status_ia`, `pm_modelo`, `pm_permisos` |
| `pm_servicio.py` | Reglas de negocio transaccionales para Productos, Tareas, Subtareas, Entregables, PRs, Decisiones, Alcance, Look & Feel, QA, Releases y Workflow. | `pm_modelo`, `pm_permisos` |
| `integraciones_git.py` | `GitHubAdapter`, `GitLabAdapter`, `parse_github_pr()`, `parse_gitlab_mr()`, `sincronizar_prs_en_datos()` con deduplicación por ID original. | `urllib.request`, `pm_servicio` |
| `pm_ui.py` | Caché segura Streamlit (`@st.cache_data` con `ESQUEMA_PM`), sesión Equipo/Admin, navegación con `st.switch_page` y ejecución atómica de cambios. | `streamlit`, `pm_*` |
| `paginas/dashboard_ejecutivo.py` | Tablero ejecutivo integral con KPIs, gráficos Plotly, alertas de trazabilidad, capacidad y salto a ficha. | `pm_ui`, `pm_modelo`, `paginas.tema`, `paginas.equipo` |
| `paginas/ficha_producto.py` | Ficha individual de producto con 11 pestañas y formularios protegidos por rol. | `pm_ui`, `pm_servicio`, `integraciones_git`, `paginas.tema` |
| `paginas/integraciones_ui.py` | Consola de sincronización GitHub/GitLab, auditoría de PRs huérfanos, configuración de workflow y respaldo JSON. | `pm_ui`, `integraciones_git`, `pm_servicio` |

---

## 2. Variables y secretos de entorno (Streamlit Secrets)

La aplicación arranca y renderiza todas sus páginas **sin requerir ningún secreto nuevo**. Los secretos existentes y opcionales son:

### Existentes (ya usados por la plataforma actual)
- `ADMIN_PASSWORD` (alternativa entorno: `STATUS_IA_PASSWORD`): habilita cargar `status.md`, aprobar entregables/decisiones/cambios de alcance/UX, desplegar a Producción y configurar el workflow.
- `TEAM_PASSWORD` (clave de equipo; si falta, la app avisa y no usa `ADMIN_PASSWORD` como respaldo): habilita al equipo para crear/editar tareas, subtareas, criterios, evidencias, comentarios, PRs, borradores de decisiones, solicitudes de alcance, pruebas QA, entregas en revisión y las actualizaciones de avance/estado/fechas/comentario (`pm_actualizaciones.py`).
- `GITHUB_TOKEN` (o `SUBTAREAS_GITHUB_TOKEN` / `PM_GITHUB_TOKEN`): habilita persistencia durable de `data/subtareas.json` y `data/portafolio_pm.json` en la rama `subtareas-data` y sincronización en vivo con GitHub API.

### Nuevos opcionales (solo si se requiere sincronización en vivo con GitLab o rutas personalizadas)
- `GITLAB_TOKEN`: Personal Access Token / Project Access Token de GitLab (alcance `read_api`) para sincronizar Merge Requests desde `GitLabAdapter`.
- `GITLAB_URL`: URL base de la instancia GitLab (por defecto `https://gitlab.com`, útil para GitLab self-hosted).
- `PM_LOCAL`: ruta de archivo JSON local (solo pruebas/desarrollo local sin GitHub; ej. `/tmp/portafolio_pm.json`).
- `PM_REPO`, `PM_BRANCH`, `PM_PATH`: permiten sobrescribir el repositorio, la rama de datos (`subtareas-data`) o la ruta (`data/portafolio_pm.json`).

---

## 3. Prevención de regresiones de caché (`st.cache_data`)

Siguiendo la solución del PR #3 (`status_ia.ESQUEMA` + `vigente()`):
- `pm_modelo.SnapshotPM` incluye `ESQUEMA_PM` como clave explícita en `pm_ui._leer_cache(cfg, ESQUEMA_PM)`.
- `pm_ui.leer_snapshot()` valida `pm_modelo.vigente_pm(snap)`; si un hot reload de Streamlit Cloud devuelve un objeto antiguo, limpia la caché y recarga limpiamente.
- `pm_ui.cargar_datos_pm()` realiza `copy.deepcopy(snap.datos)` antes de aplicar la migración en memoria para no mutar nunca objetos cacheados.

---

## 4. Adaptadores GitHub y GitLab (Deduplicación)

Ambos adaptadores implementan el protocolo `ProveedorGit.listar_prs(repositorio, estado=...)` y normalizan hacia `PRNormalizado`:
- **GitHub (`GitHubAdapter`):** consume `/repos/{owner}/{repo}/pulls`, `/reviews` y `/files`. Mapea estados (`merged_at` → `Fusionado`, `CHANGES_REQUESTED`/conflictos → `Bloqueado`, `APPROVED` → `Aprobado`, `closed` → `Cerrado`/`Rechazado`, abierto → `Abierto`).
- **GitLab (`GitLabAdapter`):** consume `/api/v4/projects/{id_codificado}/merge_requests`, `/approvals` y `/changes`. Mapea `merged` → `Fusionado`, `has_conflicts` o discusiones sin resolver → `Bloqueado`, aprobado → `Aprobado`, `closed` → `Cerrado`, abierto → `Abierto`.
- **Deduplicación (`registrar_o_actualizar_pr`):** utiliza la clave compuesta `(proveedor, repositorio_normalizado, id_original)` y respaldo por `url`, actualizando estado/fechas/archivos del `PR-xxxx` existente sin crear duplicados.

---

## 5. Ejecución de pruebas y arranque local

```bash
# Instalar dependencias
pip install -r requirements.txt pytest

# Ejecutar suite completa (43 pruebas)
pytest tests -v

# Arranque local sin secretos (modo lectura con status.md de ejemplo)
mkdir -p data && cp ejemplos/ejemplo_con_subtareas.md data/status.md
streamlit run app.py

# Arranque local con persistencia en archivo y contraseñas de prueba
PM_LOCAL=/tmp/portafolio_pm.json SUBTAREAS_LOCAL=/tmp/subtareas.json \
  TEAM_PASSWORD=equipo ADMIN_PASSWORD=admin streamlit run app.py
```

---

## 6. Keep-Alive automático en Streamlit Community Cloud

Streamlit Community Cloud suspende las aplicaciones públicas tras un periodo de inactividad (pantalla *«Zzzz. This app has gone to sleep»*). Un `GET` HTTP simple no registra actividad de sesión en Streamlit Cloud, por lo que el repositorio incluye un keep-alive basado en navegador headless real:

- **Script:** `scripts/keep_alive.py` abre `https://status-ia.streamlit.app/` con Playwright (Chromium headless). Si detecta el botón `Yes, get this app back up!`, hace clic para despertar la app y espera hasta que el contenido de Streamlit cargue dentro del iframe (`/~/+/`). No requiere secretos.
- **Workflow programado:** `.github/workflows/keep-alive.yml` ejecuta el script automáticamente **cada 4 horas** (`0 */4 * * *`) y sube una captura PNG (`keep-alive-screenshot`) como artefacto de diagnóstico.

### Ejecución manual
- **Desde GitHub:** abrir la pestaña **Actions → Keep Alive Streamlit → Run workflow** (opcionalmente indicando otra URL).
- **En local:**

```bash
pip install playwright
playwright install chromium
python scripts/keep_alive.py --url https://status-ia.streamlit.app/ --screenshot keep-alive-final.png
```

### Límite de 60 días de GitHub Actions
GitHub deshabilita automáticamente los workflows programados (`schedule`) en repositorios públicos después de **60 días sin actividad (commits)** en el repositorio. Si esto ocurre, GitHub envía un aviso y basta con entrar en **Actions → Keep Alive Streamlit** y pulsar **Enable workflow** (o hacer cualquier commit en `main`) para reactivarlo.

