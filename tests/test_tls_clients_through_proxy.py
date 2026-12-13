"""Not only curl (user 2026-12-12: "alle Tools sollen auch bei self-signed oder revoked die Meldungen bekommen und dann
entscheiden"): the mirror is at the TLS layer, so every client that checks a certificate sees the failure it would see
without the proxy - its own certificate error, never a reset or an EOF - and then decides itself: its own insecure switch
(curl -k, wget --no-check-certificate, git http.sslVerify=false, openssl s_client without -verify_return_error, Python's
unverified context, Node's rejectUnauthorized=false) works, and untrusted-certs@HOST=allow makes it work without one.
The matrix: every client installed here x self-signed, expired, wrong name, unknown issuer, revoked. A client that is not
installed here is skipped (pytest -rs lists them; `requests` is not installed in this environment)."""
import re
import shutil
import ssl
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from revocation_pki import Responder, RevokingAuthority, server_context  # noqa: E402
from test_proxy import GitHandler, Handler, git, serve  # noqa: E402
from test_upstream_certificates import make_proxy, world  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")

KINDS = ["self-signed", "expired", "wrong-name", "unknown-issuer", "revoked"]
HOST = "localhost"
HI = '"path": "/hi"'
# what a client says of a certificate it does not accept; and what it would say of a connection that was cut instead
NEVER = re.compile(r"reset by peer|ECONNRESET|SSL_ERROR_SYSCALL|unexpected eof|EOF occurred|handshake failure|Empty reply",
                   re.I)


class Both(GitHandler):
    """GET /hi (JSON), and the Git smart HTTP of /repo.git."""
    protocol_version = "HTTP/1.0"

    def do_GET(self):
        if self.path.startswith("/repo.git"):
            self.handle_git()
        else:
            Handler.do_GET(self)

    do_POST = GitHandler.handle_git


def kind_world(world, kind):
    """(world, port): a server for HOST whose certificate fails as KIND, the proxy's checks of it, and a Git repository."""
    authority = RevokingAuthority(world["tmp"] / "matrix")
    responder = None
    trusted = world["upstream"]
    if kind == "self-signed":
        certificate, key = authority.certificate(HOST, [HOST])
    else:
        ca = authority.private_ca()
        if kind != "unknown-issuer":  # (the other kinds are judged once the issuer is known: the CA is the proxy's)
            trusted = ssl.create_default_context(cafile=str(ca))
        if kind == "expired":
            certificate, key = authority.leaf(HOST, [HOST], dates=("20200101000000Z", "20200102000000Z"))
        elif kind == "wrong-name":
            certificate, key = authority.leaf("other.test", ["other.test"])
        elif kind == "revoked":
            responder = Responder(authority)
            certificate, key = authority.leaf(HOST, [HOST], ocsp=responder.ocsp_url)
            authority.revoke(certificate)
        else:
            certificate, key = authority.leaf(HOST, [HOST])
    root = world["tmp"] / "gitserver"
    (root / "repo.git").mkdir(parents=True)
    git("init", "--bare", "-q", "-b", "main", str(root / "repo.git"))
    git("config", "http.receivepack", "true", cwd=root / "repo.git")
    work = world["tmp"] / "gitwork"
    work.mkdir()
    git("init", "-q", "-b", "main", cwd=work)
    (work / "README.md").write_text("hello\n")
    git("add", ".", cwd=work)
    git("-c", "user.name=T", "-c", "user.email=t@example.org", "commit", "-q", "-m", "first", cwd=work)
    git("push", "-q", str(root / "repo.git"), "main", cwd=work)
    server = serve(type("H", (Both,), {"root": root}), server_context(certificate, key))
    world["responder"] = responder
    return {**world, "upstream": trusted}, server.server_address[1]


def clean_env(tmp):
    return {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(tmp), "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}


def run(argv, tmp, stdin=None, env=None):
    done = subprocess.run(argv, capture_output=True, text=True, timeout=60, cwd=tmp, input=stdin,
                          env={**clean_env(tmp), **(env or {})})
    return done.returncode, done.stdout, done.stderr


# --- one function per client: (exit code, stdout, stderr) of fetching /hi (git: cloning /repo.git) -------------------

def curl(port, ca, insecure, tmp):
    return run(["curl", "-sS", "--max-time", "30", "--cacert", str(ca), *(["-k"] if insecure else []),
                f"https://{HOST}:{port}/hi"], tmp)


def wget(port, ca, insecure, tmp):
    return run(["wget", "-nv", "-O", "-", "--timeout=30", "--tries=1", "--ca-certificate", str(ca),
                *(["--no-check-certificate"] if insecure else []), f"https://{HOST}:{port}/hi"], tmp)


def git_clone(port, ca, insecure, tmp):
    target = tmp / f"clone-{'k' if insecure else 'v'}"
    shutil.rmtree(target, ignore_errors=True)
    code, out, err = run(["git", "-c", f"http.sslCAInfo={ca}", *(["-c", "http.sslVerify=false"] if insecure else []),
                          "clone", "-q", f"https://{HOST}:{port}/repo.git", str(target)], tmp)
    return code, ("CLONED" if (target / "README.md").is_file() else out), err


def s_client(port, ca, insecure, tmp):
    request = f"GET /hi HTTP/1.1\r\nHost: {HOST}\r\nConnection: close\r\n\r\n"
    return run(["openssl", "s_client", "-connect", f"{HOST}:{port}", "-servername", HOST, "-CAfile", str(ca),
                "-verify_hostname", HOST, "-ign_eof", *([] if insecure else ["-verify_return_error"])], tmp, stdin=request)


PYTHON_CLIENT = """
import ssl, sys, urllib.request
ca, url, insecure = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
context = ssl._create_unverified_context() if insecure else ssl.create_default_context(cafile=ca)
print(urllib.request.urlopen(url, context=context, timeout=30).read().decode())
"""


def python_urllib(port, ca, insecure, tmp):
    return run([sys.executable, "-I", "-c", PYTHON_CLIENT, str(ca), f"https://{HOST}:{port}/hi", "1" if insecure else "0"], tmp)


REQUESTS_CLIENT = """
import sys, requests
ca, url, insecure = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
print(requests.get(url, verify=False if insecure else ca, timeout=30).text)
"""


def python_requests(port, ca, insecure, tmp):
    return run([sys.executable, "-I", "-c", REQUESTS_CLIENT, str(ca), f"https://{HOST}:{port}/hi", "1" if insecure else "0"],
               tmp)


NODE_CLIENT = """
const https = require('https'), fs = require('fs');
const [ca, port, insecure] = process.argv.slice(1);
https.get({host: 'localhost', port: +port, path: '/hi', ca: fs.readFileSync(ca), rejectUnauthorized: insecure !== '1'},
  res => { let d = ''; res.on('data', c => d += c); res.on('end', () => console.log(d)); })
  .on('error', e => { console.error('node:', e.code, e.message); process.exit(1); });
"""


def node(port, ca, insecure, tmp):
    return run(["node", "-e", NODE_CLIENT, str(ca), str(port), "1" if insecure else "0"], tmp)


def has_requests():
    return subprocess.run([sys.executable, "-I", "-c", "import requests"], capture_output=True).returncode == 0


# client -> (function, installed, the words of the failure it must say when it does not accept the certificate)
CLIENTS = {
    "curl": (curl, bool(shutil.which("curl")), r"certificate|SSL"),
    "wget": (wget, bool(shutil.which("wget")), r"certificate|cannot verify|verif"),
    "git": (git_clone, bool(shutil.which("git")), r"certificate|SSL"),
    "openssl s_client": (s_client, bool(shutil.which("openssl")), r"verify error|Verification"),
    "python urllib": (python_urllib, True, r"CERTIFICATE_VERIFY_FAILED|certificate verify failed"),
    "python requests": (python_requests, has_requests(), r"CERTIFICATE_VERIFY_FAILED|certificate verify failed|SSLError"),
    "node": (node, bool(shutil.which("node")), r"CERT|certificate|UNABLE_TO_VERIFY|SELF_SIGNED|ERR_TLS"),
}


def client_params():
    return [pytest.param(name, marks=[] if installed else [pytest.mark.skip(reason=f"{name} is not installed here")])
            for name, (_, installed, _) in CLIENTS.items()]


def fetched(name, outcome):
    """Whether OUTCOME (exit code, stdout, stderr) of client NAME is the page /hi (or the clone)."""
    code, out, _ = outcome
    return (code == 0 or name == "openssl s_client") and (HI in out or (name == "git" and "CLONED" in out))


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", client_params())
def test_the_client_fails_with_its_own_certificate_error_and_works_with_its_own_switch(world, name, kind, tmp_path):
    function, _, words = CLIENTS[name]
    new, port = kind_world(world, kind)
    proxy = make_proxy(new, port)
    try:
        plain = function(proxy.port, world["ca"], False, tmp_path)
        assert not fetched(name, plain), f"{name} accepted a {kind} certificate: {plain}"
        said = plain[2] + plain[1]
        assert re.search(words, said, re.I), f"{name} did not say its certificate error for {kind}: {plain}"
        assert not NEVER.search(said), f"{name} saw a cut connection, not a certificate error, for {kind}: {plain}"
        insecure = function(proxy.port, world["ca"], True, tmp_path)
        assert fetched(name, insecure), f"{name} with its insecure switch failed for {kind}: {insecure}"
        records = proxy.records(until=lambda r: r.get("event") == "http")
        assert any(r.get("event") == "tls-upstream-failed" and r.get("mirrored") for r in records)
        assert any(r.get("event") == "http" and r.get("upstream_certificate", {}).get("mirrored") for r in records), \
            "the request of the client that does not check is inspected like any"
        if kind == "revoked":
            assert any("revoked" in str(r.get("why", "")) for r in records if r.get("event") == "tls-upstream-failed")
    finally:
        proxy.close()


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", client_params())
def test_untrusted_certs_allow_makes_every_client_work_without_its_switch(world, name, kind, tmp_path):
    function, _, _ = CLIENTS[name]
    new, port = kind_world(world, kind)
    proxy = make_proxy(new, port, {"decide": {f"untrusted-certs@{HOST}": "allow"}})
    try:
        outcome = function(proxy.port, world["ca"], False, tmp_path)
        assert fetched(name, outcome), f"{name} without its switch failed for {kind} though it was allowed: {outcome}"
        records = proxy.records(until=lambda r: r.get("event") == "http")
        assert any(r.get("upstream_certificate", {}).get("allowed") for r in records)
        assert not [r for r in records if r.get("event") == "tls-upstream-failed"]
    finally:
        proxy.close()


@pytest.mark.parametrize("name", client_params())
def test_a_certificate_that_verifies_and_is_not_revoked_works_for_every_client(world, name, tmp_path):
    """The matrix's control: nothing is mirrored for a good certificate, whatever the client."""
    function, _, _ = CLIENTS[name]
    authority = RevokingAuthority(world["tmp"] / "control")
    ca = authority.private_ca()
    responder = Responder(authority)
    certificate, key = authority.leaf(HOST, [HOST], ocsp=responder.ocsp_url)
    root = world["tmp"] / "gitserver"
    (root / "repo.git").mkdir(parents=True)
    git("init", "--bare", "-q", "-b", "main", str(root / "repo.git"))
    work = world["tmp"] / "gitwork"
    work.mkdir()
    git("init", "-q", "-b", "main", cwd=work)
    (work / "README.md").write_text("hello\n")
    git("add", ".", cwd=work)
    git("-c", "user.name=T", "-c", "user.email=t@example.org", "commit", "-q", "-m", "first", cwd=work)
    git("push", "-q", str(root / "repo.git"), "main", cwd=work)
    server = serve(type("H", (Both,), {"root": root}), server_context(certificate, key))
    proxy = make_proxy({**world, "upstream": ssl.create_default_context(cafile=str(ca))}, server.server_address[1])
    try:
        outcome = function(proxy.port, world["ca"], False, tmp_path)
        assert fetched(name, outcome), outcome
        assert not [r for r in proxy.records() if r.get("event") == "tls-upstream-failed"]
    finally:
        proxy.close()
