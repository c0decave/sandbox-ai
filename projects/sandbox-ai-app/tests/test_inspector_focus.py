"""The properties keep the keyboard (feedback 2026-11-11): a list field takes what was typed after a pause, and the
change makes the inspector's rows anew - the field being typed in keeps the focus, the text as typed (its last empty
line too) and the cursor, also in a floating panel."""
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend  # noqa: E402
from sandbox_ai_app.board_view import LinesEdit  # noqa: E402

from test_board_view import page  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_typing_in_a_list_field_keeps_the_focus_across_the_commit(page, qapp):
    # (the network's lists are one field of kinds since 2026-11-19 - list_fields, test_list_fields; a part with
    # list fields of one value per line: the approvals' hidden files and rulesets)
    page.add_node("approvals")
    network = page.board.first("approvals")
    holder = QtWidgets.QWidget()
    holder.setLayout(QtWidgets.QVBoxLayout())
    holder.layout().addWidget(page.inspector_holder)
    holder.show()
    holder.activateWindow()
    page.inspected = network.id
    page.inspect(network)
    for _ in range(5):
        qapp.processEvents()
    lists = page.inspector_holder.findChildren(LinesEdit)
    assert lists, "the approvals part has list fields"
    field = lists[0]
    index = lists.index(field)
    field.setFocus()
    qapp.processEvents()
    QTest.keyClicks(field, "10.0.0.5:22")
    QTest.keyClick(field, "\r")
    field.timer.timeout.emit()  # the pause: the list is taken, the board changed
    for _ in range(5):
        qapp.processEvents()
    page.inspect_timer.timeout.emit()  # the rows made anew
    qapp.processEvents()
    focused = QtWidgets.QApplication.focusWidget()
    assert isinstance(focused, LinesEdit) and focused is not field
    assert page.inspector_holder.findChildren(LinesEdit).index(focused) == index
    assert focused.toPlainText().endswith("10.0.0.5:22\n"), "the new empty line stays"
    assert focused.textCursor().position() == len(focused.toPlainText())
    QTest.keyClicks(focused, "10.0.0.6:22")
    assert focused.values()[-2:] == ["10.0.0.5:22", "10.0.0.6:22"]
    holder.close()


def test_a_field_typed_into_is_kept_when_another_part_is_selected(page, qapp):
    """The bug class of 2026-11-16 (set, gone after switching): a field of the inspector the keyboard was still in
    when another part was selected (the parts list by keyboard, a finding, a search) lost what was typed - the rows
    were made anew for the other part. It is taken for the part it was typed for, as leaving the field would."""
    agent, network = page.board.first("agent"), page.board.first("network")
    holder = QtWidgets.QWidget()
    holder.setLayout(QtWidgets.QVBoxLayout())
    holder.layout().addWidget(page.inspector_holder)
    holder.show()
    holder.activateWindow()
    made = []
    rows = page.inspect_rows
    page.inspect_rows = lambda node: made.append(time.monotonic()) or rows(node)
    page.inspected = agent.id
    page.inspect(agent)
    # (the rows are made anew by every late answer - the part's logins, images, sessions - each in the background:
    # CI #267/#268, where they came while it typed, the field was deleted under it or the keyboard was not in the
    # window. Typed once they are all there, and once the window is the active one - restore_focus's condition)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and (not made or time.monotonic() - made[-1] < 0.8):
        QTest.qWait(50)
    QTest.qWaitForWindowActive(holder, 3000)
    field = next(e for e in page.inspector_holder.findChildren(QtWidgets.QLineEdit)
                 if e.placeholderText() == "e.g. --verbose")
    field.setFocus()
    qapp.processEvents()
    QTest.keyClicks(field, "--verbose")
    assert QtWidgets.QApplication.focusWidget() is field and agent.props.get("arguments") != "--verbose"
    page.scene.clearSelection()
    page.items[network.id].setSelected(True)
    page.inspect_timer.timeout.emit()
    for _ in range(5):
        qapp.processEvents()
    assert agent.props.get("arguments") == "--verbose"
    holder.close()


def test_the_properties_panel_fits_nothing_once_its_dock_is_gone(qapp, monkeypatch):
    """GitHub CI 0.2.81 (test_notifications, "Internal C++ object (PanelDock) already deleted", five times): a window
    of an earlier test was gone with its panels, the Board's properties asked in the next turn of the event loop
    (LayoutWatch: the rows were laid out again) for the panel to be fitted - fit_inspector touched the dock whose C++
    object was deleted. The request of a window that is gone is nothing."""
    from shiboken6 import delete
    from sandbox_ai_app import terminal, ui, widgets
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    try:
        window.show()
        qapp.processEvents()
        dock = window.docks["inspector"]
        delete(dock)  # (its panel deleted with the window's C++ side; the Python window and its page stay)
        window.fit_inspector()  # raised RuntimeError
        window.fit_inspector(opened=True)
        qapp.processEvents()
    finally:
        window.shutdown()
        window.close()
