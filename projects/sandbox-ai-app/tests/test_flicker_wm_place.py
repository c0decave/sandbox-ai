"""A dialog does not jump back and forth at every size it gets (user 2026-12-10: the windows flicker, the window manager is
spectrwm). spectrwm centres every window it floats - a dialog, transient or not - on the screen at each size the app
gives it (tests/recorded/spectrwm_3_4_1.json: recorded from the real window manager under Xvfb, by scripts/wm_answers.py);
the app centres a dialog over its window, a few pixels away from that (the main window is tiled to (1, 19, 1364, 748), the
screen is 1366x768: 9 px higher), and refit moved the dialog back after every answer of the window manager: at every open
and at every change of size the dialog was seen at the window manager's place and, a few milliseconds later, at its own.

CentringWindowManager imitates the recorded answers (and test_the_stand_in_answers_as_the_recorded_window_manager_did
keeps it to them); the dialog is left where the window manager put it."""
import json
import os
from pathlib import Path

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, widgets  # noqa: E402

from flicker_probe import settle, spin  # noqa: E402
from test_dialog_sizes import screens  # noqa: E402,F401
from test_ui import env, window  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

RECORDED = json.loads((Path(__file__).resolve().parent / "recorded" / "spectrwm_3_4_1.json").read_text())
SCREEN = QtCore.QRect(0, 0, *RECORDED["screen"])
Event = QtCore.QEvent.Type


class CentringWindowManager(QtCore.QObject):
    """What spectrwm does with a floating window as the recording shows it: at each Show and each resize the app asks
    for, a moment later the window is moved to the centre of the screen (a move alone is left as it is). Its moves are
    those the window system sends (`answering`: widgets.from_window_system tells them from the app's). WHO says by whom
    each Move came: [(x, y, by the window manager)]."""

    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog, self.answering, self.moves, self.pending = dialog, False, [], False
        dialog.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is not self.dialog:
            return False
        kind = event.type()
        if kind in (Event.Show, Event.Resize) and not self.answering and not self.pending and \
                (kind == Event.Show or event.size() != event.oldSize()):
            self.pending = True
            QtCore.QTimer.singleShot(0, self.centre)
        elif kind == Event.Move:
            self.moves.append((event.pos().x(), event.pos().y(), self.answering))
        return False

    def centre(self):
        self.pending = False
        size = QtWidgets.QWidget.size(self.dialog)
        where = QtCore.QPoint((SCREEN.width() - size.width()) // 2, (SCREEN.height() - size.height()) // 2)
        self.answering = True
        try:
            if where != self.dialog.pos():
                QtWidgets.QWidget.move(self.dialog, where)
        except RuntimeError:  # (deleted)
            pass
        finally:
            self.answering = False


@pytest.fixture
def centring(monkeypatch):
    """The window manager's moves are the window system's (offscreen sends none of its own)."""
    made = []
    monkeypatch.setattr(widgets, "from_window_system", lambda event: bool(made and made[-1].answering))
    return made


def test_the_stand_in_answers_as_the_recorded_window_manager_did(qapp, centring):
    """The recorded answers of spectrwm to a dialog's show and resize (the dialog list of the recording): the centre of
    the 1366x768 screen at each; a move alone no answer."""
    dialog = QtWidgets.QDialog()
    dialog.resize(400, 200)
    dialog.move(100, 100)
    wm = CentringWindowManager(dialog)
    centring.append(wm)
    dialog.show()
    spin(80)
    steps = RECORDED["dialog"][:2]
    assert wm.moves[-1][:2] == tuple(steps[0]["answer"][0][1:]), "the answer to the show: the screen's centre"
    dialog.resize(400, 300)
    spin(80)
    assert wm.moves[-1][:2] == tuple(steps[1]["answer"][0][1:]), "the answer to a resize: the centre again"
    count = len(wm.moves)
    dialog.move(50, 50)
    spin(80)
    assert len(wm.moves) == count + 1 and wm.moves[-1][:2] == (50, 50) and not wm.moves[-1][2], \
        "a move alone is left as the app made it"
    dialog.close()


def open_and_grow(window, make, centring):
    """DIALOG (made by MAKE for WINDOW, which stands where the tiling window manager put the main window) shown under
    the centring window manager, then sized larger by its content as the app does (a field shown)."""
    dialog = make(window)
    wm = CentringWindowManager(dialog)
    centring.append(wm)
    dialog.show()
    settle(200)
    return dialog, wm


def test_a_dialog_stays_where_the_window_manager_put_it(window, screens, centring, monkeypatch):  # noqa: F811
    """The New skill dialog opened over a main window tiled as spectrwm tiles it, and again when its content changes:
    each time left at the centre the window manager chose - no Move of the app's own after the window manager's."""
    from sandbox_ai_app import kits_page
    monkeypatch.setattr(widgets, "screen_area", lambda _widget: QtCore.QRect(SCREEN))
    window.setGeometry(1, 19, 1364, 748)  # (the real tile: frame 1 px, the bar's 18 px above)
    window.show()
    settle(200)
    dialog, wm = open_and_grow(window, lambda parent: kits_page.NewSkillDialog(parent, ["claude", "codex"]), centring)
    ours = [move for move in wm.moves if not move[2]]
    assert ours, "the app placed the dialog itself first"
    assert any(move[2] for move in wm.moves), f"the window manager placed it: {wm.moves}"
    after = wm.moves[max(index for index, move in enumerate(wm.moves) if move[2]) + 1:]
    assert not after, f"moved by the app after the window manager placed it: {after} (all: {wm.moves})"
    assert (dialog.pos().x(), dialog.pos().y()) == wm.moves[-1][:2], "left at the window manager's place"
    before = len(wm.moves)
    widgets.refit(dialog)  # (as it runs at every change of what the dialog shows)
    settle(300)
    assert all(move[2] for move in wm.moves[before:]), f"refit moved it back: {wm.moves[before:]}"
    assert (dialog.pos().x(), dialog.pos().y()) == wm.moves[-1][:2], "still at the window manager's place"
    dialog.close()
