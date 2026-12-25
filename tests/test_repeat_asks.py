"""The same destination asked again and again although the human had answered (the user's approvals history of
2026-12-21, sandboxes of 0.2.85: one address and name asked 66 times, each answered "allowed (for this run)"; a name on
a CDN with rotating addresses asked 120 times, also after it was released and allowed "always"; the proxy's own port
127.0.0.1:15001 asked again after every answer).

End to end: the connection proxy with real TLS on both sides (tests/test_allow_always_name.py's World), the supervisor
(ApprovalBroker, NameRelease, RuntimeNetwork behind the real control server), the channel between them and the host's
side (approvals.answer, which the app's buttons, the web and `sandbox-ai approvals allow` call)."""
import json

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)
import test_allow_always_name as aw
from test_allow_always_name import FIRST, NAME, PINNED, Human, wait_for, world  # noqa: F401  (fixtures)
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)

FAR = aw.FAR  # nowhere near what the name is pinned to or resolves to: a CDN's address the host's resolver never gave


def kinds(run):
    return [(q["kind"], q.get("address"), q.get("host") or q.get("name")) for q in run.questions()]


def releasing(answer):
    """A human who releases NAME the way the user did ("Allow always" of its first question at FIRST: proven, pinned)
    and answers every later question as ANSWER (question -> (decision, scope, name?)) says."""
    return lambda q: ("allow", "always") if q["kind"] == "connect" and q.get("address") == FIRST else answer(q)


def release_the_name(run, human):
    assert run.connect(FIRST)
    assert human.wait(1) and human.errors == []
    assert wait_for(lambda: run.names.released(NAME, 443) == "pinned")
    return len(run.questions())


# --- B1: one answer for the run holds for the rest of the run ----------------------------------------------------

def test_the_same_address_and_name_answered_for_the_run_is_asked_once(world):
    run = world(resolved=[FIRST, PINNED])
    run.serves[FAR] = NAME
    human = Human(run, lambda q: ("allow", "run"))
    for _ in range(6):
        assert run.connect(FAR)
    assert human.wait(1)
    assert kinds(run) == [("connect", FAR, NAME)]


def test_a_released_names_far_address_answered_for_the_run_is_asked_once(world):
    run = world(resolved=[FIRST, PINNED])
    human = Human(run, releasing(lambda q: ("allow", "run")))
    asked = release_the_name(run, human)
    for _ in range(6):
        assert run.connect(FAR)
    assert human.wait(asked + 1) and human.errors == []
    assert kinds(run)[asked:] == [("connect", FAR, NAME)]


def test_allow_the_name_for_the_run_at_a_released_names_far_address_is_asked_once(world):
    run = world(resolved=[FIRST, PINNED])
    human = Human(run, releasing(lambda q: ("allow", "run", True)))
    asked = release_the_name(run, human)
    for _ in range(6):
        assert run.connect(FAR)
    assert human.wait(asked + 1) and human.errors == []
    assert kinds(run)[asked:] == [("connect", FAR, NAME)]


def test_a_late_answer_for_the_run_holds_for_the_next_tries(world):
    run = world(resolved=[FIRST, PINNED], timeout=1)
    human = Human(run, lambda q: ("allow", "run"), delay=2.0)
    assert not run.connect(FAR)  # (nobody answered within the second)
    assert wait_for(lambda: run.network.allows(FAR, 443), 15)
    for _ in range(5):
        assert run.connect(FAR)
    assert human.wait(1) and human.errors == []
    assert kinds(run) == [("connect", FAR, NAME)]
    assert json.loads((run.approvals / f"{run.questions()[0]['id']}.done").read_text())["late"] is True


# --- C: the sandbox's own loopback (the proxy's port 15001 among it) is never asked about -------------------------

from released_holds_harness import Sandbox  # noqa: E402


def test_the_proxys_own_port_is_refused_without_a_question(tmp_path, monkeypatch):
    """127.0.0.1:15001 is the connection proxy itself: a client that dials it directly (its hostname agent-... in
    the Host) was asked about again and again - an answer opens nothing there (the proxy reaches the sandbox's
    loopback only for a forwarded host port), so the run answer could never hold."""
    box = Sandbox(tmp_path, monkeypatch, base={"loopback": [7777]})
    try:
        for _ in range(3):
            assert box.attempt("127.0.0.1", rt_proxy_port()) == ("refused", None)
        refused = [r for r in box.records("denied") if r.get("destination") == f"127.0.0.1:{rt_proxy_port()}"]
        assert len(refused) == 3 and "the connection proxy itself" in refused[0]["reason"]
        assert "--allow-host-port" in refused[0]["reason"]
        assert box.attempt("::1", rt_proxy_port()) == ("refused", None)
        # A host port forwarded at the start still passes, unasked.
        assert box.attempt("127.0.0.1", 7777) == ("pass", None)
    finally:
        box.close()


def rt_proxy_port():
    from released_holds_harness import rt
    return rt.PROXY_PORT

