"""Several agents, check 1 of 2 (2026-11-28, docs/reviews/multi-agent-2026-11-28/check-1-matrix.md): the web
interface's ways - the start form with --with and --helper (its fix plan, what the page asks about before the
start), Add agent on a running start, Make it a team - with the host's sandbox-ai the REAL ./sandbox-ai of a fake
host (live_fakes.Host: Podman faked; a running start is a fake Podman run that lasts). Passing where it works,
xfail(strict) with the finding where it does not."""
import json
import shutil

import pytest

import live_fakes
import test_web as tw  # noqa: F401
from test_web import home, logged_in  # noqa: F401  (fixtures)
from test_multi_agent_matrix import LAN_SERVER, USERS, ended, running_start, short_host

def real(host):
    """The web's runner (hosts.run as the Api calls it) as the local host's sandbox-ai: HOST's ./sandbox-ai."""
    def run(name, args, timeout=120, input=None):
        done = host.run(*args, timeout=max(timeout, 60))
        return done.returncode, done.stdout, done.stderr
    return run


@pytest.fixture
def web(logged_in, monkeypatch):  # noqa: F811
    host = short_host()
    host.env["SANDBOX_AI_SECRETS_PLAIN"] = "1"
    logged_in.svc.api.runner = real(host)
    monkeypatch.setattr(tw.w, "newer_needed", lambda name, args, runner=None: None)  # (this checkout is that host's sandbox-ai)
    monkeypatch.setattr(tw.w, "as_given_on", lambda name, runner=None: True)
    logged_in.host = host
    yield logged_in
    live_fakes.end_processes(host.leftovers(wait=1))
    shutil.rmtree(host.directory, ignore_errors=True)


def fix_plan(web, agent, options):
    return web("POST", "/api/hosts/local/fix-plan", {"agent": agent, "workspace": str(web.host.workspace),
                                                     "options": options})


def test_the_start_form_with_a_companion_and_a_helper_is_planned(web):
    status, plan = fix_plan(web, "claude", ["--with", "codex", "--helper", "opencode"])
    assert status == 200, plan
    ids = [fix["id"] for fix in plan["fixes"]]
    assert "image:localhost/team-sandbox:latest" in ids and "image:opencode" in ids, ids


def test_the_start_form_names_the_logins_of_the_added_agents(web):
    status, plan = fix_plan(web, "claude", ["--with", "codex", "--helper", "qwen"])
    ids = [fix["id"] for fix in plan["fixes"]]
    assert {"login:claude", "login:codex", "login:qwen"} <= set(ids), ids


@pytest.mark.parametrize("agent, options", [
    pytest.param("opencode", ["--with", "opencode2"], id="opencode-beside-opencode2"),
    pytest.param("opencode", [*USERS, "--with", "codex"], id="users-case-with-codex"),
])
def test_the_start_forms_fix_plan_says_what_the_start_says(web, agent, options):
    """The page asks about the fix plan's fixes before it opens the start's terminal: where the start itself is
    refused (its dry run), the plan must say so - not offer minutes of building first."""
    host = web.host
    assert host.run("llm", "add", "macbook", "--kind", "lmstudio", "--url", f"http://{LAN_SERVER}", "--model",
                    "qwen3-coder").returncode == 0
    assert host.run("vpn", "add", "tor1", "--tor").returncode == 0
    dry = host.run(agent, *options, "--workspace", str(host.workspace), "--dry-run")
    if dry.returncode == 0:
        pytest.skip("the start is not refused any more (R3 fixed): nothing for the plan to say")
    status, plan = fix_plan(web, agent, options)
    assert status != 200, plan


def test_add_agent_on_a_running_start(web):
    process = running_start(web.host, "w1", "claude")
    try:
        status, listed = web("GET", "/api/hosts/local/starts/w1/agents")
        assert status == 200 and listed["ok"] and "codex" in listed["can"]["companion_restart"], listed
        status, plan = web("POST", "/api/hosts/local/starts/w1/agents", {"agent": "codex", "dry_run": True})
        assert status == 200 and plan["would"] == "restart" and plan["restart"][-2:] == ["--with", "codex"], plan
        status, plan = web("POST", "/api/hosts/local/starts/w1/agents", {"agent": "codex", "helper": True,
                                                                          "dry_run": True})
        assert status == 200 and plan["would"] == "live" and plan["kind"] == "helper", plan
    finally:
        ended(web.host, process, "w1")


def test_add_agent_on_a_run_without_a_kept_start_says_what_the_agent_needs(web):
    process = running_start(web.host, "w2", "claude", "--no-keep")
    try:
        status, refused = web("POST", "/api/hosts/local/starts/w2/agents", {"agent": "codex", "dry_run": True})
        assert refused.get("ok") is False
        assert "--mcp NAME" not in refused["error"] and "--with codex" in refused["error"], refused
    finally:
        ended(web.host, process, "w2")
