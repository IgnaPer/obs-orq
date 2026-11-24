from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from .adapters.claude import ClaudeAdapter
from .adapters.codex import CodexAdapter
from .config import load_config
from .view import action_text, ago, footer, session_label, visible


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="orqobs", description="Monitor de solo lectura de sesiones locales de IA")
    p.add_argument("--tui", action="store_true", help="abre la TUI de terminal en vez del dashboard")
    p.add_argument("--once", action="store_true", help="imprime la tabla en texto y sale")
    p.add_argument("--no-text", action="store_true",
                   help="con --once: omite título, alias, cwd, pedido y objetivo")
    p.add_argument("--config", metavar="RUTA", help="archivo de configuración alternativo")
    p.add_argument("--home", metavar="RUTA", help="raíz alternativa en lugar de ~")
    return p


class CombinedAdapter:
    def __init__(self, adapters) -> None:
        self.adapters = adapters

    def sessions(self):
        out = []
        for a in self.adapters:
            try:
                out += a.sessions()
            except Exception:
                continue
        return out


def format_table(rows: list[list[str]]) -> str:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows)


def once(adapter, show_closed: bool, privacy: bool, no_text: bool, out=None) -> int:
    out = out or sys.stdout
    now = datetime.now()
    sessions = adapter.sessions()
    shown = visible(sessions, show_closed)
    if no_text:
        rows = [["Herramienta", "Id", "PID", "Estado", "Hace", "Acción"]]
        for s in shown:
            rows.append([s.tool, s.session_id[:8], str(s.pid or ""), s.state, ago(s.since, now), s.action_name])
    else:
        rows = [["Herramienta", "PID", "Sesión", "Estado", "Hace", "Pedido", "Ahora"]]
        for s in shown:
            rows.append([s.tool, str(s.pid or ""), session_label(s), s.state, ago(s.since, now),
                         "" if privacy else s.last_prompt, "" if privacy else action_text(s)])
    print(format_table(rows), file=out)
    print(footer(shown, now), file=out)
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "--focus-helper":          # auxiliar de foco (uso interno; oculto en --help)
        from .focus import main as focus_main
        return focus_main(raw[1:])
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    adapters = [ClaudeAdapter(args.home, cfg), CodexAdapter(args.home, cfg)]
    if args.once:
        return once(CombinedAdapter(adapters), cfg.show_closed, cfg.privacy_mode, args.no_text)
    if args.tui:
        from .tui import run_tui
        run_tui(adapters, cfg)
        return 0
    from .gui import run_gui
    run_gui(adapters, cfg, args.config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
