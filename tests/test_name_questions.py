"""F1b (the user's security check 2026-12-13; decision "ask for each new name"): a name - the server name of TLS, the Host
of plain HTTP - that a connection to an address the human opened itself asks for, and that is no host of the run, is
asked about as a question of its own (kind "name"). The broker and the host's answers are the real code on real files:
the answer once covers that connection, "run" this name at this address for the run, "always" is the name remembered for
the project (a host: the address stays as the human opened it); a deny is never "always" (that would block the address)."""
import importlib.util
import json
import os
from pathlib import Path
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_name_questions_test", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)
SPEC = importlib.util.spec_from_file_location("approvals_name_questions_test", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)

ADDRESS = "93.184.216.34"
DETAILS = {"destination": f"{ADDRESS}:443", "address": ADDRESS, "port": 443, "protocol": "tls", "name": "other.example.com"}


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    session = tmp_path / "session"
    session.mkdir()
    (session / "hosts").write_text("127.0.0.1 localhost\n")
    directory = tmp_path / "runs" / "claude-1"
    (directory / "approvals").mkdir(parents=True)
    record = {"run": "claude-1", "directory": str(directory), "session_dir": str(session),
              "workspace": str(tmp_path / "app"), "pid": os.getpid()}
    network = rt.RuntimeNetwork({"tcp": [[ADDRESS, 443]]}, tmp_path / "allow.json", [].append)
    broker = rt.ApprovalBroker(directory / "approvals", network, timeout=20, poll=0.02, hosts_file=session / "hosts")
    return {"runs": {"claude-1": record}, "broker": broker, "network": network, "approvals": directory / "approvals"}


def question(host, wait=5.0):
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        found = [json.loads(p.read_text()) for p in host["approvals"].glob("*.json")]
        found = [q for q in found if not (host["approvals"] / f"{q['id']}.done").exists()]
        if found:
            return found[0]
        time.sleep(0.02)
    raise AssertionError("no question")


def asked(host, details=DETAILS):
    results = []
    thread = threading.Thread(target=lambda: results.append(host["broker"].ask("name", details)))
    thread.start()
    return thread, results


def test_the_question_says_what_it_asks_and_what_each_answer_holds(host):
    thread, results = asked(host)
    found = question(host)
    assert found["kind"] == "name" and found["name"] == "other.example.com" and found["address"] == ADDRESS
    text = ap.what(found)
    assert "other.example.com" in text and f"{ADDRESS}:443" in text and "not verified" in text
    choices = {(c["decision"], c["scope"]): c for c in ap.choices(found)}
    assert choices[("allow", "once")]["enabled"] and choices[("allow", "run")]["enabled"]
    assert choices[("allow", "always")]["enabled"] and "other.example.com" in choices[("allow", "always")]["why"]
    assert not choices[("deny", "always")]["enabled"]  # (that would block the address the human opened)
    assert ap.phone_words(found) == ("wants to use a new name on an open address", "other.example.com")
    ap.answer(found["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    thread.join(5)
    assert results[0]["decision"] == "deny"


def test_allow_once_covers_that_connection_and_run_covers_the_name_at_the_address(host):
    for scope, again in (("once", True), ("run", False)):
        thread, results = asked(host)
        found = question(host)
        ap.answer(found["id"], "allow", scope, runs=host["runs"], out=lambda line: None)
        thread.join(5)
        assert results[0]["decision"] == "allow" and results[0]["scope"] == scope
        assert host["network"].allows(ADDRESS, 443)               # (the address stays as the human opened it)
        second, more = asked(host)
        if again:  # once: the next connection with the name asks again
            assert question(host)["id"] != found["id"]
            ap.answer(question(host)["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
            second.join(5)
        else:
            second.join(5)
            assert more[0]["decision"] == "allow"                  # (decided for the run: no second question)
            other = {**DETAILS, "name": "third.example.com"}       # another name at the address asks for itself
            third, last = asked(host, other)
            assert question(host)["name"] == "third.example.com"
            ap.answer(question(host)["id"], "deny", "run", runs=host["runs"], out=lambda line: None)
            third.join(5)
            assert last[0]["decision"] == "deny"
        for path in host["approvals"].iterdir():
            path.unlink()


def test_allow_always_remembers_the_name_for_the_project_not_the_address(host, tmp_path):
    thread, results = asked(host)
    found = question(host)
    said = []
    ap.answer(found["id"], "allow", "always", runs=host["runs"], out=said.append)
    thread.join(5)
    assert results[0]["decision"] == "allow"
    store = json.loads((tmp_path / "config" / "sandbox-ai" / "approved.json").read_text())
    entry = next(iter(store.values()))
    assert entry["hosts"] == ["other.example.com"] and ADDRESS not in json.dumps(entry.get("tcp", []))
    assert "remembered for this project" in said[-1]


def test_a_deny_always_is_never_the_blocking_of_the_address(host, tmp_path):
    thread, results = asked(host)
    found = question(host)
    ap.answer(found["id"], "deny", "always", runs=host["runs"], out=lambda line: None)
    thread.join(5)
    assert results[0]["decision"] == "deny" and results[0]["scope"] == "run"
    store = tmp_path / "config" / "sandbox-ai" / "approved.json"
    assert not store.exists() or ADDRESS not in store.read_text()


def test_the_supervisor_takes_the_proxys_name_question():
    """serve_asks hands a "name" question to the broker as it does a connection's."""
    import socket
    parent, child = socket.socketpair()
    seen = []

    class Broker:
        def ask(self, kind, details):
            seen.append((kind, details["name"]))
            return {"decision": "allow", "scope": "run"}
    threading.Thread(target=rt.serve_asks, args=(child, Broker()), daemon=True).start()
    parent.sendall(json.dumps({"id": 1, "kind": "name", **DETAILS}).encode() + b"\n")
    answer = json.loads(parent.makefile("r").readline())
    assert seen == [("name", "other.example.com")] and answer["decision"] == "allow"
    parent.close()


def test_the_name_question_offers_every_new_name_on_the_address_for_the_run(host):
    """The proxy's name question is of the kind address-names (user 2026-12-18): its answers for the whole kind allow every
    new name on that address for the run (address-names@ADDRESS=allow), or keep that for the project; there is no refusal
    of every name (the kind takes ask or allow): a no is the question's own. The decision answers the open questions about
    that address, not those about another one."""
    thread, results = asked(host, {**DETAILS, "category": "address-names"})
    other, others = asked(host, {**DETAILS, "category": "address-names", "address": "192.0.2.7",
                                 "destination": "192.0.2.7:443"})
    time.sleep(0.2)
    found = next(q for q in (json.loads(p.read_text()) for p in host["approvals"].glob("*.json"))
                 if q["address"] == ADDRESS)
    assert ap.question_category(found) == "address-names" and ap.question_host(found) == ADDRESS
    offered = ap.kind_choices(found, widest="always")
    assert [(c["decision"], c["category"], c.get("keep", False)) for c in offered] == [
        ("allow", f"address-names@{ADDRESS}", False), ("allow", f"address-names@{ADDRESS}", True)]
    assert offered[0]["enabled"] and f"new names on the address {ADDRESS}" in offered[0]["label"]
    assert f"address-names@{ADDRESS}=allow" in offered[0]["why"]
    with pytest.raises(ValueError, match="ask or allow"):
        ap.answer_kind(found["id"], "deny", runs=host["runs"], out=lambda line: None, host=True)
    assert host["broker"].answer_kind(f"address-names@{ADDRESS}", "allow") == 1
    thread.join(5)
    assert results[0]["decision"] == "allow" and others == []
    ap.answer(question(host)["id"], "deny", "once", runs=host["runs"], out=lambda line: None)
    other.join(5)
    assert others[0]["decision"] == "deny"
