"""The web interface and a release from a question (user 2026-11-28): POST .../approvals/ID with "domain" -> sandbox-ai
approvals allow ID --domain DOMAIN there, asked first (net-allow) and below a shared service with its risk too
(--yes once confirmed); "name": true for a name the connection only claims; the version gate for an older host; the
page's Release more (last in a connection question's row: nothing before it moves)."""
import importlib.util
from pathlib import Path

import test_web as tw
from test_web import logged_in  # noqa: F401  (a fixture)

w = tw.w
ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "sandbox" / "web" / "app.js").read_text()
PATH = "/api/hosts/ct1/approvals/1700000000-1-2"


def test_a_questions_domain_is_asked_first_and_sent_as_the_command_line_takes_it(logged_in):
    status, out = logged_in("POST", PATH, {"decision": "allow", "scope": "run", "domain": "Example.com"})
    assert status == 400 and out.get("confirm") == "net-allow", out
    calls = len(logged_in.runner.calls)
    status, out = logged_in("POST", PATH, {"decision": "allow", "scope": "always", "domain": "Example.com",
                                           "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["approvals", "allow", "1700000000-1-2", "--scope", "always",
                                                  "--domain", "example.com"])
    assert len(logged_in.runner.calls) == calls + 1
    # The real command line takes exactly that (sandbox-ai approvals allow ID --scope always --domain example.com).
    spec = importlib.util.spec_from_file_location("approvals_web_release", ROOT / "sandbox" / "approvals.py")
    ap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ap)
    got = []
    ap.questions = lambda runs=None, answered=False, late=False: [
        ("r", {}, {"id": "1700000000-1-2", "kind": "connect", "host": "a.example.com", "state": "open"})]
    ap.answer = lambda ident, decision, scope, **kw: got.append((ident, decision, scope, kw.get("domain")))
    assert ap.main(logged_in.runner.calls[-1][1][1:], out=lambda line: None) == 0
    assert got == [("1700000000-1-2", "allow", "always", "example.com")]


def test_a_domain_below_a_shared_service_is_asked_with_its_risk_and_sent_with_yes(logged_in):
    body = {"decision": "allow", "scope": "run", "domain": "someone.github.io", "confirm": True}
    status, out = logged_in("POST", PATH, body)
    assert status == 400 and out.get("code") == "shared-wildcard" and "github.io" in out["error"], out
    status, out = logged_in("POST", PATH, {**body, "confirm_shared_wildcard": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1][1][-3:] == ["--domain", "someone.github.io", "--yes"]


def test_what_a_domain_may_not_be(logged_in):
    for bad in ({"decision": "allow", "domain": "*.example.com", "confirm": True},
                {"decision": "allow", "domain": "localhost", "confirm": True},
                {"decision": "allow", "domain": 5, "confirm": True},
                {"decision": "deny", "domain": "example.com", "confirm": True},
                {"decision": "allow", "domain": "example.com", "name": True, "confirm": True}):
        calls = len(logged_in.runner.calls)
        status, out = logged_in("POST", PATH, bad)
        assert status == 400 and "domain is a domain name" in out["error"], (bad, out)
        assert len(logged_in.runner.calls) == calls, "nothing refused reaches the host"


def test_an_older_host_is_told_it_needs_a_newer_sandbox_ai():
    needed = [entry for entry in w.NEWER if entry[0] == w.RELEASE_FROM_QUESTION_SINCE]
    assert needed and needed[0][2](["approvals", "allow", "1700000000-1-2", "--scope", "run", "--domain", "a.org"])
    assert not needed[0][2](["approvals", "allow", "1700000000-1-2", "--scope", "run", "--name"])
    assert w.RELEASE_FROM_QUESTION_SINCE > (0, 2, 44), "the first release after 0.2.44 (the lead sets it at the merge)"


def test_the_page_offers_release_more_last_in_the_row():
    assert "function releaseMenu(q, view, offered)" in APP
    row = APP.split("function approvalRow(q, view)", 1)[1].split("\nfunction ", 1)[0]
    # last in the row's actions: nothing before it moves (0.2.43)
    assert 'q.kind === "connect" ? releaseMenu(q, view, Boolean(offer)) : null].filter(Boolean)' in row
    menu = APP.split("function releaseMenu(q, view, offered)", 1)[1].split("\nfunction ", 1)[0]
    assert "send({ scope, name: true }, name)" in menu and "{ scope, domain, confirm: true }" in menu
    assert "confirm_shared_wildcard: true" in menu and "networkCard(document.getElementById(\"main\"), { host, name: run }, prefill)" in menu
    assert "q.port === 443 ? { hosts: [name] }" in menu, "Add a release… fills in what the question asks for"
    assert "function networkCard(main, s, prefill)" in APP


def test_a_kept_domain_is_forgotten_from_the_page(logged_in):
    assert w.REMEMBERED_ENTRY.fullmatch("domain:example.com") and not w.REMEMBERED_ENTRY.fullmatch("domain:-x")
    status, out = logged_in("POST", "/api/hosts/ct1/remembered/forget",
                            {"project": "/srv/app", "entry": "domain:example.com", "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["approvals", "forget", "/srv/app", "domain:example.com"])
    assert '["kept_domains", N_("allowed")]' in APP


def test_every_port_of_a_questions_address_is_asked_first_and_sent_as_the_command_line_takes_it(logged_in):
    """Live 2026-12-21: a port scan asked once per batch of ports of the same address; Every port of ADDRESS releases
    the whole address (approvals allow ID --address, as net allow --allow-net ADDRESS)."""
    status, out = logged_in("POST", PATH, {"decision": "allow", "scope": "run", "address": True})
    assert status == 400 and out.get("confirm") == "net-allow", out
    for scope in ("run", "always"):
        status, out = logged_in("POST", PATH, {"decision": "allow", "scope": scope, "address": True, "confirm": True})
        assert status == 200, out
        assert logged_in.runner.calls[-1] == ("ct1", ["approvals", "allow", "1700000000-1-2", "--scope", scope,
                                                      "--address"])
    for bad in ({"decision": "deny", "address": True, "confirm": True},
                {"decision": "allow", "scope": "once", "address": True, "confirm": True},
                {"decision": "allow", "scope": "run", "address": "yes", "confirm": True},
                {"decision": "allow", "scope": "run", "address": True, "name": True, "confirm": True},
                {"decision": "allow", "scope": "run", "address": True, "domain": "example.com", "confirm": True}):
        calls = len(logged_in.runner.calls)
        status, out = logged_in("POST", PATH, bad)
        assert status == 400 and "address is true or false" in out["error"], (bad, out)
        assert len(logged_in.runner.calls) == calls, "nothing refused reaches the host"


def test_an_older_host_is_told_every_port_needs_a_newer_sandbox_ai():
    needed = [entry for entry in w.NEWER if entry[0] == w.ADDRESS_FROM_QUESTION_SINCE and "--address" in entry[1]]
    assert needed and needed[0][2](["approvals", "allow", "1700000000-1-2", "--scope", "run", "--address"])
    assert not needed[0][2](["approvals", "allow", "1700000000-1-2", "--scope", "run"])


def test_the_page_offers_every_port_of_the_address_in_release_more():
    menu = APP.split("function releaseMenu(q, view, offered)", 1)[1].split("\nfunction ", 1)[0]
    assert "data-release-address" in menu and "address: true" in menu
    assert 'N_("Every port of {address}")' in menu or "Every port of {address}" in menu
