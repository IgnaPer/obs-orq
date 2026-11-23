"""Dashboard de escritorio (pywebview). Sin servidor HTTP ni puerto: la página se pasa como cadena
y habla con Python por el js_api (ver bridge.py). Sin red: las fuentes van empaquetadas en web/fonts/."""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

from .bridge import Api
from .config import Config, config_dir
from .prefs import Prefs

WEB = Path(__file__).resolve().parent / "web"
ICON = Path(__file__).resolve().parent.parent.parent / "assets" / "orqobs.ico"

FONTS = [  # (familia, peso, archivo)
    ("Inter", 400, "inter-latin-400-normal.woff2"),
    ("Inter", 500, "inter-latin-500-normal.woff2"),
    ("Inter", 600, "inter-latin-600-normal.woff2"),
    ("IBM Plex Mono", 400, "ibm-plex-mono-latin-400-normal.woff2"),
    ("IBM Plex Mono", 500, "ibm-plex-mono-latin-500-normal.woff2"),
]


def fonts_css() -> str:
    """@font-face con las fuentes empaquetadas embebidas (data:); si falta alguna, rige la pila de respaldo."""
    out = []
    for family, weight, name in FONTS:
        try:
            data = base64.b64encode((WEB / "fonts" / name).read_bytes()).decode("ascii")
        except OSError:
            continue
        out.append(f'@font-face{{font-family:"{family}";font-weight:{weight};font-style:normal;font-display:swap;'
                   f'src:url(data:font/woff2;base64,{data}) format("woff2")}}')
    return "\n".join(out)


def build_html() -> str:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    css = fonts_css() + "\n" + (WEB / "app.css").read_text(encoding="utf-8")
    i18n = json.loads((WEB / "i18n.json").read_text(encoding="utf-8"))
    js = (WEB / "app.js").read_text(encoding="utf-8")
    # json.dumps con "</" escapado para que el JSON no pueda cerrar la etiqueta <script>
    i18n_js = "window.__I18N = " + json.dumps(i18n, ensure_ascii=False).replace("</", "<\\/") + ";"
    return html.replace("/*APP_CSS*/", css).replace("/*I18N*/", i18n_js).replace("/*APP_JS*/", js)


APP_ID = "ObsOrq.Dashboard"   # AppUserModelID: la barra de tareas agrupa por esto y no por pythonw
DEFAULT_SIZE = (1440, 900)    # px lógicos
MIN_SIZE = (1000, 640)


def prepare_process() -> None:
    """Antes de crear la ventana (Windows): DPI per-monitor v2 y AppUserModelID propio.

    Sin DPI per-monitor v2 el proceso queda system-aware y WebView2 se maqueta a 1x dentro de un área que se
    dibuja a 1,5x (a 150 %). El AppUserModelID evita que la barra de tareas agrupe la ventana con Python.
    """
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass


def initial_geometry() -> tuple[int, int, int | None, int | None]:
    """Tamaño inicial en px lógicos que entra en el área de trabajo del monitor principal, y su posición centrada."""
    w, h = DEFAULT_SIZE
    if sys.platform != "win32":
        return w, h, None, None
    try:
        import ctypes
        from ctypes import wintypes
        rc = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)   # SPI_GETWORKAREA (físico)
        scale = max(1.0, ctypes.windll.user32.GetDpiForSystem() / 96.0)
        ww, wh = (rc.right - rc.left) / scale, (rc.bottom - rc.top) / scale
        w = int(min(w, ww * 0.9))
        h = int(min(h, wh * 0.94))
        w, h = max(w, 640), max(h, 480)
        x = int(rc.left / scale + (ww - w) / 2)
        y = int(rc.top / scale + (wh - h) / 2)
        return w, h, x, y
    except Exception:
        return w, h, None, None


def run_gui(adapters: list, config: Config, config_path: str | None = None) -> None:
    prepare_process()
    import webview

    directory = config_dir(config_path)
    prefs = Prefs(directory, privacy=config.privacy_mode, closed=config.show_closed)
    holder: dict = {}

    def on_pin(value: bool) -> None:
        w = holder.get("window")
        if w is not None:
            w.on_top = value

    api = Api(adapters, config, prefs, directory, on_pin=on_pin)
    w, h, x, y = initial_geometry()
    window = webview.create_window(
        "Obs.Orq", html=build_html(), js_api=api, width=w, height=h, x=x, y=y, min_size=MIN_SIZE,
        resizable=True, background_color="#0b0c0f", on_top=bool(prefs.values["pin"]),
    )
    holder["window"] = window

    def shown() -> None:
        _set_icon(window)

    window.events.shown += shown
    webview.start()


def _set_icon(window) -> None:
    """Ícono de la ventana (Windows/WinForms). Si algo falla, queda el ícono por defecto."""
    try:
        if sys.platform == "win32" and ICON.is_file():
            from System.Drawing import Icon  # type: ignore[import-not-found]
            window.native.Icon = Icon(str(ICON))
    except Exception:
        pass
