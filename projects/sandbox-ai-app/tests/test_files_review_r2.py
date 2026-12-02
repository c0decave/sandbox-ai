"""Review r2 of the file manager (files_page.py, files.py, file_editor.py, ...): each test failed before its fix, unless
it says it keeps something so. Everything changed is below tmp_path."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent, Qt  # noqa: E402,F401
from PySide6.QtGui import QKeyEvent  # noqa: E402,F401

from sandbox_ai_app import applog, files, files_page, widgets  # noqa: E402,F401
from test_files_page import finish, names, press, select, settle, setup  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME"), reason="set SANDBOX_AI_HOME")


def test_refresh_of_the_sandbox_pane_stays_in_the_folder_shown(setup, wait):
    """Refresh (look for sandboxes again) chose the same sandbox folder again and listed its top: the pane stood
    at the top of the sandbox's folder after every Refresh, however deep it was."""
    page, ws, _host, _ = setup
    left = page.left
    left.go("sub")
    settle(left)
    assert left.relative == "sub"
    left.refresh_roots()
    assert wait(lambda: not left.roots_reading and left.listing is None, 20)
    settle(left)
    assert left.relative == "sub" and names(left) == ["b.txt"]


def test_refresh_of_the_sandbox_pane_goes_to_the_top_when_the_folder_is_gone(setup, wait):
    """(kept: a folder removed since is not a reason to stay - the listing falls back to the top)"""
    page, ws, _host, _ = setup
    left = page.left
    left.go("sub")
    settle(left)
    (ws / "sub" / "b.txt").unlink()
    (ws / "sub").rmdir()
    left.refresh_roots()
    assert wait(lambda: not left.roots_reading and left.listing is None, 20)
    settle(left)
    assert left.relative == "" and "a.txt" in names(left)


def test_a_typed_folder_that_does_not_exist_leaves_the_host_pane_where_it_is_and_names_the_path(setup):
    page, ws, host, _ = setup
    right = page.right
    (host / "keep").mkdir()
    right.go_path(str(host / "keep"))
    settle(right)
    missing = str(host / "keep" / "no such folder")
    right.go_path(missing)
    settle(right)
    assert right.path_text() == str(host / "keep")
    assert "no such folder" in page.message.text(), page.message.text()
    assert right.path.text() == str(host / "keep")


def test_a_typed_folder_that_does_not_exist_leaves_the_sandbox_pane_where_it_is_and_names_the_path(setup):
    page, ws, host, _ = setup
    left = page.left
    left.go("sub")
    settle(left)
    left.go_path(str(ws / "sub" / "gone"))
    settle(left)
    assert left.relative == "sub"
    assert "gone" in page.message.text(), page.message.text()


def test_a_folder_gone_under_the_pane_still_falls_back_and_says_which(setup):
    """(kept: the folder SHOWN removed meanwhile, listed again: the pane falls back, saying which folder is missing)"""
    page, ws, host, _ = setup
    right = page.right
    (host / "doomed").mkdir()
    right.go_path(str(host / "doomed"))
    settle(right)
    (host / "doomed").rmdir()
    right.list()
    settle(right)
    assert "doomed" in page.message.text(), page.message.text()


# -- a connection that finishes after the human chose another place --

def test_a_connection_that_ends_after_another_place_was_chosen_does_not_switch_the_pane(setup, tmp_path, monkeypatch,
                                                                                        wait):
    """SSH… to a system, then "This machine" chosen in the pane while ssh still connects: the connection came and
    switched the pane to the remote system, over the place the human had picked since."""
    from test_files_remote import FAKE
    page, ws, host, _ = setup
    home = tmp_path / "remote"
    home.mkdir()
    monkeypatch.setenv("FAKE_SFTP_HOME", str(home))
    page.ssh_program = FAKE
    left = page.left
    assert page.connect_remote("alice@fake", left)
    left.roots.setCurrentIndex(left.roots.findData(files_page.LOCAL))  # (the human's choice, before the answer)
    assert wait(lambda: page.remotes, 15), page.message.text()
    settle(left)
    assert left.place == files_page.LOCAL and not left.remote(), left.place
    assert left.roots.findData(next(iter(page.remotes))) >= 0, "the connection is offered in the chooser"


def test_a_connection_made_while_the_pane_is_left_alone_still_shows_itself(setup, tmp_path, monkeypatch, wait):
    """(kept: nothing chosen meanwhile - the pane shows the remote system, as before)"""
    from test_files_remote import FAKE
    page, ws, host, _ = setup
    home = tmp_path / "remote"
    home.mkdir()
    monkeypatch.setenv("FAKE_SFTP_HOME", str(home))
    page.ssh_program = FAKE
    assert page.connect_remote("alice@fake", page.left)
    assert wait(lambda: page.remotes and page.left.remote() and page.left.listing is None, 15), page.message.text()


# -- stacked "Trust this host?" questions --

def test_the_questions_about_unknown_hosts_are_asked_one_at_a_time(setup, tmp_path, monkeypatch):
    """The keys of a second host came while the first question was open: a second "Trust this host?" stood over it
    (each nested in the one before, the first not answerable until the second was)."""
    from sandbox_ai_app import remote
    page, ws, host, _ = setup
    page.known_hosts = str(tmp_path / "known_hosts")
    connected = []
    monkeypatch.setattr(page, "connect_remote", lambda target, *a, **k: connected.append(target.text()) or True)
    monkeypatch.setattr(remote, "add_known_host", lambda lines, known, target: None)
    one, two = remote.Target.parse("one.example"), remote.Target.parse("two.example")
    open_now, deepest, asked = [], [0], []

    def confirm(parent, title, text, accept, **k):
        asked.append(text.split()[0])
        open_now.append(1)
        deepest[0] = max(deepest[0], len(open_now))
        if len(asked) == 1:  # (while the first is open: the keys of two.example, and of one.example again)
            page.trust_host(two, (["l"], ["SHA256:two"], "k"), None)
            page.trust_host(one, (["l"], ["SHA256:one"], "k"), None)
        open_now.pop()
        return True
    monkeypatch.setattr(files_page, "confirm", confirm)
    page.trust_host(one, (["l"], ["SHA256:one"], "k"), None)
    assert deepest[0] == 1, "never two questions open at once"
    assert asked == ["one.example", "two.example"], "the same host is not asked again after its answer"
    assert connected == ["one.example", "two.example"], connected
    assert page.trusting is None and page.trust_waiting == []


# -- Copy path in the sandbox after a sandbox stopped --

def test_copy_path_in_the_sandbox_reads_the_running_sandboxes_again(setup, wait, monkeypatch):
    """The paths of the running sandboxes were read at the last Refresh only: for a sandbox stopped since, "Copy path
    in the sandbox" still copied the path the agent had seen."""
    from PySide6.QtGui import QGuiApplication
    page, ws, _host, _ = setup
    running = {str(ws): "/work"}
    monkeypatch.setattr(page.sai, "sandbox_paths", lambda: dict(running), raising=False)
    page.read_sandbox_paths()
    assert wait(lambda: page.sandbox_paths == running)
    assert page.copy_path(page.left, form="sandbox") == "/work"
    QGuiApplication.clipboard().setText("before")
    running.clear()  # (the sandbox stopped)
    page.sandbox_paths_at -= 60  # (a Refresh long ago)
    assert page.copy_path(page.left, form="sandbox") is None
    assert wait(lambda: "Not in a running sandbox" in page.message.text()), page.message.text()
    assert QGuiApplication.clipboard().text() == "before" and page.sandbox_paths == {}


# -- the keyboard reaches the path bar and the chooser --

def test_ctrl_l_and_alt_f1_f2_reach_the_path_bar_and_the_choosers(setup, qapp):
    """Tab in a list swaps the panes and nothing else was on a chain from it: the path bar, the chooser and the
    buttons could not be reached without the mouse."""
    page, ws, host, _ = setup
    page.show()
    left, right = page.left, page.right
    left.table.setFocus()
    qapp.processEvents()
    page.focus_path()
    assert page.active is left and left.path.hasFocus() and left.path.selectedText() == left.path.text()
    # (Shift+Tab from the path bar walks the buttons to the chooser: Qt's own chain)
    chain = []
    widget = left.path
    for _ in range(8):
        widget = widget.previousInFocusChain()
        chain.append(widget)
    assert left.roots in chain or left.roots.lineEdit() in chain or any(left.roots.isAncestorOf(w) for w in chain)
    page.focus_chooser(right)
    assert page.active is right and right.roots.hasFocus()
    page.focus_chooser(left)
    assert left.roots.hasFocus()
    page.hide()


def test_escape_in_the_path_bar_gives_up_what_was_typed_and_goes_back_to_the_list(setup, qapp):
    page, ws, host, _ = setup
    page.show()
    left = page.left
    page.focus_path()
    left.path.setText("/typed/somewhere")
    QtWidgets.QApplication.sendEvent(left.path, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape,
                                                         Qt.KeyboardModifier.NoModifier))
    assert left.path.text() == str(ws), left.path.text()
    assert page.window().focusWidget() is left.table, page.window().focusWidget()
    page.hide()


def test_the_shortcuts_are_registered_on_the_page(setup):
    """The keys: Ctrl+L, Alt+F1, Alt+F2 (what the tooltips of the path bar and the choosers say)."""
    from PySide6.QtGui import QShortcut
    page, *_ = setup
    keys = {shortcut.key().toString() for shortcut in page.findChildren(QShortcut)}
    assert {"Ctrl+L", "Alt+F1", "Alt+F2"} <= keys
    assert "Ctrl+L" in page.left.path.toolTip() and "Alt+F1" in page.left.roots.toolTip() \
        and "Alt+F2" in page.right.roots.toolTip()


# -- Save as never replaces a file that appeared after the look --

def test_save_as_does_not_replace_a_file_that_appears_between_the_look_and_the_write(setup, wait, monkeypatch):
    """The name was free when Save as looked, an agent wrote a file of that name before the write: the save renamed
    over it, unasked."""
    from test_editor_save_as import named, open_file
    page, ws, _host, _ = setup
    window = open_file(page, wait, "a.txt")
    named(monkeypatch, "new.txt")
    root = window.root
    real = type(root).write_file

    def late(self, relative, data, *a, **k):
        if relative.endswith("new.txt"):
            (ws / "new.txt").write_text("the agent's own")  # (after the look, before the write)
        return real(self, relative, data, *a, **k)
    monkeypatch.setattr(type(root), "write_file", late)
    assert window.save_as() is True
    assert wait(lambda: not window.saving, 10)
    assert (ws / "new.txt").read_text() == "the agent's own"
    assert "already exists" in window.notice.text(), window.notice.text()
    window.close()


def test_write_file_create_only_refuses_an_existing_name_and_a_link(setup, tmp_path):
    page, ws, _host, outside = setup
    root = files.Root(str(ws))
    (ws / "there.txt").write_text("old")
    with pytest.raises(files.Refused, match="already exists"):
        root.write_file("there.txt", b"new", create_only=True)
    assert (ws / "there.txt").read_text() == "old"
    with pytest.raises(files.Refused):  # (a link of that name: never followed, never replaced)
        root.write_file("escape", b"new", create_only=True)
    assert (ws / "escape").is_symlink() and not list(outside.glob("*.part"))
    root.write_file("fresh.txt", b"made", create_only=True)
    assert (ws / "fresh.txt").read_bytes() == b"made"
    assert not [p for p in ws.iterdir() if p.name.startswith(".sandbox-ai-app")]


def test_remote_write_file_create_only_refuses_an_existing_name(setup, tmp_path, monkeypatch, wait):
    from test_files_remote import FAKE
    page, ws, host, _ = setup
    home = tmp_path / "remote"
    home.mkdir()
    (home / "there.txt").write_text("old")
    monkeypatch.setenv("FAKE_SFTP_HOME", str(home))
    page.ssh_program = FAKE
    assert page.connect_remote("alice@fake", page.left)
    assert wait(lambda: page.remotes and page.left.remote() and page.left.listing is None, 15), page.message.text()
    root = page.left.root
    rel = str(home / "there.txt").lstrip("/")
    with pytest.raises(files.Refused, match="already exists"):
        root.write_file(rel, b"new", create_only=True)
    assert (home / "there.txt").read_text() == "old"
    root.write_file(str(home / "fresh.txt").lstrip("/"), b"made", create_only=True)
    assert (home / "fresh.txt").read_bytes() == b"made"
    assert not [p for p in home.iterdir() if p.name.startswith(".sandbox-ai-app")]


# -- copy_in and copy_out skip a child that vanished --

@pytest.mark.parametrize("direction", ["out", "in"])
def test_copy_in_and_copy_out_skip_a_child_removed_while_the_folder_is_copied(setup, tmp_path, monkeypatch, direction):
    """A file or folder removed (by the agent) between the listing of a folder and its copy raised
    FileNotFoundError: the whole copy failed. It is skipped with a note, as copy_entry does."""
    page, ws, host, _ = setup
    source = ws if direction == "out" else host
    tree = source / "tree"
    tree.mkdir()
    (tree / "keep.txt").write_text("kept")
    (tree / "gone.txt").write_text("gone")
    (tree / "gone-dir").mkdir()
    (tree / "gone-dir" / "x").write_text("x")
    real = files._names

    def listed_then_removed(fd, budget=None):
        found = real(fd, budget)
        if "gone.txt" in found:
            (tree / "gone.txt").unlink()
            (tree / "gone-dir" / "x").unlink()
            (tree / "gone-dir").rmdir()
        return found
    monkeypatch.setattr(files, "_names", listed_then_removed)
    if direction == "out":
        target = tmp_path / "target"
        target.mkdir()
        result = files.Root(str(ws)).copy_out("tree", str(target))
    else:
        target = tmp_path / "ws2"
        target.mkdir()
        result = files.Root(str(target)).copy_in(str(tree), "")
    assert (target / "tree" / "keep.txt").read_text() == "kept"
    assert sorted(path for path, _why in result.skipped) == ["tree/gone-dir", "tree/gone.txt"], result.skipped
    assert all("removed while it was copied" in why for _path, why in result.skipped)


# -- the sandboxes' folders that could not be read are said --

@pytest.mark.parametrize("how", ["fails", "too slow"])
def test_folders_of_sandboxes_that_could_not_be_read_are_said(setup, wait, monkeypatch, how):
    """sandbox-ai's folders read in 60 s (or failing) left the chooser with the projects alone, and nothing said so: it
    looked as if no sandbox ran."""
    import time
    page, ws, _host, _ = setup
    left = page.left

    def file_roots(extra=()):
        if how == "fails":
            raise RuntimeError("podman does not answer")
        time.sleep(1.0)
        return []
    monkeypatch.setattr(page.sai, "file_roots", file_roots)
    monkeypatch.setattr(files_page, "ROOTS_TIMEOUT", 0.2)
    left.refresh_roots(hosts=False)
    assert wait(lambda: not left.roots_reading, 10)
    assert "could not be read" in page.message.text(), page.message.text()
    assert "podman does not answer" in page.message.text() or how == "too slow"


def test_the_context_menu_has_the_panes_buttons_up_home_and_refresh_with_and_without_a_selection(setup):
    """Up and Home were in no menu, Refresh only on an empty place: a button's command is also on the right click."""
    from test_files_manager import actions
    page, ws, host, _ = setup
    page.left.go("sub")
    settle(page.left)
    select(page.left, "b.txt")
    for at_row in (True, False):
        found = actions(page.menu(page.left, at_row=at_row))
        for text in ("Up", "Home", "Refresh"):
            assert text in found and found[text].isEnabled(), (at_row, text)
    page.left.go("")
    settle(page.left)
    assert not actions(page.menu(page.left, at_row=False))["Up"].isEnabled(), "at the top of the pane: nothing above"
    found = actions(page.menu(page.left, at_row=False))
    page.left.go("sub")
    settle(page.left)
    actions(page.menu(page.left, at_row=False))["Home"].trigger()
    settle(page.left)
    assert page.left.relative == ""
    page.left.go("sub")
    settle(page.left)
    actions(page.menu(page.left, at_row=False))["Up"].trigger()
    settle(page.left)
    assert page.left.relative == ""


def test_a_typed_folder_that_does_not_exist_leaves_a_remote_pane_where_it_is_and_names_the_path(setup, tmp_path,
                                                                                               monkeypatch, wait):
    from test_files_remote import FAKE
    page, ws, host, _ = setup
    home = tmp_path / "remote"
    (home / "docs").mkdir(parents=True)
    monkeypatch.setenv("FAKE_SFTP_HOME", str(home))
    page.ssh_program = FAKE
    assert page.connect_remote("alice@fake", page.left)
    assert wait(lambda: page.remotes and page.left.remote() and page.left.listing is None, 15), page.message.text()
    left = page.left
    left.go_path(str(home / "docs"))
    settle(left)
    left.go_path(str(home / "docs" / "nothing here"))
    settle(left)
    assert left.path_text() == str(home / "docs"), left.path_text()
    assert "nothing here" in page.message.text() and str(home / "docs") in page.message.text(), page.message.text()
