"""Review 0.2.81 f: the boards of two sessions of one folder (board_active.show_own) - their Undo goes with them."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend  # noqa: E402

import test_board_todos  # noqa: E402,F401
from test_board_todos import projects, window  # noqa: E402,F401
from test_clone_isolation_app import started, twins  # noqa: E402,F401
from test_pages_follow_host import close, isolated, make_window, sai  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_switching_between_the_boards_of_two_sessions_leaves_no_undo_stack_behind(qapp, twins, window, projects,
                                                                                  started, monkeypatch):
    """Each of two sessions of a folder has a board of its own (0.2.81), made anew at every switch while it is
    unchanged: the Undo of the one shown before stayed in the page and in its Undo group - one more with every click
    on the other session's tab, and with every Show the saved board / Show the active board."""
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtGui import QUndoStack
    from sandbox_ai_app import board_follow
    web, _api = projects
    records = {"orig": started(web, "4g"), "copy": started(web, "8g")}
    monkeypatch.setattr(window.sai, "session_start", lambda ident: records.get(ident))
    board, (first, second) = window.board, twins[:2]

    def stacks():
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        return len(board.undo_group.stacks()), len(board.findChildren(QUndoStack))
    assert board_follow.show(window, first, quiet=True) and board_follow.show(window, second, quiet=True)
    assert board.show_saved_board() and board.show_active_again()
    before = stacks()
    for _ in range(5):
        assert board_follow.show(window, first, quiet=True) and board_follow.show(window, second, quiet=True)
        assert board.show_saved_board() and board.show_active_again()
    assert stacks() == before
    # a board that was changed keeps its Undo, and the one shown is never the one dropped
    board.change("a change of the duplicate", lambda: board.board.first("limits").props.__setitem__("--memory", "9g"))
    assert board_follow.show(window, first, quiet=True) and board_follow.show(window, second, quiet=True)
    assert board.dirty() and board.board.first("limits").props["--memory"] == "9g"
    board.undo.undo()
    assert board.board.first("limits").props["--memory"] == "8g"
