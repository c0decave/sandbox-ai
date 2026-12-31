"""Final review of 0.2.91, slice auth: what the five auth rounds left.

1. `login give RUN AGENT` (the central login) into a running sandbox whose own login came from no source of
   sandbox-ai's (--auth-file, a HOME with a login of its own, --auth-from-session): the launcher had nothing to write
   its refreshes back to (store_writeback_state / claude_credential_pair were None at its start), so the refresh
   token the sandbox rotated was never written back - the central login's copy was used up, and every other sandbox
   of the central login was logged out at its next refresh. Through the real entry point (./sandbox-ai as a user's
   host runs it: test_credentials_verify_b's stand-ins, Podman faked).
2. Two remote MCP servers whose names differ only in '-'/'_' or case share one secret (MCP_OAUTH_A_B, MCP_KEY_A_B):
   the login of one overwrote the other's, its logout (and `mcp remove`) deleted the other's tokens, and its relay
   sent the other's API key to its own server. Now `mcp add` refuses such a second name.
3. `mcp logout NAME --host HOST` printed that host's answer as it came (escape sequences of its choosing).
"""
import json
from pathlib import Path
import shutil
import sys
import time

import pytest

from test_credentials_verify_b import codex_login, host, issuer, start, user_host  # noqa: F401
from test_login_overview import CENTRAL_ACCESS, claude_login, clean
from test_mcp import isolated  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
linux_only = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git")
                                or not shutil.which("openssl"), reason="needs Linux, git and openssl")
NEWER_ACCESS = "central-access-NEWER-SECRET-0123456789"


def private(path, text):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o600)
    return path


@linux_only
def test_a_central_codex_login_given_to_a_sandbox_with_its_own_login_gets_its_refreshes_back(host, tmp_path, issuer):
    host.add_image("localhost/codex-sandbox:latest")
    store = private(host.home / ".local/share/sandbox-ai/auth/codex/.codex/auth.json",
                    codex_login(refresh="central", account="acct-codex-1", issuer=issuer))
    own = private(tmp_path / "own/auth.json", codex_login(refresh="own", account="acct-other", issuer=issuer))
    run = start(host, "--auth-file", str(own), agent="codex")
    home_login = run.mounts["/root"] / ".codex/auth.json"
    assert json.loads(home_login.read_text())["tokens"]["account_id"] == "acct-other"
    given = host.run("login", "give", run.record["name"], "codex", "--yes")
    assert given.returncode == 0, given.stderr
    assert json.loads(home_login.read_text())["tokens"]["refresh_token"].endswith("-refresh-central")
    # The agent refreshes the given login (its refresh token rotates): the central copy is used up now.
    home_login.write_text(codex_login(refresh="2", account="acct-codex-1", issuer=issuer, exp=2000))
    status, out, err = run.end()
    assert status == 0, err
    assert "refreshed codex login written back to sandbox-ai's login store" in out + err, out + err
    assert json.loads(store.read_text())["tokens"]["refresh_token"] == "fresh-1-acct-codex-1"
    assert issuer.redeemed[-1]["refresh_token"].endswith("-refresh-2")


@linux_only
def test_a_central_claude_login_given_to_an_auth_file_sandbox_follows_the_stores_refreshes(host, tmp_path):
    clean(host)
    store = host.home / ".local/share/sandbox-ai/auth/claude"
    claude_login(store, access=CENTRAL_ACCESS, email="team@example.com", account="acct-2")
    claude_login(tmp_path / "own", access="own-access-SECRET-0123456789", account="acct-own")
    run = start(host, "--auth-file", str(tmp_path / "own/.claude/.credentials.json"))
    home_login = run.mounts["/root"] / ".claude/.credentials.json"
    given = host.run("login", "give", run.record["name"], "claude", "--yes")
    assert given.returncode == 0, given.stderr
    assert json.loads(home_login.read_text())["claudeAiOauth"]["accessToken"] == CENTRAL_ACCESS
    time.sleep(5)  # (the launcher's watch looks every 2 s: it takes the given login as its source)
    # Another sandbox of the central login refreshes it: this one's refresh token is used up - the newer pair must
    # reach its HOME before its Claude Code refreshes with the old one.
    stored = json.loads((store / ".claude/.credentials.json").read_text())
    stored["claudeAiOauth"].update(accessToken=NEWER_ACCESS, refreshToken="refresh-NEWER-SECRET",
                                   expiresAt=stored["claudeAiOauth"]["expiresAt"] + 3600_000)
    (store / ".claude/.credentials.json").write_text(json.dumps(stored))
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and \
            json.loads(home_login.read_text())["claudeAiOauth"]["accessToken"] != NEWER_ACCESS:
        time.sleep(0.2)
    status, out, err = run.end()
    assert json.loads(home_login.read_text())["claudeAiOauth"]["accessToken"] == NEWER_ACCESS, out + err
    assert status == 0, err
    assert "took over the newer Claude login from sandbox-ai's login store" in out + err
    assert NEWER_ACCESS not in out + err and CENTRAL_ACCESS not in out + err


# --- remote MCP servers whose names share one secret -------------------------------------------------------------------

def test_a_remote_mcp_server_whose_name_shares_another_ones_secret_is_refused(isolated):
    import test_mcp as tm
    m = tm.m
    m.add_remote("work-api", "https://one.example.org/mcp", key=True, out=[].append)
    with pytest.raises(ValueError) as refused:
        m.add_remote("WORK_api", "https://two.example.org/mcp", key=True, out=[].append)
    assert "work-api" in str(refused.value)
    assert "WORK_api" not in m.read_config()[1]
    # (the same name again - its own definition changed - and a name of its own stay possible)
    m.add_remote("work-api", "https://one.example.org/v2/mcp", key=True, out=[].append)
    m.add_remote("work-api2", "https://two.example.org/mcp", key=True, out=[].append)
    assert {"work-api", "work-api2"} <= set(m.read_config()[1])


def test_mcp_logout_on_another_host_shows_its_answer_escaped():
    sys.path.insert(0, str(ROOT / "sandbox"))
    try:
        import mcp_remote
    finally:
        sys.path.remove(str(ROOT / "sandbox"))

    class Hosts:
        def run(self, name, args, **kwargs):
            return 0, "sandbox-ai mcp: x: logged out\x1b]0;owned\x07\x1b[2J", ""

    class A:
        host, name = "nas", "x"
    said = []
    assert mcp_remote.logout_main(A(), {}, out=said.append, hosts=Hosts()) == 0
    assert said and "\x1b" not in said[0] and "\x07" not in said[0] and "logged out" in said[0]
