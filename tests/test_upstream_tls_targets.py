"""ARTEX review round 2 (2026-12-19): a pentester reaches the targets they named - old appliances with legacy TLS, self-signed
certificates, targets known by their address only - through the connection proxy, and nothing else. Real TLS on both sides,
the proxy in between (test_upstream_certificates' harness)."""
import socket
import ssl
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_upstream_certificates import facts, make_proxy, untrusted_server, world  # noqa: E402,F401
from test_proxy import rt  # noqa: E402

pytestmark = pytest.mark.skipif(not __import__("shutil").which("openssl"), reason="needs openssl")


def sni_less(port):
    """One HTTPS request through the proxy from a client that sends no server name (a target named by its address):
    (the answer, the certificate it was shown)."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    with socket.create_connection(("127.0.0.1", port), timeout=15) as raw, \
            context.wrap_socket(raw, server_hostname=None) as tls:
        shown = tls.getpeercert(True)
        tls.sendall(b"GET /hi HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        data = b""
        while chunk := tls.recv(65536):
            data += chunk
    return data, shown


# --- --no-inspect ADDRESS: a client that sends no server name passes unopened (finding 2) ------------------------------

@pytest.mark.parametrize("listed", ["127.0.0.1", "::ffff:127.0.0.1", "[::ffff:7f00:1]"])
def test_no_inspect_by_address_for_a_client_without_sni(world, listed):
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port, {"no_inspect": [listed]})
    try:
        answer, shown = sni_less(proxy.port)
        assert answer.startswith(b"HTTP/1.1 200")
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "tls-passthrough")
                      if r.get("event") == "tls-passthrough")
        assert record["destination"].startswith("127.0.0.1:")
        # the server's own certificate reached the client: nothing opened it
        assert facts(shown)["sha256"] == facts(ssl.PEM_cert_to_DER_cert(world["server_certificate"].read_text()))["sha256"]
    finally:
        proxy.close()


def test_no_inspect_by_address_holds_only_without_sni_and_only_for_that_address(world):
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port, {"no_inspect": ["127.0.0.2"]})
    try:
        answer, _ = sni_less(proxy.port)  # (another address: opened, mirrored as any untrusted certificate)
        assert answer.startswith(b"HTTP/1.1 200")
        events = [r.get("event") for r in proxy.records(until=lambda r: r.get("event") == "http")]
        assert "tls-passthrough" not in events and "http" in events
    finally:
        proxy.close()


# --- legacy TLS targets: TLS 1.0, old ciphers, short keys (finding 2, and the 1024-bit suspicion) ----------------------

from test_upstream_certificates import Handler, failed_record, get, serve  # noqa: E402


def legacy_context(certificate, key):
    """A server context as an old appliance has it: TLS 1.0 only, every cipher (SECLEVEL 0)."""
    import warnings
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.set_ciphers("ALL:@SECLEVEL=0")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1
    context.load_cert_chain(str(certificate), str(key))
    return context


@pytest.fixture
def tls10(world):
    """Skip where this OpenSSL cannot speak TLS 1.0 at all (built without it): the test needs a TLS 1.0 server."""
    certificate, key = world["authority"].certificate("probe.test", ("probe.test",))
    server = serve(Handler, legacy_context(certificate, key))
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.check_hostname, client.verify_mode = False, ssl.CERT_NONE
    client.set_ciphers("ALL:@SECLEVEL=0")
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        client.minimum_version = ssl.TLSVersion.TLSv1
    try:
        with socket.create_connection(server.server_address, timeout=5) as raw, client.wrap_socket(raw) as tls:
            assert tls.version() == "TLSv1"
    except (ssl.SSLError, OSError, AssertionError) as exc:
        pytest.skip(f"this OpenSSL speaks no TLS 1.0: {exc}")
    return world


def http_record(proxy, count=1):
    """The last "http" record, once there are COUNT of them (the proxies of one test share their log)."""
    found = [r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http"]
    for _ in range(25):
        if len(found) >= count:
            break
        found = [r for r in proxy.records(wait=0.2) if r.get("event") == "http"]
    return found[-1]


def test_a_tls10_target_with_a_self_signed_certificate_is_mirrored_for_curl_k(tls10):
    world = tls10
    certificate, key = world["authority"].certificate("example.test", ("example.test",))
    proxy = make_proxy(world, serve(Handler, legacy_context(certificate, key)).server_address[1])
    try:
        answer, _ = get(proxy.port, None, verify=False)
        assert answer.startswith(b"HTTP/1.1 200")
        record = http_record(proxy)
        assert record["upstream_certificate"]["mirrored"] is True and record["upstream_certificate"]["why"] == "self-signed"
        # what the program cannot see (it talks to the proxy): the target's own TLS, in the log
        assert record["upstream_tls"]["version"] == "TLSv1" and "TLSv1 protocol" in record["upstream_tls"]["weak"]
    finally:
        proxy.close()


def test_a_tls10_target_whose_ca_was_given_is_verified(tls10):
    world = tls10
    ca = world["authority"].private_ca()
    certificate, key = world["authority"].certificate("example.test", ("example.test",), signed_by_ca=True)
    proxy = make_proxy(world, serve(Handler, legacy_context(certificate, key)).server_address[1],
                       {"upstream_ca": {"example.test": ca.read_text()}})
    try:
        answer, _ = get(proxy.port, world["ca"])  # no -k: the session CA's certificate, the target verified
        assert answer.startswith(b"HTTP/1.1 200")
        record = http_record(proxy)
        assert "upstream_certificate" not in record
        assert record["upstream_tls"]["version"] == "TLSv1" and "TLSv1 protocol" in record["upstream_tls"]["weak"]
        assert not [r for r in proxy.records() if r.get("event") == "tls-upstream-failed"]
    finally:
        proxy.close()


def test_the_model_provider_is_never_reached_with_legacy_tls(tls10):
    world = tls10
    ca = world["authority"].private_ca()
    certificate, key = world["authority"].certificate("example.test", ("example.test",), signed_by_ca=True)
    proxy = make_proxy(world, serve(Handler, legacy_context(certificate, key)).server_address[1],
                       {"upstream_ca": {"example.test": ca.read_text()}, "providers": ["example.test"]})
    try:
        with pytest.raises((ssl.SSLError, OSError)):
            get(proxy.port, None, verify=False)
        record = failed_record(proxy)
        assert record["failure"] == "tls" and "mirrored" not in record
        assert "protocol or cipher" in record["hint"] and "certificate" not in record["hint"]
        assert not [r for r in proxy.records() if r.get("event") == "http"]
    finally:
        proxy.close()


def test_a_server_that_speaks_no_tls_says_protocol_not_certificate(world):
    """Junk instead of a ServerHello: the hint names the protocol, the proxy tried once more with the legacy settings."""
    import threading
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    seen = []

    def answer():
        while True:
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            seen.append(1)
            with contextlib.suppress(OSError):
                connection.recv(4096)
                connection.sendall(b"SSH-2.0-not-tls\r\n" * 4)
                connection.close()
    import contextlib
    threading.Thread(target=answer, daemon=True).start()
    proxy = make_proxy(world, listener.getsockname()[1])
    try:
        with pytest.raises((ssl.SSLError, OSError)):
            get(proxy.port, None, verify=False)
        record = failed_record(proxy)
        assert record["failure"] == "tls" and "protocol or cipher" in record["hint"]
        assert "--no-inspect example.test" in record["hint"] and "not trusted" not in record["hint"]
        assert len(seen) == 2  # the modern handshake, then the legacy one
    finally:
        proxy.close()
        listener.close()


def rsa_1024(world):
    """A self-signed certificate for example.test with a 1024-bit RSA key (an old appliance's)."""
    directory = world["authority"].directory
    world["authority"].run("req", "-x509", "-newkey", "rsa:1024", "-nodes", "-keyout", "short.key", "-out", "short.pem",
                           "-days", "30", "-subj", "/CN=example.test", "-addext", "subjectAltName=DNS:example.test")
    return directory / "short.pem", directory / "short.key"


def test_a_1024_bit_rsa_target_is_reached_mirrored_and_verified_where_its_ca_was_given(world):
    certificate, key = rsa_1024(world)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.set_ciphers("DEFAULT:@SECLEVEL=0")
    context.load_cert_chain(str(certificate), str(key))
    port = serve(Handler, context).server_address[1]
    proxy = make_proxy(world, port)
    try:  # curl -k: mirrored
        answer, _ = get(proxy.port, None, verify=False)
        assert answer.startswith(b"HTTP/1.1 200") and http_record(proxy)["upstream_certificate"]["mirrored"] is True
    finally:
        proxy.close()
    proxy = make_proxy(world, port, {"upstream_ca": {"example.test": certificate.read_text()}})
    try:  # its certificate given: verified, the short key said in the log
        answer, _ = get(proxy.port, world["ca"])
        assert answer.startswith(b"HTTP/1.1 200")
        record = http_record(proxy, 2)
        assert "upstream_certificate" not in record and any("1024" in weak for weak in record["upstream_tls"]["weak"])
    finally:
        proxy.close()


def test_the_legacy_contexts_take_tls10_and_legacy_renegotiation(world):
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port)
    try:
        for context in (proxy.server.unverified_context(), proxy.server.legacy_context("example.test")):
            assert context.minimum_version in (ssl.TLSVersion.TLSv1, ssl.TLSVersion.MINIMUM_SUPPORTED)
            assert context.options & rt.OP_LEGACY_SERVER_CONNECT
            assert any(cipher["protocol"] == "TLSv1" or "SHA" == cipher["name"][-3:] for cipher in context.get_ciphers())
        assert proxy.server.legacy_context("example.test").verify_mode == ssl.CERT_REQUIRED
        assert proxy.server.legacy_context("example.test").check_hostname is True
    finally:
        proxy.close()


@pytest.mark.parametrize("kind", ["legacy", "self-signed"])
def test_the_program_sees_the_end_of_the_answer_without_the_garbage_collector(tls10, kind):
    """No reference cycle keeps the program's socket open after the answer (an exception's traceback holding the frame
    that holds it): with the garbage collector off, curl -k still sees the connection end at once."""
    import gc
    world = tls10
    if kind == "legacy":
        certificate, key = world["authority"].certificate("example.test", ("example.test",))
        port = serve(Handler, legacy_context(certificate, key)).server_address[1]
    else:
        port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port)
    gc.collect()
    gc.disable()
    try:
        assert get(proxy.port, None, verify=False)[0].startswith(b"HTTP/1.1 200")
    finally:
        gc.enable()
        proxy.close()


def test_a_legacy_target_is_remembered_the_next_connection_takes_one_handshake(tls10):
    """The modern handshake fails on an old appliance every time: once known, its next connections go straight to the
    legacy settings (and resume their session) - a scan's thousand connections are not two handshakes each."""
    world = tls10
    ca = world["authority"].private_ca()
    certificate, key = world["authority"].certificate("example.test", ("example.test",), signed_by_ca=True)
    import test_proxy
    import threading
    accepted = []
    plain = test_proxy.Server(("127.0.0.1", 0), Handler)
    plain.socket = legacy_context(certificate, key).wrap_socket(plain.socket, server_side=True)
    original = plain.get_request

    def get_request():  # (each connection the server accepts: its TLS handshake)
        accepted.append(1)
        return original()
    plain.get_request = get_request
    threading.Thread(target=plain.serve_forever, daemon=True).start()
    proxy = make_proxy(world, plain.server_address[1], {"upstream_ca": {"example.test": ca.read_text()}})
    try:
        for _ in range(3):
            assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert all(record["upstream_tls"].get("legacy") is True for record in proxy.records()
                   if record.get("event") == "http")
        # the first connection: a modern handshake and a legacy one; each one after: one (none where kept idle)
        assert len(accepted) <= 4, accepted
    finally:
        proxy.close()
        plain.shutdown()
        plain.server_close()
