"""Performance and RAM round p1 of 0.2.92 (MCP).

- `mcp list --json` (the app asks it every few seconds) and `mcp show`: reading the definitions loaded the launcher
  (agent_sandbox.py and runtime.py, for the name pattern) and vpn_runtime.py (for the hosts' and targets' checks);
  every server read the catalog's cached pins (30 KB) three times, the recommended limits and your egress defaults once,
  and listed the whole state folder five times (80 servers: 270 parses of the same file, 400 listings, 40000 paths).
  Now each is read once per listing, the checks are mcp.py's own (the same code, kept the same here) - 83 servers:
  330 -> 160 ms, 46 -> 33 MiB. `mcp show NAME` works on NAME alone: 250 -> 90 ms, 41 -> 26 MiB. A text listing
  that has fixes to offer and no terminal to ask on loads no launcher for it.
- The log reader of each running server and the watch of each connection ran mcp.py with all of its parts; they run
  mcp.py's last part alone now (mcp_06_watch_log_reader.py): a connection's watch 14.3 -> 11.7 MiB and 50 -> 36 ms of
  CPU at its start, a log reader 15.4 -> 13.9 MiB.

The guards count (files read, folders listed, modules loaded, files a process opens) - never a time of their own.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def m(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    module = load("sandbox_mcp_for_perf_092_p1", "mcp.py")
    monkeypatch.setattr(module, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    return module


DIGEST = "sha256:" + "ab" * 32


def servers(count):
    """COUNT image servers of every kind of network a definition checks: allowlist (hosts), targets (allow_hosts,
    allow_tcp), egress-all with a network of yours (allow_private), offline; each from a catalog."""
    found = {}
    for index in range(count):
        kind = index % 4
        definition = {"image": f"ghcr.io/example/srv{index}@{DIGEST}", "catalog": "sandbox-ai-mcp",
                      "source": f"srv{index}", "memory": "512m", "pids": 128}
        if kind == 0:
            definition.update(network="allowlist", hosts=[f"api{index}.example.com:443"])
        elif kind == 1:
            definition.update(network="targets", allow_hosts=["gitea.example.org:443"], allow_tcp=["192.168.1.20:8080"])
        elif kind == 2:
            definition.update(network="full", allow_private=["192.168.1.0/24"])
        found[f"srv{index}"] = definition
    return found


def populated(m, tmp_path, count, running=()):
    """mcp.json with COUNT servers, the catalog's cached pins and recommended limits, a state folder for each server
    (and an instance of every fifth); RUNNING: instances whose supervisor runs (a fake /proc), with a release each."""
    config = tmp_path / "cfg/sandbox-ai"
    config.mkdir(parents=True)
    (config / "mcp.json").write_text(json.dumps(servers(count)))
    cache = tmp_path / "cache/sandbox-ai"
    cache.mkdir(parents=True)
    pins = {f"srv{index}": {"signature": "good", "image": f"ghcr.io/example/srv{index}@{DIGEST}", "network": "none",
                            "hosts": [], "env": {}} for index in range(count)}
    (cache / "mcp-catalog-env.json").write_text(json.dumps({"sandbox-ai-mcp": pins}))
    (cache / "mcp-recommended.json").write_text(json.dumps(
        {"sandbox-ai-mcp": {f"srv{index}": {"memory": "1g"} for index in range(count)}}))
    for index in range(count):
        for instance in [f"srv{index}"] + ([f"srv{index}.{index:08x}"] if index % 5 == 0 else []):
            m.state_dir(instance).mkdir(parents=True)
            m.save_state(instance, {"pid": 4_000_000 + index, "pid_start": 1})
    for number, instance in enumerate(running):
        pid, start = 100 + number, 31337
        entry = tmp_path / "proc" / str(pid)
        entry.mkdir()
        (entry / "cmdline").write_bytes(b"python3\0--mcp-socket-dir\0" + os.fsencode(str(m.socket_dir(instance)))
                                        + b"\0")
        (entry / "stat").write_text(f"{pid} (python3) S 1" + " 0" * 17 + f" {start} 4096\n")
        m.save_state(instance, {"pid": pid, "pid_start": start})
        (m.state_dir(instance) / "egress-released.json").write_text(json.dumps(
            {"allow_tcp": ["10.0.0.5:80", "nonsense"], "allow_hosts": ["db.example.org:5432", "nodot:1"]}))


class Reads:
    """What a piece of work reads: each file's text (Path.read_text) and each folder listed (os.listdir, iterdir)."""

    def __init__(self, monkeypatch):
        self.texts, self.listed = [], []
        read_text, listdir, iterdir = Path.read_text, os.listdir, Path.iterdir

        def counted_read(path, *args, **kwargs):
            self.texts.append(Path(path).name)
            return read_text(path, *args, **kwargs)

        def counted_listdir(path="."):
            self.listed.append(str(path))
            return listdir(path)

        def counted_iterdir(path):
            self.listed.append(str(path))
            return iterdir(path)
        monkeypatch.setattr(Path, "read_text", counted_read)
        monkeypatch.setattr(os, "listdir", counted_listdir)
        monkeypatch.setattr(Path, "iterdir", counted_iterdir)


@pytest.mark.parametrize("count", [8, 40])
def test_a_listing_reads_the_catalogs_cache_and_the_state_folder_once_whatever_the_servers(m, tmp_path, monkeypatch,
                                                                                          count):
    populated(m, tmp_path, count, running=["srv0", "srv5.00000005"])
    reads = Reads(monkeypatch)
    found = m.server_list()
    assert len([e for e in found if e["own"]]) == count
    assert reads.texts.count("mcp-catalog-env.json") == 1 and reads.texts.count("mcp-recommended.json") == 1
    state_root = str(m.state_dir("x").parent)
    assert reads.listed.count(state_root) == 1, "the state folder listed once, not five times per server"
    # (what they said is what they said before: the newer image, the limits below the catalog's, a release)
    by_name = {e["name"]: e for e in found}
    assert by_name["srv1"]["below_recommended"] == {"memory": "1g"} and by_name["srv1"]["newer"] is None
    assert by_name["srv0"]["released"] == {"srv0": {"allow_tcp": ["10.0.0.5:80"],
                                                    "allow_hosts": ["db.example.org:5432"]}}
    assert [i["instance"] for i in by_name["srv5"]["instances"]] == ["srv5.00000005"]
    # Outside a listing each is read when asked (a start, doctor: the file as it is now).
    before = reads.texts.count("mcp-catalog-env.json")
    m.cached_entry(servers(1)["srv0"]), m.cached_entry(servers(1)["srv0"])
    assert reads.texts.count("mcp-catalog-env.json") == before + 2


def test_a_listing_loads_neither_the_launcher_nor_vpn_runtime(m, tmp_path):
    populated(m, tmp_path, 12, running=["srv1"])
    found = m.server_list()
    assert found and m._launcher is None, "agent_sandbox.py (and runtime.py) loaded for the name pattern"
    assert m._egress is None or m._egress._runtime is None, "vpn_runtime.py loaded for the hosts' checks"
    assert m.socket_dir("srv1") == load("agent_sandbox_for_perf_092_p1", "agent_sandbox.py").mcp_socket_dir("srv1")


def test_mcp_show_works_on_its_server_alone(m, tmp_path, monkeypatch):
    populated(m, tmp_path, 30)
    asked = []
    instances = m.instances
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: asked.append(name) or
                        instances(name, include_stopped))
    lines = []
    assert m.show("srv7", out=lines.append) == 0 and lines[0].startswith("srv7: ")
    assert set(asked) == {"srv7"}, "mcp show looked at every server's instances"
    assert [e["name"] for e in m.server_list(only="srv7")] == ["srv7"]
    with pytest.raises(ValueError, match="no MCP server nope"):
        m.show("nope", out=lines.append)


def test_a_definitions_checks_are_vpn_runtimes(m):
    rt = load("vpn_runtime_for_perf_092_p1", "vpn_runtime.py")
    assert m.DEFINITION_HOST.pattern == rt.EGRESS_HOST.pattern
    values = ["api.example.com:443", "API.Example.COM:8443", "a.b:0", "a.b:65536", "a.b:99999", "nodot:443",
              "-a.example.com:443", "a-.example.com:443", ("x" * 63 + ".com:1"), ("x" * 64 + ".com:1"),
              "a.b.c.d.e:22", "a.b:443:1", "", "api.example.com", "192.168.1.20:8080", "[fe80::1]:22", "[::1]:0",
              "1.2.3:4", "300.1.1.1:80", "[gg::1]:80", "10.0.0.1:65535", ("10.0.0.1", 80), ("::1", True),
              ["1.2.3.4", 0],
              ("1.2.3.4", "x"), "10.0.0.0/8", "0.0.0.0/0", "::/0", "::ffff:0:0/96", "::ffff:192.168.0.0/112",
              "192.168.1.5", "fe80::/10", "nonsense", 42, None, "a.b:4\n43"]

    def outcome(check, value):
        try:
            return ("ok", check(value))
        except (ValueError, TypeError) as exc:
            return (type(exc).__name__, str(exc))
    for value in values:
        assert outcome(m.definition_host, value) == outcome(rt.egress_host, value), value
        assert outcome(m.definition_endpoint, value) == outcome(rt.egress_endpoint, value), value
        assert outcome(m.definition_network, value) == outcome(rt.egress_network, value), value


def test_the_name_pattern_is_the_launchers(m):
    launcher = load("agent_sandbox_for_perf_092_p1_names", "agent_sandbox.py")
    assert m.MCP_NAME_PATTERN == launcher.MCP_NAME
    with pytest.raises(ValueError, match="invalid MCP server name"):
        m.validated({"bad name": {"command": ["x"]}}, "mcp.json")


def test_released_reads_the_same_with_mcps_checks(m, tmp_path):
    egress = m.egress_module()
    path = tmp_path / "released.json"
    path.write_text(json.dumps({"allow_tcp": ["10.0.0.5:80", "[::1]:22", "bad", 5],
                                "allow_private": ["10.0.0.0/8", "x"],
                                "allow_hosts": ["db.example.org:5432", "nodot:1", "a.b:0"]}))
    assert egress._runtime is None
    light = egress.read_released(path, endpoint=m.definition_endpoint, host=m.definition_host)
    assert egress._runtime is None
    assert light == egress.read_released(path) == {"allow_tcp": ["10.0.0.5:80", "[::1]:22"],
                                                   "allow_private": ["10.0.0.0/8"],
                                                   "allow_hosts": ["db.example.org:5432"]}


class Tty:
    def __init__(self, tty):
        self.tty = tty

    def isatty(self):
        return self.tty


def test_asked_here_is_fixes_on_terminal(m, monkeypatch):
    fixes = load("fixes_for_perf_092_p1", "fixes.py")
    for stdin in (None, Tty(True), Tty(False), object()):
        for stderr in (Tty(True), Tty(False)):
            monkeypatch.setattr(sys, "stdin", stdin)
            monkeypatch.setattr(sys, "stderr", stderr)
            try:
                expected = fixes.on_terminal()
            except AttributeError:
                expected = AttributeError
            try:
                got = m.asked_here()
            except AttributeError:
                got = AttributeError
            assert got == expected, (stdin, stderr)


def test_a_listing_with_fixes_and_no_terminal_loads_no_launcher(m, monkeypatch):
    found = [{"name": "a", "below_recommended": {"memory": "1g"}, "instances": []}]
    monkeypatch.setattr(sys, "stdin", Tty(False))
    assert m.list_fixes_offered(found) == [] and m._launcher is None
    asked = []

    class Fixes:
        @staticmethod
        def on_terminal():
            return True

        @staticmethod
        def next_offered(title, command):
            asked.append(command)
            return None
    assert m.list_fixes_offered(found, Fixes) == [] and asked == [["sandbox-ai", "mcp", "set", "a", "--recommended"]]


OPENED = r'''
import atexit, json, sys
opened = []
sys.addaudithook(lambda event, args: opened.append(args[0]) if event == "open" and isinstance(args[0], str) else None)
atexit.register(lambda: open(OUT, "w").write(json.dumps(opened)))
sys.argv = sys.argv[1:]
exec(compile(open(RUNCACHED).read(), RUNCACHED, "exec"), {"__name__": "__main__"})
'''


def opened_by(tmp_path, script, *argv, stdin=None):
    out = tmp_path / f"opened-{len(list(tmp_path.glob('opened-*')))}.json"
    code = OPENED.replace("OUT", repr(str(out))).replace("RUNCACHED", repr(str(SANDBOX / "runcached.py")))
    env = {key: value for key, value in os.environ.items() if not key.startswith(("CODEX", "CLAUDE", "ANTHROPIC"))}
    env.update(XDG_STATE_HOME=str(tmp_path / "state"), HOME=str(tmp_path / "home"))
    done = subprocess.run([sys.executable, "-I", "-c", code, "runcached.py", str(SANDBOX / script), *argv],
                          input=stdin, capture_output=True, timeout=120, env=env)
    return done, [Path(name).name.split(".")[0] for name in json.loads(out.read_text())]  # (a .py or its .pyc)


def test_a_connections_watch_reads_none_of_mcps_other_parts(tmp_path):
    (tmp_path / "w").mkdir()
    done, opened = opened_by(tmp_path, "mcp_06_watch_log_reader.py", "--internal-watch", str(tmp_path / "w"), "srv",
                             "64m", "512m", "64", "--", sys.executable, "-c", "raise SystemExit(3)")
    assert done.returncode == 3, done.stderr
    assert "mcp_06_watch_log_reader" in opened
    # (runtime.py: the record of its end, written once the connection ended - safeguards' Redactor, activity.py)
    assert not [name for name in opened if name.startswith("mcp_0") and name != "mcp_06_watch_log_reader"
                or name in ("mcp", "agent_sandbox", "launchlog")], opened
    record = json.loads((tmp_path / "w/safeguards.jsonl").read_text().splitlines()[-1])
    assert record["kind"] == "mcp-server" and "exit status 3" in record["why"] and record["target"] == "srv"
    # mcp.py --internal-watch runs the same code (an older server's command line; the tests' own)
    done = subprocess.run([sys.executable, "-I", str(SANDBOX / "mcp.py"), "--internal-watch", "x"],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 2 and "usage: mcp.py --internal-watch" in done.stderr


def test_a_servers_log_reader_reads_none_of_mcps_other_parts(tmp_path):
    folder = tmp_path / "state/sandbox-ai/mcp/srv"
    (folder / "approvals").mkdir(parents=True)
    # (an open question: approvals.py is loaded for it - without one only once one is asked, perf 0.2.92 p2)
    (folder / "approvals" / "1-2-3.json").write_text(json.dumps({"id": "1-2-3", "kind": "mcp"}))
    call = json.dumps({"tool": "t", "time": "2026-12-31T10:00:00"})
    done, opened = opened_by(tmp_path, "mcp_06_watch_log_reader.py", "--internal-log", str(folder),
                             stdin=f"server says hi\nsandbox-ai-mcp-call {call}\n".encode())
    assert done.returncode == 0, done.stderr
    assert (folder / "supervisor.log").read_text() == "server says hi\n"
    assert json.loads((folder / "mcp-calls.jsonl").read_text()) == {"tool": "t", "time": "2026-12-31T10:00:00",
                                                                   "server": "srv"}
    assert "approvals" in opened, "its questions are still notified (approvals.watch)"
    assert not [name for name in opened if name.startswith("mcp_0") and name != "mcp_06_watch_log_reader"
                or name in ("mcp", "agent_sandbox", "runtime")], opened  # (launchlog: approvals.py's own)


def test_the_log_reader_and_the_watch_are_started_from_the_last_part(m, tmp_path):
    assert m.LOG_READER == m.MCP_PARTS[-1] == "mcp_06_watch_log_reader.py"
    assert m.watched(tmp_path, "srv", {}, ["podman", "run", "img"])[:5] == [*m.cached_script(m.LOG_READER),
                                                                           "--internal-watch"]


def test_the_standalone_helpers_are_mcps(m):
    spec = importlib.util.spec_from_file_location("watch_alone_for_perf_092_p1", SANDBOX / "mcp_06_watch_log_reader.py")
    alone = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(alone)
    assert "cli" not in vars(alone) and alone.HERE == m.HERE and alone.PROC == Path("/proc")
    for text in ["plain", "tab\tand\nnewline", "\x1b[31mred", "bidi \u202e x", "\x00\x7f\x9f", "\udcff", "", 42]:
        assert alone.shown_text(text) == m.shown_text(text)
    for instance in ("srv", "srv.0000abcd", "a.b.c", ""):
        assert alone.server_of(instance) == m.server_of(instance)
    for size in ("512m", "2g", " 1G ", "1t", "x", None, 5):
        assert alone.size_mib(size) == m.size_mib(size)
    # As a part it defines no copies of its own: mcp.py's functions are the ones its code calls.
    assert m.ContainerWatch.__init__.__globals__ is vars(m) and m.shown_text.__code__.co_filename.endswith(
        "mcp_01_definitions_egress_checks.py")
