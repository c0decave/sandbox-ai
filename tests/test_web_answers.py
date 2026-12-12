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
