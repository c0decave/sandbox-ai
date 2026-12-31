"""Dead-end round R06 of the 0.2.90 gate (network, approvals, proxy, modes, secrets, privacy, rules; 2026-12-28): what
these commands refused with only a line to copy - an option to restart with, an environment variable to set, a flag
to add - is offered right there (asked once on a terminal, a button in the app and the web page) and done."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_net import net, no_login_runtime, sandbox  # noqa: E402,F401 - the fixtures of a run with a real supervisor


def session_of(sandbox, **config):
    """The run's session folder with CONFIG as its config.json, the run named after the kept start "web"."""
    record = json.loads((sandbox["run"] / "run.json").read_text())
    (sandbox["run"] / "run.json").write_text(json.dumps({**record, "start": "web"}))
    session = Path(record["session_dir"])
    (session / "config.json").write_text(json.dumps(config))
    return session


# --- net allow *.DOMAIN in a run with real DNS: the restart that gives it, offered ------------------------------

def test_a_wildcard_refused_for_real_dns_names_the_restart_that_gives_it(sandbox, capsys, monkeypatch):
    session = session_of(sandbox, ask=True, address_by_name="ask")
    (session / "resolv.conf").write_text("nameserver 1.1.1.1\n")  # started with --dns: the stub is bypassed
    offered = []
    monkeypatch.setattr(net.fixes_module(), "restart_offered", lambda exc, *a, **k: offered.append(exc.restart))
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "*.example.org"], out=lambda line: None) == 1
    assert offered == [["resume", "web", "--restart", "--address-by-name", "verified", "--allow-host",
                        "*.example.org"]]
    assert "start it again with" not in capsys.readouterr().err  # (no line to copy: the restart is asked)


def test_net_allow_json_says_a_restart_refusal_as_the_app_and_the_web_read_it(sandbox, capsys):
    session = session_of(sandbox, ask=True, address_by_name="ask")
    (session / "resolv.conf").write_text("nameserver 1.1.1.1\n")
    lines = []
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "*.example.org", "--json"], out=lines.append) == 1
    said = json.loads(lines[-1])
    assert said["ok"] is False and said["code"] == "restart"
    assert said["restart"] == ["resume", "web", "--restart", "--address-by-name", "verified", "--allow-host",
                               "*.example.org"]


def test_net_allow_json_says_what_it_allowed_in_one_object(sandbox):
    lines = []
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "example.org", "--json"], out=lines.append,
                    resolver=lambda hosts: {host: ["192.0.2.50"] for host in hosts}) == 0
    said = json.loads(lines[-1])
    assert said["ok"] is True and "allowed until the sandbox ends" in said["output"]


def test_a_wildcard_refused_for_ask_off_names_the_restart_that_asks(sandbox, monkeypatch):
    session_of(sandbox, ask=False)
    offered = []
    monkeypatch.setattr(net.fixes_module(), "restart_offered", lambda exc, *a, **k: offered.append(exc.restart))
    assert net.main(["allow", "codex-1234abcd", "--allow-domain", "example.org"], out=lambda line: None) == 1
    assert offered == [["resume", "web", "--restart", "--ask", "on", "--allow-domain", "example.org"]]


def test_a_wildcard_in_a_run_without_the_proxy_offers_no_restart(sandbox, capsys, monkeypatch):
    session_of(sandbox, ask=False)
    record = json.loads((sandbox["run"] / "run.json").read_text())
    (sandbox["run"] / "run.json").write_text(json.dumps({**record, "proxy": {"enabled": False}}))
    offered = []
    monkeypatch.setattr(net.fixes_module(), "restart_offered", lambda exc, *a, **k: offered.append(exc))
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "*.example.org"], out=lambda line: None) == 1
    assert not offered and "name the hosts one by one" in capsys.readouterr().err


# --- the web page: net allow's refusal with the restart that gives it, offered and taken ------------------------

from test_web import logged_in, w  # noqa: E402,F401
from test_web_restart_words import NODE, as_words, host_argv, page_request  # noqa: E402

WILDCARD_RESTART = ["resume", "web", "--restart", "--address-by-name", "verified", "--allow-host", "*.example.org"]


def test_the_service_answers_net_allow_with_the_restart_the_host_named(logged_in, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    refused = {"ok": False, "error": "it needs a restart", "refused": "it needs a restart", "code": "restart",
               "restart": WILDCARD_RESTART, "resume": None, "fixes": []}
    logged_in.runner.answers[("net", "allow")] = (1, json.dumps(refused), "")
    status, out = logged_in("POST", "/api/hosts/ct1/net/web", {"op": "allow", "allow_host": ["*.example.org"],
                                                                "confirm": True})
    assert status == 200 and out["ok"] is False and out["code"] == "restart", out
    assert out["restart"] == WILDCARD_RESTART and "sandbox-ai" not in out["error"]
    assert logged_in.runner.calls[-1] == ("ct1", ["net", "allow", "web", "--allow-host=*.example.org", "--json"])


@NODE
@pytest.mark.parametrize("words", [WILDCARD_RESTART,
                                   ["resume", "web", "--restart", "--ask", "on", "--allow-domain", "example.org"],
                                   ["resume", "web", "--restart", "--allow-host-port", "3000"],
                                   ["resume", "web", "--restart", "--no-inspect", "registry.example.org"]])
def test_the_page_restarts_with_what_net_allow_named_and_the_service_takes_it(logged_in, tmp_path, monkeypatch, words):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    request = page_request(tmp_path, words)
    assert request and request["body"]["confirm"] is True
    status, out, ran = host_argv(logged_in, request)
    assert status == 200, out
    assert [as_words(argv) for argv in ran] == [words]


def test_a_restart_with_ask_other_than_on_is_refused_by_the_service(logged_in, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/resume",
                            {"restart": True, "restart_with": [["--ask", "allow"]], "confirm": True})
    assert status == 400 and "--ask on" in out["error"]
    assert not [args for _, args in logged_in.runner.calls if args[:1] == ["resume"] and "--restart" in args]


def test_the_net_card_offers_the_restart_of_a_refused_allow():
    app = (Path(__file__).resolve().parents[1] / "sandbox" / "web" / "app.js").read_text()
    card = app[app.index("function networkCard("):app.index("function modeLabel(")]
    assert "r.ok === false" in card and "restartRequest(host, r.restart)" in card and "Resume and go on" in card


# --- secrets set: a keyring that refuses the secret - kept in sandbox-ai's own files, not a variable to set --------

import importlib.util  # noqa: E402
import io  # noqa: E402
import subprocess  # noqa: E402

_SS = importlib.util.spec_from_file_location("secret_store_r06", Path(__file__).resolve().parents[1]
                                             / "sandbox/secret_store.py")
ss = importlib.util.module_from_spec(_SS)
_SS.loader.exec_module(ss)


def refusing_keyring(kept=None):
    """A Secret Service that answers lookups (KEPT: name -> value) and refuses to store (no default collection)."""
    kept = {} if kept is None else kept

    def run(argv, input=None, **kwargs):
        if argv[1] == "store":
            return subprocess.CompletedProcess(argv, 1, "", "secret-tool: No such secret collection at path: "
                                                            "/org/freedesktop/secrets/collection/login\n")
        if argv[1] == "lookup":
            name = argv[-1]
            return subprocess.CompletedProcess(argv, 0 if name in kept else 1, kept.get(name, ""), "")
        if argv[1] == "clear":
            kept.pop(argv[-1], None)
            return subprocess.CompletedProcess(argv, 0, "", "")
        return subprocess.CompletedProcess(argv, 1, "", "")
    return ss.KeyringStore(run)


@pytest.fixture
def secrets_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("SANDBOX_AI_SECRETS", raising=False)
    monkeypatch.setenv(ss.PLAIN_CHOICE, "1")  # (the files' own question - a primary password - is not this test's)
    return tmp_path


def test_a_keyring_that_refuses_keeps_the_secret_in_the_files(secrets_home, monkeypatch, capsys):
    keyring = refusing_keyring()
    monkeypatch.setattr(ss, "store", lambda: keyring)
    lines = []
    assert ss.main(["set", "GH_PUSH"], stdin=io.StringIO("ghp_value\n"), out=lines.append) == 0
    assert ss.FileStore().get("GH_PUSH") == "ghp_value" and ss.get("GH_PUSH") == "ghp_value"
    assert len(lines) == 1 and lines[0].startswith("GH_PUSH kept (file") and "keyring refused" in lines[0]
    assert "SANDBOX_AI_SECRETS=file" not in capsys.readouterr().err + lines[0]


def test_a_refused_keyring_with_an_older_value_never_shadows_the_new_one(secrets_home, monkeypatch):
    kept = {"GH_PUSH": "old_value"}
    keyring = refusing_keyring(kept)
    monkeypatch.setattr(ss, "store", lambda: keyring)
    assert ss.main(["set", "GH_PUSH"], stdin=io.StringIO("new_value\n"), out=lambda line: None) == 0
    assert "GH_PUSH" not in kept and ss.get("GH_PUSH") == "new_value"


def test_a_refused_keyring_json_says_the_files_kept_it(secrets_home, monkeypatch):
    keyring = refusing_keyring()
    monkeypatch.setattr(ss, "store", lambda: keyring)
    lines = []
    assert ss.main(["set", "GH_PUSH", "--json"], stdin=io.StringIO("v\n"), out=lines.append) == 0
    assert json.loads(lines[-1]) == {"name": "GH_PUSH", "backend": "file", "encrypted": False}


def test_plain_on_a_keyring_machine_keeps_it_in_plain_files_as_chosen(secrets_home, monkeypatch):
    """The app's and the web's answer to "no primary password" (keep it unencrypted: --plain) after the keyring
    refused: taken, never "--plain is for the private files"."""
    monkeypatch.delenv(ss.PLAIN_CHOICE)
    keyring = refusing_keyring()
    monkeypatch.setattr(ss, "store", lambda: keyring)
    lines = []
    assert ss.main(["set", "GH_PUSH", "--plain"], stdin=io.StringIO("v\n"), out=lines.append) == 0
    assert ss.FileStore().get("GH_PUSH") == "v"


# --- secrets send: a secret of that name there - the one question replaces it, no --replace to add -------------

class FarHost:
    LOCAL = "local"

    def __init__(self):
        self.calls = []

    def load(self):
        return {"far": {}}

    def run(self, host, args, input=None, timeout=0):
        self.calls.append((host, args, input))
        return 0, "NAME kept (file)\n" if args[:2] == ["secrets", "set"] else "NAME  file\nTOKEN  file\n", ""


def test_send_over_a_secret_there_asks_once_and_replaces_it(monkeypatch):
    monkeypatch.setattr(ss, "get", lambda name: "value-1")
    monkeypatch.setattr(ss, "remote_names", lambda hosts, host: {"TOKEN"})
    asked, far = [], FarHost()
    assert ss.send("TOKEN", "far", lambda line: None, hosts=far, ask=lambda q: asked.append(q) or True) == 0
    assert len(asked) == 1 and "replaced" in asked[0]
    assert [c[1] for c in far.calls if c[1][:2] == ["secrets", "set"]] == [["secrets", "set", "TOKEN"]]


def test_send_over_a_secret_there_with_yes_alone_still_wants_replace(monkeypatch):
    monkeypatch.setattr(ss, "get", lambda name: "value-1")
    monkeypatch.setattr(ss, "remote_names", lambda hosts, host: {"TOKEN"})
    far = FarHost()
    with pytest.raises(ValueError, match="--replace"):
        ss.send("TOKEN", "far", lambda line: None, hosts=far, yes=True)
    assert not [c for c in far.calls if c[1][:2] == ["secrets", "set"]]


# --- net allow that worked: its one result line; how to keep it only in debug mode (quiet on success) ------------

def test_an_allow_that_worked_says_one_line_and_keeps_its_hint_for_debug_mode(sandbox, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_NOTES", raising=False)
    monkeypatch.delenv("SANDBOX_AI_DEBUG", raising=False)
    lines = []
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "example.org"], out=lines.append,
                    resolver=lambda hosts: {host: ["192.0.2.50"] for host in hosts}) == 0
    assert lines[-1] == "codex-1234abcd: allowed until the sandbox ends"
    assert not any("start with:" in str(line) for line in lines)
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    lines = []
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "example.net"], out=lines.append,
                    resolver=lambda hosts: {host: ["192.0.2.51"] for host in hosts}) == 0
    assert "start with: --allow-host example.net" in lines[-1]


# --- approvals all RUN on without a scope: asked for every host on a terminal; off when off is done --------------

from test_pentest_all import pki, rt, supervisor  # noqa: E402,F401


def test_all_on_without_any_scope_asks_for_every_host_on_a_terminal(tmp_path, monkeypatch, pki):  # noqa: F811
    decisions = rt.RunDecisions({}, pki["run"], None)
    ap, name, ended = supervisor(tmp_path, monkeypatch, pki, decisions)
    asked = []
    try:
        fixes = ap.net().fixes_module()
        monkeypatch.setattr(fixes, "choice_asked", lambda question, *a, **k: asked.append(question) or True)
        said = []
        assert ap.main(["all", name, "on"], out=said.append) == 0, said
        assert asked and "every host" in asked[0]
        assert decisions.profile["all"] is True and decisions.profile["scope"] == []
        asked.clear()
        assert ap.main(["all", name, "off"], out=said.append) == 0
        monkeypatch.setattr(fixes, "choice_asked", lambda question, *a, **k: asked.append(question) and False)
        assert ap.main(["all", name, "on"], out=said.append) != 0 and decisions.profile is None  # (declined)
    finally:
        ended()


def test_all_off_when_it_is_off_already_is_done(tmp_path, monkeypatch, pki):  # noqa: F811
    decisions = rt.RunDecisions({}, pki["run"], None)
    ap, name, ended = supervisor(tmp_path, monkeypatch, pki, decisions)
    said = []
    try:
        assert ap.main(["all", name, "off"], out=said.append) == 0, said
        assert said[-1].endswith("pentest-all: off")
    finally:
        ended()


# --- rules reload of a run that recorded no rulesets: its restart offered, not "stop it and start it again" -------

import test_rules_cmd as trc  # noqa: E402


def test_rules_reload_of_an_older_run_offers_its_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    directory, stop = trc.serve(tmp_path, trc.rt.RunRules({"rules": []}, tmp_path / "proxy-rules.json"))
    (directory / "run.json").write_text(json.dumps({"run": "claude-1", "agent": "claude", "pid": __import__("os").getpid(),
                                                    "workspace": str(tmp_path), "name": "web", "start": "web",
                                                    "started": "2026-11-10T08:00:00Z", "proxy": True}))
    offered = []
    monkeypatch.setattr(trc.L.FIXES, "restart_offered", lambda exc, *a, **k: offered.append(exc.restart))
    try:
        assert trc.rc.main(["reload", "web"], out=lambda line: None) == 1
        assert offered == [["resume", "web", "--restart"]]
        lines = []
        assert trc.rc.main(["reload", "web", "--json"], out=lines.append) == 1
        said = json.loads(lines[-1])
        assert said["code"] == "restart" and said["restart"] == ["resume", "web", "--restart"]
        assert len(offered) == 1  # (a program offers it itself)
    finally:
        stop.set()


# --- a lookup whose name points only into the LAN (nas.lan): the human's choice to open it, not a line to copy ----

import test_live_approvals as tla  # noqa: E402

live = tla.live  # (its fixtures: a registered run with a real control socket and broker)
no_login_runtime_approvals = tla.no_login_runtime


def lan_world(monkeypatch, addresses=("192.168.1.10",)):
    calls = []

    def fake_main(argv, out=print, resolver=None, **kwargs):
        calls.append((argv, resolver(["nas.lan"]) if resolver else None))
        return 0
    monkeypatch.setattr(tla.net, "main", fake_main)
    monkeypatch.setattr(tla.ap, "resolve", lambda name: list(addresses))
    monkeypatch.setattr(tla.ap, "policy_allows_host", lambda name: True)
    return calls


def test_an_open_lookup_of_a_lan_name_is_refused_without_the_choice(live, monkeypatch, capsys):
    calls = lan_world(monkeypatch)
    ident = tla.unanswered(live["broker"], "dns", {"name": "nas.lan"})
    status, _ = tla.cli("allow", ident, "--scope", "run")
    error = capsys.readouterr().err
    assert status == 1 and "non-public" in error and calls == []
    assert "sandbox-ai net allow" not in error and "--private" in error  # (the choice is named, not a command)


def test_an_open_lookup_of_a_lan_name_is_opened_with_private(live, monkeypatch, capsys):
    calls = lan_world(monkeypatch)
    ident = tla.unanswered(live["broker"], "dns", {"name": "nas.lan"})
    status, lines = tla.cli("allow", ident, "--scope", "run", "--private")
    assert status == 0, capsys.readouterr().err
    assert calls == [(["allow", "claude-1", "--allow-host", "nas.lan"], {"nas.lan": ["192.168.1.10"]})]


def test_an_open_lookup_of_a_lan_name_asks_on_a_terminal(live, monkeypatch, capsys):
    calls = lan_world(monkeypatch)
    asked = []
    monkeypatch.setattr(tla.net.fixes_module(), "choice_asked", lambda q, *a, **k: asked.append(q) or True)
    ident = tla.unanswered(live["broker"], "dns", {"name": "nas.lan"})
    status, _ = tla.cli("allow", ident, "--scope", "run")
    assert status == 0, capsys.readouterr().err
    assert asked and "192.168.1.10" in asked[0] and calls and calls[0][1] == {"nas.lan": ["192.168.1.10"]}


def test_an_answered_lookup_of_a_lan_name_is_opened_with_private(live, monkeypatch):
    calls = lan_world(monkeypatch)
    monkeypatch.setattr(tla.ap, "redecide", lambda *args, **kwargs: None)
    question = {"id": "1700000000-1-9", "kind": "dns", "name": "nas.lan"}
    assert tla.ap.decide_again(("claude-1", live["record"], question), "allow", "run", out=lambda line: None,
                               private=True) == 0
    assert calls == [(["allow", "claude-1", "--allow-host", "nas.lan"], {"nas.lan": ["192.168.1.10"]})]


LAN_ERR = ("sandbox-ai approvals: nas.lan resolves only to non-public addresses (192.168.1.10: this host, your network "
           "or a VPN); open them anyway only if you mean it: --private\n")


def test_the_service_asks_before_it_opens_a_lan_name_and_sends_private_once_confirmed(logged_in):
    logged_in.runner.answers[("approvals", "allow")] = (1, "", LAN_ERR)
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "run"})
    assert status == 400 and out["confirm"] == "net-allow" and out["params"]["private"] == "yes", out
    assert "192.168.1.10" in out["error"] and "--private" not in out["error"]
    logged_in.runner.answers[("approvals", "allow")] = (0, "allowed", "")
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "run",
                                                                       "private": True})
    assert status == 400 and out["confirm"] == "net-allow"  # (never without the human's yes)
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "scope": "run",
                                                                       "private": True, "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["approvals", "allow", "12-3-4", "--scope", "run", "--private"])
    status, out = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "deny", "private": True,
                                                                       "confirm": True})
    assert status == 400


def test_the_approvals_page_asks_for_a_lan_name_and_sends_it_again_with_private():
    app = (Path(__file__).resolve().parents[1] / "sandbox" / "web" / "app.js").read_text()
    act = app[app.index("async function approvalAct("):app.index("function refreshApprovals(")]
    assert 'e.params.private === "yes"' in act and "askRefused(" in act and "private: true, confirm: true" in act
