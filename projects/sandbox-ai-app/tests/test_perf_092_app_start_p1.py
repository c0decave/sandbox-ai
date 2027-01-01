"""Performance round 0.2.92, app start p1: counts, never tight timings.

- The update check's read of the update mode (`sandbox-ai update mode --json`, at the start and when a check is due;
  Settings > Updates; a host's mode) is no command that changes images: image_changes took every `update ...` for
  one, and each read made every follower read again - the Board its images and the launcher's verdict once more (a
  second dry run, a Python start, at every app start), the outdated check at once instead of after
  OUTDATED_FIRST_SECONDS (its 6-hour rule skipped), Podman asked for the images of every agent.
- One look of what runs (instances(), every few seconds on the Sessions page) reads each session's record once for its
  row: session_exit, foreground_start and an orphaned one's keep take what session_ids read in that look (100
  sessions: 500 -> 300 reads of session.json per look).
"""
import json
import sys

import pytest

from sandbox_ai_app import backend

pytestmark = pytest.mark.skipif(not backend.shutil.which("sandbox-ai") and not backend.os.environ.get("SANDBOX_AI_HOME"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    return tmp_path


# -- the update mode is read, nothing is built --

@pytest.mark.parametrize("words, changes", [
    (["update", "mode", "--json"], False), (["update", "mode", "auto", "--json"], False),
    (["update", "mode", "notify", "--at", "03:00-04:00", "--json"], False),
    (["update"], True), (["update", "--apply"], True), (["update", "--install"], True), (["update", "--rollback"], True),
    (["update", "--all", "--yes", "--json"], True), (["update", "--check"], False),
])
def test_reading_the_update_mode_changes_no_image(words, changes):
    pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
    from sandbox_ai_app import image_changes
    sai = backend.SandboxAI()
    assert image_changes.changes(words) is changes, words  # (the backend's call: its words)
    assert image_changes.changes(sai.command(*words)) is changes, words
    assert image_changes.changes(sai.command("hosts", "run", "lab", "--", *words)) is changes, words


def test_the_update_checks_read_reads_no_images_again(qapp):
    """What follows images (the Board, the outdated notice, the Images page) hears nothing of the update mode's read:
    the Board asked its launcher a second time at each start (a dry run), and the outdated check ran at once."""
    from PySide6.QtCore import QObject
    from sandbox_ai_app import image_changes

    class Follower(QObject):
        def __init__(self):
            super().__init__()
            self.heard = []

        def changed(self, host):
            self.heard.append(host)

    follower = Follower()
    image_changes.follow(follower, follower.changed)
    for hook in list(backend.COMMAND_ENDED):
        hook(("update", "mode", "--json"), 0)
        hook(("hosts", "run", "lab", "--", "update", "mode", "--json"), 1)
    qapp.processEvents()
    assert follower.heard == [], "the update mode's read made the pages read their images again"
    image_changes.ended(["build", "all"], 0)  # (a build still is one)
    qapp.processEvents()
    assert follower.heard, "a build is still heard"


# -- one read of each session's record per look --

def write_sessions(root, count):
    folder = root / "state" / "sandbox-ai" / "sessions"
    for index in range(count):
        name = f"s{index:03d}"
        (folder / name).mkdir(parents=True)
        data = {"agent": "claude", "backend": "podman", "workspace": f"/home/alice/p{index}",
                "created": "2026-12-01T10:00:00Z", "options": [], "agent_args": [], "name": name,
                "run": f"claude-{name}"}
        if index == 0:
            data["mode"] = "foreground"
            (folder / name / "exit.json").write_text(json.dumps({"run": f"claude-{name}", "status": 3}))
        if index == 1:
            (folder / name / "exit.json").write_text(json.dumps({"run": "claude-other", "status": 1}))
        (folder / name / "session.json").write_text(json.dumps(data))
    return folder


def look(sai, monkeypatch, opened=None):
    """instances() without Podman (nothing runs), its session.json reads counted into OPENED."""
    def hook(event, args):
        if opened is not None and event == "open" and str(args[0]).endswith("/session.json"):
            opened[str(args[0])] = opened.get(str(args[0]), 0) + 1
    if opened is not None and not getattr(look, "hooked", False):
        sys.addaudithook(lambda event, args: look.current and look.current(event, args))
        look.hooked = True
    look.current = hook
    try:
        found, problems = sai.instances()
    finally:
        look.current = None
    return found, problems


look.current = None


def rows_of(found):
    return sorted((i.key, i.name, i.state, i.foreground, json.dumps(i.record, sort_keys=True, default=str))
                  for i in found)


def test_a_look_reads_each_sessions_record_three_times_at_most(env, monkeypatch):
    write_sessions(env, 12)
    sai = backend.SandboxAI()
    look(sai, monkeypatch)  # (the modules loaded)
    opened = {}
    found, problems = look(sai, monkeypatch, opened)
    assert len([i for i in found if i.kind == "session"]) == 12, (problems, found)
    assert len(opened) == 12 and max(opened.values()) <= 3, sorted(opened.values())  # (5 before)


def test_a_look_says_what_it_said_when_each_record_was_read_again(env, monkeypatch):
    """The rows are the same as with every record read again for each of them (foreground, how the last run ended, a
    damaged record's row)."""
    folder = write_sessions(env, 4)
    damaged = json.loads((folder / "s003" / "session.json").read_text())
    (folder / "s003" / "session.json").write_text(json.dumps({**damaged, "options": "not a list"}))
    sai = backend.SandboxAI()
    found, _ = look(sai, monkeypatch)
    by_name = {i.name: i for i in found}
    assert by_name["s000"].foreground is True and by_name["s000"].record.get("status") == 3
    assert by_name["s001"].foreground is False and "status" not in by_name["s001"].record
    assert by_name["s003"].foreground is False and "status" not in by_name["s003"].record
    monkeypatch.setattr(backend.SandboxAI, "session_record", staticmethod(lambda sessions, ident: sessions.load(ident)))
    again, _ = look(backend.SandboxAI(), monkeypatch)
    assert rows_of(found) == rows_of(again)


def test_a_record_read_in_another_look_is_never_taken(env, monkeypatch):
    """session_ids stood in (an older sandbox-ai, a test): the records an earlier look read are not this look's."""
    write_sessions(env, 2)
    sai = backend.SandboxAI()
    look(sai, monkeypatch)
    stale = {"s000": {"agent": "claude", "mode": "task", "run": "claude-s000"}}
    sai.__dict__["_session_records"] = stale
    monkeypatch.setattr(sai, "session_ids", lambda: {"s000": "s000", "s001": "s001"})
    found, _ = look(sai, monkeypatch)
    assert {i.name: i.foreground for i in found if i.kind == "session"}["s000"] is True, "read again, not the stale one"
    assert getattr(backend.LOOK, "records", None) is None, "nothing kept for the next call on this thread"
