"""A connection the human allowed ONCE is that connection, for the name its question showed: a later request on it whose
Host names another site (one address serves many sites, a front end routes by the Host) is asked about as a new name -
as on an address allowed for the run - and refused when not allowed (review R4 of 0.2.85, P1: it was served without a
question, the address of a "once" answer being in no list name_gate looked at). And a server name with a trailing dot
(the absolute form of the name) reaches its server once allowed: the dot is no part of the name the certificate proves
(R4, P2: "Hostname mismatch" upstream).

The real parts as in tests/test_allow_always_name.py (real ProxyServer with real TLS, ApprovalBroker, NameRelease,
RuntimeNetwork behind the real control server, approvals.answer), the upstream one CDN address that shows the
certificate of whatever server name it is asked for."""
import json
import socket
import ssl

import pytest

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)
import test_allow_always_name as aa
from test_allow_always_name import world  # noqa: F401  (fixture)
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)
from test_stranger_name_not_carried import Human, one_cdn_address, rows, served

NAME, OTHER, FIRST = aa.NAME, aa.OTHER, aa.FIRST


def requests(hosts):
    """One keep-alive request per Host in HOSTS, the last one closing the connection."""
    return b"".join(f"GET /{i} HTTP/1.1\r\nHost: {host}\r\n{'Connection: close' if i == len(hosts) - 1 else ''}"
                    f"\r\n\r\n".encode() for i, host in enumerate(hosts))


def tls_requests(run, pki, sni, hosts, check_hostname=True):  # noqa: F811
    """One TLS connection to FIRST:443 with the server name SNI, one request per Host in HOSTS: what came back. The
    proxy's certificate is verified against the session CA (and, with CHECK_HOSTNAME, for SNI)."""
    run.dest[0], run.dest[1] = FIRST, 443
    context = ssl.create_default_context(cafile=str(pki["ca"]))
    context.check_hostname = check_hostname
    data = b""
    try:
        with socket.create_connection(("127.0.0.1", run.port), timeout=15) as raw, \
                context.wrap_socket(raw, server_hostname=sni) as tls:
            tls.sendall(requests(hosts))
            while True:
                chunk = tls.recv(65536)
                if not chunk:
                    break
                data += chunk
    except (OSError, ValueError):
        pass
    return data


def plain_requests(run, hosts):
    """One plain HTTP connection to FIRST:80, one request per Host in HOSTS: what came back."""
    run.dest[0], run.dest[1] = FIRST, 80
    port = tb.serve()
    run.server.connect = lambda target, timeout=30: socket.create_connection(("127.0.0.1", port), timeout=timeout)
    return tb.plain(run.port, requests(hosts))


def answered_hosts(data):
    """The Host headers the upstream answered (its JSON bodies), in order."""
    found = []
    for part in data.split(b"HTTP/1.1 200")[1:]:
        start = part.find(b"{")
        end = part.find(b"}", start)
        if start >= 0 and end > start:
            found.append(json.loads(part[start:end + 1])["host"])
    return found


def connect_once_for(name, other=("deny", "once")):
    """The human: NAME's connection question allowed once; a name question answered OTHER."""
    return lambda q: ("allow", "once") if q["kind"] == "connect" and q.get("host") == name else \
        other if q["kind"] == "name" else ("deny", "once")


@pytest.mark.parametrize("way", ["tls", "http"])
def test_a_once_connection_is_asked_about_another_host_in_a_later_request_and_refused_when_denied(world, pki, way):  # noqa: F811
    """NAME's connection allowed once; its second request names OTHER in its Host: OTHER is asked about as a new name
    (kind name), denied, refused (403) - never served."""
    run = world(resolved=[FIRST])
    if way == "tls":
        one_cdn_address(run, pki)
    Human(run, connect_once_for(NAME))
    data = tls_requests(run, pki, NAME, [NAME, OTHER]) if way == "tls" else plain_requests(run, [NAME, OTHER])
    assert answered_hosts(data) == [NAME], data[-400:]
    assert b"HTTP/1.1 403" in data and OTHER.encode() in data.split(b"HTTP/1.1 403", 1)[1]
    assert OTHER not in served(run)
    assert [(kind, name) for kind, name, _ in rows(run)] == [("connect", NAME), ("name", OTHER)], rows(run)


@pytest.mark.parametrize("way", ["tls", "http"])
def test_a_once_connection_serves_another_host_the_human_allowed_in_its_name_question(world, pki, way):  # noqa: F811
    """The same, the name question answered "once": that request is served - the human saw OTHER and allowed it."""
    run = world(resolved=[FIRST])
    if way == "tls":
        one_cdn_address(run, pki)
    Human(run, connect_once_for(NAME, other=("allow", "once")))
    data = tls_requests(run, pki, NAME, [NAME, OTHER]) if way == "tls" else plain_requests(run, [NAME, OTHER])
    assert answered_hosts(data) == [NAME, OTHER], data[-400:]
    assert [(kind, name) for kind, name, _ in rows(run)] == [("connect", NAME), ("name", OTHER)], rows(run)


@pytest.mark.parametrize("way", ["tls", "http"])
def test_a_once_connection_keeps_serving_the_name_its_question_showed_without_another_question(world, pki, way):  # noqa: F811
    run = world(resolved=[FIRST])
    if way == "tls":
        one_cdn_address(run, pki)
    Human(run, connect_once_for(NAME))
    data = tls_requests(run, pki, NAME, [NAME, NAME.upper(), NAME]) if way == "tls" else \
        plain_requests(run, [NAME, NAME, f"{NAME}:80"])
    assert len(answered_hosts(data)) == 3, data[-400:]
    assert [(kind, name) for kind, name, _ in rows(run)] == [("connect", NAME)], rows(run)


def test_a_once_connection_without_a_server_name_is_asked_about_the_host_its_request_names(world, pki):  # noqa: F811
    """A TLS connection without a server name (its question shows none), allowed once: the Host of its request is a
    name nobody was shown - never served unasked."""
    run = world(resolved=[FIRST])
    one_cdn_address(run, pki)
    Human(run, lambda q: ("allow", "once") if q["kind"] == "connect" and not q.get("host") else ("deny", "once"))
    run.dest[0], run.dest[1] = FIRST, 443
    context = ssl.create_default_context(cafile=str(pki["ca"]))
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    data = b""
    try:
        with socket.create_connection(("127.0.0.1", run.port), timeout=15) as raw, context.wrap_socket(raw) as tls:
            tls.sendall(f"GET / HTTP/1.1\r\nHost: {OTHER}\r\nConnection: close\r\n\r\n".encode())
            while True:
                chunk = tls.recv(65536)
                if not chunk:
                    break
                data += chunk
    except (OSError, ValueError):
        pass
    assert OTHER not in answered_hosts(data) and OTHER not in served(run)


# --- P2: the absolute form of a server name ---------------------------------------------------------------------------

@pytest.mark.parametrize("scope", ["once", "run"])
def test_a_server_name_with_a_trailing_dot_reaches_its_server_once_allowed(world, pki, scope):  # noqa: F811
    """SNI "NAME." (the absolute form) allowed: the upstream is reached for NAME, whose certificate proves it - no
    "Hostname mismatch" for a dot; another name at the address is still asked about. (The client checks the session
    CA's certificate, made for NAME, without matching "NAME." against it: OpenSSL's check of a client that sends the dot
    fails for every server's certificate alike.)"""
    run = world(resolved=[FIRST])
    one_cdn_address(run, pki)
    Human(run, lambda q: ("allow", scope) if (q.get("host") or q.get("name") or "").rstrip(".") == NAME
          else ("deny", "once"))
    data = tls_requests(run, pki, f"{NAME}.", [f"{NAME}."], check_hostname=False)
    assert data.startswith(b"HTTP/1.1 200"), data[:400]
    assert answered_hosts(data) == [f"{NAME}."]
    record = [r for r in tb.complete_records(run.log.read_text()) if r.get("event") == "http"][-1]
    assert record["host"] == f"{NAME}."
    if scope == "run":
        assert run.connect(FIRST, name=NAME)
        again = tls_requests(run, pki, f"{NAME}.", [f"{NAME}."], check_hostname=False)
        assert answered_hosts(again) == [f"{NAME}."], again[:400]
        assert not run.connect(FIRST, name=OTHER)
        assert [kind for kind, *_ in rows(run)] == ["connect", "name"], rows(run)
    else:  # (once: that connection alone - the next one with the name is asked again)
        assert answered_hosts(tls_requests(run, pki, f"{NAME}.", [f"{NAME}."], check_hostname=False)) == [f"{NAME}."]
        assert [kind for kind, *_ in rows(run)] == ["connect", "connect"], rows(run)


def test_the_name_question_on_a_once_connection_offers_no_answer_for_the_run(world, pki):  # noqa: F811
    """Review 2026-12-21 r2 L4: its address is in no list - "for this run" held once. The question says so
    ("once_connection") and is allowed once at most (approvals.widest_answer, choices)."""
    run = world(resolved=[FIRST])
    Human(run, connect_once_for(NAME))
    plain_requests(run, [NAME, OTHER])
    named = [q for q in run.questions() if q["kind"] == "name"]
    assert named and named[0].get("once_connection") is True, named
    assert aa.ap.widest_answer(named[0], {"mode": {}}) == "once"
