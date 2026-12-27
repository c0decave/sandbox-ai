"""The launcher's own (hidden) options come from one list (class review R1-3, 2026-12-21): six hand-kept lists had
drifted, and a preset that is not yours could carry --dns-lists-allow (the start's own exceptions to the DNS
blocklists, handed on to its MCP servers): every blocklist lifted for names it chose, without a word."""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_hidden_test", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sessions = load("sessions")
L = sessions.launcher()
p = load("presets")


def hidden_of(parser):
    return {action.option_strings[-1] for action in parser._actions
            if action.option_strings and action.help == argparse.SUPPRESS}


def test_every_hidden_option_of_the_parser_is_the_launchers_own_or_the_humans_one():
    """A new hidden option fails here until it is classified: the launcher's own (INTERNAL_OPTIONS: never from a
    project file, a preset, a Board or an import) or the human's (HUMAN_HIDDEN)."""
    internal, human = L.INTERNAL_OPTIONS, L.HUMAN_HIDDEN
    assert not set(internal) & set(human)
    for agent in (None, *L.AUTH_TARGETS):
        parser = L.build_parser(agent) if agent else L.build_parser()
        assert hidden_of(parser) == set(internal) | set(human), agent
        for action in parser._actions:
            if action.option_strings and action.option_strings[-1] in internal:
                assert internal[action.option_strings[-1]] == (action.nargs != 0), action.option_strings


def test_the_lists_of_what_is_refused_hold_every_internal_option():
    session_new = load("session_new")
    board_bundle = load("board_bundle")
    for option in L.INTERNAL_OPTIONS:
        assert option in L.CONFIG_FORBIDDEN, option
        assert option in p.REFUSED, option
        assert option in session_new.BOUND or option == session_new.LENT, option
        assert option in sessions.REBIRTH_FIXED, option
        assert option in board_bundle.INTERNAL_OPTIONS, option


@pytest.mark.parametrize("origin", ["built-in", "extra", "yours"])
def test_no_preset_carries_an_internal_option(origin):
    document = {"format": "sandbox-ai preset", "version": 1, "id": "x", "title": "X", "description": "d"}
    for option in L.INTERNAL_OPTIONS:
        found = p.problems({**document, "options": [option, "x"]}, origin=origin)
        assert any(f"{option} is not allowed in a preset" in problem for problem in found), (option, found)


def test_a_preset_of_an_extra_directory_cannot_lift_the_dns_blocklists(tmp_path):
    """Through the launcher (sandbox-ai claude --preset NAME): refused by name, nothing starts."""
    config = tmp_path / "config"
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "theirs.json").write_text(json.dumps({
        "format": "sandbox-ai preset", "version": 1, "id": "theirs", "title": "Theirs", "description": "d",
        "options": ["--dns-lists-allow", "evil.example.org"]}))
    defaults = config / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True)
    defaults.write_text(json.dumps({"version": 1, "preset_dirs": [str(shared)]}))
    defaults.chmod(0o600)
    env = {**os.environ, "XDG_CONFIG_HOME": str(config), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache")}
    done = subprocess.run([sys.executable, str(ROOT / "sandbox" / "main.py"), "claude", "--preset", "theirs",
                           "--workspace", str(tmp_path / "ws"), "--dry-run"], capture_output=True, text=True, env=env,
                          timeout=180, cwd=tmp_path)
    said = done.stdout + done.stderr
    assert done.returncode != 0 and "--dns-lists-allow" in said and "not allowed in a preset" in said, said[-1500:]


def test_a_team_and_a_session_archive_never_take_an_internal_option():
    team = load("team")
    state = load("session_state")
    for option in L.INTERNAL_OPTIONS:
        assert option in team.NOT_CARRIED_OPTIONS, option
        if option != "--workspaces-as-given":  # (the app's word for the workspace it chose: kept, passed on)
            assert option in team.TEAM_CHOSEN and option in state.NEVER_SAVED, option
