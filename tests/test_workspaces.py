"""sandbox-ai workspace: a host directory added to a running sandbox, and taken back (the namespace work is faked
here; the live tests run it for real)."""
import ctypes
import errno
import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from launcher_source import launcher_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_workspaces_tests", ROOT / "sandbox/workspaces.py")
w = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(w)
L = w.module("agent_sandbox")
REAL_SCOPE = L.check_workspace_scope  # (the fixture `run` stands in for it)


class FakeLibc:
    """Records the calls; FAIL_MOVE: the move_mount that fails (1 = the first); BUSY: a strict unmount fails with
    EBUSY (something still holds the tree)."""

    def __init__(self, fail_move=None, setattr_errno=None, busy=False):
        self.calls, self.next_fd, self.moves = [], 900, 0
        self.fail_move, self.setattr_errno, self.busy = fail_move, setattr_errno, busy

    def setns(self, fd, kind):
        self.calls.append(("setns", kind))
        return 0

    def unshare(self, kind):
        self.calls.append(("unshare", kind))
        return 0

    def syscall(self, number, *args):
        self.calls.append(("syscall", number))
        if number == w.SYS_OPEN_TREE:
            self.next_fd += 1
            return os.open("/", os.O_PATH)  # a real descriptor: clone() may close it
        if number == w.SYS_MOUNT_SETATTR and self.setattr_errno:
            ctypes.set_errno(self.setattr_errno)
            return -1
        if number == w.SYS_MOVE_MOUNT:
            self.moves += 1
            if self.moves == self.fail_move:
                ctypes.set_errno(errno.EPERM)
                return -1
        return 0

    def umount2(self, path, flags):
        self.calls.append(("umount2", path, flags))
        if self.busy and not flags & w.MNT_DETACH:
            ctypes.set_errno(errno.EBUSY)
            return -1
        return 0


@pytest.fixture
def space(tmp_path, monkeypatch):
    """A fake /proc with a supervisor and the agent's Firejail namespace, a /workspaces of the sandbox (shared by
    both namespaces, as the tmpfs is) and a host directory to add."""
    proc = tmp_path / "proc"
    for pid in (100, 101):
        (proc / str(pid) / "ns").mkdir(parents=True)
        for kind in ("user", "mnt"):
            (proc / str(pid) / "ns" / kind).write_text("")  # os.open needs files where /proc has links
    mounts = tmp_path / "sandbox-workspaces"
    mounts.mkdir()
    monkeypatch.setattr(w, "WORKSPACES_DIR", str(mounts))
    source = tmp_path / "project"
    source.mkdir()
    info = source.stat()
    return proc, mounts, source, [info.st_dev, info.st_ino]


def kinds(calls):
    return [call[0] if call[0] != "syscall" else call[1] for call in calls]


def test_the_helper_clones_the_checked_directory_once_per_namespace_and_mounts_it(space):
    proc, mounts, source, identity = space
    c = FakeLibc()
    w.helper("add", 100, "project", [100, 101], str(source), identity, "ro", proc, c)
    assert kinds(c.calls) == ["setns", "unshare", w.SYS_OPEN_TREE, w.SYS_MOUNT_SETATTR, w.SYS_OPEN_TREE,
                              w.SYS_MOUNT_SETATTR, "setns", w.SYS_MOVE_MOUNT, "setns", w.SYS_MOVE_MOUNT]
    assert c.calls[0] == ("setns", w.CLONE_NEWUSER) and c.calls[1] == ("unshare", w.CLONE_NEWNS)
    assert (mounts / "project").is_dir()


def test_a_directory_swapped_after_the_check_is_not_mounted(space, tmp_path):
    proc, mounts, source, identity = space
    source.rename(tmp_path / "moved")
    source.mkdir()  # another directory under the checked name
    c = FakeLibc()
    with pytest.raises(OSError, match="changed after it was checked"):
        w.helper("add", 100, "project", [100], str(source), identity, "rw", proc, c)
    assert w.SYS_MOVE_MOUNT not in kinds(c.calls)
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "moved")
    with pytest.raises(OSError):
        w.helper("add", 100, "project", [100], str(link), identity, "rw", proc, FakeLibc())  # no link followed


def test_without_mount_setattr_nothing_is_added(space):
    """Without mount_setattr (Linux < 5.12) a clone keeps set-user-ID programs and device files: no add at all,
    writable or not, and the way on is said (a restart with the workspace)."""
    proc, mounts, source, identity = space
    for mode in ("ro", "rw"):
        c = FakeLibc(setattr_errno=errno.ENOSYS)
        with pytest.raises(OSError, match=r"5\.12.*resume NAME --restart --workspace DIR"):
            w.helper("add", 100, "project", [100], str(source), identity, mode, proc, c)
        assert w.SYS_MOVE_MOUNT not in kinds(c.calls) and not (mounts / "project").exists()
    with pytest.raises(OSError, match="nosuid"):
        w.helper("add", 100, "project", [100], str(source), identity, "rw", proc, FakeLibc(setattr_errno=errno.EPERM))


def test_an_add_failing_in_one_namespace_is_undone_in_the_others(space):
    proc, mounts, source, identity = space
    c = FakeLibc(fail_move=2)
    with pytest.raises(OSError, match="Operation not permitted"):
        w.helper("add", 100, "project", [100, 101], str(source), identity, "rw", proc, c)
    # Back into the first namespace to take it out again (nothing really mounted here: only the mount point goes).
    assert kinds(c.calls)[-1] == "setns" and not (mounts / "project").exists()


def test_a_mount_point_made_a_link_by_the_agent_is_refused(space, tmp_path):
    proc, mounts, source, identity = space
    (mounts / "project").symlink_to(tmp_path)
    c = FakeLibc()
    with pytest.raises(OSError, match="no directory in the sandbox"):
        w.helper("add", 100, "project", [100], str(source), identity, "rw", proc, c)
    assert w.SYS_MOVE_MOUNT not in kinds(c.calls)


def test_a_sandbox_without_its_workspaces_tmpfs_says_how_to_go_on(space, monkeypatch, tmp_path):
    proc, _, source, identity = space
    monkeypatch.setattr(w, "WORKSPACES_DIR", str(tmp_path / "none"))
    with pytest.raises(OSError, match="restart it with the workspace"):
        w.helper("add", 100, "project", [100], str(source), identity, "rw", proc, FakeLibc())


def test_remove_unmounts_only_what_is_mounted(space):
    proc, mounts, _, _ = space
    (mounts / "project").mkdir()
    c = FakeLibc()
    w.helper("remove", 100, "project", [100, 101], proc=proc, c=c)
    # Nothing is mounted at the fake mount point (same device as /workspaces): no unmount, the directory goes.
    assert "umount2" not in kinds(c.calls) and not (mounts / "project").exists()


# --- the checks and the registry -----------------------------------------------------------------------------


@pytest.fixture
def run(tmp_path, monkeypatch):
    home = tmp_path / "sandbox-home"
    run_dir, logs, session = tmp_path / "run", tmp_path / "logs", tmp_path / "session"
    for directory in (home, run_dir, logs, session):
        directory.mkdir()
    start = tmp_path / "start"
    start.mkdir()
    store = tmp_path / "kits"
    record = {"run": "mine", "backend": "podman", "directory": str(run_dir), "log_dir": str(logs),
              "session_dir": str(session), "workspace": str(start),
              "workspace_checks": {"workspaces": [{"host": str(start), "sandbox": "/work", "mode": "rw"},
                                                  {"host": str(tmp_path / "other" / "lib"),
                                                   "sandbox": "/workspaces/lib", "mode": "rw"}],
                                   "read_only": False, "trees": [str(home)],
                                   "held": [[str(tmp_path / "config" / "rules.json"), "Your rules (XDG_CONFIG_HOME)"]],
                                   "private": [[str(logs), "--log-dir"]],
                                   "stores": [[str(store), "the kits directory"]]}}
    monkeypatch.setattr(L, "load_policy", lambda path=None: {})
    monkeypatch.setattr(L, "check_workspace_scope", lambda path, *a, **k: None)
    monkeypatch.setattr(L, "exposed_before", lambda: [])
    # What an add says beside its result (kept, hidden, the push check, a risk you chose) is a note of what worked,
    # said in debug mode only (test_quiet_on_success.py has it without): said here, to be checked.
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")
    return record, tmp_path


def make(path):
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def test_a_workspace_gets_the_checks_of_a_start(run, monkeypatch):
    record, tmp = run
    judged = lambda value, ro=False: w.judged(record, Path(value).resolve(), ro)  # noqa: E731
    assert judged(make(tmp / "fresh")) == "rw" and judged(make(tmp / "fresh"), True) == "ro"
    with pytest.raises(ValueError, match="must not overlap"):
        judged(make(tmp / "start" / "sub"))
    with pytest.raises(ValueError, match="must not overlap"):
        judged(make(tmp / "other"))  # holds the start's /workspaces/lib
    with pytest.raises(ValueError, match="HOME of the run"):
        judged(make(tmp / "sandbox-home" / "x"))
    # You decide: what the launcher reads, the run's own folders and the stores are given, each with its risk said.
    for folder, words in ((tmp / "config", "Your rules"), (tmp / "logs" / "inner", "--log-dir"),
                          (tmp / "kits" / "mine", "kits directory")):
        said = []
        assert w.judged(record, Path(make(folder)).resolve(), warn=said.append) == "rw"
        assert said and words in said[0] and "read-only" in said[0], said
    with pytest.raises(ValueError, match="administrator's policy"):
        monkeypatch.setattr(L, "load_policy", lambda path=None: {"forbid": ["--workspace"]})
        judged(make(tmp / "fresh"))
    monkeypatch.setattr(L, "load_policy", lambda path=None: {})
    record["workspace_checks"]["read_only"] = True  # --workspace-ro, or the mode high
    assert judged(make(tmp / "fresh")) == "ro"
    with pytest.raises(ValueError, match="0.1.75 or older"):
        w.judged({"run": "old"}, tmp / "fresh")


def test_the_scope_checks_of_a_start_hold(run, monkeypatch):
    """The start's scope checks are said for a live add as well: what they say goes to the add's WARN."""
    record, tmp = run
    calls, said = [], []
    monkeypatch.setattr(L, "check_workspace_scope", lambda path, *a, warn=None, **k: calls.append(path) or warn(
        "Workspace X is your HOME directory: the agent can change your shell start files"))
    assert w.judged(record, Path(make(tmp / "fresh")), warn=said.append) == "rw"
    assert calls == [Path(make(tmp / "fresh"))] and "HOME directory" in said[0]


def test_a_planted_link_or_odd_path_is_refused_before_anything_is_opened(run, monkeypatch):
    _, tmp = run
    (tmp / "start" / "planted").symlink_to(make(tmp / "secret"))
    monkeypatch.setattr(L, "exposed_before", lambda: [tmp / "start"])
    with pytest.raises(ValueError, match="planted"):
        w.opened(str(tmp / "start" / "planted"))
    with pytest.raises(ValueError, match="commas"):
        w.opened(make(tmp / "a,b"))
    with pytest.raises(ValueError, match="no such directory"):
        w.opened(str(tmp / "missing"))
    (tmp / "file").write_text("")
    fd, real, identity, kind = w.opened(str(tmp / "file"))  # a regular file is taken (workspace add FILE)
    os.close(fd)
    assert kind == "file" and real == tmp / "file"
    os.mkfifo(tmp / "fifo")
    with pytest.raises(ValueError, match="a FIFO; only a directory or a regular file"):
        w.opened(str(tmp / "fifo"))  # O_PATH: never opened for reading, so this does not wait for a writer
    fd, real, identity, kind = w.opened(str(tmp / "start" / ".." / "secret"))
    os.close(fd)
    assert kind == "dir" and real == tmp / "secret" and identity == [real.stat().st_dev, real.stat().st_ino]


@pytest.fixture(autouse=True)
def no_supervisor(monkeypatch):
    """No run answers on a control socket here: the file log is asked through watch_file_log."""
    monkeypatch.setattr(w, "watch_file_log", lambda record, path, out=print: False)
    monkeypatch.setattr(w, "copies", lambda found, path, proc=None, group=None: [])  # no real /proc behind the fake processes


def fake_found(record):
    return {"pids": [100, 101], "mntns": {"a": 100, "b": 101}, "user": 100, "cgroup": "/x"}


def test_add_list_remove(run):
    record, tmp = run
    calls, lines, remembered = [], [], []
    runner = lambda op, found, name, *rest, **kw: calls.append((op, name, *rest)) or (0, "")  # noqa: E731
    path = make(tmp / "elsewhere" / "lib")
    sandbox = w.add(record, path, out=lines.append, runner=runner, finder=fake_found, remember=remembered.extend)
    # /workspaces/lib is the start's: the next name, as a restart would give it.
    assert sandbox == "/workspaces/lib-2" and calls[0][:4] == ("add", "lib-2", path, [os.stat(path).st_dev,
                                                                                     os.stat(path).st_ino])
    assert calls[0][4] == "rw" and remembered == [Path(path)]
    entries = w.listing(record)
    assert [(e["sandbox"], e["source"]) for e in entries] == [("/work", "start"), ("/workspaces/lib", "start"),
                                                              ("/workspaces/lib-2", "added")]
    assert "lib-2" in "\n".join(w.list_lines(record, entries))
    with pytest.raises(ValueError, match="must not overlap"):
        w.add(record, path, runner=runner, finder=fake_found, remember=remembered.extend)
    with pytest.raises(ValueError, match="workspace of the start"):
        w.remove(record, "/work", runner=runner, finder=fake_found, using=lambda found, p: [])
    with pytest.raises(ValueError, match="in use in the sandbox: 101 bash"):
        w.remove(record, "lib-2", runner=runner, finder=fake_found, using=lambda found, p: [(101, "bash", "cwd")])
    w.remove(record, path, out=lines.append, runner=runner, finder=fake_found, using=lambda found, p: [])
    assert calls[-1] == ("remove", "lib-2") and w.added_workspaces(record) == []
    with pytest.raises(ValueError, match="not added during this run"):
        w.remove(record, "lib-2", runner=runner, finder=fake_found)
    log = [json.loads(line) for line in (tmp / "logs" / "workspaces.jsonl").read_text().splitlines()]
    assert [entry["event"] for entry in log] == ["add", "remove"] and log[0]["sandbox"] == "/workspaces/lib-2"


def test_the_push_check_takes_an_added_workspace_with_its_projects_rules(run):
    record, tmp = run
    push_dir, rules_dir = tmp / "proxy", tmp / "rules"
    push_dir.mkdir()
    rules_dir.mkdir()
    privacy = w.module("privacy")
    derived = privacy.Rules()
    derived.patterns.append(privacy.Pattern("derived-name", __import__("re").compile("ada-lovelace"), privacy.BLOCK,
                                            "your account name"))
    (push_dir / "push.json").write_text(json.dumps({"mode": "public", "workspaces": [],
                                                    "derived": privacy.rules_document(derived)}))
    (rules_dir / "lib.rules.json").write_text(json.dumps({"pattern": [{"id": "codename", "regex": "project-x",
                                                                        "severity": "block", "reason": "codename"}]}))
    record["push_check"] = {"dir": str(push_dir), "rules_dir": str(rules_dir)}
    runner = lambda op, found, name, *rest, **kw: (0, "")  # noqa: E731
    lines = []
    path = make(tmp / "elsewhere" / "lib")
    w.add(record, path, out=lines.append, runner=runner, finder=fake_found, remember=lambda trees: None)
    assert "the push check takes its commits" in lines[-1]
    added = json.loads((push_dir / privacy.ADDED_PUSH).read_text())["workspaces"]
    assert [e["path"] for e in added] == ["/workspaces/lib-2"]
    ids = {pattern["id"] for pattern in added[0]["rules"]["pattern"]}
    assert {"derived-name", "codename"} <= ids, "the run's derived rules and the project's own"
    assert oct((push_dir / privacy.ADDED_PUSH).stat().st_mode & 0o777) == "0o600"
    assert [e["path"] for e in privacy.added_workspaces(str(push_dir / "push.json"))] == ["/workspaces/lib-2"]
    w.remove(record, path, out=lines.append, runner=runner, finder=fake_found, using=lambda found, p: [])
    assert json.loads((push_dir / privacy.ADDED_PUSH).read_text())["workspaces"] == []
    # Without a push.json to read the derived rules from, the add says to push from the host.
    (push_dir / "push.json").unlink()
    w.add(record, path, out=lines.append, runner=runner, finder=fake_found, remember=lambda trees: None)
    assert "push them from the host" in lines[-1]


def test_the_after_run_check_covers_the_writable_workspaces_added_during_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "runs_dir", lambda: tmp_path)
    (tmp_path / "r1").mkdir()
    (tmp_path / "r1" / "workspaces.json").write_text(json.dumps({"workspaces": [
        {"host": "/home/me/docs", "sandbox": "/workspaces/docs", "mode": "rw", "state": "removed"},
        {"host": "/home/me/ref", "sandbox": "/workspaces/ref", "mode": "ro", "state": "attached"},
        {"host": "relative", "sandbox": "/workspaces/x", "mode": "rw", "state": "attached"}]}))
    a = type("A", (), {"run_id": "r1"})()
    assert L.added_workspaces_of_run(a) == [Path("/home/me/docs")]
    assert L.added_workspaces_of_run(type("A", (), {"run_id": "gone"})()) == []


def test_force_removes_a_busy_workspace_and_says_what_stays_open(run):
    record, tmp = run
    runner = lambda op, found, name, *rest, **kw: (0, "")  # noqa: E731
    w.add(record, make(tmp / "fresh"), out=lambda line: None, runner=runner, finder=fake_found,
          remember=lambda trees: None)
    lines = []
    w.remove(record, "/workspaces/fresh", force=True, out=lines.append, runner=runner, finder=fake_found,
             using=lambda found, p: [(101, "python3", "an open file")])
    assert "stays usable, also for writing" in lines[0] and "101" in lines[0]
    log = [json.loads(line) for line in (tmp / "logs" / "workspaces.jsonl").read_text().splitlines()]
    assert log[-1]["forced"] is True and log[-1]["open"] == [101]


def test_a_failed_mount_records_nothing_and_a_read_only_one_is_not_remembered(run):
    record, tmp = run
    with pytest.raises(ValueError, match="Operation not permitted"):
        w.add(record, make(tmp / "fresh"), runner=lambda *a, **kw: (1, "Operation not permitted"), finder=fake_found,
              remember=lambda trees: None)
    assert w.added_workspaces(record) == []
    remembered = []
    w.add(record, make(tmp / "fresh"), read_only=True, out=lambda line: None, runner=lambda *a, **kw: (0, ""),
          finder=fake_found, remember=remembered.extend)
    assert remembered == [] and w.added_workspaces(record)[0]["mode"] == "ro"
    with pytest.raises(ValueError, match="has it ended"):
        w.add(record, make(tmp / "third"), runner=lambda *a, **kw: (0, ""), finder=lambda r: None,
              remember=lambda trees: None)


def test_users_are_found_through_their_cwd_files_and_mappings(tmp_path):
    proc = tmp_path / "proc"
    for pid, command in ((100, "python3"), (101, "bash"), (102, "vim")):
        (proc / str(pid) / "fd").mkdir(parents=True)
        (proc / str(pid) / "comm").write_text(command + "\n")
        (proc / str(pid) / "root").symlink_to("/")
    (proc / "100" / "cwd").symlink_to("/work")
    (proc / "100" / "maps").write_text("7f0-7f1 r-xp 00000000 00:2a 12 /workspaces/lib/x.so\n")
    (proc / "101" / "cwd").symlink_to("/workspaces/lib/src")
    (proc / "102" / "cwd").symlink_to("/work")
    (proc / "102" / "fd" / "3").symlink_to("/workspaces/library/notes.txt")  # another workspace
    found = {"pids": [100, 101, 102]}
    assert w.users(found, "/workspaces/lib", proc) == [(100, "python3", "a mapped file"), (101, "bash", "cwd")]


def test_a_session_keeps_what_was_added_for_its_next_start(run, monkeypatch):
    record, tmp = run
    saved = {"options": ["--workspace", str(tmp / "start")], "agent": "claude", "cwd": str(tmp)}
    sessions = w.module("sessions")
    monkeypatch.setattr(w, "session_of", lambda r: "s1")
    monkeypatch.setattr(sessions, "session_lock", lambda name: __import__("contextlib").nullcontext())
    monkeypatch.setattr(sessions, "load", lambda name: json.loads(json.dumps(saved)))
    monkeypatch.setattr(sessions, "save", lambda name, data: saved.update(data))
    monkeypatch.setattr(sessions, "added_options", lambda data, workspaces=(): data["options"] + sum(
        (["--workspace", path] for path in workspaces), []))
    lines = []
    path = make(tmp / "fresh")
    w.add(record, path, out=lines.append, runner=lambda *a, **kw: (0, ""), finder=fake_found, remember=lambda trees: None)
    assert saved["options"][-2:] == ["--workspace", path] and "kept for the session" in lines[-1]
    assert w.listing(record)[-1]["kept"] is True
    w.remove(record, "fresh", out=lines.append, runner=lambda *a, **kw: (0, ""), finder=fake_found, using=lambda f, p: [])
    assert saved["options"] == ["--workspace", str(tmp / "start")] and "session options" in lines[-1]


def test_the_command_line(run, monkeypatch, capsys):
    record, tmp = run
    net = w.module("net")
    monkeypatch.setattr(net, "running", lambda: {"mine": record})
    added = []
    monkeypatch.setattr(w, "add", lambda r, value, ro, out=print, name=None: added.append((r["run"], value, ro, name)))
    assert w.main(["add", "mine", str(tmp), "--ro"]) == 0 and added == [("mine", str(tmp), True, None)]
    assert w.main(["add", str(tmp)]) == 0 and added[-1] == ("mine", str(tmp), False, None)
    assert w.main(["add", str(tmp), "--name", "docs"]) == 0 and added[-1] == ("mine", str(tmp), False, "docs")
    assert w.main(["add", "a", "b", "c"]) == 1 and "[RUN] DIR|FILE" in capsys.readouterr().err
    lines = []
    assert w.main(["list", "--json"], out=lines.append) == 0
    assert json.loads(lines[0])[0] == {"host": str(tmp / "start"), "sandbox": "/work", "mode": "rw",
                                       "source": "start", "kind": "dir"}
    main = w.module("main")
    assert main.PYTHON_COMMANDS["workspace"] == ("workspaces.py",) and "\n  workspace " in main.help_text()


def test_the_start_records_what_a_later_workspace_is_checked_against(tmp_path, monkeypatch):
    workspace, other, state = tmp_path / "w", tmp_path / "x" / "lib", tmp_path / "state"
    for directory in (workspace, other, state, tmp_path / "data"):
        directory.mkdir(parents=True)
    monkeypatch.setattr(L, "check_workspace_scope", lambda path, *a, **k: None)
    a = L.parse_args(["claude", "--workspace", f"{workspace},{other}", "--state-dir", str(state),
                      "--mount", f"{tmp_path}/data:/mnt/data:ro", "--workspace-ro"])
    a.sandbox_home = tmp_path / "home"
    a.mode_other_workspaces_ro = False
    checks = L.workspace_checks(a, tmp_path / "session")
    assert checks["workspaces"] == [{"host": str(workspace), "sandbox": "/work", "mode": "ro"},
                                    {"host": str(other), "sandbox": "/workspaces/lib", "mode": "ro"}]
    assert checks["read_only"] is True
    assert {str(state), f"{tmp_path}/data", str(tmp_path / "home")} <= set(checks["trees"])
    assert any(label.startswith("The run directory") for _, label in checks["held"])
    assert [str(tmp_path / "session"), "The run's session directory"] in checks["private"]
    json.dumps(checks)


def test_every_start_has_a_small_tmpfs_for_workspaces_added_later():
    assert L.WORKSPACES_DIR == w.WORKSPACES_DIR == "/workspaces"
    assert "size=1m" in L.WORKSPACES_TMPFS and "noexec" in L.WORKSPACES_TMPFS
    assert "nr_inodes" not in L.WORKSPACES_TMPFS, "podman refuses nr_inodes in --tmpfs"
    source = launcher_source()
    assert 'f"--tmpfs={WORKSPACES_DIR}:{WORKSPACES_TMPFS}"' in source and '"--tmpfs", WORKSPACES_DIR]' in source


def test_the_file_log_is_asked_to_watch_an_added_workspace(run, monkeypatch, tmp_path):
    record, tmp = run
    net = w.module("net")
    asked = []
    monkeypatch.setattr(net, "ask", lambda directory, request: asked.append(request) or {"ok": True, "watched": True})
    real = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(real)
    real._modules["net"] = net
    assert real.watch_file_log(record, "/workspaces/x") is True and asked == [{"op": "watch", "path": "/workspaces/x"}]
    lines = []
    monkeypatch.setattr(net, "ask", lambda directory, request: (_ for _ in ()).throw(ValueError("refused: op")))
    assert real.watch_file_log(record, "/workspaces/x", lines.append) is None and "not in the file log" in lines[0]
    watched = []
    w.add(record, make(tmp / "fresh"), out=lambda line: None, runner=lambda *a, **kw: (0, ""), finder=fake_found,
          remember=lambda trees: None, watcher=lambda r, path, out: watched.append(path) or True)
    assert watched == ["/workspaces/fresh"]
    log = [json.loads(line) for line in (tmp / "logs" / "workspaces.jsonl").read_text().splitlines()]
    assert log[-1]["watched"] is True


def test_remove_unmounts_strictly_and_detaches_a_busy_tree_only_by_force(space, monkeypatch):
    """A strict unmount first: the kernel refuses while anything holds the tree (also what /proc does not show, a
    descriptor in flight, io_uring); --force detaches it then."""
    proc, mounts, _, _ = space
    (mounts / "project").mkdir()
    monkeypatch.setattr(w, "mounted", lambda base, target: True)
    c = FakeLibc(busy=True)
    with pytest.raises(OSError, match="still in use"):
        w.helper("remove", 100, "project", [100], proc=proc, c=c)
    assert [call[2] for call in c.calls if call[0] == "umount2"] == [w.UMOUNT_NOFOLLOW]
    c = FakeLibc(busy=True)
    w.helper("remove", 100, "project", [100], proc=proc, c=c, force=True)
    assert [call[2] for call in c.calls if call[0] == "umount2"] == [w.UMOUNT_NOFOLLOW, w.MNT_DETACH | w.UMOUNT_NOFOLLOW]
    (mounts / "project").mkdir()  # the mount point went with the detached tree
    c = FakeLibc()
    w.helper("remove", 100, "project", [100], proc=proc, c=c)
    assert [call[2] for call in c.calls if call[0] == "umount2"] == [w.UMOUNT_NOFOLLOW]  # not busy: no detaching


def test_only_the_sandboxs_own_mount_namespaces_get_the_mount(tmp_path):
    """A user and mount namespace the agent made itself (it holds every right there and could undo read-only) is
    never a target: only those of the sandbox's own user namespace."""
    proc = tmp_path / "proc"
    for pid, user in ((100, "user:[1]"), (101, "user:[1]"), (102, "user:[9]")):
        (proc / str(pid) / "ns").mkdir(parents=True)
        (proc / str(pid) / "ns" / "user").symlink_to(user)
    found = {"user": 100, "mntns": {"a": 100, "b": 101, "agent-made": 102}}
    assert w.own_namespaces(found, proc) == [100, 101]
    assert w.own_namespaces({**found, "user": 999}, proc) == []  # the anchor gone: nothing, never everything


def test_the_sandbox_is_frozen_while_its_use_is_checked(tmp_path):
    group = tmp_path / "cgroup" / "user.slice" / "pod"
    group.mkdir(parents=True)
    (group / "cgroup.freeze").write_text("0\n")
    (group / "cgroup.events").write_text("populated 1\nfrozen 1\n")
    found = {"cgroup": "/user.slice/pod"}
    with w.frozen(found, root=tmp_path / "cgroup", group="/user.slice/pod") as thawed:
        assert thawed and (group / "cgroup.freeze").read_text() == "1"
    assert (group / "cgroup.freeze").read_text() == "0"
    (group / "cgroup.freeze").write_text("1\n")  # paused by sandbox-ai pause: it stays paused
    with w.frozen(found, root=tmp_path / "cgroup", group="/user.slice/pod") as thawed:
        assert not thawed
    assert (group / "cgroup.freeze").read_text().strip() == "1"
    with w.frozen({"cgroup": "/nowhere"}, root=tmp_path / "cgroup", group="/nowhere") as thawed:
        assert not thawed  # not delegated or gone: checked without freezing
    (group / "cgroup.freeze").write_text("0\n")
    with w.frozen(found, root=tmp_path / "cgroup", group=None) as thawed:
        assert not thawed and (group / "cgroup.freeze").read_text().strip() == "0"  # not the run's own: never
    # Bubblewrap without a scope of its own runs in the launcher's cgroup (a terminal's, tmux's): never frozen.
    assert w.own_cgroup({"backend": "bwrap"}, found) is None
    assert w.own_cgroup({"backend": "bwrap", "own_cgroup": True}, found) == "/user.slice/pod"
    assert w.own_cgroup({"backend": "podman"}, found) == "/user.slice/pod"


def test_a_workspace_holding_a_path_directory_is_given_with_a_warning(run, monkeypatch, capsys):
    """You decide what a sandbox gets: a folder holding a directory on your PATH is given, and the warning says
    that programs the agent puts there run on this host."""
    record, tmp = run
    tools = Path(make(tmp / "proj" / ".venv" / "bin"))
    monkeypatch.setattr(L, "private_locations", lambda: ([], [tools]))
    assert w.judged(record, tmp / "proj") == "rw"
    assert "directory on your PATH" in capsys.readouterr().err
    assert w.judged(record, Path(make(tmp / "other-proj"))) == "rw"


def test_a_read_only_add_is_not_kept_for_a_restart(run, monkeypatch):
    """Kept as --workspace it would come back writable after a restart: a --ro add lasts for the run only (unless
    the run keeps every further workspace read-only anyway)."""
    record, tmp = run
    kept = []
    monkeypatch.setattr(w, "session_of", lambda r: "s1")
    monkeypatch.setattr(w, "keep", lambda r, host, add=True, named=None: kept.append(host) or True)
    lines = []
    w.add(record, make(tmp / "fresh"), read_only=True, out=lines.append, runner=lambda *a, **kw: (0, ""),
          finder=fake_found, remember=lambda trees: None)
    assert kept == [] and any("added read-only" in line for line in lines)
    record["workspace_checks"]["read_only"] = True
    w.add(record, make(tmp / "second"), out=lines.append, runner=lambda *a, **kw: (0, ""), finder=fake_found,
          remember=lambda trees: None)
    assert kept == [str(tmp / "second")]  # read-only at a restart too: kept


def test_a_copy_the_agent_took_into_its_own_namespace_is_found(tmp_path):
    """unshare -Urm in the sandbox gives the agent a mount namespace of its own with a copy of /workspaces/NAME, which
    no unmount of ours reaches: found by device and root in every process of the sandbox's cgroup."""
    proc = tmp_path / "proc"
    line = "{id} 1 0:52 /home/me/proj {point} rw,relatime - ext4 /dev/sda1 rw\n"
    def process(pid, user, mnt, mounts, cgroup="/pod/libpod-x.scope"):
        (proc / str(pid) / "ns").mkdir(parents=True)
        (proc / str(pid) / "ns" / "user").symlink_to(f"user:[{user}]")
        (proc / str(pid) / "ns" / "mnt").symlink_to(f"mnt:[{mnt}]")
        (proc / str(pid) / "cgroup").write_text(f"0::{cgroup}\n")
        (proc / str(pid) / "mountinfo").write_text("".join(line.format(id=i, point=p) for i, p in enumerate(mounts)))
    process(100, 1, 10, ["/workspaces/proj"])          # the supervisor's
    process(101, 1, 11, ["/workspaces/proj"])          # the agent under Firejail
    process(102, 1, 11, [])                            # same namespace: read once
    process(103, 9, 12, ["/tmp/mine"])                 # the agent's own namespace, the copy moved elsewhere
    process(104, 1, 13, ["/elsewhere"], cgroup="/other.scope")  # another sandbox: not looked at
    found = {"user": 100, "mntns": {"a": 100, "b": 101}, "pids": [100, 101, 102], "cgroup": "/pod"}
    copies = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(copies)
    copies = copies.copies  # the module's own, not the autouse stand-in
    assert copies(found, "/workspaces/proj", proc, group="/pod") == [(103, "/tmp/mine")]
    (proc / "103" / "mountinfo").write_text(line.format(id=1, point="/") .replace("/home/me/proj", "/home/me/other"))
    assert copies(found, "/workspaces/proj", proc, group="/pod") == []  # another tree of the same disk is no copy
    # A name with a space is written \\040 in mountinfo: still found (never "no copies" for want of a match).
    for pid in (100, 101):
        (proc / str(pid) / "mountinfo").write_text("1 1 0:52 /home/me/my\\040lib /workspaces/my\\040lib rw - ext4 x rw\n")
    (proc / "103" / "mountinfo").write_text("1 1 0:52 /home/me/my\\040lib /tmp/x rw - ext4 x rw\n")
    assert copies(found, "/workspaces/my lib", proc, group="/pod") == [(103, "/tmp/x")]
    # The sandbox's own mount not found at all: nothing can be told, and the caller is told so.
    assert copies(found, "/workspaces/gone", proc, group="/pod")[0][0] is None
    # Bubblewrap without a cgroup of the run's own: the agent's namespaces cannot be found, which is said too.
    assert copies(found, "/workspaces/my lib", proc, group=None)[0][0] is None


def test_remove_refuses_while_the_agent_holds_a_copy(run):
    record, tmp = run
    runner = lambda op, found, name, *rest, **kw: (0, "")  # noqa: E731
    w.add(record, make(tmp / "fresh"), out=lambda line: None, runner=runner, finder=fake_found,
          remember=lambda trees: None)
    with pytest.raises(ValueError, match="only a\\s+restart"):
        w.remove(record, "fresh", runner=runner, finder=fake_found, using=lambda f, p: [],
                 taken=lambda f, p, group=None: [(103, "/tmp/mine")])
    lines = []
    w.remove(record, "fresh", force=True, out=lines.append, runner=runner, finder=fake_found,
             using=lambda f, p: [], taken=lambda f, p, group=None: [(103, "/tmp/mine")])
    assert any("namespace of its own (process 103)" in line for line in lines)


# --- review findings: kernel trees, pending and partial states, refusal phrases, PIDs with start times -------------


def test_the_kernels_trees_are_given_with_a_warning(run, monkeypatch):
    """/proc, /sys (its cgroup tree), /dev (/dev/shm): refused before for a live add as at a start, also read-only;
    you decide now - given, and the warning says what the agent gets with it (the start's own check, for real)."""
    record, _ = run
    monkeypatch.setattr(L, "check_workspace_scope", REAL_SCOPE)
    for tree in ("/proc", "/proc/1/root", "/sys", "/sys/fs/cgroup", "/dev", "/dev/shm"):
        for read_only in (False, True):
            said = []
            assert w.judged(record, Path(tree), read_only, warn=said.append) == ("ro" if read_only else "rw")
            assert any("the kernel's and the devices' tree" in text and "Podman or Bubblewrap" in text
                       for text in said), said


def test_the_helper_adds_a_directory_holding_a_kernel_file_system(space):
    """It refused one before ("a file system of the kernel's own: not handed to a sandbox"); you decide - `workspace
    add` said what it holds (judged), the helper clones it; what the kernel refuses fails with its error."""
    proc, mounts, source, identity = space
    c = FakeLibc()
    w.helper("add", 100, "project", [100], str(source), identity, "ro", proc, c)
    assert w.SYS_MOVE_MOUNT in kinds(c.calls) and w.SYS_MOUNT_SETATTR in kinds(c.calls)


def test_a_relative_directory_names_its_workspace_and_an_ambiguous_value_is_refused(run, monkeypatch):
    record, tmp = run
    runner = lambda op, found, name, *rest, **kw: (0, "")  # noqa: E731
    w.add(record, make(tmp / "elsewhere" / "lib"), out=lambda line: None, runner=runner, finder=fake_found,
          remember=lambda trees: None)  # /workspaces/lib-2
    w.add(record, make(tmp / "a" / "docs"), out=lambda line: None, runner=runner, finder=fake_found,
          remember=lambda trees: None)  # /workspaces/docs
    w.add(record, make(tmp / "b" / "notes"), out=lambda line: None, runner=runner, finder=fake_found,
          remember=lambda trees: None)  # /workspaces/notes
    monkeypatch.chdir(tmp / "elsewhere")
    assert w.matching(record, "lib")["sandbox"] == "/workspaces/lib-2"  # a directory here, not a name
    make(tmp / "c")
    (tmp / "c" / "docs").symlink_to(tmp / "b" / "notes")
    monkeypatch.chdir(tmp / "c")
    with pytest.raises(ValueError, match="ambiguous.*/workspaces/docs, /workspaces/notes"):
        w.matching(record, "docs")  # the name of one, the directory of another
    assert w.matching(record, "/workspaces/docs")["host"] == str(tmp / "a" / "docs")
    assert w.matching(record, str(tmp / "b" / "notes"))["sandbox"] == "/workspaces/notes"
    assert w.matching(record, "notes")["sandbox"] == "/workspaces/notes"  # no directory of that name here


def test_an_add_is_recorded_pending_before_the_mount_and_a_failed_save_leaves_it_known(run, monkeypatch):
    record, tmp = run
    seen = []

    def runner(op, found, name, *rest, **kw):
        seen.append([(e["sandbox"], e["state"]) for e in w.load(record)])
        return 0, ""
    real_save, saves = w.save, []

    def save(record_, entries):
        saves.append(1)
        if len(saves) == 2:  # the one after the mount
            raise OSError(28, "No space left on device")
        real_save(record_, entries)
    monkeypatch.setattr(w, "save", save)
    with pytest.raises(ValueError, match="is mounted at /workspaces/fresh.*listed as pending"):
        w.add(record, make(tmp / "fresh"), out=lambda line: None, runner=runner, finder=fake_found,
              remember=lambda trees: None)
    assert seen == [[("/workspaces/fresh", "pending")]]  # recorded before the helper ran
    monkeypatch.setattr(w, "save", real_save)
    listed = w.listing(record)[-1]
    assert listed["sandbox"] == "/workspaces/fresh" and listed["state"] == "pending"
    assert "added, pending" in "\n".join(w.list_lines(record, w.listing(record)))
    with pytest.raises(ValueError, match="must not overlap"):  # still counts: it may be mounted
        w.judged(record, tmp / "fresh")
    calls = []
    w.remove(record, "fresh", out=lambda line: None, runner=lambda op, found, name, **kw: calls.append(op) or (0, ""),
             finder=fake_found, using=lambda f, p: [])
    assert calls == ["remove"] and w.present_workspaces(record) == []
    # A mount that fails takes its pending entry out again.
    with pytest.raises(ValueError, match="could not add"):
        w.add(record, make(tmp / "fresh"), runner=lambda *a, **kw: (1, "EPERM"), finder=fake_found,
              remember=lambda trees: None)
    assert w.present_workspaces(record) == []


class NamespaceLibc(FakeLibc):
    """Where /workspaces/NAME is mounted, by mount namespace (the order setns enters them: 0, 1 ...): move_mount
    mounts it in the current one, an unmount takes it out; a strict unmount fails (EBUSY) in BUSY_IN; open_tree
    fails with CLONE_FAILS."""

    def __init__(self, count, busy_in=(), clone_fails=False):
        super().__init__()
        self.order, self.where, self.mounted_in = [], None, set(range(count))
        self.busy_in, self.clone_fails = set(busy_in), clone_fails

    def index(self):
        return self.order.index(self.where)

    def setns(self, fd, kind):
        if kind == w.CLONE_NEWNS:
            if fd not in self.order:
                self.order.append(fd)
            self.where = fd
        return super().setns(fd, kind)

    def syscall(self, number, *args):
        if number == w.SYS_OPEN_TREE and self.clone_fails:
            self.calls.append(("syscall", number))
            ctypes.set_errno(errno.EPERM)
            return -1
        if number == w.SYS_MOVE_MOUNT:
            self.mounted_in.add(self.index())
        return super().syscall(number, *args)

    def umount2(self, path, flags):
        self.calls.append(("umount2", path, flags))
        if not flags & w.MNT_DETACH and self.index() in self.busy_in:
            ctypes.set_errno(errno.EBUSY)
            return -1
        self.mounted_in.discard(self.index())
        return 0


def test_a_removal_failing_in_a_later_namespace_is_undone_in_the_earlier_ones(space, monkeypatch):
    proc, mounts, _, _ = space
    (mounts / "project").mkdir()
    (mounts / "project" / "keep").write_text("")  # the mount point stays while another namespace has it
    c = NamespaceLibc(2, busy_in={1})
    monkeypatch.setattr(w, "mounted", lambda base, target: c.index() in c.mounted_in)
    with pytest.raises(OSError, match=w.REFUSED_BUSY) as exc:
        w.helper("remove", 100, "project", [100, 101], proc=proc, c=c)
    assert not isinstance(exc.value, w.Partial)
    assert c.mounted_in == {0, 1}  # mounted again where it had gone: as it was
    # Cannot be mounted again: Partial, which says where it is gone.
    c = NamespaceLibc(2, busy_in={1}, clone_fails=True)
    monkeypatch.setattr(w, "mounted", lambda base, target: c.index() in c.mounted_in)
    with pytest.raises(w.Partial, match=w.REFUSED_PARTIAL) as exc:
        w.helper("remove", 100, "project", [100, 101], proc=proc, c=c)
    assert exc.value.gone == [100] and c.mounted_in == {1}
    assert "--force" in str(exc.value)


def test_a_partial_removal_is_recorded_with_its_namespaces_and_force_finishes_it(run):
    record, tmp = run
    ok = lambda op, found, name, *rest, **kw: (0, "")  # noqa: E731
    w.add(record, make(tmp / "fresh"), out=lambda line: None, runner=ok, finder=fake_found, remember=lambda t: None)
    partial = lambda op, found, name, **kw: (w.PARTIAL, f"/workspaces/fresh is {w.REFUSED_PARTIAL}: ...", {"gone": [100]})  # noqa: E731,E501
    with pytest.raises(ValueError, match=w.REFUSED_PARTIAL):
        w.remove(record, "fresh", runner=partial, finder=fake_found, using=lambda f, p: [])
    entry = w.load(record)[-1]
    assert entry["state"] == "partial" and entry["gone_in"] == [100]
    assert w.listing(record)[-1]["state"] == "partial" and w.listing(record)[-1]["gone_in"] == [100]
    assert w.added_workspaces(record) == []  # not offered to the push check or a restart while half there
    w.remove(record, "/workspaces/fresh", force=True, out=lambda line: None, runner=ok, finder=fake_found,
             using=lambda f, p: [])
    assert w.load(record)[-1]["state"] == "removed" and w.present_workspaces(record) == []
    log = [json.loads(line)["event"] for line in (tmp / "logs" / "workspaces.jsonl").read_text().splitlines()]
    assert log == ["add", "remove-partial", "remove"]


def test_each_refusal_of_remove_says_its_own_reason(run):
    record, tmp = run
    ok = lambda op, found, name, *rest, **kw: (0, "")  # noqa: E731
    w.add(record, make(tmp / "fresh"), out=lambda line: None, runner=ok, finder=fake_found, remember=lambda t: None)
    cases = {w.REFUSED_IN_USE: dict(using=lambda f, p: [(101, "bash", "cwd")]),
             w.REFUSED_COPY: dict(taken=lambda f, p, group=None: [(103, "/tmp/mine")]),
             w.REFUSED_UNKNOWN: dict(taken=lambda f, p, group=None: [(None, "the sandbox's own mount was not found")])}
    for phrase, options in cases.items():
        options.setdefault("using", lambda f, p: [])
        with pytest.raises(ValueError) as exc:
            w.remove(record, "fresh", runner=ok, finder=fake_found, **options)
        text = str(exc.value)
        assert phrase in text and "--force" in text
        assert not any(other in text for other in cases if other != phrase), text
    phrases = [w.REFUSED_IN_USE, w.REFUSED_COPY, w.REFUSED_UNKNOWN, w.REFUSED_BUSY, w.REFUSED_PARTIAL]
    assert len(set(phrases)) == 5 and all(f'"{phrase}"' in (ROOT / "sandbox/workspaces.py").read_text()
                                          for phrase in phrases)  # documented in the module


def stat_line(pid, start):
    """/proc/PID/stat with START as field 22 (and a command holding a space and a parenthesis)."""
    return f"{pid} (my (x) cmd) S " + " ".join(str(n) for n in range(4, 22)) + f" {start} 0 0\n"


def test_the_helper_refuses_a_pid_that_names_another_process_now(space):
    proc, mounts, source, identity = space
    for pid, start in ((100, 5000), (101, 5001)):
        (proc / str(pid) / "stat").write_text(stat_line(pid, start))
    assert w.start_time(100, proc) == 5000 and w.start_time(999, proc) is None
    c = FakeLibc()
    with pytest.raises(OSError, match="process 101 of the sandbox is gone"):
        w.helper("add", 100, "project", [100, 101], str(source), identity, "rw", proc, c,
                 starts={"100": 5000, "101": 4000})  # 101 started again since it was found
    assert c.calls == []  # not even the user namespace entered
    w.helper("add", 100, "project", [100, 101], str(source), identity, "rw", proc, FakeLibc(),
             starts={"100": 5000, "101": 5001})
    assert (mounts / "project").is_dir()


def test_run_helper_hands_the_start_times_over(tmp_path, monkeypatch):
    proc = tmp_path / "proc"
    for pid, start in ((100, 5000), (101, 5001)):
        (proc / str(pid) / "ns").mkdir(parents=True)
        (proc / str(pid) / "ns" / "user").symlink_to("user:[1]")
        (proc / str(pid) / "stat").write_text(stat_line(pid, start))
    found = {"user": 100, "mntns": {"a": 100, "b": 101}}
    commands = []

    def run(command, **kwargs):
        commands.append(json.loads(command[-1]))
        return __import__("types").SimpleNamespace(returncode=w.PARTIAL, stdout='{"gone": [100]}\n',
                                                   stderr="/workspaces/x is partly removed")
    monkeypatch.setattr(w.subprocess, "run", run)
    assert w.run_helper("remove", found, "x", proc=proc) == (w.PARTIAL, "/workspaces/x is partly removed",
                                                             {"gone": [100]})
    assert commands[0]["starts"] == {"100": 5000, "101": 5001} and commands[0]["targets"] == [100, 101]
    (proc / "101" / "stat").unlink()  # ended meanwhile
    assert w.run_helper("remove", found, "x", proc=proc)[0] == 1 and len(commands) == 1


def test_an_add_whose_undo_is_not_confirmed_says_so(space, tmp_path):
    """A helper killed on the way (30 s) whose undo failed as well, or whose own rollback failed: run_helper says
    {"undone": False} (add() then keeps the entry)."""
    proc, _, source, identity = space

    class RollbackFails(FakeLibc):
        def setns(self, fd, kind):
            self.calls.append(("setns", kind))
            if len([c for c in self.calls if c[0] == "setns"]) == 4:  # back into the first namespace: refused
                ctypes.set_errno(errno.EPERM)
                return -1
            return 0
    with pytest.raises(w.Unsure, match="could not be taken out again"):
        w.helper("add", 100, "project", [100, 101], str(source), identity, "rw", proc, RollbackFails(fail_move=2))
    # run_helper: a timeout with a failed undo, a timeout with an undo that worked, the helper unsure.
    helper_proc = tmp_path / "hproc"
    for pid, start in ((100, 5000), (101, 5001)):
        (helper_proc / str(pid) / "ns").mkdir(parents=True)
        (helper_proc / str(pid) / "ns" / "user").symlink_to("user:[1]")
        (helper_proc / str(pid) / "stat").write_text(stat_line(pid, start))
    found = {"user": 100, "mntns": {"a": 100, "b": 101}}
    for undo, expected in ((1, False), (0, True), (OSError(5, "EIO"), False)):
        ops = []

        def runner(command, **kwargs):
            ops.append(json.loads(command[-1])["op"])
            if len(ops) == 1:
                raise subprocess.TimeoutExpired(command, 30)
            if isinstance(undo, Exception):
                raise undo
            return subprocess.CompletedProcess(command, undo, "", "")
        result = w.run_helper("add", found, "x", "/src", [1, 2], proc=helper_proc, runner=runner)
        assert ops == ["add", "remove"] and result[0] == 1 and result[2] == {"undone": expected}
    unsure = lambda command, **kw: subprocess.CompletedProcess(command, w.UNSURE, "", "rollback failed")  # noqa: E731
    assert w.run_helper("add", found, "x", "/src", [1, 2], proc=helper_proc, runner=unsure)[2] == {"undone": False}


def test_an_add_whose_undo_is_not_confirmed_stays_known(run):
    """The pending entry stays (with why), so that names, overlaps and `remove --force` still know what may be
    mounted; an undo that worked takes it out, as before."""
    record, tmp = run
    with pytest.raises(ValueError, match="undo was not confirmed.*remove --force /workspaces/fresh"):
        w.add(record, make(tmp / "fresh"), runner=lambda *a, **kw: (1, "no answer", {"undone": False}),
              finder=fake_found, remember=lambda trees: None)
    entry, = w.present_workspaces(record)
    assert entry["state"] == "pending" and entry["sandbox"] == "/workspaces/fresh"
    assert "not confirmed" in w.listing(record)[-1]["note"]
    with pytest.raises(ValueError, match="must not overlap"):
        w.judged(record, tmp / "fresh")
    w.remove(record, "fresh", force=True, out=lambda line: None, runner=lambda *a, **kw: (0, ""), finder=fake_found,
             using=lambda f, p: [])
    assert w.present_workspaces(record) == []
    # An undo that worked: the entry goes, as before.
    with pytest.raises(ValueError, match="could not add"):
        w.add(record, make(tmp / "fresh"), runner=lambda *a, **kw: (1, "no answer", {"undone": True}),
              finder=fake_found, remember=lambda trees: None)
    assert w.present_workspaces(record) == []


def test_a_kept_workspace_is_at_the_same_place_after_a_restart(run, monkeypatch):
    """/x/lib read-only (not kept), then /y/lib writable (kept): the second is where a restart puts it
    (workspace_targets of the session's options), the read-only one never takes that name; removing a kept one
    says where the later ones go at a restart."""
    record, tmp = run
    options = []
    monkeypatch.setattr(w, "session_of", lambda r: "s1")
    monkeypatch.setattr(w, "keep", lambda r, host, add=True, named=None: (options.append(host) if add else options.remove(host))
                        or True)
    ok = lambda *a, **kw: (0, "")  # noqa: E731
    lines = []

    def add(path, **kw):
        return w.add(record, make(path), out=lines.append, runner=ok, finder=fake_found, remember=lambda t: None, **kw)

    def after_restart():
        start = [e["host"] for e in record["workspace_checks"]["workspaces"]]
        return dict((host, sandbox) for host, sandbox in L.workspace_targets(
            __import__("argparse").Namespace(workspaces=start + options)))
    first = add(tmp / "x" / "lib", read_only=True)
    second = add(tmp / "y" / "lib")
    third = add(tmp / "z" / "lib")
    assert options == [str(tmp / "y" / "lib"), str(tmp / "z" / "lib")]  # the read-only one is not kept
    assert first == "/workspaces/lib-ro"  # the start's other/lib holds "lib"
    assert after_restart()[str(tmp / "y" / "lib")] == second == "/workspaces/lib-2"
    assert after_restart()[str(tmp / "z" / "lib")] == third == "/workspaces/lib-3"
    # A kept one whose place a not-kept one holds now (a directory named lib-ro): said, not silent.
    fourth = add(tmp / "w" / "lib-ro")
    assert fourth == "/workspaces/lib-ro-2" and after_restart()[str(tmp / "w" / "lib-ro")] == "/workspaces/lib-ro"
    assert "after a restart it is at /workspaces/lib-ro" in lines[-1]
    assert f"({tmp / 'x' / 'lib'} holds that name now; it is not kept for the session)" in lines[-1]
    lines.clear()
    w.remove(record, "/workspaces/lib-2", out=lines.append, runner=ok, finder=fake_found, using=lambda f, p: [])
    assert after_restart()[str(tmp / "z" / "lib")] == "/workspaces/lib-2"
    assert any(f"after a restart {tmp / 'z' / 'lib'} is at /workspaces/lib-2 (now /workspaces/lib-3)" in line
               for line in lines)
    # Security review round 3: a KEPT one holds the place (z/lib at lib-3 now, at lib-2 after a restart): said so,
    # never "one that is not kept".
    lines.clear()
    fifth = add(tmp / "v" / "lib")
    assert fifth == "/workspaces/lib-2" and after_restart()[str(tmp / "v" / "lib")] == "/workspaces/lib-3"
    assert "after a restart it is at /workspaces/lib-3" in lines[-1] and "not kept" not in lines[-1]
    assert f"({tmp / 'z' / 'lib'}, kept for the session too, holds that name now; a restart puts it at its own " \
           "place)" in lines[-1]


def test_a_partial_removal_leaves_the_push_check(run):
    """Only attached workspaces are in push-added.json: one half removed is taken out of it at once."""
    record, tmp = run
    push = tmp / "push"
    push.mkdir()
    (push / "push.json").write_text(json.dumps({"derived": {}}))
    record["push_check"] = {"dir": str(push)}
    privacy = w.module("privacy")
    ok = lambda op, found, name, *rest, **kw: (0, "")  # noqa: E731
    w.add(record, make(tmp / "fresh"), out=lambda line: None, runner=ok, finder=fake_found, remember=lambda t: None)
    listed = lambda: [e["path"] for e in json.loads((push / privacy.ADDED_PUSH).read_text())["workspaces"]]  # noqa: E731
    assert listed() == ["/workspaces/fresh"]
    partial = lambda op, found, name, **kw: (w.PARTIAL, "partly removed", {"gone": [100]})  # noqa: E731
    with pytest.raises(ValueError, match=w.REFUSED_PARTIAL):
        w.remove(record, "fresh", runner=partial, finder=fake_found, using=lambda f, p: [])
    assert listed() == []


# --- a single file, and a workspace named with --name ------------------------------------------------------------


def test_the_helper_mounts_a_file_on_an_empty_file_it_makes(space, tmp_path):
    """A file is mounted on a file (the kernel mounts a file only on a non-directory): the helper makes an empty
    regular file at /workspaces/NAME, clones the checked file, and removes the mount point again."""
    proc, mounts, _, _ = space
    source = tmp_path / "notes.txt"
    source.write_text("x")
    identity = [source.stat().st_dev, source.stat().st_ino]
    c = FakeLibc()
    w.helper("add", 100, "notes.txt", [100, 101], str(source), identity, "rw", proc, c, kind="file")
    assert kinds(c.calls).count(w.SYS_MOVE_MOUNT) == 2
    assert (mounts / "notes.txt").is_file() and (mounts / "notes.txt").stat().st_size == 0
    w.helper("remove", 100, "notes.txt", [100, 101], proc=proc, c=FakeLibc(), kind="file")
    assert not (mounts / "notes.txt").exists()
    # A directory given as a file, or a file swapped for a directory after the check: nothing is mounted.
    with pytest.raises(OSError, match="no regular file"):
        w.helper("add", 100, "x", [100], str(tmp_path), [tmp_path.stat().st_dev, tmp_path.stat().st_ino], "rw",
                 proc, FakeLibc(), kind="file")
    with pytest.raises(OSError, match="no such kind"):
        w.helper_main(json.dumps({"op": "add", "user": 100, "name": "x", "targets": [100], "kind": "device"}))


def test_a_file_mount_point_the_agent_made_otherwise_is_refused(space, tmp_path):
    """What the agent put at /workspaces/NAME (a directory, a link to a host path it hopes for, a FIFO) is never
    mounted on or followed."""
    proc, mounts, _, _ = space
    source = tmp_path / "notes.txt"
    source.write_text("x")
    identity = [source.stat().st_dev, source.stat().st_ino]
    (mounts / "dir").mkdir()
    (mounts / "link").symlink_to(source)
    os.mkfifo(mounts / "fifo")
    for name in ("dir", "link", "fifo"):
        c = FakeLibc()
        with pytest.raises(OSError, match="is no regular file in the sandbox"):
            w.helper("add", 100, name, [100], str(source), identity, "rw", proc, c, kind="file")
        assert w.SYS_MOVE_MOUNT not in kinds(c.calls)
    assert (mounts / "link").is_symlink() and source.read_text() == "x"


def test_a_file_is_added_for_the_run_only_and_listed_as_a_file(run, monkeypatch):
    record, tmp = run
    calls, lines, watched = [], [], []
    monkeypatch.setattr(w, "session_of", lambda r: "s1")
    monkeypatch.setattr(w, "keep", lambda *a, **kw: pytest.fail("a file is never kept"))
    runner = lambda op, found, name, *rest, **kw: calls.append((op, name, *rest, kw)) or (0, "")  # noqa: E731
    path = tmp / "elsewhere" / "notes.txt"
    path.parent.mkdir()
    path.write_text("x")
    sandbox = w.add(record, str(path), out=lines.append, runner=runner, finder=fake_found, remember=lambda t: None,
                    watcher=lambda *a: watched.append(a))
    assert sandbox == "/workspaces/notes.txt" and calls[0][1:5] == ("notes.txt", str(path), [
        path.stat().st_dev, path.stat().st_ino], "rw") and calls[0][-1] == {"kind": "file"}
    assert watched == [] and any("a file lasts for this run" in line for line in lines)
    assert lines[-1].startswith(f"added the file {path} to mine at /workspaces/notes.txt (rw)")
    row = w.listing(record)[-1]
    assert row["kind"] == "file" and row["kept"] is False and row["named"] is False
    assert "added, file" in w.list_lines(record, w.listing(record))[-1]
    w.remove(record, "notes.txt", out=lines.append, runner=runner, finder=fake_found, using=lambda f, p: [])
    assert calls[-1][0] == "remove" and calls[-1][-1] == {"force": False, "kind": "file"}
    # The checks of a start hold for a file as for a directory: here, the run's HOME (refused: it is mounted already)
    # and its log directory (you decide: given, said).
    (tmp / "sandbox-home" / "f").write_text("")
    with pytest.raises(ValueError, match="HOME of the run"):
        w.add(record, str(tmp / "sandbox-home" / "f"), runner=runner, finder=fake_found, remember=lambda t: None)
    (tmp / "logs" / "f").write_text("")
    said = []
    monkeypatch.setattr(L, "warner", lambda warn=None: warn or said.append)
    w.add(record, str(tmp / "logs" / "f"), out=lines.append, runner=runner, finder=fake_found, remember=lambda t: None)
    assert any("--log-dir" in text for text in said), said


def test_a_file_is_never_in_the_push_check_nor_in_the_check_after_the_run(run, tmp_path, monkeypatch):
    record, tmp = run
    push = tmp / "push"
    push.mkdir()
    (push / "push.json").write_text(json.dumps({"derived": {}}))
    record["push_check"] = {"dir": str(push)}
    path = tmp / "notes.txt"
    path.write_text("x")
    ok = lambda *a, **kw: (0, "")  # noqa: E731
    w.add(record, str(path), out=lambda line: None, runner=ok, finder=fake_found, remember=lambda t: None)
    assert not (push / w.module("privacy").ADDED_PUSH).exists()
    monkeypatch.setattr(L, "runs_dir", lambda: Path(record["directory"]).parent)
    a = type("A", (), {"run_id": Path(record["directory"]).name})()
    assert L.added_workspaces_of_run(a) == []


def test_a_named_workspace_is_at_its_name_and_kept_under_it(run, monkeypatch):
    record, tmp = run
    saved = {"options": ["--workspace", str(tmp / "start")], "agent": "claude", "cwd": str(tmp)}
    sessions = w.module("sessions")
    monkeypatch.setattr(w, "session_of", lambda r: "s1")
    monkeypatch.setattr(sessions, "session_lock", lambda name: __import__("contextlib").nullcontext())
    monkeypatch.setattr(sessions, "load", lambda name: json.loads(json.dumps(saved)))
    monkeypatch.setattr(sessions, "save", lambda name, data: saved.update(data))
    monkeypatch.setattr(sessions, "added_options", lambda data, workspaces=(): data["options"] + sum(
        (["--workspace", path] for path in workspaces), []))
    ok = lambda *a, **kw: (0, "")  # noqa: E731
    lines = []
    path = make(tmp / "elsewhere" / "lib")
    assert w.add(record, path, out=lines.append, runner=ok, finder=fake_found, remember=lambda t: None,
                 name="shared") == "/workspaces/shared"
    assert saved["options"][-4:] == ["--workspace", path, "--workspace-name", f"shared={path}"]
    assert w.listing(record)[-1]["named"] is True and w.restart_names(record) == {path: "shared"}
    # A restart (the launcher, with the session's options) puts it there again; the others go around the name.
    a = L.parse_args(["claude", *saved["options"], "--workspace", make(tmp / "x" / "shared")])
    assert dict(L.workspace_targets(a))[path] == "/workspaces/shared"
    assert dict(L.workspace_targets(a))[str(tmp / "x" / "shared")] == "/workspaces/shared-2"
    # Taken names are refused: the start's, an added one's, and a bad name.
    for name, why in (("lib", "taken by"), ("shared", "taken by"), ("../x", "1-64 letters"), (".hidden", "1-64"),
                      ("-rf", "1-64"), ("a" * 65, "1-64")):
        with pytest.raises(ValueError, match=why):
            w.add(record, make(tmp / "third"), runner=ok, finder=fake_found, remember=lambda t: None, name=name)
    w.remove(record, "shared", out=lines.append, runner=ok, finder=fake_found, using=lambda f, p: [])
    assert saved["options"] == ["--workspace", str(tmp / "start")]


def test_a_name_a_kept_workspace_gets_back_at_a_restart_is_refused(run, monkeypatch):
    """y/lib is kept and comes back as /workspaces/lib-2 after a restart; --name lib-2 for another one would take
    that place after the restart: refused even while y/lib is at another place now."""
    record, tmp = run
    monkeypatch.setattr(w, "session_of", lambda r: "s1")
    monkeypatch.setattr(w, "keep", lambda r, host, add=True, named=None: True)
    ok = lambda *a, **kw: (0, "")  # noqa: E731
    w.save(record, [{"host": str(tmp / "y" / "lib"), "sandbox": "/workspaces/lib-7", "mode": "rw",
                     "state": "attached", "kept": True, "since": 1}])
    with pytest.raises(ValueError, match="comes back after a restart"):
        w.add(record, make(tmp / "third"), runner=ok, finder=fake_found, remember=lambda t: None, name="lib-2")


@pytest.fixture(params=["happy", "sad", "edge"])
def scenario(request):
    return request.param


def test_the_start_takes_workspace_names_as_kept(scenario, tmp_path):
    one, two = make(tmp_path / "one"), make(tmp_path / "two")
    if scenario == "happy":
        a = L.parse_args(["codex", "--workspace", f"{one},{two}", "--workspace-name", f"docs={two}", "--no-config"])
        L.validate(a)
        assert L.workspace_targets(a) == [(one, "/work"), (two, "/workspaces/docs")]
    elif scenario == "sad":
        for value, why in ((f"docs={one}", "the first workspace is /work"),
                           (f"docs={tmp_path / 'three'}", "names no --workspace"), (f"../x={two}", "NAME 1-64")):
            with pytest.raises(ValueError, match=why):
                L.validate(L.parse_args(["codex", "--workspace", f"{one},{two}", "--workspace-name", value,
                                         "--no-config"]))
        assert "--workspace-name" in L.CONFIG_FORBIDDEN  # a project file names no workspace
    else:  # one name twice: refused; the option stays out of --help (an internal one: what workspace add keeps)
        with pytest.raises(ValueError, match="each NAME and each DIR once"):
            L.validate(L.parse_args(["codex", "--workspace", f"{one},{two},{make(tmp_path / 'x')}",
                                     "--workspace-name", f"d={two}", "--workspace-name", f"d={tmp_path / 'x'}",
                                     "--no-config"]))
        assert "--workspace-name" not in L.build_parser().format_help()
        assert L.WORKSPACE_NAME == w.NAME.pattern


# --- security review round 4 ---------------------------------------------------------------------------------


def test_held_paths_are_checked_both_ways(run):
    """Finding L3: a file or folder inside --privacy-rules or a --kit-dir is said, not only one holding them; a
    --copy source is only copied in (both ways is not needed there). You decide: given, with the warning."""
    record, tmp = run
    rules, kit = tmp / "privacy", tmp / "kitdir"
    record["workspace_checks"]["held"] += [[str(rules), "--privacy-rules"], [str(kit), "--kit-dir"],
                                           [str(tmp / "copied"), "--copy"]]
    for inside, why in ((rules / "sub", "--privacy-rules"), (kit / "claude", "--kit-dir")):
        said = []
        assert w.judged(record, Path(make(inside)).resolve(), warn=said.append) == "rw"
        assert any(re.search(f"lies in .*{why}.*which the launcher reads", text) for text in said), said
    (rules / "rules.json").write_text("{}")
    said = []
    w.judged(record, (rules / "rules.json").resolve(), kind="file", warn=said.append)
    assert any("--privacy-rules" in text for text in said)
    said = []
    assert w.judged(record, Path(make(tmp / "copied" / "x")).resolve(), warn=said.append) == "rw" and said == []


def test_the_starts_own_folders_are_refused_later_too(run, monkeypatch):
    """Finding L2: the start recorded sandbox-ai's own folders as it saw them (its XDG_*): a later add from another
    environment says them too (given: you decide)."""
    record, tmp = run
    monkeypatch.undo()  # the real check_workspace_scope
    monkeypatch.setattr(L, "load_policy", lambda path=None: {})
    monkeypatch.setattr(L, "exposed_before", lambda: [])
    own = tmp / "other-xdg" / "sandbox-ai"
    record["workspace_checks"]["own_folders"] = [str(own)]
    said = []
    assert w.judged(record, Path(make(own / "sessions" / "x")).resolve(), warn=said.append) == "rw"
    assert any("sandbox-ai's own folder" in text for text in said), said
    said = []
    assert w.judged(record, Path(make(tmp / "project")).resolve(), warn=said.append) == "rw" and said == []


def test_review6_the_starts_launcher_is_refused_later_too(run, monkeypatch):
    """Review 6, L-1: a sandbox started from a checkout (~/c0de/sandbox-ai) gets ~/c0de added during the run through
    the installed CLI, the web or the app: the start recorded its launcher and package, and the add says them
    (given: you decide)."""
    record, tmp = run
    monkeypatch.undo()  # the real checks
    monkeypatch.setattr(L, "load_policy", lambda path=None: {})
    monkeypatch.setattr(L, "exposed_before", lambda: [])
    checkout = Path(make(tmp / "c0de" / "sandbox-ai" / "sandbox")).parent
    package = Path(make(tmp / "pkg" / "copy"))
    record["workspace_checks"]["launcher"] = [str(checkout / "sandbox"), str(checkout)]
    record["workspace_checks"]["packages"] = [[str(package), "the copy sandbox-ai runs in"]]
    for path, words in (((tmp / "c0de").resolve(), "contains .*sandbox-ai's own launcher"),
                        (Path(make(checkout / "scripts")).resolve(), "sandbox-ai's own launcher"),
                        ((tmp / "pkg").resolve(), "the copy sandbox-ai runs in")):
        said = []
        assert w.judged(record, path, warn=said.append) == "rw"
        assert any(re.search(words, text) for text in said), (path, said)
        said = []  # read-only: the launcher's code is only read
        assert w.judged(record, path, True, warn=said.append) == "ro"
        assert not any(re.search(words, text) for text in said), (path, said)
    assert w.judged(record, Path(make(tmp / "project")).resolve()) == "rw"
    del record["workspace_checks"]["launcher"], record["workspace_checks"]["packages"]  # a start before 0.1.78
    assert w.judged(record, Path(make(tmp / "project2")).resolve()) == "rw"


def test_a_replaced_file_is_listed_so_and_added_again(run, monkeypatch):
    """Round 4: an editor's atomic save replaces the host file; the list says "replaced" and an add of the path takes
    the old one out first instead of refusing it as an overlap."""
    record, tmp = run
    calls, lines = [], []
    monkeypatch.setattr(w, "session_of", lambda r: None)
    runner = lambda op, found, name, *rest, **kw: calls.append((op, name)) or (0, "")  # noqa: E731
    path = tmp / "elsewhere" / "notes.txt"
    path.parent.mkdir()
    path.write_text("x")
    w.add(record, str(path), out=lines.append, runner=runner, finder=fake_found, remember=lambda t: None)
    assert w.listing(record)[-1]["state"] == "attached"
    replacement = path.with_name(".notes.txt.swp")
    replacement.write_text("y")
    os.replace(replacement, path)  # as an editor saves
    row = w.listing(record)[-1]
    assert row["state"] == "replaced" and "add it again" in row["note"]
    assert "replaced" in w.list_lines(record, w.listing(record))[-1]
    w.add(record, str(path), out=lines.append, runner=runner, finder=fake_found, remember=lambda t: None)
    assert [op for op, _ in calls] == ["add", "remove", "add"]
    assert any("was replaced on the host" in line for line in lines)
    present = w.present_workspaces(record)
    assert len(present) == 1 and present[0]["identity"] == [path.stat().st_dev, path.stat().st_ino]


def test_detached_copy_hands_over_the_helpers_descriptor(run, tmp_path):
    """Finding M4: the socket folder goes to the supervisor as a detached clone, made by a helper in the sandbox's
    user namespace (its descriptor comes back over a socket); a helper that fails is a ValueError."""
    record, tmp = run
    proc = tmp_path / "proc"
    (proc / "100").mkdir(parents=True)
    (proc / "100" / "stat").write_text("100 (python3) S " + " ".join(["0"] * 18) + " 4242 0\n")
    folder = tmp_path / "sock"
    folder.mkdir()
    seen = []

    def runner(command, **kwargs):
        request = json.loads(command[-1])
        seen.append(request)
        import socket
        with socket.socket(fileno=os.dup(request["channel"])) as channel:
            fd = os.open(folder, os.O_PATH | os.O_DIRECTORY)
            socket.send_fds(channel, [b"t"], [fd])
            os.close(fd)
        return subprocess.CompletedProcess(command, 0, "", "")
    fd = w.detached_copy(record, folder, (1, 2), finder=fake_found, proc=proc, runner=runner)
    try:
        assert os.path.samestat(os.fstat(fd), folder.stat())
        assert seen[0]["op"] == "clone" and seen[0]["user"] == 100 and seen[0]["identity"] == [1, 2]
        assert seen[0]["starts"] == {"100": 4242} and seen[0]["source"] == str(folder)
    finally:
        os.close(fd)
    with pytest.raises(ValueError, match="mount API"):
        w.detached_copy(record, folder, (1, 2), finder=fake_found, proc=proc, runner=lambda c, **k:
                        subprocess.CompletedProcess(c, 1, "", "clone: this kernel lacks the new mount API"))
    with pytest.raises(ValueError, match="has it ended"):
        w.detached_copy(record, folder, (1, 2), finder=lambda r: None, proc=proc, runner=runner)
    # An anchor that ended between finding it and using it: the sandbox's processes are found anew.
    answers = iter([{"user": 999}, {"user": 100}])
    fd = w.detached_copy(record, folder, (1, 2), finder=lambda r: next(answers), proc=proc, runner=runner)
    os.close(fd)
    assert seen[-1]["user"] == 100
    with pytest.raises(ValueError, match="process 999 of the sandbox is gone"):
        w.detached_copy(record, folder, (1, 2), finder=lambda r: {"user": 999}, proc=proc, runner=runner)


def test_the_clone_helper_enters_the_sandbox_and_sends_a_read_only_clone(tmp_path):
    proc = tmp_path / "proc"
    (proc / "100" / "ns").mkdir(parents=True)
    (proc / "100" / "ns" / "user").write_text("")
    (proc / "100" / "stat").write_text("100 (python3) S " + " ".join(["0"] * 18) + " 4242 0\n")
    folder = tmp_path / "sock"
    folder.mkdir()
    info = folder.stat()
    import socket
    ours, theirs = socket.socketpair()
    c = FakeLibc()
    with ours:
        assert w.clone_helper(100, str(folder), [info.st_dev, info.st_ino], {"100": 4242}, theirs.detach(), proc, c) == 0
        _, fds, _, _ = socket.recv_fds(ours, 16, 1)
    for fd in fds:
        os.close(fd)
    assert len(fds) == 1
    assert ("setns", w.CLONE_NEWUSER) in c.calls and ("unshare", w.CLONE_NEWNS) in c.calls
    assert ("syscall", w.SYS_MOUNT_SETATTR) in c.calls
    with pytest.raises(OSError, match="gone"):
        w.clone_helper(100, str(folder), [info.st_dev, info.st_ino], {"100": 1}, -1, proc, FakeLibc())


def test_list_json_with_nothing_running_is_an_empty_list(monkeypatch, capsys):
    """Review 5 (correctness L8): `workspace list --json` and `devices list --json` with nothing running printed an
    error (rc 1) where `net list --json` prints []: the front ends got nothing to read."""
    net = w.module("net")
    monkeypatch.setattr(net, "running", lambda: {})
    lines = []
    assert w.main(["list", "--json"], out=lines.append) == 0 and lines == ["[]"]
    assert w.main(["list"], out=lines.append) == 1 and "no sandbox is running" in capsys.readouterr().err
    spec = importlib.util.spec_from_file_location("devices_for_empty_list", ROOT / "sandbox/devices.py")
    devices = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(devices)
    monkeypatch.setattr(devices.module("net") if hasattr(devices, "module") else net, "running", lambda: {})
    lines = []
    assert devices.main(["list", "--json"], out=lines.append) == 0 and lines == ["[]"]


# --- --hide: the run's globs hold for a workspace added during the run too ------------------------------------------
# Found open after 0.1.132 (the Knostic follow-up): --hide covered the start's workspaces only, a folder added with
# `sandbox-ai workspace add` showed its .env. Now the add hides what the run's globs match there, with the same empty
# read-only file or folder, put over them before the folder reaches the sandbox: the helper mounts the clone in its
# own mount namespace first, the blanks over the matches, and hands the sandbox a recursive clone of that.


def test_add_hides_what_the_runs_globs_match_there(run):
    record, tmp = run
    record["hide"] = [".env", "*.pem", "secrets"]
    folder = Path(make(tmp / "elsewhere" / "api"))
    (folder / ".env").write_text("TOKEN=1")
    make(folder / "sub")
    (folder / "sub" / "key.pem").write_text("k")
    make(folder / "secrets")
    (folder / "ok.txt").write_text("fine")
    (folder / "link.pem").symlink_to(folder / "ok.txt")
    seen = {}

    def runner(op, found, name, *rest, **kw):
        seen.update(kw, op=op)
        blanks = kw.get("blanks") or {}
        seen["blank_file"] = Path(blanks["file"][0]).read_bytes() if blanks else None
        seen["blank_dir"] = os.listdir(blanks["dir"][0]) if blanks else None
        seen["stage"] = Path(kw["stage"]).is_dir() if kw.get("stage") else None
        return 0, ""
    lines = []
    sandbox = w.add(record, str(folder), out=lines.append, runner=runner, finder=fake_found, remember=lambda t: None)
    assert seen["op"] == "add" and sorted(seen["hidden"], key=lambda item: item["path"]) == [
        {"path": ".env", "kind": "file"}, {"path": "secrets", "kind": "dir"}, {"path": "sub/key.pem", "kind": "file"}]
    assert seen["blank_file"] == b"" and seen["blank_dir"] == [] and seen["stage"] is True
    assert not Path(seen["blanks"]["file"][0]).exists(), "the blanks and the stage go after the add"
    text = "\n".join(lines)
    assert "hidden from the agent (--hide): " in text and f"{sandbox}/.env" in text and "link.pem is a symlink" in text
    [entry] = w.added_workspaces(record)
    assert sorted(entry["hidden"]) == [".env", "secrets", "sub/key.pem"]
    calls = []
    w.remove(record, sandbox, out=lines.append, runner=lambda op, found, name, *rest, **kw: calls.append(kw) or (0, ""),
             finder=fake_found, using=lambda found, p: [])
    assert sorted(calls[0]["hidden"]) == [".env", "secrets", "sub/key.pem"]


def test_add_without_globs_or_matches_hides_nothing(run):
    record, tmp = run
    seen = []
    runner = lambda op, found, name, *rest, **kw: seen.append(kw) or (0, "")  # noqa: E731
    folder = Path(make(tmp / "elsewhere" / "plain"))
    (folder / ".env").write_text("x")
    w.add(record, str(folder), out=lambda line: None, runner=runner, finder=fake_found, remember=lambda t: None)
    assert not seen[0].get("hidden")
    record["hide"] = ["*.key"]
    lines = []
    w.add(record, make(tmp / "elsewhere" / "other"), out=lines.append, runner=runner, finder=fake_found,
          remember=lambda t: None)
    assert not seen[1].get("hidden") and any("nothing matches" in line for line in lines)


def test_a_file_added_that_a_glob_matches_is_added_with_a_warning(run):
    """You chose that very file: it is added (a mount the human chooses is warned about, never refused)."""
    record, tmp = run
    record["hide"] = [".env"]
    (tmp / "elsewhere").mkdir()
    (tmp / "elsewhere" / ".env").write_text("x")
    lines = []
    w.add(record, str(tmp / "elsewhere" / ".env"), out=lines.append, runner=lambda *a, **kw: (0, ""),
          finder=fake_found, remember=lambda t: None)
    assert any("matches --hide" in line and "the agent reads it" in line for line in lines)


def blank_files(tmp_path):
    blanks = tmp_path / "blanks"
    blanks.mkdir()
    (blanks / "file").write_bytes(b"")
    (blanks / "dir").mkdir()
    return {kind: [str(blanks / kind), [(blanks / kind).stat().st_dev, (blanks / kind).stat().st_ino]]
            for kind in ("file", "dir")}


def test_the_helper_hides_in_its_own_namespace_before_the_sandbox_gets_the_folder(space, tmp_path):
    proc, mounts, source, identity = space
    stage = tmp_path / "stage"  # (stands for the clone mounted there in the helper's own mount namespace)
    (stage / "sub").mkdir(parents=True)
    (stage / ".env").write_text("x")
    (stage / "sub" / "key.pem").write_text("k")
    c = FakeLibc()
    w.helper("add", 100, "api", [100, 101], str(source), identity, "rw", proc, c,
             hidden=[{"path": ".env", "kind": "file"}, {"path": "sub/key.pem", "kind": "file"}],
             blanks=blank_files(tmp_path), stage=str(stage))
    calls = kinds(c.calls)
    first_setns = calls.index("setns", 1)
    before = calls[:first_setns]
    # the folder's clone onto the stage, a read-only blank over each match, then one recursive clone per namespace
    assert before == ["setns", "unshare", w.SYS_OPEN_TREE, w.SYS_MOUNT_SETATTR, w.SYS_MOVE_MOUNT,
                      w.SYS_OPEN_TREE, w.SYS_MOUNT_SETATTR, w.SYS_MOVE_MOUNT,
                      w.SYS_OPEN_TREE, w.SYS_MOUNT_SETATTR, w.SYS_MOVE_MOUNT,
                      w.SYS_OPEN_TREE, w.SYS_OPEN_TREE]
    assert calls[first_setns:] == ["setns", w.SYS_MOVE_MOUNT, "setns", w.SYS_MOVE_MOUNT]
    assert (mounts / "api").is_dir()


def test_the_helper_hides_nothing_through_a_link_and_then_adds_nothing(space, tmp_path):
    proc, mounts, source, identity = space
    stage = tmp_path / "stage"
    stage.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / ".env").write_text("x")
    (stage / "sub").symlink_to(outside)
    c = FakeLibc()
    with pytest.raises(OSError):
        w.helper("add", 100, "api", [100], str(source), identity, "rw", proc, c,
                 hidden=[{"path": "sub/.env", "kind": "file"}], blanks=blank_files(tmp_path), stage=str(stage))
    assert "setns" not in kinds(c.calls)[1:], "the sandbox's namespaces were never entered"
    assert not (mounts / "api").exists()


class PlacedLibc(FakeLibc):
    """FakeLibc whose umount2 also records where the kernel would find the path: the folder that holds it, links on
    the way followed, from the working directory of the call."""

    def umount2(self, path, flags):
        self.places = getattr(self, "places", [])
        self.places.append(os.path.join(os.path.realpath(os.path.dirname(os.path.join(os.getcwd(), os.fsdecode(path)))),
                                        os.path.basename(os.fsdecode(path))))
        return super().umount2(path, flags)


def test_remove_unmounts_the_hidden_blanks_first(space, monkeypatch):
    proc, mounts, _, _ = space
    (mounts / "api" / "sub").mkdir(parents=True)
    monkeypatch.setattr(w, "mounted", lambda base, target: True)
    c, before = PlacedLibc(), os.getcwd()
    w.helper("remove", 100, "api", [100], proc=proc, c=c, hidden=[".env", "sub/key.pem"])
    real = os.path.realpath(mounts)
    assert c.places == [f"{real}/api/sub/key.pem", f"{real}/api/.env", f"{real}/api"]
    assert [call[2] for call in c.calls if call[0] == "umount2"] == [w.UMOUNT_NOFOLLOW] * 3
    assert os.getcwd() == before, "the helper's working directory holds no folder of the workspace afterwards"


def test_remove_unmounts_no_blank_through_a_link_the_agent_put_above_it(space, tmp_path, monkeypatch):
    """The agent renamed the folder above a hidden file of an added workspace and put a link to another folder of
    the sandbox in its place (/work, where the start's --hide holds a blank over .env): the removal's unmount of
    the blank must not follow it - it would take the blank off the file there, and the agent would read it."""
    proc, mounts, _, _ = space
    (mounts / "api").mkdir()
    other = tmp_path / "work"
    (other / "deep").mkdir(parents=True)
    (mounts / "api" / "sub").symlink_to(other)
    (mounts / "api" / "real").mkdir()
    (mounts / "api" / "real" / "inner").symlink_to(other / "deep")
    monkeypatch.setattr(w, "mounted", lambda base, target: True)
    c, before = PlacedLibc(), os.getcwd()
    w.helper("remove", 100, "api", [100], proc=proc, c=c, hidden=["sub/.env", "real/inner/.env", "gone/.env"])
    assert c.places == [f"{os.path.realpath(mounts)}/api"], "only the workspace itself: nothing where a link leads"
    assert os.getcwd() == before

def test_add_remembers_what_it_hides_for_a_later_start(run):
    """A folder added during the run: what its globs hid is remembered host side by inode (hide.py), added to what an
    earlier start remembered - so a start that takes the folder later finds it again where the agent moved it."""
    record, tmp = run
    record["hide"] = [".env"]
    folder = Path(make(tmp / "elsewhere" / "api"))
    (folder / ".env").write_text("TOKEN=1")
    hide = w.module("hide")
    old = {"workspace": str(folder), "path": "gone/.env", "kind": "file", "id": [1, 2], "glob": ".env"}
    hide.remember(hide.memory_root(), [folder], [old])
    w.add(record, str(folder), out=lambda line: None, runner=lambda *a, **kw: (0, ""), finder=fake_found,
          remember=lambda t: None)
    kept = {entry["path"] for entry in hide.load_memory(folder, hide.memory_root())}
    assert kept == {".env", "gone/.env"}
    assert list(folder.iterdir()) == [folder / ".env"]  # nothing in the folder itself


def test_remove_reaches_the_browser_that_has_the_folder(run):
    """The folder is gone from the sandbox: the session's browser (its container still mounts it) is made again
    without it - once, after the removal, never for a removal that was refused or failed."""
    record, tmp = run
    runner = lambda op, found, name, *rest, **kw: (0, "")  # noqa: E731
    path = make(tmp / "elsewhere" / "lib")
    w.add(record, path, out=lambda text: None, runner=runner, finder=fake_found, remember=lambda trees: None)
    seen, lines = [], []

    def browser(rec, sandbox, out):
        seen.append((rec["run"], sandbox, [e["state"] for e in w.load(rec)]))
        out("  the session's browser was restarted without " + sandbox)
    with pytest.raises(ValueError, match="in use"):
        w.remove(record, path, runner=runner, finder=fake_found, using=lambda f, p: [(101, "bash", "cwd")],
                 browser=browser)
    assert seen == []
    w.remove(record, path, out=lines.append, runner=runner, finder=fake_found, using=lambda f, p: [], browser=browser)
    assert seen == [(record["run"], "/workspaces/lib-2", ["removed"])]  # (after the registry says it is removed)
    assert any("browser was restarted" in line for line in lines)
    # a browser that cannot be reached does not make the removal an error
    w.add(record, path, out=lambda text: None, runner=runner, finder=fake_found, remember=lambda trees: None)
    lines.clear()
    w.remove(record, path, out=lines.append, runner=runner, finder=fake_found, using=lambda f, p: [],
             browser=lambda rec, sandbox, out: 1 / 0)
    assert any("warning" in line and "browser" in line for line in lines) and w.added_workspaces(record) == []


def test_a_run_without_a_browser_loads_nothing_for_it(run, monkeypatch):
    record, tmp = run
    original = w.module
    monkeypatch.setattr(w, "module", lambda name: pytest.fail(f"loaded {name}") if name == "browser_live"
                        else original(name))
    assert w.restart_browser(record, "/workspaces/x") is False


def test_remove_of_a_busy_workspace_asks_on_a_terminal_and_detaches_it(run, monkeypatch, capsys):
    """Dead-end round R03 (0.2.90): "in use in the sandbox ... or --force" was a line to type again; on a terminal it
    is one question (No first: what is open stays usable), and the detach is done right there."""
    record, tmp = run
    net = w.module("net")
    monkeypatch.setattr(net, "running", lambda: {"mine": record})
    tried = []

    def remove(r, value, force=False, out=print):
        tried.append(force)
        if not force:
            raise ValueError(f"/workspaces/lib-2 is in use in the sandbox: 101 bash (cwd): {w.REFUSED_IN_USE}. Let "
                             "the agent leave it, or --force")
    monkeypatch.setattr(w, "remove", remove)
    fixes = w.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y" if "--force" in question else None)
    assert w.main(["remove", "mine", "lib-2"]) == 0 and tried == [False, True]
    tried.clear()
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "")  # (No is the default)
    assert w.main(["remove", "mine", "lib-2"]) == 1 and tried == [False]
    assert "--force" in capsys.readouterr().err
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    tried.clear()
    assert w.main(["remove", "mine", "lib-2"]) == 1 and tried == [False]
