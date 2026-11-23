"""Adaptador de Codex: lee ~/.codex en solo lectura.

Solo se abren ``session_index.jsonl`` y los rollouts. Nunca: auth.json, *.sqlite*, thread-writer-locks,
cap_sid, installation_id, config.toml, memories_*, attachments. Formato no documentado: tolerante.
"""
from __future__ import annotations

import glob
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

import psutil

from .. import tailread
from ..config import Config
from ..model import SessionInfo
from .claude import (S_CLOSED, S_IDLE, S_SHELL, S_WAITING, S_WORKING, TARGET_LEN, one_line,  # noqa: F401
                     to_datetime)

TOOL = "codex"
PROMPT_LEN = 80
BUSY_MTIME_SECONDS = 30
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
NEG_CACHE_SECONDS = 60
OPEN_FILES_TTL = 10   # open_files es caro en Windows: el mapa ruta->pid se reutiliza unos segundos
TURN_EVENTS = ("task_started", "task_complete", "turn_aborted")
ROLLOUT_RE = re.compile(r"^rollout-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d-(?P<id>.+)\.jsonl$")


def parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        d = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone().replace(tzinfo=None) if d.tzinfo else d


@dataclass
class RolloutInfo:
    cwd: str = ""
    task_open: bool = False
    started_at: datetime | None = None
    completed_at: datetime | None = None
    last_prompt: str = ""
    action_name: str = ""
    action_target: str = ""
    responded: bool = False


def _payload(rec: Any) -> dict[str, Any]:
    p = rec.get("payload") if isinstance(rec, dict) else None
    return p if isinstance(p, dict) else {}


def _prompt_from(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    if payload.get("type") != "message" or payload.get("role") != "user":
        return None
    content = payload.get("content")
    if not isinstance(content, list):
        return None
    for b in content:
        if not isinstance(b, dict) or b.get("type") != "input_text" or not isinstance(b.get("text"), str):
            continue
        t = b["text"].strip()
        if t and not t.startswith("<") and not t.startswith("# AGENTS.md"):
            return one_line(t, PROMPT_LEN)
    return None


def summarize(records: list[dict[str, Any]]) -> RolloutInfo:
    info = RolloutInfo()
    started_idx = terminal_idx = -1
    call_idx = -1
    answer_idx = -1
    for i, rec in enumerate(records):
        payload = rec.get("payload")
        if not isinstance(payload, dict):
            continue
        t, pt = rec.get("type"), payload.get("type")
        if t == "turn_context":
            if isinstance(payload.get("cwd"), str) and payload["cwd"]:
                info.cwd = payload["cwd"]
        elif t == "event_msg":
            if pt == "task_started":
                started_idx = i
                info.started_at = to_datetime(payload.get("started_at")) or parse_iso(rec.get("timestamp"))
            elif pt in ("task_complete", "turn_aborted"):
                terminal_idx = i
                info.completed_at = to_datetime(payload.get("completed_at")) or parse_iso(rec.get("timestamp"))
        elif t == "response_item":
            if pt in ("custom_tool_call", "function_call"):
                call_idx = i
                info.action_name = str(payload.get("name", ""))
                inp = payload.get("input")
                info.action_target = (one_line(inp, TARGET_LEN)
                                      if pt == "custom_tool_call" and info.action_name == "exec"
                                      and isinstance(inp, str) else "")
            elif pt == "message":
                p = _prompt_from(payload)
                if p:
                    info.last_prompt = p
                elif payload.get("role") == "assistant" and isinstance(payload.get("content"), list):
                    if any(isinstance(b, dict) and b.get("type") == "output_text" for b in payload["content"]):
                        answer_idx = i
    info.task_open = started_idx > terminal_idx
    info.responded = answer_idx > call_idx
    return info


class CodexAdapter:
    name = TOOL

    def __init__(self, home: str | Path | None, config: Config | None = None,
                 now: Callable[[], datetime] = datetime.now) -> None:
        root = Path(home) if home else Path.home()
        self.codex_dir = root / ".codex"
        self.config = config or Config()
        self.now = now
        self._paths: dict[str, tuple[str | None, float]] = {}  # id -> (rollout, cuándo se buscó)
        self._cache: dict[str, tuple[int, int, RolloutInfo]] = {}
        self._assoc: dict[str, int] = {}                     # id -> pid (exacto) ya resuelto
        self._open_map: dict[str, int] | None = None         # ruta -> pid, una vez por refresco (con TTL)
        self._open_map_t = 0.0

    # -- índice ------------------------------------------------------------
    def _index(self) -> dict[str, dict[str, Any]]:
        path = self.codex_dir / "session_index.jsonl"
        try:
            size = os.stat(path).st_size
            recs = tailread.read_records(str(path), size, lambda r: True)
        except OSError:
            return {}
        out: dict[str, dict[str, Any]] = {}
        for r in recs:
            if isinstance(r.get("id"), str):
                out[r["id"]] = r  # gana la última línea
        return out

    # -- rollouts ----------------------------------------------------------
    def _recent_rollouts(self) -> dict[str, str]:
        """Rollouts en las carpetas de fecha de la ventana: id -> ruta."""
        found: dict[str, str] = {}
        days = int(self.config.codex_window_hours // 24) + 1
        today = self.now()
        for k in range(days + 1):
            d = today - timedelta(days=k)
            folder = self.codex_dir / "sessions" / f"{d:%Y}" / f"{d:%m}" / f"{d:%d}"
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for n in names:
                m = ROLLOUT_RE.match(n)
                if m:
                    found[m.group("id")] = str(folder / n)
        return found

    def _locate(self, sid: str, recent: dict[str, str]) -> str | None:
        if sid in recent:
            self._paths[sid] = (recent[sid], time.monotonic())
            return recent[sid]
        cached = self._paths.get(sid)
        if cached and (cached[0] or time.monotonic() - cached[1] < NEG_CACHE_SECONDS):
            return cached[0]
        path = None
        if sid and not re.search(r"[\\/*?\[\]]", sid):
            pat = os.path.join(glob.escape(str(self.codex_dir / "sessions")), "**",
                               f"rollout-*-{glob.escape(sid)}.jsonl")
            hits = glob.glob(pat, recursive=True)
            path = hits[0] if hits else None
        # una sola búsqueda recursiva por id; si no apareció, se reintenta recién tras NEG_CACHE_SECONDS
        self._paths[sid] = (path, time.monotonic())
        return path

    def _rollout_info(self, path: str) -> tuple[RolloutInfo, float] | None:
        try:
            st = os.stat(path)
        except OSError:
            return None
        c = self._cache.get(path)
        if c and (c[0], c[1]) == (st.st_size, st.st_mtime_ns):
            return c[2], st.st_mtime
        try:
            # se amplía la ventana hasta ver un evento de turno (y el contexto con el cwd)
            recs = tailread.read_records(
                path, st.st_size,
                lambda r: any(x.get("type") == "event_msg" and _payload(x).get("type") in TURN_EVENTS for x in r)
                and any(x.get("type") == "turn_context" for x in r),
            )
        except OSError:
            return None
        info = summarize(recs)
        self._cache[path] = (st.st_size, st.st_mtime_ns, info)
        return info, st.st_mtime

    # -- procesos ----------------------------------------------------------
    @staticmethod
    def _codex_processes() -> list[dict[str, Any]]:
        out = []
        for p in psutil.process_iter(["pid", "name", "ppid", "cmdline"]):
            try:
                info = p.info
                name = (info.get("name") or "").lower()
                args = [str(a) for a in (info.get("cmdline") or [])]
                if name.startswith("codex") or (
                        name in ("node", "node.exe") and any("codex" in a.lower() for a in args)):
                    out.append({"pid": info.get("pid"), "ppid": info.get("ppid"), "args": args,
                                "cmd": " ".join(args), "proc": p,
                                # los app-server quedan vivos tras cerrar la sesión: no son una sesión interactiva
                                "server": "app-server" in args})
            except Exception:
                continue
        return out

    def _open_paths(self, procs: list[dict[str, Any]]) -> dict[str, int]:
        """ruta normalizada -> pid; open_files se consulta una sola vez por proceso y por refresco."""
        if self._open_map is None:
            m: dict[str, int] = {}
            for p in procs:
                try:
                    for f in p["proc"].open_files():
                        m.setdefault(os.path.normcase(os.path.abspath(f.path)), p["pid"])
                except Exception:
                    continue  # AccessDenied y similares son normales
            self._open_map = m
            self._open_map_t = time.monotonic()
        return self._open_map

    # -- API ---------------------------------------------------------------
    def sessions(self) -> list[SessionInfo]:
        now = self.now()
        if time.monotonic() - self._open_map_t > OPEN_FILES_TTL:
            self._open_map = None
        cutoff = now - timedelta(hours=self.config.codex_window_hours)
        index = self._index()
        recent = self._recent_rollouts()
        procs = self._codex_processes()
        cands: dict[str, str] = {}
        for sid, rec in index.items():
            upd = parse_iso(rec.get("updated_at"))
            if upd and upd >= cutoff:
                path = self._locate(sid, recent)
                if path:
                    cands[sid] = path
        for sid, path in recent.items():
            if sid not in cands:
                try:
                    if datetime.fromtimestamp(os.stat(path).st_mtime) >= cutoff:
                        cands[sid] = path
                except OSError:
                    pass
        # sesiones asociadas de forma exacta a un proceso vivo (p. ej. `codex resume` de una sesión antigua)
        for p in procs:
            for sid in set(UUID_RE.findall(p["cmd"])):
                if sid not in cands:
                    path = self._locate(sid, recent)
                    if path:
                        cands[sid] = path
        if not cands:
            return []

        pids = {p["pid"] for p in procs}
        self._assoc = {s: pid for s, pid in self._assoc.items() if pid in pids}
        loaded: dict[str, tuple[RolloutInfo, datetime]] = {}
        for sid, path in cands.items():
            try:
                res = self._rollout_info(path)
            except Exception:
                res = None  # un rollout roto no oculta a los demás
            if res is not None:
                loaded[sid] = (res[0], datetime.fromtimestamp(res[1]))

        # 1ª pasada: asociación exacta (línea de comandos o archivos abiertos)
        exact: dict[str, int] = {}
        for sid in loaded:
            pid = self._exact(sid, cands[sid], procs)
            if pid is not None:
                exact[sid] = pid
        # 2ª pasada: aproximada, solo con procesos interactivos raíz que no sean ya de otra sesión
        taken = set(exact.values())
        interactive = [p for p in procs if not p["server"]]
        ipids = {p["pid"] for p in interactive}
        roots = [p for p in interactive if p["ppid"] not in ipids and p["pid"] not in taken]

        out: list[SessionInfo] = []
        for sid, (info, mdt) in loaded.items():
            if sid in exact:
                alive, pid, via = True, exact[sid], ""
            elif interactive and (now - mdt).total_seconds() / 60.0 < self.config.codex_live_minutes:
                alive, pid, via = True, (roots[0]["pid"] if len(roots) == 1 else None), "aprox"
            else:
                alive, pid, via = False, None, ""
            try:
                out.append(self._build(sid, index.get(sid, {}), info, mdt, now, alive, pid, via))
            except Exception:
                continue
        return out

    def _exact(self, sid: str, path: str, procs: list[dict[str, Any]]) -> int | None:
        if not procs:
            return None
        if sid in self._assoc:
            return self._assoc[sid]
        for p in procs:
            if sid and sid in p["cmd"]:
                self._assoc[sid] = p["pid"]
                return p["pid"]
        pid = self._open_paths(procs).get(os.path.normcase(os.path.abspath(path)))
        if pid is not None:
            self._assoc[sid] = pid
        return pid

    def _build(self, sid: str, idx: dict[str, Any], info: RolloutInfo, mdt: datetime, now: datetime,
               alive: bool, pid: int | None, via: str) -> SessionInfo:
        working = info.task_open or (now - mdt).total_seconds() < BUSY_MTIME_SECONDS
        if not alive:
            state = S_CLOSED
        elif working:
            state = S_WORKING
        else:
            since0 = info.completed_at or mdt
            idle = (now - since0).total_seconds() / 60.0 >= self.config.idle_after_minutes
            state = S_IDLE if idle else S_WAITING
        if info.task_open:
            since = info.started_at or mdt
        elif state == S_WORKING:
            since = mdt
        else:
            since = info.completed_at or mdt

        action, target = info.action_name, info.action_target
        if state in (S_WAITING, S_IDLE) and info.responded:
            action, target = "respondió", ""
        tn = idx.get("thread_name")
        title = tn if isinstance(tn, str) and tn else info.last_prompt
        cwd = info.cwd
        red = self.config.redact
        return SessionInfo(
            tool=TOOL, session_id=sid, pid=pid, title=red(title or ""), alias=self.config.alias_for(cwd),
            cwd=cwd, state=state, raw_status="", since=since, last_prompt=red(info.last_prompt),
            action_name=red(action), action_target=red(target), via=via,
        )
