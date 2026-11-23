"""Helpers de tests: todo con home falso en tmp_path; fixtures 100 % inventadas."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from orqobs.adapters import claude as claude_mod

NOW_S = int(time.time())


class FakeHome:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.sessions = root / ".claude" / "sessions"
        self.projects = root / ".claude" / "projects" / "demo-proyecto"
        self.sessions.mkdir(parents=True)
        self.projects.mkdir(parents=True)

    def registry(self, pid: int, sid: str, **kw) -> Path:
        data = {"pid": pid, "sessionId": sid, "cwd": r"C:\demo\proyecto", "name": "Sesion demo",
                "nameSource": "derived", "status": "idle", "statusUpdatedAt": NOW_S * 1000,
                "kind": "interactive", "entrypoint": "cli"}
        data.update(kw)
        p = self.sessions / f"{pid}.json"
        p.write_text(json.dumps(data), encoding="utf-8")
        return p

    def transcript(self, sid: str, lines: list, tail: str = "") -> Path:
        p = self.projects / f"{sid}.jsonl"
        body = "\n".join(l if isinstance(l, str) else json.dumps(l) for l in lines) + "\n" + tail
        p.write_text(body, encoding="utf-8")
        return p


def user(text, **kw) -> dict:
    return {"type": "user", "message": {"role": "user", "content": text}, "isSidechain": False, **kw}


def assistant(blocks: list, **kw) -> dict:
    return {"type": "assistant", "message": {"role": "assistant", "content": blocks}, "isSidechain": False, **kw}


def tool_use(name: str, inp: dict) -> dict:
    return {"type": "tool_use", "id": "t1", "name": name, "input": inp}


@pytest.fixture
def home(tmp_path) -> FakeHome:
    return FakeHome(tmp_path)


@pytest.fixture(autouse=True)
def alive(monkeypatch):
    """Por defecto todos los pids están vivos; los tests cambian el set si hace falta."""
    state = {"dead": set()}
    monkeypatch.setattr(claude_mod.psutil, "pid_exists", lambda pid: pid not in state["dead"])
    return state
