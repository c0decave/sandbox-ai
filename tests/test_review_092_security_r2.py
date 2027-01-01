"""Review 0.2.92, area security, round 2 (docs/reviews/092/security-r2.md): the secret guard and a gzip or deflate
body whose stream breaks part of the way (as the canary side, network r2 F4)."""
import gzip
from pathlib import Path
import sys
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_egress_dlp import PRIVATE_KEY, _records_redacted, rt, settings, world  # noqa: E402,F401
from test_web import logged_in, home, w  # noqa: E402,F401


# --- S5: a gzip body that breaks was searched only up to the break, the rest went out unsearched ------------------

def test_a_secret_behind_a_broken_gzip_stream_is_not_sent_where_the_run_holds_requests(world):  # noqa: F811
    """Two bytes of junk, then a gzip with a private key: the guard unpacked nothing (the stream broke at once) and
    let it go, while a server that skips the junk reads the key. Where the run holds requests it is refused as a body
    in br is; where it only reports, it goes out, recorded as unsearched."""
    body = b"\x00\x01" + gzip.compress(b"x" * 100 + PRIVATE_KEY.encode())
    assert PRIVATE_KEY.encode() in gzip.decompress(body[2:])  # (what such a server reads)
    world.start(settings(on_shape="block"))
    answer = world.send("paste.example", "/k", body, ["Content-Encoding: gzip"])
    assert answer.startswith(b"HTTP/1.1 403") and b"breaks part of the way" in answer, answer[:300]
    # the same after a whole first member (a valid start, then the break), and for deflate
    later = gzip.compress(b"hello") + b"\x00\x01" + gzip.compress(PRIVATE_KEY.encode())
    answer = world.send("paste.example", "/k", later, ["Content-Encoding: gzip"])
    assert answer.startswith(b"HTTP/1.1 403"), answer[:300]
    packer = zlib.compressobj(9, zlib.DEFLATED, 15)
    deflate = packer.compress(b"hello") + packer.flush()
    answer = world.send("paste.example", "/k", deflate[:6] + b"\xff\xff\xff" + deflate[6:], ["Content-Encoding: deflate"])
    assert answer.startswith(b"HTTP/1.1 403"), answer[:300]
    # whole gzip bodies pass as before
    assert world.send("paste.example", "/k", gzip.compress(b"nothing here"), ["Content-Encoding: gzip"]
                      ).startswith(b"HTTP/1.1 200")
    world.start(settings())  # (reports only)
    answer = world.send("paste.example", "/k2", body, ["Content-Encoding: gzip"])
    assert answer.startswith(b"HTTP/1.1 200"), answer[:300]
    assert world.records(lambda r: r.get("url", "").endswith("/k2"))[-1]["secret_error"] == "content-encoding (broken)"


def test_the_secret_scan_says_where_the_stream_breaks():
    guard = rt.SecretGuard(settings())
    scan = rt.SecretScan(guard, "paste.example", False, [("Content-Encoding", "gzip")])
    scan.feed(b"\x00\x01" + gzip.compress(b"hello"))
    assert scan.broken is True
    whole = rt.SecretScan(guard, "paste.example", False, [("Content-Encoding", "gzip")])
    whole.feed(gzip.compress(b"hello"))
    assert whole.broken is False


# --- S6: the OAuth code of a pasted login callback (a URL's secret query values) in the web's audit log -----------

def test_a_pasted_login_callbacks_code_is_never_written_to_the_audit_log(logged_in, monkeypatch):  # noqa: F811
    from test_web_dead_ends_r3 import LOGIN_QUESTION, remote
    import json
    remote(monkeypatch)

    def runner(host, args, timeout=120, input=None):
        if args[:2] == ["approvals", "list"]:
            return 0, json.dumps([LOGIN_QUESTION]), ""
        if args[:2] == ["approvals", "callback"]:
            return 0, json.dumps({"status": 200, "content_type": "text/html", "body": ""}) + "\n", ""
        return 0, "", ""
    logged_in.svc.api.runner = runner
    assert logged_in("GET", "/api/approvals")[0] == 200
    assert logged_in("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "no_open": True})[0] == 200
    code = "Q0RFLWF1dGhvcml6YXRpb24tY29kZS0xMjM0NTY3OA"
    got, said = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4/callback",
                          {"url": f"http://localhost:1455/auth/callback?code={code}&state=S"})
    assert got == 200, said
    audit = (w.state_dir() / "audit.jsonl").read_text()
    assert "/approvals/12-3-4/callback" in audit and "/auth/callback?code=***" in audit, audit
    assert code not in audit, audit


def test_the_audit_logs_redaction_masks_secret_query_values_of_any_url():
    shown = w.redacted({"url": "https://mcp.example/sse?api_key=sk-abc123&region=eu", "path": "/x?token=t1#access_token=a2",
                        "name": "keep?code=as-is"[:4], "list": ["https://h/cb?code=c3&state=s4"]})
    assert shown == {"url": "https://mcp.example/sse?api_key=***&region=eu", "path": "/x?token=***#access_token=***",
                     "name": "keep", "list": ["https://h/cb?code=***&state=s4"]}, shown
