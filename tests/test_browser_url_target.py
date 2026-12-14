"""LP-7 (the user's security check 2026-12-13): a URL the agent asks the human to open is judged by where a browser really
goes - the host the question names is the browser's reading: a trailing dot dropped, an address written in numbers as its
dotted form (and said so), the letters behind a punycode name (and said so); a user part is refused."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("approvals_browser_target_test", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)


@pytest.mark.parametrize("url, host", [
    ("https://example.com/x", "example.com"), ("https://Example.COM./x", "example.com"),
    ("https://2130706433/x", "127.0.0.1"), ("http://0x7f.1:8080/", "127.0.0.1"), ("https://0177.0.0.1/", "127.0.0.1"),
    ("https://127.1/", "127.0.0.1"), ("https://127.0.0.1/", "127.0.0.1"), ("https://[::1]/", "[::1]"),
    ("https://github.com%2eevil.example/", "github.com.evil.example"), ("https://1.2.3.256/", "1.2.3.256"),
    ("https://08.8.8.8/", "08.8.8.8"), ("https://a.b.c.d.e/", "a.b.c.d.e"), ("https:///example.com/", "example.com")])
def test_the_host_is_the_one_a_browser_opens(url, host):
    assert ap.url_host(url) == host


def test_the_question_says_how_an_address_is_written_and_what_a_punycode_name_reads_as():
    numeric = ap.browser_fields("https://2130706433/admin")
    assert numeric["url_host"] == "127.0.0.1 (written as 2130706433)"
    plain = ap.browser_fields("https://127.0.0.1/admin")
    assert plain["url_host"] == "127.0.0.1"
    idn = ap.browser_fields("https://xn--pple-43d.com/")
    assert idn["url_host"].startswith("xn--pple-43d.com (internationalised, it reads ") and "\\u0430pple.com" in idn["url_host"]
    said = ap.what({"kind": "browser", "url": "https://0x7f.1/"})
    assert "(host 127.0.0.1 (written as 0x7f.1))" in said
    assert ap.browser_fields("https://github.com@evil.example/")["url_refused"]  # a user part: never opened


def test_ipv4_of_and_idn_reading_edges():
    assert ap.ipv4_of("example.com") is None and ap.ipv4_of("127.0.0.1") is None and ap.ipv4_of("1..2") is None
    assert ap.ipv4_of("4294967295") == "255.255.255.255" and ap.ipv4_of("4294967296") is None
    assert ap.ipv4_of("0x") == "0.0.0.0" and ap.ipv4_of("0x1ffffff.1") is None
    assert ap.idn_reading("example.com") is None and ap.idn_reading("xn--") is None
