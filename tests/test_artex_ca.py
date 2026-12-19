"""The run's session CA inside ARTEX's container (review round 2 of 0.2.84): every TLS client there trusts it, so that
ARTEX's agents reach HTTPS targets through the connection proxy without -k and report no "untrusted certificate" of
sandbox-ai's own making.

- OpenSSL's tools (curl, Python's ssl, nmap) look a CA up in SSL_CERT_DIR by its subject hash (`<hash>.0`): the host
  writes that link's file beside ca.pem (artex.trust_files, the hash in pure Python: no openssl CLI on the host, a
  Mac's is LibreSSL), and SSL_CERT_DIR names the system's folder and that one (OpenSSL and Go split it at ':');
- SSL_CERT_FILE, CURL_CA_BUNDLE and REQUESTS_CA_BUNDLE name one bundle: the container's system CAs and the session CA
  (artex_runtime.trust_store, made at the start in /tmp: the container's bundle, not the host's);
- with ARTEX's traffic capture on, ARTEX gives its worker its own CA in SSL_CERT_FILE and the two bundles: only
  SSL_CERT_DIR is left, and it still holds the session CA;
- Node: NODE_EXTRA_CA_CERTS; Chromium (its NSS store, no environment): the managed policy CACertificates, mounted."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runtime = load("artex_runtime_ca_tests", "sandbox/artex_runtime.py")
artex = load("artex_ca_tests", "sandbox/artex.py")
OPENSSL = shutil.which("openssl")
needs_openssl = pytest.mark.skipif(OPENSSL is None, reason="no openssl CLI to compare with")
SUBJECTS = ["/CN=sandbox-ai session CA", "/C=DE/O=Sandbox  AI   Test/OU=MiXeD Case/CN=  Session\tCA  ",
            "/CN=Zürich Ärger CA/O=Ünïcode", "/CN=a+OU=B/O=multi valued", "/DC=example/DC=test/CN=x"]


def make_ca(folder, subject="/CN=sandbox-ai test CA", name="ca"):
    """(certificate PEM path, key path) of a new self-signed CA."""
    folder.mkdir(parents=True, exist_ok=True)
    cert, key = folder / f"{name}.pem", folder / f"{name}.key"
    subprocess.run([OPENSSL, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-utf8",
                    "-multivalue-rdn", "-subj", subject, "-days", "2", "-keyout", str(key), "-out", str(cert),
                    "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign"],
                   check=True, capture_output=True)
    return cert, key


def openssl_hash(cert):
    return subprocess.run([OPENSSL, "x509", "-hash", "-noout", "-in", str(cert)], check=True, capture_output=True,
                          text=True).stdout.strip()


@needs_openssl
@pytest.mark.parametrize("subject", SUBJECTS)
def test_subject_hash_is_openssl_s(tmp_path, subject):
    cert, _ = make_ca(tmp_path, subject)
    assert runtime.subject_hash(cert.read_bytes()) == openssl_hash(cert)


def test_subject_hash_refuses_what_is_no_certificate():
    for junk in (b"", b"not a pem", b"-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"):
        with pytest.raises(ValueError):
            runtime.subject_hash(junk)


@needs_openssl
def test_trust_files_write_the_hash_link_and_chromium_s_policy(tmp_path):
    cert, _ = make_ca(tmp_path / "made")
    data = cert.read_bytes()
    ca, policy = tmp_path / "artex-ca", tmp_path / "artex-policy"
    written = artex.trust_files(data, ca, policy)
    assert (ca / "ca.pem").read_bytes() == data
    assert (ca / f"{openssl_hash(cert)}.0").read_bytes() == data
    document = json.loads((policy / artex.POLICY_FILE).read_text())
    der = ssl.PEM_cert_to_DER_cert(data.decode())
    assert document == {"CACertificates": [base64.b64encode(der).decode()]}
    assert written == (ca, policy)
    for path in (ca / "ca.pem", ca / f"{openssl_hash(cert)}.0", policy / artex.POLICY_FILE):
        assert path.stat().st_mode & 0o777 == 0o644
    # Written again (a resumed session): the same files, no stale link of another CA left behind.
    other, _ = make_ca(tmp_path / "other", "/CN=another CA")
    artex.trust_files(other.read_bytes(), ca, policy)
    assert sorted(p.name for p in ca.iterdir()) == sorted(["ca.pem", f"{openssl_hash(other)}.0"])


def test_trust_files_of_junk_keep_ca_pem_only(tmp_path):
    ca, policy = tmp_path / "artex-ca", tmp_path / "artex-policy"
    assert artex.trust_files(b"junk", ca, policy) == (ca, None)
    assert sorted(p.name for p in ca.iterdir()) == ["ca.pem"]


@needs_openssl
def test_trust_store_is_the_system_s_bundle_and_the_session_ca(tmp_path):
    cert, _ = make_ca(tmp_path / "made")
    system = tmp_path / "system.crt"
    system.write_text("-----BEGIN CERTIFICATE-----\nSYSTEM\n-----END CERTIFICATE-----")  # (no newline at its end)
    (tmp_path / "ca").mkdir()
    shutil.copy(cert, tmp_path / "ca" / "ca.pem")
    bundle = runtime.trust_store(tmp_path / "ca", tmp_path / "trust", system)
    text = bundle.read_text()
    assert text.startswith("-----BEGIN CERTIFICATE-----\nSYSTEM\n-----END CERTIFICATE-----\n")
    assert text.endswith(cert.read_text()) and bundle.stat().st_mode & 0o777 == 0o644
    # No system bundle: the session CA alone; no session CA: nothing.
    assert runtime.trust_store(tmp_path / "ca", tmp_path / "trust2", tmp_path / "none").read_text() == cert.read_text()
    assert runtime.trust_store(tmp_path / "none", tmp_path / "trust3", system) is None


def test_environment_names_the_bundle_and_both_folders(tmp_path):
    (tmp_path / "ca").mkdir()
    (tmp_path / "ca" / "ca.pem").write_text("cert")
    bundle = tmp_path / "trust" / "ca-bundle.pem"
    config = {"port": 8787, "proxy_port": 8788, "data": "/var/lib/artex"}
    env = runtime.environment(config, ca_dir=tmp_path / "ca", bundle=bundle)
    assert env["SSL_CERT_FILE"] == env["CURL_CA_BUNDLE"] == env["REQUESTS_CA_BUNDLE"] == env["GIT_SSL_CAINFO"] == \
        str(bundle)
    assert env["SSL_CERT_DIR"] == f"/etc/ssl/certs:{tmp_path / 'ca'}"
    assert env["NODE_EXTRA_CA_CERTS"] == str(tmp_path / "ca" / "ca.pem")
    # No bundle could be made: the system's, and the folder still holds the session CA.
    env = runtime.environment(config, ca_dir=tmp_path / "ca")
    assert env["SSL_CERT_FILE"] == "/etc/ssl/certs/ca-certificates.crt" and "CURL_CA_BUNDLE" not in env
    assert "GIT_SSL_CAINFO" not in env
    assert "SSL_CERT_FILE" not in runtime.environment(config, ca_dir=tmp_path / "none")


class TLSServer:
    """A TLS server on 127.0.0.1 with a certificate of CA (for 127.0.0.1): answers "hello" once per connection."""

    def __init__(self, folder, ca, key):
        leaf_key, csr, leaf = folder / "leaf.key", folder / "leaf.csr", folder / "leaf.pem"
        subprocess.run([OPENSSL, "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-subj",
                        "/CN=127.0.0.1", "-keyout", str(leaf_key), "-out", str(csr)], check=True, capture_output=True)
        (folder / "ext").write_text("subjectAltName=IP:127.0.0.1\n")
        subprocess.run([OPENSSL, "x509", "-req", "-in", str(csr), "-CA", str(ca), "-CAkey", str(key),
                        "-CAcreateserial", "-days", "2", "-extfile", str(folder / "ext"), "-out", str(leaf)],
                       check=True, capture_output=True)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(leaf, leaf_key)
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                connection, _ = self.listener.accept()
            except OSError:
                return
            try:
                with self.context.wrap_socket(connection, server_side=True) as tls:
                    tls.recv(4096)
                    tls.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 5\r\n\r\nhello")
            except (OSError, ssl.SSLError):
                pass

    def close(self):
        self.listener.close()


CLIENT = """import sys, urllib.request
try:
    print(urllib.request.urlopen(sys.argv[1], timeout=10).read().decode())
except Exception as exc:
    print("FAILED", exc)
"""


@needs_openssl
def test_python_trusts_the_session_ca_by_the_folder_alone_and_by_the_bundle(tmp_path):
    """The real thing, with this host's OpenSSL: Python's urllib (OpenSSL's default paths, as curl's and nmap's) trusts
    a server of the session CA by SSL_CERT_DIR alone (capture on: ARTEX's CA in SSL_CERT_FILE) and by the bundle."""
    ca_cert, ca_key = make_ca(tmp_path / "made")
    other, _ = make_ca(tmp_path / "other", "/CN=ARTEX's own CA")
    folder, policy = artex.trust_files(ca_cert.read_bytes(), tmp_path / "artex-ca", tmp_path / "artex-policy")
    system = Path("/etc/ssl/certs/ca-certificates.crt")
    bundle = runtime.trust_store(folder, tmp_path / "trust", system if system.is_file() else tmp_path / "none")
    server = TLSServer(tmp_path, ca_cert, ca_key)
    script = tmp_path / "client.py"
    script.write_text(CLIENT)
    url = f"https://127.0.0.1:{server.port}/"
    base = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}

    def fetch(env):
        return subprocess.run([sys.executable, "-I", str(script), url], env={**base, **env}, capture_output=True,
                              text=True, timeout=60).stdout.strip()
    try:
        made = runtime.environment({"port": 1, "proxy_port": 2, "data": str(tmp_path / "d")}, ca_dir=folder,
                                   bundle=bundle)
        tls = {k: v for k, v in made.items() if k in ("SSL_CERT_FILE", "SSL_CERT_DIR")}
        assert fetch(tls) == "hello"
        # Capture on: ARTEX's worker gets its own CA in SSL_CERT_FILE; SSL_CERT_DIR still holds the session CA.
        assert fetch({**tls, "SSL_CERT_FILE": str(other)}) == "hello"
        # Without the hash link (before this change) the same fails: the test proves the link, not luck.
        (folder / f"{runtime.subject_hash(ca_cert.read_bytes())}.0").unlink()
        assert fetch({**tls, "SSL_CERT_FILE": str(other)}).startswith("FAILED")
    finally:
        server.close()


def test_mounts_add_the_ca_folder_and_chromium_s_policy_read_only(tmp_path):
    found = artex.mounts(None, tmp_path, tmp_path / "artex-ca", tmp_path / "artex-policy")
    assert (tmp_path / "artex-ca", "/sandbox-artex/ca", "ro") in found
    assert (tmp_path / "artex-policy", "/etc/chromium/policies/managed", "ro") in found
    assert all(mode == "ro" for _, _, mode in found)
    assert not any(target == artex.POLICY_MOUNT for _, target, _ in artex.mounts(None, tmp_path, tmp_path / "ca"))
