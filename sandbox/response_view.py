#!/usr/bin/env python3
"""How a recorded answer is shown: the Response pane and the TLS proxy pane of the Connections page, and the CLI.

A record of the connection log (connections-*.jsonl) holds, besides the request, the server's answer - "response":
{"status_line", "headers", "body"} - and, when the setting tls_debug was on for the run, the TLS proxy's debug record
("tls_proxy": the TLS facts, the proxy's decisions, what it changed, the timings, who answered the agent).

  response_view(record)  the answer ready to show: status, headers, and a body as a document (JSON pretty-printed, a
                         stream of server-sent events as events, text, a hex dump of binary bytes, or - for images,
                         video and audio the setting response_media did not store - its type, size and SHA-256 with
                         why), with notes (truncated at N KiB, decoded from gzip ...)
  proxy_view(record)     the debug record as one structure (None: the record has none)
  body_bytes(body)       the bytes a body holds, for "save body as ..." (None: stored none)

  sandbox-ai logs [DIR] --connections --response | --proxy [-n N]

Pure functions on JSON values (the app and the web interface call them on the records they read); the words around the
values are the caller's, so that the app can translate them: "notes" are {"kind", ...} dictionaries, plus an English
"text" for the CLI.
"""
import base64
import binascii
import json
import re

PREVIEW_BYTES = 4096      # bytes of binary a hex dump shows
EVENT_LIMIT = 5000        # events of a stream shown
PRETTY_LIMIT = 4 << 20    # characters of a JSON text that are pretty-printed (a larger one is shown as it is)
SSE_FIELD = re.compile(r"^([^:\r\n]*)(?::[ ]?(.*))?$")


def content_type(headers):
    """The media type of a header list ([[name, value]]), lower case, without its parameters."""
    for name, value in reversed(headers or []):
        if str(name).lower() == "content-type":
            return str(value).split(";")[0].strip().lower()
    return ""


def pretty_json(text):
    """TEXT as indented JSON, or None when it is no JSON object or array (or too large to take apart)."""
    if not isinstance(text, str) or len(text) > PRETTY_LIMIT or not text.lstrip()[:1] in ("{", "["):
        return None
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    except (ValueError, RecursionError):
        return None


def sse_events(text):
    """[{"event", "data", "id", "retry", "comment"}] of a stream of server-sent events (TEXT): each block between blank
    lines, its data lines joined by newlines; absent fields are left out. A "data" that is JSON also comes as "json"
    (the document, pretty-printed). At most EVENT_LIMIT events."""
    events = []
    for block in re.split(r"\r?\n\r?\n", str(text).replace("\r\n", "\n")):
        if not block.strip():
            continue
        event, data, comments = {}, [], []
        for line in block.split("\n"):
            if line.startswith(":"):
                comments.append(line[1:].strip())
                continue
            found = SSE_FIELD.match(line)
            name, value = (found.group(1), found.group(2) or "") if found else (line, "")
            if name == "data":
                data.append(value)
            elif name in ("event", "id", "retry"):
                event[name] = value
        if data:
            event["data"] = "\n".join(data)
            pretty = pretty_json(event["data"])
            if pretty is not None:
                event["json"] = pretty
        if comments:
            event["comment"] = " ".join(comments)
        if event:
            events.append(event)
        if len(events) >= EVENT_LIMIT:
            break
    return events


def is_stream(headers, text):
    """The text is server-sent events: its type says so, or it begins as one."""
    return content_type(headers) == "text/event-stream" or bool(re.match(r"\s*(?:(?:event|data|id|retry):|:)[^\n]*\n", text or ""))


def hex_dump(data, width=16):
    """DATA as lines of offset, hex bytes and printable characters (xxd-like)."""
    lines = []
    for start in range(0, len(data), width):
        chunk = data[start:start + width]
        hexes = " ".join(f"{byte:02x}" for byte in chunk).ljust(width * 3 - 1)
        chars = "".join(chr(byte) if 32 <= byte < 127 else "." for byte in chunk)
        lines.append(f"{start:08x}  {hexes}  {chars}")
    return "\n".join(lines)


def body_bytes(body):
    """The bytes a recorded body holds (its text as UTF-8, or its base64 decoded; what was decoded for the record is
    kept decoded) - None for a body that stored none (media not stored, a reference not resolved, no body)."""
    if not isinstance(body, dict):
        return None
    if isinstance(body.get("text"), str):
        return body["text"].encode("utf-8", "replace")
    if isinstance(body.get("base64"), str):
        try:
            return base64.b64decode(body["base64"], validate=True)
        except (ValueError, binascii.Error):
            return None
    return None


def notes_of(body):
    """The things a reader should know about a body, as [{"kind", ..., "text"}]: cut at a limit, decoded, not decodable,
    lossy, a media body not stored, a reference to a body logged before."""
    notes = []
    if body.get("truncated"):
        limit = body.get("limit")
        notes.append({"kind": "truncated", "limit": limit, "size": body.get("size"),
                      "memory": body.get("limited_by") == "memory",
                      "text": (f"truncated at {limit >> 10} KiB of {body.get('size')} bytes"
                               if isinstance(limit, int) else f"truncated ({body.get('size')} bytes in all)")})
    if body.get("decoded_from"):
        notes.append({"kind": "decoded", "encoding": body["decoded_from"], "size": body.get("size"),
                      "text": f"decoded from {body['decoded_from']} ({body.get('size')} bytes on the wire)"})
    if body.get("encoding"):
        notes.append({"kind": "encoded", "encoding": body["encoding"],
                      "text": f"{body['encoding']}: not decoded here, shown as received"})
    if body.get("lossy"):
        notes.append({"kind": "lossy", "text": "text with a few bytes that are no UTF-8"})
    if isinstance(body.get("same_as"), dict) and not any(key in body for key in ("text", "base64")):
        notes.append({"kind": "reference", "connection": body["same_as"].get("connection"),
                      "text": body["same_as"].get("note") or "the same body as an earlier record's, logged once"})
    return notes


def body_view(body, headers):
    """A recorded body (a record's response "body"; HEADERS: its headers) as {"kind", "size", "text", "events", "notes",
    ...}. kind: "none", "json", "events", "text", "binary" (text: a hex dump of the first bytes), "media" (not stored:
    "media" holds the type, size, sha256, reason) or "reference"."""
    if not isinstance(body, dict):
        return {"kind": "none", "size": 0, "notes": []}
    view = {"size": body.get("size"), "notes": notes_of(body), "stored": body_bytes(body) is not None}
    media = body.get("media") if isinstance(body.get("media"), dict) else None
    if media is not None and media.get("stored") is False:
        return {**view, "kind": "media", "media": media}
    if isinstance(body.get("text"), str):
        text = body["text"]
        events = sse_events(text) if is_stream(headers, text) else []
        if events:  # (a text that holds no event is shown as the text it is, never empty)
            view.update(kind="events", events=events, text="\n\n".join(
                "\n".join([*(f"{name}: {event[name]}" for name in ("event", "id", "retry") if name in event),
                           *([f": {event['comment']}"] if "comment" in event else []),
                           *([event.get("json") or event["data"]] if "data" in event else [])]) for event in events))
            return view
        pretty = pretty_json(text) if not body.get("truncated") else None
        view.update(kind="json" if pretty is not None else "text", text=pretty if pretty is not None else text)
        return view
    data = body_bytes(body)
    if data is not None:
        return {**view, "kind": "binary", "text": hex_dump(data[:PREVIEW_BYTES]) +
                ("\n..." if len(data) > PREVIEW_BYTES else ""), "kept": len(data), **({"media": media} if media else {})}
    if isinstance(body.get("binary"), dict):  # (connection_bodies "text": only a digest and the first bytes)
        return {**view, "kind": "binary", "text": None, "binary": body["binary"]}
    return {**view, "kind": "reference" if body.get("same_as") else "none"}


def response_view(record):
    """The answer of a connection record as {"status", "status_line", "headers", "body": body_view} (None: the record has
    no answer - a refusal, a connection that failed, a request that has not been answered yet)."""
    answer = record.get("response") if isinstance(record, dict) else None
    if not isinstance(answer, dict):
        return None
    headers = [[str(item[0]), str(item[1])] for item in answer.get("headers") or []
               if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], str)]  # (a damaged record: skipped)
    return {"status": record.get("status"), "status_line": answer.get("status_line"), "headers": headers,
            "body": body_view(answer.get("body"), headers)}


def proxy_view(record):
    """The TLS proxy's debug record of a connection record (the setting tls_debug), or None."""
    debug = record.get("tls_proxy") if isinstance(record, dict) else None
    return debug if isinstance(debug, dict) else None


def render_response(view):
    """RESPONSE_VIEW (response_view) as text lines for the CLI."""
    lines = [view.get("status_line") or f"status {view.get('status')}"]
    lines += [f"{name}: {value}" for name, value in view["headers"]]
    body = view["body"]
    lines.append("")
    if body["kind"] == "none":
        lines.append("(no body)")
    elif body["kind"] == "media":
        media = body["media"]
        lines.append(f"({media.get('kind')} {media.get('type') or ''}, {body.get('size')} bytes, sha256 "
                     f"{media.get('sha256')}: not stored - {media.get('reason')})")
    elif body.get("text"):
        lines.append(body["text"])
    elif body["kind"] == "binary" and body.get("binary"):
        lines.append(f"(binary, {body.get('size')} bytes, sha256 of what was logged {body['binary'].get('sha256')})")
    lines += [f"[{note['text']}]" for note in body.get("notes", [])]
    return lines


def render_proxy(debug):
    """DEBUG (a record's tls_proxy) as text lines for the CLI."""
    lines = [f"answered by: {debug.get('answered_by')}"]
    own = debug.get("answer")
    if isinstance(own, dict):
        lines.append(f"  the proxy's answer: {own.get('status') or '-'} {own.get('note') or ''}".rstrip())
        if own.get("text"):
            lines += ["  " + line for line in str(own["text"]).replace("%0D%0A", "\n").split("\n")]
    tls = debug.get("tls") if isinstance(debug.get("tls"), dict) else {}
    server = tls.get("upstream") if isinstance(tls.get("upstream"), dict) else None
    if server:
        cipher = server.get("cipher") or {}
        lines += ["", f"TLS to the server: {server.get('version')} {cipher.get('name')} ({cipher.get('bits')} bits), "
                  f"ALPN {server.get('alpn')}, SNI {server.get('sni')}, resumed {server.get('resumed')}",
                  f"  verification: {server.get('verify')}"]
        for number, cert in enumerate(server.get("chain") or [], 1):
            lines.append(f"  {number}. {cert.get('subject')}  <-  {cert.get('issuer')}  valid {cert.get('not_before')} to "
                         f"{cert.get('not_after')}")
    agent = tls.get("agent") if isinstance(tls.get("agent"), dict) else None
    if agent:
        cipher = agent.get("cipher") or {}
        lines += ["", f"TLS to the agent: {agent.get('version')} {cipher.get('name')}, SNI {agent.get('sni')}"]
    if debug.get("decisions"):
        lines += ["", "decisions:"] + [f"  {item['step']}: {json.dumps(item['detail'], ensure_ascii=False)}"
                                        for item in debug["decisions"]]
    changes = (debug.get("request_changes") or {}).get("headers")
    if changes:
        lines += ["", "the proxy changed in the request:"] + [
            f"  {change.get('change')} {change.get('header')}" for change in changes]
    times = debug.get("timings") or {}
    lines += ["", "timings (ms): " + ", ".join(f"{name.removesuffix('_ms')} {value if value is not None else '-'}"
                                               for name, value in times.items())]
    return lines
