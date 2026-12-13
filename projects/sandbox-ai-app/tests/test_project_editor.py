"""The project file's editor (project_editor.py): the parser shows every error where it is while typing, Ctrl+Space lists
the options that fit with help and an example, Save refuses what is no JSON, the saved file stays trusted, and the bar after
a save offers the restart. Offscreen; the file is a temporary folder's (a local root) or a fake host's."""
import json
import os
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, files, project_context as PC, project_editor as PE, widgets  # noqa: E402

from flicker_probe import settle  # noqa: E402
from test_ui import env  # noqa: E402,F401 - the isolated home

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

GOOD = {"version": 1, "agent": "claude", "options": ["--allow-host", "example.org"]}


def write(folder, document=GOOD, raw=None):
    path = Path(folder) / PE.NAME
    path.write_text(raw if raw is not None else json.dumps(document, indent=2) + "\n")
    return path


@pytest.fixture
def sai(env):
    return backend.SandboxAI()


def make(sai, folder, wait, instance=None, main=None, host=PE.LOCAL, root=None, **kwargs):
    store = PE.ProjectStore(sai, host, str(folder), root=root)
    editor = PE.ProjectEditor(None, sai, store, instance, main, shown=str(Path(folder) / PE.NAME), **kwargs)
    editor.show()
    assert wait(lambda: not editor.loading and editor.report is not None, 20), editor.notice.text()
    return editor


def typed(editor, text):
    editor.editor.setPlainText(text)
    editor.editor.document().setModified(True)  # (setPlainText forgets it; typing sets it)
    editor.check_now()


def close(editor):
    editor.editor.document().setModified(False)
    editor.close()


def test_a_good_file_opens_with_no_problem_and_the_highlighting(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    assert json.loads(editor.editor.toPlainText()) == GOOD
    assert editor.report["ok"] and editor.problems.count() == 1 and editor.problems.item(0).text() == "No problems"
    assert "No problems" in editor.status.text()
    assert not editor.editor.document().isModified() and editor.windowTitle() == "Project file: " + tmp_path.name
    assert editor.editor.highlighter is not None
    close(editor)


def test_every_error_is_shown_where_it_is_while_typing(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    text = json.dumps({"version": 1, "agent": "clauds", "options": ["--allow-hots", "x", "--backend", "lxc"]}, indent=2)
    editor.editor.setPlainText(text)  # (what typing does: the timer checks 200 ms later)
    assert editor.timer.isActive()
    assert wait(lambda: not editor.timer.isActive() and len(editor.report["errors"]) >= 3, 5)
    errors = editor.report["errors"]
    assert {e["path"] for e in errors} >= {"agent", "options[0]", "options[3]"}
    assert editor.problems.count() == len(editor.report["problems"]) and editor.problems.isVisible()
    # underlined where they are: one finding per problem, at its line, on the very characters
    findings = editor.editor.findings
    assert len(findings) == len(editor.report["problems"])
    for finding in findings:
        block = editor.editor.document().findBlockByNumber(finding["line"] - 1)
        assert block.text()[finding["column"]:finding["column"] + finding["length"]].strip('"') in text
    agent = next(f for f in findings if f["message"].startswith("the agent is"))
    line = editor.editor.document().findBlockByNumber(agent["line"] - 1).text()
    assert line[agent["column"]:agent["column"] + agent["length"]] == '"clauds"'
    assert "did you mean claude" in agent["message"]
    close(editor)


def test_the_message_is_in_the_status_line_and_the_tooltip_at_the_cursor(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    typed(editor, json.dumps({"version": 1, "agent": "clauds"}, indent=2))
    problem = next(p for p in editor.report["problems"] if p["path"] == "agent")
    editor.go_to(problem)
    assert "the agent is one of" in editor.status.text()
    assert f"Line {problem['line']}, column {problem['column']}" in editor.status.text()
    assert "the agent is" in editor.editor.finding_tip(editor.editor.findings[0])
    close(editor)


def test_f8_goes_to_the_next_problem_and_a_click_on_the_list_jumps(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    typed(editor, json.dumps({"version": 1, "agent": "clauds", "extra": 1, "options": ["--yes", "--nope"]}, indent=2))
    problems = sorted(editor.report["problems"], key=lambda p: p["offset"])
    assert len(problems) == 3
    editor.editor.moveCursor(QTextCursor.MoveOperation.Start)
    seen = []
    for _ in range(4):
        editor.step(1)
        seen.append(editor.editor.textCursor().blockNumber() + 1)
    assert seen[:3] == [p["line"] for p in problems] and seen[3] == problems[0]["line"]  # round
    editor.step(-1)
    assert editor.editor.textCursor().blockNumber() + 1 == problems[-1]["line"]
    editor.jump(editor.problems.item(1))
    assert editor.editor.textCursor().blockNumber() + 1 == problems[1]["line"]
    close(editor)


def test_a_json_error_has_its_position_and_save_refuses_it(sai, tmp_path, wait):
    path = write(tmp_path)
    editor = make(sai, tmp_path, wait)
    typed(editor, '{\n  "version": 1,\n  "agent": "claude",\n  "options": [,]\n}\n')
    assert editor.save() is False
    assert path.read_text() == json.dumps(GOOD, indent=2) + "\n"  # nothing written
    assert "Not saved" in editor.notice.text() and "line 4" in editor.notice.text()
    assert editor.editor.textCursor().blockNumber() == 3  # the cursor is at the error
    close(editor)


def test_other_problems_are_said_in_one_line_and_the_file_is_saved(sai, tmp_path, wait):
    path = write(tmp_path)
    editor = make(sai, tmp_path, wait)
    typed(editor, json.dumps({"version": 1, "agent": "claude", "options": ["--no-such"]}, indent=2) + "\n")
    assert editor.save() is True
    assert wait(lambda: not editor.saving, 10)
    assert json.loads(path.read_text())["options"] == ["--no-such"]
    assert "the launcher would refuse" in editor.notice.text() and "unknown option" in editor.notice.text()
    close(editor)


def test_save_writes_the_file_and_it_stays_trusted(sai, tmp_path, wait):
    path = write(tmp_path)
    sai.launcher.trust_config(path)
    editor = make(sai, tmp_path, wait)
    assert editor.loaded.trusted is True
    typed(editor, json.dumps({**GOOD, "options": ["--allow-host", "example.org", "--yes"]}, indent=2) + "\n")
    assert editor.save()
    assert wait(lambda: not editor.saving, 10)
    assert json.loads(path.read_text())["options"][-1] == "--yes"
    key = str(sai.launcher.config_key(path))
    import hashlib
    assert sai.launcher.trusted_configs().get(key) == hashlib.sha256(path.read_bytes()).hexdigest()
    assert editor.after.isVisible() and "trusted as it was before" in editor.after_text.text()
    assert not editor.editor.document().isModified()
    close(editor)


def test_a_file_that_was_not_trusted_is_saved_and_left_untrusted(sai, tmp_path, wait):
    path = write(tmp_path)  # never trusted
    editor = make(sai, tmp_path, wait)
    assert editor.loaded.trusted is False and "not trusted" in editor.notice.text()
    typed(editor, json.dumps({**GOOD, "keep": True}, indent=2) + "\n")
    assert editor.save()
    assert wait(lambda: not editor.saving, 10)
    assert str(sai.launcher.config_key(path)) not in sai.launcher.trusted_configs()
    assert "not trusted" in editor.after_text.text()
    assert editor.trust_button.isVisible()
    close(editor)


def test_a_folder_without_the_file_starts_with_a_skeleton_that_is_made_on_save(sai, tmp_path, wait):
    editor = make(sai, tmp_path, wait)
    assert not (tmp_path / PE.NAME).exists()
    assert json.loads(editor.editor.toPlainText()) == {"version": 1, "agent": "claude", "options": []}
    assert "no .sandbox-ai.json here yet" in editor.notice.text()
    assert editor.editor.document().isModified()
    assert editor.save()
    assert wait(lambda: not editor.saving, 10)
    assert json.loads((tmp_path / PE.NAME).read_text())["agent"] == "claude"
    close(editor)


def test_a_file_changed_on_disk_meanwhile_is_not_replaced_without_a_question(sai, tmp_path, wait, monkeypatch):
    path = write(tmp_path)
    editor = make(sai, tmp_path, wait)
    path.write_text(json.dumps({**GOOD, "keep": False}, indent=2))  # the agent writes it too
    typed(editor, json.dumps({**GOOD, "keep": True}, indent=2) + "\n")
    asked = []
    monkeypatch.setattr(widgets, "confirm", lambda parent, title, text, accept, **k: asked.append(text) or False)
    editor.save()
    assert wait(lambda: not editor.saving and asked, 10)
    assert "changed on disk" in asked[0]
    assert json.loads(path.read_text())["keep"] is False  # not replaced
    close(editor)


def test_a_link_is_never_written_through(sai, tmp_path, wait):
    target = tmp_path / "elsewhere.json"
    target.write_text("{}")
    project = tmp_path / "project"
    project.mkdir()
    (project / PE.NAME).symlink_to(target)
    editor = PE.ProjectEditor(None, sai, PE.ProjectStore(sai, PE.LOCAL, str(project)), shown="x")
    editor.show()
    assert wait(lambda: not editor.loading, 10)
    assert "symbolic link" in editor.notice.text() and editor.editor.isReadOnly()
    assert target.read_text() == "{}"
    close(editor)


def test_unsaved_changes_are_asked_about_before_closing(sai, tmp_path, wait, monkeypatch):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    editor.editor.insertPlainText(" ")
    asked = []
    monkeypatch.setattr(widgets, "ask_first", lambda parent, action, title, text, accept, **k: asked.append(action) or False)
    editor.close()
    assert asked == ["editor-discard"] and editor.isVisible()
    close(editor)


# -- the completion --

def listing(sai):
    return sai.projectfile().listing()


def place_cursor_after(editor, needle):
    text = editor.editor.toPlainText()
    offset = text.index(needle) + len(needle)
    cursor = editor.editor.textCursor()
    cursor.setPosition(PE.qt_position(text, offset))
    editor.editor.setTextCursor(cursor)


def test_typing_dash_dash_a_and_ctrl_space_lists_the_options_from_a_with_help(sai, tmp_path, wait):
    write(tmp_path, {"version": 1, "agent": "claude", "options": []})
    editor = make(sai, tmp_path, wait)
    typed(editor, '{\n  "version": 1,\n  "agent": "claude",\n  "options": [\n    "--a\n  ]\n}\n')
    place_cursor_after(editor, '"--a')
    QTest.keyClick(editor.editor, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
    items = editor.editor.popup_items
    assert items and all(item.name.startswith("--a") for item in items)
    names = [item.name for item in items]
    assert "--allow-host" in names and "--allow-domain" in names and names == sorted(names)
    first = next(item for item in items if item.name == "--allow-host")
    assert first.help and first.example == "example.org"
    assert first.insert == '"--allow-host", "example.org"'
    assert editor.editor.open()
    close(editor)


def test_choosing_an_option_inserts_its_tokens_with_the_example_selected(sai, tmp_path, wait):
    write(tmp_path, {"version": 1, "agent": "claude", "options": []})
    editor = make(sai, tmp_path, wait)
    typed(editor, '{\n  "version": 1,\n  "agent": "claude",\n  "options": [\n    "--allow-h"\n  ]\n}\n')
    place_cursor_after(editor, '"--allow-h')
    editor.suggest()
    item = next(i for i in editor.editor.popup_items if i.name == "--allow-host")
    editor.editor.take(item)
    text = editor.editor.toPlainText()
    assert '    "--allow-host", "example.org"\n' in text
    assert editor.editor.textCursor().selectedText() == "example.org"
    QTest.keyClicks(editor.editor, "pypi.org")  # typed over the example
    editor.check_now()
    assert editor.report["ok"], editor.report["errors"]
    assert json.loads(editor.editor.toPlainText())["options"] == ["--allow-host", "pypi.org"]
    close(editor)


def test_a_value_is_suggested_after_an_option_that_takes_one(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    typed(editor, '{\n  "version": 1,\n  "agent": "claude",\n  "options": ["--backend", ""]\n}\n')
    place_cursor_after(editor, '"--backend", "')
    editor.suggest()
    assert [item.name for item in editor.editor.popup_items] == ["podman", "bwrap"]
    editor.editor.take(editor.editor.popup_items[1])
    assert json.loads(editor.editor.toPlainText())["options"] == ["--backend", "bwrap"]
    close(editor)


def test_keys_complete_at_the_top_level_and_not_twice(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    typed(editor, '{\n  "version": 1,\n  "agent": "claude",\n  "ke"\n}\n')
    place_cursor_after(editor, '"ke')
    editor.suggest()
    assert [item.name for item in editor.editor.popup_items] == ["keep"]
    editor.editor.take(editor.editor.popup_items[0])
    assert '"keep": true' in editor.editor.toPlainText()
    close(editor)


def test_the_help_pane_follows_the_option_under_the_cursor(sai, tmp_path, wait):
    write(tmp_path)
    editor = make(sai, tmp_path, wait)
    place_cursor_after(editor, '"--allow-ho')
    editor.show_help()
    text = editor.help.toPlainText()
    assert text.startswith("--allow-host HOST") and "Example:" in text and '"--allow-host", "example.org"' in text
    place_cursor_after(editor, '"agent')
    editor.show_help()
    assert editor.help.toPlainText().startswith("agent")
    close(editor)


def test_ctrl_space_also_works_as_the_button_and_the_menu(sai, tmp_path, wait):
    write(tmp_path, {"version": 1, "agent": "claude", "options": []})
    editor = make(sai, tmp_path, wait)
    typed(editor, '{\n  "version": 1,\n  "agent": "claude",\n  "options": [\n    "--vp"\n  ]\n}\n')
    place_cursor_after(editor, '"--vp')
    editor.suggest_button.click()
    names = [i.name for i in editor.editor.popup_items]
    assert names and names[0] == "--vpn" and all(n.startswith("--vp") for n in names) and "--vpn-check" in names
    close(editor)
