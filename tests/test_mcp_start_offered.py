"""`sandbox-ai mcp start NAME` refused with a fix (dead-end round R01, 0.2.90): an instance of it running with another
definition or other rules, behind another VPN, a team's board a running start uses - each refusal carries the fix
(stop it: stop_first), but the command only printed its text: a terminal got a line to type, the app's and the web
page's Start a box with that line. Now a terminal is asked and the fix done, then the start again; with --json (the
app, the web page) the refusal is the live refusal's JSON with its fixes - for a start's own server (--for) too."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_mcp as tm  # noqa: E402
from test_mcp import isolated  # noqa: E402,F401  (fixture)

m = tm.m


def refusal():
    return m.stop_first("MCP server demo is running with a different definition or other rules; stop it first: "
                        "sandbox-ai mcp stop demo", "demo")


@pytest.fixture
def starting(monkeypatch):
    """mcp start demo: its checks pass, ensure_running refuses once (a running instance of another definition)."""
    calls, offered = [], []
    monkeypatch.setattr(m, "start_problems", lambda a, names, *rest, **kw: ([], {}, []))
    monkeypatch.setattr(m, "claim_server", lambda instance: None)

    def ensure_running(name, a, vpn=None):
        calls.append(name)
        if len(calls) == 1:
            raise refusal()
        return "started"
    monkeypatch.setattr(m, "ensure_running", ensure_running)

    def offer(error, **kw):
        offered.append([item["commands"] for item in error.fixes])
        return ["mcp:demo"]
    monkeypatch.setattr(m.launcher(), "offer_fixes", offer)
    return calls, offered


def test_on_a_terminal_the_fix_is_offered_and_the_start_goes_on(starting):
    calls, offered = starting
    assert m.cli(["start", "demo"]) == 0
    assert offered == [[[["sandbox-ai", "mcp", "stop", "demo"]]]] and calls == ["demo", "demo"]


def test_with_json_the_refusal_is_the_live_refusal_with_its_fixes(starting, capsys):
    calls, offered = starting
    assert m.cli(["start", "demo", "--json"]) == 1
    printed = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert printed["ok"] is False and printed["code"] == "fixes" and "different definition" in printed["error"]
    assert [item["commands"] for item in printed["fixes"]] == [[["sandbox-ai", "mcp", "stop", "demo"]]]
    assert offered == [], "a program asks itself"
    assert m.cli(["start", "demo", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "started"


def test_a_start_for_a_start_with_json_says_its_refusal_as_json(monkeypatch, capsys):
    monkeypatch.setattr(m, "attach", lambda *args, **kwargs: (_ for _ in ()).throw(refusal()))
    assert m.cli(["start", "demo", "--for", "web", "--json"]) == 1
    printed = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert printed["ok"] is False and [item["commands"] for item in printed["fixes"]] == [
        [["sandbox-ai", "mcp", "stop", "demo"]]]


# --- the web page: its Start (POST /api/hosts/HOST/mcp/NAME/start) ----------------------------------------------------

from test_web import home, logged_in  # noqa: E402,F401  (fixtures)


def test_the_web_start_offers_the_refusals_fix_there(logged_in):
    printed = json.dumps(m.launcher().live_refusal(refusal()))
    logged_in.runner.answers[("mcp", "start", "--json", "demo")] = (1, printed, "sandbox-ai mcp: refused")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/start", {})
    assert status == 409 and out.get("code") == "fix-there", out
    assert "mcp stop demo" in json.dumps(out) and logged_in.runner.calls[-1][1] == ["mcp", "start", "--json", "demo"]


def test_the_web_start_on_a_host_before_this_takes_it_without_json(logged_in):
    logged_in.runner.answers[("mcp", "start", "--json")] = (1, "", "sandbox-ai mcp: --restart and --json go with "
                                                                    "--for START\n")
    logged_in.runner.answers[("mcp", "start", "demo")] = (0, "", "")
    status, out = logged_in("POST", "/api/hosts/ct1/mcp/demo/start", {})
    assert status == 200, out
    assert [args for _, args in logged_in.runner.calls[-2:]] == [["mcp", "start", "--json", "demo"],
                                                                  ["mcp", "start", "demo"]]
