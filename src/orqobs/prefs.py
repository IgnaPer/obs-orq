"""Preferencias del dashboard. ``prefs.json`` es el único archivo que la app escribe (ver CLAUDE.md)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FILENAME = "prefs.json"
LANGS = ("es", "en")
BOOLS = ("privacy", "compact", "closed", "pin")


def defaults(privacy: bool = False, closed: bool = False) -> dict[str, Any]:
    return {"lang": "es", "privacy": bool(privacy), "compact": False, "closed": bool(closed), "pin": False}


def valid(name: str, value: Any) -> bool:
    if name == "lang":
        return value in LANGS
    return name in BOOLS and isinstance(value, bool)


class Prefs:
    def __init__(self, directory: Path, privacy: bool = False, closed: bool = False) -> None:
        self.path = Path(directory) / FILENAME
        self.values = defaults(privacy, closed)
        self._load()

    def _load(self) -> None:
        try:
            with open(self.path, "rb") as f:
                data = json.loads(f.read(64 * 1024))
        except (OSError, ValueError):
            return  # ausente, ilegible o corrupto: defaults
        if isinstance(data, dict):
            for k, v in data.items():
                if valid(k, v):
                    self.values[k] = v

    def get(self) -> dict[str, Any]:
        return dict(self.values)

    def set(self, name: str, value: Any) -> bool:
        """Valida, guarda en memoria y escribe prefs.json. False si el valor no es válido."""
        if not valid(name, value):
            return False
        self.values[name] = value
        self._save()
        return True

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.values, f, indent=2)
        except OSError:
            pass  # sin permisos de escritura: las preferencias siguen vivas en memoria
