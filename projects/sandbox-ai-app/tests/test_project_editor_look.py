"""The project file editor's look: its least size is one from the moment it is shown (no resizes while the file loads, the
problems come and go, the bar after a save shows), the highlighting is readable in every theme, and the window is German,
Polish and Finnish too."""
import json
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, i18n, project_editor as PE, theme  # noqa: E402

from flicker_probe import Probe, settle  # noqa: E402
from test_project_editor import GOOD, close, make, typed, write  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def sai(env):
    return backend.SandboxAI()


def told(editor):
    handle = editor.windowHandle().minimumSize()
    return (editor.minimumSize().width(), editor.minimumSize().height()), (handle.width(), handle.height())


def test_the_least_size_does_not_change_while_it_loads_checks_and_shows_the_bar(sai, tmp_path, wait):
    write(tmp_path)
    store = PE.ProjectStore(sai, PE.LOCAL, str(tmp_path))
    editor = PE.ProjectEditor(None, sai, store, shown=str(tmp_path / PE.NAME))
    editor.show()
    settle(50)
    seen = [("shown", told(editor))]
    assert wait(lambda: not editor.loading and editor.report is not None, 20)
    settle(100)
    seen.append(("loaded", told(editor)))
    typed(editor, json.dumps({"version": 1, "agent": "x", "extra": 1, "options": ["--nope", "--allow-host"]}, indent=2))
    settle(100)
    seen.append(("problems", told(editor)))
    editor.say("A note that takes some words to say, as the editor says what it found in the file.", True)
    editor.after.show()
    settle(100)
    seen.append(("bar after a save", told(editor)))
    first = seen[0][1]
    changed = [f"{what}: {size}" for what, size in seen if size != first]
    close(editor)
    assert not changed, f"the least size changed (first {first}): {changed}"
    assert first[0][0] <= 760 and first[0][1] <= 520, f"{first[0]} px at least: it opens 1000 x 660, on a small screen"


def test_nothing_is_resized_or_moved_again_and_again_while_typing(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    settle(200)
    from PySide6.QtTest import QTest
    editor.editor.moveCursor(editor.editor.textCursor().MoveOperation.End)
    with Probe() as probe:
        for text in (" ", " ", "x", "y", "z", " "):  # typing: the first key marks the file changed, the rest do not
            QTest.keyClicks(editor.editor, text)
            editor.check_now()
            settle(60)
    churn = probe.churn(editor)
    close(editor)
    # (the status line's text changes with the cursor: a LayoutRequest each time, never a resize, a move or a re-show)
    churn = {key: count for key, count in churn.items() if key[1] != "LayoutRequest"}
    assert churn == {}, churn


@pytest.mark.parametrize("name", list(theme.THEMES_DATA))
def test_the_highlighting_is_readable_in_every_theme(name):
    """Keys, options, strings, numbers and the problem colours on the ground of the text (the bold accent: 4.0, the rest
    4.5 as the themes' own text rules want)."""
    t = theme.THEMES_DATA[name]
    c, s = t["colors"], t["status"]
    ground = c["base"]
    for what, color, needed in (("keys (title)", c["title"], 4.5), ("options (accent, bold)", c["accent"], 4.0),
                                ("strings (ok)", s["ok"], 4.5), ("numbers (warn)", s["warn"], 4.5),
                                ("punctuation (secondary)", c["secondary"], 4.5), ("errors (bad)", s["bad"], 4.5),
                                ("the line of the cursor", c["text"], 4.5)):
        assert theme.contrast(color, ground) >= needed, f"{name}: {what} {color} on {ground}"
    assert theme.contrast(c["text"], c["alternate"]) >= 4.5, f"{name}: text on the line of the cursor"


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_window_speaks_german_polish_and_finnish(sai, tmp_path, wait, language):
    write(tmp_path)
    i18n.set_language(language)
    try:
        editor = make(sai, tmp_path, wait)
        texts = {editor.suggest_button.text(), editor.next_button.text(), editor.save_button.text()}
        assert "Suggest…" not in texts and "Next problem" not in texts and len(texts) == 3, texts
        assert not editor.help.placeholderText().startswith("Put the cursor"), "the help pane's hint is translated"
        close(editor)
    finally:
        i18n.set_language("en")
