# Status IA — tablero Streamlit y plataforma PM/EM

Diseño ejecutivo: tema en `.streamlit/config.toml` (tipografía Inter, barra lateral oscura), estilos, componentes (encabezado con semáforo del equipo, tarjetas de indicadores, tarjetas por persona) y plantilla Plotly en `paginas/tema.py`.

Páginas en el menú lateral:
- **Tablero Operativo:** **Status IA**, **Roadmap**, **Entregas** y **Equipo**.
- **Product Management:** **Dashboard Ejecutivo**, **Ficha de Producto** (11 pestañas de trazabilidad: resumen, plan, tareas/subtareas, entregables, PRs, decisiones, alcance, Look & Feel, QA, releases e historial) y **Control, Git y Auditoría** (adaptadores GitHub/GitLab con deduplicación, workflow configurable y bitácora global).

Documentación completa en [`docs/`](docs/): [Auditoría](docs/auditoria_arquitectura.md) · [Arquitectura](docs/arquitectura.md) · [Modelo de datos (Mermaid)](docs/modelo_datos.md) · [Documentación técnica](docs/documentacion_tecnica.md) · [Manual de uso](docs/manual_de_uso.md) · [Reporte de implementación](docs/reporte_implementacion.md).

El semáforo del encabezado sale de "Requiere atención": **rojo** si hay fechas vencidas, 2+ bloqueados o 3+ personas sobre su cupo; **ámbar** si hay algún bloqueo, sobrecarga o vencimiento en ≤21 días; **verde** si no hay nada de eso.

Tablero del status del equipo Producto IA. El código vive en un repo **privado**; los datos (`status.md`) se cargan desde la propia app, nunca se suben a GitHub.

## Publicar en streamlit.io (una sola vez)
1. Crea un repo **privado** en GitHub y sube esta carpeta (`app.py`, `requirements.txt`, `.gitignore`, `README.md`).
2. En https://share.streamlit.io → **Create app** → elige el repo, rama `main`, archivo `app.py`.
3. En **Advanced settings → Secrets** pega: `ADMIN_PASSWORD = "tu-contraseña"`.
4. Comparte el enlace `*.streamlit.app` (en *Share* puedes limitarlo a correos concretos).

## Actualizar el status
Portafolio → **⤓ status.md** → en la app, barra lateral **⤒ Cargar status.md** → **Clave de administrador** → **Publicar**.
Si la app se reinició o se durmió (días sin visitas), vuelve a cargarlo.

## Actualizaciones de los desarrolladores (sin clave de administrador)
Con la **Clave de equipo** (`TEAM_PASSWORD`) cada desarrollador actualiza avance, estado, fechas y último comentario de sus productos desde **Status IA**, **Equipo** o **Ficha de Producto → Resumen** (*Actualizar mis productos*). Se guarda en `data/portafolio_pm.json` (rama `subtareas-data`) como una capa que se superpone al `status.md`: un `status.md` nuevo no la pisa salvo que ese campo haya cambiado en el `status.md`. Detalle y tabla de claves por acción en [`docs/manual_de_uso.md`](docs/manual_de_uso.md#3-claves-desbloqueo-de-edición-y-trazabilidad-quién--cuándo--qué). Las fechas relativas usan la hora de El Salvador.

## Subtareas por producto
Cada producto puede tener subtareas (opcionales). Hay dos formas de crearlas y se muestran juntas, con `hechas/total` y una barra de progreso, en **Status IA → Detalle por desarrollador**, en **Equipo** (detalle por persona y resumen en la tarjeta) únicamente si el producto las tiene.

**1. Desde el `status.md`.** Dentro de la sección de cada desarrollador (`### NOMBRE`), después de su tabla de productos, un bloque opcional:

```markdown
#### Subtareas

- **Grafo Universidades**
  - [x] Carrera de ingeniería
  - [ ] Carrera de ciberseguridad
- **RAG**
  - [ ] Conectar RAG con el grafo
```

El nombre en negrita debe coincidir con el de la tabla (sin importar mayúsculas ni espacios de más); `[x]` = hecha, `[ ]` = pendiente. Si un nombre no existe en la tabla, el panel del desarrollador lo avisa en lugar de fallar. En `ejemplos/` hay un `plantilla_status.md` mínimo, un `ejemplo_con_subtareas.md` y un `ejemplo_sin_subtareas.md` (también se descarga la plantilla desde la barra lateral).

**2. Desde la app.** En **Status IA** y **Equipo**, expander **Agregar o marcar subtareas** (pide la **Clave de equipo**, `TEAM_PASSWORD`): agregar, marcar como hecha y borrar. Se guardan en `data/subtareas.json` dentro de este repo, en la rama `subtareas-data` (rama aparte para que guardar no reinicie la app), y sobreviven a reinicios y a nuevas cargas del `status.md`.

**Descargas** (barra lateral, sin contraseña): *Descargar status.md actual* trae el archivo cargado con las subtareas de la app escritas en sus bloques `#### Subtareas` (para editarlo y volver a cargarlo sin perder nada; al volver a cargarlo no se duplican), y *Descargar plantilla*.

### Secretos (Streamlit Cloud → Settings → Secrets)
```toml
ADMIN_PASSWORD = "..."          # clave de administrador: SOLO publicar status.md, aprobaciones, Producción y workflow
TEAM_PASSWORD  = "..."          # clave de equipo: todo el trabajo de los desarrolladores (avance, estado, fechas, comentario, tareas, PRs, QA...). Si falta, la app avisa; no se usa ADMIN_PASSWORD como respaldo
GITHUB_TOKEN   = "github_pat_..." # ya existente: guardar subtareas y portafolio PM en rama subtareas-data
# Opcionales para sincronización con GitLab:
# GITLAB_TOKEN = "glpat-..."
# GITLAB_URL   = "https://gitlab.com"
```
- `GITHUB_TOKEN`: token *fine-grained* de GitHub limitado a este repositorio con permiso **Contents: Read and write** (si `GITHUB_TOKEN` se usa para otra cosa, usa `SUBTAREAS_GITHUB_TOKEN` o `PM_GITHUB_TOKEN`). Persiste `data/subtareas.json` y `data/portafolio_pm.json` en la rama `subtareas-data`.
- Opcionales: `SUBTAREAS_REPO` / `PM_REPO` (por defecto `shakencontreras-ia/status-ia-streamlit`), `SUBTAREAS_BRANCH` / `PM_BRANCH` (`subtareas-data`), `SUBTAREAS_PATH` (`data/subtareas.json`), `PM_PATH` (`data/portafolio_pm.json`), `GITLAB_TOKEN`, `GITLAB_URL`.
- Sin secretos la app arranca y muestra todas las páginas en modo solo lectura con el `status.md` cargado.

## Local
`pip install -r requirements.txt` · contraseña en `.streamlit/secrets.toml` · `streamlit run app.py`

Para probar edición local sin GitHub: `PM_LOCAL=/tmp/pm.json SUBTAREAS_LOCAL=/tmp/subtareas.json TEAM_PASSWORD=equipo ADMIN_PASSWORD=admin streamlit run app.py`. Pruebas: `pip install pytest && pytest tests`.
