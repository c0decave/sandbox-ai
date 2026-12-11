"""The special windows under a real window manager (tests/test_flicker_wm.py says how and why): the Operator window of a
running sandbox, the Questions window with a question in it, the video player, the file editor and the terminal tabs'
window (no terminal here without the web engine: said, not measured). Run with SANDBOX_AI_APP_REAL_WM=1 (see
scripts/flicker_wm.sh)."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, pages, widgets  # noqa: E402
from sandbox_ai_app import video_player as P, videos as V  # noqa: E402

from flicker_probe import Probe, describe, fast_timers, spin  # noqa: E402
from test_flicker_wm import REAL, measure_open, trace  # noqa: E402,F401
from test_operator_window import ops, running  # noqa: E402,F401 - an Operator window of a running sandbox
from test_projects import env, window  # noqa: E402,F401 - shared fixtures
from test_approvals_buttons import CONNECT, fake_run, question  # noqa: E402
from test_video_player import FakeMedia, VTT  # noqa: E402
from test_videos import series  # noqa: E402

pytestmark = [pytest.mark.skipif(not REAL, reason="set SANDBOX_AI_APP_REAL_WM=1 (scripts/flicker_wm.sh)"),
              pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                 reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")]
ONLY = os.environ.get("ONLY", "")


def shown_and_measured(what, make, found, trace, steps=False):
    if ONLY and ONLY not in what:
        return
    widget = make()
    opening, start = Probe(), len(trace.rows)
    opening.start()
    widget.show()
    measure_open(what, widget, found, trace, opening, start, steps=steps)
    widget.close()
    widget.deleteLater()
    spin(50)


def test_the_operator_window_under_the_window_manager(ops, monkeypatch, trace):  # noqa: F811
    fast_timers(monkeypatch)
    widgets.fitting_dialogs()
    found = {}
    instance = running(ops)
    if not ONLY or ONLY in "operator window":
        opening, start = Probe(), len(trace.rows)
        opening.start()
        operator = ops.open_operator(instance)
        measure_open("operator window", operator, found, trace, opening, start, steps=False)
        operator.close()
    assert not found, "the operator window under the window manager:\n" + describe(found)


def test_the_questions_window_the_video_player_and_the_editor_under_the_window_manager(window, env, qapp, monkeypatch,  # noqa: F811
                                                                                       tmp_path, trace):
    fast_timers(monkeypatch)
    widgets.fitting_dialogs()
    found = {}
    window.show()
    spin(1500)
    directory = fake_run(env)
    question(directory, "1763500000-6-1", **CONNECT)
    page = window.approvals
    page.poll()

    def questions():
        shown = pages.QuestionsWindow(page)
        shown.show_questions()
        return shown
    shown_and_measured("questions window", questions, found, trace)

    folder = series(tmp_path / "videos", pages=(("launch", 1), ("board", 2), ("help", 18)))
    (folder / "sandbox-ai-app-02-board-de.vtt").write_text(VTT)
    catalog = V.catalog([folder], "en")
    shown_and_measured("video player", lambda: P.VideoPlayer(V.for_page(catalog, "board"), catalog, media=FakeMedia()),
                       found, trace)

    from sandbox_ai_app import file_editor, files
    notes = tmp_path / "dialog-files"
    notes.mkdir()
    (notes / "notes.txt").write_text("line\n" * 400)
    root = files.Root(notes)
    shown_and_measured("file editor", lambda: file_editor.EditorWindow(None, root, "notes.txt", str(notes / "notes.txt")),
                       found, trace)
    assert not found, "special windows under the window manager:\n" + describe(found)


def test_message_boxes_and_input_dialogs_under_the_window_manager(window, qapp, monkeypatch, trace):  # noqa: F811
    """What the app shows with Qt's own classes: a message box with a long text and a drop-down input dialog."""
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    fast_timers(monkeypatch)
    widgets.fitting_dialogs()
    window.show()
    spin(1500)
    found = {}
    shown_and_measured("message box", lambda: QMessageBox(QMessageBox.Icon.Warning, "Stop all", "text " * 120,
                                                          QMessageBox.StandardButton.Ok, window), found, trace)

    def asking():
        dialog = QInputDialog(window)
        dialog.setLabelText("Name of the new start: " + "word " * 30)
        dialog.setWindowTitle("Name")
        return dialog
    shown_and_measured("input dialog", asking, found, trace)
    assert not found, "Qt's own dialogs under the window manager:\n" + describe(found)

