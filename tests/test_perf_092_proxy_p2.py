"""Performance and RAM round before 0.2.92, area proxy, round 2 (docs/reviews/092/perf-proxy-p2.md): a gzip or
deflate request body unpacked once - by the canary search, for the secret guard too (SharedUnpack, SecretPlain) - with
the same findings, the same broken-stream handling and the same records as when each undid it for itself; and the DNS
stub's look at /etc/hosts, which parsed the whole file at every lookup for two seconds after each pin. Each guard counts
(unpack calls, bytes unpacked, parses), never a time."""
import base64
import gzip
import json
from pathlib import Path
import random
import sys
import types
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_egress_dlp import (API_TOKEN, PRIVATE_KEY, _records_redacted, rt, settings, world)  # noqa: E402,F401
from test_proxy import stop_what_tests_left  # noqa: E402,F401  (fixture)

CANARY = "CANARY-TOKEN-0123456789abcdef"
CANARIES = {"forms": [[CANARY, "c1", "plain"]], "block": True}


def counted_unpacks(monkeypatch):
    """[[unpacker, bytes it gave]]: every Unpacker fed from now on."""
    made, real = [], rt.Unpacker.feed

    def feed(self, payload):
        entry = next((item for item in made if item[0] is self), None)
        if entry is None:
            entry = [self, 0]
            made.append(entry)
        for plain in real(self, payload):
            entry[1] += len(plain)
            yield plain
    monkeypatch.setattr(rt.Unpacker, "feed", feed)
    return made


def json_body(rows=20000):
    rnd = random.Random(7)
    words = ["alpha", "beta", "gamma", "delta", "value", "name", "items"]
    return json.dumps({"rows": [{"id": i, "name": " ".join(rnd.choice(words) for _ in range(5))}
                                for i in range(rows)]}).encode()


# --- through the proxy: one unpack, the same records ---------------------------------------------------------------

def test_a_gzip_body_is_unpacked_once_for_the_canary_search_and_the_secret_guard(world, monkeypatch):  # noqa: F811
    """Each of both searches undid the body for itself: 2 MiB of JSON in gzip was unpacked twice (3 ms/MiB each).
    Now the canary search unpacks it and hands every step to the secret guard: one Unpacker, every byte once."""
    made = counted_unpacks(monkeypatch)
    world.start(canary=CANARIES)
    plain = json_body() + b' "key": "' + API_TOKEN.encode() + b'"'
    answer = world.send("paste.example", "/up", gzip.compress(plain), ["Content-Type: application/json",
                                                                         "Content-Encoding: gzip"])
    assert answer.startswith(b"HTTP/1.1 200"), answer[:200]
    assert world.secret(wait=5)["found"] == [{"id": "env:API_TOKEN", "kind": "value", "where": "body",
                                              "label": "the value of API_TOKEN (--secret-env)",
                                              "encoding": "plain+gzip"}]
    assert [count for _, count in made] == [len(plain)]  # (was two Unpackers of len(plain) each)


def records_of(world, monkeypatch, shared, body, headers, path):
    """(the agent's answer's status line, the request's record without its times) with the shared unpack or without."""
    if not shared:
        monkeypatch.setattr(rt, "secret_follow", lambda *_args, **_kw: None)
    answer = world.send("paste.example", path, body, headers)
    monkeypatch.undo()
    record = world.records(lambda r: r.get("url", "").endswith(path) and r.get("event") in ("http", "denied"),
                           wait=5)[-1]
    kept = {key: record.get(key) for key in ("event", "reason", "rule", "secret", "secret_error", "canary",
                                             "canary_unread", "decision")}
    return answer.split(b"\r\n", 1)[0], kept


def members(*texts):
    return b"".join(gzip.compress(text) for text in texts)


def raw_deflate(text):
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    return packer.compress(text) + packer.flush()


BODIES = {
    "value and shape": (gzip.compress(b"x" * 70000 + API_TOKEN.encode() + b" " + PRIVATE_KEY.encode()), "gzip"),
    "base64 of a shape": (gzip.compress(b"file=" + base64.b64encode(b"y" * 999 + PRIVATE_KEY.encode())), "gzip"),
    "behind zeros": (gzip.compress(b"\0" * (3 << 20) + PRIVATE_KEY.encode()), "gzip"),
    "members": (members(b"hello", b"x" * 100 + PRIVATE_KEY.encode(), API_TOKEN.encode()), "gzip"),
    "raw deflate": (raw_deflate(b"x" * 100 + PRIVATE_KEY.encode()), "deflate"),
    "zlib deflate": (zlib.compress(b"token " + API_TOKEN.encode()), "deflate"),
    "broken": (gzip.compress(b"x" * 50000 + API_TOKEN.encode())[:9000] + b"\xff" * 64 + API_TOKEN.encode(), "gzip"),
    "canary": (gzip.compress(b"x" * 5000 + CANARY.encode() + API_TOKEN.encode()), "gzip"),
    "nothing": (gzip.compress(json_body(3000)), "gzip"),
}


@pytest.mark.parametrize("mode", ["report", "block"])
@pytest.mark.parametrize("name", sorted(BODIES))
def test_what_is_found_in_a_packed_body_is_the_same_unpacked_once(world, monkeypatch, name, mode):  # noqa: F811
    """Every finding, its encoding, a broken stream's secret_error and canary_unread, the decision - as when the
    secret guard unpacked the body itself: where the run only reports (searched after the pieces went out) and where
    it holds requests (searched before)."""
    body, encoding = BODIES[name]
    headers = ["Content-Type: application/octet-stream", f"Content-Encoding: {encoding}"]
    found = []
    for shared in (False, True):  # (each with a proxy of its own: a finding said before is a "repeat")
        world.start(settings(on_shape=mode, on_send=mode), canary={**CANARIES, "block": mode == "block"})
        found.append(records_of(world, monkeypatch, shared, body, headers, f"/{mode}"))
    alone, shared = found
    assert shared == alone
    if name != "nothing":  # (something to tell: what each found, or why it could not search)
        assert any(alone[1][key] for key in ("secret", "secret_error", "canary", "canary_unread")), alone


def test_an_empty_piece_before_a_raw_deflate_body_is_no_broken_stream():
    """An empty piece (a framing piece) took the Unpacker's first look, and the raw deflate stream after it was taken for
    a broken one: the canary search (fed every piece) said "unread (broken)" - and refused it where canaries block -
    while the secret guard (which skips empty pieces) read it. Now both read it: the guard reads what the canary
    search unpacked."""
    hits, unread = [], []
    body = raw_deflate(b"x" * 100 + CANARY.encode())
    matcher = rt.CanaryMatcher([[CANARY, "c1", "plain"]])
    list(matcher.scan([(b"", b""), (body, body)], [("Content-Encoding", "deflate")], hits.append,
                      unread=lambda: unread.append(True)))
    assert hits == [{"canary": "c1", "encoding": "plain+deflate"}] and unread == []
    assert list(rt.Unpacker("deflate").feed(b"")) == []


# --- the follower on its own: the same findings piece by piece, whatever the pieces ---------------------------------

def scanned(guard, packed, encoding, sizes, shared, context=False):
    """[(findings of each piece, broken)] of PACKED cut at SIZES, the canary search leading where SHARED."""
    headers = [("Content-Encoding", encoding)]
    pieces, at = [], 0
    for size in sizes:
        pieces.append(packed[at:at + size])
        at += size
    pieces.append(packed[at:])
    unpack = rt.SharedUnpack(encoding, rt.SecretPlain(guard, "paste.example", context, encoding)) if shared else None
    scan = rt.SecretScan(guard, "paste.example", context, headers, unpack.follower if shared else None)
    matcher = rt.CanaryMatcher([[CANARY, "c1", "plain"]])
    found = []
    for _ in matcher.scan(((piece, piece) for piece in pieces), headers, lambda hit: None, unread=lambda: None,
                          unpack=unpack):
        pass  # (the canary search runs ahead of the guard: the guard reads its pieces afterwards)
    for piece in pieces:
        if piece:
            try:
                found.append(([{k: v for k, v in f.items() if k != "key"} for f in scan.feed(piece)], scan.broken))
            except Exception as exc:  # noqa: BLE001 - (SecretCheck.searched takes it: secret_error)
                found.append((type(exc).__name__, str(exc)))
                break
    return found


def test_the_guard_reads_what_the_canary_search_unpacked_as_if_it_had_unpacked_it_itself():
    guard = rt.SecretGuard(settings())
    rnd = random.Random(3)
    texts = [b"x" * 70000 + API_TOKEN.encode() + PRIVATE_KEY.encode(),
             b"data=" + base64.b64encode(rnd.randbytes(3000) + PRIVATE_KEY.encode() + rnd.randbytes(5000)),
             json_body(4000) + API_TOKEN.encode()]
    for text in texts:
        for encoding, packed in (("gzip", gzip.compress(text)), ("gzip", members(text[:999], text[999:])),
                                 ("deflate", raw_deflate(text)), ("deflate", zlib.compress(text)),
                                 ("gzip", gzip.compress(text)[:len(gzip.compress(text)) // 2] + b"\xff" * 99 + text[-80:])):
            for _ in range(6):
                sizes = [rnd.choice((0, 1, 7, 100, 4096, 16384)) for _ in range(rnd.randint(1, 12))]
                for context in (False, True):
                    alone = scanned(guard, packed, encoding, sizes, False, context)
                    assert scanned(guard, packed, encoding, sizes, True, context) == alone, (encoding, sizes)


def test_a_search_that_fails_fails_at_the_same_piece(monkeypatch):
    """A search that fails in what a piece unpacks to (SecretCheck.searched: secret_error, held where the run holds) fails
    at that piece, not at the one the guard reads before it - whose findings count as before."""
    guard = rt.SecretGuard(settings())
    real = guard.search

    def search(data, *args, **kwargs):
        if b"BOOM" in data:
            raise MemoryError("the search failed")
        return real(data, *args, **kwargs)
    monkeypatch.setattr(guard, "search", search)
    noise = base64.b64encode(random.Random(9).randbytes(20000))
    packed = gzip.compress(API_TOKEN.encode() + b" " + noise + b" BOOM " + noise)
    sizes = [2000] * 12
    alone = scanned(guard, packed, "gzip", sizes, False)
    assert scanned(guard, packed, "gzip", sizes, True) == alone
    assert alone[0][0] and alone[-1][0] == "MemoryError" and len(alone) > 2
    follower = rt.SecretPlain(guard, "paste.example", False, "gzip")
    follower.drop()
    with pytest.raises(zlib.error):  # (a stream that breaks after the follower let go: the canary search's own error)
        list(rt.SharedUnpack("gzip", follower).feed(b"\x1f\x8b\x08\x00" + b"\xff" * 40))


def test_a_guard_that_falls_behind_before_it_reads_unpacks_the_body_itself(monkeypatch):
    """What the steps before the guard read ahead (an --llm endpoint's model check: 32 MiB) is never held for it: past
    SECRET_PLAIN_BEHIND the follower lets go, and a guard that took nothing yet unpacks the body itself - the same
    findings; one that fell behind after it began to read cannot do that: an error of the search (secret_error)."""
    guard = rt.SecretGuard(settings())
    noise = base64.b64encode(random.Random(5).randbytes(30000))  # (packs badly: the pieces are many)
    packed = gzip.compress(noise + b" " + API_TOKEN.encode() + b" " + noise)
    monkeypatch.setattr(rt, "SECRET_PLAIN_BEHIND", 4096)
    sizes = [1000] * 60
    alone = scanned(guard, packed, "gzip", sizes, False)
    assert scanned(guard, packed, "gzip", sizes, True) == alone and any(found for found, _ in alone)
    follower = rt.SecretPlain(guard, "paste.example", False, "gzip")
    unpack = rt.SharedUnpack("gzip", follower)
    scan = rt.SecretScan(guard, "paste.example", False, [("Content-Encoding", "gzip")], follower)
    list(unpack.feed(packed[:1000]))
    scan.feed(packed[:1000])
    for at in range(1000, 9000, 1000):
        list(unpack.feed(packed[at:at + 1000]))
    assert follower.dropped and not follower.pieces
    with pytest.raises(RuntimeError):
        scan.feed(packed[1000:2000])


def test_a_body_the_guard_does_not_read_is_never_held_for_it():
    """A push (the privacy check's), a guard without anything to find: secret_request lets the follower go at once -
    none of the body's pieces kept, nothing searched for a search that never comes."""
    guard = rt.SecretGuard(settings())
    unpack = rt.SharedUnpack("gzip", rt.SecretPlain(guard, "paste.example", False, "gzip"))
    parts = [(b"a", b"a")]
    server = types.SimpleNamespace(secret_guard=guard)
    assert rt.secret_request(server, {}, "/", [], parts, {"push": {}}, {}, "paste.example", "POST", "paste.example",
                             "/", None, unpack) is parts
    assert list(unpack.feed(gzip.compress(b"x" * 1000 + API_TOKEN.encode()))) and unpack.follower.dropped
    assert not unpack.follower.pieces
    assert rt.secret_follow(types.SimpleNamespace(secret_guard=None), [("Content-Encoding", "gzip")], "h") is None
    assert rt.secret_follow(server, [("Content-Encoding", "br")], "h") is None


# --- the DNS stub's /etc/hosts: parsed when it changed, not at every lookup -------------------------------------------

def test_a_hosts_file_read_again_as_it_was_is_not_parsed_again(tmp_path, monkeypatch):
    """written_anew reads a file written less than two seconds ago at every look (a write within one tick of the clock
    would go unseen): the DNS stub's HostsPins parsed all of /etc/hosts - an ipaddress parse per line - at every lookup
    in that time (190 us of a lookup with 40 pins, 30 us after it). Now it is parsed when what it holds changed."""
    hosts = tmp_path / "hosts"
    hosts.write_text("".join(f"192.0.2.{i + 1} host{i}.example.test\n" for i in range(40)))
    parsed, real = [], rt.ipaddress.ip_address

    def counting(value):
        parsed.append(value)
        return real(value)
    monkeypatch.setattr(rt.ipaddress, "ip_address", counting)
    pins = rt.HostsPins(hosts)
    first = pins()
    assert first["host7.example.test"] == ["192.0.2.8"] and len(parsed) == 40
    for _ in range(50):  # (within RACY_NS of its write: read again each time)
        assert pins() is first
    assert len(parsed) == 40  # (was 40 more for each look)
    hosts.write_text(hosts.read_text() + "192.0.2.99 new.example.test\n")
    assert pins()["new.example.test"] == ["192.0.2.99"] and len(parsed) == 81  # (what changed is parsed at once)
