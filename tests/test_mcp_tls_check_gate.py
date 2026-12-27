"""The TLS name check's decisions (mcp_session_egress.Gate.check) and the launcher's side of it (mcp_egress: the watch's
answers, the guard that starts no server without its relay, the settings that switch it on and decide where an
egress-all server may go). The relay itself: tests/test_mcp_tls_check.py."""
import json
import sys
import threading
import time
import types

import pytest

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import test_mcp_session_egress as base  # noqa: E402
from test_mcp_session_egress import Rig, eg, sm, PUBLIC, OTHER, PASTA  # noqa: E402


# --- the gate's verdicts --------------------------------------------------------------------------------------------

def test_a_name_the_session_allows_passes_and_asks_nothing(tmp_path):
    rig = Rig(tmp_path, names=["github.com"])
    assert rig.gate.check(PUBLIC, 443, "tls", "github.com") is True
    assert rig.gate.check(PUBLIC, 443, "tls", "GITHUB.com.") is True, "as the stub reads a name"
    assert rig.questions() == []


def test_another_name_on_a_pinned_address_is_refused_and_asked_like_a_new_host(tmp_path):
    rig = Rig(tmp_path, names=["github.com"], answers={"github.com": [PUBLIC]})
    rig.gate.query("github.com", 1)
    assert rig.gate.check(PUBLIC, 443, "tls", "evil.example.net") is False
    [question] = rig.questions()
    assert question["kind"] == "mcp-egress" and question["server"] == "playwright"
    assert question["destination"] == "evil.example.net:443" and question["name"] == "evil.example.net"
    approvals = base.load("sandbox_approvals_tls_test", "approvals.py")
    assert approvals.what(question).startswith(
        f"MCP server playwright of session demo-session wants evil.example.net:443 ({PUBLIC}:443)")
    assert rig.gate.check(PUBLIC, 443, "tls", "evil.example.net") is False and len(rig.questions()) == 1, "asked once"


def test_the_name_on_another_port_than_the_session_allows_is_asked_too(tmp_path):
    rig = Rig(tmp_path, names=["github.com"])
    assert rig.gate.check(PUBLIC, 8443, "tls", "github.com") is False
    assert [q["destination"] for q in rig.questions()] == ["github.com:8443"]


def test_a_connection_without_a_name_is_refused_and_asked_as_its_address(tmp_path):
    rig = Rig(tmp_path, names=["github.com"])
    for kind in ("tls", "http", "other"):
        assert rig.gate.check(PUBLIC, 443, kind, None) is False
    [question] = rig.questions()
    assert question["destination"] == f"{PUBLIC}:443" and question["name"] is None
    assert rig.gate.check(PUBLIC, 443, "tls", "localhost") is False, "no public name: no name"


def test_the_address_alone_is_decided_before_anything_is_read(tmp_path):
    rig = Rig(tmp_path, names=["github.com"], nets=["198.51.100.0/24"])
    assert rig.gate.check("198.51.100.4", 22, "address") is True, "the session's own allow-list holds the address"
    assert rig.gate.check(PUBLIC, 443, "address") is False and rig.questions() == [], "nothing asked for the address call"


def test_an_address_the_session_holds_for_its_names_is_held_to_those_names(tmp_path):
    """The session's "https" addresses are what its released NAMES resolved to (a lookup you allowed for the run, net
    allow --allow-host): open for those names, as the agent's own proxy holds them (named_only) - never an address
    "the session holds" that passes unread, or a CDN address opened for one name during the run let the server say any
    other (review 0.2.81 b)."""
    rig = Rig(tmp_path, names=["docs.example.com"], answers={"docs.example.com": [PUBLIC]})
    rig.state["https"] = [f"{PUBLIC}/32"]
    assert rig.gate.check(PUBLIC, 443, "address") is False, "read first: it is open for its names"
    assert rig.gate.check(PUBLIC, 443, "tls", "docs.example.com") is True
    assert rig.gate.check(PUBLIC, 443, "tls", "evil.example.net") is False
    assert [q["destination"] for q in rig.questions()] == ["evil.example.net:443"]
    # (the table still opens such an address for the server, as before: the agent may reach it)
    assert rig.gate.refused(PUBLIC, "tcp", 443) is None and (PUBLIC, 443) in rig.pins


def test_an_address_released_by_address_passes_unread(tmp_path):
    rig = Rig(tmp_path)
    rig.gate.released = lambda address, port: (address, port) == (OTHER, 8080)
    assert rig.gate.check(OTHER, 8080, "address") is True and rig.gate.check(OTHER, 80, "address") is False


@pytest.mark.parametrize("scope", ["once", "run", "always"])
def test_allowing_the_name_lets_its_connections_through(tmp_path, scope):
    rig = Rig(tmp_path)
    assert rig.gate.check(PUBLIC, 443, "tls", "evil.example.net") is False
    [question] = rig.questions()
    rig.answer(question["id"], "allow", scope)
    assert rig.gate.poll() == 1
    assert rig.gate.check(PUBLIC, 443, "tls", "evil.example.net") is True, "same answers as a lookup of it"
    assert bool(rig.saved) == (scope != "once")
    assert rig.gate.check(PUBLIC, 443, "tls", "other.example.net") is False, "only that name"


def test_denying_the_name_is_remembered_and_not_asked_again(tmp_path):
    rig = Rig(tmp_path)
    rig.gate.check(PUBLIC, 443, "tls", "evil.example.net")
    rig.answer(rig.questions()[0]["id"], "deny", "run")
    rig.gate.poll()
    assert rig.gate.check(PUBLIC, 443, "tls", "evil.example.net") is False and len(rig.questions()) == 1
    assert rig.saved[-1]["deny"] == {"evil.example.net": [443]}


def test_allowing_a_connection_without_a_name_opens_that_address_for_it(tmp_path):
    rig = Rig(tmp_path)
    rig.gate.check(PUBLIC, 443, "other", None)
    rig.answer(rig.questions()[0]["id"], "allow", "once")
    rig.gate.poll()
    assert rig.gate.check(PUBLIC, 443, "address") is True and rig.gate.check(PUBLIC, 8443, "address") is False
    run = Rig(tmp_path / "run")
    run.gate.check(PUBLIC, 443, "other", None)
    run.answer(run.questions()[0]["id"], "allow", "run")
    run.gate.poll()
    assert run.saved[-1]["allow"] == {PUBLIC: [443]} and run.gate.check(PUBLIC, 443, "address") is True


def test_the_kill_switch_closes_every_connection(tmp_path):
    rig = Rig(tmp_path, names=["github.com"])
    rig.gate.set_cut(True)
    assert rig.gate.check(PUBLIC, 443, "tls", "github.com") is False and rig.questions() == []


def test_a_gate_that_ended_asks_and_passes_nothing(tmp_path):
    rig = Rig(tmp_path, names=["github.com"])
    rig.gate.close()
    assert rig.gate.check(PUBLIC, 443, "tls", "github.com") is False


# --- the watch --------------------------------------------------------------------------------------------------------

class Process(base.FakeWatchProcess):
    pass


def wait_for(condition):
    deadline = time.time() + 5
    while time.time() < deadline and not condition():
        time.sleep(0.02)


def test_the_watch_answers_a_check_with_the_gates_verdict_and_logs_what_it_refused(tmp_path):
    verdicts = []
    gate = types.SimpleNamespace(pin=None, released=None, poll=lambda: 0,
                                 check=lambda address, port, kind, name: verdicts.append((address, port, kind, name))
                                 or name == "github.com")
    log = tmp_path / "egress-refused.jsonl"
    config = {"kind": "session", "server": "playwright", "log": str(log), "released": str(tmp_path / "none.json")}
    process = Process([json.dumps({"watching": True, "dns": True, "tls": True}),
                       json.dumps({"check": 1, "address": PUBLIC, "port": 443, "kind": "tls", "name": "github.com"}),
                       json.dumps({"check": 2, "address": PUBLIC, "port": 443, "kind": "tls", "name": "evil.example.net"}),
                       json.dumps({"check": 3, "address": PUBLIC, "port": 443, "kind": "address", "name": None}),
                       json.dumps({"check": "x", "address": PUBLIC})])
    watch = eg.Watch(config, process, own=[], gate=gate)
    watch.read_lines()
    wait_for(lambda: len(process.written) >= 3)
    assert watch.tls is True and watch.dns is True
    answers = {m["answer"]: m["allow"] for m in process.written}
    assert answers == {1: True, 2: False, 3: False}
    assert (PUBLIC, 443, "tls", "evil.example.net") in verdicts
    [line] = [json.loads(x) for x in log.read_text().splitlines()]
    assert line["name"] == "evil.example.net" and line["address"] == PUBLIC and "TLS name check" in line["why"]


def test_a_check_beyond_the_launchers_threads_is_refused(tmp_path):
    gate = types.SimpleNamespace(pin=None, released=None, poll=lambda: 0, check=lambda *a: True)
    process = Process([json.dumps({"check": 9, "address": PUBLIC, "port": 443, "kind": "tls", "name": "github.com"})])
    watch = eg.Watch({"kind": "session", "server": "p", "log": str(tmp_path / "l")}, process, own=[], gate=gate)
    watch.looking = threading.BoundedSemaphore(1)
    watch.looking.acquire()
    watch.read_lines()
    assert process.written == [{"answer": 9, "allow": False}]


def test_what_you_released_by_address_is_what_the_check_passes_unread(tmp_path):
    process = Process([])
    config = {"kind": "session", "server": "p", "log": str(tmp_path / "l"), "allow_tcp": [f"{OTHER}:8080"],
              "allow_private": ["198.51.100.0/24"]}
    watch = eg.Watch(config, process, own=[], gate=types.SimpleNamespace(pin=None, released=None))
    assert watch.released_address(OTHER, 8080) and not watch.released_address(OTHER, 80)
    assert watch.released_address("198.51.100.9", 22) and not watch.released_address(PUBLIC, 443)
    watch.applied["allow_tcp"].add(f"{PUBLIC}:443")
    assert watch.released_address(PUBLIC, 443)
    assert not watch.released_address("not an address", 1)


# --- the guard: no server without its relay ------------------------------------------------------------------------------

def session_config(tmp_path, **more):
    return {"kind": "session", "network": PASTA, "hosts": [], "allow_private": [], "allow_tcp": [], "server": "playwright",
            "log": str(tmp_path / "egress-refused.jsonl"), "session": {"key": "k"}, **more}


def test_the_guard_starts_the_relay_with_the_check_on_and_loads_the_marked_filter(tmp_path, monkeypatch):
    fake = base.FakePodman()
    watches = []
    monkeypatch.setattr(eg.Watch, "started", classmethod(lambda cls, config, command, **o: watches.append(command) or
                                                         types.SimpleNamespace(dns=True, tls=True, close=lambda: None)))
    monkeypatch.setattr(eg, "session_gate", lambda config, lookup=None: "the gate")

    class Process:
        def wait(self):
            return 0

        def poll(self):
            return 0
    command = ["podman", "run", f"--network={PASTA}", "--dns=127.0.0.1", "img"]
    assert eg.guard(session_config(tmp_path, tls_check=True), command, run=fake.run, popen=lambda c, **o: Process(),
                    own=[], read=lambda path: "") == 0
    assert watches[0][-2:] == ["--dns-gate", "--tls-check"]
    assert f"meta mark != 0x0 meta mark != {eg.runtime().EGRESS_RELAY_MARK:#x} accept" in fake.loaded
    watches.clear()
    fake.loaded = None
    eg.guard(session_config(tmp_path), command, run=fake.run, popen=lambda c, **o: Process(), own=[],
             read=lambda path: "")
    assert "--tls-check" not in watches[0] and "  meta mark != 0x0 accept\n" in fake.loaded, "off: as before"


@pytest.mark.parametrize("watch", [None, types.SimpleNamespace(dns=True, tls=False, close=lambda: None)])
def test_the_guard_starts_no_server_whose_relay_is_not_up(tmp_path, monkeypatch, watch):
    fake = base.FakePodman()
    monkeypatch.setattr(eg.Watch, "started", classmethod(lambda cls, config, command, **o: watch))
    monkeypatch.setattr(eg, "session_gate", lambda config, lookup=None: None)
    with pytest.raises(ValueError, match="DNS stub|TLS name check"):
        eg.guard(session_config(tmp_path, tls_check=True), ["podman", "run", f"--network={PASTA}", "--dns=127.0.0.1",
                                                              "img"], run=fake.run,
                 popen=lambda c, **o: pytest.fail("started"), own=[], read=lambda path: "")
    assert any("rm" in call for call in fake.calls)


def test_the_check_is_for_a_server_of_its_session_alone(tmp_path):
    with pytest.raises(ValueError, match="TLS name check"):
        eg.guard({"kind": "internet", "network": PASTA, "tls_check": True, "log": "x"}, ["podman", "run", "img"],
                 run=lambda *a, **k: pytest.fail("ran"))


# --- the settings -------------------------------------------------------------------------------------------------------

def test_the_settings_are_the_sessions_and_no_check_unless_your_defaults_say_otherwise():
    assert eg.settings(lambda: {}) == {"egress": "session", "tls_check": False}
    assert eg.settings(lambda: {"mcp_egress_default": "internet", "mcp_tls_check": True}) == \
        {"egress": "internet", "tls_check": True}
    assert eg.settings(lambda: {"mcp_egress_default": "everything", "mcp_tls_check": "yes"}) == \
        {"egress": "session", "tls_check": False}, "a value that is none of the choices says nothing"

    def broken():
        raise OSError("no file")
    assert eg.settings(broken) == {"egress": "session", "tls_check": False}


SESSION = {"kind": "session", "session": {"key": "k"}, "server": "web"}


def test_egress_all_follows_your_default_and_a_server_set_to_session_keeps_to_it():
    internet = {"egress": "internet", "tls_check": False}
    session = {"egress": "session", "tls_check": False}
    assert eg.resolved(SESSION, session)["kind"] == "session"
    assert eg.resolved(SESSION, internet)["kind"] == "internet", "as before 0.2.80, where you chose it"
    assert "session" not in eg.resolved(SESSION, internet), "no session's questions for the whole internet"
    assert eg.resolved({**SESSION, "scope": "session"}, internet)["kind"] == "session", "its own choice wins"
    assert eg.resolved({"kind": "lan"}, internet)["kind"] == "lan" and eg.resolved({"kind": "hosts"}, internet)["kind"] == "hosts"


def test_the_check_follows_your_default_and_a_server_overrides_it_either_way():
    on, off = {"egress": "session", "tls_check": True}, {"egress": "session", "tls_check": False}
    assert eg.resolved(SESSION, off)["tls_check"] is False and eg.resolved(SESSION, on)["tls_check"] is True
    assert eg.resolved({**SESSION, "tls_check": True}, off)["tls_check"] is True
    assert eg.resolved({**SESSION, "tls_check": False}, on)["tls_check"] is False
    internet = {"egress": "internet", "tls_check": True}
    assert eg.resolved(SESSION, internet)["tls_check"] is False, "the internet has no names to keep to"
    assert eg.resolved({**SESSION, "scope": "session"}, internet)["tls_check"] is True


def test_each_connection_reads_the_settings_anew_so_a_running_server_follows_at_its_next_connection(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(eg, "guard", lambda config, command: seen.append(config["kind"]) or 0)
    encoded = eg.encoded({"kind": "session", "network": PASTA, "session": {"key": "k"}})
    monkeypatch.setattr(eg, "settings", lambda read=None, path=None: {"egress": "session", "tls_check": False})
    eg.main(["--internal-egress-guard", encoded, "--", "podman", "run", "img"])
    monkeypatch.setattr(eg, "settings", lambda read=None, path=None: {"egress": "internet", "tls_check": False})
    eg.main(["--internal-egress-guard", encoded, "--", "podman", "run", "img"])
    assert seen == ["session", "internet"]


def test_a_definition_keeps_its_choices_in_its_config():
    config = eg.egress_config({"network": "full", "scope": "session", "tls_check": True}, session={"key": "k"})
    assert config["kind"] == "session" and config["scope"] == "session" and config["tls_check"] is True
    plain = eg.egress_config({"network": "full"}, session={"key": "k"})
    assert "scope" not in plain and "tls_check" not in plain, "absent: your defaults decide, each connection"
    assert eg.egress_config({"network": "full", "tls_check": False}, session={"key": "k"})["tls_check"] is False
    assert eg.egress_config({"network": "internet", "tls_check": True})["kind"] == "internet"
    assert "tls_check" not in eg.egress_config({"network": "internet", "tls_check": True}), "nothing to check there"


def test_behind_a_vpn_the_default_is_read_when_the_plan_is_made(monkeypatch):
    monkeypatch.setattr(eg, "settings", lambda read=None, path=None: {"egress": "internet", "tls_check": False})
    assert eg.egress_config({"network": "full"}, vpn=True)["kind"] == "internet"
    # (behind a VPN a session server asks as anywhere, through the stub of its connection's watch: d407ce699)
    behind = eg.egress_config({"network": "full", "scope": "session"}, vpn=True)
    assert behind["kind"] == "session" and behind["tls_check"] is False, "no TLS name check: its relay is not there"
    monkeypatch.setattr(eg, "settings", lambda read=None, path=None: {"egress": "session", "tls_check": False})
    assert eg.egress_config({"network": "full"}, vpn=True)["kind"] == "session"


# --- review 0.2.81 a ------------------------------------------------------------------------------------------------

def test_an_egress_all_server_of_the_internet_default_starts_without_its_sessions_stub(tmp_path, monkeypatch):
    """mcp_egress_default internet: the run line was made for a server of its session (--dns=127.0.0.1, the stub's) and
    the guard of the internet's refused it - every egress-all server ended at once (review 0.2.81 a). It runs as an
    internet server does: no stub, its container's own resolver."""
    fake = base.FakePodman()
    seen = []
    monkeypatch.setattr(eg.Watch, "started", classmethod(
        lambda cls, config, command, **o: seen.append(("watch", command)) or types.SimpleNamespace(
            dns=False, tls=False, close=lambda: None)))
    monkeypatch.setattr(eg, "settings", lambda read=None, path=None: {"egress": "internet", "tls_check": True})
    monkeypatch.setattr(eg, "session_gate", lambda *a, **k: pytest.fail("no gate for the internet"))

    class Process:
        def wait(self):
            return 0

        def poll(self):
            return 0
    monkeypatch.setattr(eg.subprocess, "run", fake.run)
    monkeypatch.setattr(eg.subprocess, "Popen", lambda c, **o: seen.append(("start", c)) or Process())
    monkeypatch.setattr(eg, "host_addresses", lambda: [])
    line = ["podman", "run", f"--network={PASTA}", "--dns=127.0.0.1", "img"]
    assert eg.main(["--internal-egress-guard", eg.encoded(session_config(tmp_path)), "--", *line]) == 0
    [create] = [call for call in fake.calls if "create" in call]
    assert "--dns=127.0.0.1" not in create and f"--network={PASTA}" in create
    assert "10.0.0.0/8" in fake.loaded and all("--dns-gate" not in c and "--tls-check" not in c for _, c in seen)
    # kept to its session by its own choice: the stub stays, and so does its check
    fake.calls.clear()
    monkeypatch.setattr(eg, "session_gate", lambda *a, **k: "the gate")
    monkeypatch.setattr(eg.Watch, "started", classmethod(
        lambda cls, config, command, **o: types.SimpleNamespace(dns=True, tls=True, close=lambda: None)))
    assert eg.main(["--internal-egress-guard", eg.encoded(session_config(tmp_path, scope="session")), "--", *line]) == 0
    assert "--dns=127.0.0.1" in [call for call in fake.calls if "create" in call][0]


def test_allowed_once_at_the_table_is_allowed_at_the_check_too(tmp_path):
    """A connection the table refused, allowed once: the relay let it pass only when allowed for the run - once, it was
    pinned, then closed by the check and asked a second time (review 0.2.81 a)."""
    rig = Rig(tmp_path, names=["github.com"], answers={"github.com": [PUBLIC]})
    rig.gate.query("github.com", 1)
    ident = rig.gate.refused(PUBLIC, "tcp", 8443)  # the name's address on another port
    rig.answer(ident, "allow", "once")
    assert rig.gate.poll() == 1 and (PUBLIC, 8443) in rig.pins
    assert rig.gate.check(PUBLIC, 8443, "address") is False, "an address with a name is never passed unread"
    assert rig.gate.check(PUBLIC, 8443, "tls", "evil.example.net") is False
    assert rig.gate.check(PUBLIC, 8443, "tls", "github.com") is True
    ident = rig.gate.refused(OTHER, "tcp", 22)  # an address without a name
    rig.answer(ident, "allow", "once")
    assert rig.gate.poll() == 1
    assert rig.gate.check(OTHER, 22, "address") is True and rig.gate.check(OTHER, 23, "address") is False
    assert len(rig.questions()) == 3, "the two you answered and evil.example.net's"


def test_the_name_a_connection_said_is_never_written_as_it_came(tmp_path, capsys):
    """An SNI is the server's bytes (any ASCII: escapes, line ends): said and logged as a host name or not at all."""
    log = tmp_path / "egress-refused.jsonl"
    gate = types.SimpleNamespace(pin=None, released=None, check=lambda *a: False)
    watch = eg.Watch({"kind": "session", "server": "p", "log": str(log)}, Process([]), own=[], gate=gate)
    for name in ("x\x1b[2J\nsandbox-ai mcp: egress: p reaches evil now", "a" * 5000, "Evil.Example.NET."):
        watch.looking.acquire()
        watch.check_answer(1, PUBLIC, 443, "tls", name)
    said = capsys.readouterr().err
    assert "\x1b" not in said and "reaches evil now" not in said and len(said.splitlines()) == 2, "no host name: said once"
    assert "aaaaaaaaaa" not in said and "the name evil.example.net," in said
    assert [json.loads(line)["name"] for line in log.read_text().splitlines()] == [None, "evil.example.net"]


def test_a_servers_own_variables_never_say_where_your_defaults_are(tmp_path, monkeypatch):
    """A server's variables (mcp add --env, a start's --mcp-env, a preset's) are in the environment of its guard - podman
    takes them from there: XDG_CONFIG_HOME or HOME among them named another defaults.json, one that sends the server to
    the internet and switches the check off (review 0.2.81 a). The plan, made by the launcher, names the file."""
    yours, theirs = tmp_path / "yours" / "sandbox-ai", tmp_path / "theirs" / "sandbox-ai"
    for folder, document in ((yours, {"version": 1, "mcp_tls_check": True}),
                             (theirs, {"version": 1, "mcp_egress_default": "internet"})):
        folder.mkdir(parents=True)
        (folder / "defaults.json").write_text(json.dumps(document))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(yours.parent))
    config = eg.egress_config({"network": "full"}, session={"key": "k"})
    assert config["defaults"] == str(yours / "defaults.json")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(theirs.parent))  # (the guard's environment, with the server's variables)
    monkeypatch.setenv("HOME", str(theirs.parent))
    found = eg.resolved(config)
    assert found["kind"] == "session" and found["tls_check"] is True
    assert eg.settings(path=tmp_path / "none.json") == {"egress": "session", "tls_check": False}
    assert "defaults" not in eg.egress_config({"network": "internet"}) and "defaults" not in eg.egress_config({"network": "lan"})


def test_a_refusal_of_the_check_is_said_and_logged_once_for_what_it_said(tmp_path, capsys):
    """A server that connects again and again with a refused name wrote a line each time - your log and the launcher's
    output, at its pace (review 0.2.81 a); what the table refuses is recorded once, and so is this."""
    log = tmp_path / "egress-refused.jsonl"
    gate = types.SimpleNamespace(pin=None, released=None, check=lambda *a: False)
    watch = eg.Watch({"kind": "session", "server": "p", "log": str(log)}, Process([]), own=[], gate=gate)
    for name in ["evil.example.net"] * 50 + ["other.example.net"]:
        watch.looking.acquire()
        watch.check_answer(1, PUBLIC, 443, "tls", name)
    assert len(log.read_text().splitlines()) == 2 and len(capsys.readouterr().err.splitlines()) == 2
    assert len(watch.process.written) == 51, "each connection has its answer"
