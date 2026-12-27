"""A server whose certificate the system does not trust (user 2026-12-12: `curl -k https://lab.example.test/hi` in a
sandbox gave "Connection reset by peer" while it worked on the host): the proxy no longer resets the program. It
completes the program's handshake with a certificate of a SECOND per-run CA that nothing trusts, carrying the server's own
names (the program sees the ordinary "certificate verify failed"; `curl -k` works and is inspected as any request), and it
says in the log why the server's certificate failed and how the human lifts it - untrusted-certs@HOST=allow (a certificate
of the session CA: no -k needed), --upstream-ca HOST=FILE (verified against that CA), --no-inspect (unopened) - at the
start and while the run goes on. Real TLS on both sides: servers that present a self-signed, an expired, a wrong-name and a
private-CA certificate, the proxy in between."""
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_proxy import Handler, Proxy, rt, serve  # noqa: E402,F401 - the proxy's test harness

pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")

CONFIG = """[ca]
default_ca = c
[c]
dir = .
database = index.txt
new_certs_dir = .
serial = serial
default_md = sha256
policy = p
unique_subject = no
copy_extensions = copy
[p]
commonName = supplied
[req]
distinguished_name = dn
prompt = no
[dn]
CN = x
"""


class Authority:
    """Certificates made with the openssl tool: self-signed ones, ones of a private CA, with the dates asked for."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        (self.directory / "index.txt").write_text("")
        (self.directory / "serial").write_text("01\n")
        (self.directory / "ca.cnf").write_text(CONFIG)
        self.count = 0

    def run(self, *args):
        subprocess.run(["openssl", *args], cwd=self.directory, check=True, capture_output=True)

    def private_ca(self, name="Private Test CA"):
        self.run("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", "ca.key",
                 "-out", "ca.pem", "-days", "30", "-subj", f"/CN={name}", "-addext", "basicConstraints=critical,CA:TRUE",
                 "-addext", "keyUsage=critical,keyCertSign")
        return self.directory / "ca.pem"

    def certificate(self, common_name, names, signed_by_ca=False, dates=None):
        """(certificate, key) paths: a self-signed one or one of the private CA; DATES: (start, end) as openssl ca takes."""
        self.count += 1
        stem = f"leaf{self.count}"
        self.run("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", f"{stem}.key",
                 "-out", f"{stem}.csr", "-subj", f"/CN={common_name}", "-addext",
                 "subjectAltName=" + ",".join(f"DNS:{name}" for name in names), "-config", "ca.cnf")
        sign = ["ca", "-batch", "-config", "ca.cnf", "-in", f"{stem}.csr", "-out", f"{stem}.pem", "-notext"]
        sign += ["-startdate", dates[0], "-enddate", dates[1]] if dates else ["-days", "30"]
        sign += ["-cert", "ca.pem", "-keyfile", "ca.key"] if signed_by_ca else ["-selfsign", "-keyfile", f"{stem}.key"]
        self.run(*sign)
        return self.directory / f"{stem}.pem", self.directory / f"{stem}.key"


def server_context(certificate, key):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(certificate), str(key))
    return context


@pytest.fixture
def world(tmp_path):
    """The proxy's own CAs (the session CA), and the system-like upstream context: the system's CAs only - none of the
    test certificates is in them."""
    session = tmp_path / "session-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    authority = Authority(tmp_path / "pki")
    return {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "upstream": ssl.create_default_context(),
            "authority": authority, "tmp": tmp_path}


def untrusted_server(world, kind, names=("example.test",)):
    """A server (its port) that presents the certificate KIND: self-signed, expired, wrong-name, private-ca."""
    authority = world["authority"]
    if kind in ("private-ca", "expired", "wrong-name"):
        ca = authority.private_ca()
    if kind in ("expired", "wrong-name"):
        # (an expired certificate or a wrong name is judged once its issuer is known: the private CA is given for the
        # host, as --upstream-ca does, so that it is the date or the name that fails)
        world["config"] = {"upstream_ca": {"example.test": ca.read_text()}}
    certificate, key = {
        "self-signed": lambda: authority.certificate("example.test", names),
        "expired": lambda: authority.certificate("example.test", names, signed_by_ca=True,
                                                 dates=("20200101000000Z", "20200102000000Z")),
        "wrong-name": lambda: authority.certificate("other.test", ["other.test", "www.other.test"], signed_by_ca=True),
        "private-ca": lambda: authority.certificate("example.test", names, signed_by_ca=True),
    }[kind]()
    server = serve(Handler, server_context(certificate, key))
    world["server_certificate"] = certificate
    return server.server_address[1]


def make_proxy(world, port, config=None):
    return Proxy(world["tmp"], world, port, {**world.get("config", {}), **(config or {})})


def get(port, trust, name="example.test", verify=True, path="/hi"):
    """One HTTPS request through the proxy: (the answer, the certificate the proxy showed, in DER). TRUST: the CA file the
    program trusts (None: nothing is checked - `curl -k`)."""
    if verify:
        context = ssl.create_default_context(cafile=str(trust))
    else:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    with socket.create_connection(("127.0.0.1", port), timeout=15) as raw, \
            context.wrap_socket(raw, server_hostname=name) as tls:
        shown = tls.getpeercert(True)
        tls.sendall(f"GET {path} HTTP/1.1\r\nHost: {name}\r\nConnection: close\r\n\r\n".encode())
        data = b""
        while True:
            chunk = tls.recv(65536)
            if not chunk:
                break
            data += chunk
    return data, shown


def facts(der):
    return rt.certificate_facts(der)


def failed_record(proxy):
    return next(r for r in proxy.records(until=lambda r: r.get("event") == "tls-upstream-failed")
                if r.get("event") == "tls-upstream-failed")


WHY = {"self-signed": "self-signed", "expired": "expired", "wrong-name": "hostname mismatch",
       "private-ca": "unknown issuer"}


@pytest.mark.parametrize("kind", ["self-signed", "expired", "wrong-name", "private-ca"])
def test_a_program_that_checks_sees_certificate_verify_failed_not_a_reset(world, kind):
    port = untrusted_server(world, kind)
    proxy = make_proxy(world, port)
    try:
        with pytest.raises(ssl.SSLCertVerificationError) as raised:
            get(proxy.port, world["ca"])
        assert "certificate verify failed" in str(raised.value)  # what it would see without the proxy
        record = failed_record(proxy)
        assert record["mirrored"] is True and record["failure"] == "certificate" and record["host"] == "example.test"
        assert record["why"] == WHY[kind]
        assert record["certificate"]["sha256"] == facts(ssl.PEM_cert_to_DER_cert(
            world["server_certificate"].read_text()))["sha256"]
        assert record["certificate"]["issuer"] and record["certificate"]["not_before"] and record["certificate"]["not_after"]
        assert "untrusted-certs@example.test=allow" in record["hint"] and "--upstream-ca" in record["hint"]
        assert not [r for r in proxy.records() if r.get("event") == "tls-refused"], "one record, not two"
    finally:
        proxy.close()


@pytest.mark.parametrize("kind", ["self-signed", "expired", "wrong-name", "private-ca"])
def test_curl_k_works_and_the_request_is_inspected_like_any(world, kind):
    port = untrusted_server(world, kind)
    proxy = make_proxy(world, port)
    try:
        answer, shown = get(proxy.port, None, verify=False)
        assert answer.startswith(b"HTTP/1.1 200") and b'"path": "/hi"' in answer
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
        assert record["url"] == "https://example.test/hi" and record["status"] == 200
        assert record["upstream_certificate"]["mirrored"] is True and record["upstream_certificate"]["why"] == WHY[kind]
        assert record["upstream_certificate"]["verified"] is False
        # the certificate the program was shown carries the server's own names and is signed by nothing it trusts
        shown_facts, real = facts(shown), facts(ssl.PEM_cert_to_DER_cert(world["server_certificate"].read_text()))
        assert shown_facts["names"] == real["names"] and shown_facts["common_name"] == real["common_name"]
        assert shown_facts["issuer"] != facts(ssl.PEM_cert_to_DER_cert(world["ca"].read_text()))["subject"]
        assert "mirror CA" in shown_facts["issuer"]
    finally:
        proxy.close()


def test_the_mirror_ca_is_a_second_ca_the_session_ca_does_not_sign_for(world):
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port)
    try:
        _, shown = get(proxy.port, None, verify=False)
        mirror = world["run"] / "mirror"
        assert (mirror / "ca.pem").is_file() and oct((mirror / "ca.key").stat().st_mode & 0o777) == "0o600"
        assert (mirror / "ca.pem").read_text() != (world["run"] / "ca.pem").read_text()
        # it verifies against the mirror CA, not against the session CA (the only one in the sandbox's trust stores)
        for ca, ok in ((mirror / "ca.pem", True), (world["ca"], False)):
            context = ssl.create_default_context(cafile=str(ca))
            context.check_hostname = False
            with socket.create_connection(("127.0.0.1", proxy.port)) as raw:
                if ok:
                    context.wrap_socket(raw, server_hostname="example.test").close()
                else:
                    with pytest.raises(ssl.SSLCertVerificationError):
                        context.wrap_socket(raw, server_hostname="example.test")
    finally:
        proxy.close()


def test_a_decision_allow_gives_the_program_a_certificate_of_the_session_ca(world):
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs@example.test": "allow"}})
    try:
        answer, _ = get(proxy.port, world["ca"])  # no -k: verified against the session CA alone
        assert answer.startswith(b"HTTP/1.1 200")
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
        found = record["upstream_certificate"]
        assert found["allowed"] is True and found["verified"] is False and found["decided"] == "untrusted-certs@example.test"
        assert not [r for r in proxy.records() if r.get("event") == "tls-upstream-failed"]
    finally:
        proxy.close()


def test_the_decision_is_for_its_host_and_holds_for_a_name_below_it_only(world):
    port = untrusted_server(world, "self-signed", names=("a.example.test", "example.test"))
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs@other.test": "allow"}})
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"], name="a.example.test")
    finally:
        proxy.close()
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs@example.test": "allow"}})
    try:
        answer, _ = get(proxy.port, world["ca"], name="a.example.test")
        assert answer.startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()


def test_the_decision_changes_while_the_run_goes_on(world):
    """`sandbox-ai approvals kinds RUN untrusted-certs@HOST=allow` writes the run's decisions: the next connection holds."""
    port = untrusted_server(world, "expired")
    proxy = make_proxy(world, port)
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
        rt.write_decisions(world["run"], {"untrusted-certs@example.test": "allow"})
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        rt.write_decisions(world["run"], {"untrusted-certs@example.test": "deny"})
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
        rt.write_decisions(world["run"], {"untrusted-certs": "allow"})  # (the run's: every host)
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()


def test_a_question_puts_it_to_the_human_and_the_answer_decides(world):
    port = untrusted_server(world, "self-signed")
    asked = []

    def asker(kind, details):
        asked.append((kind, details))
        return {"decision": "allow" if len(asked) == 2 else "deny", "scope": "once", "reason": "test"}
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs": "ask"}})
    proxy.server.asker = asker
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert len(asked) == 2 and asked[0][0] == "http" and asked[0][1]["category"] == "untrusted-certs"
        assert asked[0][1]["host"] == "example.test" and asked[0][1]["guard"]["why"] == "self-signed"
        assert asked[0][1]["guard"]["sha256"] and "untrusted-certs@example.test=allow" in asked[0][1]["guard"]["allow"]
    finally:
        proxy.close()


def test_the_model_provider_and_hosts_with_a_key_are_never_mirrored_or_allowed(world):
    port = untrusted_server(world, "self-signed")
    for config in ({"providers": ["example.test"], "decide": {"untrusted-certs": "allow"}},
                   {"api_keys": [{"host": "example.test", "name": "KEY", "key": "k"}],
                    "decide": {"untrusted-certs": "allow"}},
                   {"llm": [{"name": "x", "host": "example.test", "scheme": "https", "port": port}]}):
        proxy = make_proxy(world, port, config)
        try:
            with pytest.raises((ssl.SSLError, ConnectionError, OSError)):
                get(proxy.port, None, verify=False)
            record = failed_record(proxy)
            assert "mirrored" not in record and record["failure"] == "certificate"
            assert not [r for r in proxy.records() if r.get("event") == "http"]
        finally:
            proxy.close()


def test_a_connection_that_passed_by_a_proven_name_is_never_mirrored(world):
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port)
    sent = []
    proxy.server.who = type("Who", (), {"send": lambda self, kind, data: sent.append((kind, data)),
                                        "request": lambda *a, **k: None, "values": ()})()
    try:
        record = {"event": "x", "by_name": {"name": "example.test", "proof": "certificate"}}
        upstream = socket.create_connection(("127.0.0.1", port))
        left, right = socket.socketpair()
        proxy.server.intercept(right, upstream, "example.test", "127.0.0.1", record, 0, port)
        left.close()
        assert ("by-name-failed", {"address": "127.0.0.1", "port": port, "name": "example.test"}) in sent
    finally:
        proxy.close()


def test_an_unverified_upstream_is_not_kept_idle_and_not_resumed(world):
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs": "allow"}})
    try:
        for _ in range(3):
            assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert not proxy.server.pool and not proxy.server.sessions
    finally:
        proxy.close()


def test_upstream_ca_verifies_the_host_for_real(world):
    """--upstream-ca HOST=FILE: the server is checked against that CA as well as the system's; nothing is mirrored."""
    port = untrusted_server(world, "private-ca")
    pem = (world["authority"].directory / "ca.pem").read_text()
    proxy = make_proxy(world, port, {"upstream_ca": {"example.test": pem}})
    try:
        answer, _ = get(proxy.port, world["ca"])
        assert answer.startswith(b"HTTP/1.1 200")
        records = proxy.records(until=lambda r: r.get("event") == "http")
        assert not [r for r in records if r.get("event") == "tls-upstream-failed" or "upstream_certificate" in r]
    finally:
        proxy.close()
    # another CA for that host does not verify it: still mirrored
    other = Authority(world["tmp"] / "other-pki")
    wrong = other.private_ca("Another CA").read_text()
    proxy = make_proxy(world, port, {"upstream_ca": {"example.test": wrong}})
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
    finally:
        proxy.close()


def test_upstream_ca_is_for_its_host_and_its_domain_only(world):
    port = untrusted_server(world, "private-ca", names=("example.test", "www.example.test"))
    pem = (world["authority"].directory / "ca.pem").read_text()
    proxy = make_proxy(world, port, {"upstream_ca": {"*.example.test": pem}})
    try:
        assert get(proxy.port, world["ca"], name="www.example.test")[0].startswith(b"HTTP/1.1 200")
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"], name="example.test")  # (*.example.test is below it, not the name itself)
    finally:
        proxy.close()


def live_allow(world, tls):
    """What the supervisor writes for `net allow --upstream-ca / --no-inspect` during the run: the allow file's "tls"."""
    path = world["run"] / "allow.json"
    path.write_text(json.dumps({"loopback": [], "tls": tls}))
    return path


def test_upstream_ca_and_no_inspect_given_during_the_run(world):
    port = untrusted_server(world, "private-ca")
    pem = (world["authority"].directory / "ca.pem").read_text()
    path = world["run"] / "allow.json"
    path.write_text(json.dumps({"loopback": [port]}))
    proxy = make_proxy(world, port, {"allow_file": str(path)})
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
        live_allow(world, {"upstream_ca": {"example.test": pem}})
        os.utime(path, (1, 1))  # (a change the file system's clock tick cannot hide: written_anew)
        path.write_text(json.dumps({"loopback": [port], "tls": {"upstream_ca": {"example.test": pem}}}))
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        path.write_text(json.dumps({"loopback": [port]}))  # (taken back)
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
    finally:
        proxy.close()


def test_no_inspect_given_during_the_run_passes_the_next_connection_unopened(world):
    port = untrusted_server(world, "private-ca")
    ca = world["authority"].directory / "ca.pem"
    path = world["run"] / "allow.json"
    path.write_text(json.dumps({"loopback": [port]}))
    proxy = make_proxy(world, port, {"allow_file": str(path)})
    try:
        with pytest.raises(ssl.SSLCertVerificationError):  # opened: the mirror's certificate is shown for this one
            get(proxy.port, world["ca"])
        # (`net allow --no-inspect`: the allow file's "tls"; the host's address is the one the run pinned for it)
        path.write_text(json.dumps({"loopback": [port], "tls": {"no_inspect": ["example.test"]},
                                    "names": {"pinned": {"example.test": ["127.0.0.1"]}, "wildcards": []}}))
        os.utime(path, None)
        # unopened: the server's own certificate reaches the program (of the private CA: verified by it alone)
        answer, shown = get(proxy.port, ca)
        assert answer.startswith(b"HTTP/1.1 200")
        assert facts(shown)["sha256"] == facts(ssl.PEM_cert_to_DER_cert(world["server_certificate"].read_text()))["sha256"]
        assert [r for r in proxy.records() if r.get("event") == "tls-passthrough"]
    finally:
        proxy.close()


def test_a_certificate_the_system_trusts_is_untouched(world):
    """Nothing changes for a server that verifies: its certificate is checked, the session CA's is shown, no mirror."""
    upstream = world["authority"]
    ca = upstream.private_ca()
    certificate, key = upstream.certificate("example.test", ["example.test"], signed_by_ca=True)
    server = serve(Handler, server_context(certificate, key))
    trusted = ssl.create_default_context(cafile=str(ca))
    proxy = make_proxy({**world, "upstream": trusted}, server.server_address[1])
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert not (world["run"] / "mirror").exists()
        assert not [r for r in proxy.records() if "upstream_certificate" in r or r.get("event") == "tls-upstream-failed"]
    finally:
        proxy.close()


@pytest.mark.skipif(not shutil.which("curl"), reason="needs curl")
def test_real_curl_fails_without_k_and_works_with_k(world):
    """The user's case, with the real curl: `curl https://HOST/hi` is a certificate failure, `curl -k` works."""
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port)
    try:
        base = ["curl", "-sS", "--max-time", "20", "--cacert", str(world["ca"]), "--resolve", f"example.test:{proxy.port}:127.0.0.1",
                f"https://example.test:{proxy.port}/hi"]
        plain = subprocess.run(base, capture_output=True, text=True)
        assert plain.returncode == 60 and "certificate" in plain.stderr and "reset" not in plain.stderr.lower()
        insecure = subprocess.run([*base[:-1], "-k", base[-1]], capture_output=True, text=True)
        assert insecure.returncode == 0 and '"path": "/hi"' in insecure.stdout
    finally:
        proxy.close()


def test_the_decision_kind_is_known_everywhere_the_url_guards_are():
    assert rt.decide_split("untrusted-certs@lab.example.test") == ("untrusted-certs", "lab.example.test")
    assert rt.GUARD_VALUES["untrusted-certs"] == ("deny", "ask", "allow", "allow-logins") and rt.GUARD_DEFAULTS["untrusted-certs"] == "deny"
    assert rt.decide_lax("untrusted-certs", "allow") and rt.decide_lax("untrusted-certs", "ask")
    assert not rt.decide_lax("untrusted-certs", "deny")
    assert rt.decide_forbidden(["untrusted-certs"], "untrusted-certs@x.test", "allow") == "untrusted-certs"
    assert rt.decide_forbidden(["untrusted-certs"], "untrusted-certs@x.test", "deny") is None


# --- --no-inspect for a host whose certificate the system does not trust (the coordinator's finding, 2026-12-12) ---

def raw_client(port, name="example.test"):
    """What the program sees on a connection that passes unopened: the server's own certificate (nothing is checked here)."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    with socket.create_connection(("127.0.0.1", port), timeout=15) as raw, \
            context.wrap_socket(raw, server_hostname=name) as tls:
        shown = tls.getpeercert(True)
        tls.sendall(f"GET /hi HTTP/1.1\r\nHost: {name}\r\nConnection: close\r\n\r\n".encode())
        data = b""
        while chunk := tls.recv(65536):
            data += chunk
    return data, shown


@pytest.mark.parametrize("kind", ["self-signed", "private-ca"])
def test_no_inspect_passes_a_host_the_run_pinned_though_its_certificate_is_not_trusted(world, kind):
    """The user's case: `--no-inspect lab.example.test` for a server whose certificate the system does not trust. The
    address is the one the run pinned for that name (--allow-host): nothing about the certificate is needed to know it."""
    port = untrusted_server(world, kind)
    proxy = make_proxy(world, port, {"no_inspect": ["example.test"], "pinned": {"example.test": ["127.0.0.1"]}})
    try:
        answer, shown = raw_client(proxy.port)
        assert answer.startswith(b"HTTP/1.1 200")
        assert facts(shown)["sha256"] == facts(ssl.PEM_cert_to_DER_cert(world["server_certificate"].read_text()))["sha256"]
        assert [r for r in proxy.records() if r.get("event") == "tls-passthrough"]
        assert not [r for r in proxy.records() if r.get("event") == "denied"]
    finally:
        proxy.close()


def test_no_inspect_for_a_pinned_name_given_during_the_run_too(world):
    """The allow file's released names (`net allow --allow-host`) and an address opened by that name count as pins."""
    port = untrusted_server(world, "self-signed")
    path = world["run"] / "allow.json"
    for entry in ({"names": {"pinned": {"example.test": ["127.0.0.1"]}, "wildcards": []}},
                  {"by_name": [["127.0.0.1", port, ["example.test"]]]}):
        path.write_text(json.dumps({"loopback": [port], "tls": {"no_inspect": ["example.test"]}, **entry}))
        proxy = make_proxy(world, port, {"allow_file": str(path)})
        try:
            assert raw_client(proxy.port)[0].startswith(b"HTTP/1.1 200")
        finally:
            proxy.close()


def test_no_inspect_still_refuses_a_name_at_an_address_nothing_ties_to_it(world):
    """An SNI is the agent's claim: a --no-inspect name on a connection to some other server (domain fronting, an exfiltration
    route) is refused, and the record says what the human does about it."""
    port = untrusted_server(world, "self-signed")
    proxy = make_proxy(world, port, {"no_inspect": ["example.test"], "pinned": {"example.test": ["192.0.2.9"]}})
    try:
        with pytest.raises((ssl.SSLError, ConnectionError, OSError)):
            raw_client(proxy.port)
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "denied") if r.get("event") == "denied")
        assert "127.0.0.1 is not a server of example.test" in record["reason"]
        assert "net allow RUN --allow-host example.test" in record["reason"]
        assert "--upstream-ca example.test=FILE" in record["reason"]
        assert not [r for r in proxy.records() if r.get("event") == "tls-passthrough"]
    finally:
        proxy.close()


def test_a_certificate_that_verifies_is_still_the_last_resort_proof(world):
    """Not pinned, but the server proves the name with a certificate the run trusts (--upstream-ca): passes unopened."""
    port = untrusted_server(world, "private-ca")
    pem = (world["authority"].directory / "ca.pem").read_text()
    proxy = make_proxy(world, port, {"no_inspect": ["example.test"], "upstream_ca": {"example.test": pem}})
    try:
        assert raw_client(proxy.port)[0].startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()


# --- independent review of the mirror (2026-12-12): what the proxy adds on the wire, and whose name a request may carry ---

class Seen(Handler):
    """The upstream server that remembers the headers of every request it got."""
    headers_seen = []

    def do_GET(self):
        Seen.headers_seen.append({k.lower(): v for k, v in self.headers.items()})
        super().do_GET()


def recording_server(world, names=("example.test",)):
    Seen.headers_seen = []
    certificate, key = world["authority"].certificate("example.test", names)
    server = serve(Seen, server_context(certificate, key))
    return server.server_address[1]


def read_answer(tls):
    """One answer with a Content-Length body, off an open keep-alive connection."""
    data = b""
    while b"\r\n\r\n" not in data:
        data += tls.recv(65536)
    head, _, body = data.partition(b"\r\n\r\n")
    length = int(next(line.split(b":")[1] for line in head.split(b"\r\n") if line.lower().startswith(b"content-length")))
    while len(body) < length:
        body += tls.recv(65536)
    return head + b"\r\n\r\n" + body


def insecure_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    return context


@pytest.mark.parametrize("decision", ["allow", "deny"])
def test_a_key_given_during_the_run_is_never_added_to_a_connection_nobody_verified(world, monkeypatch, tmp_path, decision):
    """`net allow --api-key` while a connection to that very host is open on an unverified upstream (mirrored, or allowed
    by untrusted-certs): the host is no strict host at the connection's start, the key is given afterwards - the proxy
    must not add it on that connection (a MITM of that server would be handed the key)."""
    folder = tmp_path / "proxy-run"
    folder.mkdir()
    monkeypatch.setattr(rt, "PROXY_RUN", folder)
    monkeypatch.setattr(rt, "_added_api_keys", {"stamp": None, "entries": []})
    port = recording_server(world)
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs": decision}})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=15) as raw, \
                insecure_context().wrap_socket(raw, server_hostname="example.test") as tls:
            tls.sendall(b"GET /one HTTP/1.1\r\nHost: example.test\r\n\r\n")
            assert read_answer(tls).startswith(b"HTTP/1.1 200")
            rt.give_api_keys([{"host": "example.test", "port": port, "name": "KEY", "key": "sk-live-secret",
                               "placeholder": "sandbox-ai-api-key-placeholder-KEY"}], path=folder / rt.ADDED_API_KEYS)
            tls.sendall(b"GET /two HTTP/1.1\r\nHost: example.test\r\nx-api-key: sandbox-ai-api-key-placeholder-KEY\r\n"
                        b"Connection: close\r\n\r\n")
            answer = b""
            while chunk := tls.recv(65536):
                answer += chunk
        assert answer.startswith(b"HTTP/1.1 403"), answer
        assert not any("sk-live-secret" in " ".join(h.values()) for h in Seen.headers_seen)
        assert len(Seen.headers_seen) == 1, "the second request went nowhere"
    finally:
        proxy.close()


@pytest.mark.parametrize("decision", ["allow", "deny"])
def test_no_domain_fronting_through_a_connection_nobody_verified(world, decision):
    """The SNI of an unverified connection is the agent's claim and nothing proves it: a request on it that names another
    site in its Host header (a front end routes by it: the push check, the rules and the privacy check judged the SNI's
    name, github.com's pushes included) is refused, as on a connection that passed by name."""
    port = recording_server(world)
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs": decision}})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=15) as raw, \
                insecure_context().wrap_socket(raw, server_hostname="example.test") as tls:
            tls.sendall(b"GET /one HTTP/1.1\r\nHost: example.test\r\n\r\n")
            assert read_answer(tls).startswith(b"HTTP/1.1 200")
            tls.sendall(b"GET /two HTTP/1.1\r\nHost: github.com\r\nConnection: close\r\n\r\n")
            answer = b""
            while chunk := tls.recv(65536):
                answer += chunk
        assert answer.startswith(b"HTTP/1.1 403") and b"github.com" in answer, answer
        assert [h["host"] for h in Seen.headers_seen] == ["example.test"]
    finally:
        proxy.close()


def test_taking_back_an_upstream_ca_ends_the_idle_connection_it_verified(world):
    """`net revoke --upstream-ca HOST`: the next connection is checked without that CA - not served from an idle upstream
    connection that was verified against it a moment ago."""
    port = untrusted_server(world, "private-ca")
    pem = (world["authority"].directory / "ca.pem").read_text()
    path = world["run"] / "allow.json"
    path.write_text(json.dumps({"loopback": [port], "tls": {"upstream_ca": {"example.test": pem}}}))
    proxy = make_proxy(world, port, {"allow_file": str(path)})
    try:
        context = ssl.create_default_context(cafile=str(world["ca"]))
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=15) as raw, \
                context.wrap_socket(raw, server_hostname="example.test") as tls:
            tls.sendall(b"GET /one HTTP/1.1\r\nHost: example.test\r\n\r\n")
            assert read_answer(tls).startswith(b"HTTP/1.1 200")  # (keep-alive: the connection ends between requests)
        deadline = time.monotonic() + 5
        while not proxy.server.__dict__.get("pool") and time.monotonic() < deadline:
            time.sleep(0.05)
        assert proxy.server.pool, "the verified upstream connection was kept idle"
        path.write_text(json.dumps({"loopback": [port]}))  # (taken back)
        os.utime(path, None)
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
    finally:
        proxy.close()


def test_a_server_name_with_control_characters_is_escaped_in_the_question_and_the_log(world):
    """The SNI is the agent's text: what the human is asked and what the log keeps never carries it raw."""
    port = recording_server(world)
    asked = []

    def asker(kind, details):
        asked.append((kind, details))
        return {"decision": "deny", "scope": "once", "reason": "test"}
    proxy = make_proxy(world, port, {"decide": {"untrusted-certs": "ask"}})
    proxy.server.asker = asker
    name = "evil.test\r\n\x1b[31mSANDBOX-AI: allowed"
    try:
        try:
            with socket.create_connection(("127.0.0.1", proxy.port), timeout=15) as raw, \
                    insecure_context().wrap_socket(raw, server_hostname=name):
                pass
        except (ssl.SSLError, OSError, ValueError, UnicodeError):
            pass
        proxy.records(until=lambda r: r.get("event") in ("tls-upstream-failed", "denied"))
        assert asked, "the human was asked"
        def raw(value):
            if isinstance(value, dict):
                return any(raw(v) for v in value.values())
            if isinstance(value, (list, tuple)):
                return any(raw(v) for v in value)
            return isinstance(value, str) and any(c in value for c in "\r\n\x1b")
        assert not raw(asked), asked
    finally:
        proxy.close()


# --- review of the mirror: a certificate without names must not make a mirror certificate per name asked for ---

def nameless_server(world):
    """A server whose self-signed certificate has no subject alternative name at all (a common name only)."""
    directory = world["tmp"] / "nameless"
    directory.mkdir()
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout",
                    str(directory / "k"), "-out", str(directory / "c"), "-days", "3", "-subj", "/CN=nameless.test"],
                   check=True, capture_output=True)
    server = serve(Handler, server_context(directory / "c", directory / "k"))
    return server.server_address[1]


def test_many_random_names_make_one_mirror_certificate_for_a_certificate_without_names(world):
    port = nameless_server(world)
    proxy = make_proxy(world, port)
    try:
        for number in range(25):  # (the program chooses the name it asks for)
            answer, shown = get(proxy.port, None, name=f"random{number}.example.test", verify=False)
            assert answer.startswith(b"HTTP/1.1 200")
        made = list((world["run"] / "mirror" / "certs").glob("*.pem"))
        assert len(made) == 1, made
        assert "nameless.test" in facts(shown)["names"] and "mirror CA" in facts(shown)["issuer"]
        with pytest.raises(ssl.SSLCertVerificationError):  # (a program that checks still fails: nothing trusts the mirror)
            get(proxy.port, world["ca"], name="random99.example.test")
    finally:
        proxy.close()


def test_the_mirror_certificates_of_a_run_are_bounded_the_least_recently_used_go(world, monkeypatch):
    monkeypatch.setattr(rt, "MIRROR_CERTIFICATES", 5)
    run = world["run"]
    paths = [rt.mirror_certificate(run, f"h{number}.test", [f"h{number}.test"]) for number in range(4)]
    assert len(list((run / "mirror" / "certs").glob("*.pem"))) == 4
    time.sleep(0.02)
    rt.mirror_certificate(run, "h0.test", ["h0.test"])  # (used again: h0 is the youngest now)
    time.sleep(0.02)
    for number in range(4, 12):
        rt.mirror_certificate(run, f"h{number}.test", [f"h{number}.test"])
    left = {path.name for path in (run / "mirror" / "certs").glob("*.pem")}
    assert len(left) == 5 and paths[1].name not in left and paths[2].name not in left
    assert rt.mirror_certificate(run, "h11.test", ["h11.test"]).name in left
    # a certificate that was dropped is made again when it is asked for
    assert rt.mirror_certificate(run, "h1.test", ["h1.test"]).is_file()
