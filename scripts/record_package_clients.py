#!/usr/bin/env python3
"""Record what real package clients ask their registries for - through sandbox-ai's real connection proxy with
the package guard, so that the guard's URL shapes come from the clients and not from somebody's memory of them
(review O17, 2026-12-25: cargo's /crates/NAME/VERSION/download was missing because every test URL was hand-written).

    scripts/record_package_clients.py serve --dir WORK [--lists COPY] [--port N]
        A plain HTTP proxy (CONNECT) on 127.0.0.1:N that hands every connection to the real ProxyServer
        (sandbox/runtime.py: TLS opened with a CA of this run, the package guard in front of every request), which
        reaches the real registry. Prints the port, the CA file (WORK/ca/ca.pem) and the bundle with the system's
        CAs (WORK/ca/bundle.pem), then serves until it is ended. COPY: a folder with the copy of the known
        malicious packages (ECOSYSTEM.list); a listed download is refused by the guard before anything is fetched.

    <client> ...   with HTTPS_PROXY=http://127.0.0.1:N and the CA trusted (npm: cafile; pip: --cert / PIP_CERT;
        cargo: CARGO_HTTP_CAINFO; go, gem, bundler, uv, dotnet: SSL_CERT_FILE; bun, pnpm, yarn: NODE_EXTRA_CA_CERTS
        or cafile; Java: a trust store with the CA; composer: cafile)

    scripts/record_package_clients.py shapes WORK/connections.jsonl CLIENT VERSION
        The requests of that run as fixture lines (tests/fixtures/package_clients/CLIENT.json): host, path, status,
        content type, and what the guard made of each (kind, name, version, decision).

Nothing is installed by this script and nothing is kept of what the clients download: use download-only commands
(npm pack / --ignore-scripts, pip download --no-deps, cargo fetch, go mod download, gem fetch ...)."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import select
import socket
import struct
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]


def runtime():
    spec = importlib.util.spec_from_file_location("sandbox_runtime_recorder", ROOT / "sandbox/runtime.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pipe(left, right):
    """Bytes both ways until either side ends."""
    try:
        while True:
            ready, _, _ = select.select([left, right], [], [], 300)
            if not ready:
                return
            for source in ready:
                data = source.recv(65536)
                if not data:
                    return
                (right if source is left else left).sendall(data)
    except OSError:
        return
    finally:
        for sock in (left, right):
            try:
                sock.close()
            except OSError:
                pass


def server_name(hello):
    """The SNI of a TLS ClientHello (the first record), or None."""
    try:
        if hello[0] != 0x16:
            return None
        at = 5 + 4 + 2 + 32
        at += 1 + hello[at]
        at += 2 + struct.unpack(">H", hello[at:at + 2])[0]
        at += 1 + hello[at]
        end = at + 2 + struct.unpack(">H", hello[at:at + 2])[0]
        at += 2
        while at + 4 <= end:
            kind, size = struct.unpack(">HH", hello[at:at + 4])
            if kind == 0:
                length = struct.unpack(">H", hello[at + 7:at + 9])[0]
                return hello[at + 9:at + 9 + length].decode("ascii")
            at += 4 + size
    except (IndexError, struct.error, UnicodeDecodeError):
        pass
    return None


def listen(port=0):
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(64)
    return sock


def accept_loop(sock, handle):
    def run():
        while True:
            try:
                client, _ = sock.accept()
            except OSError:
                return
            threading.Thread(target=handle, args=(client,), daemon=True).start()
    threading.Thread(target=run, daemon=True).start()


def forward(client):
    """The proxy's "original destination": the real host its ClientHello names, port 443."""
    try:
        client.settimeout(30)
        hello = client.recv(16384, socket.MSG_PEEK)
        name = server_name(hello)
        if not name:
            client.close()
            return
        upstream = socket.create_connection((name, 443), timeout=30)
        client.settimeout(None)
        upstream.settimeout(None)
    except OSError:
        client.close()
        return
    pipe(client, upstream)


def bridge(proxy_port):
    """CONNECT HOST:443 -> the proxy's listener (which reads the host from the TLS hello, as behind the firewall's
    redirect). Anything else is refused: the guard sees HTTPS only."""
    def handle(client):
        try:
            client.settimeout(30)
            head = b""
            while b"\r\n\r\n" not in head and len(head) < 65536:
                chunk = client.recv(4096)
                if not chunk:
                    break
                head += chunk
            words = head.split(b"\r\n", 1)[0].split()
            if len(words) < 2 or words[0] != b"CONNECT" or not words[1].endswith(b":443"):
                client.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                client.close()
                return
            inner = socket.create_connection(("127.0.0.1", proxy_port), timeout=30)
            client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            rest = head.split(b"\r\n\r\n", 1)[1]
            if rest:
                inner.sendall(rest)
            client.settimeout(None)
            inner.settimeout(None)
        except OSError:
            client.close()
            return
        pipe(client, inner)
    return handle


def serve(a):
    rt = runtime()
    work = Path(a.dir)
    work.mkdir(parents=True, exist_ok=True)
    if not (work / "ca" / "ca.pem").exists():
        rt.create_ca(work / "run", work / "ca")
    import ssl
    forwarder, inner, outer = listen(), listen(), listen(a.port)
    fd = os.open(work / "connections.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    packages = {"min_age": "report", "new_names": "report", **({"lists": a.lists} if a.lists else {})}
    config = {"body_limit": 64, "allow": {"loopback": [forwarder.getsockname()[1]]}, "packages": packages}
    server = rt.ProxyServer(config, fd, None, run_dir=work / "run",
                            destination=lambda sock: ("127.0.0.1", forwarder.getsockname()[1]),
                            upstream=ssl.create_default_context())
    server.serve([inner])
    accept_loop(forwarder, forward)
    accept_loop(outer, bridge(inner.getsockname()[1]))
    lists = {name: len(found) for name, found in server.packages.lists.items()} if server.packages else {}
    print(json.dumps({"proxy": f"http://127.0.0.1:{outer.getsockname()[1]}", "ca": str(work / "ca/ca.pem"),
                      "bundle": str(work / "ca/bundle.pem"), "log": str(work / "connections.jsonl"),
                      "lists": lists}), flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0


def shapes(a):
    rt = runtime()
    guard = rt.PackageGuard({}, {})
    seen, out = set(), []
    for line in Path(a.log).read_text().split("\n"):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get("event") not in ("http", "denied") or not record.get("url"):
            continue
        host, _, path = record["url"].split("://", 1)[1].partition("/")
        path = "/" + path
        registry = guard.registry([host], rt.normal_path(path))
        found = rt.package_request(registry[0], registry[1], registry[2]) if registry else None
        headers = dict((key.lower(), value) for key, value in ((record.get("response") or {}).get("headers") or []))
        entry = {"method": record.get("method"), "host": host, "path": path, "status": record.get("status"),
                 "type": (headers.get("content-type") or "").split(";")[0] or None,
                 "ecosystem": registry[0] if registry else None,
                 "kind": found["kind"] if found else None, "name": found.get("name") if found else None,
                 "version": found.get("version") if found else None,
                 "decision": record.get("decision") if record.get("event") == "denied" else "passed"}
        key = (entry["method"], host, path)
        if key not in seen:
            seen.add(key)
            out.append(entry)
    print(json.dumps({"client": a.client, "version": a.version, "requests": out}, indent=1))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("serve")
    one.add_argument("--dir", required=True)
    one.add_argument("--lists")
    one.add_argument("--port", type=int, default=0)
    two = sub.add_parser("shapes")
    two.add_argument("log")
    two.add_argument("client")
    two.add_argument("version")
    a = parser.parse_args(argv)
    return serve(a) if a.command == "serve" else shapes(a)


if __name__ == "__main__":
    sys.exit(main())
