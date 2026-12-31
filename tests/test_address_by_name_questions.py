"""The question that is still asked (its name is not released) offers the NAME: "Allow the name" once, for the run or
always, beside the address - one answer ends the questions for that name, in this run and (always) at later starts.
The proxy, the supervisor's broker and NameRelease are the real code on real sockets with real TLS; the human's
answer is approvals.answer (what `sandbox-ai approvals allow ID --name`, the app and the web call); the host's
resolver is a stub."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import threading
import time

import pytest

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
rt = tb.rt
SPEC = importlib.util.spec_from_file_location("approvals_by_name_test", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)
pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
NAME, OTHER, PUBLIC = tb.NAME, tb.OTHER, tb.PUBLIC
SECOND = "93.184.216.77"  # another address of NAME, released by nobody


@pytest.fixture
def host(tmp_path, monkeypatch):
    """A running sandbox as the host sees it: its control directory (approvals), its session (the /etc/hosts the
    sandbox has), the project; the supervisor's broker and NameRelease on the same files."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    session = tmp_path / "session"
    session.mkdir()
    (session / "hosts").write_text("127.0.0.1 localhost\n")
    directory = tmp_path / "runs" / "claude-1"
    (directory / "approvals").mkdir(parents=True)
    record = {"run": "claude-1", "directory": str(directory), "session_dir": str(session),
              "workspace": str(tmp_path / "app"), "pid": os.getpid()}
    return {"runs": {"claude-1": record}, "record": record, "hosts": session / "hosts",
            "approvals": directory / "approvals"}


def supervisor(tmp_path, host, mode=None, no_inspect=(), setting="verified", **broker_options):
    rules = []
    network = rt.RuntimeNetwork({}, tmp_path / "allow.json", rules.append)
    broker = rt.ApprovalBroker(host["approvals"], network, timeout=20, poll=0.02, hosts_file=host["hosts"],
                               no_inspect=list(no_inspect), **broker_options)
    broker.names = rt.NameRelease(network, setting=setting, hosts_file=host["hosts"], no_inspect=list(no_inspect),
                                  mode=mode or {})
    return broker, network, rules


def question(host, wait=5.0):
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        found = [json.loads(p.read_text()) for p in host["approvals"].glob("*.json")]
        found = [q for q in found if not (host["approvals"] / f"{q['id']}.done").exists()]
        if found:
            return found[0]
        time.sleep(0.02)
    raise AssertionError("no question")


def asked(broker, details):
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("connect", details)))
    thread.start()
    return thread, results


DETAILS = {"destination": f"{PUBLIC}:443", "address": PUBLIC, "port": 443, "protocol": "tls", "host": NAME}


# --- what the question offers ------------------------------------------------------------------------------------------

def test_the_question_offers_the_name_with_how_it_is_proven(tmp_path, host):
    broker, _, _ = supervisor(tmp_path, host)
    thread, results = asked(broker, DETAILS)
    found = question(host)
    assert found["name_offer"] == {"name": NAME, "proof": "certificate", "claimed": "sni"}
    text = ap.describe(found)
    assert "named cdn.example.com by the agent (not verified)" in text
    # (what Allow the name keeps is its button's, and approvals show's, not the question's: r3 M5)
    assert "Allow the name:" not in text
    assert "Allow the name: cdn.example.com at every address that proves to be it (its certificate, checked on " \
           "this connection)" in ap.name_note(found)
    labels = [(c["label"], c["enabled"], c.get("name")) for c in ap.choices(found, host["record"], "always")]
    assert labels[-3:] == [("Allow the name once", True, NAME), ("Allow the name for this run", True, NAME),
                           ("Allow the name always", True, NAME)]
    ap.answer(found["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    thread.join(5)


@pytest.mark.parametrize("details, options, offered", [
    ({**DETAILS, "address": "10.0.0.5", "destination": "10.0.0.5:443"}, {}, None),  # a private address
    ({**DETAILS, "port": 22, "destination": f"{PUBLIC}:22"}, {}, None),  # a port no name is released for
    ({**DETAILS, "protocol": "tcp", "host": None}, {}, None),  # nothing names it
    ({**DETAILS, "host": "93.184.216.9"}, {}, None),  # an address is no name
    (DETAILS, {"setting": "ask"}, None),  # the setting off
    (DETAILS, {"no_inspect": [NAME]}, {"name": NAME, "proof": "resolver", "claimed": "sni"}),
    (DETAILS, {"no_inspect": [NAME], "mode": {"name": "paranoid"}}, None),  # paranoid: a certificate only
    ({**DETAILS, "protocol": "http"}, {}, {"name": NAME, "proof": "resolver", "claimed": "host"}),
])
def test_the_name_is_offered_only_where_it_can_be_proven(tmp_path, host, details, options, offered):
    broker, _, _ = supervisor(tmp_path, host, **options)
    assert broker.names.offer(details) == offered


def test_a_wildcard_is_never_offered(tmp_path, host):
    broker, _, _ = supervisor(tmp_path, host)
    offer = broker.names.offer({**DETAILS, "host": "a.b.cdn.example.com"})
    assert offer["name"] == "a.b.cdn.example.com" and "*" not in json.dumps(offer)


def test_the_names_answers_keep_to_the_runs_caps(tmp_path, host):
    found = {"id": "1-1-1", "kind": "connect", **DETAILS, "name_offer": {"name": NAME, "proof": "certificate"}}
    paranoid = {**host["record"], "mode": {"name": "paranoid", "approval_scope": "once"}}
    named = [c for c in ap.choices(found, paranoid, "always") if c.get("name")]
    assert [(c["scope"], c["enabled"]) for c in named] == [("once", True), ("run", False), ("always", False)]
    assert "security mode paranoid" in named[1]["why"]
    assert [c["scope"] for c in ap.choices(found, host["record"], "run") if c.get("name") and c["enabled"]] == \
        ["once", "run"]  # the administrator's policy: at most for the run
    assert not [c for c in ap.choices({**found, "name_offer": None}, host["record"]) if c.get("name")]


# --- the answers -------------------------------------------------------------------------------------------------------

def test_allowing_the_name_for_the_run_pins_it_and_every_address_that_proves_it_passes(tmp_path, host, pki):
    """The whole way: a connection to an address nobody released asks; the human allows the NAME for the run; the
    connection passes (its certificate proves the name); a later connection to another address of it passes without
    a question."""
    broker, network, rules = supervisor(tmp_path, host)
    upstream = tb.serve(pki["servers"][NAME])
    answered = []

    def human():
        found = question(host)
        answered.append(found)
        ap.answer(found["id"], "allow", "run", runs=host["runs"], out=answered.append, name=True,
                  resolver=lambda name: [PUBLIC, "93.184.216.80"])
    answering = threading.Thread(target=human, daemon=True)
    answering.start()
    run = tb.Run(tmp_path, pki, upstream, asker=broker.ask, names=broker.names)
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")
    record = run.record("http")
    assert record["by_name"] == {"name": NAME, "proof": "certificate", "answered": "run"}
    assert record["approval"]["name"] == NAME and record["approval"]["scope"] == "run"
    # pinned for the run, as --allow-host NAME - after the sandbox applied the answer (.done), so a moment after the
    # connection that was waiting for it went on (network review 1: never pinned before its addresses are open)
    deadline = time.monotonic() + 5
    while not (f"{PUBLIC} {NAME}" in host["hosts"].read_text() and broker.names.released(NAME, 443)) \
            and time.monotonic() < deadline:
        time.sleep(0.05)
    assert f"{PUBLIC} {NAME}" in host["hosts"].read_text()
    broker.names.refresh()  # (the supervisor's watch, every 0.5 s, hands the pinned name to the proxy's allow file)
    assert PUBLIC in rt.HostsPins(host["hosts"])()[NAME], "the sandbox's DNS stub answers the name it pinned too"
    # (the answer's own lines come after the connection went on: its thread ends first - CI #257, Python 3.10)
    answering.join(timeout=10)
    assert any("every other address of it passes" in str(line) for line in answered)
    # Another address of the name: passes by name, nobody is asked.
    run.server.destination = lambda sock: (SECOND, 443)
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")
    second = [r for r in run.records(lambda r: r.get("destination") == f"{SECOND}:443")
              if r.get("destination") == f"{SECOND}:443"][-1]
    assert second["by_name"] == {"name": NAME, "proof": "certificate", "released": "pinned", "checked": "near"}
    assert "approval" not in second
    assert len(list(host["approvals"].glob("*.json"))) == 1


def test_allowing_the_name_once_lets_this_connection_alone_pass(tmp_path, host, pki):
    broker, network, _ = supervisor(tmp_path, host)
    timers = []
    network.allow_once = lambda address, port: rt.RuntimeNetwork.allow_once(
        network, address, port, timer=lambda seconds, function: timers.append(function) or type(
            "T", (), {"daemon": True, "start": lambda self: None})())
    upstream = tb.serve(pki["servers"][NAME])

    def human():
        found = question(host)
        ap.answer(found["id"], "allow", "once", runs=host["runs"], out=lambda line: None, name=True)
    threading.Thread(target=human, daemon=True).start()
    run = tb.Run(tmp_path, pki, upstream, asker=broker.ask, names=broker.names)
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"] == {"name": NAME, "proof": "certificate", "answered": "once"}
    assert NAME not in host["hosts"].read_text() and not network.by_name  # nothing pinned, nothing kept


def test_allowing_the_name_always_remembers_it_for_the_project(tmp_path, host):
    broker, network, _ = supervisor(tmp_path, host)
    thread, results = asked(broker, DETAILS)
    found = question(host)
    said = []
    ap.answer(found["id"], "allow", "always", runs=host["runs"], out=said.append, name=True,
              resolver=lambda name: [PUBLIC])
    thread.join(5)
    assert results[0]["decision"] == "allow" and results[0]["name"] == NAME and results[0]["proof"] == "certificate"
    store = json.loads((tmp_path / "config" / "sandbox-ai" / "approved.json").read_text())
    entry = next(iter(store.values()))
    assert entry["hosts"] == [NAME] and "tcp" not in entry or PUBLIC not in str(entry.get("tcp"))
    assert "remembered for this project" in said[-1]
    assert network.by_name == {(PUBLIC, 443): {NAME}}
    listed = ap.remembered()
    project = next(iter(listed))
    assert ap.origin_of(listed[project]["details"].get(ap.detail_key("hosts", NAME)), "hosts").startswith(
        "name, allowed as a name from a connection question")
    assert ap.forget(project, NAME), "sandbox-ai approvals forget PROJECT NAME takes it back for later starts"
    assert NAME not in json.dumps(ap.remembered())


def test_a_name_the_hosts_resolver_does_not_prove_is_refused_and_the_question_stays_open(tmp_path, host):
    broker, network, _ = supervisor(tmp_path, host, no_inspect=[NAME])
    thread, results = asked(broker, DETAILS)
    found = question(host)
    assert found["name_offer"]["proof"] == "resolver"
    with pytest.raises(ValueError, match="does not give cdn.example.com the address 93.184.216.34"):
        ap.answer(found["id"], "allow", "run", runs=host["runs"], out=lambda line: None, name=True,
                  resolver=lambda name: ["93.184.216.99"])
    assert not (host["approvals"] / f"{found['id']}.answer").exists() and NAME not in host["hosts"].read_text()
    ap.answer(found["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    thread.join(5)


def test_a_name_not_offered_is_never_allowed_once(tmp_path, host):
    """Where the name cannot be proven for this connection no answer lets it pass by name: the name is released for
    the run or always as net allow releases it (tests/test_release_from_question.py), never once."""
    broker, _, _ = supervisor(tmp_path, host)
    thread, _ = asked(broker, {**DETAILS, "address": "10.0.0.5", "destination": "10.0.0.5:443"})
    found = question(host)
    assert "name_offer" not in found
    with pytest.raises(ValueError, match="released for the run .* or always"):
        ap.answer(found["id"], "allow", "once", runs=host["runs"], out=lambda line: None, name=True)
    assert not (host["approvals"] / f"{found['id']}.answer").exists()
    with pytest.raises(ValueError, match="--name goes with allow"):
        ap.answer(found["id"], "deny", "run", runs=host["runs"], out=lambda line: None, name=True)
    ap.answer(found["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    thread.join(5)


def test_a_name_answer_for_another_name_than_offered_is_refused_by_the_supervisor(tmp_path, host):
    broker, network, _ = supervisor(tmp_path, host)
    thread, results = asked(broker, DETAILS)
    found = question(host)
    (host["approvals"] / f"{found['id']}.answer").write_text(json.dumps(
        {"decision": "allow", "scope": "run", "name": OTHER}))
    thread.join(5)
    assert results[0]["decision"] == "deny" and "not the one the question offered" in results[0]["reason"]
    assert not network.by_name


def test_the_command_line_allows_the_name(tmp_path, host, monkeypatch, capsys):
    broker, network, _ = supervisor(tmp_path, host)
    thread, results = asked(broker, DETAILS)
    found = question(host)
    monkeypatch.setattr(ap, "questions", lambda runs=None, answered=False, late=False: [
        ("claude-1", host["record"], {**found, "state": "open"})])
    monkeypatch.setattr(ap, "resolve", lambda name: [PUBLIC])
    assert ap.main(["allow", found["id"], "--name", "--scope", "run"], out=print) == 0
    thread.join(5)
    assert results[0]["name"] == NAME and network.by_name == {(PUBLIC, 443): {NAME}}
    assert "every other address of it passes" in capsys.readouterr().out
    monkeypatch.setattr(ap, "questions", lambda runs=None, answered=False, late=False: [])
    assert ap.main(["allow", found["id"], "--name"], out=print) == 1
    assert "--name answers an open question" in capsys.readouterr().err


# --- the host's resolver for the resolver proof --------------------------------------------------------------------

def test_the_launchers_watch_answers_lookups_never_one_with_a_canary(tmp_path, host, monkeypatch):
    monkeypatch.setattr(ap, "resolve", lambda name: [PUBLIC, "fe80::1%eth0"])
    (host["approvals"] / "1-2-3.lookup").write_text(json.dumps({"id": "1-2-3", "name": NAME}))
    assert ap.answer_lookup(host["approvals"] / "1-2-3.lookup", host["record"]) == [PUBLIC, "fe80::1"]
    assert json.loads((host["approvals"] / "1-2-3.resolved").read_text()) == {"name": NAME,
                                                                              "addresses": [PUBLIC, "fe80::1"]}
    (Path(host["record"]["directory"]) / "canary.json").write_text(json.dumps({"names": [["tok3n5ecret"]]}))
    (host["approvals"] / "1-2-4.lookup").write_text(json.dumps({"id": "1-2-4", "name": "tok3n5ecret.example.com"}))
    assert ap.answer_lookup(host["approvals"] / "1-2-4.lookup", host["record"]) == []
    # The watch answers each lookup once, as a question it is not: nothing lists it.
    started = []
    seen = set()
    ap.lookups(host["approvals"], seen, answer_with=lambda path, record: started.append(path.name))
    ap.lookups(host["approvals"], seen, answer_with=lambda path, record: started.append(path.name))
    for _ in range(50):
        if len(started) == 2:
            break
        time.sleep(0.02)
    assert sorted(started) == ["1-2-3.lookup", "1-2-4.lookup"] and ap.questions(host["runs"]) == []


# --- a release made while the question waits (tests/test_release_from_question.py: approvals allow --domain) --------

def test_a_domain_released_while_the_question_waits_lets_the_connection_go_on_by_name(tmp_path, host, pki):
    """The whole way through the real proxy: a connection to an address nobody released asks; meanwhile the name's
    domain is released (its wildcard, as net allow --allow-domain adds it); the waiting connection goes on by name,
    proven by the server's certificate on this very connection - nobody answered the question."""
    wildcards = set()
    broker, network, _ = supervisor(tmp_path, host)
    broker.names.wildcards = lambda: set(wildcards)
    broker.names.resolve = lambda name: [PUBLIC]  # (this host's resolver: the address is the name's)
    upstream = tb.serve(pki["servers"][NAME])

    def release():
        question(host)
        wildcards.add("example.com")
    threading.Thread(target=release, daemon=True).start()
    run = tb.Run(tmp_path, pki, upstream, asker=broker.ask, names=broker.names)
    assert tb.https(run.port, pki["ca"], tb.get()).startswith(b"HTTP/1.1 200")
    record = run.record("http")
    assert record["by_name"] == {"name": NAME, "proof": "certificate", "answered": "once"}
    assert record["approval"]["reason"] == f"{rt.COVERED_REASON}: {NAME} (*.example.com)"
    found = [json.loads(p.read_text()) for p in host["approvals"].glob("*.done")]
    assert found and found[0]["released"] is True and not list(host["approvals"].glob("*.answer"))


def test_a_name_claimed_at_an_address_its_certificate_does_not_prove_does_not_pass(tmp_path, host, pki):
    """Released meanwhile, but the server there has a certificate for another name: the proxy closes the connection
    (fail closed, said with a 403) - a release never lets a connection pass on the agent's claim."""
    wildcards = set()
    broker, network, _ = supervisor(tmp_path, host)
    broker.names.wildcards = lambda: set(wildcards)
    broker.names.resolve = lambda name: [PUBLIC]
    upstream = tb.serve(pki["servers"][OTHER])

    def release():
        question(host)
        wildcards.add("example.com")
    threading.Thread(target=release, daemon=True).start()
    run = tb.Run(tmp_path, pki, upstream, asker=broker.ask, names=broker.names)
    answer = tb.https(run.port, pki["ca"], tb.get())
    # nothing of the server reached the agent: the sandbox's refusal, said (ARTEX review r2, finding 9)
    assert answer.startswith(b"HTTP/1.1 403") and b"sandbox-ai: refused:" in answer and b"other" not in answer
    record = run.record("tls-upstream-failed")
    assert record["by_name"]["name"] == NAME and record["failure"] == "certificate"
