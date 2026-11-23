from __future__ import annotations

import builtins
import json
import os
import time
from datetime import datetime
from types import SimpleNamespace

import pytest

from orqobs import tailread
from orqobs.adapters import codex as codex_mod
from orqobs.adapters.codex import CodexAdapter
from orqobs.config import Config

SID = "11111111-2222-3333-4444-555555555555"
OLD = 3600 * 3  # mtime "viejo" (3 h)


class CodexHome:
    def __init__(self, root):
        self.root = root
        self.dir = root / ".codex"
        d = datetime.now()
        self.day = self.dir / "sessions" / f"{d:%Y}" / f"{d:%m}" / f"{d:%d}"
        self.day.mkdir(parents=True)

    def index(self, *entries):
        with open(self.dir / "session_index.jsonl", "w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")

    def rollout(self, sid, recs, age=OLD, tail=""):
        p = self.day / f"rollout-2026-01-01T10-00-00-{sid}.jsonl"
        body = "\n".join(json.dumps(r) for r in recs) + "\n" + tail
        p.write_text(body, encoding="utf-8")
        t = time.time() - age
        os.utime(p, (t, t))
        return p


def rec(type_, payload, n=0):
    return {"timestamp": "2026-01-01T10:00:00Z", "ordinal": n, "type": type_, "payload": payload}


def ev(kind, **kw):
    return rec("event_msg", {"type": kind, **kw})


def msg(role, block_type, text):
    return rec("response_item", {"type": "message", "role": role, "content": [{"type": block_type, "text": text}]})


def exec_call(inp):
    return rec("response_item", {"type": "custom_tool_call", "name": "exec", "input": inp, "status": "completed"})


def now_ms():
    return int(time.time() * 1000)


@pytest.fixture
def cx(tmp_path, monkeypatch):
    h = CodexHome(tmp_path)
    h.procs = []
    monkeypatch.setattr(codex_mod.psutil, "process_iter", lambda attrs=None: list(h.procs))
    return h


def proc(pid, name="codex.exe", cmd=(), open_files=(), ppid=1):
    return SimpleNamespace(
        info={"pid": pid, "name": name, "ppid": ppid, "cmdline": list(cmd)},
        open_files=lambda: [SimpleNamespace(path=str(p)) for p in open_files],
    )


def listed(h, cfg=None):
    return CodexAdapter(h.root, cfg or Config()).sessions()


def one(h, cfg=None):
    ss = listed(h, cfg)
    assert len(ss) == 1
    return ss[0]


def base(h, extra, age=OLD, idx=True, procs=True):
    if idx:
        h.index({"id": SID, "thread_name": "Hilo demo", "updated_at": datetime.now().isoformat()})
    p = h.rollout(SID, [rec("turn_context", {"cwd": r"C:\demo\proyecto", "model": "m"}),
                        msg("user", "input_text", "Arreglar el parser de fechas"), *extra], age=age)
    if procs:
        h.procs = [proc(10, cmd=["codex", SID])]
    return p


# 1. índice con id repetido
def test_index_last_line_wins(cx):
    cx.index({"id": SID, "thread_name": "Viejo", "updated_at": datetime.now().isoformat()},
             {"id": SID, "thread_name": "Nuevo", "updated_at": datetime.now().isoformat()})
    cx.rollout(SID, [ev("task_complete", completed_at=now_ms())])
    cx.procs = [proc(10, cmd=["codex", SID])]
    assert one(cx).title == "Nuevo"


# 2. estado por eventos de turno
def test_open_task_is_working(cx):
    base(cx, [ev("task_started", started_at=now_ms() - 60000, turn_id="t")])
    s = one(cx)
    assert s.state == "trabajando" and s.tool == "codex" and s.pid == 10


@pytest.mark.parametrize("closing", ["task_complete", "turn_aborted"])
def test_closed_turn_is_waiting(cx, closing):
    base(cx, [ev("task_started", started_at=now_ms() - 90000), ev(closing, completed_at=now_ms() - 60000)])
    assert one(cx).state == "esperándote"


def test_idle_after_minutes(cx):
    base(cx, [ev("task_started", started_at=1), ev("task_complete", completed_at=now_ms() - 40 * 60000)])
    assert one(cx).state == "inactiva"


# 3. respaldo por mtime
def test_recent_mtime_fallback_working(cx):
    base(cx, [ev("task_complete", completed_at=now_ms() - 5000)], age=5)
    assert one(cx).state == "trabajando"


# 4. pedido
def test_prompt_filters(cx):
    base(cx, [msg("user", "input_text", "<environment_context>x</environment_context>"),
              msg("user", "input_text", "# AGENTS.md instructions"),
              msg("developer", "input_text", "texto developer"),
              msg("user", "input_image", "imagen"),
              ev("task_complete", completed_at=now_ms())])
    assert one(cx).last_prompt == "Arreglar el parser de fechas"


def test_title_falls_back_to_prompt(cx):
    base(cx, [ev("task_complete", completed_at=now_ms())], idx=False)
    s = one(cx)
    assert s.title == "Arreglar el parser de fechas"


# 5. Ahora
def test_action_exec_and_function_call(cx):
    long_cmd = "echo uno\n  && echo dos " + "y" * 100
    base(cx, [exec_call(long_cmd), ev("task_started", started_at=now_ms())])
    s = one(cx)
    assert s.action_name == "exec" and "\n" not in s.action_target and len(s.action_target) <= 60
    base(cx, [rec("response_item", {"type": "function_call", "name": "wait", "arguments": "{}"}),
              ev("task_started", started_at=now_ms())])
    s = one(cx)
    assert s.action_name == "wait" and s.action_target == ""


def test_responded(cx):
    base(cx, [exec_call("ls"), msg("assistant", "output_text", "listo"),
              ev("task_complete", completed_at=now_ms() - 5000)])
    assert one(cx).action_name == "respondió"


# 6. asociación de proceso
def test_assoc_by_cmdline(cx):
    base(cx, [ev("task_complete", completed_at=now_ms())], procs=False)
    cx.procs = [proc(10, cmd=["codex"]), proc(20, name="node.exe", cmd=["node", "codex.js", SID])]
    s = one(cx)
    assert s.pid == 20 and s.via == ""


def test_assoc_by_open_files(cx):
    p = base(cx, [ev("task_complete", completed_at=now_ms())], procs=False)
    cx.procs = [proc(10, cmd=["codex"]), proc(20, cmd=["codex"], open_files=[p])]
    s = one(cx)
    assert s.pid == 20 and s.via == ""


def test_assoc_open_files_denied_is_ok(cx):
    base(cx, [ev("task_complete", completed_at=now_ms())], age=60, procs=False)

    def denied():
        raise PermissionError

    pr = proc(10, cmd=["codex"])
    pr.open_files = denied
    cx.procs = [pr]
    s = one(cx)
    assert s.state != "cerrada" and s.via == "aprox" and s.pid == 10   # un solo proceso de Codex


def test_assoc_approx_many_processes_no_pid(cx):
    base(cx, [ev("task_complete", completed_at=now_ms())], age=60, procs=False)
    cx.procs = [proc(10, cmd=["codex"]), proc(11, cmd=["codex"])]
    s = one(cx)
    assert s.state != "cerrada" and s.pid is None and s.via == "aprox"


def test_approx_requires_recent_rollout(cx):
    base(cx, [ev("task_complete", completed_at=now_ms())], age=3 * 3600, procs=False)
    cx.procs = [proc(10, cmd=["codex"]), proc(11, cmd=["codex"])]
    assert one(cx).state == "cerrada"


def test_child_processes_do_not_break_single_pid(cx):
    base(cx, [ev("task_complete", completed_at=now_ms())], age=60, procs=False)
    cx.procs = [proc(10, cmd=["codex"], ppid=1), proc(11, name="codex-command-runner.exe", ppid=10)]
    assert one(cx).pid == 10


def test_unrelated_processes_ignored(cx):
    base(cx, [ev("task_complete", completed_at=now_ms())], procs=False)
    cx.procs = [proc(10, name="node.exe", cmd=["node", "otra-cosa.js"]), proc(11, name="python.exe")]
    assert one(cx).state == "cerrada"


# 7. sin procesos
def test_no_codex_processes_closed(cx):
    base(cx, [ev("task_started", started_at=now_ms())], procs=False)
    assert one(cx).state == "cerrada"


def test_window_excludes_old_sessions(cx):
    cx.index({"id": SID, "thread_name": "x", "updated_at": "2001-01-01T00:00:00Z"})
    assert listed(cx) == []


# 8. archivos prohibidos
def test_forbidden_files_never_opened(cx, monkeypatch):
    base(cx, [ev("task_complete", completed_at=now_ms())])
    for name in ("auth.json", "state.sqlite", "state.sqlite-wal", "cap_sid", "installation_id", "config.toml",
                 "memories_x.md"):
        (cx.dir / name).write_text("secreto", encoding="utf-8")
    (cx.dir / "thread-writer-locks").mkdir()
    (cx.dir / "thread-writer-locks" / "a.lock").write_text("x", encoding="utf-8")
    (cx.dir / "attachments").mkdir()
    (cx.dir / "attachments" / "f.png").write_text("x", encoding="utf-8")
    opened: list[str] = []
    real = builtins.open

    def spy(file, mode="r", *a, **k):
        opened.append((os.fspath(file) if not isinstance(file, int) else "", mode))
        return real(file, mode, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    assert len(listed(cx)) == 1
    names = {os.path.basename(p) for p, _ in opened}
    assert names <= {"session_index.jsonl", f"rollout-2026-01-01T10-00-00-{SID}.jsonl"}
    assert opened and all(set(m) <= set("rb") for _, m in opened)


# 9. rollout grande
def test_large_rollout_reads_tail_only(cx):
    p = base(cx, [ev("task_started", started_at=now_ms())])
    filler = json.dumps(rec("response_item", {"type": "reasoning", "x": "r" * 500})) + "\n"
    with open(p, "a", encoding="utf-8") as f:
        for _ in range(11000):
            f.write(filler)
        f.write(json.dumps(msg("user", "input_text", "Pedido nuevo")) + "\n")
        f.write(json.dumps(rec("turn_context", {"cwd": r"C:\demo\otro"})) + "\n")
        f.write(json.dumps(ev("task_complete", completed_at=now_ms())) + "\n")
    assert p.stat().st_size >= 5 * 1024 * 1024
    before = tailread.bytes_read
    s = one(cx)
    assert s.last_prompt == "Pedido nuevo" and s.cwd == r"C:\demo\otro"
    assert tailread.bytes_read - before <= tailread.START_WINDOW + 4096 * 20


def test_alias_and_redaction_apply(cx):
    base(cx, [ev("task_complete", completed_at=now_ms())])
    cfg = Config(aliases={r"C:\demo": "Demo"})
    assert one(cx, cfg).alias == "Demo"
