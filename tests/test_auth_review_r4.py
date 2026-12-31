"""Auth review R4 (user 2026-12-30: "bitte dieses thema 5 mal sauber reviewn und in .91 fixen!"): which credential
Claude Code in a session really uses, and what `login give --unshadow` may change - secrecy and safety first.

Seen on the wire with Claude Code 2.1.358 (claude -p against a test server as ANTHROPIC_BASE_URL, a fresh HOME):
~/.claude/settings.json and ~/.claude.json "env" set all three login variables; the project's /work/.claude/settings
(.local).json "env" sets ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN but NOT CLAUDE_CODE_OAUTH_TOKEN ("Not logged in");
~/.claude/settings.local.json is not read at all. Through the real entry point (./sandbox-ai as a host runs it:
test_credentials_verify_b's stand-ins), never a token in what is printed."""
import importlib.util
import json
from pathlib import Path
import shutil
import stat
import sys

import pytest

from test_credentials_verify_b import host, start  # noqa: F401
from test_login_overview import API, OAT, central_claude, clean, rows, said

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or not shutil.which("git")
                                or not shutil.which("openssl"), reason="needs Linux, git and openssl")


def entry_of(host_, name):
    data = json.loads(host_.run("login", "--status", "--json").stdout)
    assert OAT not in json.dumps(data) and API not in json.dumps(data)
    return next(r for r in data["logins"] if r["name"] == name)


def test_a_projects_oauth_token_is_not_used_by_claude_code_and_left_alone(host):
    """R4-1: a CLAUDE_CODE_OAUTH_TOKEN in the project's /work/.claude/settings.json is not used by Claude Code (its
    project settings cannot set it), but it was shown as winning over the session's login and `login give` took it
    out of the human's project file. Now it is no shadow; the file stays as it is."""
    clean(host)
    central_claude(host)
    project = host.workspace / ".claude/settings.json"
    project.parent.mkdir(parents=True, exist_ok=True)
    project.write_text(json.dumps({"env": {"CLAUDE_CODE_OAUTH_TOKEN": OAT}}))
    before = project.read_bytes()
    run = start(host)
    name = run.record["name"]
    entry = entry_of(host, name)
    assert entry["shadows"] == [] and entry["use"] == "in use", entry
    done = host.run("login", "give", name, "claude", "--unshadow", "--yes")
    assert done.returncode == 0 and "Nothing in" in said(done), done.stdout + done.stderr
    assert project.read_bytes() == before
    assert run.end()[0] == 0


def test_a_projects_auth_token_wins_and_only_that_key_goes_the_file_kept(host):
    """R4-2: ANTHROPIC_AUTH_TOKEN in the project's settings.local.json is used (it wins over every login); `login give
    --unshadow` takes only that key out - the rest of the file as it was: its mode (0644, not 0600), text that is no
    ASCII, the other keys."""
    clean(host)
    central_claude(host)
    local = host.workspace / ".claude/settings.local.json"
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}, "note": "Grüße",
                                 "env": {"ANTHROPIC_AUTH_TOKEN": API, "KEEP": "1"}}, ensure_ascii=False))
    local.chmod(0o644)
    run = start(host)
    name = run.record["name"]
    entry = entry_of(host, name)
    assert [(s["variable"], s["file"]) for s in entry["shadows"]] == [
        ("ANTHROPIC_AUTH_TOKEN", "/work/.claude/settings.local.json")], entry
    done = host.run("login", "give", name, "claude", "--unshadow", "--yes")
    assert done.returncode == 0, done.stderr
    assert "/work/.claude/settings.local.json" in said(done)
    assert json.loads(local.read_text()) == {"permissions": {"allow": ["Bash(ls)"]}, "note": "Grüße",
                                             "env": {"KEEP": "1"}}
    assert "Grüße" in local.read_text(encoding="utf-8"), "not escaped to \\u00fc"
    assert stat.S_IMODE(local.stat().st_mode) == 0o644
    assert run.end()[0] == 0


def test_the_users_settings_local_json_is_not_read_by_claude_code(host):
    """R4-3: ~/.claude/settings.local.json is no file Claude Code reads (its user settings are settings.json): a token
    there was shown as winning, and taken out of a file that changes nothing."""
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude/settings.local.json").write_text(json.dumps({"env": {"CLAUDE_CODE_OAUTH_TOKEN": OAT}}))
    assert entry_of(host, name)["shadows"] == []
    (home / ".claude/settings.json").write_text(json.dumps({"env": {"CLAUDE_CODE_OAUTH_TOKEN": OAT}}))
    assert [s["file"] for s in entry_of(host, name)["shadows"]] == ["~/.claude/settings.json"]
    assert run.end()[0] == 0


def test_an_rc_files_line_with_more_keeps_the_rest_and_its_value_is_read_whole(host):
    """R4-4: `--unshadow` took out the whole line that set the variable (`export X=... && other`: the other command
    went too), a quoted value with a blank was read as its first word, and a value over two lines left the second
    behind (a broken rc file). Now only the value goes where the line holds more; a whole assignment goes with its
    lines; the rest of the file - and its mode - stays."""
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    rc = home / ".bashrc"
    rc.write_text(f"alias ll='ls -l'\nexport CLAUDE_CODE_OAUTH_TOKEN=\"{OAT} x\" && echo ready\n"
                  f"export ANTHROPIC_API_KEY='{API}\n  more'\nexport PATH=$PATH:~/bin\n")
    rc.chmod(0o644)
    entry = entry_of(host, name)
    assert [(s["variable"], s["line"], s["real"]) for s in entry["shadows"]] == [
        ("ANTHROPIC_API_KEY", 3, True), ("CLAUDE_CODE_OAUTH_TOKEN", 2, True)], entry
    done = host.run("login", "give", name, "--unshadow", "--yes", "--json")
    assert done.returncode == 0, done.stderr
    assert OAT not in done.stdout and API not in done.stdout
    assert rc.read_text() == "alias ll='ls -l'\nexport CLAUDE_CODE_OAUTH_TOKEN= && echo ready\nexport PATH=$PATH:~/bin\n"
    assert stat.S_IMODE(rc.stat().st_mode) == 0o644
    assert entry_of(host, name)["shadows"] == [], "an empty value is none"
    assert run.end()[0] == 0


def test_a_link_in_place_of_an_rc_file_or_its_folder_is_never_followed(host, tmp_path):
    """R4-5 (kept, proven): the agent controls its HOME - an rc file or ~/.claude that is a link to a file of this
    computer is neither read nor written through."""
    clean(host)
    central_claude(host)
    run = start(host)
    name, home = run.record["name"], run.mounts["/root"]
    outside = tmp_path / "host-file"
    outside.write_text(f"export CLAUDE_CODE_OAUTH_TOKEN={OAT}\n")
    (home / ".bashrc").symlink_to(outside)
    folder = tmp_path / "host-claude"
    folder.mkdir()
    (folder / "settings.json").write_text(json.dumps({"env": {"ANTHROPIC_API_KEY": API}}))
    shutil.rmtree(home / ".claude", ignore_errors=True)
    (home / ".claude").symlink_to(folder)
    assert entry_of(host, name)["shadows"] == []
    done = host.run("login", "give", name, "claude", "--unshadow", "--yes")
    assert done.returncode == 0 and "Nothing in" in said(done)
    assert OAT in outside.read_text() and API in (folder / "settings.json").read_text()
    assert run.end()[0] == 0


# --- another host's answers are untrusted ----------------------------------------------------------------------------

def load(name):
    spec = importlib.util.spec_from_file_location(f"r4_{name}", ROOT / f"sandbox/{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def test_a_hosts_session_name_is_never_a_word_of_the_give(monkeypatch):
    """R4-6: the overview offers `login give NAME claude --unshadow --host=HOST` for each session another host names;
    a NAME of "--yes" made it run without asking (and "--bogus" ended the overview with argparse's exit 2)."""
    lo = load("login_overview")
    called = []
    shadow = [{"variable": "CLAUDE_CODE_OAUTH_TOKEN", "file": "~/.claude/settings.json", "line": None, "real": True}]
    answers = [{"host": "nas", "logins": [
        {"agent": "claude", "where": "session", "name": "--yes", "shadows": shadow},
        {"agent": "claude", "where": "session", "name": "--bogus", "shadows": shadow},
        {"agent": "claude", "where": "session", "name": "web1", "shadows": shadow}]}]
    done = lo.shadows_offered(answers, terminal=True, give=lambda words: called.append(words) or 0)
    assert called == [["web1", "claude", "--unshadow", "--host=nas"]] and done == ["web1"]


def test_a_hosts_shadows_are_shown_escaped(monkeypatch):
    """R4-7: what another host says wins (`login give RUN --unshadow --host HOST`) went into the question unescaped:
    a terminal's escape sequences of that host's choosing."""
    sl = load("session_login")
    seen = {"variable": "CLAUDE_CODE_OAUTH_TOKEN\x1b]0;owned\x07", "file": "~/.claude/settings.json\x1b[2J",
            "line": None, "real": True}
    monkeypatch.setattr(sl, "remote", lambda host, args, timeout=120: {"run": {"state": "running"}, "shadows": [seen]})
    questions, lines = [], []
    status = sl.cli_give(["web1", "claude", "--unshadow", "--host", "nas"], out=lines.append,
                         ask=lambda question: questions.append(question) or False)
    assert status == 1 and questions, lines
    assert not any("\x1b" in text or "\x07" in text for text in questions + lines), questions + lines
