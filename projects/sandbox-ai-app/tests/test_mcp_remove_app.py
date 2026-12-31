"""The MCP page's Remove… (dead-end round R01, 0.2.90): a server of the host's mcp.json taken out again - there was no
way but editing the file. On a button and the servers' right-click menu, for one or several, asked first (mcp-remove,
naming them), then `sandbox-ai mcp remove NAME --yes --json` on the host shown; the built-in server has none. The
texts are there in German, Finnish and Polish."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, kits_page, mcp_fields as MF, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
IMAGE = "ghcr.io/c0decave/sandbox-ai-mcp-time@sha256:" + "1" * 64


@pytest.fixture
def page(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    path = tmp_path / "config" / "sandbox-ai" / "mcp.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"time": {"image": IMAGE, "network": "none", "source": "mcp:time"},
                                "clock": {"image": IMAGE, "network": "none", "source": "mcp:time"}}))
    from sandbox_ai_app import ui
    sai = backend.SandboxAI()
    monkeypatch.setattr(ui, "background", lambda function, *args, done, **kw: done(function(*args), None))
    monkeypatch.setattr(MF, "background", lambda function, *args, done, **kw: done(function(*args), None))
    sai.ran = []
    real = sai.host_run

    def host_run(host, *args, timeout=120, input=None):
        sai.ran.append(args)
        if args[:2] == ("mcp", "remove"):
            return real(host, *args, timeout=timeout)
        return 0, "", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    asked = []
    monkeypatch.setattr(ui, "ask_first", lambda parent, action, title, text, accept, **kw: asked.append(
        (action, text)) or True)
    shown = ui.McpPage(sai)
    shown.asked, shown.config = asked, path
    yield shown
    shown.close()


def row_of(table, name):
    return next(r for r in range(table.rowCount()) if table.item(r, 0).text() == name)


def test_remove_takes_the_server_selected_out_asked_first(page, wait):
    page.servers.selectRow(row_of(page.servers, "time"))
    page.remove_button.click()
    assert page.asked and page.asked[-1][0] == "mcp-remove" and "time" in page.asked[-1][1]
    assert ("mcp", "remove", "time", "--yes", "--json") in page.sai.ran
    assert wait(lambda: set(json.loads(page.config.read_text())) == {"clock"})
    assert wait(lambda: "time" not in [page.servers.item(r, 0).text() for r in range(page.servers.rowCount())])


def test_remove_is_on_the_menu_and_not_for_the_built_in_server(page):
    page.servers.selectRow(row_of(page.servers, "clock"))
    texts = [a.text() for a in kits_page.context_menu(page.servers, page.server_buttons).actions()]
    assert "Remove…" in texts
    page.servers.clearSelection()
    page.servers.selectRow(row_of(page.servers, "demo"))
    assert not page.remove_button.isEnabled(), "built in: in no mcp.json"


def test_the_question_is_one_the_app_asks_and_its_texts_are_translated(qapp):
    from sandbox_ai_app import i18n
    assert backend.needs_confirm("mcp-remove")
    for language in ("de", "fi", "pl"):
        i18n.set_language(language)
        try:
            assert i18n.tr("Remove…") != "Remove…"
            assert i18n.tr("Remove the MCP server {name}? Its instances stop; the starts that use it go without it.",
                           name="x") != "Remove the MCP server x? Its instances stop; the starts that use it go " \
                                        "without it."
        finally:
            i18n.set_language("en")
