from __future__ import annotations

from datetime import datetime

from rich.text import Text
from textual.app import App, ComposeResult
from textual.widgets import DataTable, Footer, Static

from .config import Config
from .model import SessionInfo
from .view import COLORS, action_text, ago, footer, session_label, visible

COLUMNS = ("Herramienta", "Sesión", "Estado", "Hace", "Pedido", "Ahora")


class OrqobsApp(App):
    TITLE = "Orquestador de Observabilidad"
    BINDINGS = [
        ("q", "quit", "salir"),
        ("r", "refresh", "refrescar"),
        ("c", "toggle_closed", "cerradas"),
        ("p", "toggle_privacy", "privacidad"),
    ]
    CSS = "#status { height: 1; padding: 0 1; } DataTable { height: 1fr; }"

    def __init__(self, adapters: list, config: Config) -> None:
        super().__init__()
        self.adapters = adapters
        self.config = config
        self.show_closed = config.show_closed
        self.privacy = config.privacy_mode
        self._sessions: list[SessionInfo] = []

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
        table.clear()
        for s in shown:
            style = COLORS.get(s.state, "")
            table.add_row(
                s.tool, session_label(s), Text(s.state, style=style), ago(s.since, now),
                "" if self.privacy else s.last_prompt,
                "" if self.privacy else action_text(s),
            )
        self.query_one("#status", Static).update(footer(shown, now))

    def action_toggle_closed(self) -> None:
        self.show_closed = not self.show_closed
        self._render()

    def action_toggle_privacy(self) -> None:
        self.privacy = not self.privacy
        self._render()


def run_tui(adapters: list, config: Config) -> None:
    OrqobsApp(adapters, config).run()
