# Manual de Uso — Plataforma Status IA PM/EM

## 1. Navegación general

En la barra lateral izquierda encontrarás dos bloques:
- **Tablero Operativo:** `Status IA` (vista diaria y carga de `status.md`), `Roadmap`, `Entregas` y `Equipo`.
- **Product Management:** `Dashboard Ejecutivo`, `Ficha de Producto` y `Control, Git y Auditoría`.

---

## 2. Carga del `status.md` y migración automática

1. Ve a **Status IA** y abre **Cargar status.md** en la barra lateral.
2. Ingresa la **Clave de administrador** (`ADMIN_PASSWORD`), selecciona tu archivo `.md` y pulsa **Publicar**. Es una tarea solo del administrador: los desarrolladores **no** necesitan esta clave para actualizar sus productos (ver la sección 3).
3. La plataforma conserva **todos los productos, responsables, estados, porcentajes históricos, fechas, comentarios y bloques `#### Subtareas`** tal como existen, asignando automáticamente identificadores únicos (`PROD-0001`, `PROD-0002`, ...) sin inventar información histórica (los campos vacíos muestran `Pendiente de completar`).

### 2.1 Bloque opcional «Qué estamos haciendo, por área» en `status.md`

De forma opcional, el `status.md` puede incluir una sección `## Qué estamos haciendo, por área` para mostrar en la vista principal de **Status IA** una cuadrícula de tarjetas por área con sus iniciativas y conteos automáticos (`N iniciativas · N activas · N cerradas`). Si un `status.md` no incluye este bloque, la página se muestra exactamente igual que siempre.

Formato (una subsección `### <Área>` por área y una viñeta `- <Iniciativa> · <Estado>` por iniciativa; consulta `ejemplos/plantilla_status.md` para un ejemplo completo):

```markdown
## Qué estamos haciendo, por área

### Aprendizaje y alfabetización
- Sumo y Leo — Lectoescritura · Activa
- Fonema — App de Alfabetización · En desarrollo
- Evaluación e2e · Pausada
- Evaluación Adaptativa de Matemática · Cerrada
```

Estados reconocidos y cómo cuentan en el subtítulo de cada tarjeta:

| Estado | Color del punto | Cuenta como |
|---|---|---|
| `Activa` | Azul oscuro (`#2563eb`) | Activa |
| `En desarrollo` | Turquesa (`#0891b2`) | Activa |
| `En riesgo` | Naranja (`#f59e0b`) | En riesgo (ni activa ni cerrada) |
| `Pausada` | Gris medio (`#64748b`) | Pausada (ni activa ni cerrada) |
| `Cerrada` | Gris claro (`#cbd5e1`) | Cerrada |

---

## 3. Claves, desbloqueo de edición y trazabilidad (`quién / cuándo / qué`)

Hay **dos claves distintas** y cada pantalla dice cuál pide:

- **Clave de equipo** (`TEAM_PASSWORD`): para los desarrolladores. Cubre todo el trabajo habitual.
- **Clave de administrador** (`ADMIN_PASSWORD`): solo para publicar un `status.md` completo, aprobaciones, pasar a Producción y configurar el workflow. **Nunca** se usa como respaldo de la clave de equipo.

Por seguridad la aplicación es **de solo lectura** hasta desbloquear la sesión:
1. Abre **Sesión PM (Solo lectura)** en la barra lateral, o usa el formulario de desbloqueo que aparece dentro de cada formulario de edición.
2. Escribe **tu nombre completo** (obligatorio: queda registrado en el historial `AUD-xxxx`).
3. Elige el nivel y escribe la clave que se indica en el campo:
   - **Equipo (desarrolladores) · Clave de equipo:** crear y actualizar tareas, subtareas, criterios verificables, evidencias, comentarios, entregas en revisión, PRs, borradores de decisiones, solicitudes de cambio de alcance, cambios UX/UI, pruebas QA y releases no productivos, **y actualizar avance, estado, fechas y último comentario de tus productos**.
   - **Administrador · Clave de administrador:** además de lo anterior, aprobar o rechazar entregables, decisiones, cambios de alcance y cambios UX/UI, marcar productos como entregados, desplegar a Producción, configurar el workflow y publicar el `status.md`.

Si falta el secreto `TEAM_PASSWORD` en Streamlit Secrets, la app muestra un aviso para el administrador («Falta el secreto TEAM_PASSWORD…») y los formularios de desarrollo quedan en solo lectura: **no** se ofrece la clave de administrador como alternativa.

### 3.1 Qué clave pide cada acción

| Acción | Dónde | Clave que se pide |
|---|---|---|
| Ver tableros, fichas, auditoría y descargas | Todas las páginas | Ninguna |
| Actualizar **avance, estado, fechas (inicio, fin, pruebas) y último comentario** de un producto asignado | Status IA y Equipo (*Actualizar mis productos*), Ficha de Producto → Resumen | **Clave de equipo** |
| Agregar, marcar o borrar subtareas del `status.md`/app | Status IA y Equipo (*Agregar o marcar subtareas*) | **Clave de equipo** |
| Crear/editar tareas, subtareas PM, criterios, evidencias, comentarios y dependencias | Ficha → Tareas y subtareas | **Clave de equipo** |
| Completar ficha general (descripción, objetivo, repositorios, alcance base) | Ficha → Resumen | **Clave de equipo** |
| Registrar entregables y enviarlos **a revisión** | Ficha → Entregables | **Clave de equipo** |
| Registrar/vincular PRs, sincronizar o importar desde GitHub/GitLab | Ficha → Pull Requests; Control, Git y Auditoría | **Clave de equipo** |
| Registrar borradores de decisión y solicitudes de cambio de alcance | Ficha → Decisiones / Cambios de alcance | **Clave de equipo** |
| Registrar cambios UX/UI y diseño original | Ficha → Look & Feel | **Clave de equipo** |
| Crear pruebas QA y cambiar su estado | Ficha → QA y Testing | **Clave de equipo** |
| Registrar o actualizar releases en Desarrollo y QA / Staging | Ficha → Releases | **Clave de equipo** |
| **Aprobar o rechazar** entregables, decisiones, cambios de alcance y cambios UX/UI | Ficha (botones de aprobación) | **Clave de administrador** |
| **Marcar producto entregado** / pasar un producto a estado **Producción** | Ficha → Resumen | **Clave de administrador** |
| **Desplegar a Producción** (release en Producción con estado Desplegado) | Ficha → Releases | **Clave de administrador** |
| **Configurar el workflow** de estados y transiciones de tareas | Control, Git y Auditoría | **Clave de administrador** |
| **Publicar un `status.md` completo** | Status IA → *Cargar status.md* | **Clave de administrador** |

Toda acción de la tabla (con cualquiera de las dos claves) queda en la auditoría con el **nombre** que escribiste al desbloquear, el nivel (`Equipo`/`Admin`), la fecha y el detalle.

### 3.2 Actualizar avance, estado, fechas y comentario (sin clave de administrador)

1. En **Status IA → Detalle por desarrolladores** (o en **Equipo**, o en **Ficha de Producto → Resumen**) abre **Actualizar mis productos**.
2. Si no hay sesión, escribe tu nombre y la **Clave de equipo** en el mismo formulario.
3. Elige tu nombre y tu producto (la lista se posiciona en ti si tu nombre coincide), ajusta **Estado**, **Avance**, **Inicio/Fin**, **Pruebas** y escribe el **Último comentario** (se guarda como `AAAA-MM-DD: texto` con la fecha de hoy; vacío = conserva el actual) y pulsa **Guardar actualización**.
4. El cambio se guarda en el almacén durable (`actualizaciones_dev` en `data/portafolio_pm.json`) y se **superpone** al `status.md` cargado en todas las páginas (Status IA, Equipo, Entregas, Dashboard y Ficha). Pasar a **Producción** no está disponible con la clave de equipo.

**Regla de precedencia (qué gana) frente a un `status.md` nuevo**, por campo y por asignación (producto + desarrollador):

| Situación | Gana |
|---|---|
| El administrador publica un `status.md` donde el campo **sigue igual** que cuando el desarrollador actualizó | La **actualización del desarrollador** (no se pierde) |
| El nuevo `status.md` trae un valor **distinto** para ese campo | El **`status.md`**: la actualización queda superada, se elimina y se registra `STATUS_MD_PREVALECE` en la auditoría |
| El desarrollador devuelve el campo al valor del `status.md` | El `status.md` (se borra la actualización) |

Los indicadores agregados del encabezado de Status IA (resumen, «Requiere atención», tabla de capacidad) vienen del `status.md` publicado y solo cambian al publicar uno nuevo; las filas por producto sí reflejan las actualizaciones del equipo.

### 3.3 Fechas relativas

«Actualizado hoy/ayer», vencimientos y retrasos se calculan con la hora de **El Salvador** (`America/El_Salvador`, UTC-6), no con UTC.

---

## 4. Uso del Dashboard Ejecutivo

- Utiliza los filtros laterales (**Producto**, **Desarrollador**, **Responsable**, **Estado**, **Prioridad de tareas** y **Rango de fechas**) para acotar la vista.
- Revisa los indicadores superiores: productos activos, tareas por estado, subtareas pendientes, entregables aprobados/pendientes, PRs abiertos/por revisar, decisiones pendientes, cambios de alcance, cambios UX/UI, bloqueos y retrasos.
- Inspecciona el gráfico **Avance planificado vs real** y las alertas automáticas de **PRs sin tarea relacionada** y **Tareas de desarrollo sin PR asociado**.
- Al final de la página, selecciona cualquier producto y pulsa **Abrir Ficha de Producto** para navegar directamente a su detalle.

---

## 5. Uso de la Ficha Individual de Producto (11 pestañas)

Cada producto (`PROD-xxxx`) cuenta con:
1. **Resumen:** información general, repositorios, equipo y asignaciones desde `status.md`, compuerta de validación de entregables obligatorios y botón *Marcar producto entregado* (clave de administrador) y el formulario *Actualizar mi avance* (clave de equipo).
2. **Plan de trabajo:** fechas reales, Gantt de tareas operativas, dependencias y comparativa alcance original vs actual.
3. **Tareas y subtareas:** gestión de `TASK-xxxx` y `SUB-xxxx`, transiciones controladas de estado, criterios de aceptación verificables (que calculan automáticamente el % de avance), evidencias y subtareas heredadas de `status.md`.
4. **Entregables:** gestión de `DEL-xxxx` con evidencia obligatoria y aprobación con la clave de administrador.
5. **Pull Requests:** consulta filtrada por estado, alertas de trazabilidad y registro/vinculación de `PR-xxxx`.
6. **Decisiones:** registro `DEC-xxxx` con contexto, alternativas, impacto, aprobación con la clave de administrador e historial inalterable.
7. **Cambios de alcance:** solicitudes `SCP-xxxx` con análisis de impacto; el alcance aprobado del producto solo se versiona cuando el administrador marca **Aprobar**.
8. **Look & Feel:** línea base de diseño y registro `UX-xxxx` con versión, justificación y evidencia antes/después.
9. **QA y Testing:** pruebas `QA-xxxx` enlazadas a tareas, entregables y PRs.
10. **Releases:** control de versiones `REL-xxxx` por ambiente; Producción exige entregables obligatorios aprobados.
11. **Historial:** bitácora completa (`AUD-xxxx`) de quién modificó qué y cuándo en ese producto.

---

## 6. Control, GitHub/GitLab y Respaldo

En **Control, Git y Auditoría**:
- Sincroniza PRs/MRs desde **GitHub** o **GitLab** (o importa arreglos JSON en modo offline) sin duplicar registros existentes.
- Vincula PRs huérfanos a sus tareas correspondientes.
- Personaliza los estados y transiciones permitidas del workflow de tareas (clave de administrador).
- Consulta la auditoría global y descarga un respaldo completo en JSON.
