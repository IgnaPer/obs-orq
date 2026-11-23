from __future__ import annotations

import asyncio
import json
import os
import runpy
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from textual.widgets import DataTable

from orqobs import tailread, tui
from orqobs.__main__ import main
from orqobs.adapters import claude, codex
from orqobs.config import Config
from orqobs.model import SessionInfo


NOW = datetime(2026, 1, 5, 12, 0)
SID = "11111111-2222-4333-8444-555555555555"


def field(obj, name):
    return getattr(obj, name, None)


def json_lines(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record) + "\n")
    return path


def registry(home, pid, sid, **extra):
    return json_lines(
        home / ".claude" / "sessions" / f"{pid}.json",
        [{"pid": pid, "sessionId": sid, "status": "busy", **extra}],
    )


def transcript(home, sid, records):
    return json_lines(
        home / ".claude" / "projects" / "demo-proyecto" / f"{sid}.jsonl",
        records,
    )


def claude_action(target, name="WebFetch"):
    return {
        "type": "assistant",
        "message": {"content": [{"type": "tool_use", "name": name, "input": target}]},
    }


def context():
    return {"type": "turn_context", "payload": {"cwd": r"C:\demo\proyecto"}}


def codex_prompt():
    return {
        "type": "response_item",
        "payload": {
            "type": "message",
            "role": "user",
            "content": [{"type": "input_text", "text": "Pedido de muestra"}],
        },
    }


def event(kind, **data):
    return {"type": "event_msg", "payload": {"type": kind, **data}}


def rollout(home, sid, records, *, age=60, date=NOW, padding=0):
    day = home / ".codex" / "sessions" / f"{date:%Y}" / f"{date:%m}" / f"{date:%d}"
    path = day / f"rollout-{date:%Y-%m-%dT%H-%M-%S}-{sid}.jsonl"
    if padding:
        day.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as stream:
            stream.seek(padding)
            stream.write(b"\n")
            for record in records:
                stream.write(json.dumps(record).encode("utf-8") + b"\n")
    else:
        json_lines(path, records)
    mtime = (NOW - timedelta(seconds=age)).timestamp()
    os.utime(path, (mtime, mtime))
    return path


def process(pid, *args, open_files=lambda: []):
    return SimpleNamespace(
        info={"pid": pid, "name": "codex.exe", "ppid": 1, "cmdline": ["codex.exe", *args]},
        open_files=open_files,
    )


def codex_processes(monkeypatch, *processes):
    monkeypatch.setattr(codex.psutil, "process_iter", lambda attrs=None: list(processes))


def cli(home, capsys, *, config=None, no_text=True):
    config = config or home / "fixture.toml"
    args = ["--once", "--home", str(home), "--config", str(config)]
    if no_text:
        args.append("--no-text")
    assert main(args) == 0
    return capsys.readouterr().out


async def _click_first_row(session, monkeypatch):
    focused = []

    def focus_spy(pid):
        focused.append(pid)
        return {"ok": True}

    monkeypatch.setattr(tui, "launch_focus", focus_spy)
    cfg = Config(refresh_seconds=30, show_closed=True)
    app = tui.OrqobsApp([SimpleNamespace(sessions=lambda: [session])], cfg)
    async with app.run_test() as pilot:
        await pilot.pause()
        table = app.query_one(DataTable)
        assert table.row_count == 1
        await pilot.click(table, offset=(2, 1))
        await pilot.pause(0.3)
    return focused


def test_A01_click_on_row_requests_focus_with_row_pid(monkeypatch):
    # Reclasificado: la regla 2 de CLAUDE.md permite el foco con Enter o con un clic sobre la fila.
    session = SessionInfo(tool="claude", session_id="demo-sesion", pid=21, state="trabajando")
    assert asyncio.run(_click_first_row(session, monkeypatch)) == [21]


def test_A01_click_on_closed_row_launches_nothing(monkeypatch):
    session = SessionInfo(tool="claude", session_id="demo-sesion", pid=21, state="cerrada")
    assert asyncio.run(_click_first_row(session, monkeypatch)) == []


def test_A02_claude_pid_reused_by_another_process(tmp_path, monkeypatch):
    started = (NOW - timedelta(hours=1)).timestamp()
    registry(tmp_path, 21, "demo-sesion", startedAt=int(started * 1000), procStart=str(int(started)))
    other_process = SimpleNamespace(name=lambda: "editor.exe", create_time=lambda: NOW.timestamp())
    monkeypatch.setattr(claude.psutil, "pid_exists", lambda pid: pid == 21)
    monkeypatch.setattr(claude.psutil, "Process", lambda pid: other_process)
    session, = claude.ClaudeAdapter(tmp_path, now=lambda: NOW).sessions()
    assert field(session, "state") == "cerrada"


def test_A03_codex_malformed_payload_does_not_hide_sessions(tmp_path, monkeypatch, capsys):
    actual_now = datetime.now()
    for sid, records, padding in (
        (SID, [context(), {"type": "response_item", "payload": ["demo"]}, codex_prompt()], 300_000),
        ("22222222-3333-4444-8555-666666666666", [context(), codex_prompt()], 0),
    ):
        path = rollout(tmp_path, sid, records, date=actual_now, padding=padding)
        os.utime(path, (actual_now.timestamp(), actual_now.timestamp()))
    codex_processes(monkeypatch, process(21))
    output = cli(tmp_path, capsys)
    assert SID[:8] in output and "22222222" in output, output


def test_A04_claude_transcript_disappears_after_glob(tmp_path, monkeypatch, capsys):
    registry(tmp_path, 21, "desaparece")
    registry(tmp_path, 22, "permanece")
    stale = transcript(tmp_path, "desaparece", [])
    transcript(tmp_path, "permanece", [])
    real_glob = claude.glob.glob

    def list_and_remove(pattern, **kwargs):
        hits = real_glob(pattern, **kwargs)
        if str(stale) in hits:
            stale.unlink()
        return hits

    monkeypatch.setattr(claude.glob, "glob", list_and_remove)
    monkeypatch.setattr(claude.psutil, "pid_exists", lambda pid: True)
    output = cli(tmp_path, capsys)
    assert not stale.exists(), "la carrera debe ocurrir durante el listado"
    assert "permane" in output, output


def test_A05_codex_two_sessions_with_same_pid_render_as_two_rows(tmp_path, monkeypatch):
    rollout(tmp_path, SID, [context(), codex_prompt()])
    rollout(tmp_path, "22222222-3333-4444-8555-666666666666", [context(), codex_prompt()])
    codex_processes(monkeypatch, process(21, SID))
    cfg = Config(refresh_seconds=30)
    adapter = codex.CodexAdapter(tmp_path, cfg, now=lambda: NOW)

    async def render():
        app = tui.OrqobsApp([adapter], cfg)
        async with app.run_test() as pilot:
            await pilot.pause()
            workers = list(app.workers)
            for worker in workers:
                await worker.wait()
            assert app.query_one(DataTable).row_count == 2

    asyncio.run(render())


def test_A06_leak_hook_rejects_staged_windows_user_path(tmp_path, monkeypatch, capsys):
    source = Path(__file__).resolve().parents[1] / "tools" / "check_leaks.py"
    check_leaks = runpy.run_path(str(source))["main"]
    monkeypatch.setenv("APPDATA", str(tmp_path / "config-demo"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q", "--template="], check=True, capture_output=True)
    sample = tmp_path / "reseña de prueba.txt"
    sample.write_text("\\".join(["C:", "Users", "persona-ficticia", "borrador.txt"]), encoding="utf-8")
    subprocess.run(["git", "add", "--", sample.name], check=True, capture_output=True)
    sample.write_text("Copia de trabajo inocua", encoding="utf-8")
    result = check_leaks([])
    stderr = capsys.readouterr().err
    assert result == 1 and f"{sample.name}:1 -> ruta con usuario" in stderr, (result, stderr)


def test_A07_claude_url_action_contains_only_hostname(tmp_path, monkeypatch):
    registry(tmp_path, 21, "demo-sesion")
    transcript(
        tmp_path, "demo-sesion",
        [claude_action({"url": "https://demo:clave-de-muestra@example.com:8443/ruta"})],
    )
    monkeypatch.setattr(claude.psutil, "pid_exists", lambda pid: True)
    session, = claude.ClaudeAdapter(tmp_path, Config(redact_patterns=[])).sessions()
    assert field(session, "action_target") == "example.com"


def test_A08_action_name_redacted_in_cli(tmp_path, monkeypatch, capsys):
    registry(tmp_path, 21, "demo-sesion")
    transcript(tmp_path, "demo-sesion", [claude_action({}, name="Tool-MARCADEMO")])
    config = tmp_path / "fixture.toml"
    config.write_text('[redact]\npatterns = ["MARCADEMO"]\n', encoding="utf-8")
    monkeypatch.setattr(claude.psutil, "pid_exists", lambda pid: True)
    output = cli(tmp_path, capsys, config=config, no_text=False)
    assert "Tool-***" in output and "MARCADEMO" not in output, output


def test_A09_non_utf8_config_keeps_cli_available(tmp_path, monkeypatch, capsys):
    registry(tmp_path, 21, "demo-sesion")
    config = tmp_path / "fixture.toml"
    config.write_bytes(b'# Config de muestra\n[aliases]\ndemo = "\xff"\n')
    monkeypatch.setattr(claude.psutil, "pid_exists", lambda pid: True)
    assert "demo-ses" in cli(tmp_path, capsys, config=config)


def test_A10_codex_orphan_app_server_is_not_interactive(tmp_path, monkeypatch):
    rollout(tmp_path, SID, [context(), codex_prompt(), event("task_complete")])
    codex_processes(monkeypatch, process(21, "app-server"))
    session, = codex.CodexAdapter(tmp_path, now=lambda: NOW).sessions()
    assert (field(session, "state"), field(session, "pid")) == ("cerrada", None)


def test_A11_open_files_is_shared_across_rollouts_in_each_refresh(tmp_path, monkeypatch):
    for n in range(20):
        sid = f"11111111-2222-4333-8444-{n:012d}"
        rollout(tmp_path, sid, [context(), codex_prompt()], padding=5 * 1024 * 1024)

    calls = []

    def denied():
        calls.append(None)
        raise PermissionError("fixture")

    processes = [process(pid, open_files=denied) for pid in (21, 22, 23)]
    codex_processes(monkeypatch, *processes)
    adapter = codex.CodexAdapter(tmp_path, now=lambda: NOW)
    assert len(adapter.sessions()) == 20
    cold_calls = len(calls)
    before = tailread.bytes_read
    assert len(adapter.sessions()) == 20
    assert tailread.bytes_read == before, "la caché de parseo debe eliminar la lectura en caliente"
    warm_calls = len(calls) - cold_calls
    assert max(cold_calls, warm_calls) <= len(processes), (cold_calls, warm_calls)


def test_A12_codex_open_task_before_initial_tail_is_still_working(tmp_path, monkeypatch):
    started = int((NOW - timedelta(minutes=5)).timestamp())
    rollout(
        tmp_path, SID,
        [event("task_started", started_at=started),
         {"type": "event_msg", "payload": {"type": "ignored_demo", "text": "x" * 300_000}},
         context(), codex_prompt()],
    )
    codex_processes(monkeypatch, process(21, SID))
    session, = codex.CodexAdapter(tmp_path, now=lambda: NOW).sessions()
    assert field(session, "state") == "trabajando"


def test_A13_recent_rollout_in_old_folder_remains_candidate(tmp_path, monkeypatch):
    old_date = NOW - timedelta(days=4)
    rollout(tmp_path, SID, [context(), codex_prompt()], date=old_date)
    json_lines(
        tmp_path / ".codex" / "session_index.jsonl",
        [{"id": SID, "updated_at": old_date.isoformat(), "thread_name": "Hilo demo"}],
    )
    codex_processes(monkeypatch, process(21, SID))
    sessions = codex.CodexAdapter(tmp_path, now=lambda: NOW).sessions()
    assert [field(session, "session_id") for session in sessions] == [SID]


@pytest.mark.skipif(sys.platform != "win32", reason="el lanzador usa cmd.exe")
def test_A14_launcher_propagates_failed_install_to_cmd(tmp_path):
    root = tmp_path / "lanzador con espacios"
    venv = root / ".venv"
    interpreter = venv / "Scripts" / "python.exe"
    interpreter.parent.mkdir(parents=True)
    system32 = Path(os.environ["SystemRoot"]) / "System32"
    # where.exe rechaza estos argumentos sin ejecutar pip ni el monitor.
    shutil.copyfile(system32 / "where.exe", interpreter)
    launcher = root / "observar.bat"
    source = Path(__file__).resolve().parents[1] / "observar.bat"
    shutil.copyfile(source, launcher)
    env = {**os.environ, "PATH": str(system32), "TEMP": str(tmp_path), "TMP": str(tmp_path)}
    probe = subprocess.run(
        [str(interpreter), "-m", "pip", "install", "-e", ".[dev]"],
        cwd=root, env=env, capture_output=True, timeout=5,
    )
    assert probe.returncode != 0, "el sustituto de pip debe fallar"
    shell = system32 / "cmd.exe"
    command = f'"{shell}" /d /s /c ""{launcher}" --once --no-text"'
    launched = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, timeout=5)
    assert not (venv / ".orqobs-installed").exists()
    assert launched.returncode == 1, launched


def test_A15_claude_session_owner_id_is_not_deserialized(tmp_path, monkeypatch):
    registry(tmp_path, 21, "demo-sesion")
    transcript(tmp_path, "demo-sesion", [
        {"type": "session-owner", "accountId": "cuenta-de-muestra"},
        {"type": "user", "message": {"content": "Pedido de muestra"}},
    ])
    real_loads = json.loads
    decoded_ids = []

    def track_loads(*args, **kwargs):
        record = real_loads(*args, **kwargs)
        if isinstance(record, dict) and record.get("type") == "session-owner":
            if "accountId" in record:
                decoded_ids.append(record["accountId"])
        return record

    monkeypatch.setattr(tailread.json, "loads", track_loads)
    monkeypatch.setattr(claude.psutil, "pid_exists", lambda pid: True)
    session, = claude.ClaudeAdapter(tmp_path).sessions()
    assert field(session, "last_prompt") == "Pedido de muestra"
    assert not decoded_ids, "la lectura de JSON materializó el identificador de cuenta"

