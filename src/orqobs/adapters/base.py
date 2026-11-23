from __future__ import annotations

from typing import Protocol

from ..model import SessionInfo


class Adapter(Protocol):
    """Interfaz de adaptador por herramienta (Claude Code en F1; Codex en F2)."""

    name: str

    def sessions(self) -> list[SessionInfo]:
        ...
