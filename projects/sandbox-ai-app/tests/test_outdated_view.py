"""What runs and has an update in the app (sandbox-ai outdated; the user, 2026-11-25): Settings › Updates lists it with
Check now, Update all… (asked first) and the modes mcp_update_mode / toolchain_update_mode (Set…, asked first); the
window's background check puts the count into the status line, tells what is new, asks in mode ask (once per update)
and tells what mode auto took; the MCP page marks an instance that still runs the old image and restarts it (asked
first); the Hosts page shows each host's count. The last test runs the real ./sandbox-ai outdated."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, hosts_page, ui, updates_view  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def found(**changes):
    data = {"items": [{"kind": "mcp", "category": "mcp", "name": "radare2", "what": "image 111111111111 -> 222222222222",
                       "command": "sandbox-ai mcp update radare2", "key": "mcp:radare2:2", "signed": True,
                       "auto": "mcp_update_mode is notify"},
                      {"kind": "toolchain", "category": "toolchain", "name": "jdk", "what": "17.0.20+8 -> 17.0.21+9",
                       "command": "sandbox-ai toolchain update jdk@17", "key": "toolchain:jdk:17.0.21+9", "signed": True,
                       "auto": True},
                      {"kind": "image", "category": "image", "name": "claude", "what": "built from another Containerfile",
                       "command": "sandbox-ai build claude", "key": "image:claude", "signed": True, "auto": "never"}],
            "count": 3, "read": 1_800_000_000, "modes": {"mcp": "notify", "toolchain": "auto"},
            "window": "03:00-05:00", "security_mode": "medium", "told": [], "asked": False, "taken": [], "waiting": []}
    data.update(changes)
    return backend.outdated_data(data)


class FakeSai:
    def __init__(self, data):
        self.data, self.calls = data, []

    def has_update_mode(self):
        return False

    def has_outdated(self):
        return True

    def outdated(self, host="local", refresh=False, check=False):
        self.calls.append(("outdated", refresh, check))
        return self.data

    def watching(self, output=None, cancelled=None, errors_only=False):
        import contextlib
        return contextlib.nullcontext()

    def outdated_update(self, host="local", restart=False):
        self.calls.append(("update", restart))
        self.data = {**self.data, "items": []}
        return self.data, []

    def set_outdated_mode(self, category, mode, host="local"):
        self.calls.append(("mode", category, mode))
        self.data = {**self.data, "modes": {**self.data["modes"], category: mode}}
        return mode


def test_the_data_is_checked_and_bounded():
    data = backend.outdated_data({"items": [{"kind": "mcp", "name": "x\x1b[31m", "what": "w" * 5000, "auto": True},
                                            {"kind": "evil", "name": "y"}, "z"], "modes": {"mcp": "sometimes"},
                                  "read": True})
    assert [i["kind"] for i in data["items"]] == ["mcp"] and len(data["items"][0]["what"]) <= 300
    assert "\x1b" not in data["items"][0]["name"] and data["read"] is None
    assert data["modes"] == {"mcp": "notify", "toolchain": "notify"} and data["items"][0]["auto"] is True
    with pytest.raises(ValueError):
        backend.outdated_data({"items": "no"})


def test_settings_lists_it_and_takes_it_asked_first(qapp, wait, monkeypatch):
    asked = []
    monkeypatch.setattr(updates_view, "ask_first", lambda parent, action, title, text, accept, **k:
                        asked.append((action, text)) or True)
    sai = FakeSai(found())
    panel = updates_view.OutdatedPanel(sai)
    assert wait(lambda: panel.data is not None)
    text = panel.state.text()
    assert "3 outdated; as the catalogs were read" in text
    assert "MCP server radare2: image 111111111111 -> 222222222222" in text
    assert "toolchain jdk: 17.0.20+8 -> 17.0.21+9" in text and " - sandbox-ai " not in text, "no command to copy"
    assert panel.modes["toolchain"].currentData() == "auto" and panel.update_button.isEnabled()
    panel.check_now()
    assert wait(lambda: ("outdated", True, False) in sai.calls)
    panel.update_all()
    assert wait(lambda: ("update", False) in sai.calls)
    assert asked[0][0] == "outdated-update" and "radare2" in asked[0][1] and "claude" in asked[0][1], \
        "an image is taken too (built again): tests/test_outdated_images_app.py"
    assert wait(lambda: not panel.update_button.isEnabled()), "nothing is left"
    panel.modes["mcp"].setCurrentIndex(panel.modes["mcp"].findData("ask"))
    panel.set_modes()
    assert wait(lambda: ("mode", "mcp", "ask") in sai.calls)
    assert asked[-1][0] == "outdated-mode" and "MCP servers: ask" in asked[-1][1]
    assert ("mode", "toolchain", "auto") not in sai.calls, "only what changed is set"


def test_the_updates_tab_shows_it_only_where_sandbox_ai_has_it(qapp, wait):
    sai = FakeSai(found())
    panel = updates_view.UpdatesPanel(sai)
    assert panel.outdated is not None
    sai.has_outdated = lambda: False
    assert updates_view.UpdatesPanel(sai).outdated is None


def test_the_window_counts_tells_asks_once_and_says_what_auto_took(window, monkeypatch):
    notes, asked, opened = [], [], []
    monkeypatch.setattr(window, "open_settings", lambda policy=False, updates=False, take=False: opened.append(take))
    monkeypatch.setattr(window, "notify", lambda title, text, level="warning", action=None: notes.append((title, text)))
    monkeypatch.setattr(ui, "ask_first", lambda parent, action, title, text, accept, **k: asked.append(action) or False)
    data = found(told=found()["items"][:1], taken=["python@3.12.16"])
    window.outdated_checked(data, None)
    assert window.outdated_button.isVisibleTo(window) and "3" in window.outdated_button.text()
    assert "radare2" in window.outdated_button.toolTip()
    assert notes[0][0] == "New updates: 3" and "radare2" in notes[0][1], "the list's count; the new one named"
    assert notes[1] == ("Updated what runs here", "python@3.12.16")
    assert asked == [], "notify and auto ask nothing"
    ask = found(modes={"mcp": "ask", "toolchain": "notify"})
    window.outdated_checked(ask, None)
    assert asked == ["outdated-update"]
    window.outdated_checked(ask, None)
    assert asked == ["outdated-update"], "asked once per update (state.json)"
    window.outdated_checked(found(items=[]), None)
    assert not window.outdated_button.isVisibleTo(window)


def test_the_mcp_page_marks_an_older_instance_and_restarts_it_asked_first(qapp, tmp_path, monkeypatch, english):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    from sandbox_ai_app import widgets
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(ui, "background", lambda function, *args, done, **kw: done(function(*args), None))
    sai = backend.SandboxAI()
    older = [{"instance": "radare2", "runs": "x@sha256:" + "1" * 64, "defined": "x@sha256:" + "2" * 64}]
    monkeypatch.setattr(sai, "host_mcp_servers", lambda host: [("radare2", "running", "", "x", "sandbox-ai-mcp")])
    monkeypatch.setattr(sai, "host_mcp_notes", lambda host: {"radare2": {"problem": None, "below": {},
                                                                         "newer": None, "older": older}})
    restarted = []
    monkeypatch.setattr(sai, "host_mcp_restart", lambda host, name: restarted.append((host, name)) or
                        {"restarted": ["radare2"], "not_restarted": []})
    asked = []
    monkeypatch.setattr(ui, "ask_first", lambda parent, action, title, text, accept, **k: asked.append(action) or True)
    page = ui.McpPage(sai)
    try:
        state = page.servers.item(0, 1)
        tips = " ".join(page.servers.item(0, column).toolTip() for column in range(page.servers.columnCount()))
        assert "runs an older image" in state.text() and "sandbox-ai mcp restart radare2" in tips
        page.servers.selectRow(0)
        assert page.restart_button.isEnabled()
        page.restart_button.click()
        assert asked == ["mcp-instance-restart"] and restarted == [("local", "radare2")]
        assert "Restarted: radare2." in page.catalog_status.toPlainText()
    finally:
        page.close()
        page.deleteLater()


def test_the_hosts_page_shows_each_hosts_count():
    info = {"version": "0.2.2", "kind": "user", "update_mode": "notify", "outdated": 3}
    assert "outdated: 3" in hosts_page.version_text(info)
    assert "outdated" not in hosts_page.version_text({**info, "outdated": 0})


def test_e2e_the_backend_reads_the_real_command(env, tmp_path, monkeypatch):
    """backend.SandboxAI().outdated() through ./sandbox-ai outdated --json (no catalog read yet: nothing outdated)."""
    sai = backend.SandboxAI()
    if not sai.has_outdated():
        pytest.skip("this sandbox-ai has no outdated")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    data = sai.outdated()
    assert data["items"] == [] or all(i["kind"] in backend.OUTDATED_KINDS for i in data["items"])
    assert data["modes"] == {"mcp": "notify", "toolchain": "notify"}
    sai.set_outdated_mode("mcp", "ask")
    assert sai.outdated()["modes"]["mcp"] == "ask"
    with pytest.raises(ValueError):
        sai.set_outdated_mode("mcp", "sometimes")
