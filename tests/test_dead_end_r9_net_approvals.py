"""Dead-end round 9, slice 3 (network, allow-list, connection proxy, approvals, DNS blocklists, the package guard): a
next step a command names that sandbox-ai can do is offered right there - asked once on a terminal, `--fix` for
scripts - and done, then the command goes on; never only a line to copy (user 2026-12-26: "du solltest doch alle
sackgassen finden und beheben"). Through the real ./sandbox-ai where it can run here (a fake list server on
loopback, XDG folders of the test's own), else through each command's main()."""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_fixes_e2e import on_terminal  # noqa: E402


def load(name, file=None):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_r9_s3", ROOT / "sandbox" / (file or f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Cli:
    """./sandbox-ai with XDG folders of its own (and on_terminal's host shape: command, env, workspace)."""

    def __init__(self, home, **env):
        self.workspace = home
        self.env = {**os.environ, "XDG_DATA_HOME": str(home / "data"), "XDG_CONFIG_HOME": str(home / "config"),
                    "XDG_STATE_HOME": str(home / "state"), "XDG_CACHE_HOME": str(home / "cache"), "NO_COLOR": "1",
                    **env}
        self.env.pop("SANDBOX_AI_FIX", None)

    def command(self, *args):
        return [str(ROOT / "sandbox-ai"), *args]

    def run(self, *args):
        return subprocess.run(self.command(*args), capture_output=True, text=True, env=self.env, cwd=self.workspace,
                              timeout=120, stdin=subprocess.DEVNULL)


# --- DNS blocklists: the sync a command names is done ------------------------------------------------------------

LISTS = {"/plain": b"phish.example.net\nads.example.com\n", "/other": b"bad.example.org\n"}


@pytest.fixture
def lists_server():
    served = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            served.append(self.path)
            body = LISTS.get(self.path)
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", served
    server.shutdown()
    server.server_close()


@pytest.fixture
def dns_cli(tmp_path, lists_server):
    base, served = lists_server
    entries = [{"id": "fake-plain", "name": "Fake plain", "category": "security", "source": "Fake",
                "url": f"{base}/plain", "format": "domains", "license": "MIT", "recommended": True},
               {"id": "fake-other", "name": "Fake other", "category": "ads-tracking", "source": "Fake",
                "url": f"{base}/other", "format": "domains", "license": "MIT"}]
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"format": 1, "categories": [], "lists": entries}))
    cli = Cli(tmp_path, SANDBOX_AI_DNS_LISTS_CATALOG=str(catalog))
    cli.served = served
    return cli


def synced(cli):
    return sorted(path.name for path in (cli.workspace / "data" / "sandbox-ai" / "dns-lists").glob("*.list")
                  if not path.name.startswith("telemetry")) \
        if (cli.workspace / "data" / "sandbox-ai" / "dns-lists").is_dir() else []


def test_enable_syncs_the_lists_it_ticked_with_fix(dns_cli):
    done = dns_cli.run("dns-lists", "enable", "fake-plain", "--fix")
    assert done.returncode == 0, done.stderr
    assert "ticked fake-plain" in done.stdout and "sync them now (--fix)" in done.stderr, (done.stdout, done.stderr)
    assert "fake-plain.list" in synced(dns_cli) and "/plain" in dns_cli.served


def test_enable_without_a_terminal_names_the_sync_and_syncs_nothing(dns_cli):
    done = dns_cli.run("dns-lists", "enable", "fake-plain")
    assert done.returncode == 0 and "sandbox-ai dns-lists sync" in done.stdout and not dns_cli.served


def test_enable_asks_on_a_terminal_and_syncs(dns_cli):
    status, said = on_terminal(dns_cli, "dns-lists", "enable", "fake-plain", answers=[("[Y/n]", "")])
    assert status == 0, said
    assert "sync them now (sandbox-ai dns-lists sync fake-plain)? [Y/n]" in said and "fake-plain.list" in synced(dns_cli)


def test_sync_with_nothing_ticked_ticks_the_recommended_ones_when_asked(dns_cli):
    done = dns_cli.run("dns-lists", "sync")
    assert done.returncode == 2 and "no list is ticked" in done.stderr and not dns_cli.served
    done = dns_cli.run("dns-lists", "sync", "--fix")
    assert done.returncode == 0, done.stderr
    assert "fake-plain.list" in synced(dns_cli) and "fake-other.list" not in synced(dns_cli)
    assert "ticked fake-plain" in done.stdout


def test_status_offers_the_sync_of_what_is_not_synced(dns_cli):
    assert dns_cli.run("dns-lists", "enable", "fake-plain", "fake-other").returncode == 0
    done = dns_cli.run("dns-lists", "status")
    assert "not synced" in done.stdout and not dns_cli.served  # (looked at, without a terminal: nothing done)
    done = dns_cli.run("dns-lists", "status", "--fix")
    assert done.returncode == 0, done.stderr
    assert synced(dns_cli) == ["fake-other.list", "fake-plain.list"]


# --- the package guard: the copy a command needs is built when asked ------------------------------------------------

@pytest.fixture
def packages_home(tmp_path, monkeypatch):
    import test_packages_cmd as cmd
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("SANDBOX_AI_FIX", raising=False)
    cmd._plenty_of_room(monkeypatch)
    pk = load("packages")
    import zipfile
    folder = tmp_path / "osv"  # (a small OSV dump, as test_packages_cmd's)
    folder.mkdir()
    with zipfile.ZipFile(folder / "npm.zip", "w") as archive:
        for entry in cmd.ADVISORIES[:2]:
            archive.writestr(f"{entry['id']}.json", json.dumps(entry))
    built = []

    def refresh(out=print, **_options):  # (the daily update's build, from the test's dump: no network)
        built.append(True)
        info = pk.sync_osv([str(folder)], out=lambda line: None, progress=False)
        return {"ok": True, "via": "osv", "error": None, "status": info}
    monkeypatch.setattr(pk, "refresh", refresh)
    pk.built = built
    return pk


def test_check_without_a_copy_builds_it_when_asked_and_checks_again(packages_home, monkeypatch, capsys):
    pk, said = packages_home, []
    assert pk.main(["check", "npm:evil-pkg@0.0.1"], out=said.append) == 2 and not pk.built
    assert "NOT CHECKED" in said[0] and "packages update fetches it" in capsys.readouterr().err
    monkeypatch.setenv("SANDBOX_AI_FIX", "1")
    said.clear()
    assert pk.main(["check", "npm:evil-pkg@0.0.1"], out=said.append) == 1 and pk.built
    assert any("KNOWN MALICIOUS: MAL-2025-1" in line for line in said), said


def test_status_without_a_copy_builds_it_when_asked(packages_home, monkeypatch):
    pk, said = packages_home, []
    assert pk.main(["status"], out=said.append) == 0 and not pk.built
    monkeypatch.setenv("SANDBOX_AI_FIX", "1")
    assert pk.main(["status"], out=said.append) == 0 and pk.built
    assert pk.status()["present"]


def test_a_source_that_publishes_no_copy_offers_the_build_from_osv(packages_home, monkeypatch, capsys):
    pk, said = packages_home, []

    def unpublished(*_args, **_options):
        raise pk.NotPublished("no copy of the known malicious packages is published at X (404). sandbox-ai "
                              "packages sync --osv builds one here from OSV's own dumps")
    built = []
    monkeypatch.setattr(pk, "sync", unpublished)
    monkeypatch.setattr(pk, "sync_osv", lambda origin, **_o: built.append(origin) or pk.status())
    assert pk.main(["sync"], out=said.append) == 2 and not built
    assert "--osv builds one here" in capsys.readouterr().err
    monkeypatch.setenv("SANDBOX_AI_FIX", "1")
    assert pk.main(["sync"], out=said.append) == 0 and built == [None]
    assert any("nobody signed them" in line for line in said)


# --- a stopped or renamed start a command names ------------------------------------------------------------------

def test_every_stopped_hint_that_names_a_command_is_one_whose_resume_is_offered():
    """A stopped start's refusal names the resume only where the command goes on once it runs again (net.RESUME_FOR:
    asked once, resumed, the command goes on); where nothing is left to do it names no command at all. (The history's
    pointer to `activity` is offered by `approvals history` itself.)"""
    net = load("net")
    for command, hint in net.STOPPED_HINTS.items():
        if "sandbox-ai" in hint and command != "approvals history":
            assert command in net.RESUME_FOR or command.startswith("workspace "), (command, hint)
    entry = {"name": "web", "state": "stopped", "kind": "session"}
    for command in ("workspace list", "git-logins list", "secrets list", "devices list", "net show"):
        assert net.resumable(entry, command), command
    for command in ("net revoke", "net untaint", "devices remove"):
        assert not net.resumable(entry, command) and "sandbox-ai" not in net.STOPPED_HINTS[command], command


def test_a_renamed_start_is_followed_to_its_new_name(monkeypatch, capsys):
    from types import SimpleNamespace
    net = load("net")
    monkeypatch.setattr(net, "starts_module", lambda: SimpleNamespace(
        entries=lambda *a, **k: [], valid_name=lambda name: True,
        history=lambda name: [{"event": "rename", "to": "web2"}] if name == "web" else []))
    runs = {"claude-1": {"run": "claude-1", "name": "web2", "start": "web2"}}
    assert net.choose(runs, "web", command="net show")["run"] == "claude-1"
    assert "web was renamed: it is web2 now" in capsys.readouterr().err
    with pytest.raises(net.NotRunning, match="was renamed: it is web2 now"):  # (not running under its new name)
        net.choose({}, "web", command="net show")


def test_a_cut_that_waited_for_the_resume_is_tried_once_more(tmp_path, monkeypatch):
    net = load("net")
    (tmp_path / "run.json").write_text(json.dumps({"run": "claude-1"}))
    (tmp_path / net.CUT_PENDING).write_text(json.dumps([{"op": "cut", "mode": "all", "by": ["claude-1"]}]))
    tries = []

    def ask(directory, request, *args, **kwargs):
        tries.append(request)
        if len(tries) == 1:
            raise ValueError("the sandbox does not answer yet")
        return {"cut": "all", "cuts": {"claude-1": "all"}}
    monkeypatch.setattr(net, "ask", ask)
    monkeypatch.setattr(net, "PENDING_RETRY_SECONDS", 0)
    assert [error for _, error in net.apply_pending_cut(tmp_path)] == [None] and len(tries) == 2
    assert not (tmp_path / net.CUT_PENDING).exists()


def test_a_run_without_a_kill_switch_is_stopped_when_asked(tmp_path, monkeypatch):
    net = load("net")
    record = {"run": "claude-1", "name": "web", "start": "web", "directory": str(tmp_path)}  # (no "net_cut": older)
    fixes, asked, ran = net.fixes_module(), [], []
    monkeypatch.setattr(fixes, "choice_asked", lambda question, **k: asked.append(question) or True)
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    said = []
    assert net.cut_runs({"claude-1": record}, record, "all", out=said.append, alone=True) == 0
    assert "has no kill switch" in " ".join(said) and asked and "stop it now instead" in asked[0]
    assert ran == [["sandbox-ai", "stop", "web"]]
    monkeypatch.setattr(fixes, "choice_asked", lambda question, **k: False)  # (declined, or no terminal)
    assert net.cut_runs({"claude-1": record}, record, "all", out=said.append, alone=True) == 1 and len(ran) == 1


# --- net: what a refusal named is done ----------------------------------------------------------------------------

def test_net_stop_of_a_session_or_an_mcp_server_stops_it_the_way_it_is_stopped():
    net, ran, said = load("net"), [], []

    def run(command, terminal=False):
        ran.append(command)
        return 0, []
    assert net.stop({"run": "claude-1", "session": "s1", "name": "web"}, out=said.append, run_command=run) == 0
    assert net.stop({"run": "mcp-jadx"}, out=said.append, run_command=run) == 0
    assert ran == [["sandbox-ai", "stop", "web"], ["sandbox-ai", "mcp", "stop", "jadx"]], ran
    assert not any("use:" in line for line in said)


def test_an_older_run_names_the_restart_that_gives_it_as_words():
    from types import SimpleNamespace
    net = load("net")
    record = {"run": "claude-1", "start": "web", "proxy": True, "version": "0.1.50", "directory": "/nonexistent"}
    net.api_keys_file = lambda record: Path("/nonexistent/api-keys.json")
    args = SimpleNamespace(command="allow", api_key=["api.example.com=KEY"], run="web")
    with pytest.raises(ValueError, match="older than 0.1.92") as refused:
        net.api_key_requests(args, record)
    assert refused.value.restart == ["resume", "web", "--restart", "--api-key", "api.example.com=KEY"]
    assert not hasattr(net.restart_refusal("x", {"run": "claude-1"}, ["--api-key", "a=b"]), "restart")


def test_a_login_for_a_server_on_the_hosts_loopback_relays_its_port_when_asked(monkeypatch):
    from types import SimpleNamespace
    net = load("net")
    fixes = net.fixes_module()
    login = ("env", {"loopback": True, "port": 3000, "url": "http://127.0.0.1:3000", "host": "127.0.0.1"})
    monkeypatch.setattr(fixes, "choice_asked", lambda question, **k: False)
    args = SimpleNamespace(allow_host_port=[], presets=[], allow_host=[])
    notes = net.git_network(args, [login])
    assert args.allow_host_port == [] and "relay it now: sandbox-ai net allow --allow-host-port 3000" in notes[0]
    monkeypatch.setattr(fixes, "choice_asked", lambda question, **k: "relay its port 3000" in question)
    assert net.git_network(args, [login]) == [] and args.allow_host_port == [3000]


# --- approvals: what a refusal or a note named is done ------------------------------------------------------------

@pytest.fixture
def redecided(tmp_path, monkeypatch):
    """approvals.redecide over an answered question of a fake run: the supervisor's answers recorded."""
    ap = load("approvals")
    record = {"run": "claude-1", "directory": str(tmp_path), "workspace": str(tmp_path / "project")}
    question = {"id": "q1", "kind": "connect", "host": "example.com", "port": 443,
                "result": {"decision": "allow", "scope": "always", "name": "example.com"}}
    asked, sent, forgot = [], [], []
    monkeypatch.setattr(ap, "answered_question", lambda ident, runs=None: ("web", record, question))
    monkeypatch.setattr(ap, "keep_for_resume", lambda *a, **k: None)
    monkeypatch.setattr(ap, "mark_changed", lambda *a, **k: None)
    monkeypatch.setattr(ap, "forget", lambda project, entry: forgot.append((project, entry)) or True)
    net = ap.net()
    monkeypatch.setattr(net, "ask", lambda directory, request, *a, **k: sent.append(request) or {"forgot": True})
    return ap, net.fixes_module(), sent, forgot


def test_an_allow_a_run_cannot_keep_asks_the_question_again_when_asked(redecided, monkeypatch):
    ap, fixes, sent, _ = redecided
    monkeypatch.setattr(ap, "widest_answer", lambda *a, **k: "once")
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, *a, **k: False)
    with pytest.raises(ValueError, match="approves at most once"):
        ap.redecide("q1", "allow", out=lambda line: None, mark=False)
    assert sent == []
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, *a, **k: command[-2:] == ["ask-again", "q1"])
    ap.redecide("q1", "allow", out=lambda line: None, mark=False)
    assert sent == [{"op": "decide", "action": "forget", "question": "q1"}]


def test_a_deny_of_what_the_project_allows_always_forgets_it_there_too_when_asked(redecided, monkeypatch):
    ap, fixes, sent, forgot = redecided
    said = []
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, *a, **k: False)
    ap.redecide("q1", "deny", out=said.append, mark=False)
    assert forgot == [] and any("still allowed always" in line for line in said)
    monkeypatch.setattr(fixes, "step_asked", lambda what, command, *a, **k: command[2] == "forget")
    ap.redecide("q1", "deny", out=said.append, mark=False)
    assert forgot and forgot[0][1] == "example.com" and any(line.startswith("forgot example.com") for line in said)


def test_a_blocked_download_names_what_lets_it_pass():
    ap = load("approvals")
    entry = {"kind": "rule", "ruleset": ap.PACKAGE_RULESET, "rule": "min-age", "run": "claude-1"}
    assert "sandbox-ai approvals kinds claude-1 young-packages=ask" in ap.blocked_why(entry)
    assert "sandbox-ai packages says" not in ap.blocked_why({**entry, "rule": "malicious"})


def test_a_supervisor_that_takes_no_api_key_names_the_restart_with_the_keys(tmp_path, monkeypatch):
    net = load("net")
    record = {"run": "claude-1", "start": "web", "directory": str(tmp_path)}
    monkeypatch.setattr(net, "api_keys_file", lambda record: tmp_path / "api-keys.json")
    monkeypatch.setattr(net, "ours", lambda path: True)

    def ask(*_args, **_kwargs):
        raise ValueError("op must be allow or revoke")
    monkeypatch.setattr(net, "ask", ask)
    with pytest.raises(ValueError, match="older than 0.1.92") as refused:
        net.write_api_keys(record, [{"host": "api.example.com", "name": "KEY", "secret": "OTHER"}])
    assert refused.value.restart == ["resume", "web", "--restart", "--api-key", "api.example.com=KEY=OTHER"]
