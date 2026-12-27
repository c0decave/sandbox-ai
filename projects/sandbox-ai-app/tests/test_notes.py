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
        assert notes_window.folder == notes.session_folder("local", "web")
        assert notes.read_note(notes_window.folder, "Plan") == "# Plan\n\nFix the tests."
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


def test_a_rename_leaves_exactly_the_new_note(env, window, config, tmp_path, monkeypatch):  # noqa: F811
    """Review 2026-12-02 r3-3: Rename moved the file, then fill() selected the new note, whose change of selection saved
    the editor's text under the OLD name (self.current) - the old note came back beside the new one."""
    workspace = tmp_path / "ws"
    workspace.mkdir()
    instance = session(window, workspace)
    notes_window = window.open_notes(instance)
    folder = notes_window.folder
    try:
        monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Plan", True))
        notes_window.new_note()
        notes_window.editor.setPlainText("# Plan\n\nFix the tests.")
        notes_window.save()
        monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Plan 2", True))
        notes_window.rename()
        assert notes.note_names(folder) == ["Plan 2"], "the old note did not come back"
        assert notes_window.current == "Plan 2" and notes.read_note(folder, "Plan 2") == "# Plan\n\nFix the tests."
        # renamed while the text was typed but not saved yet: the rename keeps it under the new name
        notes_window.editor.setPlainText("# Plan\n\nand more")
        monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("Plan 3", True))
        notes_window.rename()
        assert notes.note_names(folder) == ["Plan 3"] and notes.read_note(folder, "Plan 3") == "# Plan\n\nand more"
    finally:
        notes_window.close()


def test_names_are_compared_casefolded_for_file_systems_that_ignore_case(config):
    """Review 2026-12-02 r3-7: on macOS (a supported platform) "plan" is "Plan.md": a new note of that name replaced
    it, and a case-only rename was refused as taken. A name is taken when it equals another casefolded; a note is
    created exclusively; a rename that only changes the case is allowed."""
    folder = notes.notes_folder("local", "mac")
    notes.write_note(folder, "Plan", "mine")
    assert notes.taken_name(folder, "plan") == "Plan" and notes.taken_name(folder, "Other") is None
    assert notes.create_note(folder, "plan") is False, "never replaces Plan.md, whatever the file system folds"
    assert notes.read_note(folder, "Plan") == "mine" and notes.note_names(folder) == ["Plan"]
    assert notes.create_note(folder, "Fresh") is True and notes.read_note(folder, "Fresh") == ""
    assert notes.create_note(folder, "Fresh") is False, "exclusive: made once"
    notes.write_note(folder, "Plan B", "b")
    assert not notes.rename_note(folder, "Plan B", "PLAN"), "taken by Plan, whatever the case"
    assert notes.rename_note(folder, "Plan", "plan") and notes.read_note(folder, "plan") == "mine"
    assert notes.note_names(folder) == ["Fresh", "plan", "Plan B"]
    assert (os.stat(folder / "Fresh.md").st_mode & 0o777) == 0o600


# -- a session's notes follow its id, not its name (class review round 2, R2A-4) --


def listed(name, ident, created="2026-12-01T00:00:00Z", host="local", workspace="/srv/w"):
    """A session as the Sessions page lists it: its name shown, its id (which a rename keeps), when it was made."""
    from sandbox_ai_app import backend
    return backend.Instance("session", f"session:{ident}", name, session=name, host=host, state="stopped",
                            agent="claude", record={"workspace": workspace, "created": created}, ident=ident)


def written(window, instance, text, name="Plan", monkeypatch=None):
    notes_window = window.open_notes(instance)
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: (name, True))
    notes_window.new_note()
    notes_window.editor.setPlainText(text)
    notes_window.save()
    notes_window.close()


def shown(window, instance):
    notes_window = window.open_notes(instance)
    try:
        return {name: notes.read_note(notes_window.folder, name) for name in notes.note_names(notes_window.folder)}
    finally:
        notes_window.close()


def test_a_renamed_session_keeps_its_notes_and_a_new_one_of_an_old_name_gets_none(env, window, config,  # noqa: F811
                                                                                   monkeypatch, wait):
    """R2A-4: the notes were kept by the name shown. Renamed (Sessions › Rename…), Notes… opened an empty folder of
    the new name; a later session of the old name - its id too, the first name - showed the first one's notes. They
    are kept by the session's id now, and an earlier session of that id (ended, deleted) keeps its notes apart."""
    page = window.sandboxes
    first = listed("review", "review")
    page.instances[first.key] = first
    written(window, first, "# private\n", monkeypatch=monkeypatch)
    # Rename… through the page, with a host that says yes
    ran = []
    monkeypatch.setattr(page, "current", lambda: first)
    monkeypatch.setattr(page.sai, "host_run", lambda host, *args, **kw: ran.append(args) or (0, "", ""))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("review-old", True))
    page.rename()
    assert wait(lambda: ran, 10) and ran[0][:3] == ("rename", "review", "review-old"), ran
    renamed = listed("review-old", "review")  # (as the list reads it again: the name changed, the id stayed)
    page.instances = {renamed.key: renamed}
    assert shown(window, renamed) == {"Plan": "# private\n"}
    # that session deleted, a new one of the same name later: the id is the same, the session is not
    page.instances = {}
    fresh = listed("review", "review", created="2026-12-20T00:00:00Z")
    page.instances[fresh.key] = fresh
    assert shown(window, fresh) == {}, "another session's notes"
    assert not window.open_notes(fresh).list.count()
    window.open_notes(fresh).close()


def test_notes_kept_by_name_before_are_found_by_the_sessions_id(config):
    """Folders of notes kept by the name shown (before 0.2.87): the session of that name takes them as its id's."""
    old = notes.notes_folder("local", "review-old")
    notes.write_note(old, "Plan", "mine")
    folder = notes.session_folder("local", "review", "review-old", "2026-12-01T00:00:00Z")
    assert notes.note_names(folder) == ["Plan"] and notes.read_note(folder, "Plan") == "mine"
    assert not old.exists(), "moved, not copied"
    assert notes.session_folder("local", "review", "review-old", "2026-12-01T00:00:00Z") == folder


def test_a_copy_or_move_to_a_host_takes_the_notes_along(config):
    """R2A-4: moved to a host, the session there had no notes (they stayed under this machine's name). After a copy
    they are under the session there too, after a move only there; an earlier session of that id there keeps its own
    apart."""
    here = notes.session_folder("local", "web", "web", "2026-12-01T00:00:00Z")
    notes.write_note(here, "Plan", "mine")
    there_before = notes.session_folder("lab", "web-2", "web-2", "2026-01-01T00:00:00Z")
    notes.write_note(there_before, "Old", "someone else's")
    notes.carry_notes("local", "web", "lab", "web-2", move=False)
    assert notes.note_names(here) == ["Plan"]
    there = notes.session_folder("lab", "web-2", "web-2", "2026-12-21T00:00:00Z")
    assert notes.note_names(there) == ["Plan"], "only the copied session's notes"
    notes.carry_notes("local", "web", "lab2", "web", move=True)
    assert notes.note_names(here) == [] and \
        notes.note_names(notes.session_folder("lab2", "web", "web", "x")) == ["Plan"]


def test_an_earlier_sessions_notes_are_set_apart_before_notes_kept_by_name_are_taken_over(config):
    earlier = notes.session_folder("local", "web", "web", "2026-01-01T00:00:00Z")
    notes.write_note(earlier, "Old", "someone else's")
    notes.write_note(notes.notes_folder("local", "web-new"), "Mine", "mine")
    folder = notes.session_folder("local", "web", "web-new", "2026-12-01T00:00:00Z")
    assert notes.note_names(folder) == ["Mine"], "the earlier session's note is not mixed in"
    aside = list((notes.host_folder("local") / notes_store_ended()).iterdir())
    assert len(aside) == 1 and notes.note_names(aside[0]) == ["Old"]


def notes_store_ended():
    from sandbox_ai_app import notes_store
    return notes_store.ENDED
