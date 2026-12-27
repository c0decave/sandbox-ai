"""The file manager and a host that does not answer (dead-end audit r6 F9, F12).

F9: "No connection to …: Connection refused" stood in the status line with nothing to press; a host whose sandboxes'
folders could not be read was a greyed entry of the chooser ("farm: its sandboxes are not available (… sandbox-ai
secrets unlock)"). Now the line has Try again (the same connection), and what the host said when its folders were
not read stands in the line whole, with its fix (Unlock…, the update, the lines in a terminal) on that host - or
Try again - and then the folders are read again.
F12: Take ownership on a host kept only the end of what `folder own` said, its copy-lines block flattened."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import files, files_page, remote as remote_module, unlock_offer  # noqa: E402
from test_files_page import FakeSai, names, settle, setup  # noqa: E402,F401
from test_files_host_sandboxes import remote, texts  # noqa: E402,F401
import r6_fake  # noqa: E402


@pytest.fixture(autouse=True)
def a_backend_that_unlocks(remote):  # noqa: F811
    """The page's stand-in backend as the real one is known by (unlock_offer.sai_of: one that can unlock)."""
    remote[0].sai.secrets_unlock = lambda *args, **kwargs: None


def button(page, words):
    return next((b for b in page.findChildren(QPushButton) if b.text() == words and b.isVisible()), None)


def test_a_connection_that_fails_has_try_again(remote, monkeypatch, wait):  # noqa: F811
    page, home, ws, reader = remote
    tries = []

    class Refusing:
        def __init__(self, target, *args, **kwargs):
            tries.append(target.text())
            if len(tries) == 1:
                raise files.Refused(f"No connection to {target.text()}: ssh: connect to host fake port 22: "
                                    "Connection refused")
            self.real = real(target, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(self.__dict__["real"], name)
    real = remote_module.RemoteRoot
    monkeypatch.setattr(remote_module, "RemoteRoot", Refusing)
    page.connect_host("lab", page.left)
    assert wait(lambda: "Connection refused" in page.message.text()), page.message.text()
    again = button(page, "Try again")
    assert again is not None, "the line that says the connection failed has nothing to press"
    monkeypatch.setattr(remote_module, "RemoteRoot", real)
    QTest.mouseClick(again, Qt.MouseButton.LeftButton)
    assert wait(lambda: "Connected to" in page.message.text()), page.message.text()
    assert button(page, "Try again") is None
    assert wait(lambda: page.left.root is not None and page.left.remote() and page.left.listing is None, 15)
    settle(page.left)


@pytest.mark.parametrize("said, words", [(r6_fake.LOCKED, "Unlock…"), ("ssh: connect to host farm: timed out", "Try again"),
                                         (r6_fake.BLOCK, "Run in a terminal on farm…")])
def test_a_hosts_folders_that_are_not_read_are_said_with_their_fix(remote, monkeypatch, wait, said, words):  # noqa: F811
    page, home, ws, reader = remote
    reader.answers["farm"] = ValueError(said.strip())
    reader.release.set()
    page.read_host_folders()
    assert wait(lambda: any("farm: its sandboxes are not available" in text for text in texts(page.left)))
    assert wait(lambda: "farm: its sandboxes are not available" in page.message.text()), page.message.text()
    assert "copy these lines" not in page.message.text() and "sudo modprobe" not in page.message.text()
    fix = wait(lambda: button(page, words)) and button(page, words)
    assert fix, f"no {words} beside what farm said: {[b.text() for b in page.findChildren(QPushButton) if b.isVisible()]}"
    asked = []
    monkeypatch.setattr(unlock_offer, "offer", lambda widget, sai, host, then=None, **kw: (asked.append(host), then()))
    reader.answers["farm"] = [("run", "codex-x", str(home / "lab" / "proj"))]
    before = len(reader.asked)
    if words.startswith("Run in a terminal"):
        from sandbox_ai_app import said_fix
        monkeypatch.setattr(said_fix, "run", lambda widget, sai, host, fix, then, **kw: (asked.append(host), then()))
    QTest.mouseClick(fix, Qt.MouseButton.LeftButton)
    if words != "Try again":
        assert asked == ["farm"], "the fix runs on the host that said it"
    assert wait(lambda: len(reader.asked) > before), "the folders are not read again after the fix"
    assert wait(lambda: any("farm: Running sandbox codex-x" in text for text in texts(page.left))), texts(page.left)


def test_the_same_failure_is_said_once(remote, wait):  # noqa: F811
    page, home, ws, reader = remote
    reader.answers["farm"] = ValueError("ssh: connect to host farm: timed out")
    reader.release.set()
    page.read_host_folders()
    assert wait(lambda: "farm: its sandboxes are not available" in page.message.text())
    page.message.setText("3 file(s) copied.")
    page.read_host_folders()
    assert wait(lambda: page.host_folders["farm"][0] == "failed")
    assert page.message.text() == "3 file(s) copied.", "a read that fails the same way again takes the line"


def test_take_ownership_on_a_host_keeps_what_it_said_with_its_fix(remote, monkeypatch, wait):  # noqa: F811
    page, home, ws, reader = remote
    page.sai.host_run = lambda host, *args, **kwargs: (1, "", r6_fake.BLOCK)
    left, lab = page.left, files_page.host_folder("lab", str(home / "lab" / "proj"))
    assert wait(lambda: left.roots.findData(lab) >= 0, 10)
    left.roots.setCurrentIndex(left.roots.findData(lab))
    assert wait(lambda: left.root is not None and left.remote() and left.listing is None, 15), page.message.text()
    settle(left)
    left.table.selectRow(next(r for r in range(left.table.rowCount()) if left.table.item(r, 0).text() == "notes.txt"))
    monkeypatch.setattr(files_page, "confirm", lambda *args, **kwargs: True)
    assert page.own_selected(page.left)
    assert wait(lambda: "0 file(s) and folder(s) changed" in page.message.text()), page.message.text()
    assert "\\x0a" not in page.message.text() and "sudo modprobe" not in page.message.text()
    assert r6_fake.REFUSED.strip().splitlines()[0] in page.message.text()
    assert button(page, "Run in a terminal on lab…") is not None, "on the host that said it"


def test_a_delete_refused_over_sftp_offers_the_fix_there_and_then_deletes(remote, monkeypatch, wait):  # noqa: F811
    """F7 on a host: the same row, the mode set through the host's connection, then the delete again."""
    from PySide6.QtWidgets import QInputDialog
    from sandbox_ai_app import widgets
    page, home, ws, reader = remote
    left, lab = page.left, files_page.host_folder("lab", str(home / "lab" / "proj"))
    assert wait(lambda: left.roots.findData(lab) >= 0, 10)
    left.roots.setCurrentIndex(left.roots.findData(lab))
    assert wait(lambda: left.root is not None and left.remote() and left.listing is None, 15), page.message.text()
    settle(left)
    left.table.selectRow(next(r for r in range(left.table.rowCount()) if left.table.item(r, 0).text() == "notes.txt"))
    kind, modes, real = type(left.root), [], type(left.root).delete_entry

    def delete(root, relative, *args, **kwargs):
        if not modes:
            raise PermissionError(13, "Permission denied", relative)
        return real(root, relative, *args, **kwargs)
    monkeypatch.setattr(kind, "delete_entry", delete)
    monkeypatch.setattr(kind, "chmod_entry", lambda root, relative, mode, **kw: modes.append((relative, mode)))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *args, **kw: ("700", True)))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.delete_selected(left)
    assert wait(lambda: "Permission denied" in page.message.text() and page.denied_row.isVisible()), page.message.text()
    QTest.mouseClick(page.denied_row.buttons["chmod"], Qt.MouseButton.LeftButton)
    folder = str(home / "lab" / "proj").strip("/")
    assert wait(lambda: modes == [(folder, 0o700)]), modes
    assert wait(lambda: not (home / "lab" / "proj" / "notes.txt").exists()), page.message.text()
    assert wait(lambda: not page.denied_row.isVisible())


def test_a_host_without_an_ssh_address_has_the_hosts_page_to_press(remote, monkeypatch, wait):  # noqa: F811
    """F15: "{name} has no SSH address among sandbox-ai's hosts (sandbox-ai hosts)." named a command, nothing more."""
    from sandbox_ai_app import ssh_offer
    page, home, ws, reader = remote
    shown = []
    monkeypatch.setattr(ssh_offer, "show_host", lambda parent, host: shown.append(host) or True)
    assert page.connect_host("nowhere", page.left) is False
    assert "nowhere has no SSH address" in page.message.text() and "(sandbox-ai hosts)" not in page.message.text()
    go = button(page, "Open the Hosts page")
    assert go is not None
    QTest.mouseClick(go, Qt.MouseButton.LeftButton)
    assert shown == ["nowhere"]
