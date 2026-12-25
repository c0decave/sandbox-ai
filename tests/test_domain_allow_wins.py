"""A name below a domain the human allowed is never asked about again (the user 2026-12-24: "although I allowed
microsoft.com completely I must allow the hosts again and again" - mobile.events.data.microsoft.com on a CDN with
rotating addresses, asked 120 times "at an address that did not prove to be it"). The human's decision: the domain
allow wins - a name below it passes at any address without a question; where its certificate cannot prove it, that is
logged (and the program gets what it would get from the server itself), never asked.

End to end as tests/test_repeat_asks.py: the connection proxy with real TLS on both sides, the supervisor (ApprovalBroker,
NameRelease, RuntimeNetwork behind the real control server), and the host's side: approvals.answer with --domain (the
app's and the web's Allow the domain), and `sandbox-ai net allow RUN --allow-domain` (the start's --allow-domain is the
same wildcard set)."""
import json

import pytest

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)
import test_allow_always_name as aw
from test_allow_always_name import FIRST, NAME, PINNED, wait_for, world  # noqa: F401  (fixtures)
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)
from test_repeat_asks import kinds

rt = aw.rt
ROTATING = ["151.101.1.1", "199.232.10.7", "146.75.33.9", "23.45.67.89", "104.18.30.4", "172.66.40.2",
            "13.107.42.14", "20.42.65.92", "52.168.117.170", "40.79.189.59", "104.208.16.90", "20.189.173.11"]
BROKEN = ["185.199.108.9", "185.199.109.9", "185.199.110.9", "185.199.111.9", "140.82.112.3", "140.82.113.3",
          "140.82.114.3", "140.82.121.3", "140.82.121.4", "192.30.255.112"]  # their servers show OTHER's certificate


class Human(aw.Human):
    """Answers the first question with Allow the domain for the run (approvals.answer domain=True: the name's
    registrable domain, what the app's and the web's button send); every later one is an error of the test."""

    def answer(self, question):
        try:
            aw.ap.answer(question["id"], "allow", "run", runs=self.world.runs, out=self.said.append,
                         resolver=lambda host: list(self.world.resolved), domain=True)
        except ValueError as exc:
            self.errors.append((question["id"], str(exc)))
        self.answered.append(question["id"])


@pytest.fixture
def domain_world(world, monkeypatch):
    monkeypatch.setattr(rt, "WILDCARDS", set())  # the supervisor's set (net allow --allow-domain) for this test only

    def made(**kwargs):
        run = world(**kwargs)
        run.names.wildcards = lambda: set(rt.WILDCARDS)  # (as run_names: the start's | the run's)
        for address in ROTATING:
            run.serves[address] = NAME
        for address in BROKEN:
            run.serves[address] = aw.OTHER
        return run
    return made


def allow_the_domain(run):
    human = Human(run, None)
    assert run.connect(FIRST)
    assert human.wait(1) and human.errors == [], human.errors
    assert wait_for(lambda: run.names.released(NAME, 443) == "*.example.com"), rt.WILDCARDS
    human.stop.set()
    return len(run.questions())


def test_a_name_below_an_allowed_domain_passes_at_every_rotating_address_unasked(domain_world):
    run = domain_world(resolved=[FIRST, PINNED], timeout=3)
    asked = allow_the_domain(run)
    for address in ROTATING:
        assert run.connect(address), address
    assert kinds(run)[asked:] == []
    records = [r for r in tb.complete_records(run.log.read_text()) if r.get("event") == "http"]
    assert {r["by_name"].get("checked") for r in records[-len(ROTATING):]} == {"domain"}, records[-1]


def test_a_failed_certificate_below_an_allowed_domain_is_logged_never_asked(domain_world):
    """More failures than BY_NAME_FAILURES: the domain allow still holds for every later address."""
    run = domain_world(resolved=[FIRST, PINNED], timeout=3)
    asked = allow_the_domain(run)
    for address in BROKEN:
        run.connect(address)  # (the program sees a certificate nothing trusts: what the server itself shows it)
    for address in ROTATING:
        assert run.connect(address), address
    assert kinds(run)[asked:] == []
    failed = [r for r in tb.complete_records(run.log.read_text()) if r.get("event") == "tls-upstream-failed"]
    assert {r["destination"].rsplit(":", 1)[0] for r in failed} >= set(BROKEN), failed[-1:]


def test_a_domain_allowed_with_net_allow_holds_the_same(domain_world):
    """`sandbox-ai net allow RUN --allow-domain example.com` before any question: nothing is asked at any address."""
    run = domain_world(resolved=[FIRST, PINNED], timeout=3)
    rt.WILDCARDS.add("example.com")
    assert wait_for(lambda: run.names.released(NAME, 443) == "*.example.com")
    assert wait_for(lambda: "example.com" in (json.loads(run.sandbox["allow"].read_text()).get("names") or {})
                    .get("wildcards", []), 5)
    for address in ROTATING[:4] + BROKEN[:2] + ROTATING[4:]:
        run.connect(address)
    assert kinds(run) == []


def test_past_the_cap_of_addresses_opened_by_name_the_questions_do_not_come_back(domain_world, monkeypatch):
    """BY_NAME_TARGETS addresses opened by name in one run, at most (memory and the firewall's sets stay bounded): the
    next one makes room by closing the oldest address a proof opened - it passes again by its name when it comes back,
    never asked (the user 2026-12-24: a CDN's rotating addresses filled the cap, and every address after it was asked)."""
    monkeypatch.setattr(rt, "BY_NAME_TARGETS", 3)
    run = domain_world(resolved=[FIRST, PINNED], timeout=3)
    asked = allow_the_domain(run)
    for address in ROTATING + ROTATING[:3]:
        assert run.connect(address), address
    assert kinds(run)[asked:] == []
    assert len(run.network.by_name) <= 3
