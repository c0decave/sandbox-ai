#!/usr/bin/python3 -I -S
"""sandbox-ai's HTTP/3 gateway (0.2.84): the connection proxy's QUIC side, a process of its own.

The proxy (runtime_18_quic.py: QuicGateway) starts it on the first QUIC connection of a run, as
`/usr/bin/python3 -I -S /sandbox/quic_gateway.py CHANNEL_FD /sandbox/quic` - the third-party parts it needs (aioquic and
what it imports, sandbox/quic.lock) only from that read-only folder. It holds no network socket: every datagram comes and
goes over the SOCK_SEQPACKET channel to the proxy (a filter of its own refuses it any AF_INET/AF_INET6 socket), and every
HTTP/3 request goes to the proxy as HTTP/1.1 over a socket pair of its own, where the proxy's exchange() judges it as any
request over TCP: the rules, the package gate, the push and publish checks, credentials, spend, recording.

What one flow (one QUIC connection of the agent's programs) goes through:
  1. its Initial packets are decrypted with QUIC's Initial keys (from the connection ID: no secret) until the ClientHello
     is whole - it may span two datagrams (X25519MLKEM768) - and sent to the proxy, which runs the gates of a TCP
     connection on it (quic_admit) and never asks: a flow that would be asked about or refused is dropped, and the
     program falls back to HTTPS over TCP, where the question is asked;
  2. admitted: the proxy sends the certificate for the name (the session CA's, or the mirror CA's for a server whose own
     did not verify, as for TCP) and the gateway's aioquic server connection answers the datagrams it kept;
  3. each request stream is checked strictly (request_head) and handed over; the answer is read back (ResponseParser)
     and sent as HTTP/3; what was sent and received is reported per stream (frames) for the record.
Off: 0-RTT and session tickets, Retry, server push, WebTransport, extended CONNECT, HTTP/3 datagrams. Limits: QUIC_FLOWS
connections, 100 request streams each, 30 s idle, 1 MB per stream and 4 MB per connection flow control; request bodies
waiting for the proxy 4 MB per stream, 8 MB per connection, 64 MB in all (the stream that crosses one is reset);
answers waiting for QUIC 1 MB per stream, 4 MB per connection, 32 MB in all (the proxy's side is not read meanwhile);
1000 frames of each side recorded per stream.

The first part of this file is the standard library alone (the proxy loads it for quic_initial; the tests use it without
aioquic); aioquic is imported by main() only."""
import errno
import json
import os
import re
import select
import socket
import struct
import sys
import time

V1, V2 = 0x00000001, 0x6B3343CF
# The long header's packet types by their two bits (RFC 9000 17.2, RFC 9369 3.2: version 2 shuffles them).
PACKET_TYPES = {V1: ("initial", "0rtt", "handshake", "retry"), V2: ("retry", "initial", "0rtt", "handshake")}
HELLO_LIMIT = 65536          # bytes of a ClientHello (a post-quantum one is about 1.8 KB)
HELLO_DATAGRAMS = 8          # datagrams of a flow kept before its ClientHello is whole
QUIC_FLOWS = 64              # QUIC connections at once
QUIC_STREAMS = 100           # request streams of one connection at once
QUIC_IDLE = 30.0             # s
STREAM_WINDOW, CONNECTION_WINDOW = 1 << 20, 4 << 20
STREAM_BUFFER = 4 << 20      # bytes of a request body waiting for the proxy before the stream is reset
CONNECTION_BUFFER = 8 << 20  # ... of all request bodies of one connection (the stream that crosses it is reset)
GATEWAY_BUFFER = 64 << 20    # ... of all connections together (review 0.2.84 M3: 64 x 100 x 4 MB was 25 GB)
SEND_BUFFER = 1 << 20        # bytes of an answer waiting for QUIC before the proxy's side is read again
CONNECTION_SEND = 4 << 20    # ... of all answers of one connection: no stream of it is read from the proxy meanwhile
GATEWAY_SEND = 32 << 20      # ... of all connections together
FRAMES_KEPT = 1000           # frames of each side of a request recorded (the rest is counted, not listed)
MESSAGE_LIMIT = 1 << 18      # one channel message
H3_MESSAGE_ERROR, H3_INTERNAL_ERROR, H3_REQUEST_REJECTED, H3_EXCESSIVE_LOAD = 0x10E, 0x102, 0x10B, 0x107
H3_REQUEST_CANCELLED = 0x10C
CONNECTION_REFUSED = 0x02    # QUIC's transport error code (RFC 9000 20.1)


# --- QUIC's long header packets (RFC 9000 17.2) --------------------------------------------------------------------

def read_varint(data, at):
    """(value, next offset) of the variable-length integer at AT; ValueError past the end."""
    if at >= len(data):
        raise ValueError("a variable-length integer past the end")
    size = 1 << (data[at] >> 6)
    if at + size > len(data):
        raise ValueError("a variable-length integer past the end")
    value = data[at] & 0x3F
    for byte in data[at + 1:at + size]:
        value = (value << 8) | byte
    return value, at + size


def long_header(data, at=0):
    """The long-header packet at AT of the datagram DATA - {"version", "kind", "dcid", "scid", "token", "pn_offset",
    "start", "end"} - or None: no such packet (a short header, another version, a length beyond the datagram)."""
    if len(data) < at + 7 or data[at] & 0xC0 != 0xC0:
        return None
    version = int.from_bytes(data[at + 1:at + 5], "big")
    if version not in PACKET_TYPES:
        return None
    kind = PACKET_TYPES[version][(data[at] >> 4) & 0x03]
    pos = at + 5
    ids = []
    for _ in range(2):
        if pos >= len(data) or data[pos] > 20 or pos + 1 + data[pos] > len(data):
            return None
        ids.append(bytes(data[pos + 1:pos + 1 + data[pos]]))
        pos += 1 + data[pos]
    if kind == "retry":  # (a server's)
        return None
    token = b""
    try:
        if kind == "initial":
            size, pos = read_varint(data, pos)
            if pos + size > len(data):
                return None
            token, pos = bytes(data[pos:pos + size]), pos + size
        length, pos = read_varint(data, pos)
    except ValueError:
        return None
    if length < 20 or pos + length > len(data):  # (a packet number and the AEAD tag at least)
        return None
    return {"version": version, "kind": kind, "dcid": ids[0], "scid": ids[1], "token": token, "pn_offset": pos,
            "start": at, "end": pos + length}


def long_packets(data):
    """The long-header packets coalesced in the datagram DATA, in order; the zero padding after the last one (or a short
    header, or what is no packet) ends them."""
    found, at = [], 0
    while at < len(data) and data[at] != 0:
        packet = long_header(data, at)
        if packet is None:
            break
        found.append(packet)
        at = packet["end"]
    return found


def quic_initial(datagram):
    """{"version", "dcid", "scid"} (the IDs as hex) when DATAGRAM is a client's first: a long header of version 1 or 2,
    of the type Initial, a destination connection ID of 8 to 20 bytes, at least 1200 bytes (RFC 9000 14.1); else None."""
    if len(datagram) < 1200:
        return None
    packet = long_header(datagram, 0)
    if packet is None or packet["kind"] != "initial" or len(packet["dcid"]) < 8:
        return None
    return {"version": packet["version"], "dcid": packet["dcid"].hex(), "scid": packet["scid"].hex()}


class HelloAssembler:
    """The ClientHello of one flow from the CRYPTO frames of its Initial packets' payloads (decrypted), in any order."""

    def __init__(self):
        self.pieces = {}

    def add_frames(self, payload):
        """The frames of one Initial packet's PAYLOAD: the ClientHello once it is whole, else None. ValueError for a frame
        an Initial cannot hold (RFC 9000 12.4), a CONNECTION_CLOSE, what is no ClientHello or one over HELLO_LIMIT."""
        at = 0
        while at < len(payload):
            kind, at = read_varint(payload, at)
            if kind in (0x00, 0x01):  # PADDING, PING
                continue
            if kind in (0x02, 0x03):  # ACK (ECN): largest, delay, ranges
                _, at = read_varint(payload, at)
                _, at = read_varint(payload, at)
                count, at = read_varint(payload, at)
                _, at = read_varint(payload, at)
                for _ in range(min(count, 256) * 2 + (3 if kind == 0x03 else 0)):
                    _, at = read_varint(payload, at)
                if count > 256:
                    raise ValueError("an ACK frame of too many ranges")
                continue
            if kind == 0x06:  # CRYPTO
                offset, at = read_varint(payload, at)
                size, at = read_varint(payload, at)
                if offset + size > HELLO_LIMIT or at + size > len(payload):
                    raise ValueError("a CRYPTO frame beyond the ClientHello's limit")
                data = bytes(payload[at:at + size])
                at += size
                if len(data) > len(self.pieces.get(offset, b"")):
                    self.pieces[offset] = data
                continue
            raise ValueError(f"a frame of the type {kind:#x} in an Initial packet")
        return self.complete()

    def complete(self):
        whole = bytearray()
        for offset in sorted(self.pieces):
            if offset > len(whole):
                break
            whole += self.pieces[offset][len(whole) - offset:]
        if whole and whole[0] != 0x01:
            raise ValueError("the first CRYPTO bytes are no ClientHello")
        if len(whole) >= 4:
            need = 4 + int.from_bytes(whole[1:4], "big")
            if need > HELLO_LIMIT:
                raise ValueError("a ClientHello over 64 KiB")
            if len(whole) >= need:
                return bytes(whole[:need])
        return None


def close_initial(version, client_dcid, client_scid, reason, crypto):
    """A server's Initial packet that refuses the connection a client began with CLIENT_DCID (its first destination
    connection ID: the Initial keys' seed) and CLIENT_SCID: one CONNECTION_CLOSE (CONNECTION_REFUSED, REASON) - what
    lets the program fall back to TCP at once instead of waiting for its handshake to time out (RFC 9000 10.2.3: the
    only frame a server may send before the handshake to end it). CRYPTO: a CryptoPair (aioquic) set up for the server
    side with CLIENT_DCID's Initial keys."""
    reason = reason.encode("utf-8", "replace")[:100]
    payload = b"\x1c" + varint(CONNECTION_REFUSED) + varint(0) + varint(len(reason)) + reason
    payload += b"\x00" * max(0, 24 - len(payload))  # (PADDING: room for the header protection's sample)
    kind = PACKET_TYPES[version].index("initial")
    scid = os.urandom(8)
    header = bytes([0xC0 | kind << 4 | 0x01]) + version.to_bytes(4, "big") + bytes([len(client_scid)]) + client_scid \
        + bytes([len(scid)]) + scid + varint(0) + (0x4000 | (2 + len(payload) + 16)).to_bytes(2, "big") + b"\x00\x00"
    return crypto.encrypt_packet(header, payload, 0)


def varint(value):
    """VALUE as QUIC's variable-length integer (RFC 9000 16)."""
    for size, prefix in ((1, 0x00), (2, 0x40), (4, 0x80), (8, 0xC0)):
        if value < 1 << (size * 8 - 2):
            return (value | prefix << (size * 8 - 8)).to_bytes(size, "big")
    raise ValueError("a variable-length integer too large")


def tls_record(hello):
    """The ClientHello HELLO (a handshake message) as the TLS record a client sends over TCP: what the proxy's gates
    (client_hello_sni, name_gate, stranger, the canaries) read."""
    if len(hello) > 0xFFFF:
        raise ValueError("a ClientHello too large for one record")
    return b"\x16\x03\x01" + len(hello).to_bytes(2, "big") + hello


# --- HTTP/3 requests as HTTP/1.1, and the answers back (RFC 9114 4.2, 4.3) ------------------------------------------

class Refused(ValueError):
    """A request the gateway does not hand over: what a server could read differently (the stream is reset)."""


TOKEN = re.compile(rb"[!#$%&'*+\-.^_`|~0-9a-z]+")          # a field name of HTTP/3: lower case
METHOD = re.compile(rb"[!#$%&'*+\-.^_`|~0-9A-Za-z]{1,20}")
PATH = re.compile(rb"/[\x21-\x7e]*")
AUTHORITY = re.compile(rb"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)*[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}"
                       rb"[A-Za-z0-9])?\.?(?::[0-9]{1,5})?|\[[0-9A-Fa-f:.]{2,45}\](?::[0-9]{1,5})?")
LENGTH = re.compile(rb"[0-9]{1,18}")
CONNECTION_SPECIFIC = {b"connection", b"keep-alive", b"proxy-connection", b"transfer-encoding", b"upgrade"}
PSEUDO_REQUEST = (b":method", b":scheme", b":authority", b":path")
BAD_BYTES = re.compile(rb"[\r\n\x00]")
LAST_CHUNK = b"0\r\n\r\n"


def request_head(headers, ended):
    """(the HTTP/1.1 head of the HTTP/3 request HEADERS - [(name, value)] as received -, its facts {"method", "authority",
    "path", "length", "chunked"}); ENDED: the HEADERS frame ended the stream (no body). Refused for what RFC 9114 calls
    malformed and what a server behind the proxy could read differently from the proxy."""
    pseudo, regular, cookies = {}, [], []
    for name, value in headers:
        name, value = bytes(name), bytes(value)
        if BAD_BYTES.search(name) or BAD_BYTES.search(value):
            raise Refused("CR, LF or NUL in a header")
        if name.startswith(b":"):
            if regular or cookies:
                raise Refused("a pseudo-header after a header")
            if name not in PSEUDO_REQUEST:  # (:protocol: extended CONNECT; :status: an answer's)
                raise Refused(f"the pseudo-header {name.decode('latin-1')} in a request")
            if name in pseudo:
                raise Refused(f"{name.decode('latin-1')} twice")
            pseudo[name] = value
            continue
        if not TOKEN.fullmatch(name):
            raise Refused("a header name that is not lower-case token characters")
        if value != value.strip(b" \t"):
            raise Refused(f"white space around the value of {name.decode('latin-1')}")
        if name in CONNECTION_SPECIFIC or name == b"te" and value != b"trailers":
            raise Refused(f"the connection-specific header {name.decode('latin-1')}")
        if name == b"cookie":
            cookies.append(value)
            if len(cookies) == 1:
                regular.append((name, None))  # (where the first one was: RFC 9114 4.2.1 joins them)
            continue
        regular.append((name, value))
    method = pseudo.get(b":method")
    if method is None or not METHOD.fullmatch(method):
        raise Refused("no valid :method")
    if method == b"CONNECT":
        raise Refused("CONNECT over HTTP/3")
    if pseudo.get(b":scheme") != b"https":
        raise Refused(":scheme is not https")
    path = pseudo.get(b":path")
    if path is None or not (PATH.fullmatch(path) or method == b"OPTIONS" and path == b"*"):
        raise Refused("no valid :path")
    hosts = [value for name, value in regular if name == b"host"]
    authority = pseudo.get(b":authority")
    if len(hosts) > 1 or authority is None and not hosts:
        raise Refused("no single authority")
    if authority is not None and hosts and hosts[0].lower() != authority.lower():
        raise Refused(":authority and Host differ")
    authority = authority if authority is not None else hosts[0]
    if not AUTHORITY.fullmatch(authority):
        raise Refused("an :authority that is no host name or address")
    lengths = {value for name, value in regular if name == b"content-length"}
    if any(not LENGTH.fullmatch(value) for value in lengths) or len(lengths) > 1:
        raise Refused("an invalid content-length")
    length = int(next(iter(lengths))) if lengths else None
    if ended:
        if length not in (None, 0):
            raise Refused("a content-length the stream does not hold")
        length = 0
    lines = [b"%s %s HTTP/1.1" % (method, path), b"Host: " + authority]
    for name, value in regular:
        if name in (b"host", b"content-length"):
            continue
        lines.append(name + b": " + (b"; ".join(cookies) if value is None else value))
    lines.append(b"content-length: %d" % length if length is not None else b"transfer-encoding: chunked")
    info = {"method": method.decode(), "authority": authority.decode(), "path": path.decode(), "length": length,
            "chunked": length is None}
    return b"\r\n".join(lines) + b"\r\n\r\n", info


def chunk(data):
    return b"%x\r\n%s\r\n" % (len(data), data) if data else b""


class BodyCheck:
    """A request body's DATA against its content-length (LENGTH; None: chunked, any length)."""

    def __init__(self, length):
        self.length, self.seen = length, 0

    def add(self, data):
        self.seen += len(data)
        if self.length is not None and self.seen > self.length:
            raise Refused("more DATA than the content-length")

    def end(self):
        if self.length is not None and self.seen != self.length:
            raise Refused("less DATA than the content-length")


HOP_BY_HOP = {b"connection", b"keep-alive", b"proxy-connection", b"transfer-encoding", b"upgrade", b"te", b"trailer"}
STATUS_LINE = re.compile(rb"HTTP/1\.[01] ([1-9][0-9]{2})(?: [^\r\n]*)?")
CHUNK_LINE = re.compile(rb"([0-9A-Fa-f]{1,16})(?:;[^\r\n]*)?\r\n")
HEAD_LIMIT = 65536


class ResponseParser:
    """The proxy's HTTP/1.1 answer to one request (METHOD) as HTTP/3 events: ("interim", headers), ("headers",
    headers), ("data", bytes), ("end",), ("error", reason). feed(b"") is the end of the proxy's side."""

    def __init__(self, method):
        self.method, self.buffer, self.state, self.left = method, bytearray(), "head", 0

    def feed(self, data):
        if self.state == "done":
            return []
        events = []
        if data:
            self.buffer += data
        try:
            while self.step(events, not data):
                pass
        except Refused as exc:
            self.state = "done"
            events.append(("error", str(exc)))
        return events

    def step(self, events, eof):
        if self.state == "head":
            end = self.buffer.find(b"\r\n\r\n")
            if end < 0:
                if len(self.buffer) > HEAD_LIMIT or eof:
                    raise Refused("no complete answer head")
                return False
            head, self.buffer = bytes(self.buffer[:end]), self.buffer[end + 4:]
            lines = head.split(b"\r\n")
            match = STATUS_LINE.fullmatch(lines[0])
            if not match:
                raise Refused("no HTTP/1.1 status line")
            status = int(match[1])
            fields = []
            for line in lines[1:]:
                name, colon, value = line.partition(b":")
                if not colon or not TOKEN.fullmatch(name.lower()):
                    raise Refused("a malformed answer header")
                fields.append((name.lower(), value.strip(b" \t")))
            named = {part.strip().lower() for name, value in fields if name == b"connection" for part in value.split(b",")}
            kept = [(n, v) for n, v in fields if n not in HOP_BY_HOP and n not in named]
            headers = [(b":status", b"%d" % status), *kept]
            if status == 101:
                raise Refused("an upgrade over HTTP/3")
            if status < 200:
                events.append(("interim", headers))
                return True
            events.append(("headers", headers))
            codings = [v for n, v in fields if n == b"transfer-encoding"]
            lengths = {v for n, v in fields if n == b"content-length"}
            if self.method == "HEAD" or status in (204, 304):
                self.state = "done"
                events.append(("end",))
                return False
            if codings:
                if codings[-1].split(b",")[-1].strip().lower() != b"chunked":
                    raise Refused("a transfer coding that is not chunked last")
                self.state = "chunk"
            elif lengths:
                if len(lengths) > 1 or not LENGTH.fullmatch(next(iter(lengths))):
                    raise Refused("an invalid content-length in the answer")
                self.state, self.left = "length", int(next(iter(lengths)))
                if not self.left:
                    self.state = "done"
                    events.append(("end",))
                    return False
            else:
                self.state = "close"
            return True
        if self.state == "length":
            if self.buffer:
                piece = bytes(self.buffer[:self.left])
                del self.buffer[:len(piece)]
                self.left -= len(piece)
                events.append(("data", piece))
                if not self.left:
                    self.state = "done"
                    events.append(("end",))
                    return False
            if eof:
                raise Refused("the answer ended before its content-length")
            return False
        if self.state == "close":
            if self.buffer:
                events.append(("data", bytes(self.buffer)))
                self.buffer.clear()
            if eof:
                self.state = "done"
                events.append(("end",))
            return False
        if self.state == "chunk":
            match = CHUNK_LINE.match(self.buffer)
            if not match:
                if b"\r\n" in self.buffer[:200] or len(self.buffer) > 200 or eof:
                    raise Refused("a malformed chunk")
                return False
            self.left = int(match[1], 16)  # (before the buffer changes: the match reads it)
            del self.buffer[:match.end()]
            self.state = "chunk-data" if self.left else "trailer"
            return True
        if self.state == "chunk-data":
            if self.buffer:
                piece = bytes(self.buffer[:self.left])
                del self.buffer[:len(piece)]
                self.left -= len(piece)
                events.append(("data", piece))
                if not self.left:
                    self.state = "chunk-end"
                    return True
            if eof:
                raise Refused("the answer ended inside a chunk")
            return False
        if self.state == "chunk-end":
            if len(self.buffer) < 2:
                if eof:
                    raise Refused("the answer ended inside a chunk")
                return False
            if self.buffer[:2] != b"\r\n":
                raise Refused("a chunk without its CRLF")
            del self.buffer[:2]
            self.state = "chunk"
            return True
        if self.state == "trailer":
            end = 0 if self.buffer.startswith(b"\r\n") else self.buffer.find(b"\r\n\r\n")
            if end < 0 or end == 0 and len(self.buffer) < 2:
                if len(self.buffer) > HEAD_LIMIT or eof:
                    raise Refused("no end of the chunked answer")
                return False
            self.state = "done"
            self.buffer.clear()
            events.append(("end",))
            return False
        return False


def printable_headers(headers, limit=64):
    """HEADERS as received, for the record: [[name, value]] as text (bytes that are no UTF-8 as \\x escapes)."""
    return [[bytes(n)[:200].decode("utf-8", "backslashreplace"), bytes(v)[:2000].decode("utf-8", "backslashreplace")]
            for n, v in list(headers)[:limit]]


# --- the channel to the proxy (SOCK_SEQPACKET): KIND (1 byte), the length of the JSON (4 bytes), JSON, payload --------

def pack(kind, fields, payload=b""):
    text = json.dumps(fields, separators=(",", ":")).encode()
    return kind.encode() + struct.pack("!I", len(text)) + text + payload


def unpack(message):
    if len(message) < 5:
        raise ValueError("a channel message too short")
    size = struct.unpack("!I", message[1:5])[0]
    return message[:1].decode(), json.loads(message[5:5 + size]), bytes(message[5 + size:])


def receive(channel, fds=0):
    """(kind, fields, payload, [fds]) of the next message; None when the channel ended."""
    import array
    data, ancillary, _, _ = channel.recvmsg(MESSAGE_LIMIT, socket.CMSG_SPACE(fds * 4) if fds else 0)
    if not data:
        return None
    found = []
    for level, kind, value in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            numbers = array.array("i")
            numbers.frombytes(value[:len(value) - len(value) % 4])
            found.extend(numbers)
    return (*unpack(data), found)


# --- the process: hardening, aioquic, the loop ----------------------------------------------------------------------

def harden(program=None, libc=None):
    """Not dumpable (the leaf key is in this memory), no privilege to gain, and - PROGRAM, the
    proxy's seccomp filter (runtime: quic_filter) - no socket but AF_UNIX."""
    import ctypes
    libc = libc or ctypes.CDLL(None, use_errno=True)
    libc.prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE
    if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "no_new_privs")
    if program:
        class Program(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
        held = ctypes.create_string_buffer(program, len(program))
        wanted = Program(len(program) // 8, ctypes.addressof(held))
        if libc.prctl(22, ctypes.c_ulong(2), ctypes.byref(wanted), ctypes.c_ulong(0), ctypes.c_ulong(0)) != 0:
            raise OSError(ctypes.get_errno(), "the gateway's filter was not taken")


def become(uid, libc=None, system=os):
    """This process (the spawner, started as root by the proxy while it may still change users) becomes UID for good:
    the bounding set dropped (while it may), the inheritable and ambient sets emptied (setresuid leaves the inheritable
    one: a backend may hand it over full), no groups, UID's group, UID - which empties the effective and permitted
    sets. OSError where it is not UID afterwards (review 0.2.84 H2: the gateway's own user, never the proxy's)."""
    import ctypes
    libc = libc or ctypes.CDLL(None, use_errno=True)
    for capability in range(64):  # PR_CAPBSET_DROP (refused without CAP_SETPCAP or past the kernel's last: no matter)
        libc.prctl(24, capability, 0, 0, 0)
    libc.prctl(47, 4, 0, 0, 0)  # PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL

    class Header(ctypes.Structure):
        _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]

    class Data(ctypes.Structure):
        _fields_ = [("effective", ctypes.c_uint32), ("permitted", ctypes.c_uint32), ("inheritable", ctypes.c_uint32)]
    header, data = Header(0x20080522, 0), (Data * 2)()  # _LINUX_CAPABILITY_VERSION_3
    if libc.capget(ctypes.byref(header), data) == 0:
        for half in data:
            half.inheritable = 0
        libc.capset(ctypes.byref(header), data)
    wanted = (uid, uid, uid)
    try:
        system.setgroups([])
    except PermissionError:
        if system.getresuid() != wanted or system.getgroups() not in ([], [uid]):
            raise
    system.setresgid(*wanted)
    system.setresuid(*wanted)
    if system.getresuid() != wanted or system.getresgid() != wanted:
        raise OSError(errno.EPERM, f"the HTTP/3 gateway's user {uid} could not be taken")


LL_READ, LL_READ_FILE = (1 << 0) | (1 << 2) | (1 << 3), (1 << 0) | (1 << 2)  # execute, read file, read dir


def interpreter_parts():
    """This Python's own library directories where it is not installed under /usr (/opt/hostedtoolcache on a CI
    runner, /opt/conda, a uv-managed Python: CI of 0.2.84): its standard library, the extension modules and the
    directory of libpython - read-only, never the root directory."""
    import sysconfig
    paths = sysconfig.get_paths()
    found = (paths.get("stdlib"), paths.get("platstdlib"), sysconfig.get_config_var("LIBDIR"))
    return [path for path in dict.fromkeys(found) if path and os.path.isabs(path) and
            os.path.realpath(path) != "/"]


def confine(extras, script, libc=None):
    """Landlock for this process and what it starts (review 0.2.84 H2): read-only the system's programs and libraries
    (/usr, /lib*, /bin, /etc/ld.so.cache, interpreter_parts), EXTRAS and SCRIPT; nothing writable; from ABI 6 no
    signal and no abstract Unix socket outside its own domain (the proxy, the spawner). The ABI (0: this kernel has no
    Landlock - the user of its own and the filter stay)."""
    import ctypes
    import stat
    libc = libc or ctypes.CDLL(None, use_errno=True)
    abi = libc.syscall(444, None, ctypes.c_size_t(0), 1)  # LANDLOCK_CREATE_RULESET_VERSION
    if abi < 1:
        return 0
    handled = ((1 << 13) - 1) | (1 << 13 if abi >= 2 else 0) | (1 << 14 if abi >= 3 else 0) | \
        (1 << 15 if abi >= 5 else 0)
    scopes = 0x3 if abi >= 6 else 0  # LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET, LANDLOCK_SCOPE_SIGNAL
    attr = struct.pack("QQQ", handled, 0, scopes)
    ruleset = libc.syscall(444, ctypes.c_char_p(attr), ctypes.c_size_t(len(attr) if scopes else 8), 0)
    if ruleset < 0:
        raise OSError(ctypes.get_errno(), "Landlock: no ruleset")
    try:
        for path in ("/usr", "/lib", "/lib64", "/lib32", "/libx32", "/bin", "/sbin", "/etc/ld.so.cache", str(extras),
                     str(script), *interpreter_parts()):
            try:
                fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
            except OSError:
                continue
            try:
                allowed = LL_READ if stat.S_ISDIR(os.fstat(fd).st_mode) else LL_READ_FILE
                if libc.syscall(445, ruleset, 1, ctypes.c_char_p(struct.pack("=Qi", allowed, fd)), 0) < 0:
                    raise OSError(ctypes.get_errno(), f"Landlock: no rule for {path}")
            finally:
                os.close(fd)
        if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
            raise OSError(ctypes.get_errno(), "no_new_privs")
        if libc.syscall(446, ruleset, 0) < 0:
            raise OSError(ctypes.get_errno(), "Landlock: not restricted")
    finally:
        os.close(ruleset)
    return abi


class Stream:
    """One request stream: its socket pair end to the proxy, what waits for it, the answer's parser, the frames."""

    def __init__(self, sid, sock, info):
        self.sid, self.sock, self.info = sid, sock, info
        self.out = bytearray()
        self.body = BodyCheck(info["length"])
        self.parser = ResponseParser(info["method"])
        self.request_ended = False
        self.headers_sent = False
        self.done = False
        self.frames = {"request": [], "response": []}
        self.reset = None


class Flow:
    """One QUIC connection of the agent's programs."""

    def __init__(self, number, first, packet):
        self.number, self.version, self.dcid, self.scid = number, packet["version"], packet["dcid"], packet["scid"]
        self.kept = [first]
        self.assembler = HelloAssembler()
        self.state = "hello"
        self.quic = self.h3 = None
        self.streams = {}
        self.since = time.monotonic()
        self.held = 0  # bytes of its request bodies waiting for the proxy


class Gateway:
    """The loop: the channel's messages, the streams' sockets, QUIC's timers - one thread, nothing blocks."""

    def __init__(self, channel, setup, modules):
        self.channel, self.setup, self.m = channel, setup, modules
        self.flows, self.by_sock = {}, {}
        self.held = 0  # bytes of all request bodies waiting for the proxy
        self.key = modules["serialization"].load_pem_private_key(setup["key"].encode(), password=None)

    def post(self, kind, fields, payload=b"", fd=None):
        """One message to the proxy. One too large for the channel (MESSAGE_LIMIT, or what the socket takes: EMSGSIZE)
        goes without its frames ("frames_cut"); one that cannot go at all is left - never the gateway's end (review
        0.2.84 M3: an uncaught EMSGSIZE ended it, and three ends switch QUIC off for the run)."""
        message = pack(kind, fields, payload)
        for attempt in range(2):
            if len(message) > MESSAGE_LIMIT - 4096 or attempt:
                if "frames" not in fields:
                    return False
                fields = {**fields, "frames": {"request": [], "response": []}, "frames_cut": True}
                message = pack(kind, fields, payload)
            try:
                if fd is None:
                    self.channel.sendall(message) if self.channel.type == socket.SOCK_STREAM else \
                        self.channel.send(message)
                else:
                    socket.send_fds(self.channel, [message], [fd])
                return True
            except OSError as exc:
                if exc.errno != errno.EMSGSIZE:
                    return False  # (the proxy's end is gone: the loop sees that on its next read)
        return False

    def hold(self, flow, stream, data):
        """DATA to go to the proxy on STREAM, counted against the caps."""
        stream.out += data
        flow.held += len(data)
        self.held += len(data)

    def release(self, flow, stream, size):
        del stream.out[:size]
        flow.held -= size
        self.held -= size

    # -- a flow's first packets: the ClientHello --

    def datagram(self, number, data):
        flow = self.flows.get(number)
        if flow is None:
            packets = long_packets(data)
            if not packets or packets[0]["kind"] != "initial" or len(self.flows) >= QUIC_FLOWS:
                return self.post("c", {"flow": number, "reason": "not a QUIC connection the gateway takes"})
            flow = self.flows[number] = Flow(number, data, packets[0])
            return self.hello(flow, data)
        if flow.state == "hello":
            if len(flow.kept) >= HELLO_DATAGRAMS:
                return self.end(flow, "no whole ClientHello in its first datagrams")
            flow.kept.append(data)
            return self.hello(flow, data)
        if flow.state == "asking":
            if len(flow.kept) < HELLO_DATAGRAMS:
                flow.kept.append(data)
            return None
        if flow.state == "open":
            flow.quic.receive_datagram(data, ("192.0.2.1", 443), time.monotonic())
            self.pump(flow)
        return None

    def hello(self, flow, data):
        crypto = self.m["CryptoPair"]()
        crypto.setup_initial(flow.dcid, is_client=False, version=flow.version)
        try:
            for packet in long_packets(data):
                if packet["kind"] != "initial" or packet["dcid"] != flow.dcid:
                    continue
                raw = bytes(data[packet["start"]:packet["end"]])
                _, payload, _ = crypto.decrypt_packet(raw, packet["pn_offset"] - packet["start"], 0)
                hello = flow.assembler.add_frames(payload)
                if hello is not None:
                    flow.state = "asking"
                    return self.post("h", {"flow": flow.number, "version": flow.version, "dcid": flow.dcid.hex()},
                                     hello)
        except Exception as exc:  # noqa: BLE001 - what does not decrypt or parse is no connection to answer
            return self.end(flow, f"no ClientHello: {type(exc).__name__}: {exc}")
        return None

    def end(self, flow, reason):
        self.flows.pop(flow.number, None)
        for stream in list(flow.streams.values()):
            self.close_stream(flow, stream, H3_REQUEST_CANCELLED)
        self.post("c", {"flow": flow.number, "reason": reason})

    # -- admitted: the server connection --

    def admit(self, fields):
        flow = self.flows.get(fields.get("flow"))
        if flow is None or flow.state != "asking":
            return
        m = self.m
        configuration = m["QuicConfiguration"](
            is_client=False, alpn_protocols=list(m["H3_ALPN"]), idle_timeout=QUIC_IDLE, max_data=CONNECTION_WINDOW,
            max_stream_data=STREAM_WINDOW, max_datagram_frame_size=None)
        configuration.certificate = m["x509"].load_pem_x509_certificate(fields["certificate"].encode())
        configuration.private_key = self.key
        quic = m["QuicConnection"](configuration=configuration, original_destination_connection_id=flow.dcid)
        quic._local_max_streams_bidi.value = QUIC_STREAMS  # (aioquic has no setting of its own for it)
        quic._local_max_streams_uni.value = 8
        flow.quic, flow.h3 = quic, m["H3Connection"](quic, enable_webtransport=False)
        flow.state = "open"
        kept, flow.kept = flow.kept, []
        for data in kept:
            quic.receive_datagram(data, ("192.0.2.1", 443), time.monotonic())
        self.pump(flow)

    def refuse(self, fields):
        flow = self.flows.pop(fields.get("flow"), None)
        if flow is not None:
            for stream in list(flow.streams.values()):
                self.close_stream(flow, stream, H3_REQUEST_CANCELLED)
            if flow.quic is not None:  # (dropped while open: the kill switch, a revoke)
                flow.quic.close(error_code=0x0, reason_phrase="closed by sandbox-ai")
                self.send_out(flow)
            else:  # (refused at its admission: closed at once, the program falls back to TCP - review 0.2.84 L1)
                with_contextlib_suppress(lambda: self.close_refused(flow))

    def close_refused(self, flow):
        crypto = self.m["CryptoPair"]()
        crypto.setup_initial(flow.dcid, is_client=False, version=flow.version)
        self.post("o", {"flow": flow.number}, close_initial(flow.version, flow.dcid, flow.scid,
                                                            "refused by sandbox-ai: use HTTPS over TCP", crypto))

    # -- QUIC and HTTP/3 events --

    def pump(self, flow):
        """Handle what QUIC has for FLOW, send what it has to send."""
        m = self.m
        while flow.quic is not None:
            event = flow.quic.next_event()
            if event is None:
                break
            if isinstance(event, m["ConnectionTerminated"]):
                self.send_out(flow)
                self.end(flow, f"closed ({event.error_code:#x})")
                return
            if isinstance(event, m["StreamReset"]):
                stream = flow.streams.get(event.stream_id)
                if stream is not None:
                    stream.reset = event.error_code
                    self.close_stream(flow, stream, None)
            try:
                h3_events = flow.h3.handle_event(event)
            except Exception as exc:  # noqa: BLE001 - aioquic closes the connection on a protocol error itself
                self.end(flow, f"HTTP/3 error: {type(exc).__name__}")
                return
            for h3_event in h3_events:
                if isinstance(h3_event, m["HeadersReceived"]):
                    self.headers(flow, h3_event)
                elif isinstance(h3_event, m["DataReceived"]):
                    self.data(flow, h3_event)
        self.send_out(flow)

    def send_out(self, flow):
        if flow.quic is None:
            return
        for data, _ in flow.quic.datagrams_to_send(time.monotonic()):
            self.post("o", {"flow": flow.number}, data)

    def headers(self, flow, event):
        stream = flow.streams.get(event.stream_id)
        if stream is not None:  # trailers: recorded, not handed over (an HTTP/1.1 request carries none here)
            if len(stream.frames["request"]) <= FRAMES_KEPT:
                stream.frames["request"].append({"type": "HEADERS", "trailers": True,
                                                 "headers": printable_headers(event.headers)})
            if event.stream_ended:
                self.request_end(flow, stream)
            return
        if event.stream_id % 4 != 0:
            return
        frames = [{"type": "HEADERS", "headers": printable_headers(event.headers)}]
        try:
            head, info = request_head(event.headers, event.stream_ended)
        except Refused as exc:
            flow.quic.reset_stream(event.stream_id, H3_MESSAGE_ERROR)
            with_contextlib_suppress(lambda: flow.quic.stop_stream(event.stream_id, H3_MESSAGE_ERROR))
            self.post("e", {"flow": flow.number, "stream": event.stream_id, "refused": str(exc),
                            "frames": {"request": frames, "response": []}, "reset": H3_MESSAGE_ERROR})
            return
        try:
            mine, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        except OSError as exc:  # (no descriptor left: this request is refused, the gateway goes on)
            with_contextlib_suppress(lambda: flow.quic.reset_stream(event.stream_id, H3_EXCESSIVE_LOAD))
            with_contextlib_suppress(lambda: flow.quic.stop_stream(event.stream_id, H3_EXCESSIVE_LOAD))
            self.post("e", {"flow": flow.number, "stream": event.stream_id, "refused": f"no socket pair: {exc}",
                            "frames": {"request": frames, "response": []}, "reset": H3_EXCESSIVE_LOAD})
            return
        mine.setblocking(False)
        stream = flow.streams[event.stream_id] = Stream(event.stream_id, mine, info)
        stream.frames["request"] = frames
        self.hold(flow, stream, head)
        self.by_sock[mine.fileno()] = (flow, stream)
        self.post("s", {"flow": flow.number, "stream": event.stream_id, "frames": frames, **info}, fd=theirs.fileno())
        theirs.close()
        if event.stream_ended:
            self.request_end(flow, stream)

    def data(self, flow, event):
        stream = flow.streams.get(event.stream_id)
        if stream is None:
            return
        try:
            if event.data:
                stream.body.add(event.data)
                if len(stream.frames["request"]) <= FRAMES_KEPT:
                    stream.frames["request"].append({"type": "DATA", "size": len(event.data)})
                self.hold(flow, stream, chunk(event.data) if stream.info["chunked"] else event.data)
                if len(stream.out) > STREAM_BUFFER:
                    raise Refused("a request body the proxy does not take fast enough")
                if flow.held > CONNECTION_BUFFER or self.held > GATEWAY_BUFFER:
                    raise Refused("request bodies the proxy does not take fast enough (all of the connection's, or "
                                  "of every connection, together)")
            if event.stream_ended:
                self.request_end(flow, stream)
        except Refused as exc:
            stream.refused = str(exc)
            self.close_stream(flow, stream, H3_MESSAGE_ERROR if "content-length" in str(exc) else H3_EXCESSIVE_LOAD)

    def request_end(self, flow, stream):
        if stream.request_ended:
            return
        stream.request_ended = True
        try:
            stream.body.end()
        except Refused as exc:
            stream.refused = str(exc)
            self.close_stream(flow, stream, H3_MESSAGE_ERROR)
            return
        if stream.info["chunked"]:
            self.hold(flow, stream, LAST_CHUNK)

    # -- the streams' sockets --

    def readable(self, sock):
        flow, stream = self.by_sock.get(sock.fileno(), (None, None))
        if stream is None:
            return
        try:
            data = sock.recv(65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        for event in stream.parser.feed(data):
            self.answer(flow, stream, event)
        if not data and not stream.done:
            self.close_stream(flow, stream, H3_INTERNAL_ERROR)
        self.send_out(flow)

    def answer(self, flow, stream, event):
        h3 = flow.h3
        if stream.done:
            return
        if event[0] in ("interim", "headers"):
            h3.send_headers(stream.sid, event[1], end_stream=False)
            stream.headers_sent = stream.headers_sent or event[0] == "headers"
            stream.frames["response"].append({"type": "HEADERS", "headers": printable_headers(event[1])})
        elif event[0] == "data":
            h3.send_data(stream.sid, event[1], end_stream=False)
            frames = stream.frames["response"]
            if len(frames) < 1000:
                frames.append({"type": "DATA", "size": len(event[1])})
        elif event[0] == "end":
            h3.send_data(stream.sid, b"", end_stream=True)
            self.close_stream(flow, stream, None)
        else:  # ("error", reason): the answer could not be read
            stream.refused = event[1]
            self.close_stream(flow, stream, H3_INTERNAL_ERROR)

    def writable(self, sock):
        flow, stream = self.by_sock.get(sock.fileno(), (None, None))
        if stream is None or not stream.out:
            return
        try:
            sent = sock.send(stream.out[:65536])
        except BlockingIOError:
            return
        except OSError:
            self.close_stream(flow, stream, H3_REQUEST_CANCELLED)
            return
        self.release(flow, stream, sent)

    def close_stream(self, flow, stream, code):
        """The end of STREAM; CODE: reset it with that error (None: it ended as it should)."""
        if stream.done:
            return
        stream.done = True
        if code is not None and flow.quic is not None:
            with_contextlib_suppress(lambda: flow.quic.reset_stream(stream.sid, code))
            with_contextlib_suppress(lambda: flow.quic.stop_stream(stream.sid, code))
            stream.reset = stream.reset if stream.reset is not None else code
        self.release(flow, stream, len(stream.out))
        self.by_sock.pop(stream.sock.fileno(), None)
        with_contextlib_suppress(stream.sock.close)
        flow.streams.pop(stream.sid, None)
        self.post("e", {"flow": flow.number, "stream": stream.sid, "frames": stream.frames,
                        **({"reset": stream.reset} if stream.reset is not None else {}),
                        **({"refused": stream.refused} if getattr(stream, "refused", None) else {})})

    @staticmethod
    def waiting(flow, stream):
        """The bytes of STREAM's answer aioquic holds (it buffers what it was given without a bound)."""
        try:
            return len(flow.quic._streams[stream.sid].sender._buffer)
        except (AttributeError, KeyError):
            return 0

    def sending_room(self, flow, stream, flow_waiting=0, all_waiting=0):
        """Whether QUIC has room for more of STREAM's answer: its own, its connection's (FLOW_WAITING) and every
        connection's (ALL_WAITING) answers waiting below their caps."""
        return self.waiting(flow, stream) < SEND_BUFFER and flow_waiting < CONNECTION_SEND and \
            all_waiting < GATEWAY_SEND

    def run(self):
        while True:
            now = time.monotonic()
            timers = [flow.quic.get_timer() for flow in self.flows.values() if flow.quic is not None]
            timers = [t for t in timers if t is not None]
            hello_old = [f for f in self.flows.values() if f.state != "open" and now - f.since > 10]
            for flow in hello_old:  # (a ClientHello never whole, an answer of the proxy never come)
                self.end(flow, "no ClientHello or admission in 10 s")
            wait = max(0.0, min(timers) - now) if timers else 1.0
            pairs = list(self.by_sock.values())
            waiting = {}
            for flow, stream in pairs:
                waiting[flow.number] = waiting.get(flow.number, 0) + self.waiting(flow, stream)
            everything = sum(waiting.values())
            reads, writes, socks = [self.channel.fileno()], [], {}
            for flow, stream in pairs:
                socks[stream.sock.fileno()] = stream.sock
                if stream.out:
                    writes.append(stream.sock.fileno())
                if self.sending_room(flow, stream, waiting[flow.number], everything):
                    reads.append(stream.sock.fileno())
            ready_r, ready_w = wait_ready(reads, writes, min(wait, 1.0))
            if self.channel.fileno() in ready_r:
                message = receive(self.channel)
                if message is None:
                    return 0
                kind, fields, payload, _ = message
                try:
                    if kind == "d":
                        self.datagram(fields["flow"], payload)
                    elif kind == "a":
                        self.admit(fields)
                    elif kind == "r":
                        self.refuse(fields)
                except Exception as exc:  # noqa: BLE001 - one flow's trouble ends that flow, never the gateway
                    self.fail(fields.get("flow"), exc)
            for fd in ready_w:
                if fd in socks:
                    self.guarded(self.writable, socks[fd])
            for fd in ready_r:
                if fd in socks:
                    self.guarded(self.readable, socks[fd])
            now = time.monotonic()
            for flow in list(self.flows.values()):
                if flow.quic is not None:
                    try:
                        timer = flow.quic.get_timer()
                        if timer is not None and timer <= now:
                            flow.quic.handle_timer(now)
                        self.pump(flow)
                    except Exception as exc:  # noqa: BLE001
                        self.fail(flow.number, exc)

    def guarded(self, call, sock):
        """CALL(SOCK) for one stream's socket; what goes wrong ends that stream's connection, not the gateway."""
        flow, _ = self.by_sock.get(sock.fileno(), (None, None))
        try:
            call(sock)
        except Exception as exc:  # noqa: BLE001
            self.fail(flow.number if flow is not None else None, exc)

    def fail(self, number, exc):
        flow = self.flows.get(number) if isinstance(number, int) else None
        if flow is not None:
            with_contextlib_suppress(lambda: self.end(flow, f"gateway error: {type(exc).__name__}"))


def wait_ready(reads, writes, timeout):
    """(readable, writable): the descriptors of READS and WRITES ready within TIMEOUT s - poll(), which takes any
    descriptor (select() fails at 1024 and above: review 0.2.84 M3)."""
    poller = select.poll()
    for fd in set(reads) | set(writes):
        poller.register(fd, (select.POLLIN if fd in reads else 0) | (select.POLLOUT if fd in writes else 0))
    readable, writable = [], []
    for fd, events in poller.poll(max(0, int(timeout * 1000))):
        if events & (select.POLLIN | select.POLLHUP | select.POLLERR) and fd in reads:
            readable.append(fd)
        if events & (select.POLLOUT | select.POLLERR) and fd in writes:
            writable.append(fd)
    return readable, writable


def with_contextlib_suppress(call):
    try:
        call()
    except Exception:  # noqa: BLE001 - a stream already gone
        pass


def modules():
    """aioquic and cryptography, from the folder main() put on sys.path."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    from aioquic.h3.connection import H3_ALPN, H3Connection
    from aioquic.h3.events import DataReceived, HeadersReceived
    from aioquic.quic.configuration import QuicConfiguration
    from aioquic.quic.connection import QuicConnection
    from aioquic.quic.crypto import CryptoPair
    from aioquic.quic.events import ConnectionTerminated, StreamReset
    return {"x509": x509, "serialization": serialization, "H3_ALPN": H3_ALPN, "H3Connection": H3Connection,
            "DataReceived": DataReceived, "HeadersReceived": HeadersReceived, "QuicConfiguration": QuicConfiguration,
            "QuicConnection": QuicConnection, "CryptoPair": CryptoPair, "ConnectionTerminated": ConnectionTerminated,
            "StreamReset": StreamReset}


def more_files():
    """The soft limit of open files raised (a socket pair per request stream; poll() takes any descriptor)."""
    import resource
    hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
    wanted = 16384 if hard == resource.RLIM_INFINITY else min(hard, 16384)
    with_contextlib_suppress(lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (wanted, hard)))


def spawn(argv):
    """`spawn CONTROL_FD EXTRAS UID` (review 0.2.84 H2): started by the proxy as root, before it gives that up. Becomes
    UID for good (become), takes the filter the proxy sends first ({"filter"}: refused without one), confines itself
    (confine) and answers "+" {"uid", "landlock"}; then starts one gateway for each "n" the proxy sends with the
    descriptor of the gateway's channel ("p" {"pid"} back), ends one on "k" {"pid"} - the proxy, another user, may not
    signal it -, and ends them all and itself when the proxy's end closes. It holds nothing of the proxy's but that."""
    if len(argv) != 3 or not argv[0].isdigit() or not os.path.isabs(argv[1]) or not argv[2].isdigit():
        print("sandbox-ai quic gateway: started by the connection proxy only", file=sys.stderr)
        return 2
    import subprocess
    sys.dont_write_bytecode = True
    control, extras, uid = socket.socket(fileno=int(argv[0])), argv[1], int(argv[2])
    message = receive(control)
    if message is None or message[0] != "s":
        return 1
    script = os.path.abspath(__file__)
    try:
        if not message[1].get("filter"):
            raise OSError(errno.EPERM, "no system call filter for the gateway on this machine")
        become(uid)
        more_files()
        harden(bytes.fromhex(message[1]["filter"]))
        abi = confine(extras, script)
    except OSError as exc:
        control.send(pack("!", {"error": str(exc)}))
        return 1
    control.send(pack("+", {"uid": os.getuid(), "landlock": abi}))
    children = {}
    try:
        while True:
            for pid, child in list(children.items()):
                if child.poll() is not None:
                    del children[pid]
            if control.fileno() not in wait_ready([control.fileno()], [], 1.0)[0]:
                continue
            message = receive(control, fds=1)
            if message is None:
                return 0
            kind, fields, _, fds = message
            if kind == "n" and len(fds) == 1:
                try:
                    child = subprocess.Popen([sys.executable, "-I", "-S", script, str(fds[0]), extras],
                                             pass_fds=(fds[0],), cwd="/", env={"PATH": "/usr/bin:/bin",
                                                                               "LANG": "C.UTF-8"})
                    children[child.pid] = child
                    control.send(pack("p", {"pid": child.pid}))
                except OSError as exc:
                    control.send(pack("!", {"error": f"the gateway did not start: {exc}"}))
            elif kind == "k" and fields.get("pid") in children:
                with_contextlib_suppress(children[fields["pid"]].kill)
            for fd in fds:
                with_contextlib_suppress(lambda: os.close(fd))
    finally:
        for child in children.values():
            with_contextlib_suppress(child.kill)


def main(argv):
    """CHANNEL_FD EXTRAS: the channel to the proxy, the folder of the third-party parts. The proxy's first message is
    the setup: {"key": the leaf key (PEM), "filter": the seccomp program (hex)}. `spawn ...`: the spawner (spawn)."""
    if argv[:1] == ["spawn"]:
        return spawn(argv[1:])
    if len(argv) != 2 or not argv[0].isdigit() or not os.path.isabs(argv[1]):
        print("sandbox-ai quic gateway: started by the connection proxy only", file=sys.stderr)
        return 2
    sys.dont_write_bytecode = True
    channel = socket.socket(fileno=int(argv[0]))
    message = receive(channel)
    if message is None or message[0] != "s":
        return 1
    setup = message[1]
    if not setup.get("filter"):  # (it parses what the agent sends: never without its own filter - review 0.2.84 M1)
        channel.send(pack("!", {"error": "no system call filter for the gateway on this machine"}))
        return 1
    more_files()
    harden(bytes.fromhex(setup["filter"]))
    sys.path.append(argv[1])
    try:
        found = modules()
        abi = confine(argv[1], os.path.abspath(__file__))  # (after the imports: nothing but those parts to read)
    except Exception as exc:  # noqa: BLE001 - parts missing or for another Python: said, and the proxy stops QUIC
        channel.send(pack("!", {"error": f"{type(exc).__name__}: {exc}"}))
        return 1
    channel.send(pack("+", {"ready": True, "uid": os.getuid(), "landlock": abi}))
    return Gateway(channel, setup, found).run()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
