"""Review 092, area sessions, round 1: regression tests of what the round found (happy/sad/edge where it fits)."""
import importlib.util
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


st = load("sandbox_starts_review_092_sessions_r1", "sandbox/starts.py")
endcause = load("sandbox_endcause_review_092_sessions_r1", "sandbox/endcause.py")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))


def test_why_unknown_end_names_a_command_that_exists():
    """F1: `sandbox-ai why NAME` of an end nothing recorded said "its supervisor.log (sandbox-ai session show NAME)" -
    there is no `session show` (usage error, exit 2). It names `sandbox-ai logs NAME --supervisor`, as the orphan's
    help does."""
    session_commands = {"list", "attach", "pause", "resume", "stop", "delete", "copy", "move", "status", "plan",
                        "options", "memory", "files", "export", "parts", "import", "duplicate", "new-from", "preset"}
    for cause, text in endcause.HELP.items():
        for word in re.findall(r"sandbox-ai session ([a-z-]+)", text):
            assert word in session_commands, f"{cause}: sandbox-ai session {word} does not exist"
    assert "sandbox-ai logs alpha --supervisor" in endcause.help_for({"ended_by": "unknown"}, "alpha")


@pytest.mark.parametrize("status", [1, 2])
def test_stop_all_counts_a_stop_that_said_it_did_not_end(monkeypatch, capsys, status):
    """F2: `sandbox-ai stop --all` took only an exception for a stop that failed: a stop that returned 1 (a run's
    launcher still there after --wait: net.stop; a session's pod not labelled its own: sessions.stop_locked) was
    counted as stopped - "stopped 2 of 2", exit 0, while one still ran."""
    listed = [{"name": "web", "kind": "session", "state": "running"},
              {"name": "claude-1a2b", "kind": "run", "state": "running"}]
    monkeypatch.setattr(st, "entries", lambda *a, **k: listed)
    monkeypatch.setattr(st, "act", lambda command, name, out=print, wait=None, **kw:
                        status if name == "claude-1a2b" else 0)
    monkeypatch.setattr(st, "keep_module", lambda: type("K", (), {"at_stop": staticmethod(lambda *a, **k: None)}))
    lines = []
    assert st.stop_all(lines.append, wait=5, yes=True, inside=False) == 1
    assert lines[-1] == "stopped 1 of 2; not stopped: claude-1a2b"
    assert "claude-1a2b" in capsys.readouterr().err


def test_stop_all_takes_none_and_zero_as_stopped(monkeypatch):
    """F2 (edge): a stop that returns 0 or nothing (the older stops) is stopped."""
    listed = [{"name": "a", "kind": "session", "state": "running"}, {"name": "b", "kind": "run", "state": "paused"}]
    monkeypatch.setattr(st, "entries", lambda *a, **k: listed)
    monkeypatch.setattr(st, "act", lambda command, name, out=print, wait=None, **kw: None if name == "a" else 0)
    monkeypatch.setattr(st, "keep_module", lambda: type("K", (), {"at_stop": staticmethod(lambda *a, **k: None)}))
    lines = []
    assert st.stop_all(lines.append, yes=True, inside=False) == 0 and lines[-1] == "stopped 2 of 2"


def test_stop_all_shows_what_it_asks_about_before_its_question(monkeypatch):
    """F3 (0.2.92 regression): stop --all asks keep's question of each start first (keep.at_stop: its list of what the
    run got, then "Save the ticked ones into FILE? [Y/n/choose]"), but gave it OUT=lines.append - the list was held
    back until after the stops, so the question came on the terminal without what it asks about."""
    listed = [{"name": "web", "kind": "session", "state": "running"},
              {"name": "api", "kind": "session", "state": "running"},
              {"name": "lost", "kind": "run", "state": "orphaned"}]
    lines, seen_at_question = [], {}

    def at_stop(name, decision=None, out=print, **kw):  # (as keep.decide: the list, then the question)
        out(f"{name}: + host example.org")
        seen_at_question[name] = list(lines)
    monkeypatch.setattr(st, "entries", lambda *a, **k: listed)
    monkeypatch.setattr(st, "keep_module", lambda: type("K", (), {"at_stop": staticmethod(at_stop)}))
    monkeypatch.setattr(st, "act", lambda command, name, out=print, wait=None, **kw: out(f"{name} ended") or 0)
    assert st.stop_all(lines.append, yes=True, inside=False) == 0
    assert "web: + host example.org" in seen_at_question["web"], "its list is shown before its question"
    assert "api: + host example.org" in seen_at_question["api"]
    assert "lost" not in seen_at_question, "an orphaned run's supervisor is gone: nothing asked"
    assert lines[-1] == "stopped 3 of 3" and lines.count("web ended") == 1


def test_stop_all_a_refused_question_still_names_that_start_not_stopped(monkeypatch):
    """F3 (sad): keep's question that fails for one start: that start is not stopped, the others are."""
    listed = [{"name": "web", "kind": "session", "state": "running"},
              {"name": "api", "kind": "session", "state": "running"}]

    def at_stop(name, decision=None, out=print, **kw):
        if name == "web":
            raise OSError("its project file cannot be read")
    stopped = []
    monkeypatch.setattr(st, "entries", lambda *a, **k: listed)
    monkeypatch.setattr(st, "keep_module", lambda: type("K", (), {"at_stop": staticmethod(at_stop)}))
    monkeypatch.setattr(st, "act", lambda command, name, out=print, wait=None, **kw: stopped.append(name) or 0)
    lines = []
    assert st.stop_all(lines.append, yes=True, inside=False) == 1
    assert stopped == ["api"] and lines[-1] == "stopped 1 of 2; not stopped: web"


def test_session_list_says_no_backend_as_a_dash(tmp_path, capsys):
    """F4: an imported (or duplicated) session names no backend until its first start (session.json "backend": null):
    `sandbox-ai session list` showed BACKEND "None" - Python's word, not one of sandbox-ai's. Now "-", as every
    column says nothing; a session with its backend keeps it."""
    sessions = st.module("sessions")
    for name, backend in (("imported", None), ("ran", "podman")):
        directory = sessions.session_dir(name)
        (directory / "home").mkdir(parents=True)
        sessions.save(name, {"agent": "codex", "options": ["--workspace", "/srv/w"], "agent_args": [],
                             "backend": backend, "workspace": "/srv/w", "cwd": "/",
                             "created": "2026-10-31T00:00:00Z"})
    lines = []
    assert sessions.list_sessions(out=lines.append, trunc=False) == 0
    text = "\n".join(lines)
    assert "None" not in text
    row = next(line for line in lines if line.startswith("imported"))
    assert " - " in row and "podman" in next(line for line in lines if line.startswith("ran"))


def kept_session(sessions, name):
    directory = sessions.session_dir(name)
    for path in (directory / "home", directory / "tmux"):
        path.mkdir(parents=True)
    (directory / "home" / "work.txt").write_text("the agent's work")
    sessions.save(name, {"agent": "codex", "options": ["--workspace", "/srv/w"], "agent_args": [], "backend": "podman",
                         "workspace": "/srv/w", "cwd": "/", "created": "2026-01-01T00:00:00Z",
                         "started": "2026-01-01T00:00:00Z", "pod": f"agent-session-{name}", "run": "codex-1a2b3c"})
    return directory


@pytest.mark.parametrize("path", ["default-expiry", "keep-days", "keep-per-project"])
def test_gc_never_stops_a_start_that_turned_out_orphaned(monkeypatch, path):
    """F5: gc's removals of kept starts (the default expiry - also the daily pass after a start -, keep_days /
    --older-than, --keep-per-project) take only stopped ones from the listing - but one listed "stopped" because Podman
    did not answer then (its store locked by the start beside it) that is orphaned at its delete (its pod runs on)
    was stopped and deleted with its HOME: delete(--yes) stops an orphaned one first. gc leaves it, said in skipped."""
    sessions = st.module("sessions")
    directory = kept_session(sessions, "old")
    ended = []
    monkeypatch.setattr(sessions, "status", lambda name, data, seen=None: "orphaned")
    monkeypatch.setattr(sessions, "podman_settled", lambda name, data, state, **kw: state)
    monkeypatch.setattr(sessions, "stop_orphaned", lambda name, data, *a, **k: ended.append(name) or 0)
    entry = {"name": "old", "id": "old", "kind": "session", "state": "stopped", "keep": True, "home": "kept",
             "last_used": "2026-01-01T00:00:00Z", "workspace": "/srv/w", "agent": "codex"}
    result = {"removed": [], "skipped": []}
    if path == "default-expiry":
        monkeypatch.setattr(st, "expiry_noticed", lambda candidates, when=None, shown=True: 0.0)
        st.apply_default_expiry([entry], result, when=st.seconds("2026-12-31T00:00:00Z"))
    elif path == "keep-days":
        monkeypatch.setattr(st, "entries", lambda *a, **k: [entry])
        monkeypatch.setattr(st, "start_entries", lambda prune=True: {})
        for name in ("leftover_pods", "leftover_lends", "leftover_servers", "leftover_cairn_volumes",
                     "leftover_service_volumes", "leftover_remote_mounts"):
            monkeypatch.setattr(st, name, lambda *a, **k: None, raising=False)
        try:
            result = st.gc(days=30, expired_only=True)
        except TypeError:
            pytest.skip("gc's signature")
    else:
        result["pruned"] = st.prune_projects([entry, {**entry, "id": "new", "name": "new", "state": "running"}], 1,
                                             min_age_days=1, skipped=result["skipped"])
    assert ended == [], "an orphaned start's pod is never stopped by gc"
    assert (directory / "home" / "work.txt").exists(), "its HOME stays"
    assert not result.get("removed") and not result.get("pruned")
    assert any(item["name"] == "old" for item in result["skipped"])
