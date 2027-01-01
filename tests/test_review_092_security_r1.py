"""Review 0.2.92, area security, round 1: the findings of docs/reviews/092/security-r1.md, each a failing test first."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sl = load("session_login_review_092_sec_r1", "session_login.py")
ALL = set(sl.SHADOW_VARIABLES)


# --- S1: an export of several variables (`export A=1 ANTHROPIC_API_KEY=...`) -------------------------------------------

def test_a_shadow_after_another_assignment_of_the_same_export_is_seen():
    """S1: only an assignment at a line's start was seen: `export CLAUDE_CODE_USE_BEDROCK=0 ANTHROPIC_API_KEY=k` set
    the key unseen (login --status said the login was in use, --unshadow left it)."""
    found = [(name, value, line) for name, value, _, _, line in sl.rc_assignments(
        "alias l=ls\nexport PATH=$PATH:~/bin ANTHROPIC_API_KEY=sk-x\n"
        "declare -x A=1 CLAUDE_CODE_OAUTH_TOKEN='t o k'\nexport ANTHROPIC_AUTH_TOKEN=a CLAUDE_CODE_USE_VERTEX=1\n")]
    assert found == [("ANTHROPIC_API_KEY", "sk-x", 2), ("CLAUDE_CODE_OAUTH_TOKEN", "'t o k'", 3),
                     ("ANTHROPIC_AUTH_TOKEN", "a", 4), ("CLAUDE_CODE_USE_VERTEX", "1", 4)]


def test_unshadow_of_a_later_assignment_keeps_the_others_of_its_line():
    """S1: taking out the last assignment of an export took out the whole line - PATH (or any other variable
    exported with it) was lost."""
    text = "export PATH=$PATH:~/bin ANTHROPIC_API_KEY=sk-x\nexport A=1 CLAUDE_CODE_OAUTH_TOKEN=t B=2\nkeep\n"
    assert sl.rc_without(text, ALL) == "export PATH=$PATH:~/bin ANTHROPIC_API_KEY=\nexport A=1 " \
                                       "CLAUDE_CODE_OAUTH_TOKEN= B=2\nkeep\n"


def test_an_assignment_that_is_no_shell_word_of_an_export_is_not_taken():
    """S1 (edge): a shadow name inside another word or after a command is no assignment of the export."""
    assert sl.rc_assignments("export XANTHROPIC_API_KEY=1\necho export ANTHROPIC_API_KEY=1\n") == []


# --- S2: a command substitution with quotes inside a double-quoted value -----------------------------------------------

def test_a_quoted_command_substitution_with_quotes_is_read_whole():
    """S2: `export ANTHROPIC_API_KEY="$(pass show "api key")"` was read up to the inner quote: --unshadow left
    `export ANTHROPIC_API_KEY= key")"` behind - a broken line of the rc file, an error in every new shell."""
    text = 'export ANTHROPIC_API_KEY="$(pass show "api key")"\nkeep\n'
    (name, value, _, end, _), = sl.rc_assignments(text)
    assert (name, value) == ("ANTHROPIC_API_KEY", '"$(pass show "api key")"') and end is not None
    assert sl.rc_without(text, ALL) == "keep\n"
    text = 'export ANTHROPIC_API_KEY="$(pass show "api key")" && echo ready\n'
    assert sl.rc_without(text, ALL) == "export ANTHROPIC_API_KEY= && echo ready\n"


@pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git") or not shutil.which("openssl"),
                    reason="needs Linux, git and openssl")
def test_e2e_a_key_exported_beside_path_is_seen_and_taken_out_path_kept(tmp_path):
    """S1 through the real entry point (./sandbox-ai as a host runs it): `login --status` names the key exported after
    PATH, `login give --unshadow` empties only it - PATH and the line stay."""
    from test_credentials_verify_b import Started, user_host
    from test_login_overview import API, central_claude, clean
    host = user_host(tmp_path / "host")
    host.started = []
    try:
        clean(host)
        central_claude(host)
        run = Started(host)
        host.started.append(run)
        name, home = run.record["name"], run.mounts["/root"]
        rc = home / ".bashrc"
        rc.write_text(f"export PATH=$PATH:~/bin ANTHROPIC_API_KEY={API}\nalias l=ls\n")
        data = json.loads(host.run("login", "--status", "--json").stdout)
        assert API not in json.dumps(data)
        entry = next(r for r in data["logins"] if r["name"] == name)
        assert [(s["variable"], s["line"]) for s in entry["shadows"]] == [("ANTHROPIC_API_KEY", 1)], entry
        done = host.run("login", "give", name, "claude", "--unshadow", "--yes")
        assert done.returncode == 0, done.stdout + done.stderr
        assert rc.read_text() == "export PATH=$PATH:~/bin ANTHROPIC_API_KEY=\nalias l=ls\n"
        assert run.end()[0] == 0
    finally:
        for started in host.started:
            started.abandon()


# --- S3: `secrets list --json` printed the text table ----------------------------------------------------------------

def test_e2e_secrets_list_json_is_json(tmp_path):
    """S3: `sandbox-ai secrets list --json` (without --run) printed the table, or "no secrets": no script could read
    it. Now a JSON list of {"name", "store"} - never a value."""
    import subprocess
    env = {"PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin", "HOME": str(tmp_path / "alice"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_CACHE_HOME": str(tmp_path / "cache"), "SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_NO_AUTO_BUILD": "1"}

    def run(*args, stdin=""):
        return subprocess.run([str(ROOT / "sandbox-ai"), "secrets", *args], input=stdin, env=env,
                              capture_output=True, text=True, timeout=120)
    empty = run("list", "--json")
    assert empty.returncode == 0 and json.loads(empty.stdout) == [], empty.stdout + empty.stderr
    made = run("set", "OPENAI_KEY", "--plain", stdin="sk-review-value\n")
    assert made.returncode == 0, made.stdout + made.stderr
    listed = run("list", "--json")
    assert listed.returncode == 0 and json.loads(listed.stdout) == [{"name": "OPENAI_KEY", "store": "file"}], \
        listed.stdout + listed.stderr
    assert "sk-review-value" not in listed.stdout + listed.stderr


# --- S4: the setup token's end, an hour early in a zone's summer time --------------------------------------------------

def test_the_setup_tokens_end_is_a_year_after_it_was_kept_in_every_time_zone(monkeypatch):
    """S4: ends_about was mktime() less time.timezone - an hour early for a token kept in a zone's summer time
    (Europe/Berlin in July: 2027-06-30T23:00:00Z for one kept on 2026-07-01T00:00:00Z)."""
    import time
    if not hasattr(time, "tzset"):
        pytest.skip("no time.tzset here")
    ct = load("claude_token_review_092_sec_r1", "claude_token.py")
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    try:
        assert ct.describe({"fingerprint": "abcd1234", "stored": "2026-07-01T00:00:00Z"})["ends_about"] == \
            "2027-07-01T00:00:00Z"
    finally:
        monkeypatch.undo()
        time.tzset()
