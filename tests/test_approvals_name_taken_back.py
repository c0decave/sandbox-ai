"""Approvals reviews 2026-12-21 (r2 M1/M2/L1, r3 H2): an answer that allowed a connection's NAME ("Allow the name for
this run", or an "Allow always" that released the name) is taken back by Undo (ask-again) and by Deny for the rest of
the run, in the sandbox (its by-name entry) and on the host (the name unpinned, its addresses closed: net revoke);
"Allow for the run" on the answered list allows the name the question showed with its address, as an answer does.
The supervisor's broker and RuntimeNetwork are the real code; the host's resolver is a stub."""
import json

import pytest

import test_address_by_name_questions as tq
from test_address_by_name_questions import host, pki, stop_what_tests_left  # noqa: F401  (fixtures)

ap, rt = tq.ap, tq.rt
NAME, PUBLIC = tq.NAME, tq.PUBLIC
DETAILS = tq.DETAILS


def named_for_the_run(tmp_path, host, scope="run"):
    broker, network, _ = tq.supervisor(tmp_path, host)
    thread, results = tq.asked(broker, DETAILS)
    found = tq.question(host)
    ap.answer(found["id"], "allow", scope, runs=host["runs"], out=lambda line: None, name=True,
              resolver=lambda name: [PUBLIC])
    thread.join(5)
    assert results and results[0]["decision"] == "allow"
    assert NAME in network.by_name.get((PUBLIC, 443), set())
    return broker, network, found


@pytest.mark.parametrize("action", ["deny", "forget"])
def test_the_run_takes_back_a_name_allowed_for_the_run_on_deny_or_ask_again(tmp_path, host, action):
    broker, network, found = named_for_the_run(tmp_path, host)
    answer = broker.control({"action": action, "question": found["id"]})
    assert NAME not in network.by_name.get((PUBLIC, 443), set())
    assert (answer.get("was") or {}).get("decision") == "allow", "what it took back is said"


@pytest.mark.parametrize("action", ["deny", "forget"])
def test_the_host_unpins_a_name_allowed_for_the_run_on_deny_or_ask_again(tmp_path, host, monkeypatch, action):
    """Host side (the app's Undo and Deny, the web's, `approvals deny|ask-again ID`): the name's pin and its
    addresses are closed again with net revoke --allow-host NAME, and the line says so."""
    broker, network, found = named_for_the_run(tmp_path, host)
    loaded = ap.net()
    monkeypatch.setattr(loaded, "ask", lambda directory, request, **kw: broker.control(request))
    revoked = []

    def net_main(words, **kwargs):
        revoked.append(words)
        loaded.update_hosts(host["record"], {}, remove=[words[-1]])
        return 0
    monkeypatch.setattr(loaded, "main", net_main)
    lines = []
    ap.redecide(found["id"], action, runs=host["runs"], out=lines.append)
    assert revoked == [["revoke", "claude-1", "--allow-host", NAME]]
    assert NAME not in host["hosts"].read_text()
    said = "\n".join(lines)
    assert "no longer pinned" in said, said


def test_allow_for_the_run_on_the_answered_list_allows_the_name_the_question_showed(tmp_path, host):
    """r2 M2: a question nobody answered in time, then "Allow for the run" from the Blocked/answered list: the name
    the question showed is allowed with its address, as an answer allows it - never asked about again."""
    broker, network, _ = tq.supervisor(tmp_path, host)
    broker.timeout = 0.3
    assert broker.ask("connect", DETAILS)["decision"] == "deny"
    found = json.loads(sorted(host["approvals"].glob("*.json"))[0].read_text())
    broker.control({"action": "allow", "question": found["id"]})
    questions = len(list(host["approvals"].glob("*.json")))
    name = {"destination": DETAILS["destination"], "address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"}
    assert broker.ask("name", name)["decision"] == "allow"
    assert len(list(host["approvals"].glob("*.json"))) == questions, "no new question"
    broker.control({"action": "deny", "question": found["id"]})
    broker.timeout = 0.3
    assert broker.ask("name", name)["decision"] == "deny"


def test_what_an_answer_for_the_run_keeps_covers_every_port_the_question_showed():
    """r2 L1: a SYN gate's question for an address covers its ports: each is kept for the next start, not the first."""
    group = {"id": "1766304000-4242-9", "kind": "connect", **DETAILS, "ports": [443, 8443]}
    assert [item["option"] for item in ap.released_items(group, {"scope": "run"})] == [
        ["--allow-tcp", f"{PUBLIC}:443"], ["--allow-tcp", f"{PUBLIC}:8443"]]
