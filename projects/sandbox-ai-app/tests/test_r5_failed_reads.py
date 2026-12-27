"""A read that failed is said as a failed read, with its fix (dead-end audit r5 S9, S11), and a start's MCP server
that no catalog has is fetched from here (S10).

S9: Remove MCP server… of a start on a host whose servers could not be read said "web1 reaches no MCP server now.
The servers there could not be read: …" in a plain box - its neighbours offer the update and go on.
S10: "… define it on the MCP servers page, or take it off the start." was words; now a button copies the server of
that name from the host that has it (sandbox-ai mcp copy) and the start goes on.
(S11, the Approvals page's notice: test_r5_approvals_notice.py.)"""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QInputDialog, QPushButton  # noqa: E402

from sandbox_ai_app import backend, unlock_offer, update_offer, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401
from test_remote_mcp_folder import (  # noqa: E402,F401 - the Board on host lab
    added, answer, board, host, lab, on_lab, sai,
)


LOCKED = "sandbox-ai: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock"


def session(name, state, host_="local", **record):
    return backend.Instance("session", f"session:{name}", name, run=f"codex-{name}" if state != "stopped" else None,
                            session=name, agent="codex", state=state, host=host_,
                            record={"kind": "session", "state": state, **record})


# -- S9 ------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("problem", ["too-old", "locked"])
def test_remove_mcp_server_says_the_failed_read_and_fixes_it_then_goes_on(window, qapp, monkeypatch, problem):  # noqa: F811
    page = window.sandboxes
    window.show_page("sandboxes", raise_window=False)
    monkeypatch.setattr(page, "several", lambda: False)
    monkeypatch.setattr(page, "stale", lambda instance: None, raising=False)
    monkeypatch.setattr(page, "current", lambda: session("web1", "running", "h1", attachable=True))
    monkeypatch.setattr(page, "live_servers", lambda instance: [])
    fixed, read = [], []

    def servers(name):
        read.append(name)
        if not fixed:
            if problem == "too-old":
                raise backend.HostTooOld("h1", ("mcp", "list"), [], needs="0.2.87")
            from sandbox_ai_app import ran  # (as SandboxAI.call notes what h1 said: this fake stands above it)
            ran.note("h1", (1, "", LOCKED))
            raise ValueError(LOCKED)
        return [("web", "running", "web1", "", "hub")]
    monkeypatch.setattr(page.sai, "host_mcp_servers", servers)
    monkeypatch.setattr(widgets, "AUTO_FIX", True)
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
    monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai_, host_, then=None, note="":
                        fixed.append(("unlock", host_)) or then())
    monkeypatch.setattr(update_offer, "run", lambda parent, sai_, host_, then=None, from_here=False:
                        fixed.append(("update", host_)) or then())

    class Box:
        def __init__(self):
            self.buttons = []

        def addButton(self, words, role):  # noqa: N802
            self.buttons.append(QPushButton(words))
            return self.buttons[-1]

        def setEscapeButton(self, button):  # noqa: N802 - (OK is every message's escape button: inform sets it)
            self.escape = button
    boxes = []
    monkeypatch.setattr(widgets, "_box", lambda *a, **k: boxes.append(Box()) or boxes[-1])
    for name in ("show_veiled", "show_modeless"):
        monkeypatch.setattr(widgets, name, lambda box: [b.click() for b in box.buttons
                                                        if b.objectName() == "update_offer_button"])
    offered = []
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(
        lambda parent, title, label, items, *a, **k: offered.append(list(items)) or ("", False)))
    page.remove_mcp()
    import time
    end = time.monotonic() + 10
    while not offered and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    said = "\n".join(text for _title, text, _details in widgets.SHOWN)
    assert "reaches no MCP server" not in said, said
    assert "could not be read" in said
    assert fixed == [("update" if problem == "too-old" else "unlock", "h1")]
    assert read == ["h1", "h1"] and offered == [["web"]], "read again after the fix, and the choice comes"


def test_a_start_that_really_reaches_none_says_so(window, qapp, monkeypatch):  # noqa: F811
    page = window.sandboxes
    from sandbox_ai_app import short_notices
    monkeypatch.setattr(short_notices, "SHOWN", [])
    page.choose_detach("h1", "web1", [], None)
    assert any("reaches no MCP server now" in text for _title, text in short_notices.SHOWN)


# -- S10 -----------------------------------------------------------------------------------------------------------------

def test_a_server_no_catalog_has_is_copied_from_the_host_that_has_it_and_the_start_goes_on(on_lab, lab, monkeypatch, wait):  # noqa: F811
    shown = on_lab(["nosuch"])
    answer(lab, monkeypatch)
    shown.start()
    assert shown.started == []
    said = "\n".join(text for title, text, _ in widgets.SHOWN if title == "Not started")
    assert "MCP server nosuch: no catalog of lab has it" in said
    assert "define it on the MCP servers page" not in said and "take it off the start" not in said
    panel = shown.preparing_panel
    words = [button.text() for button in panel.buttons]
    assert "Get nosuch from another host…" in words and "Open the MCP servers page" in words
    asked, copied = [], []
    monkeypatch.setattr(lab, "host_mcp_elsewhere", lambda target: asked.append(target) or [
        ("local", [{"name": "nosuch", "kind": "container", "catalog": ""}], None)])

    def copy(source, target, names, **choices):
        copied.append((source, target, tuple(names), choices.get("dry_run")))
        lab.lab_servers.append("nosuch")
        return {"from": source, "to": target, "servers": [{"name": "nosuch", "problems": []}], "written": True}
    monkeypatch.setattr(lab, "host_mcp_copy", copy)
    next(button for button in panel.buttons if button.text() == "Get nosuch from another host…").click()
    assert wait(lambda: len(shown.started) == 1, 20), (widgets.SHOWN[-3:], copied)
    assert asked == ["lab"] and copied == [("local", "lab", ("nosuch",), False)]


def test_no_host_has_it_is_said_with_the_page_that_adds_one(on_lab, lab, monkeypatch, wait):  # noqa: F811
    shown = on_lab(["nosuch"])
    answer(lab, monkeypatch)
    shown.start()
    monkeypatch.setattr(lab, "host_mcp_elsewhere", lambda target: [("local", [], None)])
    panel = shown.preparing_panel
    next(button for button in panel.buttons if button.text() == "Get nosuch from another host…").click()
    assert wait(lambda: any("No other host has an MCP server nosuch" in text for _t, text, _d in widgets.SHOWN), 20)
    assert shown.started == []
