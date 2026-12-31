"""Happy/sad/edge contracts of the launcher's swap and podman machine size functions (0.2.90: --swap, and a Mac
whose podman machine VM is smaller than a start asks for). The behaviour across backends: tests/test_swap_090.py."""
import os  # noqa: F401
import subprocess  # noqa: F401
from types import SimpleNamespace

import pytest  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, s, scenario,
)

GIB = 1 << 30
VM = {"Name": "podman-machine-default", "State": "running", "Resources": {"CPUs": 4, "Memory": 8192}}


@pytest.fixture(autouse=True)
def eight_cpus(monkeypatch):
    monkeypatch.setattr(s.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(s, "user_manager_running", lambda: True)
    monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"cpu", "memory", "pids"})


def test_swap_limit(scenario):
    if scenario == "happy":
        assert s.swap_limit({"memory": "8g"}) == "8g" and s.swap_limit({"memory": "8g", "swap": "1g"}) == "1g"
    elif scenario == "sad":
        assert s.swap_limit({}) is None  # no memory limit, no --swap: nothing to set
    else:
        assert s.swap_limit({"memory": "8g", "swap": "none"}) == "max" and s.swap_limit({"swap": "0"}) == "0"


def test_podman_memory_swap(scenario):
    if scenario == "happy":
        assert s.podman_memory_swap({"memory": "2g"}) == str(4 * GIB)
    elif scenario == "sad":
        assert s.podman_memory_swap({"swap": "2g"}) is None
    else:
        assert s.podman_memory_swap({"memory": "2g", "swap": "none"}) == "-1"
        assert s.podman_memory_swap({"memory": "2g", "swap": "0"}) == str(2 * GIB)


def test_check_swap(scenario):
    if scenario == "happy":
        s.check_swap(s.parse_args(["codex", "--swap", "1g"]))
    elif scenario == "sad":
        with pytest.raises(ValueError, match="needs a memory limit with Podman"):
            s.check_swap(s.parse_args(["codex", "--memory", "none", "--swap", "1g"]))
    else:
        s.check_swap(s.parse_args(["codex", "--backend", "bwrap", "--memory", "none", "--swap", "1g"]))


def test_mac_memory_mib(scenario, monkeypatch):
    answers = {"happy": SimpleNamespace(stdout="137438953472\n"), "sad": SimpleNamespace(stdout="no\n")}
    if scenario == "edge":
        monkeypatch.setattr(s.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("no sysctl")))
    else:
        monkeypatch.setattr(s.subprocess, "run", lambda *a, **k: answers[scenario])
    assert s.mac_memory_mib() == {"happy": 131072, "sad": None, "edge": None}[scenario]


def test_machine_runs(scenario):
    if scenario == "happy":
        net = SimpleNamespace(running=lambda: {"claude-1": {"name": "web"}, "codex-2": {}})
        assert s.machine_runs(net) == ["codex-2", "web"]
    elif scenario == "sad":
        broken = SimpleNamespace(running=lambda: (_ for _ in ()).throw(OSError("no runtime folder")))
        assert s.machine_runs(broken) == []  # (not listed: the question names none)
    else:
        assert s.machine_runs(SimpleNamespace(running=lambda: {})) == []


def test_machine_room(scenario, monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    if scenario == "happy":
        item = s.machine_room(memory=12 * GIB, machine=VM, runs=["web"], host=(131072, 18))
        assert item["verdict"] == "offered" and item["commands"][1][4] == "13312" and "web" in item["security"]
    elif scenario == "sad":
        assert s.machine_room(memory=4 * GIB, cpus=2, machine=VM) is None  # it has enough
        assert s.machine_room(memory=64 * GIB, machine={"Name": "../x", "Resources": VM["Resources"]}) is None
    else:
        assert s.machine_room(cpus=32, machine=VM, runs=[], host=(131072, 18))["verdict"] == "manual"


def test_machine_room_block(scenario, monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    item = s.machine_room(memory=12 * GIB, machine=VM, runs=["web"] if scenario == "happy" else [],
                          host=(131072, 18) if scenario != "edge" else (8192, 18))
    text = s.machine_room_block(item, "start it again")
    if scenario == "happy":
        assert "What fixes it (copy these lines), then start it again:" in text and "running now: web" in text
    elif scenario == "sad":
        assert "none runs now" in text
    else:
        assert "this Mac has 8 GiB" in text  # manual: why, instead of what it ends


def test_machine_size_fix(scenario, monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    monkeypatch.setattr(s, "podman_machine", lambda runner=None: VM)
    monkeypatch.setattr(s, "machine_runs", lambda: [])
    monkeypatch.setattr(s, "mac_memory_mib", lambda: 131072)
    if scenario == "happy":
        assert s.machine_size_fix(s.parse_args(["claude", "--memory", "12g"]))["id"] == "engine:machine-size"
    elif scenario == "sad":
        assert s.machine_size_fix(s.parse_args(["claude", "--memory", "8g"])) is None
    else:
        assert s.machine_size_fix(s.parse_args(["claude", "--memory", "none"])) is None
        assert s.machine_size_fix(s.parse_args(["claude", "--memory", "12g", "--podman-url",
                                                "unix:///x.sock"])) is None


def test_offer_machine_room(scenario, monkeypatch, capsys):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    monkeypatch.setattr(s, "podman_machine", lambda runner=None: VM)
    monkeypatch.setattr(s, "machine_runs", lambda: [])
    monkeypatch.setattr(s, "mac_memory_mib", lambda: 131072)
    ran = []
    run = lambda command: ran.append(command) or (0, [])  # noqa: E731
    a = s.parse_args(["claude", "--memory", "12g"])
    if scenario == "happy":
        assert s.offer_machine_room(a, terminal=True, read=lambda q: "yes", run=run) and len(ran) == 3
    elif scenario == "sad":
        failing = lambda command: (1, ["Error: VM busy"])  # noqa: E731
        assert not s.offer_machine_room(a, terminal=True, read=lambda q: "y", run=failing)
        assert "failed: Error: VM busy" in capsys.readouterr().err
    else:
        a.dry_run = True  # (a dry run asks nothing and changes nothing)
        assert not s.offer_machine_room(a, terminal=True, read=lambda q: "y", run=run) and ran == []
