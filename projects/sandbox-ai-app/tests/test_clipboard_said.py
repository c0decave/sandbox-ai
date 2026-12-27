"""Class review R2-10 (B19.5, user report 2026-12-17: "Copied N characters" with an empty clipboard): a control says
Copied only when the clipboard holds the text afterwards; one that did not take it (Wayland without focus, a lost
owner) is said as "Not copied"."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QClipboard  # noqa: E402

from sandbox_ai_app import widgets  # noqa: E402


@pytest.fixture
def deaf(qapp, monkeypatch):
    """A clipboard that takes nothing."""
    QtWidgets.QApplication.clipboard().setText("before")
    monkeypatch.setattr(QClipboard, "setText", lambda self, text, mode=QClipboard.Mode.Clipboard: None)
    return QtWidgets.QApplication.clipboard()


def test_the_helper_says_whether_the_clipboard_holds_the_text(qapp):
    assert widgets.copy_to_clipboard("taken") and QtWidgets.QApplication.clipboard().text() == "taken"


def test_a_clipboard_that_takes_nothing_is_never_said_as_copied(deaf, monkeypatch):
    assert widgets.copy_to_clipboard("lost") is False
    from sandbox_ai_app.terminal_tools import TerminalHelper

    class View:
        said = []

        def status(self, text):
            self.said.append(text)
    view = View()
    TerminalHelper(view).copy_text("lost")
    assert view.said and view.said[-1].startswith("Not copied"), view.said
    # The supply chain's findings and the log window (run_logs.LogViewer.copy), on stand-ins of their widgets.
    from types import SimpleNamespace
    from sandbox_ai_app.supply_chain_view import SupplyChainView
    findings = SimpleNamespace(text=lambda: "findings", shown=[1], status=QtWidgets.QLabel())
    SupplyChainView.copy(findings)
    assert findings.status.text().startswith("Not copied"), findings.status.text()
    from sandbox_ai_app.run_logs import LogViewer
    text = QtWidgets.QPlainTextEdit("the log")
    log = SimpleNamespace(text=text, status=QtWidgets.QLabel(), shown_text=lambda: "the log")
    LogViewer.copy(log)
    assert log.status.text().startswith("Not copied"), log.status.text()
    # The Board's Copy command (a short notice says it).
    from sandbox_ai_app import board_view as frame
    noticed = []
    monkeypatch.setattr(frame, "short_notice", lambda parent, title, said, **kw: noticed.append(said))
    page = SimpleNamespace(commit_edits=lambda: None, command_text=lambda: "sandbox-ai claude")
    frame.BoardFrameMixin.copy_command(page)
    assert noticed and noticed[-1].startswith("Not copied"), noticed
