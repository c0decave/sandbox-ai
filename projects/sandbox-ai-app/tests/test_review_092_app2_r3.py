"""Review 0.2.92, area app2 (Files, Board, Credentials, LLM, MCP, Activity, settings, texts, help), round 3: regression
tests of what it found (docs/reviews/092/app2-r3.md)."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402
from test_credentials_page import FakeSai  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

# What `sandbox-ai mcp attach radare2 gone-1 --json` prints for a start that is not there (mcp: live_refused, exit 1):
# a plain refusal - nothing fixes it, so live_offers() does not raise it.
GONE = "nothing named gone-1 runs or is kept (see: sandbox-ai list)"
REFUSED = {"ok": False, "error": GONE, "refused": GONE, "code": "refused", "restart": None, "resume": None,
           "fixes": []}


# -- F1: MCP > Attach to… on this machine read a plain refusal (exit 1) as the answer --

def test_attach_to_a_start_that_refused_says_so_on_this_machine(monkeypatch):
    """F1 (web-r2's class): `mcp attach NAME START --json` refused with nothing that fixes it (the start deleted
    meanwhile, a server not defined) prints its refusal as JSON with exit 1. On a host the app said it; on this
    machine mcp_attach returned that JSON as the answer: the page logged "attached" and showed an empty notice."""
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "call", lambda *args, **kw: (1, json.dumps(REFUSED) + "\n", f"sandbox-ai mcp: {GONE}\n"))
    with pytest.raises(ValueError, match="nothing named gone-1 runs or is kept"):
        sai.mcp_attach("radare2", "gone-1")
    with pytest.raises(ValueError, match="nothing named gone-1 runs or is kept"):
        sai.host_mcp_attach("local", "radare2", "gone-1")
    monkeypatch.setattr(sai, "host_run", lambda *args, **kw: (1, json.dumps(REFUSED) + "\n", ""))
    with pytest.raises(ValueError, match="nothing named gone-1 runs or is kept"):
        sai.host_mcp_attach("ct1", "radare2", "gone-1")


def test_an_attach_that_worked_is_its_answer(monkeypatch):
    sai = backend.SandboxAI()
    done = {"attached": "next start", "message": "radare2 joins claude-1 at its next start"}
    monkeypatch.setattr(sai, "call", lambda *args, **kw: (0, json.dumps(done), ""))
    assert sai.mcp_attach("radare2", "claude-1") == done


# -- F2: Credentials > Git logins / Publish logins of this machine: a list that failed read as none --

DAMAGED = "sandbox-ai git-logins: /home/alice/.config/sandbox-ai/git-logins.json: Expecting value: line 1 column 2\n"


def test_a_git_login_list_that_failed_here_is_an_error_never_none(monkeypatch):
    """F2: `git-logins list --json` (and publish-logins) that fails here - its file damaged or of the wrong mode -
    was read as no logins (listing: [] for any failure); the Credentials page's own catch ("never an empty tab that
    says none") was never reached, and a host's same failure was said. Now it raises with sandbox-ai's words."""
    sai = backend.SandboxAI()
    shared = json.dumps({"ok": False, "error": DAMAGED.strip(), "status": 1}) + "\n"
    monkeypatch.setattr(sai, "_call", lambda *args, **kw: (1, shared, DAMAGED))
    with pytest.raises(ValueError, match="Expecting value"):
        sai.git_logins()
    with pytest.raises(ValueError, match="Expecting value"):
        sai.publish_logins()
    with pytest.raises(ValueError, match="Expecting value"):
        sai.host_git_logins("local")


def test_a_git_login_list_that_worked_is_listed(monkeypatch):
    sai = backend.SandboxAI()
    rows = [{"url": "https://git.example", "user": "me", "secret": "GIT_TOKEN"}]
    monkeypatch.setattr(sai, "_call", lambda *args, **kw: (0, json.dumps(rows), ""))
    assert sai.git_logins() == rows


class DamagedSai(FakeSai):
    def git_logins(self):
        raise ValueError(DAMAGED.strip())


def test_the_credentials_page_says_a_git_login_list_that_failed(qapp, wait, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    from sandbox_ai_app.credentials_page import CredentialsPage
    view = CredentialsPage(DamagedSai(), lambda *a, **k: None)
    try:
        view.refresh()
        assert wait(lambda: "Expecting value" in view.message.text())
        assert view.git.table.rowCount() == 0 if hasattr(view.git, "table") else True
    finally:
        view.deleteLater()


# -- F3: MCP > Start… for a start (`mcp start NAME --for START --json`) refused: its JSON in the message box --

from test_mcp_attach import page as mcp_page  # noqa: E402,F401 - the MCP page's fixture


def test_a_refused_start_of_a_server_is_said_in_words_not_as_json(mcp_page):
    """F3: Start… of a server for a start that refused with nothing to fix (the start deleted meanwhile) showed
    sandbox-ai's JSON line ({"ok": false, "error": ..., "refused": ..., "fixes": []}) above its reason in the box."""
    refused = (1, json.dumps(REFUSED) + "\n", f"sandbox-ai mcp: {GONE}\n")
    mcp_page.server_done("start", refused, None, quiet=False, host="local", again=lambda *a, **k: None,
                         start="gone-1")
    shown = [text for _, text, _ in widgets.SHOWN]
    assert shown and GONE in shown[-1], shown
    assert '"ok"' not in shown[-1] and "{" not in shown[-1], shown[-1]
    assert shown[-1].count(GONE) == 1, shown[-1]


def test_a_failed_stop_without_json_is_said_as_before(mcp_page):
    mcp_page.server_done("stop", (1, "", "sandbox-ai mcp: web is not running\n"), None, quiet=True, host="local")
    assert "web is not running" in widgets.SHOWN[-1][1]


# -- F4: the Help said "quit with Ctrl+Q" also for the Terminals page, where Ctrl+Q is the terminal's (app1 r3) --

def test_the_help_names_the_quit_key_of_the_terminals_page():
    from sandbox_ai_app import help_sections_02_more_pages as pages, i18n
    source = open(pages.__file__, encoding="utf-8").read()
    assert "Strg+Umschalt+Q" in source  # (the German of the line)
    line = next(key for key in i18n.table("fi", "help") if key.startswith("- Window controls: the menus"))
    assert "Ctrl+Shift+Q" in line
    for language in ("fi", "pl"):
        assert "Ctrl+Shift+Q" in i18n.table(language, "help")[line], language
