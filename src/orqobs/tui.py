from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import DataTable, Footer, Static

from .config import Config
from .focus import DETACHED_PROCESS
from .model import SessionInfo
from .view import CLOSED, COLORS, action_text, ago, footer, session_label, visible

COLUMNS = ("Herramienta", "Sesión", "Estado", "Hace", "Pedido", "Ahora")


def row_key(s: SessionInfo) -> str:
    return f"{s.tool}:{s.pid if s.pid is not None else ''}:{s.session_id}"


def pick_cursor(old_keys: list[str], old_row: int, new_keys: list[str]) -> int:
    """Fila donde dejar el cursor: la misma sesión; si desapareció, la fila más cercana."""
    if not new_keys:
        return 0
    if 0 <= old_row < len(old_keys) and old_keys[old_row] in new_keys:
        return new_keys.index(old_keys[old_row])
    return max(0, min(old_row, len(new_keys) - 1))


def launch_focus(pid: int) -> dict:
    """Corre el auxiliar sin consola propia; devuelve su JSON (o un dict con error)."""
    try:
        p = subprocess.run(
            [sys.executable, "-m", "orqobs.focus", str(pid)],
            creationflags=DETACHED_PROCESS if sys.platform == "win32" else 0,
            capture_output=True, timeout=5,
        )
        line = (p.stdout or b"").decode("utf-8", "replace").strip().splitlines()
        return json.loads(line[-1]) if line else {"ok": False, "error": "sin respuesta"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "tiempo agotado"}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}


class OrqobsApp(App):
    TITLE = "Obs.Orq"
    SUB_TITLE = "Observabilidad en orquestación de IA"
    BINDINGS = [
        Binding("q", "quit", "salir"),
        Binding("r", "refresh", "refrescar"),
        Binding("c", "toggle_closed", "cerradas"),
        Binding("p", "toggle_privacy", "privacidad"),
        Binding("enter", "focus_row", "al frente"),
    ]
    CSS = "#status { height: 1; padding: 0 1; } DataTable { height: 1fr; }"

    def __init__(self, adapters: list, config: Config) -> None:
        super().__init__()
        self.adapters = adapters
        self.config = config
        self.show_closed = config.show_closed
        self.privacy = config.privacy_mode
        self._sessions: list[SessionInfo] = []
        self._keys: list[str] = []
        self._by_key: dict[str, SessionInfo] = {}

    def compose(self) -> ComposeResult:
        yield DataTable(cursor_type="row", zebra_stripes=True)
        yield Static("", id="status")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns(*COLUMNS)
        self.action_refresh()
        self.set_interval(max(0.5, self.config.refresh_seconds), self.action_refresh)

    def action_refresh(self) -> None:
        self.run_worker(self._load, thread=True, exclusive=True, group="load")

    def _load(self) -> None:
        sessions: list[SessionInfo] = []
        for a in self.adapters:
            try:
                sessions += a.sessions()
            except Exception:
                continue  # un adaptador roto no debe tirar la app
        self.call_from_thread(self._apply, sessions)

    def _apply(self, sessions: list[SessionInfo]) -> None:
        self._sessions = sessions
        self._render()

    def _render(self) -> None:
        now = datetime.now()
        shown = visible(self._sessions, self.show_closed)
        table = self.query_one(DataTable)
        old_keys, old_row = self._keys, table.cursor_row
        table.clear()
        self._keys = []
        for s in shown:
            key = row_key(s)
            while key in self._keys:  # defensa: nunca claves duplicadas (DuplicateKey tumba la TUI)
                key += "'"
            self._keys.append(key)
        self._by_key = dict(zip(self._keys, shown))
        for key, s in zip(self._keys, shown):
            table.add_row(
                s.tool, session_label(s), Text(s.state, style=COLORS.get(s.state, "")), ago(s.since, now),
                "" if self.privacy else s.last_prompt,
                "" if self.privacy else action_text(s),
                key=key,
            )
        if self._keys:
            table.move_cursor(row=pick_cursor(old_keys, old_row, self._keys), animate=False)
        self.query_one("#status", Static).update(footer(shown, now))

    def action_toggle_closed(self) -> None:
        self.show_closed = not self.show_closed
        self._render()

    def action_toggle_privacy(self) -> None:
        self.privacy = not self.privacy
        self._render()

    def action_focus_row(self) -> None:
        # Enter lo maneja DataTable (RowSelected); esta acción solo existe para la ayuda de teclas.
        pass

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        s = self._by_key.get(event.row_key.value or "")
        if s is None:
            return
        if s.state == CLOSED:
            self.notify("La sesión está cerrada")
        elif s.pid is None:
            self.notify("No sé qué ventana es")
        else:
            self.run_worker(lambda: self._focus(s.pid), thread=True, group="focus")

    def _focus(self, pid: int) -> None:
        res = launch_focus(pid)
        msg = "Ventana al frente" if res.get("ok") else f"No pude traer la ventana: {res.get('error', '?')}"
        self.call_from_thread(self.notify, msg)


def run_tui(adapters: list, config: Config) -> None:
    OrqobsApp(adapters, config).run()
