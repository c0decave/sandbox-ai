"""Performance round 3 of 0.2.83 (the connection proxy): the URL guard looks for URLs in the body of every request - 12 ms for
the 100 KB body of one model turn, 8 of them by the two regular expressions that tried every position of the text. The
expressions are now tried where a URL can be (at a ":" before a slash, at a "//"): 8 ms became 0.1 on a text with none. The
matches are the matches of the expressions' own finditer, in the same order: compared below on generated texts (every
scheme in every case, the folding letters of a case-insensitive expression, slashes, backslashes, quotes, hosts, overlaps)."""
import importlib.util
import random
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("runtime_for_test_embed_scan", ROOT / "sandbox" / "runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)

SCHEMES = ["http", "https", "ftp", "ftps", "ws", "wss", "gopher", "dict", "ldap", "ldaps", "sftp", "tftp", "redis", "rediss", "memcached",
           "mysql", "postgres", "postgresql", "mongodb", "amqp", "amqps", "smb", "ssh", "tcp", "udp", "telnet", "imap", "imaps", "pop3",
           "pop3s", "smtp", "smtps", "nfs", "rtsp", "file", "javascript", "data", "xhttp", "a", "postgresqll"]
PIECES = [":/", "://", ":\\", ":\\\\", ":///", ":////", "://///", ":", "/", "//", "///", "\\", " ", "\t", "\n", '"', "'", "=", "(", ",", ">", "[", "<",
          "example.org", "a.b", "1.2.3.4", "[::1]", "[fe80::1]", ":8080", "/path?q=1", "host", "x-y.example.com", "ſ", "K", "ı",
          "é", "%2F", "\\/", "word", "text", "..", ".", "-", "+", "http", "ssh", "ws", "tcp", ' //a.example.org/x', '"//1.2.3.4/y', "=//cdn.example.org",
          "(//b.example.org:81/z", ",//host.example.com", ">//[::1]/q", "//a.b.c.d.example.org/"]


def corpus(seed, count):
    rng = random.Random(seed)
    for _ in range(count):
        parts = []
        for _ in range(rng.randint(1, 12)):
            if rng.random() < 0.45:
                scheme = rng.choice(SCHEMES)
                scheme = "".join(c.upper() if rng.random() < 0.3 else c for c in scheme)
                if rng.random() < 0.05:
                    scheme = scheme.replace("s", "ſ").replace("k", "K")
                parts.append(scheme)
            parts.append(rng.choice(PIECES))
        yield "".join(parts)


def shape(matches):
    return [(m.start(), m.end(), m.group(0), m.groups()) for m in matches]


def test_the_urls_found_are_those_of_the_expression():
    seen = 0
    for text in corpus(8301, 6000):
        found = shape(rt.embed_url_matches(text))
        assert found == shape(rt.EMBED_URL.finditer(text)), repr(text)
        seen += len(found)
    assert seen > 500  # (the corpus has URLs in it)


def test_the_relative_urls_found_are_those_of_the_expression():
    seen = 0
    for text in corpus(8302, 6000):
        found = shape(rt.embed_relative_matches(text))
        assert found == shape(rt.EMBED_RELATIVE.finditer(text)), repr(text)
        seen += len(found)
    assert seen > 200


@pytest.mark.parametrize("text", [
    "", "http://a.b", "see HTTPS://Example.org/x and ftp:\\\\host\\x", "xhttp://a.b ahttp://a.b .http://a.b -http://a.b +http://a.b",
    "a=//cdn.example.org/x.js", '"//a.b/c"', "//a.b/c at the start", "x//a.b", "http://http://a.b", "http:///a.b", "http:////////a.b",
    "ws://a ws:/b wss:\\c", "postgresql://u:p@h/db memcached://h", "mysql:/x" + "a" * 3000 + " ssh://h",
    "ssh://a ssh://b ssh://c", "tcp://1.2.3.4:80//", "https://a.b//c.d/e", "(//a.b) ,//c.d >//e.f [//g.h"])
def test_known_texts(text):
    assert shape(rt.embed_url_matches(text)) == shape(rt.EMBED_URL.finditer(text))
    assert shape(rt.embed_relative_matches(text)) == shape(rt.EMBED_RELATIVE.finditer(text))


def test_embed_found_at_gives_what_it_gave():
    text = 'go to https://a.example.org/x?y=1 or //cdn.example.org/z.js and "//b.example.org" ' * 3
    expected = []
    unescaped = rt.attack_unescaped(rt.embed_unescaped(text))
    for match in rt.EMBED_URL.finditer(unescaped):
        expected.append((f"{match.group(1).lower()}://{match.group(2)}", match.start()))
    for match in rt.EMBED_RELATIVE.finditer(unescaped):
        expected.append((f"https://{match.group(1)}{match.group(2)}", match.start()))
    assert [(url, start) for url, start, _ in rt.embed_found_at(text)] == expected
    assert len(expected) == 9


def test_a_text_without_a_colon_slash_or_double_slash_is_not_searched(monkeypatch):
    """No position of it is tried by the expressions: 100 KB of prose is no work."""
    class Counting:
        calls = 0

        def __init__(self, pattern):
            self.pattern = pattern

        def finditer(self, text):
            type(self).calls += 1
            return self.pattern.finditer(text)

        def match(self, text, position=0):
            type(self).calls += 1
            return self.pattern.match(text, position)
    monkeypatch.setattr(rt, "EMBED_URL", Counting(rt.EMBED_URL))
    monkeypatch.setattr(rt, "EMBED_RELATIVE", Counting(rt.EMBED_RELATIVE))
    prose = "some text here, with: words / and slashes \\ but no URL " * 2000
    assert list(rt.embed_found_at(prose)) == []
    assert Counting.calls == 0
    assert [url for url, _, _ in rt.embed_found_at(prose + " see https://a.example.org/x")] == ["https://a.example.org/x"]
    assert 0 < Counting.calls < 40


def test_a_text_dense_with_colons_is_no_work_per_position(monkeypatch):
    """A body of ":/" or "ab:/" (an agent's to send) cost 6 times what the expression's own finditer costs when every colon tried
    the nine places a scheme can begin at: a scheme is the whole run of letters before its colon (what the expression's
    look-behind says), so one place is tried - and none where there is no such run."""
    class Counting:
        calls = 0

        def __init__(self, pattern):
            self.pattern = pattern

        def match(self, text, position=0):
            type(self).calls += 1
            return self.pattern.match(text, position)
    monkeypatch.setattr(rt, "EMBED_URL", Counting(rt.EMBED_URL))
    for text, colons in ((":/" * 500, 500), ("a:/" * 500, 500), ("ab:/" * 500, 500), ("/ab:/" * 500, 500), ("12345678901:/" * 100, 100)):
        Counting.calls = 0
        assert list(rt.embed_url_matches(text)) == []
        assert Counting.calls <= colons, (text[:8], Counting.calls)
    Counting.calls = 0
    assert [m.group(2) for m in rt.embed_url_matches("x ws://a.b y:/ 1http://c.d ssh:/e " + "ab:/" * 50)] == ["a.b", "e"]
    assert Counting.calls <= 55
