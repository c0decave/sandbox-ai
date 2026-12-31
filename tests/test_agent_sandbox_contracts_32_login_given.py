"""Happy/sad/edge contracts of the launcher functions of a login given to a running sandbox (auth review R2,
2026-12-30): what `login give` recorded in the run's directory (login_given), whether a path given is a login of the
store (given_source), and the Claude sync's adoption of it as the sandbox's source (adopt_given_claude)."""
import json
import time

from test_agent_sandbox_contracts import s, scenario  # noqa: F401
from test_agent_sandbox_contracts_02_exit_eof import claude_credentials


def record(directory, agent="claude", **entry):
    (directory / s.LOGIN_GIVEN).write_text(json.dumps({"version": 1, "given": {agent: {"at": time.time(), **entry}}}))


def test_login_given(scenario, tmp_path):
    if scenario == "happy":
        record(tmp_path, path="/x/auth/claude/.claude/.credentials.json", store="a" * 64, sandbox="b" * 64)
        assert s.login_given(tmp_path, "claude")["store"] == "a" * 64
    elif scenario == "sad":  # (none written, not JSON, no directory)
        assert s.login_given(tmp_path, "claude") is None and s.login_given(None, "claude") is None
        (tmp_path / s.LOGIN_GIVEN).write_text("{not json")
        assert s.login_given(tmp_path, "claude") is None
    else:  # (another agent's entry, or one without its time, is none of this agent's)
        record(tmp_path, agent="codex", path=None)
        assert s.login_given(tmp_path, "claude") is None
        (tmp_path / s.LOGIN_GIVEN).write_text(json.dumps({"given": {"claude": {"path": None}}}))
        assert s.login_given(tmp_path, "claude") is None


def test_given_source(scenario, tmp_path):
    stored = s.auth_store("claude") / s.AUTH_TARGETS["claude"]
    if scenario == "happy":
        assert s.given_source(str(stored)) == stored
    elif scenario == "sad":  # (a file outside the store - the host's own login - is never a source taken from a give)
        assert s.given_source(str(tmp_path / ".claude/.credentials.json")) is None
    else:
        assert s.given_source(None) is None and s.given_source("relative/path") is None


def test_adopt_given_claude(scenario, tmp_path):
    home, control = tmp_path / "home", tmp_path / "control"
    control.mkdir()
    sandbox = claude_credentials(home / ".claude/.credentials.json", 4102444800000, refresh="given")
    host = claude_credentials(tmp_path / "host/.claude/.credentials.json", 4102444800000, refresh="host")
    state = {"host": "old", "host_login": True, "tokens": None, "given_dir": str(control)}
    if scenario == "happy":  # (the central login given: it is the source from now on, its digest the baseline)
        stored = claude_credentials(s.auth_store("claude") / s.AUTH_TARGETS["claude"], 4102444800000, refresh="given")
        record(control, path=str(stored))
        assert s.adopt_given_claude(home, (host, sandbox), state) == (stored, sandbox)
        assert state["host"] == s.oauth_token_digest(s.claude_oauth(stored)) and state["tokens"]["refreshToken"] == "given"
    elif scenario == "sad":  # (another session's login: nothing is synced any more)
        record(control, path=None)
        assert s.adopt_given_claude(home, (host, sandbox), state) is None and state["given_away"] is True
    else:  # (nothing given: the start's own pair, the state as it was)
        assert s.adopt_given_claude(home, (host, sandbox), state) == (host, sandbox) and state["host"] == "old"


def test_given_store_states(scenario, tmp_path):
    """(final review 0.2.91) the agents whose start had no login of the store to write back, given one while it ran."""
    control = tmp_path / "control"
    control.mkdir()
    a = s.parse_args(["codex"])
    a.control_dir = control
    stored = s.auth_store("codex") / s.AUTH_TARGETS["codex"]
    if scenario == "happy":  # (the central login given: its store is where the refreshes go, with the give's digests)
        record(control, agent="codex", path=str(stored), store="a" * 64, sandbox="b" * 64)
        assert s.given_store_states(a, []) == [{"agent": "codex", "source": stored, "store": "a" * 64,
                                                "sandbox": "b" * 64}]
    elif scenario == "sad":  # (another session's login given, or nothing: nothing more to write back)
        assert s.given_store_states(a, []) == []
        record(control, agent="codex", path=None, store=None, sandbox="b" * 64)
        assert s.given_store_states(a, []) == []
    else:  # (a start with a state of its own keeps it - store_writeback follows the give itself; Claude: its watch)
        record(control, agent="codex", path=str(stored), store="a" * 64, sandbox="b" * 64)
        assert s.given_store_states(a, [{"agent": "codex", "source": stored}]) == []
        a.control_dir = None
        assert s.given_store_states(a, []) == []


def test_given_claude_watch(scenario, tmp_path):
    """(final review 0.2.91) the watch of a Claude start with no source of sandbox-ai's: idle until a login is given."""
    home, control = tmp_path / "home", tmp_path / "control"
    control.mkdir()
    sandbox = claude_credentials(home / ".claude/.credentials.json", 4102444800000, refresh="own")
    a = s.parse_args(["claude", "--auth-file", str(sandbox)])
    if scenario == "happy":  # (a login of the store given: adopted as its source)
        pair, state = s.given_claude_watch(a, home)
        assert pair[1] == sandbox and state["host"] is None and not state["host_login"]
        state["given_dir"] = str(control)
        assert s.claude_login_sync(home, pair, state) is None  # (nothing given yet: nothing synced)
        stored = claude_credentials(s.auth_store("claude") / s.AUTH_TARGETS["claude"], 4102444800000, refresh="given")
        record(control, path=str(stored))
        assert s.adopt_given_claude(home, pair, state) == (stored, sandbox) and state["host_login"] is True
    elif scenario == "sad":  # (no Claude in the run)
        assert s.given_claude_watch(s.parse_args(["codex"]), home) is None
    else:  # (a probe never syncs)
        a.probe = True
        assert s.given_claude_watch(a, home) is None
