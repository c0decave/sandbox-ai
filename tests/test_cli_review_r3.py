"""CLI output review round R3 (2026-12-30): standard error, the help pages and the remote forms as a human reads them.

- every help page within the terminal's width (80 and 160 columns, colour on and off): the hand-laid tables of a
  command's notes (approvals, kits) keep each row's text under its column, the examples' notes and the last line
  wrap, a usage of its own wraps, the pages written by hand (update, version, build) are laid out as a parser's;
- sandbox-ai's own messages on standard error wider than the terminal wrapped between their words on a terminal
  (main.py's commands and the agents' launcher: textout.fitted, R1), never in a pipe; an error that names nothing
  found is red;
- a wrong option of list/stop/... shows that command's usage line, a management command alone its help (or its one
  look), never argparse's "the following arguments are required";
- `hosts list` and `hosts test`: another host's error lines within the width.
Through the real ./sandbox-ai where it can be (a fake HOME; a pseudo-terminal for what only a terminal gets)."""
import fcntl
import importlib.util
import os
from pathlib import Path
import pty
import re
import select
import struct
import subprocess
import sys
import termios
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_render_helpers import ROOT, cli, fake_env, plain, widest  # noqa: E402

SANDBOX = ROOT / "sandbox"


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_for_cli_review_r3", SANDBOX / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


helpstyle = load("helpstyle")
textout = load("textout")


@pytest.fixture
def env(tmp_path):
    (tmp_path / "home").mkdir()
    return fake_env(tmp_path / "home")


def on_terminal(env, *argv, columns=80, colour=True, timeout=60):
    """./sandbox-ai ARGV on a pseudo-terminal COLUMNS wide (standard input, output and error): what it shows, and
    its exit status."""
    environment = {key: value for key, value in env.items() if key not in ("COLUMNS", "NO_COLOR", "FORCE_COLOR")}
    environment["TERM"] = "xterm-256color"
    if not colour:
        environment["NO_COLOR"] = "1"
    controller, terminal = pty.openpty()
    fcntl.ioctl(terminal, termios.TIOCSWINSZ, struct.pack("HHHH", 40, columns, 0, 0))
    process = subprocess.Popen([str(ROOT / "sandbox-ai"), *argv], stdin=terminal, stdout=terminal, stderr=terminal,
                               cwd=env["HOME"], env=environment, close_fds=True, start_new_session=True)
    os.close(terminal)
    shown, end = b"", time.monotonic() + timeout
    while time.monotonic() < end:
        ready, _, _ = select.select([controller], [], [], 0.5)
        if ready:
            try:
                chunk = os.read(controller, 65536)
            except OSError:
                break
            if not chunk:
                break
            shown += chunk
        elif process.poll() is not None:
            break
    status = process.wait(timeout=30)
    os.close(controller)
    return shown.decode("utf-8", "replace").replace("\r\n", "\n"), status


# --- the help pages ----------------------------------------------------------------------------------------------

PAGES = [("approvals",), ("approvals", "allow"), ("approvals", "profiles"), ("kits",), ("net",), ("net", "allow"),
         ("mcp", "start"), ("publish-logins",), ("schedule", "add"), ("vpn", "add"), ("completion",), ("version",),
         ("update",), ("build",), ("claude",)]


@pytest.mark.parametrize("columns", [80, 160])
@pytest.mark.parametrize("colour", [False, True])
@pytest.mark.parametrize("page", PAGES, ids=lambda page: "-".join(page))
def test_every_help_page_fits_the_terminal(env, page, columns, colour):
    env["COLUMNS"] = str(columns)
    done = cli(env, *page, "--help", colour=colour)
    assert done.returncode == 0, done.stderr
    assert widest(done.stdout.splitlines()) <= min(columns, helpstyle.WIDTH), \
        [line for line in plain(done.stdout).splitlines() if len(line) > min(columns, helpstyle.WIDTH)]
    assert ("\x1b[" in done.stdout) == colour


@pytest.mark.parametrize("columns", [80, 160])
def test_a_hand_laid_table_keeps_each_row_s_text_under_its_column(env, columns):
    """The notes of approvals and kits: a row's text whose next lines were a column off came out in fragments, one
    word a line, 50-70 columns in ("(--service bench): every\\n     mirror\\n     (Debian, ...)")."""
    env["COLUMNS"] = str(columns)
    approvals = plain(cli(env, "approvals", "--help").stdout).splitlines()
    kits = plain(cli(env, "kits", "--help").stdout).splitlines()
    for lines in (approvals, kits):
        stray = [line for line in lines if len(line) - len(line.lstrip()) > min(columns, 100) - 30]
        assert not stray, stray
    mirrors = next(index for index, line in enumerate(approvals) if "approvals allow ID --mirrors" in line)
    text = " ".join(line.strip() for line in approvals[mirrors:mirrors + 4])
    assert "a question about a package mirror in a run with a workbench (--service bench): every mirror (Debian, " \
           "PyPI, npm, crates.io) for the run, in one step" in text, approvals[mirrors:mirrors + 4]
    imported = next(index for index, line in enumerate(kits) if "kits host-import ID..." in line)
    assert "copy the chosen ones into a kit or a project's memory" in " ".join(
        line.strip() for line in kits[imported:imported + 5])


def test_the_layout_of_a_hand_laid_table_itself():
    text = ("  sandbox-ai thing allow ID --mirrors          a question about a mirror in a run\n"
            "                                             with a workbench (--service bench): every mirror for\n"
            "                                             the run\n"
            "  sandbox-ai thing import ID... --kit KIT | --project DIR  [--agent A]... [--host HOST]\n"
            "                                                                 [--allow-findings]\n"
            "                                                                 copy the chosen ones")
    lines = helpstyle.paragraphs(text, 78).splitlines()
    assert lines[0].startswith("  sandbox-ai thing allow ID --mirrors") and all(len(line) <= 78 for line in lines)
    assert "(--service bench): every mirror for the run" in " ".join(line.strip() for line in lines[:4])
    assert "DIR [--agent A]..." in " ".join(lines)  # (the two spaces in a synopsis are no text column)
    assert lines[-1].strip() == "copy the chosen ones" and lines[-1].startswith(" " * 10 + "copy")


def test_a_short_option_aligned_with_a_long_one_keeps_its_text_in_the_column():
    text = ("  -pu, --podman-url URL    Build with the Podman service at URL (another machine)\n"
            "  -p,  --pin VERSION       Install exactly this agent version (one agent only); also --build-arg X=Y")
    lines = helpstyle.paragraphs(text, 60).splitlines()
    assert lines[2].startswith("  -p,  --pin VERSION       Install exactly")
    assert lines[3].startswith(" " * 27) and lines[3][27] != " ", lines


def test_the_build_help_is_laid_out_and_keeps_the_fingerprint(env):
    env["COLUMNS"] = "80"
    lines = cli(env, "build", "--help").stdout.splitlines()
    assert "  EF6E 286D DA85 EA2A 4BA7  DE68 4E2C 6E87 9329 8290" in lines
    pin = next(index for index, line in enumerate(lines) if line.startswith("  -p,  --pin VERSION"))
    assert lines[pin + 1].startswith(" " * 27 + "only); also --build-arg"), lines[pin:pin + 2]
    assert lines[6].startswith("  AGENT       codex, claude, opencode")


def test_examples_notes_the_last_line_and_a_usage_of_its_own_wrap(env):
    env["COLUMNS"] = "80"
    allow = cli(env, "net", "allow", "--help").stdout.splitlines()
    row = allow.index("  sandbox-ai net allow web -A pypi.org")  # (R2: a note too long beside it goes below)
    assert allow[row + 1] == "        pypi.org (HTTPS) for the running start web"
    profiles = cli(env, "approvals", "profiles", "--help").stdout.splitlines()
    assert profiles[-2:] == ["Run 'sandbox-ai approvals profiles COMMAND --help' for more information on a",
                             "command."]
    schedule = cli(env, "schedule", "add", "--help").stdout.splitlines()
    assert schedule[0].startswith("Usage:  sandbox-ai schedule add NAME --every|--at|--cron WHEN")
    assert "AGENT [OPTIONS] [-- ARGS]" in schedule[1] and len(schedule[0]) <= 80


def test_the_agent_s_examples_keep_two_spaces_before_their_note(env):
    env["COLUMNS"] = "160"
    text = cli(env, "claude", "--help").stdout
    assert "  sandbox-ai claude -w ~/src/app -p development -D  PyPI, GitHub, both APIs; no prompts" in text


def test_fitted_lays_out_a_hand_written_page():
    text = ("Usage:  sandbox-ai thing [OPTIONS] [--all] [--yes] [--dry-run] [--json] [--newest] [--no-restart] "
            "[--hosts [HOST,...|all]]\n\nWhat it does, in a sentence that goes on and on, longer than a line of the "
            "terminal it is shown on.\n\nOptions:\n  --all   Everything in one go: itself, the servers and the images, "
            "then the restart of what runs\n          (the plan first)")
    lines = helpstyle.fitted(text, 60).splitlines()
    assert all(len(line) <= 60 for line in lines), lines
    assert lines[1].startswith(" " * len("Usage:  sandbox-ai thing ")) and "[--hosts [HOST,...|all]]" in text
    assert "  --all   Everything in one go: itself, the servers and the" in lines


# --- standard error on a terminal --------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", [False, True])
def test_a_long_error_of_a_command_wraps_on_a_terminal(env, colour):
    shown, status = on_terminal(env, "report", "nosuch", columns=80, colour=colour)
    lines = [line for line in shown.split("\n") if line.strip()]
    assert status == 1 and len(lines) >= 2, shown
    assert all(len(plain(line)) <= 80 for line in lines), lines
    assert plain(lines[0]).startswith("sandbox-ai report: no run or start named nosuch:")
    assert all(plain(line).startswith("  ") for line in lines[1:])
    if colour:  # (red from its first line to its end)
        assert "\x1b[31m" in lines[0] and lines[-1].endswith("\x1b[0m"), lines
    else:
        assert "\x1b[" not in shown


def test_in_a_pipe_an_error_stays_one_line(env):
    env["COLUMNS"] = "80"
    done = cli(env, "report", "nosuch")
    assert done.returncode == 1 and len(done.stderr.strip().splitlines()) == 1 and len(done.stderr) > 100


@pytest.mark.parametrize("colour", [False, True])
def test_the_launcher_s_refusal_wraps_on_a_terminal(env, colour):
    shown, status = on_terminal(env, "claude", "--mode", "bogus", columns=60, colour=colour)
    lines = [line for line in shown.split("\n") if line.strip()]
    assert status == 2 and all(len(plain(line)) <= 60 for line in lines), lines
    assert "invalid choice: 'bogus'" in " ".join(plain(line).strip() for line in lines), lines
    assert ("\x1b[31m" in shown) == colour


def test_an_error_that_names_nothing_found_is_red(env):
    done = cli(env, "stop", "nosuch", colour=True)
    assert done.returncode == 1 and "\x1b[31m nothing named nosuch" in done.stderr, repr(done.stderr)
    assert "\x1b[31m" in textout.message("sandbox-ai hosts: no host nas; see: sandbox-ai hosts list", colour=True)
    assert "\x1b[31m" in textout.message("sandbox-ai devices: no sandbox is running", colour=True)
    assert "\x1b[31m" not in textout.message("sandbox-ai hosts: no host key yet: asked", colour=True)


# --- what a wrong or a bare command says -------------------------------------------------------------------------

@pytest.mark.parametrize("command", ["list", "ps", "stop"])
def test_a_wrong_option_shows_the_command_s_own_usage(env, command):
    done = cli(env, command, "--bogus")
    assert done.returncode == 2
    assert done.stderr.startswith(f"usage: sandbox-ai {command} [-h]"), done.stderr
    assert f"sandbox-ai {command}: error: unrecognized arguments: --bogus" in done.stderr


def test_no_management_command_alone_ends_in_argparse_s_refusal(env):
    main = load("main")
    commands = [word for title, rows in main.HELP if title == "Management Commands" for name, _ in rows
                for word in name.split(", ")]
    assert len(commands) > 30
    for command in commands:
        done = cli(env, command, timeout=60)
        assert "arguments are required" not in done.stderr and "Traceback" not in done.stderr, (command, done.stderr)
    shown = cli(env, "agents")
    assert shown.returncode == 0 and shown.stdout.startswith("Usage:  sandbox-ai agents COMMAND")
    listed = cli(env, "session")  # (a command that has a list lists alone - hotfix round 2's rule; cli review R5)
    assert listed.returncode == 0 and listed.stdout == cli(env, "session", "list").stdout
    policy = cli(env, "policy")
    assert policy.returncode == 0 and "policy" in policy.stdout


# --- another host's lines ----------------------------------------------------------------------------------------

def test_hosts_list_and_test_keep_another_host_s_error_within_the_width(tmp_path, monkeypatch):
    monkeypatch.setenv("COLUMNS", "80")
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    hosts = load("hosts")
    hosts.save({"box": hosts.check("box", {"ssh": "user@ct1", "port": 22})})
    error = ("ssh: connect to host ct1 port 22: No route to host (SSH: is the key in ~/.ssh/authorized_keys there, "
             "and the host reachable?)")
    monkeypatch.setattr(hosts, "shares_pending", lambda *a, **k: None)
    monkeypatch.setattr(hosts, "statuses", lambda names, **k: {"box": {
        "name": "box", "version": None, "error": error, "problem": None, "missing": False, "fixed": []}})
    said = []
    assert hosts.cli(["list"], said.append) == 0
    assert widest(said) <= 80, said
    note = " ".join(line.strip() for line in said[said.index(next(line for line in said if line.startswith("box:"))):])
    assert note == f"box: {error} - sandbox-ai hosts test box checks it again"
    said.clear()
    hosts.test_said("box", {"ssh": False, "error": error, "fixed": [], "warnings": [], "doctor": None}, said.append)
    assert said[0] == "box: ssh failed" and widest(said) <= 80 and all(line.startswith("  ") for line in said[1:])
