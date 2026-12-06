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

## Local
`pip install -r requirements.txt` · contraseña en `.streamlit/secrets.toml` · `streamlit run app.py`
