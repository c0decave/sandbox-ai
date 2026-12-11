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
from test_packages_daily import FakeDumps  # noqa: E402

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
    key = release_kit.new_key(tmp_path / "key")
    return key, [(key.kind, key.key)]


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
    assert len(dumps.asked) == 4 and all(url.startswith("http://127.0.0.1:9/") for url in dumps.asked)
    release = forge.releases["osv-malicious"]
    assert release["prerelease"] is True and release["draft"] is False                  # a data release, no version
    assert (release.get("make_latest") == "false") == (forge.kind == "github")           # GitHub: never "Latest"
    names = [asset["name"] for asset in release["assets"]]
    assert sorted(names) == sorted(["osv-malicious.json", "osv-malicious.json.sig", "osv-malicious-npm.list.gz",
                                    "osv-malicious-pypi.list.gz", "osv-malicious-crates.list.gz",
                                    "osv-malicious-go.list.gz"])
    assert names[-1] == "osv-malicious.json", "the manifest last: a client reads it first"
    # what went up is what a client takes (checked again here, from the uploaded bytes)
    folder = tmp_path / "uploaded"
    folder.mkdir()
    for asset in release["assets"]:
        (folder / asset["name"]).write_bytes(forge.blobs[asset["id"]])
    taken = osv.packages().sync(str(folder), tmp_path / "taken" / "osv-malicious", keys=keys, out=lambda line: None)
    assert taken["signed"] and taken["total"] == 8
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
    assert len(deleted) == 6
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
    with pytest.raises(SystemExit, match="no advisory of go"):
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
    assert run(["--from", str(folder)], key, keys, no_download) == 0
    assert len(forge.releases["osv-malicious"]["assets"]) == 6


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
    manifest, files = pk.build([dumps], generated=generated)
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
    assert found["ok"] is True and found["age_days"] == 0 and found["entries"] == 8 and found["problem"] is None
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
    assert any(line.startswith("osv-malicious: 8 entries, made") and "0 days old" in line for line in lines)


def test_the_options_of_release_check_for_it():
    source = (ROOT / "scripts/release_check.py").read_text()
    assert '"--osv-days"' in source and '"--no-osv"' in source and "OSV_MAX_DAYS = 3" in source
