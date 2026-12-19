"""Copy as curl command / Python script / Ruby script (replay_export.py; the user, 2026-12-19): a logged request as a
ready-to-run command or script that sends it again exactly as it went over the wire - the method, the target, the
headers in their order and spelling with their duplicates, the body's bytes; a chunked body sent whole with its
Content-Length. The credentials the proxy put in stay stars, a comment names the header to fill in.

Golden tests per format, then each export RUN (curl, python3, ruby where installed - skipped with the reason where not)
against a local server that keeps the bytes it got. Compared byte for byte after one normalisation: the Host and
Content-Length lines are taken out of the order (curl places those two itself) and their values compared on their own,
and the spaces between a header's colon and its value are one (the export writes "Name: value"; curl an empty value as
"Name:"); the request line, every other header in its order and the body must be the same bytes."""
import base64
import importlib.util
from pathlib import Path
import shutil
import socketserver
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rx = load("sandbox_replay_export_t", "replay_export.py")
wv = load("sandbox_wire_view_rx", "wire_view.py")
logs = load("sandbox_logs_rx", "logs.py")

TRICKY = b"it's \"quoted\"\nline two\r\n\x00\x01\xff%s %% \\n $HOME `id` end"


def record(url, head, body=b"", framing=None, masked=None, event="http", **more):
    wire = {"head": head, "kept": len(body)}
    if framing:
        wire["framing"] = framing
    if masked:
        wire["masked"] = masked
    return {"event": event, "method": head.split(" ", 1)[0], "url": url, "status": 200,
            "request": {"wire": wire, "body": {"base64": base64.b64encode(body).decode(), "size": len(body)}
                        if body else None}, **more}


def chunked_record(url):
    """A POST that went chunked (framing as the proxy logs it), with duplicates, odd spelling, a masked credential, a
    non-ASCII target (UTF-8 bytes as the wire had them) and a body with quotes, a line break, NUL and 0xff."""
    head = ("POST /p\xc3\xa4th/x?q='a b'&r=\"1\" HTTP/1.1\r\nhost: {host}\r\nx-DUP: one\r\nX-Dup: two\r\n"
            "Transfer-Encoding: chunked\r\nAuthorization: Bearer ****************\r\nX-Empty: \r\n"
            "Accept-Encoding: identity")
    return record(url, head, TRICKY, framing=[[0, "10;ext=1\r\n"], [16, "\r\n%x\r\n" % (len(TRICKY) - 16)],
                                              [len(TRICKY), "\r\n0\r\n\r\n"]], masked=["Authorization"])


# -- golden: what each export says ------------------------------------------------------------------------------------

def test_request_of_turns_chunked_into_a_sized_body_and_keeps_the_order():
    request = rx.request_of(chunked_record("https://api.example.test/p%C3%A4th/x"))
    assert request["method"] == "POST" and request["target"] == "/p\xc3\xa4th/x?q='a b'&r=\"1\""
    assert request["headers"] == [("host", "{host}"), ("x-DUP", "one"), ("X-Dup", "two"),
                                  ("Content-Length", str(len(TRICKY))), ("Authorization", "Bearer ****************"),
                                  ("X-Empty", ""), ("Accept-Encoding", "identity")]
    assert request["body"] == TRICKY
    assert any("chunked" in note for note in request["notes"])
    assert any(note.startswith("Authorization:") and "fill in" in note for note in request["notes"])


def test_curl_golden():
    text = rx.export(chunked_record("https://api.example.test/p%C3%A4th/x"), "curl")
    lines = text.splitlines()
    assert lines[0].startswith("# Sends the request again straight to https://api.example.test:443 - not through")
    assert "# Authorization: the credential sandbox-ai put in is stars here - fill in its value" in lines
    command = lines[-1]
    assert len([line for line in lines if not line.startswith("#")]) == 1  # one command line
    assert command.startswith("printf '")
    assert "\\000\\001\\377%%s %%%% \\\\n $HOME `id` end' | curl --http1.1 " in command
    assert "'\\''" in command  # the single quote of it's
    for word in ("--header 'x-DUP: one' --header 'X-Dup: two'", "--header 'Content-Length: %d'" % len(TRICKY),
                 "--header 'X-Empty;'", "--header 'User-Agent:'", "--header 'Accept:'", "--header 'Content-Type:'",
                 "--request 'POST'", "--data-binary @-"):
        assert word in command
    assert "Transfer-Encoding" not in command and "--compressed" not in command and "--insecure" not in command
    # (the target exactly - valid UTF-8 in single quotes -, the URL only where to connect)
    assert "--request-target '/p\u00e4th/x?q='\\''a b'\\''&r=\"1\"' 'https://api.example.test/'" in command


def test_curl_compressed_only_when_asked_and_head_and_insecure():
    gz = record("https://h.example.test/", "GET / HTTP/1.1\r\nHost: h.example.test\r\nAccept-Encoding: gzip, br")
    assert "--compressed" in rx.export(gz, "curl")
    head = record("http://h.example.test:8080/a", "HEAD /a HTTP/1.1\r\nHost: h.example.test:8080",
                  upstream_certificate={"verified": False})
    text = rx.export(head, "curl")
    assert "--head" in text and "--request " not in text
    assert "--request-target '/a' 'http://h.example.test:8080/'" in text
    assert "--insecure" in text
    raw = record("https://h.example.test/", "GET /\xff HTTP/1.1\r\nHost: h.example.test")  # (no UTF-8: $'..')
    assert "--request-target $'/\\xff'" in rx.export(raw, "curl")


def test_python_golden():
    text = rx.export(chunked_record("https://api.example.test/p%C3%A4th/x"), "python")
    assert text.startswith("#!/usr/bin/env python3\n# Sends the request again straight to")
    assert "class Exact(http.client.HTTPSConnection):" in text
    assert "connection = Exact('api.example.test', 443, context=ssl.create_default_context())" in text
    target = "/p\u00c3\u00a4th/x?q='a b'&r=\"1\""  # (the UTF-8 bytes as latin-1 text: encoded back as they were)
    assert f"connection.putrequest('POST', {target!r}, skip_host=True, skip_accept_encoding=True)" in text
    order = [line for line in text.splitlines() if line.startswith("connection.putheader(")]
    assert order[:3] == ["connection.putheader(b'host', b'{host}')", "connection.putheader(b'x-DUP', b'one')",
                         "connection.putheader(b'X-Dup', b'two')"]
    assert f"connection.endheaders({TRICKY!r})" in text
    compile(text, "export.py", "exec")


def test_ruby_golden():
    text = rx.export(chunked_record("https://api.example.test/p%C3%A4th/x"), "ruby")
    assert text.startswith("#!/usr/bin/env ruby\n# Sends the request again straight to")
    assert "socket = TCPSocket.new(\"api.example.test\".b, 443)" in text
    assert "OpenSSL::SSL::VERIFY_PEER" in text and "Authorization: Bearer ****************" in text
    assert "x-DUP: one\\r\\nX-Dup: two\\r\\n" in text and "Transfer-Encoding" not in text
    assert "\\x00\\x01\\xff%s %% \\\\n $HOME `id` end\".b)" in text and "\\\"quoted\\\"" in text


def test_secrets_stay_masked_and_redacted_headers_are_named():
    entry = record("https://h.example.test/", "GET / HTTP/1.1\r\nHost: h.example.test\r\nCookie: [redacted]\r\n"
                   "X-Api-Key: ********", masked=["X-Api-Key"])
    for kind in rx.KINDS:
        text = rx.export(entry, kind)
        assert "X-Api-Key: the credential sandbox-ai put in is stars here - fill in its value" in text
        assert "Cookie: [redacted] (the setting redact_activity) - fill in its value" in text


def test_old_record_is_rebuilt_and_refused_one_says_so():
    old = {"event": "denied", "method": "PUT", "url": "https://h.example.test/x?y=1",
           "request": {"headers": [["Host", "h.example.test"], ["X-A", "1"]],
                       "body": {"text": "hi", "size": 2}}}
    request = rx.request_of(old)
    assert request["target"] == "/x?y=1" and request["body"] == b"hi"
    assert ("Content-Length", "2") in request["headers"]
    assert any("rebuilt" in note for note in request["notes"]) and any("refused" in note for note in request["notes"])
    with pytest.raises(ValueError):
        rx.export({"event": "raw", "url": None}, "curl")
    with pytest.raises(ValueError):
        rx.export(old, "perl")


def test_cut_body_is_sent_as_kept_with_its_length():
    entry = record("https://h.example.test/u", "POST /u HTTP/1.1\r\nHost: h.example.test\r\nContent-Length: 9000",
                   b"x" * 100)
    entry["request"]["body"].update(truncated=True, size=9000)
    request = rx.request_of(entry)
    assert ("Content-Length", "100") in request["headers"]
    assert any("cut the body at 100 of 9000" in note for note in request["notes"])


# -- run them: the bytes that arrive ----------------------------------------------------------------------------------

class Keeper(socketserver.BaseRequestHandler):
    got = []

    def handle(self):
        data = b""
        self.request.settimeout(10)
        while b"\r\n\r\n" not in data:
            piece = self.request.recv(65536)
            if not piece:
                return
            data += piece
        head, _, rest = data.partition(b"\r\n\r\n")
        length = next((int(line.split(b":", 1)[1]) for line in head.split(b"\r\n")[1:]
                       if line.lower().startswith(b"content-length:")), 0)
        while len(rest) < length:
            piece = self.request.recv(65536)
            if not piece:
                break
            rest += piece
        Keeper.got.append(head + b"\r\n\r\n" + rest)
        self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nX-Back: yes\r\nConnection: close\r\n\r\nok")


@pytest.fixture
def keeper():
    Keeper.got = []
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Keeper)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def normalised(data):
    """(request line, other header lines in order, {host, content-length}, body) of the bytes of a request."""
    head, _, body = data.partition(b"\r\n\r\n")
    lines = head.split(b"\r\n")
    special = {}
    rest = []
    for line in lines[1:]:
        name = line.split(b":", 1)[0].strip().lower()
        if name in (b"host", b"content-length"):
            special[name.decode()] = line.split(b":", 1)[1].strip()
        else:
            name, _, value = line.partition(b":")
            rest.append(name + b": " + value.strip(b" \t"))  # (the spaces around a value: not kept by the log)
    return lines[0], rest, special, body


def expected(entry):
    """The bytes the export must send: the logged wire with its chunked body sent whole and sized."""
    request = rx.request_of(entry)
    head = f"{request['method']} {request['target']} HTTP/1.1\r\n" + "".join(
        f"{name}: {value}\r\n" for name, value in request["headers"]) + "\r\n"
    return head.encode("latin-1") + request["body"]


RUNNERS = {"curl": (["bash"], "curl"), "python": ([sys.executable], None), "ruby": (["ruby"], "ruby")}


@pytest.mark.parametrize("kind", rx.KINDS)
def test_the_export_sends_the_same_bytes(kind, keeper, tmp_path):
    command, needs = RUNNERS[kind]
    if needs and not shutil.which(needs):
        pytest.skip(f"{needs} is not installed here: the {kind} export is checked by its golden test only")
    if kind == "curl" and not shutil.which("bash"):
        pytest.skip("needs bash")
    url = f"http://127.0.0.1:{keeper}/p%C3%A4th/x"
    entry = chunked_record(url)
    entry["request"]["wire"]["head"] = entry["request"]["wire"]["head"].replace("{host}", f"127.0.0.1:{keeper}")
    script = tmp_path / f"export.{kind}"
    script.write_text(rx.export(entry, kind), encoding="utf-8")
    run = subprocess.run([*command, str(script)], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr.decode(errors="replace")
    assert b"200 OK" in run.stdout and run.stdout.endswith(b"ok")
    assert len(Keeper.got) == 1
    got, want = normalised(Keeper.got[0]), normalised(expected(entry))
    assert got[0] == b"POST /p\xc3\xa4th/x?q='a b'&r=\"1\" HTTP/1.1"  # (a space and UTF-8 in the target: as they were)
    assert got == want, (got, want)


def test_a_head_without_body_runs_too(keeper, tmp_path):
    entry = record(f"http://127.0.0.1:{keeper}/a", f"GET /a?x=1 HTTP/1.1\r\nHost: 127.0.0.1:{keeper}\r\n"
                   "User-Agent: agent/1\r\nAccept: */*\r\nX-Two: a\r\nX-Two: b")
    for kind in ("curl", "python"):
        if kind == "curl" and not shutil.which("curl"):
            continue
        Keeper.got = []
        script = tmp_path / f"get.{kind}"
        script.write_text(rx.export(entry, kind), encoding="utf-8")
        run = subprocess.run([*RUNNERS[kind][0], str(script)], capture_output=True, timeout=60)
        assert run.returncode == 0, run.stderr.decode(errors="replace")
        assert normalised(Keeper.got[0]) == normalised(expected(entry)), kind


# -- the CLI ----------------------------------------------------------------------------------------------------------

def test_cli_as_curl_prints_the_export(tmp_path, capsys):
    import json
    directory = tmp_path / "logs"
    directory.mkdir()
    entry = {**chunked_record("https://api.example.test/p%C3%A4th/x"), "time": "2026-12-19T10:00:00", "connection": 7}
    other = {**record("https://other.example.test/", "GET / HTTP/1.1\r\nHost: other.example.test"),
             "time": "2026-12-19T10:00:01", "connection": 8}
    log = directory / "connections-20261219-100000-run.jsonl"
    log.write_text(json.dumps(entry) + "\n" + json.dumps(other) + "\n")
    assert logs.cli([str(directory), "--connections", "--as", "curl", "--host", "api.example.test"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# --- request 7.1: POST https://api.example.test/")
    assert "curl --http1.1" in out and "other.example.test" not in out
    assert logs.cli([str(directory), "--connections", "--as", "python"]) == 0  # (the newest)
    out = capsys.readouterr().out
    assert "connection.putrequest('GET', '/'" in out and "api.example.test" not in out
    assert logs.cli([str(directory), "--connections", "--as", "ruby", "--id", "7.1"]) == 0
    assert "socket.write(\"POST /p\\xc3\\xa4th" in capsys.readouterr().out
    assert logs.cli([str(directory), "--connections", "--as", "curl", "--id", "9.1"]) == 1  # (no such request)
    assert logs.cli([str(directory), "--connections"]) == 0
    assert "[7.1]" in capsys.readouterr().out  # (the id the wire view names)
    for wrong in (["--connections", "--as", "curl", "--id", "x"], ["--as", "curl"],
                  ["--connections", "--as", "curl", "--wire"], ["--connections", "--as", "perl"]):
        with pytest.raises(SystemExit):
            logs.cli([str(directory), *wrong])


def test_a_shell_word_with_c1_or_bidi_characters_is_escaped_and_comments_are_one_line():
    """curl's words: a C1 control (U+009B, the 8-bit CSI) or a bidi override is no printable text - $'...' with the
    bytes escaped, never raw on the terminal; the host in a comment cannot start a line (review 2026-12-19)."""
    assert rx.shell_quote("x\u009b2J".encode("utf-8")) == "$'x\\xc2\\x9b2J'"
    assert rx.shell_quote("a\u202eb".encode("utf-8")) == "$'a\\xe2\\x80\\xaeb'"
    assert rx.shell_quote(b"plain text") == "'plain text'"
    assert rx.one_line("h\nimport os\u202e") == "h\\x0aimport os\\u202e"
