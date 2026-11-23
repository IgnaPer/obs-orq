from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class SessionInfo:
    tool: str
    session_id: str
    pid: int | None = None
    title: str = ""
    alias: str = ""
    cwd: str = ""
    state: str = ""          # trabajando | corriendo comando | esperándote | inactiva | cerrada | ?<valor>
    raw_status: str = ""
    since: datetime | None = None
    last_prompt: str = ""
    action_name: str = ""
    action_target: str = ""
    via: str = ""            # cómo se asoció el proceso: "" (exacto) o "aprox"
