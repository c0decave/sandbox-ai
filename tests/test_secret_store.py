"""sandbox-ai secrets: keyring (secret-tool) or private files; the launcher's --secret-env and
--git-token-secret."""
import importlib.util
import io
import os
from pathlib import Path
import stat
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("secret_store_tests", ROOT / "sandbox/secret_store.py")
ss = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ss)
LSPEC = importlib.util.spec_from_file_location("launcher_for_secrets", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(LSPEC)
LSPEC.loader.exec_module(s)


@pytest.fixture(autouse=True)
def private(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")


def test_file_store_keeps_values_private(tmp_path):
    store = ss.FileStore()
    store.set("BRAVE_API_KEY", "value-1")
    path = tmp_path / "data/sandbox-ai/secrets/BRAVE_API_KEY"
    assert store.get("BRAVE_API_KEY") == "value-1" and store.names() == ["BRAVE_API_KEY"]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        store.get("BRAVE_API_KEY")
    path.unlink()
    path.symlink_to(tmp_path / "elsewhere")
    assert store.get("BRAVE_API_KEY") is None  # never followed
    for bad in ("../x", "1ABC", "a b", ""):
        with pytest.raises(ValueError):
            store.set(bad, "v")
    assert store.delete("NOPE") is False


def test_keyring_store_through_secret_tool():
    calls = []

    def run(argv, input=None, **kwargs):
        calls.append((argv, input))
        if argv[1] == "lookup":
            return subprocess.CompletedProcess(argv, 0, "token-value\n", "")
        if argv[1] == "search":
            return subprocess.CompletedProcess(argv, 0, "", "[/1]\nlabel = x\nattribute.name = GH_PAT\nattribute.service = sandbox-ai\n")
        return subprocess.CompletedProcess(argv, 0, "", "")
    store = ss.KeyringStore(run)
    store.set("GH_PAT", "token-value")
    assert calls[-1] == (["secret-tool", "store", "--label=sandbox-ai GH_PAT", "service", "sandbox-ai", "name", "GH_PAT"],
                         "token-value")  # the value goes through stdin, never the command line
    assert store.get("GH_PAT") == "token-value" and store.names() == ["GH_PAT"]


def test_cli(capsys):
    assert ss.main(["set", "OPENAI_KEY"], stdin=io.StringIO("sk-test-value\n")) == 0
    assert ss.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "NAME        STORE\nOPENAI_KEY  file\n" in out and "sk-test-value" not in out
    assert ss.main(["set", "BAD"], stdin=io.StringIO("\n")) == 1
    assert ss.main(["delete", "OPENAI_KEY"]) == 0 and ss.get("OPENAI_KEY") is None
    assert ss.main(["backend"]) == 0 and capsys.readouterr().out.strip().splitlines()[-1].startswith("file (")


def test_launcher_secret_env_and_git_token_secret(tmp_path):
    ss.FileStore().set("BRAVE_API_KEY", "brave-value")
    ss.FileStore().set("GH_PAT", "ghp_" + "Z" * 36)
    a = s.parse_args(["codex", "--secret-env", "BRAVE_API_KEY", "-se", "SEARCH_KEY=BRAVE_API_KEY", "--no-proxy",
                      "--privacy-check", "off", "--git-token-secret", "https://github.com=GH_PAT"])
    env = s.agent_environment(a)
    assert env["BRAVE_API_KEY"] == "brave-value" and env["SEARCH_KEY"] == "brave-value"
    assert env["GH_TOKEN"] == "ghp_" + "Z" * 36
    with pytest.raises(ValueError, match="no secret MISSING"):
        s.secret_environment(s.parse_args(["codex", "--secret-env", "MISSING"]))
    with pytest.raises(ValueError, match="--secret-env expects"):
        s.validate(s.parse_args(["codex", "--workspace", str(tmp_path / "w"), "--secret-env", "A=b c"]))
    with pytest.raises(ValueError, match="Sandbox-owned"):
        s.secret_environment(s.parse_args(["codex", "--secret-env", "PATH=BRAVE_API_KEY"]))


@pytest.mark.parametrize("returncode, stderr, usable", [
    (0, "", True),                       # found something
    (1, "", True),                       # found nothing: a working keyring
    (1, "secret-tool: The name is not activatable\n", False),   # regression: no Secret Service on the bus
    (1, "secret-tool: The name org.freedesktop.secrets was not provided by any .service files\n", False),
    (1, "secret-tool: Cannot autolaunch D-Bus without X11 $DISPLAY\n", False),
    (1, "secret-tool: Cannot create an item in a locked collection\n", False),
    (2, "", False),
])
def test_the_keyring_counts_as_usable_only_when_secret_tool_says_nothing_wrong(returncode, stderr, usable, monkeypatch):
    """Regression: "The name is not activatable" passed the probe, so sandbox-ai secrets set failed instead of
    keeping the secret in the private files."""
    monkeypatch.setattr(ss.shutil, "which", lambda name: "/usr/bin/secret-tool")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    run = lambda *args, **kwargs: subprocess.CompletedProcess(args, returncode, "", stderr)  # noqa: E731
    assert ss.keyring_usable(run) is usable


def test_without_a_usable_keyring_set_keeps_the_secret_in_the_files(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.delenv("SANDBOX_AI_SECRETS", raising=False)
    monkeypatch.setattr(ss, "keyring_usable", lambda run=None: False)
    monkeypatch.setattr(ss, "keychain_usable", lambda *a, **k: False)  # (a macOS runner's Keychain may be locked)
    lines = []
    assert ss.main(["set", "GH_PUSH"], stdin=io.StringIO("ghp_value\n"), out=lines.append) == 0
    assert lines == ["GH_PUSH kept (file, not encrypted: sandbox-ai secrets password set)"] and ss.get("GH_PUSH") == "ghp_value"


def test_a_keyring_that_refuses_keeps_it_in_the_files(monkeypatch, capsys):
    # (dead-end round R06: kept in sandbox-ai's own files, never "SANDBOX_AI_SECRETS=file ..." to type)
    refusing = ss.KeyringStore(run=lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "secret-tool: locked\n"))
    monkeypatch.setattr(ss, "store", lambda: refusing)
    monkeypatch.setenv(ss.PLAIN_CHOICE, "1")
    lines = []
    assert ss.main(["set", "GH_PUSH"], stdin=io.StringIO("ghp_value\n"), out=lines.append) == 0
    assert ss.FileStore().get("GH_PUSH") == "ghp_value" and "keyring refused it: secret-tool: locked" in lines[0]
    assert "SANDBOX_AI_SECRETS=file" not in capsys.readouterr().err


def test_set_refuses_several_lines_and_an_unset_variable(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.delenv("NO_SUCH_VARIABLE", raising=False)
    out = []
    assert ss.main(["set", "MULTI"], stdin=io.StringIO("a\nb\n"), out=out.append) == 1
    assert "it had several" in capsys.readouterr().err and ss.FileStore().get("MULTI") is None, "never cut"
    assert ss.main(["set", "ONE"], stdin=io.StringIO("value\n"), out=out.append) == 0
    assert ss.FileStore().get("ONE") == "value"
    assert ss.main(["set", "E", "--from-env", "NO_SUCH_VARIABLE"], out=out.append) == 1
    assert "NO_SUCH_VARIABLE is not set" in capsys.readouterr().err


def test_a_file_secret_is_written_through_a_temporary_file_of_its_own(tmp_path, monkeypatch):
    """Review round 2: FileStore.set wrote every value of NAME through the one name .NAME.tmp (opened with O_TRUNC,
    not O_EXCL): two `secrets set NAME` at once wrote into the same file (a value of one with the other's tail), and
    a .NAME.tmp left behind with other permissions passed them on - the secret then refused as "not private". Each
    write now has a new temporary file of its own, 0600 from the start."""
    store = ss.FileStore(tmp_path / "secrets")
    store.directory.mkdir(mode=0o700)
    stale = store.directory / ".TOKEN.tmp"
    stale.write_text("an older, longer value that was cut short")
    stale.chmod(0o644)
    store.set("TOKEN", "new")
    assert store.get("TOKEN") == "new"
    assert stat.S_IMODE((store.directory / "TOKEN").stat().st_mode) == 0o600
    opened = []
    real_open = os.open
    monkeypatch.setattr(ss.os, "open", lambda path, flags, *rest, **kw: opened.append((str(path), flags))
                        or real_open(path, flags, *rest, **kw))
    store.set("TOKEN", "newer")
    assert store.get("TOKEN") == "newer"
    assert all(flags & os.O_EXCL for path, flags in opened if ".TOKEN" in path), opened


# --- review round 3 ----------------------------------------------------------------------------------------------

def test_a_keyring_that_does_not_answer_is_a_refusal_with_why_not_a_traceback():
    """secret-tool waits for a locked keyring's owner: subprocess.TimeoutExpired (its command line in the message) went
    up to the start that read a secret, which catches ValueError."""
    def locked(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 30)

    def gone(argv, **kwargs):
        raise FileNotFoundError(2, "No such file or directory")
    for run, text in ((locked, "did not answer within 30 seconds"), (gone, "could not be run")):
        for store in (ss.KeyringStore(run), ss.KeychainStore(run)):
            for call in (lambda: store.get("GH_PAT"), lambda: store.set("GH_PAT", "v"), lambda: store.names(),
                         lambda: store.delete("GH_PAT")):
                with pytest.raises(ValueError, match=text):
                    call()


def test_rename_says_when_the_old_name_could_not_be_removed(tmp_path, capsys):
    """A keyring that refuses to clear the old entry: both names hold the value, and the command said only "now NEW"."""
    kept = {"OLD_KEY": "value-1"}

    class Stuck(ss.FileStore):
        name = "keyring"

        def get(self, name, ask=True):
            return kept.get(name)

        def set(self, name, value, plain=False):
            kept[name] = value

        def delete(self, name):
            return False  # (refused)
    lines = []
    ss.rename(Stuck(tmp_path / "unused"), "OLD_KEY", "NEW_KEY", lines.append)
    assert any("OLD_KEY could not be removed" in line and "secrets delete OLD_KEY" in line for line in lines)
    kept.pop("NEW_KEY")
    kept["OLD_KEY"] = "value-1"

    class Fine(Stuck):
        def delete(self, name):
            kept.pop(name, None)
            return True
    lines.clear()
    ss.rename(Fine(tmp_path / "unused"), "OLD_KEY", "NEW_KEY", lines.append)
    assert not any("could not be removed" in line for line in lines)


def test_a_client_that_drips_does_not_hold_the_agent_beyond_one_deadline():
    """The agent serves one connection at a time with a timeout for each read: a byte now and then held it (and every
    secret behind it) for as long as the client liked."""
    import socket
    import threading
    import time
    agent = ss.Agent(bytes(64), "0" * 32, "/nonexistent.sock", 3600)
    ours, theirs = socket.socketpair()
    stop = threading.Event()

    def drip():
        try:
            for _ in range(60):
                if stop.is_set():
                    return
                theirs.sendall(b" ")
                time.sleep(0.5)
        except OSError:
            pass
    threading.Thread(target=drip, daemon=True).start()
    began = time.monotonic()
    agent.serve(ours)
    stop.set()
    theirs.close()
    assert time.monotonic() - began < 6
