"""Historial en memoria (desde que se abrió la app): segmentos de estado, eventos y series por minuto.

No se persiste ni se reconstruye desde los transcripts. El buffer se recorta a 30 minutos.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .model import SessionInfo

WINDOW_MS = 30 * 60 * 1000
MINUTE_MS = 60 * 1000
MAX_EVENTS = 60

# estado de la app -> clave interna del dashboard
STATE_KEYS = {"trabajando": "trabajando", "corriendo comando": "comando", "esperándote": "esperando",
              "inactiva": "inactiva", "cerrada": "cerrada"}
GROUPS = {"trabajando": "activas", "comando": "activas", "esperando": "esperando",
          "inactiva": "inactiva", "cerrada": "cerrada"}


def state_key(state: str) -> str:
    return STATE_KEYS.get(state, "otro")


def session_key(s: SessionInfo) -> str:
    return f"{s.tool}:{s.pid if s.pid is not None else ''}:{s.session_id}"


@dataclass
class Sample:
    t: int
    counts: dict[str, int]
    max_wait: float


@dataclass
class History:
    started_ms: int = 0
    segments: dict[str, list[list]] = field(default_factory=dict)   # key -> [[estado, t_ms], ...]
    events: list[dict] = field(default_factory=list)                # más nuevo primero
    samples: list[Sample] = field(default_factory=list)
    actions: list[int] = field(default_factory=list)                # t_ms de cada cambio de acción
    _sig: dict[str, tuple] = field(default_factory=dict)

    def update(self, sessions: list[SessionInfo], now_ms: int, wait_secs: dict[str, float] | None = None) -> None:
        if not self.started_ms:
            self.started_ms = now_ms
        seen = set()
        for s in sessions:
            key = session_key(s)
            seen.add(key)
            st = state_key(s.state)
            segs = self.segments.setdefault(key, [])
            if not segs:
                segs.append([st, now_ms])
            elif segs[-1][0] != st:
                segs.append([st, now_ms])
                self.events.insert(0, {"t": now_ms, "key": key, "state": st})
            sig = (s.action_name, s.action_target)
            if key in self._sig and sig != self._sig[key] and s.action_name:
                self.actions.append(now_ms)
            self._sig[key] = sig
        for key in list(self.segments):
            if key not in seen:           # la sesión salió de la lista: se conserva solo mientras dure el buffer
                if self.segments[key][-1][1] < now_ms - WINDOW_MS:
                    del self.segments[key]
        counts = {g: 0 for g in ("activas", "esperando", "inactiva", "cerrada")}
        for s in sessions:
            g = GROUPS.get(state_key(s.state))
            if g:
                counts[g] += 1
        longest = 0.0
        for s in sessions:
            if state_key(s.state) == "esperando" and s.since is not None:
                try:
                    longest = max(longest, now_ms / 1000 - s.since.timestamp())
                except (OSError, OverflowError, ValueError):
                    pass
        self.samples.append(Sample(now_ms, counts, max(0.0, longest)))
        self._trim(now_ms)

    def _trim(self, now_ms: int) -> None:
        cut = now_ms - WINDOW_MS
        self.samples = [x for x in self.samples if x.t >= cut]
        self.actions = [t for t in self.actions if t >= cut]
        self.events = [e for e in self.events if e["t"] >= cut][:MAX_EVENTS]
        for segs in self.segments.values():   # se descartan segmentos que terminaron antes de la ventana
            while len(segs) > 1 and segs[1][1] <= cut:
                segs.pop(0)

    def series(self, now_ms: int, value) -> list:
        """30 puntos (uno por minuto, el último = ahora). None donde todavía no había historia."""
        out = []
        for i in range(30):
            end = now_ms - (29 - i) * MINUTE_MS
            last = None
            for x in self.samples:
                if x.t <= end:
                    last = x
                else:
                    break
            out.append(None if last is None else value(last))
        return out

    def rate_series(self, now_ms: int) -> list:
        """Cambios de acción por minuto; None en los minutos anteriores a que se abriera la app."""
        out: list = []
        for i in range(30):
            end = now_ms - (29 - i) * MINUTE_MS
            if end < self.started_ms:
                out.append(None)
                continue
            out.append(sum(1 for t in self.actions if end - MINUTE_MS < t <= end))
        return out

    def rate_now(self, now_ms: int) -> int:
        return sum(1 for t in self.actions if t > now_ms - MINUTE_MS)
