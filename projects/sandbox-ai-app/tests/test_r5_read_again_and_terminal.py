"""After a fix, what a line said is read again also where the dialog has no refresh of its own, and a window without
a terminal uses the app's (dead-end audit r5 S7, S8).

S7: Update everything… - the plan could not be read (the secrets locked), Unlock…, the password taken - and the line
stayed, Update stayed greyed: a status line's fix ran the page's refresh, and a dialog has none. Now the line keeps
the call whose failure it says (again.py: the background call being handled when its text is set) and runs that once
more after its fix.
S8: the Operator window is a window of its own without in_terminal: "Update sandbox-ai" on this machine ended in
"Not updated: No terminal to run it in: git -C … pull --ff-only". update_offer.window_of now falls back to the app's
main window (its terminal tabs) for every window that has none."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QMainWindow, QPushButton, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, said_fix, unlock_offer, update_all_view, update_offer, widgets  # noqa: E402
from test_update_all_app import PLAN  # noqa: E402

LOCKED = "sandbox-ai: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock"


class Sai:
    directory = "/nonexistent"

    def __init__(self):
        self.locked, self.plans = True, 0

    def secrets_unlock(self, *_):
        return 0, "", ""

    def remote_hosts(self):
        return []

    def update_all_plan(self, hosts=(), newest=False):
        self.plans += 1
        if self.locked:
            raise ValueError(LOCKED)
        return backend.update_all_data({"plan": PLAN})["plan"]


def wait(qapp, condition, seconds=10):
    import time
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    return condition()


def test_update_everything_reads_its_plan_again_after_the_unlock(qapp, monkeypatch):
    sai = Sai()
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})

    def unlocked(parent, sai_, host, then=None, note=""):
        sai.locked = False
        then()
    monkeypatch.setattr(unlock_offer, "offer", unlocked)
    dialog = update_all_view.UpdateAllDialog(sai)
    dialog.show()
    try:
        assert wait(qapp, lambda: "locked" in dialog.plan_label.text())
        assert not dialog.update_button.isEnabled()
        why = dialog.update_button.toolTip()
        assert "plan" in why.lower(), "greyed with its reason (S14)"
        unlock = [b for b in dialog.findChildren(QPushButton) if b.objectName() == "own_fix_button" and b.isVisible()]
        assert [b.text() for b in unlock] == ["Unlock…"]
        QTest.mouseClick(unlock[0], Qt.MouseButton.LeftButton)
        assert wait(qapp, lambda: dialog.update_button.isEnabled()), dialog.plan_label.text()
        assert sai.plans == 2 and "locked" not in dialog.plan_label.text()
        assert "0.2.87" in dialog.plan_label.text()
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_a_line_without_a_page_read_runs_the_call_that_failed_again(qapp, monkeypatch):
    """The mechanism, for any dialog: no refresh up the parents, no update_then given."""
    holder = QWidget()
    holder.sai = Sai()
    QVBoxLayout(holder)
    label = widgets.plain_label("")
    holder.layout().addWidget(label)
    holder.show()
    calls = []

    def read():
        calls.append(1)
        if len(calls) == 1:
            raise ValueError(LOCKED)
        return "fine"
    monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai_, host, then=None, note="": then())
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
    widgets.background(read, owner=holder, done=lambda result, error: label.setText(
        f"Not read: {error}" if error else result))
    assert wait(qapp, lambda: "locked" in label.text())
    QTest.mouseClick(label.own_fix, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: label.text() == "fine") and len(calls) == 2
    holder.close()
    holder.deleteLater()


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ran = []

    def in_terminal(self, argv, title="", embedded=None, cwd=None, ended=None):
        self.ran.append(list(argv))
        return True


@pytest.fixture
def main(qapp, monkeypatch):
    one = Main()
    monkeypatch.setattr(update_offer, "default_window", one)
    yield one
    one.close()
    one.deleteLater()
    qapp.processEvents()


def test_a_window_of_its_own_updates_this_machine_in_the_apps_terminal(main, qapp, monkeypatch):
    other = QMainWindow()  # (as the Operator window: no parent, no in_terminal)
    other.show()
    monkeypatch.setattr(backend, "update_route", lambda directory: ("git", "/opt/sandbox-ai"))
    monkeypatch.setattr(backend, "self_update_command", lambda sai, route, where=None: ["git", "-C", where, "pull",
                                                                                         "--ff-only"])
    shown = []
    monkeypatch.setattr(update_offer, "said", lambda parent, title, text, warning=False: shown.append((title, text)))
    assert update_offer.window_of(other) is main
    assert update_offer.run(other, Sai(), "local") is True
    assert main.ran == [["git", "-C", "/opt/sandbox-ai", "pull", "--ff-only"]] and shown == []
    other.close()
    other.deleteLater()


def test_the_operator_window_has_the_apps_terminal_for_its_fixes(main, qapp, monkeypatch):
    other = QMainWindow()
    other.show()
    sai = Sai()
    sai.host_commands_terminal = lambda host, commands: ["ROOT", host, *map(" ".join, commands)]
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    assert said_fix.run(other, sai, "local", said_fix.Fix([["sudo", "modprobe", "tun"]]))
    assert main.ran == [["ROOT", "local", "sudo modprobe tun"]]
    other.close()
    other.deleteLater()


def test_the_main_window_is_the_apps_terminal():
    import ast
    from pathlib import Path
    source = (Path(update_offer.__file__).parent / "ui_window.py").read_text(encoding="utf-8")
    assert any(isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "update_offer.default_window"
               for node in ast.walk(ast.parse(source))), "MainWindow sets update_offer.default_window"
