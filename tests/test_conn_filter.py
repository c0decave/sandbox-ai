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
    # A part of the name finds it (changed on purpose, 0.2.86: "github" found nothing - the free-text filter of the app
    # is a part too); a pattern with * is matched whole, as before.
    ("example.org", "api.example.org", True), ("github", "api.github.com", True), ("gitlab", "api.github.com", False),
    ("*.example.org", "api.example.org", True),
    ("*.example.org", "example.org", True), ("*.example.org", "evil.example.net", False), ("*", "x", True),
    # !NAME or -NAME: every host but those
    ("!example.org", "api.example.org", False), ("-evil", "api.example.org", True), ("!*.example.org", "example.org", False),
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


UDP = {"time": "2026-12-19T13:00:00Z", "event": "udp", "protocol": "snmp", "destination": "192.0.2.5:161",
       "bytes_out": 40, "bytes_in": 80}
DNS = {"time": "2026-12-19T13:01:00Z", "event": "udp", "protocol": "dns", "destination": "192.0.2.53:53"}
TCP = {"time": "2026-12-19T13:02:00Z", "event": "tcp", "protocol": "redis", "destination": "192.0.2.6:6379",
       "capture": {"file": "c.bin"}, "bytes_out": 10, "bytes_in": 20}
TLS = {"time": "2026-12-19T13:03:00Z", "event": "tls", "host": "api.example.org", "destination": "192.0.2.7:443"}
FAILED = {"time": "2026-12-19T13:04:00Z", "event": "tls-upstream-failed", "host": "down.example", "failure": "refused",
          "error": "connect: refused"}
CREDITS = http(url="https://openrouter.ai/api/v1/chat", status=402, llm_credits={"provider": "openrouter"})


def test_the_kind_of_a_record():
    assert [cf.kind_of(r) for r in (http(), REFUSED, UDP, DNS, TCP, TLS, FAILED)] == [
        "http", "http", "udp", "dns", "tcp", "connection", "connection"]
    records = [http(), REFUSED, UDP, DNS, TCP, TLS]
    assert [records.index(r) for r in records if cf.Filters(kind="udp, dns").matches(r)] == [2, 3]
    with pytest.raises(ValueError, match="kind"):
        cf.Filters(kind="ftp-ish")


def test_problems_are_refused_errors_failures_and_used_up_credits():
    """The app's row colour (red: refused, an error; amber: a destination that did not answer, credits used up) and its
    Outcome "problems" are the same records; it replaced "only refused and errors" (0.2.86)."""
    records = [http(), REFUSED, ERROR, FAILED, CREDITS, ASKED, TLS, {**http(), "push": {"ok": False}}]
    assert [records.index(r) for r in records if cf.Filters(outcome="problems").matches(r)] == [1, 2, 3, 4, 7]
    assert "problems" in cf.OUTCOMES


def test_the_method_is_the_protocol_of_a_connection_that_was_no_http():
    """The Method column shows the protocol for a connection that was no HTTP: the filter reads the same."""
    assert cf.Filters(method="redis").matches(TCP) and not cf.Filters(method="GET").matches(TCP)
    assert cf.Filters(method="get, post").matches(http()) and cf.Filters(method="POST,GET").matches(REFUSED)


@pytest.mark.parametrize("text, lowest, highest", [
    ("10k-2M", 10240, 2 << 20), ("10k-", 10240, None), ("-2M", None, 2 << 20), (">10k", 10240, None),
    (">=10k", 10240, None), ("<2M", None, 2 << 20), ("10k", 10240, None), (" 1 k - 2 k ", 1024, 2048),
])
def test_a_size_is_one_field_a_range(text, lowest, highest):
    found = cf.Filters(size=text)
    assert (found.min_size, found.max_size) == (lowest, highest)


@pytest.mark.parametrize("text, since, until", [
    ("10:15-11:00", ("day", "10:15"), ("day", "11:00")), ("10:15-", ("day", "10:15"), None),
    ("-11:00", None, ("day", "11:00")), ("10:15", ("day", "10:15"), ("day", "10:15")),
    ("2026-12-19", ("stamp", "2026-12-19"), ("stamp", "2026-12-19")),
    ("2026-12-19T10:00-2026-12-19T11:30", ("stamp", "2026-12-19T10:00"), ("stamp", "2026-12-19T11:30")),
    ("2026-12-19 - 2026-12-20", ("stamp", "2026-12-19"), ("stamp", "2026-12-20")),
    ("10:15 .. 11:00", ("day", "10:15"), ("day", "11:00")),
])
def test_a_time_is_one_field_a_range(text, since, until):
    found = cf.Filters(time=text)
    assert (found.since, found.until) == (since, until)


def test_a_wrong_range_says_what_is_wrong():
    for given, word in ((dict(size="10k-lots"), "size"), (dict(time="noon-11:00"), "time"), (dict(size="2M-10k"), "size")):
        with pytest.raises(ValueError, match=word):
            cf.Filters(**given)


def test_a_time_of_day_in_a_log_that_crosses_midnight():
    """A time of day is the first such time from the log's start on (START: its first record's time): a log that
    began at 22:00 finds the next day's 01:00 with 00:30-02:00 - compared per record, 00:30 never came after 22:00
    of the day before, and the next day's early records were dropped."""
    night = [{"time": f"2026-12-{day}T{hour}:00:00Z", "event": "http", "url": "https://a.example/"}
             for day, hour in (("19", "22"), ("19", "23"), ("20", "01"), ("20", "03"), ("20", "23"))]
    start = night[0]["time"]
    pick = lambda **f: [i for i, r in enumerate(night) if cf.Filters(start=start, **f).matches(r)]  # noqa: E731
    assert pick(time="00:30-02:00") == [2]
    assert pick(time="23:00-02:00") == [1, 2], "the end after the beginning: the next day"
    assert pick(time="22:30-") == [1, 2, 3, 4]
    assert pick(time="-01:30") == [0, 1, 2]
    assert pick(since="00:30", until="02:00") == [2]
    assert pick(time="2026-12-20") == [2, 3, 4], "a date is a date"
    # without a start: each record's own day, as before
    assert [i for i, r in enumerate(night) if cf.Filters(time="00:30-02:00").matches(r)] == [2]
    assert [i for i, r in enumerate(night) if cf.Filters(time="23:00-").matches(r)] == [1, 4]


def test_logs_connections_takes_the_apps_filters(tmp_path, capsys):
    """sandbox-ai logs --connections has what the app's Connections page filters by (0.2.86): --kind, --content-type,
    --size and --time as ranges, the outcome problems, a part of a host's name."""
    folder = write(tmp_path, [http(), REFUSED, UDP, TCP, CREDITS,
                              http(url="https://cdn.example.org/a.png", ctype="image/png", bytes_in=50000)])

    def urls(*args):
        assert logs.cli([str(folder), "--connections", "--parsed", *args]) == 0
        return [json.loads(line).get("url") or json.loads(line).get("destination")
                for line in capsys.readouterr().out.splitlines()]
    assert urls("--kind", "udp,tcp") == ["192.0.2.5:161", "192.0.2.6:6379"]
    assert urls("--outcome", "problems") == ["https://evil.example.net/up", "https://openrouter.ai/api/v1/chat"]
    assert urls("--host", "example") == ["https://api.example.org/v1/x", "https://evil.example.net/up",
                                         "https://cdn.example.org/a.png"]
    assert urls("--content-type", "image") == ["https://cdn.example.org/a.png"]
    assert urls("--size", "10k-") == ["https://cdn.example.org/a.png"]
    assert urls("--time", "11:00-13:01") == ["https://evil.example.net/up", "192.0.2.5:161"]
    for bad in (["--size", "lots"], ["--time", "noon"], ["--kind", "x y"]):
        with pytest.raises(SystemExit):
            logs.cli([str(folder), "--connections", *bad])


def test_logs_connections_time_of_day_crosses_midnight(tmp_path, capsys):
    folder = write(tmp_path, [{**http(), "time": "2026-12-19T23:00:00Z"}, {**REFUSED, "time": "2026-12-20T01:00:00Z"}])
    assert logs.cli([str(folder), "--connections", "--parsed", "--time", "00:30-02:00"]) == 0
    assert [json.loads(line)["url"] for line in capsys.readouterr().out.splitlines()] == ["https://evil.example.net/up"]


def test_a_range_that_begins_shortly_before_the_logs_first_record_is_that_day():
    """Review 0.2.86: a log that began at 10:15 and the range 10:00-11:00 (a round hour, a little before the first
    record) found nothing - 10:00 was taken as the next day's (the first 10:00 from the start on). A beginning less than
    12 hours before the log's start is that day's; one further back (00:30 in a log from 22:00) the next day's."""
    day = [{"time": f"2026-12-19T{hour}Z", "event": "http", "url": "https://a.example/"}
           for hour in ("10:15:00", "10:40:00", "11:30:00", "23:50:00")] + \
          [{"time": "2026-12-20T10:30:00Z", "event": "http", "url": "https://a.example/"}]
    start = day[0]["time"]
    pick = lambda **f: [i for i, r in enumerate(day) if cf.Filters(start=start, **f).matches(r)]  # noqa: E731
    assert pick(time="10:00-11:00") == [0, 1]
    assert pick(time="09:00-") == [0, 1, 2, 3, 4]
    assert pick(since="10:00", until="11:00") == [0, 1]
    assert pick(time="10:15") == [0], "one minute: the start's own"
    assert pick(time="23:00-01:00") == [3], "past midnight, as before"


@pytest.mark.parametrize("text", ["25:00", "10:75", "10:15:61", "24:00-25:00", "99:99", "2026-13-01", "2026-12-32",
                                  "2026-12-19T25:00"])
def test_an_impossible_time_is_a_wrong_value_not_an_empty_table(text):
    """Review 0.2.86: 25:00 or 10:75 was taken (and matched nothing, no word why); now the field is wrong."""
    with pytest.raises(ValueError, match="time"):
        cf.Filters(time=text)
    with pytest.raises(ValueError, match="time"):
        cf.Filters(since=text.split("-")[0] if ":" in text and "T" not in text else text)
