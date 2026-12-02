"""Review round 3 of the MCP servers' own files (mcp_copy.py, mcp_egress.py, the catalog, the probes). Permanent regression
tests."""
import argparse
import json
import sys
import importlib.util
import os
from pathlib import Path
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_mcp_review3", "mcp.py")
mc = m.copy_module()


def test_an_import_file_that_does_not_end_is_read_up_to_the_limit_only(tmp_path, monkeypatch):
    """`mcp import FILE` read the whole file into memory and cut it afterwards: a FIFO or a device (/dev/zero) that never
    ends took all the memory before the "larger than 1 MiB" refusal came."""
    monkeypatch.setattr(mc, "DOCUMENT_LIMIT", 1000)
    fifo = tmp_path / "export.fifo"
    os.mkfifo(fifo)
    written = []

    def writer():
        try:
            with open(fifo, "wb") as stream:
                for _ in range(200):  # 200 KB: more than a pipe holds, so a reader that stops makes this one stop
                    stream.write(b"x" * 1000)
                    stream.flush()
                    written.append(1000)
        except OSError:
            pass
    thread = threading.Thread(target=writer, daemon=True)
    thread.start()
    args = argparse.Namespace(file=str(fifo), catalog=[], as_name=None, replace=False, path=[], drop_path=[],
                              unsigned=False, secrets_later=False, pull_image=False, no_vpn=False, current_pin=False,
                              dry_run=True, json=False, yes=False)
    with pytest.raises(ValueError, match="larger than"):
        mc.import_main(args)
    thread.join(10)
    assert sum(written) < 200_000


# --- mcp_egress: a release the watch refuses is tried again, its names are written once ----------------------------------

sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "sandbox"))
import test_mcp_targets as T  # noqa: E402


def test_a_refused_release_does_not_append_the_same_names_to_the_hosts_file_at_each_try(tmp_path):
    """Watch.release appended a released name's lines to the server's /etc/hosts before the watch had opened anything:
    a release it kept refusing (nft said no) was tried each second - the file got the same lines each time."""
    eg = T.eg
    hosts = tmp_path / "egress-hosts"
    hosts.write_text("127.0.0.1\tlocalhost\n")
    (tmp_path / "egress-released.json").write_text(json.dumps({"allow_hosts": ["gitea.lan.example:3000"]}))
    fake = T.FakeWatcher(answer={"problem": "nft refused the release"})
    config = T.config_in(tmp_path, hosts_file=str(hosts))
    watch = eg.Watch.started(config, ["egress-watch"], popen=lambda command, **o: fake,
                             lookup=lambda name, port: ["192.168.1.10"], own=[], every=3600)
    for _ in range(3):
        assert watch.release() is False
    assert hosts.read_text().count("gitea.lan.example") == 1
    watch.close()


# --- tools/list pagination (nextCursor) in the three clients that read a server's list -----------------------------------

import mcp_standins  # noqa: E402


@pytest.mark.parametrize("era", ["legacy-paged", "modern-paged"])
def test_the_build_smoke_reads_every_page_of_a_tool_list(tmp_path, era):
    """The smoke read the first page only: a server that lists its tools in pages failed against its own tools.json
    ("missing: ...") although it offered them all."""
    B = m.build_module()
    failures = B.run_checks({"expect_tools": ["echo"]}, ["echo", "second", "third"], mcp_standins.command(era), {}, {},
                            True, tmp_path / "log", lambda text: None)
    assert failures == [], failures


@pytest.mark.parametrize("era", ["legacy-paged", "modern-paged"])
def test_mcp_check_names_the_tools_of_every_page(era):
    import subprocess
    found = m.handshake("unused", timeout=20, popen=lambda argv, **kw: subprocess.Popen(
        mcp_standins.command(era), **kw))
    assert found == (["echo", "second", "third"], None)


def test_the_endpoint_probe_names_the_tools_of_every_page():
    import test_mcp_http_revisions as R
    import endpoints
    endpoint = R.Endpoint("paged")
    try:
        found = endpoints.probe(endpoint.url, timeout=5)
        assert found["ok"] and found["tools"] == ["bad_mark", "execute_sql"], found
    finally:
        endpoint.close()


# --- downloads: one deadline for the whole, never down to plain http ---------------------------------------------------

import http.server  # noqa: E402
import time  # noqa: E402

rootfs = m.rootfs_module()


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


def test_a_download_that_drips_is_given_up_whatever_its_size():
    """http_get (the build's source archive, the commit's SHA) and the rootfs fetch had a timeout for each read only: a
    server that sent a byte every few seconds held them forever."""
    server = Drip()
    try:
        began = time.monotonic()
        with pytest.raises(TimeoutError, match="not finished within"):
            rootfs.read_https(server.url("/drip"), 128 << 20, seconds=0.4)
        assert time.monotonic() - began < 5
        assert rootfs.read_https(server.url("/plain"), 128 << 20) == b"plain"
    finally:
        server.close()


def test_a_download_whose_headers_drip_is_given_up_at_the_deadline_too_review_r2_13():
    """Review 2026-12-02 r2-13: the deadline was checked between the reads of the body; the answer's header phase
    (opener.open) had the socket's timeout of each read only, so a server that sent a header byte every few seconds held
    the download for as long as it liked. A watchdog closes the connection at the deadline."""
    import socket
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)
    port, stop = listener.getsockname()[1], threading.Event()

    def serve():
        listener.settimeout(0.2)
        while not stop.is_set():
            try:
                connection, _ = listener.accept()
            except OSError:
                continue
            threading.Thread(target=drip, args=(connection,), daemon=True).start()

    def drip(connection):
        try:
            connection.recv(65536)
            for byte in b"HTTP/1.0 200 OK\r\nX-Slow: " + b"y" * 5000:
                connection.sendall(bytes([byte]))
                if stop.wait(0.1):
                    return
        except OSError:
            pass
        finally:
            connection.close()
    threading.Thread(target=serve, daemon=True).start()
    try:
        began = time.monotonic()
        with pytest.raises(TimeoutError, match="not finished within"):
            rootfs.read_https(f"http://127.0.0.1:{port}/x", 1 << 20, timeout=5, seconds=0.5)
        assert time.monotonic() - began < 4  # (without the watchdog: until the headers end, 500 s)
    finally:
        stop.set()
        listener.close()


def test_the_deadline_of_a_download_grows_with_its_size_and_has_a_floor():
    assert rootfs.fetch_seconds(0) >= 120  # minutes, not seconds, for any
    assert rootfs.fetch_seconds(2 << 30) > rootfs.fetch_seconds(128 << 20) > rootfs.fetch_seconds(0)
    assert rootfs.fetch_seconds(2 << 30) >= 2 * 60 * 60 // 2  # a 2 GiB rootfs gets the better part of an hour


def test_a_download_is_not_taken_over_plain_http_after_a_redirect():
    """The catalog, a rootfs archive and the build's source followed an https address's redirect to plain http: what
    arrived was read as it came (a signature or a hash protects only what it covers)."""
    server = Drip()
    try:
        with pytest.raises(ValueError, match="which is not https: not followed"):
            rootfs.read_https(server.url("/redirect"), 1 << 20)
        assert server.seen == ["/redirect"], "the plain address was never asked"
        with pytest.raises(ValueError, match="not https"):
            m.fetch_catalog(server.url("/redirect"))
        with pytest.raises(ValueError, match="not https"):
            B = m.build_module()
            B.http_get(server.url("/redirect"), 100)
    finally:
        server.close()


def test_a_copy_that_fails_on_the_second_server_says_the_first_is_there(monkeypatch):
    """`mcp copy A B`: A written there, B refused - the error named B's problem only, and A stayed on the target
    unmentioned."""
    plan = lambda name: {"server": name, "from_name": name, "replace": False, "problems": [], "image": None,  # noqa: E731
                         "notes": [], "copied": [], "changes": [], "warnings": [], "paths": [], "secrets": {}}
    documents = {"a": {"name": "a"}, "b": {"name": "b"}}
    monkeypatch.setattr(mc, "check_version", lambda host: None)
    monkeypatch.setattr(mc, "export_from", lambda host, name: documents[name])

    def import_on(host, document, a, dry_run, replace_yes=False):
        if dry_run:
            return plan(document["name"]), 0
        if document["name"] == "b":
            return {**plan("b"), "problems": [{"kind": "secret", "text": "no secret B_KEY there", "fix": ""}]}, 1
        return {**plan("a"), "definition": {}}, 0
    monkeypatch.setattr(mc, "import_on", import_on)
    args = argparse.Namespace(names=["a", "b"], as_name=None, source="local", target="local", copy_image=False,
                              pull_image=False, dry_run=False, yes=True, attach=None, replace=False)
    with pytest.raises(ValueError) as caught:
        mc.copy(args, out=lambda text: None)
    assert "no secret B_KEY there" in str(caught.value) and "Already copied to this machine: a" in str(caught.value)
