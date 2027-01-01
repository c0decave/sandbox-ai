"""Performance and RAM round before 0.2.92, area proxy, round 1 (docs/reviews/092/perf-proxy-p1.md): what one request's
body costs the connection proxy - the copies it keeps to tell what it changed, the steps a gzip or deflate body is
unpacked in for the canary search and the secret guard, the embedded-URL check's look at a body's base64 runs. Each
guard counts (copies made, bytes held, calls), never a time."""
import base64
import gzip
import json
from pathlib import Path
import sys
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_egress_dlp import _records_redacted, rt, settings, world  # noqa: E402,F401  (fixtures)
from test_proxy import stop_what_tests_left  # noqa: E402,F401  (fixture)

PIECE = 16384  # (what one TLS record brings: the size of a body's pieces through the proxy)


def peak_of(call):
    """(what CALL returned, the bytes it held at most at once)."""
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        result = call()
        return result, tracemalloc.get_traced_memory()[1] - base
    finally:
        tracemalloc.stop()


# --- the body as sent and as it went on: no second copy, nothing put together for a body no step changed ---------

def test_a_body_that_went_on_unchanged_is_not_copied_or_put_together_to_tell_its_changes():
    """Every request's body (up to 4 MiB) was kept three times over and more: the pieces as the agent sent them
    (SentBody), a copy of them as they went on (a Capture's bytearray), and at its end both put together again
    (b"".join, bytes()) only to find them equal - 16 MiB for a 4 MiB upload. Now the pieces that went on are kept as
    they are, and where they are the very pieces the agent sent nothing is put together."""
    body = json.dumps({"messages": [{"role": "user", "content": "x" * 64}] * 40000}).encode()[:4 << 20]
    pieces = [body[at:at + PIECE] for at in range(0, len(body), PIECE)]
    sent, went = rt.SentBody(), rt.SentBody()
    for _ in sent.watch((piece, piece) for piece in pieces):
        pass

    def forward():
        for piece in pieces:
            went.add(piece)
    _, kept = peak_of(forward)
    assert kept < 256 << 10, kept  # (references to the pieces, never their bytes: 4 MiB before)
    changes, held = peak_of(lambda: sent.changes(went))
    assert changes == [] and held < 64 << 10, held  # (was 8 MiB: both bodies joined)


def test_what_a_step_changed_is_told_as_before():
    """A body a step rewrote (new pieces) is compared as it was: the same changes as with a Capture of it."""
    agent = json.dumps({"model": "m", "messages": [{"role": "user", "content": "hi"}]}).encode()
    rewritten = json.dumps({"model": "m", "messages": [{"role": "user", "content": "hi"}],
                            "stream_options": {"include_usage": True}}).encode()
    sent = rt.SentBody()
    list(sent.watch([(agent[:10], agent[:10]), (agent[10:], agent[10:])]))
    went, capture = rt.SentBody(), rt.Capture(rt.CHANGES_BODY_LIMIT)
    for piece in (rewritten[:7], rewritten[7:]):
        went.add(piece)
        capture.add(piece)
    assert sent.changes(went) == sent.changes(capture) == rt.body_changes(agent, rewritten) != []
    # the same bytes in other pieces are no change; a body past the limit is none to compare (as a Capture's)
    same = rt.SentBody()
    same.add(agent)
    assert sent.changes(same) == []
    big = rt.SentBody()
    big.add(b"x" * (rt.CHANGES_BODY_LIMIT + 1))
    assert big.over and sent.changes(big) == [] and big.changes(same) == []


def test_through_the_proxy_an_unchanged_body_is_never_compared(world, monkeypatch):  # noqa: F811
    """End to end: a 2 MiB POST through the proxy goes on as it came, and body_changes - what joined both bodies -
    is not called for it; a request the budget's include_usage rewrites still has its change recorded (its own test:
    test_request_view)."""
    compared = []
    real = rt.body_changes

    def counting(before, after, why=None):
        compared.append(len(before))
        return real(before, after, why)
    monkeypatch.setattr(rt, "body_changes", counting)
    world.start()
    body = json.dumps({"data": "y" * (2 << 20)}).encode()
    answer = world.send("paste.example", "/upload", body, ["Content-Type: application/json"])
    assert answer.startswith(b"HTTP/1.1 200"), answer[:200]
    assert world.seen[-1][4] == body
    record = world.records(lambda r: r.get("url", "").endswith("/upload"))[-1]
    assert "changes" not in record["request"] and compared == []


# --- a gzip or deflate body: unpacked a quarter mebibyte at a time ---------------------------------------------------

def zeros_then(token, size=32 << 20):
    return gzip.compress(b"\0" * size + token.encode() + b"\0" * 1000, 6)


def test_a_body_that_packs_well_is_unpacked_a_quarter_mebibyte_at_a_time():
    """A few KiB of gzip unpacked 4 MiB per step (Unpacker): the secret guard held 16 MiB for it (the step, the step
    with the end of the one before, its base64 marks), the canary search 12 MiB - for each connection that sends
    one. Now a step is 256 KiB; every byte of the body is still searched (a token behind 32 MiB of zeros is found)."""
    packed = zeros_then("nothing")
    steps = list(rt.Unpacker("gzip").feed(packed))
    assert max(map(len, steps)) <= rt.CANARY_INFLATE == 256 << 10
    assert sum(map(len, steps)) == (32 << 20) + len("nothing") + 1000
    guard = rt.SecretGuard(settings())
    headers = [("Content-Encoding", "gzip")]

    def secret_scan(data):
        scan = rt.SecretScan(guard, "paste.example", False, headers)
        return [finding for at in range(0, len(data), PIECE) for finding in scan.feed(data[at:at + PIECE])]
    found, held = peak_of(lambda: secret_scan(packed))
    assert found == [] and held < 3 << 20, held  # (16 MiB before)
    key = "ghp_" + "Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4J3i2"
    found = secret_scan(zeros_then(key))
    assert [(finding["id"], finding.get("encoding")) for finding in found] == [("github-token", "gzip")]
    canary = rt.CanaryMatcher([["CANARY-TOKEN-0123456789", "c1", "plain"]])
    hits = []

    def canary_scan(data):
        for _ in canary.scan(((data[at:at + PIECE],) * 2 for at in range(0, len(data), PIECE)), headers, hits.append):
            pass
    _, held = peak_of(lambda: canary_scan(packed))
    assert hits == [] and held < 2 << 20, held  # (12 MiB before)
    canary_scan(zeros_then("CANARY-TOKEN-0123456789"))
    assert hits == [{"canary": "c1", "encoding": "plain+gzip"}]


# --- the embedded-URL check: a body's base64 runs looked at without a Python step per character ---------------------

def python_calls(call):
    """{function name: calls} of the Python functions CALL ran (a generator's every step counts as a call)."""
    counted = {}

    def profile(frame, event, _arg):
        if event == "call" and frame.f_code.co_name != "<lambda>":  # (not CALL itself)
            counted[frame.f_code.co_name] = counted.get(frame.f_code.co_name, 0) + 1
    sys.setprofile(profile)
    try:
        call()
    finally:
        sys.setprofile(None)
    return counted


def test_a_body_s_base64_runs_are_decoded_and_judged_without_a_python_step_per_character():
    """Each base64 and hex run of a body (a word of eight letters is one) was decoded through base64.b64decode's
    wrapper and judged printable character by character (a generator step each): 19 ms of a 256 KiB JSON body, before
    it went out. Now binascii decodes it and bytes.translate counts what is printable: one Python call per run."""
    text = base64.b64encode(b"http://example.org/path " * 40).decode()
    assert rt.embed_printable(b"line\r\nbreak\t" * 1000) == "line\r\nbreak\t" * 1000
    assert python_calls(lambda: rt.embed_printable(text.encode() * 100)) == {"embed_printable": 1}
    words = " ".join(f"wordrun{index:05d}" for index in range(500))  # (500 runs that decode to no text)
    counted = python_calls(lambda: rt.attack_runs(words + " " + text))
    assert counted.get("embed_printable") == 501 and not ({"b64decode", "_bytes_from_decode_data", "<genexpr>"} &
                                                           set(counted)), counted
    encoded, _ = rt.attack_runs(words + " " + text)
    assert encoded == "http://example.org/path " * 40
    # the bound of what counts as text stays where it was: 95 % printable
    assert rt.embed_printable(b"a" * 95 + b"\x00" * 5) == "a" * 95 + "\x00" * 5
    assert rt.embed_printable(b"a" * 94 + b"\x00" * 6) is None
