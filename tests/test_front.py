from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from orqobs import gui
from orqobs.bridge import Api
from orqobs.config import Config, load_config
from orqobs.history import WINDOW_MS, History
from orqobs.model import SessionInfo
from orqobs.prefs import Prefs

WEB = Path(gui.__file__).resolve().parent / "web"
NOW = datetime(2026, 1, 5, 12, 0, 0)
NOW_S = NOW.timestamp()


def sess(pid=21, state="esperándote", prompt="Pedido de muestra", action="Edit", target="src/x.py", since=None,
         tool="claude", sid="demo-sesion"):
    return SessionInfo(tool=tool, session_id=sid, pid=pid, title="Titulo demo", alias="Proyecto demo",
                       state=state, since=since or NOW - timedelta(minutes=2), last_prompt=prompt,
                       action_name=action, action_target=target)


class Fake:
    def __init__(self, sessions):
        self.items = sessions

    def sessions(self):
        return list(self.items)


def make_api(tmp_path, sessions, privacy=False, launch=None, clock=lambda: NOW_S):
    prefs = Prefs(tmp_path, privacy=privacy)
    calls = []

    def default_launch(pid):
        calls.append(pid)
        return {"ok": True}

    api = Api([Fake(sessions)], Config(), prefs, tmp_path, launch=launch or default_launch, clock=clock)
    api.calls = calls
    return api


# 1. paridad ES/EN y claves usadas
def test_i18n_key_parity_and_usage():
    d = json.loads((WEB / "i18n.json").read_text(encoding="utf-8"))
    assert set(d["es"]) == set(d["en"])
    html = (WEB / "index.html").read_text(encoding="utf-8")
    js = (WEB / "app.js").read_text(encoding="utf-8")
    used = set(re.findall(r'data-i18n(?:-ph|-aria|-title)?="(\w+)"', html))
    used |= set(re.findall(r"\bt\('(\w+)'", js))
    used |= {f"err_{c}" for c in ("gone", "closed", "no_pid", "not_found", "timeout", "unsupported", "denied", "other")}
    assert used <= set(d["es"]), used - set(d["es"])


# 2. privacidad: pedido y objetivo no cruzan el puente
def test_snapshot_privacy_strips_prompt_and_target(tmp_path):
    api = make_api(tmp_path, [sess()], privacy=True)
    snap = api.snapshot()
    raw = json.dumps(snap)
    assert "Pedido de muestra" not in raw and "src/x.py" not in raw
    row = snap["sessions"][0]
    assert row["prompt"] is None and row["action"] is None and snap["private"] is True


def test_snapshot_without_privacy_sends_text_and_is_json_safe(tmp_path):
    api = make_api(tmp_path, [sess()])
    snap = api.snapshot()
    json.dumps(snap)
    row = snap["sessions"][0]
    assert row["prompt"] == "Pedido de muestra" and row["action"] == {"name": "Edit", "target": "src/x.py"}
    assert row["state"] == "esperando" and row["since"] is not None


def test_toggling_privacy_applies_on_next_snapshot(tmp_path):
    api = make_api(tmp_path, [sess()])
    assert api.snapshot()["sessions"][0]["prompt"]
    api.set_pref("privacy", True)
    assert api.snapshot()["sessions"][0]["prompt"] is None


def test_bridge_exposes_only_public_methods(tmp_path):
    api = make_api(tmp_path, [])
    public = {n for n in dir(api) if not n.startswith("_") and not n == "calls"}
    assert public == {"snapshot", "focus", "prefs", "set_pref", "open_config"}


# 3. historial
def test_history_state_change_creates_event_and_segment():
    h = History()
    a = sess(state="trabajando")
    h.update([a], 1_000_000)
    h.update([a], 1_002_000)
    assert h.events == []
    b = sess(state="esperándote")
    h.update([b], 1_004_000)
    assert [e["state"] for e in h.events] == ["esperando"]
    key = next(iter(h.segments))
    assert [s[0] for s in h.segments[key]] == ["trabajando", "esperando"]


def test_history_trims_to_30_minutes():
    h = History()
    t0 = 10_000_000
    a, b = sess(state="trabajando"), sess(state="esperándote")
    h.update([a], t0)
    h.update([b], t0 + 1000)
    later = t0 + WINDOW_MS + 5000
    h.update([b], later)
    assert h.events == []                                   # el evento quedó fuera de la ventana
    assert all(x.t >= later - WINDOW_MS for x in h.samples)
    key = next(iter(h.segments))
    assert h.segments[key][0][0] == "esperando"


def test_history_action_changes_feed_rate():
    h = History()
    h.update([sess(action="Read", target="a")], 1_000_000)
    h.update([sess(action="Edit", target="a")], 1_002_000)
    h.update([sess(action="Edit", target="a")], 1_004_000)      # sin cambio: no cuenta
    h.update([sess(action="Edit", target="b")], 1_006_000)
    assert h.rate_now(1_007_000) == 2
    rs = h.rate_series(1_007_000)
    assert sum(x or 0 for x in rs) == 2 and rs[0] is None


def test_series_has_none_before_history():
    h = History()
    h.update([sess()], 5_000_000)
    s = h.series(5_000_000, lambda x: x.counts["esperando"])
    assert len(s) == 30 and s[-1] == 1 and s[0] is None


# 4. foco
def test_focus_closed_session_does_not_launch(tmp_path):
    api = make_api(tmp_path, [sess(state="cerrada")])
    key = api.snapshot()["sessions"][0]["key"]
    r = api.focus(key)
    assert r == {"ok": False, "code": "closed"} and api.calls == []


def test_focus_live_session_launches_with_pid(tmp_path):
    api = make_api(tmp_path, [sess(pid=4321)])
    key = api.snapshot()["sessions"][0]["key"]
    r = api.focus(key)
    assert r["ok"] and api.calls == [4321]


def test_focus_unknown_key_and_missing_pid_and_errors(tmp_path):
    api = make_api(tmp_path, [sess(pid=None)])
    snap = api.snapshot()
    assert api.focus("no-existe")["code"] == "gone"
    assert api.focus(snap["sessions"][0]["key"])["code"] == "no_pid" and api.calls == []
    api2 = make_api(tmp_path, [sess()], launch=lambda pid: {"ok": False, "error": "no encontré la ventana"})
    key = api2.snapshot()["sessions"][0]["key"]
    assert api2.focus(key) == {"ok": False, "code": "not_found"}


def test_adapter_failure_does_not_hide_the_other(tmp_path):
    class Broken:
        def sessions(self):
            raise RuntimeError("boom")

    api = Api([Broken(), Fake([sess()])], Config(), Prefs(tmp_path), tmp_path, clock=lambda: NOW_S)
    assert len(api.snapshot()["sessions"]) == 1


# 5. preferencias
def test_prefs_saved_only_in_config_dir(tmp_path):
    d = tmp_path / "orqobs"
    p = Prefs(d)
    assert p.set("lang", "en") and p.set("compact", True)
    assert sorted(x.name for x in d.iterdir()) == ["prefs.json"]
    assert [x.name for x in tmp_path.iterdir()] == ["orqobs"]
    again = Prefs(d)
    assert again.get()["lang"] == "en" and again.get()["compact"] is True


def test_prefs_corrupt_or_invalid_falls_back_to_defaults(tmp_path):
    (tmp_path / "prefs.json").write_bytes(b"\xff\xfe{ no es json")
    assert Prefs(tmp_path).get()["lang"] == "es"
    (tmp_path / "prefs.json").write_text('{"lang": "fr", "privacy": "si", "compact": true}', encoding="utf-8")
    p = Prefs(tmp_path).get()
    assert p["lang"] == "es" and p["privacy"] is False and p["compact"] is True
    assert Prefs(tmp_path).set("lang", "fr") is False and Prefs(tmp_path).set("otra", True) is False


def test_prefs_defaults_come_from_config(tmp_path):
    p = Prefs(tmp_path, privacy=True, closed=True).get()
    assert p["privacy"] is True and p["closed"] is True


def test_set_pref_pin_calls_window_hook(tmp_path):
    seen = []
    api = Api([Fake([])], Config(), Prefs(tmp_path), tmp_path, on_pin=seen.append)
    assert api.set_pref("pin", True)["ok"] and seen == [True]
    assert api.set_pref("pin", "x")["ok"] is False and seen == [True]


def test_open_config_missing_returns_path_without_creating(tmp_path):
    d = tmp_path / "no-existe"
    api = Api([Fake([])], Config(), Prefs(tmp_path), d)
    r = api.open_config()
    assert r["ok"] is False and r["path"] == str(d) and not d.exists()


def test_wait_alert_minutes_config(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text("wait_alert_minutes = 8\n", encoding="utf-8")
    assert load_config(p).wait_alert_minutes == 8
    assert load_config(tmp_path / "nada.toml").wait_alert_minutes == 5
    snap = make_api(tmp_path, [sess()]).snapshot()
    assert snap["wait_alert_s"] == 300


# 6. sin red
def test_web_files_have_no_external_hosts():
    for f in WEB.iterdir():
        if f.suffix in (".html", ".css", ".js", ".json"):
            text = f.read_text(encoding="utf-8")
            assert not re.search(r"https?://|//fonts\.|@import", text), f.name


def test_build_html_is_self_contained():
    html = gui.build_html()
    assert "/*APP_CSS*/" not in html and "/*I18N*/" not in html and "/*APP_JS*/" not in html
    assert not re.search(r"https?://", html)
    assert html.count("@font-face") == len(gui.FONTS) and "window.__I18N" in html
    for f in gui.FONTS:
        assert (WEB / "fonts" / f[2]).is_file()
    assert (WEB / "fonts" / "LICENSE-Inter.txt").is_file() and (WEB / "fonts" / "LICENSE-IBMPlexMono.txt").is_file()


def test_tui_flag_is_parsed():
    from orqobs.__main__ import build_parser
    assert build_parser().parse_args(["--tui"]).tui is True
    assert build_parser().parse_args([]).tui is False


# DPI / geometría de la ventana
def test_initial_geometry_fits_and_is_centered(monkeypatch):
    import sys
    if sys.platform != "win32":
        assert gui.initial_geometry() == (1440, 900, None, None)
        return
    w, h, x, y = gui.initial_geometry()
    assert gui.MIN_SIZE[0] <= w <= 1440 and 480 <= h <= 900 and x is not None and y is not None


def test_prepare_process_is_noop_off_windows(monkeypatch):
    monkeypatch.setattr(gui.sys, "platform", "linux")
    gui.prepare_process()                       # no debe tocar ctypes.windll
    assert gui.initial_geometry() == (1440, 900, None, None)


def test_sparkline_needs_history_in_js_source():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "pts.length < 3" in js


# guarda de instancia única
def test_singleton_mutex_blocks_second_instance_and_releases():
    import sys
    import uuid
    from orqobs import singleton
    if sys.platform != "win32":
        assert singleton.acquire("x").handle is None
        return
    name = "Local" + chr(92) + f"ObsOrqTest.{uuid.uuid4().hex}"
    first = singleton.acquire(name)
    assert first is not None and first.handle
    assert singleton.acquire(name) is None            # ya hay otra instancia
    first.release()
    again = singleton.acquire(name)                   # liberada: se puede volver a tomar
    assert again is not None
    again.release()


def test_run_gui_second_instance_activates_existing_and_creates_no_window(monkeypatch):
    calls = []
    monkeypatch.setattr(gui.singleton, "acquire", lambda *a, **k: None)
    monkeypatch.setattr(gui.singleton, "activate_existing", lambda app_id: calls.append(app_id) or True)
    import sys
    monkeypatch.setitem(sys.modules, "webview", None)   # si intentara importar/crear la ventana, fallaría
    assert gui.run_gui([], Config()) is None
    assert calls == [gui.APP_ID]


def test_tui_and_once_do_not_use_the_guard(monkeypatch, tmp_path):
    from orqobs.__main__ import main
    monkeypatch.setattr(gui.singleton, "acquire", lambda *a, **k: (_ for _ in ()).throw(AssertionError("guard")))
    assert main(["--once", "--no-text", "--home", str(tmp_path), "--config", str(tmp_path / "x.toml")]) == 0


def test_css_narrow_layout_has_no_horizontal_scroll_rule():
    css = (WEB / "app.css").read_text(encoding="utf-8")
    block = css[css.index("max-width: 1360px"):css.index("max-width: 940px")]
    assert "table { min-width: 0; }" in block and "width: 200px" in block


def test_installer_script_matches_app_constants():
    from pathlib import Path
    from orqobs import gui, singleton
    iss = (Path(__file__).resolve().parents[1] / "installer" / "obsorq.iss").read_text(encoding="utf-8")
    assert f'AppUserModelID: "{gui.APP_ID}"' in iss
    assert f"AppMutex={singleton.MUTEX_NAME}" in iss
    assert "PrivilegesRequired=lowest" in iss


def test_helper_command_dev_vs_frozen(monkeypatch, tmp_path):
    from orqobs import focus
    monkeypatch.delattr(focus.sys, "frozen", raising=False)
    assert focus.helper_command(["12"]) == [focus.sys.executable, "-m", "orqobs.focus", "12"]
    exe = tmp_path / "Obs.Orq.exe"
    monkeypatch.setattr(focus.sys, "frozen", True, raising=False)
    monkeypatch.setattr(focus.sys, "executable", str(exe))
    cmd = focus.helper_command(["--child", "12"])
    assert cmd == [str(tmp_path / "orqobs.exe"), "--focus-helper", "--child", "12"]
    assert "-m" not in cmd


def test_launch_focus_and_child_use_frozen_command(monkeypatch, tmp_path):
    from orqobs import focus
    monkeypatch.setattr(focus.sys, "frozen", True, raising=False)
    monkeypatch.setattr(focus.sys, "executable", str(tmp_path / "orqobs.exe"))
    seen = []

    class P:
        stdout = b'{"ok": true}\n'
        returncode = 0

    monkeypatch.setattr(focus.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or P())
    assert focus.launch_focus(7)["ok"] is True
    assert seen[0] == [str(tmp_path / "orqobs.exe"), "--focus-helper", "7"]
    monkeypatch.setattr(focus.Win32, "own_console_window", lambda self: 1)
    monkeypatch.setattr(focus.Win32, "__init__", lambda self: None)
    focus._relaunch_detached(["7"])
    assert seen[1] == [str(tmp_path / "orqobs.exe"), "--focus-helper", "--child", "7"]


def test_gui_focus_runs_in_process_without_subprocess(monkeypatch):
    from orqobs import bridge, focus
    called = []
    monkeypatch.setattr(focus, "run", lambda pid, dry_run=False, api=None, platform=None: called.append(pid) or ({"ok": True}, 0))
    monkeypatch.setattr(focus.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("subproceso")))
    import inspect
    assert inspect.signature(bridge.Api.__init__).parameters["launch"].default is focus.focus_in_process
    assert focus.focus_in_process(99) == {"ok": True} and called == [99]


def test_focus_helper_flag_routes_to_focus_main(monkeypatch):
    from orqobs import __main__ as m, focus
    got = []
    monkeypatch.setattr(focus, "main", lambda argv: got.append(argv) or 0)
    assert m.main(["--focus-helper", "5", "--dry-run"]) == 0 and got == [["5", "--dry-run"]]
    assert "--focus-helper" not in m.build_parser().format_help()


def test_installer_is_english_only():
    from pathlib import Path
    iss = (Path(__file__).resolve().parents[1] / "installer" / "obsorq.iss").read_text(encoding="utf-8")
    assert "Spanish" not in iss and "spanish" not in iss and "ShowLanguageDialog" not in iss
