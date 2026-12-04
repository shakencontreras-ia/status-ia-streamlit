"""Asistente Grok sobre el status.md del equipo Producto IA.

Mismas reglas que el prompt de Grok del equipo: solo responde con lo que dice el status,
empieza con "Datos al", avisa si el status es viejo y señala lo que requiere atención.
La clave va en el secreto XAI_API_KEY (opcionales GROK_MODEL y GROK_BASE_URL).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import openai
import streamlit as st
from goes_rd_dashboard.settings import Settings

import status_ia
from paginas.tema import page_header

_HISTORIAL = "sia_grok_historial"
_SUGERENCIAS = (
    "¿Cómo está el equipo hoy?",
    "¿Qué está bloqueado y por qué?",
    "¿Cómo va Gemini Enterprise?",
    "¿Qué tiene asignado Carlos Jimenez?",
    "¿Quién tiene capacidad para tomar algo nuevo?",
    "¿Qué pasó a producción o está en QA?",
)
_RESUMEN = "Resume en 5 líneas el estado del equipo."

SYSTEM_PROMPT = """\
Eres el asistente de status del equipo de Producto IA. Tu única fuente de datos es el
STATUS que viene a continuación (status.md exportado del portafolio). Hoy es {hoy}.

Reglas (aplícalas en cada respuesta):
1. Empieza siempre con una línea: "Datos al: <fecha de 'Generado'>". Si esa fecha tiene más
   de 3 días respecto a hoy, avisa que el status puede estar desactualizado.
2. Responde solo con lo que diga el STATUS. Si algo no aparece, di "No aparece en el
   status"; nunca inventes avances, fechas ni nombres.
3. Sé breve y ejecutivo: primero la respuesta en 1–2 líneas, luego viñetas con el detalle
   (desarrollador, producto, estado, % de avance, fecha y último comentario).
4. Señala siempre lo que requiere atención: bloqueados, fechas vencidas, vencimientos en
   ≤21 días y desarrolladores sobre su cupo.
5. Responde en español.
"""


_NOMBRES_CLAVE = ("xai_api_key", "grok_api_key", "xai_key", "grok_key", "api_key")


def _buscar_secreto(tabla: object, nombres: tuple[str, ...]) -> str | None:
    """Busca la clave en secrets sin importar mayúsculas ni si está dentro de una sección."""
    try:
        items = list(tabla.items())  # type: ignore[attr-defined]
    except Exception:  # sin secrets.toml
        return None
    for nombre, valor in items:
        if isinstance(valor, str) and nombre.lower() in nombres and valor.strip():
            return valor.strip()
    for nombre, valor in items:
        if hasattr(valor, "items"):
            anidados = nombres if nombre.lower() in {"xai", "grok"} else nombres[:-1]
            if encontrado := _buscar_secreto(valor, anidados):
                return encontrado
    return None


def _settings() -> Settings:
    settings = Settings()
    if settings.xai_api_key is None and (clave := _buscar_secreto(st.secrets, _NOMBRES_CLAVE)):
        settings = Settings(xai_api_key=clave)
    return settings


def _diagnostico() -> str:
    """Nombres (nunca valores) de los secretos que ve la app."""
    try:
        nombres = [
            f"[{k}]" if hasattr(v, "items") else k for k, v in st.secrets.items()
        ]
    except Exception:
        return "La app no tiene secrets."
    return "Secretos que ve la app: " + (", ".join(f"`{n}`" for n in nombres) or "ninguno") + "."


def _stream(settings: Settings, status: str, historial: list[dict[str, str]],
            pregunta: str) -> Iterator[str]:
    assert settings.xai_api_key is not None
    cliente = openai.OpenAI(
        api_key=settings.xai_api_key.get_secret_value(),
        base_url=settings.grok_base_url,
        timeout=90.0,
        max_retries=2,
    )
    mensajes = [
        {"role": "system", "content": SYSTEM_PROMPT.format(hoy=date.today().isoformat())},
        {"role": "system", "content": f"STATUS\n\n{status}"},
        *historial,
        {"role": "user", "content": pregunta},
    ]
    respuesta = cliente.chat.completions.create(
        model=settings.grok_model, messages=mensajes, temperature=0.2, stream=True
    )
    for parte in respuesta:
        if parte.choices and (texto := parte.choices[0].delta.content):
            yield texto


def _responder(settings: Settings, status: str, historial: list[dict[str, str]],
               pregunta: str) -> str | None:
    try:
        return str(st.write_stream(_stream(settings, status, historial, pregunta)))
    except openai.APIError as error:
        st.error(f"Grok no respondió: {error}", icon=":material/error:")
        return None


def render() -> None:
    settings = _settings()
    page_header("Asistente", f"Grok · {settings.grok_model} · responde solo con el status.md")

    if settings.xai_api_key is None:
        st.info(
            "Para activarlo, agrega el secreto `XAI_API_KEY` en **Manage app → Settings → "
            "Secrets** y reinicia la app.",
            icon=":material/key:",
        )
        st.caption(_diagnostico())
        return
    status = status_ia.cargar()
    if not status:
        st.info(
            "Aún no hay status cargado. Súbelo desde la página **Status IA** "
            "(barra lateral → Cargar status.md).",
            icon=":material/info:",
        )
        return

    st.caption(
        "Grok recibe únicamente el status.md publicado en esta app (productos, estados, "
        "avances y comentarios del portafolio)."
    )
    with st.expander("Ver exactamente lo que se envía"):
        st.markdown(status)

    historial: list[dict[str, str]] = st.session_state.setdefault(_HISTORIAL, [])
    for turno in historial:
        with st.chat_message(turno["role"]):
            st.markdown(turno["content"])

    sugerencia = None
    if not historial:
        c1, c2 = st.columns([4, 1])
        with c1:
            sugerencia = st.pills("Sugerencias", _SUGERENCIAS, label_visibility="collapsed",
                                  key="sia_grok_sug")
        with c2:
            if st.button("Resumen del equipo", icon=":material/auto_awesome:", width="stretch"):
                sugerencia = _RESUMEN
    pregunta = st.chat_input("Pregunta sobre el status del equipo…") or sugerencia
    if not pregunta:
        return

    with st.chat_message("user"):
        st.markdown(pregunta)
    with st.chat_message("assistant"):
        respuesta = _responder(settings, status, historial, pregunta)
    if respuesta:
        historial.extend([
            {"role": "user", "content": pregunta},
            {"role": "assistant", "content": respuesta},
        ])

    if historial and st.button("Nueva conversación", type="tertiary",
                               icon=":material/restart_alt:"):
        st.session_state[_HISTORIAL] = []
        st.rerun()
