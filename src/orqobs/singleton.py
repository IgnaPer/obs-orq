"""Guarda de instancia única del dashboard (Windows): un mutex con nombre.

Si ya hay un dashboard abierto, la instancia nueva no crea ventana (ni toca la carpeta de datos de WebView2):
busca la ventana existente (título + AppUserModelID propios), la trae al frente con el mecanismo de foco que
ya tenemos y termina. ``--tui`` y ``--once`` no usan esta guarda.
"""
from __future__ import annotations

import sys
from typing import Any

MUTEX_NAME = r"Local\ObsOrq.Dashboard"
WINDOW_TITLE = "Obs.Orq"
ERROR_ALREADY_EXISTS = 183


class Guard:
    """Mantiene el mutex mientras el proceso viva (se libera al cerrar el handle o al terminar el proceso)."""

    def __init__(self, handle: Any) -> None:
        self.handle = handle

    def release(self) -> None:
        if self.handle and sys.platform == "win32":
            import ctypes
            k = ctypes.WinDLL("kernel32")
            k.CloseHandle.argtypes = [ctypes.c_void_p]
            k.CloseHandle(self.handle)
        self.handle = None


def acquire(name: str = MUTEX_NAME) -> Guard | None:
    """Guard si esta es la primera instancia; None si ya existe otra. Fuera de Windows no hay guarda."""
    if sys.platform != "win32":
        return Guard(None)
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k.CreateMutexW(None, False, name)
    already = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
    if not handle:
        return Guard(None)           # no se pudo crear: no se bloquea el arranque
    if already:
        k.CloseHandle(handle)
        return None
    return Guard(handle)


def _window_aumid(hwnd: int) -> str | None:
    """AppUserModelID de una ventana (propiedad System.AppUserModel.ID)."""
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

    iid = guid(0x886D8EEB, 0x8CF2, 0x4446, 0x8D, 0x02, 0xCD, 0xBA, 0x1D, 0xBD, 0xCF, 0x99)
    fmt = guid(0x9F4C2855, 0x9F79, 0x4B39, 0xA8, 0xD0, 0xE1, 0xD4, 0x2D, 0xE1, 0xD5, 0xF3)
    shell32 = ctypes.windll.shell32
    shell32.SHGetPropertyStoreForWindow.argtypes = [ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
    store = ctypes.c_void_p()
    if shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(iid), ctypes.byref(store)) != 0:
        return None
    vtbl = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    get_value = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(KEY), ctypes.POINTER(PV))(vtbl[5])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
    pv = PV()
    out = None
    if get_value(store, ctypes.byref(KEY(fmt, 5)), ctypes.byref(pv)) == 0 and pv.vt == 31 and pv.p:
        out = ctypes.wstring_at(pv.p)
        ctypes.windll.ole32.CoTaskMemFree(ctypes.c_void_p(pv.p))
    release(store)
    return out


def find_existing_window(app_id: str, title: str = WINDOW_TITLE) -> int | None:
    """Ventana con ese título y nuestro AppUserModelID (para no confundirla con otra que se llame igual)."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _lparam):
        n = u.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == title and _window_aumid(hwnd) == app_id:
                found.append(hwnd)
        return True

    u.EnumWindows(cb, 0)
    return found[0] if found else None


def activate_existing(app_id: str) -> bool:
    """Trae al frente la ventana del dashboard que ya está abierto (mismo mecanismo que el foco de sesiones)."""
    if sys.platform != "win32":
        return False
    from .focus import Win32, bring_to_front
    hwnd = find_existing_window(app_id)
    if not hwnd:
        return False
    try:
        return bring_to_front(Win32(), hwnd)
    except Exception:
        return False
