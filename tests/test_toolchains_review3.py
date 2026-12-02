"""Review round 3 of the toolchains' downloads (0.2.54): each test failed before its fix and stays as the regression.
The MCP review gave mcp_rootfs one deadline for a download (read_https) and a redirect handler that follows https only;
`toolchain add` downloaded its archive and its catalog without either."""
import hashlib
import http.server
import importlib.util
import io
from pathlib import Path
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


t = load("sandbox_toolchains_review3", "toolchains.py")
r = load("sandbox_toolchain_recipes_review3", "toolchain_recipes.py")


class Drip:
    """A local server: /drip sends a byte every INTERVAL seconds under a Content-Length of a megabyte; /redirect sends
    the client on to /plain (a plain http address, as a downgrade would); /plain answers."""

    def __init__(self, interval=0.05):
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):  # noqa: N802
                owner.seen.append(self.path)
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{owner.port}/plain")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", "1048576" if self.path == "/drip" else "5")
                self.end_headers()
                try:
                    if self.path == "/drip":
                        for _ in range(1000):
                            self.wfile.write(b"x")
                            self.wfile.flush()
                            time.sleep(interval)
                    else:
                        self.wfile.write(b"plain")
                except OSError:
                    pass
        self.seen = []
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class AsHttps:
    """A response of the local server that says it came from an https address (the server is plain http: the download
    asks for https only, which a stand-in cannot serve)."""

    def __init__(self, response):
        self.response, self.headers = response, response.headers

    def geturl(self):
        return "https://example.org/x"

    def read(self, size=-1):
        return self.response.read(size)

    def read1(self, size):
        return self.response.read1(size)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.response.close()


@pytest.fixture
def server():
    found = Drip()
    yield found
    found.close()


def test_an_archive_that_drips_is_given_up_whatever_its_size(server, tmp_path):
    """download() read 1 MiB pieces under a timeout for each read: a server that sent a byte every few seconds held
    `toolchain add` for as long as it liked. One deadline for the whole (mcp_rootfs.fetch_seconds of its size)."""
    began = time.monotonic()
    with pytest.raises(TimeoutError, match="not finished within"):
        t.download("https://example.org/go.tar.xz", "0" * 64, tmp_path / "a",
                   opener=lambda url: AsHttps(t.open_archive(server.url("/drip"))), seconds=0.4)
    assert time.monotonic() - began < 5
    assert not (tmp_path / "a").exists()


def test_the_deadline_of_an_archive_comes_from_its_declared_size(server):
    plain = t.open_archive(server.url("/plain"))
    with plain:
        assert t.archive_seconds(plain, 2 << 30) == t.module("mcp_rootfs").fetch_seconds(5)
    assert t.archive_seconds(object(), 2 << 30) == t.module("mcp_rootfs").fetch_seconds(2 << 30)


def test_an_archive_is_not_taken_over_plain_http_after_a_redirect(server, tmp_path):
    """download() looked at the final address after the request was made: the plain address had been asked (and its
    body was never read, but its server saw the request). The redirect to http is refused before it."""
    with pytest.raises(ValueError, match="which is not https: not followed"):
        t.open_archive(server.url("/redirect"))
    assert server.seen == ["/redirect"], "the plain address was never asked"
    with pytest.raises(ValueError, match="not https"):
        t.download("https://example.org/go.tar.xz", "0" * 64, tmp_path / "a",
                   opener=lambda url: t.open_archive(server.url("/redirect")))
    assert server.seen == ["/redirect", "/redirect"]


def test_a_catalog_is_read_under_one_deadline_and_not_over_plain_http(server):
    """read_source took a catalog with urlopen(timeout=30).read(): a drip held it, and a redirect to http was followed."""
    with pytest.raises(TimeoutError, match="not finished within"):
        t.fetch_catalog(server.url("/drip"), seconds=0.4)
    assert t.fetch_catalog(server.url("/plain")) == b"plain"
    with pytest.raises(ValueError, match="not https"):
        t.fetch_catalog(server.url("/redirect"))
    assert "/plain" not in server.seen[-1:]


def test_a_recipe_download_that_drips_is_given_up_too(server, tmp_path):
    """toolchain_recipes.fetch had the same single-read timeout and the same late look at a redirect."""
    step = {"size": 1 << 20, "sha256": "0" * 64}
    with pytest.raises(TimeoutError, match="not finished within"):
        r.fetch(step, "https://example.org/x", tmp_path / "a", opener=lambda url: AsHttps(r.open_download(server.url("/drip"))),
                seconds=0.4)
    with pytest.raises(ValueError, match="not https"):
        r.fetch(step, "https://example.org/x", tmp_path / "b", opener=lambda url: r.open_download(server.url("/redirect")))
    data = b"abc"
    good = {"size": 3, "sha256": hashlib.sha256(data).hexdigest()}
    assert r.fetch(good, "https://example.org/x", tmp_path / "c", opener=lambda url: io.BytesIO(data)) == 3
