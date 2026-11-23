"""Lectura de la cola de un archivo (modo 'rb'), tolerante a líneas cortadas."""
from __future__ import annotations

import json
import re
from typing import Any, Callable

# Líneas con identificadores de cuenta: se descartan antes de json.loads (nunca se materializan)
_SKIP = re.compile(rb'"type"\s*:\s*"session-owner"')

START_WINDOW = 256 * 1024
MAX_WINDOW = 4 * 1024 * 1024

bytes_read = 0  # contador acumulado (lo usan los tests para verificar que solo se lee la cola)


def read_tail_bytes(path: str, size: int, window: int) -> tuple[bytes, bool]:
    """Devuelve (bytes, truncado_al_inicio). Abre en 'rb' y lee a lo sumo `window` bytes."""
    global bytes_read
    with open(path, "rb") as f:
        if size <= window:
            data, truncated = f.read(size), False
        else:
            f.seek(size - window)
            data, truncated = f.read(window), True
    bytes_read += len(data)
    return data, truncated


def parse_lines(data: bytes, drop_first: bool) -> list[dict[str, Any]]:
    """Parsea JSONL; descarta la primera línea si la ventana empezó a mitad, y las que no parsean."""
    lines = data.split(b"\n")
    if drop_first and lines:
        lines = lines[1:]
    out: list[dict[str, Any]] = []
    for raw in lines:
        raw = raw.strip()
        if not raw or _SKIP.search(raw):
            continue
        try:
            obj = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            continue  # línea cortada o inválida (típicamente la última)
        if isinstance(obj, dict):
            out.append(obj)
    return out


def read_records(path: str, size: int, done: Callable[[list[dict[str, Any]]], bool],
                 start: int = START_WINDOW, maximum: int = MAX_WINDOW) -> list[dict[str, Any]]:
    """Lee la cola con ventana creciente hasta que `done(records)` sea verdadero o se llegue al máximo."""
    window = start
    while True:
        data, truncated = read_tail_bytes(path, size, window)
        recs = parse_lines(data, truncated)
        if not truncated or done(recs) or window >= maximum:
            return recs
        window = min(window * 2, maximum)
