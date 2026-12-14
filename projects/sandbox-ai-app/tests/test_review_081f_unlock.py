"""Review 0.2.81 f: Unlock… (unlock_offer) - what asked for it may be gone when the unlock comes back."""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, unlock_offer, widgets  # noqa: E402
# (imported before a test puts stand-ins into widgets: a module first imported meanwhile would keep them for good)
from sandbox_ai_app import board_view, session_state_dialogs as D, ui  # noqa: E402,F401
from test_secret_ask import PASSWORD, lock  # noqa: E402
from test_unlock_everywhere_app import STORE_WORDS, cli, sai, typed  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_a_dialog_closed_while_its_unlock_runs_is_not_touched_when_it_comes_back(qapp, sai, cli, monkeypatch):  # noqa: F811
    """Duplicate… ended locked, Unlock…, the password typed - and the dialog closed while the host is asked (an unlock
    over SSH takes seconds): its command was run again on the deleted dialog (RuntimeError: Internal C++ object
    already deleted, out of the unlock's answer), and a failure was told to a parent that is gone. The secrets are
    unlocked all the same; nothing of the dialog runs."""
    answers, shown = [], []
    monkeypatch.setattr(widgets, "background", lambda function, *args, done, **more: answers.append((function, done)))
    monkeypatch.setattr(widgets, "warn", lambda parent, *a, **k: shown.append(("warn", parent)))
    dialog = D.DuplicateDialog(None, sai, "web")
    dialog.ran(None, ValueError(STORE_WORDS))
    lock(cli)
    typed(monkeypatch, PASSWORD)
    dialog.unlock_button.click()
    assert len(answers) == 1, "the unlock runs in the background"
    dialog.close()
    dialog.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    assert not unlock_offer.alive(dialog)
    function, done = answers.pop()
    done(function(), None)  # (raised: the dialog's own command run again on what is deleted)
    assert "local" not in cli.locked, "unlocked all the same"
    # ... and a failure that is final is told without the parent that is gone
    lock(cli)
    dialog = D.DuplicateDialog(None, sai, "web")
    dialog.ran(None, ValueError(STORE_WORDS))
    typed(monkeypatch, PASSWORD)
    dialog.unlock_button.click()
    dialog.close()
    dialog.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    function, done = answers.pop()
    done(("update sandbox-ai there", True), None)
    assert shown == [("warn", None)]
