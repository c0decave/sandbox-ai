"""Owner… and Take ownership… on a remote system (remote parity P4, P5): Owner… in a remote pane changes owner and group
over SFTP (the login's IDs offered, a numeric ID typed; links never followed; what the server refuses is listed), and
Take ownership… in the files of one of sandbox-ai's hosts runs `sandbox-ai folder own` there. Against the fake SFTP
server; everything changed is below tmp_path."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import files_page, remote, widgets  # noqa: E402
from test_files_host_sandboxes import remote as hosted  # noqa: E402,F401 - the fixture
from test_files_page import select, settle, setup  # noqa: E402,F401
from test_files_remote import FAKE, served  # noqa: E402,F401


def logged(path):
    return [line for line in path.read_text().splitlines() if line.startswith("CHOWN")] if path.exists() else []


@pytest.fixture
def root(tmp_path, monkeypatch):
    home = tmp_path / "remote"
    (home / "docs" / "sub").mkdir(parents=True)
    (home / "docs" / "a.txt").write_text("alpha")
    (home / "docs" / "sub" / "b.txt").write_text("beta")
    (home / "docs" / "link").symlink_to(tmp_path)
    monkeypatch.setenv("FAKE_SFTP_HOME", str(home))
    monkeypatch.setenv("FAKE_SFTP_FOREIGN", "never-there")   # (owners are logged, not set: the tests need no root)
    monkeypatch.setenv("FAKE_SFTP_LOG", str(tmp_path / "log"))
    found = []

    def connect():
        found.append(remote.RemoteRoot("alice@fake", "/", ssh=FAKE))
        return found[-1]
    yield connect, home.resolve(), tmp_path / "log"
    for one in found:
        one.close()


def test_the_owner_of_a_remote_entry_is_changed_over_sftp_also_below_it(root):
    connect, home, log = root
    there = connect()
    relative = str(home / "docs").lstrip("/")
    assert there.login_ids() == (os.getuid(), os.getgid())
    result = there.chown_entry(relative, 7, 8)
    assert result.files == 1 and logged(log) == ["CHOWN 7:8"]
    result = there.chown_entry(relative, -1, 8, recursive=True)
    assert logged(log)[1:] == [f"CHOWN {os.getuid()}:8"] * result.files and result.files >= 4   # docs, a.txt, sub, b.txt (+ the link itself)
    unchanged = there.chown_entry(relative, -1, -1, recursive=True)
    assert unchanged.files == 0 and len(logged(log)) == 1 + result.files
    for bad in ("7", -2, 1 << 32, True):
        with pytest.raises(remote.Refused):
            there.chown_entry(relative, bad, -1)
    with pytest.raises(remote.Refused):
        there.chown_entry("", 7, 8)


def test_what_the_server_refuses_is_listed_and_the_rest_goes_on(root, monkeypatch):
    connect, home, log = root
    monkeypatch.setenv("FAKE_SFTP_NO_CHOWN", "1")
    result = connect().chown_entry(str(home / "docs" / "a.txt").lstrip("/"), 7, 8)
    assert result.files == 0 and len(result.skipped) == 1 and result.skipped[0][0].endswith("/docs/a.txt")


def test_owner_in_a_remote_pane_offers_that_systems_ids(served, monkeypatch, wait):
    page, home, ws, host = served
    left = page.left
    page.activate(left)
    assert page.buttons["chown"].isEnabled()
    left.go(str(home / "docs").lstrip("/"))
    select(left, "a.txt")
    seen, calls = [], []

    def answered(dialog):
        seen.append(([dialog.owner.itemText(i) for i in range(dialog.owner.count())], dialog.owner.isEditable()))
        dialog.owner.setEditText("7")
        dialog.group.setCurrentIndex(1)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(files_page, "exec_dropped", answered)
    monkeypatch.setattr(page, "chown_items", lambda chosen, uid, gid, recursive: calls.append(
        ([name for name, _ in chosen.items], uid, gid, recursive)) or True)
    assert page.chown_dialog()
    assert wait(lambda: calls, 10)
    assert seen == [(["unchanged", f"the login there ({os.getuid()})"], True)]
    assert calls == [(["a.txt"], 7, os.getgid(), False)]
    # what is no number is said, nothing is changed
    monkeypatch.setattr(files_page, "exec_dropped", lambda dialog: dialog.owner.setEditText("root") or QtWidgets.QDialog.DialogCode.Accepted)
    page.chown_dialog()
    assert wait(lambda: "Not a user or group ID: root" in page.message.text(), 10) and len(calls) == 1


def test_take_ownership_in_a_hosts_sandbox_folder_runs_folder_own_there(hosted, monkeypatch, wait):
    page, home, ws, reader = hosted
    left = page.left
    lab = files_page.host_folder("lab", str(home / "lab" / "proj"))
    assert wait(lambda: left.roots.findData(lab) >= 0, 10)
    left.roots.setCurrentIndex(left.roots.findData(lab))
    assert wait(lambda: left.root is not None and left.remote() and left.listing is None, 15), page.message.text()
    settle(left)
    page.activate(left)
    assert page.own_host(left) == "lab" and page.buttons["own"].isEnabled()
    calls = []

    def host_run(name, *args, timeout=120, input=None, limit=None):
        calls.append((name, args))
        return 1, json.dumps({"changed": 3, "skipped": [["notes.txt/x", "Operation not permitted"]],
                              "problems": ["gone: No such file or directory"]}), ""
    page.sai.host_run = host_run
    select(left, "notes.txt")
    assert page.own_selected(left)
    assert wait(lambda: not page.task.running and "3 file(s) and folder(s) changed." in page.message.text(), 15), page.message.text()
    assert calls == [("lab", ("folder", "own", "--root", str(home / "lab" / "proj"), "--json", "--", "notes.txt"))]
    assert "Operation not permitted" in page.message.text() and "gone: No such file" in page.message.text()
    asked = [text for text in map(str, widgets.SHOWN) if "Make you the owner" in text]
    assert asked and "On lab: " in asked[-1]
    # a host whose sandbox-ai does not answer with the result: said, never taken for done
    page.sai.host_run = lambda name, *args, **kw: (2, "", "sandbox-ai folder: error: argument command: invalid choice: 'own'")
    select(left, "notes.txt")
    assert page.own_selected(left)
    assert wait(lambda: not page.task.running and "invalid choice" in page.message.text(), 15), page.message.text()


def test_a_remote_system_that_is_no_host_of_sandbox_ai_has_no_take_ownership(served):
    page, home, ws, host = served
    page.activate(page.left)
    assert page.own_host(page.left) is None and not page.buttons["own"].isEnabled()
