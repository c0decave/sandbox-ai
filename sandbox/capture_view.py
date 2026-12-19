#!/usr/bin/env python3
"""A connection that was no HTTP as it went over the wire: the bytes the proxy captured of it (runtime's part
runtime_16_tcp_capture.py writes them), read from the run's capture file beside its connection log - for the
Connections page of the app, the web interface's Requests and answers and `sandbox-ai logs --connections`.

A record of such a connection ("tcp", "tls" with something else than HTTP inside, "raw") holds "protocol" (postgres,
mysql, mssql, redis, mongodb, ldap, smb, ftp, smtp, pop3, imap, ssh, tls, http, tcp) and "capture": {"file", "offset",
"length", "turns", "out", "in", "limit", "cut", "masked", "redacted"} - where its block is in the file
capture-TIME-RUN.bin. A block is CAPTURE_MAGIC, the connection (uint32), the number of turns (uint32), then each turn:
its direction (">" the client's, "<" the server's), the milliseconds since the connection began (uint32), its length
(uint32) and its bytes; all big endian.

  turns(record, directory)       [(way "out"|"in", ms, bytes)] read from the capture file in DIRECTORY (ValueError: why
                                 not: none kept, lost, the file gone or not this connection's)
  attach(record, directory)      RECORD with "_capture" (its turns) or "_capture_error" - a new dict; RECORD itself
                                 when it captured nothing
  conversation(turns)            the bytes as they went, turn after turn ("All": the default view): a line that says
                                 who sent how many bytes when, then the bytes - text as it is, anything else as a hex
                                 dump (offset, hex, ASCII)
  parsed(protocol, turns)        [line]: a light reading of the protocol ("Parsed": the queries of postgres, mysql and
                                 mssql, the commands of redis, the lines of the mail and FTP protocols ...)
  hex_text(record) / python_script(record)   the exports: a hex dump of both directions, a Python script that sends the
                                 client's bytes again (straight to the target: socket, or TLS where the proxy opened it)
  notes(record)                  [{"kind", "text", ...}]: capture-cut (way, why, limit), capture-masked (count),
                                 capture-redacted, capture-lost (why), capture-unreadable (why), capture-port
                                 (protocol: the label is the port's guess)

What sandbox-ai put in itself (an --llm key, a Git login) is stars of the same length in the captured bytes, whatever
redact_activity says ("masked" counts them) - as it is, base64, URL-encoded, UTF-16LE. The texts are as sent: a reader
for a terminal escapes their control and bidi characters (logs.terminal_text), the app and the web show them as plain
text. Pure functions on JSON values and bytes, besides the file read of turns().
"""
import base64
from pathlib import Path
import re
import struct

CAPTURE_MAGIC = b"SAICAP1\n"
HEAD = struct.Struct(">II")
TURN = struct.Struct(">cII")
FILE_NAME = re.compile(r"capture-[A-Za-z0-9._-]{1,200}\.bin")
BLOCK_MOST = (130 << 20)  # bytes of one block read at most (64 MiB each way, the setting's top, and the turn heads)
PREVIEW_BYTES = 16384     # bytes of one turn the conversation shows (beyond: "...")
WAYS = {b">": "out", b"<": "in"}
TEXT_CONTROLS = 8  # control characters (besides CR, LF, tab) a turn may hold and still be shown as text


def capture_of(record):
    found = record.get("capture") if isinstance(record, dict) else None
    return found if isinstance(found, dict) else None


def read_block(path, offset, length, connection=None):
    """[(way, ms, bytes)] of the block at OFFSET (LENGTH bytes) of the capture file PATH; ValueError when it is none
    (or not CONNECTION's)."""
    if not (isinstance(offset, int) and isinstance(length, int)) or isinstance(offset, bool) or \
            isinstance(length, bool) or offset < 0 or not len(CAPTURE_MAGIC) + HEAD.size <= length <= BLOCK_MOST:
        raise ValueError("the record says no valid place in the capture file")
    try:
        with open(path, "rb") as stream:
            stream.seek(offset)
            data = stream.read(length)
    except OSError as exc:
        raise ValueError(f"the capture file cannot be read ({exc.strerror or exc})") from None
    if len(data) != length or not data.startswith(CAPTURE_MAGIC):
        raise ValueError("the capture file does not hold this connection's bytes there (cut, or another file)")
    number, count = HEAD.unpack_from(data, len(CAPTURE_MAGIC))
    if connection is not None and isinstance(connection, int) and number != connection & 0xffffffff:
        raise ValueError("the capture file holds another connection's bytes there")
    found, at = [], len(CAPTURE_MAGIC) + HEAD.size
    for _ in range(count):
        if at + TURN.size > len(data):
            raise ValueError("the capture block ends early")
        way, ms, size = TURN.unpack_from(data, at)
        at += TURN.size
        if way not in WAYS or at + size > len(data):
            raise ValueError("the capture block is damaged")
        found.append((WAYS[way], ms, data[at:at + size]))
        at += size
    return found


def turns(record, directory):
    """The captured turns of RECORD from its capture file in DIRECTORY (see read_block); ValueError: why there are none."""
    capture = capture_of(record)
    if capture is None:
        raise ValueError("nothing of this connection was captured")
    if capture.get("lost"):
        raise ValueError(f"the bytes were not kept: {capture['lost']}")
    name = capture.get("file")
    if not isinstance(name, str) or not FILE_NAME.fullmatch(name):
        raise ValueError("the record names no capture file")
    return read_block(Path(directory) / name, capture.get("offset"), capture.get("length"), record.get("connection"))


def attach(record, directory):
    """RECORD with its turns as "_capture" (or why not as "_capture_error"); RECORD itself when it has no capture or
    has them already."""
    if capture_of(record) is None or "_capture" in record or "_capture_error" in record:
        return record
    try:
        return {**record, "_capture": turns(record, directory)}
    except ValueError as exc:
        return {**record, "_capture_error": str(exc)}


def hex_dump(data, width=16, start=0):
    lines = []
    for at in range(0, len(data), width):
        chunk = data[at:at + width]
        hexes = " ".join(f"{byte:02x}" for byte in chunk).ljust(width * 3 - 1)
        lines.append(f"{start + at:08x}  {hexes}  {''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)}")
    return "\n".join(lines)


def as_text(data):
    """DATA as text (UTF-8, else latin-1) when it reads as text, else None."""
    if b"\x00" in data:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
        if sum(1 for ch in text if "\x80" <= ch <= "\x9f") > 2:
            return None
    if sum(ch < " " and ch not in "\r\n\t" for ch in text) > TEXT_CONTROLS:
        return None
    return text


def turn_line(way, ms, size):
    who = "client -> server" if way == "out" else "server -> client"
    return f">>> {who}, {size} bytes, +{ms / 1000:.3f} s" if way == "out" else \
        f"<<< {who}, {size} bytes, +{ms / 1000:.3f} s"


def conversation(found, preview=PREVIEW_BYTES):
    """The TURNS as they went: each turn's line (turn_line) and its bytes, text as it is (CR LF as a line break), else a
    hex dump; a turn longer than PREVIEW shown that far."""
    parts = []
    for way, ms, data in found:
        shown = data[:preview]
        text = as_text(shown)
        body = text.replace("\r\n", "\n") if text is not None else hex_dump(shown)
        if len(data) > preview:
            body += f"\n... ({len(data) - preview} more bytes)"
        parts.append(turn_line(way, ms, len(data)) + "\n" + body.rstrip("\n"))
    return "\n\n".join(parts)


def notes(record):
    """[{"kind", "text"}] of what makes RECORD's capture not the whole connection byte for byte."""
    capture = capture_of(record) or {}
    found = []
    for way, why in sorted((capture.get("cut") or {}).items()):
        limit = capture.get("limit")
        what = "the client's" if way == "out" else "the server's"
        text = {"limit": f"{what} bytes are cut at the limit ({limit >> 10 if isinstance(limit, int) else '?'} KiB; "
                         "the setting tcp_capture_limit)",
                "memory": f"{what} bytes are cut: the proxy held too much at once",
                "turns": f"{what} bytes are cut: too many turns"}.get(why, f"{what} bytes are cut")
        found.append({"kind": "capture-cut", "way": way, "why": why, "limit": limit, "text": text})
    if capture.get("masked"):
        found.append({"kind": "capture-masked", "count": capture["masked"],
                      "text": f"{capture['masked']} credential(s) sandbox-ai put in are stars of the same length"})
    if capture.get("redacted"):
        found.append({"kind": "capture-redacted", "text": "redact_activity masked something: not byte for byte"})
    if capture.get("lost"):
        found.append({"kind": "capture-lost", "why": capture["lost"], "text": f"not kept: {capture['lost']}"})
    if isinstance(record, dict) and record.get("_capture_error"):
        found.append({"kind": "capture-unreadable", "why": str(record["_capture_error"]),
                      "text": str(record["_capture_error"])})
    if isinstance(record, dict) and record.get("protocol_by") == "port":
        found.append({"kind": "capture-port", "protocol": record.get("protocol"),
                      "text": f"{record.get('protocol')}: told by the port alone"})
    return found


# -- the light reading of the protocols ("Parsed") --

def c_string(data, at):
    end = data.find(b"\x00", at)
    end = len(data) if end < 0 else end
    return data[at:end].decode("utf-8", "replace"), end + 1


def postgres_lines(stream, client):
    """The messages of one direction of a PostgreSQL connection: the startup (user, database), Query, Parse, errors."""
    lines, at = [], 0
    if client and len(stream) >= 8:
        length, code = struct.unpack_from(">II", stream, 0)
        if code == 80877103:
            lines.append("SSLRequest (TLS follows if the server says S)")
            at = 8
        elif code == 80877104:
            lines.append("GSSENCRequest")
            at = 8
        elif code == 196608 and 8 <= length <= len(stream):
            fields, pos = [], 8
            while pos < length - 1:
                key, pos = c_string(stream, pos)
                if not key:
                    break
                value, pos = c_string(stream, pos)
                fields.append(f"{key}={value}")
            lines.append("Startup " + " ".join(fields))
            at = length
    if not client and stream[:1] == b"S" and len(stream) == 1:
        return ["S (TLS follows: the rest is encrypted)"]
    names = {b"Q": "Query", b"P": "Parse", b"E": "Execute", b"X": "Terminate", b"p": "Password", b"B": "Bind"} if client \
        else {b"R": "Authentication", b"E": "Error", b"Z": "ReadyForQuery", b"T": "RowDescription", b"D": "DataRow",
              b"C": "CommandComplete", b"S": "ParameterStatus", b"K": "BackendKeyData", b"N": "Notice"}
    while at + 5 <= len(stream) and len(lines) < 500:
        kind, length = stream[at:at + 1], struct.unpack_from(">I", stream, at + 1)[0]
        body = stream[at + 5:at + 1 + length]
        name = names.get(kind, f"message {kind!r}")
        if client and kind == b"Q":
            lines.append("Query: " + c_string(body, 0)[0])
        elif client and kind == b"P":
            _, pos = c_string(body, 0)
            lines.append("Parse: " + c_string(body, pos)[0])
        elif not client and kind in (b"E", b"N"):
            fields = {}
            pos = 0
            while pos < len(body) and body[pos:pos + 1] != b"\x00":
                code = body[pos:pos + 1].decode("latin-1")
                value, pos = c_string(body, pos + 1)
                fields[code] = value
            lines.append(f"{name}: {fields.get('S', '')} {fields.get('C', '')} {fields.get('M', '')}".strip())
        elif not client and kind == b"C":
            lines.append("CommandComplete: " + c_string(body, 0)[0])
        elif not client and kind == b"R" and len(body) >= 4:
            code = struct.unpack_from(">I", body)[0]
            lines.append("Authentication: " + {0: "ok", 3: "cleartext password asked", 5: "MD5 password asked",
                                               10: "SASL", 11: "SASL continue", 12: "SASL final"}.get(code, str(code)))
        elif name not in ("DataRow",):
            lines.append(name)
        if length < 4:
            break
        at += 1 + length
    return lines


def mysql_lines(stream, client):
    """The packets of one direction of a MySQL/MariaDB connection: the greeting, the login, COM_QUERY, errors."""
    lines, at, first = [], 0, True
    while at + 4 <= len(stream) and len(lines) < 500:
        length, sequence = int.from_bytes(stream[at:at + 3], "little"), stream[at + 3]
        body = stream[at + 4:at + 4 + length]
        if not client and first and body[:1] == b"\x0a":
            lines.append("Greeting: server " + c_string(body, 1)[0])
        elif client and sequence == 1 and len(body) > 32:
            user, _ = c_string(body, 32)
            lines.append(f"Login: user {user}")
        elif client and body[:1] == b"\x03":
            lines.append("Query: " + body[1:].decode("utf-8", "replace"))
        elif client and body[:1] == b"\x01":
            lines.append("Quit")
        elif client and body[:1] == b"\x02":
            lines.append("Use database: " + body[1:].decode("utf-8", "replace"))
        elif not client and body[:1] == b"\xff" and len(body) >= 3:
            message = body[3:]
            message = message[6:] if message[:1] == b"#" else message
            lines.append(f"Error {int.from_bytes(body[1:3], 'little')}: " + message.decode("utf-8", "replace"))
        elif not client and body[:1] == b"\x00":
            lines.append("OK")
        first = False
        at += 4 + length
    return lines


def resp_lines(stream, client):
    """The commands (client) or the answers of a Redis connection (RESP, and inline commands)."""
    lines, at = [], 0
    while at < len(stream) and len(lines) < 500:
        end = stream.find(b"\r\n", at)
        if end < 0:
            break
        line = stream[at:end]
        at = end + 2
        if line[:1] == b"*" and line[1:].isdigit():
            words = []
            for _ in range(int(line[1:])):
                end = stream.find(b"\r\n", at)
                if end < 0 or stream[at:at + 1] != b"$":
                    break
                size = int(stream[at + 1:end] or b"0") if stream[at + 1:end].lstrip(b"-").isdigit() else 0
                words.append(stream[end + 2:end + 2 + max(0, size)].decode("utf-8", "replace"))
                at = end + 2 + max(0, size) + 2
            lines.append(" ".join(words))
        elif line[:1] == b"$" and line[1:].lstrip(b"-").isdigit():
            size = int(line[1:])
            lines.append("(nil)" if size < 0 else stream[at:at + size].decode("utf-8", "replace"))
            at += max(0, size) + 2
        else:
            lines.append(line.decode("utf-8", "replace"))
    return lines


def tds_lines(stream, client):
    """The packets of one direction of an MSSQL (TDS) connection: their type, and an SQL batch's text."""
    names = {0x12: "Prelogin", 0x10: "Login7", 0x01: "SQL batch", 0x03: "RPC", 0x0e: "Transaction", 0x04: "Reply",
             0x06: "Attention", 0x17: "TLS (inside TDS)"}
    lines, at = [], 0
    while at + 8 <= len(stream) and len(lines) < 500:
        kind, length = stream[at], int.from_bytes(stream[at + 2:at + 4], "big")
        if length < 8:
            break
        body = stream[at + 8:at + length]
        if kind == 0x01 and client:
            skip = int.from_bytes(body[:4], "little") if len(body) >= 4 and int.from_bytes(body[:4], "little") < len(body) else 0
            lines.append("SQL batch: " + body[skip:].decode("utf-16-le", "replace"))
        else:
            lines.append(names.get(kind, f"packet type 0x{kind:02x}"))
        at += length
    return lines


def mongodb_lines(stream, client):
    """The messages of one direction of a MongoDB connection: OP_MSG with its command's name and database."""
    lines, at = [], 0
    while at + 16 <= len(stream) and len(lines) < 500:
        length, _, _, op = struct.unpack_from("<iiii", stream, at)
        if length < 16:
            break
        body = stream[at + 16:at + length]
        if op == 2013 and len(body) > 9 and body[4] == 0:
            document = body[5:]
            name = c_string(document, 5)[0] if len(document) > 5 else "?"
            database = ""
            found = document.find(b"\x02$db\x00")
            if found >= 0 and found + 9 < len(document):
                database = c_string(document, found + 9)[0]
            lines.append(f"OP_MSG {name}" + (f" (database {database})" if database else ""))
        else:
            lines.append({2012: "OP_COMPRESSED", 2004: "OP_QUERY", 1: "OP_REPLY"}.get(op, f"op {op}"))
        at += length
    return lines


TEXT_PROTOCOLS = ("ftp", "smtp", "pop3", "imap", "ssh", "http")
READERS = {"postgres": postgres_lines, "mysql": mysql_lines, "redis": resp_lines, "mssql": tds_lines,
           "mongodb": mongodb_lines}


def parsed(protocol, found):
    """[line] of TURNS as PROTOCOL reads (READERS; the text protocols line by line), each line with its direction
    ("C:" the client, "S:" the server); [] where nothing is read (a protocol without a reader: the conversation is
    all)."""
    lines = []
    reader = READERS.get(protocol)
    if reader is None and protocol not in TEXT_PROTOCOLS:
        return lines
    streams = {"out": b"", "in": b""}
    for way, _, data in found:
        if reader is None:
            text = data.decode("utf-8", "replace")
            lines += [("C: " if way == "out" else "S: ") + line for line in text.replace("\r\n", "\n").split("\n")
                      if line]
        else:
            streams[way] += data
    if reader is not None:
        # (each direction as one stream: a message may span turns; the order of the two is not kept here)
        for way, prefix in (("out", "C: "), ("in", "S: ")):
            try:
                lines += [prefix + line for line in reader(streams[way], way == "out")]
            except (struct.error, ValueError, IndexError):
                lines.append(prefix + "(not read further: not as this protocol expects)")
    return lines[:2000]


# -- the exports --

def one_line(value):
    """VALUE for a comment line of an export or a head line: what is not printable (a line break, a control or bidi
    character) escaped - the server name is the agent's choice, and a line break in it would be a line of code."""
    text = str(value)
    return text if text.isprintable() else "".join(
        c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}" for c in text)


def target_of(record):
    """(host, port, server name or None, tls) the record's connection went to."""
    destination = str(record.get("destination") or "")
    host, _, port = destination.rpartition(":")
    host = host.strip("[]")
    if not host or not port.isdigit():
        raise ValueError("the record names no destination")
    tls = record.get("event") == "tls"
    name = record.get("host") if isinstance(record.get("host"), str) else None
    return host, int(port), name, tls


def loaded(record):
    found = record.get("_capture") if isinstance(record, dict) else None
    if found is None:
        raise ValueError(record.get("_capture_error") if isinstance(record, dict) and record.get("_capture_error")
                         else "nothing of this connection was captured (a connection that was HTTP, or before 0.2.84)")
    return found


def hex_text(record):
    """Both directions of RECORD's capture as hex dumps, turn after turn (offsets within each direction)."""
    found, at = loaded(record), {"out": 0, "in": 0}
    head = ["# sandbox-ai: " + one_line(f"connection {record.get('connection')} to {record.get('destination')} "
                                        f"({record.get('protocol') or 'tcp'}), as it went over the wire")]
    head += [f"# {one_line(note['text'])}" for note in notes(record)]
    parts = []
    for way, ms, data in found:
        parts.append(turn_line(way, ms, len(data)) + "\n" + hex_dump(data, start=at[way]))
        at[way] += len(data)
    return "\n".join(head) + "\n\n" + "\n\n".join(parts) + "\n"


def python_script(record):
    """A Python script that sends RECORD's client bytes to its target again, turn after turn, and prints what the
    server answers between them (up to as many bytes as it answered then, or 5 s of quiet)."""
    found = loaded(record)
    host, port, name, tls = target_of(record)
    if not any(way == "out" for way, _, _ in found):
        raise ValueError("the client sent nothing on this connection: there is nothing to send again")
    lines = ["#!/usr/bin/env python3",
             "# sandbox-ai: " + one_line(f"connection {record.get('connection')} ({record.get('protocol') or 'tcp'}) "
                                         f"to {record.get('destination')}" + (f" (TLS, {name})" if tls else ""))
             + ": the client's bytes as they went over the wire, sent again",
             "# straight to the target, not through sandbox-ai's proxy: no rules, no log, no masking"]
    for note in notes(record):
        lines.append(f"# {one_line(note['text'])}")
    if any(note["kind"] == "capture-masked" for note in notes(record)):
        lines.append("# fill in the credentials that are stars (******) below before you run it")
    lines += ["import socket", *(["import ssl"] if tls else []), "import sys", "",
              f"HOST, PORT = {host!r}, {port}",
              "STEPS = [  # (\"send\", bytes) the client's, (\"receive\", how many bytes the server answered then)"]
    for way, ms, data in found:
        if way == "out":
            lines.append(f"    (\"send\", {bytes(data)!r}),  # +{ms / 1000:.3f} s")
        else:
            lines.append(f"    (\"receive\", {len(data)}),  # +{ms / 1000:.3f} s")
    lines += ["]", "", "",
              "def receive(sock, count, quiet=5.0):",
              "    data = b\"\"",
              "    sock.settimeout(quiet)",
              "    while len(data) < count:",
              "        try:",
              "            piece = sock.recv(65536)",
              "        except socket.timeout:",
              "            break",
              "        if not piece:",
              "            break",
              "        data += piece",
              "    return data", "", "",
              "sock = socket.create_connection((HOST, PORT), timeout=10)"]
    if tls:
        lines.append(f"sock = ssl.create_default_context().wrap_socket(sock, server_hostname={name or host!r})")
    lines += ["for step, value in STEPS:",
              "    if step == \"send\":",
              "        sock.sendall(value)",
              "    else:",
              "        answer = receive(sock, value)",
              "        sys.stdout.write(answer.decode(\"latin-1\"))",
              "        sys.stdout.flush()",
              "sock.close()"]
    return "\n".join(lines) + "\n"


def base64_turns(found):
    """TURNS as JSON values: [{"way", "ms", "size", "base64"}]."""
    return [{"way": way, "ms": ms, "size": len(data), "base64": base64.b64encode(data).decode("ascii")}
            for way, ms, data in found]
