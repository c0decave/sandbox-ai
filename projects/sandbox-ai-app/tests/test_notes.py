"""A session's notes (notes.py; user 2026-11-29): kept on this machine (0700/0600, never through a link), Markdown
shown beside the text, sent to one of the session's terminal tabs - typed in (as the program asked for a paste;
without control characters; one line where a line break would be Enter) or written as notes/NAME.md into its
workspace (never through a link the agent put there) with only the path typed in; reached from a terminal tab's menu,
Sessions › Look inside and the operator window."""
import os
import stat

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import notes, terminal_text as T, widgets  # noqa: E402

from test_projects import env, window  # noqa: E402,F401 - shared fixtures


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path / "config"


def test_notes_are_kept_private_per_host_and_session(config):
    folder = notes.notes_folder("local", "web")
    assert folder == config / "sandbox-ai" / "app" / "notes" / "local" / "web"
    assert notes.notes_folder("lab", "../x").parts[-2:] == ("lab", ".._x"), "one folder, never a way up"
    assert notes.folder_name("..") == "_.." and notes.folder_name("") == "_"
    notes.write_note(folder, "Plan", "# Plan\n\n- a\n")
    notes.write_note(folder, "another one", "x")
    assert notes.note_names(folder) == ["another one", "Plan"]
    assert notes.read_note(folder, "Plan") == "# Plan\n\n- a\n"
    assert stat.S_IMODE(os.stat(folder).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(folder / "Plan.md").st_mode) == 0o600
    assert notes.rename_note(folder, "Plan", "Plan 2") and notes.note_names(folder) == ["another one", "Plan 2"]
    assert not notes.rename_note(folder, "Plan 2", "another one"), "a name taken"
    notes.remove_note(folder, "Plan 2")
    assert notes.note_names(folder) == ["another one"]
    os.symlink("/etc/hostname", folder / "linked.md")
    assert notes.note_names(folder) == ["another one"] and notes.read_note(folder, "linked") == ""
    for bad in ("", ".hidden", "a/b", "x" * 65, "trailing.", "../up"):
        assert not notes.valid_name(bad), bad


def test_typed_text_leaves_out_controls_and_keeps_line_breaks_only_when_bracketed():
    assert notes.typed_text("line one\nline two\n", True) == ("line one\nline two", "")
    typed, note = notes.typed_text("line one\nline two", False)
    assert typed == "line one line two" and "one line" in note
    assert notes.typed_text("a\x1b[31mred\x07", True)[0] == "a[31mred"
    assert notes.typed_text("x" * (T.PASTE_LIMIT + 1), True)[0] is None


def test_a_note_as_a_file_lands_in_the_workspace_never_through_a_link(tmp_path):
    workspace, outside = tmp_path / "ws", tmp_path / "outside"
    workspace.mkdir()
    outside.mkdir()
    instance = type("I", (), {"record": {"workspace": str(workspace)}, "host": "local", "project": ""})()
    assert notes.write_into_workspace(None, instance, "Plan", "# Plan\n") == "/work/notes/Plan.md"
    assert (workspace / "notes" / "Plan.md").read_text() == "# Plan\n"
    assert notes.write_into_workspace(None, instance, "Plan", "again") == "/work/notes/Plan.md"
    assert (workspace / "notes" / "Plan.md").read_text() == "again", "replaced"
    (workspace / "notes" / "Plan.md").unlink()
    (workspace / "notes").rmdir()
    os.symlink(outside, workspace / "notes")  # (the agent's: its notes folder a link to the human's)
    with pytest.raises(ValueError):
        notes.write_into_workspace(None, instance, "Plan", "secret")
    assert not list(outside.iterdir()), "nothing written through the agent's link"
    empty = type("I", (), {"record": {}, "host": "local", "project": ""})()
    with pytest.raises(ValueError):
        notes.write_into_workspace(None, empty, "Plan", "x")


class FakeTab(QtWidgets.QWidget):
    """A terminal tab of the session: what notes.py uses of a terminal.TerminalView."""
    running = True

    def __init__(self, bracketed=True):
        super().__init__()
        self.bracketed, self.lines, self.pasted = bracketed, [], []
        self.helper = type("H", (), {"send": lambda _s, text: self.pasted.append(text)})()

    def paste_line(self, text):
        self.lines.append(text)

    def run_js(self, script, callback):
        callback(self.bracketed)


def session(window, workspace, name="web"):  # noqa: F811
    from sandbox_ai_app import backend
    instance = backend.Instance("session", f"local:{name}", name, run="claude-abc", state="running", agent="claude",
                                session=name, host="local", record={"workspace": str(workspace)},
                                project=str(workspace))
    window.sandboxes.instances[instance.key] = instance
    return instance


def test_the_window_sends_a_note_typed_or_as_a_file(env, window, config, tmp_path, qapp, wait,  # noqa: F811
                                                    monkeypatch):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    instance = session(window, workspace)
    window.show_page("terminals")
    terminals = window.built("terminals")
    tab = FakeTab()
    terminals.tabs.addTab(tab, "web (claude)")
    monkeypatch.setattr(terminals, "instance_of", lambda view: instance if view is tab else None)
    notes_window = window.open_notes(instance)
    try:
        assert notes_window is window.open_notes(instance), "one window per session"
        assert notes_window.target.currentData() is tab and notes_window.target.currentText() == "web (claude)"
        assert not notes_window.send_button.isEnabled(), "no note yet"
        monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Plan", True))
        notes_window.new_note()
        notes_window.editor.setPlainText("# Plan\n\nFix the tests.")
        notes_window.save()
        assert notes.read_note(notes.notes_folder("local", "web"), "Plan") == "# Plan\n\nFix the tests."
        assert notes_window.send_button.isEnabled()
        notes_window.send()
        assert tab.lines == ["# Plan\n\nFix the tests."], "typed in, then Enter"
        notes_window.enter.setChecked(False)
        notes_window.send()
        assert tab.pasted == ["# Plan\n\nFix the tests."], "typed in, no Enter"
        notes_window.as_file.setChecked(True)
        notes_window.send()
        assert wait(lambda: tab.pasted[-1:] == ["/work/notes/Plan.md"], 10), "only its path typed in"
        assert (workspace / "notes" / "Plan.md").read_text() == "# Plan\n\nFix the tests."
        assert wait(lambda: notes_window.send_button.isEnabled(), 10)
        tab.bracketed = False
        notes_window.as_file.setChecked(False)
        notes_window.send()
        assert tab.pasted[-1] == "# Plan Fix the tests.", "one line: a line break would be Enter"
    finally:
        notes_window.close()
        terminals.tabs.removeTab(terminals.tabs.indexOf(tab))


def test_notes_are_reached_from_a_tab_look_inside_and_the_operator_window(env, window, tmp_path,  # noqa: F811
                                                                          monkeypatch):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    instance = session(window, workspace)
    opened = []
    monkeypatch.setattr(window, "open_notes", lambda found: opened.append(found.key))
    window.show_page("terminals")
    terminals = window.built("terminals")
    terminals.notes_request = window.open_notes
    text, enabled, _why, callback = terminals.notes_entry(instance)
    assert text == "Notes…" and enabled
    callback()
    page = window.sandboxes
    page.notes_request = window.open_notes
    text, enabled, _why, callback, _tip = page.notes_entry(instance)
    assert text == "Notes…" and enabled
    callback()
    assert opened == [instance.key, instance.key]
    page.show_instances()
    page.table.selectRow(0)
    page.update_buttons()
    menu = widgets.context_menu(page.table, page.table.menu_entries())
    try:
        assert ("    Notes…", True) in [(t, e) for t, e in widgets.menu_entries(menu)] or \
            any(t.strip() == "Notes…" for t, _e in widgets.menu_entries(menu)), "Look inside › Notes…"
    finally:
        menu.deleteLater()
