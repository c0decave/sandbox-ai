"""After a fix ran, what was not read is read again by itself (dead-end audit r6 F3) and a refusal is kept whole
with its fix (F2). One mechanism for every status line (widgets.NoticeLabel.again_target): what its page gave
(update_then), else the very call whose failure the line says - with the same handler -, else the read of the page
the line is on (never a page behind its dialog). Before, the Checkpoints dialog read the Sessions page again and
kept "Not read: … locked", and a refusal with a "copy these lines" block showed only the block's last line.

The scan at the end forces it for the whole window: with every command refused, no status line that offers a fix
is without something to run after it."""
import pathlib
import re

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialog, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, checkpoints_dialog, said_fix, widgets  # noqa: E402
from r6_fake import BLOCK, REFUSED, Launcher, fix_button, password, settle, wait  # noqa: E402
from test_r4_said_fix import Window  # noqa: E402
from test_ui import env  # noqa: E402,F401 - a home of its own

APP = pathlib.Path(checkpoints_dialog.__file__).parent


@pytest.fixture
def top(qapp, env, monkeypatch):  # noqa: F811
    """A window with the app's terminal and a page (its refresh counted) that a dialog is opened from."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(said_fix, "NOTED", {})
    one = Window()
    one.sai = backend.SandboxAI()
    monkeypatch.setattr(one.sai, "host_terminal", lambda host, *words, **kw: ["ssh", host, "sandbox-ai", *words],
                        raising=False)
    monkeypatch.setattr(one.sai, "host_commands_terminal", lambda host, commands: [
        "ROOT", host, *[" ".join(command) for command in commands]], raising=False)
    one.page.sai = one.sai
    one.show()
    yield one
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget is not one and widget.isVisible():
            widget.close()
    one.close()
    one.deleteLater()
    qapp.processEvents()


def checkpoints(top, qapp, host):
    dialog = checkpoints_dialog.CheckpointsDialog(top.page, top.sai, "web1", host=host, running=True, owner=top.page)
    dialog.show()
    assert wait(qapp, lambda: not dialog.busy)
    settle(qapp)
    return dialog


def test_the_last_words_of_a_refusal_keep_a_block_whole():
    assert said_fix.ending("progress\nsandbox-ai: no") == "sandbox-ai: no"
    assert said_fix.ending("") == "" and said_fix.ending("  \n") == ""
    kept = said_fix.ending("pulling\n" + BLOCK)
    assert REFUSED in kept and said_fix.parse(kept).commands == [["sudo", "modprobe", "tun"]]


@pytest.mark.parametrize("host", ["local", "h1"])
def test_checkpoints_a_refusal_with_a_block_keeps_its_reason_and_has_the_fix(top, qapp, monkeypatch, host):
    """F2: "Not read:   sudo modprobe tun" - the reason gone, nothing to press."""
    launcher = Launcher(monkeypatch, top.sai, {host: "block"})
    dialog = checkpoints(top, qapp, host)
    assert REFUSED[12:] in dialog.status.text() and "modprobe" not in dialog.status.text()
    (button,) = fix_button(dialog, "own_fix_button")
    assert button.text() == ("Run in a terminal…" if host == "local" else "Run in a terminal on h1…")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    launcher.modes[host] = "ok"
    asked = len(launcher.sent("checkpoint", "list"))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("checkpoint", "list")) > asked), "not read again after the fix"
    assert top.ran == [["ROOT", host, "sudo modprobe tun"]]
    assert wait(qapp, lambda: "No checkpoints" in dialog.status.text()), dialog.status.text()
    # the same shape for "Not taken"
    launcher.modes[host] = "block"
    QTest.mouseClick(dialog.take_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: "Not taken" in dialog.status.text())
    assert REFUSED[12:] in dialog.status.text() and fix_button(dialog, "own_fix_button")


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("mode", ["locked", "too-old"])
def test_checkpoints_reads_again_after_the_fix(top, qapp, monkeypatch, host, mode):
    """F3 (a): Unlock… / Update ran on the right host, "Not read: …" stayed."""
    from sandbox_ai_app import update_offer
    launcher = Launcher(monkeypatch, top.sai, {host: mode})
    password(monkeypatch)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    updated = []

    def update(parent, sai, host_, then=None, from_here=False):  # (the update itself: its own tests)
        updated.append(host_ or "local")
        launcher.modes[host] = "ok"
        if then is not None:
            then()
    monkeypatch.setattr(update_offer, "run", update)
    dialog = checkpoints(top, qapp, host)
    assert "Not read" in dialog.status.text()
    buttons = fix_button(dialog)
    assert len(buttons) == 1, [button.text() for button in buttons]
    asked = len(launcher.sent("checkpoint", "list"))
    QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("checkpoint", "list")) > asked), "not read again after the fix"
    assert wait(qapp, lambda: "No checkpoints" in dialog.status.text()), dialog.status.text()
    assert not fix_button(dialog) and top.read == [], "the page behind the dialog is not what was not read"
    if mode == "locked":
        assert launcher.sent("secrets", "unlock", host=host) and len(launcher.sent("secrets", "unlock")) == 1
    else:
        assert updated == [host]


def test_a_line_in_a_dialog_never_reads_the_page_behind_it(top, qapp):
    dialog = QDialog(top.page)
    QVBoxLayout(dialog)
    line = widgets.plain_label("")
    dialog.layout().addWidget(line)
    line.setText("sandbox-ai: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock")
    assert widgets.page_read(line) is None and line.again_target() is None
    dialog.refresh = lambda: top.read.append("dialog")
    assert widgets.page_read(line) == dialog.refresh
    inner = QWidget(top.page)
    QVBoxLayout(inner)
    own = widgets.plain_label("")
    inner.layout().addWidget(own)
    assert widgets.page_read(own) == top.page.refresh  # (on the page itself: its read)
    dialog.deleteLater()


# -- scans ------------------------------------------------------------------------------------------------------------

LAST_LINE = re.compile(r"splitlines\(\)\[-1:?\]")
# What keeps the last line of something that is no refusal of sandbox-ai's, by file: how often, and why.
NOT_A_REFUSAL = {
    "files.py": 1,  # the JSON summary line of a helper's output
    "traffic_page.py": 1,  # the JSON document's line
    "remote.py": 1,  # ssh's own last word (ssh_offer reads the whole)
    "prerequisites.py": 1,  # a preparation's progress line
    "said_fix.py": 1,  # ending itself
}


def test_no_code_keeps_only_the_last_line_of_what_a_command_said():
    """F2's class: the last line of a refusal with a block is a command. Every place that keeps the end of a
    failure asks said_fix.ending (the block kept whole, with its fix)."""
    found = {}
    for path in sorted(APP.glob("*.py")):
        count = len(LAST_LINE.findall(path.read_text(encoding="utf-8")))
        if count:
            found[path.name] = count
    assert found == NOT_A_REFUSAL, "use said_fix.ending(text, fallback) for the end of what a command said"


from test_ui import window as main_window  # noqa: E402,F401 - the real window


def named(label):
    """CLASS.attribute of the page or box that keeps LABEL, for the report."""
    seen = label.parentWidget()
    while seen is not None:
        for name, value in vars(seen).items():
            if value is label:
                return f"{type(seen).__name__}.{name}"
        seen = seen.parentWidget()
    return type(label).__name__


@pytest.mark.parametrize("mode", ["locked", "too-old", "block"])
def test_no_status_line_of_the_window_offers_a_fix_with_nothing_to_run_after_it(main_window, qapp, monkeypatch, mode):  # noqa: F811
    """The scan of F3's class, over the real window: every command of this machine and of h1 refused, every page and
    tab shown - a status line that offers a fix (its button, or the click on its words) knows what runs after it.
    Locked: each line's Unlock… is pressed too - the store of the host that said it is unlocked, and the line reads
    again by itself (its words go, or are another host's)."""
    from sandbox_ai_app import ui
    window = main_window
    launcher = Launcher(monkeypatch, window.sai, {"local": mode, "h1": mode})
    password(monkeypatch)
    monkeypatch.setattr(QDialog, "exec", lambda dialog, *args: 0)
    window.show()
    without, stayed, offered, pressed = [], [], 0, 0

    def look(where):
        nonlocal offered, pressed
        for label in window.findChildren(widgets.NoticeLabel):
            if not (label.isVisibleTo(window) and label.text() and label.fix_entry() is not None):
                continue
            offered += 1
            if label.again_target() is None:
                without.append(f"{where}: {named(label)}: {label.text()[:120]!r}")
            elif mode == "locked" and label.fix_entry()[0] == "Unlock…":
                said, before = label.text(), len(launcher.sent("secrets", "unlock"))
                label.fix_entry()[1]()
                pressed += 1
                if not wait(qapp, lambda: label.text() != said or label.fix_entry() is None, 4):
                    stayed.append(f"{where}: {named(label)}: {said[:120]!r} "
                                  f"(unlocked: {launcher.sent('secrets', 'unlock')[before:]})")
                launcher.modes.update({"local": mode, "h1": mode})

    for key, _ in ui.PAGES:
        window.show_page(key, raise_window=False)
        settle(qapp, 0.4)
        look(f"page {key}")
        page = getattr(window, key)
        for combo in page.findChildren(QtWidgets.QComboBox):  # (a page's host chooser: h1's answers too)
            at = combo.findData("h1")
            if at >= 0 and combo.isVisibleTo(window):
                combo.setCurrentIndex(at)
                settle(qapp, 0.3)
                look(f"page {key} on h1")
        for tabs in page.findChildren(QtWidgets.QTabWidget):
            for index in range(tabs.count()):
                if tabs.isVisibleTo(window) and tabs.isTabEnabled(index):
                    tabs.setCurrentIndex(index)
                    settle(qapp, 0.25)
                    look(f"page {key}, tab {tabs.tabText(index)!r}")
    assert without == [], "\n".join(dict.fromkeys(without))
    assert stayed == [], "not read again after the unlock:\n" + "\n".join(dict.fromkeys(stayed))
    assert offered >= 8 and (mode != "locked" or pressed >= 5), (offered, pressed)
