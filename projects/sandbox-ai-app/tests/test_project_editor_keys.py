"""The project file editor from the keyboard: Enter in the text is a line break, Escape closes the popup first and then the
window (asking about changes not saved), Enter outside the text saves, Ctrl+W and F8 work."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, project_editor as PE, widgets  # noqa: E402

from test_project_editor import GOOD, close, make, place_cursor_after, typed, write  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def sai(env):
    return backend.SandboxAI()


def test_enter_in_the_text_is_a_line_break(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    editor.editor.moveCursor(QTextCursor.MoveOperation.End)
    before = editor.editor.document().blockCount()
    QTest.keyClick(editor.editor, Qt.Key.Key_Return)
    QTest.keyClicks(editor.editor, "x")
    assert editor.editor.document().blockCount() == before + 1 and editor.editor.document().isModified()
    close(editor)


def test_escape_closes_the_popup_first_then_the_window(sai, tmp_path, wait):
    write(tmp_path, {"version": 1, "agent": "claude", "options": []})
    editor = make(sai, tmp_path, wait)
    typed(editor, '{\n  "version": 1,\n  "agent": "claude",\n  "options": [\n    "--vp"\n  ]\n}\n')
    place_cursor_after(editor, '"--vp')
    editor.suggest()
    assert editor.editor.open()
    QTest.keyClick(editor.editor.completer.popup(), Qt.Key.Key_Escape)
    assert not editor.editor.open() and editor.isVisible()
    editor.editor.document().setModified(False)
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    assert not editor.isVisible()


def test_escape_asks_about_unsaved_changes(sai, tmp_path, wait, monkeypatch):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    QTest.keyClicks(editor.editor, "x")
    asked = []
    monkeypatch.setattr(widgets, "ask_first", lambda parent, action, title, text, accept, **k: asked.append(action) or False)
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    assert asked == ["editor-discard"] and editor.isVisible()
    close(editor)


def test_invisible_and_direction_changing_characters_are_named_above_the_text(sai, tmp_path, wait):
    write(tmp_path, raw='{"version": 1, "agent": "claude", "description": "a\u202eb"}\n')
    editor = make(sai, tmp_path, wait)
    assert "invisible, direction-changing or control characters" in editor.notice.text() and "U+202E" in editor.notice.text()
    close(editor)


def test_the_popups_keys_take_the_choice(sai, tmp_path, wait):
    write(tmp_path, {"version": 1, "agent": "claude", "options": []})
    editor = make(sai, tmp_path, wait)
    typed(editor, '{\n  "version": 1,\n  "agent": "claude",\n  "options": [\n    "--backend", ""\n  ]\n}\n')
    place_cursor_after(editor, '"--backend", "')
    editor.suggest()
    popup = editor.editor.completer.popup()
    QTest.keyClick(popup, Qt.Key.Key_Down)
    QTest.keyClick(popup, Qt.Key.Key_Return)
    assert json.loads(editor.editor.toPlainText())["options"] == ["--backend", "bwrap"]
    assert not editor.editor.open()
    close(editor)
