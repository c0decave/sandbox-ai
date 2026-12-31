"""CLI output review R2 (user 2026-12-30: "mindestens 5 mal reviewn ob wirklich alles an output sauber, leserlich ...
ist"): what round R2 found at a terminal of 80 columns, through the real entry point (./sandbox-ai, a fake HOME):

- every help page fits 80 columns: an example's note too long for its column goes below the example, the last line
  ("Run '... COMMAND --help' ...") and a usage given by hand wrap, a hand-made page (update, version) is laid out
  anew when it is wider than the terminal; docstrings whose continuation lines missed their column (approvals
  --mirrors, kits pack/connectors/host-import) line up again;
- a message of sandbox-ai's on a terminal (an error of argparse, a refusal) is folded at the terminal's width, its
  colour carried to the next line; in a pipe it stays one line, as programs read it;
- the empty lists' hints, the notes and status lines of identities, notify, publish-logins, llm, policy, packages,
  rules, dns-lists and schedule are wrapped; the tables of prompts list, secret-guard status, kits list's
  marketplace and notify list fit; packages status is a headline and aligned fields with local times and ~;
- defaults set of an unknown key names the keys like it, not all 65; secret-guard allow names a ':' for the '@'."""
import concurrent.futures
import importlib.util
from pathlib import Path
import re

import pytest

from cli_render_helpers import cli, cli_tty, fake_env, plain, widest

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(f"{name}_review_r2", ROOT / "sandbox" / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def env(tmp_path):
    return fake_env(tmp_path, COLUMNS="80")


def too_wide(text, columns=80):
    return [line for line in plain(text).split("\n") if len(line) > columns]


# --- help pages -----------------------------------------------------------------------------------------------------

def help_pages(env):
    """Every command's help page and every subcommand's (build's is build_image.sh's own: laid out the same way)."""
    top = cli({**env, "COLUMNS": "200"}, "--help").stdout
    commands = [found.group(1).split(",")[0] for found in re.finditer(r"^  ([a-z][\w-]*(?:, [a-z-]+)?)\s{2,}", top,
                                                                      re.M)]
    pages = []
    for command in commands:
        pages.append([command, "--help"])
        page = cli({**env, "COLUMNS": "200"}, command, "--help").stdout
        listed = re.search(r"Commands:\n(.*?)(\n\n|\Z)", page, re.S)
        for line in listed.group(1).splitlines() if listed else []:
            name = re.match(r"  (\S+?)(?:,|\s|$)", line)
            if name:
                pages.append([command, name.group(1), "--help"])
    return pages


def test_every_help_page_fits_80_columns(env):
    pages = help_pages(env)
    assert len(pages) > 300, "every command and subcommand"
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        shown = list(pool.map(lambda argv: (argv, cli(env, *argv)), pages))
    wide = {" ".join(argv): too_wide(done.stdout + done.stderr)[:2] for argv, done in shown
            if too_wide(done.stdout + done.stderr)}
    assert not wide, wide
    assert not [argv for argv, done in shown if "Traceback" in done.stdout + done.stderr]


def test_an_examples_note_too_long_for_its_column_goes_below_it(env):
    narrow = cli(env, "approvals", "allow", "--help").stdout
    assert "  sandbox-ai approvals allow 1763280000-41-3\n        allow what that question asks, once\n" in narrow
    wide = cli({**env, "COLUMNS": "160"}, "approvals", "allow", "--help").stdout
    assert re.search(r"^  sandbox-ai approvals allow 1763280000-41-3 +allow what that question asks, once$", wide, re.M)


def test_the_last_line_and_a_usage_given_by_hand_wrap(env):
    page = cli(env, "approvals", "profiles", "--help").stdout
    assert page.rstrip().endswith("Run 'sandbox-ai approvals profiles COMMAND --help' for more information on a\n"
                                  "command.")
    usage = cli(env, "schedule", "add", "--help").stdout.split("\n\n")[0].split("\n")
    assert usage[0].startswith("Usage:  sandbox-ai schedule add NAME --every|--at|--cron WHEN") and len(usage) == 2
    assert usage[1].strip().startswith("AGENT") and max(map(len, usage)) <= 80


@pytest.mark.parametrize("command", ["update", "version"])
def test_a_page_written_by_hand_is_laid_out_anew_only_when_too_wide(env, command):
    narrow = cli(env, command, "--help").stdout
    assert not too_wide(narrow) and "  -v, --verbose  " in cli(env, "version", "--help").stdout
    wide = cli({**env, "COLUMNS": "200"}, command, "--help").stdout
    # (on a wide terminal no wider than every parser's page, 100 columns - laid out only where it is: cli review R3)
    assert max(map(len, wide.splitlines())) <= 100 and "  -v, --verbose  " in cli(
        {**env, "COLUMNS": "200"}, "version", "--help").stdout


def test_hand_made_rows_line_up_again(env):
    approvals = cli(env, "approvals", "--help").stdout
    assert "  sandbox-ai approvals allow ID --mirrors\n          a question about a package mirror in a run with a" \
           " workbench\n          (--service bench): every mirror (Debian, PyPI, npm, crates.io) for\n" in approvals
    kits = cli(env, "kits", "--help").stdout
    assert "          a kit of yours as data, kept on another machine (session copy|move\n" in kits
    assert "          Claude Code's claude.ai connectors (off by default) (the\n" in kits
    assert "  sandbox-ai kits host-import ID... --kit KIT [--new] | --project DIR\n" in kits


# --- messages on a terminal -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", [False, True])
def test_an_error_on_a_terminal_is_folded_at_its_width(env, colour):
    done, said = cli_tty(env, "agents", "remove", columns=80, colour=colour)
    assert done.returncode == 2
    lines = said.rstrip("\n").split("\n")
    assert not too_wide(said) and plain(lines[-2]).startswith("sandbox-ai agents remove: error: the following")
    assert plain(lines[-1]) == "  AGENT"
    if colour:
        assert lines[-1] == "  \x1b[31mAGENT\x1b[0m", "the error's red on its second line too"
        assert lines[-2].endswith("\x1b[0m")
    else:
        assert "\x1b" not in said
    piped = cli(env, "agents", "remove")
    assert "sandbox-ai agents remove: error: the following arguments are required: START, AGENT\n" in piped.stderr


def test_a_long_refusal_on_a_terminal_is_folded_too(env):
    done, said = cli_tty(env, "kits", "receive", columns=60)
    assert done.returncode == 1 and not too_wide(said, 60)
    assert plain(said).startswith("sandbox-ai kits: the kit given is no JSON (sandbox-ai kits")


def test_fit_and_folded():
    t = module("textout")
    assert t.fit("short", 80) == ["short"]
    assert t.fit("  " + ("word " * 30).strip(), 40) == ["  " + ("word " * 7).strip(), *(["    " + ("word " * 7).strip()] * 3),
                                              "    word word"]
    red = t.style("one two three four five six", "bad", True)
    pieces = t.fit(red, 20)
    assert [plain(piece) for piece in pieces] == ["one two three four", "  five six"]
    assert pieces[0].endswith("\x1b[0m") and pieces[1].startswith("  \x1b[31m")
    assert t.folded("a tool's own line " * 10, 40) == "a tool's own line " * 10, "only sandbox-ai's messages"
    message = "sandbox-ai net: " + "x " * 40
    assert all(len(line) <= 40 for line in t.folded(message, 40).split("\n"))
    assert t.folded("50%\r" + message, 40) == "50%\r" + message, "a progress line as it is"


# --- the listings and notes of the management commands ------------------------------------------------------------

@pytest.mark.parametrize("argv", [["identities"], ["notify", "list"], ["publish-logins", "list"],
                                  ["publish-logins", "check"], ["llm", "limits"], ["llm", "status"],
                                  ["llm", "recommend"], ["policy", "show"], ["packages", "status"], ["rules", "show"],
                                  ["rules", "check"], ["rules", "audit"], ["dns-lists", "catalog"],
                                  ["secret-guard", "status"], ["prompts", "list"], ["kits", "list"],
                                  ["schedule", "disable"], ["packages", "list"], ["secret-guard", "list"]])
@pytest.mark.parametrize("colour", [False, True])
def test_the_management_commands_fit_80_columns(env, argv, colour):
    done = cli(env, *argv, colour=colour)
    assert "Traceback" not in done.stdout + done.stderr
    assert not too_wide(done.stdout), too_wide(done.stdout)
    assert colour or "\x1b" not in done.stdout
    assert not re.search(r"\b(None|True|False)\b|\{'|\['", plain(done.stdout))


@pytest.mark.parametrize("kind", ["always", "default", "builtin", "user"])
def test_a_kit_in_a_deep_folder_still_fits_80_columns_in_the_listing(monkeypatch, kind):
    """`kits list` named each kit's folder whole: one word wrap() cannot break, and a long installation or checkout
    path (CI #256: /home/runner/work/sandbox-ai/sandbox-ai/sandbox/builtin/kits/superpowers-plugin) ran past 80
    columns, whatever this machine's own path is. The listing cuts it in its middle; `kits show` keeps it whole."""
    spec = importlib.util.spec_from_file_location("sandbox_kitctl_deep_r2", ROOT / "sandbox/kitctl.py")
    kitctl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kitctl)
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("HOME", "/home/alice")
    path = "/opt/a-rather-long-installation-folder/lib/python3.12/site-packages/sandbox/builtin/kits/superpowers-plugin"
    kit = {"name": "superpowers-plugin", "kind": kind, "path": path, "editable": True, "replaced": [],
           "description": None, "agents": {}}
    listed, shown = [], []
    kitctl.render(kit, {"installed": {"plugins": []}}, listed.append)
    assert listed and not too_wide("\n".join(listed)), listed
    assert "superpowers-plugin" in "\n".join(listed) and "/opt/" in "\n".join(listed)  # (its start and its folder)
    kitctl.render(kit, {"installed": {"plugins": []}}, shown.append, detail=True)
    assert path in "".join(shown)


def test_the_paths_are_the_ones_this_machine_reads_with_home_as_tilde(env):
    assert cli(env, "rules", "check").stdout.startswith("no rulesets: none of yours (~/config/sandbox-ai/rules.json),")
    assert cli(env, "packages", "list").stdout == "(none) for ~; --all: every project's\n"
    assert cli(env, "secret-guard", "list").stdout == "(none) for ~; --all: every project's\n"


def test_prompts_list_has_a_replaces_column_only_when_one_replaces(env):
    assert cli(env, "prompts", "list").stdout.split("\n")[0].split() == ["NAME", "KIND", "FROM", "DESCRIPTION"]
    assert cli(env, "prompts", "save", "mine", "--kind", "instructions", "--text", "Be brief.",
               "--replaces-builtin").returncode == 0
    listed = cli(env, "prompts", "list").stdout
    assert listed.split("\n")[0].split() == ["NAME", "KIND", "REPLACES", "FROM", "DESCRIPTION"]
    assert re.search(r"^mine +instructions +yes +yours", listed, re.M)


def test_notify_list_cuts_a_long_address_to_its_column(env):
    topic = "https://ntfy.sh/A-LONG-RANDOM-TOPIC-abcdefghijklmnopqrstuvwxyz"
    assert cli(env, "notify", "add", "phone", "--ntfy", topic).returncode == 0
    for colour in (False, True):
        shown = cli(env, "notify", "list", colour=colour).stdout
        assert not too_wide(shown) and "https://ntfy.sh/A-LONG-RANDOM" in plain(shown) and topic not in shown
        assert "(detail normal, rate 60 s)" in plain(shown)
    assert topic in cli({**env, "COLUMNS": "160"}, "notify", "list").stdout
    assert topic in cli(env, "notify", "list", "--json").stdout, "--json has it whole"


def test_kits_new_says_one_line(env):
    done = cli(env, "kits", "new", "mine")
    assert done.returncode == 0 and done.stdout == "kit mine: created in ~/data/sandbox-ai/kits/mine\n"


def test_an_unknown_default_names_the_keys_like_it(env):
    done = cli(env, "defaults", "set", "checkpoint", "4")
    assert done.returncode == 2
    assert done.stderr.startswith("sandbox-ai defaults: no key 'checkpoint'; did you mean checkpoint_")
    assert done.stderr.rstrip().endswith("(every key: sandbox-ai defaults show)") and len(done.stderr) < 160
    assert "address_by_name" not in cli(env, "defaults", "set", "memory", "4").stderr


def test_secret_guard_allow_names_a_colon_for_the_at(env):
    said = cli(env, "secret-guard", "allow", "github-token:api.example.org").stderr
    assert "did you mean github-token@api.example.org?" in said and "anthropic-api-key" not in said


def test_packages_status_is_a_headline_and_aligned_fields(monkeypatch):
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TZ", "UTC")
    pk = module("packages")
    home = str(Path.home())
    info = {"present": True, "generated": "2026-12-29T14:43:43Z", "age_days": 0, "stale": False, "signed": True,
            "signer": "SHA256:abc", "unsigned": None, "total": 251915, "entries": {"npm": 233579, "pypi": 18336},
            "sources": {}, "without": [], "synced": "2026-12-30T13:33:34.123456Z", "source": "https://example.org/x",
            "directory": home + "/.local/share/sandbox-ai/osv-malicious", "problem": None,
            "sync": {"setting": "daily", "next": "2026-12-31T13:33:00Z", "last_attempt": "2026-12-30T13:33:00Z",
                     "via": "signed"}}
    lines = pk.status_lines(info)
    assert lines[0] == "The known malicious packages (OSV MAL-...): made 2026-12-29 14:43, 0 days old"
    keys = [line[2:].split("  ")[0] for line in lines[1:] if line[2:3] != " "]
    assert keys == ["signed", "entries", "synced", "folder", "update", "last try"]
    starts = {re.match(r"  (\S+(?: \S+)?) +", line).end() for line in lines[1:] if line[2:3] != " "}
    assert starts == {12}, "the values start in one column"
    text = "\n".join(lines)
    assert "251,915 (npm 233,579, pypi 18,336)" in text and "~/.local/share/sandbox-ai/osv-malicious" in text
    assert "2026-12-30 13:33 from example.org/x" in text and "T13:" not in text and "UTC" not in text
    assert widest(lines) <= 80
    assert pk.sync_lines(info)[-1].startswith("  last try:  2026-12-30 13:33, worked"), "doctor's lines as they were"
