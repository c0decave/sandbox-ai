"""A catalog or its signature that cannot be read for a moment (a busy server, a dropped connection: GitHub's raw files in CI
2026-12-26: "Backend.max_conn reached") is read again before the catalog counts as unread or unsigned; one that
is not there (404) is not."""
import importlib.util
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def mcp(monkeypatch):
    spec = importlib.util.spec_from_file_location("mcp_sig_retry", ROOT / "sandbox" / "mcp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "READ_RETRY_SECONDS", 0, raising=False)
    return module


def flaky(failures, answer=b"sig"):
    calls = []

    def fetch(url):
        calls.append(url)
        if len(calls) <= len(failures):
            raise failures[len(calls) - 1]
        return answer
    return fetch, calls


def test_a_signature_read_that_fails_for_a_moment_is_read_again(mcp):
    fetch, calls = flaky([ConnectionResetError("reset"), urllib.error.HTTPError("u", 429, "Too Many", {}, None)])
    assert mcp.read_signature("https://example.org/catalog.json", fetch) == b"sig"
    assert len(calls) == 3


def test_a_signature_that_is_not_there_is_not_read_again(mcp):
    fetch, calls = flaky([urllib.error.HTTPError("u", 404, "Not Found", {}, None)] * 5)
    with pytest.raises(urllib.error.HTTPError):
        mcp.read_signature("https://example.org/catalog.json", fetch)
    assert len(calls) == 1


def test_a_signature_that_never_comes_says_why(mcp):
    fetch, calls = flaky([ConnectionResetError("reset by peer")] * 9)
    found = mcp.catalog_signature("https://example.org/catalog.json", b"{}", fetch=fetch, keys=["k"])
    assert found["state"] == "unsigned" and "reset by peer" in found["reason"], found
    assert len(calls) == mcp.READ_TRIES


def busy():
    return urllib.error.HTTPError("u", 503, "Backend.max_conn reached", {}, None)


def test_a_catalog_downloaded_with_the_others_is_read_again_and_handed_out_once(mcp):
    url = "https://example.org/catalog.json"
    served = {url: b"{}", url + ".sig": b"sig"}
    calls = []

    def fetch(asked):
        calls.append(asked)
        if asked == url and calls.count(url) == 1:
            raise busy()
        if asked not in served:
            raise urllib.error.HTTPError(asked, 404, "Not Found", {}, None)
        return served[asked]
    handed = mcp.downloaded([("mcp", url)], fetch)
    assert handed(url) == b"{}" and calls.count(url) == 2
    with pytest.raises(urllib.error.HTTPError):  # rootfs.json: not there, read once, handed out as it was
        mcp.read_again(url[:-len("catalog.json")] + "rootfs.json", handed)
    assert calls.count(url[:-len("catalog.json")] + "rootfs.json") == 1


def test_a_catalog_read_that_fails_for_a_moment_is_read_again(mcp):
    document = b'{"schema": "axross-mcp-catalog", "version": 1, "entries": [{"name": "x"}]}'
    fetch, calls = flaky([busy(), TimeoutError("slow")], document)
    assert [entry["name"] for entry in mcp.read_catalog("https://example.org/catalog.json", fetch)] == ["x"]
    assert len(calls) == 3


def test_a_read_that_fails_otherwise_is_read_once(mcp):
    """Only a moment's failure is read again: any other one (a file not there, a refusal of the fetch) once."""
    fetch, calls = flaky([OSError("https://example.org/catalog.json.sig: not there")] * 5)
    with pytest.raises(OSError):
        mcp.read_signature("https://example.org/catalog.json", fetch)
    assert len(calls) == 1
