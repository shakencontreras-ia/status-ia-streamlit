# Arquitectura Funcional y Técnica Propuesta — Status IA PM/EM

**Versión:** 2.0  
**Estado:** Implementada sobre la plataforma existente `status-ia-streamlit`

---

## 1. Principios rectores

1. **Evolución sin plataforma paralela:** Se mantiene el punto de entrada `app.py`, el tema `paginas/tema.py`, el parser `status_ia.py`, el formato `status.md` (incluido `#### Subtareas`) y las páginas operativas (`Status IA`, `Roadmap`, `Entregas`, `Equipo`).
2. **Persistencia durable compatible con Streamlit Cloud:** Se reutiliza y generaliza el patrón `AlmacenGitHub` / `AlmacenLocal` (`almacen_json.py`) escribiendo `data/portafolio_pm.json` en la rama dedicada `subtareas-data` vía API de Contents de GitHub, sin provocar redespliegues en `main`.
3. **Arranque sin secretos nuevos:** La aplicación arranca y renderiza todas las páginas sin requerir nuevos secretos. Si no hay `GITHUB_TOKEN`/`PM_LOCAL`, opera en modo lectura con migración determinista en memoria desde el `status.md` cargado.
4. **Cero invención de datos históricos:** Los campos sin información en `status.md` quedan marcados explícitamente como `"Pendiente de completar"`; los porcentajes históricos reportados en `status.md` no se alteran automáticamente sin evidencia.
5. **Seguridad y auditoría estrictas:**
   - Lectura pública (para quienes tienen acceso a la app).
   - Operaciones operativas de equipo (incluida la actualización de avance, estado, fechas y comentario) protegidas con `TEAM_PASSWORD`; `ADMIN_PASSWORD` nunca es respaldo de la clave de equipo.
   - Aprobaciones de gobernanza (entregables, decisiones, cambios de alcance, cambios UX/UI, releases a producción, carga de `status.md`, configuración de workflow) restringidas exclusivamente a `ADMIN_PASSWORD`.
   - Toda mutación exige identificar a la persona (`quién`) y genera un registro inmutable `AUD-xxxx` (`quién / cuándo / qué`).
6. **Prevención de regresiones de caché (`st.cache_data`):** Cada objeto cacheado incluye firma de esquema (`ESQUEMA`, `ESQUEMA_PM`) y función `vigente()` / `vigente_pm()` para descartar automáticamente cachés de despliegues previos.

---

## 2. Arquitectura funcional

```text
PRODUCTO (PROD-0001)
├── Información general (estado, avance reportado vs calculado, fechas, bloqueo, alcance)
├── Equipo y responsables (asignaciones desde status.md + roles)
├── Tareas operativas (TASK-0001)
│   ├── Subtareas (SUB-0001 + compatibilidad con #### Subtareas de status.md)
│   ├── Dependencias (validación anti-ciclos)
│   ├── Criterios de aceptación verificables
│   ├── Evidencias y comentarios
│   └── Cálculo automático de avance (subtareas + criterios)
├── Entregables (DEL-0001) — compuerta obligatoria para entrega/producción
├── Pull Requests (PR-0001) — adaptadores GitHub / GitLab con deduplicación
├── Decisiones importantes (DEC-0001) — historial inalterable y aprobación Admin
├── Cambios de alcance (SCP-0001) — versionado original vs actual tras aprobación
├── Look & Feel / UX-UI (UX-0001) — versiones, diseño base y evidencia antes/después
├── QA y Testing (QA-0001) — trazado a tareas, entregables y PRs
├── Releases y despliegues (REL-0001) — validación previa a producción
└── Historial de actividad (AUD-0001) — auditoría transversal quién/cuándo/qué
```

---

## 3. Mapa de módulos del repositorio

| Capa | Módulo | Responsabilidad |
|---|---|---|
| Entrada | `app.py` | `st.set_page_config`, tema y `st.navigation` con secciones *Tablero actual* y *Product Management*. |
| Compatibilidad `status.md` | `status_ia.py`, `subtareas.py` | Parser original de `status.md`, `#### Subtareas`, exportación Markdown y API original de `subtareas.json`. |
| Almacén durable reutilizable | `almacen_json.py` | Protocolo `Almacen`, `AlmacenLocal` y `AlmacenGitHub` (con concurrencia optimista por `sha` y auto-creación de rama de datos). |
| Dominio y reglas | `pm_modelo.py` | Generador de IDs (`PROD-0001`..`REL-0001`, `AUD-0001`), estados configurables, transiciones, cálculo de avance, detección de ciclos, compuerta de entregables, KPIs ejecutivos y `ESQUEMA_PM`. |
| Actualizaciones de dev | `pm_actualizaciones.py` | Capa `actualizaciones_dev` superpuesta al `status.md` (clave de equipo) con regla de precedencia por campo documentada en el manual (3.2). |
| Permisos y auditoría | `pm_permisos.py` | Verificación `ADMIN_PASSWORD` / `TEAM_PASSWORD` con `hmac.compare_digest`, separación de roles (`Admin` vs `Equipo`) y registro `AUD-xxxx`. |
| Migración idempotente | `pm_migracion.py` | Convierte dinámicamente los *N* productos de `status.md` (7 en ejemplo, 24+ en producción) al modelo PM sin duplicados ni datos ficticios. |
| Servicios de negocio | `pm_servicio.py` | Casos de uso CRUD, validación de reglas de trazabilidad, aprobación de alcance/decisiones/UX/entregables y auditoría. |
| Adaptadores Git | `integraciones_git.py` | `ProveedorGit`, `GitHubAdapter`, `GitLabAdapter`, normalización de PR/MR y sincronización deduplicada por ID original del proveedor. |
| Puente UI/Estado | `pm_ui.py` | Caché segura de lectura PM, desbloqueo de sesión con nombre del responsable y ejecución segura de escrituras. |
| Páginas existentes | `paginas/status_ia.py`, `paginas/roadmap.py`, `paginas/entregas.py`, `paginas/equipo.py`, `paginas/subtareas_ui.py`, `paginas/avance_id.py` | Preservadas íntegramente; integradas con enlaces directos a *Ficha de Producto* y sincronización al publicar `status.md`. |
| Páginas nuevas | `paginas/dashboard_ejecutivo.py`, `paginas/ficha_producto.py`, `paginas/integraciones_ui.py` | Dashboard ejecutivo con filtros y métricas integrales; Ficha individual de producto (11 pestañas); Sincronización GitHub/GitLab, workflow y auditoría global. |

---

## 4. Flujo de datos y persistencia en Streamlit Cloud

```text
status.md (subido con ADMIN_PASSWORD)
   ├──► data/status.md (cacheado con ESQUEMA + vigente)
   └──► pm_migracion.migrar_desde_status()
            │
            ▼
   data/portafolio_pm.json ◄──► almacen_json.AlmacenGitHub (rama subtareas-data)
            │                      (o AlmacenLocal si PM_LOCAL está definido;
            │                       o memoria de sesión en solo lectura si no hay token)
            ▼
   pm_ui.cargar_datos_pm() (st.cache_data con ESQUEMA_PM + vigente_pm)
            │
            ├──► Dashboard Ejecutivo
            ├──► Ficha de Producto (11 pestañas)
            └──► Control, GitHub/GitLab y Auditoría
```

### Justificación de la decisión de persistencia
Se eligió **JSON versionado en rama dedicada de GitHub (`subtareas-data`, archivo `data/portafolio_pm.json`) mediante la API REST de Contents** frente a alternativas como SQLite local (se pierde al hibernar Streamlit Cloud) o una base de datos externa (requeriría aprovisionar Postgres/Supabase y nuevos secretos obligatorios).  
Esta decisión:
- Reutiliza el mismo secreto `GITHUB_TOKEN` / `SUBTAREAS_GITHUB_TOKEN` ya documentado en el repositorio.
- Garantiza atomicidad por documento con `sha` y reintentos automáticos ante escrituras concurrentes.
- Permite migrar a Postgres en el futuro simplemente implementando el protocolo `Almacen` sin cambiar el dominio ni la interfaz.
