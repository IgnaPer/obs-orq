"""Puente Python <-> JS del dashboard (pywebview js_api). Sin servidor ni puerto.

Todo el estado va en atributos con guion bajo: pywebview expone al JS solo lo público.
Con privacidad activa, el pedido y la acción NO cruzan el puente (se filtran acá, no en pantalla).
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .config import Config
from .focus import error_code, focus_in_process
from .history import GROUPS, History, session_key, state_key
from .model import SessionInfo
from .prefs import Prefs
from .view import visible


def _ms(dt) -> int | None:
    try:
        return int(dt.timestamp() * 1000) if dt is not None else None
    except (OSError, OverflowError, ValueError):
        return None


class Api:
    def __init__(self, adapters: list, config: Config, prefs: Prefs, config_dir: Path,
                 launch: Callable[[int], dict] = focus_in_process, clock: Callable[[], float] = time.time,
                 on_pin: Callable[[bool], None] | None = None) -> None:
        self._adapters = adapters
        self._config = config
        self._prefs = prefs
        self._dir = Path(config_dir)
        self._launch = launch
        self._clock = clock
        self._on_pin = on_pin
        self._history = History()
        self._by_key: dict[str, SessionInfo] = {}
        self._titles: dict[str, str] = {}
        self._lock = threading.Lock()

    # -- sesiones ----------------------------------------------------------
    def _collect(self) -> list[SessionInfo]:
        out: list[SessionInfo] = []
        for a in self._adapters:
            try:
                out += a.sessions()
            except Exception:
                continue  # un adaptador roto no oculta al otro
        return out

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            now_ms = int(self._clock() * 1000)
            sessions = visible(self._collect(), True)
            self._history.update(sessions, now_ms)
            private = bool(self._prefs.values["privacy"])
            self._by_key = {session_key(s): s for s in sessions}
            rows = []
            for s in sessions:
                key = session_key(s)
                title = s.title or s.session_id[:8]
                self._titles[key] = title
                sk = state_key(s.state)
                row: dict[str, Any] = {
                    "key": key, "tool": s.tool, "pid": s.pid, "title": title, "alias": s.alias,
                    "state": sk, "since": _ms(s.since), "prompt": None, "action": None,
                }
                if sk == "otro":
                    row["label"] = s.state
                if not private:
                    row["prompt"] = s.last_prompt
                    row["action"] = ({"name": s.action_name, "target": s.action_target}
                                     if s.action_name else None)
                rows.append(row)
            h = self._history
            active = [s for s in sessions if GROUPS.get(state_key(s.state)) == "activas"]
            return {
                "now": now_ms,
                "started": h.started_ms,
                "private": private,
                "refresh": max(0.5, self._config.refresh_seconds),
                "wait_alert_s": int(self._config.wait_alert_minutes * 60),
                "idle_after_min": self._config.idle_after_minutes,
                "sessions": rows,
                "timeline": {r["key"]: h.segments.get(r["key"], []) for r in rows},
                "events": [{**e, "title": self._titles.get(e["key"], "")} for e in h.events[:30]],
                "by_tool": {t: sum(1 for s in active if s.tool == t) for t in ("claude", "codex")},
                "series": {
                    "activas": h.series(now_ms, lambda x: x.counts["activas"]),
                    "esperando": h.series(now_ms, lambda x: x.counts["esperando"]),
                    "inactiva": h.series(now_ms, lambda x: x.counts["inactiva"]),
                    "cerrada": h.series(now_ms, lambda x: x.counts["cerrada"]),
                    "maxwait": h.series(now_ms, lambda x: x.max_wait),
                    "rate": h.rate_series(now_ms),
                },
                "rate_now": h.rate_now(now_ms),
            }

    # -- acciones ----------------------------------------------------------
    def focus(self, key: str) -> dict[str, Any]:
        """Trae al frente la ventana de la sesión (única acción de la app sobre una sesión)."""
        with self._lock:
            s = self._by_key.get(key) if isinstance(key, str) else None
        if s is None:
            return {"ok": False, "code": "gone"}
        if state_key(s.state) == "cerrada":
            return {"ok": False, "code": "closed"}        # no se lanza el auxiliar
        if s.pid is None:
            return {"ok": False, "code": "no_pid"}
        res = self._launch(s.pid)
        if res.get("ok"):
            return {"ok": True, "title": s.title or s.session_id[:8]}
        return {"ok": False, "code": error_code(str(res.get("error", "")))}

    def prefs(self) -> dict[str, Any]:
        return self._prefs.get()

    def set_pref(self, name: str, value: Any) -> dict[str, Any]:
        ok = self._prefs.set(name, value)
        if ok and name == "pin" and self._on_pin:
            try:
                self._on_pin(bool(value))
            except Exception:
                pass
        return {"ok": ok, "prefs": self._prefs.get()}

    def open_config(self) -> dict[str, Any]:
        """Abre la carpeta de config local en el Explorador; si todavía no existe, devuelve su ruta."""
        if self._dir.is_dir() and sys.platform == "win32":
            try:
                os.startfile(str(self._dir))  # type: ignore[attr-defined]
                return {"ok": True}
            except OSError:
                pass
        return {"ok": False, "code": "missing", "path": str(self._dir)}
