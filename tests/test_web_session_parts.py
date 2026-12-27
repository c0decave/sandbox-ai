"""The web interface's Parts… of a running start: what runs for it (sandbox-ai session parts NAME --json on its host -
its agent's container, the proxy, the VPN, the browser, Cairn, services ...), read only; a host whose sandbox-ai is
older than the release that lists them is said to need an update (RUNNING_PARTS_SINCE), never run blindly."""
import json

import test_web as tw  # noqa: F401
from test_web import home, logged_in  # noqa: F401  (fixtures)

PARTS = {"start": "web", "run": "claude-1", "state": "running", "agent": "claude", "parts": [], "removed": [],
         "components": [{"kind": "cairn", "name": "Cairn", "state": "running", "fact": "its board at "
                         "http://127.0.0.1:8000: this sandbox's loopback", "detail": {"port": "8000"},
                         "option": ["--cairn"], "how": "start", "container": "agent-claude-1-service-cairn",
                         "since": None, "why": "", "expected": True}], "options": [], "verdicts": {}, "notes": []}


def test_what_runs_for_a_start_is_listed_on_its_host(logged_in):
    logged_in.runner.answers[("session", "parts")] = (0, json.dumps(PARTS), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/parts")
    assert status == 200 and out["components"][0]["kind"] == "cairn", out
    assert logged_in.runner.calls[-1][1][-5:] == ["session", "parts", "--json", "--", "web"]


def test_an_older_sandbox_ai_is_said_to_need_an_update(logged_in):
    logged_in.runner.answers[("session", "parts")] = (2, "", "sandbox-ai session: error: argument command: invalid "
                                                           "choice: 'parts'")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/parts")
    assert status in (409, 502) and out.get("code") == "host-too-old", out  # (the page offers its update)


def test_the_release_it_needs_is_one_constant():
    assert any(since == tw.w.RUNNING_PARTS_SINCE and test(["session", "parts", "--json", "--", "x"])
               for since, _, test in tw.w.NEWER)
