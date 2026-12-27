"""Driven with real clicks (round 7, part C): the Hosts page's Add… and Edit… with their dialogs FILLED IN, while this
machine's sandbox-ai refuses the command - the secrets locked, too old (status 2), a block of lines to copy.

What must hold (the user: "Wir wollen immer direkt aus der App eine Lösung haben!"): the refusal is shown in a box
that has the button of its fix (Unlock…, Update sandbox-ai, Run in a terminal…) - never OK alone -, and what was
typed is not lost (Add…: the dialog opens filled in again). The real HostsPage and dialogs, the launcher faked with
its real words and statuses (r6_fake)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPushButton  # noqa: E402

from sandbox_ai_app import hosts_page, widgets  # noqa: E402
from r6_fake import Asks, Launcher, password, settle, wait  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401

MODES = ["locked", "too-old", "block"]
FIXES = ("unlock_button", "update_button", "update_offer_button", "own_fix_button", "said_fix_button")


def page_of(top, qapp):  # noqa: F811
    page = hosts_page.HostsPage(top.sai, top.in_terminal)
    top.page.layout().addWidget(page)
    page.show()
    assert wait(qapp, lambda: page.table.rowCount() >= 2), page.table.rowCount()
    settle(qapp)
    return page


def typed(monkeypatch, qapp, fill):
    """The dialog a button opens is shown, FILL(dialog) types into it, and its OK is clicked; the dialogs met."""
    met = []

    real = widgets.exec_dropped

    def exec_dropped(dialog, *args):
        if not isinstance(dialog, (hosts_page.AddHostDialog, hosts_page.EditHostDialog)):
            return real(dialog, *args)
        dialog.show()
        qapp.processEvents()
        fill(dialog)
        met.append(dialog)
        ok = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
        QTest.mouseClick(ok, Qt.MouseButton.LeftButton)
        return dialog.result()
    monkeypatch.setattr(widgets, "exec_dropped", exec_dropped)
    return met


def boxes(top, title):  # noqa: F811
    return [one for one in QtWidgets.QApplication.topLevelWidgets()
            if one.isVisible() and one is not top and one.windowTitle() == title]


def fixes_in(box):
    return [button for button in box.findChildren(QPushButton)
            if button.isVisibleTo(box) and button.isEnabled() and (
                button.objectName() in FIXES or button.text().startswith(("Unlock", "Update sandbox-ai", "Run in a")))]


@pytest.mark.parametrize("mode", MODES)
def test_add_a_host_refused_shows_the_fix_and_keeps_what_was_typed(top, qapp, monkeypatch, mode):  # noqa: F811
    Asks(monkeypatch, hosts_page)
    launcher = Launcher(monkeypatch, top.sai, {"local": mode},
                        refuses=lambda host, words: words[:2] == ("hosts", "add"))
    page = page_of(top, qapp)

    def fill(dialog):
        if not dialog.name.text():
            QTest.keyClicks(dialog.name, "ct9")
            QTest.keyClicks(dialog.ssh, "admin@192.0.2.19")
            QTest.keyClicks(dialog.description, "the ninth")
    met = typed(monkeypatch, qapp, fill)
    if mode == "locked":
        password(monkeypatch)
    QTest.mouseClick(page.add_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: launcher.sent("hosts", "add")), launcher.asked
    if mode == "locked":  # asked for the primary password at once, unlocked, and the host added: no box at all
        assert wait(qapp, lambda: launcher.sent("secrets", "unlock") and len(launcher.sent("hosts", "add")) == 2), \
            launcher.asked
        settle(qapp, 0.2)
        assert not boxes(top, "Add a host")
        return
    assert wait(qapp, lambda: boxes(top, "Add a host")), [w.windowTitle() for w in
                                                          QtWidgets.QApplication.topLevelWidgets() if w.isVisible()]
    settle(qapp, 0.2)
    (box,) = boxes(top, "Add a host")
    assert fixes_in(box), f"{mode}: the box has no fix: {[b.text() for b in box.findChildren(QPushButton)]}"
    box.close()
    # what was typed is there again
    QTest.mouseClick(page.add_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(met) == 2)
    assert met[1].name.text() == "ct9" and met[1].ssh.text() == "admin@192.0.2.19"
    assert met[1].description.text() == "the ninth"


@pytest.mark.parametrize("mode", MODES)
def test_edit_a_host_refused_shows_the_fix(top, qapp, monkeypatch, mode):  # noqa: F811
    asks = Asks(monkeypatch, hosts_page)
    launcher = Launcher(monkeypatch, top.sai, {"local": mode},
                        refuses=lambda host, words: words[:2] == ("hosts", "set"))
    page = page_of(top, qapp)
    assert page.select_host("h1")
    settle(qapp)
    typed(monkeypatch, qapp, lambda dialog: QTest.mouseClick(dialog.sudo, Qt.MouseButton.LeftButton))
    assert page.edit_button.isEnabled(), page.edit_button.toolTip()
    if mode == "locked":
        password(monkeypatch)
    QTest.mouseClick(page.edit_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: launcher.sent("hosts", "set")), launcher.asked
    assert asks.of("host-edit")
    if mode == "locked":
        assert wait(qapp, lambda: launcher.sent("secrets", "unlock") and len(launcher.sent("hosts", "set")) == 2), \
            launcher.asked
        settle(qapp, 0.2)
        assert not boxes(top, "Edit h1")
        return
    assert wait(qapp, lambda: boxes(top, "Edit h1"))
    settle(qapp, 0.2)
    (box,) = boxes(top, "Edit h1")
    assert fixes_in(box), f"{mode}: the box has no fix: {[b.text() for b in box.findChildren(QPushButton)]}"
    box.close()
