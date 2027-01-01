"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_03_project_way_out."""
import argparse  # noqa: F401
import contextlib  # noqa: F401
import errno  # noqa: F401
import fcntl  # noqa: F401
import hashlib  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import signal  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import struct  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import tempfile  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    collect_warnings, isolated_host, one_claude_account, s, scenario,
)
from test_agent_sandbox_contracts_02_exit_eof import (  # noqa: F401
    claude_credentials, kept_session, write_record,
)


def test_project_way_out(scenario, tmp_path, monkeypatch):
    """The ways out of a refused project file: a new start's --no-config; a kept start's resume NAME --last-config
    (where its last start kept the record), never --no-config, which a resume does not take."""
    path = tmp_path / ".sandbox-ai.json"
    if scenario == "happy":
        assert s.project_way_out(s.parse_args(["codex", "--workspace", str(tmp_path)]), path).endswith(
            "(or start with --no-config)")
        return
    folder, argv = kept_session(tmp_path)
    s.load_sessions_module().save("web", {"agent": "codex", "options": [], "cwd": str(tmp_path), "name": "web",
                                          "backend": "podman"})
    if scenario == "sad":  # (no record: an older sandbox-ai's start)
        assert "put back the file you trusted" in s.project_way_out(s.parse_args(argv), path)
    else:
        write_record(folder)
        text = s.project_way_out(s.parse_args(argv), path)
        assert text.endswith("sandbox-ai resume web --last-config") and "--no-config" not in text


def test_project_refusal(scenario, tmp_path, monkeypatch):
    """A start's refusal of its project file carries what lifts it: the trust (on a terminal: `wizard trust` shows
    it and asks) and - a choice - the start without it; a trusted file that is gone: forget it or start without it,
    both a choice; a kept start gets no --no-config (it takes none)."""
    path = tmp_path / ".sandbox-ai.json"
    a = s.parse_args(["codex", "--workspace", str(tmp_path)])
    if scenario == "happy":
        error = s.project_refusal(a, path, "refused", f"the project file {path} is not trusted")
        assert str(error) == "refused" and error.early
        trust, without = error.fixes
        assert trust["commands"] == [["sandbox-ai", "wizard", "trust", str(path)]] and trust["terminal"]
        assert trust["needed"] and not trust["choice"] and trust["security"]
        assert without["options"]["add"] == ["--no-config"] and without["choice"] and not without["needed"]
    elif scenario == "sad":  # trusted and gone: nothing is done by --fix (both ways are a choice)
        forget, without = s.project_refusal(a, path, "gone", None).fixes
        assert forget["commands"] == [["sandbox-ai", "wizard", "forget", str(path)]] and forget["security"]
        assert forget["choice"] == without["choice"] and forget["needed"] and without["needed"]
    else:
        folder, argv = kept_session(tmp_path)
        fixes = s.project_refusal(s.parse_args(argv), path, "refused", "not trusted").fixes
        assert [item["kind"] for item in fixes] == ["project"]


def test_last_project_config(scenario, tmp_path):
    folder, argv = kept_session(tmp_path)
    path = tmp_path / ".sandbox-ai.json"
    text = json.dumps({"version": 1, "agent": "codex", "options": ["--dns"]})
    path.write_text(text)
    s.trust_config(path)
    if scenario == "happy":  # the file changed since (by its agent?): its last start's bytes all the same
        write_record(folder, s.config_key(path), text)
        path.write_text(json.dumps({"version": 1, "agent": "codex", "options": ["--egress-all-allow"]}))
        found = s.last_project_config(s.parse_args([*argv, "--last-config"]))
        assert found == (s.config_key(path), {"version": 1, "agent": "codex", "options": ["--dns"]})
    elif scenario == "sad":  # no record, or a file you no longer trust (wizard forget)
        with pytest.raises(ValueError, match="kept no copy"):
            s.last_project_config(s.parse_args([*argv, "--last-config"]))
        write_record(folder, s.config_key(path), text)
        s.forget_config(path)
        with pytest.raises(ValueError, match="no longer in your trusted list"):
            s.last_project_config(s.parse_args([*argv, "--last-config"]))
    else:  # its last start read none: none
        write_record(folder)
        assert s.last_project_config(s.parse_args([*argv, "--last-config"])) == (None, None)


def test_read_project_record(scenario, tmp_path):
    if scenario == "happy":
        write_record(tmp_path, "/w/.sandbox-ai.json", '{"version": 1}')
        assert s.read_project_record(tmp_path / s.PROJECT_RECORD)["text"] == '{"version": 1}'
    elif scenario == "sad":  # its bytes not those of its hash: damaged, never "no project file"
        (tmp_path / s.PROJECT_RECORD).write_text(json.dumps({"path": "/w/.sandbox-ai.json", "sha256": "0" * 64,
                                                             "text": "{}"}))
        with pytest.raises(ValueError, match="damaged"):
            s.read_project_record(tmp_path / s.PROJECT_RECORD)
    else:
        assert s.read_project_record(tmp_path / s.PROJECT_RECORD) is None
        write_record(tmp_path)
        assert s.read_project_record(tmp_path / s.PROJECT_RECORD) == {"path": None, "sha256": None, "text": None}


def test_project_record(scenario):
    if scenario == "happy":
        record = s.project_record(argparse.Namespace(project_config="/w/.sandbox-ai.json", project_text="{}"))
        assert record == {"path": "/w/.sandbox-ai.json", "sha256": hashlib.sha256(b"{}").hexdigest(), "text": "{}"}
    elif scenario == "sad":  # read, its bytes not kept: unknown - never "none"
        assert s.project_record(argparse.Namespace(project_config="/w/.sandbox-ai.json")) == {
            "path": "/w/.sandbox-ai.json", "sha256": None, "text": None}
    else:
        assert s.project_record(argparse.Namespace()) == {"path": None, "sha256": None, "text": None}


def test_keep_project_record(scenario, tmp_path):
    a = argparse.Namespace(project_config=str(tmp_path / ".sandbox-ai.json"), project_text='{"version": 1}')
    if scenario == "happy":
        s.keep_project_record(a, tmp_path)
        assert s.read_project_record(tmp_path / s.PROJECT_RECORD)["text"] == '{"version": 1}'
        assert (tmp_path / s.PROJECT_RECORD).stat().st_mode & 0o077 == 0
    elif scenario == "sad":
        with pytest.raises(OSError):
            s.keep_project_record(a, tmp_path / "missing")
    else:  # (a folder of None: a run without a kept start)
        (tmp_path / "run").mkdir()
        s.keep_project_record(a, tmp_path / "run", None)
        assert sorted(p.name for p in (tmp_path / "run").iterdir()) == [s.PROJECT_RECORD]


def test_checked_project_document(scenario, tmp_path):
    a = s.parse_args(["codex"])
    path = tmp_path / ".sandbox-ai.json"
    if scenario == "happy":
        assert s.checked_project_document(a, path, b'{"version": 1, "agent": "codex", "options": ["--dns"]}') == \
            {"version": 1, "agent": "codex", "options": ["--dns"]}
        with pytest.raises(ValueError, match="not allowed in a project configuration"):
            s.checked_project_document(a, path, b'{"version": 1, "agent": "codex", "options": ["--last-config"]}')
    elif scenario == "sad":
        with pytest.raises(ValueError, match="is for opencode"):
            s.checked_project_document(a, path, b'{"version": 1, "agent": "opencode"}')
    else:
        with pytest.raises(ValueError, match="invalid JSON"):
            s.checked_project_document(a, path, b"\xff")


def test_merge_config(scenario):
    document = {"options": ["--dns", "--log-dir", "/l"], "agent_args": ["run"], "workspaces": ["/extra"]}
    argv = {"happy": ["codex"], "sad": ["codex", "--workspace", "/main", "--", "own"],
            "edge": ["codex", "--workspace=/main,/extra", "--log-dir", "/mine"]}[scenario]
    args = s.parse_args(argv)
    merged = s.merge_config(argv, args, document)
    expected_workspaces = {"happy": f"{os.getcwd()},/extra", "sad": "/main,/extra", "edge": "/main,/extra"}[scenario]
    assert merged[merged.index("--workspace") + 1] == expected_workspaces
    assert merged[merged.index("--") + 1:] == (["own"] if scenario == "sad" else ["run"])
    final = s.parse_args(merged)
    assert final.log_dir == Path("/mine" if scenario == "edge" else "/l")
    assert final.workspaces[0] == ("/main" if scenario != "happy" else os.getcwd())


def test_merge_config_credential_copy(scenario, tmp_path):
    """A --copy of a login file is an auth choice: the command line's replaces the project file's."""
    notes = tmp_path / "notes.txt"
    notes.write_text("notes\n")  # (validate refuses a --copy whose file is not there: review 0.2.92 launcher r1)
    credential = f"{Path.home()}/.claude/.credentials.json:.claude/.credentials.json"
    document = {"options": ["--copy", f"{notes}:notes.txt", "--copy", credential, "--dns"]}
    cli = {"happy": ["--no-auth"], "sad": ["--copy", f"{notes}:other.txt"],
           "edge": ["--copy=/secrets/auth.json:.codex/auth.json"]}[scenario]
    (tmp_path / "project").mkdir()
    argv = ["claude", "--workspace", str(tmp_path / "project"), *cli]
    final = s.parse_args(s.merge_config(argv, s.parse_args(argv), document))
    assert final.dns is True
    if scenario == "sad":  # a plain file on the command line leaves the file's login alone
        assert final.copy == [f"{notes}:notes.txt", credential, f"{notes}:other.txt"]
    else:
        assert credential not in final.copy and f"{notes}:notes.txt" in final.copy
        if scenario == "happy":
            s.validate(final)  # no "--no-auth conflicts with --copy of a credential file"


def test_copies_credential(scenario, tmp_path):
    if scenario == "happy":
        assert s.copies_credential("/anywhere/creds:.claude/.credentials.json")
        assert s.copies_credential("/backup/auth.json:x.json")
        assert s.copies_credential(f"{Path.home()}/.claude.json:state.json")
    elif scenario == "sad":
        assert not s.copies_credential("/etc/gitconfig:.gitconfig")
        assert not s.copies_credential("no-separator")
    else:  # another name or a symlink for a login file counts as well
        (Path.home() / ".codex").mkdir()
        (Path.home() / ".codex/auth.json").write_text("{}")
        (tmp_path / "link").symlink_to(Path.home() / ".codex/auth.json")
        assert s.copies_credential(f"{tmp_path}/link:token")
        assert s.copies_credential("/x:./.codex/../.codex/auth.json")


def test_check_copy_source(scenario, tmp_path):
    (Path.home() / ".ssh").mkdir()
    (Path.home() / ".ssh/id_ed25519").write_text("key")
    if scenario == "happy":
        plain = tmp_path / "notes.txt"
        plain.write_text("x")
        assert s.check_copy_source(f"{plain}:notes.txt", warn=lambda _text: None) is None
        assert s.check_copy_source("no-separator") is None
    elif scenario == "sad":
        secret = Path.home() / ".local/share/sandbox-ai/secrets/TOKEN"
        secret.parent.mkdir(parents=True)
        secret.write_text("x")
        # You decide: copied, and the warning names what it is.
        said = []
        assert "sandbox-ai's own folder" in s.check_copy_source(f"{secret}:t", warn=said.append)
        assert "kernel" in s.check_copy_source("/proc/self/environ:env", warn=said.append)
        assert len(said) == 2 and all("read-only" in text for text in said)
    else:  # a private location is copied with a warning; a login copied in on purpose is the auth choice's
        warned = []
        text = s.check_copy_source("~/.ssh/id_ed25519:k", warn=warned.append)
        assert warned == [text] and ".ssh" in text
        (Path.home() / ".claude").mkdir()
        (Path.home() / ".claude/.credentials.json").write_text("{}")
        assert s.check_copy_source("~/.claude/.credentials.json:.claude/.credentials.json", warn=warned.append) is None
        assert len(warned) == 1


def test_private_source(scenario, tmp_path):
    (Path.home() / ".aws").mkdir()
    if scenario == "happy":
        (tmp_path / "data").mkdir()
        assert s.private_source("--mount", str(tmp_path / "data")) is None
    elif scenario == "sad":
        assert ".aws" in s.private_source("--mount", "~/.aws")
        assert "sandbox-ai's own folder" in s.private_source("--copy", "~/.config/sandbox-ai/defaults.json")
        assert "kernel" in s.private_source("--copy", "/proc/self/environ")
    else:  # what cannot be resolved is for the start to say
        assert s.private_source("--copy", "\0") is None


def test_auth_choices(scenario):
    if scenario == "happy":
        assert s.auth_choices(["--dns", "--auth-file", "/a", "--copy-auth"]) == {1, 2, 3}
    elif scenario == "sad":
        assert s.auth_choices(["--copy", "/etc/hosts:hosts", "--log-dir", "--copy-auth"]) == set()
    else:
        assert s.auth_choices(["--copy=/b/auth.json:a", "--copy", "/c:.codex/auth.json", "--copy"]) == {0, 1, 2}


def test_claude_default_settings(scenario, tmp_path):
    home = tmp_path / "home"
    settings = home / ".claude/settings.json"
    if scenario == "sad":
        settings.parent.mkdir(parents=True)
        settings.write_text("{broken")
        s.claude_default_settings(home)
        assert settings.read_text() == "{broken"
        return
    if scenario == "edge":
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"model": "sonnet", "theme": "dark",
                                        "modelSettings": {"claude-opus-5-5": {"effortLevel": "max"}}}))
    s.claude_default_settings(home)
    document = json.loads(settings.read_text())
    if scenario == "happy":
        assert document == {"model": "claude-opus-5-5", "modelSettings": {"claude-opus-5-5": {"effortLevel": "high"}},
                            "preferredNotifChannel": "terminal_bell"}  # (a bell when it waits: the app's tab shows it)
        assert settings.stat().st_mode & 0o777 == 0o600
    else:
        # Existing choices win; only missing keys are added.
        assert document["model"] == "sonnet" and document["theme"] == "dark"
        assert document["modelSettings"]["claude-opus-5-5"]["effortLevel"] == "max"
        assert document["preferredNotifChannel"] == "terminal_bell"


def test_claude_default_settings_keeps_the_notification_channel_of_the_human(tmp_path):
    home = tmp_path / "home"
    settings = home / ".claude/settings.json"
    settings.parent.mkdir(parents=True)
    for own in ("notifications_disabled", "iterm2", "auto"):
        settings.write_text(json.dumps({"preferredNotifChannel": own}))
        s.claude_default_settings(home)
        assert json.loads(settings.read_text())["preferredNotifChannel"] == own


def test_state_dir_lock(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    lock = home / s.STATE_LOCK
    if scenario == "happy":
        with s.state_dir_lock(home) as fd:
            assert lock.read_text() == f"{os.getpid()}\n" and stat.S_IMODE(lock.stat().st_mode) == 0o600
            # A second run on the same directory stops at once, naming the directory and the holder.
            with pytest.raises(ValueError, match=f"--state-dir {home} is in use by another run \\(PID {os.getpid()}\\)"):
                with s.state_dir_lock(home):
                    pass
            # Not inherited: no child (the sandbox, the agent) holds the lock.
            assert fcntl.fcntl(fd, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
            children = subprocess.run(["ls", "/proc/self/fd"], close_fds=False, capture_output=True, text=True)
            assert str(fd) not in children.stdout.split()
        with s.state_dir_lock(home):  # released with the run; the stale PID is overwritten
            assert lock.read_text() == f"{os.getpid()}\n"
    elif scenario == "sad":
        # The agent can write the HOME: a planted symlink or hard link never makes us write elsewhere.
        target = tmp_path / "target"
        target.write_text("keep")
        lock.symlink_to(target)
        with pytest.raises(ValueError, match="cannot open its lock file"):
            with s.state_dir_lock(home):
                pass
        lock.unlink()
        os.link(target, lock)
        with pytest.raises(ValueError, match="not a private regular file"):
            with s.state_dir_lock(home):
                pass
        assert target.read_text() == "keep"
    else:
        os.mkfifo(lock)  # never blocks on a FIFO
        with pytest.raises(ValueError, match="not a private regular file"):
            with s.state_dir_lock(home):
                pass


def test_update_json_defaults(scenario, tmp_path):
    home = tmp_path / "home"
    target = home / "sub/state.json"
    target.parent.mkdir(parents=True)

    def add_k(document):
        changed = "k" not in document
        document.setdefault("k", 1)
        return changed

    if scenario == "sad":
        # A planted symlink is refused, never followed or replaced.
        outside = tmp_path / "outside.json"
        outside.write_text("{}")
        target.symlink_to(outside)
        with pytest.raises(ValueError):
            s.update_json_defaults(home, "sub/state.json", add_k)
        assert outside.read_text() == "{}" and target.is_symlink()
        return
    if scenario == "edge":
        target.write_text("[1, 2]")  # Valid JSON but not an object: untouched, with a reason.
        assert "JSON object" in s.update_json_defaults(home, "sub/state.json", add_k)
        assert target.read_text() == "[1, 2]"
        big = json.dumps({"pad": "x" * 64})
        target.write_text(big)  # Over the given limit: refused, file kept, reason names the limit.
        assert "16 bytes" in s.update_json_defaults(home, "sub/state.json", add_k, limit=16)
        assert target.read_text() == big
        # Nothing to add: the bytes and the inode stay, so concurrent writers keep their data.
        original = '{"k": 2,   "x": "\\u00e4"}'
        target.write_text(original)
        inode = target.stat().st_ino
        assert s.update_json_defaults(home, "sub/state.json", add_k) is None
        assert target.read_text() == original and target.stat().st_ino == inode
        # A lone surrogate the agent left in a kept HOME's file (a JSON escape, which no UTF-8 text can hold): the
        # defaults are still added - its own text as the escape it was, the rest as written - never a start that
        # ends on "'utf-8' codec can't encode character".
        target.write_text('{"x": "\\ud800", "projects": {"/home/j\u00f6rg": {"\\udfff": 1}}}', encoding="utf-8")
        assert s.update_json_defaults(home, "sub/state.json", add_k) is None
        text = target.read_text(encoding="utf-8")
        assert json.loads(text) == {"x": "\ud800", "projects": {"/home/j\u00f6rg": {"\udfff": 1}}, "k": 1}
        assert "/home/j\u00f6rg" in text and "\\ud800" in text and "\\udfff" in text
        assert [p.name for p in target.parent.iterdir()] == ["state.json"]
        return
    assert s.update_json_defaults(home, "sub/state.json", add_k) is None
    assert json.loads(target.read_text()) == {"k": 1}
    assert target.stat().st_mode & 0o777 == 0o600
    assert [p.name for p in target.parent.iterdir()] == ["state.json"]
    # Non-ASCII text is kept as written, not turned into escapes.
    target.write_text(json.dumps({"projects": {"/home/jörg": {}}}, ensure_ascii=False), encoding="utf-8")
    assert s.update_json_defaults(home, "sub/state.json", add_k) is None
    assert "/home/jörg" in target.read_text(encoding="utf-8")


def test_claude_default_state(scenario, tmp_path):
    home = tmp_path / "home"
    state = home / ".claude.json"
    credentials = home / ".claude/.credentials.json"
    credentials.parent.mkdir(parents=True)
    oauth = {"accessToken": "a", "refreshToken": "r", "expiresAt": int(time.time() * 1000) + 3600_000}
    if scenario == "sad":
        # No usable login: leave onboarding (and its login step) to Claude.
        credentials.write_text("{}")
        s.claude_default_state(home)
        assert not state.exists()
        # A planted ~/.claude symlink is refused before anything is read through it.
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / ".credentials.json").write_text(json.dumps({"claudeAiOauth": oauth}))
        shutil.rmtree(home / ".claude")
        (home / ".claude").symlink_to(outside)
        with pytest.raises(ValueError):
            s.claude_default_state(home)
        assert not state.exists()
        return
    if scenario == "edge":
        # A refresh token past its expiry cannot log in: keep onboarding's login step.
        expired = {**oauth, "refreshTokenExpiresAt": int(time.time() * 1000) - 1000}
        credentials.write_text(json.dumps({"claudeAiOauth": expired}))
        s.claude_default_state(home)
        assert not state.exists()
    credentials.write_text(json.dumps({"claudeAiOauth": oauth}))
    if scenario == "edge":
        # Real host files grow past CONFIG_LIMIT through project history.
        projects = {f"/p{i}": {"history": ["x" * 100] * 10} for i in range(s.CONFIG_LIMIT // 1000 + 1)}
        state.write_text(json.dumps({"theme": "light", "hasCompletedOnboarding": False,
                                     "oauthAccount": {"emailAddress": "x"}, "projects": projects}))
        assert state.stat().st_size > s.CONFIG_LIMIT
    s.claude_default_state(home)
    document = json.loads(state.read_text())
    if scenario == "happy":
        assert document == {"hasCompletedOnboarding": True, "theme": "dark"}
        assert state.stat().st_mode & 0o777 == 0o600
    else:
        assert document["hasCompletedOnboarding"] is True and document["theme"] == "light"
        assert document["oauthAccount"] == {"emailAddress": "x"} and document["projects"] == projects


def test_printable(scenario):
    text = {"happy": "plain ä text\n\tok", "sad": "\x1b]52;c;cGF5\x07\r", "edge": "a‮b\x9bc"}[scenario]
    expected = {"happy": text, "sad": "\\x1b]52;c;cGF5\\x07\\x0d", "edge": "a\\u202eb\\x9bc"}[scenario]
    assert s.printable(text) == expected


def exposure_args(tmp_path, *options):
    for name in ("work", "rw", "ro", "state", "outside"):
        (tmp_path / name).mkdir(exist_ok=True)
    (tmp_path / "state").chmod(0o700)  # (a HOME is yours alone: validate refuses another mode - launcher r1)
    return s.parse_args(["opencode", "--workspace", str(tmp_path / "work"), "--mount", f"{tmp_path / 'rw'}:/mnt/rw:rw",
                         "--mount", f"{tmp_path / 'ro'}:/mnt/ro:ro", "--state-dir", str(tmp_path / "state"), *options])


def test_exposed_trees(scenario, tmp_path):
    options = {"happy": [], "sad": [], "edge": []}[scenario]
    args = exposure_args(tmp_path, *options)
    if scenario == "sad":
        args.state_dir = None
    trees = s.exposed_trees(args)
    expected = [tmp_path / "work", tmp_path / "rw"] + ([] if scenario == "sad" else [tmp_path / "state"])
    assert trees == expected  # read-only mounts are not writable by the agent
    assert tmp_path / "ro" not in trees


def test_check_host_source(scenario, tmp_path):
    args = exposure_args(tmp_path)
    (tmp_path / "outside/config.json").write_text("{}")
    if scenario == "happy":
        s.check_host_source(args, tmp_path / "outside/config.json", "--local-config")
        return
    if scenario == "sad":
        # Inside the workspace, the rw mount or the persistent HOME: you decide - given (also before it exists), and
        # the warning says what a link the agent puts there could do.
        for path in [tmp_path / "work/cfg.json", tmp_path / "rw/x", tmp_path / "state/.ssh/id",
                     tmp_path / "outside/../work/cfg.json"]:
            said = []
            assert s.check_host_source(args, path, "--auth-file", warn=said.append) == said[0]
            assert "agent can change" in said[0] and "another file of yours" in said[0] and "read-only" in said[0]
        # What sandbox-ai keeps: it never follows a link a sandbox could have planted on the way (an earlier run's).
        (tmp_path / "work/real").mkdir(parents=True)
        (tmp_path / "work/planted").symlink_to(tmp_path / "work/real")
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(s, "exposed_before", lambda: [tmp_path / "work"])
            with pytest.raises(ValueError, match="goes through the link .* does not follow it"):
                s.check_host_source(args, tmp_path / "work/planted/cfg.json", "--auth-file", warn=said.append)
        return
    # A host symlink outside that leads into the workspace counts by its target.
    (tmp_path / "outside/link.json").symlink_to(tmp_path / "work/cfg.json")
    said = []
    s.check_host_source(args, tmp_path / "outside/link.json", "--auth-file", warn=said.append)
    assert "agent can change" in said[0]


def test_check_host_sources(scenario, tmp_path, monkeypatch):
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside/auth.json").write_text("{}")
    if scenario == "happy":
        s.validate(exposure_args(tmp_path, "--auth-file", str(tmp_path / "outside/auth.json")))
        return
    if scenario == "sad":
        (tmp_path / "work").mkdir()
        (tmp_path / "work/data").mkdir()
        cases = [["--local-config", str(tmp_path / "work/x.json")],
                 ["--copy", f"{tmp_path / 'work/x.json'}:.config/x"],
                 ["--mount", f"{tmp_path / 'work/data'}:/mnt/data:ro"],
                 ["--mount", f"{tmp_path / 'rw'}:/mnt/again:ro"]]
        (tmp_path / "work/x.json").write_text("{}")
        said = collect_warnings(monkeypatch)
        for options in cases:  # you decide: given, each with its warning
            del said[:]
            s.validate(exposure_args(tmp_path, *options))
            assert any("agent can change" in text for text in said), (options, said)
        # --log-dir and --gui-vnc (bound rw) in sandbox-ai's own folders: given, with a warning too.
        for option in ("--log-dir", "--gui-vnc"):
            for folder, words in (("runs/x", "(sandbox-ai's own folder|sandbox-ai's runs)"),
                                  ("sessions", "sandbox-ai's own folder")):
                del said[:]
                s.validate(exposure_args(tmp_path, option, str(Path.home() / ".local/state/sandbox-ai" / folder)))
                assert any(re.search(f"{option} .*{words}", text) for text in said), (option, folder, said)
        return
    # The persistent HOME in a workspace, where it could be committed or swapped: given, said.
    (tmp_path / "work").mkdir()
    (tmp_path / "work/.state").mkdir(mode=0o700)
    said = collect_warnings(monkeypatch)
    s.validate(s.parse_args(["codex", "--workspace", str(tmp_path / "work"),
                             "--state-dir", str(tmp_path / "work/.state")]))
    assert any("--state-dir" in text and "agent can change" in text for text in said), said


def test_watch_added_workspace(scenario, tmp_path, monkeypatch):
    rt = s.RUNTIME
    monkeypatch.setattr(rt, "FILE_ROOTS_ADDED", [])
    monkeypatch.setattr(rt, "FILE_LOGGING", threading.Event())
    real = tmp_path / "lib"
    real.mkdir()
    monkeypatch.setattr(rt.os.path, "isdir", lambda path: path in ("/workspaces/lib", str(real)))
    if scenario == "happy":
        assert rt.watch_added_workspace("/workspaces/lib") is False  # no file log in this run
        rt.FILE_LOGGING.set()
        assert rt.watch_added_workspace("/workspaces/lib") is True
        assert rt.FILE_ROOTS_ADDED == ["/workspaces/lib"]
    elif scenario == "sad":
        # Only the place an added workspace has: never another directory, nothing with a slash or "..".
        for value in ["/root", "/workspaces/a/b", "/workspaces/..", "/workspaces/", None, str(real)]:
            with pytest.raises(ValueError, match="watch"):
                rt.watch_added_workspace(value)
        assert rt.FILE_ROOTS_ADDED == []
    else:
        with pytest.raises(ValueError, match="no directory"):
            rt.watch_added_workspace("/workspaces/missing")


def test_host_sources(scenario, tmp_path):
    (tmp_path / "outside/auth.json").parent.mkdir(exist_ok=True)
    options = {"happy": [], "sad": ["--auth-file", str(tmp_path / "outside/auth.json")],
               "edge": ["--local-config", str(tmp_path / "outside/local.json")]}[scenario]
    found = s.host_sources(exposure_args(tmp_path, *options))
    labels = [label for _, label in found]
    # Always the run directory and your rules: a workspace added during the run is held to them as well.
    assert any(label.startswith("The run directory") for label in labels) and "Your rules (XDG_CONFIG_HOME)" in labels
    if scenario == "sad":
        assert (str(tmp_path / "outside/auth.json"), "--auth-file") in [(str(p), l) for p, l in found]
    if scenario == "edge":
        assert "--local-config" in labels


def test_host_stores(scenario, tmp_path, monkeypatch):
    """Security finding M2: the stores are protected whatever the start's agent and kit options (every sandbox, or
    the next start of another agent, reads them); only the plugin installer's own start may hold the plugin store."""
    options = {"happy": [], "sad": ["--no-default-kit", "--no-memory", "--no-plugins"], "edge": []}[scenario]
    args = exposure_args(tmp_path, *options)
    stores = [label for _, label in s.host_stores(args)]
    for label in ("the default kit of claude", "the default kit of opencode", "the kits directory",
                  "the project memory", "the plugin store"):
        assert label in stores, label
    if scenario == "edge":
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
        store = tmp_path / "data" / "sandbox-ai" / "plugins" / "claude"
        store.mkdir(parents=True)
        installer = s.parse_args(["claude", "--no-plugins", "--state-dir", str(store), "--workspace",
                                  str(tmp_path / "work")])
        held = [str(path) for path, _ in s.host_stores(installer)]
        assert str(store) not in held, "the installer's own start writes its store"
        other = s.parse_args(["claude", "--state-dir", str(store), "--workspace", str(tmp_path / "work")])
        assert str(store) in [str(path) for path, _ in s.host_stores(other)], "with plugins on it is no installer"


def test_check_stores(scenario, tmp_path):
    store = tmp_path / "kits"
    store.mkdir()
    if scenario == "happy":
        s.check_stores([tmp_path / "work"], [(store, "the kits directory")])
    elif scenario == "sad":  # you decide: given, and the warning says what every sandbox would get
        said = []
        assert s.check_stores([store / "mine"], [(store, "the kits directory")], warn=said.append) == said
        assert "lies inside the kits directory" in said[0] and "every sandbox" in said[0] and "read-only" in said[0]
    else:
        # A store reached through a link counts by its target.
        (tmp_path / "link").symlink_to(store)
        said = s.check_stores([store], [(tmp_path / "link", "the kits directory")], warn=lambda _text: None)
        assert said and "the kits directory" in said[0]


def test_workspace_checks(scenario, tmp_path):
    options = {"happy": [], "sad": ["--workspace-ro"], "edge": []}[scenario]
    args = exposure_args(tmp_path, *options)
    args.sandbox_home = tmp_path / "home" if scenario == "edge" else None
    args.mode_other_workspaces_ro = False
    checks = s.workspace_checks(args, tmp_path / "session")
    assert checks["workspaces"] == [{"host": str(tmp_path / "work"), "sandbox": "/work",
                                     "mode": "ro" if scenario == "sad" else "rw"}]
    assert checks["read_only"] is (scenario == "sad")
    # Every mount (read-only ones too) and the persistent HOME: a later workspace may overlap none.
    assert {str(tmp_path / n) for n in ("rw", "ro", "state")} <= set(checks["trees"])
    assert (str(tmp_path / "home") in checks["trees"]) is (scenario == "edge")
    assert [str(tmp_path / "session"), "The run's session directory"] in checks["private"]
    json.dumps(checks)


def test_check_tiocsti(scenario, tmp_path, monkeypatch):
    sysctl = tmp_path / "legacy_tiocsti"
    monkeypatch.setattr(s, "TIOCSTI_SYSCTL", sysctl)
    if scenario == "happy":
        sysctl.write_text("0\n")
        s.check_tiocsti()
        return
    if scenario == "sad":
        sysctl.write_text("1\n")
    # edge: no sysctl at all means a kernel before 6.2, which always allows TIOCSTI.
    with pytest.raises(ValueError, match="TIOCSTI"):
        s.check_tiocsti()


def test_claude_state_subset(scenario, tmp_path):
    source = tmp_path / ".claude.json"
    if scenario == "sad":
        source.write_text("[1]")
        assert s.claude_state_subset(source) is None
        source.write_text("{broken")
        assert s.claude_state_subset(source) is None
        return
    document = {"oauthAccount": {"emailAddress": "a@example.org"}, "userID": "u", "theme": "dark",
                "mcpServers": {"db": {"env": {"TOKEN": "secret"}}}, "projects": {"/home/me/x": {}}}
    source.write_text(json.dumps(document))
    if scenario == "edge":
        # A host file managed as a symlink (dotfiles) is followed on the host side.
        real = tmp_path / "dotfiles.json"
        source.rename(real)
        source.symlink_to(real)
    subset = json.loads(s.claude_state_subset(source))
    assert subset == {"oauthAccount": {"emailAddress": "a@example.org"}, "userID": "u", "theme": "dark"}


def test_copy_auth_file(scenario, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"oauthAccount": {"x": 1}, "mcpServers": {"a": {}}}))
    if scenario == "happy":
        s.copy_auth_file(source, home, ".codex/auth.json")
        assert (home / ".codex/auth.json").read_bytes() == source.read_bytes()
    elif scenario == "sad":
        source.write_text("{broken")
        assert s.copy_auth_file(source, home, ".claude.json") is None
        assert not (home / ".claude.json").exists()
    else:
        s.copy_auth_file(source, home, ".claude.json")
        assert json.loads((home / ".claude.json").read_text()) == {"oauthAccount": {"x": 1}}
        assert (home / ".claude.json").stat().st_mode & 0o777 == 0o600


def test_replace_private(scenario, tmp_path):
    home = tmp_path / "home"
    target = home / ".config/app/config.json"
    if scenario == "sad":
        target.parent.mkdir(parents=True)
        outside = tmp_path / "outside"
        outside.write_text("keep")
        target.symlink_to(outside)
        with pytest.raises(ValueError):
            s.replace_private(b"new", home, ".config/app/config.json")
        assert outside.read_text() == "keep"
        return
    home.mkdir()
    assert s.replace_private(b"one", home, ".config/app/config.json") is True
    assert target.read_bytes() == b"one" and target.stat().st_mode & 0o777 == 0o600
    if scenario == "edge":
        inode = target.stat().st_ino
        assert s.replace_private(b"one", home, ".config/app/config.json") is False
        assert target.stat().st_ino == inode
        target.unlink()
        os.mkfifo(target)  # A planted FIFO is replaced without being opened.
        assert s.replace_private(b"two", home, ".config/app/config.json") is True
        assert target.read_bytes() == b"two"


def test_timestamp_ms(scenario):
    values = {"happy": [0, 1, time.time() * 1000, 2 ** 53 - 1],
              "sad": [-1, 2 ** 53, 10 ** 400, float("inf"), float("nan"), True, "1", None],
              "edge": [0.5, 1e15]}[scenario]
    assert all(bool(s.timestamp_ms(v)) == (scenario != "sad") for v in values)


def test_credential_digest(scenario, tmp_path):
    path = tmp_path / "credentials.json"
    if scenario == "sad":
        assert s.credential_digest(path) is None
        return
    path.write_text("a" if scenario == "happy" else "")
    digest = s.credential_digest(path)
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
    path.write_text("b")
    assert s.credential_digest(path) != digest


def test_claude_writeback_state(scenario, tmp_path):
    host, sandbox = tmp_path / "host.json", tmp_path / "home/.claude/.credentials.json"
    soon = (time.time() + 3600) * 1000
    if scenario != "sad":
        claude_credentials(host, soon)
        claude_credentials(sandbox, soon)
    state = s.claude_writeback_state((host, sandbox))
    if scenario == "sad":
        assert state == {"host": None, "host_login": False, "tokens": None}
        return
    assert state["host"] == s.oauth_token_digest(s.claude_oauth(host)) and state["host_login"] is True
    assert state["tokens"] == {"accessToken": "access-fixture", "refreshToken": "refresh-fixture", "expiresAt": soon}
    if scenario == "edge":
        assert "access-fixture" not in state["host"]


def test_claude_writeback(scenario, tmp_path):
    home = tmp_path / "home"
    host, sandbox = tmp_path / "host/.claude/.credentials.json", home / ".claude/.credentials.json"
    soon, later = (time.time() + 3600) * 1000, (time.time() + 7200) * 1000
    claude_credentials(sandbox, soon)
    if scenario == "sad":
        # No host login before: the sandbox never creates one; the agent's tokens stay inside.
        before = s.claude_writeback_state((host, sandbox))
        claude_credentials(sandbox, later, refresh="forged")
        assert s.claude_writeback(home, (host, sandbox), before) is None
        assert not host.exists()
        # Review finding: a host file without a login (e.g. only MCP OAuth tokens) must not receive one either.
        host.parent.mkdir(parents=True)
        host.write_text(json.dumps({"mcpOAuth": {"srv": {"accessToken": "m"}}}))
        before = s.claude_writeback_state((host, sandbox))
        claude_credentials(sandbox, later, refresh="forged-again")
        assert s.claude_writeback(home, (host, sandbox), before) is None
        assert "claudeAiOauth" not in json.loads(host.read_text())
        return
    claude_credentials(host, soon)
    before = s.claude_writeback_state((host, sandbox))
    if scenario == "happy":
        assert s.claude_writeback(home, (host, sandbox), before) is None  # nothing refreshed, nothing written
    # Regression: Claude on the host rewrote its file for another reason (an MCP OAuth token) while the
    # sandbox refreshed the login. The login itself is unchanged, so the rotated tokens must still go back;
    # dropping them left the host with a used-up refresh token and the next start with "Login expired".
    claude_credentials(sandbox, later, refresh="rotated")
    document = json.loads(host.read_text())
    document["mcpOAuth"] = {"srv": {"accessToken": "m"}}
    host.write_text(json.dumps(document))
    if scenario == "happy":
        assert "written back" in s.claude_writeback(home, (host, sandbox), before)
        written = json.loads(host.read_text())
        assert written["claudeAiOauth"]["refreshToken"] == "rotated" and written["mcpOAuth"]["srv"]["accessToken"] == "m"
        return
    # edge: the user logged in again on the host during the run; the host's login wins.
    claude_credentials(sandbox, later, refresh="rotated")
    claude_credentials(host, soon, refresh="host-relogin")
    assert "changed during the run; kept that one" in s.claude_writeback(home, (host, sandbox), before)
    assert json.loads(host.read_text())["claudeAiOauth"]["refreshToken"] == "host-relogin"
    # A symlinked ~/.claude in the sandbox is refused before anything is read through it.
    target = tmp_path / "elsewhere"
    target.mkdir()
    shutil.rmtree(home / ".claude")
    (home / ".claude").symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        s.claude_writeback(home, (host, sandbox), before)


def test_load_mcp_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_mcp_module()
    else:
        module = s.load_mcp_module()
        assert callable(module.ensure_running) and "demo" in module.BUILTIN
        assert module.launcher().parse_args is s.parse_args  # this launcher, not a second copy of it
        if scenario == "edge":
            assert s.load_mcp_module() is not module


def test_load_vpn_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_vpn_module()
    else:
        module = s.load_vpn_module()
        assert callable(module.agent_up) and module.PROFILE_NAME == s.VPN_PROFILE_NAME
        # The module sees this launcher as loaded, what a caller replaced in it included.
        monkeypatch.setattr(s, "podman_command", lambda a, *args: ["fake-podman", *args])
        assert module.launcher().podman_command(None, "ps") == ["fake-podman", "ps"]
        if scenario == "edge":
            assert s.load_vpn_module() is not module


def test_load_activity_module(scenario, monkeypatch, tmp_path):
    if scenario == "sad":
        monkeypatch.setattr(s, "HERE", tmp_path)
        with pytest.raises(FileNotFoundError):
            s.load_activity_module()
    else:
        module = s.load_activity_module()
        assert callable(module.start) and "prompt" in module.KINDS
        if scenario == "edge":
            assert s.load_activity_module() is not module


def test_start_activity(scenario, monkeypatch, tmp_path, capsys):
    a = SimpleNamespace(log_dir=tmp_path / "logs", probe=False, mcp_socket_dir=None, run_id="claude-1", agent="claude",
                        backend="bwrap", pod_name=None, tmux_socket_dir=None, session=None, state_dir=None,
                        control_dir=None, workspaces=[str(tmp_path / "w")])
    cfg = {"env": {"API_TOKEN": "tok-123456"}, "secret_names": []}
    if scenario == "happy":  # a timeline in the log directory, also before the agent wrote anything
        (tmp_path / "logs").mkdir()
        collector = s.start_activity(a, tmp_path / "home", None, cfg)
        collector.finish(0)
        records = [json.loads(line) for line in (tmp_path / "logs" / "activity.jsonl").read_text().splitlines()]
        assert [r["details"]["event"] for r in records] == ["start", "stop"]
        assert records[0]["details"]["workspaces"] == [{"host": str(tmp_path / "w"), "sandbox": "/work"}]
    elif scenario == "sad":  # probes, MCP servers and runs without a log directory keep no timeline
        for change in ({"probe": True}, {"mcp_socket_dir": tmp_path}, {"log_dir": None}):
            assert s.start_activity(SimpleNamespace(**{**vars(a), **change}), tmp_path, None, cfg) is None
    else:  # a broken activity module never fails the launch
        def broken():
            raise RuntimeError("broken")
        monkeypatch.setattr(s, "load_activity_module", broken)
        assert s.start_activity(a, tmp_path, None, cfg) is None
        assert "activity: not recorded" in capsys.readouterr().err


def test_mcp_socket_dir(scenario, tmp_path, monkeypatch):
    if scenario == "sad":
        monkeypatch.delenv("XDG_STATE_HOME", raising=False)
        assert s.mcp_socket_dir("x") == Path.home() / ".local/state/sandbox-ai/mcp/x/sock"
    else:
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / ("s" if scenario == "happy" else "with space")))
        name = "demo" if scenario == "happy" else "a_b-1"
        assert s.mcp_socket_dir(name) == tmp_path / ("s" if scenario == "happy" else "with space") / f"sandbox-ai/mcp/{name}/sock"


def test_mcp_instance(scenario, monkeypatch):
    if scenario == "happy":  # what check_mcp_names found
        a = argparse.Namespace(mcp=["pw"], mcp_limits=["pw:memory=2g"], mcp_instances={"pw": "pw.0123abcd"})
        assert s.mcp_instance(a, "pw") == "pw.0123abcd" and s.mcp_instance(a, "other") == "other"
    elif scenario == "sad":  # no limits of its own: the shared server itself, nothing loaded
        monkeypatch.setattr(s, "load_mcp_module", lambda: pytest.fail("nothing to look up"))
        assert s.mcp_instance(argparse.Namespace(mcp=["demo"], mcp_limits=[]), "demo") == "demo"
    else:  # not checked yet: found through the MCP module, once
        calls = []
        module = argparse.Namespace(start_limits=lambda a: {"demo": {"pids": 100}, "unused": {"pids": 100}},
                                    instance_of=lambda a, name: calls.append(name) or f"{name}.0123abcd")
        monkeypatch.setattr(s, "load_mcp_module", lambda: module)
        a = argparse.Namespace(mcp=["demo"], mcp_limits=["demo:pids=100"])
        assert s.mcp_instance(a, "demo") == "demo.0123abcd" and s.mcp_instance(a, "demo") == "demo.0123abcd"
        assert calls == ["demo"] and a.mcp_instances == {"demo": "demo.0123abcd"}


def test_mcp_plan(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    if scenario == "sad":
        assert s.mcp_plan(s.parse_args(["codex"])) == []
        return
    argv = ["codex", "--mcp", "demo"] + (["--mcp-limits", "demo:pids=100,memory=1g"] if scenario == "edge" else [])
    plan = s.mcp_plan(s.parse_args(argv))
    assert len(plan) == 1 and plan[0]["name"] == "demo"
    if scenario == "happy":  # the server's own limits, shared
        assert plan[0]["instance"] == "demo" and plan[0]["own_limits"] is False
        assert plan[0]["limits"]["memory"] == "8g" and plan[0]["limits"]["pids"] == 4096
    else:  # its own instance with them
        assert re.fullmatch(r"demo\.[0-9a-f]{8}", plan[0]["instance"]) and plan[0]["own_limits"] is True
        assert plan[0]["limits"]["memory"] == "1g" and plan[0]["limits"]["pids"] == 100
    assert plan[0]["socket"] == str(s.mcp_socket_dir(plan[0]["instance"]) / "server.sock")


def test_mcp_bridge_args(scenario):
    name = {"happy": "demo", "sad": "x", "edge": "a_b-1"}[scenario]
    assert s.mcp_bridge_args(name) == ["-I", "/sandbox/mcp_bridge.py", "--internal-mcp-bridge",
                                       f"/run/sandbox-mcp/{name}/server.sock"]


def test_mcp_agent_args(scenario):
    if scenario == "sad":
        assert s.mcp_agent_args(s.parse_args(["claude"])) == []
        assert s.mcp_agent_args(s.parse_args(["opencode", "--mcp", "demo"])) == []
    elif scenario == "happy":
        args = s.mcp_agent_args(s.parse_args(["claude", "--mcp", "demo"]))
        assert args[0] == "--mcp-config" and "demo" in json.loads(args[1])["mcpServers"]
    else:  # each server once, with its command, arguments, wait for a call and for its start
        args = s.mcp_agent_args(s.parse_args(["codex", "--mcp", "a", "--mcp", "a", "--mcp", "b"]))
        assert args.count("-c") == 8 and 'mcp_servers.b.command="python3"' in args
        assert f"mcp_servers.a.tool_timeout_sec={s.DEFAULT_MCP_TOOL_TIMEOUT}" in args


def test_mcp_tool_timeouts(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    config = tmp_path / "cfg" / "sandbox-ai" / "mcp.json"
    config.parent.mkdir(parents=True)
    if scenario == "happy":  # the definition's own, a helper's long one, the default for the rest
        config.write_text(json.dumps({"exec": {"command": ["srv"], "tool_timeout": 630}}))
        a = s.parse_args(["codex", "--mcp", "exec", "--mcp", "helper-claude-x", "--mcp", "demo"])
        assert s.mcp_tool_timeouts(a) == {"exec": 630, "helper-claude-x": s.LONG_TOOL_TIMEOUT,
                                          "demo": s.DEFAULT_MCP_TOOL_TIMEOUT}
    elif scenario == "sad":  # definitions that cannot be read: the default
        config.write_text("{")
        assert s.mcp_tool_timeouts(s.parse_args(["codex", "--mcp", "exec"])) == {"exec": s.DEFAULT_MCP_TOOL_TIMEOUT}
        assert s.mcp_tool_timeouts(s.parse_args(["codex"])) == {}
    else:  # only helpers and boards: no definition is read at all
        config.write_text("{")
        a = s.parse_args(["codex", "--mcp", "team-app", "--mcp", "team-app"])
        assert s.mcp_tool_timeouts(a) == {"team-app": s.LONG_TOOL_TIMEOUT}


def test_mcp_serve(scenario, tmp_path):
    import threading, time as clock
    sock = tmp_path / "s.sock"
    if scenario == "sad":
        with pytest.raises(OSError):
            s.mcp_serve(str(tmp_path / "missing-dir" / "s.sock"), ["cat"])
        return
    if scenario == "edge":
        sock.write_text("stale")  # A stale socket file is replaced.
    command = ["cat"] if scenario == "happy" else ["/nonexistent/server"]
    threading.Thread(target=s.mcp_serve, args=(str(sock), command), kwargs={"cwd": str(tmp_path)}, daemon=True).start()
    for _ in range(100):
        if sock.exists() and sock.is_socket():
            break
        clock.sleep(0.05)
    ping = b'{"jsonrpc": "2.0", "method": "ping", "id": 1}\n'

    def exchange(data=ping):
        client = socket.socket(socket.AF_UNIX)
        client.settimeout(10)
        client.connect(str(sock))
        client.sendall(data)
        client.shutdown(socket.SHUT_WR)
        received = b""
        try:
            while chunk := client.recv(100):
                received += chunk
        except ConnectionResetError:
            pass  # a failed server closes with unread input
        return received
    # cat sends the request back (no answer to it): once it ends, the relay answers the request still open - with
    # why it ended (tests/test_mcp_live_start.py).
    # (0.2.1: the reason ends with where the human sees more)
    unanswered = b'{"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": "sandbox-ai: the MCP server ended ' \
                 b'before it answered (exit status 0, nothing on its error output); the human sees more: sandbox-ai ' \
                 b'mcp list"}}\n'
    # A server that cannot be started answers the request with why, instead of closing without a word (0.2.1).
    not_started = b'{"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": "sandbox-ai: the MCP server could ' \
                  b'not be started (No such file or directory); the human sees more: sandbox-ai mcp list"}}\n'
    assert exchange() == (ping + unanswered if scenario == "happy" else not_started)
    # One failing or finished instance never takes the listener down.
    assert exchange() == (ping + unanswered if scenario == "happy" else not_started)
    if scenario == "happy":
        # What is not one JSON message never reaches the server: the relay answers it.
        answer = json.loads(exchange(b"echo\n"))
        assert answer["error"]["code"] == -32700 and answer["id"] is None


def test_mcp_show_hint(scenario):
    """Where the human sees more about a server that failed: its name (an instance's NAME.HASH: NAME), else the list."""
    if scenario == "happy":
        assert s.RUNTIME.mcp_show_hint("gowitness.ab12cd") == "the human sees more: sandbox-ai mcp show gowitness"
    elif scenario == "sad":
        assert s.RUNTIME.mcp_show_hint("x; rm -rf /") == "the human sees more: sandbox-ai mcp list"  # never echoed
    else:
        assert s.RUNTIME.mcp_show_hint(None) == s.RUNTIME.mcp_show_hint("a" * 33) == \
            "the human sees more: sandbox-ai mcp list"


def test_mcp_failure_record(scenario, tmp_path):
    """A server's failure lands in its safeguards records (mcp list/show, doctor read it), redacted and bounded."""
    path = tmp_path / "safeguards.jsonl"
    env = {"SANDBOX_AI_MCP_RECORDS": str(path), "SANDBOX_AI_MCP_INSTANCE": "gowitness.ab12"}
    if scenario == "happy":
        entry = s.RUNTIME.mcp_failure_record("ended before it answered", "exit status 126", "sandbox-ai mcp check x",
                                             environ=env)
        written = json.loads(path.read_text().splitlines()[-1])
        assert written == entry and entry["target"] == "gowitness" and entry["kind"] == "mcp-server"
        assert entry["why"] == "exit status 126" and entry["fix"] == "sandbox-ai mcp check x"
    elif scenario == "sad":
        assert s.RUNTIME.mcp_failure_record("x", "y", "z", environ={}) is None  # no records file: nothing written
        assert not path.exists()
        (tmp_path / "elsewhere").write_text("")
        path.symlink_to(tmp_path / "elsewhere")  # never followed
        s.RUNTIME.mcp_failure_record("x", "y", "z", environ=env)
        assert (tmp_path / "elsewhere").read_text() == ""
    else:
        entry = s.RUNTIME.mcp_failure_record("w" * 1000, "\x1b[31mred\n" * 100, "f", environ=env)
        # (cut to 300 characters, then escaped: never a control character, never unbounded)
        assert len(entry["what"]) <= 300 and len(entry["why"]) <= 3 * 300 and "\x1b" not in entry["why"]


def test_mcp_answer_refused(scenario):
    """A connection that gets no server is answered with the reason on its first request (an agent then tells its
    human why), and closed; bounded in what it reads."""
    ours, theirs = socket.socketpair()
    with theirs:
        if scenario == "happy":
            theirs.sendall(b'{"jsonrpc": "2.0", "method": "initialize", "id": 7}\n')
            s.RUNTIME.mcp_answer_refused(ours, "its image is not there", wait=5)
            answer = json.loads(theirs.makefile("rb").readline())
            assert answer == {"jsonrpc": "2.0", "id": 7, "error": {"code": -32000,
                                                                   "message": "sandbox-ai: its image is not there"}}
        elif scenario == "sad":
            # A notification (no id), then something that is not JSON: never answered, the connection just closes.
            theirs.sendall(b'{"jsonrpc": "2.0", "method": "notifications/initialized"}\nnot json\n')
            theirs.shutdown(socket.SHUT_WR)
            s.RUNTIME.mcp_answer_refused(ours, "why", wait=5)
            assert theirs.makefile("rb").read() == b""
        else:
            # Nothing comes within the wait: it gives up without an answer (and never blocks longer).
            started = time.monotonic()
            s.RUNTIME.mcp_answer_refused(ours, "why", wait=0.2)
            assert time.monotonic() - started < 3
            assert theirs.makefile("rb").read() == b""


def test_sibling_module(scenario, monkeypatch):
    """The one loader of the files beside runtime.py (the bridge's, the agent helpers'): once, by name."""
    if scenario == "happy":
        module = s.RUNTIME.sibling_module("sandbox_ai_agent_helpers", "agent_helpers.py")
        assert module is s.RUNTIME.AGENT_HELPERS and module.__file__ == str(s.HERE / "agent_helpers.py")
        assert s.RUNTIME.hook_client.__module__ == s.RUNTIME.__name__ and callable(module.hook_client)
    elif scenario == "sad":
        monkeypatch.delitem(sys.modules, "sandbox_ai_absent", raising=False)
        with pytest.raises(FileNotFoundError):
            s.RUNTIME.sibling_module("sandbox_ai_absent", "absent_module.py")
        assert "sandbox_ai_absent" not in sys.modules  # (a failed load is not kept)
    else:
        # The bridge's module is the same one (a name is loaded once, wherever it is asked for).
        assert s.RUNTIME.sibling_module("sandbox_ai_mcp_bridge", s.RUNTIME.MCP_BRIDGE_FILE) is s.RUNTIME.mcp_bridge_module()



def test_part_code(scenario, tmp_path, monkeypatch):
    """The code of a part: from its source alone in a sandbox or container, cached like an import's on the host."""
    source = tmp_path / "part_x.py"
    source.write_text("VALUE = 1\n")
    scope = {}
    if scenario == "happy":
        exec(s.RUNTIME.part_code(source), scope)
        assert scope["VALUE"] == 1
    elif scenario == "sad":
        monkeypatch.setattr(s.RUNTIME, "SANDBOX_ROOTS", (str(tmp_path) + "/",))
        with pytest.raises(FileNotFoundError):
            s.RUNTIME.part_code(tmp_path / "absent.py")
    else:
        monkeypatch.setattr(s.RUNTIME, "SANDBOX_ROOTS", (str(tmp_path) + "/",))
        exec(s.RUNTIME.part_code(source), scope)
        assert scope["VALUE"] == 1 and not (tmp_path / "__pycache__").exists()  # (no cache written in a sandbox)

def test_mcp_bridge_module(scenario, monkeypatch):
    """runtime.py's bridge is mcp_bridge.py's: one module, loaded once, beside runtime.py."""
    if scenario == "happy":
        module = s.RUNTIME.mcp_bridge_module()
        assert s.RUNTIME.mcp_bridge_module() is module and module.__file__ == str(s.HERE / "mcp_bridge.py")
        assert callable(module.mcp_bridge) and module.MCP_SWITCHED == s.RUNTIME.MCP_SWITCHED
    elif scenario == "sad":
        monkeypatch.delitem(sys.modules, "sandbox_ai_mcp_bridge", raising=False)
        monkeypatch.setattr(s.RUNTIME, "MCP_BRIDGE_FILE", "absent_bridge.py")
        with pytest.raises(FileNotFoundError):
            s.RUNTIME.mcp_bridge_module()
        assert "sandbox_ai_mcp_bridge" not in sys.modules  # (a failed load is not kept)
    else:
        import inspect
        source = inspect.getsource(s.RUNTIME.mcp_bridge_module().connect_long)
        assert source == inspect.getsource(s.RUNTIME.connect_long)  # (the copy the module needs stays equal)


def test_mcp_bridge_connect(scenario, tmp_path):
    if scenario == "sad":
        with pytest.raises(RuntimeError, match="unavailable"):
            s.RUNTIME.mcp_bridge_connect(str(tmp_path / "absent.sock"))
        return
    path = tmp_path / ("x" * 120 if scenario == "edge" else "c.sock")
    if scenario == "edge":
        path.mkdir()
        path = path / "c.sock"
    server = s.RUNTIME.listen_unix(str(path))
    try:
        client = s.RUNTIME.mcp_bridge_connect(str(path))
        client.close()
    finally:
        server.close()


def test_mcp_bridge_replay(scenario, tmp_path, monkeypatch):
    import threading
    monkeypatch.setattr(s.RUNTIME.mcp_bridge_module(), "MCP_BRIDGE_REPLAY_SECONDS", 2)
    path = tmp_path / "r.sock"
    server = s.RUNTIME.listen_unix(str(path))
    seen = []

    def answer():
        connection, _ = server.accept()
        with connection:
            reader = connection.makefile("rb")
            request = json.loads(reader.readline())
            seen.append(request)
            if scenario == "sad":
                reply = {"jsonrpc": "2.0", "id": request["id"], "error": {"code": -1, "message": "no"}}
            else:
                reply = {"jsonrpc": "2.0", "id": request["id"], "result": {}}
            connection.sendall(b'{"jsonrpc": "2.0", "method": "notifications/message"}\n' +
                               (json.dumps(reply) + "\n").encode() + (b"after" if scenario == "edge" else b""))
            seen.append(reader.readline())
    threading.Thread(target=answer, daemon=True).start()
    initialize = {"jsonrpc": "2.0", "method": "initialize", "params": {"clientInfo": {"name": "codex"}}}
    kept = []
    result = s.RUNTIME.mcp_bridge_replay(str(path), initialize, b'{"method": "notifications/initialized"}\n', 7, kept)
    try:
        if scenario == "sad":
            assert result is None
            return
        client, rest = result
        assert kept == [{"jsonrpc": "2.0", "id": "sandbox-ai-bridge-7", "result": {}}]
        assert rest == (b"after" if scenario == "edge" else b"")
        client.close()
        deadline = time.monotonic() + 5
        while len(seen) < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert seen[0]["id"] == "sandbox-ai-bridge-7" and seen[0]["params"]["clientInfo"]["name"] == "codex"
        assert seen[1] == b'{"method": "notifications/initialized"}\n'
    finally:
        server.close()


def test_mcp_bridge(scenario, tmp_path, monkeypatch):
    if scenario == "sad":
        with pytest.raises(RuntimeError, match="unavailable"):
            s.mcp_bridge(str(tmp_path / "absent.sock"))
        return
    import threading
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(tmp_path / "b.sock"))
    server.listen(1)
    payload = b"x" * (300000 if scenario == "edge" else 5)
    def answer():
        connection, _ = server.accept()
        with connection:
            while connection.recv(65536):
                pass
            connection.sendall(payload)
    threading.Thread(target=answer, daemon=True).start()
    read_r, read_w = os.pipe()
    write_r, write_w = os.pipe()
    os.write(read_w, b"request")
    os.close(read_w)
    saved = os.dup(0), os.dup(1)
    os.dup2(read_r, 0)
    os.dup2(write_w, 1)
    received = []
    reader = threading.Thread(target=lambda: received.append(b"".join(iter(lambda: os.read(write_r, 65536), b""))))
    reader.start()
    try:
        assert s.mcp_bridge(str(tmp_path / "b.sock")) == 0
    finally:
        os.dup2(saved[0], 0)
        os.dup2(saved[1], 1)
        os.close(write_w)
        reader.join(10)
    assert received == [payload]


def test_config_key(scenario, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    if scenario == "happy":
        assert s.config_key(real / ".sandbox-ai.json") == real / ".sandbox-ai.json"
    elif scenario == "sad":
        # The file name itself is never followed, even when it is a link.
        (real / "target.json").write_text("{}")
        (real / ".sandbox-ai.json").symlink_to(real / "target.json")
        assert s.config_key(real / ".sandbox-ai.json").name == ".sandbox-ai.json"
    else:
        (tmp_path / "alias").symlink_to(real)
        assert s.config_key(tmp_path / "alias" / ".sandbox-ai.json") == real / ".sandbox-ai.json"


def test_read_config_bytes(scenario, tmp_path):
    path = tmp_path / "c.json"
    if scenario == "happy":
        path.write_bytes(b'{"a": 1}')
        assert s.read_config_bytes(path) == b'{"a": 1}'
    elif scenario == "sad":
        (tmp_path / "t.json").write_text("{}")
        path.symlink_to(tmp_path / "t.json")
        with pytest.raises(ValueError, match="symlink"):
            s.read_config_bytes(path)
        os.mkfifo(tmp_path / "fifo")
        with pytest.raises(ValueError, match="regular file"):
            s.read_config_bytes(tmp_path / "fifo")
    else:
        path.write_bytes(b"x" * (s.CONFIG_LIMIT + 1))
        with pytest.raises(ValueError, match="larger"):
            s.read_config_bytes(path)


def test_attach_frame(scenario):
    import struct as st
    kind, payload = {"happy": (b"d", b"ls\r"), "sad": (b"r", st.pack("!HH", 40, 120)), "edge": (b"d", b"")}[scenario]
    frame = s.attach_frame(kind, payload)
    assert frame[:1] == kind and st.unpack("!I", frame[1:5])[0] == len(payload) and frame[5:] == payload


def test_read_frames(scenario):
    import struct as st
    data = s.attach_frame(b"d", b"abc") + s.attach_frame(b"r", st.pack("!HH", 30, 100))
    if scenario == "happy":
        frames, rest = s.read_frames(data)
        assert frames == [(b"d", b"abc"), (b"r", st.pack("!HH", 30, 100))] and rest == b""
    elif scenario == "sad":
        frames, rest = s.read_frames(data[:10])  # an incomplete second header stays buffered
        assert frames == [(b"d", b"abc")] and rest == data[8:10]
    else:
        frames, rest = s.read_frames(data[:3])
        assert frames == [] and rest == data[:3]


def relay_round_trip(tmp_path, child_script, frames):
    import threading, time as clock
    sock = tmp_path / "attach.sock"
    command = [sys.executable, "-c", child_script]
    threading.Thread(target=s.attach_relay, args=(str(sock), command), daemon=True).start()
    for _ in range(200):
        if sock.exists():
            break
        clock.sleep(0.02)
    client = socket.socket(socket.AF_UNIX)
    client.settimeout(15)
    client.connect(str(sock))
    for frame in frames:
        client.sendall(frame)
    received = b""
    try:
        while chunk := client.recv(4096):
            received += chunk
    except ConnectionResetError:
        pass
    return received


def test_attach_relay(scenario, tmp_path):
    import struct as st
    script = ("import os,sys; r,c=os.get_terminal_size(0).lines,os.get_terminal_size(0).columns; "
              "print('SIZE',r,c,flush=True); line=sys.stdin.readline(); print('GOT',line.strip(),flush=True)")
    if scenario == "sad":
        out = relay_round_trip(tmp_path, "import sys; sys.exit(3)", [])
        assert out == b""  # the attach client ended: connection closed, relay keeps serving
        return
    size = (30, 100) if scenario == "happy" else (12, 345)
    out = relay_round_trip(tmp_path, script, [s.attach_frame(b"r", st.pack("!HH", *size)),
                                              s.attach_frame(b"d", b"hello\r")])
    assert f"SIZE {size[0]} {size[1]}".encode() in out and b"GOT hello" in out


def test_attach_client(scenario, tmp_path):
    import threading
    sock = tmp_path / "c.sock"
    if scenario == "sad":
        with pytest.raises(RuntimeError, match="not reachable"):
            s.attach_client(str(sock), os.open(os.devnull, os.O_RDONLY), os.open(os.devnull, os.O_WRONLY))
        # The sandbox swaps attach.sock for a symlink to another host socket of the user:
        # the client refuses instead of sending keystrokes there.
        victim = socket.socket(socket.AF_UNIX)
        victim.bind(str(tmp_path / "victim.sock"))
        victim.listen(1)
        victim.settimeout(0.5)
        sock.symlink_to(tmp_path / "victim.sock")
        with pytest.raises(RuntimeError, match="not reachable"):
            s.attach_client(str(sock), os.open(os.devnull, os.O_RDONLY), os.open(os.devnull, os.O_WRONLY))
        with pytest.raises(OSError):
            victim.accept()
        sock.unlink()
        (tmp_path / "plain").write_text("")  # not a socket at all
        with pytest.raises(RuntimeError, match="not a socket"):
            s.attach_client(str(tmp_path / "plain"), os.open(os.devnull, os.O_RDONLY), os.open(os.devnull, os.O_WRONLY))
        return
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(sock))
    server.listen(1)
    got = []
    # A hostile relay sends a tmux-style exec request: the client only ever writes bytes out.
    hostile = b"\x00\x00\x00\x0cMSG_EXEC rm -rf ~" if scenario == "edge" else b"screen output"
    def serve():
        connection, _ = server.accept()
        with connection:
            data = b""
            while b"typed" not in data:
                chunk = connection.recv(4096)
                if not chunk:
                    break
                data += chunk
            got.append(data)
            connection.sendall(hostile)
    threading.Thread(target=serve, daemon=True).start()
    stdin_r, stdin_w = os.pipe()
    os.write(stdin_w, b"typed")
    os.close(stdin_w)
    out_r, out_w = os.pipe()
    assert s.attach_client(str(sock), stdin_r, out_w) == 0
    os.close(out_w)
    assert os.read(out_r, 4096) == hostile
    frames, _ = s.read_frames(got[0])
    assert (b"d", b"typed") in frames


# --- sandbox-ai shell: the relay in the sandbox and its client (more in tests/test_shell.py) ----------------------

def shell_relay_at(tmp_path, name="shell.sock"):
    """A shell relay serving in this process (its working directory TMP_PATH/work); its socket's path."""
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    path = tmp_path / name
    threading.Thread(target=s.RUNTIME.shell_relay, args=(str(path), str(work)), daemon=True).start()
    for _ in range(250):
        if path.exists():
            break
        time.sleep(0.02)
    return str(path)


def shell_run(path, argv, tty=False, given=b""):
    """(status, output, error output) of shell_client running ARGV through the relay at PATH, GIVEN as its input."""
    stdin_r, stdin_w = os.pipe()
    os.write(stdin_w, given)
    os.close(stdin_w)
    out_r, out_w = os.pipe()
    err_r, err_w = os.pipe()
    result = {}

    def drain(fd, key):
        data = b""
        while chunk := os.read(fd, 65536):
            data += chunk
        result[key] = data
        os.close(fd)
    readers = [threading.Thread(target=drain, args=(out_r, "out")), threading.Thread(target=drain, args=(err_r, "err"))]
    for reader in readers:
        reader.start()
    try:
        status = s.RUNTIME.shell_client(path, argv, tty, stdin_r, out_w, err_w)
    finally:
        for fd in (stdin_r, out_w, err_w):
            os.close(fd)
        for reader in readers:
            reader.join(10)
    return status, result.get("out", b""), result.get("err", b"")


def test_relay_shell(scenario, tmp_path):
    """A command with its input, output, error output and exit status; bash without one; the working directory."""
    path = shell_relay_at(tmp_path)
    if scenario == "happy":
        status, out, err = shell_run(path, ["sh", "-c", "cat; pwd; echo warned >&2; exit 7"], given=b"line 1\nline 2\n")
        assert status == 7 and out == f"line 1\nline 2\n{tmp_path / 'work'}\n".encode() and err == b"warned\n"
    elif scenario == "sad":
        status, out, err = shell_run(path, ["no-such-command-here"])
        assert status == 127 and out == b"" and b"sandbox-ai shell: no-such-command-here:" in err
        assert shell_run(path, ["sh", "-c", "kill -TERM $$"])[0] == 128 + signal.SIGTERM
    else:
        # Without a command: bash, reading its commands from the input; much output arrives whole.
        status, out, _ = shell_run(path, [], given=b"head -c 300000 /dev/zero | tr '\\0' x; exit 3\n")
        assert status == 3 and out == b"x" * 300000


def test_shell_relay(scenario, tmp_path, monkeypatch):
    """On a terminal: the size and type of the client's; what the relay refuses closes the connection unrun."""
    path = shell_relay_at(tmp_path)
    if scenario == "happy":
        monkeypatch.setenv("TERM", "xterm-256color")
        status, out, err = shell_run(path, ["sh", "-c", 'tty; stty size; echo "T=$TERM"; exit 4'], tty=True)
        lines = out.decode().split("\r\n")
        assert status == 4 and err == b"" and lines[0].startswith("/dev/pts/") and lines[1:3] == ["24 80",
                                                                                                "T=xterm-256color"]
        return
    client = socket.socket(socket.AF_UNIX)
    client.settimeout(10)
    client.connect(path)
    if scenario == "sad":  # input before any request, or a bad one
        client.sendall(s.attach_frame(b"d", b"rm -rf /\n"))
    else:  # a frame of gigabytes announced
        client.sendall(b"c" + struct.pack("!I", s.RUNTIME.SHELL_FRAME_LIMIT + 1) + b"{")
    assert client.recv(4096) == b""
    client.close()


def test_shell_client(scenario, tmp_path):
    """Only bytes and one exit status (0-255) from what answers on the socket (a folder the sandbox can write); no
    symlink there is followed to another socket of the user."""
    path = tmp_path / "shell.sock"
    if scenario == "sad":
        victim = socket.socket(socket.AF_UNIX)
        victim.bind(str(tmp_path / "control.sock"))
        victim.listen(1)
        victim.settimeout(0.5)
        path.symlink_to(tmp_path / "control.sock")
        with pytest.raises(RuntimeError, match="not reachable"):
            shell_run(str(path), ["ls"])
        with pytest.raises(OSError):
            victim.accept()
        return
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen(1)
    got = []

    def serve():
        connection, _ = server.accept()
        with connection:
            got.append(connection.recv(65536))
            if scenario == "happy":
                connection.sendall(s.attach_frame(b"o", b"\x00\x00\x00\x0cMSG_EXEC rm -rf ~")
                                   + s.attach_frame(b"?", b"unknown") + s.attach_frame(b"x", struct.pack("!i", 9999)))
            else:  # it says a frame of gigabytes follows
                connection.sendall(b"o" + struct.pack("!I", 1 << 31))
    threading.Thread(target=serve, daemon=True).start()
    status, out, _ = shell_run(str(path), ["ls", "-l"])
    frames, _ = s.read_frames(got[0])
    assert frames[0][0] == b"c" and json.loads(frames[0][1])["argv"] == ["ls", "-l"]
    if scenario == "happy":
        assert out == b"\x00\x00\x00\x0cMSG_EXEC rm -rf ~" and status == 255  # 9999, bounded
    else:
        assert out == b"" and status == s.RUNTIME.SHELL_NO_STATUS


def test_serve_relay(scenario, tmp_path):
    path = tmp_path / {"happy": "a.sock", "sad": "b.sock", "edge": "c.sock"}[scenario]
    seen = []
    threading.Thread(target=s.RUNTIME.serve_relay, args=(str(path), lambda c, *a: seen.append(a) or c.close(),
                                                         scenario), daemon=True).start()
    for _ in range(250):
        if path.exists():
            break
        time.sleep(0.02)
    for _ in range(1 if scenario != "edge" else 3):  # each connection its own handler, the listener stays
        client = socket.socket(socket.AF_UNIX)
        client.connect(str(path))
        client.settimeout(5)
        assert client.recv(10) == b""
        client.close()
    assert seen == [(scenario,)] * (1 if scenario != "edge" else 3)


def test_frames_within(scenario):
    data = s.attach_frame(b"d", b"abc") + s.attach_frame(b"r", b"1234")
    if scenario == "happy":
        assert s.RUNTIME.frames_within(data) == ([(b"d", b"abc"), (b"r", b"1234")], b"")
    elif scenario == "sad":
        with pytest.raises(ValueError, match="larger"):
            s.RUNTIME.frames_within(data + b"o" + struct.pack("!I", 11), limit=10)
    else:  # a header not complete yet: kept for the next read
        assert s.RUNTIME.frames_within(data + b"o\x00") == ([(b"d", b"abc"), (b"r", b"1234")], b"o\x00")


def test_hung_up(scenario):
    import socket
    mine, theirs = socket.socketpair()
    try:
        if scenario == "happy":  # the other end closed it
            theirs.close()
            assert s.RUNTIME.hung_up(mine)
        elif scenario == "sad":  # open, nothing sent
            assert not s.RUNTIME.hung_up(mine)
        else:  # data waiting is no hangup (it is not read here)
            theirs.sendall(b"x")
            assert not s.RUNTIME.hung_up(mine)
    finally:
        mine.close()
        with contextlib.suppress(OSError):
            theirs.close()


def test_shell_request(scenario):
    if scenario == "happy":
        assert s.RUNTIME.shell_request(json.dumps({"argv": ["ls", "-l"], "tty": True, "term": "xterm"}).encode()) == \
            (["ls", "-l"], True, "xterm")
    elif scenario == "sad":
        for bad in ({"argv": "ls", "tty": False}, {"argv": ["a\0b"], "tty": False}, {"argv": [], "tty": "yes"}, []):
            with pytest.raises(ValueError):
                s.RUNTIME.shell_request(json.dumps(bad).encode())
        with pytest.raises(ValueError, match="too large"):
            s.RUNTIME.shell_request(b" " * (s.RUNTIME.SHELL_REQUEST_LIMIT + 1))
    else:  # no command: a shell; a TERM that is no plain name is not taken
        assert s.RUNTIME.shell_request(b'{"argv": null, "tty": false, "term": "x;$(y)"}') == ([], False, None)


def test_read_available(scenario):
    read_end, write_end = os.pipe()
    os.set_blocking(read_end, False)
    try:
        if scenario == "happy":
            os.write(write_end, b"data")
            assert s.RUNTIME.read_available(read_end) == b"data"
        elif scenario == "sad":
            os.close(write_end)
            write_end = None
            assert s.RUNTIME.read_available(read_end) is None  # its end
        else:
            assert s.RUNTIME.read_available(read_end) == b""  # nothing there now
            assert s.RUNTIME.read_available(-1) is None
    finally:
        os.close(read_end)
        if write_end is not None:
            os.close(write_end)


def test_end_process_group(scenario):
    script = {"happy": "echo; sleep 60", "sad": "trap '' HUP; echo; sleep 60 & wait", "edge": "exit 0"}[scenario]
    child = subprocess.Popen(["sh", "-c", script], start_new_session=True, stdout=subprocess.PIPE)
    if scenario == "edge":
        child.wait()
    else:
        child.stdout.readline()  # its trap is set
    child.stdout.close()
    s.RUNTIME.end_process_group(child, grace=0.3)
    assert child.returncode is not None
    if scenario == "sad":  # what ignores SIGHUP is killed after the grace
        assert child.returncode == -signal.SIGKILL


def test_write_all(scenario):
    read_end, write_end = os.pipe()
    data = {"happy": b"abc", "sad": b"", "edge": b"y" * 200000}[scenario]  # more than a pipe holds: written whole
    got = []

    def drain():
        while chunk := os.read(read_end, 65536):
            got.append(chunk)
    reader = threading.Thread(target=drain)
    reader.start()
    s.RUNTIME.write_all(write_end, data)
    os.close(write_end)
    reader.join(10)
    os.close(read_end)
    assert b"".join(got) == data


def test_check_home_path(scenario, tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    if scenario == "happy":
        assert s.check_home_path(home, home / ".claude/x.json") == home / ".claude/x.json"
    elif scenario == "sad":
        (tmp_path / "outside").mkdir()
        (home / "link").symlink_to(tmp_path / "outside")
        with pytest.raises(ValueError, match="symlink"):
            s.check_home_path(home, home / "link/x.json")
    else:
        with pytest.raises(ValueError, match="outside"):
            s.check_home_path(home, tmp_path / "elsewhere.json")


def test_save_trusted(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    data = {"happy": {"/p/.sandbox-ai.json": "ab" * 32}, "sad": {}, "edge": {"/ü ñ/x": "cd" * 32}}[scenario]
    s.save_trusted(data)
    assert s.trusted_configs() == data
    assert (tmp_path / "cfg/sandbox-ai").stat().st_mode & 0o777 == 0o700


def test_forget_config(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    path = tmp_path / ".sandbox-ai.json"
    path.write_text("{}")
    if scenario == "sad":
        assert s.forget_config(path) is False
        return
    s.trust_config(path)
    if scenario == "edge":
        path.unlink()
    assert s.forget_config(path) is True and s.trusted_configs() == {}


def test_settings_lock(scenario, tmp_path):
    store = tmp_path / "cfg" / "trusted.json"
    if scenario == "happy":  # the lock file beside the store, this user's, 0600; reentrant in a thread
        with s.settings_lock(store) as held:
            with s.settings_lock(store):
                assert held == store
        assert (tmp_path / "cfg" / "trusted.json.lock").stat().st_mode & 0o777 == 0o600
    elif scenario == "sad":  # a lock that is a symlink is never followed
        (tmp_path / "cfg").mkdir()
        (tmp_path / "cfg" / "trusted.json.lock").symlink_to(tmp_path / "elsewhere")
        with pytest.raises(OSError):
            with s.settings_lock(store):
                pass
        assert not (tmp_path / "elsewhere").exists()
    else:  # another thread waits for it
        order = []

        def other():
            with s.settings_lock(store):
                order.append("other")
        with s.settings_lock(store):
            worker = threading.Thread(target=other)
            worker.start()
            worker.join(0.3)
            order.append("first")
        worker.join(5)
        assert order == ["first", "other"]


def test_review6_trust_and_forget_hold_the_trust_store_lock(tmp_path, monkeypatch):
    """Review 6, L-8: trusted.json was read, changed and written without a lock, so a `wizard forget` beside a
    `wizard trust` (the app and the web) could re-trust a forgotten file. Both now wait for the store's lock."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    first.write_text("{}")
    second.write_text("{}")
    s.trust_config(first)
    done = []
    with s.settings_lock(s.config_store()):
        threads = [threading.Thread(target=lambda: done.append(s.forget_config(first))),
                   threading.Thread(target=lambda: done.append(s.trust_config(second)))]
        for thread in threads:
            thread.start()
        threads[0].join(0.3)
        assert done == []  # both wait for the lock
    for thread in threads:
        thread.join(10)
    assert sorted(map(str, done)) == ["None", "True"]
    assert list(s.trusted_configs()) == [str(second)]


def test_bind_long(scenario, tmp_path, monkeypatch):
    deep = tmp_path / ("x" * 70) / ("y" * 70)
    deep.mkdir(parents=True)
    server = socket.socket(socket.AF_UNIX)
    try:
        if scenario == "sad":
            with pytest.raises(OSError):
                s.RUNTIME.bind_long(server, tmp_path / "missing" / "b.sock")
            return
        if scenario == "edge":  # no /proc (macOS): a short link in the temporary folder, gone afterwards
            links = tmp_path / "t"
            links.mkdir()
            monkeypatch.setattr(s.RUNTIME, "PROC_FD", str(tmp_path / "no-proc"))
            monkeypatch.setattr(s.RUNTIME.tempfile, "gettempdir", lambda: str(links))
        s.RUNTIME.bind_long(server, deep / "b.sock")
        assert (deep / "b.sock").is_socket()
        if scenario == "edge":
            assert list(links.iterdir()) == []
    finally:
        server.close()


def test_connect_long(scenario, tmp_path):
    """Review 24h B: the MCP bridge connected with the socket's whole name: under a long HOME (a test's basetemp, a
    long user name) "AF_UNIX path too long" although the server had bound it (bind_long)."""
    deep = tmp_path / ("x" * 70) / ("y" * 70)
    deep.mkdir(parents=True)
    path = deep / "c.sock" if scenario != "edge" else tmp_path / "c.sock"  # edge: a short name, connected as it is
    server = socket.socket(socket.AF_UNIX)
    client = socket.socket(socket.AF_UNIX)
    try:
        s.RUNTIME.bind_long(server, path)
        server.listen(1)
        if scenario == "sad":
            with pytest.raises(OSError):
                s.RUNTIME.connect_long(client, deep / "missing.sock")
            return
        s.RUNTIME.connect_long(client, path)
        accepted, _ = server.accept()
        client.sendall(b"ok")
        assert accepted.recv(2) == b"ok"
        accepted.close()
    finally:
        client.close()
        server.close()


def test_listen_unix(scenario, tmp_path):
    path = tmp_path / "l.sock"
    if scenario == "sad":
        with pytest.raises(OSError):
            s.listen_unix(tmp_path / "missing" / "l.sock")
        return
    if scenario == "edge":
        path.write_text("stale")
    server = s.listen_unix(path)
    try:
        assert path.is_socket() and not [p for p in tmp_path.iterdir() if p.name.startswith(".l.sock")]
        client = socket.socket(socket.AF_UNIX)
        client.connect(str(path))  # accepted at once: listening before the name appeared
        client.close()
    finally:
        server.close()


def test_accept_transient(scenario):
    paused = []
    if scenario == "happy":  # out of descriptors: wait a moment, go on
        assert s.RUNTIME.accept_transient(OSError(errno.EMFILE, "Too many open files"), sleep=paused.append)
        assert s.RUNTIME.accept_transient(OSError(errno.ECONNABORTED, "aborted"), pause=0.5, sleep=paused.append)
        assert paused == [0.1, 0.5]
    elif scenario == "sad":  # the listener closed: the loop ends, at once
        assert not s.RUNTIME.accept_transient(OSError(errno.EBADF, "Bad file descriptor"), sleep=paused.append)
        assert not s.RUNTIME.accept_transient(OSError(errno.EINVAL, "Invalid argument"), sleep=paused.append)
        assert paused == []
    else:  # a timeout is not this one's to judge (the loops take it first), nor anything but an OSError
        assert not s.RUNTIME.accept_transient(socket.timeout("timed out"), sleep=paused.append)
        assert not s.RUNTIME.accept_transient(ValueError("x"), sleep=paused.append)
        assert not s.RUNTIME.accept_transient(OSError("no errno"), sleep=paused.append) and paused == []


def test_sequence_end(scenario):
    """(The terminal relay's bursts end only after a complete sequence: tests/test_terminal_frames.py.)"""
    data = {"happy": b"x\x1b[12;34H", "sad": b"x\x1b[12;3", "edge": b"x\x1b]0;t\x07"}[scenario]
    assert s.RUNTIME.sequence_end(bytearray(data), 1) is (scenario != "sad")


def test_safe_cut(scenario):
    data = {"happy": b"row\x1b[K", "sad": b"row\x1b]52;c;YWJj", "edge": "row€".encode()[:-1]}[scenario]
    assert s.RUNTIME.safe_cut(bytearray(data)) == (len(data) if scenario == "happy" else 3)


def test_relay_terminal(scenario, tmp_path):
    import struct as st, threading
    left, right = socket.socketpair()
    if scenario == "sad":
        right.close()  # the client vanishes before sending a size: nothing is started
        s.relay_terminal(left, ["/nonexistent"])
        return
    command = ([sys.executable, "-c", "import os; print(os.get_terminal_size(0).columns, flush=True)"]
               if scenario == "happy" else ["/nonexistent/attach"])
    thread = threading.Thread(target=s.relay_terminal, args=(left, command), daemon=True)
    thread.start()
    right.sendall(s.attach_frame(b"r", st.pack("!HH", 20, 77)))
    right.settimeout(10)
    received = b""
    try:
        while chunk := right.recv(4096):
            received += chunk
    except (ConnectionResetError, socket.timeout):
        pass
    thread.join(10)
    assert not thread.is_alive()
    assert (b"77" in received) if scenario == "happy" else received == b""


def test_terminate(scenario):
    signum = {"happy": signal.SIGTERM, "sad": signal.SIGHUP, "edge": signal.SIGINT}[scenario]
    with pytest.raises(SystemExit) as raised:
        s.terminate(signum, None)
    assert raised.value.code == 128 + signum


class DeadStream(io.StringIO):
    """A terminal after its hangup (EIO) or a log on a full disk (ENOSPC): every write and flush fails."""

    def __init__(self, error=errno.EIO):
        super().__init__()
        self.error = error

    def write(self, text):
        raise OSError(self.error, os.strerror(self.error))

    def flush(self):
        raise OSError(self.error, os.strerror(self.error))


def test_steady_output(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        # A run whose terminal was closed: the clean-up's first line (the memory watch's note) raised EIO, its
        # except block's line raised again, and every later step of the clean-up was skipped - the run's exit was
        # never noted, and main ended with OSError instead of the agent's status.
        monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
        monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
        monkeypatch.setattr(s, "run_pod", Mock(return_value=3))
        monkeypatch.setattr(s, "start_memory_watch", lambda *a, **k: SimpleNamespace(stop=lambda: ["memory note"]))
        events = []
        monkeypatch.setattr(s, "history_event", lambda a, event, status=None: events.append((event, status)))
        monkeypatch.setattr(sys, "stderr", DeadStream())
        options = ["codex", "--workspace", str(tmp_path / "work"), "--offline", "--no-auth", "--no-keep"]
        assert s.main(options) == 3
        assert ("exit", 3) in events
        assert isinstance(sys.stderr, DeadStream)  # restored
    elif scenario == "sad":
        dead = DeadStream(errno.ENOSPC)
        monkeypatch.setattr(sys, "stdout", dead)
        with s.steady_output():
            print("lost", flush=True)
            print("lost too", file=sys.stderr)
            assert sys.stdout.write("x") == 1
        assert sys.stdout is dead
    else:
        written = io.StringIO()
        monkeypatch.setattr(sys, "stdout", None)  # (pythonw, a closed stream)
        monkeypatch.setattr(sys, "stderr", written)
        with s.steady_output():
            with s.steady_output():  # never wrapped twice
                assert sys.stdout is None and type(sys.stderr._stream) is io.StringIO
                print("kept", file=sys.stderr)
        assert written.getvalue() == "kept\n" and sys.stderr is written


def blocked():
    return signal.pthread_sigmask(signal.SIG_BLOCK, [])


def test_signals_deferred(scenario):
    received = []
    def handler(signum, _frame):
        received.append(signum)
    previous = signal.signal(signal.SIGTERM, handler)
    try:
        before = blocked()
        if scenario == "happy":
            with s.signals_deferred():
                assert set(s.CLEANUP_SIGNALS) <= blocked()
                os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(0.01)
                assert received == []
            # Held, not lost: delivered once cleanup is over.
            assert received == [signal.SIGTERM] and blocked() == before
        elif scenario == "sad":
            # Off the main thread: no mask, no handler change (Python runs handlers in the main thread).
            inside = []
            def worker():
                with s.signals_deferred():
                    inside.append(blocked())
            thread = threading.Thread(target=worker)
            thread.start()
            thread.join()
            assert not set(s.CLEANUP_SIGNALS) & inside[0]
        else:
            # A helper thread with an open mask takes the signal; the handler still waits for cleanup,
            # and an exception in the cleanup restores mask and handler.
            with pytest.raises(RuntimeError, match="cleanup failed"):
                with s.signals_deferred():
                    def helper_takes_signal():
                        # A new thread inherits the blocked mask; helpers started before cleanup have it open.
                        signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGTERM])
                        signal.pthread_kill(threading.get_ident(), signal.SIGTERM)
                    helper = threading.Thread(target=helper_takes_signal)
                    helper.start()
                    helper.join()
                    time.sleep(0.01)
                    assert received == []
                    raise RuntimeError("cleanup failed")
            assert received == [signal.SIGTERM] and blocked() == before
            assert signal.getsignal(signal.SIGTERM) is handler
    finally:
        signal.signal(signal.SIGTERM, previous)


def test_launch(scenario, tmp_path, monkeypatch, capsys):
    if scenario == "sad":
        with pytest.raises(ValueError):
            s.launch(["codex", "--workspace", str(tmp_path), "--offline", "--dns", "--dry-run"])
    else:
        options = ["--dry-run"] + (["--gui"] if scenario == "edge" else [])
        assert s.launch(["codex", "--workspace", str(tmp_path / "w"), *options]) == 0
        plan = json.loads(capsys.readouterr().out)
        assert plan["agent"] == "codex" and (plan["gui"] is not None) == (scenario == "edge")


def test_socket_locations(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
        found = dict(s.socket_locations())
        assert (tmp_path / "run").resolve() in found and Path(f"/run/user/{os.getuid()}").resolve() in found
    elif scenario == "sad":
        monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
        assert all("XDG_RUNTIME_DIR" not in label for _, label in s.socket_locations())
    else:
        monkeypatch.setenv("TMPDIR", str(tmp_path / "t"))
        assert (tmp_path / "t" / f"sandbox-ai-{os.getuid()}").resolve() in dict(s.socket_locations())


def test_check_socket_location(scenario, tmp_path, monkeypatch):
    """Security review round 2: a folder of the user's sockets (the shared SSH connections among them) reaches what
    runs as you, even read-only. You decide: given, with a warning that says so."""
    run = tmp_path / "run"
    (run / "sandbox-ai" / "ssh").mkdir(parents=True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    said = []
    if scenario == "happy":
        assert s.check_socket_location((tmp_path / "project").resolve(), "Workspace", warn=said.append) is None
        assert said == []
    elif scenario == "sad":
        text = s.check_socket_location((run / "sandbox-ai" / "ssh").resolve(), "--mount", warn=said.append)
        assert said == [text] and re.search("lies in .*a socket there .*even through a read-only mount", text)
    else:
        assert "is or holds" in s.check_socket_location(tmp_path.resolve(), "Workspace", warn=said.append)  # holds it


MOUNTINFO_SAMPLE = (
    "22 1 0:21 / / rw - ext4 /dev/sda1 rw\n"
    "40 22 0:5 / /srv/chroot/proc rw - proc proc rw\n"
    "41 22 0:6 / /srv/chroot/sys rw - sysfs sysfs rw\n"
    "42 22 0:7 / /srv/other\\040dir/proc rw - proc proc rw\n"
    "43 22 0:8 / /srv/chroot/data rw - ext4 /dev/sdb1 rw\n")


def test_kernel_mounts_below(scenario, tmp_path):
    table = tmp_path / "mountinfo"
    table.write_text(MOUNTINFO_SAMPLE)
    if scenario == "happy":
        assert s.kernel_mounts_below(Path("/srv/chroot"), table) == [("/srv/chroot/proc", "proc"),
                                                                       ("/srv/chroot/sys", "sysfs")]
    elif scenario == "sad":
        assert s.kernel_mounts_below(Path("/srv/chroot/data"), table) == []
        assert s.kernel_mounts_below(Path("/srv/chroot"), tmp_path / "missing") == []
    else:
        assert s.kernel_mounts_below(Path("/srv/other dir"), table) == [("/srv/other dir/proc", "proc")]
        assert s.kernel_mounts_below(Path("/srv/chro"), table) == [], "a prefix of a name is not a parent"


def test_kernel_mount_holding(scenario, tmp_path):
    """Security review round 3: a path INSIDE a kernel file system mounted outside /proc, /sys and /dev (a chroot's
    procfs) is refused as well: the mount holding it is the one with the longest mount point, the last on top."""
    table = tmp_path / "mountinfo"
    table.write_text(MOUNTINFO_SAMPLE)
    if scenario == "happy":
        assert s.kernel_mount_holding(Path("/srv/chroot/data/x"), table) is None
        assert s.kernel_mount_holding(Path("/srv/chroot"), table) is None, "holding one is kernel_mounts_below's"
        assert s.kernel_mount_holding(Path("/srv/chroot/proc/1"), table) == ("/srv/chroot/proc", "proc")
        assert s.kernel_mount_holding(Path("/srv/chroot/proc"), table) == ("/srv/chroot/proc", "proc")
        assert s.kernel_mount_holding(Path("/srv/other dir/proc/self"), table) == ("/srv/other dir/proc", "proc")
    elif scenario == "sad":
        assert s.kernel_mount_holding(Path("/srv/chroot/proc/1"), tmp_path / "missing") is None
        assert s.kernel_mount_holding(Path("/srv/chroot/processes"), table) is None, "a prefix of a name"
    else:
        # Overmounts: the last line on the same point lies on top; a kernel file system mounted later on a parent
        # may hide the deeper mount, so it counts.
        table.write_text(MOUNTINFO_SAMPLE + "50 40 0:30 / /srv/chroot/proc rw - tmpfs tmpfs rw\n")
        assert s.kernel_mount_holding(Path("/srv/chroot/proc/1"), table) is None
        table.write_text(MOUNTINFO_SAMPLE + "51 22 0:31 / /srv/chroot/data rw - proc proc rw\n")
        assert s.kernel_mount_holding(Path("/srv/chroot/data/1"), table) == ("/srv/chroot/data", "proc")
        table.write_text(MOUNTINFO_SAMPLE + "52 22 0:32 / /srv rw - sysfs sysfs rw\n")
        assert s.kernel_mount_holding(Path("/srv/chroot/data/1"), table) == ("/srv", "sysfs")


def test_check_kernel_mounts(scenario, tmp_path):
    table = tmp_path / "mountinfo"
    table.write_text(MOUNTINFO_SAMPLE)
    said = []
    if scenario == "happy":
        assert s.check_kernel_mounts(Path("/srv/chroot/data"), "Workspace", table, warn=said.append) is None
        assert s.check_kernel_mounts(Path("/srv/chroot/data/deeper"), "--state-dir", table, warn=said.append) is None
        assert said == []
    elif scenario == "sad":  # you decide: given, and what the agent gets with it is said
        text = s.check_kernel_mounts(Path("/srv/chroot"), "Workspace", table, warn=said.append)
        assert said == [text] and "kernel's own: /srv/chroot/proc (proc)" in text
        assert "Podman or Bubblewrap" in text and "read-only" in text
        for tree in ("/proc", "/proc/1/root", "/sys/fs/cgroup", "/dev", "/dev/shm"):  # the trees, whatever is there
            assert "the kernel's and the devices' tree" in s.check_kernel_mounts(Path(tree), "--mount", table,
                                                                                warn=said.append)
    else:
        assert "--mount" in s.check_kernel_mounts(Path("/srv"), "--mount", table, warn=said.append)
        # Inside one mounted outside /proc, /sys and /dev (a chroot's procfs: /srv/chroot/proc/1/root is /).
        for option in ("Workspace", "--mount", "--state-dir"):
            assert s.check_kernel_mounts(Path("/srv/chroot/proc/1"), option, table, warn=said.append).startswith(
                f"{option} /srv/chroot/proc/1 lies in /srv/chroot/proc, a file system of the kernel's own (proc)")


def test_check_output_dir(scenario, tmp_path, monkeypatch):
    """Security review round 3: --log-dir and --gui-vnc are bound read-write; like a workspace they must not be,
    hold or lie in a folder of your sockets, a private location or a kernel file system."""
    run, state = tmp_path / "run", tmp_path / "state"
    (run / "bus").mkdir(parents=True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    if scenario == "happy":
        s.check_output_dir(tmp_path / "logs", "--log-dir")
        # sandbox-ai's own folders for them in XDG_STATE_HOME (the wizard's defaults) are not private locations.
        s.check_output_dir(state / "sandbox-ai" / "logs" / "project-1234", "--log-dir")
        s.check_output_dir(state / "sandbox-ai" / "vnc" / "project-1234", "--gui-vnc")
    elif scenario == "sad":  # yours to give: each with a warning, never a refusal
        said = []
        s.check_output_dir(run / "bus", "--gui-vnc", warn=said.append)
        assert re.search("--gui-vnc .*a socket there", said[-1])
        for private in (state, state / "sandbox-ai" / "logs", state / "sandbox-ai" / "runs"):
            del said[:]
            s.check_output_dir(private, "--log-dir", warn=said.append)
            assert said and re.search("--log-dir .*(lies in|contains|is or holds)", said[0]), (private, said)
        s.check_output_dir(Path.home() / ".ssh", "--log-dir", warn=said.append)
    else:
        table = tmp_path / "mountinfo"
        table.write_text(f"22 1 0:21 / / rw - ext4 /dev/sda1 rw\n40 22 0:5 / {tmp_path}/chroot/proc rw - proc "
                         "proc rw\n")
        real = s.check_kernel_mounts
        monkeypatch.setattr(s, "check_kernel_mounts", lambda path, option, warn=None: real(path, option, table, warn))
        said = []
        s.check_output_dir(tmp_path / "chroot/proc/1", "--log-dir", warn=said.append)
        assert re.search("--log-dir .*lies in .*kernel's own", said[-1])
        s.check_output_dir(tmp_path / "chroot", "--gui-vnc", warn=said.append)
        assert re.search("--gui-vnc .*holds file systems of the kernel's own", said[-1])


def test_check_workspace_scope(scenario, tmp_path, monkeypatch):
    """Review finding: HOME, /, the temp directory or the launcher's own checkout as the workspace hand the agent the
    host user's world. You decide: given, and each warning names its risk and the safer read-only choice."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    if scenario == "happy":
        assert s.check_workspace_scope(tmp_path / "home" / "src" / "app", warn=lambda _text: None) == []
    elif scenario == "sad":
        for risky, words in [(Path("/"), "the root directory: the agent can change your shell start files"),
                             (tmp_path / "home", "your HOME directory: the agent can change your shell start files"),
                             (s.HERE, "the code that runs on your host as you"),
                             (s.HERE.parent, "the code that runs on your host as you"),
                             (Path(tempfile.gettempdir()), "the temporary directory")]:
            said = s.check_workspace_scope(risky.resolve(), warn=lambda _text: None)
            assert any(words in text and "read-only" in text for text in said), (risky, said)
        # The kernel's and the devices' trees, also where a read-only workspace was meant (review finding).
        for tree in ("/proc", "/proc/1/root", "/sys", "/sys/fs/cgroup", "/dev", "/dev/shm"):
            said = s.check_workspace_scope(Path(tree), warn=lambda _text: None)
            assert any("the kernel's and the devices' tree" in text for text in said), (tree, said)
    else:
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
        (tmp_path / "run").mkdir()
        said = []
        assert s.check_workspace_scope(tmp_path / "run", warn=said.append) == said
        assert any("XDG_RUNTIME_DIR" in text and "sockets" in text for text in said), said
        assert s.check_workspace_scope(tmp_path / "run-not", warn=lambda _text: None) == []


def test_auth_source_candidates(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for key in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_DATA_HOME"):
        monkeypatch.delenv(key, raising=False)
    store = tmp_path / ".local/share/sandbox-ai/auth"
    if scenario == "happy":
        assert s.auth_source_candidates("claude") == [store / "claude/.claude/.credentials.json",
                                                      store / "claude/.claude.json",
                                                      tmp_path / ".claude/.credentials.json",
                                                      tmp_path / ".claude/.claude.json", tmp_path / ".claude.json"]
        # The login store feeds every sandbox: a workspace that contains it is given, said.
        (tmp_path / ".local/share").mkdir(parents=True)
        said = collect_warnings(monkeypatch)
        s.validate(s.parse_args(["claude", "--workspace", str(tmp_path / ".local")]))
        assert any(re.search("agent can change|sandbox-ai's own folder", text) for text in said), said
    elif scenario == "sad":
        monkeypatch.setenv("CODEX_HOME", str(tmp_path / "work/.codex"))
        assert s.auth_source_candidates("codex") == [store / "codex/.codex/auth.json", tmp_path / "work/.codex/auth.json"]
        # A credential directory inside the workspace: given, said before anything is read.
        said = collect_warnings(monkeypatch)
        s.validate(s.parse_args(["codex", "--workspace", str(tmp_path / "work")]))
        assert any("Credential file" in text and "agent can change" in text for text in said), said
    else:
        # Set but empty counts as unset (XDG): never a path relative to the current directory.
        monkeypatch.setenv("XDG_DATA_HOME", "")
        monkeypatch.setenv("CODEX_HOME", "")
        assert all(path.is_absolute() for agent in ("codex", "opencode")
                   for path in s.auth_source_candidates(agent) + [src for src, _ in s.auth_sources(agent)])
        monkeypatch.delenv("CODEX_HOME")
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
        assert s.auth_source_candidates("opencode") == [tmp_path / "data/sandbox-ai/auth/opencode/.local/share/opencode/auth.json",
                                                        tmp_path / "data/opencode/auth.json"]


def test_opencode_catalog(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    if scenario == "sad":
        monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
        assert s.opencode_catalog() == tmp_path / ".cache/opencode/models.json"
    else:
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "c"))
        assert s.opencode_catalog() == tmp_path / "c/opencode/models.json"


def test_has_controlling_terminal(scenario, monkeypatch):
    if scenario == "sad":
        monkeypatch.setattr(s.os, "open", Mock(side_effect=OSError(6, "No such device or address")))
        assert s.has_controlling_terminal() is False
    elif scenario == "happy":
        # Only /dev/tty and its fd: os is the one module, and pytest's own cleanup of tmp folders uses it too.
        real_open, real_close, closed = os.open, os.close, []
        monkeypatch.setattr(s.os, "open", lambda path, *rest, **kw: 99 if str(path) == "/dev/tty"
                            else real_open(path, *rest, **kw))
        monkeypatch.setattr(s.os, "close", lambda fd: closed.append(fd) if fd == 99 else real_close(fd))
        assert s.has_controlling_terminal() is True and closed == [99]
    else:
        # bwrap with every standard stream redirected still checks TIOCSTI when a controlling terminal exists.
        monkeypatch.setattr(s, "has_controlling_terminal", lambda: True)
        monkeypatch.setattr(s, "check_tiocsti", Mock(side_effect=ValueError("TIOCSTI")))
        monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
        monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
        monkeypatch.setattr(s.os, "isatty", lambda fd: False)
        with pytest.raises(ValueError, match="TIOCSTI"):
            s.main(["codex", "--backend", "bwrap", "--offline", "--binary", "/usr/bin/true"])


def fake_proc(proc, pid, cmdline, start, comm="python3"):
    (proc / str(pid)).mkdir(parents=True, exist_ok=True)
    (proc / str(pid) / "cmdline").write_bytes(cmdline)
    # Fields 3..21 before the start time (field 22); comm may contain spaces and parentheses.
    (proc / str(pid) / "stat").write_text(f"{pid} ({comm}) S 1 " + "0 " * 17 + f"{start} 4096 12\n")


def test_process_start(scenario, tmp_path):
    proc = tmp_path / "proc"
    if scenario == "happy":
        fake_proc(proc, 7, b"x\0", 123456)
        assert s.process_start(7, proc) == 123456
        assert s.process_start(os.getpid()) == s.process_start(os.getpid())  # the real /proc
    elif scenario == "sad":
        assert s.process_start(8, proc) is None  # gone
    else:
        fake_proc(proc, 9, b"x\0", 42, comm="a) S 1 2 (b")
        assert s.process_start(9, proc) == 42
        (proc / "9" / "stat").write_text("9 (short) S 1\n")
        assert s.process_start(9, proc) is None


def test_process_cmdline(scenario, tmp_path):
    proc = tmp_path / "proc"
    fake_proc(proc, 7, b"python3\0--tmux-socket-dir\0/s\0", 500)
    if scenario == "happy":
        assert s.process_cmdline(7, 500, proc) == [b"python3", b"--tmux-socket-dir", b"/s", b""]
    elif scenario == "sad":
        # The PID was reused by a process with the same command line, started later.
        assert s.process_cmdline(7, 499, proc) == []
        assert s.process_cmdline(8, 500, proc) == [] and s.process_cmdline(None, None, proc) == []
    else:
        # A record of an older version has no start time: the command line alone decides, as before.
        assert s.process_cmdline(7, None, proc)[1] == b"--tmux-socket-dir"


def test_pod_owner(scenario, tmp_path):
    options = {"happy": ["--pod-name", "agent-session-x", "--tmux-socket-dir", str(tmp_path / "t")],
               "sad": ["--tmux-socket-dir", str(tmp_path / "t")],
               "edge": ["--pod-name", "agent-mcp-x", "--mcp-socket-dir", str(tmp_path / "m")]}[scenario]
    owner = s.pod_owner(s.parse_args(["codex", *options]))
    assert owner == {"happy": str((tmp_path / "t").resolve()), "sad": None, "edge": str((tmp_path / "m").resolve())}[scenario]


def test_remove_stale_pod(scenario, monkeypatch):
    calls = []
    labels = {"happy": {s.SESSION_LABEL: "/own"}, "sad": {s.SESSION_LABEL: "/other"}, "edge": None}[scenario]
    def run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[1:3] == ["pod", "inspect"]:
            return Mock(returncode=0 if labels is not None else 125, stdout=json.dumps(labels))
        return Mock(returncode=0)
    monkeypatch.setattr(s.subprocess, "run", run)
    engine = Mock(podman_url=None)
    if scenario == "happy":
        assert s.remove_stale_pod(engine, "agent-mcp-x", "/own") is True
        assert calls[-1] == ["podman", "pod", "rm", "--force", "agent-mcp-x"]
    elif scenario == "sad":
        with pytest.raises(ValueError, match="not created here") as refused:
            s.remove_stale_pod(engine, "agent-mcp-x", "/own")
        # (its state asked too: one that does not run gets its removal offered - r8 C8-9; nothing removed here)
        assert len(calls) == 2 and refused.value.fixes[0]["id"] == "pod:agent-mcp-x"
    else:
        assert s.remove_stale_pod(engine, "agent-mcp-x", "/own") is False


def test_relative_paths(scenario):
    options = {"happy": ["--mount", "/a:/mnt/a:ro", "--state-dir=~/s", "--git-token-file", "http://x=/t"],
               "sad": ["--mount", "data:/mnt/d:rw", "--local-config=c.json", "--git-token-file", "https://h=t",
                       "--copy", "f:.x"],
               "edge": ["--dns", "--allow-tcp", "1.2.3.4:5", "--workspace", "."]}[scenario]
    expected = {"happy": [], "sad": ["--mount data:/mnt/d:rw", "--local-config c.json", "--git-token-file https://h=t",
                                     "--copy f:.x"], "edge": ["--workspace ."]}[scenario]
    assert s.relative_paths(options) == expected


def test_review_workspace_inside_rw_mount_or_state_dir_is_refused(scenario, tmp_path, monkeypatch):
    """Review finding: the agent could swap a directory on the way to the workspace for a symlink. You decide: given,
    with a warning (the next start refuses a link planted there: check_planted)."""
    data = tmp_path / "data"
    workspace = data / "a" / "b" / "proj"
    workspace.mkdir(parents=True)
    data.chmod(0o700)  # (as a --state-dir: yours alone)
    options = {"happy": ["--mount", f"{tmp_path / 'other'}:/mnt/o:rw"],
               "sad": ["--mount", f"{data}:/mnt/data:rw"], "edge": ["--state-dir", str(data)]}[scenario]
    (tmp_path / "other").mkdir()
    args = s.parse_args(["codex", "--workspace", str(workspace), "--no-auth", *options])
    said = collect_warnings(monkeypatch)
    s.validate(args)
    if scenario == "happy":
        assert not any("agent can change" in text for text in said), said
    else:
        assert any("--workspace" in text and "agent can change" in text and "replace it with a link" in text
                   for text in said), said
