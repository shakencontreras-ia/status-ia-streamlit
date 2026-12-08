# Manual de Uso — Plataforma Status IA PM/EM

## 1. Navegación general

En la barra lateral izquierda encontrarás dos bloques:
- **Tablero Operativo:** `Status IA` (vista diaria y carga de `status.md`), `Roadmap`, `Entregas` y `Equipo`.
- **Product Management:** `Dashboard Ejecutivo`, `Ficha de Producto` y `Control, Git y Auditoría`.

---

## 2. Carga del `status.md` y migración automática

1. Ve a **Status IA** y abre **Cargar status.md** en la barra lateral.
2. Ingresa `ADMIN_PASSWORD`, selecciona tu archivo `.md` y pulsa **Publicar**.
3. La plataforma conserva **todos los productos, responsables, estados, porcentajes históricos, fechas, comentarios y bloques `#### Subtareas`** tal como existen, asignando automáticamente identificadores únicos (`PROD-0001`, `PROD-0002`, ...) sin inventar información histórica (los campos vacíos muestran `Pendiente de completar`).

---

## 3. Desbloqueo de edición y trazabilidad (`quién / cuándo / qué`)

Por seguridad, toda la aplicación es **de solo lectura** hasta desbloquear la sesión:
1. En la barra lateral abre **Sesión PM (Solo lectura)**.
2. Escribe **tu nombre completo** (obligatorio: quedará registrado en el historial `AUD-xxxx`).
3. Selecciona el nivel de acceso:
   - **Equipo (`TEAM_PASSWORD`):** permite crear y actualizar tareas, subtareas, criterios verificables, evidencias, comentarios, entregas en revisión, PRs, borradores de decisiones, solicitudes de cambio de alcance, cambios UX/UI, pruebas QA y releases no productivos.
   - **Admin (`ADMIN_PASSWORD`):** además de todo lo anterior, permite aprobar o rechazar entregables, decisiones, cambios de alcance, cambios UX/UI, marcar productos como entregados, desplegar a Producción y configurar estados de tareas.

---

## 4. Uso del Dashboard Ejecutivo

- Utiliza los filtros laterales (**Producto**, **Desarrollador**, **Responsable**, **Estado**, **Prioridad de tareas** y **Rango de fechas**) para acotar la vista.
- Revisa los indicadores superiores: productos activos, tareas por estado, subtareas pendientes, entregables aprobados/pendientes, PRs abiertos/por revisar, decisiones pendientes, cambios de alcance, cambios UX/UI, bloqueos y retrasos.
- Inspecciona el gráfico **Avance planificado vs real** y las alertas automáticas de **PRs sin tarea relacionada** y **Tareas de desarrollo sin PR asociado**.
- Al final de la página, selecciona cualquier producto y pulsa **Abrir Ficha de Producto** para navegar directamente a su detalle.

---

## 5. Uso de la Ficha Individual de Producto (11 pestañas)

Cada producto (`PROD-xxxx`) cuenta con:
1. **Resumen:** información general, repositorios, equipo y asignaciones desde `status.md`, compuerta de validación de entregables obligatorios y botón *Marcar producto entregado* (Admin).
2. **Plan de trabajo:** fechas reales, Gantt de tareas operativas, dependencias y comparativa alcance original vs actual.
3. **Tareas y subtareas:** gestión de `TASK-xxxx` y `SUB-xxxx`, transiciones controladas de estado, criterios de aceptación verificables (que calculan automáticamente el % de avance), evidencias y subtareas heredadas de `status.md`.
4. **Entregables:** gestión de `DEL-xxxx` con evidencia obligatoria y flujo de aprobación Admin.
5. **Pull Requests:** consulta filtrada por estado, alertas de trazabilidad y registro/vinculación de `PR-xxxx`.
6. **Decisiones:** registro `DEC-xxxx` con contexto, alternativas, impacto, aprobación Admin e historial inalterable.
7. **Cambios de alcance:** solicitudes `SCP-xxxx` con análisis de impacto; el alcance aprobado del producto solo se versiona cuando un Admin marca **Aprobar**.
8. **Look & Feel:** línea base de diseño y registro `UX-xxxx` con versión, justificación y evidencia antes/después.
9. **QA y Testing:** pruebas `QA-xxxx` enlazadas a tareas, entregables y PRs.
10. **Releases:** control de versiones `REL-xxxx` por ambiente; Producción exige entregables obligatorios aprobados.
11. **Historial:** bitácora completa (`AUD-xxxx`) de quién modificó qué y cuándo en ese producto.

---

## 6. Control, GitHub/GitLab y Respaldo

En **Control, Git y Auditoría**:
- Sincroniza PRs/MRs desde **GitHub** o **GitLab** (o importa arreglos JSON en modo offline) sin duplicar registros existentes.
- Vincula PRs huérfanos a sus tareas correspondientes.
- Personaliza los estados y transiciones permitidas del workflow de tareas (Admin).
- Consulta la auditoría global y descarga un respaldo completo en JSON.
