"""hosts.there_plan: a start the host refuses without naming fixes in its refusal - "Unknown MCP server: calculator"
is refused where the options are read, before the launcher's refusal line with its fixes - is still asked for its
own --fix-plan, which knows what brings it (live 2026-12-25: a copy of a session with an MCP server to a host that
had none of it ended with "add a server with sandbox-ai mcp add", with --fix too)."""
import json

from test_session_state import isolated, m  # noqa: F401

FIX = {"id": "mcp:calculator", "kind": "mcp", "name": "calculator", "missing": "the MCP server calculator is not added "
       "on this host", "title": "add it from its signed catalog", "commands": [["sandbox-ai", "mcp", "add",
                                                                               "mcp:calculator"]],
       "duration": "a download", "needed": True, "verdict": "offered", "options": None, "choice": ""}
START = ["claude", "--no-config", "--mcp", "calculator"]


def host(plan, dry=(1, "", "agent-sandbox: Unknown MCP server: calculator; defined: demo\n")):
    calls = []

    def via(name, args, timeout=120):
        calls.append(list(args))
        if "--dry-run" in args:
            return dry
        return (0, json.dumps(plan), "") if plan is not None else (2, "", "unrecognized arguments: --fix-plan")
    return via, calls


def test_a_refusal_without_fixes_is_still_asked_for_the_hosts_plan():
    via, calls = host({"fixes": [FIX], "mode": "medium"})
    fixes, mode = m.hosts().there_plan("ct1", START, via=via)
    assert [fix["id"] for fix in fixes] == ["mcp:calculator"] and mode == "medium"
    assert fixes[0]["commands"] == [["sandbox-ai", "hosts", "run", "ct1", "--", "mcp", "add", "mcp:calculator"]]
    assert calls == [["claude", "--dry-run", "--no-config", "--mcp", "calculator"],
                     ["claude", "--fix-plan", "--no-config", "--mcp", "calculator"]]


def test_a_plan_that_names_nothing_the_start_needs_says_nothing():
    optional = {**FIX, "id": "login:claude", "kind": "login", "needed": False}
    for plan in ({"fixes": []}, {"fixes": [optional]}, None, {"fixes": "x"}):
        via, _ = host(plan)
        assert m.hosts().there_plan("ct1", START, via=via) == ([], None)


def test_a_start_that_is_not_refused_asks_for_no_plan():
    via, calls = host({"fixes": [FIX]}, dry=(0, "{}", ""))
    assert m.hosts().there_plan("ct1", START, via=via) == ([], None) and len(calls) == 1
