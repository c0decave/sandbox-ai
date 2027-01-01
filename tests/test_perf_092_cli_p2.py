"""Performance round p2 of 0.2.92, the command line (after p1: measured with 56 kept starts, a host nas behind a stand-in
ssh, a Podman stand-in taking 50 ms an answer and 0.4 s for a `podman run`, with and without agent images). Structural
guards, no clock: what a command loads (an audit hook on exec), which podman commands are asked, what runs in a thread
of its own; each faster form is proven to give what the form it replaces gave."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"

TRACER = r"""
import json, os, runpy, sys
runs = {}
def hook(event, args):
    if event == "exec" and getattr(args[0], "co_name", "") == "<module>":
        name = os.path.basename(getattr(args[0], "co_filename", "") or "")
        runs[name] = runs.get(name, 0) + 1
sys.addaudithook(hook)
sandbox = sys.argv[1]
sys.argv = ["main.py"] + sys.argv[2:]
code = 0
try:
    runpy.run_path(os.path.join(sandbox, "main.py"), run_name="__main__")
except SystemExit as exc:
    code = exc.code
sys.stderr.write("\nTRACE " + json.dumps({"runs": runs, "code": code}))
"""


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def home(tmp_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI", "XDG_"))}
    for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY"):
        env.pop(name, None)
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir(mode=0o700)
        env[name] = str(tmp_path / sub)
    env["HOME"] = str(tmp_path)
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "podman").write_text('#!/bin/sh\ncase "$*" in *json*) echo "[]";; esac\n')
    (folder / "ssh").write_text('#!/bin/sh\necho "$*" >> "$HOME/ssh.log"\n')
    for tool in ("podman", "ssh"):
        (folder / tool).chmod(0o755)
    env["PATH"] = f"{folder}:/usr/bin:/bin"
    return env


def make_session(env, name="web-1"):
    """A stopped kept start NAME."""
    directory = Path(env["XDG_STATE_HOME"]) / "sandbox-ai" / "sessions" / name
    (directory / "home").mkdir(parents=True)
    (directory / "tmux").mkdir()
    (directory / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--backend", "podman"], "agent_args": [], "backend": "podman",
        "workspace": "/srv/app", "cwd": "/", "created": "2026-12-01T10:00:00Z", "pod": f"agent-session-{name}",
        "run": f"run-{name}", "keep": True}))
    (directory / "supervisor.log").write_text("line one\n")
    return directory


def add_host(env, name="nas"):
    folder = Path(env["XDG_CONFIG_HOME"]) / "sandbox-ai"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "hosts.json").write_text(json.dumps({"version": 1, "hosts": {name: {"ssh": "u@host"}}}))
    (folder / "hosts.json").chmod(0o600)


def trace(args, env):
    done = subprocess.run([sys.executable, "-I", "-c", TRACER, str(SANDBOX), *args], env=env, capture_output=True,
                          text=True, timeout=120, stdin=subprocess.DEVNULL, cwd=env["HOME"])
    head, _, tail = done.stderr.rpartition("\nTRACE ")
    return json.loads(tail), head, done.stdout


# -- session status: only the parsers of sessions.py ------------------------------------------------------------------

SESSION_HEAVY = ("session_state.py", "session_inspect.py", "session_parts.py", "session_new.py", "tarfile.py",
                 "transfer_canary.py")


@pytest.mark.parametrize("args", [["session", "status", "web-1", "--json"], ["session", "status", "web-1"]])
def test_session_status_loads_no_parser_of_the_other_subcommands(home, args):
    # (copy, move, import, duplicate, memory, files, parts, new-from, preset: their modules and tarfile were loaded for
    # their parsers alone - `session status NAME --json`, which the app asks of a host: 51 -> 40 ms, 23 -> 18 MiB)
    make_session(home)
    found, err, out = trace(args, home)
    assert found["code"] == 0, err
    assert not set(SESSION_HEAVY) & set(found["runs"]), found["runs"]
    assert "web-1" in out


def test_the_other_session_subcommands_still_have_their_parsers(home):
    found, err, out = trace(["session", "--help"], home)
    assert found["code"] == 0, err
    for command in ("copy", "move", "import", "duplicate", "memory", "parts", "new-from", "preset"):
        assert command in out


@pytest.fixture(scope="module")
def sessions():
    return load("sessions_for_perf_092_cli_p2", "sessions.py")


def parsed(parser, argv):
    """(the namespace's values, exit status, standard error) of PARSER reading ARGV."""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            values = vars(parser.parse_args(argv))
        return values, None, ""
    except SystemExit as exc:
        return None, exc.code, err.getvalue()


@pytest.mark.parametrize("argv", [
    ["status", "web"], ["status", "web", "--json"], ["status"], ["status", "web", "--bogus"], ["status", "-h"],
    ["list"], ["list", "--wide"], ["attach", "web"], ["pause", "web", "x"], ["stop", "web"], ["delete", "web", "-y"],
    ["delete", "web", "--artex-data", "keep"], ["delete", "web", "--artex-data", "x"], ["resume", "web"],
    ["resume", "web", "--fix-plan"], ["plan", "web", "--map", "/a=/b", "--json"], ["options", "web", "--drop-option",
                                                                                   "allow-host", "--dry-run"],
    ["status", "web", "-V"]])
def test_a_plain_session_subcommand_is_read_as_by_the_whole_parser(sessions, argv):
    assert argv[0] in sessions.PLAIN_COMMANDS
    assert parsed(sessions.cli_parser(argv), argv) == parsed(sessions.cli_parser(), argv)


@pytest.mark.parametrize("argv", [["copy", "web", "nas"], ["import", "x.tar"], ["statu", "web"], ["-V"], []])
def test_every_other_session_word_gets_the_whole_parser(sessions, argv):
    assert parsed(sessions.cli_parser(argv), argv) == parsed(sessions.cli_parser(), argv)
    commands = sessions.cli_parser(argv)._subparsers._group_actions[0].choices
    assert {"copy", "move", "import", "memory", "parts", "new-from"} <= set(commands)


# -- resume HOST:NAME: no launcher for a resume without short options ------------------------------------------------

def test_resume_of_a_hosts_start_loads_no_launcher(home):
    # (launcher_long_forms loaded the launcher to rewrite short options, also when there was none: `resume nas:web`
    # 34 -> 22 MiB, 111 -> 50 modules)
    add_host(home)
    for args in (["resume", "nas:web"], ["resume", "nas:web", "--fix-plan"]):
        found, err, _ = trace(args, home)
        assert "agent_sandbox.py" not in found["runs"] and "runtime.py" not in found["runs"], (args, found["runs"])
    said = (Path(home["HOME"]) / "ssh.log").read_text()
    assert "resume web;" in said and "resume web --fix-plan;" in said


@pytest.fixture(scope="module")
def starts():
    return load("starts_for_perf_092_cli_p2", "starts.py")


def long_forms_before(starts, argv):
    """starts.launcher_long_forms as it was before this round (the launcher loaded first)."""
    if len(argv) < 2 or argv[0] != "resume":
        return argv
    own = set(starts.parser()._subparsers._group_actions[0].choices["resume"]._option_string_actions)
    actions = starts.launcher().option_actions() if hasattr(starts.launcher(), "option_actions") else {}
    result, rest = list(argv[:2]), list(argv[2:])
    for index, token in enumerate(rest):
        if token == "--":
            result += rest[index:]
            break
        name, equals, value = token.partition("=")
        if token.startswith("-") and not token.startswith("--") and name not in own and name in actions:
            token = max(actions[name].option_strings, key=len) + equals + value
        result.append(token)
    return result


@pytest.mark.parametrize("argv", [["resume", "web"], ["resume", "web", "-me", "4g"], ["resume", "web", "-me=4g", "-wa"],
                                  ["resume", "web", "--memory", "4g", "--", "-me"], ["resume", "web", "-zz"],
                                  ["stop", "web", "-me"], ["resume"]])
def test_the_long_forms_are_the_ones_before(starts, argv):
    assert starts.launcher_long_forms(argv) == long_forms_before(starts, argv)
    if argv[0] == "resume" and ("-me" in argv[:3] or "-me=4g" in argv):
        assert any(word.startswith("--memory") for word in starts.launcher_long_forms(argv))


def test_the_long_forms_of_a_resume_without_short_options_load_no_launcher(monkeypatch):
    module = load("starts_for_perf_092_cli_p2_lean", "starts.py")
    monkeypatch.setattr(module, "launcher", lambda: pytest.fail("the launcher was loaded"))
    for argv in (["resume", "web"], ["resume", "web", "--fix-plan", "--json"], ["resume", "web", "--", "-me"]):
        assert module.launcher_long_forms(argv) == argv


# -- doctor: the DNS check takes the images asked already, its lookup runs beside the later checks ---------------------

@pytest.fixture
def doctor(monkeypatch):
    module = load("doctor_for_perf_092_cli_p2", "doctor.py")
    monkeypatch.setattr(module.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(module, "sudo_podman", list)
    monkeypatch.setattr(module, "images_module", lambda: type("I", (), {"build_hash": staticmethod(lambda a: "h")}))
    monkeypatch.delenv("SANDBOX_AI_DOCTOR_NO_DNS", raising=False)
    return module


def labels(argv, **kwargs):
    if "zcode" in " ".join(argv) or "codex" in " ".join(argv):
        return subprocess.CompletedProcess(argv, 125, "", "")
    return subprocess.CompletedProcess(argv, 0, "1.0|h", "")


def test_image_checks_note_the_images_podman_has(doctor, monkeypatch):
    monkeypatch.setattr(doctor.subprocess, "run", labels)
    seen = {}
    rows = doctor.image_checks(None, seen)
    assert seen["images"] == [agent for agent in doctor.AGENTS if agent not in ("zcode", "codex")]
    assert rows == doctor.image_checks()  # (the rows as before)
    monkeypatch.setattr(doctor, "sudo_podman", lambda argv: ["sudo", "-u", "alice", *argv])
    seen = {}
    doctor.image_checks(None, seen)
    assert seen == {}, "SUDO_USER's store is not the one check_dns asks"


@pytest.fixture
def lookups(doctor, monkeypatch):
    """check_dns with a host that resolves and a pod lookup that records the image it was given; run() answers
    `podman image exists` for the images of PRESENT (a list, changed by the test) and records each call."""
    present, asked, used = [], [], []
    launcher = doctor.launcher()
    monkeypatch.setattr(launcher, "resolve_pod_hosts", lambda a, names: used.append(a.image) or {})

    def exists(cmd, timeout=None, noted=True):
        asked.append(cmd)
        return (0 if any(f"localhost/{agent}-sandbox:latest" in cmd for agent in present) else 1), ""
    monkeypatch.setattr(doctor, "run", exists)
    names = launcher.load_name_lookup_module()  # (one copy, its host lookup a stand-in: every name resolves)
    monkeypatch.setattr(names, "look_up", lambda wanted, **k: {name: ["192.0.2.1"] for name in wanted})
    monkeypatch.setattr(launcher, "load_name_lookup_module", lambda: names)
    return present, asked, used


@pytest.mark.parametrize("present", [[], ["omp"], ["claude", "pi"], ["zcode"]])
def test_check_dns_takes_the_images_asked_and_gives_the_row_as_before(doctor, lookups, monkeypatch, present):
    # (a host without images: 15 `podman image exists` one after the other, 0.8 s with 50 ms answers)
    images, asked, used = lookups
    images[:] = present
    before = doctor.check_dns()
    image_before = list(used)
    assert asked, "the former way asks Podman"
    asked.clear()
    used.clear()
    assert doctor.check_dns(images=list(present)) == before
    assert asked == [] and used == image_before


def test_dns_ahead_runs_the_check_in_a_thread_of_its_own(doctor, monkeypatch):
    go, where = threading.Event(), []

    def slow(podman_url=None, backend="podman", **kwargs):
        where.append((threading.current_thread() is threading.main_thread(), kwargs))
        assert go.wait(10)
        return "ok", "DNS", "fine", ""
    monkeypatch.setattr(doctor, "check_dns", slow)
    monkeypatch.setattr(doctor, "OWN_CHECK_DNS", slow)
    row = doctor.dns_ahead(None, "podman", ["claude"])  # (returns at once: the lookup waits for go)
    go.set()
    assert row() == ("ok", "DNS", "fine", "") and where == [(False, {"images": ["claude"]})]
    where.clear()
    assert doctor.dns_ahead(None, "podman", None)() == ("ok", "DNS", "fine", "") and where == [(True, {})]

    def broken(*a, **k):
        raise RuntimeError("its own failure")
    monkeypatch.setattr(doctor, "check_dns", broken)
    monkeypatch.setattr(doctor, "OWN_CHECK_DNS", broken)
    row = doctor.dns_ahead(None, "podman", [])
    with pytest.raises(RuntimeError, match="its own failure"):
        row()


def stand_ins(doctor, monkeypatch, keep=()):
    """Every check_ of DOCTOR but KEEP a stand-in that gives its name as its title."""
    for name in [n for n in dir(doctor) if n.startswith("check_") and callable(getattr(doctor, n)) and n not in keep]:
        monkeypatch.setattr(doctor, name, lambda *a, name=name, **k: ("ok", name, "", ""))


def test_the_dns_row_stays_at_its_place_while_it_runs_ahead(doctor, monkeypatch):
    monkeypatch.setattr(doctor.sys, "platform", "linux")
    stand_ins(doctor, monkeypatch)
    late = threading.Event()

    def dns(*a, **k):
        late.wait(0.2)  # (the checks after it are done first)
        return "ok", "check_dns", "", ""
    monkeypatch.setattr(doctor, "check_dns", dns)
    monkeypatch.setattr(doctor, "OWN_CHECK_DNS", dns)
    monkeypatch.setattr(doctor, "image_checks", lambda podman_url=None, seen=None: seen.update(images=[]) or [])
    titles = [row[1] for row in doctor.checks("podman")]
    assert titles.index("check_dns") == titles.index("check_vpn") + 1
    assert titles.index("check_syscall_filters") == titles.index("check_dns") + 1


MCP_CHECKS = ("check_mcp_network", "check_mcp_images", "check_mcp_endpoints", "check_mcp_servers")


class Launcher:
    """A stand-in launcher: load_mcp_module and its server_list counted; server_list raises PROBLEM when set."""

    def __init__(self, problem=None):
        self.loads, self.lists, self.problem = 0, 0, problem

    def printable(self, text):
        return str(text)

    def load_mcp_module(self):
        self.loads += 1
        outer = self

        class Mcp:
            @staticmethod
            def server_list():
                outer.lists += 1
                if outer.problem:
                    raise ValueError(outer.problem)
                return []
        return Mcp


@pytest.mark.parametrize("problem", [None, "a definition is damaged"])
def test_the_mcp_checks_of_a_run_share_one_listing(doctor, monkeypatch, problem):
    # (each of the four loaded mcp.py and read every definition, team.py with them: 4 x 1.5 MiB, 30 ms)
    monkeypatch.setattr(doctor.sys, "platform", "linux")
    stand_ins(doctor, monkeypatch, keep=MCP_CHECKS)
    alone = Launcher(problem)
    monkeypatch.setattr(doctor, "launcher", lambda: alone)
    rows_alone = [getattr(doctor, name)() for name in MCP_CHECKS]
    assert alone.loads == alone.lists == len(MCP_CHECKS), "called by itself each asks anew"
    shared = Launcher(problem)
    monkeypatch.setattr(doctor, "launcher", lambda: shared)
    rows = doctor.checks("podman")
    assert shared.loads == shared.lists == 1
    assert [row for row in rows if row[1].startswith("MCP") and row[1] != "check_mcp_service_link"] == rows_alone
    assert doctor._mcp_run.listed is None, "nothing of the run is kept for the next"
