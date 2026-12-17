"""Performance round 3 of 0.2.67: another host's questions are read by the long poll (`sandbox-ai approvals watch`
there): one SSH command per change (or per WATCH_SECONDS) instead of one every REMOTE_POLL ms, a new question shown
within a second of its being written there; a host whose sandbox-ai does not know `watch` is read as before.

The fake ssh emulates the host: `approvals watch --since STAMP` waits (for the --timeout it is given) until the file
`stamp` differs from STAMP."""
import json
import os
import subprocess as sp
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtTest import QTest  # noqa: E402
from sandbox_ai_app import backend, terminal, widgets  # noqa: E402

from test_projects import close, env  # noqa: E402,F401
from test_performance import add_host  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

QUESTION = {"id": "1700000000-1-1", "run": "claude-abc", "sandbox": "claude-abc (~/p)", "kind": "dns",
            "time": "2026-12-03T10:00:00Z", "question": "look up example.org", "timeout": 600, "seconds_left": 500,
            "state": "open", "max_scope": "run"}
RUNNING = [{"name": f"r{i}", "id": f"r{i}", "kind": "session", "state": "running", "agent": "claude",
            "workspace": "/w", "started": "2026-12-01T00:00:00Z"} for i in range(2)]


def fake_host(env, old=False):
    """A fake ssh (first on PATH) that is a host with sandbox-ai; returns (notes folder, set_questions(entries, stamp))."""
    bin_dir, notes = env / "bin", env / "notes"
    bin_dir.mkdir(exist_ok=True)
    notes.mkdir(exist_ok=True)
    (notes / "stamp").write_text("s1")
    (notes / "entries").write_text("[]")
    (notes / "running").write_text(json.dumps(RUNNING))
    watch = ("echo \"argument command: invalid choice: 'watch'\" >&2; exit 2" if old else f"""
      case "$*" in *--since*)
        since=$(echo "$*" | sed -n 's/.*--since \\([0-9a-zA-Z]*\\).*/\\1/p')
        limit=$(echo "$*" | sed -n 's/.*--timeout \\([0-9]*\\).*/\\1/p'); limit=$((limit * 10))
        i=0; while [ $i -lt $limit ] && [ "$(cat {notes}/stamp)" = "$since" ]; do sleep 0.1; i=$((i+1)); done;;
      esac
      echo "{{\\"stamp\\": \\"$(cat {notes}/stamp)\\", \\"entries\\": $(cat {notes}/entries)}}" """)
    (bin_dir / "ssh").write_text(f"""#!/bin/sh
echo "$*" >> {notes}/ssh
case "$*" in
  *"approvals watch"*)
    {watch};;
  *"approvals list"*) cat {notes}/entries;;
  *"bridge list"*) echo '[]';;
  *) cat {notes}/running;;
esac
exit 0
""")
    (bin_dir / "podman").write_text("#!/bin/sh\necho '[]'\nexit 0\n")
    for name in ("ssh", "podman"):
        (bin_dir / name).chmod(0o755)

    def set_questions(entries, stamp):
        (notes / "entries").write_text(json.dumps(entries))
        (notes / "stamp").write_text(stamp)
    return notes, set_questions


def calls(notes):
    path = notes / "ssh"
    return path.read_text().splitlines() if path.exists() else []


def make_window(env, monkeypatch):
    monkeypatch.setenv("PATH", f"{env / 'bin'}:{os.environ.get('PATH', '')}")
    monkeypatch.setenv("SANDBOX_AI_SSH_MULTIPLEX", "0")
    add_host(env)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    from sandbox_ai_app.ui import MainWindow
    w = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=1000)
    if w.tray is not None:
        w.tray.hide()
        w.tray = None
    w.show()
    return w


def wait_for(condition, seconds):
    began = time.monotonic()
    while time.monotonic() - began < seconds:
        if condition():
            return time.monotonic() - began
        QTest.qWait(20)
    return None


def test_the_backend_asks_for_a_stamp_first_and_then_waits_for_a_change():
    asked = []

    def run(argv, **kwargs):
        words = argv[argv.index("--") + 1:]
        asked.append(words)
        if words[1] != "watch":
            return sp.CompletedProcess(argv, 0, json.dumps([QUESTION]), "")
        stamp = "a%d" % len(asked)
        return sp.CompletedProcess(argv, 0, json.dumps({"stamp": stamp, "entries": [QUESTION]}), "")
    s = backend.SandboxAI(runner=run)
    assert not s.questions_watched("ct1")
    found = s.host_questions("ct1", watch=True, wait=True)  # (no stamp yet: it answers at once)
    assert asked[-1] == ["approvals", "watch", "--json"] and [q["id"] for q in found] == [QUESTION["id"]]
    assert s.questions_watched("ct1")
    s.host_questions("ct1", watch=True, wait=True)
    assert asked[-1] == ["approvals", "watch", "--json", "--since", "a1", "--timeout", str(backend.WATCH_SECONDS)]
    s.host_questions("ct1", watch=True)  # (not waiting: a refresh, an answer given - at once, as the first read)
    assert asked[-1] == ["approvals", "watch", "--json"]
    s.host_questions("ct1")  # (the plain read is unchanged)
    assert asked[-1] == ["approvals", "list", "--state", "all", "--json"]


def test_a_host_without_watch_is_read_as_before_and_not_asked_again():
    asked = []

    def run(argv, **kwargs):
        words = argv[argv.index("--") + 1:]
        asked.append(words[1])
        if words[1] == "watch" and "old" in argv:
            return sp.CompletedProcess(argv, 2, "", "sandbox-ai approvals: error: argument command: invalid choice: 'watch'")
        if words[1] == "watch":
            return sp.CompletedProcess(argv, 0, json.dumps({"stamp": "n1", "entries": []}), "")
        return sp.CompletedProcess(argv, 0, json.dumps([QUESTION]), "")
    s = backend.SandboxAI(runner=run)
    assert [q["id"] for q in s.host_questions("old", watch=True, wait=True)] == [QUESTION["id"]]
    assert asked == ["watch", "list"] and not s.questions_watched("old")
    s.host_questions("old", watch=True, wait=True)
    assert asked == ["watch", "list", "list"], "no second try of a command the host does not know"
    assert s.host_questions("new", watch=True) is not None and asked[-1] == "watch"


def test_a_bad_answer_drops_the_stamp_so_the_next_read_starts_at_once():
    answers = [{"stamp": "a1", "entries": []}, "not json", {"stamp": "a3", "entries": []}]
    asked = []

    def run(argv, **kwargs):
        asked.append(argv[argv.index("--") + 1:])
        answer = answers.pop(0)
        return sp.CompletedProcess(argv, 0, answer if isinstance(answer, str) else json.dumps(answer), "")
    s = backend.SandboxAI(runner=run)
    s.host_questions("ct1", watch=True, wait=True)
    with pytest.raises(ValueError):
        s.host_questions("ct1", watch=True, wait=True)
    assert not s.questions_watched("ct1")
    s.host_questions("ct1", watch=True, wait=True)
    assert "--since" not in asked[-1]


def test_an_idle_remote_host_is_one_command_per_wait_not_one_per_5_seconds(qapp, env, monkeypatch):
    notes, _ = fake_host(env)
    w = make_window(env, monkeypatch)
    try:
        monkeypatch.setattr(backend, "WATCH_SECONDS", 6)
        assert wait_for(lambda: any("approvals watch" in c for c in calls(notes)), 10)
        began = time.monotonic()
        QTest.qWait(12000)
        watches = [c for c in calls(notes) if "approvals watch" in c]
        lists = [c for c in calls(notes) if "approvals list" in c]
        assert not lists
        # (the fake waits 6 s: 12 s idle are two waits, the first command of the window one more; before: 3 or more)
        assert len(watches) <= 4, watches
        assert w.approvals.watching("h1") is True
    finally:
        close(w)


def test_a_question_written_on_the_host_shows_within_a_second(qapp, env, monkeypatch):
    notes, set_questions = fake_host(env)
    w = make_window(env, monkeypatch)
    try:
        # (the long poll is waiting: its second command carries the stamp)
        assert wait_for(lambda: any("--since s1" in c for c in calls(notes)), 15)
        assert not w.approvals.remote.get("h1")
        set_questions([QUESTION], "s2")
        took = wait_for(lambda: any(q.get("id") == QUESTION["id"] for q in w.approvals.remote.get("h1", [])), 5)
        assert took is not None and took < 1.5, took
    finally:
        close(w)


def test_a_host_without_watch_is_polled_every_5_seconds_as_before(qapp, env, monkeypatch):
    notes, _ = fake_host(env, old=True)
    began = time.monotonic()
    w = make_window(env, monkeypatch)
    try:
        lists = lambda: len([c for c in calls(notes) if "approvals list" in c])  # noqa: E731
        assert wait_for(lambda: lists() >= 1, 10)
        # The next look comes from the page's timer, 5 s after its last tick: waited for (GitHub CI 0.2.81 counted the
        # looks after a fixed 6 s: a tick that came late on the slow machine was not in them yet), not before the
        # interval is over (a host polled every 100 ms would pass a count).
        took = wait_for(lambda: lists() >= 2, 30)
        assert took is not None, f"{lists()} look(s) at the host in 30 s"
        assert time.monotonic() - began > 4.0, "not polled faster than every 5 s (the timer started with the window)"
        assert len([c for c in calls(notes) if "approvals watch" in c]) == 1, "asked once, then never again"
        assert w.approvals.watching("h1") is False
    finally:
        close(w)



def test_the_command_runners_watching_is_still_the_context_manager():
    """0.2.68's long poll named its host check SandboxAI.watching too and replaced the command runner's context
    manager of that name: every command window (kits add-skill, ...) failed with "watching() got an unexpected
    keyword argument 'output'"."""
    import inspect
    from sandbox_ai_app import backend
    parameters = inspect.signature(backend.SandboxAI.watching).parameters
    assert {"output", "cancelled", "errors_only"} <= set(parameters)
    assert callable(getattr(backend.SandboxAI, "questions_watched"))
    import ast
    import textwrap
    from backend_source import backend_tree
    tree = backend_tree()
    names = [node.name for node in next(n for n in tree.body if getattr(n, "name", "") == "SandboxAI").body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    duplicated = {name for name in names if names.count(name) > 1}
    assert not duplicated, f"methods defined twice in SandboxAI: {duplicated}"
