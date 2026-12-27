"""The file manager offers the fix of a refusal right where it says it (dead-end audit r6 F7, F9, F11, F12).

F7: a delete, copy, move, rename, new folder or new file in a folder that refuses ("[Errno 13] Permission denied"), a
folder that cannot be opened and a file the editor cannot read had nothing to press, although the page has
Permissions…, Owner… and Take ownership…. Now the three stand below the line (files_denied.DeniedRow) for the folder
or file that refused; pressed, the fix runs and then the operation again. This machine and a system over SFTP (the
same page code: the root decides). The tests run as any user - also root, whom no mode refuses: the refusal is the
file system's own error, raised by the root's method until the fix ran."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialog, QInputDialog, QPushButton  # noqa: E402

from sandbox_ai_app import files, files_denied, files_page, widgets  # noqa: E402
from test_files_page import FakeSai, names, settle as listed  # noqa: E402


@pytest.fixture
def setup(qapp, tmp_path, monkeypatch, wait):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    ws, host = tmp_path / "ws", tmp_path / "host"
    for path in (ws / "sub", host / "in"):
        path.mkdir(parents=True)
    (ws / "sub" / "b.txt").write_text("beta")
    (ws / "a.txt").write_text("alpha")
    page = files_page.FilesPage(FakeSai([("run", "claude-abc", str(ws.resolve()))]))
    page.show()
    assert wait(lambda: page.roots.count() > 0 and not page.roots_reading)
    page.left.roots.setCurrentIndex(page.left.roots.findData(str(ws.resolve())))  # (the sandbox's folder, as chosen)
    page.right.go_path(str(host / "in"))
    listed(page.left, page.right)
    assert page.left.mode() == "sandbox" and page.left.root.path == str(ws.resolve())
    yield page, ws.resolve(), host.resolve()
    page.close()


class Refusing:
    """The file system refuses what touches the folder WHERE until a fix ran on it: METHODS of files.Root (and the
    module's copy and move) raise its own error; chmod, chown and take_ownership are recorded and lift it."""

    def __init__(self, monkeypatch, where, fixes_lift=True):
        self.on, self.where, self.fixed = True, str(where), []
        me = self

        def refusing(real):
            def method(*args, **kwargs):
                if me.on:
                    raise PermissionError(13, "Permission denied", "x")
                return real(*args, **kwargs)
            return method
        for name in ("delete_entry", "rename_entry", "make_folder", "make_file"):
            monkeypatch.setattr(files.Root, name, refusing(getattr(files.Root, name)))
        for name in ("copy_entry", "move_entry"):
            monkeypatch.setattr(files, name, refusing(getattr(files, name)))

        def fix(kind):
            def method(root, relative, *args, **kwargs):
                me.fixed.append((kind, os.path.join(root.path, relative).rstrip("/")))
                me.on = me.on and not fixes_lift
                return files.Result(files=1)
            return method
        monkeypatch.setattr(files.Root, "chmod_entry", fix("chmod"))
        monkeypatch.setattr(files.Root, "chown_entry", fix("chown"))
        monkeypatch.setattr(files, "take_ownership", lambda root, relative, **kw: fix("own")(root, relative))


def do(page, op, ws, host):
    """The operation OP started as its key or button starts it; (the pane it acts in, the folder that refuses, what
    is there when it went through)."""
    left, right = page.left, page.right
    assert left.mode() == "sandbox" and left.root.path == str(ws)
    left.go("sub")
    listed(left)
    if op in ("delete", "rename", "copy", "move"):
        left.select_names(["b.txt"]) if hasattr(left, "select_names") else left.table.selectRow(
            next(row for row in range(left.table.rowCount()) if left.table.item(row, 0).text() == "b.txt"))
    if op == "delete":
        page.delete_selected(left)
        return ws / "sub", lambda: not (ws / "sub" / "b.txt").exists()
    if op == "rename":
        page.rename(left, left.current(), "c.txt")
        return ws / "sub", lambda: (ws / "sub" / "c.txt").exists()
    if op == "new folder":
        page.make_folder(left, "made")
        return ws / "sub", lambda: (ws / "sub" / "made").is_dir()
    if op == "new file":
        page.make_file(left, "made.txt", edit=False)
        return ws / "sub", lambda: (ws / "sub" / "made.txt").is_file()
    page.copy_selected(left, move=op == "move")
    return host / "in", lambda: (host / "in" / "b.txt").exists()


def answers(monkeypatch, page):
    """The fix's own dialogs answered: the mode typed, the owner chosen, the questions with yes."""
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *args, **kw: ("700", True)))
    monkeypatch.setattr(files_page.OwnerDialog, "values", lambda dialog: (os.getuid(), os.getgid(), False))
    monkeypatch.setattr(files_page, "exec_dropped", lambda dialog, *a: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(files_page.FilesPage, "podman_first", lambda page_, then: False)


FIXES = {"Permissions…": "chmod", "Owner…": "chown", "Take ownership…": "own"}


@pytest.mark.parametrize("op", ["delete", "rename", "new folder", "new file", "copy", "move"])
@pytest.mark.parametrize("fix", sorted(FIXES))
def test_a_refused_operation_offers_the_fix_and_then_runs_again(setup, qapp, monkeypatch, wait, op, fix):
    page, ws, host = setup
    refusing = Refusing(monkeypatch, ws)
    answers(monkeypatch, page)
    folder, went = do(page, op, ws, host)
    assert wait(lambda: "Permission denied" in page.message.text()), page.message.text()
    assert not went()
    row = page.denied_row
    assert row.isVisible()
    buttons = {button.text(): button for button in row.findChildren(QPushButton)}
    assert sorted(buttons) == sorted(FIXES)
    if fix == "Take ownership…" and folder == host / "in":
        assert not buttons[fix].isEnabled() and buttons[fix].toolTip(), "only below a sandbox's folder: said"
        return
    assert buttons[fix].isEnabled()
    QTest.mouseClick(buttons[fix], Qt.MouseButton.LeftButton)
    assert wait(lambda: refusing.fixed), "the fix did not run"
    assert refusing.fixed[0] == (FIXES[fix], str(folder)), "the fix is for the folder that refused"
    assert wait(went), f"{op} did not run again after the fix: {page.message.text()}"
    assert wait(lambda: not row.isVisible())


def test_a_fix_that_does_not_help_leaves_the_offer(setup, qapp, monkeypatch, wait):
    page, ws, host = setup
    refusing = Refusing(monkeypatch, ws, fixes_lift=False)
    answers(monkeypatch, page)
    do(page, "delete", ws, host)
    assert wait(lambda: page.denied_row.isVisible())
    button = next(b for b in page.denied_row.findChildren(QPushButton) if b.text() == "Permissions…")
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(lambda: refusing.fixed)
    assert wait(lambda: "Permission denied" in page.message.text() and page.denied_row.isVisible())
    assert (ws / "sub" / "b.txt").exists()
    page.message.setText("Select files or folders first.")  # (another message: the offer goes with what it was for)
    assert not page.denied_row.isVisible()


def test_a_folder_that_cannot_be_opened_offers_the_fix_and_then_opens(setup, qapp, monkeypatch, wait):
    page, ws, host = setup
    lifted, real = [], files.Root.list

    def listing(root, relative="", *args, **kwargs):
        if relative.strip("/") == "sub" and not lifted:
            raise PermissionError(13, "Permission denied", "sub")
        return real(root, relative, *args, **kwargs)
    monkeypatch.setattr(files.Root, "list", listing)
    monkeypatch.setattr(files.Root, "chmod_entry", lambda root, relative, *a, **k: lifted.append(relative))
    answers(monkeypatch, page)
    page.left.go_path(str(ws))
    listed(page.left)
    page.left.go_path(str(ws / "sub"))
    assert wait(lambda: "Cannot open" in page.message.text() and "Permission denied" in page.message.text())
    assert wait(lambda: page.denied_row.isVisible())
    button = next(b for b in page.denied_row.findChildren(QPushButton) if b.text() == "Permissions…")
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(lambda: lifted == ["sub"]), lifted
    assert wait(lambda: page.left.path_text().rstrip("/") == str(ws / "sub") and names(page.left) == ["b.txt"])


def test_a_file_the_editor_cannot_read_offers_the_fix_and_then_reads_it(setup, qapp, monkeypatch, wait):
    page, ws, host = setup
    lifted, real = [], files.Root.read_file

    def reading(root, relative, *args, **kwargs):
        if not lifted:
            raise PermissionError(13, "Permission denied", "a.txt")
        return real(root, relative, *args, **kwargs)
    monkeypatch.setattr(files.Root, "read_file", reading)
    monkeypatch.setattr(files.Root, "chmod_entry", lambda root, relative, *a, **k: lifted.append(relative))
    answers(monkeypatch, page)
    page.left.go_path(str(ws))
    listed(page.left)
    editor = page.open_editor(page.left.root, "a.txt", str(ws / "a.txt"), "text")
    assert wait(lambda: "Cannot open" in editor.notice.text()), editor.notice.text()
    row = editor.findChild(files_denied.DeniedRow)
    assert row is not None and row.isVisible()
    button = next(b for b in row.findChildren(QPushButton) if b.text() == "Permissions…")
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(lambda: lifted == ["a.txt"]), lifted
    assert wait(lambda: editor.text.toPlainText() == "alpha" and not row.isVisible()), editor.notice.text()
    editor.close()


def test_what_is_a_refusal_for_permissions():
    assert files_denied.denied("b.txt: [Errno 13] Permission denied: 'x'")
    assert files_denied.denied("Cannot open /srv/x: Permission denied") and files_denied.denied(
        "[Errno 1] Operation not permitted: 'x'")
    assert files_denied.denied(PermissionError(13, "Permission denied"))
    assert not files_denied.denied("3 file(s) and folder(s) deleted.") and not files_denied.denied(
        "[Errno 2] No such file or directory: 'x'")
