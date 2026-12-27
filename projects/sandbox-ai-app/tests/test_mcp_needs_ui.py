"""frida and onion-search are limited by design (the user's all-servers test, 2026-12-21: frida "limited", onion-search
"limited"): the MCP page shows what they need - "needs a device", "needs Tor" - as a short status, not an error: in the
Status column (this machine's notes and a host's `mcp list --json`), in the Check column and in Test's window. The
texts are there in German."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, i18n, mcp_fields as MF, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
DIGEST = "sha256:" + "1" * 64
SERVERS = {"frida": {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-frida@{DIGEST}", "network": "full",
                     "source": "mcp:frida", "env_optional": ["FRIDA_DEVICE", "FRIDA_ADB_SERVER"]},
           "onion-search": {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-onion-search@{DIGEST}", "network": "full",
                            "source": "mcp:onion-search"},
           "time": {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-time@{DIGEST}", "network": "none",
                    "source": "mcp:time"}}
ROWS = [{"server": "frida", "result": "ok", "tools": 9, "seconds": 2.0, "needs": "a device"},
        {"server": "onion-search", "result": "ok", "tools": 1, "seconds": 1.0, "needs": "Tor"},
        {"server": "time", "result": "ok", "tools": 2, "seconds": 1.5, "needs": "rm -rf"}]


@pytest.fixture
def homes(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    for name in ("FRIDA_DEVICE", "FRIDA_ADB_SERVER"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    path = tmp_path / "config" / "sandbox-ai" / "mcp.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(SERVERS))
    return tmp_path


@pytest.fixture
def sai(homes):
    return backend.SandboxAI()


@pytest.fixture
def page(qapp, homes, monkeypatch):
    from sandbox_ai_app import ui
    sai = backend.SandboxAI()
    monkeypatch.setattr(ui, "background", lambda function, *args, done, **kw: done(function(*args), None))
    monkeypatch.setattr(MF, "background", lambda function, *args, done, **kw: done(function(*args), None))

    def host_run(host, *args, timeout=120, input=None):
        if args[:2] == ("mcp", "check"):
            return 0, json.dumps(ROWS), ""
        if args[:2] == ("mcp", "selftest"):
            return 0, json.dumps([{"name": r["server"], "ok": True, "tools": r["tools"], "seconds": r["seconds"],
                                   "needs": r["needs"]} for r in ROWS]), ""
        return 0, "", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(ui, "ask_first", lambda *a, **kw: True)
    shown = ui.McpPage(sai)
    yield shown
    shown.close()


def row_of(table, name):
    return next(r for r in range(table.rowCount()) if table.item(r, 0).text() == name)


def test_this_machines_notes_say_what_a_limited_server_needs(sai, homes):
    notes = sai.host_mcp_notes("local")
    assert notes["frida"]["needs"] == "a device" and notes["onion-search"]["needs"] == "Tor"
    assert "time" not in notes, "a server that needs nothing has no note"


def test_a_device_given_and_frida_needs_nothing(sai, homes, monkeypatch):
    monkeypatch.setenv("FRIDA_DEVICE", "usb")
    assert "frida" not in sai.host_mcp_notes("local")


def test_the_status_column_says_needs_a_device_and_needs_tor_not_an_error(page):
    page.refresh()
    frida, onion = row_of(page.servers, "frida"), row_of(page.servers, "onion-search")
    assert page.servers.item(frida, 1).text() == "stopped · needs a device"
    assert page.servers.item(onion, 1).text() == "stopped · needs Tor"
    assert page.servers.item(row_of(page.servers, "time"), 1).text() == "stopped"


def test_a_hosts_list_says_it_too_and_nothing_else_is_taken(sai):
    sai._mcp_listed = {"box": [{"name": "frida", "needs": "a device"}, {"name": "onion-search", "needs": "Tor"},
                               {"name": "time", "needs": "\x1b[31mevil"}]}
    notes = sai.host_mcp_notes("box")
    assert notes["frida"]["needs"] == "a device" and notes["onion-search"]["needs"] == "Tor"
    assert "time" not in notes


def test_check_and_test_show_it_after_ok(page):
    page.check_all_button.click()
    assert page.servers.item(row_of(page.servers, "frida"), 5).text() == "ok, 9 tools, 2 s · needs a device"
    assert page.servers.item(row_of(page.servers, "onion-search"), 5).text() == "ok, 1 tools, 1 s · needs Tor"
    assert page.servers.item(row_of(page.servers, "time"), 5).text() == "ok, 2 tools, 1.5 s"
    rows = page.sai.host_mcp_selftest("local")
    assert [row.get("needs") for row in rows] == ["a device", "Tor", None]


def test_the_texts_are_there_in_german():
    for text in ("needs a device", "needs Tor"):
        assert i18n.TEXTS[text]["de"], text
