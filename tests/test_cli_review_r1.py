"""CLI output review R1 (2026-12-30): the commands a user runs most, at widths 80 and 160, colour on and off - each test
failed before its fix (through the real entry point where it can)."""
import json
from pathlib import Path

import pytest

from cli_render_helpers import ROOT, cli, fake_env, fits, on_terminal, plain, widest


# --- login without AGENT -----------------------------------------------------------------------------------------
def kept_logins(home):
    """Two stored logins of the fake HOME (sandbox-ai login claude / codex had kept them)."""
    base = Path(home) / "data" / "sandbox-ai" / "auth"
    for agent, target in (("claude", ".claude/.credentials.json"), ("codex", ".codex/auth.json")):
        (base / agent / target).parent.mkdir(parents=True)
        (base / agent / target).write_text(json.dumps({"token": "x"}))
    return base


def test_logout_without_an_agent_forgets_nothing_and_says_what_it_needs(tmp_path):
    """`sandbox-ai login --logout` without AGENT removed the whole login store - every agent's stored login - and said
    "Removed the stored None login"."""
    base = kept_logins(tmp_path)
    done = cli(fake_env(tmp_path), "login", "--logout")
    assert done.returncode == 2, done
    assert (base / "claude" / ".claude/.credentials.json").is_file() and (base / "codex" / ".codex/auth.json").is_file()
    assert "None" not in done.stdout + done.stderr
    assert "sandbox-ai login: error: --logout goes with AGENT" in done.stderr, done.stderr


@pytest.mark.parametrize("argv", [["--list"], ["--backend", "bwrap"]])
def test_an_option_without_an_agent_is_a_usage_error_not_a_traceback(tmp_path, argv):
    """`sandbox-ai login --list` (an option login does not know is a launcher option for the login sandbox): a
    KeyError: None traceback."""
    done = cli(fake_env(tmp_path), "login", *argv)
    assert done.returncode == 2, done
    assert "Traceback" not in done.stderr and "KeyError" not in done.stderr, done.stderr
    assert "sandbox-ai login: error: " in done.stderr and "AGENT" in done.stderr.splitlines()[-1], done.stderr


def test_setup_token_without_an_agent_is_claudes(tmp_path):
    """`sandbox-ai login --setup-token` said "...: not for None"; it is Claude Code's token: the agent is claude."""
    done = cli(fake_env(tmp_path), "login", "--setup-token", stdin="")
    assert "None" not in done.stdout + done.stderr, done.stderr


# --- a usage error of a command with subcommands -----------------------------------------------------------------
@pytest.mark.parametrize("colour", [False, True])
@pytest.mark.parametrize("argv", [["mcp", "bogus"], ["approvals", "--bogus"], ["net", "lisst"]])
def test_a_usage_error_names_COMMAND_not_every_subcommand_in_one_line(tmp_path, argv, colour):
    """`sandbox-ai mcp bogus` said a usage line of all 28 subcommands in braces (206 characters) and "invalid choice:
    'bogus' (choose from 'list', 'tools', ...)" (344): at 80 columns both a wall. Now COMMAND in the usage line and
    the closest command or the help that lists them; "invalid choice: 'X'" stays (the app reads it)."""
    done = cli(fake_env(tmp_path, COLUMNS=80), *argv, colour=colour)
    assert done.returncode == 2, done
    err = plain(done.stderr)
    assert "{" not in err and "choose from" not in err, err
    assert widest(err.splitlines()) <= 90, err  # (on a terminal: within it - test_a_message_on_a_terminal...)
    assert f"sandbox-ai {argv[0]} [-h]" in err and "COMMAND" in err.splitlines()[0], err
    if not argv[1].startswith("-"):
        assert f"invalid choice: '{argv[1]}'" in err and (f"(see sandbox-ai {argv[0]} --help)" in err or "did you mean" in err), err
    if argv == ["net", "lisst"]:
        assert "did you mean 'list'?" in err, err


# --- what sandbox-ai says on a terminal fits it ------------------------------------------------------------------
@pytest.mark.parametrize("colour", [False, True])
@pytest.mark.parametrize("columns", [80, 160])
@pytest.mark.parametrize("argv", [["logs"], ["activity"], ["mcp", "bogus"], ["login", "--list"]])
def test_a_message_on_a_terminal_is_wrapped_at_its_width(tmp_path, argv, colour, columns):
    """`sandbox-ai logs` with nothing logged said one line of 228 characters on an 80-column terminal (activity: 174);
    now each of sandbox-ai's own lines wraps at the terminal's width, its rest indented by 2 - in a pipe it is as
    before (the app and the web read it)."""
    status, shown = on_terminal(fake_env(tmp_path), *argv, columns=columns, colour=colour)
    assert status != 0 and "Traceback" not in shown, shown
    assert fits(shown.splitlines(), columns), shown
    assert ("\x1b[" in shown) == colour, shown
    piped = cli(fake_env(tmp_path, COLUMNS=str(columns)), *argv)
    assert piped.stderr.count("\n") <= 2 + piped.stderr.count("usage:") * 6 or argv[0] == "login", piped.stderr


def test_the_long_line_of_logs_wraps_under_itself(tmp_path):
    status, shown = on_terminal(fake_env(tmp_path), "logs", columns=80)
    lines = shown.rstrip("\n").splitlines()
    assert lines[0].startswith("sandbox-ai logs: ") and len(lines) >= 3, shown
    assert all(line.startswith("  ") and not line.startswith("   ") for line in lines[1:]), shown
    assert " ".join(part.strip() for part in lines) == cli(fake_env(tmp_path), "logs").stderr.strip()


@pytest.mark.parametrize("colour", [False, True])
def test_an_agent_start_says_its_lines_within_the_terminal(tmp_path, colour):
    """The start's own notes ("agent-sandbox: no systemd user session (podman: cgroupfs), so --memory ... are not
    enforced; ...": 172 characters) and its refusal went past an 80-column terminal's edge."""
    (tmp_path / "app").mkdir()
    status, shown = on_terminal(fake_env(tmp_path, PATH="/usr/bin:/bin"), "claude", "-w", str(tmp_path / "app"),
                                columns=80, colour=colour)
    assert status != 0 and "agent-sandbox: " in plain(shown) and "Traceback" not in shown, shown
    assert fits(shown.splitlines(), 80), shown


# --- mcp list ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("colour", [False, True])
@pytest.mark.parametrize("columns", [80, 160])
def test_mcp_list_fits_the_terminal(tmp_path, colour, columns):
    """`sandbox-ai mcp list` at 80 columns: its header 81, its row 84 wide and the command wrapped at column 77 (the
    limits alone take 39). Narrow: the columns it can do without left out (LIMITS, CATALOG, SERVES: mcp show says
    them; --json has them), wide: all of them."""
    done = cli(fake_env(tmp_path, COLUMNS=str(columns)), "mcp", "list", colour=colour)
    assert done.returncode == 0, done
    lines = done.stdout.rstrip("\n").splitlines()
    assert widest(lines) <= columns, done.stdout
    header = plain(lines[0]).split()
    assert header[:2] == ["NAME", "STATUS"] and header[-1] == "COMMAND", header
    assert ("LIMITS" in header) == (columns == 160), header
    assert plain(lines[1]).split()[:2] == ["demo", "stopped"], lines
    assert ("\x1b[" in done.stdout) == colour


# --- doctor --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("columns", [80, 160])
def test_doctor_lists_the_security_modes_within_the_terminal(tmp_path, columns):
    """doctor's last block, the security modes: one line each, 467 characters for open - never wrapped; its heading's
    note 92. Now a name column and each text wrapped under itself."""
    done = cli(fake_env(tmp_path, COLUMNS=str(columns)), "doctor", timeout=120)
    lines = done.stdout.rstrip("\n").splitlines()
    at = [index for index, line in enumerate(lines) if line.startswith("Security modes")][0]
    block = lines[at:]
    assert widest(block) <= columns, "\n".join(block)
    names = [line.split()[0] for line in block[1:] if line.startswith("  ") and not line.startswith("   ")]
    assert names == ["open", "lax", "low", "medium", "high", "paranoid"], block
    texts = {line.split()[0]: line.split(None, 1)[1] for line in block[1:] if line.split()[0] in names}
    assert all(text.split()[0] != ":" for text in texts.values())
    summary = [line for line in lines if "problem" in line and "warning" in line]
    assert summary and "(s)" not in summary[0], summary


# --- net list ------------------------------------------------------------------------------------------------------
def test_net_list_fits_an_80_column_terminal(tmp_path, monkeypatch):
    """`net list` of two sandboxes at 80 columns: 99 to 105 wide. Narrow: a column that says nothing, then AGENT,
    ADDED, PROFILE, VPN left out (net show has them); MODE and APPROVALS stay; at 160 and with --wide all of them."""
    import time
    from cli_render_helpers import terminal
    import test_net
    net = test_net.net
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    runs, now = net.launcher().runs_dir(), time.time()
    for run, ago, fields in (("claude-0000aaaa", 7200, {"name": "old", "mode": {"name": "medium"}, "ask": "on"}),
                             ("codex-1111bbbb", 300, {"agent": "codex", "name": "new-frontend-web",
                                                      "mode": {"name": "high"}, "profiles": ["development"],
                                                      "vpn_profile": "home-tor", "vpn_type": "tor", "ask": "allow"})):
        (runs / run).mkdir(parents=True)
        (runs / run / "run.json").write_text(json.dumps({
            "run": run, "agent": "claude", "pid": __import__("os").getpid(), "workspace": str(tmp_path / "home/app"),
            "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - ago)), "session": None, "proxy": True,
            "profiles": [], **fields}))
    for colour in (False, True):
        terminal(monkeypatch, colour, columns=80)
        lines = []
        assert net.main(["list"], out=lines.append) == 0
        assert widest(lines) <= 80, "\n".join(map(plain, lines))
        header = plain(lines[0]).split()
        assert header[0] == "NAME" and header[-1] == "STARTED" and {"MODE", "VPN", "APPROVALS"} <= set(header)
        assert "ADDED" not in header and "AGENT" not in header, header
        assert ("\x1b[" in "".join(lines)) == colour
    terminal(monkeypatch, False, columns=160)
    lines = []
    assert net.main(["list"], out=lines.append) == 0
    assert lines[0].split() == ["NAME", "AGENT", "MODE", "PROFILE", "VPN", "APPROVALS", "ADDED", "STARTED"]


# --- hosts list ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("colour", [False, True])
@pytest.mark.parametrize("columns", [80, 160])
def test_hosts_list_fits_the_terminal_and_says_unknown_in_words(tmp_path, colour, columns):
    """`hosts list --cached` of three hosts at 80 columns: 84 to 87 wide (the description wrapped at column 68), a
    host not asked yet "?". Narrow: REACHED left out (hosts show, --json); a version not known: "unknown"."""
    config = tmp_path / "config" / "sandbox-ai"
    config.mkdir(parents=True)
    (config / "hosts.json").write_text(json.dumps({"hosts": {
        "nas": {"ssh": "u@nas.example", "description": "the storage box in the cellar, with a long description"},
        "ct1": {"ssh": "u@ct1.example", "port": 2222, "description": "test container"},
        "build-server-long-name": {"ssh": "builder@build.example"}}}))
    done = cli(fake_env(tmp_path, COLUMNS=str(columns)), "hosts", "list", "--cached", colour=colour)
    assert done.returncode == 0, done
    lines = done.stdout.rstrip("\n").splitlines()
    assert widest(lines) <= columns, done.stdout
    header = plain(lines[0]).split()
    assert header[0] == "NAME" and "SANDBOX-AI" in header and ("REACHED" in header) == (columns == 160), header
    rows = {plain(line).split()[0]: plain(line) for line in lines[1:] if not line.startswith(" ")}
    assert " ? " not in rows["ct1"] + " " and "unknown" in rows["ct1"], rows
    if colour:
        assert "\x1b[33munknown" in done.stdout


# --- a start's fix plan --------------------------------------------------------------------------------------------
class Terminal:
    """Standard error on a terminal (what show_listing writes there)."""

    def __init__(self):
        self.text = ""

    def isatty(self):
        return True

    def write(self, text):
        self.text += text

    def flush(self):
        pass


@pytest.mark.parametrize("columns", [80, 160])
def test_a_fix_plan_on_a_terminal_wraps_each_line_under_its_text(monkeypatch, columns):
    """The plan a start asks about: "     -> not done for you (it needs root: on a terminal sandbox-ai asks first,
    then runs it (sudo asks for the password itself)): sudo apt install -y podman slirp4netns" - 167 characters on one
    line. On a terminal each line wraps under its text; in a pipe (and in --json) it is as before."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("fixes_for_review_r1", ROOT / "sandbox" / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    monkeypatch.setenv("COLUMNS", str(columns))
    plan = fixes.judge([fixes.fix("image", "claude", "the image localhost/agent-sandbox-claude:latest is not built",
                                  "build it", [["sandbox-ai", "build", "claude"]], duration="~5 min"),
                        fixes.fix("tool", "podman", "podman, slirp4netns are not installed on this host",
                                  "install them", [["sudo", "apt", "install", "-y", "podman", "slirp4netns"]],
                                  manual=fixes.ROOT_WHY)], "medium")
    shown = Terminal()
    fixes.show_listing(plan, shown)
    lines = shown.text.rstrip("\n").split("\n")
    assert widest(lines) <= columns, shown.text
    assert " ".join(line.strip() for line in lines) == " ".join(line.strip() for line in fixes.listing(plan))
    for line in lines:
        assert line.startswith(("  1. ", "  2. ", "     -> ", "        ")), lines
    piped = Terminal()
    piped.isatty = lambda: False
    fixes.show_listing(plan, piped)
    assert piped.text == "\n".join(fixes.listing(plan)) + "\n"


def test_a_question_and_a_terminal_without_a_size_stay_as_they_are(monkeypatch):
    """A question waiting on its line ("... [Y/n] ") is read whole by what answers it; a terminal that says no size
    (a pty nobody sized: 0 columns) gets the text as it is - it was wrapped at 40."""
    import importlib.util
    import os
    import pty
    spec = importlib.util.spec_from_file_location("textout_for_review_r1", ROOT / "sandbox" / "textout.py")
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    question = "agent-sandbox: " + "word " * 30 + "now? [Y/n] "
    assert t.fitted(question, 40) == question
    assert t.fitted("agent-sandbox: " + "word " * 30 + "end", 40) != "agent-sandbox: " + "word " * 30 + "end"
    monkeypatch.delenv("COLUMNS", raising=False)
    controller, terminal = pty.openpty()
    try:
        with os.fdopen(os.dup(terminal), "w") as stream:
            assert t.stream_columns(stream) is None
    finally:
        os.close(controller)
        os.close(terminal)
