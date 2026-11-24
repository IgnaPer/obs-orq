"""Traer al frente la ventana de una sesión (solo Windows).

Única acción permitida de la app (ver CLAUDE.md, regla 2): no se escribe, no se envían teclas ni
mensajes de entrada a ninguna ventana. Se ejecuta como proceso auxiliar sin consola propia:

    python -m orqobs.focus <pid> [--dry-run]

Imprime una línea JSON {ok, hwnd, cls, via, visible, error}; código de salida 0 si ok, 1 si no.
Las llamadas Win32 pasan por un objeto ``api`` inyectable para poder testear sin ventanas reales.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

GW_OWNER = 4
GA_ROOTOWNER = 3
SW_RESTORE = 9
DETACHED_PROCESS = 0x00000008


class Win32:
    """Envoltorio mínimo de user32/kernel32 con ctypes (solo se construye en Windows)."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self.ct = ctypes
        self.wt = wintypes
        self.u = ctypes.WinDLL("user32", use_last_error=True)
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        vp = ctypes.c_void_p
        self.k.GetConsoleWindow.restype = vp
        self.k.AttachConsole.argtypes = [wintypes.DWORD]
        self.k.AttachConsole.restype = wintypes.BOOL
        self.k.FreeConsole.restype = wintypes.BOOL
        self.k.GetCurrentThreadId.restype = wintypes.DWORD
        for name, args, res in [
            ("GetWindow", [vp, wintypes.UINT], vp),
            ("GetAncestor", [vp, wintypes.UINT], vp),
            ("GetForegroundWindow", [], vp),
            ("IsWindowVisible", [vp], wintypes.BOOL),
            ("IsIconic", [vp], wintypes.BOOL),
            ("ShowWindow", [vp, ctypes.c_int], wintypes.BOOL),
            ("SetForegroundWindow", [vp], wintypes.BOOL),
            ("BringWindowToTop", [vp], wintypes.BOOL),
            ("SwitchToThisWindow", [vp, wintypes.BOOL], None),
            ("GetWindowThreadProcessId", [vp, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            ("AttachThreadInput", [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL], wintypes.BOOL),
            ("GetClassNameW", [vp, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
        ]:
            fn = getattr(self.u, name)
            fn.argtypes = args
            fn.restype = res

    # consola
    def attach_console(self, pid: int) -> bool:
        return bool(self.k.AttachConsole(pid))

    def get_console_window(self) -> int:
        return self.k.GetConsoleWindow() or 0

    def free_console(self) -> None:
        self.k.FreeConsole()

    # ventanas
    def get_window(self, hwnd: int, cmd: int) -> int:
        return self.u.GetWindow(hwnd, cmd) or 0

    def get_ancestor(self, hwnd: int, flags: int) -> int:
        return self.u.GetAncestor(hwnd, flags) or 0

    def is_visible(self, hwnd: int) -> bool:
        return bool(self.u.IsWindowVisible(hwnd))

    def is_iconic(self, hwnd: int) -> bool:
        return bool(self.u.IsIconic(hwnd))

    def class_name(self, hwnd: int) -> str:
        buf = self.ct.create_unicode_buffer(256)
        self.u.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def window_pid(self, hwnd: int) -> int:
        pid = self.wt.DWORD(0)
        self.u.GetWindowThreadProcessId(hwnd, self.ct.byref(pid))
        return int(pid.value)

    def window_thread(self, hwnd: int) -> int:
        return int(self.u.GetWindowThreadProcessId(hwnd, None))

    def enum_windows(self) -> list[int]:
        found: list[int] = []
        proto = self.ct.WINFUNCTYPE(self.wt.BOOL, self.ct.c_void_p, self.ct.c_void_p)

        def cb(hwnd, _lparam):
            found.append(hwnd or 0)
            return True

        self.u.EnumWindows.argtypes = [proto, self.ct.c_void_p]
        self.u.EnumWindows(proto(cb), None)
        return found

    def get_foreground_window(self) -> int:
        return self.u.GetForegroundWindow() or 0

    def current_thread_id(self) -> int:
        return int(self.k.GetCurrentThreadId())

    # primer plano
    def show_window(self, hwnd: int, cmd: int) -> None:
        self.u.ShowWindow(hwnd, cmd)

    def set_foreground(self, hwnd: int) -> bool:
        return bool(self.u.SetForegroundWindow(hwnd))

    def bring_to_top(self, hwnd: int) -> None:
        self.u.BringWindowToTop(hwnd)

    def attach_thread_input(self, a: int, b: int, attach: bool) -> bool:
        return bool(self.u.AttachThreadInput(a, b, attach))

    def switch_to_this_window(self, hwnd: int, alt_tab: bool) -> None:
        self.u.SwitchToThisWindow(hwnd, alt_tab)

    # procesos
    def own_console_window(self) -> int:
        return self.get_console_window()

    @staticmethod
    def ancestor_pids(pid: int) -> list[int]:
        import psutil

        out = [pid]
        try:
            for p in psutil.Process(pid).parents():
                out.append(p.pid)
        except psutil.Error:
            pass
        return out


def _result(ok: bool = False, hwnd: int = 0, cls: str = "", via: str = "", visible: bool = False,
            error: str = "") -> dict[str, Any]:
    return {"ok": ok, "hwnd": hwnd, "cls": cls, "via": via, "visible": visible, "error": error}


def _via_console(api, pid: int) -> int:
    """AttachConsole -> GetConsoleWindow -> FreeConsole inmediato. 0 si no se pudo."""
    if not api.attach_console(pid):
        # El lanzador de python.exe del venv puede dejarle una consola propia a este proceso: AttachConsole
        # falla con acceso denegado mientras tenga una. Se suelta la propia (no afecta a nadie más) y se reintenta.
        api.free_console()
        if not api.attach_console(pid):
            return 0
    try:
        hwnd = api.get_console_window()
    finally:
        api.free_console()
    return hwnd or 0


def _via_ancestors(api, pid: int) -> int:
    pids = list(api.ancestor_pids(pid))
    windows = [h for h in api.enum_windows()
               if h and api.is_visible(h) and api.class_name(h) != "PseudoConsoleWindow"]
    by_pid: dict[int, int] = {}
    for h in windows:
        by_pid.setdefault(api.window_pid(h), h)
    for p in pids:
        if p in by_pid:
            return by_pid[p]
    return 0


def resolve(api, pid: int) -> dict[str, Any]:
    hwnd = _via_console(api, pid)
    if hwnd:
        # ConPTY devuelve una pseudoventana (oculta o no): la ventana real es su dueña
        if not api.is_visible(hwnd) or api.class_name(hwnd) == "PseudoConsoleWindow":
            hwnd = api.get_window(hwnd, GW_OWNER) or api.get_ancestor(hwnd, GA_ROOTOWNER) or hwnd
        if api.is_visible(hwnd) and api.class_name(hwnd) != "PseudoConsoleWindow":
            return _result(True, hwnd, api.class_name(hwnd), "consola", True)
    hwnd = _via_ancestors(api, pid)
    if hwnd:
        return _result(True, hwnd, api.class_name(hwnd), "ancestros", api.is_visible(hwnd))
    return _result(error="no encontré la ventana")


def bring_to_front(api, hwnd: int) -> bool:
    """SetForegroundWindow; si falla, AttachThreadInput (siempre se desadjunta) y, al final, SwitchToThisWindow."""
    if api.is_iconic(hwnd):
        api.show_window(hwnd, SW_RESTORE)
    if api.set_foreground(hwnd):
        return True
    fg = api.get_foreground_window()
    mine = api.current_thread_id()
    theirs = api.window_thread(fg) if fg and fg != hwnd else 0
    attached = False
    ok = False
    try:
        if theirs and theirs != mine:
            attached = api.attach_thread_input(mine, theirs, True)
        ok = api.set_foreground(hwnd)
        api.bring_to_top(hwnd)
    finally:
        if attached:
            api.attach_thread_input(mine, theirs, False)
    if not ok:
        api.switch_to_this_window(hwnd, True)  # último recurso (no informa resultado)
        ok = True
    return ok


def run(pid: int, dry_run: bool = False, api=None, platform: str | None = None) -> tuple[dict[str, Any], int]:
    if (platform or sys.platform) != "win32":
        return _result(error="no soportado"), 1
    try:
        api = api or Win32()
        res = resolve(api, pid)
        if res["ok"] and not dry_run:
            if not bring_to_front(api, res["hwnd"]):
                res = {**res, "ok": False, "error": "Windows no permitió el primer plano"}
    except Exception as e:  # el auxiliar nunca debe tirar traza
        res = _result(error=f"{type(e).__name__}: {e}")
    return res, 0 if res["ok"] else 1


def helper_command(args: list[str]) -> list[str]:
    """Comando del auxiliar de foco. Congelado (PyInstaller) no existe ``-m``: se usa ``orqobs.exe --focus-helper``
    (el exe de consola, junto a Obs.Orq.exe); en desarrollo, ``python -m orqobs.focus``."""
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).with_name("orqobs.exe")), "--focus-helper", *args]
    return [sys.executable, "-m", "orqobs.focus", *args]


def focus_in_process(pid: int) -> dict[str, Any]:
    """Foco dentro del proceso (para el dashboard: no tiene consola propia, así que AttachConsole sirve y el
    clic ocurre con la ventana propia en primer plano). Sin subproceso; llamar fuera del hilo de UI."""
    res, _code = run(pid)
    return res


def launch_focus(pid: int) -> dict[str, Any]:
    """Corre el auxiliar sin consola propia; devuelve su JSON (o un dict con error)."""
    try:
        p = subprocess.run(
            helper_command([str(pid)]),
            creationflags=DETACHED_PROCESS if sys.platform == "win32" else 0,
            capture_output=True, timeout=5,
        )
        line = (p.stdout or b"").decode("utf-8", "replace").strip().splitlines()
        return json.loads(line[-1]) if line else {"ok": False, "error": "sin respuesta"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "tiempo agotado"}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}


def error_code(error: str) -> str:
    """Código estable para que la interfaz traduzca el error al idioma elegido."""
    e = (error or "").lower()
    if "no encontr" in e:
        return "not_found"
    if "tiempo" in e:
        return "timeout"
    if "soportado" in e:
        return "unsupported"
    if "permiti" in e:
        return "denied"
    return "other"


def _relaunch_detached(argv: list[str]) -> tuple[str, int] | None:
    """Si este proceso tiene consola propia (uso manual), AttachConsole fallaría: se relanza sin consola."""
    try:
        if Win32().own_console_window() == 0:
            return None
        p = subprocess.run(helper_command(["--child", *argv]),
                           creationflags=DETACHED_PROCESS, capture_output=True, timeout=10, text=True)
        return p.stdout, p.returncode
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(prog="orqobs.focus")
    ap.add_argument("pid", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if sys.platform == "win32" and not args.child:
        again = _relaunch_detached([a for a in argv])
        if again is not None:
            sys.stdout.write(again[0])
            return again[1]
    res, code = run(args.pid, args.dry_run)
    try:
        sys.stdout.write(json.dumps(res) + "\n")
    except OSError:
        pass
    return code


if __name__ == "__main__":
    sys.exit(main())
