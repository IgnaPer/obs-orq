"""Hook de fugas: identidad de autor/committer y mensaje de commit (datos inventados)."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_leaks", ROOT / "tools" / "check_leaks.py")
cl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cl)

BAD_EMAIL = "persona" + "@" + "empresa-ficticia.net"      # partido para no marcar este archivo


def fake_git(ident: str):
    def run(*args):
        assert args[0] == "var"
        return ident.encode()
    return run


def test_ident_rejects_corporate_email(monkeypatch):
    monkeypatch.setattr(cl, "git", fake_git(f"Ana Perez <{BAD_EMAIL}> 1700000000 -0300"))
    assert any("email" in p for p in cl.scan_idents([]))


def test_ident_accepts_noreply(monkeypatch):
    monkeypatch.setattr(cl, "git", fake_git("Dev <123+dev@users.noreply.github.com> 1700000000 +0000"))
    assert cl.scan_idents([]) == []


def test_ident_blocklist_term_is_not_printed(monkeypatch):
    monkeypatch.setattr(cl, "git", fake_git("Zorbax Quux <a@users.noreply.github.com> 1700000000 +0000"))
    out = cl.scan_idents(["zorbax"])
    assert out and all("zorbax" not in p.lower() for p in out) and "término #1" in out[0]


def test_message_checks_and_ignores_comments(tmp_path):
    f = tmp_path / "MSG"
    f.write_text(f"Arregla algo\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n# {BAD_EMAIL}\n", encoding="utf-8")
    assert cl.scan_message(str(f), []) == []
    f.write_text(f"Arregla algo\n\ncontacto {BAD_EMAIL}\n", encoding="utf-8")
    assert any("mensaje de commit" in p and "email" in p for p in cl.scan_message(str(f), []))
    f.write_text("ver C:/Us" + "ers/Fulano/x\n", encoding="utf-8")
    assert cl.scan_message(str(f), [])
    f.write_text("sin problema\n", encoding="utf-8")
    assert cl.scan_message(str(f), ["frase secreta"]) == []
    f.write_text("una Frase Secreta aqui\n", encoding="utf-8")
    assert "término #1" in cl.scan_message(str(f), ["frase secreta"])[0]


def test_cli_msg_mode_exit_codes(tmp_path):
    f = tmp_path / "MSG"
    f.write_text("limpio\n", encoding="utf-8")
    run = lambda: subprocess.run([sys.executable, str(ROOT / "tools" / "check_leaks.py"), "--msg", str(f)],
                                 capture_output=True, text=True).returncode
    assert run() == 0
    f.write_text(f"filtra {BAD_EMAIL}\n", encoding="utf-8")
    assert run() == 1


def test_commit_msg_hook_present():
    hook = (ROOT / ".githooks" / "commit-msg").read_text(encoding="utf-8")
    assert "check_leaks.py" in hook and '--msg "$1"' in hook
