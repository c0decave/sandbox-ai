"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_08_telemetry."""
import contextlib  # noqa: F401
import hashlib  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import struct  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import tempfile  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    collect_warnings, isolated_host, one_claude_account, rt, s, scenario,
)
from test_agent_sandbox_contracts_02_exit_eof import (  # noqa: F401
    GIT_TOKEN, claude_credentials,
)
from test_agent_sandbox_contracts_03_project_way_out import (  # noqa: F401
    exposure_args,
)
from test_agent_sandbox_contracts_04_review_allow_refuses import (  # noqa: F401
    sync_fixture,
)


# --- --telemetry (test_telemetry.py has the runs) ---------------------------------------------------------

def test_telemetry_level(scenario):
    a = s.parse_args(["claude"])
    if scenario == "happy":
        assert s.telemetry_level(a) == "off"
        a.telemetry_default = "strict"
        assert s.telemetry_level(a) == "strict"
        a.telemetry = "off"
        assert s.telemetry_level(a) == "off", "the option wins over the defaults file"
        a.telemetry = "on"  # gone since 0.1.95 (the parser never gives it): off, never on
        assert s.telemetry_level(a) == "off"
    elif scenario == "sad":  # below the security mode's floor: raised to it
        a.mode, a.telemetry_default = "paranoid", "on"
        assert s.telemetry_level(a) == "strict"
        assert s.parse_args(["claude", "--telemetry", "on"]).telemetry is None, "an old on: as if not given"
    else:
        a.mode = "high"
        assert s.telemetry_level(a) == "off" and s.MODES.MODES["high"].get("telemetry") is None


def test_telemetry_environment(scenario):
    if scenario == "happy":
        env = s.telemetry_environment(s.parse_args(["claude", "--with", "opencode"]))
        assert env == {**s.TELEMETRY_ENV["claude"]["off"], **s.TELEMETRY_ENV["opencode"]["off"]}
    elif scenario == "sad":
        assert s.telemetry_environment(s.parse_args(["claude", "--telemetry", "on"])) == s.TELEMETRY_ENV["claude"]["off"]
        assert s.telemetry_environment(s.parse_args(["claude", "--binary", "/bin/sh"])) == {}, "no agent runs"
    else:
        env = s.telemetry_environment(s.parse_args(["opencode", "--telemetry", "strict"]))
        assert env["OPENCODE_DISABLE_MODELS_FETCH"] == "1" and env["OPENCODE_DISABLE_AUTOUPDATE"] == "1"


def test_telemetry_plan(scenario):
    if scenario == "happy":
        plan = s.telemetry_plan(s.parse_args(["codex"]))
        assert plan["level"] == "off" and plan["origin"] == "default" and "analytics.enabled" in plan["codex_config"]
    elif scenario == "sad":
        a = s.parse_args(["claude"])
        a.mode = "paranoid"
        assert s.telemetry_plan(a)["origin"] == "--mode paranoid"
    else:
        plan = s.telemetry_plan(s.parse_args(["claude", "--telemetry", "on"]))  # an old on: ignored
        assert plan == {"level": "off", "origin": "default", "environment": sorted(s.TELEMETRY_ENV["claude"]["off"]),
                        "opencode_config": None, "codex_config": [],
                        "guarded": {"claude": {"command": "/usr/local/bin/claude",
                                               "managed": "/etc/claude-code/managed-settings.json"}}}


def test_telemetry_rules(scenario):
    if scenario == "happy":
        rules = s.telemetry_rules(s.parse_args(["claude", "--with", "codex"]))
        assert [r["host"] for r in rules["http"]] == ["api.anthropic.com"] * len(s.TELEMETRY_PATHS["claude"]) + ["chatgpt.com"]
    elif scenario == "sad":
        assert s.telemetry_rules(s.parse_args(["claude", "--no-proxy"])) is None
        assert s.telemetry_rules(s.parse_args(["claude", "--telemetry", "on"]))["http"], "an old on: refused all the same"
    else:  # a host passed unopened gets no rule; OpenCode has none at all
        assert s.telemetry_rules(s.parse_args(["claude", "--no-inspect", "api.anthropic.com"])) is None
        assert s.telemetry_rules(s.parse_args(["opencode"])) is None


def test_codex_telemetry_keys(scenario):
    if scenario == "happy":
        assert [k for _, k, _, _ in s.codex_telemetry_keys("off")] == [
            "check_for_update_on_startup", "enabled", "enabled", "metrics_exporter", "exporter", "trace_exporter"]
    elif scenario == "sad":
        assert s.codex_telemetry_keys("on") == s.codex_telemetry_keys("off"), "telemetry is always off"
    else:
        assert s.codex_telemetry_keys("strict")[-1] == ("features", "plugins", False, "false")


def test_codex_config_with(scenario):
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.9 and 3.10
        import tomli as tomllib
    keys = s.codex_telemetry_keys("off")
    if scenario == "happy":
        text, kept = s.codex_config_with('model = "x"\n', keys, tomllib)
        assert tomllib.loads(text)["analytics"] == {"enabled": False} and kept == []
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.codex_config_with("analytics = { a = 1 }\n", keys, tomllib)
        with pytest.raises(ValueError):
            s.codex_config_with("not = [toml\n", keys, tomllib)
    else:
        text, replaced = s.codex_config_with("[feedback]\nenabled = true\n", keys, tomllib)
        assert ("feedback.enabled", True) in replaced and tomllib.loads(text)["feedback"] == {"enabled": False}


def test_codex_telemetry_defaults(scenario, tmp_path, capsys):
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.9 and 3.10
        import tomli as tomllib
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    config = home / ".codex/config.toml"
    if scenario == "happy":
        s.codex_telemetry_defaults(home, "off")
        assert tomllib.loads(config.read_text())["otel"] == {"metrics_exporter": "none", "exporter": "none",
                                                             "trace_exporter": "none"}
        assert oct(config.stat().st_mode & 0o777) == "0o600"
    elif scenario == "sad":
        config.write_text("analytics = { a = 1 }\n")
        s.codex_telemetry_defaults(home, "off")
        assert config.read_text() == "analytics = { a = 1 }\n" and "left as it is" in capsys.readouterr().err
    else:
        s.codex_telemetry_defaults(home, "strict")
        first = config.read_text()
        s.codex_telemetry_defaults(home, "strict")
        assert config.read_text() == first and tomllib.loads(first)["features"] == {"plugins": False}


def test_codex_bell_defaults(scenario, tmp_path, capsys):
    """Codex rings the terminal's bell when it asks (approval) or waits (turn done): [tui] notification_method = "bel"
    (OSC 9 does not get through tmux), notification_condition = "always" (tmux may not tell it the focus); a value
    the human set stays."""
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.9 and 3.10
        import tomli as tomllib
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    config = home / ".codex/config.toml"
    if scenario == "happy":
        config.write_text('model = "gpt-x"\n[tui]\ntheme = "dark"\n')
        s.codex_bell_defaults(home)
        document = tomllib.loads(config.read_text())
        assert document["tui"] == {"theme": "dark", "notification_method": "bel", "notification_condition": "always"}
        assert document["model"] == "gpt-x" and "notifications" not in document["tui"]  # (on by default)
        assert oct(config.stat().st_mode & 0o777) == "0o600"
        first = config.read_text()
        s.codex_bell_defaults(home)
        assert config.read_text() == first
    elif scenario == "sad":
        for text in ('[tui]\nnotification_method = "osc9"\nnotification_condition = "unfocused"\n',
                     '[tui]\nnotifications = false\n' + 'notification_method = "auto"\n'):
            config.write_text(text)
            s.codex_bell_defaults(home)
            document = tomllib.loads(config.read_text())["tui"]
            assert document["notification_method"] == tomllib.loads(text)["tui"]["notification_method"]
            assert document.get("notifications", True) == tomllib.loads(text)["tui"].get("notifications", True)
        config.write_text("not = = toml")
        s.codex_bell_defaults(home)
        assert config.read_text() == "not = = toml" and "left unchanged" in capsys.readouterr().err
        config.write_text("tui = { theme = 1 }\n")  # an inline table: no [tui] header to add below
        s.codex_bell_defaults(home)
        assert tomllib.loads(config.read_text())["tui"]["theme"] == 1
    else:  # no file yet
        s.codex_bell_defaults(home)
        assert tomllib.loads(config.read_text()) == {"tui": {"notification_method": "bel",
                                                             "notification_condition": "always"}}



def test_web_service_ports(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    folder = tmp_path / "sandbox-ai/web"
    if scenario == "happy":  # two running services (loopback, the LAN): each port is no host port a sandbox gets
        folder.mkdir(parents=True)
        (folder / f"listen-{os.getpid()}.json").write_text(json.dumps({"address": "127.0.0.1", "port": 8443,
                                                                        "pid": os.getpid()}))
        (folder / f"listen-{os.getppid()}.json").write_text(json.dumps({"address": "0.0.0.0", "port": 9443,
                                                                         "pid": os.getppid()}))
        (folder / "listen.json").write_text(json.dumps({"port": 7443, "pid": os.getpid()}))  # (an older one's)
        assert s.web_service_ports() == [7443, 8443, 9443]
        for port in ("8443", "9443"):
            with pytest.raises(ValueError, match=f"--allow-host-port {port}: the web interface .* listens there"):
                s.host_ports(s.parse_args(["claude", "--allow-host-port", "8080", "--allow-host-port", port]))
        assert s.host_ports(s.parse_args(["claude", "--allow-host-port", "8080"])) == [8080]
    elif scenario == "sad":  # a service that ended: its port is free again; one that runs still counts
        folder.mkdir(parents=True)
        (folder / "listen-4194311.json").write_text(json.dumps({"port": 8443, "pid": 2 ** 22 + 7}))
        (folder / "listen.json").write_text(json.dumps({"port": 8444, "pid": 2 ** 22 + 8}))
        assert s.web_service_ports() == []
        (folder / f"listen-{os.getpid()}.json").write_text(json.dumps({"port": 9443, "pid": os.getpid()}))
        assert s.web_service_ports() == [9443]
    else:  # none, a damaged record, a port out of range
        assert s.web_service_ports() == []
        folder.mkdir(parents=True)
        (folder / "listen-1.json").write_text("{")
        (folder / "listen-2.json").write_text(json.dumps({"port": 70000, "pid": os.getpid()}))
        (folder / "listen-3.json").write_text(json.dumps(["port", 8443]))
        assert s.web_service_ports() == []


# --- memory watch (MemoryWatch: tests/test_memory_watch.py runs it against real processes) -------------------------

def fake_cgroup(root, relative, limit="8589934592", current="4294967296"):
    group = root / relative
    group.mkdir(parents=True)
    if limit is not None:
        (group / "memory.max").write_text(limit + "\n")
    (group / "memory.current").write_text(current + "\n")
    (group / "memory.stat").write_text("anon 3000\nfile 10\nshmem 500\nweird line\n")
    (group / "memory.events").write_text("low 0\noom 1\noom_kill 2\n")
    return group


def test_cgroup_dir(scenario, tmp_path):
    proc, root = tmp_path / "proc", tmp_path / "cg"
    (proc / "42").mkdir(parents=True)
    group = fake_cgroup(root, "user.slice/libpod-abc.scope")
    if scenario == "happy":
        (proc / "42" / "cgroup").write_text("0::/user.slice/libpod-abc.scope\n")
        assert s.cgroup_dir(42, proc, root) == group
    elif scenario == "sad":
        (proc / "42" / "cgroup").write_text("0::/user.slice/other\n")  # no limit there nor above
        fake_cgroup(root, "user.slice/other", limit="max")
        assert s.cgroup_dir(42, proc, root) is None
        assert s.cgroup_dir(43, proc, root) is None  # gone
        (proc / "42" / "cgroup").write_text("1:name=systemd:/x\n")  # cgroup v1 only
        assert s.cgroup_dir(42, proc, root) is None
    else:
        # The process sits in a leaf without a limit: its parent carries it (podman's split cgroups).
        fake_cgroup(root, "user.slice/libpod-abc.scope/container", limit=None)
        (proc / "42" / "cgroup").write_text("0::/user.slice/libpod-abc.scope/container\n")
        assert s.cgroup_dir(42, proc, root) == group


def test_memory_stall(scenario, tmp_path):
    if scenario == "happy":
        (tmp_path / "memory.pressure").write_text("some avg10=12.50 avg60=3.00 avg300=1.00 total=9\n"
                                                  "full avg10=4.25 avg60=1.00 avg300=0.20 total=4\n")
        assert s.memory_stall(tmp_path) == 4.25  # all processes stalled, not just some
    elif scenario == "sad":
        assert s.memory_stall(tmp_path) is None  # no PSI (an older kernel, psi=0)
    else:
        (tmp_path / "memory.pressure").write_text("some avg10=1.00 avg60=0 avg300=0 total=1\nfull avg10=x\n")
        assert s.memory_stall(tmp_path) is None


def test_memory_state(scenario, tmp_path):
    group = fake_cgroup(tmp_path, "g")
    if scenario == "happy":
        assert s.memory_state(group) == {"current": 4294967296, "usage": 4294967296, "limit": 8589934592,
                                         "oom_kill": 2, "anon": 3000, "shmem": 500, "swap": None,
                                         "swap_limit": None}  # (no swap files: not known, no limit; 0.2.90)
    elif scenario == "sad":
        (group / "memory.max").write_text("max\n")  # no memory limit (the watch may still watch the CPU): 0
        assert s.memory_state(group)["limit"] == 0
        (group / "memory.current").write_text("gone\n")
        with pytest.raises(ValueError):
            s.memory_state(group)
    else:
        (group / "memory.events").write_text("")
        (group / "memory.stat").write_text("")
        assert s.memory_state(group)["oom_kill"] == 0 and s.memory_state(group)["shmem"] == 0


def test_cgroup_processes(scenario, tmp_path):
    group = tmp_path / "g"
    (group / "leaf").mkdir(parents=True)
    if scenario == "happy":
        (group / "cgroup.procs").write_text("1\n2\n")
        (group / "leaf" / "cgroup.procs").write_text("3\n")
        assert sorted(s.cgroup_processes(group)) == [1, 2, 3]
    elif scenario == "sad":
        assert s.cgroup_processes(tmp_path / "absent") == []
    else:
        (group / "cgroup.procs").write_text("1\nnot-a-pid\n\n")
        assert s.cgroup_processes(group) == [1]


def test_memory_victim(scenario, tmp_path):
    proc = tmp_path / "proc"

    def process(pid, name, rss_kib, *argv):
        (proc / str(pid)).mkdir(parents=True)
        (proc / str(pid) / "status").write_text(f"Name:\t{name}\nVmRSS:\t{rss_kib} kB\n")
        (proc / str(pid) / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    process(1, "kthreadd", 900000, "python3", "-I", "/sandbox/runtime.py", "--internal-bootstrap")
    process(2, "claude", 800000, "claude", "--continue")
    process(3, "node", 700000, "/usr/bin/node", "/usr/local/bin/codex")
    process(4, "python3", 600000, "python3", "-I", "/sandbox/runtime.py", "--internal-proxy", "3", "4")
    process(5, "pytest", 500000, "python3", "-m", "pytest")
    process(6, "cc1", 100000, "cc1", "x.c")
    process(7, "firejail", 990000, "firejail", "--noprofile")
    if scenario == "happy":
        assert s.memory_victim([1, 2, 3, 4, 5, 6, 7], proc) == (5, "pytest", 500000 * 1024)
    elif scenario == "sad":
        assert s.memory_victim([1, 2, 3, 4, 7], proc) is None  # only sandbox-ai's own and the agents
        assert s.memory_victim([99], proc) is None  # gone
    else:
        assert s.memory_victim([5, 6], proc, protected={5}) == (6, "cc1", 100000 * 1024)


def test_gib(scenario):
    assert s.gib({"happy": 1 << 30, "sad": 0, "edge": 3 << 29}[scenario]) == {"happy": "1.0 GiB", "sad": "0.0 GiB",
                                                                             "edge": "1.5 GiB"}[scenario]


def test_podman_agent_pid(scenario, monkeypatch):
    a = s.parse_args(["claude"])
    answers = {"happy": ["svc false agent-pod-service-db\nabc false agent-pod-agent\ninfra1 true agent-pod-infra\n",
                         "4242\n"],
               "sad": ["infra1 true\nsvc false agent-pod-service-db\n"], "edge": ["abc false\n", "0\n"]}
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return Mock(stdout=answers[scenario][len(calls) - 1])
    monkeypatch.setattr(s.subprocess, "run", run)
    assert s.podman_agent_pid(a, "agent-pod") == {"happy": 4242, "sad": None, "edge": None}[scenario]
    assert calls[0][-4:] == ["--filter", "pod=agent-pod", "--format", "{{.ID}} {{.IsInfra}} {{.Names}}"]
    if scenario == "happy":
        assert calls[1][-3:] == ["{{.State.Pid}}", "abc"] or calls[1][-2:] == ["{{.State.Pid}}", "abc"]


def test_start_memory_watch(scenario, monkeypatch, tmp_path):
    a = s.parse_args(["claude", *(["--memory", "none", "--cpus", "none", "--pids", "none"] if scenario == "sad"
                                  else [])])
    monkeypatch.setattr(s, "enforced_limits", lambda a: (s.resource_limits(a), []))
    started = []
    monkeypatch.setattr(s.MemoryWatch, "start", lambda self: started.append(self) or self)
    if scenario == "edge":
        a.podman_url = "unix:///run/podman.sock"  # a remote engine: its cgroups are not this host's
    watch = s.start_memory_watch(a, tmp_path)
    if scenario == "happy":
        assert watch is started[0] and watch.session == tmp_path and watch.log is None
        # its warnings (memory near the limit, the CPU limit holding it back, ...) go to the desktop alone: the
        # phone gets only the 95 % ones (start_monitor; user 2026-12-31)
        said = []
        fake = SimpleNamespace(phone=lambda *args, **kw: said.append(("phone", args)),
                               desktop_notification=lambda *args, **kw: said.append(("desktop", args)))
        monkeypatch.setattr(s, "load_approvals_module", lambda: fake)
        watch.notify("sandbox-ai: memory nearly full", "claude-1 uses 91 % of its memory")
        assert said == [("desktop", ("sandbox-ai: memory nearly full", "claude-1 uses 91 % of its memory"))]
    else:
        assert watch is None and started == []


def test_load_monitor_module(scenario):
    module = s.load_monitor_module()
    if scenario == "happy":
        assert {"memory", "oom", "cpu", "io", "idle", "pids"} <= set(module.KINDS)
    elif scenario == "sad":
        assert module.sample(None, {"time": 1.0}) is None  # one look is no sample
    else:
        assert module is s.load_monitor_module()  # loaded once: the collector's thread keeps using it


def test_start_monitor(scenario, monkeypatch, tmp_path):
    """The run's collector: started for every run (with or without limits), its warnings to the safeguard records
    and the activity; podman stats where the cgroup is not seen; never for a probe or with monitor_interval 0."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    started, said = [], []
    M = s.load_monitor_module()
    monkeypatch.setattr(M.Recorder, "start", lambda self: started.append(self) or self)
    a = s.parse_args(["claude", "--memory", "none", "--cpus", "none", "--pids", "none", "--log-dir",
                      str(tmp_path / "logs")])
    a.run_id = "claude-contract"
    a.podman_url = "unix:///run/podman.sock"  # a remote engine: podman stats stands in
    (tmp_path / "logs").mkdir()
    if scenario == "happy":
        rows = json.dumps({"Name": "agent-x-agent", "CPUNano": 10 ** 9, "MemUsage": 1 << 30, "MemLimit": 8 << 30})
        monkeypatch.setattr(s, "pod_name", lambda a, run=None: "agent-x")
        monkeypatch.setattr(M, "podman_stats", lambda prefix, **k: said.append(prefix) or rows)
        recorder = s.start_monitor(a, lambda *args, **kwargs: said.append(("safeguard", args, kwargs)), False)
        assert recorder is started[0] and recorder.header["run"] == "claude-contract"
        assert recorder.series.directory == tmp_path / "logs"
        counters = recorder.read()
        assert counters["mem"] == 1 << 30 and said[0][:3] == ["podman", "--remote", "--url"]
        assert recorder.read() is None  # podman stats at most every REMOTE_INTERVAL (3 intervals)
        warning = {"kind": "memory", "level": "warning", "title": "memory near the limit", "text": "uses 7.6 of 8",
                   "advice": "raise --memory to 12g", "argv": ["limits", "claude-contract", "--memory", "12g"],
                   "values": {"used": 1}}
        recorder.warn(warning, True)
        assert said[-1][1][0] == "resources" and "sandbox-ai limits claude-contract --memory 12g" in said[-1][1][3]
        record = json.loads((tmp_path / "logs" / "activity.jsonl").read_text())
        assert record["kind"] == "resources" and record["details"]["warning"] == "memory"
    elif scenario == "sad":
        assert s.start_monitor(s.parse_args(["claude", "--probe"]) if "--probe" in s.build_parser().format_help()
                               else SimpleNamespace(probe=True)) is None
        monkeypatch.setenv("SANDBOX_AI_MONITOR_INTERVAL", "0")  # recording off
        assert s.start_monitor(a) is None and started == []
    else:  # the memory watch tells its own kinds: recorded in the activity, no second safeguard record
        monkeypatch.setattr(M, "podman_stats", lambda prefix, **k: "")
        recorder = s.start_monitor(a, lambda *args, **kwargs: said.append(args), True)
        recorder.warn({"kind": "memory", "level": "warning", "title": "t", "text": "x", "advice": "y", "argv": None,
                       "values": {}}, True)
        recorder.warn({"kind": "io", "level": "warning", "title": "t", "text": "x", "advice": "y", "argv": None,
                       "values": {}}, True)
        assert [args[4] if len(args) > 4 else None for args in said] == [None] and said[0][0] == "resources"
        assert recorder.read() is None  # nothing from Podman: no sample, no error


def test_start_monitor_tells_what_a_memory_watch_that_sees_nothing_cannot(monkeypatch, tmp_path):
    """Regression (GitHub's runner, 0.1.186): a memory watch runs (a user manager, limits) but has not found the run's
    cgroup - it tells nothing of the memory then, so the monitor's memory warning is a safeguard record after all;
    once the watch sees the cgroup, the warning is its to tell (no second record)."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    said = []
    M = s.load_monitor_module()
    monkeypatch.setattr(M.Recorder, "start", lambda self: self)
    monkeypatch.setattr(M, "podman_stats", lambda prefix, **k: "")
    a = s.parse_args(["claude", "--log-dir", str(tmp_path / "logs")])
    a.run_id = "claude-contract"
    a.podman_url = "unix:///run/podman.sock"
    (tmp_path / "logs").mkdir()
    watch = SimpleNamespace(cgroup=None)
    recorder = s.start_monitor(a, lambda *args, **kwargs: said.append(args), watch)
    memory = {"kind": "memory", "level": "warning", "title": "t", "text": "x", "advice": "y", "argv": None,
              "values": {}}
    recorder.warn(memory, True)
    assert [args[0] for args in said] == ["resources"]  # the watch sees nothing yet: the monitor tells it
    watch.cgroup = tmp_path / "cgroup"
    recorder.warn(memory, True)
    assert len(said) == 1  # the watch sees the run: its to tell
    assert len((tmp_path / "logs" / "activity.jsonl").read_text().splitlines()) == 2  # (the activity has both)


def test_tmpfs_size(scenario, monkeypatch):
    """/tmp holds at most half the memory limit: a full /tmp is an error the agent sees, not an OOM of the run."""
    if scenario == "happy":
        assert s.tmpfs_size({"memory": "8g"}) == f",size={4 << 30}"
        a = s.parse_args(["claude", "--memory", "16g"])
        monkeypatch.setattr(s, "enforced_limits", lambda a: (s.resource_limits(a), []))
        run = s.pod_commands(a, "agent-x", Path("/tmp/s"), Path("/tmp/h"))[1]
        assert f"--tmpfs=/tmp:rw,nosuid,nodev,size={8 << 30}" in run and "--memory" in run
        assert f"--tmpfs=/var/tmp:rw,nosuid,nodev,size={8 << 30}" in run and "--tmpfs=/run:rw,nosuid,nodev" in run
    elif scenario == "sad":
        assert s.tmpfs_size({}) == ""  # --memory none: no limit to keep to
    else:
        assert s.tmpfs_size({"memory": "100m"}) == f",size={64 << 20}"  # never below 64 MiB
        assert s.tmpfs_size({"memory": "1073741824"}) == f",size={1 << 29}"  # plain bytes


def test_load_presets_module(scenario, monkeypatch, tmp_path):
    """presets.py, loaded once; a launch with --preset is expanded by it (test_presets.py, test_feature_matrix.py)."""
    monkeypatch.setattr(s, "_presets_module", None)
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_presets_module()
        return
    module = s.load_presets_module()
    assert module.FORMAT == "sandbox-ai preset" and module.apply(["claude", "--gui"]) == ["claude", "--gui"]
    if scenario == "edge":
        assert s.load_presets_module() is module  # once per process


def test_load_git_logins_module(scenario, monkeypatch, tmp_path):
    monkeypatch.setattr(s, "_git_logins_module", None)
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_git_logins_module()
        return
    module = s.load_git_logins_module()
    assert callable(module.credentials) and module.path().name == "git-logins.json"
    if scenario == "edge":
        assert s.load_git_logins_module() is module


def test_load_progress_module(scenario, monkeypatch, tmp_path):
    monkeypatch.setattr(s, "_progress_module", None)
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_progress_module()
        return
    module = s.load_progress_module()
    lines = []
    progress = module.Progress(out=lines.append)
    progress.step("starting the MCP server fetch")
    assert lines == ["agent-sandbox: starting the MCP server fetch…"]
    if scenario == "edge":
        assert s.load_progress_module() is module


def git_logins_home(monkeypatch, tmp_path, logins):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(s, "_git_logins_module", None)
    store = {"GITEA": GIT_TOKEN}
    fake = Mock()
    fake.get.side_effect = store.get
    monkeypatch.setattr(s, "load_secret_store_module", lambda: fake)
    module = s.load_git_logins_module()
    monkeypatch.setattr(module, "launcher", lambda: s)
    if logins:
        module.save(logins)


def test_registry_git_tokens(scenario, monkeypatch, tmp_path):
    """The run's logins from sandbox-ai git-logins: only with the proxy, --git-logins on, and not for a server a
    start option names; read once per start."""
    git_logins_home(monkeypatch, tmp_path, [{"url": "http://localhost:3080", "user": "ch", "secret": "GITEA"},
                                            {"url": "https://git.example.org", "user": "u", "secret": "MISSING"}])
    if scenario == "happy":
        a = s.parse_args(["claude"])
        pairs, notes = s.registry_git_tokens(a)
        assert [(c["url"], c["user"], c["loopback"], t) for c, t in pairs] == [("http://localhost:3080", "ch", True, GIT_TOKEN)]
        assert len(notes) == 1 and "no secret MISSING" in notes[0]
        assert s.registry_git_tokens(a) is s.registry_git_tokens(a)  # cached for the start
    elif scenario == "sad":
        for argv in (["claude", "--git-logins", "off"], ["claude", "--no-proxy"]):
            assert s.registry_git_tokens(s.parse_args(argv)) == ([], [])
        a = s.parse_args(["claude"])
        a.mcp_socket_dir = tmp_path  # an MCP server's sandbox: never your logins
        assert s.registry_git_tokens(a) == ([], [])
    else:
        monkeypatch.setenv("OWN", GIT_TOKEN)
        a = s.parse_args(["claude", "--git-token-env", "http://localhost:3080=OWN"])
        assert s.registry_git_tokens(a)[0] == []  # the start's option wins for its server


def test_proxied_git_tokens(scenario, monkeypatch, tmp_path):
    git_logins_home(monkeypatch, tmp_path, [{"url": "http://localhost:3080", "user": "ch", "secret": "GITEA"}]
                    if scenario != "sad" else [])
    monkeypatch.setenv("CONTRACT_GIT", GIT_TOKEN)
    argv = {"happy": ["claude", "--token-proxy", "--git-token-env", "https://git.example.org=CONTRACT_GIT"],
            "sad": ["claude"], "edge": ["claude", "--git-token-env", "https://git.example.org=CONTRACT_GIT"]}[scenario]
    found = [c["url"] for c, _ in s.proxied_git_tokens(s.parse_args(argv))]
    assert found == {"happy": ["https://git.example.org", "http://localhost:3080"], "sad": [],
                     # without --token-proxy the start's token is the agent's (git_environment), the login the proxy's
                     "edge": ["http://localhost:3080"]}[scenario]


def test_local_engine(scenario, monkeypatch):
    """The engine's cgroups, routes and devices are this host's only on Linux without --podman-url."""
    monkeypatch.setattr(s.sys, "platform", {"happy": "linux", "sad": "darwin", "edge": "linux"}[scenario])
    a = s.parse_args(["claude", *(["--podman-url", "ssh://core@vm/run/podman.sock"] if scenario == "edge" else [])])
    assert s.local_engine(a) is (scenario == "happy")


def test_check_platform(scenario, monkeypatch):
    """macOS: Podman (podman machine) only; this host's devices and Wayland are refused with what works instead."""
    monkeypatch.setattr(s.sys, "platform", "linux" if scenario == "edge" else "darwin")
    if scenario == "happy":
        s.check_platform(s.parse_args(["claude", "--backend", "podman", "--gui"]))
        # (--gpu nvidia from a Mac: only with --podman-url of a Linux host that has one - dead-end round R19)
        s.check_platform(s.parse_args(["claude", "--backend", "podman", "--gpu", "nvidia",
                                       "--podman-url", "ssh://u@gpu-box/run/user/1000/podman/podman.sock"]))
    elif scenario == "sad":
        for argv, text in ((["--backend", "bwrap"], "needs Linux"), (["--device", "/dev/ttyUSB0"], "Linux VM"),
                           (["--gpu", "dri"], "Linux VM"), (["--gui-wayland"], "Wayland session"),
                           (["--gpu", "nvidia"], "NVIDIA GPU")):  # (a Mac has none, its VM neither: R19)
            with pytest.raises(ValueError, match=text):
                s.check_platform(s.parse_args(["claude", *argv]))
    else:  # Linux: nothing of it is refused here (the other checks decide)
        s.check_platform(s.parse_args(["claude", "--backend", "bwrap", "--device", "/dev/ttyUSB0", "--gui-wayland"]))


def test_limits_on_macos_are_left_to_podman_machine(monkeypatch):
    """On macOS the systemd and cgroup checks of this host do not apply: Podman's VM enforces the limits."""
    monkeypatch.setattr(s.sys, "platform", "darwin")
    monkeypatch.setattr(s, "user_manager_running", lambda: (_ for _ in ()).throw(AssertionError("not on macOS")))
    monkeypatch.setattr(s, "delegated_controllers", lambda path=None: (_ for _ in ()).throw(AssertionError("no")))
    limits, notes = s.enforced_limits(s.parse_args(["claude", "--memory", "4g", "--pids", "512"]))
    assert limits["memory"] == "4g" and limits["pids"] == 512 and notes == []
    assert s.start_memory_watch(s.parse_args(["claude"]), None) is None  # the VM's cgroups are not visible here


MACHINE = {"Name": "podman-machine-default", "State": "running",
           "Mounts": [{"Source": "/Users"}, {"Source": "/private"}, {"Source": "/var/folders"}],
           "Resources": {"CPUs": 6, "Memory": 12288}}


def test_podman_machine(scenario):
    answers = {"happy": json.dumps([MACHINE]), "sad": "not json", "edge": "[]"}
    found = s.podman_machine(lambda *a, **k: Mock(stdout=answers[scenario]))
    assert found == (MACHINE if scenario == "happy" else {})


def test_machine_mounts(scenario, tmp_path, monkeypatch):
    """Podman 6's `podman machine inspect` has no "Mounts": they are read from the machine's own file."""
    (tmp_path / "podman-machine-default.json").write_text(json.dumps({"Mounts": [{"Source": "/Users"}]}))
    found = {"happy": MACHINE, "edge": {"Name": "podman-machine-default", "ConfigDir": {"Path": str(tmp_path)}},
             "sad": {"Name": "../podman-machine-default", "ConfigDir": {"Path": str(tmp_path / "x")}}}[scenario]
    assert s.machine_mounts(found) == {"happy": MACHINE["Mounts"], "edge": [{"Source": "/Users"}], "sad": []}[scenario]
    if scenario == "edge":  # (the start's check of its folders sees those shares too)
        monkeypatch.setattr(s, "machine_paths", lambda a_: [("--mount", Path("/Volumes/Data"))])
        monkeypatch.setattr(s.sys, "platform", "darwin")
        with pytest.raises(ValueError, match="/Volumes/Data is not shared with podman machine"):
            s.check_machine_shares(s.parse_args(["claude", "--backend", "podman"]), found)


def test_machine_paths(scenario, tmp_path):
    (tmp_path / "m").mkdir()
    a = s.parse_args(["claude", "--workspace", str(tmp_path / "w"), *(["--mount", f"{tmp_path}/m:/mnt/m:ro"]
                                                                       if scenario != "sad" else [])])
    if scenario == "edge":
        a.state_dir = tmp_path / "state"
    whats = [what for what, _ in s.machine_paths(a)]
    assert whats[0] == "the workspace" and "sandbox-ai's files" in whats and "$TMPDIR (the run's session)" in whats
    assert ("--mount" in whats) is (scenario != "sad") and ("--state-dir" in whats) is (scenario == "edge")


def test_check_machine_shares(scenario, monkeypatch, tmp_path):
    monkeypatch.setattr(s.sys, "platform", "darwin" if scenario != "edge" else "linux")
    monkeypatch.setattr(s, "machine_paths", lambda a: [("the workspace", Path("/Users/ada/src/app")),
                                                       ("sandbox-ai's files", Path("/Users/ada/.local/share/x")),
                                                       ("$TMPDIR (the run's session)", Path("/var/folders/ab/T"))]
                        + ([("--mount", Path("/Volumes/Data/samples"))] if scenario == "sad" else []))
    a = s.parse_args(["claude", "--backend", "podman"])
    if scenario == "sad":
        with pytest.raises(ValueError, match=r"--mount /Volumes/Data/samples is not shared with podman machine .*"
                                             r"podman machine set -v /Volumes/Data/samples:/Volumes/Data/samples"):
            s.check_machine_shares(a, MACHINE)
    else:
        s.check_machine_shares(a, MACHINE)  # inside /Users and /var/folders; on Linux nothing to check
        s.check_machine_shares(a, {})  # no machine: doctor and podman say so


def test_engine_cpus(scenario, monkeypatch):
    monkeypatch.setattr(s.os, "cpu_count", lambda: 16)
    monkeypatch.setattr(s, "podman_machine", lambda runner=None: {"Resources": {"CPUs": 6}} if scenario != "sad" else {})
    monkeypatch.setattr(s.sys, "platform", "linux" if scenario == "edge" else "darwin")
    # Without a machine the engine itself is asked (podman info): not the test machine's own Podman (CI #259's
    # runners have one that answers 4), and no answer an earlier test left in the cache.
    monkeypatch.setattr(s, "_engine_cpus", {})
    monkeypatch.setattr(s, "podman_info_cpus", lambda podman, timeout=30: None)
    assert s.engine_cpus(s.parse_args(["claude"])) == {"happy": 6, "sad": 16, "edge": 16}[scenario]
    if scenario == "sad":  # an engine that answers: its CPUs, never this machine's
        monkeypatch.setattr(s, "_engine_cpus", {})
        monkeypatch.setattr(s, "podman_info_cpus", lambda podman, timeout=30: 4)
        assert s.engine_cpus(s.parse_args(["claude"])) == 4
    if scenario == "happy":
        assert s.resource_limits(s.parse_args(["claude"]))["cpus"] == "3"  # half the VM's, not the Mac's
        with pytest.raises(ValueError, match="from 0.01 to 6 \\(the engine's CPUs\\)"):
            s.resource_limits(s.parse_args(["claude", "--cpus", "8"]))


def test_tmux_is_on_by_default_on_macos_again_now_that_attaching_reaches_the_vm(monkeypatch):
    """Stage 2 of macOS support: attach goes through podman exec (sessions.attach_machine), so a terminal start is a
    detachable session on a Mac as on Linux."""
    monkeypatch.setattr(s.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(s.sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(s.sys, "platform", "darwin")
    assert s.resolve_tmux(s.parse_args(["claude"])) is True
    assert s.resolve_tmux(s.parse_args(["claude", "--no-tmux"])) is False
    monkeypatch.setattr(s.sys, "platform", "linux")
    assert s.resolve_tmux(s.parse_args(["claude"])) is True


def test_audio_command(scenario):
    """PulseAudio as a user of its own, without capabilities, loading nothing a client asks for."""
    command = rt.audio_command(Path({"happy": "/tmp/sandbox-audio/native", "sad": "/x", "edge": "/a b/native"}[scenario]))
    program = command[command.index("--") + 1:]
    assert command[0] == "setpriv" and f"--reuid={rt.AUDIO_UID}" in command and "--no-new-privs" in command
    assert program[0] == "pulseaudio" and "--disallow-module-loading" in program and "--use-pid-file=no" in program
    assert any(arg.startswith("--load=module-native-protocol-unix socket=") for arg in program)


def test_start_audio(scenario, tmp_path, capsys):
    """No PulseAudio in the image: said, nothing started (test_audio.py starts a stand-in for real)."""
    if scenario == "happy":
        assert rt.start_audio({}, which=lambda name: None, directory=tmp_path) == []
        assert "images recipe media" in capsys.readouterr().err
    elif scenario == "sad":
        def popen(command, **kwargs):
            return subprocess.Popen([sys.executable, "-c", "pass"], stderr=kwargs["stderr"])
        assert rt.start_audio({}, which=lambda name: "x", popen=popen, directory=tmp_path, uid=os.getuid()) == []
        assert "pulseaudio exited" in capsys.readouterr().err
    else:
        assert rt.AUDIO_SOCKET.parent == rt.AUDIO_DIR and rt.AUDIO_UID not in (0, rt.PROXY_UID)


def test_host_ports_go_through_the_proxy_over_ipv6_too():
    """pasta forwards [::1]:PORT as well as 127.0.0.1:PORT: a push to http://[::1]:3000 meets the proxy (and its
    privacy check) as one to 127.0.0.1:3080 does; other ::1 ports stay the sandbox's own."""
    rules = s.firewall_rules([], [], proxy={"port": s.PROXY_PORT, "loopback": [3000]})
    assert "  ip daddr 127.0.0.0/8 tcp dport != { 3000 } return" in rules
    assert "  ip6 daddr ::1 tcp dport != { 3000 } return" in rules
    assert "  ip6 daddr ::1 return" not in rules
    assert "  ip6 daddr ::1 return" in s.firewall_rules([], [], proxy={"port": s.PROXY_PORT, "loopback": []})


def test_hold_unserved_loopback(scenario):
    """[::1]:PORT is taken where pasta does not serve it, so the agent cannot listen there and get a login."""
    import socket as _socket
    try:
        probe = _socket.socket(_socket.AF_INET6, _socket.SOCK_STREAM)
        probe.bind(("::1", 0))
        port = probe.getsockname()[1]
        probe.close()
    except OSError:
        pytest.skip("no IPv6 loopback here")
    if scenario == "happy":  # nobody serves it: held, and the agent's bind fails
        held = rt.hold_unserved_loopback([port])
        try:
            assert len(held) == 1
            agent = _socket.socket(_socket.AF_INET6, _socket.SOCK_STREAM)
            agent.setsockopt(_socket.IPPROTO_IPV6, _socket.IPV6_V6ONLY, 1)
            with pytest.raises(OSError):
                agent.bind(("::1", port))
            agent.close()
            with pytest.raises(OSError):
                _socket.create_connection(("::1", port), timeout=2)  # refused: nothing listens
        finally:
            for sock in held:
                sock.close()
    elif scenario == "sad":  # served (pasta's listener): left alone
        server = _socket.socket(_socket.AF_INET6, _socket.SOCK_STREAM)
        server.setsockopt(_socket.IPPROTO_IPV6, _socket.IPV6_V6ONLY, 1)
        server.bind(("::1", port))
        server.listen()
        try:
            assert rt.hold_unserved_loopback([port]) == []
        finally:
            server.close()
    else:
        assert rt.hold_unserved_loopback([]) == []


def test_check_model_effort(scenario):
    if scenario == "happy":
        for argv in (["claude", "--model", "opus", "--effort", "max"], ["codex", "--model", "gpt-5-codex", "--effort",
                     "minimal"], ["opencode", "--model", "anthropic/claude-sonnet-5-5"], ["claude"],
                     ["codex", "--model", "gpt-6-sol", "--effort", "ultra"], ["codex", "--effort", "max"]):
            s.check_model_effort(s.parse_args(argv))
    elif scenario == "sad":
        for argv, text in ((["claude", "--effort", "minimal"], "one of low, medium, high, xhigh, max"),
                           (["codex", "--effort", "persistent"], "one of none, minimal, low, medium, high, xhigh, max, "
                                                                 "ultra"),
                           (["opencode", "--effort", "high"], "sets its effort per model"),
                           (["claude", "--model", "opus --dangerously-skip-permissions"], "expects a model name"),
                           (["claude", "--model", "opus", "--", "--model", "sonnet"], "given twice"),
                           (["claude", "--effort", "high", "--", "--effort=low"], "given twice")):
            with pytest.raises(ValueError, match=text):
                s.check_model_effort(s.parse_args(argv))
        # a listed model's own levels (the table of cloud models): warned, passed on - the agent decides
        for argv, text in ((["claude", "--model", "claude-opus-4-6", "--effort", "xhigh"],
                            "claude-opus-4-6 in Claude Code is one of low, medium, high, max"),
                           (["claude", "--model", "claude-haiku-4-5", "--effort", "low"], "has no effort levels")):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                s.check_model_effort(s.parse_args(argv))
            assert "warning" in err.getvalue() and text in err.getvalue()
    else:
        a = s.parse_args(["claude", "--model", "opus"])
        a.llm = "gpu"
        with pytest.raises(ValueError, match="--llm NAME:MODEL"):
            s.check_model_effort(a)
        s.check_model_effort(s.parse_args(["claude", "--", "--model", "sonnet"]))  # the agent's own, alone: fine


def test_model_effort_args(scenario):
    if scenario == "happy":
        assert s.model_effort_args(s.parse_args(["claude", "--model", "fable", "--effort", "xhigh"])) == [
            "--model", "fable", "--effort", "xhigh"]
        assert s.model_effort_args(s.parse_args(["codex", "--model", "gpt-5-codex", "--effort", "high"])) == [
            "--model", "gpt-5-codex", "-c", "model_reasoning_effort=high"]
    elif scenario == "sad":
        assert s.model_effort_args(s.parse_args(["opencode", "--model", "ollama/qwen3"])) == ["--model", "ollama/qwen3"]
    else:
        assert s.model_effort_args(s.parse_args(["claude"])) == []


def test_check_show_thinking(scenario):
    if scenario == "happy":
        for argv in (["claude", "--show-thinking", "on"], ["codex", "--show-thinking", "off"], ["qwen"]):
            s.check_show_thinking(s.parse_args(argv))
    elif scenario == "sad":
        with pytest.raises(ValueError, match="Qwen Code 0.26.4 has no setting for it"):
            s.check_show_thinking(s.parse_args(["qwen", "--show-thinking", "on"]))
    else:
        with pytest.raises(ValueError, match="given twice"):
            s.check_show_thinking(s.parse_args(["codex", "--show-thinking", "on", "--", "-c",
                                                "hide_agent_reasoning=true"]))


def test_thinking_shown(scenario):
    if scenario == "happy":
        assert s.thinking_shown(s.parse_args(["hermes", "--show-thinking", "on"])) is True
    elif scenario == "sad":
        assert s.thinking_shown(s.parse_args(["qwen", "--show-thinking", "on"])) is None  # (refused before)
    else:
        a = s.parse_args(["goose", "--show-thinking", "off"])
        assert s.thinking_shown(a) is False
        a.helper_of = "lead"
        assert s.thinking_shown(a) is None, "a helper keeps its own default"


def test_thinking_args(scenario):
    if scenario == "happy":
        assert s.thinking_args(s.parse_args(["claude", "--show-thinking", "on"])) == [
            "--settings", '{"showThinkingSummaries": true}']
        assert s.thinking_args(s.parse_args(["codex", "--show-thinking", "on"])) == [
            "-c", "hide_agent_reasoning=false", "-c", "show_raw_agent_reasoning=true"]
    elif scenario == "sad":
        assert s.thinking_args(s.parse_args(["opencode", "--show-thinking", "on"])) == []  # its kv.json instead
    else:
        assert s.thinking_args(s.parse_args(["claude"])) == []


def test_thinking_plan(scenario):
    if scenario == "happy":
        plan = s.thinking_plan(s.parse_args(["goose", "--show-thinking", "on"]))
        assert plan["value"] == "on" and plan["agent_default"] == "off" and "GOOSE_CLI_SHOW_THINKING" in plan["switch"]
    elif scenario == "sad":
        plan = s.thinking_plan(s.parse_args(["qwen"]))
        assert plan["switch"] is None and "Ctrl+O" in plan["none"]
    else:
        assert s.thinking_plan(s.parse_args(["codex"]))["value"] is None


def test_opencode2_thinking_apply(scenario):
    if scenario == "happy":
        document = {"session": {"sidebar": "auto"}}
        assert s.opencode2_thinking_apply(True)(document) is True
        assert document == {"session": {"sidebar": "auto", "thinking": "show"}, "mini": {"thinking": "show"}}
    elif scenario == "sad":
        document = {"session": "not an object", "mini": 3}
        assert s.opencode2_thinking_apply(False)(document) is True
        assert document == {"session": {"thinking": "hide"}, "mini": {"thinking": "hide"}}
    else:
        document = {"session": {"thinking": "hide"}, "mini": {"thinking": "hide"}}
        assert s.opencode2_thinking_apply(False)(document) is False  # nothing to change: the file is not rewritten


def test_pi_thinking_apply(scenario):
    if scenario == "happy":
        document = {"theme": "dark"}
        assert s.pi_thinking_apply(False)(document) is True and document == {"theme": "dark",
                                                                             "hideThinkingBlock": True}
    elif scenario == "sad":
        document = {"hideThinkingBlock": "yes"}
        assert s.pi_thinking_apply(True)(document) is True and document["hideThinkingBlock"] is False
    else:
        assert s.pi_thinking_apply(True)({"hideThinkingBlock": False}) is False


def test_home_thinking(scenario, tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()
    if scenario == "happy":
        s.home_thinking(home, "opencode2", True)
        assert json.loads((home / ".config/opencode/cli.json").read_text())["session"] == {"thinking": "show"}
    elif scenario == "sad":
        (home / ".pi/agent").mkdir(parents=True)
        (home / ".pi/agent/settings.json").write_text("[1]")
        s.home_thinking(home, "pi", True)  # not an object: left as it is, and said
        assert (home / ".pi/agent/settings.json").read_text() == "[1]"
        assert "unchanged" in capsys.readouterr().err
    else:
        (home / ".pi/agent").mkdir(parents=True)
        (home / ".pi/agent/settings.json").write_text(json.dumps({"hideThinkingBlock": True}))
        before = (home / ".pi/agent/settings.json").stat().st_mtime_ns
        s.home_thinking(home, "pi", False)
        assert (home / ".pi/agent/settings.json").stat().st_mtime_ns == before


def test_nanobot_note_skill(scenario, tmp_path):
    staging = tmp_path / "kits"
    staging.mkdir()
    if scenario == "happy":
        mounts = s.nanobot_note_skill(staging, [], "NOTE")
        assert mounts == [(staging / "skills", "/root/.nanobot/workspace/skills")]
        assert (staging / "skills/sandbox-ai-network/SKILL.md").read_text().endswith("\n---\n\nNOTE\n")
    elif scenario == "sad":
        (staging / "skills").mkdir()
        (staging / "skills/sandbox-ai-network").write_text("a file where the skill goes")
        s.nanobot_note_skill(staging, [], "NOTE")
        assert (staging / "skills/sandbox-ai-network/SKILL.md").is_file()
    else:
        mounts = [(staging / "skills", "/root/.nanobot/workspace/skills")]
        assert s.nanobot_note_skill(staging, mounts, "NOTE") == mounts  # the kits' mount already there: not twice


def test_opencode_thinking(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    if scenario == "happy":
        s.opencode_thinking(home, True)
        assert json.loads((home / s.OPENCODE_KV).read_text()) == {"thinking_mode": "show"}
    elif scenario == "sad":
        (home / s.OPENCODE_KV).parent.mkdir(parents=True)
        (home / s.OPENCODE_KV).write_text("not json")
        s.opencode_thinking(home, False)  # a file it cannot read is left as it is
        assert (home / s.OPENCODE_KV).read_text() == "not json"
    else:
        (home / s.OPENCODE_KV).parent.mkdir(parents=True)
        (home / s.OPENCODE_KV).write_text(json.dumps({"theme": "x", "thinking_mode": "hide"}))
        s.opencode_thinking(home, False)
        assert json.loads((home / s.OPENCODE_KV).read_text()) == {"theme": "x", "thinking_mode": "hide"}


def test_a_refresh_written_while_the_login_is_synced_is_not_missed(tmp_path, monkeypatch):
    """Regression (seen as a flaky test under load): the watcher took the files' signature after a sync, so a
    refresh the agent wrote while that sync ran was counted as seen and never written back; with refresh-token
    reuse detection the next start then used a dead token."""
    home, pair, state, soon = sync_fixture(tmp_path, monkeypatch)
    host, sandbox = pair
    real, raced = s.claude_login_sync, []

    def racing(*args):
        result = real(*args)
        if not raced:  # the agent refreshes just as this first sync finishes
            raced.append(1)
            claude_credentials(sandbox, soon + 1000, refresh="rotated-during-sync")
        return result
    monkeypatch.setattr(s, "claude_login_sync", racing)
    stop = threading.Event()
    watcher = threading.Thread(target=s.watch_claude_login, args=(home, pair, state, stop, 0.01))
    watcher.start()
    try:
        deadline = time.monotonic() + 10
        while s.claude_oauth(host)["refreshToken"] != "rotated-during-sync" and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        stop.set()
        watcher.join(10)
    assert raced and s.claude_oauth(host)["refreshToken"] == "rotated-during-sync"


def package_fixture(tmp_path, monkeypatch):
    """A ready-made package (a .pyz) and the copy it was unpacked to, with this launcher inside the copy."""
    package = tmp_path / "dl" / "sandbox-ai.pyz"
    package.parent.mkdir()
    package.write_bytes(b"#!/bin/sh\n")
    copy = tmp_path / "cache" / "sandbox-ai" / "pyz" / "1.0-abc"
    (copy / "sandbox").mkdir(parents=True)
    monkeypatch.setattr(s, "HERE", copy / "sandbox")
    monkeypatch.setenv("SANDBOX_AI_PACKAGE", str(package))
    monkeypatch.setenv("SANDBOX_AI_PACKAGE_COPY", str(copy))
    return package, copy


def test_package_paths(scenario, tmp_path, monkeypatch):
    """Review finding: the .pyz or AppImage a launcher runs from (and its copy) come from the boot's variables,
    each only for what it claims."""
    package, copy = package_fixture(tmp_path, monkeypatch)
    if scenario == "happy":
        assert [path for path, _ in s.package_paths()] == [copy, package]
    elif scenario == "sad":  # a copy that does not hold this launcher (an inherited variable): nothing counts
        monkeypatch.setattr(s, "HERE", tmp_path / "installed" / "sandbox")
        assert s.package_paths() == []
        monkeypatch.delenv("SANDBOX_AI_PACKAGE_COPY")
        assert s.package_paths() == []
    else:  # relative, missing or not a file/folder: ignored, the copy still counts
        for value in ("sandbox-ai.pyz", str(tmp_path / "missing.pyz"), "/dev/null"):
            monkeypatch.setenv("SANDBOX_AI_PACKAGE", value)
            assert [path for path, _ in s.package_paths()] == [copy]


def test_check_package_location(scenario, tmp_path, monkeypatch):
    """Review finding (HIGH): a workspace, rw mount or --state-dir holding the package lets the agent rewrite it.
    You decide: given, and the warning says so (and where to move the package)."""
    package, copy = package_fixture(tmp_path, monkeypatch)
    said = []
    if scenario == "happy":
        assert s.check_package_location(tmp_path / "project", "Workspace", warn=said.append) is None
        assert s.check_package_location(copy.parent.parent / "other", "--mount", warn=said.append) is None
        assert said == []
    elif scenario == "sad":
        assert re.search(r"Workspace .* contains .*sandbox-ai.pyz.*code that runs on your host.*read-only.*"
                         r"~/.local/bin", s.check_package_location(package.parent, "Workspace", warn=said.append))
        assert "--mount" in s.check_package_location(package, "--mount", warn=said.append)
        assert re.search("--state-dir .* contains", s.check_package_location(copy.parent, "--state-dir",
                                                                             warn=said.append))
        assert len(said) == 3
    else:  # inside the copy, too; nothing set: nothing said
        assert "lies in" in s.check_package_location(copy / "sandbox", "Workspace", warn=said.append)
        monkeypatch.delenv("SANDBOX_AI_PACKAGE")
        monkeypatch.delenv("SANDBOX_AI_PACKAGE_COPY")
        assert s.check_package_location(package.parent, "Workspace", warn=said.append) is None


# --- security review round 4: every way a host path enters a sandbox ------------------------------------------


def short_dir(prefix):
    """A folder short enough for Unix socket paths (107 bytes)."""
    return Path(tempfile.mkdtemp(prefix=prefix, dir="/tmp"))


def listening_socket(path):
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    listener.listen(1)
    return listener


def test_login_locations(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: tmp_path))
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    found = dict(s.login_locations())
    if scenario == "happy":
        assert "Claude Code" in found[tmp_path / ".claude"] and "Codex" in found[tmp_path / ".codex"]
        assert "OpenCode" in found[tmp_path / ".local/share/opencode"] and tmp_path / ".aws" in found
    elif scenario == "sad":  # a relative variable is no folder
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", "relative/dir")
        assert all("CLAUDE_CONFIG_DIR" not in label for label in dict(s.login_locations()).values())
    else:
        monkeypatch.setenv("CODEX_HOME", str(tmp_path / "elsewhere"))
        assert "CODEX_HOME" in dict(s.login_locations())[tmp_path / "elsewhere"]


def test_own_folders(scenario, tmp_path, monkeypatch):
    """Security finding M2: only sandbox-ai's own internal start of a folder gets it."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    state, data = tmp_path / "state/sandbox-ai", tmp_path / "data/sandbox-ai"
    if scenario == "happy":
        # The plugin installer's own start: the store and its work folder beside it.
        a = s.parse_args(["claude", "--no-plugins", "--state-dir", str(data / "plugins/claude"),
                          "--workspace", str(data / "plugins/.work-abc")])
        assert s.own_folders(a) == [data / "plugins/claude", data / "plugins/.work-abc"]
        # The wizard's persistent HOME of this project (its digest), and a session's own HOME.
        project = tmp_path / "app"
        digest = hashlib.sha256(os.fsencode(str(project))).hexdigest()[:12]
        a = s.parse_args(["codex", "--state-dir", str(state / f"home/app-{digest}"), "--workspace", str(project)])
        assert s.own_folders(a) == [state / f"home/app-{digest}"]
        monkeypatch.setattr(s, "kept_start_dir", lambda a: state / "sessions/web")
        assert state / "sessions/web/home" in s.own_folders(s.parse_args(["codex"]))
    elif scenario == "sad":
        # The same folders for a start that is not theirs: none.
        assert s.own_folders(s.parse_args(["claude", "--state-dir", str(data / "plugins/claude")])) == []
        assert s.own_folders(s.parse_args(["codex", "--state-dir", str(state / "home/app-000000000000"),
                                           "--workspace", str(tmp_path / "app")])) == []
        assert s.own_folders(s.parse_args(["codex", "--mcp-socket-dir", str(tmp_path / "elsewhere/sock")])) == []
    else:  # an MCP server: home/ and work/ beside its socket folder; a team's board for team-NAME
        a = s.parse_args(["codex", "--mcp-socket-dir", str(state / "mcp/team-app/sock")])
        assert s.own_folders(a) == [state / "mcp/team-app/home", state / "mcp/team-app/work",
                                    state / "teams/app/board"]


def test_launcher_trees(scenario, monkeypatch, tmp_path):
    if scenario == "happy":  # run from this checkout: the whole tree (install.sh beside sandbox/)
        assert s.launcher_trees() == [s.HERE, s.HERE.parent]
    elif scenario == "sad":  # a sandbox/ folder elsewhere (a Python package): itself only
        (tmp_path / "sandbox").mkdir()
        monkeypatch.setattr(s, "HERE", tmp_path / "sandbox")
        assert s.launcher_trees() == [tmp_path / "sandbox"]
    else:
        (tmp_path / "sandbox").mkdir()
        (tmp_path / "install.sh").write_text("")
        (tmp_path / "sandbox/agent_sandbox.py").write_text("")
        monkeypatch.setattr(s, "HERE", tmp_path / "sandbox")
        assert s.launcher_trees() == [tmp_path / "sandbox", tmp_path]


def test_in_launcher_tree(scenario):
    if scenario == "happy":
        assert s.in_launcher_tree(s.HERE / "agent_mcp.py") and s.in_launcher_tree(s.HERE.parent / "install.sh")
    elif scenario == "sad":
        assert not s.in_launcher_tree(Path("/usr/bin"))
    else:  # a folder holding it is not in it
        assert not s.in_launcher_tree(s.HERE.parent.parent)


def test_live_socket(scenario):
    directory = short_dir("ls-")
    try:
        if scenario == "happy":
            with listening_socket(directory / "s"):
                assert s.live_socket(directory / "s")
        elif scenario == "sad":  # nothing listens any longer: a stale file
            listening_socket(directory / "s").close()
            assert not s.live_socket(directory / "s")
            assert not s.live_socket(directory / "gone")
        else:  # a datagram socket answers no connect: someone is there
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as datagram:
                datagram.bind(str(directory / "d"))
                assert s.live_socket(directory / "d")
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_socket_state(scenario):
    directory = short_dir("ss-")
    try:
        if scenario == "happy":
            with listening_socket(directory / "s"):
                assert s.socket_state(directory / "s") == "live"
        elif scenario == "sad":
            listening_socket(directory / "s").close()
            assert s.socket_state(directory / "s") == "stale" and s.socket_state(directory / "gone") == "stale"
        else:  # a datagram socket: someone is there; a path no connect can take: not told (the long paths: below)
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as datagram:
                datagram.bind(str(directory / "d"))
                assert s.socket_state(directory / "d") == "live"
            assert s.socket_state("x" * 300) in ("unknown", "stale")
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_sockets_below(scenario):
    directory = short_dir("sb-")
    try:
        (directory / "a/b").mkdir(parents=True)
        if scenario == "happy":
            assert s.sockets_below(directory) == (None, True)
            with listening_socket(directory / "a/b/S.gpg-agent"):
                assert s.sockets_below(directory) == (directory / "a/b/S.gpg-agent", True)
                assert s.sockets_below(directory / "a/b/S.gpg-agent")[0] is not None  # the socket itself
        elif scenario == "sad":  # links are not followed, stale sockets are no way anywhere
            listening_socket(directory / "stale").close()
            (directory / "link").symlink_to("/run")
            assert s.sockets_below(directory) == (None, True)
        else:  # past its budget: not looked at in full
            for index in range(5):
                (directory / f"f{index}").write_text("")
            assert s.sockets_below(directory, entries=3) == (None, False)
            assert s.sockets_below(directory, depth=1) == (None, False)
            assert s.sockets_below(directory / "missing") == (None, True)
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_check_sockets_below(scenario, monkeypatch):
    """Finding H6: a tree with a live socket in it (gpg-agent's, an SSH ControlMaster's ~/.ssh/cm-*) reaches what
    listens there, even read-only. You decide: given, said."""
    directory = short_dir("csb-")
    try:
        if scenario == "happy":
            assert s.check_sockets_below(directory, "--mount") is None
        elif scenario == "sad":
            with listening_socket(directory / "cm-host"):
                said = []
                text = s.check_sockets_below(directory, "--mount", said.append)
                assert said == [text] and re.search("holds the socket .*cm-host.*even through a read-only mount", text)
                assert "is the socket" in s.check_sockets_below(directory / "cm-host", "--mount", said.append)
        else:
            monkeypatch.setattr(s, "SOCKET_SCAN_ENTRIES", 1)
            (directory / "x").write_text("")
            (directory / "y").write_text("")
            said = []
            assert "could not be ruled out" in s.check_sockets_below(directory, "Workspace", said.append)
            assert said
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_sockets_below_looks_through_a_large_repository_in_full():
    """User (2026-11-29): 'warning: Workspace /path/to/sandbox-ai is too large to look through for
    sockets (more than 20000 entries or 12 folders deep)' - their own checkout (worktrees, a virtualenv, research
    folders: about 70000 entries, 15 folders deep). Such a tree is looked through in full now - nothing is skipped -
    and a live socket deep in it is still found."""
    directory = short_dir("sbl-")
    try:
        deep = directory
        for level in range(20):  # deeper than the old 12
            deep = deep / f"d{level}"
        deep.mkdir(parents=True)
        bulk = directory / "bulk"
        bulk.mkdir()
        for index in range(25000):  # more than the old 20000 entries
            (bulk / f"f{index}").touch()
        assert s.sockets_below(directory) == (None, True)
        with listening_socket(deep / "s"):
            assert s.sockets_below(directory) == (deep / "s", True)
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_sockets_below_stats_only_what_may_be_a_socket(monkeypatch):
    """The scan is fast because a listing says each entry's type (d_type): regular files, folders and links are
    never stat()ed one by one - only what may be a socket (a socket, a FIFO, a device, a type the listing does not
    say)."""
    directory = short_dir("sbs-")
    try:
        (directory / "sub").mkdir()
        for index in range(50):
            (directory / "sub" / f"f{index}").touch()
        (directory / "link").symlink_to("/run")
        os.mkfifo(directory / "fifo")
        stated = []
        real = s.os.lstat

        def counting(path, *args, **kwargs):
            stated.append(str(path))
            return real(path, *args, **kwargs)
        monkeypatch.setattr(s.os, "lstat", counting)
        assert s.sockets_below(directory) == (None, True)
        assert stated == [str(directory), str(directory / "fifo")]
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_sockets_below_stops_at_its_time_budget():
    """A tree on a slow file system (a network mount) is not looked through for ever: past SECONDS it says so."""
    directory = short_dir("sbt-")
    try:
        for index in range(3):
            (directory / f"d{index}").mkdir()
        ticks = iter(range(0, 1000, 10))
        assert s.sockets_below(directory, seconds=15, clock=lambda: next(ticks)) == (None, False)
        assert s.sockets_below(directory, seconds=10 ** 6) == (None, True)
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_the_too_large_warning_says_what_to_do(monkeypatch):
    """The warning names how far it looked and what the human can do: look for sockets themselves, or give a smaller
    folder - read-only is no way out (a socket is reached through a read-only mount too)."""
    directory = short_dir("sbw-")
    try:
        monkeypatch.setattr(s, "SOCKET_SCAN_ENTRIES", 1)
        (directory / "x").touch()
        (directory / "y").touch()
        text = s.check_sockets_below(directory, "Workspace", lambda text: None)
        assert "could not be ruled out" in text and f"find {directory} -type s" in text
        assert "smaller folder" in text and "read-only" in text and "12 folders" not in text
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_check_launcher_location(scenario, tmp_path):
    """Review 5 M2: what a sandbox gets writable that lies in or holds the launcher (a checkout, a venv) lets the
    agent change the code that runs on the host. You decide: given, with that warning."""
    tree = tmp_path / "c0de/sandbox-ai"
    said = []
    if scenario == "happy":
        assert s.check_launcher_location(tmp_path / "c0de/other", "--mount", [tree], warn=said.append) is None
        assert s.check_launcher_location(tmp_path / "elsewhere", "--state-dir", [tree], warn=said.append) is None
        assert said == []
    elif scenario == "sad":
        for path, word in ((tmp_path / "c0de", "contains"), (tree / "sandbox", "lies in"), (tree, "is")):
            text = s.check_launcher_location(path, "--mount", [tree], warn=said.append)
            assert said[-1] == text
            assert re.search(f"--mount {re.escape(str(path))} {word} sandbox-ai's own launcher.*the code that runs on "
                             "your host as you.*read-only", text), text
    else:  # the real launcher trees by default; a sibling whose name only begins like it is fine
        assert "own launcher" in s.check_launcher_location(s.HERE.parent, "--state-dir", warn=said.append)
        assert s.check_launcher_location(tmp_path / "c0de/sandbox-ai-other", "--mount", [tree],
                                         warn=said.append) is None


def test_writable_mounts_and_state_dirs_may_not_hold_the_launcher(tmp_path, monkeypatch):
    """Review 5 M2 (PoC mount_launcher_parent.py): --mount PARENT_OF_CHECKOUT:rw and --state-dir were accepted
    silently; now each is given with the warning, read-only without it. The workspace check and check_given_path use
    the same helper."""
    parent = tmp_path / "c0de"
    checkout = parent / "sandbox-ai"
    (checkout / "sandbox").mkdir(parents=True)
    monkeypatch.setattr(s, "launcher_trees", lambda: [checkout / "sandbox", checkout])
    quiet = lambda _text: None  # noqa: E731
    assert any("contains sandbox-ai's own launcher" in text for text in s.check_given_path(parent, "--mount", True,
                                                                                           warn=quiet))
    assert any(re.search("--state-dir .* contains sandbox-ai's own launcher", text)
               for text in s.check_given_path(parent, "--state-dir", True, warn=quiet))
    assert any(re.search("Workspace .* contains sandbox-ai's own launcher", text)
               for text in s.check_workspace_scope(parent, warn=quiet))
    assert not any("launcher" in text for text in s.check_given_path(parent, "--mount", False, warn=quiet))


def test_check_given_path(scenario, tmp_path, monkeypatch):
    """Findings H1/M1: read-only too, a host path in sandbox-ai's own folders hands the agent sandbox-ai itself; you
    decide - given, with the warning, as private ones are."""
    home = tmp_path / "home"
    monkeypatch.setattr(s.Path, "home", classmethod(lambda cls: home))
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PATH", "/usr/bin")
    if scenario == "happy":
        said = []
        s.check_given_path(tmp_path / "project", "--mount", False, warn=said.append)
        assert said == []
        s.check_given_path(home / ".ssh", "--mount", False, warn=said.append)
        assert said and ".ssh" in said[0]
        # The launcher's own files read-only (an MCP helper's script): given as they are, without a warning.
        s.check_given_path(s.HERE / "agent_mcp.py", "--mount", False, warn=said.append)
        assert len(said) == 1
    elif scenario == "sad":
        quiet = lambda _text: None  # noqa: E731
        for path in (home / ".local/share/sandbox-ai", home / ".local", home / ".local/state/sandbox-ai/sessions"):
            assert any(re.search("sandbox-ai's own folder|sandbox-ai's runs", text)
                       for text in s.check_given_path(path, "--mount", False, warn=quiet)), path
        assert any("sandbox-ai's own launcher" in text
                   for text in s.check_given_path(s.HERE / "agent_mcp.py", "--mount", True, warn=quiet))
    else:  # further own folders a start recorded (another XDG_* environment)
        assert any("sandbox-ai's own folder" in text for text in s.check_given_path(
            tmp_path / "elsewhere/sandbox-ai/x", "Workspace", True, warn=lambda _text: None,
            refused=[tmp_path / "elsewhere/sandbox-ai"]))


def test_check_held_both_ways(scenario, tmp_path):
    """Finding L3: a tree inside what the launcher reads (--privacy-rules, a --kit-dir) lets the agent change what
    the launcher reads. You decide: given, said."""
    rules = tmp_path / "rules"
    said = []
    if scenario == "happy":
        assert s.check_held_both_ways([tmp_path / "work"], rules, "--privacy-rules", warn=said.append) is None
    elif scenario == "sad":
        text = s.check_held_both_ways([rules / "sub"], rules, "--privacy-rules", warn=said.append)
        assert said == [text] and re.search("lies inside .*--privacy-rules.*agent can change.*read-only", text)
    else:  # through a link: by where it leads
        rules.mkdir()
        (tmp_path / "link").symlink_to(rules)
        assert "--kit-dir" in s.check_held_both_ways([rules / "claude"], tmp_path / "link", "--kit-dir",
                                                     warn=said.append)


def test_gnupg_socket_dir(scenario, monkeypatch, tmp_path):
    monkeypatch.setattr(s, "_GNUPG_SOCKETS", {})
    if scenario == "happy":
        monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/gpgconf")
        monkeypatch.setattr(s.subprocess, "run", lambda *a, **k: SimpleNamespace(
            returncode=0, stdout="/run/user/1000/gnupg\n"))
        assert s.gnupg_socket_dir() == Path("/run/user/1000/gnupg")
    elif scenario == "sad":  # no gpgconf: nothing, no failure
        monkeypatch.setattr(s.shutil, "which", lambda name: None)
        assert s.gnupg_socket_dir() is None
    else:  # it fails or answers nonsense
        monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/gpgconf")
        monkeypatch.setattr(s.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout="relative\n"))
        assert s.gnupg_socket_dir() is None


def test_read_only_mounts_get_every_check(tmp_path, monkeypatch):
    """Finding H1: --mount ~/.local/share/sandbox-ai:/mnt/x:ro and ~/.local:/mnt/l:ro were accepted silently; now
    given with the warning of what the agent can read there."""
    home = Path.home()
    for path in (home / ".local/share/sandbox-ai", home / ".ssh", tmp_path / "work"):
        path.mkdir(parents=True, exist_ok=True)
    said = collect_warnings(monkeypatch)
    for source in (home / ".local/share/sandbox-ai", home / ".local"):
        del said[:]
        s.validate(s.parse_args(["codex", "--workspace", str(tmp_path / "work"), "--mount", f"{source}:/mnt/x:ro"]))
        assert any(re.search("sandbox-ai's own folder|sandbox-ai's runs", text) for text in said), (source, said)


def test_runs_without_xdg_runtime_dir_are_a_socket_location(tmp_path, monkeypatch):
    """Finding H1: without XDG_RUNTIME_DIR the runs register in XDG_STATE_HOME/sandbox-ai/runs."""
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    folders = [path for path, _ in s.socket_locations()]
    assert s.runs_dir().resolve() in folders and (tmp_path / "state/sandbox-ai/runs").resolve() in folders
    assert (Path.home() / ".local/state/sandbox-ai/runs").resolve() in folders  # the default place too
    assert (Path.home() / ".gnupg").resolve() in folders  # finding H6
    assert "sandbox-ai's runs" in s.check_socket_location((tmp_path / "state/sandbox-ai/runs/codex-1").resolve(),
                                                          "--mount", warn=lambda _text: None)


def test_workspace_below_the_launcher_tree_is_refused():
    """Finding M3: at or below sandbox/ and, from a checkout, below the tree (the app, install.sh, scripts): given
    (you decide), with the warning that the agent can change the code that runs on the host."""
    for path in (s.HERE / "builtin", s.HERE.parent / "projects/sandbox-ai-app", s.HERE.parent / "scripts",
                 s.HERE.parent / "install.sh"):
        assert any("sandbox-ai's own launcher" in text and "the code that runs on your host" in text
                   for text in s.check_workspace_scope(path, warn=lambda _text: None)), path


def test_private_files_and_login_folders_warn(tmp_path, monkeypatch):
    """Findings L1/H5: files directly in HOME and the agents' login folders are given with a warning that says what
    they are (the owner's decision: given, not refused)."""
    home = Path.home()
    home.mkdir(exist_ok=True)
    for name in (".bashrc", ".gitconfig", ".netrc", ".claude.json", ".other"):
        (home / name).write_text("")
    (home / ".claude").mkdir()
    said = []
    for name, words in ((".bashrc", "shell"), (".gitconfig", "Git"), (".netrc", "credentials"),
                        (".claude.json", "Claude Code"), (".other", "a file of your HOME")):
        text = s.check_private_location(home / name, "Workspace", said.append)
        assert text and words in text, (name, text)
    assert "Claude Code's folder" in s.check_private_location(home / ".claude", "--mount", said.append)
    assert s.check_private_location(home / "project", "Workspace", said.append) is None


def test_workspace_checks_record_own_folders(tmp_path):
    """Finding L2: a later workspace add refuses sandbox-ai's own folders as this start saw them."""
    checks = s.workspace_checks(exposure_args(tmp_path), tmp_path / "session")
    assert str((Path.home() / ".config/sandbox-ai").resolve()) in checks["own_folders"]
    # Review 6, L-1: and the launcher this start runs, and its package (none here).
    assert checks["launcher"] == [str(path) for path in s.launcher_trees()] and checks["packages"] == []


def test_review6_launcher_trees_of_a_venv_install(monkeypatch, tmp_path):
    """Review 6, L-2: installed with pip into a virtualenv, the environment is a launcher tree: its bin/ holds the
    sandbox-ai entry script (a --mount VENV/bin:rw would let the agent rewrite it); installed with pip --user, the
    user's script folder. A venv that merely runs the launcher of a checkout is not."""
    venv = tmp_path / "venv"
    here = venv / "lib/python3.12/site-packages/sandbox"
    here.mkdir(parents=True)
    (venv / "bin").mkdir()
    monkeypatch.setattr(s, "HERE", here)
    monkeypatch.setattr(s.sys, "prefix", str(venv))
    monkeypatch.setattr(s.sys, "base_prefix", "/usr")
    assert s.launcher_trees() == [here, venv]
    assert "bin lies in sandbox-ai's own launcher" in s.check_launcher_location(venv / "bin", "--mount",
                                                                                warn=lambda _text: None)
    monkeypatch.setattr(s.sys, "prefix", str(tmp_path / "other-venv"))  # another venv runs it: not that one
    assert s.launcher_trees() == [here]
    user_site = tmp_path / "home/.local/lib/python3.12/site-packages"
    (user_site / "sandbox").mkdir(parents=True)
    monkeypatch.setattr(s, "HERE", user_site / "sandbox")
    import site
    import sysconfig
    monkeypatch.setattr(site, "getusersitepackages", lambda: str(user_site))
    monkeypatch.setattr(sysconfig, "get_path", lambda name, scheme=None: str(tmp_path / "home/.local/bin"))
    assert s.launcher_trees() == [user_site / "sandbox", tmp_path / "home/.local/bin"]


def test_control_peer_refused(scenario):
    """Finding H1 (defence in depth): a peer whose pid shows in the sandbox's PID namespace is refused."""
    left, right = socket.socketpair(socket.AF_UNIX)
    with left, right:
        if scenario == "happy":  # outside a sandbox's namespace (tests): nothing refused; its own pid neither
            assert rt.control_peer_refused(left) is None
            assert rt.control_peer_refused(left, sandboxed=True) is None
        elif scenario == "sad":  # another process of the sandbox
            child = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE,
                                     pass_fds=(right.fileno(),))
            try:
                # The peer of the pair is this process; a peer of another pid stands in through a fake.
                fake = SimpleNamespace(getsockopt=lambda *a: struct.pack("3i", child.pid, 0, 0))
                assert "may not use the control socket" in rt.control_peer_refused(fake, sandboxed=True)
            finally:
                child.stdin.close()
                child.wait(5)
        else:  # outside the namespace: pid 0, the human's CLI
            fake = SimpleNamespace(getsockopt=lambda *a: struct.pack("3i", 0, 1000, 1000))
            assert rt.control_peer_refused(fake, sandboxed=True) is None
            broken = SimpleNamespace(getsockopt=Mock(side_effect=OSError("gone")))
            assert "cannot be told" in rt.control_peer_refused(broken, sandboxed=True)


def test_detached_root(scenario, tmp_path):
    if scenario == "happy":  # '..' of a tree's root is itself (as a detached clone's is)
        fd = os.open("/", os.O_PATH | os.O_DIRECTORY)
        try:
            assert rt.detached_root(fd)
        finally:
            os.close(fd)
    elif scenario == "sad":  # a host directory leads to its parent
        fd = os.open(tmp_path, os.O_PATH | os.O_DIRECTORY)
        try:
            assert not rt.detached_root(fd)
        finally:
            os.close(fd)
    else:
        assert not rt.detached_root(987654)


def test_control_server_survives_a_failing_request_and_refuses_sandbox_peers(tmp_path, monkeypatch):
    """Round 4: a thread that cannot be started (the pids limit) refuses that request; the socket keeps serving. And
    a peer inside the sandbox's PID namespace is refused (sandboxed)."""
    directory = short_dir("cs-")
    stop = threading.Event()
    relays = rt.McpRelays(run_dir=directory / "relays", live=True)

    def no_thread(*args, **kwargs):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(relays, "attach", no_thread)
    monkeypatch.setattr(rt, "detached_root", lambda fd: True)
    network = rt.RuntimeNetwork({}, None, lambda script: None)
    thread = threading.Thread(target=rt.control_server, args=(directory / "c.sock", network, stop, [], None, None,
                                                              relays), daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not (directory / "c.sock").exists() and time.monotonic() < deadline:
        time.sleep(0.02)

    def ask(request, fds=()):
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(10)
            client.connect(str(directory / "c.sock"))
            data = json.dumps(request).encode() + b"\n"
            if fds:
                socket.send_fds(client, [data], list(fds))
            else:
                client.sendall(data)
            return json.loads(client.makefile().readline())
    try:
        fd = os.open(directory, os.O_PATH | os.O_DIRECTORY)
        try:
            answer = ask({"op": "mcp-open", "name": "web", "relay": {"server": "web"}}, [fd])
        finally:
            os.close(fd)
        assert not answer["ok"] and "thread" in answer["error"]
        assert ask({"op": "show"})["ok"], "still serving"
    finally:
        stop.set()
        thread.join(5)
        shutil.rmtree(directory, ignore_errors=True)
    # The same socket in a sandbox: this process's own pid passes, another's would not (test_control_peer_refused).
    directory = short_dir("cs-")
    stop = threading.Event()
    monkeypatch.setattr(rt, "control_peer_refused", lambda connection, sandboxed=None: "process 7 of the sandbox "
                        "may not use the control socket" if sandboxed else None)
    thread = threading.Thread(target=rt.control_server, args=(directory / "c.sock", network, stop),
                              kwargs={"sandboxed": True}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not (directory / "c.sock").exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    try:
        with socket.socket(socket.AF_UNIX) as client:  # refused before it reads anything
            client.settimeout(10)
            client.connect(str(directory / "c.sock"))
            answer = json.loads(client.makefile().readline())
        assert not answer["ok"] and "may not use the control socket" in answer["error"]
    finally:
        stop.set()
        thread.join(5)
        shutil.rmtree(directory, ignore_errors=True)


def test_relay_connect_never_holds_the_lock(tmp_path):
    """Round 4 (HIGH): a server that takes no connections (its backlog full) must not hold up close() or add():
    the relay connects with a timeout, without its lock."""
    directory = short_dir("rc-")
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(directory / "server.sock"))
    listener.listen(0)
    fillers = []
    try:
        for _ in range(8):  # fill the backlog: the next connect waits
            filler = socket.socket(socket.AF_UNIX)
            filler.setblocking(False)
            try:
                filler.connect(str(directory / "server.sock"))
            except BlockingIOError:
                pass
            fillers.append(filler)
        relay = rt.McpRelay(None, os.open(directory, os.O_PATH | os.O_DIRECTORY))
        errors = []

        def connect():
            try:
                relay.connect()
            except OSError as exc:
                errors.append(exc)
        worker = threading.Thread(target=connect, daemon=True)
        started = time.monotonic()
        worker.start()
        time.sleep(0.3)
        pair = socket.socketpair()
        fillers += pair
        assert relay.add(pair[0]) is True and time.monotonic() - started < 2, "add() was not held up"
        assert relay.close() is True
        worker.join(rt.MCP_CONNECT_SECONDS + 5)
        assert not worker.is_alive()
    finally:
        for filler in fillers:
            filler.close()
        listener.close()
        shutil.rmtree(directory, ignore_errors=True)


def test_update_json_defaults_keeps_the_mode(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "c.json").write_text("{}")
    (home / "c.json").chmod(0o640)
    s.update_json_defaults(home, "c.json", lambda d: d.setdefault("k", 1) == 1, keep_mode=True)
    assert stat.S_IMODE((home / "c.json").stat().st_mode) == 0o640
    s.update_json_defaults(home, "c.json", lambda d: d.setdefault("j", 1) == 1)
    assert stat.S_IMODE((home / "c.json").stat().st_mode) == 0o600


def test_stores_and_other_starts_folders_are_refused_for_any_start(tmp_path, monkeypatch):
    """Finding M2: the plugin store is said also for a codex start or one with --no-plugins, and another session's
    HOME, an MCP server's HOME or a login's staging folder is no start's but its own: given to another (you decide),
    with the warning."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    state, data = tmp_path / "state/sandbox-ai", tmp_path / "data/sandbox-ai"
    for path in (data / "plugins/claude/x", state / "sessions/other/home", state / "mcp/demo/home",
                 data / "auth/.login-claude-a/home", tmp_path / "work"):
        path.mkdir(parents=True, exist_ok=True)
        path.chmod(0o700)  # (each a HOME: 0700, as sandbox-ai makes them)
    for options in (["codex", "--workspace", str(data / "plugins/claude/x")],
                    ["claude", "--no-plugins", "--workspace", str(data / "plugins/claude/x")],
                    ["codex", "--workspace", str(tmp_path / "work"), "--state-dir", str(state / "sessions/other/home")],
                    ["codex", "--workspace", str(tmp_path / "work"), "--mount", f"{state / 'mcp/demo/home'}:/mnt/h:ro"],
                    ["codex", "--workspace", str(tmp_path / "work"), "--state-dir",
                     str(data / "auth/.login-claude-a/home")]):
        said = collect_warnings(monkeypatch)  # you decide: given, and said
        s.validate(s.parse_args(options))
        assert any(re.search("sandbox-ai's own folder|plugin store", text) for text in said), (options, said)


def test_project_directory(scenario, tmp_path, monkeypatch):
    """The directory you are in decides, when it holds a project configuration: it is the project (/work and the
    file that applies) and what --workspace names follows it. The mix-up of 2026-11-08: a start in the development
    checkout with --workspace of the publishing copy gave that copy as /work, and its project file was never read."""
    here, other = tmp_path / "project", tmp_path / "other"
    (here / "sub").mkdir(parents=True)
    other.mkdir()
    (here / s.CONFIG_NAME).write_text('{"version": 1, "agent": "claude"}')
    monkeypatch.chdir(here)
    monkeypatch.setenv("PWD", str(here))
    if scenario == "happy":
        a = s.parse_args(["claude", "--workspace", str(other)])
        assert a.cwd_project == str(here) and a.workspaces == [str(here), str(other)] and a.workspace == str(here)
    elif scenario == "sad":
        # Nothing takes a project over: no project file here, or the options say the workspaces are as given.
        monkeypatch.chdir(here / "sub")
        monkeypatch.setenv("PWD", str(here / "sub"))
        assert s.parse_args(["claude", "--workspace", str(other)]).workspaces == [str(other)]
        monkeypatch.chdir(here)
        monkeypatch.setenv("PWD", str(here))
        for extra in (["--workspaces-as-given"], ["--no-config"], ["--config", str(here / s.CONFIG_NAME)]):
            assert s.parse_args(["claude", "--workspace", str(other), *extra]).workspaces == [str(other)], extra
    else:
        # Already the main workspace, or no --workspace at all: nothing changes, and it is never listed twice.
        assert s.parse_args(["claude", "--workspace", f"{here},{other}"]).workspaces == [str(here), str(other)]
        assert s.parse_args(["claude", "--workspace", str(here)]).cwd_project is None
        assert s.parse_args(["claude"]).workspaces == [str(here)]
        # Review 5 (correctness M1): the directory named again in another spelling is listed once ("Workspaces must
        # not overlap: X and X" before); a folder in it or one holding it is what the user chose: their order stands.
        a = s.parse_args(["claude", "--workspace", f"{other},."])
        assert a.cwd_project == str(here) and a.workspaces == [str(here), str(other)]
        for named in (f"{here}/", f"../{here.name}", "sub", str(tmp_path), f"{other},sub"):
            a = s.parse_args(["claude", "--workspace", named])
            assert a.cwd_project is None and a.workspaces == named.split(","), named


def test_cgroup_limited(scenario, tmp_path):
    if scenario == "happy":
        (tmp_path / "pids.max").write_text("4096\n")
        assert s.cgroup_limited(tmp_path)
    elif scenario == "sad":
        assert not s.cgroup_limited(tmp_path / "absent")  # nothing to read
    else:
        for name in ("memory.max", "cpu.max", "pids.max"):
            (tmp_path / name).write_text("max 100000\n" if name == "cpu.max" else "max\n")
        assert not s.cgroup_limited(tmp_path)  # every controller unlimited


def test_cgroup_pairs(scenario, tmp_path):
    if scenario == "happy":
        (tmp_path / "cpu.stat").write_text("usage_usec 5\nnr_periods 2\n")
        assert s.cgroup_pairs(tmp_path / "cpu.stat") == {"usage_usec": 5, "nr_periods": 2}
    elif scenario == "sad":
        assert s.cgroup_pairs(tmp_path / "absent") == {}
    else:
        (tmp_path / "x").write_text("a\nb x\nc 3\n\n")
        assert s.cgroup_pairs(tmp_path / "x") == {"c": 3}


def test_cpu_state(scenario, tmp_path):
    (tmp_path / "cpu.stat").write_text("usage_usec 10\nnr_periods 4\nnr_throttled 1\nthrottled_usec 7\n")
    if scenario == "happy":
        (tmp_path / "cpu.max").write_text("150000 100000\n")
        assert s.cpu_state(tmp_path) == {"usage_usec": 10, "nr_periods": 4, "nr_throttled": 1, "throttled_usec": 7,
                                         "limit": 1.5}
    elif scenario == "sad":
        (tmp_path / "cpu.stat").write_text("")
        assert s.cpu_state(tmp_path) is None  # no cpu controller
    else:
        (tmp_path / "cpu.max").write_text("100000 0\n")  # a broken period: no limit, no error
        assert s.cpu_state(tmp_path)["limit"] == 0.0


def test_pids_state(scenario, tmp_path):
    if scenario == "happy":
        (tmp_path / "pids.current").write_text("12\n")
        (tmp_path / "pids.max").write_text("64\n")
        assert s.pids_state(tmp_path) == {"current": 12, "limit": 64}
    elif scenario == "sad":
        assert s.pids_state(tmp_path) is None
    else:
        (tmp_path / "pids.current").write_text("3\n")
        (tmp_path / "pids.max").write_text("max\n")
        assert s.pids_state(tmp_path) == {"current": 3, "limit": 0}


def test_cpu_usage(scenario):
    before = {"usage_usec": 0, "nr_periods": 0, "nr_throttled": 0, "throttled_usec": 0, "limit": 2.0}
    after = {"usage_usec": 2_000_000, "nr_periods": 10, "nr_throttled": 5, "throttled_usec": 9, "limit": 2.0}
    if scenario == "happy":
        assert s.cpu_usage(before, after, 1.0, host_cpus=4) == {"cpus": 2.0, "percent": 100.0, "limit": 2.0,
                                                                "host_cpus": 4, "throttled_percent": 50.0,
                                                                "throttled_usec": 9}
    elif scenario == "sad":
        assert s.cpu_usage(None, after, 1.0) is None and s.cpu_usage(before, after, 0) is None
    else:
        same = dict(before)
        assert s.cpu_usage(same, same, 1.0, host_cpus=4)["throttled_percent"] == 0.0  # no periods: no division


# --- macOS support, stage 2 (more in test_macos_host.py) ----------------------------------------------------------

def test_procinfo(scenario):
    """The process helper (procinfo.py) is loaded once and reads this process as /proc shows it."""
    info = s.procinfo()
    assert info is s.procinfo()
    pid = {"happy": os.getpid(), "sad": 2 ** 22 + 9, "edge": os.getppid()}[scenario]
    assert (info.start_time(pid) is None) is (scenario == "sad")
    assert s.process_start(pid) == info.start_time(pid)


def test_on_machine(scenario, monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "linux" if scenario == "edge" else "darwin")
    argv = ["claude", *(["--podman-url", "ssh://core@vm/run/podman.sock"] if scenario == "sad" else [])]
    assert s.on_machine(s.parse_args(argv)) is (scenario == "happy")


def test_machine_host(scenario, monkeypatch):
    value = {"happy": None, "sad": "::1", "edge": "10.0.2.2"}[scenario]
    if value:
        monkeypatch.setenv("SANDBOX_AI_MACHINE_HOST", value)
    else:
        monkeypatch.delenv("SANDBOX_AI_MACHINE_HOST", raising=False)
    if scenario == "sad":
        with pytest.raises(ValueError, match="IPv4"):
            s.machine_host()
    else:
        assert s.machine_host() == (value or s.MACHINE_HOST)


def test_machine_record(scenario, monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    record = {"happy": {"backend": "podman"}, "sad": {"backend": "bwrap"},
              "edge": {"backend": "podman", "podman_url": "unix:///x"}}[scenario]
    assert s.machine_record(record) is (scenario == "happy")


def test_run_container(scenario):
    if scenario == "happy":
        assert s.run_container({"pod": "agent-claude-1"}) == "agent-claude-1-agent"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no Podman container"):
            s.run_container({"pod": "../x", "container": "$(id)"})
    else:
        assert s.run_container({"pod": "agent-claude-1", "container": "vpn-pod-agent"}) == "vpn-pod-agent"


def test_machine_exec(scenario):
    record = {"pod": "agent-claude-1", "podman_url": "unix:///run/p.sock" if scenario == "edge" else None}
    command = s.machine_exec(record, ["--internal-attach-probe", s.ATTACH_SOCKET], interactive=scenario != "sad")
    assert command[-6:] == ["/usr/bin/python3", "-I", "-S", "/sandbox/runtime.py", "--internal-attach-probe",
                            s.ATTACH_SOCKET]
    assert ("--interactive" in command) is (scenario != "sad")
    assert (command[1:4] == ["--remote", "--url", "unix:///run/p.sock"]) is (scenario == "edge")


def test_connect_relay(scenario, tmp_path):
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(tmp_path / "real.sock"))
    server.listen(1)
    path = {"happy": tmp_path / "real.sock", "sad": tmp_path / "link.sock", "edge": tmp_path / "plain"}[scenario]
    if scenario == "sad":
        path.symlink_to(tmp_path / "real.sock")
    if scenario == "edge":
        path.write_text("")
    with socket.socket(socket.AF_UNIX) as client:
        if scenario == "happy":
            rt.connect_relay(client, str(path))
        else:
            with pytest.raises(OSError):
                rt.connect_relay(client, str(path))
    server.close()


def test_attach_probe(scenario, tmp_path):
    path = tmp_path / "attach.sock"
    if scenario != "sad":
        server = socket.socket(socket.AF_UNIX)
        server.bind(str(path))
        server.listen(1)
        if scenario == "edge":
            server.close()  # the file stays, nobody listens
    assert rt.attach_probe(str(path)) == (0 if scenario == "happy" else 1)


def test_exec_token(scenario, tmp_path):
    token = tmp_path / "exec.token"
    token.write_text({"happy": "ab" * 32 + "\n", "sad": "not a token", "edge": "ab"}[scenario])
    assert rt.exec_token(token) == ("ab" * 32 if scenario == "happy" else None)
    assert rt.exec_token(None) is None and rt.exec_token(tmp_path / "missing") is None


def test_control_client(scenario, tmp_path):
    path = tmp_path / "c.sock"
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen(1)

    def serve():
        connection, _ = server.accept()
        with connection:
            line = connection.makefile("rb").readline()
            connection.sendall(json.dumps({"ok": True, "got": json.loads(line)}).encode() + b"\n")
    thread = threading.Thread(target=serve, daemon=True)
    request = {"happy": b'{"op": "show"}\n', "sad": b'{"op": "show"}', "edge": b"x" * ((4 << 20) + 10) + b"\n"}[scenario]
    out = io.BytesIO()
    if scenario == "happy":
        thread.start()
        assert rt.control_client(io.BytesIO(request), out, paths=[tmp_path / "missing", path]) == 0
        assert json.loads(out.getvalue()) == {"ok": True, "got": {"op": "show"}}
        thread.join(5)
    else:
        assert rt.control_client(io.BytesIO(request), out, paths=[path]) == 2 and out.getvalue() == b""
    server.close()
