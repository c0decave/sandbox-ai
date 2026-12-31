"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_05_workspaces_trusted_without."""
import argparse  # noqa: F401
import base64  # noqa: F401
import contextlib  # noqa: F401
import gzip  # noqa: F401
import importlib.util  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import socket  # noqa: F401
import ssl  # noqa: F401
import stat  # noqa: F401
import struct  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, rt, s, scenario,
)
from test_agent_sandbox_contracts_04_review_allow_refuses import (  # noqa: F401
    fake_dev,
)


# --- workspaces trusted without asking -------------------------------------------------------------


def test_claude_trusted_workspaces(scenario, tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()
    a = s.parse_args(["claude", "--workspace", f"{tmp_path / 'app'},{tmp_path / 'lib'}"])
    if scenario == "happy":
        s.claude_trusted_workspaces(a, home)
        projects = json.loads((home / ".claude.json").read_text())["projects"]
        assert projects == {"/work": {"hasTrustDialogAccepted": True},
                            "/workspaces/lib": {"hasTrustDialogAccepted": True}}
    elif scenario == "sad":
        (home / ".claude.json").write_text("{not json")
        s.claude_trusted_workspaces(a, home)
        assert (home / ".claude.json").read_text() == "{not json"
        assert "may ask whether you trust" in capsys.readouterr().err
    else:
        # Other keys of a project and other projects stay; a second run changes nothing.
        (home / ".claude.json").write_text(json.dumps({"projects": {"/work": {"history": [1]}, "/old": {}}}))
        s.claude_trusted_workspaces(a, home)
        before = (home / ".claude.json").stat().st_mtime_ns
        s.claude_trusted_workspaces(a, home)
        projects = json.loads((home / ".claude.json").read_text())["projects"]
        assert projects["/work"] == {"history": [1], "hasTrustDialogAccepted": True} and projects["/old"] == {}
        assert (home / ".claude.json").stat().st_mtime_ns == before


def test_codex_trusted_workspaces(scenario, tmp_path, capsys):
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    a = s.parse_args(["codex", "--workspace", f"{tmp_path / 'app'},{tmp_path / 'lib'}"])
    config = home / ".codex/config.toml"
    if scenario == "happy":
        s.codex_trusted_workspaces(a, home)
        assert config.read_text() == ('[projects."/work"]\ntrust_level = "trusted"\n\n'
                                      '[projects."/workspaces/lib"]\ntrust_level = "trusted"\n')
        assert stat.S_IMODE(config.stat().st_mode) == 0o600
    elif scenario == "sad":
        config.symlink_to(tmp_path / "elsewhere.toml")
        with pytest.raises(ValueError, match="symlink"):
            s.codex_trusted_workspaces(a, home)
        assert not (tmp_path / "elsewhere.toml").exists()
    else:
        # Existing settings and an explicit decision for a workspace are kept.
        config.write_text('model = "gpt-5"\n\n[projects.\'/work\']\ntrust_level = "untrusted"\n')
        s.codex_trusted_workspaces(a, home)
        assert config.read_text() == ('model = "gpt-5"\n\n[projects.\'/work\']\ntrust_level = "untrusted"\n\n'
                                      '[projects."/workspaces/lib"]\ntrust_level = "trusted"\n')
        s.codex_trusted_workspaces(a, home)
        assert config.read_text().count("/workspaces/lib") == 1
needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
OID_A, OID_B = "a" * 40, "b" * 40


def client_hello(name):
    """A real ClientHello with SNI NAME, taken from Python's TLS client."""
    context = ssl.create_default_context()
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = context.wrap_bio(incoming, outgoing, server_hostname=name)
    with pytest.raises(ssl.SSLWantReadError):
        tls.do_handshake()
    return outgoing.read()


def test_run_openssl(scenario, tmp_path):
    if not shutil.which("openssl"):
        pytest.skip("needs openssl")
    if scenario == "happy":
        rt.run_openssl(["genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out",
                        str(tmp_path / "k.pem")])
        assert (tmp_path / "k.pem").read_text().startswith("-----BEGIN PRIVATE KEY")
    elif scenario == "sad":
        with pytest.raises(RuntimeError, match="openssl genpkey failed"):
            rt.run_openssl(["genpkey", "-algorithm", "NOPE"])
    else:
        # The configuration's $ENV::SAN comes from the san argument.
        (tmp_path / "c.cnf").write_text("x = $ENV::SAN\n[req]\ndistinguished_name=dn\n[dn]\n")
        rt.run_openssl(["req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout",
                        str(tmp_path / "k"), "-subj", "/CN=x", "-config", str(tmp_path / "c.cnf"), "-out",
                        str(tmp_path / "r")], san="DNS:x")


@needs_openssl
def test_create_ca(scenario, tmp_path):
    bundle = tmp_path / "system.crt"
    bundle.write_bytes(b"-----BEGIN CERTIFICATE-----\nSYSTEM\n-----END CERTIFICATE-----\n")
    if scenario == "happy":
        rt.create_ca(tmp_path / "run", tmp_path / "ca", bundles=(str(tmp_path / "missing"), str(bundle)))
        ca = (tmp_path / "ca" / "ca.pem").read_bytes()
        assert (tmp_path / "ca" / "bundle.pem").read_bytes() == bundle.read_bytes() + ca
        assert (tmp_path / "run" / "system.pem").read_bytes() == bundle.read_bytes()
        assert stat.S_IMODE((tmp_path / "run").stat().st_mode) == 0o700
        assert stat.S_IMODE((tmp_path / "ca" / "bundle.pem").stat().st_mode) == 0o644
        text = subprocess.run(["openssl", "x509", "-in", str(tmp_path / "ca" / "ca.pem"), "-noout", "-text"],
                              capture_output=True, text=True).stdout
        assert "CA:TRUE, pathlen:0" in text and "this run only" in text
    elif scenario == "sad":
        (tmp_path / "run").write_text("a file")
        with pytest.raises(OSError):
            rt.create_ca(tmp_path / "run", tmp_path / "ca", bundles=())
    else:
        # Without a system bundle the agent's bundle is the session CA alone.
        rt.create_ca(tmp_path / "run", tmp_path / "ca", bundles=())
        assert (tmp_path / "ca" / "bundle.pem").read_bytes() == (tmp_path / "ca" / "ca.pem").read_bytes()


@needs_openssl
def test_server_certificate(scenario, tmp_path):
    rt.create_ca(tmp_path / "run", tmp_path / "ca", bundles=())
    run = tmp_path / "run"
    if scenario == "happy":
        path = rt.server_certificate(run, "API.Example.org.")
        assert path.name == "api.example.org.pem"
        assert rt.server_certificate(run, "api.example.org") == path  # made once
        verify = subprocess.run(["openssl", "verify", "-CAfile", str(tmp_path / "ca" / "ca.pem"), str(path)],
                                capture_output=True, text=True)
        assert verify.returncode == 0
    elif scenario == "sad":
        for name in ("../../etc/passwd", "a b", "x" * 300, "-subj"):
            with pytest.raises(ValueError, match="not a host name"):
                rt.server_certificate(run, name)
    else:
        path = rt.server_certificate(run, "2001:db8::1")
        text = subprocess.run(["openssl", "x509", "-in", str(path), "-noout", "-ext", "subjectAltName"],
                              capture_output=True, text=True).stdout
        assert "IP Address:2001:DB8:0:0:0:0:0:1" in text.upper().replace("IP ADDRESS", "IP Address")


def test_client_hello_sni(scenario):
    hello = client_hello("api.example.org")
    if scenario == "happy":
        assert rt.client_hello_sni(hello) == ("tls", "api.example.org")
    elif scenario == "sad":
        assert rt.client_hello_sni(b"GET / HTTP/1.1\r\n") == ("other", None)
        assert rt.client_hello_sni(b"SSH-2.0-x") == ("other", None)
        assert rt.client_hello_sni(b"\x16\x03\x01\x00\x05\x02\x00\x00\x01\x00") == ("tls", None)  # not a ClientHello
    else:
        assert rt.client_hello_sni(hello[:3]) == ("partial", None)
        assert rt.client_hello_sni(hello[:-1]) == ("partial", None)
        assert rt.client_hello_sni(b"") == ("other", None)


def test_original_destination(scenario):
    if scenario == "happy":
        sock = Mock(family=socket.AF_INET)
        sock.getsockopt.return_value = struct.pack("!HH4s8x", socket.AF_INET, 443, socket.inet_aton("192.0.2.7"))
        assert rt.original_destination(sock) == ("192.0.2.7", 443)
        assert sock.getsockopt.call_args.args == (socket.SOL_IP, 80, 16)
    elif scenario == "sad":
        sock = Mock(family=socket.AF_INET)
        sock.getsockopt.side_effect = OSError(2, "No such file or directory")  # not redirected
        with pytest.raises(OSError):
            rt.original_destination(sock)
    else:
        sock = Mock(family=socket.AF_INET6)
        sock.getsockopt.return_value = (struct.pack("!HHI", socket.AF_INET6, 8443, 0)
                                        + socket.inet_pton(socket.AF_INET6, "2001:db8::5") + b"\0" * 4)
        assert rt.original_destination(sock) == ("2001:db8::5", 8443)


def test_allowed_destination(scenario):
    allow = {"nets": ["192.0.2.0/24"], "https": ["198.51.100.4/32"], "tcp": [["203.0.113.9", 5432]],
             "loopback": [3000]}
    if scenario == "happy":
        assert rt.allowed_destination(allow, "192.0.2.200", 22)
        assert rt.allowed_destination(allow, "198.51.100.4", 443)
        assert rt.allowed_destination(allow, "203.0.113.9", 5432)
        assert rt.allowed_destination(allow, "127.0.0.1", 3000)
    elif scenario == "sad":
        assert not rt.allowed_destination(allow, "198.51.100.4", 80)
        assert not rt.allowed_destination(allow, "203.0.113.9", 5433)
        assert not rt.allowed_destination(allow, "127.0.0.1", 15001)  # the proxy itself
        assert not rt.allowed_destination({}, "192.0.2.1", 443)
    else:
        # Everything outside, but loopback only where forwarded.
        assert rt.allowed_destination({"all": True}, "2001:db8::1", 1)
        assert not rt.allowed_destination({"all": True}, "::1", 22)


def test_redact_headers(scenario):
    if scenario == "happy":
        assert rt.redact_headers([["Authorization", "Bearer x"], ["X-Api-Key", "k"], ["Accept", "*/*"]]) == [
            ["Authorization", "[redacted]"], ["X-Api-Key", "[redacted]"], ["Accept", "*/*"]]
    elif scenario == "sad":
        assert rt.redact_headers([["Cookie", "a=b"], ["Set-Cookie", "s=1"], ["Proxy-Authorization", "x"]]) == [
            ["Cookie", "[redacted]"], ["Set-Cookie", "[redacted]"], ["Proxy-Authorization", "[redacted]"]]
    else:
        # Other headers keep their value, minus anything that looks like a token.
        assert rt.redact_headers([["Referer", "https://x/?access_token=abc"]]) == [
            ["Referer", "https://x/?access_token=[redacted]"]]
        assert rt.redact_headers([]) == []


def test_redact_text(scenario):
    if scenario == "happy":
        text = '{"refreshToken": "r-1", "api_key": "k", "model": "m"}'
        assert rt.redact_text(text) == '{"refreshToken": "[redacted]", "api_key": "[redacted]", "model": "m"}'
        assert rt.redact_text("grant_type=x&code=abc&client_secret=s") == "grant_type=x&code=[redacted]&client_secret=[redacted]"
    elif scenario == "sad":
        token = "ghp_" + "Z" * 36
        assert token not in rt.redact_text(f"push with {token} now")
        key = "sk-" + "ant-api03-" + "abcdefghijklmnop"  # assembled, so that no scanner takes the file for a leak
        assert key not in rt.redact_text(f"key {key}")
        assert rt.redact_text("Authorization: Bearer abcdefghijkl") == "Authorization: Bearer [redacted]"
    else:
        assert rt.redact_text("") == "" and rt.redact_text("plain words") == "plain words"
        assert rt.redact_text('{"password": "a\\"b"}') == '{"password": "[redacted]"}'


def test_full_arguments(scenario):
    """A tool call's arguments as a question's details show them: the exact value, pretty-printed, redacted, bounded
    with a marker (tests/test_mcp_full_arguments.py has the rest)."""
    if scenario == "happy":
        args = {"text": "zwei\nZeilen ä", "n": [1, 2.5, None]}
        assert json.loads(rt.full_arguments(args)) == args and "\n  " in rt.full_arguments(args)
    elif scenario == "sad":
        text = rt.full_arguments({"api_key": "k-123456789", "text": "x" * 300}, limit=100)
        assert "k-123456789" not in text and len(text.encode()) < 200
        assert re.search(r"\n\.\.\. truncated: [0-9]+ more bytes", text)
    else:
        assert rt.full_arguments({}) == "{}" and json.loads(rt.full_arguments({"s": "\ud800"})) == {"s": "\ud800"}


def test_arguments_window(scenario):
    """The hook's window of a call (its first 64 KiB and the margin, the whole size) and what a question shows of it
    (window_shown: redacted, the run's secret values too, bounded with a marker); tests/test_tool_full_arguments.py
    has the rest."""
    if scenario == "happy":
        window, size = rt.arguments_window({"command": "ls"})
        assert window == '{\n  "command": "ls"\n}' and size == len(window)
        assert rt.window_shown(window, size) == window
        assert rt.window_shown('{"t": "sk-secret-123"}', 22, values=["sk-secret-123"]) == '{"t": "[redacted]"}'
    elif scenario == "sad":
        window, size = rt.arguments_window({"t": "x" * (200 << 10)})
        assert len(window.encode()) == rt.FULL_ARGUMENTS_LIMIT + rt.FULL_ARGUMENTS_MARGIN and size > (200 << 10)
        text = rt.window_shown(window, size)
        assert re.search(r"\n\.\.\. truncated: [0-9]+ more bytes", text)
        assert int(text.rpartition("truncated: ")[2].split()[0]) == size - rt.FULL_ARGUMENTS_LIMIT
    else:
        assert rt.arguments_window({}) == ("{}", 2) and rt.window_shown("{}", 1) == "{}"  # a size below: no marker
        assert json.loads(rt.arguments_window({"s": "\ud800"})[0]) == {"s": "\ud800"}


def test_window_shown(scenario):
    """What a question shows of a call's window (arguments_window): redacted, the run's secret values too, bounded with
    a marker that counts what the window did not hold."""
    if scenario == "happy":
        assert rt.window_shown('{\n  "a": 1\n}', 12) == '{\n  "a": 1\n}'
        assert rt.window_shown('{"t": "sk-secret-123"}', 22, values=["sk-secret-123"]) == '{"t": "[redacted]"}'
    elif scenario == "sad":  # the window is the first part of more: the marker counts the rest
        text = rt.window_shown("x" * 100, 1000, limit=40)
        assert text.startswith("x" * 40) and "\n... truncated: 960 more bytes" in text
    else:  # a secret across the cut is redacted before it, never shown up to the cut
        text = rt.window_shown("p" * 30 + '"password": "hunter2-long"', 60, limit=40)
        assert "hunter2" not in text and "truncated" in text


def test_window_cut(scenario):
    """(text, more) of a call's window: MORE, the bytes a question cannot show, makes a call too large to ask."""
    if scenario == "happy":
        assert rt.window_cut('{\n  "a": 1\n}', 12) == ('{\n  "a": 1\n}', 0)
        assert rt.window_cut('{"t": "sk-secret-123"}', 22, values=["sk-secret-123"]) == ('{"t": "[redacted]"}', 0)
    elif scenario == "sad":  # the window is the first part of more
        assert rt.window_cut("x" * 100, 1000, limit=40) == ("x" * 40, 960)
    else:  # at the limit exactly: all of it; a character is never cut in half
        assert rt.window_cut("x" * 40, 40, limit=40) == ("x" * 40, 0)
        text, more = rt.window_cut("ä" * 21, 42, limit=41)
        assert text == "ä" * 20 and more == 2


def test_runtime_marked(scenario):
    if scenario == "happy":
        assert rt.marked("abc", 0) == "abc"
    elif scenario == "sad":
        assert rt.marked("abc", 7) == "abc\n... truncated: 7 more bytes (the call carries them all; shown are the " \
                                      "first 3)"
    else:
        assert rt.marked("", 1).startswith("\n... truncated: 1 more bytes")


def test_too_large_refusal(scenario):
    """Why a call too large for its question is refused, never asked: for the agent and the record."""
    if scenario == "happy":
        assert rt.too_large_refusal(5).startswith("its arguments are 5 bytes more than the 64 KiB a question shows")
    elif scenario == "sad":
        assert "refused without asking" in rt.too_large_refusal(1 << 30)
    else:
        assert "1 KiB" in rt.too_large_refusal(1, limit=1024) and "\n" not in rt.too_large_refusal(1)


def test_hook_server_call(scenario):
    """HookServer.call: a hook message's arguments in full for its question, the keyed digest that binds an answer
    to exactly that call, and how many bytes of it a question cannot show (such a call is refused, never asked)."""
    server = rt.HookServer(rt.Ruleset([]), secret_values=["sk-secret-123"])
    window, size = rt.arguments_window({"command": "ls sk-secret-123"})
    full, digest, more = server.call({"input_window": window, "input_size": size, "input_digest": "d"},
                                     {"command": "ls sk-secret-123"})
    if scenario == "happy":
        assert json.loads(full) == {"command": "ls [redacted]"} and len(digest) == 32 and more == 0
        assert server.call({"input_window": window, "input_size": size, "input_digest": "d"},
                           {"command": "ls sk-secret-123"})[1] == digest  # the same call: the same question
        assert rt.HookServer(rt.Ruleset([])).call({}, {"command": "ls"})[1] != digest  # another run's key
    elif scenario == "sad":  # a window that is no text, or too long: the rules' arguments are shown instead
        assert json.loads(server.call({"input_window": 1, "input_size": 1}, {"a": 1})[0]) == {"a": 1}
        assert json.loads(server.call({"input_window": "x" * (1 << 20), "input_size": True}, {"a": 1})[0]) == {"a": 1}
        # ... and a value the rules know only by its length is not in them: too large to show
        assert server.call({}, {"a": {"sandbox-ai": "too large", "length": 300000}})[2] == 300000
        big = rt.arguments_window({"command": "y" * (rt.FULL_ARGUMENTS_LIMIT + 5)})
        assert server.call({"input_window": big[0], "input_size": big[1]}, {"command": "?"})[2] > 0
    else:  # one more byte anywhere: another call
        assert server.call({"input_window": window, "input_size": size, "input_digest": "e"},
                           {"command": "ls sk-secret-123"})[1] != digest
        assert server.call({"input_window": window, "input_size": size + 1, "input_digest": "d"},
                           {"command": "ls sk-secret-123"})[1] != digest


def test_body_record(scenario):
    if scenario == "happy":
        assert rt.body_record(b'{"a": 1}', 8, [], 100) == {"size": 8, "truncated": False, "text": '{"a": 1}'}
        packed = gzip.compress(b"hello world")
        assert rt.body_record(packed, len(packed), [["Content-Encoding", "gzip"]], 100)["text"] == "hello world"
    elif scenario == "sad":
        record = rt.body_record(b"\x00\x01\xff", 3, [], 100)
        assert record["base64"] == base64.b64encode(b"\x00\x01\xff").decode()
        assert rt.body_record(b"xx", 2, [["Content-Encoding", "br"]], 100)["encoding"] == "br"
        assert rt.body_record(b"", 0, [], 100) is None
    else:
        # Cut in the middle of a character: the text ends before it; the size is the whole body's.
        record = rt.body_record("aé".encode()[:2], 3, [], 2)
        assert record == {"size": 3, "truncated": True, "text": "a"}


def test_pkt_lines(scenario):
    if scenario == "happy":
        assert rt.pkt_lines(b"0009hello0000PACK") == ([b"hello"], True)
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.pkt_lines(b"zzzzhello")
        with pytest.raises(ValueError):
            rt.pkt_lines(b"0002")
    else:
        assert rt.pkt_lines(b"0009hel") == ([], False)
        assert rt.pkt_lines(b"0009hello") == ([b"hello"], False)
        assert rt.pkt_lines(b"0000") == ([], True)


def test_push_commands(scenario):
    first = f"{OID_A} {OID_B} refs/heads/main\0report-status side-band-64k\n".encode()
    if scenario == "happy":
        assert rt.push_commands([first, f"{'0' * 40} {OID_A} refs/tags/v1\n".encode()]) == (
            [(OID_A, OID_B, "refs/heads/main"), ("0" * 40, OID_A, "refs/tags/v1")], {"report-status", "side-band-64k"})
    elif scenario == "sad":
        for lines in ([], [b"push-cert\0report-status\n"], [f"{OID_A} xyz refs/heads/main\n".encode()]):
            with pytest.raises(ValueError):
                rt.push_commands(lines)
    else:
        assert rt.push_commands([b"shallow " + OID_A.encode(), first])[0] == [(OID_A, OID_B, "refs/heads/main")]


def test_advertised_refs(scenario):
    if scenario == "happy":
        body = (rt.pkt(b"# service=git-receive-pack\n") + b"0000" + rt.pkt(f"{OID_A} refs/heads/main\0caps\n".encode())
                + rt.pkt(f"{OID_B} refs/tags/v1\n".encode()) + b"0000")
        assert rt.advertised_refs(body) == {OID_A, OID_B}
    elif scenario == "sad":
        assert rt.advertised_refs(b"<html>not git</html>") == set()
    else:
        # An empty repository advertises the zero id.
        empty = rt.pkt(f"{'0' * 40} capabilities^{{}}\0report-status\n".encode()) + b"0000"
        assert rt.advertised_refs(empty) == set()


def test_pkt(scenario):
    if scenario == "happy":
        assert rt.pkt(b"hello") == b"0009hello"
    elif scenario == "sad":
        assert rt.pkt(b"") == b"0004"
    else:
        assert rt.pkt(b"x" * 65516)[:4] == b"fff0"


def test_push_rejection(scenario):
    commands = [(OID_A, OID_B, "refs/heads/main")]
    if scenario == "happy":
        response = rt.push_rejection(commands, "line one\nline two", {"report-status", "side-band-64k"})
        head, _, body = response.partition(b"\r\n\r\n")
        assert b"application/x-git-receive-pack-result" in head and b"Content-Length: %d" % len(body) in head
        assert b"\x02sandbox-ai: line one\n" in body and b"\x02sandbox-ai: line two\n" in body
        assert b"ng refs/heads/main refused by the sandbox-ai privacy check" in body and body.endswith(b"0000")
    elif scenario == "sad":
        body = rt.push_rejection(commands, "why", {"report-status"}).partition(b"\r\n\r\n")[2]
        assert body.startswith(rt.pkt(b"unpack ok\n")) and b"why" not in body  # no side band for messages
    else:
        body = rt.push_rejection(commands * 3, "m", {"side-band"}).partition(b"\r\n\r\n")[2]
        assert body.count(b"ng refs/heads/main") == 3


def test_parse_head(scenario):
    if scenario == "happy":
        assert rt.parse_head(b"GET /x HTTP/1.1\r\nHost: a\r\nX-Y:  z \r\n\r\n") == ("GET /x HTTP/1.1",
                                                                                 [["Host", "a"], ["X-Y", "z"]])
    elif scenario == "sad":
        for head in (b"GET / HTTP/1.1\r\nno colon\r\n\r\n", b"GET / HTTP/1.1\r\n Folded: x\r\n\r\n"):
            with pytest.raises(ValueError):
                rt.parse_head(head)
    else:
        assert rt.parse_head(b"HTTP/1.1 204 No Content\r\n\r\n") == ("HTTP/1.1 204 No Content", [])


def test_header(scenario):
    headers = [["Content-Length", "1"], ["X", "a"], ["x", "b"]]
    if scenario == "happy":
        assert rt.header(headers, "content-length") == "1"
    elif scenario == "sad":
        assert rt.header(headers, "missing") is None
    else:
        assert rt.header(headers, "x") == "b"  # the last one


def test_send_all(scenario):
    left, right = socket.socketpair()
    try:
        if scenario == "happy":
            rt.send_all(left, b"x" * 100000)
            data = b""
            while len(data) < 100000:
                data += right.recv(65536)
            assert data == b"x" * 100000
        elif scenario == "sad":
            right.close()
            with pytest.raises(OSError):
                for _ in range(100):
                    rt.send_all(left, b"x" * 65536)
        else:
            # A non-blocking socket with a full buffer waits instead of failing.
            left.setblocking(False)
            def read_to_the_end():
                while right.recv(1 << 20):
                    pass
            reader = threading.Thread(target=read_to_the_end, daemon=True)
            reader.start()
            rt.send_all(left, b"y" * (2 << 20))
            # (the reader ends before the sockets are closed: a recv() on a closed socket was a thread's error,
            # reported by pytest at a later test)
            left.shutdown(socket.SHUT_WR)
            reader.join(10)
            assert not reader.is_alive()
    finally:
        left.close()
        right.close()


def test_relay(scenario):
    a1, a2 = socket.socketpair()
    b1, b2 = socket.socketpair()
    counts = [0, 0]
    thread = threading.Thread(target=rt.relay, args=(a2, b1, counts), kwargs={"grace": 1}, daemon=True)
    thread.start()
    try:
        if scenario == "happy":
            a1.sendall(b"ping")
            assert b2.recv(10) == b"ping"
            b2.sendall(b"pong!")
            assert a1.recv(10) == b"pong!"
            a1.close()
            b2.close()
            thread.join(5)
            assert counts == [4, 5] and not thread.is_alive()
        elif scenario == "sad":
            # One side ends, the other stays quiet: the relay stops after the grace time.
            a1.close()
            thread.join(5)
            assert not thread.is_alive()
        else:
            # Half-close travels: the far side sees the end and still answers.
            a1.shutdown(socket.SHUT_WR)
            assert b2.recv(10) == b""
            b2.sendall(b"late")
            assert a1.recv(10) == b"late"
            b2.close()
            thread.join(5)
            assert counts == [0, 4]
    finally:
        for sock in (a1, b2, a2, b1):
            sock.close()


def test_relay_watch_sees_the_far_side_and_may_end_it():
    """WATCH (the proxy's WebSocketUsage.feed) sees each piece from the right side once it went on to the left, never
    the left's; a true answer ends the relay at once (a budget used up between two turns)."""
    a1, a2 = socket.socketpair()
    b1, b2 = socket.socketpair()
    seen, counts = [], [0, 0]
    thread = threading.Thread(target=rt.relay, args=(a2, b1, counts),
                              kwargs={"grace": 1, "watch": lambda data: seen.append(data) or data == b"stop"},
                              daemon=True)
    thread.start()
    try:
        a1.sendall(b"turn")
        assert b2.recv(10) == b"turn"
        b2.sendall(b"answer")
        assert a1.recv(10) == b"answer"
        b2.sendall(b"stop")
        assert a1.recv(10) == b"stop"  # it went on first
        thread.join(5)
        assert not thread.is_alive() and seen == [b"answer", b"stop"] and counts == [4, 10]
    finally:
        for sock in (a1, b2, a2, b1):
            sock.close()


def test_request_framing(scenario):
    if scenario == "happy":
        assert rt.request_framing([["Content-Length", "12"]]) == ("length", 12)
        assert rt.request_framing([["Transfer-Encoding", "Chunked "]]) == ("chunked",)
    elif scenario == "sad":
        # Anything a server could frame differently is refused (request smuggling).
        for headers in ([["Content-Length", "-1"]], [["Transfer-Encoding", "gzip, chunked"]],
                        [["Transfer-Encoding", "chunked"], ["Content-Length", "5"]],
                        [["Content-Length", "5"], ["Content-Length", "6"]], [["Transfer-Encoding", "xchunked"]]):
            with pytest.raises(ValueError):
                rt.request_framing(headers)
    else:
        assert rt.request_framing([]) is None and rt.request_framing([["Content-Length", "0"]]) is None


def test_response_framing(scenario):
    if scenario == "happy":
        assert rt.response_framing("GET", 200, [["Content-Length", "3"]]) == ("length", 3)
        assert rt.response_framing("GET", 200, [["Transfer-Encoding", "chunked"]]) == ("chunked",)
    elif scenario == "sad":
        assert rt.response_framing("GET", 200, []) == ("close",)
    else:
        for method, status in (("HEAD", 200), ("GET", 204), ("GET", 304), ("GET", 101)):
            assert rt.response_framing(method, status, [["Content-Length", "9"]]) is None


def test_host_matches(scenario):
    if scenario == "happy":
        assert rt.host_matches("API.example.org.", ["api.example.org"])
        assert rt.host_matches("a.b.example.org", ["*.example.org"])
    elif scenario == "sad":
        assert not rt.host_matches("example.org", ["*.example.org"])
        assert not rt.host_matches("evilexample.org", ["*.example.org"])
    else:
        assert not rt.host_matches(None, ["*.example.org"]) and not rt.host_matches("x", [])


def test_clear_inheritable_capabilities(scenario, monkeypatch):
    """Live check 2026-11-22 (Arch, bubblewrap 0.13.1): every bwrap start ended with "the connection proxy kept
    capabilities or can gain privileges: CapInh=000001ffffffffff" - setresuid() to the proxy's user empties the
    effective, permitted and ambient sets, never the inheritable one, which that bwrap hands over full."""
    rt_ = s.RUNTIME
    if scenario == "happy":  # the real kernel: nothing to lower here, and the calls themselves work
        rt_.clear_inheritable_capabilities()
        status = dict(line.split(":\t", 1) for line in Path("/proc/self/status").read_text().splitlines()
                      if ":\t" in line)
        assert int(status["CapInh"], 16) == 0 and int(status["CapAmb"], 16) == 0
        return
    seen = {}

    class Libc:
        def prctl(self, *args):
            seen.setdefault("prctl", []).append(args)
            return 0

        def capget(self, header, data):
            for half in data:
                half.effective = half.permitted = half.inheritable = 0xFFFFFFFF
            return 0

        def capset(self, header, data):
            seen["set"] = [(h.effective, h.permitted, h.inheritable) for h in data]
            return -1 if scenario == "sad" else 0
    if scenario == "sad":
        with pytest.raises(OSError, match="inheritable"):
            rt_.clear_inheritable_capabilities(Libc())
    else:
        rt_.clear_inheritable_capabilities(Libc())
        assert seen["set"] == [(0xFFFFFFFF, 0xFFFFFFFF, 0)] * 2, "only the inheritable set is lowered, both halves"
        assert seen["prctl"] == [(47, 4, 0, 0, 0)], "the ambient set cleared too (PR_CAP_AMBIENT_CLEAR_ALL)"


def test_drop_to_proxy_user(scenario, monkeypatch):
    calls = []
    for name in ("setgroups", "setresgid", "setresuid"):
        monkeypatch.setattr(rt.os, name, lambda *args, n=name: calls.append((n, args)))
    libc = Mock()
    libc.prctl.return_value = -1 if scenario == "sad" else 0
    monkeypatch.setattr(rt.ctypes, "CDLL", lambda *a, **kw: libc)
    monkeypatch.setattr(rt, "clear_inheritable_capabilities", lambda libc=None: calls.append(("inheritable", ())))
    if scenario == "sad":
        with pytest.raises(OSError, match="no_new_privs"):
            rt.drop_to_proxy_user()
    else:
        rt.drop_to_proxy_user()
        # The inheritable set emptied (setresuid leaves it), groups, then the group, the user last (afterwards
        # nothing could be changed).
        assert calls == [("inheritable", ()), ("setgroups", ([],)), ("setresgid", (1, 1, 1)),
                         ("setresuid", (1, 1, 1))]
        assert libc.prctl.call_args.args[:2] == (38, 1)


def test_proxy_listeners(scenario):
    if scenario == "happy":
        listeners = rt.proxy_listeners(0)
        try:
            assert listeners[0].getsockname()[0] == "127.0.0.1"
        finally:
            for sock in listeners:
                sock.close()
    elif scenario == "sad":
        taken = socket.socket()
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        try:
            with pytest.raises(OSError):
                rt.proxy_listeners(taken.getsockname()[1])
        finally:
            taken.close()
    else:
        listeners = rt.proxy_listeners(0)
        try:
            assert all(sock.type == socket.SOCK_STREAM for sock in listeners) and 1 <= len(listeners) <= 2
        finally:
            for sock in listeners:
                sock.close()


@needs_openssl
def test_proxy_main(scenario, tmp_path, monkeypatch):
    proxy_dir, run = tmp_path / "proxy", tmp_path / "run"
    proxy_dir.mkdir()
    (proxy_dir / "proxy.json").write_text(json.dumps({"port": 0, "allow": {"all": True},
                                                      "push_check": scenario == "edge"}))
    monkeypatch.setattr(rt, "PROXY_DIR", proxy_dir)
    monkeypatch.setattr(rt, "PROXY_RUN", run)
    monkeypatch.setattr(rt, "CA_DIR", tmp_path / "ca")
    monkeypatch.setattr(rt, "PUSH_CHECK_DIR", tmp_path / "push-check")
    chowned, popen, real_popen = [], Mock(), subprocess.Popen
    monkeypatch.setattr(rt.os, "chown", lambda path, uid, gid: chowned.append((str(path), uid, gid)))
    # openssl really runs (through subprocess.run); only the checker process is recorded.
    monkeypatch.setattr(rt.subprocess, "Popen",
                        lambda command, *a, **kw: real_popen(command, *a, **kw) if command[0] == "openssl"
                        else popen(command, *a, **kw))
    monkeypatch.setattr(rt, "drop_to_proxy_user", Mock(side_effect=OSError("drop") if scenario == "sad" else None))
    monkeypatch.setattr(rt.ProxyServer, "wait", lambda self: 0)
    served = Mock()
    monkeypatch.setattr(rt.ProxyServer, "serve", served)
    ready_r, ready_w = os.pipe()
    log = os.open(tmp_path / "log", os.O_WRONLY | os.O_CREAT)
    try:
        if scenario == "sad":
            with pytest.raises(OSError, match="drop"):
                rt.proxy_main(log, ready_w)
            assert not served.called  # nothing is served with root's rights
            return
        assert rt.proxy_main(log, ready_w) == 0
        assert os.read(ready_r, 1) == b"1"
        assert (str(run), 1, 1) in chowned and (str(run / "ca.key"), 1, 1) in chowned
        assert json.loads((run / "allow.json").read_text()) == {"all": True}
        if scenario == "edge":
            command = popen.call_args.args[0]
            assert command[:len(rt.DROP_ALL)] == rt.DROP_ALL and command[-2:] == ["serve", str(proxy_dir / "push.json")]
            assert popen.call_args.kwargs["env"]["HOME"] == "/nonexistent"
            # (the pushed pack is indexed in a folder of the checker's alone, hidden from the agent)
            assert popen.call_args.kwargs["env"]["TMPDIR"] == str(tmp_path / "push-check")
        else:
            popen.assert_not_called()
    finally:
        os.close(ready_r)
        os.close(log)
        with contextlib.suppress(OSError):
            os.close(ready_w)
        for sock in served.call_args.args[0] if served.called else []:
            sock.close()


def test_start_proxy(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    trusted = Mock()
    monkeypatch.setattr(rt, "trust_session_ca", trusted)
    started = []

    def popen(command, pass_fds, **kwargs):
        log_fd, ready_fd = pass_fds
        started.append(command)
        process = Mock()
        process.poll.return_value = None if scenario != "sad" else 1
        if scenario == "happy":
            os.write(ready_fd, b"1")
        elif scenario == "edge":
            os.write(ready_fd, b"x")
        return process
    monkeypatch.setattr(rt.subprocess, "Popen", popen)
    monkeypatch.setattr(rt, "stop_process", Mock())
    if scenario == "happy":
        rt.start_proxy({"log": "connections-x.jsonl"})
        assert started[0][:5] == ["/usr/bin/python3", "-I", "-S", "/sandbox/runtime.py", "--internal-proxy"]
        assert (tmp_path / "connections-x.jsonl").exists() and trusted.called
        assert stat.S_IMODE((tmp_path / "connections-x.jsonl").stat().st_mode) == 0o600
    else:
        with pytest.raises(RuntimeError, match="did not start"):
            rt.start_proxy({"log": "connections-x.jsonl"})
        assert not trusted.called and rt.stop_process.called


def test_trust_session_ca(scenario, tmp_path):
    bundle = tmp_path / "certs" / "ca-certificates.crt"
    bundle.parent.mkdir()
    bundle.write_text("system")
    (tmp_path / "cert.pem").symlink_to(bundle)
    mounts = []
    if scenario == "happy":
        done = rt.trust_session_ca((str(bundle), str(tmp_path / "cert.pem")), mount=lambda s, t: mounts.append((s, t)))
        # A link to the same file is bound once.
        assert done == [str(bundle)] and mounts == [(str(rt.CA_DIR / "bundle.pem"), str(bundle))]
    elif scenario == "sad":
        def fail(source, target):
            raise OSError(1, "no")
        with pytest.raises(OSError):
            rt.trust_session_ca((str(bundle),), mount=fail)
    else:
        assert rt.trust_session_ca((str(tmp_path / "missing"),), mount=lambda s, t: mounts.append(t)) == []
        assert mounts == []


def test_relay_ports(scenario):
    """The host ports of a relay request: a short list of real ports."""
    if scenario == "happy":
        assert rt.relay_ports({"host_ports": [3000, 11434, 3000]}) == [3000, 11434]
    elif scenario == "sad":
        for ports in ([0], [65536], ["3000"], [True], "3000", list(range(1, rt.RELAY_PORTS + 2))):
            with pytest.raises(ValueError):
                rt.relay_ports({"host_ports": ports})
    else:
        assert rt.relay_ports({}) == [] and rt.relay_ports({"host_ports": []}) == []


def test_relay_rules(scenario):
    """Relayed ports go through the proxy (IPv4 and IPv6 loopback); the chain is replaced each time."""
    rules = rt.relay_rules({3000: None, 22: None} if scenario != "edge" else {}).splitlines()
    assert rules[0] == "flush chain inet agent_sandbox relay"
    if scenario == "edge":
        assert rules == ["flush chain inet agent_sandbox relay"]
        return
    assert rules[1:] == [f"add rule inet agent_sandbox relay ip daddr 127.0.0.1 tcp dport 22 redirect to :{rt.PROXY_PORT}",
                         f"add rule inet agent_sandbox relay ip6 daddr ::1 tcp dport 22 redirect to :{rt.PROXY_PORT}",
                         f"add rule inet agent_sandbox relay ip daddr 127.0.0.1 tcp dport 3000 redirect to :{rt.PROXY_PORT}",
                         f"add rule inet agent_sandbox relay ip6 daddr ::1 tcp dport 3000 redirect to :{rt.PROXY_PORT}"]
    if scenario == "sad":
        # The firewall jumps to the chain after the proxy's own connections returned: no loop through the proxy.
        rules = s.firewall_rules([], [], proxy={"port": s.PROXY_PORT, "loopback": [3000]})
        assert rules.index(" chain relay {") < rules.index(" chain proxy")  # declared before the jump to it
        nat = rules.split(" chain proxy")[1]
        lines = nat.splitlines()
        assert lines.index(f"  meta skuid {s.PROXY_UID} return") < lines.index("  jump relay") < \
            next(i for i, line in enumerate(lines) if "127.0.0.0/8" in line)
        assert "jump relay" not in s.firewall_rules([], [])


def test_gate_matches(scenario):
    """The SYN gate: the connections the sets of a source let through, by the destination the agent meant (the lists are
    in the sets: 0.2.83), and the host's ports."""
    if scenario == "happy":
        assert rt.gate_matches([("gate", False)], ports=[7000, 8080]) == [
            "ct original ip daddr @gate_nets4", "ct original ip6 daddr @gate_nets6",
            "ct original ip daddr @gate_https4 meta l4proto tcp ct original proto-dst 443",
            "ct original ip6 daddr @gate_https6 meta l4proto tcp ct original proto-dst 443",
            "meta nfproto ipv4 meta l4proto tcp ct original ip daddr . meta l4proto . ct original proto-dst @gate_tcp4",
            "meta nfproto ipv6 meta l4proto tcp ct original ip6 daddr . meta l4proto . ct original proto-dst @gate_tcp6",
            "ct original ip daddr 127.0.0.1 meta l4proto tcp ct original proto-dst { 7000, 8080 }",
            "ct original ip6 daddr ::1 meta l4proto tcp ct original proto-dst { 7000, 8080 }"]
    elif scenario == "sad":
        for bad in (["x"], ["8080; accept"]):
            with pytest.raises(ValueError):
                rt.gate_matches([("gate", False)], ports=bad)
        with pytest.raises(KeyError):
            rt.gate_matches([("no such source", False)])
    else:  # no ports: none; one family: its matches alone; every destination: one match of everything
        assert not [m for m in rt.gate_matches([("gate", False)]) if "127.0.0.1" in m or "::1" in m]
        assert all("ip6" not in m and "ipv6" not in m for m in rt.gate_matches([("gate", False)], ports=[1], version=4))
        assert rt.gate_matches([("gate", False)], allow_all=True) == [""]
        # the nameservers' port 53 only where the source is asked with them
        assert any("@mode_dns4" in m for m in rt.gate_matches([("mode", True)]))
        assert not any("dns" in m for m in rt.gate_matches([("mode", False)]))


def test_gate_record_rules(scenario):
    """The rules that put a refused SYN's meant destination into the denied sets: each fixes the transport protocol first
    (nft types `ct original proto-dst` only then: without it the whole ruleset is refused, the CI of 0.2.81)."""
    rules = rt.gate_record_rules()
    if scenario == "happy":
        assert rules == [
            "meta nfproto ipv4 meta l4proto tcp add @denied4 { ct original ip daddr . meta l4proto . ct original proto-dst }",
            "meta nfproto ipv6 meta l4proto tcp add @denied6 { ct original ip6 daddr . meta l4proto . ct original proto-dst }"]
    elif scenario == "sad":  # a rule without the protocol match is a ruleset nft refuses: the simulation says so
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import nft_sim
        for rule in rules:
            table = nft_sim.Ruleset("table inet agent_sandbox {\n set denied4 { type ipv4_addr . inet_proto . "
                                    "inet_service; flags dynamic; }\n set denied6 { type ipv6_addr . inet_proto . "
                                    "inet_service; flags dynamic; }\n chain output { type filter hook output priority 0; "
                                    f"policy accept;\n {rule.replace('meta l4proto tcp ', '', 1)}\n }}\n}}\n")
            with pytest.raises(ValueError, match="datatype mismatch"):
                table.verdict(nft_sim.Packet("203.0.113.9" if "ipv4" in rule else "2001:db8::9", "tcp", 80))
    else:  # TCP only (the redirect to the proxy is), no name of /etc/protocols, and the sets' own names
        assert all("udp" not in rule and "ipv6-icmp" not in rule for rule in rules)
        assert [("@denied4" in rule, "@denied6" in rule) for rule in rules] == [(True, False), (False, True)]


def test_gate_record_less(scenario):
    """An nft script without the rules of gate_record_rules (the fail-safe of a ruleset nft refuses), None without any."""
    record = rt.gate_record_rules()
    if scenario == "happy":
        text = "chain proxied {\n  jump refused\n" + "".join(f"  {rule}\n" for rule in record) + "  reject with tcp reset\n }\n"
        assert rt.gate_record_less(text) == "chain proxied {\n  jump refused\n  reject with tcp reset\n }\n"
        mode = "add rule inet agent_sandbox mode " + "ct status dnat " + record[0] + "\nadd rule inet agent_sandbox mode drop\n"
        assert rt.gate_record_less(mode) == "add rule inet agent_sandbox mode drop\n"
    elif scenario == "sad":  # nothing of them in it: None (a second try would change nothing), also for an empty text
        assert rt.gate_record_less("") is None and rt.gate_record_less("flush chain inet agent_sandbox gate\n") is None
    else:  # the output chain's own recording (the packet's destination, no ct original) stays
        own = "  meta nfproto ipv4 meta l4proto { tcp, udp } add @denied4 { ip daddr . meta l4proto . th dport }\n"
        assert rt.gate_record_less(own) is None
        assert rt.gate_record_less(own + f"  {record[1]}") == own


def test_protocol_name(scenario):
    """A set element's protocol as nft -j lists it (a number where /etc/protocols is missing) by its name."""
    if scenario == "happy":
        assert [rt.protocol_name(v) for v in (6, 17, 1, 58)] == ["tcp", "udp", "icmp", "ipv6-icmp"]
    elif scenario == "sad":  # a number without a name, or no number at all: as listed
        assert rt.protocol_name(132) == 132 and rt.protocol_name(None) is None
    else:  # already a name (an nft that has /etc/protocols), or a number as text
        assert rt.protocol_name("tcp") == "tcp" and rt.protocol_name("17") == "udp"


def test_gate_rules(scenario):
    """The chains "gate" (allowed now) and "refused" (denied: a reset) are replaced as one; their lists are in sets."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import nft_sim
    if scenario == "happy":
        text = rt.gate_rules({"https": ["192.0.2.10/32"]}, [7000], [("192.0.2.66", 443), ("2001:db8::66", 22)])
        lines = [line for line in text.splitlines() if " rule " in line or line.startswith("flush chain")]
        assert lines[0] == "flush chain inet agent_sandbox gate"
        assert "add rule inet agent_sandbox gate ct original ip daddr @gate_https4 meta l4proto tcp " \
            "ct original proto-dst 443 accept" in lines
        assert "add rule inet agent_sandbox gate ct original ip daddr 127.0.0.1 meta l4proto tcp " \
            "ct original proto-dst { 7000 } accept" in lines
        assert "flush chain inet agent_sandbox refused" in lines
        assert [line for line in lines if " refused " in line and " rule " in line] == [
            f"add rule inet agent_sandbox refused meta nfproto ipv{v} meta l4proto tcp ct original {family} daddr . "
            f"meta l4proto . ct original proto-dst @refused_tcp{v} reject with tcp reset"
            for v, family in ((4, "ip"), (6, "ip6"))]
        assert nft_sim.elements(text, "gate_https4") == ["192.0.2.10"]
        assert nft_sim.elements(text, "refused_tcp4") == ["192.0.2.66 . 6 . 443"]
        assert nft_sim.elements(text, "refused_tcp6") == ["2001:db8::66 . 6 . 22"]
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.gate_rules({}, [], [("192.0.2.1; accept", 80)])
        with pytest.raises(ValueError):
            rt.gate_rules({"nets": ["x"]})
    else:  # every destination, nothing denied: an allowed name's HTTPS at once, everything else dialed first
        lines = rt.gate_rules({"all": True}).splitlines()
        refused = lines.index("flush chain inet agent_sandbox refused")
        assert lines[0] == "flush chain inet agent_sandbox gate" and \
            lines[refused - 1] == "add rule inet agent_sandbox gate jump probe"
        assert all(line.endswith(" accept") and "@gate_https" in line for line in lines[1:refused - 1])
        assert not [line for line in lines if line.startswith("add element")]  # (the sets are emptied, nothing added)
    if scenario == "edge":  # a firewall with the gate: the redirect's pass jumps to the chain that judges the SYN
        text = s.firewall_rules(["198.51.100.0/24"], ["192.0.2.10"], proxy={"port": 3128, "loopback": []},
                                gate={"ask": True})
        assert "  ct status dnat ip daddr 127.0.0.1 tcp dport 3128 jump proxied" in text
        assert "  ct status dnat ip6 daddr ::1 tcp dport 3128 jump proxied" in text
        assert text.index(" chain proxied {") < text.index(" chain output {")  # declared before the jump to it
        proxied = text.split(" chain proxied {")[1].split(" }")[0].splitlines()
        assert proxied[-1] == "  drop" and proxied[-2] == "  jump refused"
        assert "  ct original ip daddr @start_https4 meta l4proto tcp ct original proto-dst 443 accept" in proxied
        quiet = s.firewall_rules([], [], proxy={"port": 3128, "loopback": []}, gate={"ask": False})
        assert quiet.split(" chain proxied {")[1].split(" }")[0].splitlines()[-1] == "  reject with tcp reset"
        assert "jump proxied" not in s.firewall_rules([], [], proxy={"port": 3128, "loopback": []})  # no gate: as before
        assert "jump proxied" not in s.firewall_rules([], [], gate={"ask": True})  # no proxy: no redirect to gate


def test_syn_gate(scenario):
    """The SYN gate of a start's firewall: with the connection proxy, asking or not; never where a connection must reach
    the proxy before its destination is known (a wildcard with real DNS: the proxy opens each address as it proves the
    name)."""
    if scenario == "happy":  # (and dial first: off only behind Tor - test_dial_first_scope)
        assert s.syn_gate(s.parse_args(["claude"]), "connections.jsonl") == {"ask": True, "dial_first": True, "peek": {"agent": True}}
        assert s.syn_gate(s.parse_args(["claude", "--ask", "off"]), "connections.jsonl") == \
            {"ask": False, "dial_first": True, "peek": {"agent": True}}
    elif scenario == "sad":  # no proxy (its log has no name): no redirect, no gate
        assert s.syn_gate(s.parse_args(["claude"]), None) is None
    else:
        wild = s.parse_args(["claude", "--allow-host", "*.example.org", "--dns"])
        assert s.syn_gate(wild, "connections.jsonl") is None  # (real DNS: the names below it prove themselves)
        assert s.syn_gate(s.parse_args(["claude", "--allow-host", "*.example.org"]), "connections.jsonl") == \
            {"ask": True, "dial_first": True, "peek": {"agent": True}}
        assert s.syn_gate(s.parse_args(["claude", "--allow-host", "api.example.org", "--dns"]),
                          "connections.jsonl") == {"ask": True, "dial_first": True, "peek": {"agent": True}}


def test_peek_lines(scenario):
    """The chain "peek": whose HTTPS and HTTP reach the proxy first - the agent's; ARTEX's (its user) only when on."""
    accept = "meta l4proto tcp ct original proto-dst { 80, 443 } accept"
    if scenario == "happy":  # the start's: the agent on, ARTEX off (returns: held and asked at its SYN)
        assert rt.peek_lines({"agent": True, "artex": False}, 1000) == ["meta skuid 1000 return", accept]
        assert rt.peek_lines({"agent": True}) == [accept]
    elif scenario == "sad":  # nothing on: nothing peeked
        assert rt.peek_lines({"agent": False, "artex": False}, 1000) == ["meta skuid 1000 return"]
        assert rt.peek_lines({}) == []
    else:  # ARTEX alone, or both
        assert rt.peek_lines({"agent": False, "artex": True}, 1000) == [f"meta skuid 1000 {accept}"]
        assert rt.peek_lines({"agent": True, "artex": True}, 1000) == [accept]


def test_peek_parts(scenario):
    """The chain "peek" replaced as a whole (RuntimeNetwork._commit); it has no sets."""
    if scenario == "happy":
        rules, sets = rt.peek_parts({"agent": True, "artex": False}, 1000)
        assert rules == ["flush chain inet agent_sandbox peek",
                         "add rule inet agent_sandbox peek meta skuid 1000 return",
                         "add rule inet agent_sandbox peek meta l4proto tcp ct original proto-dst { 80, 443 } accept"]
        assert sets == {}
    elif scenario == "sad":
        assert rt.peek_parts({}) == (["flush chain inet agent_sandbox peek"], {})
    else:
        with pytest.raises(ValueError):
            rt.peek_parts({"agent": False}, "1000; accept")


def test_peek_setup(scenario):
    """The supervisor's peek as the start set it (config.json "peek", proxy.json "artex")."""
    network = rt.RuntimeNetwork({"https": [], "nets": [], "tcp": [], "loopback": []}, None, lambda rules: None)
    if scenario == "happy":
        rt.peek_setup(network, {"gate": True, "proxy": True, "peek": {"agent": True, "artex": False}},
                      {"artex": {"uid": 1000}})
        assert (network.peek, network.artex_uid) == ({"agent": True, "artex": False}, 1000)
    elif scenario == "sad":  # no SYN gate, or a start before 0.2.86 (no "peek"): none
        rt.peek_setup(network, {"proxy": True, "peek": {"agent": True}}, {})
        assert (network.peek, network.artex_uid) == (None, None)
    else:  # what is not a part or not a user is left out
        rt.peek_setup(network, {"gate": True, "proxy": True, "peek": {"agent": 1, "evil": True}},
                      {"artex": {"uid": True}})
        assert (network.peek, network.artex_uid) == ({"agent": True}, None)


def test_join_streams(scenario):
    """Both directions are copied until each side is done; a side that fails ends the join, not the process."""
    import socket as _socket
    left_a, left_b = _socket.socketpair()
    right_a, right_b = _socket.socketpair()
    worker = threading.Thread(target=rt.join_streams, args=(left_b, right_a), daemon=True)
    worker.start()
    if scenario == "happy":
        left_a.sendall(b"to the host")
        assert right_b.recv(100) == b"to the host"
        right_b.sendall(b"to the sandbox")
        assert left_a.recv(100) == b"to the sandbox"
        left_a.shutdown(_socket.SHUT_WR)
        assert right_b.recv(100) == b""  # the end of one direction reaches the other side
        right_b.sendall(b"late answer")  # the other direction still works (half-close)
        assert left_a.recv(100) == b"late answer"
        right_b.close()
    elif scenario == "sad":
        right_b.close()  # the host side is gone
        left_a.sendall(b"x" * 10)
        left_a.close()
    else:
        left_a.close()
        right_b.close()
    worker.join(5)
    assert not worker.is_alive()
    for sock in (left_a, right_b):
        sock.close()


def test_runtime_rules(scenario):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import nft_sim
    if scenario == "happy":
        script = rt.runtime_rules({"nets": {"192.0.2.0/24"}, "https": {"198.51.100.4/32"},
                                   "tcp": {("203.0.113.9", 5432)}})
        lines = script.splitlines()
        assert lines[:2] == ["flush chain inet agent_sandbox runtime", "add rule inet agent_sandbox runtime ip daddr @run_nets4 accept"]
        assert "add rule inet agent_sandbox runtime ip daddr @run_https4 tcp dport 443 accept" in lines
        assert "add rule inet agent_sandbox runtime meta nfproto ipv4 ip daddr . meta l4proto . th dport @run_tcp4 accept" in lines
        assert (nft_sim.elements(script, "run_nets4"), nft_sim.elements(script, "run_https4"),
                nft_sim.elements(script, "run_tcp4")) == (["192.0.2.0/24"], ["198.51.100.4"], ["203.0.113.9 . 6 . 5432"])
        assert "flush set inet agent_sandbox run_nets4" in lines  # (the sets are replaced with the chain)
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.runtime_rules({"nets": {"not-an-address"}, "https": set(), "tcp": set()})
    else:
        script = rt.runtime_rules({"nets": set(), "https": {"2001:db8::/32"}, "tcp": set()})
        assert nft_sim.elements(script, "run_https6") == ["2001:db8::/32"] and not nft_sim.elements(script, "run_https4")
        # DNS during the run: the DNS stub's marked questions alone, over UDP.
        script = rt.runtime_rules({"nets": set(), "https": set(), "tcp": set(), "dns": {"9.9.9.9"}})
        assert f"add rule inet agent_sandbox runtime meta mark {rt.DNS_STUB_MARK:#x} ip daddr @run_stub4 udp dport 53 accept" \
            in script.splitlines()
        assert nft_sim.elements(script, "run_stub4") == ["9.9.9.9"]


def test_runtime_change(scenario):
    empty = {"nets": set(), "https": set(), "tcp": set()}
    if scenario == "happy":
        state = rt.runtime_change(empty, {"op": "allow", "https": ["192.0.2.7"], "tcp": [["192.0.2.8", 22]]})
        assert state == {"nets": set(), "https": {"192.0.2.7/32"}, "tcp": {("192.0.2.8", 22)}, "dns": set()}
        assert rt.runtime_change(state, {"op": "revoke", "https": ["192.0.2.7/32"]})["https"] == set()
        # DNS during the run (`net allow --dns`): nameserver addresses, normalised.
        state = rt.runtime_change(state, {"op": "allow", "dns": ["192.0.2.53", "2001:DB8::53"]})
        assert state["dns"] == {"192.0.2.53", "2001:db8::53"}
        assert rt.runtime_change(state, {"op": "revoke", "dns": ["192.0.2.53"]})["dns"] == {"2001:db8::53"}
    elif scenario == "sad":
        for request in ({"op": "drop"}, {"op": "allow", "nets": ["192.0.2.1; flush ruleset"]},
                        {"op": "allow", "tcp": [["192.0.2.1", 0]]}, {"op": "allow", "tcp": [["192.0.2.1", True]]},
                        {"op": "allow", "tcp": [["192.0.2.1", "22"]]}, {"op": "allow", "nets": ["fe80::1%eth0"]},
                        {"op": "allow", "dns": "192.0.2.53"}, {"op": "allow", "dns": ["192.0.2.0/24"]},
                        {"op": "allow", "dns": ["192.0.2.%d" % i for i in range(9)]},
                        {"op": "allow", "dns": ["fe80::1%eth0"]}):
            with pytest.raises(ValueError):
                rt.runtime_change(empty, request)
    else:
        # Revoking what was never allowed changes nothing; networks are normalised.
        assert rt.runtime_change(empty, {"op": "revoke", "nets": ["10.0.0.0/8"]}) == {**empty, "dns": set()}
        assert rt.runtime_change(empty, {"op": "allow", "nets": ["10.1.2.3/8"]})["nets"] == {"10.0.0.0/8"}


def test_merged_allow(scenario):
    base = {"all": False, "nets": ["192.0.2.0/24"], "https": ["198.51.100.1/32"], "tcp": [["203.0.113.1", 22]],
            "loopback": [3000]}
    empty = {"nets": set(), "https": set(), "tcp": set()}
    if scenario == "happy":
        merged = rt.merged_allow(base, {"nets": set(), "https": {"198.51.100.2/32"}, "tcp": {("203.0.113.2", 5432)}})
        assert merged["https"] == ["198.51.100.1/32", "198.51.100.2/32"]
        assert merged["tcp"] == [["203.0.113.1", 22], ["203.0.113.2", 5432]] and merged["loopback"] == [3000]
    elif scenario == "sad":
        assert rt.merged_allow({}, empty) == {"nets": [], "https": [], "tcp": [], "ssh": [], "ssh_tcp": []}
    else:
        assert rt.merged_allow(base, empty) == {**base, "ssh": [], "ssh_tcp": []} and base["nets"] == ["192.0.2.0/24"]
        # What `net allow` opened explicitly may also take SSH, as --allow and --allow-tcp at the start: a
        # range on any port, an IP:PORT on that port only.
        merged = rt.merged_allow(base, {"nets": {"10.0.0.0/8"}, "https": set(), "tcp": {("192.0.2.9", 22)}})
        assert merged["ssh"] == ["10.0.0.0/8"] and merged["ssh_tcp"] == [["192.0.2.9", 22]]
        # The nameservers of `net allow --dns` are the DNS stub's alone: the proxy does not take the agent there.
        assert rt.merged_allow(base, {**empty, "dns": {"9.9.9.9"}})["tcp"] == [["203.0.113.1", 22]]


def test_control_server(scenario, tmp_path):
    socket_path, allow = tmp_path / "control.sock", tmp_path / "allow.json"
    applied, stop = [], threading.Event()
    apply = (lambda script: applied.append(script)) if scenario != "sad" else Mock(
        side_effect=subprocess.CalledProcessError(1, "nft"))
    network = rt.RuntimeNetwork({"loopback": [3000]}, allow if scenario != "edge" else None, apply)
    thread = threading.Thread(target=rt.control_server, args=(socket_path, network, stop), daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not socket_path.exists() and time.monotonic() < deadline:
        time.sleep(0.02)

    def ask(request):
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(socket_path))
            client.sendall(json.dumps(request).encode() + b"\n")
            return json.loads(client.makefile().readline())
    try:
        if scenario == "happy":
            answer = ask({"op": "allow", "https": ["192.0.2.7"]})
            assert answer == {"ok": True, "nets": [], "https": ["192.0.2.7/32"], "tcp": [], "dns": [], "host_ports": [],
                              "cut": None, "cuts": {}, "killswitch": False, "by_name": []}
            assert "add element inet agent_sandbox run_https4 { 192.0.2.7 }" in applied[-1]  # (the lists are in sets)
            assert "ip daddr @run_https4 tcp dport 443 accept" in applied[-1]
            assert json.loads(allow.read_text())["https"] == ["192.0.2.7/32"]
            assert ask({"op": "show"})["https"] == ["192.0.2.7/32"]
        elif scenario == "sad":
            # The firewall refused: nothing is recorded as allowed.
            answer = ask({"op": "allow", "https": ["192.0.2.7"]})
            assert not answer["ok"] and ask({"op": "show"})["https"] == [] and not allow.exists()
            assert not ask({"op": "allow", "nets": ["x"]})["ok"]
        else:
            assert ask({"op": "allow", "tcp": [["192.0.2.9", 22]]})["tcp"] == [["192.0.2.9", 22]]
            assert ask({"op": "revoke", "tcp": [["192.0.2.9", 22]]})["tcp"] == []
            assert "delete element inet agent_sandbox run_tcp4 { 192.0.2.9 . 6 . 22 }" in applied[-1]
            assert "add element" not in applied[-1] and applied[-1].startswith("delete element")  # (taken back, nothing added)
    finally:
        stop.set()
        thread.join(5)


def test_http_sources(scenario):
    """The rulesets the proxy holds, as the launcher's proxy_rules writes them (rules reload shapes them so too)."""
    def source(name, document):
        return {"name": name, **rt.Ruleset.validated(document, name)}
    deny = {"version": 1, "http": [{"id": "x", "host": "a.example", "decision": "deny"}],
            "mcp": [{"id": "m", "server": "s", "tool": "*", "decision": "ask"}]}
    if scenario == "happy":
        shaped = rt.http_sources([source("mine", deny)])
        assert [s["name"] for s in shaped] == ["mine"] and set(shaped[0]) == {"name", "version", "defaults", "http",
                                                                             "untrusted"}
        assert shaped[0]["defaults"] == {"http": "allow"} and "mcp" not in shaped[0]
    elif scenario == "sad":
        # No HTTP rules, no stricter default, no untrusted host: nothing for the proxy; --allow-http comes apart.
        assert rt.http_sources([source("mcp-only", {"version": 1, "mcp": deny["mcp"]}),
                                source("--allow-http", deny)]) == []
    else:
        shaped = rt.http_sources([source("strict", {"version": 1, "defaults": {"http": "ask"}})])
        assert shaped[0]["http"] == [] and shaped[0]["defaults"] == {"http": "ask"}


def test_proxy_enabled(scenario):
    if scenario == "happy":
        assert s.proxy_enabled(s.parse_args(["codex"]))
    elif scenario == "sad":
        assert not s.proxy_enabled(s.parse_args(["codex", "--no-proxy"]))
    else:
        assert not s.proxy_enabled(s.parse_args(["codex", "--offline"]))


def test_proxy_allow(scenario):
    hosts = {"api.openai.com": ["192.0.2.10"]}
    if scenario == "happy":
        a = s.parse_args(["codex", "--allow", "198.51.100.0/24", "--allow-tcp", "203.0.113.5:5432"])
        allow = s.proxy_allow(a, hosts)
        assert allow == {"all": False, "nets": ["198.51.100.0/24"], "https": ["192.0.2.10/32"],
                         "tcp": [["203.0.113.5", 5432]], "loopback": [],
                         "hidden": ["169.254.1.2"]}  # (this host itself: Podman's host.containers.internal)
    elif scenario == "sad":
        assert s.proxy_allow(s.parse_args(["codex"]), {}) == {"all": False, "nets": [], "https": [], "tcp": [],
                                                              "loopback": [], "hidden": ["169.254.1.2"]}
    else:
        allow = s.proxy_allow(s.parse_args(["codex", "--egress-all-allow", "--allow-host-port", "3000"]), hosts)
        assert allow["all"] and allow["loopback"] == [3000]
        assert ["1.1.1.1", 53] in allow["tcp"]  # resolvers over TCP
        assert "hidden" not in s.proxy_allow(s.parse_args(["codex", "--mode", "open"]), hosts)  # (open hides nothing)


def test_proxy_config(scenario):
    hosts = {"github.com": ["192.0.2.20"], "api.github.com": ["192.0.2.21"], "pypi.org": ["192.0.2.30"]}
    if scenario == "happy":
        config = s.proxy_config(s.parse_args(["codex", "--allow-tcp", "203.0.113.5:22"]), hosts, "connections-x.jsonl")
        assert {k: v for k, v in config["ssh"].items() if k != "public_names"} == {
            "block": True, "allowed": [], "allowed_tcp": [["203.0.113.5", 22]], "public_git": ["192.0.2.20", "192.0.2.21"]}
        assert "github.com" in config["ssh"]["public_names"]  # (the names net allow --no-inspect holds a host to)
        assert config["push_check"] and config["log"] == "connections-x.jsonl" and config["body_limit"] == 65536
    elif scenario == "sad":
        config = s.proxy_config(s.parse_args(["codex", "--privacy-check", "off"]), hosts, "l")
        assert not config["ssh"]["block"] and not config["push_check"]
    else:
        config = s.proxy_config(s.parse_args(["codex", "--no-inspect", "Login.Example.org"]), {}, "l")
        assert config["no_inspect"] == ["login.example.org"] and config["port"] == s.PROXY_PORT
        # Approved "always" (remembered): reachable, but never over SSH, unlike --allow-tcp.
        a = s.parse_args(["codex", "--allow-tcp", "203.0.113.5:22"])
        a.allow_tcp.append("198.51.100.9:22")
        a.approved_tcp = ["198.51.100.9:22"]
        config = s.proxy_config(a, {}, "l")
        assert config["ssh"]["allowed_tcp"] == [["203.0.113.5", 22]]
        assert ["198.51.100.9", 22] in config["allow"]["tcp"]


def test_write_proxy_files(scenario, tmp_path):
    work = tmp_path / "app"
    work.mkdir()
    out = tmp_path / "proxy"
    out.mkdir()
    if scenario == "happy":
        a = s.parse_args(["codex", "--workspace", str(work)])
        s.write_proxy_files(a, out, {}, "connections-x.jsonl")
        assert sorted(p.name for p in out.iterdir()) == ["privacy.py", "proxy.json", "push.json"]
        push = json.loads((out / "push.json").read_text())
        assert push["mode"] == "public" and push["workspaces"][0]["path"] == "/work"
        assert any(p["id"] for p in push["workspaces"][0]["rules"]["pattern"])
        assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in out.iterdir())
    elif scenario == "sad":
        rules = tmp_path / "rules"
        rules.mkdir()
        (rules / "global.rules.json").write_text("{broken")
        with pytest.raises(ValueError, match="--privacy-rules"):
            s.write_proxy_files(s.parse_args(["codex", "--workspace", str(work), "--privacy-rules", str(rules)]),
                                out, {}, "l")
    else:
        s.write_proxy_files(s.parse_args(["codex", "--workspace", str(work), "--privacy-check", "off"]), out, {}, "l")
        assert [p.name for p in out.iterdir()] == ["proxy.json"]


def test_rotate_connection_logs(scenario, tmp_path):
    for index in range(3):
        (tmp_path / f"connections-2026110{index}-x.jsonl").write_bytes(b"x" * 100)
        os.utime(tmp_path / f"connections-2026110{index}-x.jsonl", (time.time() - 7200, time.time() - 7200))
    (tmp_path / "files.jsonl").write_bytes(b"y" * 1000)
    if scenario == "happy":
        assert s.rotate_connection_logs(tmp_path, limit=150) == ["connections-20261100-x.jsonl",
                                                                  "connections-20261101-x.jsonl"]
        assert (tmp_path / "files.jsonl").exists() and (tmp_path / "connections-20261102-x.jsonl").exists()
    elif scenario == "sad":
        assert s.rotate_connection_logs(tmp_path / "missing") == []
    else:
        assert s.rotate_connection_logs(tmp_path, limit=300) == []
        # A log written within the hour may belong to a sandbox that still runs: kept.
        os.utime(tmp_path / "connections-20261100-x.jsonl", None)
        assert s.rotate_connection_logs(tmp_path, limit=150) == ["connections-20261101-x.jsonl",
                                                                  "connections-20261102-x.jsonl"]


def test_connection_summary(scenario, tmp_path):
    log = tmp_path / "connections.jsonl"
    if scenario == "happy":
        log.write_text("\n".join(json.dumps(r) for r in [
            {"event": "http", "url": "https://a/"}, {"event": "denied"}, {"event": "tcp"},
            {"event": "http", "push": {"ok": False, "refs": ["refs/heads/main"]}},
            {"event": "tls-refused", "host": "pinned.example.org"},
            {"event": "tls-refused", "host": "api.anthropic.com", "abandoned": True}]) + "\nnot json\n")
        lines = s.connection_summary(log)
        assert lines[0].startswith("proxy: 2 HTTP request(s), 2 other connection(s), 1 refused")
        assert "refs/heads/main" in lines[1] and "--no-inspect pinned.example.org" in lines[2]
        # A program that went away mid-handshake refused nothing: no advice to stop inspecting its host.
        assert len(lines) == 3 and "api.anthropic.com" not in "\n".join(lines)
    elif scenario == "sad":
        assert s.connection_summary(tmp_path / "missing") == []
    else:
        log.write_text("")
        assert s.connection_summary(log) == [f"proxy: 0 HTTP request(s), 0 other connection(s), 0 refused; log: {log}"]


def test_launcher_script(scenario, tmp_path, monkeypatch):
    if scenario == "happy":  # the stub that runs this file from its cached bytecode, under the same name
        assert s.launcher_script() == ROOT / "sandbox" / "launcher" / "agent_sandbox.py"
        assert s.launcher_script().is_file()
    elif scenario == "sad":  # a copy without the stub: the file itself
        monkeypatch.setattr(s, "HERE", tmp_path)
        assert s.launcher_script() == tmp_path / "agent_sandbox.py"
    else:  # a folder of that name is no stub
        (tmp_path / "launcher" / "agent_sandbox.py").mkdir(parents=True)
        monkeypatch.setattr(s, "HERE", tmp_path)
        assert s.launcher_script() == tmp_path / "agent_sandbox.py"


def test_runs_dir(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
        assert s.runs_dir() == tmp_path / "sandbox-ai" / "runs"
    elif scenario == "sad":
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "missing"))
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
        assert s.runs_dir() == tmp_path / "state" / "sandbox-ai" / "runs"
    else:
        monkeypatch.delenv("XDG_RUNTIME_DIR")
        monkeypatch.delenv("XDG_STATE_HOME", raising=False)
        assert s.runs_dir() == Path.home() / ".local/state/sandbox-ai/runs"


def test_app_tab(scenario, monkeypatch):
    """The app's terminal tab a run is in (SANDBOX_AI_APP_TAB), as run.json records it: the app finds the run of a tab
    by it (and whether a link of it may open on this host, past a VPN or Tor)."""
    if scenario == "happy":
        monkeypatch.setenv("SANDBOX_AI_APP_TAB", "0123456789abcdef")
        assert s.app_tab() == "0123456789abcdef"
    elif scenario == "sad":
        for value in ("short", "a b c d e f g h", "../../etc/passwd", "x" * 65, "0123456789abcdef\n"):
            monkeypatch.setenv("SANDBOX_AI_APP_TAB", value)
            assert s.app_tab() is None, value
    else:
        monkeypatch.delenv("SANDBOX_AI_APP_TAB", raising=False)
        assert s.app_tab() is None
        monkeypatch.setenv("SANDBOX_AI_APP_TAB", "")
        assert s.app_tab() is None


def test_register_run(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))  # beside the workspace: never around it
    a = s.parse_args(["claude", "--workspace", str(tmp_path / "app")])
    s.validate(a)
    if scenario == "happy":
        directory = s.register_run(a, "claude-1234abcd", tmp_path / "session")
        record = json.loads((directory / "run.json").read_text())
        assert record["run"] == "claude-1234abcd" and record["workspace"] == str(tmp_path / "app")
        assert record["session_dir"] == str(tmp_path / "session") and record["proxy"]
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        assert record["own_cgroup"] is True  # Podman: the pod's cgroup is the run's own
        # sandbox-ai mcp attach --live: its supervisor opens relays during the run, the agent's HOME is named.
        assert record["mcp_live"] is True and "agent_home" in record
        assert "dsh_web_port" not in record  # (no DSH web UI in this run)
        b = s.parse_args(["dsh", "--workspace", str(tmp_path / "app"), "--", "web"])
        s.validate(b)
        assert json.loads((s.register_run(b, "dsh-1234abcd", tmp_path / "session") / "run.json").read_text())[
            "dsh_web_port"] == 3080  # net allow never relays the host's port there
        # sandbox-ai workspace add checks against what the start recorded.
        assert record["workspace_checks"]["workspaces"] == [{"host": str(tmp_path / "app"), "sandbox": "/work",
                                                              "mode": "rw"}]
        assert record["hide"] == []  # (no --hide)
        h = s.parse_args(["claude", "--workspace", str(tmp_path / "app"), "--hide", ".env", "--hide", "*.pem",
                          "--hide", ".env"])
        s.validate(h)
        # workspace add hides what the run's globs match in a folder added during the run too
        assert json.loads((s.register_run(h, "claude-5678abcd", tmp_path / "session") / "run.json").read_text())[
            "hide"] == [".env", "*.pem"]
    elif scenario == "sad":
        # A run of that name that still lives (another process) stops the start; a dead one is replaced.
        directory = s.register_run(a, "session-x", tmp_path / "session")
        record = json.loads((directory / "run.json").read_text())
        (directory / "run.json").write_text(json.dumps({**record, "pid": os.getppid(),
                                                         "pid_start": s.process_start(os.getppid())}))
        with pytest.raises(ValueError, match="already running"):
            s.register_run(a, "session-x", tmp_path / "session")
        # The same PID with another start time: given out again since, no run of that name lives.
        (directory / "run.json").write_text(json.dumps({**record, "pid": os.getppid(),
                                                         "pid_start": s.process_start(os.getppid()) + 1}))
        assert s.register_run(a, "session-x", tmp_path / "session") == directory
        (directory / "run.json").write_text(json.dumps({**record, "pid": 2 ** 22 + 9}))
        (directory / "control.sock").write_text("stale")
        assert s.register_run(a, "session-x", tmp_path / "other") == directory and not (directory / "control.sock").exists()
    else:
        assert json.loads((s.register_run(a, "x", tmp_path) / "run.json").read_text())["session"] is None


def test_first_bytes_state(scenario):
    hello = client_hello("example.org")
    if scenario == "happy":
        for data in (hello, b"GET / HTTP/1.1\r\n", b"SSH-2.0-x", b"\x00\x01binary"):
            assert rt.first_bytes_state(data) == "complete", data
    elif scenario == "sad":
        # Pieces that would change meaning with the next byte: waited for, never classified early.
        for data in (b"", hello[:10], b"S", b"SS", b"SSH", b"POS", b"PRI"):
            assert rt.first_bytes_state(data) == "more", data
    else:
        assert rt.first_bytes_state(b"POSTXXXXXXX") == "complete"  # longer than any method: not HTTP
        assert rt.first_bytes_state(b"SS1") == "complete"  # (SSX could still begin a method)


def test_review_regressions_launcher(tmp_path, monkeypatch):
    """Findings of the review before 0.1.20, each kept closed."""
    # --mount of the device and kernel trees: you decide (check_given_path says what the agent gets); a device node
    # itself cannot be used through a mount (nodev): --device gives it.
    for source in ("/dev", "/proc/self", "/sys"):
        if Path(source).exists():
            assert s.parse_mount(f"{source}:/mnt/x:ro")[0] == str(Path(source).resolve())
    if Path("/dev/null").is_char_device():
        with pytest.raises(ValueError, match="--device"):
            s.parse_mount("/dev/null:/mnt/x:ro")
    # --no-inspect neither for public Git hosts nor for names below them.
    for value in ("github.com", "*.github.com", "www.github.com", "*.com"):
        with pytest.raises(ValueError, match="pass unchecked"):
            s.validate(s.parse_args(["codex", "--workspace", str(tmp_path / "w"), "--no-inspect", value]))
    s.validate(s.parse_args(["codex", "--workspace", str(tmp_path / "w"), "--no-inspect", "*.github.com",
                             "--privacy-check", "off"]))


@pytest.mark.parametrize("existing", [
    '[projects]\n"/work" = { trust_level = "untrusted" }\n',
    'projects."/work".trust_level = "untrusted"\n',
    '[ projects."/work" ]\ntrust_level = "untrusted"\n',
    'projects = { "/other" = { trust_level = "trusted" } }\n',
    'not = valid = toml\n',
])
def test_codex_trust_never_breaks_config_toml(tmp_path, existing):
    toml = s.load_privacy_module()._toml_module()
    if toml is None:
        pytest.skip("no TOML parser (Python < 3.11 without tomli)")
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    (home / ".codex/config.toml").write_text(existing)
    s.codex_trusted_workspaces(s.parse_args(["codex", "--workspace", str(tmp_path / "app")]), home)
    after = (home / ".codex/config.toml").read_text()
    if existing.startswith("not"):
        assert after == existing
    else:
        document = toml.loads(after)  # still valid
        assert "/work" in document["projects"] or after == existing
        if "untrusted" in existing:
            assert after == existing  # the decision stored there is kept


def test_new_device_refusals(fake_dev):
    for name in ("fb0", "usbmon0", "snapshot", "iommu", "usb/hiddev0"):
        (fake_dev / name).parent.mkdir(parents=True, exist_ok=True)
        (fake_dev / name).write_text("")
        with pytest.raises(ValueError, match="refused"):
            s.parse_device(str(fake_dev / name))


def test_long_option(scenario):
    actions = s.build_parser()._option_string_actions
    if scenario == "happy":
        assert s.long_option(actions["-D"]) == "--dangerously-skip-permissions"
    elif scenario == "sad":
        assert s.long_option(actions["-h"]) == "--help"
    else:
        assert s.long_option(actions["-gl"]) == "--allow-gitlab"


def test_canonical_options(scenario):
    if scenario == "happy":
        assert s.canonical_options(["claude", "-Dn", "-w/tmp/a", "-gl", "-S", "/x", "-V"]) == [
            "claude", "--dangerously-skip-permissions", "--dry-run", "--workspace", "/tmp/a", "--allow-gitlab",
            "--state-dir", "/x", "--version"]
    elif scenario == "sad":
        # Values are never read as options; unknown tokens stay as they are for argparse to refuse.
        assert s.canonical_options(["--env", "-D", "-e", "-S", "-jz", "--", "-D"]) == [
            "--env", "-D", "--env", "-S", "-jz", "--", "-D"]
    else:
        assert s.canonical_options(["--mount=a:/mnt/a:ro", "-d/dev/kvm", "-x", "*.example.org"]) == [
            "--mount=a:/mnt/a:ro", "--device", "/dev/kvm", "--no-inspect", "*.example.org"]


def test_recorded_options(scenario):
    if scenario == "happy":
        assert s.recorded_options(["claude", "-gu", "--toolchain=go", "-w", "/src", "--", "--resume"]) == [
            "--gui", "--toolchain=go", "--workspace", "/src"]
    elif scenario == "sad":
        # A value of --env or --mcp-env is never recorded: the NAME (SERVER:NAME) stays.
        assert s.recorded_options(["codex", "--mcp-env", "gh:TOKEN=s3cret", "--mcp-env=db:PW@DB_SECRET", "-e", "HOME_X"]) \
            == ["--mcp-env", "gh:TOKEN", "--mcp-env", "db:PW@DB_SECRET", "--env", "HOME_X"]
    else:  # nothing but the agent; an option without its value at the end
        assert s.recorded_options(["claude"]) == [] and s.recorded_options(["claude", "--env"]) == ["--env", ""]


def test_list_items(scenario):
    if scenario == "happy":
        assert s.list_items("pypi.org, files.pythonhosted.org *.example.com") == [
            "pypi.org", "files.pythonhosted.org", "*.example.com"]
    elif scenario == "sad":
        assert s.list_items("") == [] and s.list_items(" ,, \t,") == []
    else:  # empty items, duplicates, IPv6 in brackets, line breaks
        assert s.list_items(",[2001:db8::1]:443,,\n[2001:db8::1]:443 10.0.0.5:22,") == ["[2001:db8::1]:443", "10.0.0.5:22"]


def test_list_option(scenario):
    parser = argparse.ArgumentParser(exit_on_error=False)
    parser.add_argument("--port", action=s.ListOption, default=[], item_type=int)
    parser.add_argument("--host", action=s.ListOption, default=[], type=str.lower)
    if scenario == "happy":
        a = parser.parse_args(["--port", "8080,11434", "--port", "8080 3000", "--host", "A.example,b.example"])
        assert a.port == [8080, 11434, 3000] and a.host == ["a.example", "b.example"]
        assert parser.parse_args([]).port == []  # the default list is never changed
        assert parser.get_default("port") == []
    elif scenario == "sad":
        with pytest.raises(argparse.ArgumentError, match="'x': invalid literal"):
            parser.parse_args(["--port", "8080,x"])
        with pytest.raises(argparse.ArgumentError, match="no value"):
            parser.parse_args(["--host", ",,"])
    else:
        assert parser.parse_args(["--host=,a.example,,"]).host == ["a.example"]


def test_spread_lists(scenario):
    if scenario == "happy":
        assert s.spread_lists(["claude", "--allow-host", "a.example, b.example", "--allow-tcp=192.0.2.1:22,192.0.2.2:22"]) == [
            "claude", "--allow-host", "a.example", "--allow-host", "b.example", "--allow-tcp=192.0.2.1:22",
            "--allow-tcp=192.0.2.2:22"]
    elif scenario == "sad":
        # No item: as given (the parser refuses it); other options' values with commas and spaces stay whole.
        assert s.spread_lists(["--allow-host", ",", "--api-key", "h=A,B", "--allow-http", "h GET,HEAD /x"]) == [
            "--allow-host", ",", "--api-key", "h=A,B", "--allow-http", "h GET,HEAD /x"]
    else:
        # A value that looks like an option is a value; the agent's arguments after -- are untouched; a last option
        # without its value stays.
        assert s.spread_lists(["--name", "--allow-host", "--allow", "a b", "--", "--allow", "c d"]) == [
            "--name", "--allow-host", "--allow", "a", "--allow", "b", "--", "--allow", "c d"]
        assert s.spread_lists(["--allow-host"]) == ["--allow-host"]


def test_short_forms_cover_every_option_and_reach_every_check(tmp_path):
    parser = s.build_parser()
    visible = [a for a in parser._actions if a.option_strings and a.help != argparse.SUPPRESS]
    assert all(any(not o.startswith("--") for o in a.option_strings) for a in visible)
    shorts = [o for a in parser._actions for o in a.option_strings if not o.startswith("--")]
    assert len(shorts) == len(set(shorts))
    # A short form in a project file is checked like the long one.
    work = tmp_path / "w"
    work.mkdir()
    config = work / s.CONFIG_NAME
    config.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["-S/tmp/x"]}))
    s.trust_config(config)
    _, document = s.load_project_config(s.parse_args(["codex", "--workspace", str(work)]))
    assert document["options"] == ["--state-dir", "/tmp/x"]
    config.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["-s", "x"]}))  # --session: forbidden
    s.trust_config(config)
    with pytest.raises(ValueError, match="not allowed in a project configuration"):
        s.load_project_config(s.parse_args(["codex", "--workspace", str(work)]))
    mcp = s.load_mcp_module()
    with pytest.raises(ValueError, match="not allowed for an MCP server"):
        mcp.validated({"x": {"command": ["true"], "options": ["-S/tmp/state"]}}, "test")


def test_short_forms_like_argparse_reads_them():
    assert s.canonical_options(["-Dw", "/tmp/a", "-w=/tmp/b", "-pr=/rules", "-ne", "A"]) == [
        "--dangerously-skip-permissions", "--workspace", "/tmp/a", "--workspace", "/tmp/b", "--privacy-rules",
        "/rules", "--dry-run", "--env", "A"]
    wizard = s.load_wizard_module() if hasattr(s, "load_wizard_module") else None
    spec = importlib.util.spec_from_file_location("wizard_short", ROOT / "sandbox/wizard.py")
    wizard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wizard)
    with pytest.raises(ValueError, match="Not allowed in a project configuration"):
        wizard.check_free_options("codex", "-s name")
    assert wizard.check_free_options("codex", "-g -A example.org") == ["--allow-github", "--allow-host", "example.org"]


# --- resource limits ------------------------------------------------------------------------------


def test_resource_limits(scenario, monkeypatch):
    monkeypatch.setattr(s.os, "cpu_count", lambda: 8)
    if scenario == "happy":
        assert s.resource_limits(s.parse_args(["codex"])) == {"memory": "8g", "cpus": "4", "pids": 4096}
        assert s.resource_limits(s.parse_args(["codex", "--memory", "2G", "--cpus", "1.5", "--pids", "512"])) == {
            "memory": "2g", "cpus": "1.5", "pids": 512}
    elif scenario == "sad":
        for args in (["--memory", "lots"], ["--memory", "0g"], ["--cpus", "0"], ["--cpus", "-1"], ["--cpus", "99"],
                     ["--pids", "3"], ["--pids", "x"]):
            with pytest.raises(ValueError):
                s.resource_limits(s.parse_args(["codex", *args]))
    else:
        assert s.resource_limits(s.parse_args(["codex", "--memory", "none", "--cpus", "none", "--pids", "none"])) == {}
        monkeypatch.setattr(s.os, "cpu_count", lambda: 1)
        assert s.resource_limits(s.parse_args(["codex"]))["cpus"] == "1"  # at least one CPU


def test_delegated_controllers(scenario, tmp_path):
    if scenario == "happy":
        (tmp_path / "cgroup.controllers").write_text("cpuset cpu io memory pids\n")
        assert s.delegated_controllers(tmp_path / "cgroup.controllers") == {"cpuset", "cpu", "io", "memory", "pids"}
    elif scenario == "sad":
        assert s.delegated_controllers(tmp_path / "missing") is None  # unknown: limits are passed on
    else:
        (tmp_path / "cgroup.controllers").write_text("")
        assert s.delegated_controllers(tmp_path / "cgroup.controllers") == set()


def test_enforced_limits(scenario, monkeypatch):
    monkeypatch.setattr(s.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(s, "user_manager_running", lambda: True)
    a = s.parse_args(["codex"])
    if scenario == "happy":
        monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"cpu", "memory", "pids"})
        assert s.enforced_limits(a) == ({"memory": "8g", "cpus": "4", "pids": 4096}, [])
    elif scenario == "sad":
        # cpu not delegated to the user (older systemd): that limit is left out, with a note.
        monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"memory", "pids"})
        limits, notes = s.enforced_limits(a)
        assert limits == {"memory": "8g", "pids": 4096} and "cpu" in notes[0] and "--cpus" in notes[0]
    else:
        monkeypatch.setattr(s, "delegated_controllers", lambda path=None: None)
        assert s.enforced_limits(a)[0] == {"memory": "8g", "cpus": "4", "pids": 4096}
        remote = s.parse_args(["codex", "--podman-url", "unix:///x.sock"])
        monkeypatch.setattr(s, "delegated_controllers", lambda path=None: set())
        assert s.enforced_limits(remote)[0] == {"memory": "8g", "cpus": "4", "pids": 4096}  # remote: not ours to check
        # No systemd user session: rootless Podman uses cgroupfs and cannot set limits at all.
        monkeypatch.setattr(s, "user_manager_running", lambda: False)
        limits, notes = s.enforced_limits(a)
        assert limits == {} and "linger" in notes[0]


def test_limits_prefix(scenario, monkeypatch):
    monkeypatch.setattr(s.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(s, "user_manager_running", lambda: True)
    monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"cpu", "memory", "pids"})
    a = s.parse_args(["codex", "--backend", "bwrap"])
    if scenario == "happy":
        monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
        monkeypatch.setattr(s, "user_manager_running", lambda: True)
        assert s.limits_prefix(a) == ["systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", "MemoryMax=8G",
                                      "-p", "MemorySwapMax=8G", "-p", "CPUQuota=400%", "-p", "TasksMax=4096", "--"]
    elif scenario == "sad":
        monkeypatch.setattr(s.shutil, "which", lambda name: None)
        assert s.limits_prefix(a) == []
    else:
        assert s.limits_prefix(s.parse_args(["codex", "--backend", "bwrap", "--memory", "none", "--cpus", "none",
                                             "--pids", "none"])) == []


def test_user_manager_running(scenario, monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(s, "Path", lambda value: seen.append(value) or (tmp_path / "private" if scenario == "happy"
                                                                       else tmp_path / "missing"))
    if scenario == "happy":
        (tmp_path / "private").write_text("")
        assert s.user_manager_running()
    elif scenario == "sad":
        assert not s.user_manager_running()
    else:
        s.user_manager_running()
        assert seen == [f"/run/user/{os.getuid()}/bus"]


def test_podman_run_carries_the_limits(monkeypatch, tmp_path):
    monkeypatch.setattr(s.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(s, "user_manager_running", lambda: True)
    monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"memory", "pids"})
    _, run = s.pod_commands(s.parse_args(["codex", "--workspace", str(tmp_path), "--memory", "2g"]), "p",
                            tmp_path / "session", tmp_path / "home")
    assert run[run.index("--memory") + 1] == "2g" and run[run.index("--pids-limit") + 1] == "4096"
    assert "--cpus" not in run  # cpu not delegated: left out, not failing the start


def test_user_bus_environment(scenario, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/tmp/elsewhere")
    env = s.user_bus_environment()
    if scenario == "happy":
        assert env["XDG_RUNTIME_DIR"] == f"/run/user/{os.getuid()}"
    elif scenario == "sad":
        assert env["DBUS_SESSION_BUS_ADDRESS"] == f"unix:path=/run/user/{os.getuid()}/bus"
    else:
        assert env["PATH"] == os.environ["PATH"] and os.environ["XDG_RUNTIME_DIR"] == "/tmp/elsewhere"


# --- approvals ------------------------------------------------------------------------------------


def wait_for(condition, seconds=5):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


def answer_file(directory, decision, scope="once", **extra):
    """Answer the first open question in DIRECTORY like sandbox-ai approvals does."""
    wait_for(lambda: list(directory.glob("*.json")))
    question = json.loads(sorted(directory.glob("*.json"))[0].read_text())
    (directory / f"{question['id']}.answer").write_text(json.dumps({"decision": decision, "scope": scope, **extra}))
    return question


def test_approval_broker_and_runtime_network(tmp_path):
    rules = []
    network = rt.RuntimeNetwork({"https": []}, tmp_path / "allow.json", rules.append)
    broker = rt.ApprovalBroker(tmp_path / "approvals", network, timeout=3, poll=0.02)
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("connect", {
        "destination": "192.0.2.7:8443", "address": "192.0.2.7", "port": 8443, "host": "api.example.org"})))
    thread.start()
    question = answer_file(tmp_path / "approvals", "allow", "run")
    thread.join(5)
    assert question["kind"] == "connect" and question["host"] == "api.example.org" and question["timeout"] == 3
    assert results[0]["decision"] == "allow" and results[0]["scope"] == "run"
    # Applied to the firewall and the proxy's allow-list before the answer; remembered for the run.
    assert "add element inet agent_sandbox run_tcp4 { 192.0.2.7 . 6 . 8443 }" in rules[-1]  # (the lists are in sets)
    assert json.loads((tmp_path / "allow.json").read_text())["tcp"] == [["192.0.2.7", 8443]]
    assert broker.ask("connect", {"destination": "192.0.2.7:8443", "address": "192.0.2.7", "port": 8443})["scope"] == "run"
    assert json.loads((tmp_path / "approvals" / f"{question['id']}.done").read_text())["decision"] == "allow"
    assert stat.S_IMODE((tmp_path / "approvals" / f"{question['id']}.json").stat().st_mode) == 0o600


def test_approval_broker_once_timeout_and_dns(tmp_path, monkeypatch):
    rules = []
    network = rt.RuntimeNetwork({}, None, rules.append)
    timers = []
    monkeypatch.setattr(network, "allow_once", lambda address, port, timer=None: (
        rt.RuntimeNetwork.allow_once(network, address, port, timer=lambda s, f: timers.append(f) or Mock())))
    broker = rt.ApprovalBroker(tmp_path / "a", network, timeout=1, poll=0.02)
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("connect", {
        "destination": "198.51.100.1:22", "address": "198.51.100.1", "port": 22})))
    thread.start()
    answer_file(tmp_path / "a", "allow", "once")
    thread.join(5)
    assert results[0]["decision"] == "allow" and "add element inet agent_sandbox run_tcp4 { 198.51.100.1 . 6 . 22 }" in rules[-1]
    timers[0]()  # the once-rule expires: its element is taken back, nothing is added
    assert "delete element inet agent_sandbox run_tcp4 { 198.51.100.1 . 6 . 22 }" in rules[-1]
    assert "add element" not in rules[-1]
    # Unanswered: this try refused after the timeout ("not answered yet": the question stays open), the next one
    # waits for the same question again.
    started = time.monotonic()
    denied = broker.ask("connect", {"destination": "203.0.113.9:443", "address": "203.0.113.9", "port": 443})
    assert denied["decision"] == "deny" and denied["reason"] == rt.NOT_ANSWERED and time.monotonic() - started < 4
    assert broker.ask("connect", {"destination": "203.0.113.9:443", "address": "203.0.113.9", "port": 443}) is denied or \
        broker.ask("connect", {"destination": "203.0.113.9:443", "address": "203.0.113.9", "port": 443})["decision"] == "deny"
    # A lookup is filed without waiting; its answer brings the addresses the host resolved.
    assert broker.ask("dns", {"name": "pypi.org"}, wait=False) is None
    files = [p for p in (tmp_path / "a").glob("*.json") if json.loads(p.read_text())["kind"] == "dns"]
    (tmp_path / "a" / f"{files[0].stem}.answer").write_text(json.dumps(
        {"decision": "allow", "scope": "run", "addresses": ["151.101.0.223", "not-an-address"]}))
    wait_for(lambda: (tmp_path / "a" / f"{files[0].stem}.done").exists())
    done = json.loads((tmp_path / "a" / f"{files[0].stem}.done").read_text())
    assert done["decision"] == "deny" and "could not be applied" in done["reason"]  # a bad address refuses all


def test_serve_asks(scenario, tmp_path):
    proxy_end, supervisor_end = socket.socketpair()
    if scenario == "edge":
        # Lines that are not questions are skipped; the channel keeps working.
        proxy_end.sendall(b"not json\n[1, 2]\n")
    asked = []

    class Broker:
        def ask(self, kind, details):
            asked.append((kind, details))
            return {"decision": "allow" if details.get("port") == 443 else "deny", "scope": "run", "reason": "answered"}
    threading.Thread(target=rt.serve_asks, args=(supervisor_end, Broker()), daemon=True).start()
    channel = rt.AskChannel(proxy_end, timeout=5)
    results = {}
    threads = [threading.Thread(target=lambda p=p: results.__setitem__(p, channel("connect", {"port": p})))
               for p in (443, 22)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert results[443]["decision"] == "allow" and results[22]["decision"] == "deny"
    assert sorted(d["port"] for _, d in asked) == [22, 443]
    if scenario == "sad":
        assert channel("other", {"port": 443})["decision"] == "deny"  # an unknown kind is never allowed
        assert len(asked) == 2  # and never reaches the broker
    proxy_end.close()


def test_load_approvals_module(scenario):
    module = s.load_approvals_module()
    if scenario == "happy":
        assert callable(module.answer) and callable(module.watch)
    elif scenario == "sad":
        assert module.ID.fullmatch("../x") is None
    else:
        assert module is not s.load_approvals_module()  # loaded fresh, like the other helpers


def test_asking(scenario):
    if scenario == "happy":
        assert s.asking(s.parse_args(["codex"]))
    elif scenario == "sad":
        assert not s.asking(s.parse_args(["codex", "--ask", "off"])) and not s.asking(s.parse_args(["codex", "-X"]))
    else:
        assert not s.asking(s.parse_args(["codex", "--probe"])) and not s.asking(s.parse_args(["codex", "--offline"]))


def test_asks_nobody(scenario):
    if scenario == "happy":  # --ask allow: the launcher answers every question itself
        assert s.asks_nobody(s.parse_args(["codex", "--ask", "allow"])) and s.asking(s.parse_args(["codex", "-Q", "allow"]))
    elif scenario == "sad":
        assert not s.asks_nobody(s.parse_args(["codex"])) and not s.asks_nobody(s.parse_args(["codex", "--ask", "off"]))
    else:  # nothing is asked without the proxy: nothing to answer either
        assert not s.asks_nobody(s.parse_args(["codex", "--ask", "allow", "--no-proxy"]))
        assert not s.asks_nobody(s.parse_args(["codex", "--ask", "allow", "--probe"]))


def test_tor_run(scenario):
    a = s.parse_args(["codex", "--vpn", "anon"])
    if scenario == "happy":
        a.vpn_profile = {"name": "anon", "type": "tor"}
        assert s.tor_run(a)
    elif scenario == "sad":
        a.vpn_profile = {"name": "corp", "type": "wireguard"}
        assert not s.tor_run(a) and not s.tor_run(s.parse_args(["codex"]))
    else:  # before vpn.validate read the profile: not known as Tor yet
        assert not s.tor_run(a)


def test_host_browser(scenario):
    if scenario == "happy":
        assert s.host_browser(s.parse_args(["codex"]))
    elif scenario == "sad":  # behind Tor your browser would open the agent's URL from your own address
        a = s.parse_args(["codex", "--vpn", "anon"])
        a.vpn_profile = {"name": "anon", "type": "tor"}
        assert s.asking(a) and not s.host_browser(a)
    else:
        assert not s.host_browser(s.parse_args(["codex", "--ask", "off"]))


def test_ask_allow_notes(scenario):
    a = s.parse_args(["codex", "--ask", "allow"])
    a.mode, a.mode_origin = "medium", "default"
    if scenario == "happy":
        assert s.ask_allow_notes(a) == [s.ASK_ALLOW_WARNING]
    elif scenario == "sad":
        plain = s.parse_args(["codex"])
        plain.mode = "medium"
        assert s.ask_allow_notes(plain) == []
        a.no_proxy = True
        assert "does nothing here" in s.ask_allow_notes(a)[0]
    else:  # a strict mode the human chose: its questions are answered too, said so
        a.mode, a.mode_origin = "paranoid", "--mode"
        notes = s.ask_allow_notes(a)
        assert len(notes) == 2 and "security mode paranoid (--mode) too" in notes[1] and "once only" in notes[1]


def test_answered_reason(scenario):
    if scenario == "happy":
        assert rt.answered_reason({"decision": "allow", "by": "ask-allow"}) == "allowed automatically (--ask allow)"
    elif scenario == "sad":
        assert rt.answered_reason({"decision": "allow", "by": "someone"}) == "answered"
    else:  # a refusal says why, escaped: the why names what the agent chose
        assert rt.answered_reason({"decision": "deny", "by": "ask-allow", "why": "a\nb"}) == \
            "refused automatically: --ask allow could not allow it (a%0Ab)"


def test_remembered_pins(scenario):
    a = s.parse_args(["codex"])
    a.policy = {}
    if scenario == "happy":
        assert s.remembered_pins(a, ["api.github.com"], lambda names: {"api.github.com": ["140.82.121.4"]}) == (
            {"api.github.com": ["140.82.121.4"]}, [])
    elif scenario == "sad":  # rebound into the LAN or this host: an approval never opens those
        pins, notes = s.remembered_pins(a, ["x.example"], lambda names: {"x.example": ["10.0.0.1", "127.0.0.1"]})
        assert pins == {} and "not public" in notes[0]
    else:  # one name that no longer resolves takes no other with it, and never stops the start
        def resolve(names):
            if "gone.example" in names:
                raise ValueError("Cannot resolve allowed host gone.example")
            return {name: ["140.82.121.4"] for name in names}
        pins, notes = s.remembered_pins(a, ["gone.example", "api.github.com"], resolve)
        assert pins == {"api.github.com": ["140.82.121.4"]} and "does not resolve now" in notes[0]


def test_held_back_approvals(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    work = tmp_path / "work"
    work.mkdir()
    approvals = s.load_approvals_module()
    a = s.parse_args(["codex", "--workspace", str(work)])
    a.max_approval_scope, a.mode = "run", "high"
    if scenario == "happy":  # approved always, a mode that approves for the run at most: said, never silently
        approvals.remember(str(work), host="kept.example")
        notes = s.held_back_approvals(a)
        assert len(notes) == 1 and "kept.example" in notes[0] and "security mode high" in notes[0]
    elif scenario == "sad":  # the administrator's policy is named as the reason
        approvals.remember(str(work), tcp="192.0.2.7:443")
        a.policy_approval_scope = a.max_approval_scope = "once"
        notes = s.held_back_approvals(a)
        assert "administrator's policy approves at most once" in notes[0] and "192.0.2.7:443" in notes[0]
    else:  # nothing approved always: nothing to say; what is blocked always is still applied
        approvals.remember(str(work), host="blocked.example", blocked=True)
        assert s.held_back_approvals(a) == []
        assert "blocked.example" in a.blocked_approvals["hosts"]


def test_through_vpn(scenario):
    if scenario == "happy":  # what the tunnel answered is the answer
        assert s.through_vpn({"a.example": ["140.82.121.4"]}, {})(["a.example"]) == {"a.example": ["140.82.121.4"]}
    elif scenario == "sad":  # a name the tunnel did not resolve is an Unresolved answer, the others with it
        lookup = s.through_vpn({"a.example": ["140.82.121.4"]}, {"b.example": {"error": "no_name", "text": "gone"}})
        with pytest.raises(s.Unresolved) as caught:
            lookup(["a.example", "b.example"])
        assert caught.value.found == {"a.example": ["140.82.121.4"]} and "b.example" in caught.value.failed
    else:  # a name the tunnel was never asked about is no answer either
        with pytest.raises(s.Unresolved):
            s.through_vpn({}, {})(["c.example"])


def test_apply_remembered_pins(scenario, capsys):
    a = s.parse_args(["codex", "--allow-host", "kept.example", "--allow-host", "dropped.example"])
    a.policy = {}
    if scenario == "happy":
        assert s.apply_remembered_pins(a, ["kept.example"], lambda names: {"kept.example": ["140.82.121.4"]}) == \
            {"kept.example": ["140.82.121.4"]}
        assert "kept.example" in a.allow_host and capsys.readouterr().err == ""
    elif scenario == "sad":
        assert s.apply_remembered_pins(a, ["dropped.example"], lambda names: {"dropped.example": ["192.168.0.2"]}) == {}
        assert a.allow_host == ["kept.example"] and "dropped.example (approved always)" in capsys.readouterr().err
    else:
        assert s.apply_remembered_pins(a, [], lambda names: 1 / 0) == {}  # nothing remembered: nothing resolved


def test_apply_remembered_approvals(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    work = tmp_path / "work"
    work.mkdir()
    approvals = s.load_approvals_module()
    a = s.parse_args(["codex", "--workspace", str(work)])
    if scenario == "happy":
        approvals.remember(work, host="pypi.org")
        approvals.remember(work, tcp="192.0.2.5:5432")
        notes = s.apply_remembered_approvals(a)
        assert a.allow_host == ["pypi.org"] and a.allow_tcp == ["192.0.2.5:5432"] and "approved" in notes[0]
        s.validate(a)
    elif scenario == "sad":
        assert s.apply_remembered_approvals(a) == [] and a.allow_host == []
    else:
        # Another project's approvals do not apply; damaged entries are ignored.
        approvals.remember(tmp_path / "other", host="pypi.org")
        (tmp_path / "config/sandbox-ai/approved.json").write_text(json.dumps(
            {str(work.resolve()): {"hosts": ["bad host;"], "tcp": ["x"]}, **json.loads(
                (tmp_path / "config/sandbox-ai/approved.json").read_text())}))
        assert s.apply_remembered_approvals(a) == [] and a.allow_host == []
