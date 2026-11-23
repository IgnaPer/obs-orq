"""Adaptador de Claude Code: lee ~/.claude en solo lectura.

El formato no está documentado y cambia entre versiones: todo el parseo vive acá, tolera
líneas cortadas, campos ausentes y tipos desconocidos. Nunca se abren los archivos *.key.
"""
from __future__ import annotations

import glob
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import psutil

from .. import tailread
from ..config import Config
from ..model import SessionInfo

TOOL = "claude"
PROMPT_LEN = 80
TARGET_LEN = 60
TARGET_KEYS = ("file_path", "command", "pattern", "url", "description", "query", "prompt")

S_WORKING = "trabajando"
S_SHELL = "corriendo comando"
S_WAITING = "esperándote"
S_IDLE = "inactiva"
S_CLOSED = "cerrada"


def to_datetime(value: Any) -> datetime | None:
    """Epoch int: > 10^12 son milisegundos, si no segundos."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    v = float(value)
    if v > 1e12:
        v /= 1000.0
    try:
        return datetime.fromtimestamp(v)
    except (OverflowError, OSError, ValueError):
        return None


def _epoch_seconds(value: Any) -> float | None:
    """Número o str numérico -> segundos epoch (FILETIME de 100 ns, ms o s según la magnitud)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if not isinstance(value, (int, float)) or value <= 0:
        return None
    v = float(value)
    if v > 1e16:
        v = v / 1e7 - 11644473600.0   # FILETIME
    elif v > 1e12:
        v /= 1000.0
    return v


def _expected_start(reg: dict[str, Any]) -> tuple[float | None, float]:
    """Inicio esperado del proceso: procStart (exacto, ±5 s) o startedAt (puede diferir unos segundos, ±15 s)."""
    v = _epoch_seconds(reg.get("procStart"))
    if v is not None:
        return v, 5.0
    v = _epoch_seconds(reg.get("startedAt"))
    return (v, 15.0) if v is not None else (None, 0.0)


def one_line(text: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", text).strip()
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def user_text(message: Any) -> str | None:
    """Texto del pedido si el contenido es str o trae un bloque text; None si no aplica."""
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        for b in content:
            if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
                return b["text"]
    return None


def url_host(val: str) -> str:
    """Solo el host: sin credenciales, puerto ni ruta."""
    try:
        host = urlparse(val).hostname or urlparse("//" + val).hostname
    except ValueError:
        host = None
    return host or ""


def action_target(inp: Any) -> str:
    if not isinstance(inp, dict):
        return ""
    for key in TARGET_KEYS:
        if key not in inp or inp[key] in (None, ""):
            continue
        val = str(inp[key])
        if key == "file_path":
            parts = [p for p in re.split(r"[\\/]+", val) if p]
            return "/".join(parts[-2:])
        if key == "url":
            return url_host(val)
        return one_line(val, TARGET_LEN)
    return ""


@dataclass
class TranscriptInfo:
    ai_title: str = ""
    last_prompt: str = ""
    action_name: str = ""
    action_target: str = ""
    last_assistant_text_only: bool = False


def _is_prompt(rec: dict[str, Any]) -> str | None:
    if rec.get("type") != "user" or rec.get("isSidechain") or rec.get("isMeta"):
        return None
    text = user_text(rec.get("message"))
    if text is None:
        return None
    text = text.strip()
    if not text or text.startswith("<"):
        return None
    return one_line(text, PROMPT_LEN)


def summarize(records: list[dict[str, Any]]) -> TranscriptInfo:
    info = TranscriptInfo()
    last_assistant: dict[str, Any] | None = None
    for rec in records:
        t = rec.get("type")
        if t == "ai-title":
            if isinstance(rec.get("aiTitle"), str) and rec["aiTitle"].strip():
                info.ai_title = rec["aiTitle"].strip()
        elif t == "user":
            p = _is_prompt(rec)
            if p:
                info.last_prompt = p
        elif t == "assistant" and not rec.get("isSidechain"):
            last_assistant = rec
    if last_assistant is not None:
        msg = last_assistant.get("message")
        blocks = msg.get("content") if isinstance(msg, dict) else None
        if isinstance(blocks, list):
            tool = None
            has_text = False
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    tool = b
                elif b.get("type") == "text" and str(b.get("text", "")).strip():
                    has_text = True
            if tool is not None:
                info.action_name = str(tool.get("name", ""))
                info.action_target = action_target(tool.get("input"))
            elif has_text:
                info.last_assistant_text_only = True
    return info


class ClaudeAdapter:
    name = TOOL

    def __init__(self, home: str | Path | None, config: Config | None = None,
                 now: Callable[[], datetime] = datetime.now) -> None:
        root = Path(home) if home else Path.home()
        self.claude_dir = root / ".claude"
        self.config = config or Config()
        self.now = now
        self._cache: dict[str, tuple[int, int, TranscriptInfo]] = {}

    # -- registro vivo -----------------------------------------------------
    def _registry_files(self) -> list[Path]:
        d = self.claude_dir / "sessions"
        try:
            names = os.listdir(d)
        except OSError:
            return []
        # solo "<pid>.json": los "<pid>.<hash>.key" nunca se tocan
        return [d / n for n in names if re.fullmatch(r"\d+\.json", n)]

    @staticmethod
    def _read_registry(path: Path) -> dict[str, Any] | None:
        try:
            with open(path, "rb") as f:
                data = json.loads(f.read(1024 * 1024))
        except (OSError, ValueError):
            return None  # a medio escribir o inválido: se saltea en este ciclo
        return data if isinstance(data, dict) else None

    # -- transcript --------------------------------------------------------
    def _find_transcript(self, session_id: str) -> str | None:
        if not session_id or re.search(r"[\\/*?\[\]]", session_id):
            return None
        pattern = os.path.join(glob.escape(str(self.claude_dir / "projects")), "*",
                               glob.escape(session_id) + ".jsonl")
        hits = glob.glob(pattern)
        if not hits:
            return None
        def mtime(p: str) -> float:
            try:
                return os.path.getmtime(p)
            except OSError:  # desapareció entre el listado y el stat
                return -1.0

        return max(hits, key=mtime)

    def _transcript_info(self, path: str) -> tuple[TranscriptInfo, float] | None:
        try:
            st = os.stat(path)
        except OSError:
            return None
        cached = self._cache.get(path)
        if cached and (cached[0], cached[1]) == (st.st_size, st.st_mtime_ns):
            return cached[2], st.st_mtime
        try:
            recs = tailread.read_records(path, st.st_size, lambda r: any(_is_prompt(x) for x in r))
        except OSError:
            return None
        info = summarize(recs)
        self._cache[path] = (st.st_size, st.st_mtime_ns, info)
        return info, st.st_mtime

    # -- API ---------------------------------------------------------------
    def sessions(self) -> list[SessionInfo]:
        out: list[SessionInfo] = []
        for f in self._registry_files():
            reg = self._read_registry(f)
            if reg is None:
                continue
            try:
                out.append(self._build(reg, f))
            except Exception:
                continue  # un registro o transcript problemático no oculta a las demás sesiones
        return out

    def _build(self, reg: dict[str, Any], f: Path) -> SessionInfo:
        pid = reg.get("pid") if isinstance(reg.get("pid"), int) else None
        if pid is None and f.stem.isdigit():
            pid = int(f.stem)
        sid = reg.get("sessionId") if isinstance(reg.get("sessionId"), str) else ""
        cwd = reg.get("cwd") if isinstance(reg.get("cwd"), str) else ""
        name = reg.get("name") if isinstance(reg.get("name"), str) else ""
        raw = reg.get("status") if isinstance(reg.get("status"), str) else ""

        tinfo, tmtime = TranscriptInfo(), None
        try:
            tpath = self._find_transcript(sid)
            res = self._transcript_info(tpath) if tpath else None
            if res:
                tinfo, tmtime = res
        except Exception:
            pass  # sin transcript legible: la sesión se muestra igual, con lo que dice el registro

        since = (to_datetime(reg.get("statusUpdatedAt")) or to_datetime(reg.get("updatedAt"))
                 or (datetime.fromtimestamp(tmtime) if tmtime else None))

        alive = pid is not None and self._same_process(pid, reg)
        if not alive:
            pid = None  # sin pid utilizable para el foco
        state = self._state(raw, alive, since)

        if reg.get("nameSource") == "user":
            title = name or tinfo.ai_title
        else:
            title = tinfo.ai_title or name

        action_name, target = tinfo.action_name, tinfo.action_target
        if not action_name and state in (S_WAITING, S_IDLE) and tinfo.last_assistant_text_only:
            action_name = "respondió"

        red = self.config.redact
        return SessionInfo(
            tool=TOOL, session_id=sid or f.stem, pid=pid,
            title=red(title), alias=self.config.alias_for(cwd), cwd=cwd,
            state=state, raw_status=raw, since=since,
            last_prompt=red(tinfo.last_prompt),
            action_name=red(action_name), action_target=red(target),
        )

    @staticmethod
    def _same_process(pid: int, reg: dict[str, Any]) -> bool:
        """pid vivo y, si el registro permite comprobarlo, que sea el mismo proceso (create_time)."""
        try:
            if not psutil.pid_exists(pid):
                return False
        except Exception:
            return False
        expected, tol = _expected_start(reg)
        if expected is None:
            return True
        try:
            created = psutil.Process(pid).create_time()
        except psutil.NoSuchProcess:
            return False
        except Exception:
            return True  # no se puede comprobar (p. ej. acceso denegado): alcanza con pid_exists
        return abs(created - expected) <= tol

    def _state(self, raw: str, alive: bool, since: datetime | None) -> str:
        if not alive:
            return S_CLOSED
        if raw == "busy":
            return S_WORKING
        if raw == "shell":
            return S_SHELL
        if raw == "idle":
            if since is not None:
                mins = (self.now() - since).total_seconds() / 60.0
                if mins >= self.config.idle_after_minutes:
                    return S_IDLE
            return S_WAITING
        return f"?{raw}"
