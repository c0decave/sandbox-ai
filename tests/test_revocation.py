"""A certificate the system trusts but its CA withdrew (user 2026-12-12: "alle Tools sollen auch bei self-signed oder revoked
die Meldungen bekommen und dann entscheiden"). Python's ssl checks no revocation, so the proxy did: OCSP (the responder of the
certificate's AIA, the request made and the response verified with openssl), then the CRL of its distribution points; results
cached per certificate; unknown (nobody answers, no URL) passes like a browser's soft-fail and is recorded, unless the human
chose hard-fail (revocation@HOST=hard) or the certificate is must-staple. A revoked certificate is mirrored like an untrusted
one: every client fails with its own certificate error and decides itself. Real TLS on both sides, real openssl for every
OCSP request, response and CRL."""
import shutil
import ssl
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from revocation_pki import Handler, Responder, RevokingAuthority, serve, server_context  # noqa: E402
from test_proxy import rt  # noqa: E402
from test_upstream_certificates import get, make_proxy, world  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")


def revocable(world, ocsp=True, crl=False, revoke=True, staple=False, mode="ok", reason="keyCompromise", names=("example.test",)):
    """(the world with the CA the system trusts, the server's port, the responder, the authority, the certificate): a
    server whose certificate chains to a CA the proxy trusts and that carries the responder's URLs."""
    authority = RevokingAuthority(world["tmp"] / "revoking-pki")
    ca = authority.private_ca()
    responder = Responder(authority, mode)
    certificate, key = authority.leaf("example.test", list(names), ocsp=responder.ocsp_url if ocsp else None,
                                      crl=responder.crl_url if crl else None, staple=staple)
    if revoke:
        authority.revoke(certificate, reason)
    server = serve(Handler, server_context(certificate, key))
    trusted = ssl.create_default_context(cafile=str(ca))
    world["server_certificate"] = certificate
    return {**world, "upstream": trusted}, server.server_address[1], responder, authority, certificate


def fetched(proxy):
    return [r for r in proxy.records() if r.get("event") == "revocation-fetch"]


def failed(proxy):
    return next(r for r in proxy.records(until=lambda r: r.get("event") == "tls-upstream-failed")
                if r.get("event") == "tls-upstream-failed")


def http_record(proxy):
    return next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")


@pytest.mark.parametrize("method", ["ocsp", "crl"])
def test_a_revoked_certificate_is_mirrored_so_every_client_decides_itself(world, method):
    new, port, responder, _, _ = revocable(world, ocsp=method == "ocsp", crl=method == "crl")
    proxy = make_proxy(new, port)
    try:
        with pytest.raises(ssl.SSLCertVerificationError) as raised:
            get(proxy.port, world["ca"])
        assert "certificate verify failed" in str(raised.value)  # the client's own error, not a reset
        record = failed(proxy)
        assert record["mirrored"] is True and record["failure"] == "certificate" and record["host"] == "example.test"
        assert record["why"].startswith("revoked") and "keyCompromise" in record["why"]
        found = record["revocation"]
        assert found["status"] == "revoked" and found["method"] == method and found["reason"] == "keyCompromise"
        assert found["revoked_at"] and found["url"].startswith("http://127.0.0.1:")
        assert "untrusted-certs@example.test=allow" in record["hint"]
        assert responder.count("/" + method) == 1
        # what the proxy fetched is in the connection log, with its address and size
        seen = fetched(proxy)
        assert [r["method"] for r in seen] == [method] and seen[0]["url"] == found["url"] and seen[0]["bytes"] > 0
        assert seen[0]["status"] == "ok" and seen[0]["host"] == "example.test"
    finally:
        proxy.close()


def test_a_client_that_does_not_check_still_works_and_is_inspected(world):
    new, port, *_ = revocable(world)
    proxy = make_proxy(new, port)
    try:
        answer, shown = get(proxy.port, None, verify=False)  # curl -k
        assert answer.startswith(b"HTTP/1.1 200") and b'"path": "/hi"' in answer
        record = http_record(proxy)
        assert record["url"] == "https://example.test/hi"
        certificate = record["upstream_certificate"]
        assert certificate["mirrored"] is True and certificate["why"].startswith("revoked")
        assert certificate["revocation"]["status"] == "revoked"
        assert "mirror CA" in rt.certificate_facts(shown)["issuer"]
    finally:
        proxy.close()


def test_untrusted_certs_allow_lifts_a_revoked_certificate_like_the_others(world):
    new, port, *_ = revocable(world)
    proxy = make_proxy(new, port, {"decide": {"untrusted-certs@example.test": "allow"}})
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")  # no flag: the session CA's certificate
        record = http_record(proxy)
        assert record["upstream_certificate"]["allowed"] is True and record["upstream_certificate"]["why"].startswith("revoked")
    finally:
        proxy.close()


def test_the_question_says_revoked(world):
    new, port, *_ = revocable(world)
    asked = []

    def asker(kind, details):
        asked.append(details)
        return {"decision": "deny"}
    proxy = make_proxy(new, port, {"decide": {"untrusted-certs": "ask"}})
    proxy.server.asker = asker
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
        assert asked and "revoked" in str(asked[0])
    finally:
        proxy.close()


def test_a_good_certificate_passes_and_its_status_is_cached_until_the_response_expires(world):
    new, port, responder, _, _ = revocable(world, revoke=False)
    proxy = make_proxy(new, port)
    try:
        for _ in range(3):
            assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert responder.count("/ocsp") == 1, "one question for the certificate, not one per connection"
        record = http_record(proxy)["revocation"] if "revocation" in http_record(proxy) else None
        assert record and record["status"] == "good" and record["method"] == "ocsp" and record["next_update"]
        assert not [r for r in proxy.records() if r.get("event") == "tls-upstream-failed"]
    finally:
        proxy.close()


def test_the_crl_is_cached_by_url_for_every_certificate_of_the_ca(world, tmp_path):
    _, _, responder, authority, first = revocable(world, ocsp=False, crl=True, revoke=False)
    second, _ = authority.leaf("example.test", ["example.test"], crl=responder.crl_url)
    revoked, _ = authority.leaf("example.test", ["example.test"], crl=responder.crl_url)
    authority.revoke(revoked)
    issuer = ssl.PEM_cert_to_DER_cert((authority.directory / "ca.pem").read_text())
    check = rt.RevocationCheck(tmp_path / "revocation")
    der = lambda path: ssl.PEM_cert_to_DER_cert(path.read_text())  # noqa: E731
    assert check.status(der(first), issuer, private=True)["status"] == "good"
    assert check.status(der(second), issuer, private=True)["status"] == "good"
    assert responder.count("/crl") == 1, "the CRL of the URL is fetched once while it is current"
    # (a certificate revoked after the CRL was fetched is seen when that CRL is replaced: here, a fresh check)
    assert rt.RevocationCheck(tmp_path / "revocation2").status(der(revoked), issuer, private=True)["status"] == "revoked"


def test_unknown_passes_like_a_browser_and_says_so(world):
    new, port, responder, _, _ = revocable(world, mode="down", revoke=False)
    proxy = make_proxy(new, port)
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        record = http_record(proxy)["revocation"]
        assert record["status"] == "unknown" and record["why"]
        assert fetched(proxy) and fetched(proxy)[0]["status"] != "ok"
        # (nobody answered: the same certificate is not asked again at once)
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert responder.count("/ocsp") == 1
    finally:
        proxy.close()


def test_a_certificate_without_a_url_is_unknown_not_a_failure(world):
    new, port, *_ = revocable(world, ocsp=False, crl=False, revoke=False)
    proxy = make_proxy(new, port)
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        record = http_record(proxy)["revocation"]
        assert record["status"] == "unknown" and "no OCSP responder or CRL distribution point" in record["why"]
    finally:
        proxy.close()


@pytest.mark.parametrize("mode", ["down", "garbage", "huge"])
def test_hard_fail_makes_unknown_a_failure_for_its_host(world, mode):
    new, port, *_ = revocable(world, mode=mode, revoke=False, crl=mode != "garbage")
    proxy = make_proxy(new, port, {"decide": {"revocation@example.test": "hard"}})
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
        record = failed(proxy)
        assert record["why"].startswith("revocation unknown") and record["revocation"]["status"] == "unknown"
        assert "revocation@example.test=soft" in record["hint"]
    finally:
        proxy.close()


def test_hard_fail_for_one_host_leaves_the_others_soft(world):
    new, port, *_ = revocable(world, mode="down", revoke=False)
    proxy = make_proxy(new, port, {"decide": {"revocation@other.test": "hard"}})
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()
    proxy = make_proxy(new, port, {"decide": {"revocation": "hard"}})  # (the run's: every host)
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
    finally:
        proxy.close()


def test_the_choice_changes_while_the_run_goes_on(world):
    new, port, *_ = revocable(world, mode="down", revoke=False)
    proxy = make_proxy(new, port)
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        rt.write_decisions(world["run"], {"revocation@example.test": "hard"})
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
        rt.write_decisions(world["run"], {"revocation@example.test": "soft"})
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()


def test_off_checks_nothing_for_its_host(world):
    new, port, responder, _, _ = revocable(world)  # (revoked)
    proxy = make_proxy(new, port, {"decide": {"revocation@example.test": "off"}})
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert responder.seen == []
        assert http_record(proxy)["revocation"]["status"] == "not checked"
    finally:
        proxy.close()


def test_a_must_staple_certificate_whose_status_is_unknown_fails_even_when_soft(world):
    new, port, *_ = revocable(world, mode="down", revoke=False, staple=True)
    proxy = make_proxy(new, port)
    try:
        with pytest.raises(ssl.SSLCertVerificationError):
            get(proxy.port, world["ca"])
        record = failed(proxy)
        assert "must-staple" in record["why"] and record["revocation"]["status"] == "unknown"
    finally:
        proxy.close()


def test_a_must_staple_certificate_that_is_good_passes(world):
    new, port, *_ = revocable(world, revoke=False, staple=True)
    proxy = make_proxy(new, port)
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()


def test_a_response_nobody_signed_for_the_ca_is_unknown_never_good(world):
    """A responder that signs with a key the CA did not give it cannot make a revoked certificate good."""
    new, port, responder, authority, certificate = revocable(world, revoke=True)
    # an OCSP response signed by an unrelated key says "good" for what the CA revoked: it is not believed
    other = RevokingAuthority(world["tmp"] / "forger")
    other.private_ca()
    (other.directory / "index.txt").write_text("")
    responder.signer = None
    forged = other.directory
    original = authority.ocsp_answer

    def forging(request, signer=None):
        (forged / "req.der").write_bytes(request)
        import subprocess
        subprocess.run(["openssl", "ocsp", "-reqin", "req.der", "-index", str(authority.directory / "index.txt"), "-CA",
                        str(authority.directory / "ca.pem"), "-rsigner", str(forged / "ca.pem"), "-rkey",
                        str(forged / "ca.key"), "-ndays", "1", "-respout", "resp.der"], cwd=forged, check=True,
                       capture_output=True)
        return (forged / "resp.der").read_bytes()
    authority.ocsp_answer = forging
    proxy = make_proxy(new, port)
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")  # soft: unknown passes
        record = http_record(proxy)["revocation"]
        assert record["status"] == "unknown" and "not verif" in record["why"]
    finally:
        proxy.close()
        authority.ocsp_answer = original


def test_the_model_provider_is_never_blocked_by_revocation_unless_hard(world):
    new, port, *_ = revocable(world)  # (revoked)
    proxy = make_proxy(new, port, {"providers": ["example.test"]})
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert http_record(proxy)["revocation"]["status"] == "not checked"
    finally:
        proxy.close()
    proxy = make_proxy(new, port, {"providers": ["example.test"], "decide": {"revocation@example.test": "hard"}})
    try:
        with pytest.raises((ssl.SSLError, OSError)):
            get(proxy.port, world["ca"])  # (hard is chosen: a revoked certificate ends the connection, never mirrored)
        record = failed(proxy)
        assert record["why"].startswith("revoked") and "mirrored" not in record
    finally:
        proxy.close()


def test_the_proxy_fetches_only_what_the_certificate_names_and_never_a_private_address_for_a_public_server(world):
    fetch = rt.revocation_fetch
    with pytest.raises(rt.RevocationUnknown, match="private"):
        fetch("http://127.0.0.1:9/ocsp", allow_private=False)
    with pytest.raises(rt.RevocationUnknown, match="http"):
        fetch("file:///etc/passwd", allow_private=True)
    with pytest.raises(rt.RevocationUnknown, match="http"):
        fetch("ftp://example.test/crl", allow_private=True)
    with pytest.raises(rt.RevocationUnknown):
        fetch("http://[::1]:9/", allow_private=False)
    with pytest.raises(rt.RevocationUnknown, match="private"):
        fetch("http://169.254.169.254/latest/meta-data", allow_private=False)


@pytest.mark.parametrize("allow_private", [False, True])
@pytest.mark.parametrize("url", ["http://169.254.169.254/latest/meta-data", "http://[fe80::1]:9/",
                                 "http://[::ffff:169.254.169.254]/", "http://[64:ff9b::a9fe:a9fe]/",
                                 "http://[64:ff9b::7f00:1]:9/", "http://[::ffff:127.0.0.1]:9/" ])
def test_a_certificate_never_sends_the_proxy_to_a_metadata_service_or_through_a_nat64_translator(world, url, allow_private):
    """Even where the server lives on a private address (so its CA's URLs may too): a link-local address (the cloud metadata
    service) and a NAT64 translation of any IPv4 address (which turns into the LAN or this host) are never fetched; for a
    public server a NAT64 address is no public one (the proxy's own public_address rule)."""
    if allow_private and "127.0.0.1" in url:
        pytest.skip("a private server may name a private address (its own CA lives there)")
    refused = []

    def connect(address, timeout=None):  # (nothing may be dialed)
        refused.append(address)
        raise OSError("dialed")
    with pytest.raises(rt.RevocationUnknown) as seen:
        rt.revocation_fetch(url, allow_private=allow_private, connect=connect)
    assert not refused, f"{url} was dialed: {refused}"
    assert "private" in str(seen.value) or "not" in str(seen.value)


def test_a_slow_responder_ends_at_the_time_limit(world, monkeypatch):
    monkeypatch.setattr(rt, "REVOCATION_FETCH_SECONDS", 1)
    new, port, responder, _, _ = revocable(world, mode="slow", revoke=False)
    proxy = make_proxy(new, port)
    try:
        started = time.monotonic()
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        assert time.monotonic() - started < 10
        assert http_record(proxy)["revocation"]["status"] == "unknown"
    finally:
        proxy.close()


def test_a_certificate_names_its_endpoints_and_what_it_hides(world, tmp_path):
    authority = RevokingAuthority(tmp_path / "pki")
    authority.private_ca()
    certificate, _ = authority.leaf("example.test", ["example.test"], ocsp="http://ocsp.example/x", crl="http://crl.example/c",
                                    staple=True)
    details = rt.certificate_details(ssl.PEM_cert_to_DER_cert(certificate.read_text()))
    assert details["ocsp"] == ["http://ocsp.example/x"] and details["crl"] == ["http://crl.example/c"]
    assert details["must_staple"] is True and details["signature"] == "ecdsa-with-SHA256"
    assert details["key"] == "EC 256 bit" and details["weak"] == []


def test_weak_signatures_and_short_keys_are_recorded(world, tmp_path):
    authority = RevokingAuthority(tmp_path / "pki")
    authority.private_ca()
    certificate, _ = authority.leaf("example.test", ["example.test"], md="sha1")
    details = rt.certificate_details(ssl.PEM_cert_to_DER_cert(certificate.read_text()))
    assert details["signature"] == "ecdsa-with-SHA1" and any("SHA-1" in weak for weak in details["weak"])
    short = tmp_path / "short"
    short.mkdir()
    import subprocess
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:1024", "-nodes", "-keyout", str(short / "k"), "-out",
                    str(short / "c"), "-days", "3", "-subj", "/CN=a.test", "-sha256"], check=True, capture_output=True)
    details = rt.certificate_details(ssl.PEM_cert_to_DER_cert((short / "c").read_text()))
    assert details["key"] == "RSA 1024 bit" and any("1024" in weak for weak in details["weak"])


def test_the_connection_record_carries_the_servers_tls_and_what_is_weak(world):
    new, port, *_ = revocable(world, revoke=False)
    proxy = make_proxy(new, port)
    try:
        assert get(proxy.port, world["ca"])[0].startswith(b"HTTP/1.1 200")
        found = http_record(proxy)["upstream_tls"]
        assert found["version"] in ("TLSv1.2", "TLSv1.3") and found["cipher"] and found["signature"] == "ecdsa-with-SHA256"
        assert found["key"] == "EC 256 bit" and found["weak"] == []
    finally:
        proxy.close()


# --- Python before 3.10 gives no verified chain (CI 0.2.79, 3.9): the issuer from the CAs the proxy trusts -------------

def test_without_a_chain_the_issuer_is_the_trusted_ca_of_that_name(tmp_path):
    """SSLSocket.get_verified_chain is Python 3.10+: before it, and with no CA Issuers URL in the certificate, the
    issuer is the CA the proxy trusts whose name the certificate names as its issuer - else the status was unknown and a
    revoked certificate passed as a soft unknown."""
    import ssl
    import subprocess
    run = lambda *words: subprocess.run(words, check=True, capture_output=True, cwd=tmp_path)  # noqa: E731
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", "ca.key",
        "-out", "ca.pem", "-subj", "/CN=Test Root/O=Example", "-days", "2")
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", "o.key",
        "-out", "other.pem", "-subj", "/CN=Other Root", "-days", "2")
    run("openssl", "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", "l.key", "-out",
        "l.csr", "-subj", "/CN=leaf.example")
    run("openssl", "x509", "-req", "-in", "l.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out",
        "leaf.pem", "-days", "1")
    der = {name: ssl.PEM_cert_to_DER_cert((tmp_path / f"{name}.pem").read_text()) for name in ("ca", "other", "leaf")}
    issuer, subject = rt.RevocationCheck.names(der["leaf"])
    assert issuer == rt.RevocationCheck.names(der["ca"])[1] and subject != issuer
    context = ssl.create_default_context(cafile=str(tmp_path / "other.pem"))
    context.load_verify_locations(cafile=str(tmp_path / "ca.pem"))
    assert rt.RevocationCheck(tmp_path / "r", context=context).trusted_issuer(der["leaf"]) == der["ca"]
    alone = ssl.create_default_context(cafile=str(tmp_path / "other.pem"))
    assert rt.RevocationCheck(tmp_path / "r", context=alone).trusted_issuer(der["leaf"]) is None  # (not trusted: none)
    assert rt.RevocationCheck(tmp_path / "r").trusted_issuer(der["leaf"]) is None
    for broken in (b"", b"\x30", b"\x30\x05abc", b"\x30\x84\xff\xff\xff\xff", der["leaf"][:40]):
        assert rt.RevocationCheck.names(broken) == (None, None)
