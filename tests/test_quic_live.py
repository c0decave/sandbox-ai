"""HTTP/3 through real sandboxes (opt-in: --agent-live; CI's e2e job), by the real entry point ./sandbox-ai.

Stage 1 (every backend, without the gateway's parts): a datagram to UDP port 443 of an address the run does not allow
is answered at once with port unreachable (ConnectionRefusedError on a connected UDP socket), not left to time out.

Stage 2 (Podman, the gateway's parts fetched: `sandbox-ai doctor --fix`): an HTTP/3 client inside the sandbox (aioquic
from the read-only /sandbox/quic, trusting the session CA) gets its answer from a server that speaks HTTP/3, through the
proxy's gateway; the connection log has the request with "protocol": "h3" and its HEADERS frame.
SANDBOX_AI_QUIC_LIVE_HOST names the server (default cloudflare-quic.com)."""
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from test_agent_sandbox_live import backend, launch  # noqa: E402,F401 - fixture and helper

pytestmark = pytest.mark.agent_live
HOST = os.environ.get("SANDBOX_AI_QUIC_LIVE_HOST", "cloudflare-quic.com")


def stage_2_parts():
    """The gateway's parts on this host (quic_extras.present), or None."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_quic_extras_live", ROOT / "sandbox" / "quic_extras.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.present()


def logs_of(directory):
    return [json.loads(line) for path in sorted(Path(directory).glob("connections-*.jsonl"))
            for line in path.read_text().splitlines() if line.strip()]


UDP_443 = '''
import socket, time
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(8)
s.connect(("192.0.2.10", 443))
began = time.monotonic()
s.send(b"\\xc0" + bytes(1199))
try:
    s.recv(64)
    found = "DATA"
except ConnectionRefusedError:
    found = "REFUSED"
except socket.timeout:
    found = "TIMEOUT"
print("UDP443=%s %.1f" % (found, time.monotonic() - began))
'''


def test_live_stage_1_refuses_udp_443_at_once(request, backend, tmp_path):
    if backend == "podman" and stage_2_parts() is not None:
        pytest.skip("the gateway's parts are here: UDP/443 goes to the proxy's gateway (stage 2), not refused")
    stdout, _ = launch(request.config, backend, "codex", tmp_path,
                       ["--no-auth", "--no-provider-defaults", "--binary", "/usr/bin/python3"],
                       ["-I", "-c", UDP_443], timeout=180)
    line = next(item for item in stdout.splitlines() if item.startswith("UDP443="))
    assert line.startswith("UDP443=REFUSED"), stdout
    assert float(line.split()[1]) < 3, line


H3_CLIENT = '''
import asyncio, sys
sys.path.insert(0, "/sandbox/quic")
try:
    from aioquic.asyncio.client import connect
    from aioquic.asyncio.protocol import QuicConnectionProtocol
    from aioquic.h3.connection import H3_ALPN, H3Connection
    from aioquic.h3.events import DataReceived, HeadersReceived
    from aioquic.quic.configuration import QuicConfiguration
except Exception as exc:
    print("NO_AIOQUIC %s: %s" % (type(exc).__name__, exc))
    sys.exit(0)


class Client(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.h3, self.status, self.size = H3Connection(self._quic), None, 0
        self.done = asyncio.get_running_loop().create_future()

    def quic_event_received(self, event):
        for found in self.h3.handle_event(event):
            if isinstance(found, HeadersReceived) and self.status is None:
                self.status = dict(found.headers).get(b":status", b"?").decode()
            elif isinstance(found, DataReceived):
                self.size += len(found.data)
            if getattr(found, "stream_ended", False) and not self.done.done():
                self.done.set_result(True)


async def main(host):
    config = QuicConfiguration(is_client=True, alpn_protocols=H3_ALPN, server_name=host)
    config.load_verify_locations("/run/sandbox-ca/ca.pem")
    async with connect(host, 443, configuration=config, create_protocol=Client) as client:
        stream = client._quic.get_next_available_stream_id()
        client.h3.send_headers(stream, [(b":method", b"GET"), (b":scheme", b"https"), (b":authority", host.encode()),
                                        (b":path", b"/"), (b"user-agent", b"sandbox-ai-quic-live")], end_stream=True)
        client.transmit()
        await asyncio.wait_for(client.done, 30)
        print("H3_STATUS=%s SIZE=%d" % (client.status, client.size))

asyncio.run(asyncio.wait_for(main(sys.argv[1]), 60))
'''


def test_live_stage_2_http3_through_the_gateway(request, backend, tmp_path):
    if backend != "podman":
        pytest.skip("stage 2 (the proxy's HTTP/3 gateway) is Podman's only: Bubblewrap keeps stage 1")
    if request.config.getoption("--agent-podman-url"):
        pytest.skip("a remote Podman keeps stage 1")
    if stage_2_parts() is None:
        pytest.skip("the gateway's parts are not fetched here (sandbox-ai doctor --fix)")
    logs, work = tmp_path / "logs", tmp_path / "work"
    work.mkdir()
    stdout, stderr = launch(request.config, backend, "codex", work,
                            ["--no-auth", "--no-provider-defaults", "--allow-host", HOST, "--log-dir", str(logs),
                             "--binary", "/usr/bin/python3"], ["-I", "-c", H3_CLIENT, HOST], timeout=240)
    if "NO_AIOQUIC" in stdout:
        pytest.fail("the gateway's parts are not readable in the sandbox: " + stdout)
    assert "H3_STATUS=200" in stdout, stdout + stderr[-3000:]
    records = logs_of(logs)
    h3 = [r for r in records if r.get("protocol") == "h3" and r.get("event") == "http"]
    assert h3 and h3[0]["url"].startswith(f"https://{HOST}/") and h3[0]["status"] == 200, records
    headers = dict(h3[0]["h3"]["request"][0]["headers"])
    assert headers[":authority"] == HOST and headers["user-agent"] == "sandbox-ai-quic-live"
