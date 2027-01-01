"""The web UI's limits (0.2.92, limits --keep): {"keep": true} becomes --keep (anything else that is no bool is
refused, never an option); the resources card has "Keep for later starts", checked where the start has a kept start
(its `limits --show --json` says "keep"), greyed out where not; Raise of a load warning that suggests --keep sends
it; a host before 0.2.92 is said with its update."""
import json

from test_web import FakeRunner, logged_in, w  # noqa: F401
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "sandbox" / "web"


def test_keep_becomes_the_option_and_is_checked_as_data(logged_in):
    logged_in.runner.answers[("limits",)] = (0, "limits of web: set\nkept for its later starts: --memory 2g\n", "")
    status, out = logged_in("POST", "/api/hosts/local/limits/web", {"memory": "2g", "keep": True, "confirm": True})
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("local", ["limits", "web", "--memory=2g", "--keep"])
    status, out = logged_in("POST", "/api/hosts/local/limits/web", {"memory": "2g", "confirm": True})
    assert status == 200 and "--keep" not in logged_in.runner.calls[-1][1]
    count = len(logged_in.runner.calls)
    status, out = logged_in("POST", "/api/hosts/local/limits/web", {"memory": "2g", "keep": "--rm", "confirm": True})
    assert status == 400 and len(logged_in.runner.calls) == count


def test_a_host_before_0_2_92_is_said_with_its_update():
    test = next(test for since, what, test in w.NEWER if since == w.LIMITS_KEEP_SINCE)
    assert test(["limits", "web", "--memory=2g", "--keep"]) and not test(["limits", "web", "--memory=2g"])


def test_the_card_and_the_monitors_raise_send_keep():
    script = (WEB / "app.js").read_text()
    card = script.split("const limKeep = ")[1].split("Apply limits")[0]
    assert 'checked: true' in card and "limKeep.disabled = f.keep !== true" in card
    assert "if (limKeep.checked && !limKeep.disabled) body.keep = true;" in card
    raise_ = script.split("function monitorWarningRow")[1].split("\n}")[0]
    assert 'keep = argv[4] === "--keep"' in raise_ and "keep ? { keep: true } : {}" in raise_
    assert 'argv.length === 5 && argv[4] === "--keep"' in script.split("function loadSuggested")[1].split("\n}")[0]
