"""The routes around the package guard that review 3 (bypass attempts, 2026-12-26) found open - B1 to B10 -, each by
the request the review sent: through the real connection proxy (test_package_guard's world: real TLS on both sides,
fake registries, the real log) or through the proxy's own two steps (package_found, package_gate: the Proxy of
test_package_guard_clients).

Nothing here talks to a real registry, and no listed package is real: the lists are these tests' own."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_package_guard as tpg  # noqa: E402
from test_package_guard import Asker, needs_openssl  # noqa: E402
from test_package_guard_clients import Proxy, packagist_answer  # noqa: E402

rt = tpg.rt
safeguards = tpg.safeguards
NOW = tpg.NOW
# The names review 3 asked the fake registries under, beside world's own.
MORE_HOSTS = ("codeload.github.com", "registry.npmjs.com", "www.nuget.org", "globalcdn.nuget.org", "gogets.dev")
COMMIT = "e2" * 20
MONOLOG = b"monolog/monolog\tMAL-2025-5\t3.4.0\n"


@pytest.fixture
def world(tmp_path):
    yield from tpg.make_world(tmp_path, (*tpg.HOSTS, *MORE_HOSTS))


def composer_json(name):
    return 200, "application/json", json.dumps({"name": name, "type": "library"}).encode()


def lookups(world):
    return [path for host, path, _ in world.seen if "/contents/composer.json" in path]


class Github:
    """What GitHub answers the guard's own question (package_lookup): {repository: composer.json's name, None for
    no composer.json, an exception to raise, or a status}; asked: [(repository, reference)]."""

    def __init__(self, names):
        self.names, self.asked = names, []

    def __call__(self, repository, reference, origin, headers, record):
        self.asked.append((repository, reference))
        said = self.names.get(repository)
        if isinstance(said, Exception):
            raise said
        if isinstance(said, int):
            return said, b""
        return (200, json.dumps({"name": said}).encode()) if said else (404, b"")


def guarded(lists, github=None, answer="deny", **config):
    """The proxy's two steps with a guard of LISTS ({ecosystem: list bytes}); GITHUB: what its own question gets."""
    guard = rt.PackageGuard(config, {ecosystem: rt.PackageList(data) for ecosystem, data in lists.items()},
                            clock=lambda: NOW)
    proxy = Proxy(guard, answer)
    if github is not None:
        proxy.github = proxy.package_lookup = Github(github)
    return proxy


# --- B1: Composer from a lock file (no answer of Packagist passed in the run) ------------------------------------------

@needs_openssl
def test_b1_a_lock_files_archive_of_a_listed_package_is_stopped_without_packagists_answer(world, monkeypatch):
    """The review's requests: the listed monolog/monolog lives at Seldaek/monolog; `composer install` with a lock
    file asks Packagist nothing and fetches the archive by its commit. The guard asks GitHub - the server the
    archive comes from - which package that commit's composer.json names."""
    monkeypatch.setitem(tpg.LISTS, "packagist", tpg.LISTS["packagist"] + MONOLOG.decode())
    world.start()
    world.answers[("api.github.com", f"/repos/seldaek/monolog/contents/composer.json?ref={COMMIT}")] = \
        composer_json("monolog/monolog")
    world.answers[("api.github.com", f"/repos/symfony/console/contents/composer.json?ref={'ab' * 20}")] = \
        composer_json("symfony/console")
    world.answers[("api.github.com", f"/repos/torvalds/linux/contents/composer.json?ref={'cd' * 20}")] = \
        (404, "application/json", b'{"message":"Not Found"}')
    answer = world.send("api.github.com", f"/repos/Seldaek/monolog/zipball/{COMMIT}")
    assert answer.startswith(b"HTTP/1.1 403"), answer[:200]
    assert b"packagist monolog/monolog is a known malicious package (MAL-2025-5" in answer
    record = world.records(lambda r: r.get("event") == "denied")[0]
    assert record["package"]["name"] == "monolog/monolog" and record["package"]["malicious"] == "MAL-2025-5"
    assert record["rule"] == "malicious" and record["ruleset"] == "package-guard"
    assert not [path for _, path, _ in world.seen if "zipball" in path], "the archive never reached GitHub"
    # what the guard asked is in the log, and it went to GitHub once (the same archive again asks nothing)
    asked = world.records(lambda r: r.get("event") == "package-lookup")
    assert asked[0]["url"] == f"https://api.github.com/repos/seldaek/monolog/contents/composer.json?ref={COMMIT}"
    assert asked[0]["status"] == 200
    assert world.send("api.github.com", f"/repos/Seldaek/monolog/zipball/{COMMIT}").startswith(b"HTTP/1.1 403")
    assert len(lookups(world)) == 1
    # codeload's archive of the same commit: what GitHub said is known
    assert world.send("codeload.github.com", f"/Seldaek/monolog/legacy.zip/{COMMIT}").startswith(b"HTTP/1.1 403")
    # an unlisted package of a lock file passes as before, and so does an archive that is no package at all
    assert world.send("api.github.com", f"/repos/symfony/console/zipball/{'ab' * 20}").startswith(b"HTTP/1.1 200")
    assert world.send("api.github.com", f"/repos/torvalds/linux/zipball/{'cd' * 20}").startswith(b"HTTP/1.1 200")
    passed = world.records(lambda r: r.get("event") == "http" and "zipball" in r.get("url", ""))
    assert len(passed) == 2 and not any("package" in r for r in passed)
    assert len(lookups(world)) == 3


def test_b1_codeloads_archive_and_every_form_of_its_reference():
    github = {"seldaek/monolog": "monolog/monolog", "attacker/repo": "evil/pkg", "good/lib": "good/lib",
              "torvalds/linux": None}
    proxy = guarded({"packagist": b"evil/pkg\tMAL-2025-23\t*\n" + MONOLOG}, github)
    for host, target in (
            ("codeload.github.com", f"/Seldaek/monolog/legacy.zip/{COMMIT}"),
            ("api.github.com", f"/repos/Seldaek/monolog/zipball/{COMMIT}"),
            ("api.github.com", f"/repos/Seldaek/monolog/tarball/{COMMIT[:12]}"),      # an abbreviated commit
            ("api.github.com", "/repos/Seldaek/monolog/zipball/3.4.0"),             # a tag by its bare name
            ("api.github.com", "/repos/Seldaek/monolog/zipball/refs/tags/3.4.0"),
            ("api.github.com", "/repos/Seldaek/monolog/zipball"),                   # the default branch
            ("codeload.github.com", "/Seldaek/monolog/legacy.zip/refs/heads/main"),
            ("codeload.github.com", "/Seldaek/monolog/zip/refs/tags/v3.4.0"),
            ("github.com", f"/Seldaek/monolog/archive/{COMMIT}.zip"),
            ("github.com", "/Seldaek/monolog/archive/refs/tags/3.4.0.tar.gz"),
            ("api.github.com", f"/repos/attacker/repo/zipball/{'bb' * 20}"),          # the review's second shape
            # the repository named as the listed package (no question to GitHub needed), by the refs that passed
            ("api.github.com", "/repos/evil/pkg/zipball/refs/tags/v1.0.0"),
            ("codeload.github.com", "/evil/pkg/legacy.zip/refs/heads/main"),
            ("codeload.github.com", "/evil/pkg/zip/refs/tags/v1.0.0"),
            ("github.com", f"/evil/pkg/archive/{'aa' * 20}.zip")):
        found, refusal, record = proxy.request(host, target)
        assert refusal and "is a known malicious package (MAL-2025-" in refusal, (host, target, found)
        assert record["rule"] == "malicious" and record["package"]["ecosystem"] == "packagist", record
    assert not any(repository == "evil/pkg" for repository, _ in proxy.github.asked)
    # a tag that says its version is that version: the clean one of a package with a listed one passes
    found, refusal, record = proxy.request("api.github.com", "/repos/Seldaek/monolog/zipball/refs/tags/3.5.0")
    assert refusal is None and record["package"]["version"] == "3.5.0" and "malicious" not in record["package"]
    # unlisted packages and what is no package: no package, no record, no question - as before
    for host, target in (("api.github.com", f"/repos/good/lib/zipball/{'cc' * 20}"),
                         ("codeload.github.com", f"/good/lib/legacy.zip/{'cc' * 20}"),
                         ("api.github.com", f"/repos/torvalds/linux/tarball/{'dd' * 20}")):
        assert proxy.request(host, target) == (None, None, {}), (host, target)
    assert not [rule for rule, _, _ in proxy.asked if rule != "malicious"]
    # each archive is asked about once
    assert len(proxy.github.asked) == len(set(proxy.github.asked))


def test_b1_what_packagist_named_is_judged_by_other_references_too():
    """The review's second half: after Packagist's answer passed, the same archive by an abbreviated commit or a tag."""
    proxy = guarded({"packagist": MONOLOG}, {})
    proxy.packages.learn(rt.package_request("packagist", "/p2/monolog/monolog.json"), 200, json.dumps(
        {"packages": {"monolog/monolog": [
            {"version": "3.4.0", "time": "2024-01-01T00:00:00+00:00",
             "source": {"type": "git", "url": "https://github.com/Seldaek/monolog.git", "reference": COMMIT},
             "dist": {"type": "zip", "url": f"https://api.github.com/repos/Seldaek/monolog/zipball/{COMMIT}",
                      "reference": COMMIT}},
            {"version": "3.5.0", "time": "2024-02-01T00:00:00+00:00",
             "dist": {"type": "zip", "url": f"https://api.github.com/repos/Seldaek/monolog/zipball/{'c9' * 20}",
                      "reference": "c9" * 20}}]}}).encode())
    for target in (f"/repos/Seldaek/monolog/zipball/{COMMIT[:12]}", "/repos/Seldaek/monolog/zipball/3.4.0",
                   f"/repos/Seldaek/monolog/zipball/{COMMIT[:7].upper()}"):
        found, refusal, record = proxy.request("api.github.com", target)
        assert refusal and "monolog/monolog" in refusal and record["rule"] == "malicious", target
    # the clean version's own commit, abbreviated, is still the clean version
    found, refusal, record = proxy.request("api.github.com", f"/repos/Seldaek/monolog/zipball/{'c9' * 6}")
    assert refusal is None and record["package"]["version"] == "3.5.0"
    assert proxy.github.asked == [], "Packagist's answer said which package the repository is: GitHub is not asked"


def test_b1_an_archive_github_did_not_answer_for_is_said_and_asked_about():
    github = {"seldaek/monolog": OSError("timed out"), "busy/repo": 403, "good/lib": "good/lib"}
    proxy = guarded({"packagist": MONOLOG}, github)
    found, refusal, record = proxy.request("api.github.com", f"/repos/Seldaek/monolog/zipball/{COMMIT}")
    assert found["kind"] == "unjudged" and refusal and "is not judged" in refusal and "timed out" in refusal
    assert "sandbox-ai net allow" in refusal and "your answer" in refusal  # (never a refusal without a way forward)
    assert record["rule"] == "not-judged" and record["ruleset"] == "package-guard" and record["decision"] == "ask"
    assert record["package"] == {"ecosystem": "packagist", "unjudged": True, "registry": "github.com",
                                 "repository": "seldaek/monolog", "why": "OSError: timed out"}
    assert [rule for rule, _, _ in proxy.asked] == ["not-judged"]
    assert safeguards.from_connection({**record, "event": "denied"}, "run1", safeguards.Redactor()) is None  # (a no)
    shown = safeguards.from_connection({**record, "event": "denied", "reason": refusal, "method": "GET",
                                        "approval": {"decision": "deny", "reason": "nobody answered in time"},
                                        "url": f"https://api.github.com/repos/Seldaek/monolog/zipball/{COMMIT}"},
                                       "run1", safeguards.Redactor())
    assert shown["kind"] == "package" and "not judged" in json.dumps(shown) and "no package manager" not in json.dumps(shown)
    # the human's yes lets that one pass, and its record says what passed
    proxy.answer = "allow"
    found, refusal, record = proxy.request("api.github.com", "/repos/busy/repo/zipball/main")
    assert refusal is None and record["package"]["unjudged"] is True and record["package"]["unjudged_first"] is True
    assert record["package"]["why"] == "GitHub answered 403" and record["approval"]["decision"] == "allow"
    said = safeguards.from_connection({**record, "event": "http", "method": "GET", "status": 200,
                                       "url": "https://api.github.com/repos/busy/repo/zipball/main"},
                                      "run1", safeguards.Redactor())
    assert said and "busy/repo" in json.dumps(said) and "registry you named" not in json.dumps(said)
    assert len(proxy.asked) == 2  # (a yes for one download: the next is asked about again)
    proxy.request("api.github.com", "/repos/busy/repo/zipball/main")
    assert len(proxy.asked) == 3
    # nothing of this touches what GitHub did answer for
    assert proxy.request("api.github.com", "/repos/good/lib/zipball/main") == (None, None, {})


def test_b1_a_yes_for_the_run_covers_the_runs_further_archives():
    proxy = guarded({"packagist": MONOLOG}, {"a/b": 500, "c/d": 500}, answer="allow")
    proxy.http_ask = lambda verdict, *args, **kwargs: (
        proxy.asked.append((verdict["rule"], args[1], None)) or {"decision": "allow", "scope": "run", "reason": "answered"})
    assert proxy.request("api.github.com", "/repos/a/b/zipball/main")[1] is None
    found, refusal, record = proxy.request("codeload.github.com", "/c/d/legacy.zip/main")
    assert refusal is None and len(proxy.asked) == 1
    assert record["package"]["unjudged"] is True and record["package"]["repository"] == "c/d" and "approval" not in record


def test_b1_without_a_list_or_a_way_to_ask_nothing_changes():
    """No list of Packagist's: there is nothing an archive could be compared with, and GitHub is not asked."""
    proxy = guarded({"packagist": b""}, {"seldaek/monolog": "monolog/monolog"})
    assert proxy.request("api.github.com", f"/repos/Seldaek/monolog/zipball/{COMMIT}") == (None, None, {})
    assert proxy.github.asked == []
    # a mirror's archive is never GitHub's: not asked there
    mirror = guarded({"packagist": MONOLOG}, {"seldaek/monolog": "monolog/monolog"})
    assert mirror.request("mirrors.aliyun.com", f"/composer/Seldaek/monolog/zip/{COMMIT}")[1] is None
    assert mirror.github.asked == []


def test_b1_the_guards_question_goes_where_the_archive_comes_from():
    """package_lookup: to the address of the agent's own connection, with its Authorization, when that is
    api.github.com; for codeload's archive to api.github.com only where the run may reach it."""
    import contextlib
    import http.server
    import ssl
    import threading
    asked = []

    class Api(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            asked.append((self.path, self.headers.get("Authorization"), self.headers.get("Host"),
                          self.headers.get("Accept")))
            body = json.dumps({"name": "Monolog/Monolog"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    if not tpg.shutil.which("openssl"):
        pytest.skip("needs openssl")
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        rt.create_ca(folder / "run", folder / "ca", bundles=())
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(rt.server_certificate(folder / "run", "api.github.com")), str(folder / "run" / "leaf.key"))
        server = tpg.tp.serve(Api, context)
        port = server.server_address[1]
        logged = []

        class Fake:
            connect = staticmethod(lambda where, timeout=None: __import__("socket").create_connection(
                ("127.0.0.1", port), timeout=timeout))
            allowed, cut = True, None

            def upstream_context(self, name, port):
                return ssl.create_default_context(cafile=str(folder / "run" / "ca.pem"))

            def url_allowed(self, host, port=None, scheme="https"):
                return self.allowed and host == "api.github.com"

            def allow(self):
                return {"cut": self.cut} if self.cut else {}

            def log(self, record):
                logged.append(record)
        fake = Fake()
        try:
            headers = [("Host", "api.github.com"), ("Authorization", "Bearer agent-token")]
            status, data = rt.ProxyServer.package_lookup(fake, "seldaek/monolog", "refs/tags/v1 x", "api.github.com",
                                                         headers, {"connection": 7, "destination": f"127.0.0.1:{port}"})
            assert status == 200 and rt.package_composer_name(data) == "monolog/monolog"
            assert asked[-1] == ("/repos/seldaek/monolog/contents/composer.json?ref=refs%2Ftags%2Fv1%20x",
                                 "Bearer agent-token", "api.github.com", "application/vnd.github.raw+json")
            assert logged[-1]["event"] == "package-lookup" and logged[-1]["status"] == 200 and \
                logged[-1]["connection"] == 7 and "composer.json" in logged[-1]["url"]
            # codeload's archive: asked at api.github.com, never with a credential sent to another host
            status, _ = rt.ProxyServer.package_lookup(fake, "seldaek/monolog", "", "codeload.github.com",
                                                      [("Authorization", "Bearer agent-token")], {"connection": 8})
            assert status == 200 and asked[-1][:2] == ("/repos/seldaek/monolog/contents/composer.json", None)
            # not open to the run, or the network cut: no connection is made
            count = len(asked)
            fake.allowed = False
            with pytest.raises(OSError, match="not open to this run"):
                rt.ProxyServer.package_lookup(fake, "a/b", "main", "codeload.github.com", [], {})
            fake.allowed, fake.cut = True, {"reason": "cut"}
            with pytest.raises(OSError, match="not open to this run"):
                rt.ProxyServer.package_lookup(fake, "a/b", "main", "codeload.github.com", [], {})
            assert len(asked) == count
            assert all(record["event"] == "package-lookup" for record in logged)
        finally:
            with contextlib.suppress(Exception):
                server.shutdown()
            del threading


def test_b1_what_a_composer_json_names():
    assert rt.package_composer_name(b'{"name": "Monolog/Monolog"}') == "monolog/monolog"
    import base64
    wrapped = json.dumps({"type": "file", "encoding": "base64", "name": "composer.json",
                          "content": base64.b64encode(b'{"name":"evil/pkg"}').decode()}).encode()
    assert rt.package_composer_name(wrapped) == "evil/pkg"  # (GitHub's JSON answer, where it sends no raw file)
    for none in (b"", b"file:/x", b"[]", b'{"name": 7}', b'{"name": "no-vendor"}', b'{"type": "project"}',
                 b'{"name": "a/b/c"}'):
        assert rt.package_composer_name(none) is None, none


# --- B2 to B5, B7, B8: the requests of the review that passed without a word, each now stopped -------------------------

LISTS = {
    "npm": b"evil-pkg\tMAL-2025-1\t*\n",
    "crates": b"rustdecimal\tMAL-2022-1\t*\n",
    "rubygems": b"evil_gem\tMAL-2025-20\t*\n",
    "nuget": b"evil.all\tMAL-2025-30\t*\nevil.package\tMAL-2025-21\t>=1.0.0 <2.0.0\n",
    "maven": b"com.evil:lib\tMAL-2025-22\t*\n",
    "go": b"entiergo.org/merkletree-basic\tMAL-2025-41\t*\ngithub.com/BufferZoneCorp/config-loader\tMAL-2025-40\t*\n"
          b"gogets.dev/btreex\tMAL-2025-42\t*\nvanity.example/deep/v2\tMAL-2025-43\t*\n",
}
STOPPED = [
    # B2 - NuGet's other download paths and hosts
    ("B2", "www.nuget.org", "/api/v2/package/Evil.All", "nuget", "evil.all"),            # no version: the latest
    ("B2", "www.nuget.org", "/API/V2/PACKAGE/Evil.All/1.0.0", "nuget", "evil.all"),
    ("B2", "www.nuget.org", "/api/v2/Package/Evil.All/1.0.0", "nuget", "evil.all"),
    ("B2", "api.nuget.org", "/packages/evil.package.1.5.0.nupkg", "nuget", "evil.package"),
    ("B2", "globalcdn.nuget.org", "/packages/evil.all.1.0.0.nupkg", "nuget", "evil.all"),
    ("B2", "packages.nuget.org", "/api/v2/package/Evil.All/1.0.0", "nuget", "evil.all"),
    ("B2", "www.nuget.org", "/api/v2/package/Evil.Package", "nuget", "evil.package"),    # (the latest: any advisory)
    # B3 - Go fetched directly: a listed module with a one-segment path
    ("B3", "gogets.dev", "/btreex?go-get=1", "go", "gogets.dev/btreex"),
    ("B3", "entiergo.org", "/merkletree-basic?go-get=1", "go", "entiergo.org/merkletree-basic"),
    ("B3", "gogets.dev", "/BTreeX/?go-get=1", "go", "gogets.dev/btreex"),
    ("B3", "vanity.example", "/deep?go-get=1", "go", "vanity.example/deep/v2"),
    # B4 - the module proxy serves a module under other capitalisations
    ("B4", "proxy.golang.org", "/github.com/bufferzonecorp/config-loader/@v/v1.0.0.zip", "go",
     "github.com/BufferZoneCorp/config-loader"),
    ("B4", "proxy.golang.org", "/github.com/!bufferzonecorp/config-loader/@v/v1.0.0.zip", "go",
     "github.com/BufferZoneCorp/config-loader"),
    ("B4", "proxy.golang.org", "/github.com/!b!u!f!f!e!r!z!o!n!e!c!o!r!p/!config-!loader/@v/v1.0.0.zip", "go",
     "github.com/BufferZoneCorp/config-loader"),
    ("B4", "goproxy.io", "/GITHUB.COM/bufferzonecorp/CONFIG-LOADER/@v/v1.0.0.zip", "go",
     "github.com/BufferZoneCorp/config-loader"),
    # B5 - the default registries' other host names
    ("B5", "registry.npmjs.com", "/evil-pkg/-/evil-pkg-1.0.0.tgz", "npm", "evil-pkg"),
    ("B5", "fastly-static.crates.io", "/crates/rustdecimal/rustdecimal-1.0.0.crate", "crates", "rustdecimal"),
    ("B5", "cloudfront-static.crates.io", "/crates/rustdecimal/1.0.0/download", "crates", "rustdecimal"),
    ("B5", "bundler.rubygems.org", "/gems/evil_gem-1.0.0.gem", "rubygems", "evil_gem"),
    ("B5", "maven-central-eu.storage-download.googleapis.com", "/maven2/com/evil/lib/1.0/lib-1.0.jar", "maven",
     "com.evil:lib"),
    ("B5", "maven-central-asia.storage-download.googleapis.com", "/maven2/com/evil/lib/1.0/lib-1.0.jar", "maven",
     "com.evil:lib"),
    ("B5", "maven-central.storage.googleapis.com", "/maven2/com/evil/lib/1.0/lib-1.0.jar", "maven", "com.evil:lib"),
    ("B5", "maven-central.storage-download.googleapis.com", "/maven2/com/evil/lib/1.0/lib-1.0.jar", "maven",
     "com.evil:lib"),
    # B7 - Maven artifacts with other endings
    *[("B7", "repo1.maven.org", f"/maven2/com/evil/lib/1.0/lib-1.0{end}", "maven", "com.evil:lib")
      for end in ("-linux-x86_64.exe", ".rar", ".tar.bz2", ".so", ".apk", ".tgz", ".dll", "-natives.dylib", "")],
    # B8 - a listed Go module's repository by an encoded query or as an archive
    ("B8", "github.com", "/BufferZoneCorp/config-loader/info/refs?service=git%2Dupload%2Dpack", "go",
     "github.com/BufferZoneCorp/config-loader"),
    ("B8", "github.com", "/BufferZoneCorp/config-loader/info/refs?x=1&service=git-upload%2dpack", "go",
     "github.com/BufferZoneCorp/config-loader"),
    ("B8", "gogets.dev", "/btreex?go%2Dget=1", "go", "gogets.dev/btreex"),
    ("B8", "github.com", "/BufferZoneCorp/config-loader/archive/refs/tags/v1.0.0.zip", "go",
     "github.com/BufferZoneCorp/config-loader"),
    ("B8", "github.com", "/bufferzonecorp/config-loader/archive/main.tar.gz", "go",
     "github.com/BufferZoneCorp/config-loader"),
    ("B8", "codeload.github.com", "/BufferZoneCorp/config-loader/zip/refs/tags/v1.0.0", "go",
     "github.com/BufferZoneCorp/config-loader"),
    ("B8", "api.github.com", "/repos/BufferZoneCorp/config-loader/tarball/v1.0.0", "go",
     "github.com/BufferZoneCorp/config-loader"),
]


@pytest.mark.parametrize("finding, host, target, ecosystem, listed", STOPPED,
                         ids=[f"{row[0]}:{row[1]}{row[2][:50]}" for row in STOPPED])
def test_the_reviews_request_is_stopped(finding, host, target, ecosystem, listed):
    proxy = guarded(LISTS)
    found, refusal, record = proxy.request(host, target)
    assert found is not None, "not read as a package at all"
    assert refusal and "is a known malicious package (MAL-2025-" in refusal.replace("MAL-2022", "MAL-2025"), refusal
    assert record["rule"] == "malicious" and record["decision"] == "deny" and record["ruleset"] == "package-guard"
    package = record["package"]
    assert package["ecosystem"] == ecosystem
    assert listed.lower() in (package["name"].lower(), str((package.get("listed_as") or [""])[0]).lower()), package
    assert [rule for rule, _, _ in proxy.asked] == ["malicious"]


PASSES = [
    # what the same shapes name when it is not on the list: read, judged clean, never held
    ("www.nuget.org", "/api/v2/package/Newtonsoft.Json", "nuget", "newtonsoft.json", None),
    ("www.nuget.org", "/API/V2/Package/Newtonsoft.Json/13.0.1", "nuget", "newtonsoft.json", "13.0.1"),
    ("api.nuget.org", "/packages/newtonsoft.json.13.0.1.nupkg", "nuget", "newtonsoft.json", "13.0.1"),
    ("globalcdn.nuget.org", "/packages/newtonsoft.json.13.0.4.nupkg", "nuget", "newtonsoft.json", "13.0.4"),
    ("globalcdn.nuget.org", "/packages/evil.package.2.0.0.nupkg", "nuget", "evil.package", "2.0.0"),  # (past the range)
    ("api.nuget.org", "/packages/serilog.3.1.1-dev-00001.nupkg", "nuget", "serilog", "3.1.1-dev-00001"),
    ("proxy.golang.org", "/github.com/sirupsen/!logrus/@v/v1.0.0.zip", "go", "github.com/sirupsen/Logrus", "1.0.0"),
    ("registry.npmjs.com", "/left-pad/-/left-pad-1.3.0.tgz", "npm", "left-pad", "1.3.0"),
    ("fastly-static.crates.io", "/crates/serde/serde-1.0.0.crate", "crates", "serde", "1.0.0"),
    ("bundler.rubygems.org", "/gems/rake-13.0.6.gem", "rubygems", "rake", "13.0.6"),
    ("maven-central-eu.storage-download.googleapis.com", "/maven2/junit/junit/4.13.2/junit-4.13.2.jar", "maven",
     "junit:junit", "4.13.2"),
    ("repo1.maven.org", "/maven2/org/lwjgl/lwjgl/3.3.3/lwjgl-3.3.3-natives-linux.so", "maven", "org.lwjgl:lwjgl", "3.3.3"),
]


@pytest.mark.parametrize("host, target, ecosystem, name, version", PASSES, ids=[row[0] + row[1][:50] for row in PASSES])
def test_the_same_shapes_of_unlisted_packages_pass_judged(host, target, ecosystem, name, version):
    proxy = guarded(LISTS)
    found, refusal, record = proxy.request(host, target)
    assert refusal is None and not proxy.asked
    assert (found["ecosystem"], found["kind"], found["name"], found["version"]) == (ecosystem, "download", name, version)
    assert record["package"]["name"] == name and "malicious" not in record["package"]


NOTHING = [
    # no package, as before: metadata's checksums and signatures of Maven, other repositories, other questions
    ("repo1.maven.org", "/maven2/com/evil/lib/1.0/lib-1.0.jar.sha1"),
    ("repo1.maven.org", "/maven2/com/evil/lib/1.0/lib-1.0.pom.asc"),
    ("repo1.maven.org", "/maven2/com/evil/lib/1.0/lib-1.0.jar.sigstore.json"),
    ("github.com", "/good/mod/archive/refs/tags/v1.0.0.zip"),
    ("codeload.github.com", "/good/mod/zip/refs/tags/v1.0.0"),
    ("github.com", "/BufferZoneCorp/config-loader/issues?q=archive"),
    ("github.com", "/BufferZoneCorp?go-get=1"),         # (the owner alone is no module)
    ("gogets.dev", "/btreexx?go-get=1"),
    ("gogets.dev", "/?go-get=1"),
    ("gogets.dev", "/btreex"),                          # (a page, not Go's question)
    ("api.nuget.org", "/packages/"),
]


@pytest.mark.parametrize("host, target", NOTHING, ids=[row[0] + row[1][:50] for row in NOTHING])
def test_what_is_still_no_download(host, target):
    found, refusal, record = guarded(LISTS).request(host, target)
    assert refusal is None and (found is None or found["kind"] == "metadata") and "package" not in record


def test_b5_one_table_of_the_registries_with_their_other_names():
    """Each default registry's other host names are judged as the registry itself: one table, which the proxy and
    the start (package_guard_hosts) both read."""
    table = {main: (ecosystem, others) for ecosystem, main, others in rt.PACKAGE_REGISTRY_TABLE}
    assert "registry.npmjs.com" in table["registry.npmjs.org"][1]
    assert {"fastly-static.crates.io", "cloudfront-static.crates.io"} <= set(table["static.crates.io"][1])
    assert "bundler.rubygems.org" in table["rubygems.org"][1]
    assert {"globalcdn.nuget.org", "packages.nuget.org"} <= set(table["api.nuget.org"][1])
    assert {"maven-central-eu.storage-download.googleapis.com/maven2",
            "maven-central-asia.storage-download.googleapis.com/maven2"} <= set(table["repo1.maven.org/maven2"][1])
    for ecosystem, main, others in rt.PACKAGE_REGISTRY_TABLE:
        for place in (main, *others):
            assert rt.PACKAGE_REGISTRIES[place] == ecosystem
            assert rt.package_registry_known(place) == (place, ecosystem)
    assert len(rt.PACKAGE_REGISTRIES) == sum(1 + len(others) for _, _, others in rt.PACKAGE_REGISTRY_TABLE)
    assert not set(rt.PACKAGE_REGISTRIES) & set(rt.PACKAGE_MIRRORS)
    # a run cannot name an alias another ecosystem's (as for the registry itself)
    guard = rt.PackageGuard({"registries": {"registry.npmjs.com": "pypi"}}, {})
    assert guard.registry(["registry.npmjs.com"], "/evil-pkg/-/evil-pkg-1.0.0.tgz")[0] == "npm"


@needs_openssl
def test_b5_b2_through_the_real_proxy(world, monkeypatch):
    monkeypatch.setitem(tpg.LISTS, "nuget", tpg.LISTS["nuget"] + "evil.all\tMAL-2025-30\t*\n")
    monkeypatch.setitem(tpg.LISTS, "go", tpg.LISTS["go"] + "gogets.dev/btreex\tMAL-2025-42\t*\n")
    world.start()
    for host, path in (("registry.npmjs.com", "/evil-pkg/-/evil-pkg-1.0.0.tgz"),
                       ("www.nuget.org", "/api/v2/package/Evil.All"),
                       ("www.nuget.org", "/API/V2/PACKAGE/Evil.All/1.0.0"),
                       ("globalcdn.nuget.org", "/packages/evil.all.1.0.0.nupkg"),
                       ("gogets.dev", "/btreex?go-get=1"),
                       ("proxy.golang.org", "/github.com/evil/mod/@v/v1.0.1.zip"),
                       ("repo1.maven.org", "/maven2/com/evil/lib/1.0/lib-1.0-linux-x86_64.exe")):
        answer = world.send(host, path)
        assert answer.startswith(b"HTTP/1.1 403") and b"is a known malicious package" in answer, (host, path, answer[:120])
    assert world.seen == []
    assert world.send("registry.npmjs.com", "/left-pad/-/left-pad-1.3.0.tgz").startswith(b"HTTP/1.1 200")
    record = world.records(lambda r: r.get("event") == "http")[0]
    assert record["package"]["name"] == "left-pad" and record["host"] == "registry.npmjs.com"


# --- B6: a registry whose TLS passes unopened (--no-inspect), at the start or given during the run ---------------------

def test_b6_no_inspect_of_a_registry_during_the_run_is_said_as_at_the_start():
    """The start says it and goes on (package_guard_notes: the human's to decide); `net allow --no-inspect` during
    the run now says the same, and refuses a registry no more than the start does."""
    config = {"packages": {"registries": {"nexus.corp.example/repository/npm-all": "npm"}}}
    rules = rt.RunRules(config, None, [])
    assert rules.no_inspect_refusal(["registry.npmjs.org"]) is None
    notes = rules.no_inspect_notes(["registry.npmjs.org"])
    assert notes == ["the package guard does not see downloads from registry.npmjs.org: its TLS passes unopened "
                     "(--no-inspect)"]
    # a wildcard names every registry below it; a registry of yours and an alias are registries too
    assert "files.pythonhosted.org" in rules.no_inspect_notes(["*.pythonhosted.org"])[0]
    assert "nexus.corp.example" in rules.no_inspect_notes(["nexus.corp.example"])[0]
    assert "registry.npmjs.com" in rules.no_inspect_notes(["registry.npmjs.com", "free.example"])[0]
    assert rules.no_inspect_notes(["free.example"]) == []
    # without the guard (--no-package-guard) there is nothing it could miss
    assert rt.RunRules({}, None, []).no_inspect_notes(["registry.npmjs.org"]) == []


def test_b6_the_starts_note_and_the_runs_are_the_same_words():
    """(The start's own: test_package_guard_start; the command's: test_net_tls_live.)"""
    source = (tpg.ROOT / "sandbox" / "launcher_06_guards_spend_intro.py").read_text()
    assert "RUNTIME.package_unseen_note(" in source and "does not see downloads" not in source
    assert "RUNTIME.package_registry_hosts(" in source  # (one table of the hosts: the runtime's)
    assert rt.package_unseen_note({"pypi.org": "pypi", "x.example": "npm"}, ["PyPI.org"]) == \
        "the package guard does not see downloads from pypi.org: its TLS passes unopened (--no-inspect)"
    assert rt.package_unseen_note({"pypi.org": "pypi"}, ["other.example"]) is None


@needs_openssl
def test_b6_a_registry_that_passes_unopened_is_recorded_as_not_seen(world):
    """The proxy's own record of such a connection names the guard (once per run and host as a safeguard record)."""
    world.start(no_inspect=["registry.npmjs.org", "other.example"])
    ca = Path(world.proxy.log).parent / "upstream-run" / "ca.pem"  # (unopened: the program sees the registry's own)

    def get(host, path):
        return tpg.tp.https_request(world.proxy.port, ca, f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
                                    "Connection: close\r\n\r\n".encode(), name=host)
    for _ in range(2):
        assert get("registry.npmjs.org", "/evil-pkg/-/evil-pkg-1.0.0.tgz").startswith(b"HTTP/1.1 200")
    get("other.example", "/x")
    records = world.records(lambda r: r.get("event") == "tls-passthrough")
    registry = [r for r in records if r.get("host") == "registry.npmjs.org"]
    assert registry[0]["package"] == {"ecosystem": "npm", "unseen": True, "registry": "registry.npmjs.org",
                                      "unseen_first": True}
    assert registry[1]["package"] == {"ecosystem": "npm", "unseen": True, "registry": "registry.npmjs.org"}
    assert all("package" not in r for r in records if r.get("host") == "other.example")
    shown = safeguards.from_connection(registry[0], "run1", safeguards.Redactor())
    assert shown["kind"] == "package" and "registry.npmjs.org" in shown["what"] and "--no-inspect" in json.dumps(shown)
    assert safeguards.from_connection(registry[1], "run1", safeguards.Redactor()) is None


# --- H5 (live re-check r7): a young release by Git first, and by an archive named by its tag -------------------------

YOUNG, OLD = "5a" * 20, "0b" * 20
FRAMEWORK_REFS = "/laravel/framework.git/info/refs?service=git-upload-pack"
FRAMEWORK_PACK = "/laravel/framework.git/git-upload-pack"
# the re-check's five address forms of the denied version's archive, by its tag
BY_TAG = (("api.github.com", "/repos/laravel/framework/zipball/v13.49.0"),
          ("api.github.com", "/repos/laravel/framework/zipball/refs/tags/v13.49.0"),
          ("codeload.github.com", "/laravel/framework/zip/refs/tags/v13.49.0"),
          ("github.com", "/laravel/framework/archive/refs/tags/v13.49.0.zip"),
          ("api.github.com", "/repos/laravel/framework/tarball/v13.49.0"),
          ("codeload.github.com", "/laravel/framework/legacy.zip/v13.49.0"),
          ("github.com", "/laravel/framework/archive/v13.49.0.tar.gz"))


def framework(answer="deny", versions=(("v13.49.0", YOUNG, 3), ("v13.40.0", OLD, 90)), **config):
    """A run in which Packagist's answer for laravel/framework passed: a release of 3 days and one of 90."""
    proxy = guarded({"packagist": MONOLOG}, {}, answer, **config)
    proxy.packages.learn(rt.package_request("packagist", "/p2/laravel/framework.json"), 200, json.dumps(
        {"packages": {"laravel/framework": [
            {"version": version, "time": rt.utc_stamp(NOW - days * 86400),
             "source": {"type": "git", "url": "https://github.com/laravel/framework.git", "reference": commit},
             "dist": {"type": "zip", "url": f"https://api.github.com/repos/laravel/framework/zipball/{commit}",
                      "reference": commit}} for version, commit, days in versions]}}).encode())
    return proxy


@pytest.mark.parametrize("host, target", BY_TAG, ids=[host + target[-34:] for host, target in BY_TAG])
def test_h5_the_denied_young_version_does_not_arrive_by_its_tag(host, target):
    proxy = framework()
    assert "released 3 days ago" in proxy.request("api.github.com", f"/repos/laravel/framework/zipball/{YOUNG}")[1]
    found, refusal, record = proxy.request(host, target)
    assert refusal and "laravel/framework 13.49.0 was released 3 days ago" in refusal, (found, refusal)
    assert record["rule"] == "min-age" and record["package"]["version"] == "13.49.0", record


@pytest.mark.parametrize("host, target", BY_TAG, ids=[host + target[-34:] for host, target in BY_TAG])
def test_h5_a_young_version_by_its_tag_is_asked_about_as_by_its_commit(host, target):
    proxy = framework()
    found, refusal, record = proxy.request(host, target)
    assert refusal and "released 3 days ago" in refusal and [rule for rule, _, _ in proxy.asked] == ["min-age"]
    assert record["package"]["name"] == "laravel/framework" and record["package"]["age_days"] == 3, record
    assert proxy.github.asked == [], "Packagist's answer said it: GitHub is not asked"


def test_h5_an_old_version_by_its_tag_passes_judged_and_other_repositories_are_none():
    proxy = framework()
    for host, target in BY_TAG:
        found, refusal, record = proxy.request(host, target.replace("13.49.0", "13.40.0"))
        assert refusal is None and record["package"]["version"] == "13.40.0" and \
            record["package"]["age_days"] == 90, (target, record)
    assert proxy.asked == []
    # a tag Packagist's answer did not name, a branch, another repository: no package, as before
    for target in ("/repos/laravel/framework/zipball/v12.0.0", "/repos/laravel/framework/zipball/13.x",
                   "/repos/laravel/laravel/zipball/v13.49.0"):
        assert proxy.request("api.github.com", target)[0] is None, target


def test_h5_after_a_denied_archive_every_other_reference_of_the_repository_is_refused():
    """What cannot be told a version (a branch, a tag no answer named) is the denied package while it is denied."""
    proxy = framework()
    assert proxy.request("api.github.com", f"/repos/laravel/framework/zipball/{YOUNG}")[1]
    for host, target in (("api.github.com", "/repos/laravel/framework/zipball/13.x"),
                         ("codeload.github.com", "/laravel/framework/zip/refs/heads/13.x"),
                         ("github.com", "/laravel/framework/archive/refs/heads/master.zip"),
                         ("api.github.com", "/repos/laravel/framework/zipball/" + "77" * 20),
                         ("api.github.com", "/repos/laravel/framework/zipball")):
        found, refusal, record = proxy.request(host, target)
        assert refusal and "released 3 days ago" in refusal and "refused in this run" in refusal, (target, refusal)
        assert record["decision"] == "deny" and record["rule"] == "min-age" and \
            record["package"]["held"] == "min-age", record
    assert len(proxy.asked) == 1, "one question: the archive's"
    # the old version, named, is still itself
    assert proxy.request("api.github.com", f"/repos/laravel/framework/zipball/{OLD}")[1] is None
    assert proxy.request("api.github.com", "/repos/laravel/framework/zipball/v13.40.0")[1] is None
    proxy.answer = "allow"  # the archive allowed after all: nothing is held any more
    assert proxy.request("api.github.com", f"/repos/laravel/framework/zipball/{YOUNG}")[1] is None
    assert proxy.request("api.github.com", "/repos/laravel/framework/zipball/13.x")[0] is None


def test_h5_git_first_of_a_repository_with_a_young_release_is_asked_about():
    """`--prefer-source`: Packagist's answer, then Git at once - no archive was refused before."""
    proxy = framework()
    for method, target in (("GET", FRAMEWORK_REFS), ("POST", FRAMEWORK_PACK),
                           ("GET", FRAMEWORK_REFS.replace(".git/", "/")),
                           ("GET", FRAMEWORK_REFS.replace("laravel", "Laravel"))):
        found, refusal, record = proxy.request("github.com", target, method)
        assert found and found["form"] == "vcs" and refusal, (method, target)
        assert "laravel/framework 13.49.0 was released 3 days ago" in refusal and "Git" in refusal, refusal
        assert record["rule"] == "min-age" and record["ruleset"] == rt.PACKAGE_RULESET and \
            record["package"]["form"] == "vcs" and record["package"]["version"] == "13.49.0", record
    assert [rule for rule, _, _ in proxy.asked] == ["min-age"] * 4
    assert "Git" in proxy.asked[0][2]["package"]["note"], proxy.asked[0]


def test_h5_a_yes_to_the_clone_covers_its_fetch_and_a_yes_to_the_archive_the_clone():
    proxy = framework("allow")
    assert proxy.request("github.com", FRAMEWORK_REFS)[1] is None and len(proxy.asked) == 1
    assert proxy.request("github.com", FRAMEWORK_PACK, "POST")[1] is None
    assert len(proxy.asked) == 1, "one clone, one question"
    proxy = framework("allow")
    assert proxy.request("api.github.com", f"/repos/laravel/framework/zipball/{YOUNG}")[1] is None
    assert proxy.request("github.com", FRAMEWORK_REFS)[1] is None and len(proxy.asked) == 1


def test_h5_git_of_what_is_not_young_or_not_named_stays_unjudged():
    proxy = framework(versions=(("v13.40.0", OLD, 90), ("v13.30.0", YOUNG, 200)))
    assert proxy.request("github.com", FRAMEWORK_REFS)[0] is None, "no young release: not judged, as before"
    proxy = framework()
    assert proxy.request("github.com", "/laravel/laravel.git/info/refs?service=git-upload-pack")[0] is None
    assert proxy.request("github.com", "/laravel/framework/issues")[0] is None
    # what the human set: no minimum age, an allowed package, young releases allowed for the run
    assert framework(min_age_days=0).request("github.com", FRAMEWORK_REFS)[1] is None
    assert framework(allow=["packagist:laravel/framework"]).request("github.com", FRAMEWORK_REFS)[1] is None
    lax = framework(min_age="report")
    found, refusal, record = lax.request("github.com", FRAMEWORK_REFS)
    assert refusal is None and lax.asked == [] and record["package"]["reported"] == "min-age", record
