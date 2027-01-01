"""Disk-full audit 2027-01-01, trap class 3: a write a full disk (ENOSPC, inodes out, a quota) cuts short must never
turn security state open. A canary's pause whose "canary" words could not be written left an empty paused file - the
human's own pause (an empty marker) - and a plain resume, --fix, the app and the web thawed what a canary paused."""
import errno
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sandbox"))


def load(name):
    spec = importlib.util.spec_from_file_location(f"diskfull_sec_{name}", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def full_write(self, *args, **kwargs):
    """Path.write_text on a full disk: the file is made (an inode was free), no byte of it written."""
    self.open("w").close()
    raise OSError(errno.ENOSPC, "No space left on device", str(self))


def test_a_canary_mark_cut_short_still_says_a_canary(tmp_path):
    fixes = load("fixes")
    (tmp_path / "paused").touch()  # (the human's own pause: an empty marker)
    assert not fixes.paused_by_canary(tmp_path)
    (tmp_path / fixes.CANARY_MARK).touch()  # (only canary code writes it: empty = its words did not fit)
    assert fixes.paused_by_canary(tmp_path)
    (tmp_path / fixes.CANARY_MARK).write_text("can")  # (cut in the middle of its first word)
    assert fixes.paused_by_canary(tmp_path)


def test_a_canary_pause_on_a_full_disk_is_never_the_humans(tmp_path, monkeypatch):
    canary = load("canary")
    fixes = load("fixes")
    plan = object.__new__(canary.Plan)
    plan.paused, plan.run = False, "q1"
    plan.freeze = lambda thaw=False: True
    plan.marker = lambda: tmp_path / "paused"
    plan.record = lambda record: None
    monkeypatch.setattr(Path, "write_text", full_write)
    assert plan.pause({"summary": "the canary aws-key was read"})
    assert (tmp_path / "paused").exists()
    assert fixes.paused_by_canary(tmp_path)  # (a resume asks the human about the canary, --fix never thaws it)


class Anything:
    """A stand-in module: every name a function that does nothing (or returns what is set)."""

    def __init__(self, **given):
        self.__dict__.update(given)

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def test_stopping_an_orphaned_session_goes_on_when_its_end_cannot_be_recorded(tmp_path, monkeypatch, capsys):
    """Disk-full audit, trap class 2: `stop`/`delete --yes` of an orphaned session stopped its pod, then exit.json
    could not be written (a full disk) - the stop failed, its run folder, its supervisor's unit and its temporary
    folders stayed. The end is now recorded where it fits, the stop goes on and is said done."""
    sessions = load("sessions")
    calls = []

    def write_exit(*args):
        raise OSError(errno.ENOSPC, "No space left on device", str(tmp_path / "q1" / ".exit-x"))
    (tmp_path / "q1").mkdir()
    (tmp_path / "runs").mkdir()
    liveness = Anything(pods=lambda *a, **k: {"agent-pod": {"labels": {}}}, stop_pod=lambda *a: (True, ""),
                        kill_unit=lambda *a: calls.append("unit"), discard=lambda path: calls.append("discard"))
    starts = Anything(write_exit=write_exit, end_unused_servers=lambda *a: calls.append("servers"))
    launcher = Anything(printable=str, runs_dir=lambda: tmp_path / "runs", SESSION_LABEL="x",
                        FIXES=Anything())
    monkeypatch.setattr(sessions, "liveness", lambda: liveness)
    monkeypatch.setattr(sessions, "starts", lambda: starts)
    monkeypatch.setattr(sessions, "launcher", lambda: launcher)
    monkeypatch.setattr(sessions, "session_dir", lambda name: tmp_path / name)
    monkeypatch.setattr(sessions, "current_run", lambda name, data: "run1")
    monkeypatch.setattr(sessions, "activity_event", lambda *a, **k: None)
    (tmp_path / "runs/run1").mkdir()
    done = sessions.stop_orphaned("q1", {"pod": "agent-pod", "name": "q1", "backend": "podman"}, recorded=True)
    assert done == 0 and calls == ["unit", "discard", "servers"], calls
    err = capsys.readouterr().err
    assert "stopped" in err and "full" in err


def test_a_runs_end_frees_its_caches_when_exit_json_does_not_fit(tmp_path, monkeypatch):
    """The end of a run (its supervisor's, and net.forget_ended's of every listing): exit.json not written (a full
    disk) raised before the caches the run made were pruned - the freeing skipped, the history line lost."""
    import json
    starts = load("starts")
    (tmp_path / "run.json").write_text(json.dumps({"name": "q1", "start": "q1", "run": "run1"}))
    pruned, recorded = [], []

    def write_exit(*args):
        raise OSError(errno.ENOSPC, "No space left on device", "/home/alice/.local/state/sandbox-ai/sessions/q1/x")
    monkeypatch.setattr(starts, "write_exit", write_exit)
    monkeypatch.setattr(starts, "prune_at_end", lambda key, run: pruned.append(key))
    monkeypatch.setattr(starts, "record", lambda *a, **k: recorded.append(a[1]) or True)
    monkeypatch.setattr(starts, "history", lambda name: [])
    assert starts.run_event(tmp_path, "exit", 0)
    assert pruned == ["q1"] and recorded == ["exit"]


def test_a_taint_the_supervisor_answered_stays_when_its_mirror_could_not_be_written(tmp_path, monkeypatch):
    """The supervisor taints the run and answers the proxy; its mirror file (taint.json in the run's tmpfs) it could
    not write - a full /run: the write is suppressed. The proxy re-read the old mirror at its next look and dropped the
    taint: the rules for tainted runs stopped holding. Tainted until the mirror itself changes."""
    import json
    import test_proxy as tp
    rt = tp.rt
    mirror = tmp_path / "taint.json"
    mirror.write_text(json.dumps({"tainted": False}))
    server = rt.ProxyServer.__new__(rt.ProxyServer)
    server.taint_file, server.taint_mtime, server.taint_state, server.local_taint = mirror, None, {"tainted": False}, None
    assert server.taint() is None

    class Answer:
        def result(self, timeout):
            return {"taint": {"tainted": True, "since": "2027-01-01T00:00:00Z", "source": {"what": "news.example"}}}

    class Who:
        def request(self, kind, body):
            return Answer()

    class Rules:
        def untrusted_http(self, facts, any_path):
            return {"what": "news.example"}
    server.who = Who()
    monkeypatch.setattr(rt.ProxyServer, "rules", property(lambda self: Rules()))
    server.observe({"host": "news.example"})
    assert server.taint()["tainted"] is True  # (the mirror unchanged: not untainted by the old file)
    assert server.taint()["tainted"] is True
    mirror.unlink()
    assert server.taint()["tainted"] is True  # (none there at all: still tainted)


def hosts_record(tmp_path):
    import json
    run, session = tmp_path / "run", tmp_path / "session"
    run.mkdir()
    session.mkdir()
    (session / "hosts").write_text("127.0.0.1 localhost\n192.0.2.5 old.example\n")
    (run / "names.json").write_text(json.dumps({"old.example": {"addresses": ["192.0.2.5"],
                                                                "lines": [["192.0.2.5", "old.example"]]}}))
    return {"directory": str(run), "session_dir": str(session)}, run, session


def test_a_name_allowed_on_a_full_disk_leaves_hosts_and_its_record_as_they_were(tmp_path, monkeypatch):
    """`net allow` of a name on a full disk: /etc/hosts was rewritten in place (a cut last line pinned a shortened
    name), then names.json was truncated and not written - every name allowed in the run forgotten: none could be
    taken back by name. Now the room is taken first (nothing changed when there is none) and names.json is replaced
    whole, written before the hosts file."""
    net = load("net")
    record, run, session = hosts_record(tmp_path)
    before_hosts, before_names = (session / "hosts").read_bytes(), (run / "names.json").read_bytes()

    def no_room(fd, offset, length):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(net.os, "posix_fallocate", no_room, raising=False)
    try:
        net.update_hosts_locked(record, {"new.example": ["198.51.100.7"]})
    except OSError as exc:
        assert exc.errno == errno.ENOSPC
    else:
        raise AssertionError("a name that does not fit was said added")
    assert (session / "hosts").read_bytes() == before_hosts and (run / "names.json").read_bytes() == before_names
    monkeypatch.undo()

    def full_replace(source, target):
        raise OSError(errno.ENOSPC, "No space left on device", str(target))
    monkeypatch.setattr(net.os, "replace", full_replace)  # (names.json's new content does not fit)
    try:
        net.update_hosts_locked(record, {"new.example": ["198.51.100.7"]})
    except OSError:
        pass
    monkeypatch.undo()
    assert not [path for path in run.iterdir() if path.name.endswith(".tmp")]
    assert (session / "hosts").read_bytes() == before_hosts and (run / "names.json").read_bytes() == before_names
    assert "new.example" in net.update_hosts_locked(record, {"new.example": ["198.51.100.7"]})
    assert net.update_hosts_locked(record, {}, remove=["old.example", "new.example"]) == {}
    assert (session / "hosts").read_text() == "127.0.0.1 localhost\n"


def test_a_kill_switch_whose_record_does_not_fit_still_cuts_the_servers_given_the_internet(tmp_path, monkeypatch,
                                                                                           capsys):
    """`net cut` on a full disk: the sandbox's firewall cut held, but cut.json - the one word the MCP servers given
    the internet (egress all) read - was not written: they kept the internet, and the command said only "could not be
    written". Now what fits is written (the file made, even empty), and a cut.json there that cannot be read is the
    strongest cut: fail closed."""
    import json
    net = load("net")
    egress = load("mcp_session_egress")
    real = net.write_json

    def full(directory, name, value):
        if value is not None and name == net.CUT_FILE:
            raise OSError(errno.ENOSPC, "No space left on device", str(Path(directory) / name))
        return real(directory, name, value)
    monkeypatch.setattr(net, "write_json", full)
    net.write_cut_state(tmp_path, {"cut": "remote", "cuts": {"self": "remote"}})
    assert (tmp_path / net.CUT_FILE).exists()
    assert net.cut_state(tmp_path) is not None
    assert egress.cut_reader(lambda: [tmp_path])() is not None
    (tmp_path / net.CUT_FILE).write_bytes(b"")  # (made, not a byte of it written)
    assert net.cut_state(tmp_path) == "all" and egress.cut_reader(lambda: [tmp_path])() == "all"
    assert "full" in capsys.readouterr().err
    (tmp_path / net.CUT_FILE).write_text(json.dumps({"mode": "remote", "cuts": {}}))
    assert net.cut_state(tmp_path) == "remote"
    (tmp_path / net.CUT_FILE).unlink()
    assert net.cut_state(tmp_path) is None and egress.cut_reader(lambda: [tmp_path])() is None


def test_the_supervisors_cut_record_on_a_full_disk_reads_as_a_cut(tmp_path, monkeypatch):
    """The supervisor's own cut.json (a cut set while the run started, or as its host's supervisor went): its write
    was suppressed on a full disk - no file, the MCP servers given the internet not cut."""
    import test_proxy as tp
    net = load("net")
    rt = tp.rt
    monkeypatch.setattr(Path, "write_bytes", lambda self, data: (_ for _ in ()).throw(
        OSError(errno.ENOSPC, "No space left on device", str(self))))
    rt.write_cut_record(tmp_path, {"mode": "remote", "cuts": {"self": "remote"}})
    monkeypatch.undo()
    assert net.cut_state(tmp_path) in ("remote", "all")
    assert not [path for path in tmp_path.iterdir() if path.name.startswith(".")]


def test_a_cut_kept_for_a_resume_is_set_when_its_lock_file_does_not_fit(tmp_path, monkeypatch):
    """A stop or resume of a paused run thaws it, then sets the kill switch asked for meanwhile (cut.lock, made
    anew): on a full run folder (inodes out, a quota) the lock's creation raised - the stop failed with the agent
    thawed and running, the cut kept for the resume never set."""
    import json
    net = load("net")
    (tmp_path / net.CUT_PENDING).write_text(json.dumps([{"mode": "all", "by": "self"}]))
    (tmp_path / "run.json").write_text(json.dumps({"run": "claude-1"}))
    real_open = net.os.open

    def no_inode(path, flags, *args):
        if str(path).endswith("cut.lock"):
            raise OSError(errno.ENOSPC, "No space left on device", str(path))
        return real_open(path, flags, *args)
    asked = []
    monkeypatch.setattr(net.os, "open", no_inode)
    monkeypatch.setattr(net, "ask", lambda directory, request, **k: asked.append(request) or
                        {"cut": "all", "cuts": {"self": "all"}})
    monkeypatch.setattr(net, "write_cut_state", lambda directory, answer: None)
    done = net.apply_pending_cut(tmp_path)
    assert asked and asked[0]["mode"] == "all" and done[0][1] is None
    assert not (tmp_path / net.CUT_PENDING).exists()


def test_a_revoke_whose_proxy_list_does_not_fit_changes_nothing(tmp_path, monkeypatch):
    """`sandbox-ai net revoke` on a full disk (the proxy's allow.json cannot be written): the firewall no longer
    blocks while the proxy goes on with the old list (the name revoked still allowed there, the revoke an error) - the
    firewall is walked back, the state is as before, the error says so; a kill switch cuts all the same."""
    import json
    rt = load("runtime")
    allow_file = tmp_path / "allow.json"
    network = rt.RuntimeNetwork({}, allow_file, lambda script: None)
    network.change({"op": "allow", "https": ["192.0.2.0/24"]})
    before = (json.loads(allow_file.read_text()), dict(network.loaded), network.state)
    assert "192.0.2.0/24" in json.dumps(before[0])

    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(rt, "write_new", full, raising=False)
    import pytest
    with pytest.raises(OSError):
        network.change({"op": "revoke", "https": ["192.0.2.0/24"]})
    assert network.state == before[2] and dict(network.loaded) == before[1], "the firewall walked back"
    assert json.loads(allow_file.read_text()) == before[0]


def test_what_a_mode_change_opens_is_recorded_before_it_is_opened(tmp_path, monkeypatch):
    """`sandbox-ai mode open` while it runs on a full disk: its `net allow` went through, then mode-live.json
    ("opened": what a later change to a closed mode takes back) did not fit - lost, so the later change closed
    nothing (fail open). Now recorded first; a record that does not fit opens nothing."""
    import json
    from types import SimpleNamespace
    mc = load("mode_cmd")
    record = {"run": "claude-1", "directory": str(tmp_path)}
    calls = []
    net = SimpleNamespace(ask=lambda directory, request: {"mode": {"name": "open"}},
                          main=lambda argv, **k: calls.append(argv) or 0)
    monkeypatch.setattr(mc, "module", lambda name: net if name == "net" else SimpleNamespace(
        rewrite_json=lambda *a, **k: None))
    for name in ("set_wildcards", "write_record", "note_history"):
        monkeypatch.setattr(mc, name, lambda *a, **k: None)
    change = {"_request": {"mode": {"name": "open"}}, "_allow": ["--https", "192.0.2.0/24"], "reset": False,
              "notes": [], "applied": {}}
    real = mc.write_json
    writes = []

    def final_fails(path, value):
        writes.append(value)
        if len(writes) > 1:
            raise OSError(errno.ENOSPC, "No space left on device")
        real(path, value)
    monkeypatch.setattr(mc, "write_json", final_fails)
    mc.apply_live(record, change, print)
    assert calls and calls[0][0] == "allow"
    assert json.loads((tmp_path / mc.LIVE_FILE).read_text())["opened"] == ["--https", "192.0.2.0/24"]
    assert any("could not be recorded" in note for note in change["notes"])
    # A record that does not fit at all: nothing is opened.
    (tmp_path / mc.LIVE_FILE).unlink()
    calls.clear()
    change["notes"] = []
    monkeypatch.setattr(mc, "write_json", lambda path, value: (_ for _ in ()).throw(
        OSError(errno.ENOSPC, "No space left on device")))
    mc.apply_live(record, change, print)
    assert not calls and any("was not opened" in note and "gc --check" in note for note in change["notes"])
