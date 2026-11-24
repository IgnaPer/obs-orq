#!/usr/bin/env python3
"""Hook de fugas: revisa el contenido *staged* (o todo lo versionado con --all).

Los patrones se arman concatenando partes para que este archivo no se marque
a si mismo. La lista local de terminos (blocklist) vive fuera del repo y nunca
se imprime: se informa solo ``archivo:linea -> termino #N``.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

# --- patrones (partes concatenadas a proposito) ---------------------------
SECRETS = [
    ("clave API", re.compile(r"\bs" + r"k-ant-")),
    ("clave tipo sk", re.compile(r"\bs" + r"k-[A-Za-z0-9_-]{8,}")),
    ("token GitHub", re.compile(r"\bgh" + r"p_[A-Za-z0-9]{6,}")),
    ("clave AWS", re.compile(r"\bAK" + r"IA[0-9A-Z]{16}")),
    ("clave privada", re.compile(r"-----BEGIN .*PRI" + r"VATE KEY-----")),
    ("password", re.compile(r"pass" + r"word\s*[=:]", re.IGNORECASE)),
]
_OCT = r"\d{1,3}"
PRIVATE_IP = re.compile(
    r"(?<![\d.])(?:10\." + _OCT + r"\." + _OCT + r"\." + _OCT
    + r"|172\.(?:1[6-9]|2\d|3[01])\." + _OCT + r"\." + _OCT
    + r"|192\.168\." + _OCT + r"\." + _OCT + r")(?![\d.])"
)
EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
EMAIL_OK_DOMAINS = {"example.com", "example.org"}
EMAIL_OK_LOCAL = ("noreply", "no-reply")
EMAIL_OK_SUFFIX = ("users.noreply.github.com",)
USER_PATHS = [
    re.compile(r"[A-Za-z]:[\\/]+Us" + r"ers[\\/]+([^\\/\s<>\"'`*]+)"),
    re.compile(r"/ho" + r"me/([^/\s<>\"'`*]+)"),
]
USER_OK = {"<usuario>", "usuario", "demo"}


def blocklist_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "orqobs" / "blocklist.txt"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "orqobs" / "blocklist.txt"


def load_blocklist() -> list[str] | None:
    p = blocklist_path()
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError:
        return None
    return [t.strip().lower() for t in raw.splitlines() if t.strip()]


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def file_list(all_files: bool) -> list[str]:
    if all_files:
        out = git("ls-files", "-z")
    else:
        out = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    return [n for n in out.decode("utf-8", "replace").split("\0") if n]


def staged_text(path: str) -> str | None:
    try:
        data = git("show", ":" + path)
    except subprocess.CalledProcessError:
        return None
    if b"\0" in data[:8192]:
        return None  # binario
    return data.decode("utf-8", "replace")


def scan(path: str, text: str, blocklist: list[str]) -> list[str]:
    problems: list[str] = []
    for n, line in enumerate(text.splitlines(), 1):
        for label, rx in SECRETS:
            if rx.search(line):
                problems.append(f"{path}:{n} -> {label}")
        if PRIVATE_IP.search(line):
            problems.append(f"{path}:{n} -> IPv4 privada")
        for m in EMAIL.finditer(line):
            local = m.group(0).split("@", 1)[0].lower()
            dom = m.group(1).lower()
            if dom in EMAIL_OK_DOMAINS or local in EMAIL_OK_LOCAL or dom.endswith(EMAIL_OK_SUFFIX):
                continue
            problems.append(f"{path}:{n} -> email")
        for rx in USER_PATHS:
            for m in rx.finditer(line):
                if m.group(1).lower() not in USER_OK:
                    problems.append(f"{path}:{n} -> ruta con usuario")
        low = line.lower()
        for i, term in enumerate(blocklist, 1):
            if term in low:
                problems.append(f"{path}:{n} -> término #{i}")
    return problems


def scan_idents(blocklist: list[str]) -> list[str]:
    """Identidad de autor y committer que usaria el commit (``git var``)."""
    problems: list[str] = []
    for var, label in (("GIT_AUTHOR_IDENT", "identidad de autor"), ("GIT_COMMITTER_IDENT", "identidad de committer")):
        try:
            text = git("var", var).decode("utf-8", "replace")
        except (subprocess.CalledProcessError, OSError):
            continue
        problems += scan(label, text, blocklist)
    return problems


def scan_message(path: str, blocklist: list[str]) -> list[str]:
    """Mensaje de commit (archivo que pasa git al hook commit-msg); ignora las lineas de comentario."""
    try:
        raw = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    text = chr(10).join(ln for ln in raw.splitlines() if not ln.startswith("#"))
    return scan("mensaje de commit", text, blocklist)


def report(problems: list[str]) -> int:
    if problems:
        print("Posibles fugas (commit bloqueado):", file=sys.stderr)
        for p in problems:
            print("  " + p, file=sys.stderr)
        return 1
    return 0


def main(argv: list[str]) -> int:
    all_files = "--all" in argv
    blocklist = load_blocklist()
    if blocklist is None:
        print("aviso: no hay blocklist local; se omite ese chequeo", file=sys.stderr)
        blocklist = []
    if "--msg" in argv:
        i = argv.index("--msg")
        return report(scan_message(argv[i + 1], blocklist) if i + 1 < len(argv) else [])
    problems: list[str] = []
    if not all_files:
        problems += scan_idents(blocklist)
    for path in file_list(all_files):
        text = staged_text(path)
        if text is not None:
            problems += scan(path, text, blocklist)
    if problems:
        print("Posibles fugas (commit bloqueado):", file=sys.stderr)
        for p in problems:
            print("  " + p, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
