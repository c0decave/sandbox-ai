"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_04_review_allow_refuses."""
import argparse  # noqa: F401
import fcntl  # noqa: F401
import hashlib  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import shutil  # noqa: F401
import stat  # noqa: F401
import struct  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from runtime_source import runtime_source  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    REAL_PROFILE_ACCOUNT, ROOT, collect_warnings, isolated_host, one_claude_account, rt, s, scenario,
)
from test_agent_sandbox_contracts_02_exit_eof import (  # noqa: F401
    GIT_TOKEN, claude_credentials,
)


def test_review_allow_refuses_scope_ids(scenario):
    value = {"happy": "2001:db8::/32", "sad": "fe80::1%x y", "edge": "fe80::1%eth0"}[scenario]
    args = s.parse_args(["codex", "--no-auth", "--allow", value])
    if scenario == "happy":
        s.validate(args)
    else:
        with pytest.raises(ValueError, match="scope ID"):
            s.validate(args)


def test_default_log_dir(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    a, b = tmp_path / "x" / "app", tmp_path / "y" / "app"
    if scenario == "happy":
        assert s.default_log_dir(a).parent == tmp_path / "state/sandbox-ai/logs"
        assert s.default_log_dir(a).name.startswith("app-")
    elif scenario == "sad":
        # Same directory name, different projects: different log directories.
        assert s.default_log_dir(a) != s.default_log_dir(b)
    else:
        assert s.default_log_dir(Path("/")).name.startswith("root-")


def test_load_runtime(scenario):
    """The launcher and the in-sandbox runtime share helpers; the runtime never loads the launcher."""
    runtime = s.load_runtime()
    if scenario == "happy":
        assert runtime.base_env().keys() == s.base_env().keys() and s.LOG_DIR == runtime.LOG_DIR
    elif scenario == "sad":
        source = runtime_source()
        code = source.split('"""', 2)[2]
        # Standalone inside the sandbox: it never loads the launcher or any other sibling.
        assert "agent_sandbox.py" not in code
        # (the one sibling it loads, and only when a bridge runs: mcp_bridge.py, the bridge's one implementation)
        assert code.count("spec_from_file_location") == 1 and "MCP_BRIDGE_FILE" in code
    else:
        assert runtime is not s.RUNTIME and runtime.ATTACH_SOCKET == s.ATTACH_SOCKET


def test_address_by_name(scenario, tmp_path):
    """--address-by-name, else your default (applied at the start), else follow; anything else counts as follow."""
    if scenario == "happy":
        assert s.address_by_name(s.parse_args(["claude", "--address-by-name", "ask"])) == "ask"
    elif scenario == "sad":
        assert s.address_by_name(argparse.Namespace(address_by_name="maybe")) == "follow"
    else:
        assert s.address_by_name(argparse.Namespace()) == "follow"


def test_dns_option(scenario):
    """The option that switched real DNS on, as given (tests/test_domain_with_dns.py)."""
    if scenario == "happy":
        assert s.dns_option(s.parse_args(["claude", "--dns"])) == "--dns"
    elif scenario == "sad":
        assert s.dns_option(s.parse_args(["claude", "--nameserver", "9.9.9.9", "--dns"])) == "--nameserver"
    else:
        assert s.dns_option(s.parse_args(["claude", "--profile", "dns"])) == "--profile dns"


def test_origin_of(scenario):
    a = s.parse_args(["claude", "--no-config", "--allow-domain", "glama.ai", "--dns"])
    if scenario == "happy":
        a.start_tokens = ["claude", "--allow-domain", "glama.ai", "--dns"]
        assert s.origin_of(a, "host", "*.glama.ai") == "the start's options" == s.origin_of(a, "dns")
    elif scenario == "sad":  # nothing known about where it came from
        assert s.origin_of(a, "host", "*.glama.ai") is None and s.origin_of(a, "dns") is None
        assert s.origin_of(a, "address_by_name") is None
    else:  # a session's options, a project file's
        a.start_tokens, a.session = ["claude", "--dns"], "work"
        a.project_config, a.project_document = "/p/.sandbox-ai.json", {"options": ["--allow-domain", "glama.ai"]}
        assert s.origin_of(a, "dns") == "the options of the session work"
        assert s.origin_of(a, "host", "*.glama.ai") == "the project file /p/.sandbox-ai.json"


def test_origins_said(scenario):
    a = s.parse_args(["claude", "--no-config", "--dns"])
    if scenario == "happy":
        a.start_tokens = ["claude", "--dns"]
        assert s.origins_said(a, [("--dns", "dns", None)]) == " (--dns: the start's options)"
    elif scenario == "sad":
        assert s.origins_said(a, [("--dns", "dns", None)]) == ""
    else:
        assert s.origins_said(a, []) == ""


def test_wildcard_needs_questions(scenario):
    if scenario == "happy":
        text = s.wildcard_needs_questions(s.parse_args(["claude", "--ask", "off"]), "--allow-domain x.org", "x.org")
        assert "not with --ask off" in text and "--allow-host api.x.org" in text
    elif scenario == "sad":
        text = s.wildcard_needs_questions(s.parse_args(["claude", "--no-proxy"]), "--allow-domain x.org", "x.org")
        assert text.startswith("--allow-domain x.org cannot be combined with --no-proxy")
    else:
        a = s.parse_args(["claude"])
        a.probe = True
        assert "a probe does not ask" in s.wildcard_needs_questions(a, "--allow-host *.x.org", "x.org")


def test_wildcard_with_dns(scenario):
    if scenario == "happy":  # address_by_name verified: nothing to refuse
        assert s.wildcard_with_dns(s.parse_args(["claude", "--dns"]), "--allow-domain x.org", "x.org") is None
    elif scenario == "sad":
        with pytest.raises(ValueError, match="cannot be combined with --dns while address_by_name is ask") as caught:
            s.wildcard_with_dns(s.parse_args(["claude", "--dns", "--address-by-name", "ask"]), "--allow-domain x.org",
                                "x.org")
        assert len(caught.value.fixes) == 3
    else:
        with pytest.raises(ValueError, match="cannot be combined with --nameserver"):
            s.wildcard_with_dns(s.parse_args(["claude", "--nameserver", "9.9.9.9", "--address-by-name", "ask"]),
                                "--allow-host *.x.org", "x.org")


def test_wildcard_dns_note(scenario):
    a = s.parse_args(["claude", "--dns"])
    if scenario == "happy":
        assert s.wildcard_dns_note(a, ["x.org"]).startswith("with real DNS (--dns) the names below x.org are opened")
    elif scenario == "sad":
        assert "other ports and plain HTTP are asked about" in s.wildcard_dns_note(a, ["x.org"])
    else:
        assert "below x.org, y.org" in s.wildcard_dns_note(a, ["x.org", "y.org"])


def test_by_name_allowed(scenario):
    allow = {"by_name": [["93.184.216.34", 443, ["cdn.example.com"]]]}
    if scenario == "happy":
        assert rt.by_name_allowed(allow, "93.184.216.34", 443, "cdn.example.com")
    elif scenario == "sad":  # another name, another port, no name
        assert not rt.by_name_allowed(allow, "93.184.216.34", 443, "other.example.com")
        assert not rt.by_name_allowed(allow, "93.184.216.34", 8443, "cdn.example.com")
        assert not rt.by_name_allowed(allow, "93.184.216.34", 443, None)
    else:  # a damaged entry, a bad address
        assert not rt.by_name_allowed({"by_name": [["x", 443, []], "junk"]}, "93.184.216.34", 443, "cdn.example.com")
        assert not rt.by_name_allowed(allow, "not an address", 443, "cdn.example.com")


def test_run_names(scenario, tmp_path, monkeypatch):
    network = rt.RuntimeNetwork({}, None, lambda script: None)
    monkeypatch.setattr(rt, "CONTROL_DIR", tmp_path)
    (tmp_path / "approvals").mkdir()
    broker = rt.ApprovalBroker(tmp_path / "approvals", network, timeout=1) if scenario != "edge" else None
    cfg = {"address_by_name": "ask" if scenario == "sad" else "verified", "wildcards": ["*.example.org", "*.com"]}
    names = rt.run_names(cfg, network, {"no_inspect": ["x.example.org"]}, {"name": "high"}, broker)
    assert names.setting == ("ask" if scenario == "sad" else "verified")
    assert names.wildcards() == {"example.org"}  # (*.com does not compile: left out, never the start's end)
    assert (broker is not None and broker.names is names) or (broker is None and names.resolve is None)
    if broker is not None:
        assert isinstance(names.resolve, rt.HostLookups)


def test_check_image_variant(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    variant = tmp_path / "sandbox-ai" / "images" / "web"
    variant.mkdir(parents=True)
    (variant / "image.json").write_text(json.dumps({"version": 1, "agent": "claude", "apt": [], "npm": [], "pip": [],
                                                    "files": []}))
    if scenario == "happy":
        a = s.parse_args(["claude", "--image-variant", "web"])
        s.check_image_variant(a)
        assert a.image == "localhost/claude-sandbox-web:latest"
        s.check_image_variant(s.parse_args(["claude"]))  # nothing to check
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no such variant"):
            s.check_image_variant(s.parse_args(["claude", "--image-variant", "gone"]))
        adopted = s.parse_args(["codex", "--image-variant", "web"])  # claude's: made for codex too
        s.check_image_variant(adopted)
        assert adopted.image == "localhost/codex-sandbox-web:latest"
        tor = s.parse_args(["codex", "--image-variant", "tor"])  # the gone recipe's: not needed, Tor is the VPN
        s.check_image_variant(tor)
        assert tor.image == "localhost/codex-sandbox:latest" and tor.image_variant is None
    else:
        with pytest.raises(ValueError, match="exclude each other"):
            s.check_image_variant(s.parse_args(["claude", "--image-variant", "web", "--image", "localhost/x"]))
        with pytest.raises(ValueError, match="not a variant name"):
            s.check_image_variant(s.parse_args(["claude", "--image-variant", "../x"]))


# --- tmux by default, login store, write-back by token digest -------------------------------------


def test_build_parser(scenario):
    parser = s.build_parser()
    actions = parser._option_string_actions
    if scenario == "happy":
        assert actions["--tmux"].nargs == 0 and actions["--mount"].nargs is None
    elif scenario == "sad":
        with pytest.raises(SystemExit):
            parser.parse_args(["codex", "--tmu"])  # no abbreviations
    else:
        assert parser.parse_args(["codex", "--tmux", "--no-tmux"]).tmux is False  # the last one wins
        assert parser.parse_args(["codex"]).tmux is None


def test_resolve_tmux(scenario, monkeypatch):
    monkeypatch.setattr(s.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(s.sys.stdout, "isatty", lambda: True, raising=False)
    if scenario == "happy":
        assert s.resolve_tmux(s.parse_args(["claude"])) is True
        assert s.resolve_tmux(s.parse_args(["claude", "--", "--model", "opus"])) is True
        assert s.resolve_tmux(s.parse_args(["claude", "--no-tmux"])) is False
    elif scenario == "sad":
        monkeypatch.setattr(s.sys.stdin, "isatty", lambda: False, raising=False)
        assert s.resolve_tmux(s.parse_args(["claude"])) is False
        assert s.resolve_tmux(s.parse_args(["claude", "--tmux"])) is True  # insisted on: checked later
    else:
        assert s.resolve_tmux(s.parse_args(["claude", "--", "-p", "task"])) is False
        assert s.resolve_tmux(s.parse_args(["claude", "--", "mcp", "list"])) is False
        assert s.resolve_tmux(s.parse_args(["claude", "--binary", "python3"])) is False
        assert s.resolve_tmux(s.parse_args(["codex", "--probe"])) is False
        assert s.resolve_tmux(s.parse_args(["codex", "--session", "x"])) is False
        monkeypatch.setattr(s.shutil, "which", lambda name: None)
        assert s.resolve_tmux(s.parse_args(["codex", "--backend", "bwrap"])) is False


def test_auth_store(scenario, monkeypatch, tmp_path):
    if scenario == "happy":
        assert s.auth_store("claude") == Path.home() / ".local/share/sandbox-ai/auth/claude"
    elif scenario == "sad":
        monkeypatch.setenv("XDG_DATA_HOME", "")
        assert s.auth_store() == Path.home() / ".local/share/sandbox-ai/auth"
    else:
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "d"))
        assert s.auth_store("codex") == tmp_path / "d/sandbox-ai/auth/codex"


def test_store_login(scenario, tmp_path):
    store = s.auth_store("claude")
    if scenario == "happy":
        claude_credentials(store / ".claude/.credentials.json", 4102444800000)
        assert s.store_login("claude")
        (s.auth_store("codex") / ".codex").mkdir(parents=True)
        (s.auth_store("codex") / ".codex/auth.json").write_text('{"OPENAI_API_KEY": "sk"}')
        assert s.store_login("codex")
        # Without the agent's structure it is no login, and the host's is used instead.
        (s.auth_store("codex") / ".codex/auth.json").write_text('{"x": 1}')
        assert not s.store_login("codex")
    elif scenario == "sad":
        assert not s.store_login("claude") and not s.store_login("opencode")
        (store / ".claude").mkdir(parents=True)
        (store / ".claude/.credentials.json").write_text('{"other": 1}')
        assert not s.store_login("claude")
    else:
        # A link in the store is never followed.
        claude_credentials(tmp_path / "elsewhere.json", 4102444800000)
        (store / ".claude").mkdir(parents=True)
        (store / ".claude/.credentials.json").symlink_to(tmp_path / "elsewhere.json")
        assert not s.store_login("claude")


def test_store_sources(scenario):
    store = s.auth_store({"happy": "claude", "sad": "codex", "edge": "opencode"}[scenario])
    expected = {"happy": [(store / ".claude/.credentials.json", ".claude/.credentials.json"),
                          (store / ".claude.json", ".claude.json")],
                "sad": [(store / ".codex/auth.json", ".codex/auth.json")],
                "edge": [(store / ".local/share/opencode/auth.json", ".local/share/opencode/auth.json")]}[scenario]
    assert s.store_sources(store.name) == expected


def test_oauth_token_digest(scenario):
    login = {"accessToken": "a", "refreshToken": "r", "expiresAt": 1}
    if scenario == "happy":
        digest = s.oauth_token_digest(login)
        assert len(digest) == 64 and "a" * 2 not in digest[:0]
        # Fields other than the tokens do not count.
        assert s.oauth_token_digest({**login, "scopes": ["x"]}) == digest
    elif scenario == "sad":
        assert s.oauth_token_digest(None) is None
    else:
        assert s.oauth_token_digest(login) != s.oauth_token_digest({**login, "refreshToken": "rotated"})


def test_claude_recover_writeback(scenario, tmp_path):
    home = tmp_path / "home"
    source, sandbox = tmp_path / "host/.credentials.json", home / ".claude/.credentials.json"
    soon, later = (time.time() + 3600) * 1000, (time.time() + 7200) * 1000
    claude_credentials(source, soon)
    claude_credentials(sandbox, soon)
    s.remember_sync("claude", home, s.oauth_token_digest(s.claude_oauth(source)))
    if scenario == "happy":
        # The earlier run refreshed (rotating the refresh token) and was killed before writing back.
        claude_credentials(sandbox, later, refresh="rotated")
        assert s.claude_recover_writeback(home, (source, sandbox)) is True
        assert json.loads(source.read_text())["claudeAiOauth"]["refreshToken"] == "rotated"
    elif scenario == "sad":
        # The host logged in again since: its login wins, nothing is written back.
        claude_credentials(sandbox, later, refresh="rotated")
        claude_credentials(source, soon, refresh="host-relogin")
        assert s.claude_recover_writeback(home, (source, sandbox)) is False
        assert json.loads(source.read_text())["claudeAiOauth"]["refreshToken"] == "host-relogin"
    else:
        # Nothing refreshed, or tokens claiming an implausible lifetime: nothing written.
        assert s.claude_recover_writeback(home, (source, sandbox)) is False
        claude_credentials(sandbox, (time.time() + 365 * 86400) * 1000, refresh="forged")
        assert s.claude_recover_writeback(home, (source, sandbox)) is False
        assert json.loads(source.read_text())["claudeAiOauth"]["refreshToken"] == "refresh-fixture"


# --- the Claude login kept alive during a run: live sync with its source -------------------------------------


def test_claude_oauth_from(scenario):
    good = {"accessToken": "a", "refreshToken": "r", "expiresAt": 2000}
    if scenario == "happy":
        assert s.claude_oauth_from(json.dumps({"claudeAiOauth": good}).encode()) == good
    elif scenario == "sad":
        for data in (b"", b"[", b"\xff", b"[]", b'{"claudeAiOauth": []}', b'{"other": {}}',
                     json.dumps({"claudeAiOauth": {**good, "refreshToken": ""}}).encode(),
                     json.dumps({"claudeAiOauth": {**good, "expiresAt": True}}).encode(), b"[" * 100000):
            assert s.claude_oauth_from(data) is None
    else:
        # refreshTokenExpiresAt is optional, but must be a timestamp when present.
        assert s.claude_oauth_from(json.dumps({"claudeAiOauth": {**good, "refreshTokenExpiresAt": 9e12}}).encode())
        assert s.claude_oauth_from(json.dumps({"claudeAiOauth": {**good, "refreshTokenExpiresAt": "x"}}).encode()) is None


def test_merge_claude_login(scenario):
    new = {"accessToken": "a2", "refreshToken": "r2", "expiresAt": 3000, "scopes": ["user:inference"],
           "subscriptionType": "max", "unknown": "dropped"}
    if scenario == "happy":
        data = json.dumps({"claudeAiOauth": {"accessToken": "a1", "refreshToken": "r1", "expiresAt": 1000,
                                             "subscriptionType": "pro"}, "mcpOAuth": {"srv": {"x": 1}}}).encode()
        merged = json.loads(s.merge_claude_login(data, new))
        assert merged["mcpOAuth"] == {"srv": {"x": 1}}  # the rest of the file stays
        assert merged["claudeAiOauth"] == {"accessToken": "a2", "refreshToken": "r2", "expiresAt": 3000,
                                           "scopes": ["user:inference"], "subscriptionType": "pro"}
    elif scenario == "sad":
        for data in (None, b"", b"[1]", b"\xff", b"[" * 100000):
            assert json.loads(s.merge_claude_login(data, new)) == {"claudeAiOauth": {
                "accessToken": "a2", "refreshToken": "r2", "expiresAt": 3000, "scopes": ["user:inference"],
                "subscriptionType": "max"}}
    else:
        # A claudeAiOauth that is no object counts as none; mistyped token fields of NEW never cross.
        merged = json.loads(s.merge_claude_login(b'{"claudeAiOauth": "x"}', {**new, "expiresAt": "soon"}))
        assert "expiresAt" not in merged["claudeAiOauth"] and merged["claudeAiOauth"]["subscriptionType"] == "max"


def test_claude_login_lock(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    path = tmp_path / "state/sandbox-ai/claude-login.lock"
    if scenario == "happy":
        with s.claude_login_lock():
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
            assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
        with s.claude_login_lock():  # released again
            pass
    elif scenario == "sad":
        fd = os.open(path.parent.mkdir(parents=True) or path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)  # another process holds it
            started = time.monotonic()
            with pytest.raises(TimeoutError, match="holds"):
                with s.claude_login_lock(timeout=0.2):
                    pytest.fail("got a lock that is held")
            assert time.monotonic() - started < 5
        finally:
            os.close(fd)
    else:
        # A symlink in its place is never followed (O_NOFOLLOW).
        path.parent.mkdir(parents=True)
        (tmp_path / "target").write_text("keep")
        path.symlink_to(tmp_path / "target")
        with pytest.raises(OSError):
            with s.claude_login_lock():
                pass
        assert (tmp_path / "target").read_text() == "keep"


def test_open_home_dir(scenario, tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    if scenario == "happy":
        fd = s.open_home_dir(home, ".claude/.credentials.json")
        try:
            assert os.path.samestat(os.fstat(fd), (home / ".claude").stat())
        finally:
            os.close(fd)
    elif scenario == "sad":
        shutil.rmtree(home / ".claude")
        (tmp_path / "elsewhere").mkdir()
        (home / ".claude").symlink_to(tmp_path / "elsewhere")
        with pytest.raises(ValueError, match="symlink"):
            s.open_home_dir(home, ".claude/.credentials.json")
        with pytest.raises(FileNotFoundError):
            s.open_home_dir(home, "missing/file")
    else:
        for relative in ("../outside", "", "a/../../b"):
            with pytest.raises(ValueError, match="outside"):
                s.open_home_dir(home, relative)
        fd = s.open_home_dir(home, "top-level-file")  # a file in HOME itself: HOME's descriptor
        os.close(fd)


def test_read_home_file(scenario, tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    path = home / ".claude/.credentials.json"
    if scenario == "happy":
        path.write_text("{}")
        assert s.read_home_file(home, ".claude/.credentials.json") == b"{}"
    elif scenario == "sad":
        with pytest.raises(FileNotFoundError):
            s.read_home_file(home, ".claude/.credentials.json")
        (tmp_path / "secret").write_text("host file")
        path.symlink_to(tmp_path / "secret")
        with pytest.raises(ValueError, match="symlink"):
            s.read_home_file(home, ".claude/.credentials.json")
        path.unlink()
        os.mkfifo(path)  # never waited on
        with pytest.raises(ValueError, match="regular"):
            s.read_home_file(home, ".claude/.credentials.json")
    else:
        path.write_bytes(b"x" * 11)
        with pytest.raises(ValueError, match="larger"):
            s.read_home_file(home, ".claude/.credentials.json", limit=10)
        assert s.read_home_file(home, ".claude/.credentials.json", limit=11) == b"x" * 11


def test_replace_home_file(scenario, tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    path = home / ".claude/.credentials.json"
    if scenario == "happy":
        path.write_text("old")
        path.chmod(0o644)
        s.replace_home_file(home, ".claude/.credentials.json", b"new")
        assert path.read_bytes() == b"new" and stat.S_IMODE(path.stat().st_mode) == 0o600
        assert sorted(p.name for p in path.parent.iterdir()) == [".credentials.json"]
        # (a file changed in place keeps its mode when asked: login give --unshadow, auth review R4)
        s.replace_home_file(home, ".claude/.credentials.json", b"newer", mode=0o644)
        assert path.read_bytes() == b"newer" and stat.S_IMODE(path.stat().st_mode) == 0o644
    elif scenario == "sad":
        outside = tmp_path / "outside"
        outside.mkdir()
        shutil.rmtree(home / ".claude")
        (home / ".claude").symlink_to(outside)  # swapped while the agent runs
        with pytest.raises(ValueError, match="symlink"):
            s.replace_home_file(home, ".claude/.credentials.json", b"tokens")
        assert list(outside.iterdir()) == []
    else:
        # A link in the file's place is replaced, its target never written.
        (tmp_path / "target").write_text("keep")
        path.symlink_to(tmp_path / "target")
        s.replace_home_file(home, ".claude/.credentials.json", b"new")
        assert not path.is_symlink() and path.read_bytes() == b"new"
        assert (tmp_path / "target").read_text() == "keep"


def sync_fixture(tmp_path, monkeypatch, store=False):
    """A source (host file or login store) and a sandbox HOME that share one login, with the state of a start."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    home = tmp_path / "home"
    host = (s.auth_store("claude") / s.AUTH_TARGETS["claude"]) if store else tmp_path / "host/.claude/.credentials.json"
    sandbox = home / ".claude/.credentials.json"
    soon = (time.time() + 3600) * 1000
    claude_credentials(host, soon)
    claude_credentials(sandbox, soon)
    return home, (host, sandbox), s.claude_writeback_state((host, sandbox)), soon


def test_claude_login_sync(scenario, tmp_path, monkeypatch):
    home, pair, state, soon = sync_fixture(tmp_path, monkeypatch, store=scenario == "happy")
    host, sandbox = pair
    later = soon + 3600 * 1000
    assert s.claude_login_sync(home, pair, state) is None  # nothing changed
    if scenario == "happy":
        # The sandbox refreshed: the store gets the new pair at once, and the record of the HOME follows.
        claude_credentials(sandbox, later, refresh="rotated-1")
        assert s.claude_login_sync(home, pair, state) == "refreshed Claude credentials written back to " \
                                                         "sandbox-ai's login store"
        assert s.claude_oauth(host)["refreshToken"] == "rotated-1"
        assert s.load_login_sync()[s.sync_key("claude", home)] == s.oauth_token_digest(s.claude_oauth(host))
        # Then another sandbox refreshed and wrote back: this one takes it over before it refreshes itself.
        claude_credentials(host, later + 1000, refresh="rotated-2")
        document = json.loads(sandbox.read_text())
        sandbox.write_text(json.dumps({**document, "mcpOAuth": {"srv": {"x": 1}}}))
        assert "took over the newer Claude login" in s.claude_login_sync(home, pair, state)
        written = json.loads(sandbox.read_text())
        assert written["claudeAiOauth"]["refreshToken"] == "rotated-2" and written["mcpOAuth"] == {"srv": {"x": 1}}
        assert stat.S_IMODE(sandbox.stat().st_mode) == 0o600
        assert s.claude_login_sync(home, pair, state) is None  # in step again
    elif scenario == "sad":
        # Implausible (a year ahead) or not newer than the source: never written back, and not pushed over either.
        claude_credentials(sandbox, (time.time() + 365 * 86400) * 1000, refresh="forged")
        assert s.claude_login_sync(home, pair, state) is None
        assert s.claude_login_sync(home, pair, state) is None
        assert s.claude_oauth(host)["refreshToken"] == "refresh-fixture"
        claude_credentials(sandbox, soon - 1000, refresh="older")
        assert s.claude_login_sync(home, pair, state) is None
        assert s.claude_oauth(host)["refreshToken"] == "refresh-fixture"
        # A source without a login never gets one; a source that lost its login is left alone.
        empty = {"host": None, "host_login": False, "tokens": None}
        claude_credentials(sandbox, later, refresh="rotated")
        assert s.claude_login_sync(home, pair, empty) is None
        host.write_text("{}")
        assert s.claude_login_sync(home, pair, state) is None and host.read_text() == "{}"
    else:
        # Both refreshed (a new login on the host during the run): the source wins and goes into the sandbox.
        claude_credentials(sandbox, later, refresh="rotated")
        claude_credentials(host, soon, refresh="host-relogin")
        assert "changed during the run; kept that one" in s.claude_login_sync(home, pair, state)
        assert s.claude_oauth(host)["refreshToken"] == "host-relogin"
        assert s.claude_oauth(sandbox)["refreshToken"] == "host-relogin"
        # The agent swapped ~/.claude for a link to a host directory: nothing is read or written through it.
        outside = tmp_path / "outside"
        outside.mkdir()
        claude_credentials(outside / ".credentials.json", later + 5000, refresh="host-secret")
        shutil.rmtree(home / ".claude")
        (home / ".claude").symlink_to(outside)
        claude_credentials(host, soon, refresh="host-again")
        assert s.claude_login_sync(home, pair, state) is None
        assert s.claude_oauth(host)["refreshToken"] == "host-again"
        assert s.claude_oauth(outside / ".credentials.json")["refreshToken"] == "host-secret"


def test_watch_claude_login(scenario, tmp_path, monkeypatch):
    home, pair, state, soon = sync_fixture(tmp_path, monkeypatch)
    host, sandbox = pair
    stop = threading.Event()
    calls = []
    real = s.claude_login_sync

    def counting(*args):
        calls.append(1)
        if scenario == "sad":
            raise OSError("disk full")
        return real(*args)
    monkeypatch.setattr(s, "claude_login_sync", counting)
    watcher = threading.Thread(target=s.watch_claude_login, args=(home, pair, state, stop, 0.01))
    watcher.start()
    try:
        deadline = time.monotonic() + 10
        while not calls and time.monotonic() < deadline:
            time.sleep(0.01)
        if scenario == "happy":
            claude_credentials(sandbox, soon + 1000, refresh="rotated")
            deadline = time.monotonic() + 10  # its own: a loaded machine may have used up the first one
            while s.claude_oauth(host)["refreshToken"] != "rotated" and time.monotonic() < deadline:
                time.sleep(0.01)
            assert s.claude_oauth(host)["refreshToken"] == "rotated"
        elif scenario == "edge":
            # Nothing changes: one look at the files, then lstat only.
            time.sleep(0.2)
            assert len(calls) == 1
    finally:
        stop.set()
        watcher.join(10)
    assert not watcher.is_alive()
    if scenario == "happy":
        assert state["notes"] == ["refreshed Claude credentials written back to the host"]
    elif scenario == "sad":
        # Errors never end the watcher or the run; each is said once the run is over.
        assert set(state["notes"]) == {"could not sync the Claude login during the run: disk full"}
        assert len(calls) == 1
    else:
        assert state["notes"] == []


class ProfileServer:
    """Anthropic's profile endpoint on 127.0.0.1: REPLIES[path] is (status, body bytes, extra headers); every request
    is kept as (path, headers)."""

    def __init__(self, replies):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        self.requests = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                server.requests.append((self.path, dict(self.headers)))
                status, body, headers = replies.get(self.path, (404, b"", {}))
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value.replace("PORT", str(server.port)))
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def test_claude_profile_account(scenario, monkeypatch):
    for name in ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    profile = json.dumps({"account": {"uuid": "acc-1", "email": "a@example.org"},
                          "organization": {"uuid": "org-1"}}).encode()
    replies = {"/ok": (200, profile, {}), "/refused": (401, b'{"error": "invalid"}', {}),
               "/forbidden": (403, b"", {}), "/busy": (429, b"", {}), "/broken": (500, b"", {}),
               "/moved": (302, b"", {"Location": "http://127.0.0.1:PORT/stolen"}), "/stolen": (200, profile, {}),
               "/no-org": (200, json.dumps({"account": {"uuid": "acc-1"}}).encode(), {}),
               "/not-json": (200, b"<html>", {}), "/list": (200, b"[]", {}),
               "/huge": (200, b" " * (s.CLAUDE_PROFILE_LIMIT + 1), {})}
    server = ProfileServer(replies)
    token = "fixture-oauth-access-secret"

    def ask(path):
        monkeypatch.setattr(s, "CLAUDE_PROFILE_URL", f"http://127.0.0.1:{server.port}{path}")
        return REAL_PROFILE_ACCOUNT(token, timeout=5)
    real_url = s.CLAUDE_PROFILE_URL
    try:
        if scenario == "happy":
            # The real endpoint, as Claude Code asks it: https, Anthropic's API host.
            assert real_url == "https://api.anthropic.com/api/oauth/profile"
            assert ask("/ok") == ("acc-1", "org-1")
            path, headers = server.requests[-1]
            assert headers["Authorization"] == "Bearer " + token and headers["Content-Type"] == "application/json"
            assert headers["User-Agent"].startswith("sandbox-ai/")
        elif scenario == "sad":
            assert ask("/refused") is None and ask("/forbidden") is None  # the token is refused: known
            for path in ("/busy", "/broken", "/moved"):  # could not be asked: nothing known
                with pytest.raises(OSError) as raised:
                    ask(path)
                assert token not in str(raised.value)
            # A redirect is not followed: the token never reaches another address.
            assert not any(path == "/stolen" for path, _ in server.requests)
            server.close()
            with pytest.raises(OSError) as raised:
                ask("/ok")  # nobody listens any more
            assert token not in str(raised.value) and raised.value.__cause__ is None
        else:
            assert ask("/no-org") is None and ask("/list") is None and ask("/huge") is None
            with pytest.raises(OSError):
                ask("/not-json")
    finally:
        if scenario != "sad":
            server.close()


def test_claude_account_file(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    home = Path.home()
    if scenario == "happy":
        store = s.auth_store("claude")
        assert s.claude_account_file(store / s.AUTH_TARGETS["claude"]) == store / ".claude.json"
    elif scenario == "sad":
        # The default installation: ~/.claude.json next to ~/.claude, also when it does not exist.
        assert s.claude_account_file(home / ".claude/.credentials.json") == home / ".claude.json"
    else:
        custom = tmp_path / "custom"
        custom.mkdir()
        (custom / ".claude.json").write_text("{}")
        assert s.claude_account_file(custom / ".credentials.json") == custom / ".claude.json"


def test_claude_file_account(scenario, tmp_path):
    path = tmp_path / ".claude.json"
    if scenario == "happy":
        path.write_text(json.dumps({"oauthAccount": {"accountUuid": "acc", "organizationUuid": "org",
                                                     "emailAddress": "a@example.org"}, "projects": {}}))
        assert s.claude_file_account(path) == ("acc", "org")
    elif scenario == "sad":
        assert s.claude_file_account(path) is None  # missing
        for content in ("not json", "[]", json.dumps({"projects": {}}), json.dumps({"oauthAccount": "acc"})):
            path.write_text(content)
            assert s.claude_file_account(path) is None
    else:
        for account in ({"accountUuid": "acc"}, {"accountUuid": "acc", "organizationUuid": ""},
                        {"accountUuid": 1, "organizationUuid": "org"}):
            path.write_text(json.dumps({"oauthAccount": account}))
            assert s.claude_file_account(path) is None


def test_claude_token_account(scenario, monkeypatch):
    asked = []

    def lookup(token, timeout=None):
        asked.append(token)
        if token == "unreachable":
            raise OSError("network is unreachable")
        return None if token == "refused" else ("acc-" + token, "org")
    monkeypatch.setattr(s, "claude_profile_account", lookup)
    state = {}
    if scenario == "happy":
        token = {"accessToken": "secret-access"}
        assert s.claude_token_account(state, token) == ("acc-secret-access", "org")
        assert s.claude_token_account(state, token) == ("acc-secret-access", "org")
        assert asked == ["secret-access"]  # once per token
        assert list(state["accounts"]) == [hashlib.sha256(b"secret-access").hexdigest()]  # kept under its digest
    elif scenario == "sad":
        assert s.claude_token_account(state, {"accessToken": "unreachable"}) == "failed"
        assert state["account_retry"] > time.monotonic() + s.CLAUDE_ACCOUNT_RETRY - 5
        # Within the minute nobody is asked, whatever the token; the end of a run asks anyway.
        assert s.claude_token_account(state, {"accessToken": "a"}) == "later" and asked == ["unreachable"]
        assert s.claude_token_account(state, {"accessToken": "a"}, final=True) == ("acc-a", "org")
        assert state["account_retry"] is None
    else:
        assert s.claude_token_account(state, {"accessToken": "refused"}) is False
        assert s.claude_token_account(state, {"accessToken": "refused"}) is False and asked == ["refused"]
        for number in range(70):  # the cache stays small
            s.claude_token_account(state, {"accessToken": f"t{number}"})
        assert len(state["accounts"]) <= 64


def test_claude_same_account(scenario, tmp_path, monkeypatch):
    accounts = {"host-access": ("acc", "org"), "box-access": ("acc", "org"), "other-access": ("evil", "org"),
                "other-org": ("acc", "evil-org")}
    asked = []

    def lookup(token, timeout=None):
        asked.append(token)
        if token == "unreachable":
            raise OSError("down")
        return accounts.get(token)
    monkeypatch.setattr(s, "claude_profile_account", lookup)
    host = claude_credentials(tmp_path / "host/.claude/.credentials.json", (time.time() + 3600) * 1000)
    soon = (time.time() + 3600) * 1000
    source = {"accessToken": "host-access", "refreshToken": "r", "expiresAt": soon}
    box = {**source, "accessToken": "box-access"}
    if scenario == "happy":
        # The host's account from its ~/.claude.json: only the sandbox's token is asked about.
        (Path.home() / ".claude.json").write_text(json.dumps({"oauthAccount": {"accountUuid": "acc",
                                                                               "organizationUuid": "org"}}))
        assert s.claude_same_account({}, host, source, box) == "same" and asked == ["box-access"]
        # Without it: the source's own (valid) access token is asked about, once per state.
        (Path.home() / ".claude.json").unlink()
        state = {}
        assert s.claude_same_account(state, host, source, box) == "same"
        assert s.claude_same_account(state, host, source, box) == "same"
        assert asked == ["box-access", "host-access", "box-access"]
    elif scenario == "sad":
        assert s.claude_same_account({}, host, source, {**box, "accessToken": "other-access"}) == "other"
        assert s.claude_same_account({}, host, source, {**box, "accessToken": "other-org"}) == "other"
        assert s.claude_same_account({}, host, source, {**box, "accessToken": "made-up"}) == "unknown"
        # The source's access token has expired and its .claude.json names no account: cannot be checked.
        asked.clear()
        assert s.claude_same_account({}, host, {**source, "expiresAt": 1000}, box) == "unknown" and asked == []
        # Unless its account is known from before (it was the sandbox's pair, written back an idle hour ago).
        state = {}
        assert s.claude_token_account(state, source) == ("acc", "org")
        assert s.claude_same_account(state, host, {**source, "expiresAt": 1000}, box) == "same"
    else:
        state = {}
        assert s.claude_same_account(state, host, {**source, "accessToken": "unreachable"}, box) == "failed"
        assert s.claude_same_account(state, host, source, box) == "later"
        assert s.claude_same_account(state, host, source, box, final=True) == "same"
        assert s.claude_same_account({}, host, {**source, "accessToken": "made-up"}, box) == "unknown"


def test_claude_refusal_note(scenario):
    secret = "fixture-oauth-secret"
    if scenario == "happy":
        note = s.claude_refusal_note("other", "the host")
        assert note == ("the sandbox holds a Claude login of another account (or one that could not be checked): "
                        "not written back to the host; the host keeps its own login")
        assert s.claude_refusal_note("unknown", "the host") == note
    elif scenario == "sad":
        note = s.claude_refusal_note("failed", "sandbox-ai's login store")
        assert note.startswith("could not ask Anthropic") and "a minute later" in note and secret not in note
    else:
        assert s.claude_refusal_note("later", "the host", retry=False) == (
            "could not ask Anthropic which account the sandbox's Claude login belongs to: not written back to the host")


def test_claude_sync_notes(scenario):
    if scenario == "happy":
        assert s.claude_sync_notes({"notes": ["a", "b", "a"]}) == ["a (2 times during the run)", "b (during the run)"]
    elif scenario == "sad":
        assert s.claude_sync_notes(None) == [] and s.claude_sync_notes({}) == []
    else:
        assert s.claude_sync_notes({"notes": []}) == []

def test_sandbox_digest(scenario, tmp_path):
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    if scenario == "happy":
        (home / ".codex/auth.json").write_text("{}")
        assert s.sandbox_digest(home, ".codex/auth.json") == hashlib.sha256(b"{}").hexdigest()
    elif scenario == "sad":
        assert s.sandbox_digest(home, ".codex/auth.json") is None
    else:
        (tmp_path / "x").write_text("{}")
        (home / ".codex/auth.json").symlink_to(tmp_path / "x")
        assert s.sandbox_digest(home, ".codex/auth.json") is None


def test_write_private_file(scenario, tmp_path):
    path = tmp_path / "f.json"
    if scenario == "sad":
        path.symlink_to(tmp_path / "target")
        with pytest.raises(ValueError, match="symlink"):
            s.write_private_file(path, b"x")
        assert not (tmp_path / "target").exists()
        return
    if scenario == "edge":
        path.write_text("old")
        path.chmod(0o644)
    s.write_private_file(path, b"new")
    assert path.read_bytes() == b"new" and stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not list(tmp_path.glob(".auth-*"))  # no temporary file left


def test_login_state(scenario, monkeypatch):
    host = Path.home() / ".claude/.credentials.json"
    if scenario == "happy":
        claude_credentials(host, 4102444800000)
        assert s.login_state("claude") == ("host", None)
        claude_credentials(s.auth_store("claude") / ".claude/.credentials.json", 4102444800000)
        assert s.login_state("claude") == ("store", None)
    elif scenario == "sad":
        assert s.login_state("claude") == ("host", "missing") and s.login_state("codex") == ("host", "missing")
        store_codex_login()
        assert s.login_state("codex") == ("store", None)
    else:
        host.parent.mkdir(parents=True)
        login = {"accessToken": "a", "refreshToken": "r", "expiresAt": 1000, "refreshTokenExpiresAt": 2000}
        host.write_text(json.dumps({"claudeAiOauth": login}))
        assert s.login_state("claude") == ("host", "expired")


def test_check_login(scenario, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(s.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(s.sys.stdout, "isatty", lambda: True, raising=False)
    host = Path.home() / ".claude/.credentials.json"
    login = Mock(return_value=0)
    monkeypatch.setattr(s, "load_login_module", lambda: Mock(login=login))
    if scenario == "happy":
        claude_credentials(host, 4102444800000)
        s.check_login(s.parse_args(["claude"]))
        assert capsys.readouterr().err == "" and not login.called
        # Missing: a hint only, no question.
        s.check_login(s.parse_args(["codex"]))
        assert "sandbox-ai login codex" in capsys.readouterr().err and not login.called
        s.check_login(s.parse_args(["pi"]))
        assert "sandbox-ai login pi" in capsys.readouterr().err
        # Pi with its model from --api-key: its own login is not needed, nothing to say.
        s.check_login(s.parse_args(["pi", "--api-key", "api.anthropic.com=ANTHROPIC_API_KEY"]))
        assert capsys.readouterr().err == "" and not login.called
        return
    host.parent.mkdir(parents=True)
    expired = {"accessToken": "a", "refreshToken": "r", "expiresAt": 1000, "refreshTokenExpiresAt": 2000}
    host.write_text(json.dumps({"claudeAiOauth": expired}))
    if scenario == "sad":
        # Expired in a terminal: the user is asked and the login runs inside a sandbox.
        monkeypatch.setattr("builtins.input", lambda prompt: "")
        s.check_login(s.parse_args(["claude", "--backend", "bwrap"]))
        assert login.call_args[0] == ("claude", ["--backend", "bwrap"])
        login.return_value = 1
        # (failed: offered again - no answer here, so not - and the start goes on: the agent asks itself; R11)
        monkeypatch.setattr(s.FIXES, "step_asked", lambda *args, **kwargs: False)
        s.check_login(s.parse_args(["claude"]))
        assert "asks for its login itself" in capsys.readouterr().err
    else:
        # No question without a terminal, for --no-auth, dry runs or a HOME that has a login.
        monkeypatch.setattr("builtins.input", Mock(side_effect=AssertionError("asked")))
        for args in (["claude", "--no-auth"], ["claude", "--dry-run"]):
            s.check_login(s.parse_args(args))
        state = tmp_path / "state"
        claude_credentials(state / ".claude/.credentials.json", 4102444800000)
        s.check_login(s.parse_args(["claude", "--state-dir", str(state)]))
        monkeypatch.setattr(s.sys.stdin, "isatty", lambda: False, raising=False)
        s.check_login(s.parse_args(["claude"]))
        assert "expired claude login" in capsys.readouterr().err and not login.called


def test_load_login_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_login_module()
    else:
        module = s.load_login_module()
        assert callable(module.login) and module.LOGIN_ARGS["claude"] == ["auth", "login"]
        if scenario == "edge":
            assert s.load_login_module() is not module


def test_interactive_args(scenario):
    if scenario == "happy":
        assert s.interactive_args("claude", []) and s.interactive_args("claude", ["--model", "opus", "--continue"])
        assert s.interactive_args("codex", ["-m", "gpt-5", "--search"])
    elif scenario == "sad":
        for agent, args in (("claude", ["-p", "x"]), ("claude", ["--version"]), ("claude", ["mcp", "list"]),
                            ("codex", ["exec", "x"]), ("codex", ["login", "status"]), ("opencode", ["run", "x"]),
                            ("opencode", ["models"])):
            assert not s.interactive_args(agent, args), (agent, args)
    else:
        # An option we do not know, followed by a word: that word may be a subcommand; no tmux.
        assert not s.interactive_args("claude", ["--unknown", "value"])
        assert not s.interactive_args("claude", ["first message"])


def store_codex_login(refresh="r1", account="acct-1", tokens=None, **extra):
    path = s.auth_store("codex") / ".codex/auth.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"OPENAI_API_KEY": None, "tokens": tokens or {
        "id_token": "i", "access_token": "a", "refresh_token": refresh, "account_id": account},
                                "last_refresh": "t0", **extra}))
    return path


def test_login_document_ok(scenario):
    if scenario == "happy":
        assert s.login_document_ok("codex", {"tokens": {"access_token": "a", "refresh_token": "r", "account_id": "x"}})
        assert s.login_document_ok("codex", {"OPENAI_API_KEY": "sk-1"})
        assert s.login_document_ok("opencode", {"anthropic": {"type": "oauth", "refresh": "r"}})
    elif scenario == "sad":
        for agent, document in (("codex", {"x": 1}), ("codex", []), ("opencode", {}), ("opencode", {"a": "b"}),
                                ("codex", {"tokens": {"refresh_token": "r"}})):
            assert not s.login_document_ok(agent, document)
    else:
        assert not s.login_document_ok("codex", {"OPENAI_API_KEY": ""})


def test_stored_document(scenario, tmp_path):
    path = tmp_path / "auth.json"
    if scenario == "happy":
        path.write_text('{"OPENAI_API_KEY": "sk"}')
        assert s.stored_document("codex", path) == {"OPENAI_API_KEY": "sk"}
    elif scenario == "sad":
        path.write_text("{broken")
        assert s.stored_document("codex", path) is None
        assert s.stored_document("codex", tmp_path / "missing") is None
    else:
        (tmp_path / "real").write_text('{"OPENAI_API_KEY": "sk"}')
        path.symlink_to(tmp_path / "real")
        assert s.stored_document("codex", path) is None


def test_merge_refreshed(scenario, monkeypatch, tmp_path):
    import codex_jwt_rig as rig  # (self-made keys and a fake issuer: tests/test_codex_writeback_verify.py has the rest)
    stored = {"OPENAI_API_KEY": None, "last_refresh": "t0",
              "tokens": {"id_token": "i", "access_token": "a", "refresh_token": "r1", "account_id": "acct"}}
    if scenario == "happy":
        with rig.Issuer(monkeypatch, tmp_path) as issuer:  # a refresh OpenAI signed, of the stored account
            signed = {"OPENAI_API_KEY": None, "last_refresh": "t0", "tokens": issuer.tokens(refresh="r1", exp=1000)}
            sandbox = {"OPENAI_API_KEY": None, "last_refresh": "t1", "tokens": issuer.tokens(refresh="r2", exp=2000)}
            said = []
            merged = s.merge_refreshed("codex", signed, sandbox, said.append)
            # (r2 was redeemed on the host: what is taken is the issuer's answer, of the same account)
            assert merged["tokens"]["refresh_token"] == "fresh-1-acct" and merged["last_refresh"] == "t1" and said == []
            assert json.loads(s.sandbox_with_tokens("codex", merged, sandbox))["tokens"] == merged["tokens"]
            # (the same refresh with tokens that carry no signature: the stored login stays, one line says why)
            planted = {"OPENAI_API_KEY": None, "last_refresh": "t1",
                       "tokens": {"id_token": "i2", "access_token": "a2", "refresh_token": "r2", "account_id": "acct"}}
            assert s.merge_refreshed("codex", signed, planted, said.append) is None and len(said) == 1
        oc = {"anthropic": {"type": "oauth", "refresh": "r1", "access": "a1", "expires": 1, "accountId": "x"}}
        new = {"anthropic": {"type": "oauth", "refresh": "r2", "access": "a2", "expires": 2, "accountId": "x"}}
        assert s.merge_refreshed("opencode", oc, new)["anthropic"]["refresh"] == "r2"
    elif scenario == "sad":
        # Review finding: the agent must not plant an API key or another account for every later sandbox.
        planted = {"OPENAI_API_KEY": "sk-attacker", "x": 1,
                   "tokens": {"access_token": "evil", "refresh_token": "evil", "account_id": "attacker"}}
        assert s.merge_refreshed("codex", stored, planted) is None
        assert s.merge_refreshed("codex", stored, {"OPENAI_API_KEY": "sk-attacker", "tokens": stored["tokens"]}) is None
        oc = {"openai": {"type": "api", "key": "sk-real"}}
        assert s.merge_refreshed("opencode", oc, {"openai": {"type": "api", "key": "sk-evil"},
                                                  "evil": {"type": "api", "key": "x"}}) is None
        assert s.merge_refreshed("codex", stored, "not a dict") is None
    else:
        assert s.merge_refreshed("codex", stored, json.loads(json.dumps(stored))) is None  # nothing new
        assert s.merge_refreshed("codex", {"OPENAI_API_KEY": "sk"}, {"OPENAI_API_KEY": "sk2"}) is None


def test_sandbox_with_tokens(scenario):
    sandbox = {"OPENAI_API_KEY": None, "last_refresh": "t1", "x": 1,
               "tokens": {"id_token": "i", "access_token": "a", "refresh_token": "r2", "account_id": "acct"}}
    merged = {"OPENAI_API_KEY": None, "last_refresh": "t1",
              "tokens": {"id_token": "i3", "access_token": "a3", "refresh_token": "r3", "account_id": "acct"}}
    if scenario == "happy":  # the sandbox's own document with the redeemed tokens
        given = json.loads(s.sandbox_with_tokens("codex", merged, sandbox))
        assert given["tokens"] == merged["tokens"] and given["x"] == 1 and given["last_refresh"] == "t1"
    elif scenario == "sad":
        assert s.sandbox_with_tokens("codex", merged, "not a dict") is None
        assert s.sandbox_with_tokens("codex", merged, {"OPENAI_API_KEY": "sk"}) is None
        assert s.sandbox_with_tokens("opencode", merged, sandbox) is None
    else:  # nothing redeemed: the sandbox has what is stored
        assert s.sandbox_with_tokens("codex", {**sandbox, "tokens": dict(sandbox["tokens"])}, sandbox) is None


def test_login_sync_store(scenario, monkeypatch, tmp_path):
    if scenario == "edge":
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "st"))
        assert s.login_sync_store() == tmp_path / "st/sandbox-ai/login-sync.json"
    else:
        assert s.login_sync_store() == Path.home() / ".local/state/sandbox-ai/login-sync.json"


def test_load_login_sync(scenario):
    store = s.login_sync_store()
    if scenario == "sad":
        assert s.load_login_sync() == {}
        return
    store.parent.mkdir(parents=True)
    store.write_text('{"claude:/x": "d"}' if scenario == "happy" else "[1]")
    assert s.load_login_sync() == ({"claude:/x": "d"} if scenario == "happy" else {})


def test_sync_key(scenario, tmp_path):
    home = tmp_path / {"happy": "h", "sad": "x/../h", "edge": "a:b"}[scenario]
    assert s.sync_key("codex", home) == f"codex:{home.resolve()}"


def test_remember_sync(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    if scenario == "sad":
        s.remember_sync("claude", home, None)  # nothing to forget: no file is created
        assert not s.login_sync_store().exists()
        return
    s.remember_sync("claude", home, "d1")
    assert s.load_login_sync() == {s.sync_key("claude", home): "d1"}
    if scenario == "happy":
        s.remember_sync("claude", home, None)
        assert s.load_login_sync() == {}
    else:
        # Entries of HOMEs that no longer exist are dropped.
        shutil.rmtree(home)
        other = tmp_path / "other"
        other.mkdir()
        s.remember_sync("codex", other, "d2")
        assert s.load_login_sync() == {s.sync_key("codex", other): "d2"}


def test_remember_sync_locked(scenario, tmp_path):
    homes = [tmp_path / f"home{i}" for i in range(12)]
    for home in homes:
        home.mkdir()
    store = s.login_sync_store()
    store.parent.mkdir(parents=True, exist_ok=True)
    if scenario == "happy":
        s.remember_sync_locked("claude", homes[0], "d0", store)
        assert s.load_login_sync() == {s.sync_key("claude", homes[0]): "d0"}
    elif scenario == "sad":
        # A store that cannot be written: nothing is left behind (no .login-sync-* leftovers).
        store.parent.chmod(0o500)
        try:
            s.remember_sync_locked("claude", homes[0], "d0", store)
        finally:
            store.parent.chmod(0o700)
        assert not list(store.parent.glob(".login-sync-*"))
    else:
        # Runs starting and ending at once: every HOME's entry is kept (remember_sync takes the lock).
        threads = [threading.Thread(target=s.remember_sync, args=("claude", home, f"d{i}"))
                   for i, home in enumerate(homes)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert s.load_login_sync() == {s.sync_key("claude", home): f"d{i}" for i, home in enumerate(homes)}


def test_claude_recover_writeback_never_after_an_unshared_run(tmp_path):
    """Review finding: a --no-auth run on the HOME (another account) must not be taken for a missed
    write-back on the next start."""
    home, host = tmp_path / "home", Path.home() / ".claude/.credentials.json"
    soon = (time.time() + 3600) * 1000
    claude_credentials(host, soon)
    a = s.parse_args(["claude", "--state-dir", str(home)])
    home.mkdir(mode=0o700)
    s.prepare_home(a, home)
    assert s.sync_key("claude", home) in s.load_login_sync()
    s.prepare_home(s.parse_args(["claude", "--no-auth", "--state-dir", str(home)]), home)
    assert s.sync_key("claude", home) not in s.load_login_sync()
    claude_credentials(home / ".claude/.credentials.json", soon + 3600_000, refresh="other-account")
    s.prepare_home(a, home)
    assert json.loads(host.read_text())["claudeAiOauth"]["refreshToken"] == "refresh-fixture"


def test_store_writeback_state(scenario, tmp_path):
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    a = s.parse_args(["codex"])
    if scenario == "sad":
        assert s.store_writeback_state(a, home) is None  # no stored login
        return
    source = store_codex_login()
    if scenario == "happy":
        shutil.copy(source, home / ".codex/auth.json")
        before = s.store_writeback_state(a, home)
        assert before["source"] == source and before["store"] == before["sandbox"]
        assert s.store_writeback_state(s.parse_args(["codex", "--no-auth"]), home) is None
    else:
        # A persistent HOME with a login of its own never writes it into the store.
        (home / ".codex/auth.json").write_text('{"tokens": {"refresh_token": "own"}}')
        assert s.store_writeback_state(a, home) is None


@pytest.fixture
def fake_issuer(monkeypatch, tmp_path):
    """OpenAI's signing keys as a refreshed Codex login is checked against them: a local fake issuer (tests/codex_jwt_rig.py)."""
    import codex_jwt_rig as rig
    with rig.Issuer(monkeypatch, tmp_path / "issuer") as issuer:
        yield issuer


def test_store_writeback(scenario, tmp_path, fake_issuer):
    issuer = fake_issuer
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    source = store_codex_login(tokens=issuer.tokens(account="acct-1", refresh="r1", exp=1000))
    shutil.copy(source, home / ".codex/auth.json")
    a = s.parse_args(["codex"])
    before = s.store_writeback_state(a, home)
    refreshed = json.loads(source.read_text())
    refreshed["tokens"] = issuer.tokens(account="acct-1", refresh="r2", exp=2000)
    if scenario == "happy":
        assert s.store_writeback(home, a, before) is None  # unchanged
        (home / ".codex/auth.json").write_text(json.dumps(refreshed))
        assert "written back" in s.store_writeback(home, a, before)
        # (the host redeemed r2: the store and the sandbox's own login hold the issuer's fresh tokens)
        fresh = json.loads(source.read_text())["tokens"]
        assert fresh["refresh_token"].startswith("fresh-") and fresh["account_id"] == "acct-1"
        assert json.loads((home / ".codex/auth.json").read_text())["tokens"] == fresh
        assert stat.S_IMODE(source.stat().st_mode) == 0o600
    elif scenario == "sad":
        # Review finding: a planted API key or another account never reaches the store.
        (home / ".codex/auth.json").write_text('{"OPENAI_API_KEY": "sk-attacker", "x": 1}')
        assert s.store_writeback(home, a, before) is None
        assert "sk-attacker" not in source.read_text() and s.store_login("codex")
        store_codex_login(refresh="other-run")
        (home / ".codex/auth.json").write_text(json.dumps(refreshed))
        assert "kept the stored one" in s.store_writeback(home, a, before)
        assert "other-run" in source.read_text()
    else:
        shutil.rmtree(home / ".codex")
        (home / ".codex").symlink_to(tmp_path)
        with pytest.raises(ValueError, match="symlink"):
            s.store_writeback(home, a, before)


def test_sync_store_login(scenario, tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    a = s.parse_args(["codex", "--state-dir", str(home)])
    if scenario == "sad":
        s.sync_store_login(a, home)  # no stored login: nothing recorded
        assert s.load_login_sync() == {}
        return
    store_codex_login()
    s.prepare_home(a, home)  # copied from the store and recorded
    assert s.load_login_sync()[s.sync_key("codex", home)] == s.credential_digest(s.auth_store("codex") / ".codex/auth.json")
    if scenario == "happy":
        # Another sandbox refreshed into the store: this HOME's tokens are used up, take over the new ones.
        store_codex_login(refresh="r2")
        s.sync_store_login(a, home)
        assert json.loads((home / ".codex/auth.json").read_text())["tokens"]["refresh_token"] == "r2"
        assert "took over the newer stored login" in capsys.readouterr().err
    else:
        # The HOME changed its login itself: kept, and no longer followed.
        (home / ".codex/auth.json").write_text('{"OPENAI_API_KEY": "sk-own"}')
        store_codex_login(refresh="r2")
        s.sync_store_login(a, home)
        assert "sk-own" in (home / ".codex/auth.json").read_text()
        assert s.sync_key("codex", home) not in s.load_login_sync()


def test_check_login_prompt_keys(scenario, monkeypatch, capsys):
    """Review finding: Ctrl-D or Ctrl-C at the question gave a traceback; commands that print and exit
    are never asked."""
    monkeypatch.setattr(s.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(s.sys.stdout, "isatty", lambda: True, raising=False)
    host = Path.home() / ".claude/.credentials.json"
    host.parent.mkdir(parents=True)
    host.write_text(json.dumps({"claudeAiOauth": {"accessToken": "a", "refreshToken": "r", "expiresAt": 1000,
                                                  "refreshTokenExpiresAt": 2000}}))
    login = Mock(return_value=0)
    monkeypatch.setattr(s, "load_login_module", lambda: Mock(login=login))
    if scenario == "happy":
        monkeypatch.setattr("builtins.input", Mock(side_effect=EOFError))
        s.check_login(s.parse_args(["claude"]))  # Ctrl-D: no, start anyway with the hint
        assert "sandbox-ai login claude" in capsys.readouterr().err
    elif scenario == "sad":
        monkeypatch.setattr("builtins.input", Mock(side_effect=KeyboardInterrupt))
        with pytest.raises(SystemExit) as exc:
            s.check_login(s.parse_args(["claude"]))
        assert exc.value.code == 130
    else:
        monkeypatch.setattr("builtins.input", Mock(side_effect=AssertionError("asked")))
        s.check_login(s.parse_args(["claude", "--", "-p", "task"]))
    assert not login.called


# --- kits, project memory and plugins ---------------------------------------------------------------

def make_kit(root, files):
    """Files below ROOT from {relative path: text}; returns ROOT."""
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def kit_args(tmp_path, agent="claude", *options):
    a = s.parse_args([agent, "--workspace", str(tmp_path / "work"), "--no-auth", *options])
    s.validate(a)
    return a


def data_home():
    return Path(os.environ["HOME"]) / ".local/share/sandbox-ai"


def test_load_kits_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_kits_module()
    else:
        module = s.load_kits_module()
        assert module.LAYOUT["claude"]["skills"] == ".claude/skills" and callable(module.scan)
        if scenario == "edge":
            assert s.load_kits_module() is not module


def test_load_privacy_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "_privacy_module", None)
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_privacy_module()
    else:
        module = s.load_privacy_module()
        assert callable(module.scan_repository) and module.builtin_rules().patterns
        if scenario == "edge":
            assert s.load_privacy_module() is module  # loaded once: a start asked for it ten times


def test_privacy_hooks_apply(scenario, tmp_path):
    if scenario == "happy":
        assert s.privacy_hooks_apply(s.parse_args(["claude", "--workspace", str(tmp_path)]))
    elif scenario == "sad":
        assert not s.privacy_hooks_apply(s.parse_args(["claude", "--workspace", str(tmp_path),
                                                       "--privacy-check", "off"]))
    else:
        # Probes and MCP servers commit nothing.
        assert not s.privacy_hooks_apply(s.parse_args(["claude", "--workspace", str(tmp_path), "--probe"]))
        assert s.privacy_hooks_apply(s.parse_args(["claude", "--workspace", str(tmp_path),
                                                   "--privacy-check", "always"]))


def test_privacy_rules_dir(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    if scenario == "happy":
        rules = tmp_path / "rules"
        args = s.parse_args(["claude", "--workspace", str(tmp_path / "w"), "--privacy-rules", str(rules)])
        assert s.privacy_rules_dir(args) == rules
    elif scenario == "sad":
        assert s.privacy_rules_dir(s.parse_args(["claude", "--workspace", str(tmp_path / "w")])) is None
    else:
        default = tmp_path / "config" / "sandbox-ai" / "privacy"
        default.mkdir(parents=True)
        assert s.privacy_rules_dir(s.parse_args(["claude", "--workspace", str(tmp_path / "w")])) == default
        # Rules the agent could change or read would be no rules: inside a workspace you chose, given and said.
        args = s.parse_args(["claude", "--workspace", str(tmp_path / "w"), "--privacy-rules",
                             str(tmp_path / "w" / "r")])
        said = collect_warnings(monkeypatch)
        s.check_host_sources(args)
        assert any(text.startswith("--privacy-rules") and "agent can change" in text for text in said), said


def test_privacy_rules_choice(scenario, tmp_path, monkeypatch):
    """--privacy-rules, then your defaults' privacy_rules, then the built-in folder; each with where it came from."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    args = s.parse_args(["claude", "--workspace", str(tmp_path / "w")])
    if scenario == "happy":
        args.privacy_rules_default = str(tmp_path / "mine")
        assert s.privacy_rules_choice(args) == (tmp_path / "mine", "defaults privacy_rules")
        given = s.parse_args(["claude", "--workspace", str(tmp_path / "w"), "--privacy-rules", str(tmp_path / "o")])
        given.privacy_rules_default = str(tmp_path / "mine")
        assert s.privacy_rules_choice(given) == (tmp_path / "o", "--privacy-rules")  # the option wins
    elif scenario == "sad":
        assert s.privacy_rules_choice(args) == (None, "none")
        args.privacy_rules_default = "  "  # (blank: not chosen)
        assert s.privacy_rules_choice(args) == (None, "none")
    else:
        # A folder you chose that is not there is still the choice: the start then stops (fail closed), it never
        # falls back to fewer rules unsaid.
        default = tmp_path / "config" / "sandbox-ai" / "privacy"
        default.mkdir(parents=True)
        args.privacy_rules_default = str(tmp_path / "gone")
        assert s.privacy_rules_choice(args) == (tmp_path / "gone", "defaults privacy_rules")
        args.privacy_rules_default = None
        assert s.privacy_rules_choice(args) == (default, "the built-in default folder")


def test_check_rules_readable(scenario, tmp_path, monkeypatch):
    """Your rules' folder in the sandbox through a read-only --mount: given, with a warning (the agent reads them)."""
    rules = tmp_path / "rules"
    (rules / "sub").mkdir(parents=True)
    said = collect_warnings(monkeypatch)
    if scenario == "happy":
        (tmp_path / "elsewhere").mkdir()
        args = s.parse_args(["claude", "--workspace", str(tmp_path / "w"), "--privacy-rules", str(rules),
                             "--mount", f"{tmp_path / 'elsewhere'}:/mnt/x:ro"])
        assert s.check_rules_readable(args) is None and not said
    elif scenario == "sad":
        args = s.parse_args(["claude", "--workspace", str(tmp_path / "w"), "--privacy-rules", str(rules),
                             "--mount", f"{tmp_path}:/mnt/x:ro"])
        text = s.check_rules_readable(args)
        assert text and "agent can read" in text and said == [text]
        assert "--privacy-rules" in text and not any(c in text for c in "\n\r")
    else:
        # A mount below the folder shows part of it; with the check off nothing reads the rules.
        args = s.parse_args(["claude", "--workspace", str(tmp_path / "w"), "--privacy-rules", str(rules),
                             "--mount", f"{rules / 'sub'}:/mnt/x:ro"])
        assert s.check_rules_readable(args)
        args.privacy_check = "off"
        assert s.check_rules_readable(args) is None


def test_privacy_context(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("CONTRACT_GIT", GIT_TOKEN)
    options = {"happy": ["--allow-tcp", "192.168.50.10:1234", "--git-token-env",
                         "http://alice@localhost:3080=CONTRACT_GIT"],
               "sad": [], "edge": ["--allow-tcp", "[fd00::5]:11434"]}[scenario]
    context = s.privacy_context(s.parse_args(["claude", "--workspace", str(tmp_path), *options]))
    assert str(Path.home()) in context["homes"]
    if scenario == "happy":
        assert context["addresses"] == ["192.168.50.10"]
        assert context["servers"] == [{"host": "localhost", "port": 3080, "user": "alice"}]
        assert context["tokens"] == [GIT_TOKEN]
    elif scenario == "sad":
        assert context["addresses"] == context["servers"] == context["tokens"] == []
    else:
        assert context["addresses"] == ["fd00::5"]


def test_privacy_workspaces(scenario, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    if scenario == "happy":
        args = s.parse_args(["claude", "--workspace", f"{first},{second}"])
        assert s.privacy_workspaces(args) == [(first, "first"), (second, "second")]
    elif scenario == "sad":
        # A read-only workspace cannot have changed.
        assert s.privacy_workspaces(s.parse_args(["claude", "--workspace", str(first), "--workspace-ro"])) == []
    else:
        (tmp_path / "link").symlink_to(first)
        assert s.privacy_workspaces(s.parse_args(["claude", "--workspace", str(tmp_path / "link")])) == \
            [(first.resolve(), "first")]


def test_added_workspaces_of_run(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "runs_dir", lambda: tmp_path)
    run = tmp_path / "r1"
    run.mkdir()
    args = type("A", (), {"run_id": "r1"})()
    if scenario == "happy":
        (run / "workspaces.json").write_text(json.dumps({"workspaces": [
            {"host": "/home/me/docs", "mode": "rw", "state": "removed"},
            {"host": "/home/me/docs", "mode": "rw", "state": "attached"}]}))
        assert s.added_workspaces_of_run(args) == [Path("/home/me/docs")]
    elif scenario == "sad":
        (run / "workspaces.json").write_text("{broken")
        assert s.added_workspaces_of_run(args) == []
    else:
        # Read-only ones cannot have changed; a path that is not absolute is never trusted.
        (run / "workspaces.json").write_text(json.dumps({"workspaces": [{"host": "/x", "mode": "ro"},
                                                                         {"host": "x", "mode": "rw"}, "junk"]}))
        assert s.added_workspaces_of_run(args) == []


def test_prepare_privacy(scenario, tmp_path, monkeypatch):
    workspace, session = tmp_path / "proj", tmp_path / "session"
    workspace.mkdir()
    session.mkdir()
    rules = tmp_path / "rules"
    rules.mkdir()
    options = ["claude", "--workspace", str(workspace), "--privacy-rules", str(rules)]
    if scenario == "sad":
        (rules / "proj.rules.json").write_text('{"pattern": [{"id": "x", "regex": "(", "severity": "block", '
                                               '"reason": "r"}]}')
        with pytest.raises(ValueError, match="uncompilable"):
            s.prepare_privacy(s.parse_args(options), session)
        assert s.prepare_privacy(s.parse_args([*options, "--privacy-check", "off"]), session) is None
        return
    (rules / "global.rules.json").write_text(json.dumps({"pattern": [
        {"id": "codename", "regex": r"\bbluefin\b", "severity": "block", "reason": "internal codename"}]}))
    monkeypatch.setenv("CONTRACT_GIT", GIT_TOKEN)
    check = s.prepare_privacy(s.parse_args([*options, "--git-token-env", "http://alice@localhost:3080=CONTRACT_GIT"]),
                              session)
    hook = json.loads((session / "privacy" / "hook.json").read_text())
    # Your own rules and the tokens stay on the host; the agent's hooks know the rest.
    assert "bluefin" not in json.dumps(hook) and GIT_TOKEN not in json.dumps(hook)
    ids = {p["id"] for p in hook["rules"]["pattern"]}
    assert "own-git-account" in ids
    # What only the host knows of itself (security check 2026-12-13, R1: home paths, e-mail, machine name) is not in
    # the sandbox: the proxy's push check has it.
    assert not ids & {"host-home", "git-email", "host-name"}
    assert str(Path.home()) not in json.dumps(hook)
    assert hook["own_hosts"] == ["localhost"]
    assert (session / "privacy" / "privacy.py").read_bytes() == (ROOT / "sandbox/privacy.py").read_bytes()
    if scenario == "edge" and shutil.which("git"):
        # After the run: a workspace with a public remote and an unpushed secret is reported.
        subprocess.run(["git", "init", "-q", str(workspace)], check=True)
        subprocess.run(["git", "-C", str(workspace), "remote", "add", "origin", "https://github.com/o/r.git"],
                       check=True)
        (workspace / "notes.txt").write_text("project bluefin\n")
        printed = []
        monkeypatch.setattr(sys, "stderr", Mock(write=printed.append))
        check()
        text = "".join(printed)
        assert "1 blocking" in text and "notes.txt:1 (untracked) [codename]" in text


def test_kits_apply(scenario, tmp_path):
    if scenario == "happy":
        assert s.kits_apply(s.parse_args(["claude", "--workspace", str(tmp_path)]))
    elif scenario == "sad":
        assert not s.kits_apply(s.parse_args(["claude", "--workspace", str(tmp_path), "--probe"]))
    else:
        # MCP server sandboxes run a server, not an agent: no skills, memory or plugins.
        assert not s.kits_apply(s.parse_args(["codex", "--workspace", str(tmp_path),
                                              "--mcp-socket-dir", str(tmp_path / "sock")]))


def test_kit_managed_paths(scenario, tmp_path):
    from pathlib import PurePosixPath as P
    if scenario == "happy":
        paths = s.kit_managed_paths(s.parse_args(["claude", "--workspace", str(tmp_path)]))
        assert {P(".claude/skills"), P(".claude/CLAUDE.md"), P(".claude/projects/-work/memory"),
                P(".claude/plugins/cache")} <= set(paths)
    elif scenario == "sad":
        assert s.kit_managed_paths(s.parse_args(["codex", "--workspace", str(tmp_path), "--no-default-kit",
                                                 "--no-memory", "--no-plugins"])) == []
        assert s.kit_managed_paths(s.parse_args(["codex", "--workspace", str(tmp_path), "--probe"])) == []
    else:
        # Without the default kit, a --kit still fills the agent's directories; memory alone otherwise.
        assert P(".agents/skills") in s.kit_managed_paths(
            s.parse_args(["codex", "--workspace", str(tmp_path), "--no-default-kit", "--kit", "x"]))
        assert s.kit_managed_paths(s.parse_args(["opencode", "--workspace", str(tmp_path), "--no-default-kit"])) \
            == [P(".config/opencode/AGENTS.md")]


def test_kit_plan(scenario, tmp_path):
    make_kit(data_home() / "kits/review/claude", {"skills/review/SKILL.md": "---\nname: review\n---\n",
                                                   "commands/check.md": "check"})
    if scenario == "happy":
        plan = s.kit_plan(kit_args(tmp_path, "claude", "--kit", "review"))
        # The kit's, sandbox-ai's own and those of the kits every start gets (kits.default_kits).
        assert plan["entries"]["commands"] == ["check.md"] and list(plan["entries"]) == ["skills", "commands"]
        assert {"review", "sandbox-ai", "brainstorming", "security-audit", "hallmark"} <= set(plan["entries"]["skills"])
        assert plan["memory"].startswith(str(Path(os.environ["HOME"]) / ".local/state/sandbox-ai/memory/work-"))
        assert any("created with examples on the first start" in note for note in plan["notes"])
        assert not (data_home() / "home").exists()  # planning changes nothing
    elif scenario == "sad":
        with pytest.raises(ValueError, match="--kit missing: .* does not exist .*kits for claude: bughunter, cloudflare, design-system, egm, .*, review, security-audit"):
            s.kit_plan(kit_args(tmp_path, "claude", "--kit", "missing"))
        assert s.kit_plan(kit_args(tmp_path, "claude", "--probe")) is None
    else:
        make_kit(data_home() / "kits/other/claude", {"skills/review/SKILL.md": "x"})
        with pytest.raises(ValueError, match="skill 'review' comes from both kit review and kit other"):
            s.kit_plan(kit_args(tmp_path, "claude", "--kit", "review", "--kit", "other"))
        plan = s.kit_plan(kit_args(tmp_path, "claude", "--kit", "review", "--no-memory", "--no-plugins"))
        assert plan["memory"] is None and "plugins" not in plan


def test_ensure_mount_point(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    if scenario == "happy":
        s.ensure_mount_point(home, ".claude/skills")
        assert (home / ".claude/skills").is_dir()
    elif scenario == "sad":
        (tmp_path / "elsewhere").mkdir()
        (home / ".claude").symlink_to(tmp_path / "elsewhere")
        with pytest.raises(ValueError, match="symlink"):
            s.ensure_mount_point(home, ".claude/skills")
        assert not (tmp_path / "elsewhere/skills").exists()
    else:
        (home / ".codex").mkdir()
        (home / ".codex/prompts").write_text("a file the agent left")
        with pytest.raises(ValueError, match="not a directory"):
            s.ensure_mount_point(home, ".codex/prompts")
        s.ensure_mount_point(home, ".codex")  # existing directory: fine


def plugin_store_fixture(installed=("sandcastle@sandbox-ai",), known=("sandbox-ai",)):
    store = data_home() / "plugins/claude/.claude/plugins"
    (store / "cache/sandbox-ai/sandcastle/1.0.0").mkdir(parents=True)
    (store / "marketplaces").mkdir()
    (store / "known_marketplaces.json").write_text(json.dumps(
        {name: {"source": {"source": "directory", "path": "/sandbox/marketplace"},
                "installLocation": "/sandbox/marketplace"} for name in known}))
    (store / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        plugin: [{"scope": "user", "installPath": "/root/.claude/plugins/cache/x", "version": "1.0.0"}]
        for plugin in installed}}))
    return store


def test_claude_plugins_store_with_marketplaces_only_gets_its_cache_folder(tmp_path):
    """Live check 2026-11-21: a store with a marketplace but no plugin installed yet has no cache folder; the
    sandbox started without the store's cache mounted, so `sandbox-ai plugins attach` refused it ("started without
    the plugin store") although the store was there. The start makes the empty folder (the store's own, 0700)."""
    store = plugin_store_fixture(installed=())
    shutil.rmtree(store / "cache")
    home = tmp_path / "home"
    home.mkdir()
    mounts = s.claude_plugins(home, {"sandbox-ai": {"source": "directory", "path": "/sandbox/marketplace"}}, [], [])
    assert (store / "cache").is_dir() and not (store / "cache").is_symlink()
    assert stat.S_IMODE((store / "cache").stat().st_mode) == 0o700
    assert (store / "cache", "/root/.claude/plugins/cache", "ro") in mounts
    # a link planted under the name is never followed nor replaced: nothing is mounted from it
    shutil.rmtree(store / "cache")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (store / "cache").symlink_to(elsewhere, target_is_directory=True)
    mounts = s.claude_plugins(home, {}, [], [])
    assert (store / "cache").is_symlink() and not any(dest.endswith("/cache") for _, dest, _ in mounts)
    assert list(elsewhere.iterdir()) == []


def test_claude_plugins(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    marketplace = {"sandbox-ai": {"source": "directory", "path": "/sandbox/marketplace"}}
    notes = []
    if scenario == "happy":
        store = plugin_store_fixture(installed=("sandcastle@sandbox-ai", "other@sandbox-ai"))
        mounts = s.claude_plugins(home, marketplace, ["sandcastle@sandbox-ai"], notes)
        assert mounts == [(store / "cache", "/root/.claude/plugins/cache", "ro"),
                          (store / "marketplaces", "/root/.claude/plugins/marketplaces", "ro")]
        settings = json.loads((home / ".claude/settings.json").read_text())
        # Installed for another kit, so off in this run.
        assert settings["enabledPlugins"] == {"sandcastle@sandbox-ai": True, "other@sandbox-ai": False}
        assert settings["extraKnownMarketplaces"] == {"sandbox-ai": {"source": marketplace["sandbox-ai"]}}
        known = json.loads((home / ".claude/plugins/known_marketplaces.json").read_text())
        assert known["sandbox-ai"]["autoUpdate"] is False
        assert notes == []
    elif scenario == "sad":
        # Nothing installed yet: nothing mounted or enabled, and a hint how to install.
        assert s.claude_plugins(home, marketplace, ["sandcastle@sandbox-ai"], notes) == []
        assert "sandbox-ai plugins claude" in notes[0] and "sandcastle@sandbox-ai" in notes[0]
        assert json.loads((home / ".claude/settings.json").read_text())["enabledPlugins"] == {}
    else:
        plugin_store_fixture()
        # A reused HOME whose settings are not JSON is left alone, with a note.
        (home / ".claude").mkdir()
        (home / ".claude/settings.json").write_text("{broken")
        s.claude_plugins(home, marketplace, ["sandcastle@sandbox-ai"], notes)
        assert (home / ".claude/settings.json").read_text() == "{broken"
        assert any(note.startswith("plugins not enabled") for note in notes)


def test_claude_drop_plugins(scenario, tmp_path):
    """--no-plugins after a run with plugins on the same HOME: nothing of that run enables a plugin."""
    home = tmp_path / "home"
    home.mkdir()
    marketplace = {"sandbox-ai": {"source": "directory", "path": "/sandbox/marketplace"}}
    notes = []
    if scenario == "happy":
        plugin_store_fixture()
        settings = home / ".claude/settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"model": "opus", "permissions": {"allow": ["Bash"]}}))
        s.claude_plugins(home, marketplace, ["sandcastle@sandbox-ai"], notes)
        a = kit_args(tmp_path, "claude", "--no-plugins", "--no-memory", "--state-dir", str(tmp_path / "state"))
        mounts, notes, _ = s.prepare_kits(a, home, tmp_path / "staging")
        assert not any("/root/.claude/plugins" in dest for _, dest, _ in mounts)
        assert json.loads(settings.read_text()) == {"model": "opus", "permissions": {"allow": ["Bash"]}}
        assert sorted(os.listdir(home / ".claude/plugins")) == ["cache", "marketplaces"]  # empty mount points
    elif scenario == "sad":
        # A fresh HOME gets no settings file; an unreadable one is left as it is, with a note.
        s.claude_drop_plugins(home, notes)
        assert not (home / ".claude").exists() and notes == []
        (home / ".claude").mkdir()
        (home / ".claude/settings.json").write_text("{broken")
        s.claude_drop_plugins(home, notes)
        assert (home / ".claude/settings.json").read_text() == "{broken" and "may stay enabled" in notes[0]
    else:
        # Planted symlinks are not followed: neither the settings nor the index outside the HOME change.
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "settings.json").write_text(json.dumps({"enabledPlugins": {"x@y": True}}))
        (outside / "installed_plugins.json").write_text("{}")
        (home / ".claude").mkdir()
        (home / ".claude/plugins").symlink_to(outside)
        (home / ".claude/settings.json").symlink_to(outside / "settings.json")
        with pytest.raises(ValueError, match="symlink"):
            s.claude_drop_plugins(home, notes)
        assert (outside / "installed_plugins.json").exists() and "left in place" in notes[0]
        assert json.loads((outside / "settings.json").read_text()) == {"enabledPlugins": {"x@y": True}}


def test_the_plugin_installer_keeps_the_store_s_index(tmp_path, capsys):
    """sandbox-ai plugins claude runs Claude with --no-plugins on the plugin store as its HOME: that run is there to
    write the store's index, so --no-plugins must not clear it (it did: every install step erased what the step
    before had added, so Claude no longer knew the marketplace and sandcastle was "not found")."""
    kits = s.load_kits_module()
    store_index = plugin_store_fixture()
    store = kits.plugin_store("claude")
    settings = store / ".claude/settings.json"
    settings.write_text(json.dumps({"extraKnownMarketplaces": {"sandbox-ai": {"source": {
        "source": "directory", "path": "/sandbox/marketplace"}}}}))
    store.chmod(0o700)
    work = store.parent / ".work-abc123"
    work.mkdir()
    a = s.parse_args(["claude", "--workspace", str(work), "--no-auth", "--no-config", "--no-default-kit",
                      "--no-memory", "--no-plugins", "--binary", "claude", "--state-dir", str(store)])
    s.validate(a)
    assert s.plugin_store_run(a)
    mounts, notes, _ = s.prepare_kits(a, store, tmp_path / "staging")
    assert (kits.MARKETPLACE, "/sandbox/marketplace", "ro") in mounts
    assert set(json.loads((store_index / "known_marketplaces.json").read_text())) == {"sandbox-ai"}
    assert set(json.loads((store_index / "installed_plugins.json").read_text())["plugins"]) == {"sandcastle@sandbox-ai"}
    assert "sandbox-ai" in json.loads(settings.read_text())["extraKnownMarketplaces"]
    # Its own work folder, made for this start, is used without a warning; any other existing workspace warns.
    assert work.resolve() in s.own_folders(a)
    s.prepare_workspace(work, warn=False)
    assert "exists already" not in capsys.readouterr().err
    # Another HOME with --no-plugins is no installer run; nor is the store without --no-plugins.
    other = s.parse_args(["claude", "--workspace", str(work), "--no-auth", "--no-plugins",
                          "--state-dir", str(tmp_path / "state")])
    assert not s.plugin_store_run(other)
    assert not s.plugin_store_run(s.parse_args(["claude", "--workspace", str(work), "--no-auth",
                                                "--state-dir", str(store)]))


def test_plugin_store_run(scenario, tmp_path):
    store = s.load_kits_module().plugin_store("claude")
    if scenario == "happy":
        a = s.parse_args(["claude", "--no-auth", "--no-plugins", "--state-dir", str(store)])
        assert s.plugin_store_run(a)
    elif scenario == "sad":
        # Another HOME, or the store without --no-plugins, or another agent: no installer run.
        assert not s.plugin_store_run(s.parse_args(["claude", "--no-auth", "--no-plugins", "--state-dir",
                                                    str(tmp_path / "state")]))
        assert not s.plugin_store_run(s.parse_args(["claude", "--no-auth", "--state-dir", str(store)]))
        assert not s.plugin_store_run(s.parse_args(["codex", "--no-auth", "--no-plugins", "--state-dir", str(store)]))
    else:
        # Reached through a symlink: the resolved path counts; no --state-dir at all: none.
        store.mkdir(parents=True, exist_ok=True)
        (tmp_path / "link").symlink_to(store, target_is_directory=True)
        assert s.plugin_store_run(s.parse_args(["claude", "--no-auth", "--no-plugins", "--state-dir",
                                                str(tmp_path / "link")]))
        assert not s.plugin_store_run(s.parse_args(["claude", "--no-auth", "--no-plugins"]))


def test_upstream_failure(scenario):
    """How the proxy's connection to an allowed destination failed: the host's network, never a refusal (2026-11-25)."""
    import errno as errno_module
    import socket as socket_module
    import ssl as ssl_module
    failure = s.RUNTIME.upstream_failure
    if scenario == "happy":
        assert failure(ConnectionRefusedError(errno_module.ECONNREFUSED, "refused")) == \
            {"failure": "refused", "errno": "ECONNREFUSED"}
        assert failure(socket_module.timeout("timed out")) == {"failure": "timed out", "errno": "ETIMEDOUT"}
    elif scenario == "sad":
        assert failure(ssl_module.SSLCertVerificationError("certificate verify failed")) == {"failure": "certificate"}
        assert failure(OSError(errno_module.EACCES, "denied")) == {"failure": "other", "errno": "EACCES"}
    else:
        assert failure(OSError("no errno")) == {"failure": "other"}
        assert failure(socket_module.gaierror(-2, "Name or service not known"))["failure"] == "unreachable"


def test_handshake_abandoned(scenario):
    import ssl as ssl_module
    abandoned = s.RUNTIME.handshake_abandoned
    if scenario == "happy":
        # The program went away: a reset, an EOF, a close without an alert.
        assert abandoned(ConnectionResetError(104, "Connection reset by peer"))
        assert abandoned(ssl_module.SSLEOFError(8, "EOF occurred in violation of protocol"))
        assert abandoned(ssl_module.SSLError("TLS/SSL connection has been closed (EOF)"))
    elif scenario == "sad":
        # The program refused the session CA: an alert.
        assert not abandoned(ssl_module.SSLError(1, "[SSL: TLSV1_ALERT_UNKNOWN_CA] tlsv1 alert unknown ca"))
        assert not abandoned(ssl_module.SSLError(1, "[SSL: SSLV3_ALERT_BAD_CERTIFICATE] sslv3 alert bad certificate"))
    else:
        assert not abandoned(ValueError("not a socket error")) and not abandoned(RuntimeError("x"))
        assert abandoned(BrokenPipeError(32, "Broken pipe"))


def test_prepare_kits(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    if scenario == "happy":
        a = kit_args(tmp_path, "claude")
        mounts, notes, memory = s.prepare_kits(a, home, tmp_path / "staging")
        # First start: the default kit is created from the templates, its skill mounted read-only.
        assert (data_home() / "home/claude/skills/sandbox-example/SKILL.md").is_file()
        assert ((tmp_path / "staging/skills"), "/root/.claude/skills", "ro") in mounts
        assert (s.load_kits_module().MARKETPLACE, "/sandbox/marketplace", "ro") in mounts
        assert (tmp_path / "staging/skills/sandbox-example/SKILL.md").is_file()
        assert (home / ".claude/skills").is_dir()  # the mount point
        # The memory template was taken once into the new project memory and the HOME.
        assert (home / ".claude/CLAUDE.md").read_text().startswith("# Project notes")
        assert set(memory) == {".claude/CLAUDE.md"}
        assert any(note.startswith("created the default kit") for note in notes)
        assert any(note.startswith("new project memory") for note in notes)
    elif scenario == "sad":
        make_kit(data_home() / "kits/bad/claude", {"marketplaces.json": json.dumps(
            {"marketplaces": {"x": {"source": {"source": "directory", "path": "/etc"}}}})})
        a = kit_args(tmp_path, "claude", "--kit", "bad")
        with pytest.raises(ValueError, match="directory source can only be sandbox-ai's own"):
            s.prepare_kits(a, home, tmp_path / "staging")
        assert s.prepare_kits(kit_args(tmp_path, "claude", "--probe"), home, tmp_path / "s2") == ([], [], None)
    else:
        # OpenCode: npm plugins go into OPENCODE_CONFIG_CONTENT, with a note about the npm registry.
        make_kit(data_home() / "home/opencode", {"marketplaces.json": json.dumps({"plugins": ["opencode-foo@1.2.3"]})})
        a = kit_args(tmp_path, "opencode", "--no-memory")
        mounts, notes, memory = s.prepare_kits(a, home, tmp_path / "staging")
        # Every kind of its layout has its read-only folder (empty where the kits have none): `kits attach` copies
        # into them while the sandbox runs.
        assert [dest for _, dest, _ in mounts] == ["/root/.config/opencode/skills", "/root/.config/opencode/agents",
                                                   "/root/.config/opencode/commands"] and memory is None
        assert a.kits_live["kinds"]["agents"] == "/root/.config/opencode/agents"
        assert json.loads(s.agent_environment(a)["OPENCODE_CONFIG_CONTENT"]) == {"plugin": ["opencode-foo@1.2.3"],
                                                                                 **s.OPENCODE_TELEMETRY_CONFIG}
        assert any("registry.npmjs.org" in note for note in notes)


def test_agent_restart_script(scenario, tmp_path):
    (tmp_path / "work").mkdir(exist_ok=True)
    if scenario == "happy":
        # A kept start's terminal: the agent again with its continue flags, its options kept, its first task not.
        a = kit_args(tmp_path, "claude", "--tmux-socket-dir", str(tmp_path / "t"), "--", "--model", "opus", "do it")
        script = s.agent_restart_script(a, "claude")
        assert " -- claude --model opus --continue\n" in script and "do it" not in script  # (behind the confinement)
        assert "--internal-confine-agent" in script.splitlines()[1]
        assert script.rstrip().endswith(f"> {s.RUNTIME.AGENT_EXIT}")
    elif scenario == "sad":
        # No detached tmux session (a task, --no-tmux), a probe, a --binary: nothing to start again.
        assert s.agent_restart_script(kit_args(tmp_path, "claude"), "claude") is None
        assert s.agent_restart_script(kit_args(tmp_path, "claude", "--tmux-socket-dir", str(tmp_path / "t"),
                                               "--binary", "bash"), "bash") is None
    else:
        # Codex continues with its subcommand; telemetry stays off on the command line it gets again.
        a = kit_args(tmp_path, "codex", "--tmux-socket-dir", str(tmp_path / "t"))
        script = s.agent_restart_script(a, "codex")
        assert "resume --last" in script and "analytics" in script


def test_save_memory(scenario, tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()
    a = kit_args(tmp_path, "claude", "--no-default-kit")
    manifest, _, store, _ = s.load_kits_module().memory_prepare("claude", a.workspaces[0], home)
    memory = home / ".claude/projects/-work/memory"
    if scenario == "happy":
        memory.mkdir(parents=True)
        (memory / "MEMORY.md").write_text("- builds with make")
        s.save_memory(a, home, manifest)
        assert (store / ".claude/projects/-work/memory/MEMORY.md").read_text() == "- builds with make"
        assert "1 file(s) kept" in capsys.readouterr().err
    elif scenario == "sad":
        memory.mkdir(parents=True)
        (memory / "leak").symlink_to("/etc/passwd")
        s.save_memory(a, home, manifest)
        assert not (store / ".claude/projects/-work/memory/leak").exists()
        assert "leak skipped: symlink" in capsys.readouterr().err
    else:
        # Nothing changed: nothing written, nothing printed.
        s.save_memory(a, home, manifest)
        assert capsys.readouterr().err == ""
        assert sorted(p.name for p in store.rglob("*")) == []
        assert not list(store.parent.glob(".pending-*"))  # the run is recorded as saved


# --- host devices (--device, --gpu) ---------------------------------------------------------------


@pytest.fixture
def fake_dev(tmp_path, monkeypatch):
    """A /dev of regular files that device_mode presents as devices: "sda*" as block devices,
    everything else as character devices."""
    dev = tmp_path / "dev"
    for name in ("ttyACM0", "kvm", "kfd", "video0", "console", "null", "hidraw0", "sda", "nvidia0", "nvidiactl",
                 "nvidia-uvm", "bus/usb/001/004", "dri/renderD128", "snd/pcmC0D0c", "input/event0"):
        (dev / name).parent.mkdir(parents=True, exist_ok=True)
        (dev / name).write_text("")
        (dev / name).chmod(0o666)
    (dev / "serial/by-id").mkdir(parents=True)
    (dev / "serial/by-id/usb-Board").symlink_to("../../ttyACM0")
    (dev / "escape").symlink_to(tmp_path)
    real_mode = s.device_mode

    def mode(path):
        path = Path(path)
        if path.is_dir():
            return stat.S_IFDIR | 0o755
        if path.name.startswith("sda"):
            return stat.S_IFBLK | 0o660
        if dev in path.parents:
            return stat.S_IFCHR | 0o666
        return real_mode(path)

    monkeypatch.setattr(s, "DEV", dev)
    monkeypatch.setattr(s, "device_mode", mode)
    monkeypatch.setattr(s, "CDI_DIRS", (tmp_path / "cdi",))
    return dev


def test_device_mode(scenario, tmp_path):
    if scenario == "happy":
        assert stat.S_ISCHR(s.device_mode("/dev/null"))
    elif scenario == "sad":
        with pytest.raises(OSError):
            s.device_mode(tmp_path / "missing")
    else:
        assert stat.S_ISDIR(s.device_mode(tmp_path))


def test_parse_device(scenario, fake_dev, tmp_path):
    if scenario == "happy":
        assert s.parse_device(str(fake_dev / "ttyACM0")) == (str(fake_dev / "ttyACM0"), "node")
        # Symlinks are resolved: the agent sees the device under its real name.
        assert s.parse_device(str(fake_dev / "serial/by-id/usb-Board")) == (str(fake_dev / "ttyACM0"), "node")
        assert s.parse_device(str(fake_dev / "bus/usb")) == (str(fake_dev / "bus/usb"), "dir")
        assert s.parse_device(str(fake_dev / "bus/usb/001")) == (str(fake_dev / "bus/usb/001"), "dir")
    elif scenario == "sad":
        cases = {"console": "consoles", "null": "already", "hidraw0": "keyboards", "input/event0": "keyboards",
                 "sda": "block devices", "serial": "directories", "escape": "not to a device",
                 "missing": "No such file"}
        for name, message in cases.items():
            with pytest.raises(ValueError, match=message):
                s.parse_device(str(fake_dev / name))
        for value in ("", "relative/ttyACM0", "/etc/passwd", f"{fake_dev}/ttyACM0:rw", f"{fake_dev}/a,b"):
            with pytest.raises(ValueError, match="--device expects"):
                s.parse_device(value)
    else:
        # The option name in messages follows the caller; a file outside /dev is no device.
        (fake_dev / "plain").write_text("")
        with pytest.raises(ValueError, match="--gpu dri"):
            s.parse_device(str(fake_dev / "console"), "--gpu dri")
        assert s.parse_device(str(fake_dev / "dri")) == (str(fake_dev / "dri"), "dir")


def test_nvidia_cdi_available(scenario, fake_dev, tmp_path):
    cdi = tmp_path / "cdi"
    if scenario == "happy":
        cdi.mkdir()
        (cdi / "nvidia.yaml").write_text("cdiVersion: 0.5.0\nkind: nvidia.com/gpu\n")
        assert s.nvidia_cdi_available()
    elif scenario == "sad":
        assert not s.nvidia_cdi_available()  # no directory at all
    else:
        cdi.mkdir()
        (cdi / "notes.txt").write_text("nvidia.com/gpu")  # not a specification
        (cdi / "other.json").write_text('{"kind": "vendor.example/fpga"}')
        assert not s.nvidia_cdi_available()


def test_gpu_devices(scenario, fake_dev, tmp_path):
    if scenario == "happy":
        assert s.gpu_devices(s.parse_args(["codex"])) == []
        assert s.gpu_devices(s.parse_args(["codex", "--gpu", "dri"])) == [(str(fake_dev / "dri"), "dir")]
        assert s.gpu_devices(s.parse_args(["codex", "--gpu", "rocm"])) == [(str(fake_dev / "dri"), "dir"),
                                                                          (str(fake_dev / "kfd"), "node")]
        (tmp_path / "cdi").mkdir()
        (tmp_path / "cdi" / "nvidia.yaml").write_text("kind: nvidia.com/gpu\n")
        assert s.gpu_devices(s.parse_args(["codex", "--gpu", "nvidia"])) == [("nvidia.com/gpu=all", "cdi")]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="nvidia-ctk cdi generate"):
            s.gpu_devices(s.parse_args(["codex", "--gpu", "nvidia"]))
        (fake_dev / "kfd").unlink()
        with pytest.raises(ValueError, match="kfd"):
            s.gpu_devices(s.parse_args(["codex", "--gpu", "rocm"]))
        for name in ("nvidia0", "nvidiactl", "nvidia-uvm"):
            (fake_dev / name).unlink()
        with pytest.raises(ValueError, match="NVIDIA driver"):
            s.gpu_devices(s.parse_args(["codex", "--backend", "bwrap", "--gpu", "nvidia"]))
    else:
        # bwrap gets the device nodes (the host's /usr brings the libraries); a remote Podman its own CDI.
        assert s.gpu_devices(s.parse_args(["codex", "--backend", "bwrap", "--gpu", "nvidia"])) == [
            (str(fake_dev / name), "node") for name in ("nvidia-uvm", "nvidia0", "nvidiactl")]
        remote = s.parse_args(["codex", "--gpu", "nvidia", "--podman-url", "unix:///example/podman.sock"])
        assert s.gpu_devices(remote) == [("nvidia.com/gpu=all", "cdi")]


def test_devices(scenario, fake_dev):
    if scenario == "happy":
        a = s.parse_args(["codex", "--device", str(fake_dev / "ttyACM0"), "--device", str(fake_dev / "kvm")])
        assert s.devices(a) == [(str(fake_dev / "ttyACM0"), "node"), (str(fake_dev / "kvm"), "node")]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="consoles"):
            s.devices(s.parse_args(["codex", "--device", str(fake_dev / "kvm"), "--device", str(fake_dev / "console")]))
    else:
        # Repeats and devices inside a directory passed whole are dropped.
        a = s.parse_args(["codex", "--device", str(fake_dev / "serial/by-id/usb-Board"), "--device",
                          str(fake_dev / "ttyACM0"), "--device", str(fake_dev / "dri/renderD128"), "--gpu", "dri"])
        assert s.devices(a) == [(str(fake_dev / "ttyACM0"), "node"), (str(fake_dev / "dri"), "dir")]


def device_ruleset(*rules, defaults=None):
    """a.rulesets with one ruleset of device RULES."""
    document = {"version": 1, "devices": list(rules), **({"defaults": {"devices": defaults}} if defaults else {})}
    return [{"name": "mine", **s.RUNTIME.Ruleset.validated(document, "mine")}]


def plugged_pico(tmp_path, monkeypatch, dev):
    """A Raspberry Pi Pico in a fake sysfs, its nodes in DEV (tests/test_devices.py)."""
    from test_devices import FakeUsb
    usb = FakeUsb(tmp_path, monkeypatch, devices=s.load_devices_module(), launcher=None, dev=dev)
    usb.plug()
    return usb


def test_device_entries(scenario, fake_dev, tmp_path, monkeypatch):
    if scenario == "happy":
        entries = s.device_entries(s.parse_args(["codex", "--device", str(fake_dev / "serial/by-id/usb-Board")]))
        assert [(e["value"], e["path"], e["kind"]) for e in entries] == [
            (str(fake_dev / "serial/by-id/usb-Board"), str(fake_dev / "ttyACM0"), "node")]
        assert entries[0]["facts"]["names"] == ["/dev/ttyACM0", "/dev/serial/by-id/usb-Board"]
    elif scenario == "sad":
        plugged_pico(tmp_path, monkeypatch, fake_dev)
        with pytest.raises(ValueError, match="no such USB device"):
            s.device_entries(s.parse_args(["codex", "--device", "usb:0403:6001"]))
    else:
        plugged_pico(tmp_path, monkeypatch, fake_dev)
        entries = s.device_entries(s.parse_args(["codex", "--device", "usb:2e8a:000a", "--gpu", "dri"]))
        assert [e["path"] for e in entries] == [str(fake_dev / "bus/usb/001/005"), str(fake_dev / "ttyACM0"),
                                                str(fake_dev / "dri")]
        assert entries[0]["device"]["serial"] == "E6609CB2" and entries[-1]["value"] == "--gpu dri"


def test_launcher_view(scenario, fake_dev):
    view = s.launcher_view()
    if scenario == "happy":
        assert view.parse_device(str(fake_dev / "kvm")) == (str(fake_dev / "kvm"), "node")
    elif scenario == "sad":
        with pytest.raises(ValueError, match="consoles"):
            view.parse_device(str(fake_dev / "console"))
    else:
        assert view.DEV == fake_dev  # what a caller replaced is seen


def test_check_device_rules(scenario, fake_dev):
    a = s.parse_args(["codex", "--device", str(fake_dev / "kvm"), "--device", str(fake_dev / "ttyACM0")])
    if scenario == "happy":
        a.rulesets = device_ruleset({"id": "kvm", "decision": "allow", "node": "/dev/kvm"})
        s.check_device_rules(a)
        assert a.device_verdicts[str(fake_dev / "kvm")]["rule"] == "kvm"
        assert a.device_verdicts[str(fake_dev / "ttyACM0")]["rule"] is None
        a.rulesets = []
        s.check_device_rules(a)
        assert a.device_verdicts == {}  # no device rules: nothing judged
    elif scenario == "sad":
        a.rulesets = device_ruleset({"id": "no-tty", "decision": "deny", "node": "/dev/ttyACM*", "reason": "no"})
        with pytest.raises(ValueError, match=r"ttyACM0: no$"):
            s.check_device_rules(a)
    else:
        a.rulesets = device_ruleset({"id": "ask-kvm", "decision": "ask", "node": "/dev/kvm"})
        s.check_device_rules(a)
        assert s.devices(a) == [(str(fake_dev / "ttyACM0"), "node")]
        assert s.devices(a, held=True) == [(str(fake_dev / "kvm"), "node")]
        a.ask = "off"
        with pytest.raises(ValueError, match="--ask is off"):
            s.check_device_rules(a)


def test_device_grants(scenario, fake_dev, tmp_path, monkeypatch):
    if scenario == "happy":
        a = s.parse_args(["codex", "--device", str(fake_dev / "kvm")])
        grant, = s.device_grants(a)
        assert grant["value"] == str(fake_dev / "kvm") and grant["state"] == "attached" and grant["by"] == "path"
        assert grant["source"] == "start" and not grant["track"] and grant["decision"] == "allow"
    elif scenario == "sad":
        assert s.device_grants(s.parse_args(["codex"])) == []
    else:
        plugged_pico(tmp_path, monkeypatch, fake_dev)
        a = s.parse_args(["codex", "--device", "usb:2e8a:000a"])
        a.rulesets = device_ruleset({"id": "ask-raw", "decision": "ask", "subsystem": "usb"})
        s.check_device_rules(a)
        grant, = s.device_grants(a)
        assert grant["state"] == "held" and grant["nodes"] == {} and grant["track"] and grant["rule"] == "ask-raw"
        assert grant["pending"] == [str(fake_dev / "bus/usb/001/005"), str(fake_dev / "ttyACM0")]


def test_load_devices_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "_devices_module", None)
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_devices_module()
    else:
        module = s.load_devices_module()
        assert callable(module.plan) and callable(module.watch_devices)
        if scenario == "edge":
            assert s.load_devices_module() is module  # loaded once: what tests replace in it holds


def test_start_devices(scenario, fake_dev, tmp_path, monkeypatch):
    a = s.parse_args(["codex"] + (["--device", str(fake_dev / "kvm")] if scenario == "happy" else
                                  ["--device", "usb:2e8a:000a"] if scenario == "edge" else []))
    a.control_dir = tmp_path / "run-dir"
    a.control_dir.mkdir()
    (a.control_dir / "run.json").write_text(json.dumps({"run": "codex-1", "pid": os.getpid(), "log_dir": None}))
    a.rulesets = device_ruleset({"id": "kvm", "decision": "allow", "node": "/dev/kvm"})
    if scenario == "happy":
        assert s.start_devices(a) is None  # nothing on USB to follow
        grants = json.loads((a.control_dir / "devices.json").read_text())["grants"]
        assert grants[0]["id"] == "1" and grants[0]["state"] == "attached"
        rules = json.loads((a.control_dir / "device-rules.json").read_text())
        assert rules[0]["devices"][0]["id"] == "kvm" and stat.S_IMODE(
            (a.control_dir / "device-rules.json").stat().st_mode) == 0o600
    elif scenario == "sad":
        a.rulesets = []
        assert s.start_devices(a) is None and not (a.control_dir / "devices.json").exists()
        assert json.loads((a.control_dir / "device-rules.json").read_text()) == []
    else:
        plugged_pico(tmp_path, monkeypatch, fake_dev)
        record = s.start_devices(a)
        assert record["directory"] == str(a.control_dir) and record["run"] == "codex-1"
        assert json.loads((a.control_dir / "devices.json").read_text())["grants"][0]["track"] is True


def acl(*entries):
    return struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *entry) for entry in entries)


def test_device_access(scenario, tmp_path, monkeypatch):
    device = tmp_path / "ttyACM0"
    device.write_text("")
    uid = os.getuid()

    def getxattr(path, name, value=None):
        if value is None:
            raise OSError(61, "No data available")
        return value

    if scenario == "happy":
        device.chmod(0o600)
        assert s.device_access(device)
        # udev's uaccess: a named ACL entry for this user, limited by the mask.
        device.chmod(0o000)
        monkeypatch.setattr(os, "getxattr", lambda path, name: acl((1, 0, 0xFFFFFFFF), (2, 6, uid), (4, 0, 0xFFFFFFFF),
                                                                  (0x10, 6, 0xFFFFFFFF), (0x20, 0, 0xFFFFFFFF)))
        monkeypatch.setattr(os, "stat", lambda path: Mock(st_uid=uid + 1, st_gid=os.getgid() + 1, st_mode=0o20000))
        assert s.device_access(device)
    elif scenario == "sad":
        # Only the group could open it, and the sandbox keeps no supplementary groups.
        monkeypatch.setattr(os, "getxattr", lambda path, name: getxattr(path, name))
        monkeypatch.setattr(os, "stat", lambda path: Mock(st_uid=uid + 1, st_gid=os.getgid() + 1, st_mode=0o20660))
        assert not s.device_access(device)
        # A named entry masked down to read only.
        monkeypatch.setattr(os, "getxattr", lambda path, name: acl((1, 6, 0xFFFFFFFF), (2, 6, uid), (4, 0, 0xFFFFFFFF),
                                                                  (0x10, 4, 0xFFFFFFFF), (0x20, 0, 0xFFFFFFFF)))
        assert not s.device_access(device)
    else:
        # Others may: the device is open to everyone; an ACL in an unknown version counts as none.
        monkeypatch.setattr(os, "getxattr", lambda path, name: struct.pack("<I", 9))
        monkeypatch.setattr(os, "stat", lambda path: Mock(st_uid=uid + 1, st_gid=os.getgid() + 1, st_mode=0o20666))
        assert s.device_access(device)


def test_group_name(scenario):
    if scenario == "happy":
        assert s.group_name(0) == "root"
    elif scenario == "sad":
        assert s.group_name(2 ** 31 - 7) == str(2 ** 31 - 7)
    else:
        assert s.group_name(os.getgid()) == s.grp.getgrgid(os.getgid()).gr_name


def test_device_notes(scenario, fake_dev, monkeypatch):
    if scenario == "happy":
        notes = s.device_notes(s.parse_args(["codex", "--device", str(fake_dev / "ttyACM0"), "--device",
                                             str(fake_dev / "bus/usb")]))
        assert notes[0] == (f"devices for the agent (their drivers run in your host's kernel): {fake_dev}/ttyACM0, "
                            f"{fake_dev}/bus/usb (directory: devices plugged in later appear too)")
        assert len(notes) == 2 and "security keys" in notes[1]
        assert s.device_notes(s.parse_args(["codex"])) == []
    elif scenario == "sad":
        monkeypatch.setattr(s, "device_access", lambda path: False)
        notes = s.device_notes(s.parse_args(["codex", "--device", str(fake_dev / "ttyACM0"), "--device",
                                             str(fake_dev / "dri")]))
        assert "cannot open" in notes[1] and "ttyACM0" in notes[1] and "only through group" in notes[1]
        assert "any device in" in notes[2] and "udev rule" in notes[2]
    else:
        notes = s.device_notes(s.parse_args(["codex", "--device", str(fake_dev / "video0"), "--device",
                                             str(fake_dev / "snd")]))
        assert any("camera" in note for note in notes) and any("microphones" in note for note in notes)
