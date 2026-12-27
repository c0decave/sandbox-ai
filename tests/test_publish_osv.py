"""scripts/publish_osv.py: the signed copy of the known malicious packages, built from (fake) OSV dumps, checked as a
client checks it, and uploaded as the release `osv-malicious` to a GitHub and to a Gitea (fake servers on this machine:
no network, no real key, no real token); and scripts/release_check.py's check that a release has a fresh signed one."""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_kit  # noqa: E402
from test_packages_daily import DATADOG, FakeDumps  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
needs_ssh = pytest.mark.skipif(not shutil.which("ssh-keygen"), reason="needs ssh-keygen")
TOKEN = "0123456789abcdef0123456789abcdef01234567"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


osv = load("scripts/publish_osv.py", "publish_osv_under_test")
check = load("scripts/release_check.py", "release_check_for_osv")


class Forge(http.server.ThreadingHTTPServer):
    """The releases API of one repository, as GitHub and as Gitea speak it (what scripts/publish_release.py uses): a
    release is found by its tag, made, changed; assets are uploaded (GitHub: the body, to the uploads path; Gitea: a
    multipart form) and deleted. Everything is recorded, with the token each request carried."""

    def __init__(self, kind):
        super().__init__(("127.0.0.1", 0), Handler)
        self.kind, self.releases, self.requests, self.next, self.blobs = kind, {}, [], 100, {}
        self.api = "/repos/o/r" if kind == "github" else "/api/v1/repos/o/r"
        self.uploads = "/uploads/repos/o/r" if kind == "github" else self.api
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, document=None):
        body = json.dumps(document if document is not None else {}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def route(self, method):
        forge = self.server
        path = self.path.split("?")[0]
        data = self.read()
        forge.requests.append({"method": method, "path": path, "auth": self.headers.get("Authorization"),
                               "type": self.headers.get("Content-Type"), "size": len(data),
                               "json": json.loads(data) if data[:1] == b"{" and "json" in (
                                   self.headers.get("Content-Type") or "") else None})
        for prefix in (forge.api, forge.uploads):
            if path.startswith(prefix):
                path = path[len(prefix):]
                break
        else:
            return self.reply(404)
        found = re.fullmatch(r"/releases/tags/([^/]+)", path)
        if method == "GET" and found:
            release = forge.releases.get(found[1])
            return self.reply(404) if release is None or release["draft"] else self.reply(200, release)
        if method == "GET" and path == "/releases":
            return self.reply(200, [r for r in forge.releases.values()])
        if method == "POST" and path == "/releases":
            document = json.loads(data)
            forge.next += 1
            forge.releases[document["tag_name"]] = {**document, "id": forge.next, "assets": []}
            return self.reply(201, forge.releases[document["tag_name"]])
        found = re.fullmatch(r"/releases/(\d+)", path)
        if method == "PATCH" and found:
            release = next(r for r in forge.releases.values() if r["id"] == int(found[1]))
            release.update(json.loads(data))
            return self.reply(200, release)
        found = re.fullmatch(r"/releases/(\d+)/assets", path)
        if method == "POST" and found:
            release = next(r for r in forge.releases.values() if r["id"] == int(found[1]))
            name = re.search(r"name=([^&]+)", self.path)[1]
            forge.next += 1
            if "multipart/form-data" in (self.headers.get("Content-Type") or ""):  # (Gitea: the file is a form field)
                boundary = self.headers["Content-Type"].split("boundary=")[1].encode()
                data = data.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n--" + boundary + b"--", 1)[0]
            forge.blobs[forge.next] = data
            release["assets"].append({"name": name, "id": forge.next, "size": len(data), "state": "uploaded"})
            return self.reply(201, {"name": name})
        found = re.fullmatch(r"/releases/assets/(\d+)", path) if forge.kind == "github" else \
            re.fullmatch(r"/releases/\d+/assets/(\d+)", path)
        if method == "DELETE" and found:
            for release in forge.releases.values():
                release["assets"] = [a for a in release["assets"] if a["id"] != int(found[1])]
            return self.reply(204)
        return self.reply(404)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PATCH(self):
        self.route("PATCH")

    def do_DELETE(self):
        self.route("DELETE")


@pytest.fixture(params=["github", "gitea"])
def forge(request, monkeypatch):
    server = Forge(request.param)
    pr = osv.publisher()
    # (publish_release's own endpoints name GitHub's hosts by https: the fake speaks the same API on this machine)
    monkeypatch.setattr(pr, "endpoints", lambda source: (request.param, server.url + server.api,
                                                         server.url + server.uploads))
    monkeypatch.setattr(osv, "publisher", lambda: pr)
    yield server
    server.shutdown()


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_OSV_DUMPS", "http://127.0.0.1:9")
    monkeypatch.setenv("SANDBOX_AI_TOKEN", TOKEN)
    monkeypatch.setenv("SANDBOX_AI_DATADOG_DATASET", "http://127.0.0.1:9/datadog")
    # (the floors are the real lists': the fakes hold a handful of advisories - the floors have their own test)
    monkeypatch.setattr(osv, "FLOORS", {**dict.fromkeys(osv.FLOORS, 0), "npm": 1, "pypi": 1, "crates": 1, "go": 1})
    monkeypatch.setattr(osv, "DATADOG_FLOORS", {"npm": 1, "pypi": 1})
    key = release_kit.new_key(tmp_path / "key")
    return key, [(key.kind, key.key)]


V2 = ["osv-malicious-2.json", "osv-malicious-2.json.sig",
      *(f"osv-malicious-2-{ecosystem}.list.gz" for ecosystem in osv.packages().ECOSYSTEMS)]
V1 = ["osv-malicious.json", "osv-malicious.json.sig",
      *(f"osv-malicious-{ecosystem}.list.gz" for ecosystem in ("npm", "pypi", "crates", "go"))]


def run(args, key, keys, fetch=None):
    return osv.main(["--source", "https://forge.example/o/r", "--sign", str(key.path), *args], fetch=fetch, keys=keys)


def test_the_two_kinds_of_forge_are_told_apart_the_way_releases_do():
    pr = osv.publisher()
    assert pr.endpoints("https://github.com/o/r")[0] == "github"
    assert pr.endpoints("https://git.example.org/o/r")[0] == "gitea"


@needs_ssh
def test_the_copy_is_built_checked_and_uploaded_to_the_release_osv_malicious(forge, setup, capsys, tmp_path):
    key, keys = setup
    dumps = FakeDumps()
    assert run([], key, keys, dumps) == 0
    assert len(dumps.asked) == 8 and all(url.startswith("http://127.0.0.1:9/") for url in dumps.asked)
    assert dumps.datadog == [f"http://127.0.0.1:9/datadog/samples/{name}/manifest.json" for name in ("npm", "pypi")]
    release = forge.releases["osv-malicious"]
    assert release["prerelease"] is True and release["draft"] is False                  # a data release, no version
    assert (release.get("make_latest") == "false") == (forge.kind == "github")           # GitHub: never "Latest"
    names = [asset["name"] for asset in release["assets"]]
    assert sorted(names) == sorted(V2 + V1)  # this format, and format 1 beside it for sandbox-ai until 0.2.86
    assert names[-2:] == ["osv-malicious-2.json", "osv-malicious.json"], "the manifests last: a client reads them first"
    # what went up is what a client takes (checked again here, from the uploaded bytes)
    folder = tmp_path / "uploaded"
    folder.mkdir()
    for asset in release["assets"]:
        (folder / asset["name"]).write_bytes(forge.blobs[asset["id"]])
    taken = osv.packages().sync(str(folder), tmp_path / "taken" / "osv-malicious", keys=keys, out=lambda line: None)
    # (9 of OSV's, and Datadog's dd-only-evil, left-pad 1.3.9, dd-only and requests 2.98.0)
    assert taken["signed"] and taken["total"] == 13 and taken["format"] == 2
    assert taken["sources"] == {"datadog": osv.DATADOG_SOURCE}
    old = osv.packages().sync(str(folder), tmp_path / "old" / "osv-malicious", keys=keys, out=lambda line: None, only=1)
    assert old["signed"] and old["total"] == 8 and old["format"] == 1 and old["sources"] == {}
    # the token travelled in the header of each request, and is nowhere in what was said
    assert forge.requests and all(r["auth"] == f"token {TOKEN}" for r in forge.requests)
    said = capsys.readouterr()
    assert TOKEN not in said.out + said.err and "published:" in said.err
    # the create call went to the right place: this repository's releases, with the tag
    made = next(r for r in forge.requests if r["method"] == "POST" and r["path"].endswith("/releases"))
    assert made["json"]["tag_name"] == "osv-malicious" and made["json"]["prerelease"] is True


@needs_ssh
def test_a_second_run_replaces_the_assets_and_keeps_one_release(forge, setup):
    key, keys = setup
    assert run([], key, keys, FakeDumps()) == 0
    first = {a["name"]: a["id"] for a in forge.releases["osv-malicious"]["assets"]}
    assert run([], key, keys, FakeDumps()) == 0
    assert list(forge.releases) == ["osv-malicious"]
    second = {a["name"]: a["id"] for a in forge.releases["osv-malicious"]["assets"]}
    assert sorted(second) == sorted(first) and not set(first.values()) & set(second.values())  # all replaced
    deleted = [r for r in forge.requests if r["method"] == "DELETE"]
    assert len(deleted) == len(V1 + V2)
    assert forge.releases["osv-malicious"]["prerelease"] is True


@needs_ssh
def test_a_copy_a_client_would_refuse_is_never_uploaded(forge, setup, tmp_path):
    key, keys = setup
    stranger = release_kit.new_key(tmp_path / "stranger")
    with pytest.raises(SystemExit, match="a client would refuse this copy"):
        osv.main(["--source", "https://forge.example/o/r", "--sign", str(stranger.path)], fetch=FakeDumps(), keys=keys)
    assert forge.requests == [] and forge.releases == {}                              # not one request, not a release


@needs_ssh
def test_a_dump_that_did_not_come_whole_is_not_uploaded(forge, setup):
    key, keys = setup
    dumps = FakeDumps()
    dumps.zips["Go"] = dumps.zips["Go"][:0] or dump_without_advisories()
    with pytest.raises(SystemExit, match="too few advisories in the dumps: go 0 .at least 1."):
        run([], key, keys, dumps)
    assert forge.requests == []


def dump_without_advisories():
    import io
    import zipfile
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("GHSA-x.json", "{}")
    return buffer.getvalue()


@needs_ssh
def test_a_failed_download_uploads_nothing(forge, setup):
    key, keys = setup
    with pytest.raises(ValueError, match="connection refused"):
        run([], key, keys, FakeDumps("connection refused"))
    assert forge.requests == []


@needs_ssh
def test_dry_run_builds_and_checks_but_asks_the_server_nothing_and_needs_no_token(forge, setup, monkeypatch, capsys):
    key, keys = setup
    monkeypatch.delenv("SANDBOX_AI_TOKEN")
    assert run(["--dry-run"], key, keys, FakeDumps()) == 0
    assert forge.requests == []
    assert "--dry-run: would upload" in capsys.readouterr().err


@needs_ssh
def test_dumps_you_fetched_are_taken_with_from_and_nothing_is_downloaded(forge, setup, tmp_path):
    key, keys = setup
    folder = tmp_path / "dumps"
    folder.mkdir()
    for theirs, data in FakeDumps().zips.items():
        (folder / f"{theirs}.zip").write_bytes(data)
    for name, document in DATADOG.items():
        (folder / f"{name}.json").write_text(json.dumps(document))
    assert run(["--from", str(folder), "--datadog", str(folder)], key, keys, no_download) == 0
    assert len(forge.releases["osv-malicious"]["assets"]) == len(V1 + V2)


def no_download(*args, **kwargs):
    raise AssertionError("a dump was downloaded")


def test_it_needs_a_token_and_a_key(setup, tmp_path, monkeypatch):
    key, keys = setup
    monkeypatch.delenv("SANDBOX_AI_TOKEN")
    with pytest.raises(SystemExit, match="set SANDBOX_AI_TOKEN"):
        run([], key, keys, no_download)
    monkeypatch.setenv("SANDBOX_AI_TOKEN", TOKEN)
    with pytest.raises(SystemExit, match="no release key"):
        osv.main(["--source", "https://forge.example/o/r", "--sign", str(tmp_path / "nokey")], fetch=no_download)
    with pytest.raises(SystemExit, match="plain http"):
        osv.main(["--source", "http://forge.example/o/r", "--sign", str(key.path)], fetch=no_download)


# --- scripts/release_check.py: a release is complete with a fresh signed copy ---------------------------------------------------

class Release(http.server.BaseHTTPRequestHandler):
    """SOURCE/releases/download/osv-malicious/NAME: the files of a folder, or nothing (404)."""
    folder = None

    def do_GET(self):
        name = self.path.rsplit("/", 1)[-1]
        path = type(self).folder / name if type(self).folder else None
        if path is not None and path.is_file() and "/releases/download/osv-malicious/" in self.path:
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def served():
    Release.folder = None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Release)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/o/r"
    server.shutdown()


def publish_to(folder, key, generated):
    pk = osv.packages()
    dumps = folder.parent / "fake-dumps"
    dumps.mkdir(exist_ok=True)
    for theirs, data in FakeDumps().zips.items():
        (dumps / f"{theirs}.zip").write_bytes(data)
    for shape in pk.FORMATS:  # (both, as scripts/publish_osv.py publishes them)
        manifest, files = pk.build([dumps], generated=generated, format=shape)
        pk.write_published(folder, manifest, files, key.path)


@needs_ssh
def test_release_check_fails_without_a_fresh_signed_copy(served, setup, tmp_path):
    key, keys = setup
    # no release osv-malicious at all
    found = check.check_osv(served, tmp_path / "work", keys=keys)
    assert found["ok"] is False and "osv-malicious is missing" in found["problem"] and "publish_osv.py" in found["problem"]
    # a fresh signed one
    folder = tmp_path / "published"
    publish_to(folder, key, osv.packages().stamp())
    Release.folder = folder
    found = check.check_osv(served, tmp_path / "work", keys=keys)
    assert found["ok"] is True and found["age_days"] == 0 and found["entries"] == 9 and found["problem"] is None
    # an old one
    old = tmp_path / "old"
    publish_to(old, key, "2020-01-01T00:00:00Z")
    Release.folder = old
    found = check.check_osv(served, tmp_path / "work", keys=keys)
    assert found["ok"] is False and "days old" in found["problem"] and "at most 3" in found["problem"]
    assert check.check_osv(served, tmp_path / "work", max_days=10 ** 5, keys=keys)["ok"] is True
    # one nobody of this checkout's keys signed
    stranger = release_kit.new_key(tmp_path / "stranger")
    other = tmp_path / "other"
    pk = osv.packages()
    dumps = tmp_path / "fake-dumps"
    manifest, files = pk.build([dumps], generated=pk.stamp())
    pk.write_published(other, manifest, files, stranger.path)
    Release.folder = other
    found = check.check_osv(served, tmp_path / "work", keys=keys)
    assert found["ok"] is False and "refused by a client" in found["problem"]
    # unsigned
    unsigned = tmp_path / "unsigned"
    pk.write_published(unsigned, manifest, files, None)
    Release.folder = unsigned
    assert "refused by a client" in check.check_osv(served, tmp_path / "work", keys=keys)["problem"]


@needs_ssh
def test_a_ready_release_is_not_ready_while_the_copy_is_missing(served, setup, tmp_path):
    key, keys = setup
    ready = {"version": "1.2.3", "ready": True, "problems": []}
    missing = check.with_osv(dict(ready, problems=[]), served, tmp_path / "work", keys=keys)
    assert missing["ready"] is False and "osv-malicious is missing" in missing["problems"][0]
    assert missing["osv"]["ok"] is False
    folder = tmp_path / "published"
    publish_to(folder, key, osv.packages().stamp())
    Release.folder = folder
    fine = check.with_osv(dict(ready, problems=[]), served, tmp_path / "work", keys=keys)
    assert fine["ready"] is True and fine["problems"] == [] and fine["osv"]["ok"] is True
    lines = []
    check.table({**fine, "ci": False, "tried": True, "signature": {"signer": "k"}, "release": None,
                 "files": [{"name": "x", "present": True, "listed": True, "sha256": "ok", "test": None}]}, lines.append)
    assert any(line.startswith("osv-malicious: 9 entries, made") and "0 days old" in line for line in lines)


def test_the_options_of_release_check_for_it():
    source = (ROOT / "scripts/release_check.py").read_text()
    assert '"--osv-days"' in source and '"--no-osv"' in source and "OSV_MAX_DAYS = 3" in source


# --- a private source (a Gitea that serves a release's files only to a login): the token it was given goes along -----

class Private(Release):
    """As Release, but a release's files are only for `Authorization: token TOKEN` - without it a private Gitea says 404
    (it never admits that the repository is there). Every request is recorded with the header it carried."""
    seen = []

    def do_GET(self):
        type(self).seen.append((self.headers.get("Host"), self.path, self.headers.get("Authorization")))
        if self.headers.get("Authorization") != f"token {TOKEN}":
            self.send_response(404)
            self.end_headers()
            return
        super().do_GET()


@pytest.fixture
def private():
    Private.folder, Private.seen = None, []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Private)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/o/r"
    server.shutdown()


@needs_ssh
def test_release_check_reads_the_copy_of_a_private_source_with_the_token_it_was_given(private, setup, tmp_path, monkeypatch):
    """Live 0.2.81: scripts/release_check.py against a private Gitea said "the release osv-malicious is missing" though
    the copy was there - packages.sync downloaded without the token (404 without a login)."""
    key, keys = setup
    folder = tmp_path / "published"
    publish_to(folder, key, osv.packages().stamp())
    Private.folder = folder
    found = check.check_osv(private, tmp_path / "work", keys=keys)
    assert found["ok"] is True and found["entries"] == 9 and found["problem"] is None, found
    # (a request goes without the token first; only a 404 of the source's own host is asked again with it)
    assert Private.seen[0][2] is None and {header for _host, _path, header in Private.seen} == {None, f"token {TOKEN}"}
    monkeypatch.delenv("SANDBOX_AI_TOKEN")  # without one it is what it was: not there - and the check says why
    Private.seen.clear()
    found = check.check_osv(private, tmp_path / "work", keys=keys)
    assert found["ok"] is False and "osv-malicious is missing" in found["problem"]
    assert "SANDBOX_AI_TOKEN" in found["problem"], found["problem"]
    assert {header for _host, _path, header in Private.seen} == {None}


@needs_ssh
def test_packages_sync_from_a_private_source_end_to_end(private, setup, tmp_path, monkeypatch):
    """`sandbox-ai packages sync --source URL` (the real command, a subprocess) takes the token of SANDBOX_AI_TOKEN."""
    import subprocess
    key, keys = setup
    folder = tmp_path / "published"
    publish_to(folder, key, osv.packages().stamp())
    Private.folder = folder
    env = {**os.environ, "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CONFIG_HOME": str(tmp_path / "config"),
           "HOME": str(tmp_path / "home")}
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "packages.py"), "sync", "--source",
                           f"{private}/releases/download/osv-malicious", "--json"], env=env, capture_output=True,
                          text=True, timeout=120)
    # (the copy is signed by this test's own key, which the real command does not trust: it got as far as the signature)
    assert "HTTP 404" not in done.stderr + done.stdout, done.stderr + done.stdout
    assert Private.seen and {header for _host, _path, header in Private.seen} == {None, f"token {TOKEN}"}


class Elsewhere(http.server.BaseHTTPRequestHandler):
    """Another host (another port): records what it is asked with."""
    seen = []

    def do_GET(self):
        type(self).seen.append((self.path, self.headers.get("Authorization")))
        self.send_response(404)
        self.end_headers()

    def log_message(self, *args):
        pass


def test_the_token_never_follows_a_redirect_to_another_host(tmp_path, monkeypatch):
    packages = osv.packages()
    monkeypatch.setenv("SANDBOX_AI_TOKEN", TOKEN)
    Elsewhere.seen = []
    other = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Elsewhere)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    seen = []

    class Source(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("Authorization")))
            if self.path.startswith("/away/"):  # a redirect to the other host
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{other.server_address[1]}/stolen")
            elif self.path.startswith("/same/"):  # and one on the same host: the token stays
                self.send_response(302)
                self.send_header("Location", "/o/r/releases/download/osv-malicious/after-redirect")
            else:
                self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass
    source = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Source)
    threading.Thread(target=source.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{source.server_address[1]}"
    try:
        read, _where = packages.source_reader(f"{base}/away")
        with pytest.raises(packages.NotPublished):
            read("x", 1 << 10)
        read, _where = packages.source_reader(f"{base}/same")
        with pytest.raises(packages.NotPublished):
            read("x", 1 << 10)
        # (the one reader that is given no token never sends one)
        monkeypatch.delenv("SANDBOX_AI_TOKEN")
        with pytest.raises(packages.NotPublished):
            packages.source_reader(f"{base}/same")[0]("y", 1 << 10)
    finally:
        source.shutdown()
        other.shutdown()
    after = "/o/r/releases/download/osv-malicious/after-redirect"
    # (every request goes without the token first; a 404 that is the source's own is asked again with it, one that came
    # from another host (a redirect away) never is: the token reaches no other host)
    assert seen[0] == ("/away/x", None) and Elsewhere.seen == [("/stolen", None)], (seen, Elsewhere.seen)
    assert seen[1:5] == [("/same/x", None), (after, None), ("/same/x", f"token {TOKEN}"), (after, f"token {TOKEN}")], seen
    assert [header for _path, header in seen[5:]] == [None, None], seen
    assert len(seen) == 7, seen


class Plain(http.server.BaseHTTPRequestHandler):
    """A source: /public/ has its files for anyone, everything else says 404. Records what each request carried."""
    seen = []

    def do_GET(self):
        type(self).seen.append((self.path, self.headers.get("Authorization")))
        if self.path.startswith("/public/"):
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def plain():
    Plain.seen = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Plain)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


BAD_TOKENS = ["short", "has space in it 123", "line\nbreak12345678", "x" * 600]


@pytest.mark.parametrize("token", BAD_TOKENS)
def test_a_token_that_is_no_token_is_never_sent(token, plain, monkeypatch):
    """A malformed token is an error only where it would be sent (the retry after a 404): a public source syncs fine."""
    packages = osv.packages()
    monkeypatch.setenv("SANDBOX_AI_TOKEN", token)
    assert packages.source_reader(f"{plain}/public")[0]("x", 10) == b"ok"
    with pytest.raises(ValueError, match="SANDBOX_AI_TOKEN") as caught:
        packages.source_reader(f"{plain}/private")[0]("x", 10)
    assert not isinstance(caught.value, packages.NotPublished)
    assert {header for _path, header in Plain.seen} == {None}, "nothing was sent with it"


def test_a_public_source_is_read_without_the_token_even_where_one_is_set(plain, monkeypatch):
    packages = osv.packages()
    monkeypatch.setenv("SANDBOX_AI_TOKEN", TOKEN)
    assert packages.source_reader(f"{plain}/public")[0]("x", 10) == b"ok"
    assert Plain.seen == [("/public/x", None)]


def test_a_404_hint_about_the_token_only_where_it_is_the_source_s_own_and_none_was_sent(plain, monkeypatch):
    """"a private source needs SANDBOX_AI_TOKEN" says what to do; a 404 of another host (a redirect away) or after the
    token went along is no sign of a private source."""
    packages = osv.packages()
    other = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Elsewhere)
    threading.Thread(target=other.serve_forever, daemon=True).start()

    class Away(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{other.server_address[1]}/gone")
            self.end_headers()

        def log_message(self, *args):
            pass
    away = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Away)
    threading.Thread(target=away.serve_forever, daemon=True).start()
    try:
        monkeypatch.delenv("SANDBOX_AI_TOKEN", raising=False)
        with pytest.raises(packages.NotPublished, match="SANDBOX_AI_TOKEN"):
            packages.fetch(f"{plain}/private/x", 10)
        with pytest.raises(packages.NotPublished) as caught:
            packages.fetch(f"http://127.0.0.1:{away.server_address[1]}/x", 10)
        assert "SANDBOX_AI_TOKEN" not in str(caught.value), "the 404 came from another host"
        host = f"127.0.0.1:{plain.rsplit(':', 1)[1]}"
        with pytest.raises(packages.NotPublished) as caught:
            packages.fetch(f"{plain}/private/x", 10, token=TOKEN, token_host=host)
        assert "SANDBOX_AI_TOKEN" not in str(caught.value), "the token went along"
    finally:
        away.shutdown()
        other.shutdown()


def test_the_token_is_never_sent_over_plain_http_to_another_machine(monkeypatch):
    packages = osv.packages()
    monkeypatch.setenv("SANDBOX_AI_TOKEN", TOKEN)
    with pytest.raises(ValueError, match="https"):
        packages.source_reader("http://forge.example/o/r")  # (check_url: not a source at all)
