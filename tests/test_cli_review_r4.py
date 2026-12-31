"""CLI output review R4 (2026-12-30): what the review found in the remaining command groups, through the real entry
point (./sandbox-ai with a fake HOME), at terminal widths 80 and 160, colour on and off, piped.

- a table with two long text columns fits the terminal: textout.wrapped_grid (why's BY and EVIDENCE); service list
  and toolchain catalog fit it (R5's layout: the columns a narrow terminal lacks room for left out);
- a reader that goes (| head) ends a command silently, no "[Errno 32] Broken pipe" line (wizard options, toolchain
  catalog) and no bash "printf: write error" (build --help);
- the help pages written by hand (update, version, build) fit the terminal (R2's helpstyle.fitted);
- stats alone shows what stats usage shows (its only subcommand), not a usage error."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from cli_render_helpers import ROOT, cli, fake_env, on_terminal, plain, widest


def too_wide(text, columns):
    """The lines of TEXT wider than COLUMNS that could have been broken (a single long word cannot)."""
    return [line for line in plain(text).split("\n") if len(line) > columns and len(line.split()) > 1]

sys.path.insert(0, str(ROOT / "tests"))


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_review_r4", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


textout = load("textout")


# --- textout.wrapped_grid ---------------------------------------------------------------------------------------


def test_wrapped_grid_narrows_its_long_columns_to_the_terminal(monkeypatch):
    monkeypatch.setattr(textout, "width", lambda: 60)
    lines = []
    textout.wrapped_grid(["NAME", "SIZE", "WHAT", "VARIABLES"],
                         [["postgres", "12.0 KiB", "relational SQL database, one per start",
                           "DATABASE_URL PGHOST PGPORT PGUSER PGPASSWORD PGDATABASE"],
                          ["redis", "4 B", "key-value store", "REDIS_URL"]],
                         wrapped={2}, right={1}, out=lines.append, colour=False)
    assert all(len(line) <= 60 for line in lines), lines
    header = lines[0]
    assert header.split() == ["NAME", "SIZE", "WHAT", "VARIABLES"]
    what, variables = header.index("WHAT"), header.index("VARIABLES")
    texts = [line[what:variables].strip() for line in lines[1:]]
    assert " ".join(texts[:3]).startswith("relational SQL database, one per start")
    assert all(line[:what].strip() == "" for line in lines[2:4]), "a row's further lines are under its columns"
    assert lines[1].index("KiB") + 3 == header.index("SIZE") + 4, "SIZE right-aligned"
    redis = next(line for line in lines if line.startswith("  redis"))
    assert redis.index("REDIS_URL") == variables and redis.index("key-value") == what


def test_wrapped_grid_that_fits_is_one_line_per_row_and_empty_says_so(monkeypatch):
    monkeypatch.setattr(textout, "width", lambda: 160)
    lines = []
    textout.wrapped_grid(["A", "B", "C"], [["x", "one two", "three"]], wrapped={1}, out=lines.append, colour=False)
    assert lines == ["  A  B        C", "  x  one two  three"]
    lines = []
    textout.wrapped_grid(["A", "B"], [], out=lines.append, empty="(no services)", colour=True)
    assert lines == ["  \x1b[90m(no services)\x1b[0m"]
    lines = []
    textout.wrapped_grid(["A", "B"], [[textout.state("running", True), "y"]], out=lines.append, colour=True)
    assert lines[0] == "  \x1b[1mA        B\x1b[0m" and textout.visible_len(lines[1]) == len("  running  y")


# --- service list / toolchain catalog at 80 and 160 ---------------------------------------------------------------


@pytest.mark.parametrize("columns", [80, 160])
@pytest.mark.parametrize("colour", [False, True])
def test_service_list_fits_the_terminal(tmp_path, columns, colour):
    env = fake_env(tmp_path, COLUMNS=columns)
    done = cli(env, "service", "list", colour=colour)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert widest(lines) <= columns, [plain(line) for line in lines if len(plain(line)) > columns]
    shown = [plain(line) for line in lines]
    assert shown[0].split()[0] == "NAME" and "WHAT" in shown[0].split()
    assert ("\x1b[" in done.stdout) == colour
    if columns == 160:  # (a wide terminal: every column, one line each - R5 leaves VARIABLES out where it is narrow)
        postgres = next(line for line in shown if line.startswith("  postgres"))
        assert shown[0].split()[-1] == "VARIABLES" and "PGDATABASE" in postgres


def toolchain_entry(tmp_path, name, libraries, requires=()):
    from test_toolchains import entry
    return entry(tmp_path, name=name, needs={"glibc": "2.34", "libraries": libraries}, requires=list(requires),
                 commands={f"cmd{n}": f"bin/cmd{n}" for n in range(12)})


@pytest.mark.parametrize("columns", [80, 160])
def test_toolchain_catalog_fits_the_terminal(tmp_path, columns):
    from test_toolchains import catalog
    libraries = ["libstdc++.so.6", "libgcc_s.so.1", "libz.so.1", "libzstd.so.1", "libglib-2.0.so.0", "libEGL.so.1",
                 "libGL.so.1", "libX11.so.6", "libfontconfig.so.1", "libfreetype.so.6", "libxkbcommon.so.0"]
    source = catalog(tmp_path, [toolchain_entry(tmp_path, "pyside6", libraries, ["python"]),
                                toolchain_entry(tmp_path, "go", ["libz.so.1"])])
    env = fake_env(tmp_path, COLUMNS=columns)
    done = cli(env, "toolchain", "catalog", "--catalog", source)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    head = next(index for index, line in enumerate(lines) if line.startswith("NAME"))
    table = lines[head:head + 12]
    assert widest(table) <= columns, table
    assert all(line.strip() for line in table[:4]), "no line of spaces alone"
    shown = " ".join(table)
    assert "libstdc++" not in shown  # (a long list as its count; at 80 R5 leaves NEEDS out)
    if columns == 160:
        assert "glibc 2.34+, 11 libraries; the toolchain python" in shown, "toolchain show lists them"
        assert len([line for line in table if line.strip()]) <= 4, "a wide terminal: about one line each"
    data = json.loads(cli(env, "toolchain", "catalog", "--catalog", source, "--json").stdout)
    pyside = next(row for row in data["toolchains"] if row["name"] == "pyside6")
    assert pyside["needs"]["libraries"] == libraries  # (--json as it was)


# --- a reader that goes --------------------------------------------------------------------------------------------


def piped_to_head(env, *argv):
    """./sandbox-ai ARGV | head -1: (its exit status, what it said on standard error)."""
    process = subprocess.Popen([str(ROOT / "sandbox-ai"), *argv], env={**env, "NO_COLOR": "1"}, cwd=env["HOME"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    process.stdout.readline()
    process.stdout.close()
    error = process.stderr.read().decode()
    return process.wait(timeout=60), error


@pytest.mark.parametrize("argv", [["wizard", "options"], ["build", "--help"], ["spend", "prices"]])
def test_a_reader_that_goes_ends_the_command_silently(tmp_path, argv):
    status, error = piped_to_head(fake_env(tmp_path), *argv)
    assert "Broken pipe" not in error and "write error" not in error and "Traceback" not in error, error
    assert error == ""
    assert status in (0, 141), status


def test_the_pipe_guard_ends_a_write_to_a_reader_that_went(tmp_path):
    main = load("main")
    read, write = os.pipe()
    os.close(read)
    stream = open(write, "w", buffering=1)  # noqa: SIM115 - closed by the guard's pipe_gone
    guard = main.PipeGuard(stream)
    with pytest.raises(SystemExit) as ended:
        guard.write("x\n")
    assert ended.value.code == 141
    assert guard.isatty() is False and guard.fileno() == write


# --- help pages written by hand -------------------------------------------------------------------------------------


@pytest.mark.parametrize("columns", [80, 120])
@pytest.mark.parametrize("argv", [["update", "--help"], ["version", "--help"], ["build", "--help"]])
def test_a_help_written_by_hand_fits_the_terminal(tmp_path, argv, columns):
    env = fake_env(tmp_path, COLUMNS=columns)
    for colour in (False, True):
        done = cli(env, *argv, colour=colour)
        assert done.returncode == 0, done.stderr
        lines = done.stdout.splitlines()
        assert widest(lines) <= columns, [plain(line) for line in lines if len(plain(line)) > columns]
        assert plain(lines[0]).startswith("Usage:  sandbox-ai ")
        assert ("\x1b[" in done.stdout) == colour
    text = plain(done.stdout)
    words = {"update": ["--while-running", "sandbox-ai update mode auto", "Examples:"],
             "version": ["--verbose"], "build": ["torbrowser", "--extension-only", "Targets:"]}[argv[0]]
    assert all(word in text for word in words)


def test_update_help_keeps_its_synopsis_lines_apart(tmp_path):
    done = cli(fake_env(tmp_path, COLUMNS=80), "update", "--help")
    lines = done.stdout.splitlines()
    assert lines[0].startswith("Usage:  sandbox-ai update [OPTIONS]")
    assert lines[1].startswith("        sandbox-ai update --all")
    assert any(line.startswith("        sandbox-ai update mode") for line in lines[1:5])


# --- stats alone ------------------------------------------------------------------------------------------------------


def test_stats_alone_is_stats_usage(tmp_path):
    env = fake_env(tmp_path)
    alone, usage = cli(env, "stats"), cli(env, "stats", "usage")
    assert alone.returncode == 0 and alone.stderr == ""
    assert plain(alone.stdout).splitlines()[1:] == plain(usage.stdout).splitlines()[1:]
    assert "usage since" in alone.stdout


# --- ssh-keys add -----------------------------------------------------------------------------------------------------


def key_file(tmp_path):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(tmp_path / "k")], check=True)
    return str(tmp_path / "k")


def test_ssh_keys_add_keeps_every_for_and_says_it_within_the_terminal(tmp_path):
    env = fake_env(tmp_path, COLUMNS=80)
    argv = ["ssh-keys", "add", "deploy", "--secret", "DEPLOY_KEY", "--key-file", key_file(tmp_path),
            "--for", "git.example.org", "--for", "u@nas.example:2222"]
    done = cli(env, *argv)
    assert done.returncode == 0, done.stderr
    text = done.stdout
    assert "the key deploy is kept (git.example.org, u@nas.example:2222)" in text
    assert text.count("pinned") == 1, "the host keys said once"
    assert "RECORDED and NOT redacted" in text and "~/k is kept as a secret" in text and str(tmp_path) not in text
    record = json.loads(cli(env, "ssh-keys", "list", "--json").stdout)
    assert record[0]["targets"] == ["git.example.org", "u@nas.example:2222"], "both --for kept, not the last alone"
    status, shown = on_terminal(env, "ssh-keys", "add", "deploy2", "--secret", "DEPLOY_KEY", "--for", "git.example.org")
    assert status == 0 and "the key deploy2 is kept" in shown and not too_wide(shown, 80), shown


def test_ssh_keys_add_without_its_values_says_the_command_once(tmp_path):
    done = cli(fake_env(tmp_path), "ssh-keys", "add", "deploy", stdin="")
    assert done.returncode != 0
    assert done.stderr.startswith("sandbox-ai ssh-keys: the key deploy needs --secret SECRET")
    assert done.stderr.count("ssh-keys") == 1


# --- one muted line for an empty list -----------------------------------------------------------------------------


@pytest.mark.parametrize("argv, words, stream", [
    (["spend"], "no model requests counted", "stdout"),
    (["why"], "No start ended in the last hour", "stdout"),
    (["gc"], "nothing to remove", "stdout"),
    (["toolchain", "list"], "no toolchain is in the store", "stdout"),
    (["team", "list"], "no teams; start one with", "stderr"),
])
def test_an_empty_list_is_one_muted_line(tmp_path, argv, words, stream):
    env = fake_env(tmp_path, COLUMNS=80)
    coloured_, plain_ = cli(env, *argv, colour=True), cli(env, *argv)
    assert coloured_.returncode == 0 and plain_.returncode == 0, coloured_.stderr
    said = getattr(coloured_, stream)
    assert said.startswith("\x1b[90m" + words), said
    assert getattr(plain_, stream).startswith(words) and "\x1b" not in getattr(plain_, stream)
    assert len(getattr(plain_, stream).splitlines()) == 1, "one line in a pipe (a program reads it whole)"
    status, shown = on_terminal(env, *argv)
    assert status == 0 and words in shown and not too_wide(shown, 80), shown


# --- paths with ~, times to the minute ------------------------------------------------------------------------------


def test_gc_usage_and_install_plan_write_your_home_as_tilde(tmp_path):
    env = fake_env(tmp_path)
    usage = plain(cli(env, "gc", "--usage").stdout)
    assert "Starts: 0 B in 0 start(s)  ~/state/sandbox-ai/sessions" in usage
    assert "~/state/sandbox-ai/logs" in usage and str(tmp_path) not in usage
    plan = plain(cli(env, "install", "--plan").stdout)
    assert "(~/data/sandbox-ai/toolchains)" in plan and str(tmp_path) not in plan


def test_version_verbose_says_its_time_to_the_minute(tmp_path):
    main = load("main")
    assert main.time_text(0) == __import__("time").strftime("%Y-%m-%d %H:%M", __import__("time").localtime(0))
    assert main.time_text(None) == "?"
    hosts = load("hosts")
    assert hosts.installation(f"sandbox-ai 0.2.91\noutdated: 3 (as of {main.time_text(0)}; sandbox-ai "
                              "outdated)\n")["outdated"] == 3  # (what hosts list reads of it)


# --- vpn add, web user add --no-totp ----------------------------------------------------------------------------------


def test_vpn_add_says_its_provider_once_within_the_terminal(tmp_path):
    env = fake_env(tmp_path, COLUMNS=60)
    done = cli(env, "vpn", "add", "anon", "--tor")
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("VPN profile anon added: tor, the Tor network; check it with:")
    status, shown = on_terminal(env, "vpn", "add", "anon2", "--tor", columns=60)
    assert status == 0 and "VPN profile anon2 added" in shown and not too_wide(shown, 60), shown


@pytest.mark.parametrize("colour", [False, True])
def test_web_user_add_without_totp_warns_in_its_colour_within_the_terminal(tmp_path, colour):
    env = fake_env(tmp_path, COLUMNS=80)
    done = cli(env, "web", "user", "add", "alice", "--stdin", "--no-totp", colour=colour,
               stdin="abcdefghijklmn\nabcdefghijklmn\n")
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert plain(lines[0]).startswith("warning: alice: a login without a second factor")
    assert plain(lines[0]).endswith("(add it later: sandbox-ai web user reset alice)"), "one line in a pipe"
    assert ("\x1b[33mwarning: alice" in done.stdout) == colour and ("\x1b" in done.stdout) == colour


# --- completion install, uninstall of a checkout ------------------------------------------------------------------


def test_completion_install_says_its_paths_with_tilde_within_the_terminal(tmp_path):
    env = fake_env(tmp_path, COLUMNS=80, SHELL="/bin/bash")
    done = cli(env, "completion", "install", "--no-rc")
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines[:3] == ["bash: ~/data/bash-completion/completions/sandbox-ai",
                         "zsh:  ~/data/zsh/site-functions/_sandbox-ai",
                         "fish: ~/config/fish/completions/sandbox-ai.fish"]
    assert str(tmp_path) not in done.stdout
    assert "run: source ~/data/bash-completion/completions/sandbox-ai" in lines[3]
    status, shown = on_terminal(env, "completion", "install", "--no-rc")
    assert status == 0 and not too_wide(shown, 80), shown


def test_uninstall_of_a_checkout_names_the_data_folders_where_they_are(tmp_path):
    done = cli(fake_env(tmp_path), "uninstall", "--dry-run")
    assert done.returncode == 1 and "git checkout" in done.stderr
    assert "data stays: ~/state/sandbox-ai, ~/data/sandbox-ai, ~/config/sandbox-ai" in done.stderr
    assert ".local/state" not in done.stderr
