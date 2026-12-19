#!/usr/bin/env python3
"""A request and its answer as they went over the wire: the default view of the Connections page, the web interface's
Requests and answers, and `sandbox-ai logs --connections`.

Since 0.2.84 a record of the connection log keeps, beside the parsed request and answer, their "wire": the head exactly as
the proxy wrote it to the server (after its own changes - a key put in, an encoding asked for, an upgrade taken off) and
the answer's head exactly as it came, latin-1 (one character per byte), and the framing of each body - chunk size lines
with their extensions, the end of each chunk, the last chunk and its trailer - with where in the body each came. The
body itself is the one the record keeps (request: body_limit, answer: response_body_limit); put together they are the
message byte for byte:

  exact      head and body are the bytes on the wire (wire_bytes() gives them)
  not exact  said in "notes": the body was cut at the log's limit, it came compressed (shown decoded: what came over the
             wire is the compressed form - the note names the encoding and its size), the record masked something
             (redact_activity), the model relay rewrote the answer, or the record is older than 0.2.84 ("rebuilt": from
             the parsed headers and body, the order and spelling of the headers as parsed, HTTP/1.1 assumed)

What the proxy puts in itself (--llm keys, --api-key values, Git logins) is stars of the same length in a wire head,
whatever redact_activity says ("masked" names the headers): the wire view and what is copied from it never hold one.

  message(record, side)   {"side", "source": wire|rebuilt|none, "exact", "head", "body": {"kind", "text", "size"},
                          "notes": [{"kind", ..., "text"}], "masked"}; SIDE "request" or "response"
  render(view, part)      the text of PART: all (head, blank line, body), headers, body
  wire_bytes(record, side) the exact bytes (None: not exact)

A request that came over HTTP/3 (its record's "h3", runtime_18_quic.py) shows first the frames as the proxy's QUIC gateway
received them (HEADERS decoded from QPACK, DATA as frames and bytes), then the HTTP/1.1 the proxy sent on - which stays
byte for byte (wire_bytes); a note "h3" says so. A stream's own record ("h3-stream", or one the gateway refused) has
only its frames ("source": "h3").

A connection that was no HTTP (databases, mail, raw TCP: its record's "capture", capture_view.py) is one view: its
"request" is the conversation - both directions turn after turn, as they went ("source": "capture", body "kind"
"conversation") - and its "response" is none. Its bytes are read from the run's capture file beside the log: the
reader attaches them first (capture_view.attach: "_capture"); without them the view says where they are.

A UDP flow the run's UDP relay carried (--allow-udp: "event" "udp", datagram_view.py) is one view: its "request" is
the datagrams both ways as they went ("source" "udp", body "kind" "conversation", "parsed": SNMP, DNS), its "response"
none.

Pure functions on JSON values; the words of "notes" are English for the CLI, the app and the web interface say them by
"kind" in their own (translated) words.
"""
import base64
import binascii
import importlib.util
from pathlib import Path
import re

SIDES = ("request", "response")
PARTS = ("all", "headers", "body")
DEFAULT_PART = "all"
PREVIEW_BYTES = 4096  # bytes of a binary body the hex dump shows
DECODINGS = ("gzip", "x-gzip", "deflate")  # what the log keeps decoded (body_record, AnswerRecord.body)
REWRITERS = ("llm_translate", "llm_tools", "llm_loop", "llm_usage", "llm_structured", "llm_credits")
_capture = []


def capture_view():
    """capture_view.py beside this file, loaded once."""
    if not _capture:
        spec = importlib.util.spec_from_file_location("sandbox_wire_capture_view",
                                                      Path(__file__).resolve().with_name("capture_view.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _capture.append(module)
    return _capture[0]


def captured_message(record, side, empty):
    """The view of a connection that was no HTTP (see the module's text): the conversation as its "request"."""
    if side != "request":
        return empty
    views = capture_view()
    capture = record["capture"]
    notes = views.notes(record)
    turns = record.get("_capture")
    size = sum(value for value in (capture.get("out"), capture.get("in")) if isinstance(value, int))
    view = {"side": side, "source": "capture", "exact": False, "head": "", "notes": notes, "masked": [],
            "protocol": record.get("protocol") or "tcp"}
    if isinstance(turns, list):
        view["body"] = {"kind": "conversation", "text": views.conversation(turns), "size": size}
        view["parsed"] = views.parsed(record.get("protocol"), turns)
        view["exact"] = not capture.get("cut") and not capture.get("redacted") and not capture.get("masked")
        sent = b"".join(bytes(data) for way, _, data in turns if way == "out")
        if view["exact"]:
            view["_bytes"] = sent
    else:
        where = capture.get("file") if isinstance(capture.get("file"), str) else None
        view["body"] = {"kind": "none", "size": size, "text": ""}
        if where and not record.get("_capture_error"):
            notes.append({"kind": "capture-elsewhere", "file": where,
                           "text": f"the bytes are in the run's capture file {where} (not read here)"})
    return view


_datagrams = []


def datagram_view():
    """datagram_view.py beside this file (a UDP flow), loaded once."""
    if not _datagrams:
        spec = importlib.util.spec_from_file_location("sandbox_wire_datagram_view",
                                                      Path(__file__).resolve().with_name("datagram_view.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _datagrams.append(module)
    return _datagrams[0]


def check_part(part):
    if part is None:
        return DEFAULT_PART
    if part not in PARTS:
        raise ValueError(f"the part is one of {', '.join(PARTS)}")
    return part


def hex_dump(data, width=16):
    """DATA as lines of offset, hex bytes and printable characters (xxd-like)."""
    lines = []
    for start in range(0, len(data), width):
        chunk = data[start:start + width]
        hexes = " ".join(f"{byte:02x}" for byte in chunk).ljust(width * 3 - 1)
        lines.append(f"{start:08x}  {hexes}  {''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)}")
    return "\n".join(lines)


def body_bytes(body):
    """The bytes a recorded body holds (its text as UTF-8, or its base64 decoded), None for one that stored none."""
    if not isinstance(body, dict):
        return None
    if isinstance(body.get("text"), str):
        return body["text"].encode("utf-8", "surrogatepass")
    if isinstance(body.get("base64"), str):
        try:
            return base64.b64decode(body["base64"], validate=True)
        except (ValueError, binascii.Error):
            return None
    return None


def header_of(head_lines, name):
    for line in reversed(head_lines[1:]):
        key, sep, value = line.partition(":")
        if sep and key.strip().lower() == name:
            return value.strip()
    return None


def as_text(data, cut):
    """DATA as text when it is text (UTF-8, at most a character cut at the end when CUT; no NUL), else None."""
    if b"\x00" in data:
        return None
    for drop in range(4 if cut else 1):
        try:
            return data[:len(data) - drop].decode("utf-8")
        except UnicodeDecodeError:
            continue
    return None


def interleave(data, framing):
    """DATA (the payload kept) with the FRAMING pieces ([[offset, text]]) put in at their offsets - those within DATA."""
    out, done = bytearray(), 0
    for item in framing:
        if not (isinstance(item, list) and len(item) == 2 and isinstance(item[0], int) and isinstance(item[1], str)):
            continue
        offset = min(max(item[0], done), len(data))
        if item[0] > len(data):
            break
        out += data[done:offset] + item[1].encode("latin-1", "replace")
        done = offset
    return bytes(out + data[done:])


def body_notes(body, size):
    notes = []
    if body.get("truncated"):
        limit = body.get("limit")
        notes.append({"kind": "truncated", "limit": limit, "size": body.get("size"),
                      "memory": body.get("limited_by") == "memory",
                      "text": f"cut at {limit >> 10} KiB of {body.get('size')} bytes" if isinstance(limit, int)
                      else f"cut ({body.get('size')} bytes in all)"})
    if body.get("encoding"):
        notes.append({"kind": "encoded", "encoding": body["encoding"],
                      "text": f"{body['encoding']}: not decoded here, shown as it came"})
    if body.get("lossy"):
        notes.append({"kind": "lossy", "text": "text with a few bytes that are no UTF-8 (shown replaced)"})
    return notes


def body_view(body, head_lines, wire):
    """(body {"kind", "text", "size"}, notes, exact bytes or None) of a recorded BODY whose head is HEAD_LINES; WIRE: the
    record's wire (its framing and "kept"), None for a rebuilt one."""
    if not isinstance(body, dict):
        return {"kind": "none", "text": "", "size": 0}, [], b""
    size = body.get("size")
    media = body.get("media") if isinstance(body.get("media"), dict) else None
    if media is not None and media.get("stored") is False:
        return {"kind": "media", "size": size, "media": media,
                "text": f"({media.get('kind')} {media.get('type') or ''}, {size} bytes, sha256 {media.get('sha256')}: "
                        f"not stored)"}, [], None
    data = body_bytes(body)
    if data is None:
        if isinstance(body.get("binary"), dict):
            return {"kind": "digest", "size": size, "binary": body["binary"],
                    "text": f"(binary, {size} bytes; the log kept its SHA-256 {body['binary'].get('sha256')})"}, [], None
        return {"kind": "reference" if body.get("same_as") else "none", "size": size,
                "text": "(the same body as an earlier record's, logged once)" if body.get("same_as") else ""}, [], None
    notes = body_notes(body, size)
    encoding = (header_of(head_lines, "content-encoding") or "").lower()
    decoded = body.get("decoded_from") or (encoding if encoding in DECODINGS and not body.get("encoding") else None)
    exact = wire is not None and not decoded and not body.get("truncated") and not body.get("lossy") \
        and not body.get("encoding")
    framing = wire.get("framing") if isinstance(wire, dict) and isinstance(wire.get("framing"), list) else []
    kept = wire.get("kept") if isinstance(wire, dict) else None
    if decoded:
        notes.append({"kind": "decoded", "encoding": decoded, "size": size,
                      "text": f"decoded from {decoded}: {size} bytes came over the wire, compressed"
                              + ("; its chunk framing is not shown" if framing else "")})
    elif framing:
        same = isinstance(kept, int) and (len(data) == kept or (body.get("truncated") and 0 <= kept - len(data) < 4))
        if same:
            data = interleave(data, framing)
        else:
            exact = False
            notes.append({"kind": "framing", "text": "the chunk framing is not shown: the body as logged is not the "
                                                     "bytes it framed (masked or rewritten)"})
    if isinstance(wire, dict) and (wire.get("framing_cut") or wire.get("inexact")):
        exact = False
    if isinstance(wire, dict) and isinstance(kept, int) and not framing and not decoded and len(data) != kept \
            and not body.get("truncated"):
        exact = False  # (redact_activity masked something in it)
    text = as_text(data, bool(body.get("truncated")))
    if text is not None and sum(ch < " " and ch not in "\r\n\t" for ch in text[:PREVIEW_BYTES]) <= 8:
        return {"kind": "text", "text": text, "size": size}, notes, data if exact else None
    shown = hex_dump(data[:PREVIEW_BYTES]) + ("\n..." if len(data) > PREVIEW_BYTES else "")
    notes.append({"kind": "binary", "size": size, "text": f"binary, {size} bytes" +
                  (f"; the first {PREVIEW_BYTES} shown" if len(data) > PREVIEW_BYTES else "")})
    return {"kind": "binary", "text": shown, "size": size}, notes, data if exact else None


def rebuilt_head(record, side):
    """The head lines of a record without a wire, from its parsed fields (None: it has none for SIDE)."""
    part = record.get(side) if isinstance(record.get(side), dict) else None
    headers = [f"{item[0]}: {item[1]}" for item in (part or {}).get("headers") or []
               if isinstance(item, (list, tuple)) and len(item) == 2]
    if side == "request":
        url = record.get("url")
        if not isinstance(url, str) or not isinstance(record.get("method"), str):
            return None
        found = re.match(r"^[a-z][a-z0-9+.-]*://[^/?#]*", url, re.I)
        target = url[found.end():] if found else url
        return [f"{record['method']} {target or '/'} HTTP/1.1", *headers]
    if part is None:
        return None
    line = part.get("status_line") if isinstance(part.get("status_line"), str) else \
        f"HTTP/1.1 {record.get('status', '')}".rstrip()
    return [line, *headers]


def h3_block(h3, side):
    """The lines of the HTTP/3 frames of SIDE of a record's H3 (its HEADERS, its DATA summed), or None."""
    frames = h3.get(side) if isinstance(h3.get(side), list) else []
    lines, sizes = [], []

    def flush():
        if sizes:
            lines.append(f"HTTP/3 DATA: {len(sizes)} frame{'' if len(sizes) == 1 else 's'}, {sum(sizes)} bytes")
            sizes.clear()
    for frame in frames:
        if not isinstance(frame, dict):
            continue
        if frame.get("type") == "DATA" and isinstance(frame.get("size"), int):
            sizes.append(frame["size"])
        elif frame.get("type") == "HEADERS" and isinstance(frame.get("headers"), list):
            flush()
            where = ", ".join(f"{word} {h3[key]}" for word, key in (("QUIC connection", "quic_conn"), ("stream", "stream"))
                              if isinstance(h3.get(key), int))
            if lines:
                lines.append("")
            lines.append("HTTP/3 " + ("trailers" if frame.get("trailers") else "HEADERS") + (f" ({where})" if where else ""))
            lines += [f"{item[0]}: {item[1]}" for item in frame["headers"]
                      if isinstance(item, (list, tuple)) and len(item) == 2]
    flush()
    return lines or None


def h3_note(h3, sent_on):
    reset = h3.get("reset") if isinstance(h3.get("reset"), int) else None
    text = "came over HTTP/3 (QUIC" + (f" connection {h3['quic_conn']}" if isinstance(h3.get("quic_conn"), int) else "") + \
        (f", stream {h3['stream']}" if isinstance(h3.get("stream"), int) else "") + "): the frames as the proxy's gateway " \
        "received them, decoded" + ("; then the HTTP/1.1 the proxy sent on to the server" if sent_on else "") + \
        (f"; the stream was reset (0x{reset:x})" if reset is not None else "")
    return {"kind": "h3", "quic_conn": h3.get("quic_conn"), "stream": h3.get("stream"), "reset": reset,
            "sent_on": sent_on, "text": text}


def message(record, side):
    """The request (SIDE "request") or the answer ("response") of a connection RECORD as it went over the wire."""
    if side not in SIDES:
        raise ValueError(f"the side is one of {', '.join(SIDES)}")
    empty = {"side": side, "source": "none", "exact": False, "head": "", "body": {"kind": "none", "text": "", "size": 0},
             "notes": [], "masked": []}
    if not isinstance(record, dict):
        return empty
    if record.get("event") == "udp":
        return datagram_view().message(record, side)
    if isinstance(record.get("capture"), dict):
        return captured_message(record, side, empty)
    h3 = record.get("h3") if isinstance(record.get("h3"), dict) else None
    block = h3_block(h3, side) if h3 else None
    view = wire_message(record, side, empty)
    if block is None:
        return view
    if view["source"] == "none":
        return {**empty, "source": "h3", "head": "\n".join(block), "notes": [h3_note(h3, False)]}
    return {**view, "head": "\n".join(block) + "\n\n" + view["head"], "notes": [h3_note(h3, True), *view["notes"]]}


def wire_message(record, side, empty):
    part = record.get(side) if isinstance(record.get(side), dict) else {}
    wire = part.get("wire") if isinstance(part.get("wire"), dict) and isinstance(part["wire"].get("head"), str) else None
    notes = []
    if wire is not None:
        lines = wire["head"].split("\r\n")
        interim = [item for item in wire.get("interim") or [] if isinstance(item, str)]
        source = "wire"
    else:
        lines = rebuilt_head(record, side)
        if lines is None:
            return empty
        interim, source = [], "rebuilt"
        if side == "request" and record.get("event") not in (None, "http"):
            notes.append({"kind": "not-sent", "reason": record.get("reason"),
                          "text": "not sent to the target: the proxy refused it" +
                                  (f" ({record['reason']})" if isinstance(record.get("reason"), str) else "") +
                                  "; shown as the agent sent it, rebuilt from the parsed record"})
        else:
            notes.append({"kind": "rebuilt", "text": "rebuilt from the parsed record, not byte for byte: header order "
                                                     "and spelling as parsed, HTTP/1.1 assumed (a record of a "
                                                     "sandbox-ai before 0.2.84)"})
    body, more, data = body_view(part.get("body"), lines, wire)
    notes += more
    masked = [name for name in (wire or {}).get("masked") or [] if isinstance(name, str)]
    if masked:
        notes.append({"kind": "masked", "headers": masked,
                      "text": "the credentials the proxy put in are stars of the same length: " + ", ".join(masked)})
    rewritten = side == "response" and wire is not None and (wire.get("rewritten") or any(record.get(k) for k in REWRITERS))
    if rewritten:
        notes.append({"kind": "rewritten", "text": "the body is as the proxy passed it on to the agent (the model "
                                                   "relay rewrote or replaced the server's)"})
    head = "\n\n".join([*(item.replace("\r\n", "\n") for item in interim), "\n".join(lines)])
    exact = wire is not None and data is not None and not rewritten
    view = {"side": side, "source": source, "exact": exact, "head": head, "body": body, "notes": notes,
            "masked": masked}
    if exact:
        view["_bytes"] = "\r\n\r\n".join([*interim, wire["head"]]).encode("latin-1", "replace") + b"\r\n\r\n" + data
    return view


def render(view, part=None):
    """The text of PART (all, headers, body) of a MESSAGE view; CR LF as a line break."""
    part = check_part(part)
    head = view.get("head") or ""
    body = str((view.get("body") or {}).get("text") or "").replace("\r\n", "\n")
    if part == "headers":
        return head
    if part == "body":
        return body
    return head + "\n\n" + body if head else body


def text(record, side, part=None):
    return render(message(record, side), part)


def wire_bytes(record, side):
    """The exact bytes of SIDE of RECORD as they went over the wire, or None where the record cannot say them exactly."""
    return message(record, side).get("_bytes")


def render_record(record, part=None, number=None):
    """A record as the CLI prints it: a line that says which request (NUMBER: its id, CONNECTION.N, at the end), the
    request, the answer, and the notes."""
    if isinstance(record.get("capture"), dict) or record.get("event") == "udp":  # (a connection that was no HTTP, a
        # UDP flow: what it spoke, and to where)
        title = " ".join(str(value) for value in (record.get("time", ""), record.get("event", ""),
                                                  record.get("protocol") or "tcp", record.get("destination", ""))
                         if value)
    else:
        title = f"{record.get('time', '')} {record.get('event', '')} {record.get('method', '')} " \
                f"{record.get('url', '')} {record.get('status', '')}".rstrip()
    lines = [f"=== {title}" + (f" [{number}]" if number else "")]
    for side in SIDES:
        view = message(record, side)
        if view["source"] == "none":
            continue
        title = f"conversation ({view['protocol']})" if view["source"] == "capture" else \
            f"datagrams ({view['protocol']})" if view["source"] == "udp" else side
        lines += [f"--- {title}" + ("" if view["exact"] else " (not byte for byte)"), render(view, part)]
        lines += [f"[{note['text']}]" for note in view["notes"]]
    return "\n".join(lines)
