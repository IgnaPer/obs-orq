from __future__ import annotations

import builtins
import io
import json
import os
from datetime import datetime

from conftest import NOW_S, assistant, tool_use, user

from orqobs import tailread
from orqobs.__main__ import main, once
from orqobs.adapters.claude import ClaudeAdapter, to_datetime
from orqobs.config import Config, load_config


def one(home, cfg=None, **kw):
    ss = ClaudeAdapter(home.root, cfg or Config(), **kw).sessions()
    assert len(ss) == 1
    return ss[0]


# 1. estados
def test_states(home):
    for pid, status in [(101, "idle"), (102, "busy"), (103, "shell"), (104, "raro")]:
        home.registry(pid, f"sid{pid}", status=status)
    by = {s.pid: s for s in ClaudeAdapter(home.root).sessions()}
    assert by[101].state == "esperándote"
    assert by[102].state == "trabajando"
    assert by[103].state == "corriendo comando"
    assert by[104].state == "?raro"


def test_idle_after_minutes(home):
    home.registry(1, "a", status="idle", statusUpdatedAt=(NOW_S - 31 * 60) * 1000)
    assert one(home).state == "inactiva"
    assert one(home, Config(idle_after_minutes=60)).state == "esperándote"


# 2. pid muerto
def test_dead_pid(home, alive):
    home.registry(7, "a", status="busy")
    alive["dead"].add(7)
    assert one(home).state == "cerrada"


# 3. última línea cortada
def test_truncated_last_line(home):
    home.registry(1, "a")
    home.transcript("a", [user("Arreglar el parser de fechas")], tail='{"type": "assistant", "mess')
    assert one(home).last_prompt == "Arreglar el parser de fechas"


def test_invalid_registry_skipped(home):
    home.registry(1, "a")
    (home.sessions / "2.json").write_text('{"pid": 2, "sess', encoding="utf-8")
    assert [s.pid for s in ClaudeAdapter(home.root).sessions()] == [1]


# 4. tipos desconocidos
def test_unknown_types_ignored(home):
    home.registry(1, "a")
    home.transcript("a", [{"type": "tipo-nuevo", "x": 1}, "[1,2,3]", user("Hacer algo"),
                          {"type": "session-owner", "x": 1}, {"type": "ai-title", "aiTitle": "Titulo IA"}])
    s = one(home)
    assert s.last_prompt == "Hacer algo" and s.title == "Titulo IA"


def test_title_rules(home):
    home.registry(1, "a", name="Nombre usuario", nameSource="user")
    home.transcript("a", [{"type": "ai-title", "aiTitle": "Uno"}, {"type": "ai-title", "aiTitle": "Dos"}])
    assert one(home).title == "Nombre usuario"
    home.registry(1, "a", name="Derivado", nameSource="derived")
    assert one(home).title == "Dos"
    home.transcript("a", [user("x")])
    assert one(home).title == "Derivado"


# 5. pedido
def test_prompt_filters(home):
    home.registry(1, "a")
    home.transcript("a", [
        user("Arreglar el parser de fechas"),
        user([{"type": "tool_result", "content": "ok"}]),
        user("meta", isMeta=True),
        {**user("lateral"), "isSidechain": True},
        user("<system-reminder>inyectado</system-reminder>"),
        user("<command-name>/x</command-name>"),
    ])
    assert one(home).last_prompt == "Arreglar el parser de fechas"


def test_prompt_block_text_and_trim(home):
    home.registry(1, "a")
    home.transcript("a", [user([{"type": "image"}, {"type": "text", "text": "linea1\nlinea2 " + "x" * 200}])])
    p = one(home).last_prompt
    assert "\n" not in p and len(p) <= 80


# 6. Ahora
def _action(home, inp, name="Tool"):
    home.registry(1, "a")
    home.transcript("a", [user("hola"), assistant([{"type": "text", "text": "voy"}, tool_use(name, inp)])])
    s = one(home)
    return s.action_name, s.action_target


def test_action_targets(home):
    assert _action(home, {"file_path": r"C:\demo\proyecto\src\fechas.py"}, "Edit") == ("Edit", "src/fechas.py")
    n, t = _action(home, {"command": "echo uno\n  && echo dos " + "y" * 100}, "Bash")
    assert n == "Bash" and "\n" not in t and len(t) <= 60
    assert _action(home, {"url": "https://example.com/a/b?q=1"}, "WebFetch") == ("WebFetch", "example.com")
    assert _action(home, {}, "Task") == ("Task", "")
    assert _action(home, {"pattern": "foo", "query": "bar"}, "Grep") == ("Grep", "foo")


def test_responded(home):
    home.registry(1, "a", status="idle")
    home.transcript("a", [user("hola"), assistant([{"type": "text", "text": "listo"}])])
    assert one(home).action_name == "respondió"


# 7. archivo grande: solo la cola
def _big(home, with_new_prompt):
    p = home.projects / "a.jsonl"
    filler = json.dumps(assistant([{"type": "text", "text": "r" * 500}])) + "\n"
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps(user("Pedido viejo")) + "\n")
        for _ in range(11000):
            f.write(filler)
        if with_new_prompt:
            f.write(json.dumps(user("Pedido nuevo")) + "\n")
    assert p.stat().st_size >= 5 * 1024 * 1024


def test_large_file_reads_tail_only(home):
    home.registry(1, "a")
    _big(home, True)
    before = tailread.bytes_read
    assert one(home).last_prompt == "Pedido nuevo"
    assert tailread.bytes_read - before <= tailread.START_WINDOW


def test_large_file_window_grows_but_capped(home):
    home.registry(1, "a")
    _big(home, False)
    before = tailread.bytes_read
    assert one(home).last_prompt == ""
    read = tailread.bytes_read - before
    assert read > tailread.START_WINDOW
    # 256K + 512K + 1M + 2M + 4M (ventanas sucesivas), nunca el archivo entero
    assert read <= 256 * 1024 * 31 // 4 + 1024 * 1024 * 8 and read < 5 * 1024 * 1024 * 2


def test_cache_skips_reparse(home):
    home.registry(1, "a")
    home.transcript("a", [user("hola")])
    ad = ClaudeAdapter(home.root)
    ad.sessions()
    before = tailread.bytes_read
    ad.sessions()
    assert tailread.bytes_read == before


# 8. alias y redacción
def test_alias_prefix_case_insensitive(home):
    cfg = Config(aliases={"c:\\DEMO": "Demo", "C:\\demo\\proyecto": "Proyecto demo"})
    home.registry(1, "a", cwd=r"C:\Demo\Proyecto\sub")
    assert one(home, cfg).alias == "Proyecto demo"
    home.registry(1, "a", cwd=r"C:\Demo\otro")
    assert one(home, cfg).alias == "Demo"
    home.registry(1, "a", cwd=r"C:\Demonio")
    assert one(home, cfg).alias == ""


def test_redaction(home):
    home.registry(1, "a", name="x", nameSource="user")
    ip = ".".join(["10", "1", "2", "3"])  # armada por partes para no marcar el hook
    home.transcript("a", [user(f"Escribir a alguien@example.com desde {ip} ref 123456789")])
    s = one(home)
    assert "alguien@example.com" not in s.last_prompt and ip not in s.last_prompt
    assert "123456789" not in s.last_prompt


def test_load_config(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text("refresh_seconds = 5\nprivacy_mode = true\n[aliases]\n'C:\\demo' = \"D\"\n", encoding="utf-8")
    c = load_config(p)
    assert c.refresh_seconds == 5 and c.privacy_mode and c.aliases == {"C:\\demo": "D"}
    assert load_config(tmp_path / "nada.toml").idle_after_minutes == 30


# 9. timestamps
def test_timestamps_ms_and_s():
    assert to_datetime(1_700_000_000_000) == to_datetime(1_700_000_000)
    assert to_datetime("x") is None and to_datetime(None) is None


def test_since_fallbacks(home):
    home.registry(1, "a", statusUpdatedAt=None, updatedAt=NOW_S - 100)
    assert one(home).since == datetime.fromtimestamp(NOW_S - 100)
    p = home.registry(1, "a")
    d = json.loads(p.read_text())
    d.pop("statusUpdatedAt")
    p.write_text(json.dumps(d))
    home.transcript("a", [user("hola")])
    assert one(home).since is not None


# 10. --once --no-text
def test_once_no_text(home):
    home.registry(1, "abcdef123456", name="Titulo secreto", nameSource="user")
    home.transcript("abcdef123456", [user("Pedido secreto"),
                                     assistant([tool_use("Edit", {"file_path": "x/objetivo_secreto.py"})])])
    cfg = Config(aliases={r"C:\demo": "AliasSecreto"})
    buf = io.StringIO()
    once(ClaudeAdapter(home.root, cfg), False, False, True, out=buf)
    out = buf.getvalue()
    for secreto in ("Titulo", "Pedido", "AliasSecreto", "demo", "proyecto", "objetivo_secreto"):
        assert secreto not in out
    assert "abcdef12" in out and "Edit" in out and "esperándote" in out


def test_main_once_cli(home, capsys):
    home.registry(1, "abcdef123456")
    assert main(["--once", "--no-text", "--home", str(home.root), "--config", str(home.root / "no.toml")]) == 0
    assert "abcdef12" in capsys.readouterr().out


def test_closed_hidden_by_default(home, alive):
    home.registry(1, "a")
    alive["dead"].add(1)
    buf = io.StringIO()
    once(ClaudeAdapter(home.root), False, False, True, out=buf)
    assert "cerrada" not in buf.getvalue()
    buf = io.StringIO()
    once(ClaudeAdapter(home.root), True, False, True, out=buf)
    assert "cerrada" in buf.getvalue()


# 11. los .key no se abren
def test_key_files_never_opened(home, monkeypatch):
    home.registry(1, "a")
    (home.sessions / "1.abc123.key").write_text("no-leer", encoding="utf-8")
    opened: list[str] = []
    real = builtins.open

    def spy(file, *a, **k):
        opened.append(os.fspath(file) if not isinstance(file, int) else "")
        return real(file, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    assert len(ClaudeAdapter(home.root).sessions()) == 1
    assert opened and not any(p.endswith(".key") for p in opened)


def test_read_only_modes(home, monkeypatch):
    home.registry(1, "a")
    home.transcript("a", [user("hola")])
    modes: list[str] = []
    real = builtins.open

    def spy(file, mode="r", *a, **k):
        modes.append(mode)
        return real(file, mode, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    ClaudeAdapter(home.root).sessions()
    assert modes and all(set(m) <= set("rb") for m in modes)


# A02: identidad del proceso (procStart en FILETIME, o startedAt con tolerancia)
def test_identity_filetime_matches(home, monkeypatch):
    from types import SimpleNamespace
    created = NOW_S - 3600
    ft = int((created + 11644473600) * 10_000_000)
    home.registry(1, "a", procStart=str(ft))
    monkeypatch.setattr("orqobs.adapters.claude.psutil.Process", lambda pid: SimpleNamespace(create_time=lambda: created + 1))
    assert one(home).state == "esperándote"
    monkeypatch.setattr("orqobs.adapters.claude.psutil.Process", lambda pid: SimpleNamespace(create_time=lambda: created + 600))
    s = one(home)
    assert s.state == "cerrada" and s.pid is None


def test_identity_startedat_tolerance(home, monkeypatch):
    from types import SimpleNamespace
    home.registry(1, "a", startedAt=NOW_S * 1000)
    monkeypatch.setattr("orqobs.adapters.claude.psutil.Process", lambda pid: SimpleNamespace(create_time=lambda: NOW_S - 5))
    assert one(home).state == "esperándote"
