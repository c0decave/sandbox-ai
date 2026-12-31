"""Dead-end round R26: the web page's Make it a team… of a running start (resourcesCard's Agents) - refused for a
paused start or a run of an older sandbox-ai, it said the refusal's words ("resume it (sandbox-ai resume NAME), then:
sandbox-ai team from-session NAME") and nothing to press; a start that cannot lead a team showed no word at all. Now
the refusal's resume or restart is offered right there (liveFixes) and the team made after the resume; agents list's
can.why_team is said, with the restart (can.team_restart) of an older run."""
import shutil

import pytest

from test_web import FAKE_DOM, home, logged_in, run_driver  # noqa: F401 - the fixtures
from test_web_restart_words import card_driver

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
LISTED = {"ok": True, "start": "web", "state": "running", "host_agent": "claude", "team": None,
          "agents": [{"agent": "claude", "kind": "lead", "how": "start", "state": "running"}],
          "can": {"companion_live": [], "companion_restart": [], "helper": [], "team": True, "why": {}}}
TEAM = "POST /api/hosts/ct1/starts/web/team"


@NODE
def test_make_it_a_team_refused_as_paused_resumes_it_and_makes_it(tmp_path):
    paused = {"ok": False, "code": "paused", "resume": "web",
              "error": "web is paused: a team is made of a running start - resume it (sandbox-ai resume web), then: "
                       "sandbox-ai team from-session web"}
    result = run_driver(tmp_path, card_driver({"GET /api/hosts/ct1/starts/web/agents": LISTED, TEAM: paused}, """
  await click("Make it a team…"); await click("Yes, make it a team");
  await click("Resume and go on");
"""), "team-paused")
    paths = [path for path, _ in result["posts"]]
    assert paths.count("/api/hosts/ct1/starts/web/team") == 2, paths
    assert "/api/hosts/ct1/starts/web/resume" in paths, paths
    assert paths.index("/api/hosts/ct1/starts/web/resume") < len(paths) - 1, "made again after the resume"


@NODE
def test_make_it_a_team_refused_for_an_older_run_offers_its_restart(tmp_path):
    old = {"ok": False, "code": "too-old", "restart": ["resume", "web", "--restart"],
           "error": "web was started by an older sandbox-ai, which cannot lead a team while it runs"}
    result = run_driver(tmp_path, card_driver({"GET /api/hosts/ct1/starts/web/agents": LISTED, TEAM: old}, """
  await click("Make it a team…"); await click("Yes, make it a team");
  await click("Restart with it"); await click("Yes, restart it");
"""), "team-old")
    path, body = result["posts"][-1]
    assert path == "/api/hosts/ct1/starts/web/resume" and body.get("restart") is True, result["posts"]


@NODE
def test_a_start_that_cannot_lead_a_team_says_why_with_its_restart(tmp_path):
    listed = {**LISTED, "can": {**LISTED["can"], "team": False, "team_restart": ["resume", "web", "--restart"],
                                "why_team": "web was started by an older sandbox-ai, which cannot lead a team"}}
    result = run_driver(tmp_path, card_driver({"GET /api/hosts/ct1/starts/web/agents": listed}, """
  await click("Restart with it"); await click("Yes, restart it");
"""), "team-why")
    assert "cannot lead a team" in result["text"], result["text"][-400:]
    path, body = result["posts"][-1]
    assert path == "/api/hosts/ct1/starts/web/resume" and body.get("restart") is True, result["posts"]
