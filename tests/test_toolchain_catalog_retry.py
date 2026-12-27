"""The toolchain catalog (toolchains.json), its signature and an MCP server's root file system read again when they fail
for a moment (weekly bug-class review 2026-12-27, R1-C, B6): 89992cfca made the MCP catalog's reads try again after
GitHub's raw files answered "Backend.max_conn reached" (503) in CI, but toolchains.json and its .sig - read from the
same host - were read once: a busy moment made the catalog unread (`toolchain add` failed) or unsigned (every
toolchain refused, "no rust"), and a root file system's download failed `mcp add` for Bubblewrap. A file that is not
there (404) is read once."""
import hashlib
import importlib.util
import json
import subprocess
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"retry_{name}", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def t(monkeypatch, tmp_path):
    module = load("toolchains")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(module.module("mcp_rootfs"), "READ_RETRY_SECONDS", 0, raising=False)
    return module


def busy(url="u"):
    return urllib.error.HTTPError(url, 503, "Backend.max_conn reached", {}, None)


def gone(url="u"):
    return urllib.error.HTTPError(url, 404, "Not Found", {}, None)


@pytest.fixture(scope="module")
def signing_key(tmp_path_factory):
    directory = tmp_path_factory.mktemp("retry-key")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(directory / "key")],
                   check=True)
    kind, key = (directory / "key.pub").read_text().split()[:2]
    return directory / "key", [(kind, key)]


def served(t, signing_key, failures):
    """A fetch of the catalog URL and its .sig that raises FAILURES[url] (a list, one per read) first; its calls."""
    key, _trusted = signing_key
    document = json.dumps({"schema": t.SCHEMA, "version": 1, "toolchains": []}).encode()
    k = t.module("release_keys")
    url = "https://example.org/toolchains.json"
    files = {url: document, url + ".sig": k.sign(document, key, k.MCP)}
    calls = []

    def fetch(asked):
        calls.append(asked)
        pending = failures.get(asked) or []
        if pending:
            raise pending.pop(0)
        return files[asked]
    return url, fetch, calls


def test_a_toolchain_catalog_and_its_signature_that_fail_for_a_moment_are_read_again(t, signing_key):
    url, fetch, calls = served(t, signing_key, {"https://example.org/toolchains.json": [busy(), TimeoutError("slow")],
                                                "https://example.org/toolchains.json.sig": [ConnectionResetError()]})
    entries, signature, problems = t.read_catalog(url, fetch=fetch, keys=signing_key[1])
    assert signature["state"] == "good", signature
    assert calls.count(url) == 3 and calls.count(url + ".sig") == 2


def test_a_toolchain_catalog_that_is_not_there_is_read_once(t, signing_key):
    url, fetch, calls = served(t, signing_key, {"https://example.org/toolchains.json": [gone()] * 5})
    with pytest.raises(ValueError, match="not published there"):
        t.read_catalog(url, fetch=fetch, keys=signing_key[1])
    assert calls.count(url) == 1


def test_a_signature_that_never_comes_leaves_it_unsigned_after_its_reads(t, signing_key):
    url, fetch, calls = served(t, signing_key, {"https://example.org/toolchains.json.sig": [busy()] * 9})
    _entries, signature, _problems = t.read_catalog(url, fetch=fetch, keys=signing_key[1])
    assert signature["state"] == "unsigned" and calls.count(url + ".sig") == t.module("mcp_rootfs").READ_TRIES


def test_a_root_file_system_that_fails_for_a_moment_is_downloaded_again(monkeypatch):
    r = load("mcp_rootfs")
    monkeypatch.setattr(r, "READ_RETRY_SECONDS", 0)
    data = b"rootfs"
    reads = []

    def read(url):
        reads.append(url)
        if len(reads) < 3:
            raise busy(url) if len(reads) == 1 else ConnectionResetError("reset")
        return data
    assert r.fetch("https://example.org/r.tar.zst", hashlib.sha256(data).hexdigest(), read) == data
    assert len(reads) == 3
    reads.clear()
    with pytest.raises(urllib.error.HTTPError):
        r.fetch("https://example.org/r.tar.zst", hashlib.sha256(data).hexdigest(), lambda url: reads.append(url) or (
            _ for _ in ()).throw(gone(url)))
    assert len(reads) == 1


def test_every_https_read_of_a_catalog_or_rootfs_goes_through_the_retry():
    """SCAN: each https read of a catalog, a signature or a root file system goes through the retry - the pattern of
    89992cfca, found again in toolchains.py. The function that reads over https either retries itself, or is called
    by the retry only (mcp's read_source, by read_again); a new reader that reads once fails here."""
    import re

    def owner(text, at):
        start = text.rfind("\ndef ", 0, at)
        return text[start + 5:text.index("(", start)]

    def body(text, function):
        start = text.index(f"\ndef {function}(")
        return text[start:text.find("\ndef ", start + 1)]
    for name in ("toolchains", "mcp_rootfs", "mcp_02_mounts_images_catalog"):
        text = (ROOT / "sandbox" / f"{name}.py").read_text()
        readers = {owner(text, match.start()) for match in re.finditer(r"\bfetch_catalog\)?[(,]|read_https\(u,", text)
                   if not text[text.rfind("\n", 0, match.start()):match.start()].lstrip().startswith("def ")}
        assert readers, name
        for reader in readers:
            if "again(" in body(text, reader):
                continue
            callers = {owner(text, match.start()) for match in re.finditer(rf"(?<![\w.]){reader}\(", text)} - {reader}
            assert callers and all("again" in caller for caller in callers), \
                f"{name}.{reader} reads over https once (callers: {sorted(callers)})"


def test_a_toolchain_archive_or_a_recipes_download_that_a_busy_server_refuses_is_asked_again(t, tmp_path):
    """A toolchain's archive (GitHub's release assets, as the catalog) and a recipe's download answered 503 once: asked
    again before `toolchain add` fails; a 404 is asked once."""
    import io
    data = b"archive"

    class Response(io.BytesIO):
        def geturl(self):
            return "https://example.org/go.tar.xz"
    opened = []

    def opener(url):
        opened.append(url)
        if len(opened) == 1:
            raise busy(url)
        return Response(data)
    assert t.download("https://example.org/go.tar.xz", hashlib.sha256(data).hexdigest(), tmp_path / "a",
                      opener=opener) == len(data)
    assert len(opened) == 2
    recipes = t.module("toolchain_recipes")
    recipes.rootfs_module().READ_RETRY_SECONDS = 0
    opened.clear()
    step = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    assert recipes.fetch(step, "https://example.org/go.tar.xz", tmp_path / "b", opener=opener) == len(data)
    assert len(opened) == 2
    opened.clear()
    with pytest.raises(urllib.error.HTTPError):
        t.download("https://example.org/go.tar.xz", "0" * 64, tmp_path / "c",
                   opener=lambda url: opened.append(url) or (_ for _ in ()).throw(gone(url)))
    assert len(opened) == 1
