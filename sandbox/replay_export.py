#!/usr/bin/env python3
"""A logged request as a command or script that sends it again: curl, Python (http.client) or Ruby - the Connections
page's "Copy as curl command / Python script / Ruby script", the web interface's copy buttons and
`sandbox-ai logs --connections --as curl|python|ruby`.

What is sent is the request as it went over the wire (wire_view.py): the method, the request target exactly, the
headers in their order and spelling with their duplicates, the body bytes. A body that went chunked is sent whole with
its length (Transfer-Encoding: chunked becomes Content-Length), and a body the log cut is sent as far as it was kept,
its Content-Length made to fit - both said in a comment. Each header goes as "Name: value" (more spaces around a value
mean nothing to HTTP: left out). The request goes straight to the target (the URL the proxy verified), not through
sandbox-ai's proxy: no rules, no log, no masking - the first comment says so.

The credentials the proxy put in itself are stars of the same length in the wire record, and so in the export - a
comment names each header to fill in; what redact_activity masked is "[redacted]" there, named too. A real secret is
never in an export the log did not show.

  curl     one command line; every byte of the body survives (printf with octal escapes into --data-binary @-); the
           request target exactly (--request-target); --http1.1; curl's own headers (User-Agent, Accept, Content-Type
           of --data, Expect) switched off where the request had none; --compressed only where the request asked for
           gzip, deflate or br; --insecure only where the proxy did not verify the server either. curl places Host
           and Content-Length itself: their values are the request's, their place in the order may differ
  python   the standard library's http.client: putrequest and putheader keep the order, the spelling, the
           duplicates; the request line's bytes as they were (latin-1); prints the status line, the headers, the body
  ruby     the standard library: the request's bytes written to the (TLS) socket as they were - Net::HTTP would
           capitalize the header names and join duplicates -, the answer read with Net::HTTPResponse; prints it
  hex      the request's bytes as a hex dump (offset, hex, ASCII), where the record says them byte for byte

A connection that was no HTTP (databases, mail, raw TCP: its record's "capture", capture_view.py) goes as a Python
script (socket; TLS where the proxy opened it) that sends the client's bytes again turn after turn, or as a hex dump of
both directions; curl and Ruby are for HTTP only.

A UDP flow the run's UDP relay carried (--allow-udp: "event" "udp", datagram_view.py) goes as a Python script
(socket) that sends the client's datagrams to the target again, in order, and prints the answers; curl and Ruby are
for HTTP only.

  export(record, kind) -> text (ValueError: the record holds no request to send)
"""
import importlib.util
from pathlib import Path
import re

KINDS = ("curl", "python", "ruby")  # the commands and scripts that send a request again
EXPORTS = (*KINDS, "hex")           # and what else export() makes: a hex dump
_wire, _capture, _datagrams = [], [], []
CURL_OWN = ("user-agent", "accept", "content-type", "expect")  # what curl adds unless told not to


def wire_view():
    if not _wire:
        spec = importlib.util.spec_from_file_location("sandbox_replay_wire_view",
                                                      Path(__file__).resolve().with_name("wire_view.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _wire.append(module)
    return _wire[0]


def capture_view():
    """capture_view.py beside this file (a connection that was no HTTP: its exports), loaded once."""
    if not _capture:
        spec = importlib.util.spec_from_file_location("sandbox_replay_capture_view",
                                                      Path(__file__).resolve().with_name("capture_view.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _capture.append(module)
    return _capture[0]


def datagram_view():
    """datagram_view.py beside this file (a UDP flow: its export), loaded once."""
    if not _datagrams:
        spec = importlib.util.spec_from_file_location("sandbox_replay_datagram_view",
                                                      Path(__file__).resolve().with_name("datagram_view.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _datagrams.append(module)
    return _datagrams[0]


def request_of(record):
    """{"scheme", "host", "port", "method", "target", "version", "headers": [(name, value)] (latin-1 text), "body":
    bytes, "notes": [comment lines], "insecure"} of RECORD's request as the export sends it."""
    views = wire_view()
    if not isinstance(record, dict):
        raise ValueError("no request in this record")
    part = record.get("request") if isinstance(record.get("request"), dict) else {}
    wire = part.get("wire") if isinstance(part.get("wire"), dict) else None
    wire = wire if wire is not None and isinstance(wire.get("head"), str) else None
    lines = wire["head"].split("\r\n") if wire else views.rebuilt_head(record, "request")
    url = record.get("url")
    found = re.match(r"^(https?)://(\[[^\]]+\]|[^/:?#]+)(?::(\d+))?", url or "", re.I)
    if not lines or not found:
        raise ValueError("no request in this record (a connection that was not HTTP, or a record without its URL)")
    method, _, rest = lines[0].partition(" ")
    target, _, version = rest.rpartition(" ")
    scheme = found.group(1).lower()
    host, port = found.group(2), int(found.group(3) or (443 if scheme == "https" else 80))
    notes = []
    if wire is None:
        notes.append("rebuilt from the parsed record (a sandbox-ai before 0.2.84, or a request the proxy refused): "
                     "header order and spelling as parsed")
    if record.get("event") not in (None, "http"):
        notes.append("the proxy refused this request: it never reached the target")
    headers = []
    for line in lines[1:]:
        name, sep, value = line.partition(":")
        if sep:
            headers.append((name, value.strip(" \t")))
    body_record = part.get("body") if isinstance(part.get("body"), dict) else None
    shown = body_record or {}
    body = views.body_bytes(body_record) if body_record is not None else b""
    if body is None:
        body = b""
        notes.append("the log kept none of the body: it is left out")
    chunked = any(name.lower() == "transfer-encoding" and "chunked" in value.lower() for name, value in headers)
    if shown.get("truncated"):
        notes.append(f"the log cut the body at {len(body)} of {body_record.get('size')} bytes: only those are sent")
    decoded = [value for name, value in headers if name.lower() == "content-encoding"
               and value.strip().lower() in views.DECODINGS]
    if decoded and body and not shown.get("encoding"):
        headers = [(name, value) for name, value in headers if name.lower() != "content-encoding"]
        notes.append(f"the body went {decoded[-1]}-encoded; the log keeps it decoded: sent decoded, without "
                     "Content-Encoding")
    if chunked or decoded or shown.get("truncated") or body or \
            any(name.lower() == "content-length" for name, _ in headers):
        if chunked:
            notes.append("the body went chunked: sent whole, with its Content-Length")
        fixed, placed = [], False
        for name, value in headers:
            if name.lower() == "transfer-encoding" and value.lower().strip() == "chunked":
                if not placed:
                    fixed.append(("Content-Length", str(len(body))))
                    placed = True
                continue
            if name.lower() == "content-length":
                if not placed:
                    fixed.append((name, str(len(body))))
                    placed = True
                continue
            fixed.append((name, value))
        if not placed and body:
            fixed.append(("Content-Length", str(len(body))))
        headers = fixed
    if shown.get("lossy"):
        notes.append("the log kept the body as text with a few bytes that are no UTF-8: those are sent replaced")
    kept = (wire or {}).get("kept")
    if wire and isinstance(kept, int) and not shown.get("truncated") and not decoded \
            and not (wire.get("framing") or chunked) and len(body) != kept:
        notes.append("redact_activity masked something in the body: sent as logged")
    masked = [name for name in (wire or {}).get("masked") or [] if isinstance(name, str)]
    for name in masked:
        notes.append(f"{name}: the credential sandbox-ai put in is stars here - fill in its value")
    for name, value in headers:
        if "[redacted]" in value:
            notes.append(f"{name}: [redacted] (the setting redact_activity) - fill in its value")
    return {"scheme": scheme, "host": host.strip("[]"), "port": port, "method": method, "target": target or "/",
            "version": version or "HTTP/1.1", "headers": headers, "body": body, "notes": notes,
            "insecure": isinstance(record.get("upstream_certificate"), dict)
            and record["upstream_certificate"].get("verified") is False}


def header_present(request, name):
    return any(key.lower() == name for key, _ in request["headers"])


def comments(request, mark):
    lines = [f"{mark} Sends the request again straight to {request['scheme']}://{one_line(request['host'])}:"
             f"{request['port']} - not through sandbox-ai's proxy (no rules, no log, nothing masked)"]
    lines += [f"{mark} {one_line(note)}" for note in request["notes"]]
    if request["version"] != "HTTP/1.1":
        lines.append(f"{mark} it went as {request['version']}; this sends HTTP/1.1")
    return lines


def one_line(value):
    """VALUE for a comment of an export: what is not printable (a line break, a control or bidi character) escaped -
    a host name is the agent's choice, and a line break in it would be a line of code."""
    text = str(value)
    return text if text.isprintable() else "".join(
        c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}" for c in text)


def shell_quote(text):
    """TEXT (latin-1 text standing for wire bytes, or bytes) as one shell word of exactly those bytes: in single quotes
    when they are printable UTF-8, else $'...' with \\xNN escapes."""
    data = text if isinstance(text, bytes) else text.encode("latin-1", "replace")
    try:
        plain = data.decode("utf-8")
    except UnicodeDecodeError:
        plain = None
    if plain is not None and plain.isprintable():  # (no control, C1 or bidi character raw on the terminal)
        return "'" + plain.replace("'", "'\\''") + "'"
    return "$'" + "".join(chr(byte) if 0x20 <= byte < 0x7f and chr(byte) not in "\\'" else f"\\x{byte:02x}"
                          for byte in data) + "'"


def printf_format(data):
    """DATA (bytes) as a printf format in single quotes: every byte survives (octal escapes for what is not printable,
    % and \\ doubled)."""
    out = []
    for byte in data:
        if byte == 0x25:
            out.append("%%")
        elif byte == 0x5c:
            out.append("\\\\")
        elif byte == 0x27:
            out.append("'\\''")
        elif byte == 0x0a:
            out.append("\\n")  # (the command stays one line)
        elif 0x20 <= byte < 0x7f:
            out.append(chr(byte))
        else:
            out.append(f"\\{byte:03o}")
    return "'" + "".join(out) + "'"


def url_of(request):
    """The server's URL for curl to connect to (the request target goes as it was: --request-target)."""
    host = f"[{request['host']}]" if ":" in request["host"] else request["host"]
    default = 443 if request["scheme"] == "https" else 80
    authority = host if request["port"] == default else f"{host}:{request['port']}"
    return f"{request['scheme']}://{authority}/"


def curl(request):
    words = ["curl", "--http1.1", "--include", "--silent", "--show-error"]
    if request["insecure"]:
        words.append("--insecure")  # (the proxy did not verify this server's certificate either)
    method = request["method"]
    if method == "HEAD":
        words.append("--head")
    elif method != "GET" or request["body"]:
        words += ["--request", shell_quote(method)]
    encodings = " ".join(value.lower() for name, value in request["headers"] if name.lower() == "accept-encoding")
    if any(word in encodings for word in ("gzip", "deflate", "br")):
        words.append("--compressed")
    for name, value in request["headers"]:
        words += ["--header", shell_quote(f"{name};" if value == "" else f"{name}: {value}")]
    for name in CURL_OWN:
        if not header_present(request, name):
            words += ["--header", shell_quote(f"{name.title()}:")]
    words += ["--request-target", shell_quote(request["target"]), shell_quote(url_of(request))]
    command = " ".join(words)
    if request["body"]:
        command = f"printf {printf_format(request['body'])} | {command} --data-binary @-"
    return "\n".join(comments(request, "#") + [command]) + "\n"


def python(request):
    connection = "HTTPSConnection" if request["scheme"] == "https" else "HTTPConnection"
    lines = ["#!/usr/bin/env python3", *comments(request, "#"),
             "import http.client", "import ssl", "import sys", "",
             "",
             f"class Exact(http.client.{connection}):",
             "    # (the request line's bytes as they went: http.client refuses a space or a byte above 127 there)",
             "    def _encode_request(self, request):",
             "        return request.encode(\"latin-1\")",
             "",
             "    def _validate_path(self, url):",
             "        pass",
             "",
             ""]
    context, why = "", ""
    if request["scheme"] == "https":
        context = ", context=ssl._create_unverified_context()" if request["insecure"] else \
            ", context=ssl.create_default_context()"
        why = "  # (the proxy did not verify it either)" if request["insecure"] else ""
    lines += [f"connection = Exact({request['host']!r}, {request['port']}{context}){why}",
              f"connection.putrequest({request['method']!r}, {request['target']!r}, skip_host=True, "
              "skip_accept_encoding=True)"]
    for name, value in request["headers"]:
        lines.append(f"connection.putheader({name.encode('latin-1')!r}, {value.encode('latin-1')!r})")
    lines += [f"connection.endheaders({request['body']!r})" if request["body"] else "connection.endheaders()",
              "answer = connection.getresponse()",
              "print(f\"HTTP/{answer.version / 10:.1f} {answer.status} {answer.reason}\")",
              "for name, value in answer.getheaders():",
              "    print(f\"{name}: {value}\")",
              "print()",
              "sys.stdout.flush()",
              "sys.stdout.buffer.write(answer.read())"]
    return "\n".join(lines) + "\n"


def ruby_bytes(data):
    """DATA (bytes) as a Ruby double-quoted string literal of exactly those bytes (.b: binary)."""
    out = []
    for byte in data:
        char = chr(byte)
        if char in "\"\\#":
            out.append("\\" + char)
        elif byte == 0x0a:
            out.append("\\n")
        elif byte == 0x0d:
            out.append("\\r")
        elif 0x20 <= byte < 0x7f:
            out.append(char)
        else:
            out.append(f"\\x{byte:02x}")
    return '"' + "".join(out) + '".b'


def ruby(request):
    head = f"{request['method']} {request['target']} {request['version']}\r\n" + "".join(
        f"{name}: {value}\r\n" for name, value in request["headers"]) + "\r\n"
    data = head.encode("latin-1") + request["body"]
    tls = request["scheme"] == "https"
    lines = ["#!/usr/bin/env ruby", *comments(request, "#"),
             "# (Net::HTTP would capitalize the header names and join duplicates: the bytes go as they were)",
             'require "socket"', 'require "openssl"', 'require "net/http"', "",
             f"socket = TCPSocket.new({ruby_bytes(request['host'].encode())}, {request['port']})"]
    if tls:
        verify = "OpenSSL::SSL::VERIFY_NONE" if request["insecure"] else "OpenSSL::SSL::VERIFY_PEER"
        lines += ["context = OpenSSL::SSL::SSLContext.new",
                  f"context.set_params(verify_mode: {verify})",
                  "socket = OpenSSL::SSL::SSLSocket.new(socket, context)",
                  f"socket.hostname = {ruby_bytes(request['host'].encode())}",
                  "socket.sync_close = true", "socket.connect"]
    lines += [f"socket.write({ruby_bytes(data)})",
              "io = Net::BufferedIO.new(socket)",
              "answer = Net::HTTPResponse.read_new(io)",
              f"answer.reading_body(io, {'false' if request['method'] == 'HEAD' else 'true'}) {{}}",
              'puts "HTTP/#{answer.http_version} #{answer.code} #{answer.message}"',
              "answer.each_header { |name, value| puts \"#{name}: #{value}\" }",
              "puts", "$stdout.write(answer.body.to_s)", "socket.close"]
    return "\n".join(lines) + "\n"


def export(record, kind):
    """RECORD's request as KIND (curl, python, ruby, hex) - see the module's text. A connection that was no HTTP (its
    record has a "capture": capture_view.py, its turns attached as "_capture"): python and hex only; a UDP flow
    (datagram_view.py) too."""
    if kind not in EXPORTS:
        raise ValueError(f"the export is one of {', '.join(EXPORTS)}")
    if isinstance(record, dict) and record.get("event") == "udp":
        if kind == "python":
            return datagram_view().python_script(record)
        if kind == "hex":
            return datagram_view().hex_text(record)
        raise ValueError("this was a UDP flow: copy it as a Python script or a hex dump")
    views = capture_view()
    if views.capture_of(record) is not None:
        if kind == "python":
            return views.python_script(record)
        if kind == "hex":
            return views.hex_text(record)
        raise ValueError(f"this connection was no HTTP ({record.get('protocol') or 'tcp'}): copy it as a Python script "
                         "or a hex dump")
    if kind == "hex":
        data = wire_view().wire_bytes(record, "request")
        if data is None:
            raise ValueError("this request cannot be said byte for byte (cut, decoded or rebuilt): no hex dump")
        return f"# sandbox-ai: {record.get('method', '')} {record.get('url', '')} as it went over the wire\n" + \
            views.hex_dump(data) + "\n"
    request = request_of(record)
    return {"curl": curl, "python": python, "ruby": ruby}[kind](request)
