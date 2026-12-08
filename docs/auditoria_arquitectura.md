# Auditoría de Arquitectura Actual — Status IA

**Fecha de auditoría:** 2026-12-08  
**Repositorio auditado:** `status-ia-streamlit` (rama base `main`, commit `5ca35d5`)  
**Alcance:** Inspección integral de módulos existentes, flujo de datos, persistencia, seguridad, caché, pruebas y brechas frente al Prompt Maestro de evolución a Product Management y Engineering Management.

---

## 1. Inventario de la arquitectura actual

La aplicación actual es un tablero Streamlit multipágina (`app.py` con `st.navigation`) enfocado en visualizar el archivo `status.md` exportado desde el portafolio del Equipo Producto IA:

| Componente | Archivo | Responsabilidad actual | Líneas |
|---|---|---|---:|
| Entrada y navegación | `app.py` | Configuración global de página, tema (`tema.aplicar()`) y registro de 4 páginas (`Status IA`, `Roadmap`, `Entregas`, `Equipo`). | 31 |
| Dominio y parser | `status_ia.py` | Lectura/guardado local de `data/status.md`, parser Markdown (`StatusIA`, `Desarrollador`, `Subtarea`), guardia de caché (`ESQUEMA`, `vigente`), semáforo `salud()` y cálculo de barras `roadmap()`. | 355 |
| Persistencia de subtareas | `subtareas.py` | Protocolo `Almacen` (`AlmacenLocal` y `AlmacenGitHub`), mezcla de subtareas `status.md` + app (`fusionar`), exportación sin duplicados (`exportar_md`). | 386 |
| Identidad visual | `paginas/tema.py` | CSS personalizado, plantilla Plotly (`PLOTLY_TEMPLATE`), componentes HTML (`hero`, `kpi`, `pipeline`, `tarjeta`, `tarjeta_persona`, `subtareas`, etc.). | 723 |
| Página Status IA | `paginas/status_ia.py` | Carga protegida de `status.md` (`ADMIN_PASSWORD`), caché `_parse_cache`, filtros laterales, KPIs y pestañas (*Requiere atención*, *Detalle por desarrollador*, *Capacidad*). | 400 |
| Página Roadmap | `paginas/roadmap.py` | Diagrama Gantt en Plotly de Desarrollo (`Inicio → Fin`, ±3 meses estimados) y QA (`Pruebas`), más tabla de productos sin fechas. | 144 |
| Página Entregas | `paginas/entregas.py` | Agrupación de productos por destino (`Producción`, `QA / Testing`, `Desarrollo`, `Detenido`), calendario de próximas entregas y tabla filtrable. | 234 |
| Página Equipo | `paginas/equipo.py` | Panorama de carga frente a cupo, detalle por persona, gestor de subtareas e integración opcional con `avance_id`. | 208 |
| UI de subtareas | `paginas/subtareas_ui.py` | Secretos (`TEAM_PASSWORD`, `GITHUB_TOKEN`), caché TTL=30s (`_leer`), ayuda y descargas en sidebar, expander de alta/marcado/borrado. | 303 |
| Conector I+D | `paginas/avance_id.py` | Envoltorio sobre `goes_rd_dashboard` para mostrar actividad agregada de GitHub en `Equipo` usando `config/dashboard.yml`. | 45 |
| Pruebas actuales | `tests/test_subtareas.py`, `tests/test_regresion_cache.py` | 16 pruebas unitarias, de persistencia simulada en GitHub y de regresión de `st.cache_data` con `AppTest`. | 237 |

---

## 2. Módulos y patrones reutilizables identificados

1. **Persistencia durable sin base de datos externa (`subtareas.py`):**
   - El patrón `Almacen` (`AlmacenLocal` + `AlmacenGitHub`) escribe JSON mediante la API de Contents de GitHub en una rama dedicada (`subtareas-data`) distinta de `main`.
   - Ventaja crítica: sobrevive al sistema de archivos efímero de Streamlit Cloud y **no dispara redespliegues automáticos** de la app (que escucha `main`), además de manejar concurrencia optimista (`sha` + reintentos ante códigos `409/422`).
   - Es directamente reutilizable para persistir el nuevo almacén PM/EM (`data/portafolio_pm.json`).
2. **Protección contra caché obsoleta tras hot reload (`status_ia.py` + `paginas/status_ia.py`):**
   - El arreglo introducido en PR #3 (`ESQUEMA` derivado de `dataclasses.fields(...)` en la clave de `@st.cache_data` + validación `vigente()`) previene caídas cuando Streamlit Cloud recarga módulos sin reiniciar el proceso Python.
   - Debe extenderse a cualquier nuevo modelo cacheado del sistema PM/EM.
3. **Aislamiento de errores en UI (`paginas/subtareas_ui.py`):**
   - El decorador `_seguro(...)` evita que una falla de red/secretos derribe el tablero principal.
4. **Sistema de diseño y componentes (`paginas/tema.py` + `.streamlit/config.toml`):**
   - Paleta, tipografía Inter, tarjetas KPI, anillos de progreso, etiquetas `tag()`, barras y contenedores `sx-card`/`sx-panel` están listos para reutilizarse en el *Dashboard Ejecutivo* y la *Ficha de Producto*.
5. **Parser de `status.md` (`status_ia.py`):**
   - `parse()`, `secciones()`, `tabla()`, `vinetas()`, `_extraer_subtareas()` ya extraen limpiamente desarrolladores, productos, estados, porcentajes, fechas, comentarios y bloque `#### Subtareas`.

---

## 3. Hallazgos de auditoría y brechas frente al Prompt Maestro

### 3.1 Brechas funcionales y de trazabilidad
1. **Ausencia de entidad única de Producto e identificadores (`PROD-0001` .. `REL-0001`):**
   - Hoy los productos solo existen como filas dentro de la tabla de cada desarrollador; un producto compartido aparece duplicado por persona (`entregas.py` deduplica al vuelo quitando el prefijo `Management `). No existen IDs automáticos ni trazabilidad transversal.
2. **Sin Tareas operativas (`TASK-0001`) ni cálculo verificable de avance:**
   - Solo existen subtareas ligeras de texto/check (`Subtarea`). No hay tareas operativas con prioridad, estados configurables y transiciones controladas, fechas límite, dependencias, criterios de aceptación verificables, evidencias, comentarios ni historial de cambios.
3. **Sin Gestión de Entregables (`DEL-0001`) ni compuerta de validación:**
   - No existe control que impida marcar un producto como entregado (`Producción`) si sus entregables obligatorios carecen de evidencia y aprobación explícita.
4. **Integración Pull Requests (`PR-0001`) desconectada del producto/tarea y sin GitLab:**
   - `paginas/avance_id.py` solo consulta métricas agregadas de GitHub vía `goes_rd_dashboard` (y `config/dashboard.yml` contiene valores plantilla `mi-organizacion`). No vincula PRs a productos ni tareas, no detecta PRs huérfanos ni tareas de desarrollo sin PR, no deduplica en almacenamiento durable y no contempla GitLab.
5. **Sin módulos de Gobernanza, Calidad ni Releases:**
   - Faltan registros estructurados e historiales para Decisiones (`DEC-0001`), Cambios de alcance (`SCP-0001`) con versionado de alcance original vs actual, Look & Feel/UX-UI (`UX-0001`) con evidencia antes/después, QA y Testing (`QA-0001`), y Releases (`REL-0001`).
6. **Sin Dashboard Ejecutivo integral ni Ficha Individual de Producto:**
   - No existe una vista unificada por producto con las 11 pestañas solicitadas ni un tablero ejecutivo que cruce portafolio, tareas, entregables, PRs, decisiones, alcance, UX/UI, capacidad y avance planificado vs real.
7. **Sin registro global de auditoría (`quién / cuándo / qué`):**
   - `subtareas.py` guarda `creada` y `por` (actualmente vacío desde la UI) al agregar una subtarea, pero no registra marcado, borrado, cambios de estado ni autor real de la sesión.

### 3.2 Observaciones técnicas del código actual
1. **Importación circular local:** `paginas/status_ia.py` importa `paginas.equipo` dentro de `_detalle` y `_capacidad`, mientras `paginas/equipo.py` importa `_parse` y `_panel_persona` desde `paginas.status_ia`. Conviene desacoplar utilidades compartidas (p. ej. cálculo de panorama de capacidad o parsing cacheado) sin romper compatibilidad de símbolos usados por tests existentes (`paginas.status_ia._parse`, `paginas.status_ia._parse_cache`).
2. **Discrepancia en cantidad de productos de ejemplo:** Los archivos en `ejemplos/` contienen **7 productos** (`ejemplo_con_subtareas.md` y `ejemplo_sin_subtareas.md`) y **3 productos** (`plantilla_status.md`), no 24. El sistema debe migrar dinámicamente todos los productos presentes en el `status.md` cargado (7 en ejemplo, 24 o cualquier número en producción) sin asumir ni fabricar productos faltantes.
3. **Almacenamiento de `status.md` efímero:** `data/status.md` vive en disco local (gitignored). Se mantiene 100% compatible con el flujo actual de carga desde el sidebar, y adicionalmente la migración hacia el modelo PM sincroniza de forma idempotente los productos hacia el almacén durable sin perder datos previos ni inventar históricos.
4. **Arranque sin secretos:** Actualmente la app arranca sin `ADMIN_PASSWORD`, `TEAM_PASSWORD` ni `GITHUB_TOKEN` (en modo solo lectura / carga vacía). Esta propiedad debe preservarse estrictamente: cualquier secreto adicional (p. ej. `GITLAB_TOKEN`) será opcional y documentado.
