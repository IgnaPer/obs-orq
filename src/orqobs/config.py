from __future__ import annotations

import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_REDACT = [r"[\w.+-]+@[\w-]+\.[\w.]+", r"\b\d{1,3}(\.\d{1,3}){3}\b", r"\d{8,}"]


@dataclass
class Config:
    refresh_seconds: float = 2.0
    idle_after_minutes: float = 30.0
    show_closed: bool = False
    privacy_mode: bool = False
    wait_alert_minutes: float = 5.0
    codex_window_hours: float = 24.0
    codex_live_minutes: float = 120.0
    aliases: dict[str, str] = field(default_factory=dict)
    redact_patterns: list[str] = field(default_factory=lambda: list(DEFAULT_REDACT))

    def __post_init__(self) -> None:
        self._compiled: list[re.Pattern[str]] | None = None

    def redact(self, text: str) -> str:
        if self._compiled is None:
            self._compiled = []
            for p in self.redact_patterns:
                try:
                    self._compiled.append(re.compile(p))
                except re.error:
                    pass
        for rx in self._compiled:
            text = rx.sub("***", text)
        return text

    def alias_for(self, cwd: str) -> str:
        """Alias por prefijo de cwd (sin distinguir mayúsculas en Windows); gana el prefijo más largo."""
        if not cwd:
            return ""
        ci = sys.platform == "win32"
        sep = "\\" if ci else "/"

        def norm(x: str) -> str:
            x = x.lower() if ci else x
            return x.replace("/", sep).rstrip("\\/")
        c = norm(cwd)
        best, best_len = "", -1
        for prefix, alias in self.aliases.items():
            p = norm(prefix)
            if c == p or c.startswith(p + sep):
                if len(p) > best_len:
                    best, best_len = alias, len(p)
        return best


def config_dir(config_path: str | Path | None = None) -> Path:
    """Directorio de config de la app (donde vive config.toml y, único archivo que se escribe, prefs.json)."""
    return (Path(config_path) if config_path else default_config_path()).parent


def default_config_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "orqobs" / "config.toml"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "orqobs" / "config.toml"


def load_config(path: str | Path | None = None) -> Config:
    p = Path(path) if path else default_config_path()
    try:
        with open(p, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        return Config()
    except (OSError, ValueError) as e:  # TOMLDecodeError y UnicodeDecodeError son ValueError
        print(f"aviso: no pude leer la configuración ({type(e).__name__}); uso los valores por defecto",
              file=sys.stderr)
        return Config()
    cfg = Config()
    try:
        cfg.refresh_seconds = float(data.get("refresh_seconds", cfg.refresh_seconds))
        cfg.idle_after_minutes = float(data.get("idle_after_minutes", cfg.idle_after_minutes))
        cfg.wait_alert_minutes = float(data.get("wait_alert_minutes", cfg.wait_alert_minutes))
        cfg.codex_window_hours = float(data.get("codex_window_hours", cfg.codex_window_hours))
        cfg.codex_live_minutes = float(data.get("codex_live_minutes", cfg.codex_live_minutes))
    except (TypeError, ValueError):
        pass
    cfg.show_closed = bool(data.get("show_closed", cfg.show_closed))
    cfg.privacy_mode = bool(data.get("privacy_mode", cfg.privacy_mode))
    al = data.get("aliases")
    if isinstance(al, dict):
        cfg.aliases = {str(k): str(v) for k, v in al.items()}
    pats = (data.get("redact") or {}).get("patterns") if isinstance(data.get("redact"), dict) else None
    if isinstance(pats, list):
        cfg.redact_patterns = [str(x) for x in pats]
    return cfg
