# Status IA — tablero Streamlit

Tablero del status del equipo Producto IA. El código vive en un repo **privado**; los datos (`status.md`) se cargan desde la propia app, nunca se suben a GitHub.

## Publicar en streamlit.io (una sola vez)
1. Crea un repo **privado** en GitHub y sube esta carpeta (`app.py`, `requirements.txt`, `.gitignore`, `README.md`).
2. En https://share.streamlit.io → **Create app** → elige el repo, rama `main`, archivo `app.py`.
3. En **Advanced settings → Secrets** pega: `ADMIN_PASSWORD = "tu-contraseña"`.
4. Comparte el enlace `*.streamlit.app` (en *Share* puedes limitarlo a correos concretos).

## Actualizar el status
Portafolio → **⤓ status.md** → en la app, barra lateral **⤒ Cargar status.md** → contraseña → **Publicar**.
Si la app se reinició o se durmió (días sin visitas), vuelve a cargarlo.

## Grok
Grok no puede abrir la app: en la pestaña **🤖 Para Grok** descarga o copia el status.md y adjúntalo/pégalo en tu Project de Grok.

## Local
`pip install -r requirements.txt` · contraseña en `.streamlit/secrets.toml` · `streamlit run app.py`
