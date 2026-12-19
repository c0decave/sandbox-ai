#!/usr/bin/env python3
"""The datagrams of a UDP flow the run's UDP relay carried (--allow-udp; runtime's part runtime_17_udp_relay.py records
them): for the Connections page of the app, the web interface's Requests and answers and `sandbox-ai logs
--connections`.

A record of such a flow ("event": "udp") holds "source" (the client), "destination" (the pair), "protocol" (snmp, dns,
ntp, tftp, sip, ike, dtls, quic by what the datagrams say; by the port where they say nothing clear: "protocol_by":
"port"; else "udp"), "part" (a long flow is recorded in parts, each with what came since the last), the counts
(datagrams_out/in, bytes_out/in), "chunks" - each datagram as it went: {"dir": "out" (the client's) | "in" (the
target's), "ms" (since the flow began), "size", "base64" (what was kept of it), "cut": true (kept only in part: the
capture limit)} -, "not_kept" (datagrams beyond the limit, counted), "errors" (ICMP errors: a closed port ...) and
"ended" (why the flow ended: idle, cut, revoked, closed).

  turns(record)                 [(way "out"|"in", ms, bytes)] of the datagrams kept (as capture_view's turns)
  conversation(found)           the datagrams as they went, one after the other: a line that says who sent how many
                                bytes when, then a hex dump (offset, hex, ASCII) - the default view
  parsed(protocol, found)       [line]: a light reading ("Parsed"): SNMP (version, community, PDU, request id, the
                                OIDs and values), DNS (id, question, answers)
  parsed_record(record)         RECORD with each datagram read ("datagrams": its text and what parsed() reads of it)
  message(record, side)         the wire view of the flow (wire_view.message's shape, as capture_view's): "request"
                                is the conversation (and "protocol", "parsed"), "response" none
  python_script(record) / hex_text(record)   the exports: a Python script that sends the client's datagrams again
                                (straight to the target: socket) and prints the answers; a hex dump of both directions
  notes(record)                 [{"kind", ..., "text"}]: datagrams cut or not kept at the limit, ICMP errors, a label
                                told by the port, why the flow ended

Pure functions on JSON values and bytes.
"""
import base64
import binascii
import ipaddress
import re

WAYS = ("out", "in")
PREVIEW_BYTES = 16384  # bytes of one datagram the conversation shows (beyond: "...")
SNMP_PDUS = {0xa0: "get", 0xa1: "getnext", 0xa2: "response", 0xa3: "set", 0xa4: "trap", 0xa5: "getbulk",
             0xa6: "inform", 0xa7: "trap2", 0xa8: "report"}
SNMP_ERRORS = ("noError", "tooBig", "noSuchName", "badValue", "readOnly", "genErr", "noAccess", "wrongType",
               "wrongLength", "wrongEncoding", "wrongValue", "noCreation", "inconsistentValue", "resourceUnavailable",
               "commitFailed", "undoFailed", "authorizationError", "notWritable", "inconsistentName")
DNS_TYPES = {1: "A", 2: "NS", 5: "CNAME", 6: "SOA", 12: "PTR", 15: "MX", 16: "TXT", 28: "AAAA", 33: "SRV", 35: "NAPTR",
             43: "DS", 46: "RRSIG", 48: "DNSKEY", 52: "TLSA", 64: "SVCB", 65: "HTTPS", 252: "AXFR", 255: "ANY",
             257: "CAA"}
DNS_RCODES = ("NOERROR", "FORMERR", "SERVFAIL", "NXDOMAIN", "NOTIMP", "REFUSED")
VALUES_SHOWN = 64  # variable bindings or answers of one datagram that parsed() names


def is_udp(record):
    return isinstance(record, dict) and record.get("event") == "udp"


def haystack(record):
    """[text] a search of the Connections log looks through (conn_filter): each datagram (latin-1: one character a
    byte) and what parsed() reads of the flow."""
    found = turns(record)
    return [data.decode("latin-1") for _, _, data in found] + parsed(record.get("protocol"), found)


def turns(record):
    """[(way, ms, bytes)] of RECORD's datagrams kept, in the order they went; [] for a record without any."""
    found = []
    for chunk in record.get("chunks") or [] if isinstance(record, dict) else []:
        if not isinstance(chunk, dict) or chunk.get("dir") not in WAYS:
            continue
        try:
            data = base64.b64decode(str(chunk.get("base64") or ""), validate=True)
        except (ValueError, binascii.Error):
            continue
        ms = chunk.get("ms") if isinstance(chunk.get("ms"), int) and not isinstance(chunk.get("ms"), bool) else 0
        found.append((chunk["dir"], ms, data))
    return found


def hex_dump(data, width=16, start=0):
    lines = []
    for at in range(0, len(data), width):
        piece = data[at:at + width]
        hexes = " ".join(f"{byte:02x}" for byte in piece).ljust(width * 3 - 1)
        lines.append(f"{start + at:08x}  {hexes}  {''.join(chr(b) if 32 <= b < 127 else '.' for b in piece)}")
    return "\n".join(lines)


def turn_line(way, ms, size, number=None):
    arrow = "client -> target" if way == "out" else "target -> client"
    return f"--- {'#' + str(number) + ' ' if number else ''}{arrow}, +{ms} ms, {size} bytes"


def conversation(found, preview=PREVIEW_BYTES):
    """The datagrams FOUND (turns) one after the other: who, when, how many bytes, then their hex dump."""
    parts = []
    for number, (way, ms, data) in enumerate(found, 1):
        shown = data[:preview]
        parts.append(turn_line(way, ms, len(data), number) + "\n" + hex_dump(shown) +
                     (f"\n... ({len(data) - len(shown)} more bytes)" if len(data) > len(shown) else ""))
    return "\n".join(parts)


# --- a light reading: SNMP and DNS ---------------------------------------------------------------------------------

def tlv(data, at):
    """(tag, value bytes, index after it) of the BER element at DATA[at]; ValueError for one that is none."""
    if at + 2 > len(data):
        raise ValueError("cut short")
    tag, size, at = data[at], data[at + 1], at + 2
    if size & 0x80:
        count = size & 0x7f
        if not 1 <= count <= 4 or at + count > len(data):
            raise ValueError("no BER length")
        size, at = int.from_bytes(data[at:at + count], "big"), at + count
    if at + size > len(data):
        raise ValueError("cut short")
    return tag, data[at:at + size], at + size


def ber_items(data):
    found, at = [], 0
    while at < len(data):
        tag, value, at = tlv(data, at)
        found.append((tag, value))
    return found


def oid_text(value):
    if not value:
        return ""
    numbers, current = [], 0
    for byte in value[1:]:
        current = (current << 7) | (byte & 0x7f)
        if not byte & 0x80:
            numbers.append(current)
            current = 0
    first = value[0]
    head = [min(first // 40, 2), first - 40 * min(first // 40, 2)]
    return ".".join(str(n) for n in head + numbers)


def printable(value, limit=200):
    text = value[:limit].decode("utf-8", "replace") if isinstance(value, (bytes, bytearray)) else str(value)[:limit]
    return "".join(c if c.isprintable() else "." for c in text) + ("..." if len(value) > limit else "")


def snmp_value(tag, value):
    if tag == 0x02:
        return int.from_bytes(value, "big", signed=True) if value else 0
    if tag in (0x41, 0x42, 0x43, 0x46):
        return int.from_bytes(value, "big") if value else 0
    if tag == 0x04:
        text = value.decode("utf-8", "replace")
        return text if text.isprintable() else "0x" + value.hex()
    if tag == 0x06:
        return oid_text(value)
    if tag == 0x40 and len(value) == 4:
        return str(ipaddress.IPv4Address(value))
    return {0x05: None, 0x80: "noSuchObject", 0x81: "noSuchInstance", 0x82: "endOfMibView"}.get(tag, "0x" + value.hex())


def snmp_pdu(tag, value):
    items = ber_items(value)
    found = {"pdu": SNMP_PDUS.get(tag, f"0x{tag:02x}")}
    if tag == 0xa4:  # an SNMPv1 trap: enterprise, agent address, generic and specific trap, time stamp, bindings
        found["enterprise"] = oid_text(items[0][1]) if items else None
        items = items[5:]
        binds = items[0][1] if items else b""
    else:
        if len(items) < 4:
            raise ValueError("no PDU")
        found["request_id"] = snmp_value(0x02, items[0][1])
        first, second = snmp_value(0x02, items[1][1]), snmp_value(0x02, items[2][1])
        if tag == 0xa5:
            found["non_repeaters"], found["max_repetitions"] = first, second
        else:
            found["error"] = SNMP_ERRORS[first] if isinstance(first, int) and 0 <= first < len(SNMP_ERRORS) else first
            if first:
                found["error_index"] = second
        binds = items[3][1]
    found["bindings"] = []
    for _, bind in ber_items(binds)[:VALUES_SHOWN]:
        pair = ber_items(bind)
        if len(pair) >= 2 and pair[0][0] == 0x06:
            found["bindings"].append({"oid": oid_text(pair[0][1]), "value": snmp_value(*pair[1])})
    return found


def snmp_message(data):
    """{"version", "community" | "user", "pdu", "request_id", "bindings": [{"oid", "value"}] ...} of an SNMP datagram;
    ValueError for one that is none."""
    tag, body, end = tlv(data, 0)
    if tag != 0x30 or end != len(data):
        raise ValueError("no SNMP message")
    items = ber_items(body)
    if len(items) < 3 or items[0][0] != 0x02:
        raise ValueError("no SNMP message")
    version = snmp_value(0x02, items[0][1])
    if version in (0, 1):
        return {"version": "v1" if version == 0 else "v2c", "community": printable(items[1][1], 100),
                **snmp_pdu(*items[2])}
    if version == 3 and len(items) >= 4:
        found = {"version": "v3"}
        with_security = ber_items(items[2][1]) if items[2][0] == 0x04 and items[2][1][:1] == b"\x30" else []
        usm = ber_items(with_security[0][1]) if with_security else []
        if len(usm) >= 4:
            found["engine_id"] = usm[0][1].hex()
            found["user"] = printable(usm[3][1], 100)
        if items[3][0] == 0x30:
            scoped = ber_items(items[3][1])
            if len(scoped) >= 3:
                found.update(snmp_pdu(*scoped[2]))
        else:
            found["pdu"] = "encrypted"
        return found
    raise ValueError("no SNMP version known")


def dns_name(data, at, depth=0):
    labels, jumped, end = [], False, at
    for _ in range(128):
        if at >= len(data):
            raise ValueError("cut short")
        size = data[at]
        if size & 0xc0 == 0xc0:
            if depth > 16 or at + 1 >= len(data):
                raise ValueError("a loop of names")
            if not jumped:
                end = at + 2
            jumped, at, depth = True, ((size & 0x3f) << 8) | data[at + 1], depth + 1
            continue
        if size == 0:
            return ".".join(labels) or ".", (end if jumped else at + 1)
        labels.append(printable(data[at + 1:at + 1 + size], 63))
        at += 1 + size
    raise ValueError("a name too long")


def dns_message(data):
    """{"id", "response", "rcode", "questions": [{"name", "type"}], "answers": [{"name", "type", "ttl", "data"}]} of a
    DNS datagram; ValueError for one that is none."""
    if len(data) < 12:
        raise ValueError("no DNS header")
    counts = [int.from_bytes(data[at:at + 2], "big") for at in (4, 6, 8, 10)]
    flags = int.from_bytes(data[2:4], "big")
    found = {"id": int.from_bytes(data[:2], "big"), "response": bool(flags & 0x8000),
             "opcode": (flags >> 11) & 0x0f, "rcode": DNS_RCODES[flags & 0x0f] if flags & 0x0f < 6 else flags & 0x0f,
             "questions": [], "answers": []}
    at = 12
    for _ in range(min(counts[0], VALUES_SHOWN)):
        name, at = dns_name(data, at)
        kind = int.from_bytes(data[at:at + 2], "big")
        found["questions"].append({"name": name, "type": DNS_TYPES.get(kind, kind)})
        at += 4
    for _ in range(min(counts[1], VALUES_SHOWN)):
        name, at = dns_name(data, at)
        if at + 10 > len(data):
            raise ValueError("cut short")
        kind, ttl, size = int.from_bytes(data[at:at + 2], "big"), int.from_bytes(data[at + 4:at + 8], "big"), \
            int.from_bytes(data[at + 8:at + 10], "big")
        value = data[at + 10:at + 10 + size]
        if kind == 1 and size == 4:
            shown = str(ipaddress.IPv4Address(value))
        elif kind == 28 and size == 16:
            shown = str(ipaddress.IPv6Address(value))
        elif kind in (2, 5, 12):
            shown = dns_name(data, at + 10)[0]
        else:
            shown = "0x" + value[:64].hex()
        found["answers"].append({"name": name, "type": DNS_TYPES.get(kind, kind), "ttl": ttl, "data": shown})
        at += 10 + size
    return found


READERS = {"snmp": snmp_message, "dns": dns_message}


def read(protocol, data):
    """What parsed() reads of one datagram DATA of PROTOCOL: a dict, or None (a protocol it does not read, or a datagram
    that is not what the label says)."""
    reader = READERS.get(str(protocol or "").lower())
    if reader is None:
        return None
    try:
        return reader(bytes(data))
    except (ValueError, IndexError, TypeError):
        return None


def summary(protocol, found):
    """One line of what READ found (read()): SNMP's PDU and OIDs, DNS's question and answers."""
    if not isinstance(found, dict):
        return ""
    if protocol == "snmp":
        who = f"community {found['community']!r}" if "community" in found else \
            f"user {found['user']!r}" if "user" in found else ""
        binds = ", ".join(f"{b['oid']}" + ("" if b["value"] is None else f" = {printable(str(b['value']), 80)}")
                          for b in found.get("bindings", [])[:8])
        more = len(found.get("bindings", [])) - 8
        error = f" error {found['error']}" if found.get("error") not in (None, "noError") else ""
        return (f"SNMP {found.get('version')} {who} {found.get('pdu')}" +
                (f" #{found['request_id']}" if "request_id" in found else "") + error +
                (f": {binds}" if binds else "") + (f" (+{more} more)" if more > 0 else "")).replace("  ", " ")
    if protocol == "dns":
        asked = ", ".join(f"{q['name']} {q['type']}" for q in found.get("questions", []))
        answers = ", ".join(f"{a['type']} {a['data']}" for a in found.get("answers", [])[:8])
        return f"DNS {'answer' if found.get('response') else 'query'} #{found.get('id')} {asked}" + \
            (f" {found['rcode']}" if found.get("response") else "") + (f": {answers}" if answers else "")
    return ""


def parsed(protocol, found):
    """[line] of the datagrams FOUND (turns) as PROTOCOL reads them: one line each (direction, time, what it says);
    a datagram parsed() cannot read is named by its size."""
    lines = []
    for number, (way, ms, data) in enumerate(found, 1):
        text = summary(protocol, read(protocol, data))
        arrow = "->" if way == "out" else "<-"
        lines.append(f"#{number} {arrow} +{ms} ms {len(data)} bytes" + (f"  {text}" if text else ""))
    return lines


def parsed_record(record):
    """RECORD with its datagrams read: "datagrams" [{"dir", "ms", "size", "text" (what it holds as text, control
    characters as dots), "parsed" (read(): SNMP, DNS)}] in place of the base64 "chunks"."""
    if not is_udp(record):
        return record
    protocol = record.get("protocol")
    shown = {key: value for key, value in record.items() if key != "chunks"}
    shown["datagrams"] = []
    for way, ms, data in turns(record):
        entry = {"dir": way, "ms": ms, "size": len(data), "text": printable(data, 2000)}
        found = read(protocol, data)
        if found is not None:
            entry["parsed"] = found
        shown["datagrams"].append(entry)
    return shown


def notes(record):
    """[{"kind", ..., "text"}] of what the record does not hold byte for byte, and what came back instead of an answer:
    udp-cut (the capture limit: "cut" datagrams kept in part, "not_kept" counted only, "limit" bytes), udp-icmp (an
    ICMP error to the relay's datagram: "error", "ms"), udp-port (the label told by the port: "protocol"), udp-ended
    (why the flow ended: "why"). The app and the web interface say them by "kind" in their own words."""
    found = []
    cut = [chunk for chunk in record.get("chunks") or [] if isinstance(chunk, dict) and chunk.get("cut")]
    not_kept = record.get("not_kept") if isinstance(record.get("not_kept"), int) else 0
    if cut or not_kept:
        limit = record.get("capture_limit")
        found.append({"kind": "udp-cut", "cut": len(cut), "not_kept": not_kept, "limit": limit,
                      "text": f"the capture keeps {limit if isinstance(limit, int) else '?'} bytes each way per flow: "
                      + ", ".join(part for part in (f"{len(cut)} datagram(s) kept in part" if cut else "",
                                                    f"{not_kept} more counted, not kept" if not_kept else "")
                                  if part)})
    for error in record.get("errors") or []:
        if isinstance(error, dict):
            found.append({"kind": "udp-icmp", "error": error.get("error"), "ms": error.get("ms"),
                          "text": f"+{error.get('ms', '?')} ms: {error.get('error')} (the relay's datagram got an ICMP "
                                  "error back; the client saw none)"})
    if record.get("protocol_by") == "port":
        found.append({"kind": "udp-port", "protocol": record.get("protocol"),
                      "text": f"{record.get('protocol')}: told by the port alone"})
    if record.get("ended"):
        found.append({"kind": "udp-ended", "why": record["ended"], "text": f"the flow ended: {record['ended']}"})
    return found


def head_line(record):
    by = " (by its port)" if record.get("protocol_by") == "port" else ""
    part = f", part {record['part']}" if isinstance(record.get("part"), int) and record["part"] > 1 else ""
    return (f"UDP {record.get('source', '?')} -> {record.get('destination', '?')}  {record.get('protocol', 'udp')}{by}"
            f"{part}: {record.get('datagrams_out', 0)} datagram(s) out ({record.get('bytes_out', 0)} bytes), "
            f"{record.get('datagrams_in', 0)} in ({record.get('bytes_in', 0)} bytes)")


def message(record, side):
    """The flow as wire_view.message shows a request: SIDE "request" holds the conversation (source "udp", body kind
    "conversation"), "response" none."""
    empty = {"side": side, "source": "none", "exact": False, "head": "", "body": {"kind": "none", "text": "", "size": 0},
             "notes": [], "masked": []}
    if side != "request" or not is_udp(record):
        return empty
    found = turns(record)
    return {"side": side, "source": "udp", "exact": False, "head": head_line(record),
            "body": {"kind": "conversation", "text": conversation(found), "size": sum(len(d) for _, _, d in found)},
            "notes": notes(record), "masked": [], "protocol": record.get("protocol") or "udp",
            "parsed": parsed(record.get("protocol"), found)}


def target_of(record):
    found = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\]:(\d{1,5})|([0-9.]+):(\d{1,5})", str(record.get("destination") or ""))
    if not found:
        raise ValueError("this record names no target (address and port)")
    return found.group(1) or found.group(3), int(found.group(2) or found.group(4))


def hex_text(record):
    """Both directions of the flow as a hex dump, datagram after datagram."""
    if not is_udp(record):
        raise ValueError("no UDP flow in this record")
    return f"# sandbox-ai: {head_line(record)}\n{conversation(turns(record), preview=1 << 30)}\n"


def python_script(record):
    """A Python script (standard library) that sends the client's datagrams of the flow to its target again, in
    order, and prints each answer that comes (hex and text) - straight to the target, not through sandbox-ai's relay."""
    if not is_udp(record):
        raise ValueError("no UDP flow in this record")
    address, port = target_of(record)
    sent = [(ms, data) for way, ms, data in turns(record) if way == "out"]
    if not sent:
        raise ValueError("this flow kept no datagram of the client's to send again")
    cut = [chunk for chunk in record.get("chunks") or [] if isinstance(chunk, dict) and chunk.get("cut")
           and chunk.get("dir") == "out"]
    family = "AF_INET6" if ":" in address else "AF_INET"
    lines = ["#!/usr/bin/env python3",
             f"# sandbox-ai: the client's datagrams of a UDP flow to {record.get('destination')} "
             f"({record.get('protocol', 'udp')}), sent again in order.",
             "# Straight to the target: not through sandbox-ai's UDP relay - no allow-list, no record.",
             *([f"# {len(cut)} datagram(s) were kept only in part (the capture limit): they are sent as kept."]
               if cut else []),
             *([f"# {record['not_kept']} datagram(s) beyond the limit were not kept: they are not sent."]
               if record.get("not_kept") else []),
             "import socket", "import time", "",
             f"TARGET = ({address!r}, {port})",
             "DATAGRAMS = [  # (milliseconds after the first, bytes)",
             *[f"    ({ms}, bytes.fromhex({data.hex()!r}))," for ms, data in sent],
             "]", "",
             f"sock = socket.socket(socket.{family}, socket.SOCK_DGRAM)",
             "sock.settimeout(2.0)",
             "sock.connect(TARGET)",
             "started = time.monotonic()",
             "for at, data in DATAGRAMS:",
             "    time.sleep(max(0.0, at / 1000 - (time.monotonic() - started)))",
             "    sock.send(data)",
             "    print(f'-> {len(data)} bytes')",
             "    try:",
             "        while True:",
             "            answer = sock.recv(65535)",
             "            print(f'<- {len(answer)} bytes: {answer.hex()}')",
             "            print('   ' + ''.join(chr(b) if 32 <= b < 127 else '.' for b in answer))",
             "            sock.settimeout(0.3)",
             "    except socket.timeout:",
             "        sock.settimeout(2.0)",
             "    except ConnectionRefusedError:",
             "        print('<- ICMP port unreachable')", ""]
    return "\n".join(lines)
