"""Performance round of 0.2.91, the CLI's own commands (measured with 56 starts, 6 of them running, 8 MCP servers and
9 project log folders). Structural guards, no clock: what a command loads (an audit hook on exec), how often it lists
every start or asks Podman (a podman on PATH that writes down each call), how often a folder is listed; the light
copies of the launcher's tables and helpers are proven equal to the launcher's."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"

TRACER = r"""
import json, os, runpy, sys
loaded, runs = set(), {}
def hook(event, args):
    if event == "exec":
        name = os.path.basename(getattr(args[0], "co_filename", "") or "")
        if name in ("agent_sandbox.py", "runtime.py"):
            loaded.add(name)
        if getattr(args[0], "co_name", "") == "<module>":
            runs[name] = runs.get(name, 0) + 1
sys.addaudithook(hook)
sandbox = sys.argv[1]
sys.argv = ["main.py"] + sys.argv[2:]
code = 0
try:
    runpy.run_path(os.path.join(sandbox, "main.py"), run_name="__main__")
except SystemExit as exc:
    code = exc.code
sys.stderr.write("\nTRACE " + json.dumps({"loaded": sorted(loaded), "runs": runs, "code": code}))
"""


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def launcher():
    return load("agent_sandbox_for_perf_091_cli", "agent_sandbox.py")


@pytest.fixture
def home(tmp_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_"))}
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir(mode=0o700)
        env[name] = str(tmp_path / sub)
    env["HOME"] = str(tmp_path)
    # a podman that writes down each call (and answers nothing): how often a command asks Podman
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "podman").write_text('#!/bin/sh\necho "$*" >> "$PODMAN_LOG"\ncase "$*" in *json*) echo "[]";; esac\n')
    (folder / "podman").chmod(0o755)
    env["PODMAN_LOG"] = str(tmp_path / "podman.log")
    env["PATH"] = f"{folder}:/usr/bin:/bin"
    return env


def trace(args, env):
    """({"loaded": [...], "runs": {file: times its module code ran}, "code"}, stderr, stdout)."""
    done = subprocess.run([sys.executable, "-I", "-c", TRACER, str(SANDBOX), *args], env=env, capture_output=True,
                          text=True, timeout=120, stdin=subprocess.DEVNULL, cwd=env["HOME"])
    head, _, tail = done.stderr.rpartition("\nTRACE ")
    return json.loads(tail), head, done.stdout


def podman_calls(env):
    path = Path(env["PODMAN_LOG"])
    return path.read_text().splitlines() if path.exists() else []


def make_sessions(env, count=4):
    """COUNT stopped kept starts whose last run's end is not recorded (a listing asks Podman whether its pod runs)."""
    root = Path(env["XDG_STATE_HOME"]) / "sandbox-ai" / "sessions"
    for index in range(count):
        directory = root / f"web-{index}"
        (directory / "home").mkdir(parents=True)
        (directory / "tmux").mkdir()
        (directory / "session.json").write_text(json.dumps({
            "agent": "claude", "options": ["--backend", "podman"], "agent_args": [], "backend": "podman",
            "workspace": "/srv/app", "cwd": "/", "created": "2026-12-01T10:00:00Z", "pod": f"agent-session-web-{index}",
            "run": f"run-web-{index}", "keep": True}))
        (directory / "supervisor.log").write_text(f"line of web-{index}\n")
    return root


# -- logs NAME --supervisor|--list: one listing of every start ---------------------------------------------------------

@pytest.mark.parametrize("which", ["--supervisor", "--list"])
def test_a_starts_own_log_lists_every_start_once(home, which):
    make_sessions(home)
    seen, said, out = trace(["logs", "web-1", which], home)
    assert seen["code"] in (0, None), said
    assert "line of web-1" in out if which == "--supervisor" else "sessions/web-1/supervisor.log" in out
    # (before: report.py loaded twice, every start listed twice - find_start, then start_log_dir by its id -, and
    # Podman asked twice whether the pods run)
    assert seen["runs"].get("report.py") == 1, seen["runs"]
    assert [call for call in podman_calls(home) if call.startswith("pod ps")] == ["pod ps --format json"], \
        podman_calls(home)


def test_the_log_folder_of_a_start_entry_is_the_one_found_by_its_id(home, monkeypatch):
    for key, value in home.items():
        monkeypatch.setenv(key, value)
    make_sessions(home, 2)
    logs = load("logs_for_perf_091_cli", "logs.py")
    entry = logs.find_start("web-0")
    assert entry is not None and entry["id"] == "web-0"
    assert logs.entry_log_dir(entry) == logs.start_log_dir("web-0")
    assert logs.entry_log_dir({**entry, "id": None}) == logs.start_log_dir("web-0")  # (by its name: as before)


# -- logs (a log folder's summary): neither the launcher nor runtime.py ------------------------------------------------

def test_a_summary_of_refusals_and_model_calls_loads_no_launcher(home, tmp_path):
    folder = tmp_path / "logs"
    folder.mkdir()
    (folder / "egress-denied.jsonl").write_text("".join(json.dumps({"time": "t", "host": host}) + "\n" for host in (
        "pypi.org", "api.anthropic.com", "example.org", "lore.kernel.org", "bad host;x")))
    (folder / "connections-20261230-100000-r1.jsonl").write_text(json.dumps({
        "time": "t", "event": "http", "host": "api.anthropic.com", "model": {"model": "m", "usage": {
            "input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 3}}}) + "\n")
    seen, said, out = trace(["logs", str(folder), "--json"], home)
    assert seen["code"] in (0, None), said
    assert seen["loaded"] == [], seen
    found = json.loads(out)
    options = [entry["option"] for entry in found["suggestions"]]
    assert {"--allow-pypi", "--profile frontier", "--allow-host example.org", "--allow-kernel-org"} <= set(options)
    assert found["telemetry"]["tokens"] == {"in": 10, "cached": 5, "out": 3}


def test_the_host_sets_of_logs_are_the_launchers(launcher):
    logs = load("logs_for_perf_091_cli_sets", "logs.py")
    assert {name: list(hosts) for name, hosts in logs.HOST_SETS.items()} == launcher.PRESETS
    assert list(logs.FRONTIER_HOSTS) == launcher.FRONTIER


USAGES = [None, {}, [], "x", {"input_tokens": 10, "output_tokens": 4},
          {"prompt_tokens": 100, "completion_tokens": 7, "cached_tokens": 30, "reasoning_tokens": 2},
          {"prompt_tokens": 5, "cached_tokens": 50},
          {"input_tokens": 3, "cache_read_input_tokens": 9, "cache_creation_input_tokens": 4,
           "ephemeral_1h_input_tokens": 6, "output_tokens": 2, "reasoning_tokens": 1},
          {"cache_creation_input_tokens": 0}, {"input_tokens": True, "output_tokens": -1, "prompt_tokens": 2.5},
          {"input_tokens": None, "prompt_tokens": 8, "completion_tokens": "9", "output_tokens": 1}]


@pytest.mark.parametrize("usage", USAGES)
def test_the_tokens_of_spend_are_runtimes(usage, launcher):
    spend = load("spend_for_perf_091_cli", "spend.py")
    assert spend.usage_tokens(usage) == launcher.RUNTIME.spend_tokens(None, usage)


# -- session status NAME: no launcher ----------------------------------------------------------------------------------

def test_session_status_loads_no_launcher(home):
    make_sessions(home, 1)
    for args in (["session", "status", "web-0"], ["session", "status", "web-0", "--json"]):
        seen, said, out = trace(args, home)
        assert seen["code"] in (0, None), said
        assert seen["loaded"] == [], (args, seen)
    assert json.loads(out)["state"] == "stopped" and json.loads(out)["login"] is False


def test_the_login_files_of_sessions_are_the_launchers(launcher):
    sessions = load("sessions_for_perf_091_cli", "sessions.py")
    assert sessions._launcher is None
    for agent in [*launcher.AUTH_TARGETS, "nobody", None]:
        assert sessions.auth_target(agent) == launcher.AUTH_TARGETS.get(agent), agent
    assert sessions._launcher is None


@pytest.mark.parametrize("platform", ["linux", "darwin"])
@pytest.mark.parametrize("side", [None, "1", "0"])
@pytest.mark.parametrize("record", [None, {}, {"backend": "podman"}, {"backend": "podman", "podman_url": "unix:///x"},
                                    {"backend": "bwrap"}, {"backend": "podman", "podman_url": ""}, "podman"])
def test_machine_record_of_sessions_is_the_launchers(platform, side, record, launcher, monkeypatch):
    sessions = load("sessions_for_perf_091_cli_machine", "sessions.py")
    monkeypatch.setattr(sys, "platform", platform)
    if side is None:
        monkeypatch.delenv("SANDBOX_AI_MACHINE_SIDE", raising=False)
    else:
        monkeypatch.setenv("SANDBOX_AI_MACHINE_SIDE", side)
    assert sessions.machine_record(record) == launcher.machine_record(record)
    assert sessions._launcher is None


def test_starts_of_sessions_shares_its_launcher_when_one_needs_it():
    sessions = load("sessions_for_perf_091_cli_share", "sessions.py")
    starts = sessions.starts()
    assert sessions._launcher is None and "agent_sandbox" not in starts._modules
    assert starts.launcher() is sessions.launcher()  # one launcher for both, loaded once
    loaded_first = load("sessions_for_perf_091_cli_share2", "sessions.py")
    own = loaded_first.launcher()
    assert loaded_first.starts().launcher() is own


# -- kits: a built-in kit's shared skills folder listed once -------------------------------------------------------------

def test_kits_list_lists_each_shared_skills_folder_once(home, monkeypatch):
    for key, value in home.items():
        monkeypatch.setenv(key, value)
    kitctl = load("kitctl_for_perf_091_cli", "kitctl.py")
    k = kitctl.kits()
    listed = {}
    real = os.scandir

    def counting(path="."):
        listed[str(path)] = listed.get(str(path), 0) + 1
        return real(path)
    monkeypatch.setattr(k.os, "scandir", counting)
    found = kitctl.inventory()
    shared = {str(path) for path in Path(k.BUILTIN_KITS).glob("*/skills") if
              any((agent / k.SHARED_SKILLS_MARKER).is_file() for agent in path.parent.iterdir() if agent.is_dir())}
    assert shared, "no built-in kit shares its skills folder: nothing to guard"
    assert all(listed.get(folder) == 1 for folder in shared), {folder: listed.get(folder) for folder in shared}
    # the same inventory as when each agent's scan lists it itself
    monkeypatch.setattr(k, "listings", lambda: __import__("contextlib").nullcontext())
    assert kitctl.inventory() == found


# -- gc --usage: Podman asked while the folders are measured -------------------------------------------------------------

def podman_answers():
    rows = [{"Id": "a" * 64, "Names": [], "Labels": {"sandbox-ai.agent-version": "1"}, "Size": 30}]
    return {"system df --format json": json.dumps([{"Type": "Images", "Total": 1, "Active": 0, "RawSize": 30}]),
            "images --filter dangling=true --format json": json.dumps(rows),
            "images --all --format json": json.dumps(rows),
            "system df -v --format json": json.dumps({"Images": [{"ImageID": "a" * 12, "UniqueSize": 20}]})}


def test_podman_usage_and_image_groups_are_asked_at_once(monkeypatch):
    statedirs = load("statedirs_for_perf_091_cli", "statedirs.py")
    monkeypatch.setattr(statedirs.shutil, "which", lambda name: "/usr/bin/podman")
    answers, together = podman_answers(), threading.Barrier(2, timeout=20)

    def run(command, **kwargs):
        key = " ".join(command[1:])
        if key in ("system df --format json", "images --all --format json"):
            together.wait()  # (each thread's first command: only passes when both are asked at the same time)
        return subprocess.CompletedProcess(command, 0, answers[key], "")
    usage, groups = statedirs.podman_asked({"localhost/x:latest"}, run)()
    assert usage == statedirs.podman_usage(lambda command, **kw: subprocess.CompletedProcess(
        command, 0, answers[" ".join(command[1:])], ""))
    assert groups == statedirs.image_groups({"localhost/x:latest"}, lambda command, **kw: subprocess.CompletedProcess(
        command, 0, answers[" ".join(command[1:])], ""))
    assert groups["groups"]["sandbox_unnamed"]["bytes"] == 20


def test_podman_asked_says_no_groups_without_usage_and_raises_what_failed(monkeypatch):
    statedirs = load("statedirs_for_perf_091_cli_none", "statedirs.py")
    monkeypatch.setattr(statedirs.shutil, "which", lambda name: "/usr/bin/podman")
    answers = podman_answers()

    def run(command, **kwargs):
        if command[1:3] == ["system", "df"] and "-v" not in command:
            return subprocess.CompletedProcess(command, 125, "", "no answer")
        return subprocess.CompletedProcess(command, 0, answers[" ".join(command[1:])], "")
    assert statedirs.podman_asked((), run)() == (None, None)

    def broken(command, **kwargs):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        statedirs.podman_asked((), broken)()


def test_gc_usage_asks_podman_before_it_lists_the_starts(home):
    make_sessions(home, 2)
    seen, said, out = trace(["gc", "--usage", "--json"], home)
    assert seen["code"] in (0, None), said
    calls = podman_calls(home)  # (each once: the two threads' and the listing's pod ps)
    assert sorted(calls) == sorted(["system df --format json", "images --filter dangling=true --format json",
                                    "images --all --format json", "system df -v --format json",
                                    "pod ps --format json"]), calls
    assert json.loads(out)["podman"]["groups"]["count"] == 0


# -- RAM: logs NAME --supervisor|--launcher|--mcp-calls read a log's end in pieces --------------------------------------

def tail_before(logs, path, lines=200, since=None, limit=8 << 20, rows=False, inode=None):
    """logs.tail as it was before 0.2.91 (the whole end read, decoded and split at once): the reference."""
    fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    info = os.fstat(fd)
    with os.fdopen(fd, "rb") as stream:
        size = info.st_size
        restarted = since is not None and (since > size or (inode is not None and inode != info.st_ino))
        start = max(since, size - limit) if since is not None and not restarted else max(0, size - limit)
        stream.seek(start)
        data = stream.read(size - start)
    end = start + len(data)
    if start and (since is None or restarted or start != since):
        cut = data.find(b"\n")
        data = data[cut + 1:] if cut >= 0 else b""
    if since is not None:
        last = data.rfind(b"\n")
        held = len(data) - (last + 1)
        data, end = data[:last + 1], end - held
    found = data.decode("utf-8", "replace").splitlines()
    if rows:
        shown = []
        for line in found:
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                record = None
            shown.append(logs.mcp_row(record) if isinstance(record, dict) else logs.redacted(line))
        found = shown
    dropped = 0
    if lines:
        dropped = max(0, len(found) - lines)
        found = found[-lines:]
    gap = start - since if since is not None and not restarted and start > since else 0
    return {"path": str(path), "size": size, "start": start, "end": end, "skipped_bytes": start,
            "skipped_lines": dropped, "gap_bytes": gap, "restarted": restarted, "inode": info.st_ino,
            "lines": found if rows else [logs.redacted(line) for line in found]}


PIECES = [b"plain line", b"\r\n", b"\n", b"\r", b"\x85", b"\xc2\x85", b"\xe2\x80\xa8", b"\x1c", b"\x0b\x0c",
          b"\xe2\x82", b"\xff\xfe", "gr\u00fc\u00df \u20ac".encode(), b'{"time": "t", "server": "s", "tool": "x"}',
          b"GITHUB_TOKEN=ghp_" + b"a" * 36, b"x" * 40, b"\x00", b"\xf0\x9f\x98\x80", b"\x1b[31mred"]


@pytest.mark.parametrize("seed", range(40))
def test_a_log_read_in_pieces_is_read_as_a_whole(seed, tmp_path, monkeypatch):
    import random
    logs = load(f"logs_for_perf_091_cli_tail_{seed}", "logs.py")
    chance = random.Random(seed)
    monkeypatch.setattr(logs, "TAIL_PIECE", chance.choice([1, 2, 3, 5, 7, 16, 64, 1 << 20]))
    data = b"".join(chance.choice(PIECES) for _ in range(chance.randint(0, 400)))
    path = tmp_path / "supervisor.log"
    path.write_bytes(data)
    inode = os.stat(path).st_ino
    for _ in range(12):
        args = {"lines": chance.choice([0, 1, 3, 200, 100000]), "limit": chance.choice([1, 9, 64, 300, 8 << 20]),
                "rows": chance.random() < 0.3}
        since = chance.choice([None, None, 0, 1, len(data) // 2, len(data), len(data) + 5])
        if since is not None:
            args.update(since=since, inode=chance.choice([None, inode, inode + 1]))
        assert logs.tail(path, **args) == tail_before(logs, path, **args), (args, data)


def test_a_look_at_a_big_log_holds_only_the_lines_it_shows(tmp_path):
    import tracemalloc
    logs = load("logs_for_perf_091_cli_peak", "logs.py")
    path = tmp_path / "supervisor.log"
    with open(path, "wb") as stream:  # (16 MiB: the look reads its newest 8 MiB)
        line = b"2026-12-30T10:00:00Z the supervisor said something about its sandbox " + b"x" * 60 + b"\n"
        stream.write(line * ((16 << 20) // len(line)))
    logs.tail(path, 5)  # (its helpers loaded first)
    tracemalloc.start()
    try:
        look = logs.tail(path, 200)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert len(look["lines"]) == 200 and look["skipped_lines"] > 60000
    # (before: ~26 MiB - the 8 MiB read, a copy of it, its text and every line at once; now ~4.6 MiB)
    assert peak < 10 << 20, peak
