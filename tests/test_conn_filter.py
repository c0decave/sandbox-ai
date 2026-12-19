"""Search and filters of the connection log (conn_filter.py; the user, 2026-12-19: "Bei 'Verbindungen' noch suchen und
filtern mit einbauen"): a full-text search over the whole wire message of request and answer (request line, headers,
bodies as logged), case-insensitive unless asked, a regular expression on request; filters by host (also *.example.org),
method, status (exact, a class like 4xx, no answer, refused), outcome (allowed, refused, asked, passed by pentest-all,
error), content type, size and time. The app, the web interface and `sandbox-ai logs --connections` use the same."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cf = load("sandbox_conn_filter_t", "conn_filter.py")
logs = load("sandbox_logs_conn_filter", "logs.py")


def http(url="https://api.example.org/v1/x", method="GET", status=200, body="hello", ctype="text/plain", **more):
    return {"time": "2026-12-19T10:15:00Z", "event": "http", "method": method, "url": url, "status": status,
            "bytes_out": 100, "bytes_in": 2000,
            "request": {"headers": [["Host", "api.example.org"]], "body": None,
                        "wire": {"head": f"{method} /v1/x HTTP/1.1\r\nHost: api.example.org\r\nX-Token: Abc"}},
            "response": {"status_line": f"HTTP/1.1 {status} X", "headers": [["Content-Type", ctype]],
                         "body": {"size": len(body), "text": body},
                         "wire": {"head": f"HTTP/1.1 {status} X\r\nContent-Type: {ctype}; charset=utf-8"}}, **more}


REFUSED = {"time": "2026-12-19T11:00:00Z", "event": "denied", "method": "POST", "url": "https://evil.example.net/up",
           "reason": "not allowed", "request": {"headers": [["Host", "evil.example.net"]]}}
ASKED = http(url="https://shop.example.org/cart", method="POST", status=201, approval={"decision": "allow"})
PASSED = http(url="https://target.test/admin", status=403, pentest_all={"profile": "pentest-everything", "was": "deny"})
ERROR = {"time": "2026-12-19T12:00:00Z", "event": "http", "method": "GET", "url": "https://api.example.org/slow",
         "error": "OSError: reset", "request": {"headers": []}}


@pytest.mark.parametrize("pattern, host, expected", [
    ("api.example.org", "api.example.org", True), ("API.example.org", "api.example.org", True),
    ("example.org", "api.example.org", False), ("*.example.org", "api.example.org", True),
    ("*.example.org", "example.org", True), ("*.example.org", "evil.example.net", False), ("*", "x", True),
])
def test_host_patterns(pattern, host, expected):
    assert cf.Filters(host=pattern).matches(http(url=f"https://{host}/")) is expected


def test_each_filter_and_their_combination():
    records = [http(), REFUSED, ASKED, PASSED, ERROR, http(url="https://cdn.example.org/a.png", body="x" * 50000,
                                                           ctype="image/png", bytes_in=50000)]
    pick = lambda **f: [records.index(r) for r in records if cf.Filters(**f).matches(r)]  # noqa: E731
    assert pick(method="post") == [1, 2]
    assert pick(status="2xx") == [0, 2, 5] and pick(status="403") == [3] and pick(status="refused") == [1]
    assert pick(status="none") == [4] and pick(status="201, 4xx") == [2, 3]
    assert pick(outcome="refused") == [1] and pick(outcome="asked") == [2] and pick(outcome="pentest-all") == [3]
    assert pick(outcome="error") == [4] and pick(outcome="allowed") == [0, 5]
    assert pick(content_type="image") == [5] and pick(content_type="text/plain") == [0, 2, 3]
    assert pick(min_size="10k") == [5] and pick(max_size="3000") == [0, 2, 3]
    assert pick(since="11:00") == [1, 4] and pick(until="2026-12-19T10:59") == [0, 2, 3, 5]
    assert pick(host="*.example.org", method="GET", status="2xx") == [0, 5]
    assert cf.Filters().empty and not cf.Filters(host="x").empty


def test_a_wrong_filter_says_what_is_wrong():
    for given, word in ((dict(status="2x"), "status"), (dict(min_size="lots"), "size"), (dict(since="noon"), "time"),
                        (dict(outcome="maybe"), "outcome")):
        with pytest.raises(ValueError, match=word):
            cf.Filters(**given)


def test_the_search_goes_over_the_whole_wire_message_of_both_sides():
    record = http(body='{"name": "Secret Sauce"}')
    for pattern, options, expected in (("x-token: abc", {}, True), ("X-Token: abc", {"case": True}, False),
                                       ("secret sauce", {}, True), ("charset=utf-8", {}, True),
                                       (r"Sauce\"\}$", {"regex": True}, True), ("GET /v1/x", {}, True),
                                       ("nothing", {}, False)):
        assert cf.Search(pattern, **options).hits(record) is expected, pattern
    assert cf.Search("ab", regex=False).count("abcabAB") == 3 and cf.Search("ab", case=True).count("abcabAB") == 2
    with pytest.raises(ValueError, match="regular expression"):
        cf.Search("(", regex=True)
    old = {"event": "http", "method": "GET", "url": "https://a.example/q?find=me", "request": {"headers": []}}
    assert cf.Search("find=me").hits(old)  # (a record before 0.2.84: its rebuilt request line)


def test_a_binary_body_is_searched_as_its_bytes():
    import base64
    record = http(body="")
    record["response"]["body"] = {"size": 6, "base64": base64.b64encode(b"\x00\x01PK\x03\x04").decode()}
    assert cf.Search("PK\x03").hits(record)


def write(tmp_path, records):
    folder = tmp_path / "logs"
    folder.mkdir()
    (folder / "connections-20261219-100000-run-1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    return folder


def test_logs_connections_greps_and_filters(tmp_path, capsys):
    folder = write(tmp_path, [http(), REFUSED, ASKED, PASSED])
    assert logs.cli([str(folder), "--connections", "--wire", "--grep", "shop.EXAMPLE"]) == 0
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["url"] for line in lines] == ["https://shop.example.org/cart"]
    assert logs.cli([str(folder), "--connections", "--parsed", "--host", "*.example.org", "--method", "get",
                     "--status", "2xx"]) == 0
    assert [json.loads(line)["url"] for line in capsys.readouterr().out.splitlines()] == ["https://api.example.org/v1/x"]
    assert logs.cli([str(folder), "--connections", "--parsed", "--grep", r"evil\.example\.(net|org)", "--regex"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert logs.cli([str(folder), "--connections", "--grep", "Hello", "--case"]) == 0
    assert capsys.readouterr().out == ""
    # -n counts what passed the filters: the newest N of them
    assert logs.cli([str(folder), "--connections", "--parsed", "--status", "2xx", "-n", "1"]) == 0
    assert [json.loads(line)["url"] for line in capsys.readouterr().out.splitlines()] == ["https://shop.example.org/cart"]
    with pytest.raises(SystemExit):
        logs.cli([str(folder), "--connections", "--status", "2x"])
    with pytest.raises(SystemExit):
        logs.cli([str(folder), "--grep", "x"])  # (only with --connections)
