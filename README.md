# Status IA — tablero Streamlit

Diseño ejecutivo: tema en `.streamlit/config.toml` (tipografía Inter, barra lateral oscura), estilos, componentes (encabezado con semáforo del equipo, tarjetas de indicadores, tarjetas por persona) y plantilla Plotly en `paginas/tema.py`. Páginas **Status IA**, **Roadmap**, **Entregas** y **Equipo** en el menú lateral.

El semáforo del encabezado sale de "Requiere atención": **rojo** si hay fechas vencidas, 2+ bloqueados o 3+ personas sobre su cupo; **ámbar** si hay algún bloqueo, sobrecarga o vencimiento en ≤21 días; **verde** si no hay nada de eso.

Tablero del status del equipo Producto IA. El código vive en un repo **privado**; los datos (`status.md`) se cargan desde la propia app, nunca se suben a GitHub.

## Publicar en streamlit.io (una sola vez)
1. Crea un repo **privado** en GitHub y sube esta carpeta (`app.py`, `requirements.txt`, `.gitignore`, `README.md`).
2. En https://share.streamlit.io → **Create app** → elige el repo, rama `main`, archivo `app.py`.
3. En **Advanced settings → Secrets** pega: `ADMIN_PASSWORD = "tu-contraseña"`.
4. Comparte el enlace `*.streamlit.app` (en *Share* puedes limitarlo a correos concretos).

## Actualizar el status
Portafolio → **⤓ status.md** → en la app, barra lateral **⤒ Cargar status.md** → contraseña → **Publicar**.
Si la app se reinició o se durmió (días sin visitas), vuelve a cargarlo.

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

**2. Desde la app.** En **Status IA** y **Equipo**, expander **Agregar o marcar subtareas** (pide la contraseña del equipo): agregar, marcar como hecha y borrar. Se guardan en `data/subtareas.json` dentro de este repo, en la rama `subtareas-data` (rama aparte para que guardar no reinicie la app), y sobreviven a reinicios y a nuevas cargas del `status.md`.

**Descargas** (barra lateral, sin contraseña): *Descargar status.md actual* trae el archivo cargado con las subtareas de la app escritas en sus bloques `#### Subtareas` (para editarlo y volver a cargarlo sin perder nada; al volver a cargarlo no se duplican), y *Descargar plantilla*.

### Secretos (Streamlit Cloud → Settings → Secrets)
```toml
ADMIN_PASSWORD = "..."          # ya existente: cargar status.md
TEAM_PASSWORD  = "..."          # nuevo: agregar/marcar subtareas (distinta de ADMIN_PASSWORD)
GITHUB_TOKEN   = "github_pat_..." # nuevo: guardar subtareas en el repo
```
- `GITHUB_TOKEN`: token *fine-grained* de GitHub limitado a este repositorio con permiso **Contents: Read and write** (nada más). Si `GITHUB_TOKEN` ya se usa para el tablero de I+D y no tiene ese permiso, usa en su lugar `SUBTAREAS_GITHUB_TOKEN`.
- Opcionales: `SUBTAREAS_REPO` (por defecto `shakencontreras-ia/status-ia-streamlit`), `SUBTAREAS_BRANCH` (`subtareas-data`), `SUBTAREAS_PATH` (`data/subtareas.json`).
- Sin `GITHUB_TOKEN` se ven solo las subtareas del `status.md`; sin `TEAM_PASSWORD` nadie puede agregar. La app avisa en español en ambos casos.

## Local
`pip install -r requirements.txt` · contraseña en `.streamlit/secrets.toml` · `streamlit run app.py`

Para probar las subtareas sin GitHub: `SUBTAREAS_LOCAL=/tmp/subtareas.json TEAM_PASSWORD=equipo streamlit run app.py`. Pruebas: `pip install pytest && pytest tests`.
