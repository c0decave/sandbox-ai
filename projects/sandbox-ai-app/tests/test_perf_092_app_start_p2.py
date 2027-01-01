"""Performance round 0.2.92, app start p2: counts, never tight timings.

- The header's usage indicator reads `sandbox-ai llm limits --json` every minute (HEADER_MS), also with no account
  (it exits 1 then): on this machine that read runs in the app's process (usage_read.here: sandbox-ai's own limits
  module, the function the command ends in without --poll) - no Python start (0.07 s of a core, 23 MiB) each minute.
  The answer is the command's, byte for byte but for the clock; a poll, another host, a runner of the tests and a
  module that cannot do it still run the command.
- The Sessions page's bridges box asked every host for its bridges every HOSTS_EVERY (30 s), a host that does not answer
  too (an ssh and a try at its shared connection each time: 3 silent hosts, 21 of the 50 ssh of 150 idle seconds): a
  host whose read failed waits HOSTS_EVERY * 2^failures (at most HOSTS_BACKOFF, as the Sessions page's own back-off),
  unless the page read its sandboxes since; a click (an action on a bridge) still asks every host at once.
"""
import json
import os
import subprocess
import sys
import time

import pytest

from sandbox_ai_app import backend

pytestmark = pytest.mark.skipif(not backend.shutil.which("sandbox-ai") and not backend.os.environ.get("SANDBOX_AI_HOME"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

CLOCK = ("now", "age", "resets_in")  # (what differs by the moment it is read: the seconds between two reads)


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"),
                      ("XDG_RUNTIME_DIR", "runtime"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir()
        monkeypatch.setenv(name, str(tmp_path / sub))
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def without_clock(value):
    if isinstance(value, dict):
        return {k: without_clock(v) for k, v in value.items() if k not in CLOCK}
    if isinstance(value, list):
        return [without_clock(v) for v in value]
    return value


def command(sai):
    """What the command itself answers here (as call() runs it)."""
    done = subprocess.run(sai.command("llm", "limits", "--json"), capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout, done.stderr


def spawns_counted(monkeypatch):
    spawned = []
    real = subprocess.Popen.__init__

    def counted(self, *args, **kwargs):
        spawned.append(args[0] if args else kwargs.get("args"))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "__init__", counted)
    return spawned


def an_account(sai, warn_setting=None):
    limits = sai.module("limits")
    now = time.time()
    with limits.updating() as store:
        limits.merge(store, {"provider": "anthropic", "kind": "subscription", "alias": "login", "status": "ok",
                             "seen_at": now, "windows": [
                                 {"name": "5h", "bucket": "window", "used_pct": 46, "resets_at": now + 3600},
                                 {"name": "weekly", "bucket": "window", "used_pct": 8, "resets_at": now + 86400}]}, now)
    if warn_setting is not None:
        folder = os.path.join(os.environ["XDG_CONFIG_HOME"], "sandbox-ai")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "defaults.json"), "w") as f:
            json.dump({"usage_limits": warn_setting}, f)


@pytest.mark.parametrize("setup", ["none", "account", "account-used-70", "damaged"])
def test_this_machines_limits_are_read_without_a_python_start(env, monkeypatch, setup):
    """The header's read every minute: no process here, and the command's own answer (status, output, nothing on
    standard error) - no account (status 1), an account, the usage_limits settings, a damaged store."""
    from sandbox_ai_app import usage_read
    sai = backend.SandboxAI()
    if setup.startswith("account"):
        an_account(sai, {"show": "used", "warn": 70} if setup == "account-used-70" else None)
    elif setup == "damaged":
        (env / "state" / "sandbox-ai").mkdir(parents=True)
        (env / "state" / "sandbox-ai" / "limits.json").write_text("{damaged")
    expected = command(sai)
    spawned = spawns_counted(monkeypatch)
    found = usage_read.here(sai)
    assert spawned == []
    assert found[0] == expected[0] and found[2] == expected[2] == ""
    assert without_clock(json.loads(found[1])) == without_clock(json.loads(expected[1]))
    assert found[1].endswith("}\n") and expected[1].endswith("}\n")
    read = usage_read.read(sai, "local")
    assert spawned == []
    assert without_clock(read) == without_clock(usage_read.parse(expected[1]))
    assert len(read["accounts"]) == (1 if setup.startswith("account") else 0)


def test_the_indicators_reads_of_an_hour_start_no_process(env, monkeypatch):
    """60 reads (an hour of the header's HEADER_MS) start no process and load no module more than the first."""
    from sandbox_ai_app import usage_read, usage_view
    assert usage_view.HEADER_MS == 60000
    sai = backend.SandboxAI()
    usage_read.read(sai, "local")
    loaded = len(sys.modules), len(sai._modules)
    spawned = spawns_counted(monkeypatch)
    for _ in range(60):
        usage_read.read(sai, "local")
    assert spawned == []
    assert (len(sys.modules), len(sai._modules)) == loaded


def test_a_poll_another_host_and_a_runner_of_the_tests_run_the_command(env, monkeypatch):
    from sandbox_ai_app import usage_read
    ran = []

    def runner(argv, **kwargs):
        ran.append(argv[3:])
        return subprocess.CompletedProcess(argv, 1, json.dumps({"accounts": [], "settings": {}}), "")

    sai = backend.SandboxAI(runner=runner)
    assert usage_read.here(sai) is None
    usage_read.read(sai, "local")
    assert ran == [["llm", "limits", "--json"]]
    real = backend.SandboxAI()
    asked = []
    monkeypatch.setattr(real, "host_run", lambda host, *args, **kwargs: asked.append((host, *args)) or
                        (1, json.dumps({"accounts": [], "settings": {}}), ""))
    usage_read.read(real, "local", poll=True)
    usage_read.read(real, "nas")
    assert asked == [("local", "llm", "limits", "--poll", "--json"), ("nas", "llm", "limits", "--json")]


@pytest.mark.parametrize("broken", ["no-show", "raises", "exits", "says-nothing"])
def test_a_limits_module_that_cannot_do_it_runs_the_command(env, monkeypatch, broken):
    """An older sandbox-ai (no show() taking out=, a parser without --json) or one that fails: the command then."""
    from sandbox_ai_app import usage_read
    sai = backend.SandboxAI()
    limits = sai.module("limits")
    if broken == "no-show":
        monkeypatch.delattr(limits, "show")
    elif broken == "raises":
        monkeypatch.setattr(limits, "show", lambda args, out=print: 1 / 0)
    elif broken == "exits":
        monkeypatch.setattr(limits, "parser", lambda: (_ for _ in ()).throw(SystemExit(2)))
    else:
        monkeypatch.setattr(limits, "show", lambda args, out=print: 0)
    assert usage_read.here(sai) is None
    asked = []
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kwargs: asked.append((host, *args)) or
                        (1, json.dumps({"accounts": [], "settings": {}}), ""))
    assert usage_read.read(sai, "local")["accounts"] == []
    assert asked == [("local", "llm", "limits", "--json")]


# -- the bridges of a host that does not answer --

class Hosts:
    """host_bridges of a stand-in: which hosts were asked, nas fails while `down`."""

    def __init__(self):
        self.asked, self.down = [], True

    def bridge_supported(self):
        return True

    def bridges(self, include_all=False):
        return []

    def host_bridges(self, host, timeout=60):
        self.asked.append(host)
        if host == "nas" and self.down:
            raise ValueError("ssh: connect to host nas port 22: Connection refused")
        return []


def test_a_silent_hosts_bridges_are_asked_less_often(qapp, wait):
    from sandbox_ai_app.bridges_view import BridgesBox
    sai, clock, seen = Hosts(), [1000.0], {}
    box = BridgesBox(sai, lambda: [], hosts_of=lambda: ["ct1", "nas"], clock=lambda: clock[0], seen_of=seen.get)
    try:
        def tick(seconds):
            clock[0] += seconds
            box.refresh()
            assert wait(lambda: not box.host_reading and box.reading is None, 10)

        tick(0)
        assert sorted(sai.asked) == ["ct1", "nas"]
        for _ in range(40):  # 20 minutes of the page's looks, one every 30 s
            tick(BridgesBox.HOSTS_EVERY)
        assert sai.asked.count("ct1") == 41, "a host that answers: every HOSTS_EVERY, as before"
        # nas: 60, 120, 240, then every 300 s at most - 7 reads in these 20 minutes, not 41
        assert sai.asked.count("nas") <= 8, sai.asked.count("nas")
        assert BridgesBox.HOSTS_BACKOFF == 300
        box.refresh(hosts_now=True)  # (an action on a bridge: every host at once, whatever its back-off)
        assert wait(lambda: not box.host_reading, 10)
        assert sai.asked.count("nas") >= 2 and sai.asked[-2:] in (["ct1", "nas"], ["nas", "ct1"])
        before = sai.asked.count("nas")
        tick(BridgesBox.HOSTS_EVERY)
        assert sai.asked.count("nas") == before, "still backing off"
        sai.down = False
        seen["nas"] = __import__("time").time() + 1  # (the Sessions page read its sandboxes again)
        tick(BridgesBox.HOSTS_EVERY)
        assert sai.asked.count("nas") == before + 1, "answering on the page again: asked at the next read"
        tick(BridgesBox.HOSTS_EVERY)
        assert sai.asked.count("nas") == before + 2, "and from then on every HOSTS_EVERY"
    finally:
        box.deleteLater()
