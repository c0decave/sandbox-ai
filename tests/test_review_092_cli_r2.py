"""Review 0.2.92, area cli, round 2: the findings fixed (docs/reviews/092/cli-r2.md)."""
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

from cli_render_helpers import cli, fake_env

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "sandbox" / "main.py"


def module(name):
    spec = importlib.util.spec_from_file_location(f"{name}_review_092_cli_r2", ROOT / "sandbox" / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def env(tmp_path):
    (tmp_path / "home").mkdir()
    return fake_env(tmp_path / "home")


# F1: `sandbox-ai update` (also --help, --check, every form but --all and the update mode's) ended in a traceback:
# "UnboundLocalError: cannot access local variable 'here'" - main() took the name for host_run_here's answer, which
# made the module's here() a local name of all of main() (review 0.2.92 mcp r2).

def test_update_help_runs_without_a_traceback(env):
    done = cli(env, "update", "--help")
    assert "Traceback" not in done.stderr, done.stderr
    assert done.returncode == 0 and "update" in done.stdout


def test_main_names_no_local_that_hides_a_function_of_its_module():
    import ast
    import symtable
    source = MAIN.read_text()
    functions = {node.name for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)}
    table = next(child for child in symtable.symtable(source, str(MAIN), "exec").get_children()
                 if child.get_name() == "main")
    hidden = [symbol.get_name() for symbol in table.get_symbols()
              if symbol.is_local() and symbol.is_assigned() and symbol.get_name() in functions]
    assert hidden == []


# F2: Ctrl-C on a command run in the dispatcher's process (list --watch, a slow mcp/llm/hosts command ...) ended in
# Python's KeyboardInterrupt traceback. Now without one, still ended by the signal (a shell's loop stops too).

def test_ctrl_c_ends_a_command_by_its_signal_without_a_traceback(env):
    first = cli(env, "list", "--json", "--watch")
    stamp = json.loads(first.stdout)["stamp"]
    process = subprocess.Popen([sys.executable, "-I", str(MAIN), "list", "--json", "--watch", "--since", stamp,
                                "--timeout", "25"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, start_new_session=True)
    time.sleep(4)
    assert process.poll() is None, process.communicate()
    process.send_signal(signal.SIGINT)
    out, err = process.communicate(timeout=30)
    assert "Traceback" not in err, err
    assert process.returncode == -signal.SIGINT and out == ""  # (ended by the signal, as Python ends one)


# F3: a command run with its standard output closed (`sandbox-ai why x --json >&-`, a service started without one)
# ended in a traceback: AttributeError: 'NoneType' object has no attribute 'write' / 'flush'.

@pytest.mark.parametrize("argv", [["why", "nope", "--json"], ["why", "nope"], ["list", "--json"]])
def test_a_closed_standard_output_is_no_traceback(env, argv):
    done = subprocess.run([sys.executable, "-I", str(MAIN), *argv], env=env, capture_output=False,
                          stdout=None, stderr=subprocess.PIPE, text=True, timeout=120,
                          preexec_fn=lambda: os.close(1))
    assert "Traceback" not in done.stderr, done.stderr


# F4: a --json command refused by the dispatcher before it ran - another user's start of a user that does not exist
# (logs|report --user U NAME), a host tool it needs missing (folder own without Podman, privacy-check without git),
# the shell's folder gone - said its error on standard error only, not the shared {"ok": false} answer (r1, F1).

def test_a_json_command_refused_before_it_runs_answers_json(env):
    # As another user than root (CI #259's runners run the tests as one): refused before the user is looked up.
    done = cli({**env, "SANDBOX_AI_TEST_EUID": "1000"}, "logs", "--user", "nobody-review-r2", "web", "--json")
    assert done.returncode == 1
    answer = json.loads(done.stdout)
    assert answer["ok"] is False and answer["status"] == 1 and "only root can" in answer["error"]
    assert not answer["error"].startswith("sandbox-ai ")
    if os.geteuid() != 0:
        return  # (root alone reaches the lookup of the user; as another user this test cannot be root)
    done = cli(env, "logs", "--user", "nobody-review-r2", "web", "--json")
    assert done.returncode == 1
    answer = json.loads(done.stdout)
    assert answer["ok"] is False and answer["status"] == 1 and "nobody-review-r2" in answer["error"]
    assert not answer["error"].startswith("sandbox-ai ")


def test_a_json_command_lacking_a_host_tool_answers_json(monkeypatch, capsys):
    main = module("main")
    monkeypatch.setattr("shutil.which", lambda tool, *a, **k: None)
    monkeypatch.setattr(main.sys, "platform", "linux")
    status = main.main(["folder", "own", "--root", "/srv/x", "a", "--json"])
    said = capsys.readouterr()
    assert status == 1
    answer = json.loads(said.out)
    assert answer["ok"] is False and answer["status"] == 1 and "Podman is not installed" in answer["error"]
    assert "Podman is not installed" in said.err
    assert main.main(["folder", "own", "--root", "/srv/x", "a"]) == 1
    assert capsys.readouterr().out == ""  # (without --json: nothing on standard output, as before)


# F5: bash splits a word at = and : (COMP_WORDBREAKS): `sandbox-ai list --color=al<Tab>` reached __complete as
# "--color", "=", "al" and was offered nothing (zsh and fish did complete it).

BASH_CASES = '''
cd "$1"
t() { COMP_LINE="$1"; COMP_POINT=${#COMP_LINE}; shift; COMP_WORDS=("$@"); COMP_CWORD=$(( ${#COMP_WORDS[@]} - 1 ))
      _sandbox_ai; echo "${COMPREPLY[*]}"; }
t 'sandbox-ai list --color=al' sandbox-ai list --color = al
t 'sandbox-ai list --color=' sandbox-ai list --color =
t 'sandbox-ai list --colo' sandbox-ai list --colo
t 'sandbox-ai list --color al' sandbox-ai list --color al
t 'sandbox-ai --color=al' sandbox-ai --color = al
'''


def test_bash_completes_an_option_value_after_its_equals_sign(env, tmp_path):
    completion = module("completion")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "sandbox-ai").write_text(f"#!/bin/sh\nexec {sys.executable} -I {MAIN} \"$@\"\n")
    (bin_dir / "sandbox-ai").chmod(0o755)
    done = subprocess.run(["bash", "-c", completion.BASH + BASH_CASES, "bash", str(tmp_path)], capture_output=True,
                          text=True, timeout=120, env={**env, "PATH": f"{bin_dir}:{env['PATH']}"})
    assert done.stdout.splitlines() == ["always", "auto always never", "--color", "always", "always"], done.stderr


# F6: a command that lists alone (mcp, hosts, llm, secrets ...; policy shows, stats its usage) given --json alone said
# argparse's "the following arguments are required: command" (status 2) - its listing as JSON is what was asked.

@pytest.mark.parametrize("argv", [["mcp", "--json"], ["hosts", "--json"], ["secrets", "--json"], ["policy", "--json"]])
def test_a_command_that_lists_alone_lists_as_json_with_json_alone(env, argv):
    done = cli(env, *argv)
    assert done.returncode == 0, done.stderr
    assert "required" not in done.stderr
    json.loads(done.stdout)


# F7: `sandbox-ai help mcp add` showed mcp's page, not mcp add's; a Tab after `help` offered files.

def test_help_of_a_subcommand_is_its_own_page(env):
    done = cli(env, "help", "mcp", "add")
    assert done.returncode == 0 and done.stdout.startswith("Usage:  sandbox-ai mcp add"), done.stdout[:200]
    assert cli(env, "help", "net").stdout.startswith("Usage:  sandbox-ai net")


def test_a_tab_after_help_offers_the_commands_and_their_subcommands(env):
    assert "mcp" in cli(env, "__complete", "--", "help", "mc").stdout.split()
    offered = cli(env, "__complete", "--", "help", "mcp", "a").stdout.split()
    assert "add" in offered and "__files__" not in offered
