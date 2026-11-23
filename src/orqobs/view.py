"""Presentación compartida por la TUI y el modo --once."""
from __future__ import annotations

from datetime import datetime

from .model import SessionInfo

WORKING = ("trabajando", "corriendo comando")
WAITING = "esperándote"
IDLE = "inactiva"
CLOSED = "cerrada"

COLORS = {"trabajando": "green", "corriendo comando": "green", WAITING: "yellow", IDLE: "grey50"}


def ago(since: datetime | None, now: datetime) -> str:
    if since is None:
        return "?"
    s = max(0, int((now - since).total_seconds()))
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m"
    if s < 86400:
        return f"{s // 3600}h{(s % 3600) // 60:02d}m"
    return f"{s // 86400}d"


def sort_key(s: SessionInfo):
    try:
        ts = s.since.timestamp() if s.since else 0.0
    except (OSError, OverflowError, ValueError):
        ts = 0.0
    if s.state in WORKING:
        return (0, -ts)
    if s.state == WAITING:
        return (1, ts)          # la más antigua primero
    if s.state == IDLE:
        return (2, -ts)
    if s.state == CLOSED:
        return (4, -ts)
    return (3, -ts)


def visible(sessions: list[SessionInfo], show_closed: bool) -> list[SessionInfo]:
    out = [s for s in sessions if show_closed or s.state != CLOSED]
    return sorted(out, key=sort_key)


def session_label(s: SessionInfo) -> str:
    title = s.title or s.session_id[:8]
    return f"{s.alias} · {title}" if s.alias else title


def action_text(s: SessionInfo) -> str:
    return f"{s.action_name} {s.action_target}".strip() if s.action_name else ""


def footer(sessions: list[SessionInfo], now: datetime) -> str:
    active = sum(1 for s in sessions if s.state in WORKING)
    waiting = sum(1 for s in sessions if s.state == WAITING)
    return f"{active} activas · {waiting} esperándote · actualizado {now:%H:%M:%S}"
