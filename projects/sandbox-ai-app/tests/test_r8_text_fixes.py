"""A refusal shown in a text field has its fix right below it, then what failed runs again (dead-end audit r8 A8-3,
A8-4): widgets.refused_in / text_fix for a QPlainTextEdit pane, MessageText by itself.

Before: Session files' "Not read: …" (locked, too old, a canary's pause), the Kits page's message after a kit change
and the MCP page's Check all were words in a text field - the only buttons Find/Export/Refresh/Close, or none.
Driven on the real dialogs and pages with the faked launcher, on this machine and on h1. The guard at the end: no
text field is given an error's words but through refused_in."""
import ast
import json
import pathlib

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, kits_page, session_inspect_dialog, ui_mcp, update_offer, widgets  # noqa: E402
from r6_fake import Asks, Launcher, canary_listed, fix_button, password, settle, wait  # noqa: E402
from test_ui import env  # noqa: E402,F401

LISTING = {"home": "/root", "files": [{"name": "a.jsonl", "agent": "claude", "size": 10,
                                       "modified": "2026-12-26T00:00:00Z"}]}


@pytest.fixture
def fixes(qapp, monkeypatch):
    """The fixes answered: the password, yes to every question (the canary's too), the update flips the host."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    password(monkeypatch)
    Asks(monkeypatch, session_inspect_dialog, kits_page, ui_mcp)
    state = {}

    def update(parent, sai, host, then=None, from_here=False):
        state.setdefault("updated", []).append(host or "local")
        state["launcher"].modes[host or "local"] = "ok"
        if then is not None:
            then()
    monkeypatch.setattr(update_offer, "run", update)
    yield state
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.isVisible():
            widget.close()
    qapp.processEvents()


def press_the_fix(qapp, holder):
    buttons = fix_button(holder)
    assert len(buttons) == 1, [button.text() for button in buttons]
    QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
    return buttons[0].text()


def done_right(launcher, state, mode, host):
    if mode == "locked":
        assert launcher.sent("secrets", "unlock", host=host)
    elif mode == "too-old":
        assert state["updated"] == [host]
    else:
        assert launcher.sent("canaries", "resume", host=host)


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("mode", ["locked", "too-old", "canary"])
def test_session_files_not_read_has_its_fix_below_and_reads_the_file_again(fixes, qapp, env, monkeypatch, host,
                                                                            mode):  # noqa: F811
    sai = backend.SandboxAI()

    def answer(_host, words):
        if words[:2] == ("session", "files") and not any(word.startswith("--file") for word in words):
            return 0, json.dumps(LISTING), ""
        return None
    launcher = fixes["launcher"] = Launcher(monkeypatch, sai, {host: mode}, answer=answer,
                                            refuses=lambda _h, words: any(w.startswith("--file") for w in words))
    if mode == "canary":
        canary_listed(host)
    dialog = session_inspect_dialog.SessionInspectDialog(None, sai, "web1", kind="files", host=host)
    dialog.show()
    assert wait(qapp, lambda: dialog.table.rowCount() == 1)
    dialog.table.selectRow(0)
    assert wait(qapp, lambda: "Not read" in dialog.text.toPlainText())
    settle(qapp, 0.1)
    reads = len([one for one in launcher.asked if any(w.startswith("--file") for w in one[1])])
    words = press_the_fix(qapp, dialog)
    assert {"locked": "Unlock", "too-old": "Update", "canary": "canary"}[mode] in words, words
    assert wait(qapp, lambda: len([one for one in launcher.asked if any(w.startswith("--file") for w in one[1])])
                > reads), "the file is not read again"
    assert wait(qapp, lambda: "Not read" not in dialog.text.toPlainText())
    assert not fix_button(dialog), "the fix stays after the text it was for"
    done_right(launcher, fixes, mode, host)
    dialog.close()
    dialog.deleteLater()


class NewKit:
    def __init__(self, *_args):
        self.name = QtWidgets.QLineEdit("k1")

        class Agents:
            def chosen(self):
                return ["claude"]
        self.agents = Agents()

    def keep_draft(self, _key):
        return self


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("mode", ["locked", "too-old"])
def test_a_kit_change_refused_has_its_fix_below_the_message_and_runs_again(fixes, qapp, env, monkeypatch, host,
                                                                           mode):  # noqa: F811
    sai = backend.SandboxAI()
    launcher = fixes["launcher"] = Launcher(monkeypatch, sai, {}, refuses=lambda _h, words: words[:2] == ("kits", "new"))
    page = kits_page.KitsPage(sai, lambda *a, **k: True)
    page.resize(1300, 900)
    page.show()
    settle(qapp, 0.5)
    if host != "local":
        page.hosts.set_host(host)
        settle(qapp, 0.5)
    launcher.modes[host] = mode
    monkeypatch.setattr(kits_page, "NewKitDialog", NewKit)
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog: QtWidgets.QDialog.DialogCode.Accepted)
    page.new_kit()
    assert wait(qapp, lambda: launcher.sent("kits", "new", host=host) and fix_button(page))
    press_the_fix(qapp, page)
    assert wait(qapp, lambda: len(launcher.sent("kits", "new", host=host)) == 2), launcher.sent("kits", "new")
    done_right(launcher, fixes, mode, host)
    page.close()
    page.deleteLater()


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("mode", ["locked", "too-old"])
def test_mcp_check_all_refused_has_its_fix_below_and_checks_again(fixes, qapp, env, monkeypatch, host,
                                                                  mode):  # noqa: F811
    sai = backend.SandboxAI()
    launcher = fixes["launcher"] = Launcher(monkeypatch, sai, {},
                                            refuses=lambda _h, words: words[:2] == ("mcp", "check"))
    page = ui_mcp.McpPage(sai)
    page.resize(1200, 900)
    page.show()
    settle(qapp, 0.5)
    if host != "local":
        monkeypatch.setattr(page, "host", lambda: host)
    launcher.modes[host] = mode
    page.check_servers(every=True)
    assert wait(qapp, lambda: launcher.sent("mcp", "check", host=host) and fix_button(page)), \
        page.catalog_status.toPlainText()
    press_the_fix(qapp, page)
    assert wait(qapp, lambda: len(launcher.sent("mcp", "check", host=host)) == 2), launcher.sent("mcp", "check")
    done_right(launcher, fixes, mode, host)
    page.close()
    page.deleteLater()


APP = pathlib.Path(widgets.__file__).parent
ERROR_NAMES = {"error", "exc", "err", "problem", "reason"}


def test_no_text_field_is_given_an_errors_words_but_with_its_fix():
    """setPlainText(…error…) shows what failed with nothing to press: refused_in (or MessageText.setText, which offers
    the fix itself) is the way."""
    found = []
    for path in sorted(APP.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "setPlainText" and node.args and any(
                    isinstance(part, ast.Name) and part.id in ERROR_NAMES for part in ast.walk(node.args[0])):
                found.append(f"{path.name}:{node.lineno}")
    assert not found, f"a refusal written into a text field without its fix: {found}"
