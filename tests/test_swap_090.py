"""--swap and `sandbox-ai limits --swap` (0.2.90, the user's "ja" 2026-12-28): the swap a sandbox may use beside its
memory limit, one rule everywhere.

Without --swap a sandbox may swap as much as its memory limit - at the start and during the run, on Linux (Podman,
Bubblewrap's systemd scope, `limits` through systemd or the cgroup files) and on macOS (`podman update` in podman
machine's VM, which before 0.2.90 gave a run changed by `limits --memory` no swap at all). With --swap SIZE the swap
alone is SIZE (Podman: --memory-swap = memory + SIZE; cgroup v2 memory.swap.max and systemd MemorySwapMax = SIZE);
0: no swap; none: no swap limit. An MCP server's own sandbox swaps nothing (security review 2026-12-21, R8-04)."""
import argparse
import importlib.util
import json
from pathlib import Path
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("agent_sandbox_swap_090", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
DSPEC = importlib.util.spec_from_file_location("sandbox_devices_swap_090", ROOT / "sandbox/devices.py")
d = importlib.util.module_from_spec(DSPEC)
DSPEC.loader.exec_module(d)

GIB = 1 << 30


@pytest.fixture(autouse=True)
def eight_cpus(monkeypatch):
    for module in (s, d.module("agent_sandbox")):
        monkeypatch.setattr(module.os, "cpu_count", lambda: 8)
        monkeypatch.setattr(module, "user_manager_running", lambda: True)
        monkeypatch.setattr(module, "delegated_controllers", lambda path=None: {"cpu", "memory", "pids"})


# --- the start ------------------------------------------------------------------------------------------


def test_swap_is_validated_as_a_size_0_or_none():
    assert "swap" not in s.resource_limits(s.parse_args(["codex"]))
    for given, kept in (("2g", "2g"), ("512M", "512m"), ("0", "0"), ("none", "none"), ("NONE", "none")):
        assert s.resource_limits(s.parse_args(["codex", "--swap", given]))["swap"] == kept
    for bad in ("lots", "-1", "2x", "0g", "1.5g", ""):
        with pytest.raises(ValueError, match="--swap expects"):
            s.resource_limits(s.parse_args(["codex", "--swap", bad]))
    assert s.parse_args(["codex", "-sp", "1g"]).swap == "1g"  # the short form


def test_swap_alone_is_as_much_as_the_memory_unless_given():
    limits = s.resource_limits
    assert s.swap_limit(limits(s.parse_args(["codex"]))) == "8g"
    assert s.swap_limit(limits(s.parse_args(["codex", "--swap", "1g"]))) == "1g"
    assert s.swap_limit(limits(s.parse_args(["codex", "--swap", "0"]))) == "0"
    assert s.swap_limit(limits(s.parse_args(["codex", "--swap", "none"]))) == "max"
    assert s.swap_limit(limits(s.parse_args(["codex", "--memory", "none"]))) is None
    assert s.swap_limit(limits(s.parse_args(["codex", "--memory", "none", "--swap", "2g"]))) == "2g"
    # Podman counts memory and swap together.
    assert s.podman_memory_swap(limits(s.parse_args(["codex"]))) == str(16 * GIB)
    assert s.podman_memory_swap(limits(s.parse_args(["codex", "--memory", "4g", "--swap", "1g"]))) == str(5 * GIB)
    assert s.podman_memory_swap(limits(s.parse_args(["codex", "--memory", "4g", "--swap", "0"]))) == str(4 * GIB)
    assert s.podman_memory_swap(limits(s.parse_args(["codex", "--swap", "none"]))) == "-1"
    assert s.podman_memory_swap(limits(s.parse_args(["codex", "--memory", "none"]))) is None


def test_podman_start_says_its_swap(tmp_path):
    def run_of(*argv):
        return s.pod_commands(s.parse_args(["codex", "--workspace", str(tmp_path), *argv]), "p",
                              tmp_path / "session", tmp_path / "home")[1]
    run = run_of("--memory", "2g")
    assert run[run.index("--memory") + 1] == "2g" and run[run.index("--memory-swap") + 1] == str(4 * GIB)
    run = run_of("--memory", "2g", "--swap", "0")
    assert run[run.index("--memory-swap") + 1] == str(2 * GIB)
    run = run_of("--memory", "2g", "--swap", "none")
    assert run[run.index("--memory-swap") + 1] == "-1"
    run = run_of("--memory", "none")
    assert "--memory" not in run and "--memory-swap" not in run


def test_bubblewrap_scope_swap(monkeypatch):
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)

    def properties(*argv):
        prefix = s.limits_prefix(s.parse_args(["codex", "--backend", "bwrap", "--cpus", "none", "--pids", "none",
                                               *argv]))
        return [word for word in prefix if "=" in word]
    assert properties() == ["MemoryMax=8G", "MemorySwapMax=8G"]  # as before: as much as the memory
    assert properties("--swap", "1g") == ["MemoryMax=8G", "MemorySwapMax=1G"]
    assert properties("--swap", "0") == ["MemoryMax=8G", "MemorySwapMax=0"]
    assert properties("--swap", "none") == ["MemoryMax=8G", "MemorySwapMax=infinity"]
    assert properties("--memory", "none", "--swap", "2g") == ["MemorySwapMax=2G"]
    assert properties("--memory", "none") == []


def test_a_swap_limit_without_a_memory_limit_is_refused_with_podman_only():
    with pytest.raises(ValueError, match="needs a memory limit with Podman"):
        s.check_swap(s.parse_args(["codex", "--memory", "none", "--swap", "2g"]))
    s.check_swap(s.parse_args(["codex", "--memory", "none", "--swap", "none"]))
    s.check_swap(s.parse_args(["codex", "--backend", "bwrap", "--memory", "none", "--swap", "2g"]))
    s.check_swap(s.parse_args(["codex", "--swap", "2g"]))


def test_swap_not_delegated_is_left_out_with_a_note(monkeypatch):
    monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"cpu", "pids"})
    limits, notes = s.enforced_limits(s.parse_args(["codex", "--swap", "1g"]))
    assert "swap" not in limits and "memory" not in limits and any("--swap" in note for note in notes)


# --- during the run: Linux ------------------------------------------------------------------------------


def test_limit_properties_keep_the_rule():
    # --memory alone: swap as much again (as before), unless the run has a swap of its own (kept).
    assert d.limit_properties(memory="4g")[0] == ["MemoryMax=4G", "MemorySwapMax=4G"]
    assert d.limit_properties(memory="4g")[1] == {"memory.max": str(4 * GIB), "memory.swap.max": str(4 * GIB)}
    assert d.limit_properties(memory="4g", kept_swap="1g")[0] == ["MemoryMax=4G"]
    assert d.limit_properties(memory="none")[0] == ["MemoryMax=infinity", "MemorySwapMax=infinity"]
    # --swap: the swap alone.
    assert d.limit_properties(swap="1g") == (["MemorySwapMax=1G"], {"memory.swap.max": str(GIB)})
    assert d.limit_properties(swap="0") == (["MemorySwapMax=0"], {"memory.swap.max": "0"})
    assert d.limit_properties(swap="none") == (["MemorySwapMax=infinity"], {"memory.swap.max": "max"})
    assert d.limit_properties(memory="2g", swap="512m")[0] == ["MemoryMax=2G", "MemorySwapMax=512M"]
    with pytest.raises(ValueError, match="--swap expects"):
        d.limit_properties(swap="lots")


def run_world(tmp_path, swap=None, live=None):
    directory = tmp_path / "run"
    directory.mkdir(parents=True)
    if live is not None:
        (directory / d.LIMITS_LIVE).write_text(json.dumps(live))
    record = {"run": "mine", "backend": "podman", "directory": str(directory), "swap": swap}
    cgroup = tmp_path / "cg" / "user.slice" / "libpod-sup.scope"
    cgroup.mkdir(parents=True)
    for name in ("memory.max", "memory.swap.max", "cpu.max", "pids.max"):
        (cgroup / name).write_text("max")
    finder = lambda r: {"cgroup": "/user.slice", "limits": "/user.slice/libpod-sup.scope"}  # noqa: E731
    return record, finder, cgroup


def refused(command, **kwargs):
    return types.SimpleNamespace(returncode=1, stdout="", stderr="")


def test_limits_swap_through_the_cgroup_files_and_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(d.sys, "platform", "linux")
    record, finder, cgroup = run_world(tmp_path)
    d.set_limits(record, swap="1g", finder=finder, runner=refused, out=lambda line: None,
                 cgroup_root=tmp_path / "cg")
    assert (cgroup / "memory.swap.max").read_text() == str(GIB) and (cgroup / "memory.max").read_text() == "max"
    assert d.limits_live(record) == {"swap": "1g"}
    # A later --memory keeps the swap given (it is the run's own now).
    d.set_limits(record, memory="2g", finder=finder, runner=refused, out=lambda line: None,
                 cgroup_root=tmp_path / "cg")
    assert (cgroup / "memory.max").read_text() == str(2 * GIB) and (cgroup / "memory.swap.max").read_text() == str(GIB)


def test_limits_memory_keeps_the_starts_swap(tmp_path, monkeypatch):
    monkeypatch.setattr(d.sys, "platform", "linux")
    record, finder, cgroup = run_world(tmp_path, swap="0")
    d.set_limits(record, memory="2g", finder=finder, runner=refused, out=lambda line: None,
                 cgroup_root=tmp_path / "cg")
    assert (cgroup / "memory.swap.max").read_text() == "max"  # untouched: the start's --swap 0 holds
    record, finder, cgroup = run_world(tmp_path / "b")  # no --swap at the start: as much as the memory
    d.set_limits(record, memory="2g", finder=finder, runner=refused, out=lambda line: None,
                 cgroup_root=tmp_path / "b" / "cg")
    assert (cgroup / "memory.swap.max").read_text() == str(2 * GIB)


def test_limits_swap_through_systemd(tmp_path, monkeypatch):
    monkeypatch.setattr(d.sys, "platform", "linux")
    monkeypatch.setattr(d.shutil, "which", lambda name: "/usr/bin/" + name)
    record, finder, _ = run_world(tmp_path)
    commands = []
    ok = lambda command, **kwargs: commands.append(command) or types.SimpleNamespace(returncode=0)  # noqa: E731
    assert d.set_limits(record, swap="none", finder=finder, runner=ok, out=lambda line: None) == "systemd"
    assert commands[0][-1] == "MemorySwapMax=infinity" and "MemoryMax" not in " ".join(commands[0])


def test_limits_show_reports_swap_and_its_use(tmp_path):
    root = tmp_path / "cg"
    scope = root / "user.slice" / "pod.slice" / "libpod-sup.scope"
    scope.mkdir(parents=True)
    for name, value in (("memory.max", str(8 * GIB)), ("memory.high", "max"), ("cpu.max", "max 100000"),
                        ("pids.max", "max"), ("memory.swap.max", str(2 * GIB)),
                        ("memory.swap.current", str(300 << 20))):
        (scope / name).write_text(value + "\n")
    finder = lambda record: {"cgroup": "/user.slice/pod.slice", "limits": "/user.slice/pod.slice/libpod-sup.scope"}  # noqa: E731
    shown = d.current_limits({}, finder, root)
    assert shown["swap"] == 2 * GIB and shown["swap_used"] == 300 << 20
    assert d.limits_line(shown) == "memory 8g, swap 2g (300m used), memory.high none, cpus none, pids none"
    (scope / "memory.swap.max").write_text("0\n")
    assert d.current_limits({}, finder, root)["swap"] == 0
    assert "swap 0 (none allowed)" in d.limits_line(d.current_limits({}, finder, root))
    (scope / "memory.swap.max").write_text("max\n")
    (scope / "memory.swap.current").unlink()
    shown = d.current_limits({}, finder, root)
    assert shown["swap"] is None and shown["swap_used"] is None
    assert "swap none, " in d.limits_line(shown)


# --- during the run: macOS (podman update in podman machine's VM) ---------------------------------------


def machine_record(tmp_path, swap=None, live=None):
    directory = tmp_path / "run"
    directory.mkdir(parents=True)
    if live is not None:
        (directory / d.LIMITS_LIVE).write_text(json.dumps(live))
    return {"run": "mine", "backend": "podman", "container": "agent-x-agent", "directory": str(directory),
            "swap": swap}


def podman(inspect=None, done=None):
    """A podman for machine_set_limits: inspect answers INSPECT (HostConfig), update is recorded in DONE."""
    def run(command, **kwargs):
        if "inspect" in command:
            return types.SimpleNamespace(returncode=0, stdout=json.dumps([{"HostConfig": inspect or {}}]), stderr="")
        done.append(command)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    return run


def test_macos_memory_alone_now_swaps_as_much_as_the_start(tmp_path):
    """Before 0.2.90 `podman update --memory X --memory-swap X`: no swap at all after a change - the start had as
    much as the memory."""
    done = []
    d.machine_set_limits(machine_record(tmp_path), memory="4g", runner=podman({"Memory": 8 * GIB}, done),
                         out=lambda line: None)
    update = done[0]
    assert update[update.index("--memory") + 1] == str(4 * GIB)
    assert update[update.index("--memory-swap") + 1] == str(8 * GIB)


def test_macos_swap_alone_takes_the_memory_it_has(tmp_path):
    done = []
    inspect = {"Memory": 4 * GIB, "MemorySwap": 8 * GIB}
    d.machine_set_limits(machine_record(tmp_path), swap="1g", runner=podman(inspect, done), out=lambda line: None)
    assert done[0][done[0].index("--memory-swap") + 1] == str(5 * GIB) and "--memory" not in done[0]
    done.clear()
    d.machine_set_limits(machine_record(tmp_path / "b"), swap="0", runner=podman(inspect, done), out=lambda l: None)
    assert done[0][done[0].index("--memory-swap") + 1] == str(4 * GIB)
    done.clear()
    d.machine_set_limits(machine_record(tmp_path / "c"), swap="none", runner=podman(inspect, done), out=lambda l: None)
    # (podman update takes no -1: Podman 6.1 left the swap limit as it was - live on the Mac, 2026-12-28; a limit
    # this large is none)
    assert done[0][done[0].index("--memory-swap") + 1] == str(4 * GIB + d.MACHINE_NO_LIMIT)
    with pytest.raises(ValueError, match="needs a memory limit"):
        d.machine_set_limits(machine_record(tmp_path / "d"), swap="1g", runner=podman({"Memory": 0}, []),
                             out=lambda line: None)


def test_macos_memory_keeps_a_swap_of_the_runs_own(tmp_path):
    done = []
    d.machine_set_limits(machine_record(tmp_path, swap="1g"), memory="2g", runner=podman({}, done),
                         out=lambda line: None)
    assert done[0][done[0].index("--memory-swap") + 1] == str(3 * GIB)
    done.clear()
    d.machine_set_limits(machine_record(tmp_path / "b", live={"swap": "0"}), memory="2g", runner=podman({}, done),
                         out=lambda line: None)
    assert done[0][done[0].index("--memory-swap") + 1] == str(2 * GIB)
    done.clear()
    d.machine_set_limits(machine_record(tmp_path / "c"), memory="none", runner=podman({}, done), out=lambda l: None)
    # (podman update refuses --memory -1: "invalid size" - live on the Mac, 2026-12-28)
    assert done[0][done[0].index("--memory") + 1] == str(d.MACHINE_NO_LIMIT)
    assert done[0][done[0].index("--memory-swap") + 1] == str(2 * d.MACHINE_NO_LIMIT)


def test_macos_limits_show_reads_swap_from_inspect(monkeypatch):
    def run(command, **kwargs):
        if "inspect" in command:
            return types.SimpleNamespace(returncode=0, stdout=json.dumps([{"HostConfig": host}]), stderr="")
        return types.SimpleNamespace(returncode=0, stdout=str(5 << 20), stderr="")  # memory.swap.current in it
    host = {"Memory": 4 * GIB, "MemorySwap": 6 * GIB, "NanoCpus": 2 * 10 ** 9, "PidsLimit": 4096}
    shown = d.machine_current_limits({"container": "c"}, runner=run)
    assert shown["memory"] == 4 * GIB and shown["swap"] == 2 * GIB and shown["swap_used"] == 5 << 20
    host = {"Memory": 4 * GIB, "MemorySwap": -1}
    assert d.machine_current_limits({"container": "c"}, runner=run)["swap"] is None
    host = {"Memory": 4 * GIB, "MemorySwap": 4 * GIB + d.MACHINE_NO_LIMIT}  # (limits --swap none)
    assert d.machine_current_limits({"container": "c"}, runner=run)["swap"] is None
    host = {"Memory": d.MACHINE_NO_LIMIT, "MemorySwap": 2 * d.MACHINE_NO_LIMIT}  # (limits --memory none)
    shown = d.machine_current_limits({"container": "c"}, runner=run)
    assert shown["memory"] is None and shown["swap"] is None
    host = {"Memory": 4 * GIB, "MemorySwap": 0}  # (not set: Podman's default, as much again)
    assert d.machine_current_limits({"container": "c"}, runner=run)["swap"] == 4 * GIB


# --- the command line -----------------------------------------------------------------------------------


def test_limits_command_takes_swap(tmp_path, monkeypatch):
    net = d.module("net")
    record = {"run": "mine", "backend": "podman", "directory": str(tmp_path)}
    monkeypatch.setattr(net, "running", lambda: {"mine": record})
    calls = []
    monkeypatch.setattr(d, "set_limits", lambda *a, **kw: calls.append((a, kw)))
    assert d.main(["mine", "--swap", "2g"], out=lambda line: None, prog="limits") == 0
    assert calls[0][1].get("swap") == "2g" or "2g" in calls[0][0]
    with pytest.raises(SystemExit):
        d.main(["mine", "--show", "--swap", "1g"], out=lambda line: None, prog="limits")


def test_limits_keep_the_modes_cap_for_swap(tmp_path, monkeypatch):
    monkeypatch.setattr(d.sys, "platform", "linux")
    record, finder, _ = run_world(tmp_path)
    strict = {**record, "mode": {"name": "high"}}
    with pytest.raises(ValueError, match=r"--swap none: the mode limits it to 4g"):
        d.set_limits(strict, swap="none", finder=finder, runner=refused, cgroup_root=tmp_path / "cg")
    with pytest.raises(ValueError, match=r"--swap 16g"):
        d.set_limits(strict, swap="16g", finder=finder, runner=refused, cgroup_root=tmp_path / "cg")


def test_keep_offers_a_swap_set_during_the_run(tmp_path):
    record, _, _ = run_world(tmp_path)
    d.note_limits(record, swap="1g")
    d.note_limits(record, memory="2g")
    assert d.limits_live(record) == {"swap": "1g", "memory": "2g"}


# --- the memory watch and resources.json ----------------------------------------------------------------


def test_the_watch_reads_swap_beside_memory(tmp_path):
    cgroup = tmp_path / "libpod-x.scope"
    cgroup.mkdir()
    for name, value in (("memory.max", str(GIB)), ("memory.current", str(512 << 20)),
                        ("memory.swap.max", str(GIB)), ("memory.swap.current", str(256 << 20)),
                        ("memory.stat", "inactive_file 0\nanon 1\nshmem 0"), ("memory.events", "oom_kill 0")):
        (cgroup / name).write_text(value + "\n")
    state = s.memory_state(cgroup)
    # memory.current holds no swap: the ratio is memory alone.
    assert state["current"] == 512 << 20 and state["swap"] == 256 << 20 and state["swap_limit"] == GIB
    watch = s.ResourceWatch(lambda: None, "x")
    data = watch.resources(state, False)
    assert data["memory"]["percent"] == 50.0
    assert data["memory"]["swap_bytes"] == 256 << 20 and data["memory"]["swap_limit_bytes"] == GIB
    (cgroup / "memory.swap.max").write_text("max\n")
    (cgroup / "memory.swap.current").unlink()
    state = s.memory_state(cgroup)
    assert state["swap"] is None and state["swap_limit"] is None


# --- MCP servers' own sandboxes: no swap (R8-04) --------------------------------------------------------


def test_an_mcp_servers_bubblewrap_scope_swaps_nothing_as_its_container():
    spec = importlib.util.spec_from_file_location("mcp_rootfs_swap_090", ROOT / "sandbox/mcp_rootfs.py")
    text = Path(spec.origin).read_text()
    assert '"-p", f"MemorySwapMax={memory}"' not in text and '"MemorySwapMax=0"' in text


# --- macOS: more than podman machine's VM has -----------------------------------------------------------

VM = {"Name": "podman-machine-default", "State": "running", "Resources": {"CPUs": 4, "Memory": 8192}}


def test_machine_room_offers_the_enlargement_and_names_what_it_ends(monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    room = lambda **kw: s.machine_room(machine=VM, runs=["alpha", "beta"], host=(131072, 18), **kw)  # noqa: E731
    assert room(memory=8 * GIB, cpus=4) is None  # exactly what it has: nothing to say
    item = room(memory=16 * GIB)
    assert item["id"] == "engine:machine-size" and item["verdict"] == "offered" and item["needed"] is False
    assert item["commands"] == [["podman", "machine", "stop", "podman-machine-default"],
                                ["podman", "machine", "set", "--memory", "17408", "--cpus", "4",
                                 "podman-machine-default"],
                                ["podman", "machine", "start", "podman-machine-default"]]
    assert "running now: alpha, beta" in item["security"] and "every sandbox on this Mac ends" in item["security"]
    assert "16 GiB of memory" in item["missing"] and "8 GiB, 4 CPUs" in item["missing"]
    item = room(cpus=6)
    assert item["commands"][1] == ["podman", "machine", "set", "--memory", "8192", "--cpus", "6",
                                   "podman-machine-default"] and item["choice"] == "machine-size"
    # More than this Mac has: only said (ask for less), never run.
    item = s.machine_room(memory=120 * GIB, machine=VM, runs=[], host=(131072, 18))
    assert item["verdict"] == "manual" and "this Mac has 128 GiB" in item["why"]
    monkeypatch.setattr(s.sys, "platform", "linux")
    assert s.machine_room(memory=64 * GIB, machine=VM) is None


def test_more_cpus_than_the_vm_is_refused_with_its_two_ways(monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    monkeypatch.setattr(s, "podman_machine", lambda runner=None: VM)
    monkeypatch.setattr(s, "machine_runs", lambda: [])
    monkeypatch.setattr(s, "mac_memory_mib", lambda: 131072)
    with pytest.raises(ValueError) as refused:
        s.resource_limits(s.parse_args(["claude", "--cpus", "6"]))
    ids = [item["id"] for item in refused.value.fixes]
    assert ids == ["engine:machine-size", "option:cpus"]
    assert all(item["choice"] == "machine-size" for item in refused.value.fixes)  # yours to choose: never by --fix
    assert refused.value.fixes[1]["options"]["add"] == ["--cpus", "4"]


def test_the_start_asks_before_the_vm_is_enlarged(monkeypatch, capsys):
    monkeypatch.setattr(s.sys, "platform", "darwin")
    monkeypatch.setattr(s, "podman_machine", lambda runner=None: VM)
    monkeypatch.setattr(s, "machine_runs", lambda: ["alpha"])
    monkeypatch.setattr(s, "mac_memory_mib", lambda: 131072)
    a = s.parse_args(["claude", "--memory", "12g"])
    ran = []
    run = lambda command: ran.append(command) or (0, [])  # noqa: E731
    asked = []
    assert s.offer_machine_room(a, terminal=True, read=lambda q: asked.append(q) or "", run=run) is False
    assert ran == [] and "running now: alpha" in asked[0] and "[y/N]" in asked[0]  # No first
    err = capsys.readouterr().err
    assert "warning: this sandbox asks for 12 GiB of memory" in err
    assert s.offer_machine_room(a, terminal=True, read=lambda q: "y", run=run) is True
    assert [command[2] for command in ran] == ["stop", "set", "start"]
    # Nobody to ask: the block the app and the web interface offer to run, nothing done.
    ran.clear()
    assert s.offer_machine_room(a, terminal=False, run=run) is False and ran == []
    err = capsys.readouterr().err
    assert "What fixes it (copy these lines), then start it again:" in err
    assert "  podman machine set --memory 13312 --cpus 4 podman-machine-default" in err
    # --fix-only engine:machine-size: done without the question (the human named it); --fix alone never.
    only = s.parse_args(["claude", "--memory", "12g", "--fix-only", "engine:machine-size"])
    assert s.offer_machine_room(only, terminal=False, run=run) is True
    ran.clear()
    assert s.offer_machine_room(s.parse_args(["claude", "--memory", "12g", "--fix"]), terminal=False, run=run) is False
    assert ran == []
    assert s.machine_size_fix(s.parse_args(["claude", "--memory", "12g"]))["id"] == "engine:machine-size"
    assert s.machine_size_fix(s.parse_args(["claude", "--memory", "8g"])) is None


def test_limits_on_macos_say_a_vm_too_small_with_the_block(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(d.sys, "platform", "darwin")
    l = d.module("agent_sandbox")
    monkeypatch.setattr(l.sys, "platform", "darwin")
    monkeypatch.setattr(l, "podman_machine", lambda runner=None: VM)
    monkeypatch.setattr(l, "machine_runs", lambda: ["mine"])
    monkeypatch.setattr(l, "mac_memory_mib", lambda: 131072)
    done = []
    d.machine_set_limits(machine_record(tmp_path), memory="12g", runner=podman({}, done), out=lambda line: None)
    assert done  # the limit is set all the same
    err = capsys.readouterr().err
    assert "What fixes it (copy these lines), then start the sandbox again:" in err and "running now: mine" in err


def test_macos_limits_none_lift_what_podman_update_keeps(tmp_path, monkeypatch):
    """`podman update --cpus 0` and `--cpu-quota -1` left the CPU limit as it was (Podman 6.1, live on the Mac
    2026-12-28): --cpus none is all the CPUs of podman machine's VM - no limit there."""
    l = d.module("agent_sandbox")
    monkeypatch.setattr(l, "engine_cpus", lambda a: 4)
    done = []
    d.machine_set_limits(machine_record(tmp_path), cpus="none", pids="none", runner=podman({}, done),
                         out=lambda line: None)
    assert done[0][done[0].index("--cpus") + 1] == "4" and done[0][done[0].index("--pids-limit") + 1] == "-1"


# --- the web interface: --swap, and a host before 0.2.90 ------------------------------------------------


def test_the_web_gate_names_swap_for_an_older_host(monkeypatch):
    spec = importlib.util.spec_from_file_location("webui_swap_090", ROOT / "sandbox/webui.py")
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    assert w.swap_given(["limits", "web", "--swap=2g"]) and w.swap_given(["claude", "--swap", "0"])
    assert not w.swap_given(["agents", "swap", "web", "codex"]) and not w.swap_given(["limits", "web", "--memory=2g"])
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "older_than", lambda host, since, *a, **k: "0.2.89" if since == (0, 2, 91) else None)
    monkeypatch.setattr(hosts, "status_age", lambda host: None, raising=False)
    refused = w.newer_needed("ct1", ["limits", "web", "--swap=2g"])
    assert refused is not None and refused.code == "host-too-old" and "swap" in str(refused)
    assert w.newer_needed("ct1", ["limits", "web", "--memory=2g"]) is None
    assert w.limit_number("swap", "2g") == 2 * GIB
