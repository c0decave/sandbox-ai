"""The file editor's minimum size is one from the moment it is shown (user 2026-12-10, flicker review 3: under spectrwm
the editor opened with 4 resizes and 6 moves because its bottom bar changed its width while the file loaded - the least
width the window system was told went 966, 1060, 897 px: every view's buttons (Wrap lines, Preview, Edit) and the
position's text were in one row that could not wrap, and the row's width followed what was shown). The bar wraps now at
every button, its least width is the widest button, the position keeps room for its longest text - so the window's
minimum size is the same before the file is read, after, in every view and while the cursor moves."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import file_editor, files, widgets  # noqa: E402

from flicker_probe import settle  # noqa: E402


def told(editor):
    handle = editor.windowHandle().minimumSize()
    return (editor.minimumSize().width(), editor.minimumSize().height()), (handle.width(), handle.height()), \
        (editor.minimumSizeHint().width(), editor.bar.minimumSizeHint().width())


@pytest.mark.parametrize("name, text", [("notes.txt", "line\n" * 400), ("page.md", "# Title\n\nsome *text*\n" * 40),
                                        ("blob.bin", None)], ids=["text", "markdown", "binary"])
def test_the_editors_minimum_size_does_not_change_while_the_file_loads_or_the_view_does(tmp_path, qapp, wait, name, text):
    if text is None:
        (tmp_path / name).write_bytes(bytes(range(256)) * 20)
    else:
        (tmp_path / name).write_text(text)
    editor = file_editor.EditorWindow(None, files.Root(tmp_path), name, str(tmp_path / name))
    editor.show()
    settle(50)
    seen = [("shown", told(editor))]
    assert wait(lambda: not editor.loading, 10)
    settle(100)
    seen.append(("loaded", told(editor)))
    for view in ("hex", "text", "markdown", "text"):
        if editor.view != view:
            editor.switch(view)
            settle(80)
        seen.append((view, told(editor)))
    editor.text.moveCursor(editor.text.textCursor().MoveOperation.End)
    editor.show_position()
    settle(50)
    seen.append(("cursor at the end", told(editor)))
    editor.say("A note that takes some words to say, as the editor says what it found in the file.", True)
    settle(50)
    seen.append(("a note", told(editor)))
    editor.dirty = False
    editor.close()
    first = seen[0][1]
    changed = [f"{what}: {size}" for what, size in seen if size[0][0] != first[0][0] or size[1][0] != first[1][0]
               or size[2] != first[2] or size[0][1] != first[0][1]]
    assert not changed, f"the minimum width changed (first {first}): {changed}"
    assert first[0][1] <= 260, f"{first[0][1]} px high at least"
    assert first[0][0] <= 520, f"the editor needs {first[0][0]} px at least: it opens 900 px wide, on a small screen"


@pytest.mark.parametrize("name, text", [("notes.txt", "line\n" * 400), ("page.md", "# Title\n\nsome *text*\n" * 40),
                                        ("blob.bin", None)], ids=["text", "markdown", "binary"])
def test_the_editor_opens_at_its_own_size_and_does_not_ask_for_more_while_the_file_loads(tmp_path, qapp, wait, name, text,
                                                                                                monkeypatch):
    """The bar's size hint was its one line, 1186 px: the dialogs follow their content (widgets.fitting_dialogs), so the
    editor was made 1186 px wide when it was shown, the window manager gave it 1157 and the editor asked again - 4
    resizes and 6 moves under spectrwm (scripts/flicker_wm.sh). Its hint is at most the width it opens with now."""
    from PySide6.QtWidgets import QDialog, QMessageBox
    for cls in (QDialog, QMessageBox):  # (fitting_dialogs() patches them for the process: undone after this test)
        monkeypatch.setattr(cls, "showEvent", cls.showEvent)
    widgets.fitting_dialogs()
    if text is None:
        (tmp_path / name).write_bytes(bytes(range(256)) * 20)
    else:
        (tmp_path / name).write_text(text)
    editor = file_editor.EditorWindow(None, files.Root(tmp_path), name, str(tmp_path / name))
    assert editor.sizeHint().width() <= 900
    editor.show()
    settle(100)
    sizes = [(editor.width(), editor.height())]
    assert wait(lambda: not editor.loading, 10)
    settle(150)
    sizes.append((editor.width(), editor.height()))
    for view in ("hex", "text", "markdown"):
        if editor.view != view:
            editor.switch(view)
            settle(100)
        sizes.append((editor.width(), editor.height()))
        assert editor.sizeHint().width() <= 900, view
    editor.dirty = False
    editor.close()
    assert len(set(sizes)) == 1, sizes  # (as wide as its content asks, the screen allowing: the same all along)
