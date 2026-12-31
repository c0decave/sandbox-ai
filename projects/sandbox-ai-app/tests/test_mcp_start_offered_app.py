"""The MCP page's Start… of a server whose start is refused with a fix (dead-end round R01, 0.2.90): an instance of it
running with another definition, behind another VPN - `mcp start NAME` printed only its text (a box with
`sandbox-ai mcp stop NAME` to type). Now Start… runs it with --json and offers the refusal's fixes in place
(live_fixes), then starts again; a host whose sandbox-ai takes --json only with --for gets the start without it."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, live_fixes, ui_mcp  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
REFUSED = json.dumps({"ok": False, "error": "MCP server demo is running with a different definition", "refused":
                      "MCP server demo is running with a different definition", "code": "fixes", "restart": None,
                      "resume": None, "fixes": [{"id": "mcp-stop:demo", "kind": "mcp", "name": "demo",
                                                 "missing": "it runs, but not as this start needs it",
                                                 "title": "stop it", "commands": [["sandbox-ai", "mcp", "stop",
                                                                                   "demo"]],
                                                 "verdict": "offered", "choice": "mcp-running:demo"}]})


def test_a_plain_start_asks_for_json():
    assert backend.mcp_start_args("demo") == ["mcp", "start", "--json", "demo"]
    assert backend.mcp_start_args("demo", vpn="home") == ["mcp", "start", "--vpn=home", "--json", "demo"]


@pytest.fixture
def page(qapp, monkeypatch):
    from sandbox_ai_app import ui
    monkeypatch.setattr(ui, "background", lambda function, *args, done, **kw: done(function(*args), None))
    monkeypatch.setattr(ui_mcp, "background", lambda function, *args, done, **kw: done(function(*args), None))
    sai = backend.SandboxAI()
    sai.ran, sai.answers = [], []

    def host_run(host, *args, timeout=120, input=None):
        sai.ran.append(args)
        return sai.answers.pop(0) if sai.answers else (0, "", "")
    monkeypatch.setattr(sai, "host_run", host_run)
    shown = ui.McpPage(sai)
    shown.refresh = lambda: None
    monkeypatch.setattr(ui_mcp, "McpStartDialog", lambda *args, **kwargs: type("D", (), {
        "values": lambda self: {"engine": None, "vpn": None, "for_start": None, "restart": False}})())
    monkeypatch.setattr(ui_mcp.widgets, "exec_dropped", lambda dialog: QtWidgets.QDialog.DialogCode.Accepted)
    yield shown
    shown.close()


def test_its_refusal_with_a_fix_is_offered_in_place(page, monkeypatch):
    offered = []
    monkeypatch.setattr(live_fixes, "handled", lambda page_, sai, host, refused, again, title, start=None: offered.append(
        [item["commands"] for item in refused.fixes]) or True)
    page.sai.answers = [(1, REFUSED + "\n", "sandbox-ai mcp: MCP server demo is running ...")]
    page.start_server("local", "demo", [])
    assert page.sai.ran == [("mcp", "start", "--json", "demo")]
    assert offered == [[[["sandbox-ai", "mcp", "stop", "demo"]]]]


def test_a_host_that_takes_json_only_with_for_gets_the_start_without_it(page):
    page.sai.answers = [(1, "", "sandbox-ai mcp: --restart and --json go with --for START\n"), (0, "", "")]
    page.start_server("ct1", "demo", [])
    assert page.sai.ran == [("mcp", "start", "--json", "demo"), ("mcp", "start", "demo")]
