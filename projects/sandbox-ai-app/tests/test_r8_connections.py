"""The Connections page's refusals are the page's error with their fix (dead-end audit r8 A8-1, A8-3, A8-13, A8-16).

Before: a host's refusal of `list --json` (locked, too old, a block of commands to copy) went into an explanation -
hidden while "Show explanations" is off, the default -, so the page showed no source and no word; a refused
`activity` read was text in the detail pane with nothing to press, the launcher's "copy these lines" raw in it; and
Summary… without a log folder was a box with OK. Driven on the real page with the faked launcher, on host h1."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QMainWindow  # noqa: E402

from sandbox_ai_app import backend, remote_chooser, said_fix, ui_connections, update_offer, widgets  # noqa: E402
from r6_fake import REFUSED, Asks, Launcher, fix_button, password, settle, wait  # noqa: E402
from test_ui import env  # noqa: E402,F401

LISTED = [{"name": "web1", "kind": "session", "state": "running", "project": "/srv/p"}]


class Window(QMainWindow):
    def __init__(self, page):
        super().__init__()
        self.ran = []
        self.setCentralWidget(page)

    def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
        self.ran.append(list(argv))
        if ended is not None:
            ended(0)
        return True


@pytest.fixture
def made(qapp, env, monkeypatch):  # noqa: F811
    """made(MODES, ANSWER): (the page in a window, its faked launcher)."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(said_fix, "NOTED", {})
    tops = []

    def make(modes, answer=None):
        sai = backend.SandboxAI()
        launcher = Launcher(monkeypatch, sai, modes, answer=answer)
        monkeypatch.setattr(sai, "host_commands_terminal", lambda host, commands: [
            "ROOT", host, *[" ".join(command) for command in commands]], raising=False)
        one = ui_connections.ConnectionsPage(sai)
        top = Window(one)
        tops.append(top)
        top.resize(1200, 800)
        top.show()
        settle(qapp, 0.3)
        return one, launcher
    yield make
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget not in tops and widget.isVisible():
            widget.close()
    for top in tops:
        top.close()
        top.deleteLater()
    qapp.processEvents()


def answer(host, words):
    if words[:1] == ("list",):
        return 0, json.dumps(LISTED), ""
    return None


def on_h1(page, qapp):
    page.hosts.set_host("h1")
    settle(qapp, 0.3)


@pytest.mark.parametrize("mode", ["locked", "too-old", "block"])
def test_a_hosts_refused_list_is_the_pages_error_with_its_fix(made, qapp, monkeypatch, mode):
    page, launcher = made({"h1": mode}, answer)
    password(monkeypatch)
    Asks(monkeypatch)
    updated = []

    def update(parent, sai, host, then=None, from_here=False):
        updated.append(host)
        launcher.modes["h1"] = "ok"
        then()
    monkeypatch.setattr(update_offer, "run", update)
    on_h1(page, qapp)
    assert wait(qapp, lambda: page.read_error.isVisible()), "the refusal is not shown"
    assert not widgets.explanations_shown()
    assert "h1" in page.read_error.text() and page.read_error.property("role") == "notice-error"
    assert "(copy these lines)" not in page.read_error.text() and "modprobe" not in page.read_error.text()
    buttons = fix_button(page)
    assert len(buttons) == 1, [button.text() for button in buttons]
    words = buttons[0].text()
    assert {"locked": "Unlock", "too-old": "Update", "block": "Run in a terminal on h1"}[mode] in words, words
    asked = len(launcher.sent("list", host="h1"))
    if mode == "block":
        launcher.modes["h1"] = "ok"
        monkeypatch.setattr(widgets, "AUTO_ANSWER", True)  # (the terminal's question: yes)
    QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("list", host="h1")) > asked), "not read again after the fix"
    assert wait(qapp, lambda: page.directory.count() >= 1 and not page.read_error.isVisible()), page.read_error.text()
    if mode == "locked":
        assert launcher.sent("secrets", "unlock", host="h1")
    elif mode == "too-old":
        assert updated == ["h1"]
    else:
        assert page.window().ran == [["ROOT", "h1", "sudo modprobe tun"]]


@pytest.mark.parametrize("mode", ["locked", "block"])
def test_a_refused_log_read_is_the_pages_error_not_the_detail_panes_text(made, qapp, monkeypatch, mode):
    page, launcher = made({"h1": "ok"}, answer)
    password(monkeypatch)
    on_h1(page, qapp)
    assert wait(qapp, lambda: page.directory.count() >= 1)
    launcher.modes["h1"] = mode
    launcher.refuses = lambda host, words: words[:1] in (("activity",), ("logs",))
    page.load(force=True)
    assert wait(qapp, lambda: page.read_error.isVisible())
    assert "no answer" not in page.detail.toPlainText() and "copy these lines" not in page.detail.toPlainText()
    assert REFUSED[12:] in page.read_error.text() if mode == "block" else "locked" in page.read_error.text()
    (button,) = fix_button(page)
    if mode == "block":
        launcher.modes["h1"] = "ok"
        monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    asked = len(launcher.sent("activity", host="h1"))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("activity", host="h1")) > asked), "the log is not read again"
    assert wait(qapp, lambda: not page.read_error.isVisible())


def test_summary_without_a_log_folder_chooses_one_and_goes_on(made, qapp, monkeypatch):
    page, launcher = made({}, lambda host, words: (0, json.dumps(
        [{"name": "web1", "kind": "session", "state": "running"}]), "") if words[:1] == ("list",) else None)
    on_h1(page, qapp)
    assert wait(qapp, lambda: page.directory.count() >= 1)
    chosen = []
    monkeypatch.setattr(remote_chooser, "choose_folder", lambda *a, **k: chosen.append(a[1]) or "/srv/p")
    monkeypatch.setattr(ui_connections.RC, "choose_folder", remote_chooser.choose_folder)
    read = []
    monkeypatch.setattr(page.sai, "host_log_summary", lambda host, source: read.append((host, source)) or {},
                        raising=False)
    shown = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", shown)
    page.summary_button.click()
    assert chosen == ["h1"], "the folder is not chosen in place"
    assert wait(qapp, lambda: read == [("h1", ["--project", "/srv/p"])]), read
    assert not [one for one in shown if "Choose a log folder first" in one[1]]
    assert launcher is not None
