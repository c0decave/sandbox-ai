"""Review 0.2.92, area mcp, round 2: the findings fixed (docs/reviews/092/mcp-r2.md)."""
import importlib.util
from pathlib import Path
import types

import pytest

import test_mcp as tm
from test_mcp import isolated  # noqa: F401  (fixture)

m = tm.m
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def secrets_here(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)


def transfer_module():
    spec = importlib.util.spec_from_file_location("sandbox_transfer_mcp_r2", ROOT / "sandbox" / "transfer_mcp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# F1: a remote server's login is the secret MCP_KEY_NAME / MCP_OAUTH_NAME of its name in capitals, '-' as '_': `mcp add`
# refuses a name that shares it with another remote server (final review 0.2.91), `mcp import` (and so `mcp copy` and
# a session's copy or move, which import there) did not - the import of a server of another URL as w_gh beside w-gh
# said "an API key, kept": the relay sent w-gh's key to the other URL.

def test_import_refuses_a_name_that_shares_a_remote_servers_login(secrets_here):
    mc = m.copy_module()
    m.add_remote("w-gh", "https://a.example.org/mcp", key=True, out=[].append)
    m.remote_module().save_key("w-gh", "KEY-OF-A")
    m.add_remote("other", "https://b.example.net/mcp", key=True, out=[].append)
    document = mc.read_document(__import__("json").dumps(mc.export("other")))
    for name in ("w_gh", "W-GH", "w-GH"):
        plan = mc.plan_import(document, as_name=name, secrets=set())
        assert not plan["ok"]
        problem = [p for p in plan["problems"] if p["kind"] == "name"]
        assert problem and "w-gh" in problem[0]["text"] and "--as NEWNAME" in problem[0]["fix"]
    assert "w_gh" not in m.definitions()
    # (its own name, replaced: nothing shared with another server)
    assert mc.plan_import(document, as_name="other", replace=True, secrets=set())["ok"]
    assert mc.plan_import(document, as_name="w-gh2", secrets=set())["ok"]


def test_a_sessions_own_remote_server_is_renamed_where_its_name_would_share_a_login(secrets_here):
    """settle(): a server of yours (along "own") whose name is taken there is that user's own (not registered); one
    whose name only shares another server's login there is renamed (NAME-PROJECT) - never taken for theirs, which left
    the copy's --mcp NAME naming a server that host does not have."""
    t = transfer_module()
    mc = m.copy_module()
    m.add_remote("w-gh", "https://a.example.org/mcp", key=True, out=[].append)
    m.add_remote("mine", "https://b.example.net/mcp", key=True, out=[].append)
    exported = {**mc.export("mine"), "name": "W_GH", "along": "own"}
    s = types.SimpleNamespace(session_state=lambda: types.SimpleNamespace(module=lambda name: m),
                              launcher=m.launcher)
    written = []

    class Target:
        there = "this machine"

        def plan(self, document, name, paths, dry_run=True):
            plan = mc.plan_import(mc.read_document(__import__("json").dumps(document)), as_name=name, paths=paths,
                                  secrets=set())
            if not dry_run and not plan["problems"]:
                written.append(name)
            return plan, 1 if plan["problems"] else 0

        def definition_of(self, name):
            return m.definitions().get(name)

    result = t.settle(s, Target(), {"W_GH": exported}, lambda path: path, "proj")
    assert result["theirs"] == [] and result["renames"] == {"W_GH": "W_GH-proj"} and written == ["W_GH-proj"]


# F2: `mcp set REMOTE --tool-timeout 30` (the one change r1 left it) said "limits now 512m, 10 CPUs, 128 processes,
# /tmp 64m" of a server that runs no container here.

def test_set_of_a_remote_servers_tool_timeout_names_no_limits(secrets_here):
    m.add_remote("hosted", "https://mcp.example.org/mcp", out=[].append)
    said = []
    result = m.set_server("hosted", {"tool_timeout": 30}, out=said.append)
    assert result["changed"] == ["tool_timeout"] and "limits" not in result["message"] and said == [result["message"]]


# F3: a start of a host (HOST:NAME, HOST one of `sandbox-ai hosts`) is run there for limits, service, stop ... (dead-end
# rounds R19/R22/R25), not for the commands of this area that act on a running start: `mcp attach demo nas:web`,
# `kits attach nas:web KIT`, `plugins attach nas:web P@M` ... said "nothing named nas:web runs or is kept" - the app
# and the web page run them there.

def main_module():
    spec = importlib.util.spec_from_file_location("sandbox_ai_main_mcp_r2", ROOT / "sandbox" / "main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HOSTS = {"nas": {"ssh": "u@host"}}


@pytest.mark.parametrize("command, rest, there", [
    ("mcp", ["attach", "demo", "nas:web"], ["attach", "demo", "web"]),
    ("mcp", ["attach", "--live", "demo", "nas:web", "--json"], ["attach", "--live", "demo", "web", "--json"]),
    ("mcp", ["attach", "--helper", "codex", "nas:web", "--live"], ["attach", "--helper", "codex", "web", "--live"]),
    ("mcp", ["detach", "demo", "nas:web"], ["detach", "demo", "web"]),
    ("mcp", ["change", "demo", "nas:web", "-l", "memory=1g"], ["change", "demo", "web", "-l", "memory=1g"]),
    ("mcp", ["start", "demo", "--for", "nas:web"], ["start", "demo", "--for", "web"]),
    ("mcp", ["start", "demo", "--for=nas:web"], ["start", "demo", "--for=web"]),
    ("mcp", ["exchange", "nas:web", "demo", "--empty"], ["exchange", "web", "demo", "--empty"]),
    ("kits", ["attach", "nas:web", "default"], ["attach", "web", "default"]),
    ("kits", ["detach", "nas:web", "default"], ["detach", "web", "default"]),
    ("kits", ["restart-agent", "nas:web"], ["restart-agent", "web"]),
    ("plugins", ["attach", "nas:web", "p@m"], ["attach", "web", "p@m"]),
    ("plugins", ["detach", "nas:web", "p@m"], ["detach", "web", "p@m"]),
])
def test_the_start_of_a_host_runs_the_mcp_and_kits_commands_there(command, rest, there):
    main = main_module()
    assert main.on_host(command, rest, load=lambda: HOSTS) == ("nas", there)


@pytest.mark.parametrize("command, rest", [
    ("mcp", ["attach", "demo", "box:web"]),             # (no host of yours: this machine's start, its refusal)
    ("mcp", ["allow", "demo", "--allow-host", "nas:443"]),  # (a target, never a start)
    ("mcp", ["add", "hub:binwalk"]),                     # (a catalog entry)
    ("mcp", ["attach", "nas:x", "web"]),                 # (a server's name at the server's place)
    ("mcp", ["attach", "demo", "nas:web", "--help"]),
    ("kits", ["show", "nas:web"]),
    ("kits", ["attach", "web", "--skill", "nas:dir"]),
])
def test_what_is_no_start_of_a_host_stays_here(command, rest):
    assert main_module().on_host(command, rest, load=lambda: HOSTS) is None


def test_e2e_kits_and_mcp_attach_of_a_hosts_start_reach_that_host(tmp_path):
    """Through the real ./sandbox-ai: the command reaches the host (a fake ssh records what it was asked to run)."""
    import json
    import os
    import subprocess
    import sys
    home = tmp_path / "home"
    (home / ".config/sandbox-ai").mkdir(parents=True)
    (home / ".config/sandbox-ai/hosts.json").write_text(json.dumps({"version": 1, "hosts": {"nas": {"ssh": "u@host"}}}))
    bin_dir, log = tmp_path / "bin", tmp_path / "ssh.log"
    bin_dir.mkdir()
    (bin_dir / "ssh").write_text(f"#!{sys.executable}\nimport sys\nopen({str(log)!r}, 'a').write(' '.join(sys.argv[1:]) "
                                 "+ '\\n')\nprint('{\"done\": true}') if '-O' not in sys.argv else None\n")
    (bin_dir / "ssh").chmod(0o755)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_", "CODEX"))}
    env.update(HOME=str(home), PATH=f"{bin_dir}:{env.get('PATH', '/usr/bin:/bin')}", SANDBOX_AI_UPDATE_MODE="off",
               SANDBOX_AI_NO_AUTO_BUILD="1")
    for argv, asked in ((["kits", "attach", "nas:web", "default", "--json"], "kits attach web default --json"),
                        (["mcp", "attach", "demo", "nas:web", "--live", "--json"], "mcp attach demo web --live --json")):
        done = subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=env, capture_output=True, text=True, timeout=120,
                              stdin=subprocess.DEVNULL)
        sent = log.read_text() if log.exists() else ""
        assert asked in sent and "nothing named nas:web" not in done.stderr, (argv, done.stdout, done.stderr, sent)


# F4: `service get nas:web pcap/a.pcap --to PATH` ran the whole command on nas (service is a HOST_RUN_COMMAND): the
# file was written on nas, and "pcap/a.pcap -> PATH" named a path of that host's - nothing arrived here. Now it is
# fetched from there piece by piece (`service get web FILE --json --offset N`, as the app fetches one) and written here.

def service_live():
    spec = importlib.util.spec_from_file_location("sandbox_service_live_r2", ROOT / "sandbox" / "service_live.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_host(content, chunk=3, fail_at=None):
    import base64
    import json
    asked = []

    def run(host, args, timeout=120, **_):
        asked.append((host, list(args)))
        offset = int(args[args.index("--offset") + 1])
        if fail_at is not None and offset >= fail_at:
            return 1, "", "sandbox-ai service: web runs no service named pcap\n"
        data = content[offset:offset + chunk]
        return 0, json.dumps({"ok": True, "name": "pcap/a.pcap", "size": len(content), "offset": offset,
                              "data": base64.b64encode(data).decode(),
                              "more": offset + len(data) < len(content)}), ""
    return run, asked


def test_service_get_of_a_hosts_start_writes_the_file_here(tmp_path):
    sl = service_live()
    run, asked = fake_host(b"0123456789")
    said = []
    target = tmp_path / "got.pcap"
    assert sl.get_on_host("nas", ["get", "web", "pcap/a.pcap", "--to", str(target)], run=run, out=said.append) == 0
    assert target.read_bytes() == b"0123456789"
    assert all(host == "nas" and args[:5] == ["service", "get", "web", "pcap/a.pcap", "--json"] for host, args in asked)
    assert said == [f"pcap/a.pcap -> {target}"]
    folder = tmp_path / "caps"
    folder.mkdir()
    assert sl.get_on_host("nas", ["get", "web", "pcap/a.pcap", "--to", str(folder)], run=run, out=said.append) == 0
    assert (folder / "a.pcap").read_bytes() == b"0123456789"


def test_service_get_of_a_hosts_start_to_standard_output(tmp_path):
    import io
    sl = service_live()
    run, _ = fake_host(b"abcdefg")
    sink = io.BytesIO()
    assert sl.get_on_host("nas", ["get", "web", "pcap/a.pcap", "--to", "-"], run=run, out=[].append, stdout=sink) == 0
    assert sink.getvalue() == b"abcdefg"


def test_service_get_of_a_hosts_start_that_fails_leaves_nothing_and_says_why(tmp_path, capsys):
    sl = service_live()
    run, _ = fake_host(b"0123456789", fail_at=3)
    target = tmp_path / "got.pcap"
    assert sl.get_on_host("nas", ["get", "web", "pcap/a.pcap", "--to", str(target)], run=run, out=[].append) == 1
    assert not target.exists() and "runs no service named pcap" in capsys.readouterr().err
    (tmp_path / "there.pcap").write_bytes(b"keep")
    run, asked = fake_host(b"0123456789")
    assert sl.get_on_host("nas", ["get", "web", "pcap/a.pcap", "--to", str(tmp_path / "there.pcap")], run=run,
                          out=[].append) == 1
    assert (tmp_path / "there.pcap").read_bytes() == b"keep" and "is there already" in capsys.readouterr().err


def test_main_fetches_service_get_of_a_hosts_start_and_leaves_json_to_the_host():
    main = main_module()
    called = []

    class Live:
        @staticmethod
        def get_on_host(host, rest):
            called.append((host, rest))
            return 0
    assert main.host_run_here("service", ["get", "nas:web", "pcap/a.pcap"], ("nas", ["get", "web", "pcap/a.pcap"]),
                              load=lambda name: Live) == 0
    assert called == [("nas", ["get", "web", "pcap/a.pcap"])]
    assert main.host_run_here("service", ["get", "nas:web", "pcap/a.pcap", "--json"],
                              ("nas", ["get", "web", "pcap/a.pcap", "--json"]), load=lambda name: Live) is None
    assert main.host_run_here("service", ["files", "nas:web"], ("nas", ["files", "web"]), load=lambda name: Live) is None


# F5: `mcp logs NAME --follow --json` printed its JSON document and then the log's lines as raw text: what followed was
# no JSON. Now JSON lines: the document on one line, then {"instance", "line"} for each line that comes.

def test_mcp_logs_follow_json_is_json_lines(isolated):
    import json
    log = m.state_dir("radare2") / "supervisor.log"
    log.parent.mkdir(parents=True)
    log.write_text("mcp-server: first\n")
    said = []

    def later(_seconds):
        with open(log, "a") as stream:
            stream.write("mcp-server: second\n")
    assert m.logs("radare2", lines=5, follow=True, as_json=True, out=said.append, rounds=1, sleep=later) == 0
    documents = [json.loads(line) for text in said for line in text.splitlines()]
    assert len(documents) == len("\n".join(said).splitlines()) == 2
    assert documents[0]["name"] == "radare2" and documents[1] == {"instance": "radare2", "line": "mcp-server: second"}
    said.clear()
    assert m.logs("radare2", lines=5, as_json=True, out=said.append) == 0  # (without --follow: one document, as before)
    assert len(said) == 1 and json.loads(said[0])["instances"][0]["lines"]
