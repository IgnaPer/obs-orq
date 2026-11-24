"""Dashboard de escritorio (pywebview). Sin servidor HTTP ni puerto: la página se pasa como cadena
y habla con Python por el js_api (ver bridge.py). Sin red: las fuentes van empaquetadas en web/fonts/."""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

from . import singleton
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
    guard = singleton.acquire()           # una sola ventana: antes de tocar WebView2 o su carpeta de datos
    if guard is None:
        singleton.activate_existing(APP_ID)
        return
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
        _set_taskbar_identity(window)

    window.events.shown += shown
    # el ícono se pasa a start(): el backend WinForms lo fija al crear el formulario, antes de mostrarlo, y así la
    # barra de tareas toma la luna desde el principio (set posterior no siempre refresca el botón)
    webview.start(icon=str(ICON) if ICON.is_file() else None)


def _own_window() -> int:
    """HWND de la ventana de este proceso (se busca por pid y título; no se toca window.native desde otro hilo,
    porque asignar propiedades WinForms desde el hilo del evento 'shown' puede bloquear la UI)."""
    import ctypes
    from ctypes import wintypes
    import os
    u = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lparam):
        pid = wintypes.DWORD(0)
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid() and u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == "Obs.Orq":
                found.append(hwnd)
        return True

    u.EnumWindows(cb, 0)
    return found[0] if found else 0


def _set_taskbar_identity(window) -> None:
    """Propiedades de la ventana para la barra de tareas: AppUserModelID propio e ícono de relanzamiento.

    Sin esto Windows usa el ícono del ejecutable (pythonw) para el botón. Si algo falla queda el comportamiento
    por defecto. Solo se escriben propiedades de NUESTRA ventana (no se envía nada a otras).
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

        class KEY(ctypes.Structure):
            _fields_ = [("g", GUID), ("pid", wintypes.DWORD)]

        class PV(ctypes.Structure):
            _fields_ = [("vt", ctypes.c_ushort), ("pad", ctypes.c_ubyte * 6), ("p", ctypes.c_void_p), ("q", ctypes.c_void_p)]

        def guid(a, b, c, *d):
            return GUID(a, b, c, (ctypes.c_ubyte * 8)(*d))

        iid = guid(0x886D8EEB, 0x8CF2, 0x4446, 0x8D, 0x02, 0xCD, 0xBA, 0x1D, 0xBD, 0xCF, 0x99)   # IPropertyStore
        fmt = guid(0x9F4C2855, 0x9F79, 0x4B39, 0xA8, 0xD0, 0xE1, 0xD4, 0x2D, 0xE1, 0xD5, 0xF3)   # AppUserModel
        hwnd = _own_window()
        if not hwnd:
            return
        store = ctypes.c_void_p()
        shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
        ole32.CoTaskMemAlloc.restype = ctypes.c_void_p
        ole32.CoTaskMemAlloc.argtypes = [ctypes.c_size_t]
        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        shell32.SHGetPropertyStoreForWindow.argtypes = [ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
        if shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(iid), ctypes.byref(store)) != 0:
            return
        vtbl = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        set_value = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(KEY), ctypes.POINTER(PV))(vtbl[6])
        commit = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtbl[7])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
        exe = Path(sys.executable)
        pyw = exe.with_name("pythonw.exe") if exe.with_name("pythonw.exe").is_file() else exe
        props = {
            2: f'"{sys.executable}"' if FROZEN else f'"{pyw}" -m orqobs',   # RelaunchCommand
            3: f"{ICON},0",                  # RelaunchIconResource
            4: "Obs.Orq",                    # RelaunchDisplayNameResource
            5: APP_ID,                       # ID
        }
        if not ICON.is_file():
            props.pop(3)
            props.pop(2)
            props.pop(4)
        for pid, text in props.items():
            raw = (text + chr(0)).encode("utf-16-le")
            buf = ole32.CoTaskMemAlloc(len(raw))
            if not buf:
                continue
            ctypes.memmove(buf, raw, len(raw))
            pv = PV()
            pv.vt = 31                      # VT_LPWSTR
            pv.p = buf
            set_value(store, ctypes.byref(KEY(fmt, pid)), ctypes.byref(pv))
            ole32.CoTaskMemFree(buf)
        commit(store)
        release(store)
    except Exception:
        pass
