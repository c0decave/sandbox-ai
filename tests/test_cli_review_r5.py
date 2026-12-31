"""CLI output review R5 (user 2026-12-30: "mindestens 5 mal reviewn ob wirklich alles an output sauber, leserlich ...
ist"): a new user's journey on a plain terminal of 80 columns and on a wide one, through the real entry point
(./sandbox-ai, a fake HOME):

- a command's output into a pipe that closes early (mcp catalog | head, toolchain catalog | head) ends quietly - it
  said "Exception ignored ... BrokenPipeError" and "sandbox-ai toolchain: [Errno 32] Broken pipe";
- a command of subcommands alone (stats, service, toolchain, session ... 22 of them) shows what there is or its help
  page - it said "error: the following arguments are required: command" (R3, merged meanwhile, gave them all their
  help: one with a list lists, as hotfix round 2 made the registry commands do);
- prose on standard output (an empty list's hint, a note) is folded at a terminal's width, as the messages on
  standard error are; in a pipe it stays one line; the dispatcher's own notes (build as root) are folded too;
- the tables that ran past 80 columns fit: toolchain catalog (370 columns: its NEEDS in short, left out where
  narrow; sizes as every command writes them), service list, gc --usage's starts and logs, session list (its
  workspace cut as list cuts it, ~/ and the last folder kept), scan's WHERE of a deep folder;
- install --list says a note every row had (Podman not known, "an image pulled by its digest", "a download") once;
- doctor says the checks not needed for many agents in one row each, the package guard's time local, HOME as ~;
- the login overview's narrow layout is the same with colour and without (a grey "-" line per login); a USE of
  "-" with its reason says the reason ("no login in its HOME"), not "-: no login in its HOME";
- net allow RUN example.com names --allow-host and the command line with it, not "unrecognized arguments"."""
import importlib.util
import io
import os
from pathlib import Path
import re
import subprocess

import pytest

from cli_render_helpers import cli, fake_env, on_terminal, plain

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(f"{name}_review_r5", ROOT / "sandbox" / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def env(tmp_path):
    return fake_env(tmp_path / "home", COLUMNS="80")


def too_wide(text, columns=80):
    """The lines of TEXT wider than COLUMNS that could have been broken (a single long word cannot)."""
    return [line for line in plain(text).split("\n") if len(line) > columns and len(line.split()) > 1]


def kept_starts(env, monkeypatch, workspace):
    """Three kept starts (stopped) in ENV's state, one with a long name and WORKSPACE."""
    monkeypatch.setenv("XDG_STATE_HOME", env["XDG_STATE_HOME"])
    monkeypatch.setenv("HOME", env["HOME"])
    from test_starts import make_start
    make_start("web-frontend-rewrite-2026", None, agent="codex", workspace=workspace, keep=True)
    make_start("api", None, agent="claude", workspace=env["HOME"] + "/src/api", keep=True)
    make_start("old", None, agent="goose", workspace="/srv/old", keep=True)


# --- pipes ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [["mcp", "catalog"], ["toolchain", "catalog", "--catalog", "CATALOG"]])
def test_output_into_a_pipe_closed_early_ends_quietly(tmp_path, env, argv):
    if "CATALOG" in argv:
        from test_toolchains import catalog, entry
        argv = [word if word != "CATALOG" else catalog(tmp_path, [entry(tmp_path, name=f"t{index}")
                                                                  for index in range(400)]) for word in argv]
    reader, writer = os.pipe()
    process = subprocess.Popen([str(ROOT / "sandbox-ai"), *argv], stdout=writer, stderr=subprocess.PIPE,
                               env={**env, "NO_COLOR": "1"}, cwd=env["HOME"] if Path(env["HOME"]).exists() else None)
    os.close(writer)
    with os.fdopen(reader, "rb") as pipe:
        assert pipe.readline()  # one line read, then the pipe goes (as head -1 does)
    _, err = process.communicate(timeout=120)
    said = err.decode(errors="replace")
    assert "BrokenPipe" not in said and "Broken pipe" not in said and "Traceback" not in said, said
    assert process.returncode in (0, 141, -13), (process.returncode, said)


# --- a command of subcommands alone ---------------------------------------------------------------------------------

LISTS = ["board", "bridge", "checkpoint", "notify", "prompts", "schedule", "service", "session", "team", "toolchain"]
SHOWS = {"stats": ["usage"], "policy": ["show"], "cairn": ["workers"]}
HELPS = ["agents", "artex", "browser", "demo-device", "folder", "rules", "tor", "web"]


@pytest.mark.parametrize("command", LISTS + list(SHOWS) + HELPS)
def test_a_command_of_subcommands_alone_shows_what_there_is_or_its_help(env, command):
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    alone = cli(env, command)
    assert "the following arguments are required" not in alone.stderr, alone.stderr
    assert alone.returncode == 0, alone.stderr
    if command in HELPS:
        assert alone.stdout.startswith("Usage:") and f"sandbox-ai {command} COMMAND" in alone.stdout, alone.stdout
    else:
        same = cli(env, command, *SHOWS.get(command, ["list"]))
        strip = (lambda text: re.sub(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", "TIME", text))  # (stats: its window's start)
        assert (alone.returncode, strip(alone.stdout)) == (same.returncode, strip(same.stdout))


# --- prose on standard output, the dispatcher's notes ---------------------------------------------------------------

def test_prose_on_standard_output_is_folded_on_a_terminal_and_one_line_in_a_pipe(env):
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    status, shown = on_terminal(env, "toolchain", "list", columns=80)
    assert status == 0 and "no toolchain is in the store" in shown, shown
    assert not too_wide(shown), shown
    piped = cli(env, "toolchain", "list")
    line = next(line for line in piped.stdout.splitlines() if line.startswith("no toolchain"))
    assert "sandbox-ai toolchain add NAME" in line  # (a program reads it whole)


def test_a_line_without_its_end_a_screen_and_json_stay_as_they_are():
    main = module("main")
    sink = io.StringIO()
    out = main.FittedOut(sink, 40)
    out.write("a question that waits for its answer on the same line, long? [y/N] ")
    out.flush()
    out.write("\x1b[2J\x1b[H" + "a screen line " * 6 + "\n")
    out.write("progress " * 8 + "\r" + "done\n")
    out.write("one-long-word-" * 6 + "\n")
    out.write("prose that is much wider than the forty columns of this terminal here\n")
    lines = sink.getvalue().split("\n")
    assert lines[0].startswith("a question") and lines[0].endswith("[y/N] \x1b[2J\x1b[Ha screen line a screen line "
                                                                  "a screen line a screen line a screen line a screen "
                                                                  "line ")
    assert lines[1].startswith("progress") and lines[2] == "one-long-word-" * 6
    assert lines[3:6] == ["prose that is much wider than the forty", "  columns of this terminal here", ""]
    assert main.fitted_stdout("models", ["--json"]) is None and main.fitted_stdout("completion", []) is None


def test_the_dispatchers_own_note_is_folded_on_a_terminal(monkeypatch):
    main = module("main")

    class Terminal(io.StringIO):
        def isatty(self):
            return True
    shown = Terminal()
    monkeypatch.setattr(main.sys, "stderr", shown)
    monkeypatch.setenv("COLUMNS", "60")
    monkeypatch.setenv("NO_COLOR", "1")
    main.say("sandbox-ai build: note: built as root, the image goes into root's Podman store "
             "(/var/lib/containers/storage); starts by another user do not see it")
    lines = shown.getvalue().rstrip("\n").split("\n")
    assert len(lines) > 1 and all(len(line) <= 60 for line in lines), lines
    assert lines[1].startswith("  ")


# --- the tables that ran past 80 columns ----------------------------------------------------------------------------

def test_toolchain_catalog_fits_80_columns_and_says_its_needs_where_there_is_room(tmp_path, env):
    from test_toolchains import catalog, entry
    libraries = [f"libQt6Module{index}.so.6" for index in range(16)]
    source = catalog(tmp_path, [entry(tmp_path, name="qt", version="6.12.0", unpacked=3 * (1 << 30),
                                      commands={f"tool{index}": f"bin/tool{index}" for index in range(12)},
                                      needs={"glibc": "2.28", "libraries": libraries}, requires=["pyside6"]),
                                entry(tmp_path)])
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    status, shown = on_terminal(env, "toolchain", "catalog", "--catalog", source, columns=80)
    assert status == 0 and not too_wide(shown), shown
    head = next(plain(line) for line in shown.split("\n") if plain(line).startswith("NAME"))
    assert head.split() == ["NAME", "VERSION", "SIZE", "IN", "STORE", "COMMANDS"], head
    assert "3.0 GiB" in shown and "MiB" not in shown.replace("KiB", "")  # (not "3072 MiB")
    status, wide = on_terminal(env, "toolchain", "catalog", "--catalog", source, columns=200)
    assert "glibc 2.28+, 16 libraries; the toolchain pyside6" in plain(wide), wide
    assert "libQt6Module3" not in wide and not too_wide(wide, 200)


def test_service_list_fits_80_columns_and_names_the_variables_where_there_is_room(env):
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    status, shown = on_terminal(env, "service", "list", columns=80)
    assert status == 0 and not too_wide(shown), shown
    assert plain(shown).split("\n")[0].split() == ["NAME", "VERSION", "PORTS", "BUILT", "WHAT"]
    status, wide = on_terminal(env, "service", "list", columns=200)
    assert "VARIABLES" in wide and "DATABASE_URL" in wide and not too_wide(wide, 200)


def test_gc_usage_fits_80_columns_with_its_paths_as_home(env, monkeypatch):
    kept_starts(env, monkeypatch, env["HOME"] + "/c0de/projects/clients/2026/press-the-awesome-way")
    status, shown = on_terminal(env, "gc", "--usage", columns=80)
    assert status == 0, shown
    assert not too_wide(shown), "\n".join(too_wide(shown))
    text = plain(shown)
    assert "~/state/sandbox-ai/sessions" in text and env["HOME"] + "/state" not in text
    rows = [line for line in text.split("\n") if line.startswith("  web-frontend-rewrite-2026 ")]
    assert rows and "KiB" in rows[0] or "B " in rows[0], text
    status, wide = on_terminal(env, "gc", "--usage", columns=200)
    assert "LAST USED" in wide and "EXPIRES" in wide


def test_session_list_fits_80_columns_and_keeps_the_last_folder_of_a_workspace(env, monkeypatch):
    kept_starts(env, monkeypatch, env["HOME"] + "/c0de/projects/clients/2026/press-the-awesome-way")
    status, shown = on_terminal(env, "session", "list", columns=80)
    assert status == 0 and not too_wide(shown), shown
    rows = [line for line in plain(shown).split("\n") if line.startswith("web-frontend-rewrite-2026 ")]
    assert rows and rows[0].split()[-1].startswith("~/"), rows  # (cut as list cuts it: "~/…/press-the-…", never "…ess-")
    status, wide = on_terminal(env, "session", "list", columns=200)
    assert "~/c0de/projects/clients/2026/press-the-awesome-way" in wide and "BACKEND" in wide


def test_a_table_cut_to_the_terminal_takes_the_room_it_has(monkeypatch):
    """A cut cell is never wrapped: it may reach the terminal's edge (it stopped 2 columns short: "~/…/press-the-aw…"
    where "~/…/press-the-awesome-way" fitted)."""
    t = module("textout")
    monkeypatch.setenv("COLUMNS", "60")
    monkeypatch.setattr(t, "ellipsis", lambda stream=None: "\u2026")
    last = "a-folder-name-of-fifty-characters-in-all-of-it-xyz"
    assert len(last) == 50
    lines = []
    t.table(["NAME", "WORKSPACE"], [["web", f"~/src/{last}/x"[:-2]]], out=lines.append, indent=0, truncate="middle",
            colour=False)
    assert lines[1] == f"web   ~/\u2026/{last}", lines  # (60 columns: the whole last folder)


def test_scan_of_a_deep_folder_fits_80_columns(tmp_path, env):
    deep = tmp_path / "project" / "very" / "deep" / "folder" / "structure" / "with" / "many" / "levels" / "inside"
    deep.mkdir(parents=True)
    (deep / "notes-of-the-project.md").write_text("see https://1.1.1.1 now\n")
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    status, shown = on_terminal(env, "scan", str(tmp_path / "project"), columns=80)
    assert status == 1 and "raw-address" in shown, shown
    assert not too_wide(shown), shown
    assert "notes-of-the-project.md:1" in plain(shown)


# --- install --list: a note of every row said once ------------------------------------------------------------------

def test_install_list_says_a_note_of_every_row_once(env):
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    listed = cli({**env, "COLUMNS": "200"}, "install", "--list", timeout=300)
    assert listed.returncode == 0, listed.stderr
    text = listed.stdout
    assert text.count("an image pulled by its digest") <= 1, text
    assert text.count("not known whether it is built") <= 1, text
    assert text.count("set it first (sandbox-ai secrets set NAME)") == 0
    if "needs " in text and "_KEY" in text:
        assert text.count("sandbox-ai secrets set NAME") == 1


def test_common_notes_leave_a_rows_own_and_say_the_shared_once():
    install = module("install")
    common, notes = install.common_notes(["a download"] * 4 + ["a download; needs zig (added with it)",
                                                               "needs X: set it first (sandbox-ai secrets set NAME)"])
    assert common == ["a download"]
    assert notes == ["", "", "", "", "needs zig (added with it)", "needs X"]
    assert install.common_notes(["x", "y"]) == ([], ["x", "y"])


# --- doctor ---------------------------------------------------------------------------------------------------------

def test_doctor_says_the_checks_not_needed_for_many_agents_in_one_row(env):
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    checked = cli({**env, "COLUMNS": "100"}, "doctor", timeout=300)
    text = checked.stdout
    assert re.search(r"--\s+Kit \(\d+ agents\)\s+created with examples on the first start: codex, claude", text), text
    assert not re.search(r"^\s+--\s+Kit (codex|claude|hermes) ", text, re.M), text
    assert env["HOME"] + "/data/sandbox-ai/kits" not in text and "~/data/sandbox-ai/kits" in text
    plain_lines = cli({**env, "COLUMNS": "100"}, "doctor", "--plain", timeout=300).stdout
    assert re.search(r"Kit claude\s", plain_lines)  # (--plain: one line per check, as before)


def test_doctor_grouping_keeps_two_and_a_failure_apart():
    doctor = module("doctor")
    rows = [("skip", "Image codex", "no podman", ""), ("skip", "Image claude", "no podman", ""),
            ("fail", "Image qwen", "no podman", "build it"), ("ok", "Python", "3.12", "")]
    assert doctor.grouped_skips(rows) == rows
    rows = [("skip", f"Login {agent}", f"/home/alice/.{agent}/auth.json: no login", "") for agent in doctor.AGENTS[:4]]
    assert doctor.grouped_skips(rows) == [("skip", "Login (4 agents)", "no login: " + ", ".join(doctor.AGENTS[:4]),
                                           "")]


def test_doctor_says_the_package_guards_time_in_local_time():
    doctor = module("doctor")
    _, _, detail, _ = doctor.check_packages({"present": True, "total": 9, "age_days": 0, "signed": True,
                                             "generated": "2026-12-29T14:43:43Z"})
    assert "(made 2026-12-29 " in detail and "T14:43:43Z" not in detail, detail


# --- the login overview ---------------------------------------------------------------------------------------------

def test_the_narrow_login_overview_is_the_same_with_colour_and_without(env, monkeypatch):
    kept_starts(env, monkeypatch, "/srv/app")
    _, coloured = on_terminal(env, "login", columns=80, colour=True)
    _, bare = on_terminal(env, "login", columns=80, colour=False)
    assert plain(coloured) == bare, (plain(coloured), bare)
    lines = bare.split("\n")
    assert not [line for line in lines if line.strip() == "-"], bare
    assert "-: no login" not in bare and "no login in its HOME" in bare, bare


# --- net allow RUN HOST ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("argv, said", [
    (["allow", "api", "example.com"], "sandbox-ai net allow --allow-host example.com api"),
    (["allow", "10.0.0.5:8080", "api"], "sandbox-ai net allow --allow-tcp 10.0.0.5:8080 api"),
    (["revoke", "api", "example.com"], "sandbox-ai net revoke --allow-host example.com api")])
def test_a_destination_given_as_a_word_is_answered_with_its_option(env, argv, said):
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    done = cli(env, "net", *argv)
    assert done.returncode == 2, done.stderr
    assert said in done.stderr and "unrecognized arguments" not in done.stderr, done.stderr
