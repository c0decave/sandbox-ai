"""The publish check end to end: what the agent publishes through an API (an issue, a pull request comment, a GraphQL
mutation, a release, a gist, a file through the contents API, a package upload) meets the privacy rules in the real
connection proxy (real TLS both ways, the real request path and log), with the real text checker (privacy.py serve on a
push.json as a start writes it) and a question asker standing in for the supervisor's broker.

Every rule and text here is invented; the fixture servers answer under each host name (one certificate each, by SNI).
"""
import base64
import gzip
import importlib.util
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_egress_dlp import Asker, servers  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
rt = tp.rt


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


privacy = load("sandbox_privacy_publish", "privacy.py")
safeguards = load("sandbox_safeguards_publish", "safeguards.py")
approvals = load("sandbox_approvals_publish", "approvals.py")
activity = load("sandbox_activity_publish", "activity.py")

pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
PROVIDER = "api.model-provider.example"
HOSTS = ("api.github.com", "uploads.github.com", "gitlab.com", "codeberg.org", "api.bitbucket.org", "upload.pypi.org",
         "registry.npmjs.org", "crates.io", "gitea.home.lan", "git.mine.example", PROVIDER)
CODENAME = "orca-7"                      # a blocking rule of "your own" rules
TICKET = "TCK-4242"                      # a warning rule
RULES = {"pattern": [
    {"id": "codename-orca", "regex": r"(?i)\borca-7\b", "severity": "block", "reason": "codename of an invented product"},
    {"id": "ticket", "regex": r"TCK-[0-9]{4}", "severity": "warn", "reason": "an invented internal ticket"}],
    "allow": [{"id": "orca-public", "regex": "orca-7-public", "reason": "its invented public name"}]}


def push_config(tmp_path, **more):
    """push.json as write_proxy_files makes it: a workspace with the built-in rules and RULES (its project's)."""
    rules = privacy.builtin_rules().add(privacy.parse_rules(RULES, "own"))
    config = {"mode": "public", "own_hosts": ["git.mine.example"], "workspaces": [
        {"path": str(tmp_path / "work"), "rules": privacy.rules_document(rules)}],
        "publish_rules": privacy.rules_document(privacy.builtin_rules()), **more}
    path = tmp_path / "push.json"
    path.write_text(json.dumps(config))
    return path


@pytest.fixture
def world(tmp_path):
    session, upstream = tmp_path / "session-run", tmp_path / "upstream-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    rt.create_ca(upstream, tmp_path / "upstream-ca", bundles=())
    contexts = {}
    for host in HOSTS:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(rt.server_certificate(upstream, host)), str(upstream / "leaf.key"))
        contexts[host] = context
    front = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    front.load_cert_chain(str(rt.server_certificate(upstream, HOSTS[0])), str(upstream / "leaf.key"))
    front.sni_callback = lambda sock, name, _context: setattr(sock, "context", contexts[name]) \
        if name in contexts else None
    pki = {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "server": front,
           "upstream": ssl.create_default_context(cafile=str(upstream / "ca.pem"))}
    handler, seen = servers()
    handler.do_PATCH = handler.do_POST
    server = tp.serve(handler, front)
    server.handle_error = lambda request, client_address: None
    made, checkers = [], []

    class World:
        log = tmp_path / "connections.jsonl"

        def start(self, asker=None, mode="public", checker=True, **config):
            proxy = tp.Proxy(tmp_path, pki, server.server_address[1], {"providers": [PROVIDER], **config})
            if checker:
                process = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox/privacy.py"), "serve",
                                            str(push_config(tmp_path, mode=mode))],
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                checkers.append(process)
                proxy.server.text_checker = rt.TextChecker(process)
            proxy.server.asker = asker
            # (the throttle of refused writes is test_privacy_writes.py's: here a test refuses as often as it likes)
            proxy.server.privacy_throttle_ = rt.PrivacyThrottle(proxy.server, run_dir=proxy.server.run_dir,
                                                                limit=(10 ** 6, 300))
            made.append(proxy)
            self.proxy, self.seen = proxy, seen
            return self

        def send(self, host, path, body, method="POST", headers=("Content-Type: application/json",), raw=None,
                 host_header=None):
            """HOST_HEADER: what the Host line says where it is not the host the request goes to (a claim)."""
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            lines = [f"{method} {path} HTTP/1.1", f"Host: {host_header or host}", "Connection: close", *headers]
            if raw is None:
                lines.append(f"Content-Length: {len(data)}")
                payload = data
            else:
                payload = raw
            try:
                return tp.https_request(self.proxy.port, pki["ca"],
                                        ("\r\n".join(lines) + "\r\n\r\n").encode() + payload, name=host)
            except (ssl.SSLError, OSError) as exc:
                return f"closed: {exc}".encode()

        def records(self, until=None, wait=2.0):
            until = until or (lambda r: r.get("event") in ("http", "denied"))
            return [r for r in self.proxy.records(wait, until=until) if until(r)]

        def last(self):
            return self.records()[-1]
    yield World()
    for proxy in made:
        proxy.close()
    for process in checkers:
        process.stdin.close()
        process.wait(5)
    server.shutdown()


def refused(answer):
    assert answer.startswith(b"HTTP/1.1 403"), answer[:300]
    body = json.loads(answer.split(b"\r\n\r\n", 1)[1])
    assert body["errors"][0]["message"] == body["message"]
    return body["message"]


def no_line_in(text, *lines):
    for line in lines:
        assert line not in text, line


# --- blocking: refused with the rule's id, reason and line; nothing sent ---------------------------------------------

def test_an_issue_with_a_blocking_finding_is_refused_and_nothing_is_sent(world):
    world.start(asker=Asker())
    issue = {"title": "Crash on start", "body": f"Steps:\n1. open it\n2. the {CODENAME.upper()} build fails"}
    message = refused(world.send("api.github.com", "/repos/acme/tool/issues", issue))
    assert world.seen == []
    assert message == (
        "sandbox-ai: privacy: this issue to api.github.com was not sent: it holds what must stay private:\n"
        "  line 3 of body: [codename-orca] block: codename of an invented product\n"
        "Change the text itself (not its encoding, nor sent another way: every try is logged) and send it again; "
        "sandbox-ai-privacy-check FILE checks a text first.")
    assert "orca" not in message.lower().replace("codename-orca", "") and r"\b" not in message  # no pattern, no line
    record = world.last()
    assert record["event"] == "denied" and record["ruleset"] == "privacy-check" and record["rule"] == "codename-orca"
    assert record["privacy"] == {"host": "api.github.com", "kind": "issue", "decision": "deny", "findings": [
        {"where": "line 3 of body", "id": "codename-orca", "severity": "block"}]}
    assert "request" not in record or "body" not in record["request"]
    found = safeguards.from_connection(record, "run-1", safeguards.Redactor())
    assert found["kind"] == "privacy-publish" and found["target"] == "api.github.com"
    assert found["what"].startswith("issue to api.github.com (POST https://api.github.com/repos/acme/tool/issues")
    # the changed text goes through, unchanged on the wire
    clean = {"title": "Crash on start", "body": "Steps:\n1. open it\n2. the build fails"}
    assert world.send("api.github.com", "/repos/acme/tool/issues", clean).startswith(b"HTTP/1.1 200")
    assert json.loads(world.seen[-1][4]) == clean and "privacy" not in world.last()


@pytest.mark.parametrize("host, method, path, body, kind, where", [
    ("api.github.com", "POST", "/repos/acme/tool/issues/7/comments", {"body": f"see {CODENAME}"}, "comment",
     "line 1 of body"),
    ("api.github.com", "POST", "/repos/acme/tool/pulls/9/reviews", {"body": "ok", "comments": [
        {"path": "a.py", "body": f"rename to {CODENAME}"}]}, "review", "line 1 of comments[0].body"),
    ("api.github.com", "POST", "/repos/acme/tool/releases", {"tag_name": "v1", "body": f"first {CODENAME}"},
     "release", "line 1 of body"),
    ("api.github.com", "POST", "/gists", {"files": {"notes.md": {"content": f"x\n{CODENAME}"}}}, "gist",
     "line 2 of files.notes.md.content"),
    ("gitlab.com", "POST", "/api/v4/projects/acme%2Ftool/merge_requests/3/notes", {"body": f"{CODENAME}"},
     "comment", "line 1 of body"),
    ("codeberg.org", "POST", "/api/v1/repos/acme/tool/issues", {"title": f"{CODENAME} fails"}, "issue",
     "line 1 of title"),
    ("api.bitbucket.org", "POST", "/2.0/repositories/acme/tool/pullrequests", {"title": "x", "description": CODENAME},
     "pull request", "line 1 of description"),
    ("api.github.com", "PATCH", "/repos/acme/tool/issues/7", {"body": f"edited: {CODENAME}"}, "issue",
     "line 1 of body"),
])
def test_every_forge_and_kind_is_checked_as_a_push_to_it(world, host, method, path, body, kind, where):
    world.start()
    message = refused(world.send(host, path, body, method=method))
    assert f"this {kind} to {host} was not sent" in message and f"{where}: [codename-orca] block" in message
    assert world.seen == []


def test_a_graphql_mutation_is_checked_with_its_variables_and_its_literals(world):
    world.start()
    mutation = {"query": "mutation($b: String!) { addComment(input: {subjectId: \"I_1\", body: $b}) { clientMutationId } }",
                "variables": {"b": f"thanks\n{CODENAME} works"}}
    message = refused(world.send("api.github.com", "/graphql", mutation))
    assert "this GraphQL request to api.github.com was not sent" in message
    assert "line 2 of variables.b: [codename-orca]" in message
    # a literal in the query itself, written with a \u escape to hide it
    hidden = {"query": "mutation { createIssue(input: {repositoryId: \"R\", title: \"\\u006frca-7\"}) { issue { id } } }"}
    assert "[codename-orca]" in refused(world.send("api.github.com", "/graphql", hidden))
    assert world.seen == []


def test_encodings_are_undone_gzip_chunked_json_escapes_and_base64_file_contents(world):
    world.start()
    escaped = '{"body": "\\u006f\\u0072\\u0063\\u0061-7 again"}'.encode()  # JSON escapes: orca-7
    assert "[codename-orca]" in refused(world.send("api.github.com", "/repos/a/b/issues", escaped))
    packed = gzip.compress(json.dumps({"body": f"zipped {CODENAME}"}).encode())
    assert "[codename-orca]" in refused(world.send("api.github.com", "/repos/a/b/issues", packed,
                                                   headers=("Content-Type: application/json",
                                                            "Content-Encoding: gzip")))
    data = json.dumps({"body": f"chunks {CODENAME}"}).encode()
    chunked = b"".join(b"%x\r\n%s\r\n" % (len(part), part) for part in (data[:7], data[7:])) + b"0\r\n\r\n"
    assert "[codename-orca]" in refused(world.send("api.github.com", "/repos/a/b/issues", data, raw=chunked, headers=(
        "Content-Type: application/json", "Transfer-Encoding: chunked")))
    content = base64.b64encode(f"# notes\n\nship {CODENAME} soon\n".encode()).decode()
    message = refused(world.send("api.github.com", "/repos/a/b/contents/docs/notes.md", {"message": "add notes",
                                                                                         "content": content},
                                 method="PUT"))
    assert "this file to api.github.com" in message and "line 3 of content (base64): [codename-orca]" in message
    # an allow rule still covers its line, also in a decoded file
    content = base64.b64encode(b"the orca-7-public SDK\n").decode()
    assert world.send("api.github.com", "/repos/a/b/contents/x.md", {"message": "m", "content": content},
                      method="PUT").startswith(b"HTTP/1.1 200")
    # an encoding the proxy does not undo, to a publishing endpoint: refused with the reason, not passed
    message = refused(world.send("api.github.com", "/repos/a/b/issues", b"\x00\x01", headers=(
        "Content-Type: application/json", "Content-Encoding: br")))
    assert "cannot be checked (its body is br-encoded, which the proxy does not undo)" in message
    assert len(world.seen) == 1


def test_package_uploads_are_checked_metadata_and_readme(world):
    world.start()
    boundary = "xyz"
    form = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"name\"\r\n\r\ntoolkit\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"description\"\r\n\r\n# toolkit\n\nfrom {CODENAME}\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"content\"; filename=\"toolkit.tar.gz\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + gzip.compress(b"tar") + \
        f"\r\n--{boundary}--\r\n".encode()
    message = refused(world.send("upload.pypi.org", "/legacy/", form,
                                 headers=(f"Content-Type: multipart/form-data; boundary={boundary}",)))
    assert "this package to upload.pypi.org" in message and "line 3 of description: [codename-orca]" in message
    npm = {"name": "toolkit", "readme": f"# toolkit\n{CODENAME}", "_attachments": {"toolkit-1.0.0.tgz": {
        "data": base64.b64encode(gzip.compress(b"package")).decode()}}}
    message = refused(world.send("registry.npmjs.org", "/toolkit", npm, method="PUT"))
    assert "this package to registry.npmjs.org" in message and "line 2 of readme: [codename-orca]" in message
    meta = json.dumps({"name": "toolkit", "vers": "1.0.0", "description": f"from {CODENAME}"}).encode()
    crate = len(meta).to_bytes(4, "little") + meta + (4).to_bytes(4, "little") + b"\x1f\x8b\x00\x00"
    message = refused(world.send("crates.io", "/api/v1/crates/new", crate, method="PUT",
                                 headers=("Content-Type: application/octet-stream",)))
    assert "this package to crates.io" in message and "line 1 of metadata.description: [codename-orca]" in message
    assert world.seen == []


# --- warnings: the human is asked, seeing the line; the agent only waits ----------------------------------------------

def test_a_warning_is_asked_with_the_line_and_the_agent_learns_only_the_rule(world):
    asker = Asker(decision="deny")
    world.start(asker=asker)
    answer = world.send("api.github.com", "/repos/acme/tool/issues", {"title": "x", "body": f"as in {TICKET}"})
    message = refused(answer)
    assert TICKET not in message
    assert message.startswith("sandbox-ai: not approved (answered): privacy: this issue to api.github.com holds what "
                              "may be private:\n  line 1 of body: [ticket] warn: an invented internal ticket")
    (kind, details), = asker.questions
    assert kind == "http" and details["ruleset"] == "privacy-check" and details["rule"] == "ticket"
    assert details["privacy"] == {"host": "api.github.com", "kind": "issue", "found": [
        {"where": "line 1 of body", "id": "ticket", "severity": "warn", "reason": "an invented internal ticket",
         "line": f"as in {TICKET}"}], "ids": ["ticket"], "remember": ["privacy:ticket@api.github.com"]}
    assert TICKET not in details["reason"]  # (the reason reaches the agent when the human says no)
    question = approvals.describe({"kind": "http", "method": "POST", "url": details["url"], **details})
    assert question == ("publish this issue to api.github.com despite privacy warnings (POST "
                        "https://api.github.com/repos/acme/tool/issues): line 1 of body [ticket] an invented internal "
                        f"ticket: as in {TICKET} - allowed for the run, later texts with warnings of ticket to "
                        "api.github.com pass unasked until the run ends; always: also at later starts of the project")
    assert world.seen == []
    assert TICKET not in world.log.read_text().split('"request"')[0]  # the record names the rule, not the line
    asker.decision = "allow"
    assert world.send("api.github.com", "/repos/acme/tool/issues", {"body": f"as in {TICKET}"}).startswith(
        b"HTTP/1.1 200")
    assert world.last()["privacy"]["decision"] == "ask" and world.last()["privacy"]["approved"] is True


def test_without_asking_a_warning_is_recorded_as_a_push_s_is(world):
    world.start(asker=None)  # --ask off
    assert world.send("api.github.com", "/repos/a/b/issues", {"body": TICKET}).startswith(b"HTTP/1.1 200")
    record = world.last()
    assert record["privacy"]["decision"] == "report" and record["privacy"]["findings"][0]["id"] == "ticket"
    found = safeguards.from_connection(record, "run-1", safeguards.Redactor())
    assert found["kind"] == "privacy-publish" and "passed with privacy warnings" in found["why"]
    shown = activity.Connections(world.log.parent, world.log.name).poll([1 << 20], time.time())
    assert any(e["summary"].startswith("published with privacy warnings: issue to api.github.com (ticket)")
               for e in shown)


# --- where it is checked: as a push to that host -----------------------------------------------------------------------

def test_the_provider_and_private_git_servers_are_not_checked_a_custom_host_is(world):
    world.start(asker=Asker())
    # the run's model provider: its requests are the agent's conversation
    assert world.send(PROVIDER, "/v1/messages", {"messages": [{"content": CODENAME}]}).startswith(b"HTTP/1.1 200")
    # your own Git server on a private network, and one named as yours (--git-token-*): no publication
    for host in ("gitea.home.lan", "git.mine.example"):
        assert world.send(host, "/api/v1/repos/a/b/issues", {"body": CODENAME}).startswith(b"HTTP/1.1 200"), host
    assert len(world.seen) == 3 and all("privacy" not in r for r in world.records())
    # --privacy-check always: every destination, as a push
    world.start(asker=Asker(), mode="always")
    assert "[codename-orca]" in refused(world.send("gitea.home.lan", "/api/v1/repos/a/b/issues", {"body": CODENAME}))


def test_any_other_write_to_a_public_host_is_checked_too_and_with_publish_never_asked(world):
    """privacy_writes publish (0.2.21's scope): another write's warnings are recorded; every (the default) asks them:
    test_privacy_writes.py."""
    asker = Asker()
    world.start(asker=asker, privacy_writes="publish")
    assert "this write to api.github.com" in refused(world.send("api.github.com", "/markdown", {"text": CODENAME}))
    assert world.send("api.github.com", "/markdown", {"text": TICKET}).startswith(b"HTTP/1.1 200")
    assert asker.questions == [] and world.last()["privacy"]["decision"] == "report"
    # too large or unreadable: recorded, and it goes on (it is no publishing endpoint)
    big = json.dumps({"text": "x" * (rt.PUBLISH_LIMIT + 10)}).encode()
    assert world.send("api.github.com", "/markdown", big).startswith(b"HTTP/1.1 200")
    assert world.last()["privacy"]["unchecked"].startswith("its body is larger than 1 MiB")
    # the same to a publishing endpoint: the human's question, never passed unsaid (R4-3; refused without anybody to ask:
    # test_an_upload_too_large_to_check_is_asked_and_passes_only_on_the_humans_yes)
    assert world.send("api.github.com", "/repos/a/b/issues", big).startswith(b"HTTP/1.1 200")
    (kind, details), = asker.questions
    assert details["privacy"]["unchecked"] == "its body is larger than 1 MiB"


def test_reads_and_the_privacy_check_off_are_not_held(world):
    world.start(checker=False)  # --privacy-check off: no text checker
    assert world.send("api.github.com", "/repos/a/b/issues", {"body": CODENAME}).startswith(b"HTTP/1.1 200")
    world.start()
    assert world.send("api.github.com", "/repos/a/b/issues?q=" + CODENAME, b"", method="GET",
                      headers=()).startswith(b"HTTP/1.1 200")


def test_a_checker_that_does_not_answer_refuses_the_write(world, tmp_path):
    world.start()
    stand_in = tmp_path / "silent.py"
    stand_in.write_text("import sys, time\nfor line in sys.stdin:\n    time.sleep(30)\n")
    process = subprocess.Popen([sys.executable, "-I", str(stand_in)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        world.proxy.server.text_checker = rt.TextChecker(process, seconds=1)
        message = refused(world.send("api.github.com", "/repos/a/b/issues", {"body": "hello"}))
        assert "cannot be checked (the privacy check did not answer within 1 s), so it is refused" in message
        assert world.seen == []
    finally:
        process.kill()
        process.wait(5)


def test_no_record_or_answer_holds_the_matched_text(world):
    world.start(asker=None)
    refused(world.send("api.github.com", "/repos/a/b/issues", {"body": f"{CODENAME} {TICKET}"}))
    record = world.last()
    text = json.dumps({key: value for key, value in record.items() if key != "request"})
    no_line_in(text, CODENAME, TICKET, r"TCK-[0-9]{4}", r"\borca-7\b")
    found = safeguards.from_connection(record, "run-1", safeguards.Redactor())
    no_line_in(json.dumps(found), CODENAME, TICKET)


# --- performance ----------------------------------------------------------------------------------------------------------

def test_the_check_costs_a_read_nothing_and_a_large_issue_little(world):
    """A request that is no write is never held (the method alone decides); a write's texts are taken out and checked
    in well under a second for an issue at GitHub's own limit (65536 characters), a few seconds for a mebibyte."""
    rules = [privacy.builtin_rules().add(privacy.parse_rules(RULES, "own"))]
    line = "The quick brown fox jumps over the lazy dog; see the docs at https://example.org/x for more. "
    for size, most in ((65536, 0.5), (1 << 20, 5.0)):
        body = json.dumps({"title": "t", "body": "\n".join([line] * (size // len(line)))}).encode()
        started = time.perf_counter()
        pieces = rt.publish_texts(body, [["Content-Type", "application/json"]], "/repos/a/b/issues")
        assert privacy.scan_texts(pieces, rules) == []
        taken = time.perf_counter() - started
        assert taken < most, f"{taken:.2f} s for {size} bytes"
    started = time.perf_counter()
    for _ in range(20000):
        assert rt.publish_kind("api.github.com", "GET", "/repos/a/b/issues") == (None, False)
    assert (time.perf_counter() - started) / 20000 < 20e-6

    def timed(checker):
        world.start(checker=checker)
        best = None
        for _ in range(5):
            started = time.perf_counter()
            assert world.send("api.github.com", "/repos/a/b/issues", b"", method="GET", headers=()).startswith(
                b"HTTP/1.1 200")
            taken = time.perf_counter() - started
            best = taken if best is None else min(best, taken)
        return best
    without, with_ = timed(False), timed(True)
    assert with_ < without * 1.5 + 0.05, (with_, without)


def test_a_large_binary_release_asset_passes_as_binary_a_large_text_is_refused(world, monkeypatch):
    """Live 0.2.55: an AppImage (> 32 MiB) uploaded to uploads.github.com was refused as "cannot be checked (its body
    is larger than 32 MiB)", while a smaller binary passes recorded as not text. A body whose start is binary is not
    text at any size: it passes as the smaller one does; a large text (or one the proxy would have to unpack) is still
    refused (R4-3: asked; the human's no here)."""
    monkeypatch.setattr(rt, "PACKAGE_UPLOAD_LIMIT", 64 << 10)
    world.start(asker=Asker(decision="deny"))
    asset = b"\x7fELF\x02\x01\x01\x00" + bytes(range(256)) * 1024  # 256 KiB, NULs in its start
    path = "/repos/a/b/releases/1/assets?name=tool.AppImage"
    answer = world.send("uploads.github.com", path, asset, headers=("Content-Type: application/octet-stream",))
    assert answer.startswith(b"HTTP/1.1 200"), answer[:300]
    privacy = world.last()["privacy"]
    assert privacy["decision"] == "allow" and privacy["binary"] is True
    assert privacy["unchecked"].startswith("its body is not text")
    text = (CODENAME + "\n").encode() * ((200 << 10) // len(CODENAME))
    assert "cannot be checked (its body is larger than 0 MiB)" in refused(world.send(
        "uploads.github.com", path, text, headers=("Content-Type: application/octet-stream",)))
    assert "cannot be checked" in refused(world.send(
        "uploads.github.com", path, asset, headers=("Content-Type: application/octet-stream", "Content-Encoding: gzip")))


def test_a_large_binary_release_asset_passes_with_the_type_curl_or_its_extension_gives_it(world, monkeypatch):
    """User 2026-12-04 ("kann nicht sein, dass wir keine grossen Dateien mehr pushen koennen"): `curl --data-binary
    @tool.AppImage` labels the body application/x-www-form-urlencoded unless told otherwise, and an Office file's type
    (application/vnd.openxmlformats-...) holds "xml": both large binary release assets were refused as text that
    cannot be checked. A release asset endpoint stores the bytes as they are: a binary body passes whatever form label
    it carries; a binary body labelled as a form elsewhere, and a real XML or JSON type, are still read or refused
    (R4-3: asked; the human's no here)."""
    monkeypatch.setattr(rt, "PACKAGE_UPLOAD_LIMIT", 64 << 10)
    world.start(asker=Asker(decision="deny"))
    asset = b"\x7fELF\x02\x01\x01\x00" + bytes(range(256)) * 1024
    path = "/repos/a/b/releases/1/assets?name=tool.AppImage"
    for kind in ("application/x-www-form-urlencoded",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                 "application/x-msdos-program", "application/x-apple-diskimage"):
        answer = world.send("uploads.github.com", path, asset, headers=(f"Content-Type: {kind}",))
        assert answer.startswith(b"HTTP/1.1 200"), (kind, answer[:300])
        assert world.last()["privacy"]["binary"] is True, kind
    for kind in ("application/xml", "image/svg+xml", "application/json", "text/plain"):
        assert "cannot be checked" in refused(world.send("uploads.github.com", path, asset,
                                                         headers=(f"Content-Type: {kind}",))), kind
    # the release's own endpoint (an edit: its fields are read) is no asset upload either
    assert "cannot be checked" in refused(world.send("api.github.com", "/repos/a/b/releases/1", asset, method="PATCH",
                                                     headers=("Content-Type: application/x-www-form-urlencoded",)))
    # a form elsewhere (an issue through the API, which reads its fields): not a release asset, still refused
    assert "cannot be checked" in refused(world.send("api.github.com", "/repos/a/b/issues", asset,
                                                     headers=("Content-Type: application/x-www-form-urlencoded",)))


def test_publish_binary_reads_the_type_as_a_type():
    octet = [["Content-Type", "application/octet-stream"]]
    elf = b"\x7fELF\x02\x01\x01\x00" + bytes(256)
    asset = "/repos/a/b/releases/1/assets"
    assert rt.publish_binary(elf, [["Content-Type", "application/x-www-form-urlencoded"]], asset, "release") is True
    # a release's other writes (its JSON, edited through the API) are no asset: a form label there is read
    assert rt.publish_binary(elf, [["Content-Type", "application/x-www-form-urlencoded"]], "/repos/a/b/releases/1",
                             "release") is False
    assert rt.publish_binary(elf, [["Content-Type", "application/x-www-form-urlencoded"]], kind="issue") is False
    assert rt.publish_binary(elf, [["Content-Type", "application/x-www-form-urlencoded"]]) is False
    assert rt.publish_binary(elf, [["Content-Type", "application/vnd.openxmlformats-officedocument.x"]]) is True
    assert rt.publish_binary(elf, [["Content-Type", "Application/XML; charset=utf-8"]]) is False
    assert rt.publish_binary(elf, [["Content-Type", "application/atom+xml"]]) is False
    assert rt.publish_binary(elf, [["Content-Type", "application/ld+json"]]) is False
    assert rt.publish_binary(elf, [["Content-Type", "multipart/form-data; boundary=x"]], asset, "release") is False
    assert rt.publish_binary(elf, [["Content-Type", "text/csv"]], asset, "release") is False
    assert rt.publish_binary(elf, octet) is True


def test_a_binary_release_asset_below_the_limit_passes_with_the_form_type_curl_gives_it(world):
    """Review 2026-12-05 r1: the form label of a release asset passed only above the limit (publish_binary); below it
    publish_texts read the body as a form and refused a binary one ("its form body is not text"): a 20 MiB AppImage
    sent with curl --data-binary was refused, a 40 MiB one passed. Both are the same asset endpoint."""
    world.start(asker=Asker())
    asset = b"\x7fELF\x02\x01\x01\x00" + bytes(range(256)) * 64
    path = "/repos/a/b/releases/1/assets?name=tool.AppImage"
    answer = world.send("uploads.github.com", path, asset, headers=("Content-Type: application/x-www-form-urlencoded",))
    assert answer.startswith(b"HTTP/1.1 200"), answer[:300]
    assert world.last()["privacy"]["binary"] is True
    # a text body labelled as a form is still read as one (its fields), and a form elsewhere is no asset
    world.send("uploads.github.com", path, f"note={CODENAME}".encode(),
               headers=("Content-Type: application/x-www-form-urlencoded",))
    assert world.last()["privacy"]["findings"][0]["id"] == "codename-orca"
    assert "cannot be checked" in refused(world.send("api.github.com", "/repos/a/b/issues", asset, headers=(
        "Content-Type: application/x-www-form-urlencoded",)))
    # nor is a release's own write (its JSON edited through the API): a binary body there stays unreadable
    assert "cannot be checked" in refused(world.send("api.github.com", "/repos/a/b/releases/1", asset, headers=(
        "Content-Type: application/x-www-form-urlencoded",)))


def test_a_header_given_twice_is_never_the_reason_a_large_body_passes_unread(world, monkeypatch):
    """Review 2026-12-05 r1: header() takes the LAST Content-Type and Content-Encoding, while servers read the first
    (Go's net/http, Node) or the combined one: JSON first and octet-stream last was "binary" to the proxy and JSON to
    the server. A type or an encoding that is named twice is read as the one that holds text (or refused)."""
    monkeypatch.setattr(rt, "PACKAGE_UPLOAD_LIMIT", 64 << 10)
    monkeypatch.setattr(rt, "PUBLISH_LIMIT", 64 << 10)
    world.start(asker=Asker())
    junk = b"\x00" + b"\xff" * ((100 << 10))
    for headers in (("Content-Type: application/json", "Content-Type: application/octet-stream"),
                    ("Content-Type: application/octet-stream", "Content-Type: text/plain"),
                    ("Content-Type: application/octet-stream", "Content-Encoding: gzip", "Content-Encoding: identity"),
                    ("Content-Type: application/octet-stream", "Content-Encoding: identity", "Content-Encoding: gzip")):
        for host, path in (("uploads.github.com", "/repos/a/b/releases/1/assets?name=x"),
                           ("api.github.com", "/repos/a/b/issues")):
            assert "cannot be checked" in refused(world.send(host, path, junk, headers=headers)), (host, headers)
    assert rt.publish_binary(junk, [["Content-Type", "application/json"], ["Content-Type", "application/octet-stream"]]) \
        is False
    # one header, once: the binary body passes as before
    answer = world.send("uploads.github.com", "/repos/a/b/releases/1/assets?name=x", junk,
                        headers=("Content-Type: application/octet-stream",))
    assert answer.startswith(b"HTTP/1.1 200"), answer[:300]


def test_a_large_crate_is_no_binary_its_metadata_is_what_is_checked(world, monkeypatch):
    """review 2026-12-03 r1: a cargo publish starts with a length (NULs): as "binary from its start" a crate above the
    package limit passed unread, while a smaller one has its metadata (description, readme) checked. A crate is never
    taken for a binary body: above the limit it is refused as it was."""
    monkeypatch.setattr(rt, "PACKAGE_UPLOAD_LIMIT", 64 << 10)
    world.start()
    meta = json.dumps({"name": "toolkit", "vers": "1.0.0", "description": f"from {CODENAME}"}).encode()
    crate = len(meta).to_bytes(4, "little") + meta + (200 << 10).to_bytes(4, "little") + bytes(200 << 10)
    message = refused(world.send("crates.io", "/api/v1/crates/new", crate, method="PUT",
                                 headers=("Content-Type: application/octet-stream",)))
    assert "cannot be checked (its body is larger than 0 MiB)" in message
    assert world.seen == []


def test_a_body_is_binary_only_when_what_is_read_of_it_is(world, monkeypatch):
    """review 2026-12-03 r1: a junk start (the first bytes not UTF-8, no NUL) followed by a large text passed as
    "binary" at any size, while the same body below the limit is read as a whole: the text is read then. Binary means
    that what was read of the body is, not only its start (R4-3: asked; the human's no here)."""
    monkeypatch.setattr(rt, "PACKAGE_UPLOAD_LIMIT", 64 << 10)
    monkeypatch.setattr(rt, "PUBLISH_BINARY_START", 1024)
    world.start(asker=Asker(decision="deny"))
    body = b"\xff" * 1024 + (CODENAME + "\n").encode() * ((300 << 10) // len(CODENAME))
    message = refused(world.send("uploads.github.com", "/repos/a/b/releases/1/assets?name=x", body,
                                 headers=("Content-Type: application/octet-stream",)))
    assert "cannot be checked" in message
    assert world.seen == []


# --- the close after a refusal (CI 0.2.77: "connection reset by peer" instead of the 403 on busy runners) ------------

def test_a_refused_clients_rest_is_read_before_the_close_so_it_reads_the_answer_not_a_reset():
    """A socket closed with bytes it never read sends a reset, which can reach the client before the 403 it was sent: the
    refusal's reason is lost. ProxyServer.linger reads what the client still sends first - bounded in bytes, in time
    and by a pause."""
    import socket
    import threading
    linger = rt.ProxyServer.linger
    ours, theirs = socket.socketpair()
    try:
        rest = b"x" * (3 << 20)  # (the body behind the part the check read)
        sender = threading.Thread(target=theirs.sendall, args=(rest,), daemon=True)
        sender.start()
        assert linger(ours, idle=1.0) == len(rest), "everything the client still sent is read"
        sender.join(5)
        # a client that sends nothing more: the pause ends it at once, not the whole time
        started = time.monotonic()
        assert linger(ours, seconds=10, idle=0.2) == 0 and time.monotonic() - started < 2
        # bounded: no more than LIMIT is read (a client that never stops)
        sender = threading.Thread(target=lambda: [theirs.sendall(b"y" * 65536) for _ in range(64)], daemon=True)
        sender.start()
        assert linger(ours, limit=1 << 20, idle=1.0) <= (1 << 20) + 65536
    finally:
        ours.close()
        theirs.close()


def test_linger_on_a_closed_client_is_harmless():
    import socket
    ours, theirs = socket.socketpair()
    theirs.close()
    assert rt.ProxyServer.linger(ours, idle=0.2) == 0
    ours.close()
    assert rt.ProxyServer.linger(ours, idle=0.2) == 0  # (OSError: nothing to read, nothing raised)


# --- what cannot be checked is the human's question (review round 1, R4-3: "pentest: no nanny") ----------------------

def pypi_upload(size):
    """A PyPI upload (multipart, as twine sends it) of SIZE bytes or more: its text parts alone are that large."""
    boundary = "xyz"
    return (f"--{boundary}\r\nContent-Disposition: form-data; name=\"name\"\r\n\r\ntoolkit\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"description\"\r\n\r\n"
            + "a long description\n" * (size // 19 + 1) + f"\r\n--{boundary}--\r\n").encode(), \
        (f"Content-Type: multipart/form-data; boundary={boundary}",)


def test_an_upload_too_large_to_check_is_asked_and_passes_only_on_the_humans_yes(world, monkeypatch):
    monkeypatch.setattr(rt, "PACKAGE_UPLOAD_LIMIT", 64 << 10)
    form, headers = pypi_upload(100 << 10)
    # nobody to ask (--ask off): refused, said why, as before
    world.start()
    assert "cannot be checked (its body is larger than 0 MiB)" in refused(world.send("upload.pypi.org", "/legacy/",
                                                                                      form, headers=headers))
    # the human says no: refused
    asker = Asker(decision="deny")
    world.start(asker=asker)
    message = refused(world.send("upload.pypi.org", "/legacy/", form, headers=headers))
    assert message.startswith("sandbox-ai: not approved (answered): privacy: this package to upload.pypi.org cannot "
                              "be checked (its body is larger than 0 MiB)"), message
    (kind, details), = asker.questions
    assert kind == "http" and details["category"] == "pushes" and details["rule"] == "unchecked"
    assert details["privacy"]["unchecked"] == "its body is larger than 0 MiB" and "remember" not in details["privacy"]
    assert world.seen == []
    # the human says yes: it goes out, recorded as not checked
    asker = Asker(decision="allow")
    world.start(asker=asker)
    assert world.send("upload.pypi.org", "/legacy/", form, headers=headers).startswith(b"HTTP/1.1 200")
    privacy = world.last()["privacy"]
    assert privacy["approved"] is True and privacy["unchecked"] == "its body is larger than 0 MiB", privacy
    assert len(world.seen) == 1 and len(asker.questions) == 1


def test_a_body_in_an_encoding_the_proxy_does_not_undo_is_asked(world):
    asker = Asker(decision="allow")
    world.start(asker=asker)
    answer = world.send("api.github.com", "/repos/a/b/issues", b"\x00\x01", headers=(
        "Content-Type: application/json", "Content-Encoding: br"))
    assert answer.startswith(b"HTTP/1.1 200"), answer[:300]
    (kind, details), = asker.questions
    assert details["privacy"]["unchecked"] == "its body is br-encoded, which the proxy does not undo"


def test_what_cannot_be_read_the_way_the_server_reads_it_stays_refused_unasked(world):
    """Two Content-Types, a gzip body that does not unpack: the proxy cannot say what the server reads - no question
    could tell the human what goes out."""
    asker = Asker(decision="allow")
    world.start(asker=asker)
    assert "cannot be checked" in refused(world.send("api.github.com", "/repos/a/b/issues", b"{}", headers=(
        "Content-Type: application/json", "Content-Encoding: gzip")))
    assert asker.questions == []


def test_an_upload_too_large_to_check_is_decided_by_the_runs_pushes_setting(world, monkeypatch):
    monkeypatch.setattr(rt, "PACKAGE_UPLOAD_LIMIT", 64 << 10)
    form, headers = pypi_upload(100 << 10)
    asker = Asker(decision="allow")
    world.start(asker=asker)
    rt.write_decisions(world.proxy.server.run_dir, {"pushes": "deny"})
    assert "refused without a question" in refused(world.send("upload.pypi.org", "/legacy/", form, headers=headers))
    rt.write_decisions(world.proxy.server.run_dir, {"pushes@upload.pypi.org": "allow"})
    assert world.send("upload.pypi.org", "/legacy/", form, headers=headers).startswith(b"HTTP/1.1 200")
    assert asker.questions == [] and world.last()["privacy"]["decided"] == "pushes@upload.pypi.org=allow"
