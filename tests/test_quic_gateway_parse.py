"""The HTTP/3 gateway's own parsing (sandbox/quic_gateway.py, 0.2.84), standard library alone (no aioquic needed):
what a QUIC Initial is (the first datagram of a connection: long header, version 1 or 2, type Initial, at least 1200
bytes), the coalesced packets of one datagram (the zero padding after the last one skipped), the ClientHello put
together from CRYPTO frames that may come in two datagrams (X25519MLKEM768), and the strict translation of an HTTP/3
request into HTTP/1.1 for the proxy's exchange (and of the answer back): whatever a server could read differently is
refused - CR, LF or NUL, upper-case names, connection-specific headers, an :authority that is not the Host, a
content-length that does not hold, extended CONNECT."""
import importlib.util
from pathlib import Path
import struct

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("quic_gateway_for_parse", ROOT / "sandbox/quic_gateway.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

V1, V2 = 0x00000001, 0x6B3343CF


def varint(value):
    if value < 0x40:
        return bytes([value])
    if value < 0x4000:
        return struct.pack("!H", value | 0x4000)
    return struct.pack("!I", value | 0x80000000)


def long_packet(version=V1, kind="initial", dcid=b"\x11" * 8, scid=b"\x22" * 4, payload=b"\x00" * 1180, token=b""):
    types = {V1: {"initial": 0, "0rtt": 1, "handshake": 2, "retry": 3},
             V2: {"initial": 1, "0rtt": 2, "handshake": 3, "retry": 0}}[version]
    first = 0xC0 | (types[kind] << 4) | 0x03
    head = bytes([first]) + struct.pack("!I", version) + bytes([len(dcid)]) + dcid + bytes([len(scid)]) + scid
    if kind == "initial":
        head += varint(len(token)) + token
    return head + varint(len(payload) + 4) + b"\x00\x00\x00\x01" + payload


def test_an_initial_of_version_1_and_2():
    for version in (V1, V2):
        found = g.quic_initial(long_packet(version))
        assert found == {"version": version, "dcid": "11" * 8, "scid": "22" * 4}


def test_what_is_no_initial():
    assert g.quic_initial(long_packet(kind="handshake")) is None
    assert g.quic_initial(long_packet(V2, kind="handshake")) is None
    assert g.quic_initial(long_packet(payload=b"\x00" * 100)) is None  # (under 1200 bytes)
    assert g.quic_initial(b"\x40" + b"\x00" * 1300) is None  # (a short header)
    assert g.quic_initial(b"\xc0\xff\x00\x00\x1d\x08" + b"\x11" * 8 + b"\x00" * 1300) is None  # (a draft version)
    assert g.quic_initial(b"\xc0\x00\x00\x00\x01\x30" + b"\x00" * 1300) is None  # (a DCID longer than 20 bytes)
    assert g.quic_initial(b"") is None and g.quic_initial(b"\xc3\x00") is None


def test_coalesced_packets_and_the_padding_after_them():
    one = long_packet(payload=b"\x01" * 300)
    two = long_packet(kind="handshake", payload=b"\x02" * 100)
    found = g.long_packets(one + two + b"\x00" * 500)
    assert [(p["kind"], p["end"] - p["start"]) for p in found] == [("initial", len(one)), ("handshake", len(two))]
    assert g.long_packets(one[:-10]) == []  # (a length beyond the datagram: nothing of it)
    assert [p["kind"] for p in g.long_packets(one + b"\x40junk")] == ["initial"]  # (a short header ends it)


def crypto_frame(offset, data):
    return b"\x06" + varint(offset) + varint(len(data)) + data


def client_hello(size=1800):
    body = b"\x03\x03" + b"\x00" * (size - 2)
    return b"\x01" + len(body).to_bytes(3, "big") + body


def test_the_client_hello_from_crypto_frames_of_two_packets():
    hello = client_hello()
    first = b"\x00\x00" + crypto_frame(0, hello[:1000]) + b"\x01" + b"\x00" * 50
    second = crypto_frame(1000, hello[1000:]) + b"\x00" * 200
    assembler = g.HelloAssembler()
    assert assembler.add_frames(first) is None
    assert assembler.add_frames(second) == hello
    # (out of order the same; the same bytes twice do no harm)
    again = g.HelloAssembler()
    assert again.add_frames(second) is None and again.add_frames(second) is None
    assert again.add_frames(first) == hello


def test_the_client_hello_refuses_junk_frames_and_giants():
    with pytest.raises(ValueError):
        g.HelloAssembler().add_frames(b"\x08\x00\x00")  # (a STREAM frame in an Initial)
    with pytest.raises(ValueError):
        g.HelloAssembler().add_frames(crypto_frame(0, b"\x02\x00\x00\x04abcd"))  # (not a ClientHello)
    with pytest.raises(ValueError):
        g.HelloAssembler().add_frames(crypto_frame(0, b"\x01\x02\x00\x00" + b"\x00" * 10))  # (over 64 KiB announced)
    with pytest.raises(ValueError):
        g.HelloAssembler().add_frames(crypto_frame(70000, b"x"))


def test_the_hello_as_a_tls_record_for_the_proxys_gates():
    hello = client_hello(300)
    record = g.tls_record(hello)
    assert record[:3] == b"\x16\x03\x01" and int.from_bytes(record[3:5], "big") == len(hello)
    assert record[5:] == hello


H = [(b":method", b"GET"), (b":scheme", b"https"), (b":authority", b"example.org"), (b":path", b"/x?y=1")]


def test_a_plain_get_becomes_http_1_1():
    head, info = g.request_head(H + [(b"accept", b"*/*"), (b"cookie", b"a=1"), (b"cookie", b"b=2")], ended=True)
    assert head == (b"GET /x?y=1 HTTP/1.1\r\nHost: example.org\r\naccept: */*\r\ncookie: a=1; b=2\r\n"
                    b"content-length: 0\r\n\r\n")
    assert info == {"method": "GET", "authority": "example.org", "path": "/x?y=1", "length": 0, "chunked": False}


def test_a_body_of_known_and_unknown_length():
    head, info = g.request_head(H[:0] + [(b":method", b"POST")] + H[1:] + [(b"content-length", b"5")], ended=False)
    assert b"content-length: 5\r\n" in head and info["length"] == 5 and not info["chunked"]
    head, info = g.request_head([(b":method", b"POST")] + H[1:], ended=False)
    assert b"transfer-encoding: chunked\r\n" in head and info["chunked"] and info["length"] is None
    assert g.chunk(b"hello") == b"5\r\nhello\r\n" and g.chunk(b"") == b"" and g.LAST_CHUNK == b"0\r\n\r\n"


@pytest.mark.parametrize("headers", [
    H + [(b"x-a", b"1\r\nx-b: 2")], H + [(b"x-a", b"a\nb")], H + [(b"x-a", b"a\x00b")], H + [(b"x-\r", b"1")],
    H + [(b"X-Upper", b"1")], H + [(b"connection", b"close")], H + [(b"keep-alive", b"1")],
    H + [(b"transfer-encoding", b"chunked")], H + [(b"upgrade", b"websocket")], H + [(b"proxy-connection", b"x")],
    H + [(b"te", b"gzip")], H + [(b"host", b"other.example")], H + [(b"content-length", b"1"), (b"content-length", b"2")],
    H + [(b"content-length", b"-1")], H + [(b"content-length", b"1 ")],
    H[1:], H[:3], [(b":method", b"GET"), (b":method", b"GET")] + H[1:], H + [(b":method", b"GET")],
    [(b"accept", b"x")] + H, H + [(b":protocol", b"websocket")], H + [(b":status", b"200")],
    [(b":method", b"CONNECT"), (b":authority", b"example.org:443")],
    [(b":method", b"GET"), (b":scheme", b"http")] + H[2:], [(b":method", b"G T")] + H[1:],
    [(b":method", b"GET"), (b":scheme", b"https"), (b":authority", b"exa mple.org"), (b":path", b"/")],
    [(b":method", b"GET"), (b":scheme", b"https"), (b":authority", b"example.org"), (b":path", b"x")],
    [(b":method", b"GET"), (b":scheme", b"https"), (b":authority", b"example.org"), (b":path", b"/a b")],
    [(b":method", b"GET"), (b":scheme", b"https"), (b":authority", b"user@example.org"), (b":path", b"/")],
    H + [(b"", b"x")], H + [(b"x a", b"1")], H + [(b"x-a", b" padded")],
])
def test_what_a_server_could_read_differently_is_refused(headers):
    with pytest.raises(g.Refused):
        g.request_head(headers, ended=True)


def test_te_trailers_and_a_host_that_is_the_authority_pass():
    head, _ = g.request_head(H + [(b"te", b"trailers"), (b"host", b"example.org")], ended=True)
    assert head.count(b"Host:") == 1 and b"te: trailers" in head


def test_a_body_that_does_not_hold_its_length():
    body = g.BodyCheck(5)
    body.add(b"abc")
    with pytest.raises(g.Refused):
        body.add(b"def")
    short = g.BodyCheck(5)
    short.add(b"abc")
    with pytest.raises(g.Refused):
        short.end()
    none = g.BodyCheck(0)
    with pytest.raises(g.Refused):  # (GET with content-length 0, then DATA)
        none.add(b"x")


def answer(data, method="GET", chunk_size=None):
    parser = g.ResponseParser(method)
    events = []
    pieces = [data] if chunk_size is None else [data[i:i + chunk_size] for i in range(0, len(data), chunk_size)]
    for piece in pieces:
        events += parser.feed(piece)
    events += parser.feed(b"")  # (the proxy closed its side)
    return events


def test_an_answer_with_length_chunked_and_until_close():
    for size in (None, 1, 7):
        events = answer(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: keep-alive\r\nX-A: 1\r\n\r\nhello",
                        chunk_size=size)
        assert events[0] == ("headers", [(b":status", b"200"), (b"content-length", b"5"), (b"x-a", b"1")])
        assert b"".join(e[1] for e in events if e[0] == "data") == b"hello" and events[-1] == ("end",)
        events = answer(b"HTTP/1.1 201 Created\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n2;x=1\r\nde\r\n0\r\n"
                        b"\r\n", chunk_size=size)
        assert events[0] == ("headers", [(b":status", b"201")])
        assert b"".join(e[1] for e in events if e[0] == "data") == b"abcde" and events[-1] == ("end",)
    events = answer(b"HTTP/1.1 200 OK\r\n\r\nuntil the end")
    assert b"".join(e[1] for e in events if e[0] == "data") == b"until the end" and events[-1] == ("end",)


def test_interim_answers_and_bodies_that_are_none():
    events = answer(b"HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 103 Early Hints\r\nLink: </a>\r\n\r\n"
                    b"HTTP/1.1 204 No Content\r\nContent-Length: 3\r\n\r\n")
    assert events == [("interim", [(b":status", b"100")]), ("interim", [(b":status", b"103"), (b"link", b"</a>")]),
                      ("headers", [(b":status", b"204"), (b"content-length", b"3")]), ("end",)]
    assert answer(b"HTTP/1.1 304 Not Modified\r\nContent-Length: 9\r\n\r\n")[-1] == ("end",)
    events = answer(b"HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\n", method="HEAD")
    assert events[-1] == ("end",) and not [e for e in events if e[0] == "data"]


def test_an_answer_cut_short_or_malformed_is_an_error():
    assert answer(b"HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\nabc")[-1][0] == "error"
    assert answer(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\n")[-1][0] == "error"
    assert answer(b"garbage\r\n\r\n")[-1][0] == "error"
    assert answer(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: x\r\n\r\n")[-1][0] == "error"


def test_hop_by_hop_headers_of_the_answer_are_dropped():
    events = answer(b"HTTP/1.1 200 OK\r\nConnection: x-secret, close\r\nX-Secret: 1\r\nKeep-Alive: 5\r\n"
                    b"Upgrade: h2\r\nProxy-Connection: x\r\nTE: trailers\r\nTrailer: x\r\nContent-Length: 0\r\n\r\n")
    assert events[0] == ("headers", [(b":status", b"200"), (b"content-length", b"0")])


def test_the_varint_and_the_refusing_initial_of_a_refused_flow():
    """Review of 0.2.84 (L1): a refused flow gets a server Initial with a CONNECTION_CLOSE at once (close_initial;
    here with a stand-in for aioquic's CryptoPair that leaves the packet in the clear)."""
    assert [g.varint(v) for v in (0, 63, 64, 16383, 16384)] == [varint(v) for v in (0, 63, 64, 16383, 16384)]
    assert g.read_varint(g.varint(2 ** 40), 0) == (2 ** 40, 8)

    class Clear:
        def encrypt_packet(self, header, payload, number):
            return header + payload + b"\x00" * 16
    for version in (V1, V2):
        packet = g.close_initial(version, b"\x11" * 8, b"\x22" * 4, "refused", Clear())
        parsed = g.long_header(packet)
        assert parsed["kind"] == "initial" and parsed["dcid"] == b"\x22" * 4 and parsed["end"] == len(packet)
        payload = packet[parsed["pn_offset"] + 2:-16]
        assert payload[0] == 0x1C and payload[1] == g.CONNECTION_REFUSED and b"refused" in payload


# --- review of 0.2.84 (M3): what one program's QUIC connections may make the gateway hold ----------------------------

class FakeQuic:
    def __init__(self):
        self.resets, self._streams = [], {}

    def reset_stream(self, sid, code):
        self.resets.append((sid, code))

    def stop_stream(self, sid, code):
        pass


class Event:
    def __init__(self, stream_id, headers=None, data=b"", stream_ended=False):
        self.stream_id, self.headers, self.data, self.stream_ended = stream_id, headers, data, stream_ended


class NoKey:
    @staticmethod
    def load_pem_private_key(data, password=None):
        return None


@pytest.fixture
def gateway():
    import socket
    mine, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    theirs.setblocking(False)
    found = g.Gateway(mine, {"key": ""}, {"serialization": NoKey})
    found.proxy_end = theirs
    yield found
    for stream in [s for _, s in found.by_sock.values()]:
        stream.sock.close()
    mine.close()
    theirs.close()


def open_flow(gateway, number):
    flow = gateway.flows[number] = g.Flow(number, b"", {"version": V1, "dcid": b"\x11" * 8, "scid": b""})
    flow.quic, flow.state = FakeQuic(), "open"
    return flow


def post_request(gateway, flow, sid):
    gateway.headers(flow, Event(sid, [(b":method", b"POST"), (b":scheme", b"https"), (b":authority", b"example.test"),
                                      (b":path", b"/up")]))
    return flow.streams[sid]


def drain(sock):
    import socket
    with __import__("contextlib").suppress(BlockingIOError):
        while True:
            data, ancillary, _, _ = sock.recvmsg(1 << 20, socket.CMSG_SPACE(4))
            for level, kind, value in ancillary:
                if kind == socket.SCM_RIGHTS:
                    __import__("os").close(int.from_bytes(value[:4], "little"))


def test_a_connections_request_bodies_have_a_cap_of_their_own(gateway):
    flow = open_flow(gateway, 1)
    for sid in (0, 4, 8):
        post_request(gateway, flow, sid)
        drain(gateway.proxy_end)
        gateway.data(flow, Event(sid, data=b"x" * (3 << 20)))
        drain(gateway.proxy_end)
    assert (8, g.H3_EXCESSIVE_LOAD) in flow.quic.resets  # (the third crosses CONNECTION_BUFFER)
    assert sum(len(s.out) for s in flow.streams.values()) <= g.CONNECTION_BUFFER


def test_all_connections_request_bodies_have_a_cap_together(gateway, monkeypatch):
    monkeypatch.setattr(g, "GATEWAY_BUFFER", 5 << 20, raising=False)
    first, second = open_flow(gateway, 1), open_flow(gateway, 2)
    post_request(gateway, first, 0)
    gateway.data(first, Event(0, data=b"x" * (3 << 20)))
    post_request(gateway, second, 0)
    drain(gateway.proxy_end)
    gateway.data(second, Event(0, data=b"x" * (3 << 20)))
    drain(gateway.proxy_end)
    assert first.quic.resets == [] and second.quic.resets == [(0, g.H3_EXCESSIVE_LOAD)]


def test_a_requests_frames_are_recorded_up_to_1000(gateway):
    flow = open_flow(gateway, 1)
    stream = post_request(gateway, flow, 0)
    drain(gateway.proxy_end)
    for _ in range(1500):
        gateway.data(flow, Event(0, data=b"x"))
    assert len(stream.frames["request"]) <= 1001  # (the HEADERS frame and 1000 DATA frames)


def test_a_message_too_large_for_the_channel_is_cut_never_the_gateways_end(gateway):
    import socket
    gateway.channel.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)
    frames = {"request": [{"type": "HEADERS", "headers": [["x-big", "v" * 2000]] * 64}] * 3, "response": []}
    gateway.post("e", {"flow": 1, "stream": 0, "frames": frames})  # (an OSError, EMSGSIZE, ended the gateway)
    kind, fields, _ = g.unpack(gateway.proxy_end.recv(1 << 20))
    assert kind == "e" and fields["stream"] == 0 and fields.get("frames_cut") is True


def test_the_wait_takes_descriptors_above_1023():
    import os
    import socket
    mine, theirs = socket.socketpair()
    high = os.dup2(mine.fileno(), 1500)
    try:
        theirs.send(b"x")
        readable, writable = g.wait_ready([high], [high], 1.0)
        assert readable == [high] and writable == [high]
    finally:
        os.close(high)
        mine.close()
        theirs.close()
