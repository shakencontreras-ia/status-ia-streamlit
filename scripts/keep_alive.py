#!/usr/bin/env python3
"""Mantiene despierta la app en Streamlit Community Cloud usando Chromium headless.

Abre la URL en un navegador real (Playwright), detecta si aparece la pantalla de
hibernación ("Yes, get this app back up!"), hace clic para despertarla y espera
a que el contenido de Streamlit cargue dentro del iframe (/~/+/).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import Frame, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

DEFAULT_URL = "https://status-ia.streamlit.app/"
WAKE_BUTTON_RE = re.compile(r"yes,\s*get this app back up", re.IGNORECASE)
APP_READY_SELECTORS = (
    '[data-testid="stAppViewContainer"]',
    '[data-testid="stMain"]',
    '[data-testid="stApp"]',
)


def _find_wake_button(page: Page):
    """Devuelve el locator del botón de despertar si es visible en la página o en algún frame."""
    candidates = [
        page.locator('button[data-testid="wakeup-button-viewer"]'),
        page.get_by_role("button", name=WAKE_BUTTON_RE),
    ]
    for loc in candidates:
        try:
            if loc.first.is_visible(timeout=500):
                return loc.first
        except PlaywrightTimeoutError:
            pass

    for frame in page.frames:
        for loc in (
            frame.locator('button[data-testid="wakeup-button-viewer"]'),
            frame.get_by_role("button", name=WAKE_BUTTON_RE),
        ):
            try:
                if loc.first.is_visible(timeout=300):
                    return loc.first
            except PlaywrightTimeoutError:
                pass
    return None


def _find_streamlit_frame(page: Page) -> Frame | None:
    """Busca el iframe donde Streamlit Community Cloud monta la app (/~/+/)."""
    for frame in page.frames:
        if "/~/+/" in (frame.url or ""):
            return frame
    iframe_el = page.locator('iframe[title="streamlitApp"], iframe[src*="/~/+/"]').first
    try:
        if iframe_el.count() > 0:
            handle = iframe_el.element_handle(timeout=1000)
            if handle:
                return handle.content_frame()
    except PlaywrightTimeoutError:
        pass
    return None


def _is_streamlit_ready(target: Page | Frame) -> bool:
    """Comprueba que el contenedor principal de Streamlit esté visible y con contenido."""
    for selector in APP_READY_SELECTORS:
        try:
            loc = target.locator(selector).first
            if loc.is_visible(timeout=500):
                text = (loc.inner_text(timeout=1000) or "").strip()
                if len(text) > 20:
                    return True
        except Exception:
            continue
    return False


def keep_alive(url: str, timeout_s: int = 180, screenshot_path: str | None = None) -> int:
    print(f"[keep-alive] Abriendo {url} (timeout={timeout_s}s)...")
    woke_up = False
    deadline = time.monotonic() + timeout_s

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)

            while time.monotonic() < deadline:
                # 1. Revisar si la app está dormida y requiere clic en el botón de despertar.
                if not woke_up:
                    wake_btn = _find_wake_button(page)
                    if wake_btn is not None:
                        print("[keep-alive] App dormida detectada. Haciendo clic en 'Yes, get this app back up!'...")
                        wake_btn.click()
                        woke_up = True
                        time.sleep(3)
                        continue

                # 2. Revisar si la app ya cargó dentro del iframe (/~/+/) o directamente en la página.
                st_frame = _find_streamlit_frame(page)
                if st_frame is not None and _is_streamlit_ready(st_frame):
                    # Mantener la sesión activa unos segundos para asegurar actividad registrada.
                    time.sleep(5)
                    estado = "despertada y cargada" if woke_up else "ya despierta y cargada"
                    print(f"[keep-alive] OK: app {estado} (iframe: {st_frame.url}).")
                    if screenshot_path:
                        Path(screenshot_path).parent.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=screenshot_path, full_page=False)
                        print(f"[keep-alive] Captura guardada en {screenshot_path}")
                    return 0

                if _is_streamlit_ready(page):
                    time.sleep(5)
                    estado = "despertada y cargada" if woke_up else "ya despierta y cargada"
                    print(f"[keep-alive] OK: app {estado}.")
                    if screenshot_path:
                        Path(screenshot_path).parent.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=screenshot_path, full_page=False)
                        print(f"[keep-alive] Captura guardada en {screenshot_path}")
                    return 0

                time.sleep(2)

            print(f"[keep-alive] ERROR: tiempo agotado ({timeout_s}s) esperando a que la app cargara.", file=sys.stderr)
            if screenshot_path:
                Path(screenshot_path).parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=screenshot_path, full_page=False)
                print(f"[keep-alive] Captura de diagnóstico guardada en {screenshot_path}", file=sys.stderr)
            return 1
        finally:
            context.close()
            browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Keep-alive headless para Streamlit Community Cloud.")
    parser.add_argument(
        "--url",
        default=os.environ.get("STREAMLIT_APP_URL", DEFAULT_URL),
        help=f"URL de la app Streamlit (por defecto: {DEFAULT_URL})",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=int(os.environ.get("KEEP_ALIVE_TIMEOUT", "180")),
        help="Tiempo máximo en segundos esperando a que la app despierte y cargue (por defecto: 180)",
    )
    parser.add_argument(
        "--screenshot",
        default=os.environ.get("KEEP_ALIVE_SCREENSHOT"),
        help="Ruta opcional para guardar una captura PNG del estado final",
    )
    args = parser.parse_args()
    return keep_alive(url=args.url, timeout_s=args.timeout, screenshot_path=args.screenshot)


if __name__ == "__main__":
    raise SystemExit(main())
