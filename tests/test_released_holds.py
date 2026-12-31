"""User 2026-11-27: "bitte prüfe mal ob freigegebene IPs und Namen wirklich für die Session dann freigegeben sind, ich
habe das Gefühl da funktioniert was nicht." What the human released stays released for as long as the answer, the
button and the docs said - at every layer that decides it: the firewall's rules, the connection proxy's allow-list and
its decision for a connection, the sandbox's /etc/hosts and DNS stub, and what `net show` says. The matrix of
docs/reviews/released-holds-2026-11-27.md, cell by cell, against the real code (tests/released_holds_harness.py)."""
import errno
import importlib.util
import json
import os
import threading
import time

import pytest

from released_holds_harness import CDN4, CDN6, OTHER4, RUN, Sandbox, ap, net, rt  # noqa: F401


@pytest.fixture
def box(tmp_path, monkeypatch):
    sandbox = Sandbox(tmp_path, monkeypatch)
    yield sandbox
    sandbox.close()


# --- a connection question (ADDRESS:PORT) -----------------------------------------------------------------------------

def test_a_connection_allowed_once_lets_exactly_its_own_connection_through(box):
    """Allow once: the connection that waited passes; the next one to the same address and port asks again (security
    review SAI-15) - the firewall holds it open for ONCE_SECONDS only, for that connection; nothing is shown as
    open."""
    result, question = box.attempt(CDN4, 8443, "allow", "once")
    assert result == "pass" and question["kind"] == "connect" and question["destination"] == f"{CDN4}:8443"
    assert box.firewall(CDN4, 8443), "open in the firewall for the connection that waited"
    assert not box.proxy_allows(CDN4, 8443) and box.allow_list()["once"] == [[CDN4, 8443]]
    assert box.show()["tcp"] == []
    result, again = box.attempt(CDN4, 8443)  # nobody answers this time
    assert result == "refused" and again is not None and again["id"] != question["id"], "asked again"


def test_a_connection_allowed_for_the_run_holds_for_every_later_connection_of_the_run(box):
    result, question = box.attempt(CDN4, 8443, "allow", "run")
    assert result == "pass"
    for _ in range(3):  # a second connection, a third: no question
        assert box.attempt(CDN4, 8443) == ("pass", None)
    assert box.firewall(CDN4, 8443) and box.proxy_allows(CDN4, 8443)
    assert box.show()["tcp"] == [{"address": CDN4, "port": 8443}] or \
        [CDN4, 8443] in [list(t.values())[:2] if isinstance(t, dict) else t for t in box.show()["tcp"]]
    # Exactly that port and that address: another port, the name's IPv6, UDP are not opened.
    assert not box.firewall(CDN4, 443) and not box.firewall(CDN4, 8443, "udp") and not box.firewall(CDN6, 8443)
    assert not box.proxy_allows(CDN4, 443) and not box.proxy_allows(CDN6, 8443)
    result, other_port = box.attempt(CDN4, 443)
    assert result == "refused" and other_port["destination"] == f"{CDN4}:443"
    result, ipv6 = box.attempt(CDN6, 8443)
    assert result == "refused" and ipv6["destination"] == f"[{CDN6}]:8443"


def test_once_closes_the_firewall_again_after_its_seconds_and_never_shows_as_open(box, monkeypatch):
    monkeypatch.setattr(box.network, "ONCE_SECONDS", 0.3)
    assert box.attempt(CDN4, 8443, "allow", "once")[0] == "pass"
    deadline = time.monotonic() + 5
    # (the opening may not have reached the firewall yet when the loop starts: wait for the once to be gone too)
    while (box.firewall(CDN4, 8443) or box.allow_list()["once"]) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not box.firewall(CDN4, 8443) and box.allow_list()["once"] == []
    assert box.approvals("decided", RUN)[1][1:] == [], "a once is no decision of the run"


def test_a_run_answer_holds_with_no_timer_and_no_refusal_cache(box, monkeypatch):
    """No expiry of its own: nothing but the run's end, a revocation or a stricter mode takes it back (the 2-minute
    refusal cache of old is gone since 0.1.98; a question nobody answered stays answerable)."""
    timers = []
    monkeypatch.setattr(rt.threading, "Timer", lambda *a, **k: timers.append(a) or threading.Timer(*a, **k))
    assert box.attempt(CDN4, 8443, "allow", "run")[0] == "pass"
    assert timers == [], "a run answer starts no timer"
    # A question nobody answered: refused for now, still answerable; answered later it counts for the next try.
    result, question = box.attempt(OTHER4, 8443)
    assert result == "refused" and question is not None
    lines = []
    ap.answer(question["id"], "allow", "run", runs={RUN: box.record}, out=lines.append, wait=3.0)
    deadline = time.monotonic() + 5
    while not box.proxy_allows(OTHER4, 8443) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert box.attempt(OTHER4, 8443) == ("pass", None)


def test_deny_for_the_run_and_ask_again(box):
    result, question = box.attempt(CDN4, 8443, "deny", "run")
    assert result == "refused"
    assert box.attempt(CDN4, 8443) == ("refused", None), "denied for the run: refused without a question"
    assert box.approvals("ask-again", question["id"])[0] == 0
    result, again = box.attempt(CDN4, 8443, "allow", "run")
    assert result == "pass" and again is not None, "asked again after ask-again"


@pytest.mark.parametrize("how", ["approvals deny", "approvals ask-again", "net revoke"])
def test_taking_a_connection_back_closes_every_layer_and_ends_an_open_connection(box, how):
    """`approvals deny ID` (for the run), `approvals ask-again ID` and `net revoke --allow-tcp` close the firewall and
    the proxy's allow-list for new connections, and a connection open now ends too (the proxy's look at the allow-list,
    close_revoked: review 2026-12-10) - as their notes say. (The test talked on the open connection at once and saw it
    alive; a slower CI runner saw it ended - CI of 0.2.82 - while the notes and the guide said it lived on.)"""
    _, question = box.attempt(CDN4, 8443, "allow", "run")
    open_one = box.open(CDN4, 8443)
    assert box.talk(open_one) == b"echo:hello\n"
    if how == "net revoke":
        status, lines = box.net("revoke", RUN, "--allow-tcp", f"{CDN4}:8443")
    else:
        status, lines = box.approvals(how.split()[1], question["id"], *(["--scope", "run"] if "deny" in how else []))
    assert status == 0, lines
    assert not box.firewall(CDN4, 8443) and not box.proxy_allows(CDN4, 8443) and box.show()["tcp"] == []
    if how != "net revoke":
        assert "a connection open now ends too" in "\n".join(lines), lines
    deadline = time.monotonic() + 10
    while box.talk(open_one, b"still\n") and time.monotonic() < deadline:
        time.sleep(0.1)
    assert box.talk(open_one, b"still\n") == b"", "the open connection ends, as said"
    open_one.close()
    result, asked = box.attempt(CDN4, 8443)
    if how == "approvals deny":
        assert (result, asked) == ("refused", None)
    else:
        assert result == "refused" and asked is not None, "asked again"


def test_without_the_proxy_a_revoke_ends_the_open_flows_or_says_that_they_stay(box):
    """A run without the connection proxy (--no-proxy): its open TCP flows to what `net revoke` took back are ended by
    the supervisor (runtime.end_tcp_flows: their conntrack entries deleted, the firewall resets their next packet);
    where the kernel refuses that, the revoke says that such a connection stays open (review of 2026-12-17, L1)."""
    box.network.proxied, ended = False, []
    box.network.end_flows = ended.append
    assert box.net("allow", RUN, "--allow-tcp", f"{CDN4}:8443")[0] == 0
    status, lines = box.net("revoke", RUN, "--allow-tcp", f"{CDN4}:8443")
    assert status == 0 and ended == [{"nets": set(), "https": set(), "tcp": {(CDN4, 8443)}}], (lines, ended)
    assert not [line for line in lines if "stays open" in line], lines

    def refuse(gone):
        raise OSError(errno.EPERM, "Operation not permitted")
    box.network.end_flows = refuse
    assert box.net("allow", RUN, "--allow-tcp", f"{CDN4}:8443")[0] == 0
    status, lines = box.net("revoke", RUN, "--allow-tcp", f"{CDN4}:8443")
    assert status == 0 and not box.firewall(CDN4, 8443), "closed for new connections all the same"
    assert [line for line in lines if line.startswith("note: a connection open now to what was taken back stays open "
                                                      "until it ends") and "Operation not permitted" in line], lines


SETTINGS = {"host_ports": [], "api": {"https": [], "tcp": [], "loopback": [], "names": []}, "tor": False,
            "bypass": [], "machine_host": None}


def test_the_kill_switch_holds_over_a_release_and_gives_it_back_when_lifted(box):
    box.network.cut_settings = rt.cut_settings(SETTINGS)
    assert box.attempt(CDN4, 8443, "allow", "run")[0] == "pass"
    open_one = box.open(CDN4, 8443)
    assert box.talk(open_one) == b"echo:hello\n"
    assert box.net("cut", RUN, "remote")[0] == 0
    assert not box.proxy_allows(CDN4, 8443)
    deadline = time.monotonic() + 5
    while box.talk(open_one, b"x\n") and time.monotonic() < deadline:
        time.sleep(0.1)
    assert box.talk(open_one, b"x\n") == b"", "the cut ends the open connection"
    assert box.attempt(OTHER4, 8443) == ("refused", None), "nothing is asked while the cut holds"
    assert box.net("cut", RUN, "off")[0] == 0
    assert box.proxy_allows(CDN4, 8443) and box.firewall(CDN4, 8443)
    assert box.attempt(CDN4, 8443) == ("pass", None), "the release holds again once the cut is lifted"


def test_two_connections_to_one_destination_get_one_question_and_both_its_answer(box):
    seen = {q["id"] for q in box.questions()}
    thread = box.answer_next("allow", "run", seen)
    clients = [box.open(CDN4, 8443) for _ in range(4)]
    results = [None] * len(clients)

    def talk(index):
        results[index] = box.talk(clients[index])
    threads = [threading.Thread(target=talk, args=(i,)) for i in range(len(clients))]
    for each in threads:
        each.start()
    for each in threads + [thread]:
        each.join(15)
    assert results == [b"echo:hello\n"] * 4
    assert len([q for q in box.questions() if q["id"] not in seen]) == 1


def coarse_clock(monkeypatch):
    """Every file the supervisor writes gets the time of the file it replaces, as on a kernel whose file timestamps
    have a coarse clock (one tick: 4 ms at HZ 250; Linux before 6.13, the multigrain timestamps) when two writes come
    within one tick."""
    real = rt.write_new

    def write_new(path, text, mode, owner=None):
        try:
            before = os.stat(path)
        except FileNotFoundError:
            before = None
        real(path, text, mode, owner)
        if before is not None:
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    monkeypatch.setattr(rt, "write_new", write_new)


def test_the_proxy_reads_every_new_allow_list_also_within_one_tick_of_the_clock(box, monkeypatch):
    """Regression: the proxy re-read its allow-list only when its mtime changed. Two changes within one tick of a
    coarse clock left it with the older list: a destination allowed for the run was refused - its question answered,
    and every later try of it too, without a question (the supervisor had it as decided) - until something else
    changed the list."""
    coarse_clock(monkeypatch)
    assert box.attempt(CDN4, 8443, "allow", "run")[0] == "pass"
    result, question = box.attempt(OTHER4, 8443, "allow", "run")
    assert question is not None and result == "pass", "allowed for the run, and the proxy knows it"
    assert box.attempt(OTHER4, 8443) == ("pass", None)


# --- a lookup question (a name) -----------------------------------------------------------------------------------

@pytest.mark.parametrize("scope", ["once", "run"])
def test_a_name_allowed_is_pinned_for_the_run_with_its_https_open_in_every_layer(box, scope):
    """A lookup's "Allow once" is "for the run" (a name stays pinned for the run, as its button says); what it opens
    is HTTPS (TCP 443) of the addresses the host found, IPv4 and IPv6 - not another port, not UDP (QUIC)."""
    box.stub()
    seen = {q["id"] for q in box.questions()}
    thread = box.answer_next("allow", scope, seen, kind="dns")
    assert box.lookup("cdn.example.net") == (3, []), "refused now (NXDOMAIN): the question is filed"
    thread.join(10)
    question, lines = box.answered[-1]
    assert question["name"] == "cdn.example.net" and f"allow (run)" in lines[0], lines
    deadline = time.monotonic() + 5
    while not box.proxy_allows(CDN4, 443) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert sorted(box.pinned()["cdn.example.net"]) == sorted([CDN4, CDN6])
    for address in (CDN4, CDN6):
        assert box.firewall(address, 443) and box.proxy_allows(address, 443)
        assert not box.firewall(address, 80) and not box.firewall(address, 443, "udp")
        assert not box.proxy_allows(address, 80)
    assert {e["address"]: e["names"] for e in box.show()["https"]} == {CDN4: ["cdn.example.net"],
                                                                       CDN6: ["cdn.example.net"]}
    assert box.attempt(CDN4, 443) == ("pass", None) and box.attempt(CDN6, 443) == ("pass", None)
    result, asked = box.attempt(CDN4, 80)
    assert result == "refused" and asked["kind"] == "connect", "another port of the name asks again"
    # ... and says why: the name is released for HTTPS only (proposal 4, built 2026-11-27)
    assert asked["https_only"] == "cdn.example.net"
    assert "cdn.example.net is released for HTTPS (port 443) only: this port asks" in ap.describe(asked)
    assert "HTTPS (port 443)" in ap.describe({**question, "kind": "dns"})
    result, other = box.attempt(OTHER4, 80)
    assert result == "refused" and "https_only" not in other, "an address of no released name: nothing to say"
    decided = box.approvals("decided", RUN)[1]
    assert any("dns" in line and "cdn.example.net" in line and " run " in f" {line} " for line in decided), decided


NEXT4 = "93.184.216.35"  # the CDN's next address for the name: neither pinned nor released by anyone


@pytest.mark.parametrize("setting", ["verified", "ask"])
def test_another_address_of_the_same_name(tmp_path, monkeypatch, setting):
    """The cell "another address of the same name" (address_by_name, docs/design/address-by-name.md): a name allowed
    for the run, the CDN answering with another address later. verified (the default): a connection to it that names
    the name passes without a question once the name is proven there - here plain HTTP, proven by the host's resolver -,
    opened for that name alone (net show's by_name), and a connection there naming another host asks. ask: it asks, as
    before. A revoke of the name closes what passed by it."""
    box = Sandbox(tmp_path, monkeypatch, address_by_name=setting)
    try:
        box.stub()
        thread = box.answer_next("allow", "run", kind="dns")
        box.lookup("cdn.example.net")
        thread.join(10)
        deadline = time.monotonic() + 5
        while not box.proxy_allows(CDN4, 443) and time.monotonic() < deadline:
            time.sleep(0.05)
        # (the name is pinned after the firewall opened its addresses - network review 1 -: the allow file's names, which
        # the proxy asks the supervisor about, follow a moment later)
        while not (box.allow_list().get("names") or {}).get("pinned") and time.monotonic() < deadline:
            time.sleep(0.05)
        box.resolver = lambda name: [NEXT4] if name == "cdn.example.net" else []  # the CDN moved on
        result, asked = box.attempt(NEXT4, 443, host="cdn.example.net")
        if setting == "ask":
            assert result == "refused" and asked["kind"] == "connect", "ask: another address of the name asks"
            assert "by_name" not in box.allow_list()
            return
        assert (result, asked) == ("pass", None), "verified: passed by name, nobody asked"
        assert box.allow_list()["by_name"] == [[NEXT4, 443, ["cdn.example.net"]]]
        assert not box.proxy_allows(NEXT4, 443), "not released: only for that name"
        assert box.show()["by_name"] == [{"address": NEXT4, "port": 443, "names": ["cdn.example.net"]}]
        result, asked = box.attempt(NEXT4, 443, host="other.example.org")
        assert result == "refused" and asked["kind"] == "connect", "another name at that address asks"
        assert box.net("revoke", RUN, "--allow-host", "cdn.example.net")[0] == 0
        assert "by_name" not in box.allow_list() and box.show()["by_name"] == [], "the revoke closed it"
        result, _ = box.attempt(NEXT4, 443, host="cdn.example.net")
        assert result == "refused", "revoked: nothing passes by the name (the open question of that address waits)"
    finally:
        box.close()


def test_a_name_released_during_the_run_is_not_logged_as_refused_when_looked_up_again(box):
    """Regression: the DNS stub knew only the names pinned at the start. A name pinned by an answer during the run
    that reached the stub again (an AAAA query for a name with IPv4 only, a program with its own resolver) was logged
    as refused - "lookup of NAME: not in allowed hosts" in the Blocked list, with an Allow button - although it was
    released; and the stub answered nothing for it, as for a name never allowed."""
    box.resolver = lambda name: [CDN4]
    box.stub()
    thread = box.answer_next("allow", "run", kind="dns")
    box.lookup("cdn.example.net")
    thread.join(10)
    deadline = time.monotonic() + 5
    while "cdn.example.net" not in box.pinned() and time.monotonic() < deadline:
        time.sleep(0.05)
    before = box.denied_names().count("cdn.example.net")
    assert box.lookup("cdn.example.net", 28)[0] == 0, "no AAAA: no answer, but no refusal either (NOERROR)"
    assert box.lookup("cdn.example.net") == (0, [CDN4]), "the stub answers what /etc/hosts holds"
    assert box.denied_names().count("cdn.example.net") == before, "not logged as refused again"
    record = dict(box.record, log_dir=str(box.logs))
    entries = [e for e in ap.blocked_of_run(RUN, record) if "cdn.example.net" in str(e.get("what"))]
    assert len(entries) <= 1, entries  # the first lookup (before the answer) only


# --- sandbox-ai net allow / revoke ----------------------------------------------------------------------------------

def test_net_allow_host_pins_the_name_and_opens_https_of_its_addresses_only_until_revoked(box, monkeypatch):
    box.stub()
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (how to keep it: a note of what worked, debug mode - dead-end R06)
    status, lines = box.net("allow", RUN, "--allow-host", "cdn.example.net")
    assert status == 0, lines
    assert "allowed until the sandbox ends" in lines[-2] and "--keep" in lines[-1]
    assert sorted(box.pinned()["cdn.example.net"]) == sorted([CDN4, CDN6])
    assert box.lookup("cdn.example.net") == (0, [CDN4]) and box.lookup("cdn.example.net", 28) == (0, [CDN6])
    for address in (CDN4, CDN6):
        assert box.firewall(address, 443) and box.proxy_allows(address, 443)
        assert not box.firewall(address, 80) and not box.firewall(address, 443, "udp")
    assert box.attempt(CDN6, 443) == ("pass", None)
    open_one = box.open(CDN4, 8443)  # (another port: asked, not answered)
    open_one.close()
    status, lines = box.net("revoke", RUN, "--allow-host", "cdn.example.net")
    assert status == 0
    assert "cdn.example.net" not in box.pinned() and box.lookup("cdn.example.net")[0] == 3
    for address in (CDN4, CDN6):
        assert not box.firewall(address, 443) and not box.proxy_allows(address, 443)
    assert box.show()["https"] == []


def test_a_revoked_name_another_allowed_name_shares_an_address_with_keeps_that_address(box):
    """A CDN serves many names from one address: revoking one name leaves the address open for the other."""
    assert box.net("allow", RUN, "--allow-host", "a.example.net", "--allow-host", "b.example.net")[0] == 0
    assert box.net("revoke", RUN, "--allow-host", "a.example.net")[0] == 0
    assert "a.example.net" not in box.pinned() and "b.example.net" in box.pinned()
    assert box.firewall(CDN4, 443) and box.proxy_allows(CDN4, 443)


@pytest.mark.parametrize("target, address, port, other", [
    (f"{CDN4}:5432", CDN4, 5432, (CDN4, 5433)),
    (f"[{CDN6}]:5432", CDN6, 5432, (CDN4, 5432)),
])
def test_net_allow_tcp_opens_exactly_that_address_and_port(box, target, address, port, other):
    assert box.net("allow", RUN, "--allow-tcp", target)[0] == 0
    assert box.firewall(address, port) and box.proxy_allows(address, port)
    assert not box.firewall(address, port, "udp") and not box.firewall(*other) and not box.proxy_allows(*other)
    assert box.attempt(address, port) == ("pass", None)
    assert box.net("revoke", RUN, "--allow-tcp", target)[0] == 0
    assert not box.firewall(address, port) and not box.proxy_allows(address, port)


def test_net_allow_net_opens_every_port_and_protocol_of_the_network_as_its_help_says(box):
    assert box.net("allow", RUN, "--allow-net", "151.101.0.0/16")[0] == 0
    for proto, port in (("tcp", 22), ("tcp", 443), ("udp", 443), ("udp", 53)):
        assert box.firewall(OTHER4, port, proto), (proto, port)
    assert box.proxy_allows(OTHER4, 22) and not box.firewall(CDN4, 22)
    assert box.show()["all_ports"] == ["151.101.0.0/16"]
    assert box.attempt(OTHER4, 2222) == ("pass", None)
    assert box.net("revoke", RUN, "--allow-net", "151.101.0.0/16")[0] == 0
    assert not box.firewall(OTHER4, 22) and not box.proxy_allows(OTHER4, 22)


def test_net_allow_dns_opens_udp_53_of_the_nameservers_for_the_stub_alone(box):
    assert box.net("allow", RUN, "--nameserver", "9.9.9.9")[0] == 0
    assert box.network.nameservers() == ["9.9.9.9"]
    assert box.firewall("9.9.9.9", 53, "udp", mark=rt.DNS_STUB_MARK)
    assert not box.firewall("9.9.9.9", 53, "udp") and not box.firewall("9.9.9.9", 53, "tcp"), "not the agent's own"
    assert not box.proxy_allows("9.9.9.9", 53)
    assert box.show()["dns"] == ["9.9.9.9"]
    assert box.net("revoke", RUN, "--nameserver", "9.9.9.9")[0] == 0
    assert box.network.nameservers() == [] and not box.firewall("9.9.9.9", 53, "udp", mark=rt.DNS_STUB_MARK)


def test_net_allow_keep_writes_the_option_into_the_trusted_project_file(box):
    status, lines = box.net("allow", RUN, "--allow-host", "cdn.example.net", "--allow-tcp", f"{CDN4}:5432", "--keep")
    assert status == 0, lines
    project = json.loads((box.workspace / ".sandbox-ai.json").read_text())
    assert project["options"] == ["--allow-host", "cdn.example.net", "--allow-tcp", f"{CDN4}:5432"]
    assert any("kept in" in line for line in lines)
    assert box.firewall(CDN4, 443) and box.firewall(CDN4, 5432)


def test_net_allow_domain_opens_the_names_below_as_they_are_looked_up(box):
    (box.session / "config.json").write_text(json.dumps({"ask": True}))
    (box.session / "resolv.conf").write_text("nameserver 127.0.0.1\n")
    box.resolver = lambda name: [OTHER4] if name != "example.org" else [CDN4]
    assert box.net("allow", RUN, "--allow-domain", "example.org")[0] == 0
    assert box.pinned()["example.org"] == [CDN4] and box.firewall(CDN4, 443)
    box.stub(wildcards=lambda: set(rt.WILDCARDS))
    seen = {q["id"] for q in box.questions()}

    def answer():  # the host's watch: answers a lookup below the wildcard by itself (approvals.answer_wildcard)
        question = box.wait_question(seen, "dns", wait=60)
        if question:
            record = dict(box.record)
            ap.answer_wildcard(question, record, ap.under_wildcard(question, record),
                               answer_with=lambda *a, **k: ap.answer(*a, resolver=box.resolver, **k))
    # (the box's 2 s for an answer are for the tests that wait for none: on a stalled machine the host's answer
    # came later once, and the stub said SERVFAIL - this lookup waits as long as the host may take)
    box.broker.timeout = 60
    thread = threading.Thread(target=answer, daemon=True)
    thread.start()
    assert box.lookup("img.example.org", wait=60) == (0, [OTHER4]), "held, answered on the host, then resolved"
    thread.join(60)
    assert box.pinned()["img.example.org"] == [OTHER4] and box.firewall(OTHER4, 443) and box.proxy_allows(OTHER4, 443)
    assert box.lookup("img.example.org") == (0, [OTHER4])


def test_a_lookup_denied_for_the_run_is_not_asked_again_and_a_taken_back_name_is_closed(box):
    box.stub()
    thread = box.answer_next("deny", "run", kind="dns")
    box.lookup("ads.example.net")
    thread.join(10)
    seen = {q["id"] for q in box.questions()}
    assert box.lookup("ads.example.net")[0] == 3
    time.sleep(0.3)
    assert {q["id"] for q in box.questions()} == seen, "denied for the run: no new question"
    # An allowed name taken back with approvals deny: unpinned, its addresses closed.
    thread = box.answer_next("allow", "run", kind="dns")
    box.lookup("cdn.example.net")
    thread.join(10)
    question = box.answered[-1][0]
    deadline = time.monotonic() + 5
    while not box.proxy_allows(CDN4, 443) and time.monotonic() < deadline:
        time.sleep(0.05)
    status, lines = box.approvals("deny", question["id"], "--scope", "run")
    assert status == 0, lines
    assert "no longer pinned" in "\n".join(lines)
    assert "cdn.example.net" not in box.pinned() and not box.firewall(CDN4, 443) and not box.proxy_allows(CDN6, 443)
    assert box.lookup("cdn.example.net")[0] == 3


def start_args(workspace):
    """The options a later start of the project (or a resume of its session) is given, after its remembered
    approvals (agent_sandbox.apply_remembered_approvals, as every start applies them)."""
    launcher = net.launcher()
    a = launcher.parse_args(["codex", "--workspace", str(workspace)])
    a.policy = {}
    launcher.apply_remembered_approvals(a)
    return a


def test_allow_always_is_found_at_the_next_start_of_the_project(box):
    box.stub()
    thread = box.answer_next("allow", "always", kind="dns")
    box.lookup("cdn.example.net")
    thread.join(15)
    assert box.attempt(OTHER4, 8443, "allow", "always")[0] == "pass"
    assert ap.approved_for(box.workspace) == {"hosts": ["cdn.example.net"], "tcp": [f"{OTHER4}:8443"]}
    later = start_args(box.workspace)
    assert "cdn.example.net" in later.allow_host and f"{OTHER4}:8443" in later.allow_tcp
    assert later.remembered_hosts == ["cdn.example.net"], "looked up again at that start, its public addresses only"


def keep_module():
    spec = importlib.util.spec_from_file_location("sandbox_keep_holds", rt.Path(net.__file__).parent / "keep.py")
    keep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(keep)
    return keep


def released_for_the_run(tmp_path, monkeypatch, box):
    """A session's run that released a name and an address for the run, stopped: (keep, entry, the items kept)."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    box.stub()
    thread = box.answer_next("allow", "run", kind="dns")
    box.lookup("cdn.example.net")
    thread.join(10)
    assert box.attempt(OTHER4, 8443, "allow", "run")[0] == "pass"
    keep = keep_module()
    directory = keep.module("starts").module("sessions").session_dir("web")
    directory.mkdir(parents=True)
    entry = {"name": "web", "id": "web", "directory": str(directory), "run": RUN, "state": "running"}
    kept = keep.remember_for_resume(entry, box.record, keep.build(entry, box.record))
    return keep, entry, kept


def test_what_was_released_for_the_run_ends_with_the_run_and_the_resume_offers_it(tmp_path, monkeypatch, box):
    """A stopped session that is resumed (or restarted) is a new run with a new supervisor: what the last run allowed
    "for the run" is not there by itself. Since 2026-11-27 its resume offers it in one question (proposal 3): kept
    with the session at the stop (never in the project file), released again for this run alone on a yes - as start
    options of that run, never saved into the session's options."""
    keep, entry, kept = released_for_the_run(tmp_path, monkeypatch, box)
    assert {(i["id"], i["source"], i["scope"]) for i in kept} == {
        ("host:cdn.example.net", "approval", "run"), (f"address:{OTHER4}:8443", "approval", "run")}
    stored = json.loads((rt.Path(entry["directory"]) / keep.RELEASED).read_text())
    assert stored["run"] == RUN and {i["kind"] for i in stored["items"]} <= set(keep.RELEASED_KINDS)
    later = start_args(box.workspace)
    assert "cdn.example.net" not in later.allow_host and f"{OTHER4}:8443" not in later.allow_tcp, "not the project's"
    data = {"name": "web", "agent": "codex", "workspace": str(box.workspace), "options": []}
    lines, asked = [], []
    tokens = keep.again_at_resume("web", data, "web", out=lines.append, tty=True,
                                  read=lambda text: asked.append(text) or "")
    assert asked == ["Release these again for this run? [Y/n/choose] "], "one question, Enter is yes"
    assert sorted(zip(tokens[0::2], tokens[1::2])) == [("--allow-host", "cdn.example.net"),
                                                       ("--allow-tcp", f"{OTHER4}:8443")]
    assert any("host cdn.example.net (approved for the run)" in line for line in lines), lines
    assert any(line.startswith("web: released again for this run: ") for line in lines)
    launcher = net.launcher()
    a = launcher.parse_args(["codex", "--workspace", str(box.workspace), *tokens])
    assert "cdn.example.net" in a.allow_host and f"{OTHER4}:8443" in a.allow_tcp, "the next run starts with them"
    assert data["options"] == [], "never saved into the session's options"
    assert keep.read_released("web"), "kept for the resume after it too, until answered no or saved"
    # The next run's supervisor without them: the same connection asks again (what a no gives).
    box.close()
    (tmp_path / "next").mkdir()
    again = Sandbox(tmp_path / "next", monkeypatch)
    try:
        result, question = again.attempt(OTHER4, 8443)
        assert result == "refused" and question is not None, "asked again in the next run"
    finally:
        again.close()


def test_the_resume_question_choose_no_and_no_terminal(tmp_path, monkeypatch, box):
    keep, entry, _ = released_for_the_run(tmp_path, monkeypatch, box)
    data = {"name": "web", "agent": "codex", "workspace": str(box.workspace), "options": []}
    lines = []
    # No terminal: nothing released again, a line names the option that does it; they stay kept.
    assert keep.again_at_resume("web", data, "web", out=lines.append, tty=False) == []
    assert "sandbox-ai resume web --again releases them for this run" in lines[-1] and keep.read_released("web")
    # choose: one by one, the others forgotten.
    replies = iter(["choose", "y", "n"])
    tokens = keep.again_at_resume("web", data, "web", out=lines.append, tty=True, read=lambda text: next(replies))
    assert len(tokens) == 2 and len(keep.read_released("web")) == 1
    # --again-only an id that is not there: refused, nothing released.
    with pytest.raises(ValueError, match="not among what its last run released"):
        keep.again_at_resume("web", data, "web", choice=["host:other.example"], out=lines.append)
    # no: none, and forgotten (the file goes).
    assert keep.again_at_resume("web", data, "web", out=lines.append, tty=True, read=lambda text: "n") == []
    assert keep.read_released("web") == [] and not (rt.Path(entry["directory"]) / keep.RELEASED).exists()


def test_the_resume_offers_nothing_a_mode_or_the_policy_refuses_at_a_start(tmp_path, monkeypatch, box):
    keep, entry, _ = released_for_the_run(tmp_path, monkeypatch, box)
    data = {"name": "web", "agent": "codex", "workspace": str(box.workspace), "options": []}
    launcher = net.launcher()
    for mode in ("high", "paranoid"):
        offered = keep.offered_again("web", data, mode)
        refused = {i["id"] for i in offered if not i["offered"]}
        expected = {i["id"] for i in offered if launcher.MODES.refusal(launcher, "codex", i["option"], mode)}
        # (high and paranoid refuse --allow-host and --allow-tcp at a start: nothing is offered again there, each
        # item is listed with why - a resume with them would not start)
        assert refused == expected == {i["id"] for i in offered}, mode
        assert all(f"the security mode {mode} refuses it at a start" == i["why"] for i in offered if not i["offered"])
    monkeypatch.setattr(keep.launcher(), "load_policy", lambda: {"forbid": ["--allow-tcp"]})
    offered = {i["id"]: i for i in keep.offered_again("web", data)}
    assert not offered[f"address:{OTHER4}:8443"]["offered"] and offered["host:cdn.example.net"]["offered"]
    lines = []
    assert keep.again_at_resume("web", data, "web", choice=True, out=lines.append) == ["--allow-host",
                                                                                       "cdn.example.net"]
    assert any("not released again" in line and "forbidden by the administrator's policy" in line for line in lines)


def test_what_is_saved_or_was_given_once_is_not_offered_at_the_resume(tmp_path, monkeypatch, box):
    keep, entry, _ = released_for_the_run(tmp_path, monkeypatch, box)
    data = {"name": "web", "agent": "codex", "workspace": str(box.workspace), "options": ["--allow-host",
                                                                                          "cdn.example.net"]}
    assert [i["id"] for i in keep.offered_again("web", data)] == [f"address:{OTHER4}:8443"], "in its options now"
    assert keep.released_item({"kind": "address", "value": "192.0.2.1:443", "option": ["--allow-tcp", "192.0.2.1:443"],
                               "source": "approval", "scope": "once"}) is None, "once: only that connection"
    assert keep.released_item({"kind": "device", "value": "usb", "option": ["--device", "usb"],
                               "source": "devices add", "scope": None}) is None, "never a device, login or secret"
    assert keep.released_item({"kind": "host", "value": "x.org", "option": ["--allow-host", "x.org\n--y"],
                               "source": "net allow"}) is None, "a value is checked again when it is read back"


def test_the_proxy_reads_a_new_taint_also_within_one_tick_of_the_clock(tmp_path, monkeypatch):
    """The same for the run's taint, which the proxy reads from the supervisor's mirror: untainted (sandbox-ai net
    untaint) and tainted again within one tick left the proxy untainted - the rules for tainted runs did not hold."""
    coarse_clock(monkeypatch)
    mirror = tmp_path / "taint.json"
    taint = rt.Taint(mirror=mirror)
    taint.mark({"what": "first.example"})
    server = rt.ProxyServer.__new__(rt.ProxyServer)
    server.taint_file, server.taint_mtime, server.taint_state, server.local_taint = mirror, None, {"tainted": False}, None
    assert server.taint()["tainted"] is True
    taint.reset()
    assert server.taint() is None
    taint.mark({"what": "news.example"})
    assert server.taint() is not None and server.taint()["source"]["what"] == "news.example"


def test_a_late_allow_once_counts_for_the_next_try_only(box):
    """The app answers a question the supervisor already timed out: "Allow once" is kept for the request's next try
    (that one passes, unasked), and the try after it asks again."""
    result, question = box.attempt(CDN4, 8443)
    assert result == "refused" and question is not None
    ap.answer(question["id"], "allow", "once", runs={RUN: box.record}, out=lambda line: None, wait=3.0)
    deadline = time.monotonic() + 5
    while not box.broker.granted and time.monotonic() < deadline:
        time.sleep(0.05)
    assert box.attempt(CDN4, 8443) == ("pass", None)
    result, again = box.attempt(CDN4, 8443)
    assert result == "refused" and again is not None and again["id"] != question["id"]


def test_a_restart_of_a_running_session_is_offered_what_its_run_released_so_far(tmp_path, monkeypatch, box):
    """User 2026-12-01 ("new network approvals get lost on a restart? always ask whether the old approvals should be
    taken over"): the app asks BEFORE it restarts a running session (its restart runs without a terminal), so
    `keep NAME --last-run` of a running session lists what its restart would offer - the kept ones and what its run
    released for the run so far - and writes nothing: only the restart itself keeps them."""
    keep, entry, kept = released_for_the_run(tmp_path, monkeypatch, box)
    (rt.Path(entry["directory"]) / keep.RELEASED).unlink()
    carried = keep.carried_over(entry, box.record, keep.build(entry, box.record))
    assert {i["id"] for i in carried} == {i["id"] for i in kept} == {"host:cdn.example.net", f"address:{OTHER4}:8443"}
    assert not (rt.Path(entry["directory"]) / keep.RELEASED).exists(), "listed only: nothing written before it asks"
    data = {"name": "web", "agent": "codex", "workspace": str(box.workspace), "options": []}
    found = keep.last_run("web", data, items=carried)
    assert found["setting"] == "ask" and [(i["id"], i["offered"]) for i in found["items"]] == [
        (i["id"], True) for i in carried]
    # what the stopped one offers is what the file keeps: the running one's list is not that file
    assert keep.last_run("web", data)["items"] == []
    # saved into its options meanwhile: not offered (as for the stopped one)
    saved = {**data, "options": ["--allow-host", "cdn.example.net"]}
    assert [i["id"] for i in keep.last_run("web", saved, items=carried)["items"]] == [f"address:{OTHER4}:8443"]


def test_a_session_whose_agent_ended_by_itself_keeps_what_its_run_released(tmp_path, monkeypatch, box):
    """The launcher's end of a session (its terminal is tmux's: no question there, and no terminal either) kept
    nothing - its next resume offered nothing."""
    keep, entry, _ = released_for_the_run(tmp_path, monkeypatch, box)
    (rt.Path(entry["directory"]) / keep.RELEASED).unlink()
    run_directory = tmp_path / "run-directory"
    run_directory.mkdir()
    (run_directory / "run.json").write_text(json.dumps({"run": RUN}))
    monkeypatch.setattr(keep, "target", lambda name: (entry, box.record) if name == RUN else pytest.fail(name))
    kept = keep.remember_at_end(run_directory)
    assert {i["id"] for i in kept} == {"host:cdn.example.net", f"address:{OTHER4}:8443"}
    assert {i["id"] for i in keep.read_released("web")} == {i["id"] for i in kept}
    assert keep.remember_at_end(tmp_path / "gone") == [], "never raises"
