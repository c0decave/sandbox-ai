"""Copy/move review round 3 (2026-12-29), the app's Duplicate… and Import… dialogs end to end: the real sandbox-ai
on a user's fake machine (sandbox-ai's tests/live_fakes.py) - a duplicate made, an archive checked and imported, and a
duplicate while a move of the session runs in another window refused with what runs (its pid), nothing made."""
import contextlib
import json
import subprocess
import sys

from sandbox_ai_app import backend, session_state_dialogs

from test_live_regressions import at_once, user  # noqa: F401 - the fixture

HOLD = """import fcntl, json, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
os.pwrite(fd, json.dumps({"pid": os.getpid(), "what": "move to ct1"}).encode(), 0)
print("held", flush=True)
time.sleep(120)
"""


def session(user, name="s1"):
    project = user.home / "src" / name
    project.mkdir(parents=True)
    (project / "a.txt").write_text("one")
    started = user.run("claude", "--name", name, "--workspace", str(project), env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr[-2000:]
    return project


def listed(user):
    done = user.run("list", "--all", "--json")
    assert done.returncode == 0, done.stderr
    return {entry["name"]: entry for entry in json.loads(done.stdout)}


@contextlib.contextmanager
def moving(user, name="s1"):
    """Another process (another window's move) holds the transfer lock of session NAME."""
    lock = user.home / ".local/state/sandbox-ai/sessions" / name / "transfer.lock"
    holder = subprocess.Popen([sys.executable, "-c", HOLD, str(lock)], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        yield holder
    finally:
        holder.kill()
        holder.wait()


def test_duplicate_dialog_makes_the_duplicate_and_refuses_beside_a_running_move(user, monkeypatch, qapp):
    monkeypatch.setattr(session_state_dialogs, "background", at_once)
    project = session(user)
    sai = backend.SandboxAI()
    with moving(user) as holder:
        dialog = session_state_dialogs.DuplicateDialog(None, sai, "s1", workspace=str(project))
        dialog.new_name.setText("s1-2")
        dialog.go_button.click()
        assert dialog.status.text().startswith("Not duplicated"), dialog.status.text()
        said = dialog.output.toPlainText()
        assert "a move to ct1 of this session is running already" in said and f"pid {holder.pid}" in said, said
        assert "Traceback" not in said and "s1-2" not in listed(user)
        dialog.deleteLater()
    dialog = session_state_dialogs.DuplicateDialog(None, sai, "s1", workspace=str(project))
    dialog.new_name.setText("s1-2")
    dialog.go_button.click()
    assert dialog.status.text() == "Done: s1-2 is made.", dialog.status.text() + dialog.output.toPlainText()
    assert listed(user)["s1-2"]["state"] == "stopped"
    dialog.deleteLater()


def test_import_dialog_checks_then_imports_an_archive(user, monkeypatch, qapp):
    monkeypatch.setattr(session_state_dialogs, "background", at_once)
    session(user)
    archive = user.directory / "s1.tar.gz"
    exported = user.run("session", "export", "s1", str(archive))
    assert exported.returncode == 0, exported.stderr[-2000:]
    dialog = session_state_dialogs.ImportDialog(None, backend.SandboxAI(), path=str(archive))
    dialog.new_name.setText("s1-copy")
    assert not dialog.go_button.isEnabled(), "checked first"
    dialog.check_button.click()
    assert dialog.status.text() == "Checked: it can start here. Import keeps it.", dialog.output.toPlainText()
    assert "s1-copy" not in listed(user)
    monkeypatch.setattr(session_state_dialogs, "ask_first", lambda *a, **k: True)
    dialog.go_button.click()
    assert dialog.status.text() == "Done: s1-copy is made.", dialog.output.toPlainText()
    assert listed(user)["s1-copy"]["state"] == "stopped" and listed(user)["s1"]["state"] == "stopped"
    dialog.deleteLater()
