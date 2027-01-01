"""Review 0.2.92, area cli, round 1: the findings fixed (docs/reviews/092/cli-r1.md)."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

from cli_render_helpers import cli, fake_env

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(f"{name}_review_092_cli_r1", ROOT / "sandbox" / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def env(tmp_path):
    (tmp_path / "home").mkdir()
    return fake_env(tmp_path / "home")


# F1: a command given --json that failed printed its error as text on standard error only - nothing on standard
# output a program could parse (mcp show/logs/export/remove/check, net, llm, logs, why, checkpoint, presets ...),
# while vpn, usage and service answered {"ok": false, ...}. Now one shared helper (main.py) answers every failing
# --json command whose standard output stayed empty with {"ok": false, "error": ..., "status": N}; standard error
# says it as before.

@pytest.mark.parametrize("argv, error", [
    (["mcp", "show", "nope", "--json"], "no MCP server nope"),
    (["mcp", "logs", "nope", "--json"], "no MCP server nope"),
    (["llm", "show", "nope", "--json"], "no LLM endpoint nope"),
    (["why", "nope", "--json"], "nothing named nope runs or is kept"),
    (["logs", "nope", "--json"], "no log directory or start named nope"),
    (["presets", "show", "nope", "-j"], "no preset 'nope'"),
    (["stop", "nope", "--json"], "unrecognized arguments: --json"),  # (argparse's refusal: status 2)
])
def test_a_failing_json_command_answers_json_on_standard_output(env, argv, error):
    done = cli(env, *argv)
    assert done.returncode != 0
    answer = json.loads(done.stdout)
    assert answer["ok"] is False and answer["status"] == done.returncode
    assert answer["error"].startswith(error), answer
    assert not answer["error"].startswith("sandbox-ai ")  # (the command's own label left out, as vpn's)
    assert error in done.stderr  # (said on standard error as before: the app and a human read it there)


def test_a_command_that_answers_json_itself_is_left_as_it_is(env):
    done = cli(env, "vpn", "show", "nope", "--json")
    assert done.returncode == 1
    answer = json.loads(done.stdout)  # (one document: never a second one after it)
    assert answer["code"] == "fixes" and "status" not in answer


def test_success_and_a_command_without_json_are_unchanged(env):
    done = cli(env, "secrets", "list", "--json")
    assert done.returncode == 0 and json.loads(done.stdout) == []
    done = cli(env, "mcp", "show", "nope")
    assert done.returncode == 1 and done.stdout == "" and "no MCP server nope" in done.stderr


def test_a_json_word_for_the_agent_after_the_double_dash_is_not_the_commands(env):
    done = cli(env, "logs", "nope", "--", "--json")
    assert done.returncode != 0 and done.stdout == ""


def test_hosts_run_of_a_json_command_answers_json_when_it_never_reached_the_host(env):
    done = cli(env, "hosts", "run", "nas", "--", "mcp", "show", "x", "--json")
    assert done.returncode == 1
    answer = json.loads(done.stdout)
    assert answer["ok"] is False and answer["error"].startswith("no host nas")


def test_the_json_answer_helper_takes_the_error_from_what_was_said():
    main = module("main")
    assert main.json_wanted("mcp", ["show", "x", "--json"]) and main.json_wanted("list", ["-j"])
    assert not main.json_wanted("logs", ["x", "--", "--json"])
    assert main.json_wanted("hosts", ["run", "nas", "--", "mcp", "show", "--json"])
    assert not main.json_wanted("hosts", ["run", "nas", "--", "mcp", "show"])
    lines = ["usage: sandbox-ai stop [-h] [NAME]", "sandbox-ai stop: error: unrecognized arguments: --json"]
    assert main.json_error("stop", lines) == "unrecognized arguments: --json"
    lines = ["sandbox-ai checkpoint list: no start named x has checkpoints", "  sandbox-ai checkpoint list"]
    assert main.json_error("checkpoint", lines) == "no start named x has checkpoints\n  sandbox-ai checkpoint list"
    assert main.json_error("mcp", ["sandbox-ai mcp: no MCP server x: sandbox-ai mcp list shows them"]) == \
        "no MCP server x: sandbox-ai mcp list shows them"
    assert main.json_error("mcp", []) == ""


# The readers of a command's --json answer that took standard output whatever the exit status (hosts.run's callers,
# the web interface's, the app's host_json ...) still find nothing there when it failed: the shared answer is taken out
# where they read it (hosts.json_failure_left_out; the app's call()), so they go on saying what standard error said.

def test_hosts_run_leaves_the_shared_failure_answer_out_for_its_callers():
    hosts = module("hosts")
    shared = json.dumps({"ok": False, "error": "no MCP server x", "status": 1}) + "\n"
    assert hosts.json_failure_left_out(1, shared) == ""
    own = json.dumps({"ok": False, "error": "no VPN profile", "code": "fixes", "fixes": []})
    assert hosts.json_failure_left_out(1, own) == own
    assert hosts.json_failure_left_out(0, shared) == shared  # (exit status 0: whatever it is, it is the answer)
    assert hosts.json_failure_left_out(2, shared) == shared  # (another status than the one it names)
    assert hosts.json_failure_left_out(1, "not json") == "not json"


def test_hosts_run_of_a_local_failing_json_command_gives_its_callers_no_stdout(env, monkeypatch):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    hosts = module("hosts")
    status, out, err = hosts.run("local", ["mcp", "show", "nope", "--json"], timeout=60)
    assert status == 1 and out == "" and "no MCP server nope" in err


# F2: `sandbox-ai top --host nas` (also --watch, and `stats usage --host nas`) with no host nas in `sandbox-ai hosts`
# ended in a Python traceback (hosts.argv's ValueError through monitor.on_host); now one line, exit status 1 - and with
# --json the shared answer (F1).

@pytest.mark.parametrize("argv", [["top", "--host", "nas"], ["top", "--host", "nas", "--watch", "1"],
                                  ["stats", "usage", "--host", "nas"]])
def test_top_and_stats_of_a_host_not_known_say_so_in_one_line(env, argv):
    done = cli(env, *argv)
    assert done.returncode == 1 and "Traceback" not in done.stderr
    assert done.stderr.strip().splitlines() == [f"sandbox-ai {argv[0]}: no host nas; see: sandbox-ai hosts list"]
    done = cli(env, *argv, "--json")
    assert json.loads(done.stdout)["error"] == "no host nas; see: sandbox-ai hosts list"


# F3 (low): sandbox-ai's own --color with a value it does not know, before the command (sandbox-ai --color=bogus list,
# sandbox-ai --color list), was taken for the command: "unknown command '--color=bogus'". Now it says what it takes.

@pytest.mark.parametrize("argv", [["--color=bogus", "list"], ["--color", "bogus", "list"], ["--colour"],
                                  ["--color", "list"]])
def test_a_color_option_with_a_value_it_does_not_know_says_what_it_takes(env, argv):
    done = cli(env, *argv)
    assert done.returncode == 2 and "unknown command" not in done.stderr
    assert "--color takes auto, always or never" in done.stderr
