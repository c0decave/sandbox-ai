"""Review r1 of the Files page's UI layer (files_page.py, file_search_view.py, file_properties.py): each test failed
before its fix, unless it says it keeps something so. Everything changed is below tmp_path."""
import os
import threading

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402

from sandbox_ai_app import applog, files_page, widgets  # noqa: E402
from test_files_page import finish, names, select, settle, setup  # noqa: E402,F401
from test_files_search import pick, row_of, searched  # noqa: E402,F401
from test_files_remote import served  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME"), reason="set SANDBOX_AI_HOME")


def errors_of(monkeypatch):
    """The errors the app's callbacks raise (widgets._Call.answer writes and notifies them): collected."""
    found = []
    # (only what is an error or a warning: with debug on - an earlier test of the same run - the background calls'
    # DEBUG lines come here too: CI #256)
    monkeypatch.setattr(applog, "notify", lambda level, where, text, *a, **k: found.append((level, where, text))
                        if level != "DEBUG" else None)
    monkeypatch.setattr(applog, "write", lambda text, *a, **k: None)
    return found


# -- the search window closed while the entry it showed is listed --

def test_a_search_window_closed_while_its_entry_is_shown_raises_nothing(setup, wait, qapp, monkeypatch):
    """Show in folder lists the hit's folder in the pane in a thread; the window closed (deleted) before it came, and
    the entry gone since, said so in the window's widgets - a RuntimeError of a deleted C++ object in the pane's
    listing callback, logged as an error, and the rest of that callback (a drop waiting for the folder) skipped."""
    page, ws, _host, _ = setup
    left = page.left
    errors = errors_of(monkeypatch)
    dialog = page.search_dialog(left)
    searched(dialog, wait, "b.txt")
    row = row_of(dialog, "sub/b.txt")
    (ws / "sub" / "b.txt").unlink()  # (gone since the search: "no longer there" is said in the window)
    assert dialog.show_in_folder(row)
    dialog.close()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    settle(left)
    qapp.processEvents()
    assert errors == []


# -- the search window of a remote system whose connection was made again --

def test_the_search_window_follows_a_connection_made_again(served, wait):
    """SSH… to the same system again replaces its connection (the old one is closed): the editors, dialogs, the
    clipboard and the panes go on through the new one - the search window kept the closed one, said "The pane shows
    another place now" at every action and opened files through a connection that was gone."""
    page, home, _ws, _host = served
    left = page.left
    dialog = page.search_dialog(left)
    old = dialog.root
    assert searched(dialog, wait, "*.txt") == ["docs/a.txt"]
    assert page.remote_dialog()
    assert wait(lambda: left.root is not old and left.listing is None and left.root.alive, 10), page.message.text()
    settle(left)
    assert left.root is not old and dialog.root is left.root
    pick(dialog, "docs/a.txt")
    dialog.copy_paths()
    assert "another place" not in dialog.state.text()
    assert searched(dialog, wait, "*.txt") == ["docs/a.txt"], "searched again through the new connection"
    dialog.close()


# -- a folder and what is in it, both among the results --

def test_deleting_a_found_folder_and_a_found_file_in_it_reports_no_failure(setup, wait):
    """"sub" and "sub/b.txt" both found, both chosen: the folder went first and the file in it, gone with it, was
    reported as a failure ("sub/b.txt: No such file or directory") although everything asked for was deleted."""
    page, ws, _host, _ = setup
    dialog = page.search_dialog(page.left)
    assert "sub/b.txt" in searched(dialog, wait, "*") and "sub" in rows_of(dialog)
    pick(dialog, "sub", "sub/b.txt", "a.txt")
    assert dialog.delete_hits()
    finish(page, wait)
    assert not (ws / "sub").exists() and not (ws / "a.txt").exists()
    report = "\n".join(page.last_report)
    assert "No such file" not in report and "b.txt" not in report, report
    dialog.close()


def rows_of(dialog):
    return sorted(widgets.row_key(dialog.table, row) for row in range(dialog.table.rowCount()))


# -- the file system asked on the GUI thread --

def test_a_folder_chosen_or_started_in_is_looked_at_in_a_thread(setup, wait, tmp_path, monkeypatch):
    """Other folder… and a terminal tab's "File manager" asked the file system on the GUI thread (realpath of the folder
    chosen, isdir of the folder started in): one on a file system that hangs (sshfs whose server went away) held up
    the whole window - the page reads every other folder in a thread (real_folder, looked_up)."""
    page, ws, _host, _ = setup
    chosen, started = tmp_path / "chosen", tmp_path / "started"
    chosen.mkdir()
    started.mkdir()
    real_chosen, real_started = str(chosen.resolve()), str(started.resolve())
    watched = {str(chosen), str(started), real_chosen, real_started}
    seen = []
    for name in ("realpath", "isdir"):
        original = getattr(os.path, name)

        def spy(path, *args, _name=name, _original=original, **kwargs):
            if threading.current_thread() is threading.main_thread() and os.fspath(path) in watched:
                seen.append((_name, os.fspath(path)))
            return _original(path, *args, **kwargs)
        monkeypatch.setattr(os.path, name, spy)
    monkeypatch.setattr(files_page, "choose_folder", lambda *a, **k: str(chosen))
    page.left.add_other()
    assert wait(lambda: page.left.roots.currentData() == real_chosen and page.left.listing is None, 10)
    assert page.show_start(None, str(started))
    assert wait(lambda: page.left.roots.currentData() == real_started and page.left.listing is None, 10)
    assert seen == [], f"asked on the GUI thread: {seen}"


# -- a new folder, file or name the quick filter hides --

def test_what_a_new_folder_or_a_rename_made_is_not_hidden_by_the_quick_filter(setup, wait):
    """The quick filter narrows a pane's rows to the names holding its text: a folder made (New folder), a file made or
    a name given (Rename) that the text does not match was selected "once it is listed" - in rows that leave it out:
    "Folder zzz created." and no such row. (The search window's Show in folder empties the filter likewise.)"""
    page, ws, _host, _ = setup
    left = page.left
    names(left)
    left.quick.setText("a.txt")
    assert page.make_folder(left, "zzz")
    finish(page, wait)
    settle(left)
    assert left.quick.text() == "" and "zzz" in names(left) and [e.name for e in left.chosen()] == ["zzz"]
    left.quick.setText("zzz")
    entry = left.by_name["zzz"]
    assert page.rename(left, entry, "yyy")
    finish(page, wait)
    settle(left)
    assert left.quick.text() == "" and [e.name for e in left.chosen()] == ["yyy"]
    # (kept so) a name the text matches leaves the filter as it is
    left.quick.setText("yy")
    assert page.make_folder(left, "yy2")
    finish(page, wait)
    settle(left)
    assert left.quick.text() == "yy" and [e.name for e in left.chosen()] == ["yy2"]


# -- Replace answered No --

def test_replace_answered_no_says_nothing_was_copied(setup, wait, monkeypatch):
    """"Replace existing files?" answered No ended without a word: the page kept the message of whatever came before (a
    report of an earlier copy or delete) and the search window, whose Copy to the other pane takes its state line from
    that message, repeated it as if it were about this copy."""
    page, ws, host, _ = setup
    (host / "b.txt").write_text("the host's own")
    page.replace.setChecked(True)
    page.message.setText("3 file(s) and folder(s) deleted.")
    dialog = page.search_dialog(page.left)
    searched(dialog, wait, "b.txt")
    pick(dialog, "sub/b.txt")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    assert not dialog.copy_to_other()
    assert page.message.text() == "Nothing was copied." and dialog.state.text() == "Nothing was copied."
    assert (host / "b.txt").read_text() == "the host's own"
    # (the same from the pane's own F5)
    page.message.setText("3 file(s) and folder(s) deleted.")
    select(page.left, "sub")
    page.right.go_path(str(host))
    settle(page.right)
    (host / "sub").mkdir()
    page.right.list()
    settle(page.right)
    assert not page.copy_selected(page.left)
    assert page.message.text() == "Nothing was copied."
    dialog.close()


# -- two items that would be copied under one name --

def test_items_that_would_land_under_one_name_are_refused_not_overwritten(setup, wait):
    """Results of a search from different folders can share a name ("README.md" in each): copied to the other pane with
    Replace on - the question named only what existed there before - the second replaced the first within the same
    copy, and the report said both were copied (without Replace: the second was refused, which was right)."""
    page, ws, host, _ = setup
    for folder in ("d1", "d2"):
        (ws / folder).mkdir()
        (ws / folder / "same.txt").write_text(folder)
    (host / "same.txt").write_text("the host's own")
    page.replace.setChecked(True)
    dialog = page.search_dialog(page.left)
    searched(dialog, wait, "same.txt")
    pick(dialog, "d1/same.txt", "d2/same.txt")
    assert not dialog.copy_to_other()
    assert "same.txt" in page.message.text() and "same name" in page.message.text()
    assert (host / "same.txt").read_text() == "the host's own", "nothing was replaced"
    assert "same name" in dialog.state.text()
    # (kept so) one of them, and different names, are copied as before
    pick(dialog, "d2/same.txt")
    assert dialog.copy_to_other()
    finish(page, wait)
    assert (host / "same.txt").read_text() == "d2"
    dialog.close()


# -- "Show in the File manager" of a folder that is gone --

def test_show_in_the_file_manager_of_a_folder_that_is_gone_says_so(tmp_path, monkeypatch, qapp, wait):
    """The Activity page's "Show in the File manager" of a file whose workspace (or kept HOME) is gone chose "nothing" in
    the left pane's chooser: the pane went blank - no folder, no word why."""
    import shutil
    import test_activity_page as activity
    from sandbox_ai_app import terminal, backend
    from sandbox_ai_app.ui import MainWindow
    env = tmp_path
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(env / sub))
    (env / "runtime").mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    window = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    if window.tray is not None:
        window.tray.hide()
        window.tray = None
    try:
        logs, workspace = activity.project(env)
        page = window.activity
        window.show_page("activity")
        assert wait(lambda: page.model.rowCount() == 7, timeout=20)
        files = window.files
        assert wait(lambda: files.left.listing is None and not files.roots_reading, 20)
        assert activity.select(page, "f1") and page.files_button.isEnabled()
        shutil.rmtree(workspace)
        before = files.left.roots.currentData()
        assert page.show_file()
        assert wait(lambda: files.left.listing is None and not files.roots_reading, 20)
        assert files.left.roots.currentData() == before, "the pane stays where it was"
        assert str(workspace) in files.message.text()
    finally:
        window.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_a_tabs_file_manager_on_a_folder_that_is_not_there_says_so(setup, wait, tmp_path):
    """"Open in the file manager" (a log's folder, a terminal tab's, Sessions › Look inside) on a folder that is gone
    switched to the Files page and showed whatever it showed before, without a word."""
    page, ws, _host, _ = setup
    gone = tmp_path / "gone-folder"
    before = page.left.roots.currentData()
    page.message.setText("an old report")
    assert page.show_start(None, str(gone))
    assert wait(lambda: not page.roots_reading and page.left.listing is None, 10)
    assert page.left.roots.currentData() == before
    assert str(gone) in page.message.text()


def test_a_start_on_a_host_that_is_not_one_of_sandbox_ais_says_so(setup, wait):
    """A start whose host was removed from `sandbox-ai hosts` since: "Asking {host} for its sandboxes' folders…" was
    said, and nothing ever asked - the line stayed, and the request waited for an answer that could not come."""
    page, ws, _host, _ = setup
    page.show()
    assert page.show_start("gone-host", "/work/x")
    assert page.pending_start is None
    assert "gone-host" in page.message.text() and "Asking" not in page.message.text()
    page.hide()
