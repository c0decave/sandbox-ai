"""Windows of long-running operations (copy and move of a session, the state's duplicate / export / import, a bundle's
export and import) can be minimized into an indicator of the main window and restored by a click (user 2026-12-09:
"alle Arten von Fenstern ... irgendwo minimieren, aber auch wieder maximieren"). The mark is on the shared base: a
dialog that is long-running (MINIMIZABLE, or one of the app's registered ones) gets a [-] beside its [x] while it runs;
the operation keeps running while the window is hidden, the indicator says running / finished until the window is
opened again."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QVBoxLayout  # noqa: E402

from sandbox_ai_app import minimized, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and the window of the UI tests


@pytest.fixture(autouse=True)
def close_controls_installed():
    """As the app does (main.py), for each test: the conftest gives every test Qt's own dialog methods."""
    widgets.window_close_controls(QApplication.instance() or QApplication([]))


class Slow(QDialog):
    """A stand-in for a copy window: it has a running command until the test ends it."""
    MINIMIZABLE = True

    def __init__(self, parent=None, title="Copy session a to a host"):
        super().__init__(parent)
        self.setWindowTitle(title)
        QVBoxLayout(self).addWidget(QLabel("output"))
        self.running = True


def mini(dialog):
    return dialog.findChild(QtWidgets.QToolButton, "minimizeCorner", Qt.FindChildOption.FindDirectChildrenOnly)


def flush(qapp):
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    qapp.processEvents()


@pytest.fixture(autouse=True)
def clean():
    yield
    minimized.windows().forget_all()


def test_a_long_running_dialog_has_a_minimize_button_while_it_runs_and_others_have_none(qapp):
    dialog = Slow()
    dialog.show()
    qapp.processEvents()
    assert mini(dialog) is not None and mini(dialog).isVisible()
    assert mini(dialog).accessibleName() == "Minimize" and "keeps running" in mini(dialog).toolTip()
    close = dialog.findChild(widgets.CloseCorner, "closeCorner", Qt.FindChildOption.FindDirectChildrenOnly)
    assert mini(dialog).geometry().right() < close.geometry().left(), "beside the [x], not over it"
    dialog.running = False
    minimized.windows().poll()
    assert not mini(dialog).isVisible(), "nothing runs: nothing to minimize"
    dialog.close()
    plain = QDialog()
    QVBoxLayout(plain).addWidget(QLabel("x"))
    plain.show()
    qapp.processEvents()
    assert mini(plain) is None
    plain.close()
    box = QMessageBox()
    box.show()
    qapp.processEvents()
    assert mini(box) is None
    box.close()


def test_the_apps_copy_move_and_state_dialogs_are_registered_without_a_mark_of_their_own(qapp):
    from sandbox_ai_app import agent_parts_view, bundle_dialogs, session_state_dialogs, session_transfer
    for cls in (session_transfer.SessionTransferDialog, session_state_dialogs.DuplicateDialog,
                session_state_dialogs.StateExportDialog, session_state_dialogs.ImportDialog,
                bundle_dialogs.ExportDialog, bundle_dialogs.ImportDialog):
        assert minimized.long_running_class(cls), cls
    assert not minimized.long_running_class(agent_parts_view.ImportDialog)


def test_minimizing_hides_it_keeps_it_alive_and_the_caller_goes_on(qapp):
    """exec() returns when the window is hidden; the caller deletes the dialog afterwards (as the Sessions page does):
    that must not end the operation's window."""
    from shiboken6 import isValid
    dialog = Slow()
    clicks = []

    def press():
        if mini(dialog) is not None and mini(dialog).isVisible():
            mini(dialog).click()
        else:
            clicks.append("not yet")
            QTimer.singleShot(20, press)
    QTimer.singleShot(0, press)
    QTimer.singleShot(5000, dialog.reject)  # (a failure ends the test instead of hanging)
    dialog.exec()
    assert dialog.result() == 0 and minimized.windows().rows(), clicks
    dialog.deleteLater()  # (what the caller does)
    flush(qapp)
    assert isValid(dialog) and not dialog.isVisible() and dialog.windowTitle() == "Copy session a to a host"
    assert [(title, state) for _d, title, state in minimized.windows().rows()] == [
        ("Copy session a to a host", "running")]
    dialog.running = False
    assert minimized.windows().rows()[0][2] == "finished"
    minimized.windows().restore(dialog)
    assert dialog.isVisible() and minimized.windows().rows() == []
    assert not dialog.isModal(), "the rest of the app stays usable"
    dialog.close()
    flush(qapp)
    assert not isValid(dialog), "closed after the restore: gone for good"


def test_a_window_closed_while_minimized_leaves_the_indicator(qapp):
    dialog = Slow()
    dialog.show()
    qapp.processEvents()
    mini(dialog).click()
    assert len(minimized.windows().rows()) == 1
    dialog.reject()
    assert minimized.windows().rows() == []


def test_the_indicator_follows_the_minimized_windows(qapp):
    indicator = minimized.Indicator()
    assert indicator.isHidden()
    one, two = Slow(title="Copy session a to a host"), Slow(title="Move session b to a host")
    for dialog in (one, two):
        dialog.show()
        qapp.processEvents()
    mini(one).click()
    assert not indicator.isHidden() and "1" in indicator.text()
    mini(two).click()
    assert "2" in indicator.text()
    assert [action.text() for action in indicator.menu().actions()][:2] == [
        "Copy session a to a host: running", "Move session b to a host: running"]
    two.running = False
    minimized.windows().poll()
    assert "Move session b to a host: finished" in [a.text() for a in indicator.menu().actions()]
    assert indicator.property("state") == "running", "one still runs"
    one.running = False
    minimized.windows().poll()
    assert indicator.property("state") == "finished"
    indicator.menu().actions()[0].trigger()
    assert one.isVisible() and len(minimized.windows().rows()) == 1
    two.reject()
    one.reject()
    assert indicator.isHidden()


def test_the_main_window_has_the_indicator_in_its_status_bar(window, qapp):
    indicator = window.minimized_indicator
    assert indicator.parentWidget() is window.statusBar() and indicator.isHidden()
    dialog = Slow(window)
    dialog.show()
    qapp.processEvents()
    mini(dialog).click()
    assert not indicator.isHidden() and not dialog.isVisible()
    minimized.windows().poll()
    dialog.running = False
    minimized.windows().poll()
    assert "Copy session a to a host" in window.statusBar().currentMessage(), "told when it ended meanwhile"
    indicator.click()  # (one window: the click opens it)
    assert dialog.isVisible() and indicator.isHidden()
    dialog.reject()


def test_a_second_window_of_a_kind_whose_operation_runs_minimized_shows_that_one(window, qapp):
    """One dialog of a kind per window is the app's rule (a second one brings the open one forward); a minimized one
    whose operation still runs counts as open - else a second copy of a session starts beside the first."""
    widgets.nonblocking_dialogs()
    first = Slow(window)
    first.show()
    qapp.processEvents()
    mini(first).click()
    assert not first.isVisible()
    second = Slow(window)
    QTimer.singleShot(3000, second.reject)  # (a failure ends the test instead of hanging)
    assert second.exec() == QDialog.DialogCode.Rejected
    assert first.isVisible() and minimized.windows().rows() == [], "the running one is shown again"
    assert not second.isVisible()
    first.reject()


def test_a_minimized_window_whose_operation_ended_does_not_hold_its_kind(window, qapp):
    widgets.nonblocking_dialogs()
    first = Slow(window)
    first.show()
    qapp.processEvents()
    mini(first).click()
    first.running = False
    second = Slow(window)
    second.running = False
    QTimer.singleShot(200, second.accept)
    QTimer.singleShot(3000, second.reject)
    assert second.exec() == QDialog.DialogCode.Accepted
    assert len(minimized.windows().rows()) == 1
    first.reject()


def test_the_keyboard_minimizes_a_running_window_and_only_that(qapp):
    from PySide6.QtGui import QShortcut
    dialog = Slow()
    dialog.show()
    qapp.processEvents()
    key = [s for s in dialog.findChildren(QShortcut) if s.key().toString() == minimized.MINIMIZE_KEY]
    assert key and minimized.MINIMIZE_KEY in mini(dialog).toolTip()
    dialog.running = False
    minimized.windows().poll()
    key[0].activated.emit()
    assert minimized.windows().rows() == [], "nothing runs: nothing to minimize"
    dialog.running = True
    minimized.windows().poll()
    key[0].activated.emit()
    assert len(minimized.windows().rows()) == 1 and not dialog.isVisible()
    dialog.reject()


def test_an_indicator_that_is_gone_is_not_told_again(qapp):
    """The main window (and its status bar's indicator) can be made and deleted again (tests, a restart of the window):
    the one list of minimized windows must not call into the deleted widget."""
    from PySide6.QtWidgets import QWidget
    host = QWidget()
    indicator = minimized.Indicator(host)
    host.deleteLater()
    flush(qapp)
    dialog = Slow()
    dialog.show()
    qapp.processEvents()
    mini(dialog).click()  # (changed is emitted: no "C++ object already deleted")
    minimized.windows().poll()
    dialog.reject()
    del indicator
