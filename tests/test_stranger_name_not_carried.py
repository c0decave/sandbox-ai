"""A name is allowed on a connection (the proxy's tracked "names": its name_gate does not ask about it again) only when a
human answered a question that showed exactly that name - never by an answer that closed a question for another reason
(review round 2 of 0.2.85, P0: an address opened meanwhile - ApprovalBroker.covered "released meanwhile: its address" -
or the run's decision for the address let a stranger name at a shared CDN address through unasked; 0.2.84 asked about
it as a new name on an address the human opened). And a late "Allow always" is proven by the very retry that arrives
while the answer is applied (P1), a connection let through by the human's answer for an address open only for names is
held to its name (P2, domain fronting), a released name allowed always without a certificate keeps its note (P2).

The real parts as in tests/test_allow_always_name.py (real ProxyServer with real TLS, ApprovalBroker, NameRelease,
RuntimeNetwork behind the real control server, approvals.answer), the upstream one CDN address that shows the
certificate of whatever server name it is asked for; and the Shared CDN harness of tests/test_review_080_runtime.py."""
import json
import socket
import threading
import time

import pytest

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)
import test_allow_always_name as aa
from test_allow_always_name import world  # noqa: F401  (fixture)
import test_connect_questions_claimed_name as base
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)

NAME, OTHER, FIRST = aa.NAME, aa.OTHER, aa.FIRST
cdn, SHARED = base.cdn, base.SHARED
isolated = base.isolated


def one_cdn_address(world, pki):  # noqa: F811
    """Every upstream connection of WORLD's proxy reaches one server that shows the certificate of the server name it
    is asked for (one CDN address, many sites)."""
    servers = pki["servers"]
    context = servers[NAME]

    def pick(sock, name, _context):
        if name in servers and name != NAME:
            sock.context = servers[name]
    context.sni_callback = pick
    port = tb.serve(context)
    world.server.connect = lambda target, timeout=30: socket.create_connection(("127.0.0.1", port), timeout=timeout)


class Human(aa.Human):
    """aa.Human whose POLICY may return None: that question is left unanswered."""

    def answer(self, question):
        if self.policy(question) is None:
            return
        super().answer(question)


def served(world):
    """The server names whose requests reached the upstream."""
    return [r.get("host") for r in tb.complete_records(world.log.read_text()) if r.get("event") == "http"]


def rows(world):
    return [(q["kind"], q.get("host") or q.get("name"), q.get("address")) for q in world.questions()]


# --- P0: no name rides on an answer a human gave for another one -----------------------------------------------------

@pytest.mark.parametrize("scope", ["run", "always"])
def test_a_stranger_waiting_at_the_same_address_does_not_pass_on_the_answer_for_another_name(world, pki, scope):  # noqa: F811
    """OTHER (nobody answers its question) and NAME connect to one CDN address at once; the human allows NAME's
    connection for the run (or always). The address is open now (covered: OTHER's question is closed as "released
    meanwhile") - but OTHER is a new name on an address the human opened: asked about, unanswered, refused."""
    run = world(resolved=[FIRST])
    one_cdn_address(run, pki)
    Human(run, lambda q: ("allow", scope) if (q.get("host") or q.get("name")) == NAME else None)
    out = {}
    other = threading.Thread(target=lambda: out.__setitem__("other", run.connect(FIRST, name=OTHER)))
    other.start()
    assert aa.wait_for(lambda: any(q.get("host") == OTHER for q in run.questions()))
    out["name"] = run.connect(FIRST, name=NAME)
    other.join(40)
    assert out["name"] is True
    assert out["other"] is False and OTHER not in served(run), rows(run)
    assert ("name", OTHER, FIRST) in rows(run)


def test_a_waiting_stranger_covered_by_an_address_opened_meanwhile_is_still_asked_about_its_name(world, pki):  # noqa: F811
    """OTHER waits for its connection question; meanwhile the human opens the address (net allow --allow-tcp): the
    question closes as "released meanwhile", and OTHER - a new name on an address the human opened - is asked about."""
    run = world(resolved=[FIRST])
    one_cdn_address(run, pki)
    Human(run, lambda q: None)
    out = {}
    other = threading.Thread(target=lambda: out.__setitem__("other", run.connect(FIRST, name=OTHER)))
    other.start()
    assert aa.wait_for(lambda: any(q.get("host") == OTHER for q in run.questions()))
    run.network.change({"op": "allow", "tcp": [[FIRST, 443]]})
    other.join(40)
    assert out["other"] is False and OTHER not in served(run)
    assert [kind for kind, *_ in rows(run)] == ["connect", "name"], rows(run)


@cdn.needs_openssl
def test_a_covered_answer_does_not_let_a_stranger_skip_the_name_question(tmp_path):
    """The Shared CDN harness, the real broker as the proxy's asker: third.test waits; the human allows other.test's
    connection for the run; third.test's question is covered by the opened address - and third.test is still not
    served (asked about as a new name, nobody answers)."""
    network = base.network_with({})
    broker = base.rt.ApprovalBroker(tmp_path / "q", network, timeout=4, poll=0.02)
    holder = {}

    def asker(kind, details):
        answer = broker.ask(kind, details)
        if network.allows_directly(SHARED, 443):  # (the supervisor writes the allow file from the network)
            holder["shared"].proxy.server.config["allow"] = {"tcp": [[SHARED, 443]]}
        return answer

    shared = holder["shared"] = cdn.Shared(tmp_path, {}, asker=asker)
    results = {}

    def get(name):
        try:
            results[name] = shared.get(name)
        except OSError as exc:
            results[name] = exc
    try:
        stranger = threading.Thread(target=get, args=("third.test",), daemon=True)
        stranger.start()
        assert base.wait_for(lambda: base.found(tmp_path / "q", ".json"))
        wanted = threading.Thread(target=get, args=("other.test",), daemon=True)
        wanted.start()
        assert base.wait_for(lambda: len(base.found(tmp_path / "q", ".json")) == 2)
        shown = {q["host"]: q["id"] for q in base.found(tmp_path / "q", ".json")}
        base.answer(tmp_path / "q", shown["other.test"], "allow", "run")
        wanted.join(20)
        stranger.join(20)
        assert "other.test" in shared.served
        assert "third.test" not in shared.served
        assert [q.get("name") for q in base.found(tmp_path / "q", ".json") if q.get("kind") == "name"] == ["third.test"]
    finally:
        shared.close()


# --- P1: a late "Allow always" is proven by the retry that arrives while it is applied --------------------------------

def test_a_late_allow_always_is_proven_by_a_retry_arriving_while_the_answer_is_applied(world, pki, monkeypatch):  # noqa: F811
    """The answer comes after the question timed out; the late watch opens the question again while the answer is
    applied (the firewall change takes 1 s here); the client's next try arrives then and waits for it. That try is the
    connection that proves the name: it is not held until the proof times out, and "always" remembers the name."""
    run = world(resolved=[FIRST, aa.PINNED], timeout=1, verify_seconds=4)
    one_cdn_address(run, pki)
    commit = run.network._commit

    def slow_commit(*args, **kwargs):
        time.sleep(1.0)
        return commit(*args, **kwargs)
    monkeypatch.setattr(run.network, "_commit", slow_commit)
    human = Human(run, lambda q: ("allow", "always"), delay=1.5)
    started = time.monotonic()
    assert not run.connect(FIRST)                             # t ~ 1.0: nobody answered in time
    time.sleep(max(0, 2.0 - (time.monotonic() - started)))    # t ~ 2.0: the answer is being applied (1.5 .. 2.5)
    t0 = time.monotonic()
    ok = run.connect(FIRST)
    held = time.monotonic() - t0
    assert human.wait(1, 20)
    asked = run.questions()
    assert aa.wait_for(lambda: (run.approvals / f"{asked[0]['id']}.done").exists(), 15)
    done = run.done(asked[0]["id"])
    assert ok
    assert len(asked) == 1, rows(run)
    assert held < 3, f"the retry was held {held:.1f} s"
    assert done["remember"].get("verified") == "certificate", done["remember"]
    assert done["remember"].get("host") == NAME
    assert run.names.released(NAME, 443) == "pinned"


# --- P2: a connection let through for a name pinned to its address meanwhile is held to that name --------------------

def test_a_connection_covered_by_a_name_pinned_meanwhile_cannot_front_another_site(world, pki):  # noqa: F811
    """NAME's connection to FIRST waits for its question; meanwhile the host pins NAME to FIRST (net allow
    --allow-host): FIRST is open now for NAME alone (named_only), the question closes as "released meanwhile", the
    connection goes on - and, as on every connection of an address open only for the run's names, a request in it
    whose Host names another site (domain fronting) is refused."""
    run = world(resolved=[aa.FAR])
    one_cdn_address(run, pki)
    out = {}

    def fronting():
        run.dest[0] = FIRST
        try:
            out["answer"] = tb.https(run.port, pki["ca"], tb.get(NAME, host=OTHER), name=NAME)
        except (OSError, ValueError) as exc:
            out["answer"] = exc
    client = threading.Thread(target=fronting)
    client.start()
    assert aa.wait_for(lambda: any(q.get("host") == NAME for q in run.questions()))
    run.hosts.write_text(run.hosts.read_text() + f"{FIRST} {NAME}\n")
    run.network.change({"op": "allow", "https": [FIRST]})
    run.names.refresh()
    client.join(40)
    done = run.done(run.questions()[0]["id"])
    assert done["reason"].startswith("released meanwhile"), done
    assert isinstance(out["answer"], bytes) and out["answer"].startswith(b"HTTP/1.1 403"), out
    assert OTHER.encode() in out["answer"]
    assert len(run.questions()) == 1, rows(run)


# --- P2: "Allow always" of a name question says the name is only the agent's word ------------------------------------

def test_allow_always_of_a_name_on_an_opened_address_says_the_name_was_not_proven(world):  # noqa: F811
    """A name on an address the human opened (kind name), allowed always: released for the run as well - and, never
    proven by a certificate before the answer, said to be only the agent's word (CLAIM_ONLY); a connection question
    whose approved connection proved the name says nothing of the kind."""
    run = world(resolved=[FIRST, aa.PINNED])
    run.network.change({"op": "allow", "tcp": [[FIRST, 443]]})
    human = aa.Human(run, lambda q: ("allow", "always") if q["kind"] == "name" else ("deny", "once"))
    assert run.connect(FIRST)
    assert human.wait(1)
    assert [(q["kind"], q.get("name")) for q in run.questions()] == [("name", NAME)]
    assert run.names.released(NAME, 443) == "pinned"
    assert any("is released for this run too" in line and "only the agent's word" in line for line in human.said), \
        human.said


def test_allow_always_of_a_connection_proven_by_its_certificate_has_no_claim_note(world):  # noqa: F811
    run = world(resolved=[FIRST, aa.PINNED])
    human = aa.Human(run, aa.only_first_always)
    assert run.connect(FIRST)
    assert human.wait(1)
    assert any("is released for this run too" in line for line in human.said), human.said
    assert not any("only the agent's word" in line for line in human.said), human.said
