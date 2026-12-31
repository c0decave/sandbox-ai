"""The package guard against what real package clients ask for (review O17, 2026-12-25).

O1 was a gap no test could see: cargo downloads from static.crates.io/crates/NAME/VERSION/download, and every URL in
the tests was written by hand from memory. The requests in tests/fixtures/package_clients/CLIENT.json were recorded
from the real clients instead - each behind sandbox-ai's real connection proxy with the package guard, the real
registry behind that (scripts/record_package_clients.py; each file says the client's version, where it ran and the
commands). These tests read every recorded request with the code as it is now:

- what a client downloaded is a download of that package and version (cargo's, Composer's GitHub archives, ...);
- no archive leaves a host of the guard's as "no package";
- a host a client fetched an archive from is one the guard knows;
- nothing changed in how a recorded request is read without the fixture saying so.

A new client, or a new version that asks differently: record it again and add its file here."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_clients", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)

FIXTURES = ROOT / "tests/fixtures/package_clients"
# The clients the guard is to know (the task of 2026-12-25), each recorded from the real program.
CLIENTS = ("npm", "pnpm", "yarn-classic", "yarn-berry", "bun", "pip", "uv", "poetry", "cargo", "go", "gem", "bundler",
           "dotnet", "maven", "gradle", "composer")
# What each run asked its client to fetch: (ecosystem, name, version) that must be read as a download.
FETCHED = {
    "npm": [("npm", "left-pad", "1.3.0"), ("npm", "@types/node", "20.11.0"), ("npm", "lodash", "4.17.21")],
    "pnpm": [("npm", "left-pad", "1.3.0"), ("npm", "@types/node", "20.11.0")],
    "yarn-classic": [("npm", "left-pad", "1.3.0"), ("npm", "@types/node", "20.11.0")],
    "yarn-berry": [("npm", "left-pad", "1.3.0"), ("npm", "@types/node", "20.11.0")],
    "bun": [("npm", "left-pad", "1.3.0"), ("npm", "@types/node", "20.11.0")],
    "pip": [("pypi", "requests", "2.31.0"), ("pypi", "six", "1.16.0")],
    "uv": [("pypi", "requests", "2.31.0"), ("pypi", "six", "1.16.0")],
    "poetry": [("pypi", "six", "1.16.0"), ("pypi", "idna", "3.6")],
    "cargo": [("crates", "serde", "1.0.150"), ("crates", "itoa", "1.0.9")],
    "go": [("go", "github.com/google/uuid", "1.6.0"), ("go", "golang.org/x/text", "0.14.0"),
           ("go", "rsc.io/quote", "1.5.2")],
    "gem": [("rubygems", "rake", "13.0.6"), ("rubygems", "rack", "2.2.8")],
    "bundler": [("rubygems", "rake", "13.0.6"), ("rubygems", "rack", "2.2.8")],
    "dotnet": [("nuget", "newtonsoft.json", "13.0.3"), ("nuget", "serilog", "3.1.1")],
    "maven": [("maven", "org.apache.commons:commons-lang3", "3.14.0"), ("maven", "com.google.guava:guava", "33.0.0-jre")],
    "gradle": [("maven", "org.apache.commons:commons-lang3", "3.14.0"),
               ("maven", "androidx.annotation:annotation-jvm", "1.7.1"),
               ("maven", "com.github.ben-manes:gradle-versions-plugin", "0.51.0")],
    # (Composer's archives are GitHub's, named by repository and commit: which package and version a commit is,
    # the guard learns from Packagist's answer - test_composers_archives_are_the_versions_packagist_named)
    "composer": [("packagist", "seldaek/monolog", None), ("packagist", "symfony/polyfill-mbstring", None)],
}
# The listed packages each run asked for: refused by the guard at the recording (the fixture's decision "deny").
REFUSED = {"npm": 3, "pnpm": 1, "yarn-classic": 1, "yarn-berry": 1, "bun": 1, "pip": 1, "uv": 1, "cargo": 1, "go": 3,
           "maven": 2, "composer": 1}
ARCHIVE_TYPES = ("application/zip", "application/gzip", "application/java-archive", "application/x-tar",
                 "application/x-gzip", "application/x-rubygem")
ARCHIVE_ENDS = (".tgz", ".tar.gz", ".whl", ".zip", ".crate", ".gem", ".nupkg", ".jar", ".aar")
# Hosts the clients also ask that hold no packages: Go's checksum database, Packagist's own site (statistics).
NO_REGISTRY = ("sum.golang.org",)


def fixture(client):
    return json.loads((FIXTURES / f"{client}.json").read_text())


def read(guard, request):
    """(ecosystem, kind, name, version) of a recorded request as the guard reads it now."""
    registry = guard.registry([request["host"]], rt.normal_path(request["path"]))
    if registry is None:
        return (None, None, None, None)
    found = rt.package_request(registry[0], registry[1], registry[2])
    if not found:
        return (registry[0], None, None, None)
    return (registry[0], found["kind"], found.get("name"), found.get("version"))


def every_request():
    return [pytest.param(client, request, id=f"{client}:{request['host']}{request['path'][:60]}")
            for client in CLIENTS if (FIXTURES / f"{client}.json").is_file()
            for request in fixture(client)["requests"]]


def test_every_client_has_its_recording():
    for client in CLIENTS:
        document = fixture(client)
        assert document["client"] == client and document["version"] and document["commands"], client
        assert "record_package_clients.py" in document["recorded"] and document["where"], client
        assert len(document["requests"]) >= 5, client
    assert sorted(path.stem for path in FIXTURES.glob("*.json")) == sorted(CLIENTS)


@pytest.mark.parametrize("client", CLIENTS)
def test_what_the_client_fetched_is_read_as_that_download(client):
    guard = rt.PackageGuard({}, {})
    downloads = {(found[0], found[2], found[3]) for found in (read(guard, r) for r in fixture(client)["requests"])
                 if found[1] == "download"}
    for wanted in FETCHED[client]:
        assert wanted in downloads, (client, wanted, sorted(downloads, key=str)[:20])


def test_cargos_download_is_the_shape_review_o1_missed():
    paths = [r["path"] for r in fixture("cargo")["requests"] if r["host"] == "static.crates.io"]
    assert "/crates/serde/1.0.150/download" in paths  # (not /crates/serde/serde-1.0.150.crate)
    assert rt.package_request("crates", "/crates/serde/1.0.150/download")["version"] == "1.0.150"


@pytest.mark.parametrize("client, request_", every_request())
def test_a_recorded_request_is_read_as_at_its_recording(client, request_):
    guard = rt.PackageGuard({}, {})
    assert read(guard, request_) == (request_["ecosystem"], request_["kind"], request_["name"], request_["version"])


@pytest.mark.parametrize("client, request_", every_request())
def test_no_archive_passes_as_no_package(client, request_):
    """An answer that is an archive (its content type, or the file's ending with a status that serves or redirects
    to one) on a host a client fetched packages from is a download the guard judges."""
    if request_["host"] in NO_REGISTRY or request_["method"] != "GET":
        return
    file = request_["path"].split("?")[0].lower()
    archive = request_["type"] in ARCHIVE_TYPES or (
        file.endswith(ARCHIVE_ENDS) and request_["status"] in (200, 302, 303, None))
    if not archive or file.endswith((".4.8.gz", ".gemspec.rz")):  # (RubyGems' index files: no code)
        return
    guard = rt.PackageGuard({}, {})
    assert guard.registry([request_["host"]], rt.normal_path(request_["path"])) is not None, \
        f"{client} fetched an archive from {request_['host']}, a host the guard does not know"
    assert read(guard, request_)[1] == "download", (client, request_["host"], request_["path"])


@pytest.mark.parametrize("client", sorted(REFUSED))
def test_the_listed_packages_were_refused_at_the_recording_and_still_read_as_downloads(client):
    refused = [r for r in fixture(client)["requests"] if r["decision"] == "deny"]
    assert len(refused) == REFUSED[client], (client, [r["path"] for r in refused])
    lists = {"go": rt.PackageList(b"github.com/BufferZoneCorp/grpc-client\tMAL-2026-3627\t*\n")}
    guard = rt.PackageGuard({}, lists)
    for request in refused:
        if "service=git-upload-pack" in request["path"]:  # Go, past the module proxy: the module's repository (O2)
            found = guard.vcs([request["host"]], request["path"])
            assert found and found["name"] == "github.com/BufferZoneCorp/grpc-client" and found["form"] == "vcs"
        else:
            assert read(guard, request)[1] == "download", (client, request["path"])


def test_composers_archives_are_the_versions_packagist_named():
    """Composer asks api.github.com/repos/OWNER/REPO/zipball/COMMIT and is sent on to
    codeload.github.com/OWNER/REPO/legacy.zip/COMMIT: both recorded, both the version Packagist's answer named."""
    requests = fixture("composer")["requests"]
    hosts = {r["host"] for r in requests if r["kind"] == "download"}
    assert hosts == {"api.github.com", "codeload.github.com"}
    guard = rt.PackageGuard({}, {"packagist": rt.PackageList(b"monolog/monolog\tMAL-2026-9\t3.5.0\n")})
    commit = "c915e2634718dbc8a4a15c61b0e62e7a44e14448"
    guard.learn(rt.package_request("packagist", "/p2/monolog/monolog.json"), 200, json.dumps(
        {"packages": {"monolog/monolog": [{"version": "3.5.0", "dist": {"reference": commit}}]}}).encode())
    seen = 0
    for request in requests:
        if commit in request["path"]:
            ecosystem, path, loose = guard.registry([request["host"]], rt.normal_path(request["path"]))
            found = guard.resolved(rt.package_request(ecosystem, path, loose))
            assert (found["name"], found["version"]) == ("monolog/monolog", "3.5.0")
            assert guard.verdict(found)["package"]["malicious"] == "MAL-2026-9"
            seen += 1
    assert seen == 2  # (the zipball and the archive it redirects to)


def test_go_past_the_module_proxy_was_recorded():
    """proxy.golang.org answered 404 for a listed module and Go went on to its repository: the request the guard
    refused there is in the recording (review O2)."""
    requests = fixture("go")["requests"]
    assert any(r["host"] == "proxy.golang.org" and r["status"] == 404 and "grpc-client" in r["path"] for r in requests)
    assert any(r["host"] == "github.com" and r["decision"] == "deny" and
               r["path"] == "/BufferZoneCorp/grpc-client/info/refs?service=git-upload-pack" for r in requests)


# --- live round 6, G3 (= osv-review-2-live L1): Composer's fall back from the archive to the repository ------------
#
# The requests are the ones of the live review's connection log (a clean package: php-http/discovery 1.22.0, three
# days old, its archive denied by the human - and composer went on to `git clone`), read through the proxy's own
# package_found and package_gate. No listed package is fetched anywhere: the "listed" one below is a made-up name.

NOW = 1795000000
COMMIT = "8fdd81fe" + "0" * 32
ARCHIVE = f"/repos/php-http/discovery/zipball/{COMMIT}"
REFS = "/php-http/discovery.git/info/refs?service=git-upload-pack"
PACK = "/php-http/discovery.git/git-upload-pack"


def packagist_answer(name, version, commit, days=3, source=None):
    owner_repo = name
    return json.dumps({"packages": {name: [{
        "name": name, "version": version, "time": rt.utc_stamp(NOW - days * 86400),
        "source": {"type": "git", "url": source or f"https://github.com/{owner_repo}.git", "reference": commit},
        "dist": {"type": "zip", "url": f"https://api.github.com/repos/{owner_repo}/zipball/{commit}",
                 "reference": commit}}]}}).encode()


class Proxy:
    """What package_found and package_gate use of the proxy: the guard, the run's decisions, the human's answer."""

    def __init__(self, guard, answer="deny"):
        self.packages, self.answer, self.asked = guard, answer, []

    def decisions(self):
        return {}

    def all_lifted(self, *hosts, record=None):  # (no Pentest Mode here)
        return None

    package_judged = rt.ProxyServer.package_judged

    def http_ask(self, verdict, method, url, host, path, body, asked_by=None, exact=None, more=None):
        self.asked.append((verdict["rule"], url, more))
        return {"decision": self.answer, "scope": "once", "reason": "answered"}

    def request(self, host, target, method="GET"):
        """(found, refusal, record) of METHOD https://HOST TARGET, as the proxy judges it before it is sent on."""
        found = rt.ProxyServer.package_found(self, host, [("Host", host)], method, target)
        entry = {}
        if found is None:
            return None, None, entry
        refusal = rt.ProxyServer.package_gate(self, found, method, f"https://{host}{target}", host,
                                              target.split("?")[0], entry)
        return found, refusal, entry


def composer_guard(lists=b""):
    guard = rt.PackageGuard({}, {"packagist": rt.PackageList(lists)}, clock=lambda: NOW)
    guard.learn(rt.package_request("packagist", "/p2/php-http/discovery.json"), 200,
                packagist_answer("php-http/discovery", "1.22.0", COMMIT))
    return guard


def test_a_denied_archive_refuses_the_repository_that_would_deliver_it():
    proxy = Proxy(composer_guard())
    # (before anything was refused, Git of the repository is asked about for its young release: re-check H5,
    # test_package_guard_bypass; here the archive comes first, as Composer asks)
    found, refusal, entry = proxy.request("api.github.com", ARCHIVE)
    assert refusal and "php-http/discovery 1.22.0 was released 3 days ago" in refusal and len(proxy.asked) == 1
    for method, target in (("GET", REFS), ("POST", PACK), ("GET", REFS.replace(".git/", "/")),
                           ("GET", REFS.replace("php-http", "PHP-HTTP"))):
        found, again, record = proxy.request("github.com", target, method)
        assert found and found["form"] == "vcs" and again, (method, target)
        assert "php-http/discovery 1.22.0 was released 3 days ago" in again and "repository" in again, again
        assert record["decision"] == "deny" and record["rule"] == "min-age" and \
            record["ruleset"] == rt.PACKAGE_RULESET, record
        assert record["package"]["name"] == "php-http/discovery" and record["package"]["version"] == "1.22.0" and \
            record["package"]["form"] == "vcs" and record["package"]["held"] == "min-age", record
    assert len(proxy.asked) == 1, "the repository's refusal asks nothing anew: the archive's question is the one"
    assert proxy.request("github.com", "/php-http/httplug.git/info/refs?service=git-upload-pack")[0] is None
    assert proxy.request("github.com", "/php-http/discovery/issues")[0] is None


def test_an_archive_the_human_allows_after_all_opens_its_repository_again():
    proxy = Proxy(composer_guard())
    assert proxy.request("api.github.com", ARCHIVE)[1]
    assert proxy.request("github.com", REFS)[1]
    proxy.answer = "allow"
    assert proxy.request("api.github.com", ARCHIVE)[1] is None
    assert proxy.request("github.com", REFS)[0] is None


def test_a_refusal_by_the_runs_setting_covers_the_repository_too():
    guard = rt.PackageGuard({"min_age": "deny"}, {"packagist": rt.PackageList(b"")}, clock=lambda: NOW)
    guard.learn(rt.package_request("packagist", "/p2/php-http/discovery.json"), 200,
                packagist_answer("php-http/discovery", "1.22.0", COMMIT))
    proxy = Proxy(guard)
    assert proxy.request("api.github.com", ARCHIVE)[1] and not proxy.asked
    assert proxy.request("github.com", PACK, "POST")[1]


def test_the_repository_packagist_named_is_the_one_refused_wherever_it_is():
    """source.url on another host than GitHub: the archive's refusal covers what Packagist's answer named."""
    guard = rt.PackageGuard({}, {"packagist": rt.PackageList(b"")}, clock=lambda: NOW)
    guard.learn(rt.package_request("packagist", "/p2/php-http/discovery.json"), 200,
                packagist_answer("php-http/discovery", "1.22.0", COMMIT, source="https://git.example.org/php/Discovery.git"))
    proxy = Proxy(guard)
    assert proxy.request("api.github.com", ARCHIVE)[1]
    assert proxy.request("git.example.org", "/php/discovery.git/info/refs?service=git-upload-pack")[1]
    assert proxy.request("git.example.org", "/php/other.git/info/refs?service=git-upload-pack")[0] is None


LISTED = b"acme-listed/evil-php\tMAL-2026-9\t5.0.2\n"


def test_a_listed_packages_repository_is_refused_from_the_moment_its_metadata_is_seen():
    guard = rt.PackageGuard({}, {"packagist": rt.PackageList(LISTED)}, clock=lambda: NOW)
    guard.learn(rt.package_request("packagist", "/p2/acme-listed/evil-php.json"), 200,
                packagist_answer("acme-listed/evil-php", "5.0.2", "9371eba9" + "0" * 32, days=400,
                                 source="https://git.example.org/mirror/evil.git"))
    proxy = Proxy(guard)
    for host, target, method in (("git.example.org", "/mirror/evil.git/info/refs?service=git-upload-pack", "GET"),
                                 ("git.example.org", "/mirror/evil.git/git-upload-pack", "POST"),
                                 ("github.com", "/acme-listed/evil-php.git/info/refs?service=git-upload-pack", "GET")):
        found, refusal, record = proxy.request(host, target, method)
        assert refusal and "acme-listed/evil-php is a known malicious package (MAL-2026-9" in refusal, (host, refusal)
        assert record["rule"] == "malicious" and record["package"]["malicious"] == "MAL-2026-9" and \
            record["package"]["form"] == "vcs", record
    assert len(proxy.asked) == 3 and all(rule == "malicious" for rule, _, _ in proxy.asked)


def test_a_listed_packages_repository_at_github_is_refused_without_any_metadata():
    """As its archive is (PackageGuard.resolved): by the repository's name, which is the package's at GitHub."""
    proxy = Proxy(rt.PackageGuard({}, {"packagist": rt.PackageList(LISTED)}, clock=lambda: NOW))
    found, refusal, record = proxy.request("github.com", "/Acme-Listed/Evil-PHP/info/refs?service=git-upload-pack")
    assert refusal and "known malicious package" in refusal and record["package"]["form"] == "vcs"
    assert proxy.request("github.com", "/acme-listed/other.git/info/refs?service=git-upload-pack")[0] is None


def test_what_a_hostile_answer_names_as_its_repository_refuses_nothing_else():
    """A package's metadata cannot close another's repository before anything of its own was refused, and names no
    repository that is none (no https URL, a bare host)."""
    guard = rt.PackageGuard({}, {"packagist": rt.PackageList(b"")}, clock=lambda: NOW)
    for source in ("git@github.com:php-http/discovery.git", "https://github.com/", "file:///etc", 7):
        guard.learn(rt.package_request("packagist", "/p2/x/y.json"), 200,
                    packagist_answer("x/y", "1.0.0", "ab" * 20, days=400, source=source))
    proxy = Proxy(guard)
    assert proxy.request("github.com", REFS)[0] is None
    assert proxy.request("github.com", "/info/refs?service=git-upload-pack")[0] is None


def test_the_vcs_question_says_what_is_fetched():
    approvals_spec = importlib.util.spec_from_file_location("approvals_for_clients", ROOT / "sandbox/approvals.py")
    approvals = importlib.util.module_from_spec(approvals_spec)
    approvals_spec.loader.exec_module(approvals)
    text = approvals.package_text({"ecosystem": "packagist", "name": "acme-listed/evil-php", "version": None,
                                   "form": "vcs", "malicious": "MAL-2026-9", "age_days": None})
    assert "its repository, by Git: every version" in text and "module proxy" not in text, text
    go = approvals.package_text({"ecosystem": "go", "name": "example.com/x", "version": None, "form": "vcs",
                                 "malicious": "MAL-2026-1", "age_days": None})
    assert "its repository, not the module proxy: every version" in go


# --- live round 6, L2: a registry you named whose downloads have another shape -------------------------------------

JSR_PACKUMENT = json.dumps({
    "name": "@jsr/std__path", "time": {"created": "2024-01-01T00:00:00Z", "1.1.6": "2025-11-01T00:00:00Z"},
    "versions": {"1.1.6": {"name": "@jsr/std__path", "version": "1.1.6",
                           "dist": {"tarball": "https://npm.jsr.io/~/11/@jsr/std__path/1.1.6.tgz"}}}}).encode()


def jsr_proxy(lists=b""):
    guard = rt.PackageGuard({"registries": {"npm.jsr.io": "npm"}}, {"npm": rt.PackageList(lists)}, clock=lambda: NOW)
    return Proxy(guard)


def test_a_named_registrys_own_download_addresses_are_judged_as_their_package():
    """npm asked https://npm.jsr.io/@jsr%2fstd__path and then /~/11/@jsr/std__path/1.1.6.tgz (the live log): the
    packument names that address for 1.1.6, so the download is that package and version."""
    proxy = jsr_proxy(b"@jsr/std__path\tMAL-2026-5\t1.1.6\n")
    meta = rt.ProxyServer.package_found(proxy, "npm.jsr.io", [("Host", "npm.jsr.io")], "GET", "/@jsr%2fstd__path")
    assert meta and meta["kind"] == "metadata" and meta["name"] == "@jsr/std__path"
    proxy.packages.learn(meta, 200, JSR_PACKUMENT)
    found, refusal, record = proxy.request("npm.jsr.io", "/~/11/@jsr/std__path/1.1.6.tgz")
    assert found["kind"] == "download" and (found["name"], found["version"]) == ("@jsr/std__path", "1.1.6")
    assert refusal and "known malicious package (MAL-2026-5" in refusal
    clean = jsr_proxy()
    clean.packages.learn(meta, 200, JSR_PACKUMENT)
    found, refusal, record = clean.request("npm.jsr.io", "/~/11/@jsr/std__path/1.1.6.tgz")
    assert refusal is None and record["package"]["name"] == "@jsr/std__path" and \
        record["package"]["age_days"] == (NOW - 1761955200) // 86400, record
    assert "unjudged" not in record["package"]


def test_a_download_of_a_named_registry_that_cannot_be_attributed_is_said_once():
    proxy = jsr_proxy()
    found, refusal, record = proxy.request("npm.jsr.io", "/~/11/@jsr/std__fs/1.0.0.tgz")
    assert found and found["kind"] == "unjudged" and refusal is None, "it passes: said, not refused"
    assert record["package"] == {"ecosystem": "npm", "unjudged": True, "unjudged_first": True,
                                 "registry": "npm.jsr.io"}, record
    found, refusal, record = proxy.request("npm.jsr.io", "/~/11/@jsr/std__fs/1.0.1.tgz")
    assert refusal is None and record["package"] == {"ecosystem": "npm", "unjudged": True, "registry": "npm.jsr.io"}
    # what is no download says nothing, and neither does a registry the guard knows by itself
    assert (proxy.request("npm.jsr.io", "/-/ping")[0] or {}).get("kind") != "unjudged"
    assert proxy.request("registry.npmjs.org", "/~/11/x/1.0.0.tgz")[0] is None


def test_the_unjudged_download_is_a_safeguard_record_once():
    spec = importlib.util.spec_from_file_location("safeguards_for_clients", ROOT / "sandbox/safeguards.py")
    safeguards = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(safeguards)
    entry = {"event": "http", "method": "GET", "url": "https://npm.jsr.io/~/11/@jsr/std__fs/1.0.0.tgz", "status": 200,
             "package": {"ecosystem": "npm", "unjudged": True, "unjudged_first": True, "registry": "npm.jsr.io"}}
    entry["time"] = "2026-12-26T00:00:00Z"
    record = safeguards.from_package(entry, "run-1", None)
    assert record and "not judged" in record["what"] + record["why"] and "npm.jsr.io" in record["what"], record
    later = {**entry, "package": {"ecosystem": "npm", "unjudged": True, "registry": "npm.jsr.io"}}
    assert safeguards.from_package(later, "run-1", None) is None
