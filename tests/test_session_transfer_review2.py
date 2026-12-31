"""Review 2 of the session copy/move between hosts (2026-12-25): what the second pass over the code found, each with
the test that showed it.

X1  two folders of a session got the same proposed place on the host (…/a/proj and …/b/proj below different roots).
X2  a relayed move (HOST:NAME) thawed the session on its host right after the snapshot: what its agent did until the
    move stopped it - the import and the start at the target, minutes when an image is built - was lost, and
    --delete-source deleted it.
X3  entries of the HOME that could not be read were left out without a word by a copy or move (only the workspace's
    were said).
X4  an archive with two names that differ only by case ended the import on a disk that does not tell them apart
    (macOS): "File exists", after everything was sent.
X5  `session move --config-only --delete-source` took the option and did nothing with it.
X6  a move's source is deleted only after the target verified the state and runs it: a fault at every step.
X7  a move with --delete-source deleted the session's HOME at its host although entries of that HOME had not gone
    along (not readable, a name an import refuses, a name the target's disk does not tell from another: seen live,
    Linux to macOS): the only copy of them went with it.
X8  a target whose secrets are locked was found out after everything was sent and kept there: "imported, but its
    start there failed ... the secrets are locked" (seen live). Looked at before anything is sent: unlocked there
    after its password is typed on a terminal, refused with the host's unlock command without one.
X10 an older sandbox-ai at the target (0.2.86, live) keeps the archive and ignores its links: they were missing there
    without a word.
X11 a relay from a host with an older sandbox-ai (0.2.86, live) ended with "not a tar.gz archive": this review's own
    `export - --json` (for X3) is an option whose answer that version writes into the archive's stream. Asked of the
    source first (its help names --hold: this version's export), for a copy as for a move.
X13 a target that refuses the state while it arrives (no room, live) ends the export on the other host too (its pipe
    closed): the relay said "could not be exported on SOURCE: session paused" and nothing of the target's reason.
X14 a relay ended (SIGTERM) while the session started at the target said "what it made is removed": it was kept
    there and ran on (live) - now said as the copy of this machine's session says it, with where to look.
X12 this review's own thaw of a held session (X2) was `session resume` whatever its state: a relayed move of a
    STOPPED session that failed at the target started it on its host. Thawed only when its host says it is paused."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_session_state import Host, crafted, export, isolated, m, make_session, members, put, st  # noqa: F401
from test_session_state_transfer import StreamHost, _relay_rig

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def tf(st):
    return st.module("transfer_folders")


# --- X1 ---------------------------------------------------------------------------------------------------------------

def test_x1_two_folders_never_get_the_same_place(tmp_path, tf):
    home = tmp_path / "home" / "dash"
    home.mkdir(parents=True)
    answer = tf.place({"homes": ["/home/other"], "folders": [{"path": "/proc/x/a/proj"}, {"path": "/proc/y/a/proj"},
                                                              {"path": "/proc/z/A/Proj"}]}, home=str(home))
    places = [seen["free"] for seen in answer["folders"]]
    assert places[0] == f"{home}/a/proj"
    assert len({place.casefold() for place in places}) == 3, places  # (macOS: A/Proj is a/proj)
    assert places[1] == f"{home}/a/proj-2"


# --- X2 ---------------------------------------------------------------------------------------------------------------

def running(monkeypatch):
    states, calls = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("resume") or states.append("running"))
    return states, calls


def test_x2_an_export_that_holds_leaves_the_session_paused_and_a_marker_that_gives_it_back(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls = running(monkeypatch)
    sink = io.BytesIO()
    result = st.export_state(m, "work", None, stream=sink, keep_paused=True, hold=True)
    assert calls == ["pause"] and result["held"] is True
    markers = [path for path in m.root().glob(".transfer-*") if (path / "owner.json").is_file()]
    assert len(markers) == 1 and json.loads((markers[0] / "owner.json").read_text())["thaw"] == "work"
    # (the process that held it is gone: its relay imports and starts it elsewhere - left alone by the next transfer
    # or import here, copy/move review round 3, R3-2 - until its bound passed: then given back)
    record = json.loads((markers[0] / "owner.json").read_text())
    assert record["hold"] is True and record["until"] > record["at"]
    (markers[0] / "owner.json").write_text(json.dumps({**record, "pid": 2 ** 22 + 7, "start": "0"}))
    st.reap_stale(m)
    assert calls == ["pause"] and list(m.root().glob(".transfer-*"))
    (markers[0] / "owner.json").write_text(json.dumps({**record, "pid": 2 ** 22 + 7, "start": "0", "until": 1}))
    st.reap_stale(m)
    assert calls == ["pause", "resume"] and not list(m.root().glob(".transfer-*"))


def test_x2_export_hold_is_an_option_of_the_command_line(tmp_path, st):
    make_session(tmp_path)
    done = subprocess.run([sys.executable, str(ROOT / "sandbox" / "main.py"), "session", "export", "work", "-",
                           "--hold", "--json"], capture_output=True, timeout=120)
    assert done.returncode == 0, done.stderr.decode()
    said = json.loads(done.stderr.decode().strip().splitlines()[-1])
    assert said["held"] is False and said["snapshot"] == "stopped", "a stopped session is not held"


def hold_rig(tmp_path, st, monkeypatch, resume_status=0, knows=True, state="paused"):
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    real_argv = argv

    def argv_(host, words):
        if words[:2] == ["session", "export"]:
            ran.append((host, list(words)))
            code = ("import sys, json; sys.stdout.buffer.write(open(sys.argv[1], 'rb').read()); "
                    "print(json.dumps({'held': '--hold' in sys.argv, 'snapshot': 'running', 'left_out': []}), "
                    "file=sys.stderr)")
            return [sys.executable, "-c", code, str(tmp_path / "state.tar.gz"), *words]
        return real_argv(host, words)

    def run_(host, words, timeout=120, **kw):
        words = list(words)
        if words == ["session", "export", "--help"]:
            return (0, "usage: ... [--hold]", "") if knows else (255, "", "no route")  # (not answered: as before)
        if words[:2] == ["session", "resume"] and host != "far":
            ran.append((host, words))
            return resume_status, "", "no image" if resume_status else ""
        if words[:2] == ["session", "status"] and host == "far":
            return (0, json.dumps({"state": state}), "") if state else (255, "", "no route")
        return run(host, words, timeout=timeout, **kw)
    return argv_, run_, ran


def test_x2_a_relayed_move_holds_the_session_until_it_is_stopped_there(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    export(st, tmp_path)[1].rename(tmp_path / "state.tar.gz")
    argv, run, ran = hold_rig(tmp_path, st, monkeypatch)
    said = []
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run, out=said.append) == 0
    exported = [words for host, words in ran if words[:2] == ["session", "export"]]
    assert "--hold" in exported[0], "it stays paused there from the snapshot on"
    assert ran[-2:] == [("near", ["session", "resume", "work"]), ("far", ["session", "stop", "work"])]
    # a copy never holds it
    ran.clear()
    assert st.relay(m, "far", "work", "near", argv=argv, run=run, out=said.append, replace=True) == 0
    assert "--hold" not in [words for host, words in ran if words[:2] == ["session", "export"]][0]


def test_x2_a_relayed_move_that_fails_at_the_target_thaws_it_on_its_host(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    export(st, tmp_path)[1].rename(tmp_path / "state.tar.gz")
    argv, run, ran = hold_rig(tmp_path, st, monkeypatch, resume_status=1)
    said = []
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run, out=said.append) == 1
    assert ran[-1] == ("far", ["session", "resume", "work"]), "given back where it is: it runs on"
    assert ("far", ["session", "stop", "work"]) not in ran and ("far", ["session", "delete", "work", "--yes"]) not in ran
    # an older sandbox-ai on the source knows no --hold: as before, nothing to give back
    argv, run, ran = hold_rig(tmp_path, st, monkeypatch, knows=False)
    assert st.relay(m, "far", "work", "near", move=True, replace=True, argv=argv, run=run, out=said.append) == 0
    assert "--hold" not in [words for host, words in ran if words[:2] == ["session", "export"]][0]


# --- X3 ---------------------------------------------------------------------------------------------------------------

def test_x3_what_of_the_home_could_not_be_taken_is_said_by_a_copy(tmp_path, st):
    home, _ = make_session(tmp_path)
    put(home, "notes/ok.txt", "x")
    put(home, "notes/odd\\name.txt", "x")
    os.symlink("/etc/hostname", home / "notes" / "out")
    os.mkfifo(home / "notes" / "pipe")
    put(home, ".cache/pip/x.whl", b"w" * 100)
    put(home, ".claude/.credentials.json", '{"token": "sk-real"}')
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    said = [line for line in lines if "not taken along from its HOME" in line]
    assert len(said) == 1 and "(2)" in said[0] and "notes/odd" in said[0] and "notes/out" in said[0], lines
    assert "pipe" not in said[0] and "credentials" not in said[0] and ".cache" not in said[0], said


def test_x3_a_relay_says_it_too(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    os.symlink("/etc/hostname", home / "out")
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    said = []
    assert st.relay(m, "far", "work", "near", argv=argv, run=run, out=said.append) == 0
    assert any("not taken along from its HOME (1)" in line and "out: a link to /etc/hostname" in line
               for line in said), said


# --- X4 ---------------------------------------------------------------------------------------------------------------

def case_blind(monkeypatch, st):
    """The staging folder's disk does not tell names apart that differ only by case (APFS, HFS+, an exFAT stick): a
    file or folder is made, or found, under the name that is there already."""
    real_open, real_mkdir = os.open, os.mkdir

    def there(name, dir_fd):
        try:
            return next((entry for entry in os.listdir(dir_fd) if entry.casefold() == str(name).casefold()), None)
        except OSError:
            return None

    def open_(path, flags, mode=0o777, *, dir_fd=None):
        if dir_fd is not None:
            found = there(path, dir_fd)
            if found is not None:
                if flags & os.O_EXCL:
                    raise FileExistsError(17, "File exists", str(path))
                path = found
        return real_open(path, flags, mode, dir_fd=dir_fd)

    def mkdir(path, mode=0o777, *, dir_fd=None):
        if dir_fd is not None and there(path, dir_fd) is not None:
            raise FileExistsError(17, "File exists", str(path))
        return real_mkdir(path, mode, dir_fd=dir_fd)
    monkeypatch.setattr(st.os, "open", open_)
    monkeypatch.setattr(st.os, "mkdir", mkdir)


def test_x4_names_that_differ_only_by_case_do_not_end_an_import_on_a_disk_that_is_blind_to_it(tmp_path, st,
                                                                                             monkeypatch):
    place = tmp_path / "dst" / "proj"
    archive = crafted(tmp_path / "case.tar.gz", [
        ("evil", "dir", None, 0o755), ("evil/home", "dir", None, 0o755), ("evil/home/Docs", "dir", None, 0o755),
        ("evil/home/Docs/a.txt", "file", b"first", 0o644), ("evil/home/docs", "dir", None, 0o755),
        ("evil/home/docs/b.txt", "file", b"other folder", 0o644), ("evil/home/README", "file", b"upper", 0o644),
        ("evil/home/readme", "file", b"lower", 0o644), ("evil/home/readme/x", "file", b"below a file", 0o644)],
        start={"agent": "claude", "options": [], "agent_args": [], "cwd": str(tmp_path), "workspace": str(tmp_path)})
    case_blind(monkeypatch, st)
    made = st.import_archive(m, str(archive), "evil", yes=True)
    home = Path(made["home"])
    assert (home / "README").read_bytes() == b"upper", "the first one is kept"
    assert (home / "Docs" / "a.txt").read_bytes() == b"first" and (home / "Docs" / "b.txt").read_bytes() == b"other folder"
    notes = [line for line in made["warnings"] if "differ only by case" in line]
    assert len(notes) == 1 and "home/readme" in notes[0] and "(2)" in notes[0], made["warnings"]


def test_x4_a_real_duplicate_and_a_changed_file_are_refused_as_before(tmp_path, st, monkeypatch):
    twice = crafted(tmp_path / "twice.tar.gz", [("evil/home/a", "file", b"1", 0o644),
                                                ("evil/home/a", "file", b"2", 0o644)])
    with pytest.raises(st.ImportRefused, match="twice"):
        st.import_archive(m, str(twice), "evil", yes=True)
    case_blind(monkeypatch, st)
    # (a file left out for its name is still checked against the manifest: its bytes are read and hashed)
    bad = crafted(tmp_path / "bad.tar.gz", [("evil/home/A", "file", b"1", 0o644), ("evil/home/a", "file", b"2", 0o644)],
                  manifest=False)
    with pytest.raises(st.ImportRefused):
        st.import_archive(m, str(bad), "evil", yes=True)


# --- X5 ---------------------------------------------------------------------------------------------------------------

def test_x5_a_move_of_only_the_configuration_never_takes_delete_source(tmp_path, capsys):
    make_session(tmp_path)
    with pytest.raises(ValueError, match="--config-only copies no state: not with --delete-source"):
        m.cli(["move", "work", "ct1", "--config-only", "--delete-source"])


# --- X6 ---------------------------------------------------------------------------------------------------------------

class FaultHost(StreamHost):
    """A host that fails at one step of a move: the probe, the name, the place, the check, the state, the start."""

    def __init__(self, fail_at):
        super().__init__()
        self.fail_at, self.step = fail_at, []

    def run(self, host, args, timeout=120, input=None):
        args = list(args)
        self.calls.append(args)
        step = ("probe" if args == ["session", "import", "--help"] else "name" if args[:2] == ["session", "status"]
                else "place" if "--place" in args else "resume" if args[:2] == ["session", "resume"] else "other")
        self.step.append(step)
        if step == self.fail_at:
            return 255 if step == "probe" else 1, "", f"failed at {step}"
        if step == "probe":
            return self.probe
        if step == "name":
            return 1, "", "No session named work"
        if step == "place":
            request = json.loads(input)
            return 0, json.dumps({"home": "/home/t", "made": [], "not_made": {}, "folders": [
                {"path": item["path"], "there": item.get("there") or item["path"], "exists": True, "kind": "folder",
                 "empty": False, "problem": None, "candidates": [], "free": None} for item in request["folders"]]}), ""
        return 0, "", ""

    def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
        step = "check" if "--check" in args else "state"
        self.step.append(step)
        if step == self.fail_at:
            self.calls.append(list(args))
            if step == "state":
                writer(io.BytesIO())  # (it was sent: the host refused it, or the connection ended)
            return 1, "", f"failed at {step}: does not match its manifest (size or SHA-256)"
        return super().run_stream(host, args, writer, timeout, idle, on_event)


@pytest.mark.parametrize("fail_at", ["probe", "check", "state", "resume"])
def test_x6_a_move_that_fails_at_any_step_never_stops_or_deletes_the_session_here(tmp_path, st, monkeypatch, fail_at):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "conversation")
    states, calls = running(monkeypatch)
    gone = []
    monkeypatch.setattr(m, "stop", lambda key: gone.append(("stop", key)))
    monkeypatch.setattr(m, "delete", lambda key, yes=False: gone.append(("delete", key)))
    host, lines = FaultHost(fail_at), []
    status = st.transfer(m, "work", "ct1", move=True, delete_source=True, run=host.run, run_stream=host.run_stream,
                         out=lines.append)
    assert status != 0 and gone == [], (fail_at, lines)
    assert states[-1] == "running", "thawed again: it runs on here"
    assert (home / ".claude/projects/-work/conv.jsonl").read_text() == "conversation"
    assert not list(m.root().glob(".transfer-*")), "no marker and no partial archive is left"


def test_x6_only_after_the_state_was_kept_and_runs_there_is_it_stopped_then_deleted(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls = running(monkeypatch)
    order = []
    monkeypatch.setattr(m, "stop", lambda key: order.append("stop here"))
    monkeypatch.setattr(m, "delete", lambda key, yes=False: order.append("delete here"))
    host = FaultHost(None)
    real_run, real_stream = host.run, host.run_stream
    host.run = lambda where, args, **kw: (order.append(" ".join(list(args)[:2])), real_run(where, args, **kw))[1]
    host.run_stream = lambda where, args, writer, **kw: (order.append("check" if "--check" in args else "state"),
                                                          real_stream(where, args, writer, **kw))[1]
    assert st.transfer(m, "work", "ct1", move=True, delete_source=True, run=host.run, run_stream=host.run_stream,
                       out=lambda line: None) == 0
    assert order[-4:] == ["state", "session resume", "stop here", "delete here"], order


@pytest.mark.parametrize("fail_at", ["export", "import", "resume", "stop"])
def test_x6_a_relayed_move_that_fails_at_any_step_never_deletes_it_on_its_host(tmp_path, st, monkeypatch, fail_at):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch, import_status=1 if fail_at == "import" else 0,
                                     export_status=1 if fail_at == "export" else 0)

    def run_(host, words, timeout=120, **kw):
        words = list(words)
        if (fail_at, words[:2]) in (("resume", ["session", "resume"]), ("stop", ["session", "stop"])) and (
                fail_at == "stop" or host == "near"):
            ran.append((host, words))
            return 1, "", f"failed at {fail_at}"
        return run(host, words, timeout=timeout, **kw)
    said = []
    assert st.relay(m, "far", "work", "near", move=True, delete_source=True, argv=argv, run=run_,
                    out=said.append) == 1, said
    assert ("far", ["session", "delete", "work", "--yes"]) not in ran, ran
    if fail_at != "stop":
        assert ("far", ["session", "stop", "work"]) not in ran


# --- X7 ---------------------------------------------------------------------------------------------------------------

def test_x7_a_move_does_not_delete_a_home_whose_entries_did_not_go_along(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, "notes/odd\\name.txt", "the only copy")
    states, calls = running(monkeypatch)
    gone = []
    monkeypatch.setattr(m, "stop", lambda key: gone.append("stop"))
    monkeypatch.setattr(m, "delete", lambda key, yes=False: gone.append("delete"))
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: False)
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", move=True, delete_source=True, run=host.run, run_stream=host.run_stream,
                       out=lines.append) == 0
    assert gone == ["stop"], "it runs there and is stopped here - its HOME stays"
    kept = [line for line in lines if "not deleted" in line]
    assert len(kept) == 1 and "1 entry of its HOME did not go along" in kept[0], lines
    assert "sandbox-ai session delete work" in kept[0]


def test_x7_on_a_terminal_the_delete_is_asked_with_what_stays_behind(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, "notes/odd\\name.txt", "the only copy")
    running(monkeypatch)
    gone, asked = [], []
    monkeypatch.setattr(m, "stop", lambda key: gone.append("stop"))
    monkeypatch.setattr(m, "delete", lambda key, yes=False: gone.append("delete"))
    for answer, expected in (("n", ["stop"]), ("y", ["stop", "delete"])):
        gone.clear()
        host = StreamHost()
        assert st.transfer(m, "work", "ct1", move=True, delete_source=True, run=host.run,
                           run_stream=host.run_stream, out=lambda line: None,
                           source_ask=lambda question: asked.append(question) or answer) == 0
        assert gone == expected, (answer, gone)
    assert "1 entry of its HOME did not go along" in asked[0] and "[y/N]" in asked[0], asked


def test_x7_a_home_that_went_along_whole_is_deleted_as_asked(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, ".claude/.credentials.json", '{"token": "sk-fake"}')  # (a login: never sent, said on its own)
    put(home, ".cache/pip/x.whl", b"w" * 100)
    running(monkeypatch)
    gone = []
    monkeypatch.setattr(m, "stop", lambda key: gone.append("stop"))
    monkeypatch.setattr(m, "delete", lambda key, yes=False: gone.append("delete"))
    host = StreamHost()
    assert st.transfer(m, "work", "ct1", move=True, delete_source=True, run=host.run, run_stream=host.run_stream,
                       out=lambda line: None) == 0
    assert gone == ["stop", "delete"]


def test_x7_a_relayed_move_keeps_it_too_and_counts_what_the_targets_disk_left_out(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    real = st.answered
    monkeypatch.setattr(st, "answered", lambda stdout: {**real(stdout), "same_name": ["home/notes/readme.md",
                                                                                      "workspace/case.txt"]})
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: False)
    said = []
    assert st.relay(m, "far", "work", "near", move=True, delete_source=True, argv=argv, run=run,
                    out=said.append) == 0, said
    assert ("far", ["session", "stop", "work"]) in ran and ("far", ["session", "delete", "work", "--yes"]) not in ran
    assert any("not deleted" in line and "1 entry of its HOME did not go along" in line for line in said), said


def test_x7_the_import_names_what_this_disk_left_out_for_the_machine_that_sent_it(st):
    assert st.answered(json.dumps({"asked": [], "warnings": ["w"], "same_name": ["home/a", 7, "workspace/b"]})) == {
        "asked": [], "warnings": ["w"], "same_name": ["home/a", "workspace/b"], "not_carried": [],
        "carried": []}
    assert st.answered("[]")["same_name"] == []


# --- X8 ---------------------------------------------------------------------------------------------------------------

class LockHost:
    """A host whose secret store is locked until `secrets unlock` ran on it."""

    def __init__(self, locked=True, unlocks=True):
        self.locked, self.unlocks, self.ran, self.called = locked, unlocks, [], []

    def run(self, host, args, timeout=120, input=None):
        self.ran.append((host, list(args)))
        if list(args) == ["secrets", "status", "--json"]:
            return 0, json.dumps({"backend": "file", "password": True, "locked": self.locked}), ""
        if list(args) == ["secrets", "list"]:
            return 0, "NAME  STORE\nAPI_KEY  file\n", ""
        return 0, "[]", ""

    def call(self, argv):
        self.called.append(argv)
        if self.unlocks:
            self.locked = False
        return 0


def test_x8_a_locked_store_at_the_target_is_unlocked_there_before_anything_is_sent(st, monkeypatch):
    parts = st.module("transfer_parts")
    monkeypatch.setattr(m.hosts(), "argv", lambda host, args, tty=False: ["ssh", *(["-t"] if tty else []), host,
                                                                          "sandbox-ai", *args])
    options = ["--secret-env", "TOKEN=API_KEY"]
    host, said = LockHost(), []
    assert parts.store_open(m, "ct1", options, host.run, said.append, "move", terminal=True, call=host.call) is True
    assert len(host.called) == 1 and host.called[0][-2:] == ["secrets", "unlock"], host.called
    assert "ct1" in " ".join(host.called[0]) and "API_KEY" in said[0] and "typed here, into ct1" in said[0], said
    # the password was wrong or the question left: nothing is sent, the host's own command is named
    host, said = LockHost(unlocks=False), []
    assert parts.store_open(m, "ct1", options, host.run, said.append, "move", terminal=True, call=host.call) is False
    assert "sandbox-ai hosts run ct1 -- secrets unlock" in said[-1] and "nothing was sent" in said[-1], said


def test_x8_without_a_terminal_it_is_refused_with_the_hosts_unlock_and_an_open_store_asks_nothing(st):
    parts = st.module("transfer_parts")
    host, said = LockHost(), []
    assert parts.store_open(m, "ct1", ["--secret-env", "TOKEN=API_KEY"], host.run, said.append, "copy",
                            terminal=False, call=host.call) is False
    assert host.called == [] and len(said) == 1, said
    assert "the secrets on ct1 are locked" in said[0] and "sandbox-ai hosts run ct1 -- secrets unlock" in said[0]
    for locked, options in ((False, ["--secret-env", "TOKEN=API_KEY"]), (True, ["--memory", "2g"]), (None, [])):
        host, said = LockHost(locked=locked), []
        assert parts.store_open(m, "ct1", options, host.run, said.append, "copy", terminal=True,
                                call=host.call) is True and host.called == [] and said == []

    def unreadable(host, args, timeout=120, input=None):
        return 255, "", "ssh: no route"
    assert parts.store_open(m, "ct1", ["--secret-env", "TOKEN=API_KEY"], unreadable, said.append, "copy",
                            terminal=False) is True, "not answered: the check there has the last word"


def test_x8_a_move_to_a_host_with_locked_secrets_sends_nothing_and_stops_nothing(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path, options=["--secret-env", "TOKEN=API_KEY"])
    states, calls = running(monkeypatch)
    gone = []
    monkeypatch.setattr(m, "stop", lambda key: gone.append("stop"))
    monkeypatch.setattr(m, "secrets_lacking", lambda *args, **kwargs: [])
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: False)
    host, lines = StreamHost(), []
    real = host.run

    def run(where, args, timeout=120, **kw):
        if list(args) == ["secrets", "status", "--json"]:
            host.calls.append(list(args))
            return 0, json.dumps({"locked": True}), ""
        return real(where, args, timeout=timeout, **kw)
    assert st.transfer(m, "work", "ct1", move=True, run=run, run_stream=host.run_stream, out=lines.append) == 1
    assert any("the secrets on ct1 are locked" in line for line in lines), lines
    assert gone == [] and states[-1] == "running" and calls == [], "never paused: nothing was sent"
    assert not [call for call in host.calls if "import" in call and "--place" not in call and "--help" not in call]


# --- X10 --------------------------------------------------------------------------------------------------------------

def test_x10_links_an_older_host_did_not_make_are_said_with_what_updates_it(st):
    exported = {"parts": {"links": {"count": 2}}}
    lines = st.links_unmade(exported, json.dumps({"imported": True, "warnings": []}), "ct1", "copy")
    assert len(lines) == 1 and "2 links" in lines[0] and "were not made on ct1" in lines[0], lines
    assert "sandbox-ai hosts update ct1" in lines[0]
    assert st.links_unmade(exported, json.dumps({"links": {"made": 2, "left": []}}), "ct1", "copy") == []
    assert st.links_unmade({"parts": {}}, "{}", "ct1", "copy") == [] and st.links_unmade(None, "", "ct1", "copy") == []
    assert st.links_unmade({"parts": {"links": {"count": "x"}}}, "[]", "ct1", "copy") == []
    assert "1 link " in st.links_unmade({"parts": {"links": {"count": 1}}}, "not json", "ct1", "move")[0]


def test_x10_a_copy_to_an_older_host_says_it(tmp_path, st, monkeypatch):
    home, workspace = make_session(tmp_path)
    put(home, "notes/a.txt", "x")
    os.symlink("a.txt", home / "notes" / "b")
    host, lines = StreamHost(), []          # (its import answers without "links": an older sandbox-ai)
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert any("1 link " in line and "were not made on ct1" in line for line in lines), lines


def test_x10_a_relay_to_an_older_host_says_it(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, "a.txt", "x")
    os.symlink("a.txt", home / "b")
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    said = []
    assert st.relay(m, "far", "work", "near", argv=argv, run=run, out=said.append) == 0
    assert any("1 link " in line and "were not made on near" in line for line in said), said


# --- X11 --------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("move", [False, True])
@pytest.mark.parametrize("knows", [False, True])
def test_x11_an_older_source_is_asked_for_its_archive_with_the_words_it_knows(tmp_path, st, monkeypatch, move, knows):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    exported = []

    def argv_(host, words):
        if words[:2] == ["session", "export"]:
            exported.append(list(words))
            words = [word for word in words if word not in ("--hold",)]  # (this test's source is this version)
        return argv(host, words)

    def run_(host, words, timeout=120, **kw):
        if list(words) == ["session", "export", "--help"]:
            return 0, "Usage: sandbox-ai session export NAME OUT" + (" [--hold] [--json]" if knows else " [--json]"), ""
        return run(host, words, timeout=timeout, **kw)
    said = []
    status = st.relay(m, "far", "work", "near", move=move, argv=argv_, run=run_, out=said.append)
    if not knows:
        # (0.2.86 and older have no `export -` at all: it wrote a file named "-" into the HOME there; live)
        assert status == 1 and exported == [] and ran == [], (said, ran)
        assert "the sandbox-ai on far is older and cannot send a session's state" in said[0], said
        assert "sandbox-ai hosts update far" in said[0] and "nothing was sent" in said[0]
        return
    assert status == 0 and "--json" in exported[0] and ("--hold" in exported[0]) is move, exported


def test_x11_a_source_that_does_not_answer_its_help_is_asked_as_before(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    exported = []

    def argv_(host, words):
        if words[:2] == ["session", "export"]:
            exported.append(list(words))
        return argv(host, words)

    def run_(host, words, timeout=120, **kw):
        if list(words) == ["session", "export", "--help"]:
            return 255, "", "ssh: connection timed out"
        return run(host, words, timeout=timeout, **kw)
    assert st.relay(m, "far", "work", "near", move=True, argv=argv_, run=run_, out=lambda line: None) == 0
    assert "--json" not in exported[0] and "--hold" not in exported[0], exported


# --- X12 --------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("state, resumed", [("paused", True), ("stopped", False), ("running", False), (None, False)])
def test_x12_a_failed_relayed_move_thaws_only_a_session_that_is_paused(tmp_path, st, monkeypatch, state, resumed):
    make_session(tmp_path)
    export(st, tmp_path)[1].rename(tmp_path / "state.tar.gz")
    argv, run, ran = hold_rig(tmp_path, st, monkeypatch, resume_status=1, state=state)
    said = []
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run, out=said.append) == 1
    assert (("far", ["session", "resume", "work"]) in ran) is resumed, ran
    assert any("may still be paused on far" in line for line in said) is (state is None), said


def test_x12_a_stopped_session_whose_relayed_move_fails_stays_stopped(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch, import_status=1)
    said = []
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run, out=said.append) == 1
    assert ("far", ["session", "resume", "work"]) not in ran, "it was not paused by the export: nothing to thaw"
    assert not any("may still be paused" in line for line in said), said


# --- X13 --------------------------------------------------------------------------------------------------------------

def both_fail(tmp_path, st, monkeypatch, sender_says, receiver_says):
    hosts = m.hosts()
    monkeypatch.setattr(hosts, "load", lambda path=None: {"far": {"ssh": "u@far"}, "near": {"ssh": "u@near"}})

    def argv(host, words):
        said = sender_says if words[:2] == ["session", "export"] else receiver_says
        return [sys.executable, "-c", f"import sys; print({said!r}, file=sys.stderr); sys.exit(1)"]

    def run(host, words, timeout=120, **kw):
        return 0, "", ""
    lines = []
    assert st.relay(m, "far", "work", "near", argv=argv, run=run, out=lines.append) == 1
    return lines


def test_x13_the_target_that_refused_is_the_one_that_is_said(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    lines = both_fail(tmp_path, st, monkeypatch, "agent-sandbox: session work paused\nBrokenPipeError: [Errno 32]",
                      "sandbox-ai session: the sessions folder needs 30.0 MiB, 3.0 MiB is free: its state does not fit")
    assert "cannot be imported on near" in lines[0] and "does not fit" in lines[1], lines
    assert not any("could not be exported" in line for line in lines), lines


def test_x13_an_export_that_failed_is_still_the_one_that_is_said(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    for receiver in ("sandbox-ai session: not a tar.gz archive (not a gzip file)", ""):
        lines = both_fail(tmp_path, st, monkeypatch, "sandbox-ai session: No session named work", receiver)
        assert "could not be exported on far" in lines[0] and "No session named work" in lines[1], lines


# --- X14 --------------------------------------------------------------------------------------------------------------

def test_x14_a_relay_ended_while_it_starts_there_says_that_it_was_kept_there(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    guard = st.module("transfer_guard")

    def run_(host, words, timeout=120, **kw):
        if list(words)[:2] == ["session", "resume"] and host == "near":
            raise guard.Interrupted("ended by SIGTERM")
        return run(host, words, timeout=timeout, **kw)
    said = []
    with pytest.raises(guard.Interrupted):
        st.relay(m, "far", "work", "near", move=True, delete_source=True, argv=argv, run=run_, out=said.append)
    assert any("work was imported on near as work" in line and "hosts run near -- list --all" in line
               and "work stays on far as it was" in line for line in said), said
    assert ("far", ["session", "stop", "work"]) not in ran and ("far", ["session", "delete", "work", "--yes"]) not in ran
