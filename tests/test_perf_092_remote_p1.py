"""Performance round 0.2.92, area remote, round p1 (docs/reviews/092/perf-remote-p1.md): what talks to other hosts.

- hosts.run (the web interface's every read of a host, the llm tunnel's look at its run, hosts list's update check)
  asked the shared connection first (`ssh -O check`, a process) before every command: now a master that carried a
  command of this process less than MASTER_TRUSTED seconds ago is used without it - 2 -> 1 ssh per command. A
  command that failed, a socket that is gone or an older use asks it again.
- `why --hosts`, `update --all --hosts` (its plan) and `outdated --hosts` asked one host after the other: now side by
  side, said in the same order (outdated: the same lines, the first host's as they come).

Each guard counts (ssh calls and their kind, which callers wait together on a barrier), never a time."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


h = load("hosts_for_perf_092_remote", "hosts.py")


@pytest.fixture
def mux(tmp_path, monkeypatch):
    """A stand-in ssh that plays the master too (its socket: a file; -O check answers while it exists); a session
    through it fails as a dead master does while ~/mode is "dead". Logs each call's kind."""
    runtime = Path(tempfile.mkdtemp(prefix="r", dir="/tmp"))  # short: a socket path is < 104 bytes
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    monkeypatch.delenv("SANDBOX_AI_SSH_MULTIPLEX", raising=False)
    monkeypatch.setattr(h, "_failed", {})
    monkeypatch.setattr(h, "_carried", {})
    bin_dir, log, mode = tmp_path / "bin", tmp_path / "ssh.log", tmp_path / "mode"
    bin_dir.mkdir()
    mode.write_text("ok")
    (bin_dir / "ssh").write_text(f"""#!{sys.executable}
import os, sys
args = sys.argv[1:]
path = next((a.split("=", 1)[1] for a in args if a.startswith("ControlPath=")), None)
kind = ("-O " + args[args.index("-O") + 1] if "-O" in args else "master" if "ControlMaster=yes" in args
        else "shared" if path and path != "none" and os.path.exists(path) else "own")
open({str(log)!r}, "a").write(kind + "\\n")
if kind == "-O check":
    sys.exit(0 if os.path.exists(path) else 255)
if kind in ("-O exit", "-O stop"):
    os.path.exists(path) and os.unlink(path)
    sys.exit(0)
if kind == "master":
    open(path, "w").close()
    sys.exit(0)
if kind == "shared" and open({str(mode)!r}).read() == "dead":
    print("mux_client_request_session: read from master failed: Broken pipe", file=sys.stderr)
    sys.exit(255)
print("ran")
""")
    (bin_dir / "ssh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    h.save({name: {"ssh": f"user@{name}", "port": 22, "description": ""} for name in ("ct1", "nas")})

    def calls():
        return log.read_text().splitlines() if log.exists() else []
    yield {"calls": calls, "log": log, "mode": mode}
    shutil.rmtree(runtime)


def test_a_master_that_carried_a_command_just_now_is_used_without_a_check(mux):
    """The web interface's polls: before, each read of a host was two ssh processes (-O check, the session); now the
    first command starts the master, every one after it within MASTER_TRUSTED seconds is one ssh - the same answer."""
    for _ in range(5):
        assert h.run("ct1", ["list", "--json"], timeout=10)[:2] == (0, "ran\n")
    assert mux["calls"]() == ["master", "shared", "shared", "shared", "shared", "shared"]
    assert h.run("nas", ["list", "--json"], timeout=10)[0] == 0
    assert mux["calls"]()[6:] == ["master", "shared"], "each host's own master, trusted on its own"
    assert len(h._carried) == 2, "one entry per host's socket: bounded"


def test_a_master_not_trusted_any_more_is_asked_first(mux, monkeypatch):
    """Older than MASTER_TRUSTED, its socket gone, a command that failed through it: asked (-O check) or started again,
    as before - a dead master is left for a connection of its own as before."""
    assert h.run("ct1", ["list"], timeout=10)[0] == 0
    control = h.control_path(h.load()["ct1"])
    h._carried[str(control)] -= h.MASTER_TRUSTED + 1
    assert h.run("ct1", ["list"], timeout=10)[0] == 0
    assert mux["calls"]() == ["master", "shared", "-O check", "shared"], "too old: asked first"
    control.unlink()  # (it ended: ControlPersist, or another process's hosts remove)
    mux["log"].write_text("")
    assert h.run("ct1", ["list"], timeout=10)[0] == 0
    assert mux["calls"]() == ["master", "shared"], "its socket gone: started again"
    mux["mode"].write_text("dead")
    mux["log"].write_text("")
    assert h.run("ct1", ["list"], timeout=10)[:2] == (0, "ran\n")
    assert mux["calls"]() == ["shared", "-O stop", "own"], "refused: stopped, the command on a connection of its own"
    assert str(control) not in h._carried, "a failed command forgets it"
    mux["mode"].write_text("ok")
    mux["log"].write_text("")
    assert h.run("ct1", ["list"], timeout=10)[0] == 0
    assert mux["calls"]() == ["master", "shared"]


def test_stop_master_forgets_the_trust(mux):
    """hosts remove / set (stop_master) in this process: the next command never trusts that connection."""
    assert h.run("ct1", ["list"], timeout=10)[0] == 0
    entry = h.load()["ct1"]
    assert h.stop_master(entry)
    assert not h._carried
    mux["log"].write_text("")
    assert h.run("ct1", ["list"], timeout=10)[0] == 0
    assert mux["calls"]() == ["master", "shared"]


def test_multiplexing_off_has_no_trust(mux, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SSH_MULTIPLEX", "0")
    for _ in range(3):
        assert h.run("ct1", ["list"], timeout=10)[0] == 0
    assert mux["calls"]() == ["own"] * 3 and not h._carried


# --- several hosts asked side by side ---------------------------------------------------------------------------

def together(count):
    """A barrier COUNT callers must reach at once (BrokenBarrierError after 20 s: they came one after another)."""
    return threading.Barrier(count, timeout=20)


def test_why_hosts_asks_the_hosts_side_by_side_in_the_lists_order(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    names = ["ct1", "ct2", "nas", "mac"]
    h.save({name: {"ssh": f"user@{name}", "port": 22} for name in names})
    why = load("why_for_perf_092_remote", "why.py")
    barrier = together(len(names))

    def ask(name):
        barrier.wait()
        if name == "nas":
            raise ValueError("nas: sandbox-ai why: exit status 255: no route")
        return {"ended": [{"name": f"{name}-run"}, "not a row"]}
    found = why.other_hosts(ask)
    assert list(found) == sorted(names), "in the list's order"
    assert found["nas"] == {"error": "nas: sandbox-ai why: exit status 255: no route"}
    assert found["ct1"] == {"ended": [{"name": "ct1-run"}]}
    one = load("why_for_perf_092_remote_one", "why.py")
    h.save({"ct1": {"ssh": "user@ct1", "port": 22}})
    assert one.other_hosts(lambda name: {"ended": []}) == {"ct1": {"ended": []}}, "one host: asked in this thread"


class Machine:
    """What make_plan reads, with the hosts' plans and this machine's catalog refresh meeting at one barrier: they
    are asked at the same time."""

    def __init__(self, names):
        self.barrier, self.asked = together(len(names) + 1), []

    def version(self):
        return "0.2.92"

    def self_state(self):
        return {"can": False, "way": "a checkout", "installed": "0.2.92"}

    def refresh(self):
        self.barrier.wait()
        return []

    def outdated_items(self):
        return []

    def podman(self):
        return False

    def old_sessions(self):
        return []

    def host_run(self, name, args, timeout=None):
        self.asked.append((name, tuple(args), timeout))
        self.barrier.wait()
        if name == "nas":
            return 255, "", "ssh: no route"
        return 0, json.dumps({"plan": {"host": name}}), ""


def test_update_all_asks_the_hosts_plans_side_by_side_and_beside_its_own(monkeypatch):
    ua = load("update_all_for_perf_092_remote", "update_all.py")
    names = ["ct1", "mac", "nas"]
    machine = Machine(names)
    a = argparse.Namespace(host_names=names, dry_run=True, newest=True, no_restart=False, yes=False)
    plan = ua.make_plan(a, machine)
    assert [row["name"] for row in plan["hosts"]] == names
    assert [row["plan"] for row in plan["hosts"]] == [{"host": "ct1"}, {"host": "mac"}, None]
    assert plan["hosts"][2]["note"] == "its sandbox-ai is updated first; what it runs is looked at after that"
    assert sorted(machine.asked) == [(name, ("update", "--all", "--dry-run", "--json", "--newest"), 900)
                                     for name in names]
    plan = ua.make_plan(argparse.Namespace(host_names=[], dry_run=True, newest=False, no_restart=False, yes=False),
                        Machine([]))
    assert plan["hosts"] == [], "no hosts: nothing asked beside it"


class FakeHosts:
    """outdated's hosts module: run_lines waits for all hosts at a barrier, says two lines; ct2 is too old once."""

    def __init__(self, names):
        self.barrier, self.offered, self.runs = together(len(names)), [], []
        self.main = threading.current_thread()
        self.once = set()

    def run_lines(self, name, args, on_line, timeout=None, popen=None):
        self.runs.append(name)
        if name not in self.once:
            self.once.add(name)
            self.barrier.wait()
        on_line(f"{name} line 1")
        on_line(f"{name} line 2")
        if name == "ct2" and self.runs.count("ct2") == 1:
            return 2, "", "sandbox-ai outdated: unrecognized arguments: --only=image"
        return 0, json.dumps({"items": [{"name": f"{name}-x"}], "count": 1}), ""

    def too_old_there(self, name, status, out, err):
        return status == 2

    def update_offered(self, name, message, again=None):
        assert threading.current_thread() is self.main, "a question only from the command's own thread"
        self.offered.append(name)
        return True


def test_outdated_hosts_asks_side_by_side_and_says_each_hosts_lines_in_order(monkeypatch):
    outdated = load("outdated_for_perf_092_remote", "outdated.py")
    names = ["ct1", "ct2", "nas"]
    fake = FakeHosts(names)
    monkeypatch.setattr(outdated, "load_module", lambda name: fake)
    said = []
    rows = outdated.on_hosts(names, ["outdated", "--json"], said.append)
    assert said == ["ct1: ct1 line 1", "ct1: ct1 line 2", "ct2: ct2 line 1", "ct2: ct2 line 2",
                    "ct2: ct2 line 1", "ct2: ct2 line 2", "nas: nas line 1", "nas: nas line 2"], \
        "as one host after the other (ct2 asked again after its update)"
    assert fake.offered == ["ct2"]
    assert [row["name"] for row in rows] == names and all(row["error"] is None for row in rows)
    assert rows[1]["result"]["items"] == [{"name": "ct2-x"}]
    alone = FakeHosts(["ct1"])
    monkeypatch.setattr(outdated, "load_module", lambda name: alone)
    assert [row["name"] for row in outdated.on_hosts(["ct1"], ["outdated", "--json"], said.append)] == ["ct1"]


def test_outdated_hosts_ends_every_hosts_command_when_it_is_ended(monkeypatch, tmp_path):
    """Ctrl+C (any end from outside) while the first host is asked: the other hosts' commands (each in a session of
    its own, which no Ctrl+C of the terminal reaches) are ended too, never left running."""
    outdated = load("outdated_for_perf_092_remote_end", "outdated.py")
    started, ended = [], []

    class Hosts:
        def run_lines(self, name, args, on_line, timeout=None, popen=None):
            if popen is None:  # (the first host, in this thread)
                while len(started) < 2:
                    threading.Event().wait(0.05)
                raise KeyboardInterrupt
            process = popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
            started.append(process)
            process.wait()
            return process.returncode, "", ""

        def end_group(self, process):
            ended.append(process)
            process.kill()
    monkeypatch.setattr(outdated, "load_module", lambda name: Hosts())
    with pytest.raises(KeyboardInterrupt):
        outdated.on_hosts(["ct1", "ct2", "nas"], ["outdated", "--json"], lambda line: None)
    assert len(ended) == 2 and all(process.poll() is not None for process in started)


def test_outdated_hosts_e2e_two_hosts_side_by_side_say_what_they_said_before(tmp_path):
    """Through ./sandbox-ai with ssh routed to two other users (live_fakes): the list of both hosts, in order."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from live_fakes import Host
    from test_image_refresh_e2e import quiet
    here, one, two = Host(tmp_path / "here"), Host(tmp_path / "one"), Host(tmp_path / "two")
    for host in (here, one, two):
        quiet(host)
    here.route_ssh("user@192.0.2.9", one)
    here.route_ssh("user@192.0.2.10", two)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    assert here.run("hosts", "add", "ct2", "user@192.0.2.10").returncode == 0
    done = here.run("outdated", "--hosts", "--json", "--no-images")
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    assert [row["name"] for row in found["hosts"]] == ["ct1", "ct2"]
    assert all(row["error"] is None and isinstance(row["result"]["items"], list) for row in found["hosts"])
    text = here.run("outdated", "--hosts", "--no-images")
    assert text.returncode == 0, text.stderr
    assert text.stdout.index("on ct1:") < text.stdout.index("on ct2:")
