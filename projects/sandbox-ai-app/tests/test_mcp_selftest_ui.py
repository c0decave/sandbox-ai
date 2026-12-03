"""The MCP page's Test and Test all… (the user, 2026-12-03: "the MCPs fail all the time"), offscreen: `sandbox-ai mcp
selftest [NAME...] --json` on the host shown, in the background, nothing asked first; the result in a window of its
own (ok, or the reason and the fix, to copy); on the right-click menu too; a host whose sandbox-ai is older says so.
The texts are there in German, Polish and Finnish."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, i18n, kits_page, mcp_fields as MF, widgets  # noqa: E402
from test_mcp_check_ui import homes, page, row_of  # noqa: E402,F401 - (the fixtures)

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
ROWS = [{"name": "gowitness", "ok": False, "seconds": 3.2, "tools": None,
         "reason": "nft is not on this user's PATH (/usr/sbin)", "fix": "install nftables, then: sandbox-ai doctor"},
        {"name": "time", "ok": True, "seconds": 1.5, "tools": 2, "reason": None, "fix": None}]


def selftest(page, monkeypatch, answer=None):
    def host_run(host, *args, timeout=120, input=None):
        page.sai.ran.append(args)
        if args[:2] == ("mcp", "selftest"):
            if answer is not None:
                return answer
            names = [a for a in args[2:] if not a.startswith("--")]
            return 1, json.dumps([row for row in ROWS if not names or row["name"] in names]), ""
        return 0, "", ""
    monkeypatch.setattr(page.sai, "host_run", host_run)
    windows = []
    monkeypatch.setattr(widgets, "show_text_window", lambda parent, title, text: windows.append((title, text)))
    return windows


def test_test_all_shows_ok_and_the_reason_with_the_fix_without_asking(page, monkeypatch):
    windows = selftest(page, monkeypatch)
    page.test_all_button.click()
    assert ("mcp", "selftest", "--json") in page.sai.ran and not page.asked
    title, text = windows[0]
    assert "gowitness: failed: nft is not on this user's PATH (/usr/sbin)" in text
    assert "Fix: install nftables, then: sandbox-ai doctor" in text
    assert "time: ok, 2 tools, 1.5 s" in text and "1 of 2 ok; failed: gowitness" in text


def test_test_takes_the_server_selected_and_is_on_the_menu(page, monkeypatch):
    windows = selftest(page, monkeypatch)
    page.test_button.click()  # (nothing selected)
    assert not any(a[:2] == ("mcp", "selftest") for a in page.sai.ran)
    page.servers.selectRow(row_of(page.servers, "time"))
    page.test_button.click()
    assert ("mcp", "selftest", "time", "--json") in page.sai.ran and "time: ok" in windows[-1][1]
    texts = [a.text() for a in kits_page.context_menu(page.servers, page.server_buttons).actions()]
    assert "Test" in texts and "Test all…" in texts


def test_a_host_with_an_older_sandbox_ai_says_so(page, monkeypatch):
    windows = selftest(page, monkeypatch, answer=(2, "", "sandbox-ai mcp: error: argument command: invalid choice: "
                                                         "'selftest'"))
    from sandbox_ai_app import ui

    def background(function, *args, done, **kw):  # (as the real one: the exception goes to DONE)
        try:
            done(function(*args), None)
        except Exception as exc:  # noqa: BLE001
            done(None, exc)
    monkeypatch.setattr(ui, "background", background)
    page.test_all_button.click()
    assert "Update sandbox-ai on local: it does not know sandbox-ai mcp selftest yet" in windows[0][1]
    with pytest.raises(backend.OlderSandboxAI):
        page.sai.host_mcp_selftest("local")


def test_the_backend_keeps_only_well_formed_rows_and_names(page):
    page.sai.host_run = lambda host, *args, **kw: (1, json.dumps([
        {"name": "bad name", "ok": True}, {"name": "x", "ok": "yes", "reason": "a\x1b[31mred", "tools": "3"}]), "")
    rows = page.sai.host_mcp_selftest("local")
    assert [row["name"] for row in rows] == ["x"] and rows[0]["ok"] is False and rows[0]["tools"] is None
    assert "\x1b" not in rows[0]["reason"]
    with pytest.raises(ValueError):
        page.sai.host_mcp_selftest("local", ["bad name"])
    page.sai.host_run = lambda host, *args, **kw: (1, "", "boom")
    with pytest.raises(ValueError, match="boom"):
        page.sai.host_mcp_selftest("local")


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_texts_are_there_in_every_language(language):
    for text in ("Test all…", "Testing {names}…", "Test of the MCP servers",
                 "Update sandbox-ai on {host}: it does not know sandbox-ai mcp selftest yet",
                 "Really start the servers selected, speak MCP to them and stop them again (sandbox-ai mcp selftest): "
                 "ok, or why it failed and the fix",
                 "Test every server of the host shown for real (sandbox-ai mcp selftest): each is started, asked for "
                 "its tools and stopped again, up to 90 s each"):
        assert i18n.text_in(language, text) != text, (language, text)
