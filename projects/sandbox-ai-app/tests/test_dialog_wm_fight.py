"""A dialog does not fight the size its window manager gives it (user 2026-12-10: "oh llm-server melious eingetragen
das fenster flackert ganz schlimm"). A tiling window manager (spectrwm) answers a resize with a size of its own: the
dialog's refit asked for the size its content needs, was answered with another, and the answer changed what the
content needs (a scroll bar that came and went with the width, the wrapped labels' heights) - which asked refit again,
about sixty times a second: the window flickered for as long as it was open. Measured on xcb under Xvfb with a
window manager that answers every resize of a dialog with 683x768: 90 Resize and 90 Move events of the dialog and 90
Hide/Show pairs of a scroll bar in 1.5 s of idle. Offscreen sends no answer of a window manager: a stand-in answers
(WindowManager), as the Resize event it sends is not spontaneous, the dialog tells its own resize from a later one by
asking and listening (widgets.ContentFollower.ask, answered_otherwise)."""
import json
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, llm_page, widgets  # noqa: E402

from test_cloud_providers_app import PROVIDERS, env, sai  # noqa: E402,F401 - the fake sandbox-ai of the app's tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

SCREEN = QtCore.QRect(0, 0, 1366, 768)
Event = QtCore.QEvent.Type


class WindowManager(QtCore.QObject):
    """What a tiling window manager does with a dialog: every resize asked for is answered, a moment later, with its
    own size (GIVE). Counts the sizes the dialog asked for (ASKED) and the ones it gave (GIVEN)."""

    def __init__(self, dialog, give):
        super().__init__(dialog)
        self.dialog, self.give, self.asked, self.given, self.answering = dialog, give, [], [], False
        dialog.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is self.dialog and event.type() == Event.Resize and not self.answering:
            size = event.size()
            if size != self.give:
                self.asked.append((size.width(), size.height()))
                QtCore.QTimer.singleShot(0, self.answer)
        return False

    def answer(self):
        self.answering = True
        try:
            QtWidgets.QWidget.resize(self.dialog, self.give)
            self.given.append((self.give.width(), self.give.height()))
        except RuntimeError:  # (deleted)
            pass
        finally:
            self.answering = False


def spin(ms):
    import time
    end = time.monotonic() + ms / 1000
    app = QtWidgets.QApplication.instance()
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


@pytest.fixture
def shown_dialogs(qapp, monkeypatch):
    for cls in (QtWidgets.QDialog, QtWidgets.QMessageBox):  # (taken back after the test)
        monkeypatch.setattr(cls, "showEvent", cls.showEvent)
    monkeypatch.setattr(QtWidgets.QDialog, "hideEvent", QtWidgets.QDialog.hideEvent)
    monkeypatch.setattr(widgets, "PLACES", {})
    monkeypatch.setattr(widgets, "screen_area", lambda _widget: QtCore.QRect(SCREEN))
    widgets.fitting_dialogs()


def llm_dialog(sai, parent):
    def run(*args, timeout=0):
        return (0, json.dumps(PROVIDERS), "") if args[:2] == ("llm", "providers") else (1, "", "no network")
    dialog = llm_page.LlmDialog(parent, "this host", run=run, taken=[], require=None, sai=sai, host="local",
                                draft=None, shared=False)
    dialog.on_save = lambda fields, value: None
    return dialog


@pytest.fixture
def window_system(monkeypatch):
    """The window manager's stand-in answers as the window system does: its Resize events are the ones that count as
    sent by the window system (offscreen sends none)."""
    answering = []
    monkeypatch.setattr(widgets, "from_window_system", lambda event: bool(answering and answering[-1].answering))
    return answering


def test_a_dialog_the_window_manager_gives_less_than_it_asks_for_stops_asking(shown_dialogs, window_system, sai,
                                                                              monkeypatch):
    """The New LLM server dialog with Melious chosen, on a window manager that gives every dialog 700 px of width
    and the most its screen allows of height: asked for what the content needs, then left as the window manager has
    it - a handful of requests, not one for each time a scroll bar or a label changed the need."""
    monkeypatch.setattr(llm_page, "background", lambda function, *args, done, **kw: done(function(*args), None))
    page = llm_page.LlmPage(sai)
    page.show()
    spin(100)
    dialog = llm_dialog(sai, page)
    dialog.show()
    spin(200)
    wm = WindowManager(dialog, QtCore.QSize(700, SCREEN.height()))
    window_system.append(wm)
    dialog.provider.setCurrentIndex(dialog.provider.findData("melious"))
    spin(600)
    settled = len(wm.asked)
    spin(1500)
    assert len(wm.asked) - settled == 0, f"asked {len(wm.asked) - settled} more times in 1.5 s of nothing happening"
    assert settled <= 6, f"{settled} requests to be answered with the window manager's size: {wm.asked}"
    assert QtWidgets.QWidget.size(dialog) == wm.give, "left as the window manager has it"
    dialog.close()
    page.close()


class Answer:
    """A Resize event as ContentFollower is told of it: SIZE, SPONTANEOUS (sent by the window system)."""

    def __init__(self, size, spontaneous=True):
        self.s, self.sp = size, spontaneous

    def size(self):
        return self.s

    def spontaneous(self):
        return self.sp


def test_what_the_window_manager_refused_is_asked_once_and_again_when_the_dialog_is_shown_anew(qapp):
    """ContentFollower: a size refit asked for that the window system answered with another is not asked again (nor
    are as many as REFUSALS_MOST of them); an answer that is the size of an earlier question, one that the app made
    itself, and one long after the question are no refusals; showing the dialog again forgets."""
    dialog = QtWidgets.QDialog()
    follower = widgets.ContentFollower(dialog)
    want, other = QtCore.QSize(700, 600), QtCore.QSize(640, 768)
    follower.ask(QtCore.QSize(690, 590))
    follower.ask(want)
    assert follower.asking is False and not follower.wont_help(want), "asked: not refused yet"
    assert not follower.answered_otherwise(Answer(want)), "the size asked for is no refusal"
    assert not follower.answered_otherwise(Answer(QtCore.QSize(690, 590))), "the answer to the question before"
    assert not follower.answered_otherwise(Answer(other, spontaneous=False)), "the app's own resize"
    assert follower.answered_otherwise(Answer(other)), "another size, from the window system: the window manager's"
    assert follower.wont_help(want) and not follower.wont_help(QtCore.QSize(700, 620)), "that size, not another"
    assert not follower.answered_otherwise(Answer(QtCore.QSize(500, 500))), "one answer to one question"
    follower.ask(QtCore.QSize(1, 1))
    follower.asked = [(size, when - widgets.ANSWER_WITHIN - 1) for size, when in follower.asked]
    assert not follower.answered_otherwise(Answer(other)), "long after the question: the human's"
    for width in range(widgets.REFUSALS_MOST):
        follower.refused.add((900 + width, 10))
    assert follower.wont_help(QtCore.QSize(1234, 5)), "so many refused: no more asked"
    follower.forget()
    assert not follower.wont_help(want) and not follower.wont_help(QtCore.QSize(1234, 5))
    dialog.deleteLater()


def test_the_provider_note_and_the_tests_answer_take_the_height_of_their_text_and_no_more(shown_dialogs, sai, monkeypatch):
    """The note under the chosen provider and the answer beside Test connection sat in the middle of empty space
    (their size hint, a QLabel's guess at a width, is taller than their text at the width they got: 84 px for 42)."""
    monkeypatch.setattr(llm_page, "background", lambda function, *args, done, **kw: done(function(*args), None))
    page = llm_page.LlmPage(sai)
    page.show()
    dialog = llm_dialog(sai, page)
    dialog.show()
    spin(200)
    dialog.provider.setCurrentIndex(dialog.provider.findData("melious"))
    spin(300)
    dialog.test_button.click()
    spin(300)
    for label in (dialog.provider_note, dialog.test_result):
        assert label.text() and label.isVisibleTo(dialog)
        assert label.height() == label.heightForWidth(label.width()), label.text()
    dialog.close()
    page.close()
