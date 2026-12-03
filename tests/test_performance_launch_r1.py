"""Performance round 1 of 0.2.65 (what a start does before the sandbox runs). Structural, no clock: the agent's image is
asked of Podman once per start and while the other checks run; the option parser is built once for reading (and once
for telling the options given from the defaults), not once for every reader; the stores are resolved once, not once
for every tree; sandbox-ai's own folders are listed once by the host-path checks. What each reads is what it read."""
import importlib.util
import json
from pathlib import Path
import subprocess
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_for_test_performance_launch_r1", ROOT / "sandbox" / "agent_sandbox.py")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data"),
                      ("XDG_CACHE_HOME", "cache"), ("XDG_RUNTIME_DIR", "run")):
        (tmp_path / sub).mkdir(mode=0o700)
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", raising=False)
    monkeypatch.delenv(s.IMAGE_CHECK_OFF, raising=False)
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
    s._IMAGE_PREFETCH.clear()


# --- the image check ---------------------------------------------------------------------------------------------

def test_the_agent_image_is_asked_while_the_other_checks_run(tmp_path, monkeypatch):
    """validate() begins `podman image exists` first: it is in flight when the first of its checks runs, and
    start_image_checks takes that answer instead of asking again."""
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])
    asked, in_flight = [], threading.Event()

    def run(command, **kwargs):
        asked.append(command)
        in_flight.set()
        return subprocess.CompletedProcess(command, 0, "", "")
    monkeypatch.setattr(s.subprocess, "run", run)

    class Stop(Exception):
        pass

    def first_check(a):
        assert in_flight.wait(10), "Podman was not asked before the first check"
        raise Stop
    monkeypatch.setattr(s, "tcp_targets", first_check)
    with pytest.raises(Stop):
        s.validate(a)
    assert asked == [["podman", "image", "exists", a.image]]
    assert s.start_image_problems(a) == [] and asked == [["podman", "image", "exists", a.image]], \
        "the answer asked ahead is taken, not asked again"
    # (used once: a second question - after a build, say - asks Podman again)
    assert s.start_image_problems(a) == [] and len(asked) == 2


def test_an_image_that_changed_meanwhile_is_asked_as_before(tmp_path, monkeypatch):
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])
    asked = []
    monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: asked.append(command) or
                        subprocess.CompletedProcess(command, 1, "", ""))
    s.prefetch_image_check(a)
    a.image = "localhost/other-sandbox:latest"  # (a team image, a helper: the start's image is not the one asked)
    problems = s.start_image_problems(a)
    assert ["podman", "image", "exists", "localhost/other-sandbox:latest"] in asked and problems
    assert "localhost/other-sandbox:latest" in problems[0]  # its own answer: not built


def test_what_the_check_says_is_what_it_said(tmp_path, monkeypatch):
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])
    for status, stderr in ((1, ""), (125, "Error: database is locked")):
        monkeypatch.setattr(s.subprocess, "run", lambda command, kwargs_status=status, said=stderr, **kwargs:
                            subprocess.CompletedProcess(command, kwargs_status, "", said))
        ahead = None
        s.prefetch_image_check(a)
        ahead = s.start_image_problems(a)
        direct = s.start_image_problems(a)  # nothing ahead now: the call as before the round
        assert ahead == direct and ahead, status


def test_a_failing_podman_call_ahead_is_said_the_same(tmp_path, monkeypatch):
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])

    def run(command, **kwargs):
        raise OSError("no podman")
    monkeypatch.setattr(s.subprocess, "run", run)
    s.prefetch_image_check(a)
    assert s.start_image_problems(a) == []  # not known: the start says what Podman says later (as before)


# --- the option parser -----------------------------------------------------------------------------------------------

def test_the_parser_is_built_twice_per_process_not_for_every_reader(tmp_path, monkeypatch):
    built = []
    real = s.build_parser
    monkeypatch.setattr(s, "build_parser", lambda agent=None: built.append(agent) or real(agent))
    monkeypatch.setattr(s, "_SHARED_PARSER", None)
    monkeypatch.setattr(s, "_EXPLICIT_PARSER", None)
    monkeypatch.setattr(s, "_OPTION_ACTIONS", None)
    for agent in ("claude", "codex", "claude"):
        s.parse_args([agent, "--workspace", str(tmp_path)])
        s.option_actions()
        s.canonical_options([agent, "--allow-host", "a.example.org"])
        s.explicit_destinations([agent, "--mode", "high"])
    assert built == [None, None], built  # one to read with, one without defaults to see what was given


CASES = [["claude"], ["claude", "--token-proxy"], ["codex", "--preset", "github", "--allow-host", "a.example.org"],
         ["claude", "--profile", "frontier"], ["qwen", "--workspace", "{t},{t}/x", "--", "-p", "hi"],
         ["claude", "--allow-host-port", "8080"], ["claude", "--mode", "high", "--mcp", "demo"], ["hermes"], ["claude"]]


def test_options_read_with_the_shared_parser_are_those_of_a_parser_of_their_own(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for argv in CASES:
        argv = [word.replace("{t}", str(tmp_path)) for word in argv]
        own = vars(s.parse_args(list(argv), s.build_parser(argv[0])))
        assert vars(s.parse_args(list(argv))) == own, argv
    first = s.parse_args(["claude"])
    first.presets.append("made-up")
    first.allow_host.append("made-up.example.org")
    again = s.parse_args(["claude"])
    assert "made-up" not in again.presets and "made-up.example.org" not in again.allow_host, \
        "what one reading adds to a list is its own: the parser used again does not keep it"


def test_errors_and_help_say_what_they_said(tmp_path, capsys):
    for argv in (["codex", "--no-such-option"], ["nobody"], ["claude", "--allow-host-port"]):
        with pytest.raises(SystemExit) as shared:
            s.parse_args(list(argv))
        shared_text = capsys.readouterr().err
        with pytest.raises(SystemExit) as own:
            s.build_parser(argv[0]).parse_args(argv)
        assert shared.value.code == own.value.code == 2 and shared_text == capsys.readouterr().err, argv
    # --help is the agent's own (its option groups): read with a parser of its own, as before
    for agent in ("claude", "hermes"):
        with pytest.raises(SystemExit):
            s.parse_args([agent, "--help"])
        shown = capsys.readouterr().out
        with pytest.raises(SystemExit):
            s.build_parser(agent).parse_args([agent, "--help"])
        assert shown == capsys.readouterr().out and shown


def test_the_options_given_are_found_as_with_a_parser_of_their_own():
    for argv in CASES:
        argv = [word.replace("{t}", "/tmp") for word in argv]
        parser = s.build_parser()
        for action in parser._actions:
            action.default = s.argparse.SUPPRESS
        options = argv[:argv.index("--")] if "--" in argv else argv
        assert s.explicit_destinations(argv) == set(vars(parser.parse_args(options))), argv


# --- the checks of the host paths ---------------------------------------------------------------------------------

def test_stores_are_resolved_once_not_for_every_tree(tmp_path, monkeypatch):
    stores = [(tmp_path / "store-a", "kit a"), (tmp_path / "store-b", "kit b")]
    trees = [tmp_path / "ws1", tmp_path / "ws2", tmp_path / "ws3"]
    (tmp_path / "ws1").mkdir()
    link = tmp_path / "ws2"
    link.symlink_to(tmp_path / "store-a")  # a tree that lies in a store by its link
    (tmp_path / "store-a").mkdir()
    (tmp_path / "store-b").mkdir()
    resolved = []
    real = Path.resolve

    def counting(self, *args, **kwargs):
        if self in {path for path, _ in stores}:
            resolved.append(self)
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", counting)
    said = s.check_stores([real(tree) for tree in trees], stores, warn=lambda text: None)
    assert len(resolved) == len(stores), resolved
    assert len(said) == 1 and "kit a" in said[0]  # ws2, resolved into store-a: said as before


def test_stores_check_nothing_for_no_tree(tmp_path):
    assert s.check_stores([], [(tmp_path / "x", "x")], warn=lambda text: None) == []


def test_the_own_folders_are_listed_once_by_the_host_path_checks(tmp_path, monkeypatch):
    a = s.parse_args(["claude", "--workspace", str(tmp_path / "ws"), "--mount", f"{tmp_path / 'm'}:/mnt/m:ro"])
    (tmp_path / "ws").mkdir()
    (tmp_path / "m").mkdir()
    calls = []
    real = s.own_folders
    monkeypatch.setattr(s, "own_folders", lambda a: calls.append(1) or real(a))
    s.check_host_sources(a)
    assert len(calls) == 1, calls
    assert s.host_stores(a, []) and [label for _, label in s.host_stores(a)] == \
        [label for _, label in s.host_stores(a, real(a))]


# --- end to end: the fake host ---------------------------------------------------------------------------------------

def test_a_dry_run_asks_podman_for_the_agent_image_once(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "tests"))
    from live_fakes import Host
    host = Host(tmp_path)
    host.add_image("localhost/claude-sandbox:latest")
    host.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    result = host.run("claude", "--dry-run", "--no-config")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["agent"] == "claude"
    assert [call for call in host.calls() if call[:2] == ["image", "exists"]] == \
        [["image", "exists", "localhost/claude-sandbox:latest"]]
    # a missing image is said as before
    missing = Host(tmp_path / "other")
    missing.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    refused = missing.run("claude", "--dry-run", "--no-config", "--fix-plan")
    assert refused.returncode != 0 or "not built" in refused.stderr + refused.stdout
