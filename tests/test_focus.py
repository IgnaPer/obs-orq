from __future__ import annotations

import asyncio
import json
import pathlib
import subprocess
import sys
from types import SimpleNamespace

from conftest import NOW_S

from orqobs import focus
from orqobs.adapters.claude import ClaudeAdapter
from orqobs.config import Config
from orqobs.model import SessionInfo
from orqobs.tui import DETACHED_PROCESS, OrqobsApp, pick_cursor, row_key


class FakeApi:
    """Win32 simulado: ninguna ventana real."""

    def __init__(self, **kw):
        self.attach_ok = kw.get("attach_ok", True)
        self.console = kw.get("console", 100)
        self.visible = kw.get("visible", {100: True})
        self.owner = kw.get("owner", {})
        self.root_owner = kw.get("root_owner", {})
        self.classes = kw.get("classes", {})
        self.windows = kw.get("windows", [])
        self.win_pid = kw.get("win_pid", {})
        self.ancestors = kw.get("ancestors", [1])
        self.iconic = kw.get("iconic", False)
        self.fg_results = list(kw.get("fg_results", [True]))
        self.fg_window = kw.get("fg_window", 555)
        self.console_raises = kw.get("console_raises", False)
        self.calls: list[tuple] = []

    def _c(self, *a):
        self.calls.append(a)

    def attach_console(self, pid):
        self._c("attach", pid)
        return self.attach_ok

    def get_console_window(self):
        if self.console_raises:
            raise OSError("boom")
        return self.console

    def free_console(self):
        self._c("free")

    def get_window(self, h, cmd):
        return self.owner.get(h, 0)

    def get_ancestor(self, h, f):
        return self.root_owner.get(h, 0)

    def is_visible(self, h):
        return self.visible.get(h, False)

    def is_iconic(self, h):
        return self.iconic

    def class_name(self, h):
        return self.classes.get(h, "ConsoleWindowClass")

    def window_pid(self, h):
        return self.win_pid.get(h, 0)

    def window_thread(self, h):
        return 7

    def enum_windows(self):
        return self.windows

    def get_foreground_window(self):
        return self.fg_window

    def current_thread_id(self):
        return 3

    def ancestor_pids(self, pid):
        return self.ancestors

    def show_window(self, h, cmd):
        self._c("show", h, cmd)

    def set_foreground(self, h):
        self._c("setfg", h)
        return self.fg_results.pop(0) if self.fg_results else False

    def bring_to_top(self, h):
        self._c("top", h)

    def attach_thread_input(self, a, b, attach):
        self._c("ati", a, b, attach)
        return True

    def switch_to_this_window(self, h, alt):
        self._c("switch", h)


# 1. elección de ventana
def test_classic_console_is_its_own_window():
    api = FakeApi(console=100, visible={100: True})
    r, code = focus.run(1, dry_run=True, api=api, platform="win32")
    assert code == 0 and r["hwnd"] == 100 and r["via"] == "consola" and r["visible"]


def test_hidden_pseudo_window_uses_owner():
    api = FakeApi(console=100, visible={100: False, 200: True}, owner={100: 200},
                  classes={200: "CASCADIA_HOSTING_WINDOW_CLASS"})
    r, _ = focus.run(1, dry_run=True, api=api, platform="win32")
    assert r["hwnd"] == 200 and r["cls"] == "CASCADIA_HOSTING_WINDOW_CLASS" and r["via"] == "consola"


def test_visible_pseudo_console_window_still_uses_owner():
    api = FakeApi(console=100, visible={100: True, 200: True}, owner={100: 200},
                  classes={100: "PseudoConsoleWindow", 200: "CASCADIA_HOSTING_WINDOW_CLASS"})
    r, _ = focus.run(1, dry_run=True, api=api, platform="win32")
    assert r["hwnd"] == 200


def test_hidden_pseudo_window_falls_back_to_root_owner():
    api = FakeApi(console=100, visible={100: False, 300: True}, root_owner={100: 300})
    r, _ = focus.run(1, dry_run=True, api=api, platform="win32")
    assert r["hwnd"] == 300


def test_attach_failure_uses_ancestors():
    api = FakeApi(attach_ok=False, ancestors=[10, 20, 30], windows=[400, 500],
                  visible={400: True, 500: True}, win_pid={400: 30, 500: 20})
    r, code = focus.run(10, dry_run=True, api=api, platform="win32")
    assert code == 0 and r["via"] == "ancestros" and r["hwnd"] == 500  # el ancestro más cercano


def test_own_console_released_and_retry():
    api = FakeApi()
    attempts = []
    orig = api.attach_console

    def flaky(pid):
        attempts.append(1)
        return len(attempts) > 1 and orig(pid)

    api.attach_console = flaky
    r, code = focus.run(1, dry_run=True, api=api, platform="win32")
    assert code == 0 and len(attempts) == 2 and api.calls.count(("free",)) == 2


def test_ancestors_skip_pseudoconsole_windows():
    api = FakeApi(attach_ok=False, ancestors=[10, 20], windows=[400, 500], visible={400: True, 500: True},
                  win_pid={400: 10, 500: 20}, classes={400: "PseudoConsoleWindow", 500: "CASCADIA_HOSTING_WINDOW_CLASS"})
    r, _ = focus.run(10, dry_run=True, api=api, platform="win32")
    assert r["hwnd"] == 500


def test_nothing_found():
    api = FakeApi(attach_ok=False, ancestors=[10])
    r, code = focus.run(10, dry_run=True, api=api, platform="win32")
    assert code == 1 and not r["ok"] and r["error"]


def test_dry_run_brings_nothing_and_prints_no_title():
    api = FakeApi()
    r, _ = focus.run(1, dry_run=True, api=api, platform="win32")
    assert not any(c[0] in ("setfg", "show", "top", "switch", "ati") for c in api.calls)
    assert set(r) == {"ok", "hwnd", "cls", "via", "visible", "error"}


# 2. liberación garantizada
def test_free_console_always_called():
    api = FakeApi(console_raises=True)
    r, code = focus.run(1, api=api, platform="win32")
    assert ("free",) in api.calls and code == 1 and not r["ok"]
    api = FakeApi()
    focus.run(1, api=api, platform="win32")
    assert api.calls.count(("free",)) == 1


def test_thread_input_always_detached():
    api = FakeApi(fg_results=[False, False])

    def bad_top(h):
        raise OSError("boom")

    api.bring_to_top = bad_top
    r, code = focus.run(1, api=api, platform="win32")
    ati = [c for c in api.calls if c[0] == "ati"]
    assert [c[3] for c in ati] == [True, False] and code == 1


def test_foreground_fallback_chain():
    api = FakeApi(iconic=True, fg_results=[False, False])
    r, code = focus.run(1, api=api, platform="win32")
    names = [c[0] for c in api.calls]
    assert ("show", 100, focus.SW_RESTORE) in api.calls
    assert "ati" in names and "top" in names and names[-1] == "switch" and code == 0


# 5. sin Windows
def test_not_supported_elsewhere():
    r, code = focus.run(1, api=object(), platform="linux")
    assert r["error"] == "no soportado" and code == 1


# 6. nada de teclas simuladas
def test_source_has_no_input_simulation():
    banned = ["keybd" + "_event", "Send" + "Input", "PostMessage", "SendMessage", "mouse" + "_event"]
    src = pathlib.Path(__file__).resolve().parent.parent / "src"
    for f in src.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        for b in banned:
            assert b not in text, (f.name, b)


# TUI
def _session(tool, pid, state="esperándote"):
    return SessionInfo(tool=tool, session_id=f"id{pid}", pid=pid, state=state)


def test_row_key_and_cursor():
    assert row_key(_session("claude", 5)) == "claude:5:id5"
    assert pick_cursor(["a", "b", "c"], 1, ["c", "b", "a"]) == 1
    assert pick_cursor(["a", "b", "c"], 2, ["c", "b", "a"]) == 0   # misma sesión, otro lugar
    assert pick_cursor(["a", "b", "c"], 1, ["a", "c"]) == 1       # desapareció: fila más cercana
    assert pick_cursor(["a", "b", "c"], 2, ["a"]) == 0
    assert pick_cursor([], 0, ["a"]) == 0


def test_enter_launches_helper_detached(home, monkeypatch):
    home.registry(4242, "abcdef123456", status="busy")
    home.registry(4343, "zzzzzz123456", status="busy")
    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        return SimpleNamespace(stdout=json.dumps({"ok": True}).encode(), returncode=0)

    monkeypatch.setattr("orqobs.tui.subprocess.run", fake_run)

    async def go():
        app = OrqobsApp([ClaudeAdapter(home.root, Config())], Config())
        async with app.run_test() as pilot:
            await pilot.pause(0.5)
            await pilot.press("enter")
            await pilot.pause(0.5)
            first = app._keys[app.query_one("DataTable").cursor_row]
            return first

    key = asyncio.run(go())
    assert len(calls) == 1
    cmd, kw = calls[0]
    assert cmd[-1] == key.split(":")[1] and cmd[1:3] == ["-m", "orqobs.focus"]
    assert kw["creationflags"] == DETACHED_PROCESS and kw["timeout"] == 5


def test_enter_on_closed_session_launches_nothing(home, alive, monkeypatch):
    home.registry(4242, "abcdef123456", status="busy")
    alive["dead"].add(4242)
    calls = []
    monkeypatch.setattr("orqobs.tui.subprocess.run", lambda *a, **k: calls.append(a))
    cfg = Config(show_closed=True)

    async def go():
        app = OrqobsApp([ClaudeAdapter(home.root, cfg)], cfg)
        async with app.run_test() as pilot:
            await pilot.pause(0.5)
            await pilot.press("enter")
            await pilot.pause(0.3)

    asyncio.run(go())
    assert calls == []


def test_cursor_stays_on_session_across_refreshes(home):
    home.registry(1, "aaaaaaaa1", status="busy")
    home.registry(2, "bbbbbbbb2", status="busy", statusUpdatedAt=(NOW_S - 600) * 1000)

    async def go():
        app = OrqobsApp([ClaudeAdapter(home.root, Config())], Config())
        async with app.run_test() as pilot:
            await pilot.pause(0.5)
            table = app.query_one("DataTable")
            table.move_cursor(row=1)
            before = app._keys[1]
            # cambia el orden: la sesión 2 pasa a ser la más reciente
            home.registry(2, "bbbbbbbb2", status="busy")
            home.registry(1, "aaaaaaaa1", status="busy", statusUpdatedAt=(NOW_S - 600) * 1000)
            app.action_refresh()
            await pilot.pause(0.6)
            return before, app._keys[table.cursor_row]

    before, after = asyncio.run(go())
    assert before == after
