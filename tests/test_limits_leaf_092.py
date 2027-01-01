"""User 2026-12-31: a running sandbox raised to 32g with `sandbox-ai limits` (several times): `limits --show` said
32g, the statistics and the agent inside still 8g. Cause (proven live in podman machine, crun 1.30 with systemd):
crun puts the container's processes into a cgroup below its scope - .../libpod-<id>.scope/container - and the start's
--memory, --memory-swap, --cpus and --pids-limit on that leaf as well (8g there); `limits` changed the scope alone
(systemctl set-property, or the scope's files), so the leaf kept binding, while --show read from the scope up. Now
the leaf - each cgroup down to the sandbox's own process, never one the agent made below it - gets the new limits too,
and --show reads from the leaf up, as the memory watch and the monitor do. A cgroup tree as the kernel shows it."""
import errno
import importlib.util
from pathlib import Path
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_devices_leaf_tests", ROOT / "sandbox/devices.py")
d = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(d)
GIB = 1 << 30
POD = "/user.slice/user-1000.slice/user@1000.service/user.slice/user-libpod_pod_abc.slice"
SCOPE = f"{POD}/libpod-def.scope"
LEAF = f"{SCOPE}/container"
START = {"memory.max": str(8 * GIB), "memory.swap.max": str(8 * GIB), "cpu.max": "200000 100000",
         "pids.max": "4096", "memory.high": "max"}


def tree(root, leaf=START, scope=START, nested=None):
    """The pod's slice (no limits), the container's scope and crun's leaf below it, each with the files the kernel
    shows (LEAF/SCOPE: their limit files), NESTED: a cgroup the agent made below the leaf, with its own limits."""
    for path, files in ((POD, {"memory.max": "max", "memory.swap.max": "max", "cpu.max": "max 100000",
                               "pids.max": "max", "memory.high": "max"}), (SCOPE, scope), (LEAF, leaf),
                        *(((f"{LEAF}/nested", nested),) if nested else ())):
        directory = root / path.lstrip("/")
        directory.mkdir(parents=True, exist_ok=True)
        for name, value in {**files, "memory.current": str(GIB), "memory.stat": "anon 1073741824\ninactive_file 0\n",
                            "memory.events": "oom_kill 0\n", "memory.swap.current": "0", "cpu.stat": "usage_usec 1\n",
                            "pids.current": "5"}.items():
            (directory / name).write_text(value + "\n")
    return lambda record: {"pids": [100], "user": 100, "cgroup": POD, "limits": SCOPE, "leaf": LEAF}


def systemd(root):
    """systemctl --user set-property --runtime UNIT ... as systemd does it: the unit's (the scope's) files only."""
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        scope = root / SCOPE.lstrip("/")
        for prop in command[5:]:
            key, _, value = prop.partition("=")
            if key == "MemoryMax":
                (scope / "memory.max").write_text(d.bytes_of(value) if value != "infinity" else "max")
            elif key == "MemorySwapMax":
                (scope / "memory.swap.max").write_text(d.bytes_of(value) if value != "infinity" else "max")
            elif key == "TasksMax":
                (scope / "pids.max").write_text("max" if value == "infinity" else value)
            elif key == "CPUQuota":
                (scope / "cpu.max").write_text(f"{int(value[:-1]) * 1000} 100000" if value else "max 100000")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    run.calls = calls
    return run


def read(root, path, name):
    return (root / path.lstrip("/") / name).read_text().strip()


@pytest.fixture
def which(monkeypatch):
    monkeypatch.setattr(d.shutil, "which", lambda name: "/usr/bin/" + name)


def test_a_raise_reaches_crun_s_leaf_and_every_surface_reports_it(tmp_path, which):
    root = tmp_path / "cg"
    finder = tree(root)
    run = systemd(root)
    lines = []
    assert d.set_limits({"run": "web"}, memory="32g", cpus="3", pids="8192", out=lines.append, finder=finder,
                        runner=run, cgroup_root=root) == "systemd"
    assert run.calls[0][4] == "libpod-def.scope"
    for path in (SCOPE, LEAF):  # what binds is the leaf's: the same as the scope's now
        assert read(root, path, "memory.max") == str(32 * GIB)
        assert read(root, path, "memory.swap.max") == str(32 * GIB)  # (a new --memory brings as much swap)
        assert read(root, path, "cpu.max") == "300000 100000" and read(root, path, "pids.max") == "8192"
    assert "4 files below it" in lines[-1]
    # limits --show
    shown = d.current_limits({"run": "web"}, finder, root)
    assert shown["memory"] == 32 * GIB and shown["cpus"] == 3.0 and shown["pids"] == 8192 and shown["swap"] == 32 * GIB
    # the memory watch (resources.json, memory.json: launcher memory_state from the leaf up) and the monitor
    launcher = d.module("agent_sandbox")
    assert launcher.memory_state(root / LEAF.lstrip("/"), root / POD.lstrip("/"))["limit"] == 32 * GIB
    monitor = launcher.load_monitor_module() if hasattr(launcher, "load_monitor_module") else None
    if monitor is None:
        spec = importlib.util.spec_from_file_location("sandbox_monitor_leaf_tests", ROOT / "sandbox/monitor.py")
        monitor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(monitor)
    assert monitor.limits_on_path(root / LEAF.lstrip("/"), root / POD.lstrip("/")) == {
        "mem_lim": 32 * GIB, "cpu_lim": 3.0, "pids_lim": 8192, "swap_lim": 32 * GIB}
    assert launcher.cpu_state(root / LEAF.lstrip("/"))["limit"] == 3.0
    assert launcher.pids_state(root / LEAF.lstrip("/"))["limit"] == 8192


def test_without_systemd_the_scope_s_files_and_the_leaf_s_are_written(tmp_path, monkeypatch):
    monkeypatch.setattr(d.shutil, "which", lambda name: None)
    root = tmp_path / "cg"
    finder = tree(root)
    assert d.set_limits({"run": "web"}, memory="none", cpus="none", pids="none", swap="none", out=lambda line: None,
                        finder=finder, cgroup_root=root) == "cgroup"
    for path in (SCOPE, LEAF):
        assert [read(root, path, name) for name in ("memory.max", "memory.swap.max", "cpu.max", "pids.max")] == \
            ["max", "max", "max 100000", "max"]
    shown = d.current_limits({"run": "web"}, finder, root)
    assert shown["memory"] is None and shown["cpus"] is None and shown["pids"] is None


def test_show_reports_what_binds_from_the_leaf_up(tmp_path):
    """The bug's own picture: the scope raised to 32g, the leaf left at 8g - --show said 32g."""
    root = tmp_path / "cg"
    finder = tree(root, scope={**START, "memory.max": str(32 * GIB)})
    assert d.current_limits({"run": "web"}, finder, root)["memory"] == 8 * GIB


def test_a_leaf_without_limits_of_its_own_and_the_agent_s_own_cgroups_stay_as_they_are(tmp_path, which):
    root = tmp_path / "cg"
    free = {name: ("max 100000" if name == "cpu.max" else "max") for name in START}
    finder = tree(root, leaf=free, nested={**START, "memory.max": str(GIB)})
    d.set_limits({"run": "web"}, memory="16g", out=lambda line: None, finder=finder, runner=systemd(root),
                 cgroup_root=root)
    assert read(root, LEAF, "memory.max") == "max"  # (the scope's new limit binds it)
    assert read(root, f"{LEAF}/nested", "memory.max") == str(GIB)  # (a container the agent runs: its own)
    assert d.current_limits({"run": "web"}, finder, root)["memory"] == 16 * GIB


def test_a_leaf_not_delegated_is_written_as_root_with_the_scope(tmp_path, which, monkeypatch):
    root = tmp_path / "cg"
    finder = tree(root)

    def refused(directories, files):
        raise PermissionError(errno.EACCES, "Permission denied", str(directories[0] / "memory.max"))
    monkeypatch.setattr(d, "write_below", refused)
    with pytest.raises(ValueError) as exc:
        d.set_limits({"run": "web"}, memory="32g", out=lambda line: None, finder=finder, runner=systemd(root),
                     cgroup_root=root)
    assert "/container: Permission denied" in str(exc.value)
    [fix] = exc.value.fixes
    script = fix["commands"][0][-1]
    assert str(root / LEAF.lstrip("/") / "memory.max") in script and str(root / SCOPE.lstrip("/") / "memory.max") in script


def test_the_finder_names_crun_s_leaf(tmp_path):
    proc, session = tmp_path / "proc", tmp_path / "session"
    session.mkdir()
    (session / "config.json").write_text("{}")
    base = proc / "100"
    (base / "ns").mkdir(parents=True)
    (base / "ns" / "user").symlink_to("user:[1]")
    (base / "ns" / "mnt").symlink_to("mnt:[10]")
    (base / "cgroup").write_text(f"0::{LEAF}\n")
    (base / "root" / "sandbox" / "session").mkdir(parents=True)
    (base / "root" / "sandbox" / "session" / "config.json").write_text("{}")
    found = d.sandbox_processes({"backend": "podman", "session_dir": str(session)}, proc)
    assert found["limits"] == SCOPE and found["leaf"] == LEAF
    assert d.limits_cgroups({}, lambda record: found) == (SCOPE, [LEAF])
    # Bubblewrap (its systemd-run scope holds the processes): nothing below it
    assert d.limits_cgroups({}, lambda record: {"cgroup": "/u/run-1.scope", "limits": "/u/run-1.scope",
                                                "leaf": "/u/run-1.scope"}) == ("/u/run-1.scope", [])


# --- a limit only a start sets: the size of /tmp and /var/tmp (--tmp-size) --------------------------------------------

@pytest.fixture
def started(tmp_path, monkeypatch):
    """The running sandbox "mine" of the kept start "web"."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    starts = d.module("starts")
    sessions = starts.module("sessions")
    (sessions.session_dir("web") / "home").mkdir(parents=True)
    sessions.save("web", {"agent": "claude", "options": [], "agent_args": [], "backend": "podman", "cwd": "/",
                          "keep": True, "created": "2026-12-31T00:00:00Z"})
    entry = {"name": "web", "id": "web", "kind": "session", "state": "running", "run": "mine",
             "directory": str(sessions.session_dir("web"))}
    monkeypatch.setattr(starts, "find", lambda name, found=None: entry if name == "mine" else (_ for _ in ()).throw(
        ValueError("nothing")))
    record = {"run": "mine", "start": "web", "backend": "podman"}
    monkeypatch.setattr(d.module("net"), "running", lambda: {"mine": record})
    return entry, record


def test_tmp_size_is_never_ignored_its_restart_is_offered(started, monkeypatch, capsys):
    _, record = started
    fixes = d.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    assert d.main(["mine", "--tmp-size", "6g"], out=lambda line: None, prog="limits") == 1
    err = capsys.readouterr().err
    assert err.startswith("sandbox-ai limits: --tmp-size 6g: a running sandbox keeps its /tmp size until its restart")
    assert "sandbox-ai resume web --restart --tmp-size 6g" in err  # (the block the app and the web UI run)
    # on a terminal: asked once, and the restart runs right here
    ran = []
    assert d.restart_limits(record, ["--tmp-size", "6g"], read=lambda prompt: "y", terminal=True,
                            run_command=lambda command, on_terminal: ran.append(command) or (0, "", "")) == 0
    assert ran == [["sandbox-ai", "resume", "web", "--restart", "--tmp-size", "6g"]]
    assert d.restart_limits(record, ["--tmp-size", "lots"], terminal=False) == 1
    assert "expects a size" in capsys.readouterr().err


def test_tmp_size_of_a_run_without_a_kept_start_says_a_new_start_takes_it(started, monkeypatch, capsys):
    entry, record = started
    entry["kind"] = "mcp"
    assert d.restart_limits(record, ["--tmp-size", "6g"], terminal=False) == 1
    err = capsys.readouterr().err.strip()
    assert len(err.splitlines()) == 1 and err.endswith("start it anew with --tmp-size 6g")
