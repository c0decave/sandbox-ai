"""The web interface's side of the Response pane (0.2.77): the Logs page's Requests and answers (POST .../connections asks
the host's `sandbox-ai logs --connections --response|--proxy`), and the three defaults - response_body_limit,
response_media, tls_debug - set from the Defaults page without a question (they lower nothing)."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_web import WEB, FakeRunner, logged_in, w  # noqa: E402,F401


def test_the_endpoint_runs_the_hosts_logs_command(logged_in):
    path = "/api/hosts/ct1/connections"
    runner = logged_in.runner
    status, out = logged_in("POST", path, {"project": "/home/u/src/web", "show": "response", "count": 5})
    assert status == 200 and runner.calls[-1] == ("ct1", ["logs", "--project=/home/u/src/web", "--connections",
                                                         "--response", "-n", "5"])
    assert out["records"] and out["note"] is None
    status, out = logged_in("POST", path, {"directory": "/srv/logs/web", "show": "proxy"})
    assert status == 200 and runner.calls[-1][1] == ["logs", "/srv/logs/web", "--connections", "--proxy", "-n", "20"]
    # (since 0.2.84 the default: the requests and answers as they went over the wire)
    status, out = logged_in("POST", path, {"directory": "/srv/logs/web"})
    assert status == 200 and runner.calls[-1][1] == ["logs", "/srv/logs/web", "--connections", "--wire", "-n", "20"]


@pytest.mark.parametrize("data", [
    {}, {"directory": "relative"}, {"directory": "--json"}, {"project": "/p", "show": "request"},
    {"project": "/p", "count": 0}, {"project": "/p", "count": 201}, {"project": "/p", "count": "5"},
    {"project": "/p", "count": True},
])
def test_the_endpoint_refuses_what_names_no_log_or_asks_for_nonsense(logged_in, data):
    status, out = logged_in("POST", "/api/hosts/ct1/connections", data)
    assert status == 400 and not any(args[:1] == ["logs"] for _, args in logged_in.runner.calls)  # (never reached a host)


def test_a_host_with_nothing_to_show_says_why_and_garbage_lines_are_dropped(logged_in):
    logged_in.runner.answers[("logs",)] = (0, "not json\n[1]\n", "sandbox-ai logs: none of these records has a TLS debug record")
    status, out = logged_in("POST", "/api/hosts/ct1/connections", {"project": "/p", "show": "proxy"})
    assert status == 200 and out["records"] == [] and "TLS debug record" in out["note"]
    logged_in.runner.answers[("logs",)] = (0, json.dumps({"time": "t", "url": "https://example.org/", "status": 200,
                                                          "response": {"headers": [], "body": {"kind": "none"}}}) + "\n", "")
    status, out = logged_in("POST", "/api/hosts/ct1/connections", {"project": "/p"})
    assert out["records"][0]["status"] == 200 and out["note"] is None


def test_an_older_host_is_told_to_update(logged_in):
    assert any(test(["logs", "/d", "--connections", "--response", "-n", "5"]) for _, _, test in w.NEWER)
    assert any(test(["logs", "/d", "--connections", "--proxy"]) for _, _, test in w.NEWER)
    assert not any(test(["logs", "/d", "--connections", "--as-sent"]) and "answers" in what for _, what, test in w.NEWER)
    assert any(test(["defaults", "set", "tls_debug", "true"]) for _, _, test in w.NEWER)
    assert w.RESPONSE_PANE_SINCE == (0, 2, 77)
    assert any(test(["logs", "/d", "--connections", "--wire", "-n", "5"]) and "wire" in what
               for _, what, test in w.NEWER) and w.WIRE_VIEW_SINCE == (0, 2, 84)


def test_the_card_shows_the_wire_by_default_and_the_parsed_view_behind_its_toggle():
    """0.2.84: request and answer as they went over the wire, All (head and body) first, Headers and Body selectable;
    the parsed answers and the debug records only with Parsed, remembered in the browser as the part is."""
    script = (WEB / "app.js").read_text()
    card = script[script.index("function requestsCard("):script.index("// What a privacy check found")]
    for needle in ('show: wire ? "wire" : show.value', 'id: "requests-parsed", type: "checkbox"', "PARSED_STORE",
                   'const WIRE_PARTS = [["all", N_("message|All")], ["headers", N_("Headers")], ["body", N_("Body")]]',
                   'part.value = WIRE_PARTS.some', 'stored(PART_STORE, "all")', "wireText(view, part.value)"):
        assert needle in script, needle
    assert 'stored(PARSED_STORE, "") === "1"' in card  # (off unless the human turned it on)


@pytest.mark.parametrize("key, good, bad", [
    ("response_body_limit", 2048, [0, 65537, "512", True, 1.5, [1]]),
    ("response_media", True, ["yes", 1, 0]),
    ("tls_debug", True, ["yes", 1, 0]),
])
def test_the_answer_defaults_lower_nothing_and_are_checked_before_a_host(logged_in, key, good, bad):
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": key, "value": good})
    assert status == 200, out  # (no "confirm": nothing is lowered)
    assert logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", key, json.dumps(good)])
    for value in bad:
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": key, "value": value})
        assert status == 400 and key in out["error"], (value, out)
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": key, "value": None})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "unset", key])
    assert key in w.DEFAULT_KEYS


def test_the_page_has_the_controls_and_the_card():
    script = (WEB / "app.js").read_text()
    for needle in ('id: "response-body-limit"', 'save("response_body_limit"', 'answerSwitch("response_media", "response-media")',
                   'answerSwitch("tls_debug", "tls-debug")', "requestsCard(host, where, live)", '"/connections"',
                   't("Requests and answers")'):
        assert needle in script, needle
    assert "credentials in clear text" in script and "never reachable from inside a sandbox" in script


def test_the_pentest_profile_default_is_a_name_checked_before_a_host_and_needs_no_question(logged_in):
    """Review 0.2.77 c: the launcher knows the default pentest_profile (a profile's name every start applies), the web interface
    did not (tests/test_web.py: the keys are the launcher's). Allowing everything is one step: no confirmation."""
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "pentest_profile", "value": "pentest-everything"})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "pentest_profile", json.dumps("pentest-everything")])
    for value in ["", "../x", "a" * 61, 5, True, ["x"], "-n"]:
        status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "pentest_profile", "value": value})
        assert status == 400 and "pentest_profile" in out["error"], (value, out)
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "pentest_profile", "value": None})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "unset", "pentest_profile"])
    assert any(test(["defaults", "set", "pentest_profile", "\"x\""]) for _, _, test in w.NEWER)


def test_the_search_and_the_filters_go_to_the_hosts_logs_command(logged_in):
    """0.2.84: the Requests and answers card's search (grep, regular expression, case) and its filters (host, method,
    status, outcome) are sandbox-ai logs --connections' own (conn_filter.py there), each one --NAME=VALUE."""
    path = "/api/hosts/ct1/connections"
    status, out = logged_in("POST", path, {"project": "/p", "grep": "-v secret", "regex": True, "case": True,
                                           "host": "*.example.org", "method": "POST", "status": "4xx",
                                           "outcome": "pentest-all", "count": 5})
    assert status == 200 and logged_in.runner.calls[-1][1] == [
        "logs", "--project=/p", "--connections", "--wire", "--grep=-v secret", "--host=*.example.org",
        "--method=POST", "--status=4xx", "--outcome=pentest-all", "--regex", "--case", "-n", "5"]
    for bad in ({"regex": True}, {"outcome": "maybe"}, {"host": "a\nb"}, {"grep": "x" * 501}, {"case": "yes", "grep": "x"}):
        status, out = logged_in("POST", path, {"project": "/p", **bad})
        assert status == 400, bad
    assert any(test(["logs", "/d", "--connections", "--wire", "--grep=x"]) and "search" in what for _, what, test in w.NEWER)


def test_the_apps_filters_go_to_the_hosts_logs_command_too(logged_in):
    """0.2.86: what the app's Connections page filters by - the outcome problems, the kind, the content type, size and
    time as ranges - goes to sandbox-ai logs --connections there as well (a host before 0.2.86 is told it cannot)."""
    path = "/api/hosts/ct1/connections"
    status, out = logged_in("POST", path, {"project": "/p", "outcome": "problems", "kind": "udp,tcp",
                                           "content_type": "image", "size": "10k-2M", "time": "10:15-11:00",
                                           "host": "!github", "count": 5})
    assert status == 200 and logged_in.runner.calls[-1][1] == [
        "logs", "--project=/p", "--connections", "--wire", "--host=!github", "--outcome=problems", "--kind=udp,tcp",
        "--content-type=image", "--size=10k-2M", "--time=10:15-11:00", "-n", "5"]
    for bad in ({"kind": "a\nb"}, {"size": "x" * 101}, {"time": 5}, {"outcome": "problem"}):
        status, out = logged_in("POST", path, {"project": "/p", **bad})
        assert status == 400, bad
    newer = [what for _, what, test in w.NEWER if test(["logs", "/d", "--connections", "--wire", "--kind=udp"])]
    assert newer and any("kind" in what for what in newer)
    assert any(test(["logs", "/d", "--connections", "--outcome=problems"]) for _, _, test in w.NEWER)
    assert w.CONN_FILTERS_SINCE > w.WIRE_VIEW_SINCE


def test_the_card_has_the_search_and_the_filters():
    script = (WEB / "app.js").read_text()
    for needle in ('id: "requests-host"', 'id: "requests-method"', 'id: "requests-status"', 'id: "requests-outcome"',
                   'id: "requests-regex"', 'id: "requests-case"', 't("Reset filters")', "FILTER_STORE",
                   'id: "requests-kind"', 'id: "requests-type"', 'id: "requests-size"', 'id: "requests-time"',
                   '["problems", N_("problems (refused, errors, failed)")]',
                   "...marked(wireText(view, part.value), needle, regex.checked, cased.checked)"):
        assert needle in script, needle


def test_copy_as_asks_the_hosts_logs_command_for_one_request(logged_in):
    """0.2.84: Copy as curl command / Python script / Ruby script of a request - sandbox-ai logs --connections --as KIND
    --id ID there (replay_export.py: as it went over the wire, the proxy's credentials stars)."""
    path = "/api/hosts/ct1/connections"
    logged_in.runner.answers[("logs",)] = (0, "# Sends the request again\ncurl --http1.1 'https://example.org/'\n", "")
    status, out = logged_in("POST", path, {"project": "/p", "export": "curl", "id": "12.3"})
    assert status == 200 and logged_in.runner.calls[-1][1] == ["logs", "--project=/p", "--connections", "--as=curl",
                                                               "--id=12.3"]
    assert out["export"].startswith("# Sends the request again")
    for bad in ({"export": "perl", "id": "1.1"}, {"export": "curl"}, {"export": "curl", "id": "1"},
                {"export": "ruby", "id": "--json"}, {"export": "python", "id": 3}):
        status, out = logged_in("POST", path, {"project": "/p", **bad})
        assert status == 400, bad
    assert any(test(["logs", "/d", "--connections", "--as=ruby", "--id=1.1"]) and "curl" in what
               for _, what, test in w.NEWER)
    script = (WEB / "app.js").read_text()
    for needle in ("REQUEST_EXPORTS", 'N_("Copy as curl command")', 'N_("Copy as Python script")',
                   'N_("Copy as Ruby script")', "copyExport(x.id, kind)", "export: kind, id"):
        assert needle in script, needle


def test_what_only_0_2_86_reads_so_is_told_to_an_older_host():
    """Review 0.2.86: a host before 0.2.86 took --host=!github as the host named "!github" and --method=GET,POST as
    the method "GET,POST" - an empty list, no word why. Both need 0.2.86 now (as --kind and the rest)."""
    def newer(*args):
        return [since for since, _, test in w.NEWER if test(["logs", "/d", "--connections", "--wire", *args])]
    for args in (["--host=!github"], ["--host=-github"], ["--method=GET,POST"]):
        assert w.CONN_FILTERS_SINCE in newer(*args), args
    for args in (["--host=*.example.org"], ["--method=GET"]):
        assert w.CONN_FILTERS_SINCE not in newer(*args), args
